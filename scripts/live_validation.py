"""
Live Functional Validation & Controlled Stress Test Runner against http://127.0.0.1:8000.
"""
import json
import subprocess
import sys
import time
import urllib.request
import uuid
import httpx
import psutil


BASE = "http://127.0.0.1:8000"


def main():
    report = []

    with httpx.Client(base_url=BASE, timeout=30.0, limits=httpx.Limits(max_keepalive_connections=0)) as client:
        # 1. Frontend reachability
        fe = httpx.get("http://localhost:5173/", timeout=5.0)
        report.append(("Frontend UI (localhost:5173)", fe.status_code == 200, f"HTTP {fe.status_code}"))

        # 2. Live OS vs /api/metrics/live
        os_cpu = psutil.cpu_percent(interval=0.5)
        os_mem = psutil.virtual_memory().percent
        os_disk = psutil.disk_usage("C:\\").percent
        api_live = client.get("/api/metrics/live").json()
        mem_diff = abs(api_live["memory"]["utilization_percent"] - os_mem)
        disk_diff = abs(api_live["disk"]["utilization_percent"] - os_disk)
        report.append((
            "Live OS vs API Telemetry",
            mem_diff < 5.0 and disk_diff < 2.0,
            f"OS(cpu={os_cpu}%, mem={os_mem}%, disk={os_disk}%) vs API(cpu={api_live['cpu']['utilization_percent']}%, mem={api_live['memory']['utilization_percent']}%, disk={api_live['disk']['utilization_percent']}%)",
        ))

        # 3. Real-time SSE stream (/api/metrics/stream)
        sse_events = []
        with client.stream("GET", "/api/metrics/stream") as stream:
            for line in stream.iter_lines():
                if line.startswith("data: "):
                    sse_events.append(json.loads(line[6:]))
                    if len(sse_events) >= 2:
                        break
        report.append((
            "SSE Real-Time Stream",
            len(sse_events) == 2 and "intelligence" in sse_events[0],
            f"Received {len(sse_events)} live SSE events with intelligence payload",
        ))

        # 4. Cross-platform agent one-shot run
        agent_out = subprocess.run(
            [sys.executable, "agents/inframind_agent.py", "--url", BASE, "--once"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        report.append((
            "Cross-Platform Agent (inframind_agent.py)",
            agent_out.returncode == 0 and '"INGESTED"' in agent_out.stdout,
            agent_out.stdout.strip()[:160],
        ))

        # 5. Controlled Stress & Complete Incident Lifecycle on isolated virtual node
        node_name = f"stress-node-{uuid.uuid4().hex[:6]}"
        reg = client.post(
            "/api/servers",
            json={
                "hostname": node_name,
                "ip_address": "10.99.0.10",
                "os": "Linux Ubuntu 24.04",
                "environment": "production",
                "cpu_cores": 8,
                "total_memory_mb": 32768,
                "total_disk_gb": 500,
            },
        )
        assert reg.status_code == 201, reg.text
        srv_id = reg.json()["id"]

        # Seed normal baseline samples first
        for v in (20.0, 22.0, 21.5, 23.0, 22.5):
            client.post(
                "/api/agent/metrics",
                json={
                    "server_id": srv_id,
                    "agent_id": "stress-agent",
                    "timestamp": "2026-12-31T13:00:00Z",
                    "telemetry": {"hostname": node_name, "cpu": {"utilization_percent": v}, "memory": {"utilization_percent": 40.0}, "disk": {"utilization_percent": 35.0}},
                },
            )

        # Inject controlled high CPU + Memory pressure
        stress = client.post(
            "/api/agent/metrics",
            json={
                "server_id": srv_id,
                "agent_id": "stress-agent",
                "timestamp": "2026-12-31T13:05:00Z",
                "telemetry": {
                    "hostname": node_name,
                    "cpu": {"utilization_percent": 94.5},
                    "memory": {"utilization_percent": 91.2},
                    "disk": {"utilization_percent": 45.0},
                    "top_processes": [{"pid": 4242, "name": "stress-worker", "cpu_percent": 88.0}],
                },
            },
        ).json()
        inc_id = stress.get("incident_id")
        report.append((
            "Autonomous Anomaly -> Incident -> Recommendation",
            bool(inc_id) and stress.get("recommendations_generated", 0) >= 1,
            f"anomaly={stress.get('anomaly_detected')}, incident_id={inc_id}, recs={stress.get('recommendations_generated')}",
        ))

        # Orion investigation
        orion = client.post("/api/orion/investigate", json={"query": f"Investigate {node_name}"}).json()
        report.append((
            "Orion 2.0 Root Cause & Evidence",
            "observed_evidence" in orion and "possible_root_causes" in orion,
            f"severity={orion.get('severity_classification')}, confidence={orion.get('prediction_confidence')}",
        ))

        # Business impact
        bi = client.get("/api/analytics/business-impact?window_days=30").json()
        report.append((
            "Business Impact SLA/MTTR",
            "availability_percent" in bi and "estimated_business_impact_usd" in bi,
            f"availability={bi.get('availability_percent')}%, impact=${bi.get('estimated_business_impact_usd')}",
        ))

        # Dry-run -> Approve & Execute -> Resolve Incident -> Postmortem
        recs = [r for r in client.get(f"/api/recommendations?server_id={srv_id}").json() if r["status"] == "PENDING"]
        rec_id = recs[0]["id"]
        dry = client.post(f"/api/recommendations/{rec_id}/approve?dry_run=true").json()
        exec_res = client.post(f"/api/recommendations/{rec_id}/approve?approver=lead-sre&dry_run=false").json()
        res_inc = client.post(f"/api/incidents/{inc_id}/resolve", json={"actor": "lead-sre", "resolution_note": "Verified recovery"}).json()
        pm = client.get(f"/api/incidents/{inc_id}/postmortem").json()
        report.append((
            "Dry-Run -> Approval -> Execution -> Verify -> Postmortem",
            dry.get("status") == "DRY_RUN_PASSED" and exec_res.get("status") == "VERIFIED" and res_inc.get("status") == "RESOLVED" and pm.get("incident_id") == inc_id,
            f"dry={dry.get('status')}, exec={exec_res.get('status')}, inc={res_inc.get('status')}",
        ))

        # 6. Slow/Unreachable HTTP Probe
        probe_fail = client.get("/api/observability/probe-http?url=http://127.0.0.1:59999/down").json()
        report.append((
            "Service Outage HTTP Probe Detection",
            probe_fail.get("reachable") is False,
            f"reachable={probe_fail.get('reachable')}, error={probe_fail.get('error', '')[:60]}",
        ))

    print("\n=== LIVE VALIDATION SUMMARY ===")
    failed = 0
    for name, ok, detail in report:
        status = "PASS" if ok else "FAIL"
        if not ok:
            failed += 1
        print(f"[{status}] {name}: {detail}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
