# InfraMind Testing Methodology & Verification Guide

## 1. Test Suite Architecture
The test suite validates the entire telemetry, intelligence, and failure recovery lifecycle across 26 automated test cases.

### Test Categories:
- **`test_config.py`**: Pydantic v2 settings, CORS parsing, production flags.
- **`test_health.py`**: Health endpoint and centralized exception handlers.
- **`test_servers.py`**: Server lifecycle transitions (`HEALTHY` -> `DEGRADED` -> `CRITICAL`).
- **`test_metrics.py`**: Live `psutil` host metrics and Prometheus raw exposition format.
- **`test_intelligence.py`**: Non-parametric IQR baselines, Isolation Forest scoring, Ridge forecasting, and composite risk index.
- **`test_digital_twin_and_orion.py`**: Knowledge graph topology, BFS blast radius, Orion investigation, and policy guardrails.
- **`test_real_telemetry_pipeline.py`**: End-to-end real telemetry ring buffer, streaming, and freshness tracker.
- **`test_failure_scenarios.py`**: Unauthorized agent rejection, stale telemetry detection, self-observability metrics, and LLM fallback.

---

## 2. Running Automated Tests
```bash
python -m pytest backend/tests -v
```
