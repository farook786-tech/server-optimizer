# InfraMind hosted beta — operator runbook

Live site: https://inframind-vmakitec.onrender.com/

## What users do

1. Create a free 14-day workspace (up to five monitored servers, no payment). Use a development/test host that you own or have permission to monitor.
2. Download the monitoring agent from the onboarding wizard and install `psutil`. Generate a scoped agent key in the workspace. Keep it private; rotate it if exposed.
3. Start the agent on the host with the hosted URL. The agent sends measured CPU, RAM, disk, network rates and heartbeat data; the dashboard displays the workspace's actual telemetry.
4. Review incidents, risk estimates, Orion explanations and recommended actions. Forecasts are estimates, not guarantees. Trial users should treat remediation as advisory.
5. Use the workspace Support button to file and track a ticket. Never include passwords, API keys, or customer secrets in tickets.

## Operator metrics (Grafana Cloud)

Use the existing Grafana Cloud Free stack and locate its OTLP metrics endpoint, Prometheus query endpoint, and their instance IDs. Create separate stack-scoped credentials with only metrics write and metrics read permissions, respectively. In Render's private Environment settings set:

| Variable | Value source |
| --- | --- |
| `GRAFANA_OTLP_URL` | Stack OTLP HTTPS endpoint, including its `/otlp` path |
| `GRAFANA_OTLP_USER` | OTLP gateway instance ID |
| `GRAFANA_OTLP_TOKEN` | Metrics-write credential |
| `PROMETHEUS_URL` | Stack Prometheus query HTTPS base, including `/api/prom` when supplied |
| `PROMETHEUS_USER` | Prometheus metrics instance ID |
| `PROMETHEUS_TOKEN` | Metrics-read credential |
| `GRAFANA_METRICS_INTERVAL_SECONDS` | `60` |

Save privately and redeploy. Do not commit credentials or paste them into a chat. Confirm the Grafana Explore query `inframind_operator_up` produces a recent sample, and `/api/health` reports Prometheus healthy. The integration sends only operator process metrics, not customer host or ticket data. Render Free sleeps when idle; continuous telemetry and alert delivery are not guaranteed.

## Support notifications

Create an incoming webhook for a private operator Slack channel, then set `SUPPORT_SLACK_WEBHOOK_URL` in Render's private environment. No paid service is required by this code. The webhook is server-controlled and receives only a saved ticket ID and priority, not user identity or ticket text. A missing webhook or delivery failure never prevents the ticket from being saved. Notification delivery is best effort, not a durable retry queue.

The operator inbox API requires a deliberately provisioned `is_super_admin` account; do not grant that privilege to ordinary users or expose it via public registration. Authorized operators can list tickets with `GET /api/saas/admin/support-tickets` and update one with `PATCH /api/saas/admin/support-tickets/{ticket_id}` and JSON `{"status":"IN_PROGRESS"}` or `{"status":"RESOLVED"}`. Use the operator's authenticated session. The customer sees the updated status in Support. Administrator replies/email delivery are not implemented by this workflow.

## Real-host release gate

Run the backend tests and frontend build before pushing. In a workspace dedicated to QA on the hosted service, use a permitted test machine, not a customer's production server. The agent transmits hostname, IP and operating system metadata on enrollment; obtain permission from the machine owner first.

```powershell
python -m pip install psutil
# Set INFRAMIND_API_KEY privately in your local environment, not command history.
python inframind_agent.py --url https://inframind-vmakitec.onrender.com --interval 10 --once
```

Confirm a registered host and actual CPU/RAM/disk sample in the dashboard, then repeat without `--once` for 15 minutes. Check timestamps, disconnect/reconnect behavior, data isolation with a second test workspace, and alert notifications. Do not deliberately overload production machines. Stop the agent and revoke the QA key afterward. The new automated test samples the local OS and uses an isolated in-process test API; it does not replace this hosted network test.

## Invite a limited beta cohort

Invite 5–10 developers, student developers or small hosting/DevOps teams individually. Ask them to enroll a non-critical test host, verify telemetry, and file feedback using the Support page. Do not promise 24/7 availability, an SLA, automatic fixes or a commercial launch date. No live payment is enabled.

Suggested invite: **Try InfraMind by VMAKITEC — a free 14-day infrastructure monitoring beta. Connect a test server, view live CPU/RAM/disk metrics and explore incident insights. No card required. We'd love your feedback via the Support page.** https://inframind-vmakitec.onrender.com/

Proceed to a wider release only after the live Grafana and support notification tests, real-host soak, and access/security review pass. Monitor free-tier quotas during the cohort.
