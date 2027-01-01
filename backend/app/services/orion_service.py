import json
from typing import Any, Dict, List, Optional
import httpx
from backend.app.core.config import settings
from backend.app.core.logging import logger


class OrionIntelligenceService:
    """
    Orion Intelligence Engine.
    The core reasoning, investigation, and incident explanation layer of InfraMind.
    Grounds all analysis strictly in verified infrastructure telemetry without hallucination.
    """
    SYSTEM_PROMPT = """You are Orion, the Senior SRE Intelligence and Investigation Engine for InfraMind.
You receive structured, verified infrastructure telemetry JSON containing current metrics, learned baselines, anomalies, forecasts, and topology relationships.

CRITICAL OPERATIONAL RULES:
1. Ground your analysis ONLY on the provided JSON telemetry context.
2. NEVER invent metrics, numbers, CPU/RAM percentages, error codes, deployments, or incidents that are not in the context.
3. Clearly structure your response into these exact 4 sections:
   - ORION OBSERVED FACTS: (Quantitative state, metric deviations, top process consumers)
   - ORION MODEL PREDICTIONS: (5m/15m/30m forecast trends and risk trajectory)
   - ORION ROOT CAUSE HYPOTHESES: (Candidate explanations with confidence score 0-100% and cited evidence)
   - ORION RECOMMENDED INVESTIGATION: (Concrete, non-destructive SRE action items)
4. If the telemetry context is missing or insufficient to establish a root cause, explicitly state: 'Insufficient evidence to determine the root cause.'
5. You have NO direct execution permissions. Never suggest arbitrary or unsafe shell execution."""

    @classmethod
    async def query_llm_if_available(cls, user_prompt: str, context_json: Dict[str, Any]) -> Optional[str]:
        """
        Call OpenAI API if OPENAI_API_KEY is configured in backend settings.
        """
        api_key = settings.OPENAI_API_KEY
        if not api_key:
            return None

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": settings.ORION_MODEL,
                        "messages": [
                            {"role": "system", "content": cls.SYSTEM_PROMPT},
                            {
                                "role": "user",
                                "content": f"User Investigation Query: {user_prompt}\n\nVerified Infrastructure Context:\n{json.dumps(context_json, indent=2)}"
                            }
                        ],
                        "temperature": 0.2,
                    }
                )
                if response.status_code == 200:
                    data = response.json()
                    return data["choices"][0]["message"]["content"]
                else:
                    logger.warning(f"OpenAI API call returned status {response.status_code}: {response.text}")
                    return None
        except Exception as exc:
            logger.warning(f"Orion LLM query fallback due to API error: {exc}")
            return None

    @classmethod
    async def investigate(
        cls,
        query: str,
        hostname: str,
        live_telemetry: Dict[str, Any],
        anomalies: List[Dict[str, Any]],
        forecast_data: Dict[str, Any],
        active_incidents: List[Dict[str, Any]],
        dependencies: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Synthesize verified telemetry context and produce Orion Investigation Analysis.
        Uses OpenAI LLM if configured, otherwise executes deterministic grounded reasoning.
        """
        cpu = live_telemetry.get("cpu", {}).get("utilization_percent", 0.0)
        mem = live_telemetry.get("memory", {}).get("utilization_percent", 0.0)
        disk = live_telemetry.get("disk", {}).get("utilization_percent", 0.0)
        top_procs = live_telemetry.get("top_processes", [])
        top_proc = top_procs[0] if top_procs else None

        context_payload = {
            "hostname": hostname,
            "current_telemetry": {
                "cpu_percent": cpu,
                "memory_percent": mem,
                "disk_percent": disk,
                "load_1m": live_telemetry.get("system", {}).get("load_1m", 0.0),
                "top_process": top_proc,
            },
            "anomalies": anomalies,
            "forecast_horizons": forecast_data,
            "active_incidents": active_incidents,
            "dependencies": dependencies or [],
        }

        # Attempt OpenAI completion if API key is present
        llm_analysis = await cls.query_llm_if_available(query, context_payload)

        # 1. Observed Facts
        observed_facts = [
            f"Host '{hostname}' current telemetry: CPU {cpu}%, Memory {mem}%, Disk {disk}%.",
        ]
        if top_proc:
            observed_facts.append(f"Primary CPU consumer is PID {top_proc.get('pid', 'N/A')} ({top_proc.get('name')}) at {top_proc.get('cpu_percent')}% CPU.")
        else:
            observed_facts.append("Process-level CPU measurements are unavailable.")
        if anomalies:
            observed_facts.append(
                f"Active anomaly detected on metric '{anomalies[0].get('metric_name', 'cpu')}': {anomalies[0].get('explanation', 'Deviation from baseline.')}"
            )
        else:
            observed_facts.append("No anomaly events are present in the available context.")

        # 2. Predictions
        pred_30m = forecast_data.get(30, {}).get("predicted_value", cpu)
        pred_5m = forecast_data.get(5, {}).get("predicted_value", cpu)
        predictions = [
            f"30-minute demand forecast projects CPU utilization at ~{pred_30m}% (5m projection: {pred_5m}%).",
        ] if forecast_data else []
        if forecast_data and pred_30m >= 85.0:
            predictions.append("High probability of sustained resource pressure within the next 30 minutes.")

        # 3. Root Cause Hypotheses
        hypotheses = []
        if cpu >= 80.0 and top_proc:
            hypotheses.append({
                "candidate": f"CPU saturation driven by process '{top_proc.get('name')}'",
                "confidence": 0.88,
                "evidence": f"Process '{top_proc.get('name')}' accounts for {top_proc.get('cpu_percent')}% host utilization.",
            })
        elif cpu >= 80.0:
            hypotheses.append({"candidate": "CPU resource pressure; process cause unknown", "confidence": 0.6, "evidence": f"Observed CPU utilization is {cpu}%; per-process measurements are unavailable."})
        if mem >= 85.0:
            hypotheses.append({
                "candidate": "Memory pressure / Working set expansion",
                "confidence": 0.82,
                "evidence": f"Memory utilization reached {mem}%, approaching system buffer limit.",
            })
        if not hypotheses:
            hypotheses.append({
                "candidate": "No high CPU or memory pressure observed in this sample",
                "confidence": 0.7,
                "evidence": "Observed CPU and memory utilization are below the configured pressure thresholds; this does not establish overall service health.",
            })

        # 4. Recommended SRE Actions
        recommendations = []
        if cpu >= 80.0 and top_proc:
            recommendations.append(f"Inspect process PID {top_proc.get('pid')} or evaluate horizontal scaling.")
        elif cpu >= 80.0:
            recommendations.append("Inspect high-CPU processes on the monitored server or evaluate horizontal scaling.")
        if mem >= 85.0:
            recommendations.append("Execute cache flush or inspect memory allocation leaks.")
        if not recommendations:
            recommendations.append("Continue standard telemetry monitoring; no intervention required.")

        # 5. Orion 2.0 Enterprise Fields (strictly evidence-grounded)
        similar_incidents = [
            {"id": inc.get("id"), "title": inc.get("title"), "severity": inc.get("severity"), "status": inc.get("status")}
            for inc in active_incidents[:5]
        ]
        affected_infra = [
            dep.get("name", dep.get("target", "Unknown"))
            for dep in (dependencies or [])
            if isinstance(dep, dict)
        ] or [hostname]

        if cpu >= 90.0 or mem >= 95.0:
            severity_class = "P1_CRITICAL"
        elif cpu >= 80.0 or mem >= 85.0:
            severity_class = "P2_HIGH"
        elif anomalies:
            severity_class = "P3_MEDIUM"
        else:
            severity_class = "P4_LOW"

        known_uncertainties = []
        if not forecast_data:
            known_uncertainties.append("Insufficient telemetry history for a demand forecast.")
        if not top_proc:
            known_uncertainties.append("No process-level CPU measurements were supplied by the agent.")
        if not anomalies:
            known_uncertainties.append("No active anomaly events recorded in the current evaluation window.")
        if not dependencies:
            known_uncertainties.append("Downstream Digital Twin dependencies were not supplied in this query context.")
        if not settings.OPENAI_API_KEY:
            known_uncertainties.append("External LLM synthesis disabled (OPENAI_API_KEY not configured); deterministic SRE engine active.")

        proposed_remediation = []
        if cpu >= 80.0 and top_proc:
            proposed_remediation.append({
                "action_type": "THROTTLE_OR_RESTART_PROCESS",
                "target": f"PID {top_proc.get('pid')} ({top_proc.get('name')})",
                "requires_approval": True,
                "risk_level": "MEDIUM" if cpu >= 90.0 else "LOW",
            })
        if mem >= 85.0:
            proposed_remediation.append({
                "action_type": "FLUSH_IN_MEMORY_BUFFERS",
                "target": "System Cache / Buffers",
                "requires_approval": True,
                "risk_level": "LOW",
            })

        avg_conf = round(sum(h["confidence"] for h in hypotheses) / max(len(hypotheses), 1), 2)

        return {
            "engine": "Orion Intelligence",
            "engine_version": "2.0",
            "query": query,
            "target_host": hostname,
            "observed_facts": observed_facts,
            "predictions": predictions,
            "hypotheses": hypotheses,
            "recommended_investigations": recommendations,
            "llm_analysis": llm_analysis,
            "grounding_status": "VERIFIED_INFRASTRUCTURE_CONTEXT",
            # Orion 2.0 structured contract
            "observed_evidence": observed_facts,
            "affected_infrastructure": affected_infra,
            "possible_root_causes": hypotheses,
            "prediction_confidence": avg_conf,
            "supporting_metrics": context_payload["current_telemetry"],
            "recommended_investigation_steps": recommendations,
            "proposed_remediation": proposed_remediation,
            "known_uncertainties": known_uncertainties,
            "severity_classification": severity_class,
            "similar_historical_incidents": similar_incidents,
        }
