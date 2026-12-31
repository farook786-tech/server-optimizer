# InfraMind 2.0 — Production Deployment, Backup & Rollback Guide

## 1. Persistent Container Deployment (Docker Compose)
InfraMind requires a persistent container runtime (do not deploy always-running SSE/telemetry workers into short-lived serverless functions):
- `postgres`: PostgreSQL 16 (relational metadata, users, organizations, incidents, audit logs)
- `redis`: Redis 7 (cache & event bus)
- `prometheus`: Prometheus v2.50.1 (TSDB)
- `backend`: FastAPI + Uvicorn (`backend.app.main:app`, `APP_ENV=production`)
- `frontend`: Nginx reverse proxy (`frontend/nginx.conf` with `proxy_buffering off` for `/api/metrics/stream`)

```bash
cp .env.example .env
# Set strong POSTGRES_PASSWORD, SECRET_KEY, AGENT_SECRET, and CORS_ORIGINS in .env
docker compose up -d --build
```

In `APP_ENV=production`, `backend/app/core/database.py` fails fast if PostgreSQL is unreachable and will never downgrade to SQLite.

## 2. HTTPS / TLS Termination
Place a TLS-terminating reverse proxy (Nginx, Caddy, Traefik, or Cloud ALB) in front of `frontend:80` and `backend:8000`:
- Enforce HTTPS redirect (`301`) and HSTS (`Strict-Transport-Security`).
- Disable proxy buffering (`proxy_buffering off;`) and set `proxy_read_timeout 3600s;` on `/api/metrics/stream` for SSE stability.

## 3. Cross-Platform Agent Deployment
- **Linux**:
  ```bash
  INFRAMIND_API_KEY="<ORG_API_KEY>" nohup python3 agents/inframind_agent.py --url https://inframind.example.com --interval 5 > inframind-agent.log 2>&1 &
  # Uninstall / Stop: pkill -f inframind_agent.py
  ```
- **Windows (PowerShell)**:
  ```powershell
  $env:INFRAMIND_API_KEY="<ORG_API_KEY>"
  python agents\inframind_agent.py --url https://inframind.example.com --interval 5
  ```

## 4. Database Backup & Recovery
- **Backup**:
  ```bash
  docker exec inframind-postgres pg_dump -U inframind -d inframind_db -Fc > inframind_backup_$(date +%F).dump
  ```
- **Restore**:
  ```bash
  docker exec -i inframind-postgres pg_restore -U inframind -d inframind_db --clean --if-exists < inframind_backup_YYYY-MM-DD.dump
  ```

## 5. Deployment Rollback Procedure
1. Enable the emergency automation kill switch (`POST /api/recommendations/kill-switch` with `{"enabled": true}`).
2. Revert to the previous container image tag and run `docker compose up -d --no-deps backend frontend`.
3. Verify `GET /api/health` returns `200 OK` and disable the kill switch once telemetry stabilizes.
