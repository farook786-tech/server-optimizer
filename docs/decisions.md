# Architecture Decision Records (ADRs)

## ADR-001: Separation of Prometheus TSDB and PostgreSQL

- **Status**: Accepted
- **Context**: Real-time infrastructure monitoring generates high-frequency telemetry samples (e.g., 50 metrics scraped every 5 seconds across N nodes). Writing every raw metric directly to PostgreSQL results in write amplification, rapid disk expansion, and query contention on transactional tables.
- **Decision**: Use Prometheus for time-series storage and PromQL querying. Reserve PostgreSQL for server metadata, alert definitions, anomaly events, incident timelines, recommendations, and audit logs.
- **Consequences**:
  - High ingest throughput with Gorilla compression.
  - Zero write load on PostgreSQL from raw metric points.
  - Backend queries Prometheus for historical windows when running baseline calculations or forecasting models.

---

## ADR-002: Constrained Action Execution and Prohibition of Unrestricted LLM Shell Access

- **Status**: Accepted
- **Context**: In an AIOps platform, autonomous systems or LLMs generating and executing arbitrary shell scripts introduce catastrophic security risks (privilege escalation, unintended data loss, cascading cluster failure).
- **Decision**: InfraMind prohibits arbitrary shell generation and execution. All automation actions are implemented as strictly whitelisted, parameterized Python handlers (e.g., `restart_service(service_name)`, `flush_disk_cache(path)`). Any action execution requires explicit human authorization and produces an immutable audit record.
- **Consequences**:
  - Eliminates prompt injection vulnerabilities against infrastructure.
  - Guarantees full auditability and idempotency of operations.

---

## ADR-003: Baseline Evaluation Prior to Deep Learning Models

- **Status**: Accepted
- **Context**: Deep learning models (e.g., LSTMs, Transformers) introduce high training overhead, GPU dependency, latency, and explainability challenges. Often, simpler statistical models (Exponential Smoothing, ARIMA, Ridge Regression) achieve comparable or better accuracy on time-series telemetry.
- **Decision**: All forecasting and anomaly detection algorithms must first establish empirical baseline performance using statistical techniques (IQR, Holt-Winters, Linear Regression). More complex ML architectures will only be adopted if they measurably outperform baselines under cross-validated MAE/RMSE metrics.
- **Consequences**:
  - Fast inference (<10ms).
  - Lightweight CPU-only deployment capability.
  - Fully explainable predictions.
