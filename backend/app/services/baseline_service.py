from typing import List, Optional
import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.models.baseline import MetricBaseline


class BaselineEngine:
    """
    Statistical Behavioral Baseline Engine.
    Computes server-specific normal behavior profiles using robust statistical metrics
    (median, IQR, 5th/95th percentiles) across time slots.
    """
    @staticmethod
    def compute_statistical_profile(samples: List[float]) -> dict:
        """
        Calculate non-parametric statistical parameters from a time-series window.
        """
        if not samples:
            return {
                "sample_count": 0,
                "mean": 0.0,
                "std_dev": 0.0,
                "median": 0.0,
                "p25": 0.0,
                "p75": 0.0,
                "p95": 0.0,
                "iqr": 0.0,
                "lower_threshold": 0.0,
                "upper_threshold": 100.0,
            }

        arr = np.array(samples, dtype=float)
        mean = float(np.mean(arr))
        std_dev = float(np.std(arr))
        median = float(np.median(arr))
        p25 = float(np.percentile(arr, 25))
        p75 = float(np.percentile(arr, 75))
        p95 = float(np.percentile(arr, 95))
        iqr = max(p75 - p25, 1.0)  # Avoid 0 IQR

        # 1.5x IQR outlier boundaries bounded to realistic percentages (0-100)
        lower_threshold = max(float(p25 - 1.5 * iqr), 0.0)
        upper_threshold = min(float(p75 + 1.5 * iqr), 100.0)

        return {
            "sample_count": len(samples),
            "mean": round(mean, 2),
            "std_dev": round(std_dev, 2),
            "median": round(median, 2),
            "p25": round(p25, 2),
            "p75": round(p75, 2),
            "p95": round(p95, 2),
            "iqr": round(iqr, 2),
            "lower_threshold": round(lower_threshold, 2),
            "upper_threshold": round(upper_threshold, 2),
        }

    @staticmethod
    async def get_or_create_baseline(
        db: AsyncSession,
        server_id: str,
        metric_name: str,
        hour_of_day: int,
        day_of_week: int,
        historical_samples: Optional[List[float]] = None
    ) -> MetricBaseline:
        """
        Fetch existing baseline or compute and persist new baseline for a specific hour slot.
        """
        stmt = select(MetricBaseline).where(
            MetricBaseline.server_id == server_id,
            MetricBaseline.metric_name == metric_name,
            MetricBaseline.hour_of_day == hour_of_day,
            MetricBaseline.day_of_week == day_of_week,
        )
        result = await db.execute(stmt)
        baseline = result.scalar_one_or_none()

        if not baseline:
            samples = historical_samples if (historical_samples and len(historical_samples) > 0) else [25.0]
            profile = BaselineEngine.compute_statistical_profile(samples)
            baseline = MetricBaseline(
                server_id=server_id,
                metric_name=metric_name,
                hour_of_day=hour_of_day,
                day_of_week=day_of_week,
                **profile
            )
            db.add(baseline)
            await db.flush()
            await db.refresh(baseline)

        return baseline
