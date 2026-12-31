"""
InfraMind Lightweight Cross-Platform Monitoring Agent (Windows & Linux).
Collects real OS telemetry using psutil and streams it securely to InfraMind.
"""
import argparse
from collections import deque
import json
import os
import platform
import socket
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
import psutil


_previous_network_sample = None


def network_rates(net, now: float) -> tuple[float, float]:
    """Compute bytes per second from cumulative counters, using monotonic time."""
    global _previous_network_sample
    if net is None:
        _previous_network_sample = None
        return 0.0, 0.0
    previous = _previous_network_sample
    _previous_network_sample = (now, net.bytes_recv, net.bytes_sent)
    if previous is None or now <= previous[0]:
        return 0.0, 0.0
    elapsed = now - previous[0]
    return max(0.0, (net.bytes_recv - previous[1]) / elapsed), max(0.0, (net.bytes_sent - previous[2]) / elapsed)


def collect_snapshot() -> dict:
    mem = psutil.virtual_memory()
    disk_path = "C:\\" if platform.system() == "Windows" else "/"
    disk = psutil.disk_usage(disk_path)
    net = psutil.net_io_counters()
    rx_rate, tx_rate = network_rates(net, time.monotonic())
    load_1m = os.getloadavg()[0] if hasattr(os, "getloadavg") else round((psutil.cpu_percent(interval=None) / 100.0) * (psutil.cpu_count() or 1), 2)
    return {
        "hostname": socket.gethostname(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "cpu": {"utilization_percent": round(psutil.cpu_percent(interval=0.2), 2), "cores": psutil.cpu_count(logical=True) or 1},
        "memory": {"utilization_percent": round(mem.percent, 2), "total_mb": round(mem.total / (1024 * 1024), 2)},
        "disk": {"utilization_percent": round(disk.percent, 2), "total_gb": round(disk.total / (1024 ** 3), 2)},
        "network": {"rx_bytes_per_sec": rx_rate, "tx_bytes_per_sec": tx_rate},
        "system": {"load_1m": float(load_1m)},
    }


def post_json(url: str, payload: dict, api_key: str | None = None, max_retries: int = 3) -> dict:
    data = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "Connection": "close"}
    if api_key:
        headers["X-Agent-Secret"] = api_key

    last_exc: Exception | None = None
    for attempt in range(max_retries):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError:
            raise
        except Exception as exc:
            last_exc = exc
            if attempt < max_retries - 1:
                time.sleep(0.5 * (2 ** attempt))
    raise RuntimeError(f"POST {url} failed after {max_retries} attempts: {last_exc}")


def register_node(base_url: str, api_key: str | None = None) -> str | None:
    hostname = socket.gethostname()
    try:
        ip = socket.gethostbyname(hostname)
    except Exception:
        ip = "127.0.0.1"
    snap = collect_snapshot()
    payload = {
        "hostname": hostname,
        "ip_address": ip,
        "os": f"{platform.system()} {platform.release()}",
        "environment": "production",
        "agent_version": "2.0.0",
        "cpu_cores": snap["cpu"]["cores"],
        "total_memory_mb": int(snap["memory"]["total_mb"]),
        "total_disk_gb": int(snap["disk"]["total_gb"]),
    }
    try:
        res = post_json(f"{base_url}/api/agent/register" if api_key else f"{base_url}/api/servers", payload, api_key)
        return res.get("id")
    except urllib.error.HTTPError as exc:
        if exc.code == 409 and not api_key:
            return hostname
        raise


def run_once(base_url: str, server_id: str, api_key: str | None = None) -> dict:
    snap = collect_snapshot()
    hb = post_json(
        f"{base_url}/api/agent/heartbeat",
        {
            "server_id": server_id,
            "agent_id": f"agent-{socket.gethostname()}",
            "agent_version": "2.0.0",
            "cpu_utilization": snap["cpu"]["utilization_percent"],
            "memory_utilization": snap["memory"]["utilization_percent"],
            "disk_utilization": snap["disk"]["utilization_percent"],
        },
        api_key,
    )
    ingest = post_json(
        f"{base_url}/api/agent/metrics",
        {
            "server_id": server_id,
            "agent_id": f"agent-{socket.gethostname()}",
            "agent_version": "2.0.0",
            "timestamp": snap["timestamp"],
            "telemetry": snap,
        },
        api_key,
    )
    return {"heartbeat": hb, "ingest": ingest}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="InfraMind Cross-Platform Host Agent")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="InfraMind API base URL")
    parser.add_argument("--api-key", default=os.getenv("INFRAMIND_API_KEY"), help="Organization Agent API Key")
    parser.add_argument("--interval", type=int, default=5, help="Collection interval in seconds")
    parser.add_argument("--once", action="store_true", help="Send one sample and exit")
    args = parser.parse_args()

    sid = register_node(args.url, args.api_key) or socket.gethostname()
    offline_buffer = deque(maxlen=100)
    while True:
        snap = collect_snapshot()
        offline_buffer.append(snap)
        while offline_buffer:
            buffered = offline_buffer[0]
            try:
                hb = post_json(
                    f"{args.url}/api/agent/heartbeat",
                    {
                        "server_id": sid,
                        "agent_id": f"agent-{socket.gethostname()}",
                        "agent_version": "2.0.0",
                        "cpu_utilization": buffered["cpu"]["utilization_percent"],
                        "memory_utilization": buffered["memory"]["utilization_percent"],
                        "disk_utilization": buffered["disk"]["utilization_percent"],
                    },
                    args.api_key,
                )
                ingest = post_json(
                    f"{args.url}/api/agent/metrics",
                    {
                        "server_id": sid,
                        "agent_id": f"agent-{socket.gethostname()}",
                        "agent_version": "2.0.0",
                        "timestamp": buffered["timestamp"],
                        "telemetry": buffered,
                    },
                    args.api_key,
                )
                offline_buffer.popleft()
                print(json.dumps({"heartbeat": hb, "ingest": ingest, "buffered_remaining": len(offline_buffer)}))
            except Exception as exc:
                print(json.dumps({"status": "BUFFERED_OFFLINE", "buffered": len(offline_buffer), "error": str(exc)}))
                break
        if args.once:
            break
        time.sleep(args.interval)
