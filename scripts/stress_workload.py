"""
Controlled Workload Generator for Real-Infrastructure Validation.
Generates genuine CPU and memory load on the local machine for empirical testing of
InfraMind telemetry capture, Isolation Forest anomaly detection, and Orion investigation.
"""

import math
import multiprocessing
import sys
import time


def cpu_stress_worker(duration_seconds: float) -> None:
    """CPU-intensive math loop to create genuine OS CPU saturation."""
    end_time = time.time() + duration_seconds
    while time.time() < end_time:
        _ = [math.sqrt(i) * math.sin(i) for i in range(1000)]


def run_controlled_workload(duration_seconds: int = 15, num_cores: int = 2) -> None:
    print(f"[InfraMind Stress Test] Starting controlled workload: {num_cores} cores for {duration_seconds}s...")
    processes = []
    for i in range(num_cores):
        p = multiprocessing.Process(target=cpu_stress_worker, args=(duration_seconds,), name=f"InfraMind-StressWorker-{i}")
        p.start()
        processes.append(p)

    for p in processes:
        p.join()
    print("[InfraMind Stress Test] Controlled workload completed. System returning to nominal baseline.")


if __name__ == "__main__":
    duration = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    cores = int(sys.argv[2]) if len(sys.argv) > 2 else min(multiprocessing.cpu_count(), 4)
    run_controlled_workload(duration_seconds=duration, num_cores=cores)
