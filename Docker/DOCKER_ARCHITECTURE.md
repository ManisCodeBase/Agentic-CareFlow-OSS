# Docker Architecture & Data Flow

## 🏗️ Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                      YOUR LOCAL MACHINE                         │
│                    (Docker Desktop)                             │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              Docker Compose Network                      │   │
│  │          (careflow-network, bridge driver)               │   │
│  │                                                          │   │
│  │  ┌──────────────────────┐  ┌──────────────────────────┐  │   │
│  │  │  PostgreSQL Container│  │   CareFlow API Container │  │   │
│  │  │   (postgres:15)      │  │  (Python 3.11-slim)      │  │   │
│  │  │                      │  │                          │  │   │
│  │  │ Port: 5432 ◄──────── ┼──┼─ DATABASE_URL            │  │   │  
│  │  │ Database: careflow_db   │                          │  │   │
│  │  │ User: postgres       │  │ Port: 8000               │  │   │
│  │  │                      │  │                          │  │   │
│  │  │ Volume:              │  │ Mount: /app (source)     │  │   │
│  │  │  postgres_data       │  │                          │  │   │
│  │  │  (persisted)         │  │ Features:                │  │   │
│  │  │                      │  │  ✓ Auto-reload          │  │    │
│  │  │ Healthcheck: ✓       │  │  ✓ 1 worker (debug)     │  │   │
│  │  └──────────────────────┘  │  ✓ Swagger UI (/docs)    │ │    │
│  │                            └──────────────────────────┘ │    │
│  │                                   ▲                     │    │
│  └───────────────────────────────────┼─────────────────────┘    │
│                                      │                          │
│  ┌───────────────────────────────────┴─────────────────────┐    │
│  │         Your Host Machine Ports                         │    │
│  │  - 5432:5432 (PostgreSQL)                               │    │
│  │  - 8000:8000 (API)                                      │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
        ┌──────────────────────────────────────┐
        │    Your Applications / Browser       │
        │  (Test APIs via curl, Swagger UI)    │
        └──────────────────────────────────────┘
```

---

## 📊 Container Data Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                        CLIENT REQUEST                           │
│                   (e.g., POST /api/v1/analyze)                  │
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           ▼
        ┌──────────────────────────────────────┐
        │      CareFlow API Container          │
        │   (Port 8000, FastAPI + Uvicorn)     │
        │                                      │
        │  1. Receives HTTP request            │
        │  2. Validates with Pydantic          │
        │  3. Creates AgentState               │
        │  4. Runs LangGraph workflow          │
        │  5. Agents process in parallel:      │
        │     - Coder (ICD-10)                 │
        │     - Pharmacist (Rx)                │
        │     - Comms (Email/WhatsApp)         │
        │     - Scheduler (Calendar)           │
        └──────────────────┬───────────────────┘
                           │
        ┌──────────────────┴───────────────────┐
        │    Needs to persist state?           │
        │    (AgentState checkpoint)           │
        └──────────────────┬───────────────────┘
                           │
                           ▼
        ┌──────────────────────────────────────┐
        │      PostgreSQL Container            │
        │    (Port 5432, careflow_db)          │
        │                                      │
        │  Tables (auto-created):              │
        │  - checkpoints (LangGraph state)     │
        │  - checkpoint_writes                 │
        │  - checkpoint_blobs                  │
        └──────────────────┬───────────────────┘
                           │
        ┌──────────────────┴───────────────────┐
        │    Returns state to API              │
        │    (AgentState JSON)                 │
        └──────────────────┬───────────────────┘
                           │
                           ▼
        ┌──────────────────────────────────────┐
        │      API Response to Client          │
        │    (Status + thread_id for polling)  │
        └──────────────────────────────────────┘
```

---

## 🔄 Development vs Production

### Development (`Dockerfile`)
```
┌─────────────────────────────────────────┐
│  Development Dockerfile                 │
├─────────────────────────────────────────┤
│ Base: python:3.11-slim                  │
│                                         │
│ ✓ Includes: build-essential, curl       │
│ ✓ Mounts: source code as volume         │
│ ✓ Auto-reload enabled (watch files)    │
│ ✓ Single worker (easier debugging)     │
│ ✓ Live logs visible                     │
│                                         │
│ Use for: Local development              │
│ Image size: ~1.2 GB                     │
│ Build time: 2-3 minutes                 │
│ Startup: 10-15 seconds                  │
└─────────────────────────────────────────┘
```

### Production (`Dockerfile.prod`)
```
┌─────────────────────────────────────────┐
│  Production Dockerfile (Multi-stage)    │
├─────────────────────────────────────────┤
│ Stage 1 (builder):                      │
│   - Compile dependencies                │
│   - Install build tools                 │
│                                         │
│ Stage 2 (final):                        │
│   - Only Python runtime + libpq5        │
│   - Copy pre-built wheels               │
│   - Non-root user                       │
│   - 4 workers (performance)             │
│   - No source code volume               │
│   - No build tools (security)           │
│                                         │
│ Use for: Azure deployment               │
│ Image size: ~650 MB (50% smaller)       │
│ Build time: 2-3 minutes                 │
│ Startup: 10-15 seconds                  │
│ Security: ✓ Multi-stage, ✓ Non-root    │
└─────────────────────────────────────────┘
```

---

## 📁 Docker Compose Services

```
docker-compose.yml
│
├── services:
│   │
│   ├── postgres
│   │   ├── Image: postgres:15-alpine
│   │   ├── Port: 5432 → 5432
│   │   ├── Env:
│   │   │   ├── POSTGRES_USER: postgres
│   │   │   ├── POSTGRES_PASSWORD: postgres_password
│   │   │   └── POSTGRES_DB: careflow_db
│   │   ├── Volume: postgres_data
│   │   ├── Network: careflow-network
│   │   └── Health: pg_isready check every 10s
│   │
│   └── api
│       ├── Build: ./Dockerfile
│       ├── Port: 8000 → 8000
│       ├── Depends on: postgres (healthy)
│       ├── Mount:
│       │   └── ./:/app (live code reload)
│       ├── Network: careflow-network
│       ├── Health: curl /health every 30s
│       └── Command: uvicorn main:app --reload
│
├── volumes:
│   └── postgres_data: local driver
│
└── networks:
    └── careflow-network: bridge driver
```

---

## 🔌 Port Mappings

```
┌──────────────────────────────────────────────────────────┐
│  Port Mapping (Host:Container)                           │
├──────────────────────────────────────────────────────────┤
│                                                          │
│  5432:5432  ←→  PostgreSQL                              │
│  ├─ Host: localhost:5432                                │
│  └─ Container: postgres:5432                            │
│                                                          │
│  8000:8000  ←→  CareFlow API                            │
│  ├─ Host: localhost:8000                                │
│  ├─ Container: careflow-api:8000                        │
│  └─ URLs:                                               │
│     ├─ http://localhost:8000 (API root)                │
│     ├─ http://localhost:8000/health (health check)     │
│     ├─ http://localhost:8000/docs (Swagger UI)         │
│     └─ http://localhost:8000/openapi.json              │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

---

## 🔐 Security & Isolation

```
┌──────────────────────────────────────────────────────┐
│ Docker Network Isolation                             │
├──────────────────────────────────────────────────────┤
│                                                      │
│  careflow-network (bridge)                           │
│  ├─ postgres ←→ api (only within network)            │
│  └─ postgres (port 5432 NOT exposed via host)        │
│                                                      │
│  Host Network                                        │
│  ├─ localhost:5432 → postgres:5432                  │
│  └─ localhost:8000 → api:8000                       │
│                                                      │
│  External Network                                    │
│  └─ ✗ Cannot access postgres directly               │
│     (Only via API which is exposed)                 │
│                                                      │
└──────────────────────────────────────────────────────┘
```

---

## 📈 Workflow Timeline

```
1. docker-compose up -d
   ├─ Create careflow-network
   ├─ Create postgres_data volume
   ├─ Start PostgreSQL container
   │  └─ Wait for health check (10-30s)
   └─ Start API container
      ├─ Wait for PostgreSQL (health check)
      ├─ Install dependencies
      └─ Start Uvicorn (ready in 15s)

2. API Ready (total ~15-30 seconds)
   ├─ curl http://localhost:8000/health ✓
   └─ Open browser: http://localhost:8000/docs ✓

3. Submit Request
   ├─ POST /api/v1/analyze
   ├─ API creates AgentState
   ├─ Save to PostgreSQL checkpoint
   └─ Return thread_id

4. Poll Results
   ├─ GET /api/v1/state/{thread_id}
   ├─ Query PostgreSQL checkpoint
   └─ Return current state

5. Approve & Execute
   ├─ POST /api/v1/execute/{thread_id}
   ├─ Update PostgreSQL
   └─ Execute side effects
```

---

## 🎯 Key Concepts

### Volumes
- `postgres_data`: Persists database between container restarts
- `.` (source code): Mounted into `/app` for live reload

### Networks
- `careflow-network`: Internal bridge allowing postgres ↔ api communication
- Containers can reach each other by service name (e.g., `postgres:5432`)

### Health Checks
- **PostgreSQL**: `pg_isready` every 10s (max 30s startup)
- **API**: `curl /health` every 30s (15s startup grace period)

### State Persistence
- AgentState checkpoints stored in PostgreSQL
- Survives container restart (unless `docker-compose down -v`)

---

## 📚 Related Files

- `Dockerfile` - Development image definition
- `Dockerfile.prod` - Production image definition  
- `.dockerignore` - Excluded files from build context
- `docker-compose.yml` - Multi-container orchestration
- `setup-docker.sh` / `setup-docker.ps1` - Automated setup

---

**Last Updated**: January 5, 2026
