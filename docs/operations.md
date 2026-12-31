# InfraMind Operations & Deployment Guide

## 1. Running the Platform Locally (Zero Docker Needed)
```bash
# 1. Start FastAPI Backend & Telemetry Agent
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000

# 2. Start React Frontend
cd frontend
npm install
npm run dev
```

---

## 2. Docker Compose Production Deployment
```bash
# Start all 5 services
docker-compose up -d --build

# Verify health status
curl http://localhost:8000/api/health
curl http://localhost:8000/api/system/metrics
```

---

## 3. Real Workload Validation Command
```bash
# Run a 15-second controlled CPU stress test across 2 cores
python scripts/stress_workload.py 15 2
```
Observe real-time telemetry escalation, Isolation Forest anomaly detection, and Orion Intelligence reasoning in the Command Center at `http://localhost:5173`.
# Notification integration checks

Integration lists, configuration checks and delivery history are scoped to the current organization. Unauthenticated local development only accesses unassigned records; production requires authentication. Webhook URLs are not returned by the integration API.

The current check validates HTTP(S) endpoint format only (`VALIDATED`), does not send notifications, and reports email transport as `NOT_CONFIGURED`. Older `DELIVERED` connection-test records are exposed as `UNVERIFIED_LEGACY`. Actual provider delivery requires a separately implemented and verified transport.

