from typing import Any, Dict, List, Optional


class RiskAssessmentEngine:
    """
    Explainable Infrastructure Risk Scoring Engine.
    Combines instantaneous saturation, baseline anomalies, future forecast trajectories,
    and server state into a normalized 0-100 composite risk index.
    """
    @staticmethod
    def calculate_risk_score(
        cpu_utilization: float,
        memory_utilization: float,
        disk_utilization: float,
        anomaly_score: float,
        forecast_30m_cpu: float,
        is_server_offline: bool = False
    ) -> Dict[str, Any]:
        """
        Calculate composite risk score and generate explainable contributing evidence.
        Score Ranges:
          0 - 30:  LOW RISK (Nominal operation)
          31 - 65: MEDIUM RISK (Elevated telemetry / Warning)
          66 - 85: HIGH RISK (Degraded capacity / Anomaly active)
          86 - 100: CRITICAL RISK (Saturation imminent or server offline)
        """
        if is_server_offline:
            return {
                "risk_score": 100.0,
                "severity": "CRITICAL",
                "contributing_factors": ["Server node is OFFLINE or heartbeat timed out"],
                "confidence": 1.0,
            }

        score = 0.0
        factors: List[str] = []

        # 1. Current Resource Saturation (Weight: 40%)
        max_utilization = max(cpu_utilization, memory_utilization, disk_utilization)
        if max_utilization >= 90.0:
            score += 40.0
            factors.append(f"Severe resource saturation detected (Max utilization: {max_utilization}%)")
        elif max_utilization >= 75.0:
            score += 25.0
            factors.append(f"Elevated resource utilization (Max utilization: {max_utilization}%)")
        elif max_utilization >= 50.0:
            score += 10.0

        # 2. Anomaly Score Impact (Weight: 30%)
        if anomaly_score >= 0.8:
            score += 30.0
            factors.append(f"High statistical/ML anomaly divergence (Score: {anomaly_score})")
        elif anomaly_score >= 0.6:
            score += 18.0
            factors.append(f"Moderate anomaly deviation (Score: {anomaly_score})")
        elif anomaly_score >= 0.4:
            score += 8.0

        # 3. Forecast Trajectory (Weight: 30%)
        if forecast_30m_cpu >= 90.0:
            score += 30.0
            factors.append(f"30-minute forecast projects capacity exhaustion ({forecast_30m_cpu}%)")
        elif forecast_30m_cpu >= 80.0:
            score += 18.0
            factors.append(f"30-minute forecast indicates growing pressure ({forecast_30m_cpu}%)")
        elif forecast_30m_cpu > cpu_utilization + 15.0:
            score += 10.0
            factors.append("Upward resource trajectory observed")

        final_score = min(round(score, 1), 100.0)

        # Map to severity
        if final_score >= 85.0:
            severity = "CRITICAL"
        elif final_score >= 65.0:
            severity = "HIGH"
        elif final_score >= 35.0:
            severity = "MEDIUM"
        else:
            severity = "LOW"

        if not factors:
            factors.append("Infrastructure telemetry operating within healthy baseline tolerances")

        return {
            "risk_score": final_score,
            "severity": severity,
            "contributing_factors": factors,
            "confidence": round(0.85 + (0.1 if len(factors) > 1 else 0.0), 2),
        }
