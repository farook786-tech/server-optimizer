# InfraMind Security & Policy Guardrails

## 1. 5-Tier Automation Model
1. **Level 1 (Recommendation)**: Orion produces evidence-bound suggestions.
2. **Level 2 (Human Approval)**: Production actions require explicit authorization from an authenticated SRE.
3. **Level 3 (Controlled Automation)**: Only strictly whitelisted, parameterized Python handlers execute (`THROTTLE_OR_RESTART_PROCESS`, `FLUSH_IN_MEMORY_BUFFERS`, `RESTART_SERVICE`, `RIGHTSIZE_INSTANCE`). Arbitrary shell access is unconditionally blocked.
4. **Level 4 (Verification)**: Post-action telemetry is observed to confirm metrics return within baseline bounds.
5. **Level 5 (Audit)**: Immutable audit records are appended to PostgreSQL.

---

## 2. API & Agent Authentication
- **Agent Tokens**: Agents transmit `X-Agent-Secret` in request headers.
- **Fail-Safe CORS**: CORS origins are strictly parsed from `CORS_ORIGINS` environment variables.
- **Credential Protection**: Secrets (`OPENAI_API_KEY`, `DATABASE_URL`, `REDIS_URL`) are isolated to backend environment variables and never exposed to the frontend.
