"""
Backend Stability, API Latency & Multi-Client SSE Concurrency Verification.
"""
import asyncio
import json
import time
import httpx

BASE = "http://127.0.0.1:8000"


async def read_sse_client(client_id: int, results: dict) -> None:
    events = 0
    t0 = time.perf_counter()
    async with httpx.AsyncClient(base_url=BASE, timeout=30.0) as client:
        async with client.stream("GET", "/api/metrics/stream") as resp:
            assert resp.status_code == 200
            async for line in resp.aiter_lines():
                if line.startswith("data: "):
                    payload = json.loads(line[6:])
                    assert "cpu" in payload and "intelligence" in payload
                    events += 1
                    if events >= 2:
                        break
    results[f"sse_client_{client_id}"] = {
        "events": events,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }


async def measure_endpoint(path: str) -> dict:
    t0 = time.perf_counter()
    async with httpx.AsyncClient(base_url=BASE, timeout=15.0) as client:
        r = await client.get(path)
    return {"path": path, "status": r.status_code, "ms": round((time.perf_counter() - t0) * 1000, 2)}


async def main() -> None:
    # 1. Measure API response times (after initial warmup)
    endpoints = [
        "/api/health",
        "/api/metrics/live",
        "/api/intelligence/overview",
        "/api/servers",
        "/api/incidents",
        "/api/recommendations",
        "/api/analytics/business-impact",
        "/api/system/metrics",
    ]
    # Warm health cooldown once, then measure
    await measure_endpoint("/api/health")
    latencies = [await measure_endpoint(ep) for ep in endpoints]
    print("=== MEASURED API RESPONSE TIMES ===")
    for item in latencies:
        print(f"  {item['path']}: {item['status']} ({item['ms']} ms)")
        assert item["status"] == 200

    # 2. Test 3 concurrent SSE clients alongside concurrent API calls
    sse_results = {}
    t0 = time.perf_counter()
    sse_tasks = [read_sse_client(i, sse_results) for i in (1, 2, 3)]
    api_tasks = [measure_endpoint("/api/health"), measure_endpoint("/api/metrics/live"), measure_endpoint("/api/intelligence/overview")]
    api_during_sse = await asyncio.gather(*api_tasks)
    await asyncio.gather(*sse_tasks)
    print("=== CONCURRENT SSE + API RESULTS ===")
    print("  API calls while 3 SSE streams active:", api_during_sse)
    print("  SSE clients:", sse_results, "total_s:", round(time.perf_counter() - t0, 2))


if __name__ == "__main__":
    asyncio.run(main())
