# Orion Intelligence Engine Specification

## 1. System Mission & Identity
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
                 Controlled Action
                         │
                         ▼
                 Closed-Loop Verify
```

---

## 2. Grounding & Zero-Hallucination Guarantees
- **Verified Context Ingestion**: Orion receives structured JSON containing real OS metrics, dynamic IQR baselines, Isolation Forest anomaly events, and dependency blast radius data.
- **Explicit 4-Part Structure**:
  1. **Orion Observed Facts** (quantitative metrics, top CPU PID)
  2. **Model Predictions** (5m, 15m, 30m horizon projections)
  3. **Root Cause Hypotheses** (candidate causes with quantitative confidence scores)
  4. **Orion Recommended Investigations** (actionable SRE steps)
- **Zero Execution Rights**: Orion has no shell access or direct execution capabilities.
