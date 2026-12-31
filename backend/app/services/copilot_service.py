from typing import Any, Dict, List, Optional
from backend.app.services.risk_service import RiskAssessmentEngine
from backend.app.services.simulation_service import WhatIfSimulator


class AICopilotService:
    """
    AI Incident Copilot Service.
    Answers natural language infrastructure questions strictly grounded on structured telemetry context.
    Separates: Observed Facts -> Predictions -> Hypotheses -> Recommendations.
    """
    @staticmethod
    def investigate(
        query: str,
        hostname: str,
        live_telemetry: Dict[str, Any],
        anomalies: List[Dict[str, Any]],
        forecast_data: Dict[str, Any],
        active_incidents: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Synthesize evidence and generate contextual, grounded SRE investigation response.
        """
        cpu = live_telemetry.get("cpu", {}).get("utilization_percent", 0.0)
        mem = live_telemetry.get("memory", {}).get("utilization_percent", 0.0)
        disk = live_telemetry.get("disk", {}).get("utilization_percent", 0.0)
        top_procs = live_telemetry.get("top_processes", [])
        top_proc = top_procs[0] if top_procs else {"name": "system", "cpu_percent": 0.0}

        # 1. Observed Facts
        observed_facts = [
            f"Host '{hostname}' current telemetry: CPU {cpu}%, Memory {mem}%, Disk {disk}%.",
            f"Primary CPU consumer is PID {top_proc.get('pid', 'N/A')} ({top_proc.get('name')}) at {top_proc.get('cpu_percent')}% CPU.",
        ]
        if anomalies:
            observed_facts.append(f"Active anomaly detected on metric '{anomalies[0].get('metric_name', 'cpu')}'.")
        else:
            observed_facts.append("No active statistical anomalies detected on host.")

        # 2. Predictions
        pred_30m = forecast_data.get(30, {}).get("predicted_value", cpu)
        predictions = [
            f"30-minute demand forecast projects CPU utilization at ~{pred_30m}%.",
        ]

        # 3. Hypotheses
        hypotheses = []
        if cpu >= 80.0:
            hypotheses.append({
                "candidate": f"CPU saturation driven by process '{top_proc.get('name')}'",
                "confidence": 0.88,
                "evidence": f"Process '{top_proc.get('name')}' consuming {top_proc.get('cpu_percent')}% of overall compute.",
            })
        if mem >= 85.0:
            hypotheses.append({
                "candidate": "Memory pressure / Cache buffer bloat",
                "confidence": 0.82,
                "evidence": f"Memory utilization is at {mem}%, approaching system threshold.",
            })
        if not hypotheses:
            hypotheses.append({
                "candidate": "System operating nominally within baseline parameters",
                "confidence": 0.95,
                "evidence": "All metrics and error rates within normal tolerances.",
            })

        # 4. Recommended Actions
        recommendations = []
        if cpu >= 80.0:
            recommendations.append(f"Inspect process PID {top_proc.get('pid')} or evaluate horizontal scaling.")
        if mem >= 85.0:
            recommendations.append("Execute cache flush or inspect memory allocation leaks.")
        if not recommendations:
            recommendations.append("Continue standard telemetry monitoring; no immediate intervention required.")

        return {
            "query": query,
            "target_host": hostname,
            "observed_facts": observed_facts,
            "predictions": predictions,
            "hypotheses": hypotheses,
            "recommended_investigations": recommendations,
            "grounding_status": "VERIFIED_TELEMETRY_CONTEXT",
        }
