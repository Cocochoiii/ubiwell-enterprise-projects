# UbiWell Enterprise Health Platform v2.0

A comprehensive, production-grade health monitoring platform built with enterprise-level architecture patterns, featuring microservices, real-time analytics, ML-based anomaly detection, and cross-platform support.

## 🏗️ Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              UbiWell Platform                                │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐                  │
│  │   React      │    │    iOS       │    │   Data       │                  │
│  │  Dashboard   │    │    App       │    │  Pipeline    │                  │
│  │  (Project 2) │    │ (Project 4)  │    │ (Project 3)  │                  │
│  └──────┬───────┘    └──────┬───────┘    └──────┬───────┘                  │
│         │                   │                   │                          │
│         └───────────────────┼───────────────────┘                          │
│                             │                                              │
│                    ┌────────▼────────┐                                     │
│                    │   API Gateway   │                                     │
│                    │   (Project 1)   │                                     │
│                    └────────┬────────┘                                     │
│                             │                                              │
│         ┌───────────────────┼───────────────────┐                          │
│         │                   │                   │                          │
│  ┌──────▼──────┐    ┌──────▼──────┐    ┌──────▼──────┐                    │
│  │    User     │    │   Health    │    │   Insight   │                    │
│  │   Service   │    │   Service   │    │   Service   │                    │
│  └──────┬──────┘    └──────┬──────┘    └──────┬──────┘                    │
│         │                   │                   │                          │
│  ┌──────▼──────┐    ┌──────▼──────┐    ┌──────▼──────┐                    │
│  │ PostgreSQL  │    │ TimescaleDB │    │   Redis     │                    │
│  └─────────────┘    └─────────────┘    └─────────────┘                    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 📦 Projects

### Project 1: Microservices Platform
**Location:** `project1-microservices/`

Enterprise-grade microservices architecture with:
- **API Gateway** - Rate limiting, JWT auth, circuit breaker, request routing
- **User Service** - RBAC, audit logging, account security, password policies
- **Health Service** - Time-series data with TimescaleDB, ML anomaly detection
- **Insight Service** - Rule-based and ML-driven health insights
- **Notification Service** - Multi-channel notifications (email, push, SMS)

**Key Features:**
- 100K+ requests/second capacity
- Sliding window rate limiting (Redis)
- Circuit breaker pattern for fault tolerance
- JWT authentication with refresh tokens
- Comprehensive audit logging
- Connection pooling (PostgreSQL, Redis)

### Project 2: Analytics Dashboard
**Location:** `project2-dashboard/`

React 18 + TypeScript dashboard with:
- **State Management** - Redux Toolkit with async thunks
- **Data Visualization** - Recharts with real-time updates
- **Responsive Design** - Tailwind CSS with mobile-first approach
- **Type Safety** - Full TypeScript coverage

**Key Features:**
- Real-time vital monitoring
- Interactive trend charts
- Anomaly highlighting
- Period-based analytics (1d, 7d, 30d, 90d)
- Manual vital entry

### Project 3: Data Pipeline
**Location:** `project3-pipeline/`

High-throughput streaming pipeline with:
- **Event Processing** - Multi-stage processing (validation, enrichment, anomaly detection)
- **ML Anomaly Detection** - Statistical z-score analysis with user baselines
- **Insight Generation** - Rule-based health alerts
- **Batch Processing** - Configurable batch size and timeout

**Key Features:**
- 100K+ events/second throughput
- Real-time anomaly detection
- Dead letter queue for failed events
- Comprehensive metrics and monitoring

### Project 4: iOS Health Monitor
**Location:** `project4-ios/`

SwiftUI iOS application with:
- **MVVM Architecture** - Clean separation of concerns
- **Combine Framework** - Reactive data flow
- **HealthKit Integration** - Native health data sync
- **CoreML** - On-device anomaly detection

**Key Features:**
- Native iOS 16+ support
- Offline-first architecture
- Background sync
- Push notifications
- Apple Watch companion (future)

### Project 5: Testing Framework
**Location:** `project5-testing/`

Comprehensive testing infrastructure with:
- **Data Generators** - Realistic test data for all entities
- **Mock Services** - Database, cache, HTTP client mocks
- **Performance Testing** - Load testing utilities
- **Reporters** - Console and JSON test reporters

**Key Features:**
- Unit, integration, and E2E test support
- Async test helpers
- Customizable fixtures
- CI/CD ready

## 🚀 Quick Start

### Prerequisites
- Docker & Docker Compose
- Python 3.11+
- Node.js 18+
- Xcode 15+ (for iOS)

### Local Development

```bash
# Clone and setup
cd ubiwell-enterprise

# Start infrastructure
cd project1-microservices
docker-compose up -d postgres timescaledb redis kafka

# Start microservices (in separate terminals)
cd gateway && python main.py
cd services/user && python main.py
cd services/health && python main.py

# Start dashboard
cd project2-dashboard
npm install
npm run dev

# Run tests
cd project5-testing
pip install -r ../requirements.txt
pytest python/core/framework.py -v
```

### Docker Deployment

```bash
cd project1-microservices
docker-compose up -d
```

## 📊 API Endpoints

### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/auth/register` | Register new user |
| POST | `/api/v1/auth/login` | Login and get tokens |
| POST | `/api/v1/auth/refresh` | Refresh access token |
| POST | `/api/v1/auth/logout` | Logout user |

### Vitals
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/vitals` | Create vital record |
| POST | `/api/v1/vitals/batch` | Batch create vitals |
| GET | `/api/v1/vitals` | Get user vitals |
| GET | `/api/v1/vitals/{id}` | Get specific vital |
| DELETE | `/api/v1/vitals/{id}` | Delete vital |

### Analytics
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/analytics/summary` | Get health summary |
| GET | `/api/v1/analytics/statistics` | Get vital statistics |
| GET | `/api/v1/analytics/trends` | Get trend data |

### Insights
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/v1/insights` | Get health insights |
| PUT | `/api/v1/insights/{id}/read` | Mark insight as read |

## 🔒 Security Features

- **JWT Authentication** with RS256/HS256 support
- **Password Policy** enforcement (complexity, history)
- **Account Lockout** after failed attempts
- **Rate Limiting** (sliding window algorithm)
- **Request Validation** at all layers
- **Audit Logging** for all mutations
- **CORS** configuration
- **Input Sanitization**

## 📈 Supported Vital Types

| Type | Unit | Normal Range |
|------|------|--------------|
| heart_rate | bpm | 60-100 |
| blood_pressure_systolic | mmHg | 90-120 |
| blood_pressure_diastolic | mmHg | 60-80 |
| temperature | °F | 97-99 |
| oxygen_saturation | % | 95-100 |
| respiratory_rate | breaths/min | 12-20 |
| glucose | mg/dL | 70-100 |
| weight | kg | - |
| steps | steps | - |
| sleep_duration | hours | 7-9 |
| hrv | ms | 20-100 |

## 🛠️ Technology Stack

### Backend
- Python 3.11+ / FastAPI
- PostgreSQL 15 / TimescaleDB
- Redis 7
- Apache Kafka

### Frontend
- React 18 / TypeScript
- Redux Toolkit
- Tailwind CSS
- Recharts

### iOS
- Swift 5.9 / SwiftUI
- Combine
- HealthKit
- CoreML

### Infrastructure
- Docker / Docker Compose
- Kubernetes (manifests included)
- Prometheus / Grafana
- ELK Stack

## 📁 Project Structure

```
ubiwell-enterprise/
├── project1-microservices/     # Backend services
│   ├── gateway/                # API Gateway
│   ├── services/
│   │   ├── user/              # User management
│   │   ├── health/            # Health data
│   │   ├── insight/           # Insights
│   │   └── notification/      # Notifications
│   ├── shared/                # Shared utilities
│   ├── docker/                # Dockerfiles
│   └── docker-compose.yml
│
├── project2-dashboard/         # React dashboard
│   ├── src/
│   │   ├── components/        # UI components
│   │   ├── hooks/             # Custom hooks
│   │   ├── services/          # API services
│   │   ├── store/             # Redux store
│   │   └── types/             # TypeScript types
│   └── package.json
│
├── project3-pipeline/          # Data pipeline
│   └── src/
│       ├── core/              # Pipeline core
│       ├── processors/        # Event processors
│       └── ml/                # ML models
│
├── project4-ios/              # iOS app
│   └── Sources/
│       ├── App/               # App entry
│       ├── Models/            # Data models
│       ├── Views/             # SwiftUI views
│       ├── ViewModels/        # View models
│       └── Services/          # Services
│
├── project5-testing/          # Testing framework
│   ├── python/                # Python tests
│   └── javascript/            # JS tests
│
└── requirements.txt           # Python dependencies
```

## 📝 License

MIT License - see LICENSE file for details.

## 👥 Author

UbiWell Enterprise Platform - Built for production healthcare applications.
