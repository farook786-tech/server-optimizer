# InfraMind Technical Interview & Defense Guide
### Powered by Orion Intelligence Engine

## 1. High-Level Elevator Pitch
> *"InfraMind is an enterprise-grade, real-time AIOps engineering platform that moves far beyond static dashboards. Powered by the Orion Intelligence Engine, it ingests live OS and Prometheus telemetry, constructs an Infrastructure Digital Twin Knowledge Graph, calculates dynamic statistical baselines, detects anomalies using Isolation Forests, forecasts capacity horizons (5m, 15m, 30m), computes explainable risk scores, and orchestrates human-in-the-loop remediation with closed-loop outcome verification."*

---

## 2. Core Architectural Decisions & Tradeoffs

### Q: Why Prometheus for raw time-series instead of PostgreSQL?
**Answer**: Writing 50 metrics per node every 5 seconds into PostgreSQL creates severe write amplification, index churn, and locks transactional tables. Prometheus uses Gorilla compression, storing time-series data with extreme disk efficiency. We use PostgreSQL strictly for relational business state (servers, incidents, audit logs, and model registries).

### Q: How does Orion Intelligence operate without hallucination?
**Answer**: Orion receives strictly verified JSON telemetry objects (current metrics, anomalies, baselines, forecasts, and active incidents). Orion is forbidden from inventing metrics or executing arbitrary shell commands. It separates its analysis cleanly into:
1. **Orion Observed Facts** (quantitative state)
2. **Model Predictions** (forecast horizons & capacity trajectories)
3. **Root Cause Hypotheses** (candidate causes with quantitative confidence scores)
4. **Orion Recommended Investigations** (actionable SRE steps)

### Q: How does the Policy Guardrails Engine enforce safety?
**Answer**: InfraMind implements a 5-tier safety model:
- **Level 1 (Recommendation)**: Orion produces evidence-bound suggestions.
- **Level 2 (Human Approval)**: Production actions require explicit authorization from an authenticated SRE.
- **Level 3 (Controlled Automation)**: Only strictly whitelisted, parameterized Python handlers execute. Arbitrary shell access is prohibited.
- **Level 4 (Verification)**: Post-action telemetry is observed to confirm metrics return within baseline bounds.
- **Level 5 (Audit)**: Immutable audit records are appended to PostgreSQL.

---

## 3. Resume-Ready Project Bullet Points

- **Architected and shipped InfraMind**, an enterprise real-time AIOps platform integrating FastAPI, PostgreSQL 16, Redis, Prometheus TSDB, and React 18 for predictive infrastructure operations.
- **Engineered Orion Intelligence**, a context-grounded AI investigation engine analyzing live telemetry, dynamic IQR baselines, and Isolation Forest anomaly scores to output explainable root-cause candidate hypotheses.
- **Built an Infrastructure Digital Twin & Dependency Knowledge Graph** with interactive topological node-edge mapping and automated failure blast radius calculation.
- **Implemented an Incident Time Machine** allowing SRE engineers to replay and inspect the chronological minute-by-minute evolution of incidents from normal baseline through remediation.
- **Designed a 5-Tier Safety Policy & Guardrails Engine** ensuring zero arbitrary shell execution, mandatory human approval on production nodes, and closed-loop post-action verification logged to an immutable audit trail.
