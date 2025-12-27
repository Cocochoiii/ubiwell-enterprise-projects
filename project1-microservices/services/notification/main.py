"""
UbiWell Enterprise Notification Service v2.0
Multi-channel notification delivery (email, push, SMS).
"""

from __future__ import annotations
import asyncio
import json
import os
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

try:
    from fastapi import FastAPI, HTTPException, Query, BackgroundTasks
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel, Field, EmailStr
except ImportError as e:
    print(f"Missing: {e}")
    sys.exit(1)

# ============================================================================
# CONFIGURATION
# ============================================================================

class Config:
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8004"))
    smtp_host = os.getenv("SMTP_HOST", "smtp.example.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_password = os.getenv("SMTP_PASSWORD", "")
    smtp_from = os.getenv("SMTP_FROM", "noreply@ubiwell.com")

config = Config()

# ============================================================================
# ENUMS & MODELS
# ============================================================================

class NotificationChannel(str, Enum):
    EMAIL = "email"
    PUSH = "push"
    SMS = "sms"
    IN_APP = "in_app"

class NotificationStatus(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    READ = "read"

class NotificationType(str, Enum):
    ALERT = "alert"
    INSIGHT = "insight"
    REMINDER = "reminder"
    SYSTEM = "system"
    MARKETING = "marketing"

class NotificationCreate(BaseModel):
    user_id: str
    type: NotificationType = NotificationType.ALERT
    channel: NotificationChannel = NotificationChannel.IN_APP
    title: str = Field(..., max_length=255)
    body: str
    data: Optional[Dict] = None
    scheduled_at: Optional[datetime] = None

class NotificationPreferences(BaseModel):
    email_enabled: bool = True
    push_enabled: bool = True
    sms_enabled: bool = False
    quiet_hours_start: Optional[str] = None  # HH:MM format
    quiet_hours_end: Optional[str] = None

# ============================================================================
# SERVICE
# ============================================================================

class NotificationService:
    """Notification management and delivery service."""
    
    def __init__(self):
        self._notifications: Dict[str, Dict] = {}
        self._preferences: Dict[str, Dict] = {}
    
    async def create_notification(self, data: NotificationCreate) -> Dict:
        """Create and queue notification."""
        notif_id = str(uuid.uuid4())
        notification = {
            "id": notif_id,
            "user_id": data.user_id,
            "type": data.type.value,
            "channel": data.channel.value,
            "title": data.title,
            "body": data.body,
            "data": data.data or {},
            "status": NotificationStatus.PENDING.value,
            "scheduled_at": data.scheduled_at.isoformat() if data.scheduled_at else None,
            "sent_at": None,
            "delivered_at": None,
            "read_at": None,
            "error_message": None,
            "retry_count": 0,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self._notifications[notif_id] = notification
        return notification
    
    async def send_notification(self, notification_id: str) -> Dict:
        """Send a notification."""
        notif = self._notifications.get(notification_id)
        if not notif:
            raise ValueError("Notification not found")
        
        try:
            channel = notif["channel"]
            
            if channel == NotificationChannel.EMAIL.value:
                await self._send_email(notif)
            elif channel == NotificationChannel.PUSH.value:
                await self._send_push(notif)
            elif channel == NotificationChannel.SMS.value:
                await self._send_sms(notif)
            else:
                pass  # IN_APP doesn't need sending
            
            notif["status"] = NotificationStatus.SENT.value
            notif["sent_at"] = datetime.now(timezone.utc).isoformat()
            
        except Exception as e:
            notif["status"] = NotificationStatus.FAILED.value
            notif["error_message"] = str(e)
            notif["retry_count"] += 1
        
        return notif
    
    async def _send_email(self, notif: Dict):
        """Send email notification."""
        # In production, implement actual email sending
        print(f"Sending email to user {notif['user_id']}: {notif['title']}")
        await asyncio.sleep(0.1)  # Simulate send
    
    async def _send_push(self, notif: Dict):
        """Send push notification."""
        # In production, implement APNS/FCM
        print(f"Sending push to user {notif['user_id']}: {notif['title']}")
        await asyncio.sleep(0.1)
    
    async def _send_sms(self, notif: Dict):
        """Send SMS notification."""
        # In production, implement Twilio/etc
        print(f"Sending SMS to user {notif['user_id']}: {notif['title']}")
        await asyncio.sleep(0.1)
    
    async def get_notification(self, notif_id: str, user_id: str) -> Optional[Dict]:
        """Get notification by ID."""
        notif = self._notifications.get(notif_id)
        if notif and notif["user_id"] == user_id:
            return notif
        return None
    
    async def get_notifications(
        self, user_id: str, channel: Optional[str] = None,
        status: Optional[str] = None, limit: int = 50, offset: int = 0
    ) -> Tuple[List[Dict], int]:
        """Get user notifications."""
        notifs = [n for n in self._notifications.values() if n["user_id"] == user_id]
        
        if channel:
            notifs = [n for n in notifs if n["channel"] == channel]
        if status:
            notifs = [n for n in notifs if n["status"] == status]
        
        notifs.sort(key=lambda x: x["created_at"], reverse=True)
        total = len(notifs)
        
        return notifs[offset:offset + limit], total
    
    async def mark_read(self, notif_id: str, user_id: str) -> Optional[Dict]:
        """Mark notification as read."""
        notif = self._notifications.get(notif_id)
        if notif and notif["user_id"] == user_id:
            notif["status"] = NotificationStatus.READ.value
            notif["read_at"] = datetime.now(timezone.utc).isoformat()
            return notif
        return None
    
    async def get_preferences(self, user_id: str) -> Dict:
        """Get user notification preferences."""
        if user_id not in self._preferences:
            self._preferences[user_id] = {
                "user_id": user_id,
                "email_enabled": True,
                "push_enabled": True,
                "sms_enabled": False,
                "quiet_hours_start": None,
                "quiet_hours_end": None,
                "preferences": {},
            }
        return self._preferences[user_id]
    
    async def update_preferences(self, user_id: str, prefs: NotificationPreferences) -> Dict:
        """Update user notification preferences."""
        self._preferences[user_id] = {
            "user_id": user_id,
            "email_enabled": prefs.email_enabled,
            "push_enabled": prefs.push_enabled,
            "sms_enabled": prefs.sms_enabled,
            "quiet_hours_start": prefs.quiet_hours_start,
            "quiet_hours_end": prefs.quiet_hours_end,
            "preferences": {},
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        return self._preferences[user_id]
    
    async def get_unread_count(self, user_id: str) -> int:
        """Get unread notification count."""
        return sum(1 for n in self._notifications.values()
                   if n["user_id"] == user_id and n["status"] != NotificationStatus.READ.value)

# ============================================================================
# APPLICATION
# ============================================================================

notification_service = NotificationService()

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting Notification Service")
    yield
    print("Stopping Notification Service")

app = FastAPI(title="UbiWell Notification Service", version="2.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.get("/health")
async def health():
    return {"status": "healthy", "service": "notification-service", "version": "2.0.0"}

@app.post("/notifications", status_code=201)
async def create_notification(data: NotificationCreate, background_tasks: BackgroundTasks):
    notif = await notification_service.create_notification(data)
    
    # Send immediately if not scheduled
    if not data.scheduled_at:
        background_tasks.add_task(notification_service.send_notification, notif["id"])
    
    return {"success": True, "data": notif}

@app.get("/notifications")
async def get_notifications(
    user_id: str = Query(...),
    channel: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0)
):
    notifs, total = await notification_service.get_notifications(user_id, channel, status, limit, offset)
    return {"success": True, "data": {"items": notifs, "total": total, "limit": limit, "offset": offset}}

@app.get("/notifications/{notif_id}")
async def get_notification(notif_id: str, user_id: str = Query(...)):
    notif = await notification_service.get_notification(notif_id, user_id)
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"success": True, "data": notif}

@app.put("/notifications/{notif_id}/read")
async def mark_read(notif_id: str, user_id: str = Query(...)):
    notif = await notification_service.mark_read(notif_id, user_id)
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"success": True, "data": notif}

@app.get("/notifications/count")
async def get_unread_count(user_id: str = Query(...)):
    count = await notification_service.get_unread_count(user_id)
    return {"success": True, "data": {"unread_count": count}}

@app.get("/preferences")
async def get_preferences(user_id: str = Query(...)):
    prefs = await notification_service.get_preferences(user_id)
    return {"success": True, "data": prefs}

@app.put("/preferences")
async def update_preferences(user_id: str = Query(...), prefs: NotificationPreferences = None):
    if prefs is None:
        prefs = NotificationPreferences()
    updated = await notification_service.update_preferences(user_id, prefs)
    return {"success": True, "data": updated}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
