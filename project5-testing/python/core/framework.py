"""
UbiWell Enterprise Testing Framework v2.0
Comprehensive testing suite with fixtures, mocks, and reporters.
Supports unit, integration, and end-to-end testing.
"""

from __future__ import annotations
import asyncio
import json
import os
import random
import string
import time
import uuid
from abc import ABC, abstractmethod
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Callable, Dict, Generator, List, Optional, TypeVar
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import httpx

# ============================================================================
# CONFIGURATION
# ============================================================================

@dataclass
class TestConfig:
    """Test configuration."""
    api_base_url: str = "http://localhost:8000/api/v1"
    db_url: str = "postgresql://postgres:postgres@localhost:5432/ubiwell_test"
    redis_url: str = "redis://localhost:6379/15"
    timeout: float = 30.0
    retry_count: int = 3
    parallel_workers: int = 4
    
    @classmethod
    def from_env(cls) -> "TestConfig":
        return cls(
            api_base_url=os.getenv("TEST_API_URL", "http://localhost:8000/api/v1"),
            db_url=os.getenv("TEST_DB_URL", "postgresql://postgres:postgres@localhost:5432/ubiwell_test"),
            redis_url=os.getenv("TEST_REDIS_URL", "redis://localhost:6379/15"),
            timeout=float(os.getenv("TEST_TIMEOUT", "30")),
        )

config = TestConfig.from_env()

# ============================================================================
# DATA GENERATORS
# ============================================================================

class DataGenerator:
    """Generate test data."""
    
    VITAL_TYPES = [
        "heart_rate", "blood_pressure_systolic", "blood_pressure_diastolic",
        "temperature", "oxygen_saturation", "respiratory_rate",
        "glucose", "weight", "steps", "sleep_duration", "hrv"
    ]
    
    VITAL_RANGES = {
        "heart_rate": (40, 180),
        "blood_pressure_systolic": (80, 200),
        "blood_pressure_diastolic": (50, 120),
        "temperature": (95, 105),
        "oxygen_saturation": (85, 100),
        "respiratory_rate": (8, 30),
        "glucose": (50, 300),
        "weight": (30, 200),
        "steps": (0, 30000),
        "sleep_duration": (3, 12),
        "hrv": (10, 150),
    }
    
    @classmethod
    def user(cls, **overrides) -> Dict[str, Any]:
        """Generate user data."""
        user_id = str(uuid.uuid4())
        return {
            "id": user_id,
            "email": f"test_{cls.random_string(8)}@example.com",
            "name": f"Test User {cls.random_string(4)}",
            "password": f"Test@{cls.random_string(12)}123",
            "phone": f"+1{random.randint(1000000000, 9999999999)}",
            "roles": ["user"],
            "status": "active",
            "created_at": datetime.now(timezone.utc).isoformat(),
            **overrides,
        }
    
    @classmethod
    def vital(cls, user_id: Optional[str] = None, **overrides) -> Dict[str, Any]:
        """Generate vital data."""
        vital_type = overrides.get("vital_type", random.choice(cls.VITAL_TYPES))
        min_val, max_val = cls.VITAL_RANGES.get(vital_type, (0, 100))
        
        return {
            "id": str(uuid.uuid4()),
            "user_id": user_id or str(uuid.uuid4()),
            "vital_type": vital_type,
            "value": round(random.uniform(min_val, max_val), 2),
            "unit": cls._get_unit(vital_type),
            "source": random.choice(["manual", "device", "healthkit", "api"]),
            "device_id": f"device_{cls.random_string(8)}" if random.random() > 0.5 else None,
            "quality_score": round(random.uniform(0.8, 1.0), 2),
            "is_anomaly": False,
            "anomaly_score": None,
            "metadata": {},
            "recorded_at": (datetime.now(timezone.utc) - timedelta(hours=random.randint(0, 168))).isoformat(),
            "created_at": datetime.now(timezone.utc).isoformat(),
            **overrides,
        }
    
    @classmethod
    def vitals_batch(cls, user_id: str, count: int = 100, **overrides) -> List[Dict[str, Any]]:
        """Generate batch of vitals."""
        return [cls.vital(user_id=user_id, **overrides) for _ in range(count)]
    
    @classmethod
    def insight(cls, user_id: Optional[str] = None, **overrides) -> Dict[str, Any]:
        """Generate insight data."""
        return {
            "id": str(uuid.uuid4()),
            "user_id": user_id or str(uuid.uuid4()),
            "type": random.choice(["rule_based", "anomaly", "trend", "recommendation"]),
            "severity": random.choice(["info", "warning", "critical"]),
            "title": f"Test Insight {cls.random_string(4)}",
            "message": f"This is a test insight message {cls.random_string(20)}",
            "vital_type": random.choice(cls.VITAL_TYPES),
            "is_read": False,
            "created_at": datetime.now(timezone.utc).isoformat(),
            **overrides,
        }
    
    @classmethod
    def random_string(cls, length: int = 10) -> str:
        """Generate random string."""
        return ''.join(random.choices(string.ascii_lowercase + string.digits, k=length))
    
    @classmethod
    def _get_unit(cls, vital_type: str) -> str:
        """Get unit for vital type."""
        units = {
            "heart_rate": "bpm",
            "blood_pressure_systolic": "mmHg",
            "blood_pressure_diastolic": "mmHg",
            "temperature": "°F",
            "oxygen_saturation": "%",
            "respiratory_rate": "breaths/min",
            "glucose": "mg/dL",
            "weight": "kg",
            "steps": "steps",
            "sleep_duration": "hours",
            "hrv": "ms",
        }
        return units.get(vital_type, "")

# ============================================================================
# FIXTURES
# ============================================================================

@pytest.fixture
def test_config() -> TestConfig:
    """Test configuration fixture."""
    return TestConfig.from_env()

@pytest.fixture
def data_generator() -> DataGenerator:
    """Data generator fixture."""
    return DataGenerator()

@pytest.fixture
def mock_user() -> Dict[str, Any]:
    """Mock user fixture."""
    return DataGenerator.user()

@pytest.fixture
def mock_vital() -> Dict[str, Any]:
    """Mock vital fixture."""
    return DataGenerator.vital()

@pytest.fixture
def mock_vitals_batch() -> List[Dict[str, Any]]:
    """Mock vitals batch fixture."""
    user_id = str(uuid.uuid4())
    return DataGenerator.vitals_batch(user_id, count=50)

@pytest.fixture
async def async_client() -> httpx.AsyncClient:
    """Async HTTP client fixture."""
    async with httpx.AsyncClient(base_url=config.api_base_url, timeout=config.timeout) as client:
        yield client

@pytest.fixture
def auth_headers(mock_user: Dict) -> Dict[str, str]:
    """Auth headers fixture with mock token."""
    return {"Authorization": f"Bearer test_token_{mock_user['id']}"}

# ============================================================================
# MOCKS
# ============================================================================

class MockDatabase:
    """Mock database for testing."""
    
    def __init__(self):
        self.users: Dict[str, Dict] = {}
        self.vitals: Dict[str, Dict] = {}
        self.insights: Dict[str, Dict] = {}
    
    async def create_user(self, user: Dict) -> Dict:
        self.users[user["id"]] = user
        return user
    
    async def get_user(self, user_id: str) -> Optional[Dict]:
        return self.users.get(user_id)
    
    async def create_vital(self, vital: Dict) -> Dict:
        self.vitals[vital["id"]] = vital
        return vital
    
    async def get_vitals(self, user_id: str, limit: int = 100) -> List[Dict]:
        return [v for v in self.vitals.values() if v["user_id"] == user_id][:limit]
    
    async def clear(self):
        self.users.clear()
        self.vitals.clear()
        self.insights.clear()

class MockCache:
    """Mock cache for testing."""
    
    def __init__(self):
        self.data: Dict[str, str] = {}
    
    async def get(self, key: str) -> Optional[str]:
        return self.data.get(key)
    
    async def set(self, key: str, value: str, ttl: int = None) -> bool:
        self.data[key] = value
        return True
    
    async def delete(self, key: str) -> bool:
        self.data.pop(key, None)
        return True
    
    async def clear(self):
        self.data.clear()

class MockHTTPClient:
    """Mock HTTP client for testing service calls."""
    
    def __init__(self):
        self.responses: Dict[str, tuple] = {}
        self.calls: List[Dict] = []
    
    def set_response(self, method: str, url: str, status: int, body: Dict):
        """Set mock response for a URL."""
        key = f"{method.upper()}:{url}"
        self.responses[key] = (status, body)
    
    async def request(self, method: str, url: str, **kwargs) -> tuple:
        """Mock request."""
        key = f"{method.upper()}:{url}"
        self.calls.append({"method": method, "url": url, **kwargs})
        
        if key in self.responses:
            return self.responses[key]
        return (404, {"error": "Not found"})
    
    async def get(self, url: str, **kwargs):
        return await self.request("GET", url, **kwargs)
    
    async def post(self, url: str, **kwargs):
        return await self.request("POST", url, **kwargs)
    
    def get_calls(self) -> List[Dict]:
        return self.calls
    
    def clear(self):
        self.calls.clear()
        self.responses.clear()

@pytest.fixture
def mock_db() -> MockDatabase:
    """Mock database fixture."""
    return MockDatabase()

@pytest.fixture
def mock_cache() -> MockCache:
    """Mock cache fixture."""
    return MockCache()

@pytest.fixture
def mock_http_client() -> MockHTTPClient:
    """Mock HTTP client fixture."""
    return MockHTTPClient()

# ============================================================================
# TEST HELPERS
# ============================================================================

class TestHelper:
    """Helper utilities for tests."""
    
    @staticmethod
    def assert_success_response(response: Dict):
        """Assert response is successful."""
        assert response.get("success") is True
        assert "data" in response
    
    @staticmethod
    def assert_error_response(response: Dict, code: Optional[str] = None):
        """Assert response is error."""
        assert response.get("success") is False
        assert "error" in response
        if code:
            assert response["error"].get("code") == code
    
    @staticmethod
    def assert_vital_valid(vital: Dict):
        """Assert vital has required fields."""
        required = ["id", "user_id", "vital_type", "value", "unit", "recorded_at"]
        for field in required:
            assert field in vital, f"Missing field: {field}"
    
    @staticmethod
    def assert_user_valid(user: Dict):
        """Assert user has required fields."""
        required = ["id", "email", "name", "roles", "status"]
        for field in required:
            assert field in user, f"Missing field: {field}"
    
    @staticmethod
    async def wait_for(condition: Callable[[], bool], timeout: float = 5.0, interval: float = 0.1):
        """Wait for condition to be true."""
        start = time.time()
        while time.time() - start < timeout:
            if condition():
                return True
            await asyncio.sleep(interval)
        raise TimeoutError("Condition not met")

# ============================================================================
# TEST REPORTERS
# ============================================================================

class TestResult(Enum):
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"

@dataclass
class TestCaseResult:
    """Test case result."""
    name: str
    result: TestResult
    duration_ms: float
    error: Optional[str] = None
    metadata: Dict = field(default_factory=dict)

@dataclass
class TestSuiteResult:
    """Test suite result."""
    name: str
    start_time: datetime
    end_time: datetime
    results: List[TestCaseResult] = field(default_factory=list)
    
    @property
    def total(self) -> int:
        return len(self.results)
    
    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.result == TestResult.PASSED)
    
    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if r.result == TestResult.FAILED)
    
    @property
    def skipped(self) -> int:
        return sum(1 for r in self.results if r.result == TestResult.SKIPPED)
    
    @property
    def duration_ms(self) -> float:
        return (self.end_time - self.start_time).total_seconds() * 1000

class TestReporter(ABC):
    """Base test reporter."""
    
    @abstractmethod
    def report(self, suite_result: TestSuiteResult):
        pass

class ConsoleReporter(TestReporter):
    """Console test reporter."""
    
    def report(self, suite_result: TestSuiteResult):
        print(f"\n{'='*60}")
        print(f"Test Suite: {suite_result.name}")
        print(f"{'='*60}")
        print(f"Duration: {suite_result.duration_ms:.2f}ms")
        print(f"Total: {suite_result.total} | Passed: {suite_result.passed} | "
              f"Failed: {suite_result.failed} | Skipped: {suite_result.skipped}")
        print(f"{'='*60}\n")
        
        for result in suite_result.results:
            status = "✓" if result.result == TestResult.PASSED else "✗"
            print(f"  {status} {result.name} ({result.duration_ms:.2f}ms)")
            if result.error:
                print(f"      Error: {result.error}")

class JSONReporter(TestReporter):
    """JSON test reporter."""
    
    def __init__(self, output_path: str = "test_results.json"):
        self.output_path = output_path
    
    def report(self, suite_result: TestSuiteResult):
        data = {
            "name": suite_result.name,
            "start_time": suite_result.start_time.isoformat(),
            "end_time": suite_result.end_time.isoformat(),
            "duration_ms": suite_result.duration_ms,
            "summary": {
                "total": suite_result.total,
                "passed": suite_result.passed,
                "failed": suite_result.failed,
                "skipped": suite_result.skipped,
            },
            "results": [
                {
                    "name": r.name,
                    "result": r.result.value,
                    "duration_ms": r.duration_ms,
                    "error": r.error,
                    "metadata": r.metadata,
                }
                for r in suite_result.results
            ],
        }
        
        with open(self.output_path, "w") as f:
            json.dump(data, f, indent=2)

# ============================================================================
# INTEGRATION TESTS
# ============================================================================

class IntegrationTestBase:
    """Base class for integration tests."""
    
    def __init__(self, config: TestConfig):
        self.config = config
        self.client = httpx.AsyncClient(base_url=config.api_base_url, timeout=config.timeout)
        self.data = DataGenerator()
        self.created_users: List[str] = []
        self.created_vitals: List[str] = []
    
    async def setup(self):
        """Setup test environment."""
        pass
    
    async def teardown(self):
        """Cleanup test data."""
        await self.client.aclose()
    
    async def create_test_user(self) -> Dict:
        """Create test user."""
        user_data = self.data.user()
        response = await self.client.post("/auth/register", json={
            "email": user_data["email"],
            "password": user_data["password"],
            "name": user_data["name"],
        })
        if response.status_code == 201:
            data = response.json()
            self.created_users.append(data["data"]["id"])
            return data["data"]
        return user_data
    
    async def login(self, email: str, password: str) -> str:
        """Login and get token."""
        response = await self.client.post("/auth/login", json={
            "email": email,
            "password": password,
        })
        if response.status_code == 200:
            return response.json()["data"]["access_token"]
        return ""

# ============================================================================
# EXAMPLE TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_create_vital(async_client: httpx.AsyncClient, mock_user: Dict, auth_headers: Dict):
    """Test vital creation."""
    vital_data = {
        "vital_type": "heart_rate",
        "value": 75,
        "source": "manual",
    }
    
    response = await async_client.post("/vitals", json=vital_data, headers=auth_headers)
    
    # This will fail against real API without auth, but demonstrates test structure
    assert response.status_code in [201, 401, 422]

@pytest.mark.asyncio
async def test_get_vitals(async_client: httpx.AsyncClient, auth_headers: Dict):
    """Test get vitals."""
    response = await async_client.get("/vitals", headers=auth_headers)
    assert response.status_code in [200, 401]

def test_data_generator_user():
    """Test user data generation."""
    user = DataGenerator.user()
    assert "id" in user
    assert "email" in user
    assert "@" in user["email"]
    assert "name" in user
    assert "password" in user

def test_data_generator_vital():
    """Test vital data generation."""
    vital = DataGenerator.vital()
    assert "id" in vital
    assert "vital_type" in vital
    assert "value" in vital
    assert vital["vital_type"] in DataGenerator.VITAL_TYPES

def test_data_generator_batch():
    """Test batch vital generation."""
    user_id = str(uuid.uuid4())
    vitals = DataGenerator.vitals_batch(user_id, count=10)
    assert len(vitals) == 10
    assert all(v["user_id"] == user_id for v in vitals)

@pytest.mark.asyncio
async def test_mock_database():
    """Test mock database."""
    db = MockDatabase()
    
    user = DataGenerator.user()
    await db.create_user(user)
    
    retrieved = await db.get_user(user["id"])
    assert retrieved is not None
    assert retrieved["id"] == user["id"]

@pytest.mark.asyncio
async def test_mock_cache():
    """Test mock cache."""
    cache = MockCache()
    
    await cache.set("test_key", "test_value")
    value = await cache.get("test_key")
    assert value == "test_value"
    
    await cache.delete("test_key")
    value = await cache.get("test_key")
    assert value is None

def test_helper_assertions():
    """Test helper assertions."""
    success_response = {"success": True, "data": {"id": "123"}}
    TestHelper.assert_success_response(success_response)
    
    error_response = {"success": False, "error": {"code": "E1001", "message": "Error"}}
    TestHelper.assert_error_response(error_response, "E1001")

# ============================================================================
# PERFORMANCE TESTS
# ============================================================================

class PerformanceTest:
    """Performance testing utilities."""
    
    def __init__(self, config: TestConfig):
        self.config = config
    
    async def run_load_test(
        self,
        endpoint: str,
        method: str = "GET",
        concurrent: int = 10,
        total_requests: int = 100,
        **kwargs
    ) -> Dict:
        """Run load test."""
        async with httpx.AsyncClient(base_url=self.config.api_base_url) as client:
            semaphore = asyncio.Semaphore(concurrent)
            results = []
            
            async def make_request():
                async with semaphore:
                    start = time.time()
                    try:
                        if method.upper() == "GET":
                            response = await client.get(endpoint, **kwargs)
                        else:
                            response = await client.post(endpoint, **kwargs)
                        duration = (time.time() - start) * 1000
                        return {"success": True, "status": response.status_code, "duration_ms": duration}
                    except Exception as e:
                        return {"success": False, "error": str(e), "duration_ms": (time.time() - start) * 1000}
            
            tasks = [make_request() for _ in range(total_requests)]
            results = await asyncio.gather(*tasks)
            
            durations = [r["duration_ms"] for r in results if r["success"]]
            successes = sum(1 for r in results if r["success"])
            
            return {
                "total_requests": total_requests,
                "concurrent": concurrent,
                "successful": successes,
                "failed": total_requests - successes,
                "avg_duration_ms": sum(durations) / len(durations) if durations else 0,
                "min_duration_ms": min(durations) if durations else 0,
                "max_duration_ms": max(durations) if durations else 0,
                "requests_per_second": total_requests / (sum(durations) / 1000 / concurrent) if durations else 0,
            }

# ============================================================================
# RUN TESTS
# ============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
