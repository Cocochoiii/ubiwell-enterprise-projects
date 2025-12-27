"""
UbiWell Enterprise User Service v2.0
Complete user management with RBAC, audit logging, and enterprise security.
"""

from __future__ import annotations
import asyncio
import hashlib
import json
import os
import re
import secrets
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.core import (
    StructuredLogger, ServiceConfig, AsyncDatabasePool, AsyncRedisCache,
    ValidationError, NotFoundError, ConflictError, AuthenticationError,
    generate_id, hash_value, utc_now
)

try:
    from fastapi import FastAPI, HTTPException, Query, Request
    from fastapi.middleware.cors import CORSMiddleware
    from passlib.context import CryptContext
    from pydantic import BaseModel, EmailStr, Field, validator, constr
except ImportError as e:
    print(f"Missing: {e}")
    sys.exit(1)

# ============================================================================
# CONFIGURATION
# ============================================================================

config = ServiceConfig.from_env("user-service", 8001)
logger = StructuredLogger.get_logger("user-service", config.log_level)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)

# ============================================================================
# ENUMS
# ============================================================================

class UserStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    PENDING = "pending_verification"
    LOCKED = "locked"

class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"
    RESEARCHER = "researcher"
    MODERATOR = "moderator"

class AuditAction(str, Enum):
    USER_CREATED = "user_created"
    USER_UPDATED = "user_updated"
    USER_DELETED = "user_deleted"
    PASSWORD_CHANGED = "password_changed"
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILED = "login_failed"
    ROLES_UPDATED = "roles_updated"
    ACCOUNT_LOCKED = "account_locked"

# ============================================================================
# INFRASTRUCTURE
# ============================================================================

db = AsyncDatabasePool(config.database, logger)
cache = AsyncRedisCache(config.redis, logger)

# ============================================================================
# MODELS
# ============================================================================

class UserCreate(BaseModel):
    email: EmailStr
    password: constr(min_length=8, max_length=128)
    name: constr(min_length=1, max_length=100)
    phone: Optional[constr(max_length=20)] = None
    timezone: str = "UTC"
    
    @validator("password")
    def validate_password(cls, v):
        if not re.search(r"[A-Z]", v):
            raise ValueError("Must contain uppercase")
        if not re.search(r"[a-z]", v):
            raise ValueError("Must contain lowercase")
        if not re.search(r"\d", v):
            raise ValueError("Must contain digit")
        if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", v):
            raise ValueError("Must contain special character")
        return v
    
    @validator("name")
    def validate_name(cls, v):
        return v.strip() if v else v

class UserUpdate(BaseModel):
    name: Optional[constr(min_length=1, max_length=100)] = None
    phone: Optional[constr(max_length=20)] = None
    avatar_url: Optional[str] = None
    timezone: Optional[str] = None
    preferences: Optional[Dict] = None

class PasswordChange(BaseModel):
    current_password: str
    new_password: constr(min_length=8, max_length=128)

class AuthVerify(BaseModel):
    email: EmailStr
    password: str

# ============================================================================
# SERVICE
# ============================================================================

class UserService:
    """User management service."""
    
    MAX_LOGIN_ATTEMPTS = 5
    LOCKOUT_MINUTES = 15
    
    def __init__(self):
        self.db = db
        self.cache = cache
    
    async def create_user(self, data: UserCreate, ip: Optional[str] = None) -> Dict[str, Any]:
        existing = await self.db.fetchrow(
            "SELECT id FROM users WHERE email = $1 AND deleted_at IS NULL",
            data.email.lower()
        )
        if existing:
            raise ConflictError("Email already registered")
        
        password_hash = pwd_context.hash(data.password)
        
        user = await self.db.fetchrow("""
            INSERT INTO users (email, password_hash, name, phone, timezone, status)
            VALUES ($1, $2, $3, $4, $5, $6)
            RETURNING *
        """, data.email.lower(), password_hash, data.name, data.phone, data.timezone, UserStatus.ACTIVE.value)
        
        await self._audit(user["id"], AuditAction.USER_CREATED, ip=ip, new_values={"email": data.email})
        
        return self._to_dict(user)
    
    async def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        cached = await self.cache.get(f"user:{user_id}")
        if cached:
            return json.loads(cached)
        
        user = await self.db.fetchrow(
            "SELECT * FROM users WHERE id = $1 AND deleted_at IS NULL",
            uuid.UUID(user_id)
        )
        if not user:
            return None
        
        result = self._to_dict(user)
        await self.cache.set(f"user:{user_id}", json.dumps(result), 300)
        return result
    
    async def update_user(self, user_id: str, data: UserUpdate, ip: Optional[str] = None) -> Optional[Dict[str, Any]]:
        current = await self.db.fetchrow(
            "SELECT * FROM users WHERE id = $1 AND deleted_at IS NULL",
            uuid.UUID(user_id)
        )
        if not current:
            return None
        
        updates, values, old_values, new_values = [], [], {}, {}
        idx = 1
        
        for field in ["name", "phone", "avatar_url", "timezone"]:
            val = getattr(data, field, None)
            if val is not None:
                updates.append(f"{field} = ${idx}")
                values.append(val)
                idx += 1
                old_values[field] = current[field]
                new_values[field] = val
        
        if data.preferences is not None:
            updates.append(f"preferences = ${idx}")
            values.append(json.dumps(data.preferences))
            idx += 1
        
        if not updates:
            return self._to_dict(current)
        
        updates.append("updated_at = NOW()")
        values.append(uuid.UUID(user_id))
        
        user = await self.db.fetchrow(
            f"UPDATE users SET {', '.join(updates)} WHERE id = ${idx} RETURNING *",
            *values
        )
        
        await self.cache.delete(f"user:{user_id}")
        await self._audit(uuid.UUID(user_id), AuditAction.USER_UPDATED, ip=ip, old_values=old_values, new_values=new_values)
        
        return self._to_dict(user)
    
    async def delete_user(self, user_id: str, ip: Optional[str] = None) -> bool:
        result = await self.db.execute(
            "UPDATE users SET deleted_at = NOW(), status = $1 WHERE id = $2 AND deleted_at IS NULL",
            UserStatus.INACTIVE.value, uuid.UUID(user_id)
        )
        if result == "UPDATE 0":
            return False
        
        await self.cache.delete(f"user:{user_id}")
        await self._audit(uuid.UUID(user_id), AuditAction.USER_DELETED, ip=ip)
        return True
    
    async def list_users(
        self, limit: int = 50, offset: int = 0,
        status: Optional[str] = None, search: Optional[str] = None
    ) -> Tuple[List[Dict], int]:
        conditions, values = ["deleted_at IS NULL"], []
        idx = 1
        
        if status:
            conditions.append(f"status = ${idx}")
            values.append(status)
            idx += 1
        
        if search:
            conditions.append(f"(name ILIKE ${idx} OR email ILIKE ${idx})")
            values.append(f"%{search}%")
            idx += 1
        
        where = " AND ".join(conditions)
        
        total = await self.db.fetchval(f"SELECT COUNT(*) FROM users WHERE {where}", *values)
        
        values.extend([limit, offset])
        users = await self.db.fetch(
            f"SELECT * FROM users WHERE {where} ORDER BY created_at DESC LIMIT ${idx} OFFSET ${idx + 1}",
            *values
        )
        
        return [self._to_dict(u) for u in users], total
    
    async def verify_credentials(self, email: str, password: str, ip: Optional[str] = None) -> Dict[str, Any]:
        user = await self.db.fetchrow(
            "SELECT * FROM users WHERE email = $1 AND deleted_at IS NULL",
            email.lower()
        )
        
        if not user:
            pwd_context.hash(password)  # Prevent timing attack
            raise AuthenticationError("Invalid credentials")
        
        if user["locked_until"] and user["locked_until"] > utc_now():
            remaining = (user["locked_until"] - utc_now()).seconds // 60
            raise AuthenticationError(f"Account locked for {remaining} minutes")
        
        if user["status"] == UserStatus.SUSPENDED.value:
            raise AuthenticationError("Account suspended")
        
        if not pwd_context.verify(password, user["password_hash"]):
            new_count = user["failed_login_count"] + 1
            locked_until = None
            
            if new_count >= self.MAX_LOGIN_ATTEMPTS:
                locked_until = utc_now() + timedelta(minutes=self.LOCKOUT_MINUTES)
                await self._audit(user["id"], AuditAction.ACCOUNT_LOCKED, ip=ip)
            
            await self.db.execute(
                "UPDATE users SET failed_login_count = $1, locked_until = $2 WHERE id = $3",
                new_count, locked_until, user["id"]
            )
            
            await self._audit(user["id"], AuditAction.LOGIN_FAILED, ip=ip)
            raise AuthenticationError("Invalid credentials")
        
        await self.db.execute(
            "UPDATE users SET failed_login_count = 0, locked_until = NULL, last_login_at = NOW(), login_count = login_count + 1 WHERE id = $1",
            user["id"]
        )
        
        await self._audit(user["id"], AuditAction.LOGIN_SUCCESS, ip=ip)
        await self.cache.delete(f"user:{user['id']}")
        
        return self._to_dict(user)
    
    async def change_password(self, user_id: str, current: str, new: str, ip: Optional[str] = None) -> bool:
        user = await self.db.fetchrow(
            "SELECT * FROM users WHERE id = $1 AND deleted_at IS NULL",
            uuid.UUID(user_id)
        )
        
        if not user:
            return False
        
        if not pwd_context.verify(current, user["password_hash"]):
            raise ValidationError("Current password incorrect")
        
        new_hash = pwd_context.hash(new)
        await self.db.execute(
            "UPDATE users SET password_hash = $1, password_changed_at = NOW() WHERE id = $2",
            new_hash, uuid.UUID(user_id)
        )
        
        await self.cache.delete(f"user:{user_id}")
        await self._audit(uuid.UUID(user_id), AuditAction.PASSWORD_CHANGED, ip=ip)
        
        return True
    
    async def update_roles(self, user_id: str, roles: List[str], actor_id: str, ip: Optional[str] = None) -> Optional[Dict]:
        valid_roles = {r.value for r in UserRole}
        for role in roles:
            if role not in valid_roles:
                raise ValidationError(f"Invalid role: {role}")
        
        user = await self.db.fetchrow(
            "UPDATE users SET roles = $1, updated_at = NOW() WHERE id = $2 AND deleted_at IS NULL RETURNING *",
            roles, uuid.UUID(user_id)
        )
        
        if not user:
            return None
        
        await self.cache.delete(f"user:{user_id}")
        await self._audit(uuid.UUID(user_id), AuditAction.ROLES_UPDATED, actor_id=uuid.UUID(actor_id), ip=ip, new_values={"roles": roles})
        
        return self._to_dict(user)
    
    async def _audit(
        self, user_id: uuid.UUID, action: AuditAction,
        actor_id: Optional[uuid.UUID] = None, ip: Optional[str] = None,
        old_values: Optional[Dict] = None, new_values: Optional[Dict] = None
    ) -> None:
        try:
            await self.db.execute("""
                INSERT INTO audit_log (user_id, actor_id, action, old_values, new_values, ip_address)
                VALUES ($1, $2, $3, $4, $5, $6)
            """, user_id, actor_id or user_id, action.value,
                json.dumps(old_values) if old_values else None,
                json.dumps(new_values) if new_values else None,
                ip
            )
        except Exception as e:
            logger.error("Audit log failed", error=str(e))
    
    def _to_dict(self, record) -> Dict[str, Any]:
        return {
            "id": str(record["id"]),
            "email": record["email"],
            "email_verified": record["email_verified"],
            "name": record["name"],
            "phone": record["phone"],
            "avatar_url": record["avatar_url"],
            "timezone": record["timezone"],
            "roles": list(record["roles"]) if record["roles"] else ["user"],
            "status": record["status"],
            "preferences": dict(record["preferences"]) if record["preferences"] else {},
            "last_login_at": record["last_login_at"].isoformat() if record["last_login_at"] else None,
            "login_count": record["login_count"],
            "created_at": record["created_at"].isoformat(),
            "updated_at": record["updated_at"].isoformat(),
        }

# ============================================================================
# DATABASE SCHEMA
# ============================================================================

async def init_schema():
    await db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            email VARCHAR(255) UNIQUE NOT NULL,
            email_verified BOOLEAN DEFAULT FALSE,
            password_hash VARCHAR(255) NOT NULL,
            name VARCHAR(100) NOT NULL,
            phone VARCHAR(20),
            avatar_url TEXT,
            timezone VARCHAR(50) DEFAULT 'UTC',
            roles TEXT[] DEFAULT ARRAY['user'],
            status VARCHAR(30) DEFAULT 'active',
            preferences JSONB DEFAULT '{}',
            last_login_at TIMESTAMPTZ,
            login_count INTEGER DEFAULT 0,
            failed_login_count INTEGER DEFAULT 0,
            locked_until TIMESTAMPTZ,
            password_changed_at TIMESTAMPTZ DEFAULT NOW(),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW(),
            deleted_at TIMESTAMPTZ
        );
        
        CREATE INDEX IF NOT EXISTS idx_users_email ON users(email) WHERE deleted_at IS NULL;
        CREATE INDEX IF NOT EXISTS idx_users_status ON users(status) WHERE deleted_at IS NULL;
        
        CREATE TABLE IF NOT EXISTS audit_log (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID,
            actor_id UUID,
            action VARCHAR(50) NOT NULL,
            old_values JSONB,
            new_values JSONB,
            ip_address INET,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
        
        CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(user_id);
        CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at);
    """)
    logger.info("Schema initialized")

# ============================================================================
# APPLICATION
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting User Service")
    await db.connect()
    await cache.connect()
    await init_schema()
    yield
    await cache.disconnect()
    await db.disconnect()

app = FastAPI(title="UbiWell User Service", version="2.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

user_service = UserService()

def get_ip(request: Request) -> Optional[str]:
    forwarded = request.headers.get("X-Forwarded-For")
    return forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else None)

# ============================================================================
# ENDPOINTS
# ============================================================================

@app.get("/health")
async def health():
    db_ok = await db.health_check()
    return {"status": "healthy" if db_ok else "degraded", "service": "user-service"}

@app.post("/users", status_code=201)
async def create_user(data: UserCreate, request: Request):
    try:
        user = await user_service.create_user(data, get_ip(request))
        return {"success": True, "data": user}
    except ConflictError as e:
        raise HTTPException(status_code=409, detail=str(e))

@app.get("/users")
async def list_users(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status: Optional[str] = None,
    search: Optional[str] = None
):
    users, total = await user_service.list_users(limit, offset, status, search)
    return {"success": True, "data": {"items": users, "total": total, "limit": limit, "offset": offset}}

@app.get("/users/{user_id}")
async def get_user(user_id: str):
    user = await user_service.get_user(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {"success": True, "data": user}

@app.put("/users/{user_id}")
async def update_user(user_id: str, data: UserUpdate, request: Request):
    user = await user_service.update_user(user_id, data, get_ip(request))
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return {"success": True, "data": user}

@app.delete("/users/{user_id}")
async def delete_user(user_id: str, request: Request):
    if not await user_service.delete_user(user_id, get_ip(request)):
        raise HTTPException(status_code=404, detail="User not found")
    return {"success": True, "message": "Deleted"}

@app.post("/auth/verify")
async def verify(data: AuthVerify, request: Request):
    try:
        user = await user_service.verify_credentials(data.email, data.password, get_ip(request))
        return {"success": True, "user": user}
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))

@app.post("/users/{user_id}/change-password")
async def change_password(user_id: str, data: PasswordChange, request: Request):
    try:
        await user_service.change_password(user_id, data.current_password, data.new_password, get_ip(request))
        return {"success": True, "message": "Password changed"}
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.put("/users/{user_id}/roles")
async def update_roles(user_id: str, roles: List[str], actor_id: str = Query(...), request: Request = None):
    try:
        user = await user_service.update_roles(user_id, roles, actor_id, get_ip(request) if request else None)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        return {"success": True, "data": user}
    except ValidationError as e:
        raise HTTPException(status_code=400, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
