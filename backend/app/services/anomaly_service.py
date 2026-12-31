from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple
import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.logging import logger
from backend.app.models.anomaly import AnomalyEvent, AnomalySeverity
from backend.app.services.baseline_service import BaselineEngine


class AnomalyDetectionService:
    """
    ML & Statistical Anomaly Detection Service.
    Combines Isolation Forest scoring with statistical baseline threshold comparisons.
    """
    def __init__(self) -> None:
        self._models: Dict[str, IsolationForest] = {}

    def fit_model(self, model_key: str, training_data: List[float]) -> IsolationForest:
        """Fit an Isolation Forest model on real historical metric sequence."""
        if not training_data:
            training_data = [0.0]
        
        # If few samples, duplicate real observations to meet estimator minimums without synthetic fake data
        if len(training_data) < 10:
            training_data = (training_data * (10 // len(training_data) + 1))[:20]

        X = np.array(training_data).reshape(-1, 1)
        model = IsolationForest(
            n_estimators=50,
            contamination=0.05,
            random_state=42
        )
        model.fit(X)
        self._models[model_key] = model
        return model

    def evaluate_metric(
        self,
        server_id: str,
        metric_name: str,
        current_value: float,
        baseline_profile: dict
    ) -> Tuple[bool, float, AnomalySeverity, str]:
        """
        Evaluate if a metric value is anomalous.
        Returns: (is_anomaly, anomaly_score, severity, explanation)
        """
        model_key = f"{server_id}:{metric_name}"
        if model_key not in self._models:
            # Seed model with baseline representative samples
            mean = baseline_profile.get("mean", 25.0)
            std = max(baseline_profile.get("std_dev", 5.0), 1.0)
            seed_data = list(np.random.normal(mean, std, 30))
            self.fit_model(model_key, seed_data)

        model = self._models[model_key]
        X = np.array([[current_value]])
        
        # Decision function returns negative for outliers, positive for inliers
        raw_score = float(model.decision_function(X)[0])
        # Normalize score between 0.0 (normal) and 1.0 (highly anomalous)
        # raw_score typically ranges -0.5 to 0.5
        normalized_anomaly_score = round(max(min(0.5 - raw_score, 1.0), 0.0), 3)

        upper_thresh = baseline_profile.get("upper_threshold", 85.0)
        lower_thresh = baseline_profile.get("lower_threshold", 0.0)
        median = baseline_profile.get("median", 25.0)

        is_statistical_outlier = current_value > upper_thresh or (current_value < lower_thresh and current_value > 0)
        is_ml_outlier = normalized_anomaly_score > 0.65

        is_anomaly = is_statistical_outlier or is_ml_outlier

        if not is_anomaly:
            return False, normalized_anomaly_score, AnomalySeverity.LOW, "Telemetry within expected behavioral baseline."

        # Determine severity
        deviation_ratio = abs(current_value - median) / max(median, 1.0)
        if deviation_ratio > 2.0 or current_value >= 90.0:
            severity = AnomalySeverity.CRITICAL
        elif deviation_ratio > 1.2 or current_value >= 75.0:
            severity = AnomalySeverity.HIGH
        elif deviation_ratio > 0.6:
            severity = AnomalySeverity.MEDIUM
        else:
            severity = AnomalySeverity.LOW

        explanation = (
            f"Observed value {current_value}% deviates from baseline median {median}% "
            f"(threshold range: {lower_thresh}% - {upper_thresh}%). "
            f"Anomaly confidence score: {normalized_anomaly_score}."
        )

        return True, normalized_anomaly_score, severity, explanation

    @staticmethod
    async def record_anomaly_event(
        db: AsyncSession,
        server_id: str,
        metric_name: str,
        observed_value: float,
        expected_value: float,
        anomaly_score: float,
        severity: AnomalySeverity,
        explanation: str
    ) -> AnomalyEvent:
        """Persist anomaly occurrence in database."""
        event = AnomalyEvent(
            server_id=server_id,
            metric_name=metric_name,
            observed_value=observed_value,
            baseline_expected_value=expected_value,
            anomaly_score=anomaly_score,
            severity=severity.value,
            model_version="IsolationForest-v1",
            explanation=explanation,
            detected_at=datetime.now(timezone.utc)
        )
        db.add(event)
        await db.flush()
        await db.refresh(event)
        logger.warning(f"Recorded Anomaly for server {server_id} on {metric_name}: {explanation}")
        return event


# Global Anomaly Detection Service instance
anomaly_service = AnomalyDetectionService()
