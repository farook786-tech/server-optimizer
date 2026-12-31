# InfraMind — Official Product Verification Report

**Verification Date**: 2026-08-18  
**Tested On**: Windows Host • Python 3.13.14 • Node.js 18+ • FastAPI • PostgreSQL 16 • Prometheus TSDB • React 18 / Vite  
**Standard**: Zero Mock Production Telemetry • Evidence-Grounded SRE Operations

---

## 1. Implemented Product Architecture

InfraMind is an autonomous, real-time AIOps engineering platform. It monitors real infrastructure, samples raw operating system metrics, fits dynamic statistical baselines, detects anomalies via Isolation Forests, forecasts demand horizons, computes explainable composite risk scores, and investigates infrastructure events using the **Orion Intelligence Engine**.

```
                           REAL HOST INFRASTRUCTURE
                       (CPU / Memory / Disk / Network / Load)
                                    │
                                    ▼
                         AUTHENTICATED HOST AGENT
                        (/api/agent/heartbeat & /metrics)
                                    │
                                    ▼
                       TIME-SERIES 1000-RING BUFFER
                     (Sliding Empirical Measurements)
                                    │
                ┌───────────────────┼───────────────────┐
                ▼                   ▼                   ▼
      DYNAMIC IQR BASELINE   ISOLATION FOREST    MULTI-HORIZON
      (Rolling Median/IQR)   ANOMALY DETECTOR     FORECASTING
      [From Real History]   [Trained on Real]   (5m, 15m, 30m)
                │                   │                   │
                └───────────────────┼───────────────────┘
                                    ▼
                          COMPOSITE RISK ENGINE
                         (Evidence-Bound Index)
                                    │
                                    ▼
                        ORION INTELLIGENCE REASONER
                         (Context-Grounded SRE RAG)
                                    │
                                    ▼
                             POLICY GUARDRAIL
                        (Level 1 -> 5 Automation)
                                    │
                                    ▼
                         CLOSED-LOOP VERIFICATION
```

---

## 2. Implemented Screens & Command Center Tabs

1. **⚡ Live Telemetry & Nodes**:
   - Real-time CPU %, Per-Core frequencies, Memory MB / GB, Disk GB and mount points, Network RX/TX KB/s, System 1m load, Top CPU-consuming PIDs.
   - Monitored server inventory with health status badges (`HEALTHY`, `DEGRADED`, `CRITICAL`, `OFFLINE`).
2. **🧠 Baselines & Anomaly AI**:
   - Dynamic non-parametric baseline profiles (rolling median, 1.5x IQR thresholds, 5th/95th percentiles).
   - scikit-learn Isolation Forest ML anomaly scoring with normalized severity.
   - Multi-horizon forecasting (+5m, +15m, +30m) with 95% confidence intervals.
   - Composite risk index (0-100) with explainable contributing factors.
3. **🌐 Digital Twin & Blast Radius**:
   - Microservice dependency graph (Ingress -> API Gateway -> Auth -> Redis Cache -> PostgreSQL DB).
   - Interactive BFS downstream failure blast radius impact calculation.
4. **⏱️ Incident Time Machine**:
   - 7-stage chronological incident replay (`NORMAL_BASELINE` -> `WORKLOAD_SURGE` -> `ANOMALY_DETECTED` -> `INCIDENT_DECLARED` -> `ORION_RECOMMENDATION` -> `CONTROLLED_ACTION_EXECUTED` -> `CLOSED_LOOP_VERIFIED`).
5. **🔮 What-If Simulator**:
   - Interactive traffic surge/reduction slider (-50% to +200%).
   - Queuing theory and capacity estimation labeled clearly as `SIMULATION / ESTIMATE`.
6. **🛡️ Policy Guardrails & Actions**:
   - 5-Tier safety engine with Level 2 human authorization for production mutations.
   - Whitelisted execution handlers (`THROTTLE_OR_RESTART_PROCESS`, `FLUSH_IN_MEMORY_BUFFERS`, `RESTART_SERVICE`, `RIGHTSIZE_INSTANCE`).
7. **🌌 Ask Orion Intelligence**:
   - Natural language investigation terminal grounded exclusively in verified JSON context.
   - Structure: *Observed Facts*, *Model Predictions*, *Root Cause Hypotheses*, *Recommended Investigations*.

---

## 3. Real Telemetry Sources & Grounding

- **Host Agent**: Python `psutil` sampling live OS hardware calls with zero synthetic fallbacks.
- **Prometheus TSDB**: Scrape target at `GET /api/metrics/raw` outputting standard Prometheus text format.
- **Telemetry Buffer**: Sliding ring buffer retaining up to 1,000 empirical measurements per metric.
- **Telemetry Freshness**: Returns `TELEMETRY_DISCONNECTED` with exact `last_seen_at` if metrics stall.

---

## 4. Current Limitations & Known States

- **OpenAI API Key**: Optional. If `OPENAI_API_KEY` is not set in `.env`, Orion defaults to deterministic, evidence-bound grounded reasoning with zero failures.
- **Database Fallback**: PostgreSQL 16 is default for production; falls back seamlessly to SQLite (`test_inframind.db`) during standalone single-machine execution.

---

## 5. Exact Commands to Run the Product

### Local Development:
```bash
# 1. Start Backend
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000

# 2. Start Frontend
cd frontend
npm run dev
```

### Docker Compose Stack:
```bash
docker-compose up -d --build
```

### Run Controlled Stress Test:
```bash
python scripts/stress_workload.py 15 2
```

### Run Full Test Suite:
```bash
python -m pytest backend/tests -v
```
