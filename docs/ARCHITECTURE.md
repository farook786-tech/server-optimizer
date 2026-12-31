# InfraMind Technical Architecture Specification

## 1. High-Level Architecture

InfraMind is an autonomous, real-time AIOps engineering platform following the operational loop:

**Observe → Understand → Predict → Detect → Explain → Recommend → Approve → Act → Verify → Learn**

```
                           REAL INFRASTRUCTURE
                                    │
                                    ▼
                          AUTHENTICATED AGENT
                     (/api/agent/heartbeat & /metrics)
                                    │
                                    ▼
                      TIME-SERIES 1000-RING BUFFER
                     (Sliding Empirical Measurements)
                                    │
                ┌───────────────────┼───────────────────┐
                ▼                   ▼                   ▼
      STATISTICAL BASELINE   ISOLATION FOREST    MULTI-HORIZON
      (Rolling Median/IQR)   ANOMALY DETECTOR     FORECASTING
      [From Real History]   [Trained on Real]   (5m, 15m, 30m)
                │                   │                   │
                └───────────────────┼───────────────────┘
                                    ▼
                           COMPOSITE RISK ENGINE
                          (Evidence-Bound Scoring)
                                    │
                                    ▼
                          ORION SRE REASONING
                          (Context-Grounded RAG)
                                    │
                                    ▼
                             POLICY GUARDRAIL
                        (Level 1 -> 5 Automation)
                                    │
                                    ▼
                         CLOSED-LOOP VERIFICATION
```

---

## 2. Core Subsystems

### A. Real-Time Telemetry & Agent Layer
- **Host Collector**: Uses Python `psutil` to extract per-core CPU %, total CPU %, virtual memory, swap, disk I/O rates, network throughput, system load, and top process trees.
- **Prometheus Exporter**: Exposes Prometheus exposition format at `GET /api/metrics/raw` for TSDB ingestion.
- **Telemetry Buffer**: Sliding in-memory 1,000-point ring buffer providing sub-millisecond retrieval and freshness tracking.

### B. Machine Learning & Predictive Engines
- **Baseline Engine**: Non-parametric rolling median and IQR outlier thresholds.
- **Anomaly Detection**: scikit-learn Isolation Forest fitted on actual historical observations.
- **Demand Forecaster**: Ridge regression and slope extrapolation (+5m, +15m, +30m) with 95% confidence intervals.
- **Risk Engine**: 0-100 composite risk score with explainable contributing factors.

### C. Digital Twin Knowledge Graph
- **Topology Model**: Directional dependency graph (Ingress -> API -> Redis -> PostgreSQL).
- **Blast Radius Analyzer**: BFS graph traversal calculating downstream blast severity index.

### D. Orion Intelligence & Safety Engine
- **Orion Reasoner**: Grounded SRE investigation engine strictly bound to verified JSON telemetry context.
- **5-Tier Policy Engine**: Guardrails enforcing whitelisted operations and Level 2 human approval before execution.
