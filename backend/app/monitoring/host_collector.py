import os
import platform
import socket
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import psutil
from backend.app.core.logging import logger


class HostTelemetryCollector:
    """
    Real-Time Host Telemetry Collector.
    Collects actual operating system and kernel telemetry directly using `psutil`.
    Strictly zero mock metrics.
    """
    def __init__(self) -> None:
        self.hostname = socket.gethostname()
        self.os_platform = platform.system()
        self.os_version = platform.version()
        self.os_release = platform.release()
        self.architecture = platform.machine()
        self.boot_time = psutil.boot_time()
        self._last_disk_io = psutil.disk_io_counters()
        self._last_net_io = psutil.net_io_counters()
        self._last_io_time = time.time()
        # Prime psutil CPU counters so the first live reading is accurate
        psutil.cpu_percent(interval=None)
        psutil.cpu_percent(interval=None, percpu=True)

    def get_host_metadata(self) -> Dict[str, Any]:
        """Collect static and semi-static host hardware and OS specifications."""
        try:
            ip_address = socket.gethostbyname(self.hostname)
        except Exception:
            ip_address = "127.0.0.1"

        return {
            "hostname": self.hostname,
            "ip_address": ip_address,
            "os": f"{self.os_platform} {self.os_release}",
            "os_family": self.os_platform.lower(),
            "architecture": self.architecture,
            "cpu_physical_cores": psutil.cpu_count(logical=False) or 1,
            "cpu_logical_cores": psutil.cpu_count(logical=True) or 1,
            "total_memory_mb": round(psutil.virtual_memory().total / (1024 * 1024), 2),
            "total_disk_gb": round(psutil.disk_usage("/" if self.os_platform != "Windows" else "C:\\").total / (1024 * 1024 * 1024), 2),
            "boot_time": datetime.fromtimestamp(self.boot_time, tz=timezone.utc).isoformat(),
        }

    def collect_live_telemetry(self, include_processes: bool = True, max_processes: int = 10) -> Dict[str, Any]:
        """
        Collect real, instantaneous snapshot of all system telemetry metrics.
        """
        now = datetime.now(timezone.utc)
        current_time = time.time()
        time_delta = max(current_time - self._last_io_time, 0.001)

        # 1. CPU Telemetry
        cpu_percent = psutil.cpu_percent(interval=None)
        per_core_percent = psutil.cpu_percent(interval=None, percpu=True)
        cpu_freq = psutil.cpu_freq()

        # 2. Memory Telemetry
        mem = psutil.virtual_memory()
        swap = psutil.swap_memory()

        # 3. Disk Telemetry
        disk_path = "/" if self.os_platform != "Windows" else "C:\\"
        disk_usage = psutil.disk_usage(disk_path)
        disk_io = psutil.disk_io_counters()

        # Calculate Disk I/O Rate (Bytes/sec)
        disk_read_bytes_sec = 0.0
        disk_write_bytes_sec = 0.0
        if disk_io and self._last_disk_io:
            disk_read_bytes_sec = round((disk_io.read_bytes - self._last_disk_io.read_bytes) / time_delta, 2)
            disk_write_bytes_sec = round((disk_io.write_bytes - self._last_disk_io.write_bytes) / time_delta, 2)
        self._last_disk_io = disk_io

        # 4. Network Telemetry
        net_io = psutil.net_io_counters()
        net_rx_bytes_sec = 0.0
        net_tx_bytes_sec = 0.0
        if net_io and self._last_net_io:
            net_rx_bytes_sec = round((net_io.bytes_recv - self._last_net_io.bytes_recv) / time_delta, 2)
            net_tx_bytes_sec = round((net_io.bytes_sent - self._last_net_io.bytes_sent) / time_delta, 2)
        self._last_net_io = net_io
        self._last_io_time = current_time

        # 5. System Load
        if hasattr(os, "getloadavg"):
            load_1, load_5, load_15 = os.getloadavg()
        else:
            # Emulated load estimate for platforms without getloadavg (e.g. Windows) based on CPU active ratio
            load_1 = round(cpu_percent / 100.0 * (psutil.cpu_count() or 1), 2)
            load_5 = load_1
            load_15 = load_1

        uptime_seconds = round(current_time - self.boot_time, 1)

        # 6. Top Processes (Sorted by CPU utilization, excluding OS idle pseudo-processes)
        processes: List[Dict[str, Any]] = []
        logical_cores = psutil.cpu_count(logical=True) or 1
        if include_processes:
            try:
                for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent", "status", "num_threads"]):
                    try:
                        p_info = proc.info
                        pid = p_info.get("pid")
                        name = p_info.get("name") or "unknown"
                        if pid == 0 or name.lower() in ("system idle process", "idle"):
                            continue
                        if p_info and p_info.get("cpu_percent") is not None:
                            normalized_cpu = min(round(p_info["cpu_percent"] / logical_cores, 2), 100.0)
                            processes.append({
                                "pid": pid,
                                "name": name,
                                "cpu_percent": normalized_cpu,
                                "memory_percent": round(p_info.get("memory_percent") or 0.0, 2),
                                "status": p_info.get("status") or "running",
                                "threads": p_info.get("num_threads") or 1,
                            })
                    except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                        continue
                # Sort descending by CPU then take top N
                processes = sorted(processes, key=lambda p: p["cpu_percent"], reverse=True)[:max_processes]
            except Exception as proc_exc:
                logger.warning(f"Error enumerating host processes: {proc_exc}")

        return {
            "timestamp": now.isoformat(),
            "hostname": self.hostname,
            "uptime_seconds": uptime_seconds,
            "cpu": {
                "utilization_percent": round(cpu_percent, 2),
                "per_core_percent": [round(c, 2) for c in per_core_percent],
                "current_freq_mhz": round(cpu_freq.current, 1) if cpu_freq else None,
                "cores": len(per_core_percent),
            },
            "memory": {
                "total_mb": round(mem.total / (1024 * 1024), 2),
                "available_mb": round(mem.available / (1024 * 1024), 2),
                "used_mb": round(mem.used / (1024 * 1024), 2),
                "utilization_percent": round(mem.percent, 2),
                "swap_total_mb": round(swap.total / (1024 * 1024), 2),
                "swap_used_mb": round(swap.used / (1024 * 1024), 2),
                "swap_utilization_percent": round(swap.percent, 2),
            },
            "disk": {
                "mount_point": disk_path,
                "total_gb": round(disk_usage.total / (1024 * 1024 * 1024), 2),
                "used_gb": round(disk_usage.used / (1024 * 1024 * 1024), 2),
                "free_gb": round(disk_usage.free / (1024 * 1024 * 1024), 2),
                "utilization_percent": round(disk_usage.percent, 2),
                "read_bytes_per_sec": disk_read_bytes_sec,
                "write_bytes_per_sec": disk_write_bytes_sec,
            },
            "network": {
                "rx_bytes_per_sec": net_rx_bytes_sec,
                "tx_bytes_per_sec": net_tx_bytes_sec,
                "total_bytes_recv": net_io.bytes_recv if net_io else 0,
                "total_bytes_sent": net_io.bytes_sent if net_io else 0,
                "errors_in": net_io.errin if net_io else 0,
                "errors_out": net_io.errout if net_io else 0,
            },
            "system": {
                "load_1m": load_1,
                "load_5m": load_5,
                "load_15m": load_15,
            },
            "top_processes": processes,
        }


# Global host collector instance
host_collector = HostTelemetryCollector()
