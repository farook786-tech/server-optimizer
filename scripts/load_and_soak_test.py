"""
Incremental Load & Sustained Stability Benchmark (Configurable Duration).
Measures p50/p95/p99 API latencies, synthetic agent ingestion throughput,
concurrent SSE delivery, memory overhead, and error counts.
Clearly labeled as SYNTHETIC_LOAD.
"""
import argparse
import asyncio
import json
import time
import numpy as np
import psutil
import httpx

BASE = "http://127.0.0.1:8000"


async def sse_listener(stop_event: asyncio.Event, stats: dict) -> None:
    try:
        async with httpx.AsyncClient(base_url=BASE, timeout=30.0) as client:
            async with client.stream("GET", "/api/metrics/stream") as resp:
                async for line in resp.aiter_lines():
                    if stop_event.is_set():
                        break
                    if line.startswith("data: "):
                        stats["sse_events"] += 1
    except Exception as exc:
        stats["sse_errors"] += 1


async def run_soak(duration_seconds: int, concurrency: int) -> None:
    stop_event = asyncio.Event()
    stats = {
        "duration_seconds": duration_seconds,
        "concurrency": concurrency,
        "api_latencies_ms": [],
        "ingest_count": 0,
        "errors": 0,
        "sse_events": 0,
        "sse_errors": 0,
    }

    proc = psutil.Process()
    start_mem_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    sse_tasks = [asyncio.create_task(sse_listener(stop_event, stats)) for _ in range(2)]

    async with httpx.AsyncClient(base_url=BASE, timeout=15.0) as client:
        # Register a synthetic load host
        srv = await client.post(
            "/api/servers",
            json={"hostname": f"soak-load-{int(time.time())}", "ip_address": "10.250.0.1", "os": "Linux 24.04", "environment": "development"},
        )
        srv_id = srv.json().get("id", "soak-load-host") if srv.status_code in (200, 201) else "soak-load-host"

        t_end = time.time() + duration_seconds
        while time.time() < t_end:
            async def one_cycle(idx: int):
                t0 = time.perf_counter()
                try:
                    r1 = await client.get("/api/health")
                    r2 = await client.get("/api/intelligence/overview")
                    r3 = await client.post(
                        "/api/agent/metrics",
                        json={
                            "server_id": srv_id,
                            "agent_id": f"soak-agent-{idx}",
                            "timestamp": "2026-12-31T15:30:00Z",
                            "telemetry": {"hostname": srv_id, "cpu": {"utilization_percent": 32.5}, "memory": {"utilization_percent": 58.0}, "disk": {"utilization_percent": 40.0}},
                        },
                    )
                    ms = (time.perf_counter() - t0) * 1000
                    stats["api_latencies_ms"].append(ms)
                    if r1.status_code == 200 and r2.status_code == 200 and r3.status_code == 200:
                        stats["ingest_count"] += 1
                    else:
                        stats["errors"] += 1
                except Exception:
                    stats["errors"] += 1

            await asyncio.gather(*[one_cycle(i) for i in range(concurrency)])
            await asyncio.sleep(1.0)

    stop_event.set()
    for t in sse_tasks:
        t.cancel()

    end_mem_mb = round(proc.memory_info().rss / (1024 * 1024), 2)
    lats = stats["api_latencies_ms"] or [0.0]
    summary = {
        "load_type": "SYNTHETIC_LOAD",
        "duration_seconds": duration_seconds,
        "concurrency": concurrency,
        "successful_cycles": stats["ingest_count"],
        "errors": stats["errors"],
        "sse_events_received": stats["sse_events"],
        "sse_errors": stats["sse_errors"],
        "cycle_latency_ms": {
            "p50": round(float(np.percentile(lats, 50)), 2),
            "p95": round(float(np.percentile(lats, 95)), 2),
            "p99": round(float(np.percentile(lats, 99)), 2),
        },
        "client_memory_mb": {"start": start_mem_mb, "end": end_mem_mb},
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=int, default=30, help="Soak duration in seconds")
    parser.add_argument("--concurrency", type=int, default=4, help="Concurrent workers per cycle")
    args = parser.parse_args()
    asyncio.run(run_soak(args.duration, args.concurrency))
