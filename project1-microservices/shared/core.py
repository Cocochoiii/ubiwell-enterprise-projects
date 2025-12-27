"""
UbiWell Enterprise Shared Library v2.0
Core utilities, base classes, and common functionality for all microservices.
Provides production-grade error handling, logging, database, cache, and HTTP client.
"""

from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import logging
import os
import re
import secrets
import sys
import time
import traceback
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import (
    Any, Awaitable, Callable, Dict, Generic, List, Optional,
    Set, Tuple, Type, TypeVar, Union, ClassVar
)

# ============================================================================
# TYPE DEFINITIONS
# ============================================================================

T = TypeVar('T')
JSONType = Union[Dict[str, Any], List[Any], str, int, float, bool, None]

# ============================================================================
# ERROR CODES
# ============================================================================

class ErrorCode(str, Enum):
    """Standardized error codes across all services."""
    # Authentication (1xxx)
    AUTH_REQUIRED = "E1001"
    AUTH_INVALID_TOKEN = "E1002"
    AUTH_TOKEN_EXPIRED = "E1003"
    AUTH_INVALID_CREDENTIALS = "E1004"
    AUTH_ACCOUNT_LOCKED = "E1005"
    AUTH_INSUFFICIENT_PERMISSIONS = "E1006"
    AUTH_MFA_REQUIRED = "E1007"
    
    # Validation (2xxx)
    VALIDATION_FAILED = "E2001"
    VALIDATION_MISSING_FIELD = "E2002"
    VALIDATION_INVALID_FORMAT = "E2003"
    VALIDATION_OUT_OF_RANGE = "E2004"
    VALIDATION_DUPLICATE = "E2005"
    
    # Resource (3xxx)
    RESOURCE_NOT_FOUND = "E3001"
    RESOURCE_ALREADY_EXISTS = "E3002"
    RESOURCE_CONFLICT = "E3003"
    RESOURCE_DELETED = "E3004"
    
    # Rate Limiting (4xxx)
    RATE_LIMIT_EXCEEDED = "E4001"
    QUOTA_EXCEEDED = "E4002"
    CONCURRENT_LIMIT = "E4003"
    
    # Service (5xxx)
    SERVICE_UNAVAILABLE = "E5001"
    SERVICE_TIMEOUT = "E5002"
    CIRCUIT_BREAKER_OPEN = "E5003"
    UPSTREAM_ERROR = "E5004"
    DEPENDENCY_FAILED = "E5005"
    
    # Data (6xxx)
    DATA_INTEGRITY_ERROR = "E6001"
    DATA_CORRUPTED = "E6002"
    DATA_TOO_LARGE = "E6003"
    
    # Internal (9xxx)
    INTERNAL_ERROR = "E9001"
    DATABASE_ERROR = "E9002"
    CACHE_ERROR = "E9003"
    CONFIGURATION_ERROR = "E9004"

# ============================================================================
# EXCEPTIONS
# ============================================================================

class BaseServiceException(Exception):
    """Base exception for all service errors."""
    
    def __init__(
        self,
        message: str,
        error_code: ErrorCode = ErrorCode.INTERNAL_ERROR,
        status_code: int = 500,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        self.message = message
        self.error_code = error_code
        self.status_code = status_code
        self.details = details or {}
        self.cause = cause
        self.timestamp = datetime.now(timezone.utc)
        self.trace_id = uuid.uuid4().hex
        super().__init__(message)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "error": {
                "code": self.error_code.value,
                "message": self.message,
                "details": self.details,
            },
            "meta": {
                "timestamp": self.timestamp.isoformat(),
                "trace_id": self.trace_id,
            }
        }
    
    def __str__(self) -> str:
        return f"[{self.error_code.value}] {self.message}"

class ValidationError(BaseServiceException):
    def __init__(self, message: str, field: Optional[str] = None, details: Optional[Dict] = None):
        super().__init__(
            message=message,
            error_code=ErrorCode.VALIDATION_FAILED,
            status_code=400,
            details={"field": field, **(details or {})},
        )

class AuthenticationError(BaseServiceException):
    def __init__(self, message: str = "Authentication required", error_code: ErrorCode = ErrorCode.AUTH_REQUIRED):
        super().__init__(message=message, error_code=error_code, status_code=401)

class AuthorizationError(BaseServiceException):
    def __init__(self, message: str = "Permission denied", required_permissions: Optional[List[str]] = None):
        super().__init__(
            message=message,
            error_code=ErrorCode.AUTH_INSUFFICIENT_PERMISSIONS,
            status_code=403,
            details={"required_permissions": required_permissions},
        )

class NotFoundError(BaseServiceException):
    def __init__(self, resource: str, identifier: Any):
        super().__init__(
            message=f"{resource} not found",
            error_code=ErrorCode.RESOURCE_NOT_FOUND,
            status_code=404,
            details={"resource": resource, "identifier": str(identifier)},
        )

class ConflictError(BaseServiceException):
    def __init__(self, message: str, details: Optional[Dict] = None):
        super().__init__(
            message=message,
            error_code=ErrorCode.RESOURCE_CONFLICT,
            status_code=409,
            details=details,
        )

class RateLimitError(BaseServiceException):
    def __init__(self, retry_after: int, limit: int, window: int):
        super().__init__(
            message="Rate limit exceeded",
            error_code=ErrorCode.RATE_LIMIT_EXCEEDED,
            status_code=429,
            details={"retry_after": retry_after, "limit": limit, "window": window},
        )

class ServiceUnavailableError(BaseServiceException):
    def __init__(self, service: str, reason: Optional[str] = None):
        super().__init__(
            message=f"Service '{service}' is temporarily unavailable",
            error_code=ErrorCode.SERVICE_UNAVAILABLE,
            status_code=503,
            details={"service": service, "reason": reason},
        )

class DatabaseError(BaseServiceException):
    def __init__(self, message: str, operation: Optional[str] = None, cause: Optional[Exception] = None):
        super().__init__(
            message=message,
            error_code=ErrorCode.DATABASE_ERROR,
            status_code=500,
            details={"operation": operation},
            cause=cause,
        )

# ============================================================================
# LOGGING
# ============================================================================

class StructuredLogger:
    """Production-grade structured JSON logger."""
    
    _instances: ClassVar[Dict[str, "StructuredLogger"]] = {}
    
    def __init__(self, name: str, level: str = "INFO"):
        self.name = name
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, level.upper(), logging.INFO))
        self.logger.propagate = False
        
        if not self.logger.handlers:
            handler = logging.StreamHandler(sys.stdout)
            handler.setFormatter(self._get_formatter())
            self.logger.addHandler(handler)
    
    @classmethod
    def get_logger(cls, name: str, level: str = "INFO") -> "StructuredLogger":
        if name not in cls._instances:
            cls._instances[name] = cls(name, level)
        return cls._instances[name]
    
    def _get_formatter(self) -> logging.Formatter:
        return logging.Formatter(
            '{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":%(message)s}'
        )
    
    def _format(self, message: str, **kwargs) -> str:
        data = {"text": message}
        if kwargs:
            data["context"] = {k: str(v) if not isinstance(v, (str, int, float, bool, type(None))) else v 
                             for k, v in kwargs.items()}
        return json.dumps(data, default=str)
    
    def debug(self, message: str, **kwargs) -> None:
        self.logger.debug(self._format(message, **kwargs))
    
    def info(self, message: str, **kwargs) -> None:
        self.logger.info(self._format(message, **kwargs))
    
    def warning(self, message: str, **kwargs) -> None:
        self.logger.warning(self._format(message, **kwargs))
    
    def error(self, message: str, **kwargs) -> None:
        self.logger.error(self._format(message, **kwargs))
    
    def critical(self, message: str, **kwargs) -> None:
        self.logger.critical(self._format(message, **kwargs))
    
    def exception(self, message: str, exc: Optional[Exception] = None, **kwargs) -> None:
        kwargs["exception"] = str(exc) if exc else traceback.format_exc()
        self.logger.error(self._format(message, **kwargs))

# ============================================================================
# CONFIGURATION
# ============================================================================

class Environment(str, Enum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"

@dataclass
class DatabaseConfig:
    host: str = "localhost"
    port: int = 5432
    database: str = "ubiwell"
    user: str = "postgres"
    password: str = ""
    min_pool_size: int = 5
    max_pool_size: int = 50
    command_timeout: int = 60
    connection_timeout: int = 10
    idle_timeout: float = 300.0
    ssl_mode: str = "prefer"
    
    @property
    def dsn(self) -> str:
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"
    
    @classmethod
    def from_env(cls, prefix: str = "DB") -> "DatabaseConfig":
        return cls(
            host=os.getenv(f"{prefix}_HOST", "localhost"),
            port=int(os.getenv(f"{prefix}_PORT", "5432")),
            database=os.getenv(f"{prefix}_NAME", "ubiwell"),
            user=os.getenv(f"{prefix}_USER", "postgres"),
            password=os.getenv(f"{prefix}_PASSWORD", ""),
            min_pool_size=int(os.getenv(f"{prefix}_POOL_MIN", "5")),
            max_pool_size=int(os.getenv(f"{prefix}_POOL_MAX", "50")),
        )

@dataclass
class RedisConfig:
    host: str = "localhost"
    port: int = 6379
    password: str = ""
    db: int = 0
    max_connections: int = 50
    socket_timeout: float = 5.0
    retry_on_timeout: bool = True
    
    @classmethod
    def from_env(cls, prefix: str = "REDIS") -> "RedisConfig":
        return cls(
            host=os.getenv(f"{prefix}_HOST", "localhost"),
            port=int(os.getenv(f"{prefix}_PORT", "6379")),
            password=os.getenv(f"{prefix}_PASSWORD", ""),
            db=int(os.getenv(f"{prefix}_DB", "0")),
        )

@dataclass
class ServiceConfig:
    name: str
    version: str = "1.0.0"
    environment: Environment = Environment.DEVELOPMENT
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    log_level: str = "INFO"
    workers: int = 4
    
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    redis: RedisConfig = field(default_factory=RedisConfig)
    
    @classmethod
    def from_env(cls, name: str, default_port: int = 8000) -> "ServiceConfig":
        return cls(
            name=name,
            version=os.getenv("SERVICE_VERSION", "1.0.0"),
            environment=Environment(os.getenv("ENVIRONMENT", "development")),
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", str(default_port))),
            debug=os.getenv("DEBUG", "false").lower() == "true",
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            workers=int(os.getenv("WORKERS", "4")),
            database=DatabaseConfig.from_env(),
            redis=RedisConfig.from_env(),
        )

# ============================================================================
# DATABASE CONNECTION POOL
# ============================================================================

class AsyncDatabasePool:
    """Production-grade async PostgreSQL connection pool."""
    
    def __init__(self, config: DatabaseConfig, logger: Optional[StructuredLogger] = None):
        self.config = config
        self.logger = logger or StructuredLogger.get_logger("database")
        self._pool = None
        self._connected = False
        self._lock = asyncio.Lock()
    
    @property
    def is_connected(self) -> bool:
        return self._connected and self._pool is not None
    
    async def connect(self, max_retries: int = 5, retry_delay: float = 1.0) -> None:
        """Connect with exponential backoff retry."""
        if self._connected:
            return
        
        async with self._lock:
            if self._connected:
                return
            
            import asyncpg
            
            for attempt in range(max_retries):
                try:
                    self._pool = await asyncpg.create_pool(
                        host=self.config.host,
                        port=self.config.port,
                        database=self.config.database,
                        user=self.config.user,
                        password=self.config.password,
                        min_size=self.config.min_pool_size,
                        max_size=self.config.max_pool_size,
                        command_timeout=self.config.command_timeout,
                        max_inactive_connection_lifetime=self.config.idle_timeout,
                        server_settings={"timezone": "UTC", "application_name": "ubiwell"},
                    )
                    self._connected = True
                    self.logger.info(
                        "Database connected",
                        host=self.config.host,
                        database=self.config.database,
                        pool_size=f"{self.config.min_pool_size}-{self.config.max_pool_size}",
                    )
                    return
                except Exception as e:
                    self.logger.warning(
                        "Database connection failed",
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        error=str(e),
                    )
                    if attempt < max_retries - 1:
                        await asyncio.sleep(retry_delay * (2 ** attempt))
                    else:
                        raise DatabaseError(f"Failed to connect after {max_retries} attempts", cause=e)
    
    async def disconnect(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None
            self._connected = False
            self.logger.info("Database disconnected")
    
    async def execute(self, query: str, *args, timeout: Optional[float] = None) -> str:
        if not self.is_connected:
            raise DatabaseError("Database not connected")
        try:
            return await self._pool.execute(query, *args, timeout=timeout)
        except Exception as e:
            self.logger.error("Query execution failed", query=query[:200], error=str(e))
            raise DatabaseError(f"Query failed: {e}", operation="execute", cause=e)
    
    async def fetch(self, query: str, *args, timeout: Optional[float] = None) -> List:
        if not self.is_connected:
            raise DatabaseError("Database not connected")
        try:
            return await self._pool.fetch(query, *args, timeout=timeout)
        except Exception as e:
            self.logger.error("Fetch failed", query=query[:200], error=str(e))
            raise DatabaseError(f"Fetch failed: {e}", operation="fetch", cause=e)
    
    async def fetchrow(self, query: str, *args, timeout: Optional[float] = None):
        if not self.is_connected:
            raise DatabaseError("Database not connected")
        try:
            return await self._pool.fetchrow(query, *args, timeout=timeout)
        except Exception as e:
            self.logger.error("Fetchrow failed", query=query[:200], error=str(e))
            raise DatabaseError(f"Fetchrow failed: {e}", operation="fetchrow", cause=e)
    
    async def fetchval(self, query: str, *args, timeout: Optional[float] = None):
        if not self.is_connected:
            raise DatabaseError("Database not connected")
        try:
            return await self._pool.fetchval(query, *args, timeout=timeout)
        except Exception as e:
            self.logger.error("Fetchval failed", query=query[:200], error=str(e))
            raise DatabaseError(f"Fetchval failed: {e}", operation="fetchval", cause=e)
    
    async def executemany(self, query: str, args: List[tuple]) -> None:
        if not self.is_connected:
            raise DatabaseError("Database not connected")
        try:
            async with self._pool.acquire() as conn:
                await conn.executemany(query, args)
        except Exception as e:
            self.logger.error("Executemany failed", query=query[:200], error=str(e))
            raise DatabaseError(f"Executemany failed: {e}", operation="executemany", cause=e)
    
    @asynccontextmanager
    async def acquire(self):
        if not self.is_connected:
            raise DatabaseError("Database not connected")
        async with self._pool.acquire() as conn:
            yield conn
    
    @asynccontextmanager
    async def transaction(self):
        if not self.is_connected:
            raise DatabaseError("Database not connected")
        async with self._pool.acquire() as conn:
            async with conn.transaction():
                yield conn
    
    async def health_check(self) -> bool:
        try:
            result = await self.fetchval("SELECT 1")
            return result == 1
        except Exception:
            return False

# ============================================================================
# REDIS CACHE
# ============================================================================

class AsyncRedisCache:
    """Production-grade async Redis cache with connection pooling."""
    
    def __init__(self, config: RedisConfig, logger: Optional[StructuredLogger] = None):
        self.config = config
        self.logger = logger or StructuredLogger.get_logger("cache")
        self._client = None
        self._connected = False
    
    @property
    def is_connected(self) -> bool:
        return self._connected
    
    async def connect(self) -> None:
        if self._connected:
            return
        
        try:
            import redis.asyncio as aioredis
            
            self._client = aioredis.Redis(
                host=self.config.host,
                port=self.config.port,
                password=self.config.password or None,
                db=self.config.db,
                decode_responses=True,
                max_connections=self.config.max_connections,
                socket_timeout=self.config.socket_timeout,
                retry_on_timeout=self.config.retry_on_timeout,
            )
            await self._client.ping()
            self._connected = True
            self.logger.info("Redis connected", host=self.config.host, db=self.config.db)
        except Exception as e:
            self.logger.warning("Redis connection failed (optional)", error=str(e))
    
    async def disconnect(self) -> None:
        if self._client:
            await self._client.close()
            self._client = None
            self._connected = False
            self.logger.info("Redis disconnected")
    
    async def get(self, key: str) -> Optional[str]:
        if not self._connected:
            return None
        try:
            return await self._client.get(key)
        except Exception as e:
            self.logger.warning("Redis GET failed", key=key, error=str(e))
            return None
    
    async def set(self, key: str, value: str, ttl: Optional[int] = None) -> bool:
        if not self._connected:
            return False
        try:
            if ttl:
                await self._client.setex(key, ttl, value)
            else:
                await self._client.set(key, value)
            return True
        except Exception as e:
            self.logger.warning("Redis SET failed", key=key, error=str(e))
            return False
    
    async def delete(self, key: str) -> bool:
        if not self._connected:
            return False
        try:
            await self._client.delete(key)
            return True
        except Exception as e:
            self.logger.warning("Redis DELETE failed", key=key, error=str(e))
            return False
    
    async def incr(self, key: str, amount: int = 1) -> int:
        if not self._connected:
            return 0
        try:
            return await self._client.incrby(key, amount)
        except Exception:
            return 0
    
    async def expire(self, key: str, ttl: int) -> bool:
        if not self._connected:
            return False
        try:
            await self._client.expire(key, ttl)
            return True
        except Exception:
            return False
    
    async def zadd(self, key: str, mapping: Dict[str, float]) -> int:
        if not self._connected:
            return 0
        try:
            return await self._client.zadd(key, mapping)
        except Exception:
            return 0
    
    async def zremrangebyscore(self, key: str, min_score: float, max_score: float) -> int:
        if not self._connected:
            return 0
        try:
            return await self._client.zremrangebyscore(key, min_score, max_score)
        except Exception:
            return 0
    
    async def zcard(self, key: str) -> int:
        if not self._connected:
            return 0
        try:
            return await self._client.zcard(key)
        except Exception:
            return 0
    
    async def health_check(self) -> bool:
        try:
            if self._connected and self._client:
                await self._client.ping()
                return True
            return False
        except Exception:
            return False

# ============================================================================
# RATE LIMITER
# ============================================================================

class SlidingWindowRateLimiter:
    """Sliding window rate limiter using Redis sorted sets."""
    
    def __init__(
        self,
        cache: AsyncRedisCache,
        requests_per_window: int = 100,
        window_seconds: int = 60,
        key_prefix: str = "ratelimit",
    ):
        self.cache = cache
        self.requests_per_window = requests_per_window
        self.window_seconds = window_seconds
        self.key_prefix = key_prefix
    
    async def is_allowed(self, identifier: str) -> Tuple[bool, int, int]:
        """
        Check if request is allowed.
        Returns: (allowed, remaining, retry_after_seconds)
        """
        if not self.cache.is_connected:
            return True, self.requests_per_window, 0
        
        now = time.time()
        window_start = now - self.window_seconds
        key = f"{self.key_prefix}:{identifier}"
        
        try:
            await self.cache.zremrangebyscore(key, 0, window_start)
            count = await self.cache.zcard(key)
            
            if count >= self.requests_per_window:
                return False, 0, self.window_seconds
            
            request_id = f"{now}:{secrets.token_hex(4)}"
            await self.cache.zadd(key, {request_id: now})
            await self.cache.expire(key, self.window_seconds + 1)
            
            remaining = self.requests_per_window - count - 1
            return True, remaining, 0
            
        except Exception:
            return True, self.requests_per_window, 0

# ============================================================================
# CIRCUIT BREAKER
# ============================================================================

class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

class CircuitBreaker:
    """Circuit breaker for fault tolerance."""
    
    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        success_threshold: int = 3,
        timeout_seconds: int = 30,
        logger: Optional[StructuredLogger] = None,
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.success_threshold = success_threshold
        self.timeout_seconds = timeout_seconds
        self.logger = logger or StructuredLogger.get_logger("circuit_breaker")
        
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[float] = None
        self._lock = asyncio.Lock()
    
    @property
    def state(self) -> CircuitState:
        return self._state
    
    @property
    def is_closed(self) -> bool:
        return self._state == CircuitState.CLOSED
    
    async def call(self, func: Callable[..., Awaitable[T]], *args, **kwargs) -> T:
        async with self._lock:
            if self._state == CircuitState.OPEN:
                if self._should_attempt_reset():
                    self._state = CircuitState.HALF_OPEN
                    self._success_count = 0
                    self.logger.info(f"Circuit '{self.name}' entering half-open state")
                else:
                    raise ServiceUnavailableError(self.name, "Circuit breaker open")
        
        try:
            result = await func(*args, **kwargs)
            await self._on_success()
            return result
        except Exception as e:
            await self._on_failure()
            raise
    
    def _should_attempt_reset(self) -> bool:
        if self._last_failure_time is None:
            return True
        return time.time() - self._last_failure_time >= self.timeout_seconds
    
    async def _on_success(self) -> None:
        async with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                if self._success_count >= self.success_threshold:
                    self._state = CircuitState.CLOSED
                    self._failure_count = 0
                    self.logger.info(f"Circuit '{self.name}' closed")
            elif self._state == CircuitState.CLOSED:
                self._failure_count = max(0, self._failure_count - 1)
    
    async def _on_failure(self) -> None:
        async with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.time()
            
            if self._state == CircuitState.HALF_OPEN:
                self._state = CircuitState.OPEN
                self.logger.warning(f"Circuit '{self.name}' opened (half-open failure)")
            elif self._failure_count >= self.failure_threshold:
                self._state = CircuitState.OPEN
                self.logger.warning(f"Circuit '{self.name}' opened (threshold reached)")
    
    def get_status(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "state": self._state.value,
            "failure_count": self._failure_count,
            "success_count": self._success_count,
            "threshold": self.failure_threshold,
        }

# ============================================================================
# HTTP CLIENT
# ============================================================================

class AsyncHTTPClient:
    """Production-grade async HTTP client with circuit breaker."""
    
    def __init__(self, logger: Optional[StructuredLogger] = None):
        self.logger = logger or StructuredLogger.get_logger("http_client")
        self._session = None
        self._circuit_breakers: Dict[str, CircuitBreaker] = {}
    
    async def connect(self, timeout: float = 30.0) -> None:
        if self._session is not None:
            return
        
        import aiohttp
        
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=timeout, connect=5),
            connector=aiohttp.TCPConnector(limit=100, limit_per_host=30),
        )
        self.logger.info("HTTP client connected")
    
    async def disconnect(self) -> None:
        if self._session:
            await self._session.close()
            self._session = None
            self.logger.info("HTTP client disconnected")
    
    def _get_circuit_breaker(self, service: str) -> CircuitBreaker:
        if service not in self._circuit_breakers:
            self._circuit_breakers[service] = CircuitBreaker(service, logger=self.logger)
        return self._circuit_breakers[service]
    
    async def request(
        self,
        method: str,
        url: str,
        service_name: str,
        headers: Optional[Dict[str, str]] = None,
        json_data: Optional[Dict] = None,
        params: Optional[Dict] = None,
        timeout: Optional[float] = None,
    ) -> Tuple[int, Dict[str, Any]]:
        if not self._session:
            raise ServiceUnavailableError("http_client", "Not connected")
        
        import aiohttp
        
        circuit = self._get_circuit_breaker(service_name)
        
        async def _make_request():
            req_timeout = aiohttp.ClientTimeout(total=timeout) if timeout else None
            async with self._session.request(
                method, url, headers=headers, json=json_data, params=params, timeout=req_timeout
            ) as response:
                try:
                    body = await response.json()
                except Exception:
                    body = {"message": await response.text()}
                
                if response.status >= 500:
                    raise ServiceUnavailableError(service_name, f"HTTP {response.status}")
                
                return response.status, body
        
        return await circuit.call(_make_request)
    
    async def get(self, url: str, service: str, **kwargs) -> Tuple[int, Dict]:
        return await self.request("GET", url, service, **kwargs)
    
    async def post(self, url: str, service: str, **kwargs) -> Tuple[int, Dict]:
        return await self.request("POST", url, service, **kwargs)
    
    async def put(self, url: str, service: str, **kwargs) -> Tuple[int, Dict]:
        return await self.request("PUT", url, service, **kwargs)
    
    async def delete(self, url: str, service: str, **kwargs) -> Tuple[int, Dict]:
        return await self.request("DELETE", url, service, **kwargs)

# ============================================================================
# UTILITIES
# ============================================================================

def generate_id() -> str:
    """Generate a unique identifier."""
    return uuid.uuid4().hex

def generate_token(length: int = 32) -> str:
    """Generate a secure token."""
    return secrets.token_urlsafe(length)

def hash_value(value: str, algorithm: str = "sha256") -> str:
    """Hash a value securely."""
    return hashlib.new(algorithm, value.encode()).hexdigest()

def utc_now() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)

def parse_datetime(value: str) -> datetime:
    """Parse ISO format datetime string."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))

def to_decimal(value: Any, precision: int = 4) -> Decimal:
    """Convert value to Decimal with precision."""
    return Decimal(str(value)).quantize(Decimal(10) ** -precision)

def sanitize_string(value: str, max_length: int = 1000) -> str:
    """Sanitize string input."""
    if not value:
        return ""
    value = value.strip()
    value = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', value)
    return value[:max_length]

def validate_uuid(value: str) -> bool:
    """Validate UUID format."""
    try:
        uuid.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False

def validate_email(value: str) -> bool:
    """Validate email format."""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, value))

class Timer:
    """Context manager for timing operations."""
    
    def __init__(self):
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None
    
    def __enter__(self) -> "Timer":
        self.start_time = time.perf_counter()
        return self
    
    def __exit__(self, *args) -> None:
        self.end_time = time.perf_counter()
    
    @property
    def elapsed_ms(self) -> float:
        if self.start_time is None or self.end_time is None:
            return 0.0
        return (self.end_time - self.start_time) * 1000
    
    @property
    def elapsed_seconds(self) -> float:
        return self.elapsed_ms / 1000

# ============================================================================
# EXPORTS
# ============================================================================

__all__ = [
    # Exceptions
    "BaseServiceException",
    "ValidationError",
    "AuthenticationError",
    "AuthorizationError",
    "NotFoundError",
    "ConflictError",
    "RateLimitError",
    "ServiceUnavailableError",
    "DatabaseError",
    "ErrorCode",
    
    # Configuration
    "Environment",
    "DatabaseConfig",
    "RedisConfig",
    "ServiceConfig",
    
    # Logging
    "StructuredLogger",
    
    # Database & Cache
    "AsyncDatabasePool",
    "AsyncRedisCache",
    
    # Resilience
    "SlidingWindowRateLimiter",
    "CircuitBreaker",
    "CircuitState",
    
    # HTTP
    "AsyncHTTPClient",
    
    # Utilities
    "generate_id",
    "generate_token",
    "hash_value",
    "utc_now",
    "parse_datetime",
    "to_decimal",
    "sanitize_string",
    "validate_uuid",
    "validate_email",
    "Timer",
]
