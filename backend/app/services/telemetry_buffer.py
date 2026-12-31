import asyncio
from collections import deque
from datetime import datetime, timezone
import time
from typing import Any, Deque, Dict, List, Optional, Tuple
from backend.app.core.logging import logger
from backend.app.monitoring.host_collector import host_collector


class TelemetryDataPoint:
    """Single immutable telemetry measurement point."""
    __slots__ = ("timestamp", "value")

    def __init__(self, timestamp: datetime, value: float) -> None:
        self.timestamp = timestamp
        self.value = value


class TelemetryBufferService:
    """
    In-Memory High-Frequency Telemetry Ring Buffer & Telemetry Freshness Tracker.
    Stores genuine time-series telemetry samples collected from real host infrastructure.
    Strictly zero synthetic fallbacks.
    """
    def __init__(self, max_points_per_metric: int = 1000) -> None:
        self.max_points = max_points_per_metric
        # Structure: buffers[hostname][metric_name] = deque([TelemetryDataPoint, ...])
        self._buffers: Dict[str, Dict[str, Deque[TelemetryDataPoint]]] = {}
        self._last_sample_times: Dict[str, float] = {}
        self._latest_by_host: Dict[str, Dict[str, Any]] = {}
        self.latest_telemetry: Optional[Dict[str, Any]] = None
        self._subscribers: List[asyncio.Queue] = []
        self._worker_task: Optional[asyncio.Task] = None
        self._is_running: bool = False

    def record_sample(self, hostname: str, telemetry: Dict[str, Any], update_primary: bool = True) -> None:
        """
        Ingest actual telemetry snapshot from host collector or remote agent into the sliding ring buffer.
        """
        now = datetime.now(timezone.utc)
        curr_time = time.time()
        self._last_sample_times[hostname] = curr_time
        normalized = {"hostname": hostname, **telemetry}
        self._latest_by_host[hostname] = normalized
        if update_primary:
            self.latest_telemetry = normalized

        if hostname not in self._buffers:
            self._buffers[hostname] = {
                "cpu_utilization": deque(maxlen=self.max_points),
                "memory_utilization": deque(maxlen=self.max_points),
                "disk_utilization": deque(maxlen=self.max_points),
                "load_1m": deque(maxlen=self.max_points),
                "net_rx_kbps": deque(maxlen=self.max_points),
                "net_tx_kbps": deque(maxlen=self.max_points),
            }

        buf = self._buffers[hostname]

        # Ingest real values
        cpu_val = float(telemetry.get("cpu", {}).get("utilization_percent", 0.0))
        mem_val = float(telemetry.get("memory", {}).get("utilization_percent", 0.0))
        disk_val = float(telemetry.get("disk", {}).get("utilization_percent", 0.0))
        load_val = float(telemetry.get("system", {}).get("load_1m", 0.0))
        rx_val = float(telemetry.get("network", {}).get("rx_bytes_per_sec", 0.0)) / 1024.0
        tx_val = float(telemetry.get("network", {}).get("tx_bytes_per_sec", 0.0)) / 1024.0

        buf["cpu_utilization"].append(TelemetryDataPoint(now, cpu_val))
        buf["memory_utilization"].append(TelemetryDataPoint(now, mem_val))
        buf["disk_utilization"].append(TelemetryDataPoint(now, disk_val))
        buf["load_1m"].append(TelemetryDataPoint(now, load_val))
        buf["net_rx_kbps"].append(TelemetryDataPoint(now, rx_val))
        buf["net_tx_kbps"].append(TelemetryDataPoint(now, tx_val))

    def get_metric_history(
        self,
        hostname: str,
        metric_name: str,
        max_samples: int = 100
    ) -> List[float]:
        """
        Get the most recent N measured metric samples as raw floats.
        """
        if hostname not in self._buffers or metric_name not in self._buffers[hostname]:
            return []
        deque_obj = self._buffers[hostname][metric_name]
        items = list(deque_obj)
        if max_samples:
            items = items[-max_samples:]
        return [p.value for p in items]

    def get_time_series_points(
        self,
        hostname: str,
        metric_name: str,
        max_samples: int = 60
    ) -> List[Dict[str, Any]]:
        """
        Get formatted historical data points with ISO timestamps.
        """
        if hostname not in self._buffers or metric_name not in self._buffers[hostname]:
            return []
        deque_obj = self._buffers[hostname][metric_name]
        items = list(deque_obj)[-max_samples:]
        return [{"timestamp": p.timestamp.isoformat(), "value": round(p.value, 2)} for p in items]

    def is_stale(self, hostname: str, timeout_seconds: int = 30) -> Tuple[bool, Optional[str]]:
        """
        Evaluates whether telemetry from this host is stale or disconnected.
        Returns: (is_stale, last_seen_iso_or_none)
        """
        if hostname not in self._last_sample_times:
            return True, None
        last_time = self._last_sample_times[hostname]
        elapsed = time.time() - last_time
        last_dt = datetime.fromtimestamp(last_time, tz=timezone.utc).isoformat()
        return elapsed > timeout_seconds, last_dt

    async def register_stream_subscriber(self) -> asyncio.Queue:
        """Register an async queue for live SSE streaming."""
        queue: asyncio.Queue = asyncio.Queue(maxsize=50)
        self._subscribers.append(queue)
        return queue

    def unregister_stream_subscriber(self, queue: asyncio.Queue) -> None:
        """Remove subscriber queue."""
        if queue in self._subscribers:
            self._subscribers.remove(queue)

    async def _broadcast_to_subscribers(self, payload: Dict[str, Any]) -> None:
        """Broadcast live telemetry payload to all active SSE client queues."""
        dead_queues = []
        for q in self._subscribers:
            try:
                if q.full():
                    try:
                        q.get_nowait()
                    except Exception:
                        pass
                q.put_nowait(payload)
            except Exception:
                dead_queues.append(q)

        for dead_q in dead_queues:
            self.unregister_stream_subscriber(dead_q)

    async def start_telemetry_collector_worker(self, interval_seconds: float = 3.0) -> None:
        """
        Background worker that continuously samples the real host telemetry,
        populates the time-series ring buffer, and broadcasts to live streams.
        """
        if self._is_running:
            return
        self._is_running = True
        logger.info(f"Starting Host Telemetry Background Sampling Worker (Interval: {interval_seconds}s)...")

        try:
            # Initial seed of 3 immediate measurements to warm the buffer on startup
            for _ in range(3):
                sample = await asyncio.to_thread(host_collector.collect_live_telemetry, True)
                self.record_sample(sample["hostname"], sample)
                await asyncio.sleep(0.05)

            while self._is_running:
                try:
                    sample = await asyncio.to_thread(host_collector.collect_live_telemetry, True)
                    self.record_sample(sample["hostname"], sample)
                    enriched = await asyncio.to_thread(self._build_stream_payload, sample)
                    await self._broadcast_to_subscribers(enriched)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    logger.error(f"Error in telemetry background worker: {exc}")
                await asyncio.sleep(interval_seconds)
        except asyncio.CancelledError:
            logger.info("Telemetry background worker cancelled cleanly.")
        finally:
            self._is_running = False

    def _build_stream_payload(self, sample: Dict[str, Any]) -> Dict[str, Any]:
        """Enrich a live telemetry snapshot with real-time baseline, anomaly, forecast, risk, and series."""
        hostname = sample["hostname"]
        cpu = float(sample.get("cpu", {}).get("utilization_percent", 0.0))
        mem = float(sample.get("memory", {}).get("utilization_percent", 0.0))
        disk = float(sample.get("disk", {}).get("utilization_percent", 0.0))

        cpu_history = self.get_metric_history(hostname, "cpu_utilization", max_samples=60) or [cpu]
        try:
            from backend.app.services.anomaly_service import anomaly_service
            from backend.app.services.baseline_service import BaselineEngine
            from backend.app.services.forecast_service import ForecastingEngine
            from backend.app.services.risk_service import RiskAssessmentEngine

            baseline = BaselineEngine.compute_statistical_profile(cpu_history)
            is_anomaly, anomaly_score, severity, explanation = anomaly_service.evaluate_metric(
                server_id=hostname,
                metric_name="cpu_utilization",
                current_value=cpu,
                baseline_profile=baseline,
            )
            forecast = ForecastingEngine.forecast_horizons(cpu_history)
            risk = RiskAssessmentEngine.calculate_risk_score(
                cpu_utilization=cpu,
                memory_utilization=mem,
                disk_utilization=disk,
                anomaly_score=anomaly_score if is_anomaly else 0.05,
                forecast_30m_cpu=forecast[30]["predicted_value"],
                is_server_offline=False,
            )
            intelligence = {
                "baseline": baseline,
                "anomaly": {
                    "is_anomaly": is_anomaly,
                    "anomaly_score": anomaly_score,
                    "severity": severity.value,
                    "explanation": explanation,
                },
                "forecast": forecast,
                "risk_assessment": risk,
                "recent_time_series": {
                    "cpu": self.get_time_series_points(hostname, "cpu_utilization", max_samples=30),
                    "memory": self.get_time_series_points(hostname, "memory_utilization", max_samples=30),
                },
            }
        except Exception as exc:
            logger.debug(f"Stream intelligence enrichment skipped: {exc}")
            intelligence = None

        return {
            **sample,
            "intelligence": intelligence,
        }

    def stop_telemetry_collector_worker(self) -> None:
        """Stop background worker cleanly."""
        self._is_running = False
        if self._worker_task:
            self._worker_task.cancel()
        logger.info("Host Telemetry Background Sampling Worker stopped.")


# Global Telemetry Buffer instance
telemetry_buffer = TelemetryBufferService()
