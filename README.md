# InfraMind — Intelligent Infrastructure Operations Platform
### Powered by Orion Intelligence Engine

InfraMind is an autonomous, real-time AIOps engineering platform built for monitoring, predicting, diagnosing, and optimizing real server infrastructure.

> **Engineering Principle: REAL TELEMETRY ONLY.**
> InfraMind operates strictly on actual machine telemetry (Prometheus metrics, OS metrics via Python `psutil`, and structured logs). Zero hardcoded mock metrics or fabricated graphs.

---

## 🌌 Orion Intelligence

**Orion** is the reasoning, investigation, and incident explanation layer of InfraMind.

```
                    INFRAMIND
                         │
        ┌────────────────┼────────────────┐
        │                │                │
     Observe          Predict          Detect
        │                │                │
        └────────────────┼────────────────┘
                         ▼
                 ORION INTELLIGENCE
                         │
             ┌───────────┼───────────┐
             ▼           ▼           ▼
        Investigate   Explain    Recommend
             │           │           │
             └───────────┼───────────┘
                         ▼
                   Policy Engine
                         │
                  Human Approval
                         │
                         ▼
                     Action
                         │
                         ▼
                 Verified Outcome
```

- **Ask Orion**: Natural-language infrastructure investigation grounded strictly in verified telemetry context.
- **Orion Incident Analysis**: Correlates anomalies, logs, metric slopes, and dependency blast radius into structured root-cause hypotheses with quantitative confidence scores.
- **Policy Guardrails**: Level 1 (Recommendation) → Level 2 (Human Approval) → Level 3 (Controlled Automation) → Level 4 (Closed-Loop Verification) → Level 5 (Immutable Audit).
- **Incident Time Machine**: Step through how incidents evolved minute-by-minute from normal baseline to mitigation.

---

## 🛠️ Technology Stack

- **Backend**: Python 3.11+, FastAPI (Async), Pydantic v2, SQLAlchemy 2.0 (Async), Alembic
- **Relational DB**: PostgreSQL 16 (Server metadata, alerts, incidents, audit logs)
- **Time-Series TSDB**: Prometheus
- **Cache & Event Bus**: Redis 7
- **Frontend**: React 18, Vite, Tailwind CSS
- **Telemetry Agent**: Python `psutil` Real Host Collector, Node Exporter
- **Intelligence**: scikit-learn (Isolation Forest), Ridge Regression, OpenAI API (context-gated)

---

## 📦 Project Structure

```text
inframind/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── routes/
│   │   │   │   ├── health.py            # Live dependency health checks
│   │   │   │   ├── servers.py           # Server registration & state machine
│   │   │   │   ├── metrics.py           # Live telemetry & Prometheus raw export
│   │   │   │   ├── intelligence.py      # Baselines, anomaly AI, forecast, risk
│   │   │   │   ├── digital_twin.py      # Topology graph & blast radius analyzer
│   │   │   │   ├── incidents.py         # Incident timelines & Time Machine replay
│   │   │   │   ├── recommendations.py  # Evidence-bound remediation & approvals
│   │   │   │   ├── simulator.py         # What-If capacity & traffic simulator
│   │   │   │   └── orion.py             # Orion Intelligence investigation API
│   │   │   └── router.py                # Main API router
│   │   │
│   │   ├── core/
│   │   │   ├── config.py                # Pydantic v2 BaseSettings
│   │   │   ├── database.py              # Async SQLAlchemy 2.0 engine
│   │   │   ├── redis.py                 # Async Redis client
│   │   │   └── logging.py               # Structured JSON logger & X-Request-ID
│   │   │
│   │   ├── models/                      # SQLAlchemy 2.0 Async Models
│   │   │   ├── server.py                # Server & health state machine
│   │   │   ├── digital_twin.py          # TopologyNode & TopologyEdge
│   │   │   ├── baseline.py              # MetricBaseline statistical profiles
│   │   │   ├── anomaly.py               # AnomalyEvent & MLModelRegistry
│   │   │   ├── forecast.py              # ForecastRecord (5m, 15m, 30m)
│   │   │   ├── incident.py              # Incident & IncidentEvent timeline
│   │   │   ├── recommendation.py        # OptimizationRecommendation & Actions
│   │   │   └── audit.py                 # Immutable AuditLog entity
│   │   │
│   │   ├── services/
│   │   │   ├── orion_service.py         # Orion Intelligence Engine
│   │   │   ├── policy_engine.py         # Safety Guardrails Policy Engine
│   │   │   ├── incident_replay_service.py # Incident Time Machine Replay
│   │   │   ├── digital_twin_service.py  # Graph topology & BFS blast radius
│   │   │   ├── baseline_service.py      # Non-parametric IQR/median baselines
│   │   │   ├── anomaly_service.py       # Isolation Forest scoring
│   │   │   ├── forecast_service.py      # Multi-horizon forecasting
│   │   │   └── risk_service.py          # Composite risk scoring (0-100)
│   │   │
│   │   └── monitoring/
│   │       ├── host_collector.py        # Real psutil OS telemetry agent
│   │       └── prometheus_client.py     # Async PromQL client
│   │
│   └── tests/                           # 17 Automated unit & API tests
│
├── frontend/                            # React 18 + Vite SRE Command Center
├── monitoring/prometheus/               # Prometheus TSDB scrape configuration
├── docs/                                # Architecture, Runbooks & Interview Guides
└── docker-compose.yml                   # 5-Container production orchestration
```

---

## 🚦 Quickstart

### 1. Local Development (Zero Docker Required)
```bash
# Backend
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000

# Frontend
cd frontend
npm install
npm run dev
```

### 2. Docker Compose Production Stack
```bash
docker-compose up -d --build
```
- Command Center: `http://localhost:3000` (or `http://localhost:5173` locally)
- Backend Docs: `http://localhost:8000/docs`
- Prometheus TSDB: `http://localhost:9090`
