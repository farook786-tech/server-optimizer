from typing import Any, Dict


class WhatIfSimulator:
    """
    What-If Infrastructure Simulator.
    Simulates resource impact under hypothetical traffic scaling, node failure, or capacity reduction scenarios.
    All outputs are explicitly labeled as SIMULATION / ESTIMATE.
    """
    @staticmethod
    def simulate_traffic_scaling(
        current_cpu_percent: float,
        current_memory_percent: float,
        current_load_1m: float,
        traffic_delta_percent: float
    ) -> Dict[str, Any]:
        """
        Simulate effects of traffic variance (e.g. +50% or -20% traffic surge).
        """
        multiplier = 1.0 + (traffic_delta_percent / 100.0)

        # CPU scaling curve: sublinear up to 70%, nonlinear above 70% due to thread contention
        if current_cpu_percent < 70:
            est_cpu = round(min(current_cpu_percent * multiplier, 100.0), 1)
        else:
            est_cpu = round(min(current_cpu_percent * (multiplier ** 1.25), 100.0), 1)

        # Memory scaling: working set expands with concurrency
        est_mem = round(min(current_memory_percent * (1.0 + (traffic_delta_percent / 200.0)), 100.0), 1)

        # System load scales directly with throughput
        est_load = round(current_load_1m * multiplier, 2)

        # Estimate latency multiplier based on queuing theory M/M/1 approximation
        util_ratio = max(min(est_cpu / 100.0, 0.99), 0.01)
        latency_factor = round(1.0 / (1.0 - util_ratio) / (1.0 / (1.0 - max(min(current_cpu_percent / 100.0, 0.99), 0.01))), 2)
        latency_factor = max(min(latency_factor, 10.0), 0.5)

        # Risk calculation
        if est_cpu >= 90.0 or est_mem >= 92.0:
            risk = "CRITICAL"
            recommendation = "Additional compute instances or horizontal auto-scaling required prior to traffic surge."
        elif est_cpu >= 75.0 or est_mem >= 80.0:
            risk = "HIGH"
            recommendation = "Capacity pressure expected. Pre-warm caches and monitor latency degradation."
        else:
            risk = "LOW"
            recommendation = "Current infrastructure capacity is sufficient to absorb simulated load."

        return {
            "mode": "SIMULATION / ESTIMATE",
            "traffic_delta_percent": traffic_delta_percent,
            "baseline": {
                "cpu_percent": current_cpu_percent,
                "memory_percent": current_memory_percent,
                "load_1m": current_load_1m,
            },
            "projected": {
                "estimated_cpu_percent": est_cpu,
                "estimated_memory_percent": est_mem,
                "estimated_load_1m": est_load,
                "estimated_latency_multiplier": latency_factor,
            },
            "risk_assessment": risk,
            "capacity_recommendation": recommendation,
        }
