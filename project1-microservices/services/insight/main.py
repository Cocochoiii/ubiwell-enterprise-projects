"""
UbiWell Enterprise Insight Service v2.0
AI-powered health insights with rule-based and ML-driven recommendations.
"""

from __future__ import annotations
import asyncio
import json
import os
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from shared.core import (
        StructuredLogger, ServiceConfig, AsyncDatabasePool, AsyncRedisCache,
        NotFoundError, utc_now
    )
except ImportError:
    pass

try:
    from fastapi import FastAPI, HTTPException, Query
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel, Field
except ImportError as e:
    print(f"Missing: {e}")
    sys.exit(1)

# ============================================================================
# CONFIGURATION
# ============================================================================

class Config:
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8003"))
    db_host = os.getenv("DB_HOST", "localhost")
    db_port = int(os.getenv("DB_PORT", "5432"))
    db_name = os.getenv("DB_NAME", "ubiwell_insights")
    db_user = os.getenv("DB_USER", "postgres")
    db_password = os.getenv("DB_PASSWORD", "")
    redis_host = os.getenv("REDIS_HOST", "localhost")
    redis_port = int(os.getenv("REDIS_PORT", "6379"))
    health_service_url = os.getenv("HEALTH_SERVICE_URL", "http://localhost:8002")

config = Config()

# ============================================================================
# ENUMS & MODELS
# ============================================================================

class InsightType(str, Enum):
    RULE_BASED = "rule_based"
    ANOMALY = "anomaly"
    TREND = "trend"
    RECOMMENDATION = "recommendation"
    REMINDER = "reminder"

class InsightSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"

class Insight(BaseModel):
    id: str
    user_id: str
    type: InsightType
    severity: InsightSeverity
    title: str
    message: str
    vital_type: Optional[str] = None
    vital_value: Optional[float] = None
    is_read: bool = False
    created_at: datetime

class InsightCreate(BaseModel):
    user_id: str
    type: InsightType = InsightType.RULE_BASED
    severity: InsightSeverity = InsightSeverity.INFO
    title: str
    message: str
    vital_type: Optional[str] = None
    vital_value: Optional[float] = None
    metadata: Optional[Dict] = None

# ============================================================================
# INSIGHT RULES
# ============================================================================

INSIGHT_RULES = {
    "heart_rate": [
        {"condition": lambda v: v > 100, "severity": "warning", "title": "Elevated Heart Rate", 
         "message": "Your heart rate is elevated at {value} bpm. Consider resting."},
        {"condition": lambda v: v > 150, "severity": "critical", "title": "Very High Heart Rate",
         "message": "Your heart rate of {value} bpm is very high. Please seek medical attention if symptoms persist."},
        {"condition": lambda v: v < 50, "severity": "warning", "title": "Low Heart Rate",
         "message": "Your heart rate is low at {value} bpm. This may be normal if you're athletic."},
    ],
    "blood_pressure_systolic": [
        {"condition": lambda v: v > 140, "severity": "warning", "title": "Elevated Blood Pressure",
         "message": "Your systolic blood pressure of {value} mmHg is elevated."},
        {"condition": lambda v: v > 180, "severity": "critical", "title": "Hypertensive Crisis",
         "message": "Systolic BP of {value} mmHg indicates a hypertensive crisis. Seek immediate care."},
    ],
    "oxygen_saturation": [
        {"condition": lambda v: v < 95, "severity": "warning", "title": "Low Oxygen Saturation",
         "message": "Your oxygen saturation of {value}% is below normal."},
        {"condition": lambda v: v < 90, "severity": "critical", "title": "Critical Oxygen Level",
         "message": "Oxygen saturation of {value}% is critically low. Seek immediate medical attention."},
    ],
    "glucose": [
        {"condition": lambda v: v < 70, "severity": "warning", "title": "Low Blood Sugar",
         "message": "Your blood glucose of {value} mg/dL is low. Consider eating something."},
        {"condition": lambda v: v > 180, "severity": "warning", "title": "High Blood Sugar",
         "message": "Your blood glucose of {value} mg/dL is elevated."},
        {"condition": lambda v: v > 250, "severity": "critical", "title": "Very High Blood Sugar",
         "message": "Blood glucose of {value} mg/dL is very high. Check ketones and consult your doctor."},
    ],
    "temperature": [
        {"condition": lambda v: v > 100.4, "severity": "warning", "title": "Fever Detected",
         "message": "Your temperature of {value}°F indicates a fever."},
        {"condition": lambda v: v > 103, "severity": "critical", "title": "High Fever",
         "message": "Temperature of {value}°F is a high fever. Seek medical attention."},
    ],
}

# ============================================================================
# SERVICE
# ============================================================================

class InsightService:
    """Insight generation and management service."""
    
    def __init__(self):
        self._insights: Dict[str, Dict] = {}  # In-memory storage for demo
    
    async def create_insight(self, data: InsightCreate) -> Dict:
        """Create a new insight."""
        insight_id = str(uuid.uuid4())
        insight = {
            "id": insight_id,
            "user_id": data.user_id,
            "type": data.type.value,
            "severity": data.severity.value,
            "title": data.title,
            "message": data.message,
            "vital_type": data.vital_type,
            "vital_value": data.vital_value,
            "is_read": False,
            "read_at": None,
            "metadata": data.metadata or {},
            "created_at": utc_now().isoformat(),
        }
        self._insights[insight_id] = insight
        return insight
    
    async def get_insight(self, insight_id: str, user_id: str) -> Optional[Dict]:
        """Get insight by ID."""
        insight = self._insights.get(insight_id)
        if insight and insight["user_id"] == user_id:
            return insight
        return None
    
    async def get_insights(
        self, user_id: str, severity: Optional[str] = None,
        unread_only: bool = False, limit: int = 50, offset: int = 0
    ) -> Tuple[List[Dict], int]:
        """Get user insights with filtering."""
        insights = [i for i in self._insights.values() if i["user_id"] == user_id]
        
        if severity:
            insights = [i for i in insights if i["severity"] == severity]
        if unread_only:
            insights = [i for i in insights if not i["is_read"]]
        
        insights.sort(key=lambda x: x["created_at"], reverse=True)
        total = len(insights)
        
        return insights[offset:offset + limit], total
    
    async def mark_read(self, insight_id: str, user_id: str) -> Optional[Dict]:
        """Mark insight as read."""
        insight = self._insights.get(insight_id)
        if insight and insight["user_id"] == user_id:
            insight["is_read"] = True
            insight["read_at"] = utc_now().isoformat()
            return insight
        return None
    
    async def generate_from_vital(self, user_id: str, vital_type: str, value: float) -> List[Dict]:
        """Generate insights from vital reading."""
        rules = INSIGHT_RULES.get(vital_type, [])
        generated = []
        
        for rule in rules:
            try:
                if rule["condition"](value):
                    insight = await self.create_insight(InsightCreate(
                        user_id=user_id,
                        type=InsightType.RULE_BASED,
                        severity=InsightSeverity(rule["severity"]),
                        title=rule["title"],
                        message=rule["message"].format(value=value),
                        vital_type=vital_type,
                        vital_value=value,
                    ))
                    generated.append(insight)
            except Exception:
                pass
        
        return generated
    
    async def get_unread_count(self, user_id: str) -> int:
        """Get unread insight count."""
        return sum(1 for i in self._insights.values() 
                   if i["user_id"] == user_id and not i["is_read"])

# ============================================================================
# APPLICATION
# ============================================================================

insight_service = InsightService()

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting Insight Service")
    yield
    print("Stopping Insight Service")

app = FastAPI(title="UbiWell Insight Service", version="2.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.get("/health")
async def health():
    return {"status": "healthy", "service": "insight-service", "version": "2.0.0"}

@app.post("/insights", status_code=201)
async def create_insight(data: InsightCreate):
    insight = await insight_service.create_insight(data)
    return {"success": True, "data": insight}

@app.get("/insights")
async def get_insights(
    user_id: str = Query(...),
    severity: Optional[str] = Query(None),
    unread_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0)
):
    insights, total = await insight_service.get_insights(user_id, severity, unread_only, limit, offset)
    return {"success": True, "data": {"items": insights, "total": total, "limit": limit, "offset": offset}}

@app.get("/insights/{insight_id}")
async def get_insight(insight_id: str, user_id: str = Query(...)):
    insight = await insight_service.get_insight(insight_id, user_id)
    if not insight:
        raise HTTPException(status_code=404, detail="Insight not found")
    return {"success": True, "data": insight}

@app.put("/insights/{insight_id}/read")
async def mark_read(insight_id: str, user_id: str = Query(...)):
    insight = await insight_service.mark_read(insight_id, user_id)
    if not insight:
        raise HTTPException(status_code=404, detail="Insight not found")
    return {"success": True, "data": insight}

@app.post("/insights/generate")
async def generate_insights(user_id: str = Query(...), vital_type: str = Query(...), value: float = Query(...)):
    insights = await insight_service.generate_from_vital(user_id, vital_type, value)
    return {"success": True, "data": insights}

@app.get("/insights/count")
async def get_unread_count(user_id: str = Query(...)):
    count = await insight_service.get_unread_count(user_id)
    return {"success": True, "data": {"unread_count": count}}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.host, port=config.port)
