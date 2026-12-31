from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
import numpy as np
from sklearn.linear_model import Ridge


class ForecastingEngine:
    """
    Multi-Horizon Resource Demand Forecasting Engine.
    Generates deterministic projections at 5m, 15m, and 30m with 95% confidence intervals.
    """
    @staticmethod
    def forecast_horizons(
        metric_history: List[float],
        horizons: List[int] = [5, 15, 30]
    ) -> Dict[int, Dict[str, float]]:
        """
        Produce trend projection and 95% confidence interval for requested horizons.
        """
        if not metric_history:
            return {h: {"predicted_value": 0.0, "lower_95": 0.0, "upper_95": 0.0, "mae_est": 0.0} for h in horizons}

        if len(metric_history) < 5:
            # Baseline persistence model with slight uncertainty spread
            last_val = metric_history[-1]
            return {
                h: {
                    "predicted_value": round(last_val, 2),
                    "lower_95": round(max(last_val - (h * 0.2), 0.0), 2),
                    "upper_95": round(min(last_val + (h * 0.2), 100.0), 2),
                    "mae_est": round(h * 0.1, 2)
                }
                for h in horizons
            }

        # Train linear Ridge model with time index features
        n = len(metric_history)
        X = np.arange(n).reshape(-1, 1)
        y = np.array(metric_history, dtype=float)

        model = Ridge(alpha=1.0)
        model.fit(X, y)

        # Calculate residual variance for confidence interval
        residuals = y - model.predict(X)
        std_error = float(np.std(residuals)) if len(residuals) > 1 else 1.5
        mae_est = float(np.mean(np.abs(residuals)))

        results = {}
        for h in horizons:
            # Future time index step (assuming 1 step = 1 minute)
            future_idx = np.array([[n + h]])
            pred_raw = float(model.predict(future_idx)[0])
            pred_bounded = max(min(pred_raw, 100.0), 0.0)

            margin = 1.96 * std_error * (1.0 + (h / 30.0))
            lower_95 = max(round(pred_bounded - margin, 2), 0.0)
            upper_95 = min(round(pred_bounded + margin, 2), 100.0)

            results[h] = {
                "predicted_value": round(pred_bounded, 2),
                "lower_95": lower_95,
                "upper_95": upper_95,
                "mae_est": round(mae_est, 2)
            }

        return results

    @staticmethod
    def estimate_disk_time_to_exhaustion(
        disk_history: List[float],
        sample_interval_seconds: float = 5.0,
        threshold_percent: float = 95.0,
    ) -> dict:
        """
        Estimate time until disk reaches threshold_percent using linear slope.
        Requires >= 5 real samples; refuses to emit confident predictions on insufficient data.
        """
        if len(disk_history) < 5:
            return {
                "status": "INSUFFICIENT_DATA",
                "samples": len(disk_history),
                "min_required_samples": 5,
                "current_percent": disk_history[-1] if disk_history else None,
                "estimated_minutes_to_threshold": None,
                "reliability": "LOW",
            }

        current = float(disk_history[-1])
        if current >= threshold_percent:
            return {
                "status": "EXHAUSTED_OR_CRITICAL",
                "samples": len(disk_history),
                "current_percent": round(current, 2),
                "estimated_minutes_to_threshold": 0.0,
                "reliability": "HIGH",
            }

        X = np.arange(len(disk_history)).reshape(-1, 1)
        y = np.array(disk_history, dtype=float)
        model = Ridge(alpha=1.0).fit(X, y)
        slope_per_sample = float(model.coef_[0])

        if slope_per_sample <= 0.001:
            return {
                "status": "STABLE",
                "samples": len(disk_history),
                "current_percent": round(current, 2),
                "slope_percent_per_minute": round(slope_per_sample * (60.0 / max(sample_interval_seconds, 0.1)), 4),
                "estimated_minutes_to_threshold": None,
                "reliability": "MEDIUM" if len(disk_history) < 20 else "HIGH",
            }

        samples_remaining = (threshold_percent - current) / slope_per_sample
        minutes_remaining = round((samples_remaining * sample_interval_seconds) / 60.0, 2)
        return {
            "status": "GROWING",
            "samples": len(disk_history),
            "current_percent": round(current, 2),
            "slope_percent_per_minute": round(slope_per_sample * (60.0 / max(sample_interval_seconds, 0.1)), 4),
            "estimated_minutes_to_threshold": max(minutes_remaining, 0.0),
            "threshold_percent": threshold_percent,
            "reliability": "MEDIUM" if len(disk_history) < 20 else "HIGH",
        }

    @staticmethod
    def detect_memory_growth(memory_history: List[float]) -> dict:
        """Detect sustained memory growth / potential leak pattern."""
        if len(memory_history) < 5:
            return {"status": "INSUFFICIENT_DATA", "samples": len(memory_history), "slope_per_sample": None}
        X = np.arange(len(memory_history)).reshape(-1, 1)
        y = np.array(memory_history, dtype=float)
        model = Ridge(alpha=1.0).fit(X, y)
        slope = float(model.coef_[0])
        return {
            "status": "GROWING" if slope > 0.1 else "STABLE",
            "samples": len(memory_history),
            "current_percent": round(float(memory_history[-1]), 2),
            "slope_per_sample": round(slope, 4),
        }

    @staticmethod
    def backtest_forecast(metric_history: List[float]) -> dict:
        """Evaluate one-step-ahead walk-forward MAE on observed history."""
        if len(metric_history) < 8:
            return {"status": "INSUFFICIENT_DATA", "samples": len(metric_history), "walk_forward_mae": None, "reliability": "LOW"}
        errors = []
        for split in range(5, len(metric_history)):
            train = metric_history[:split]
            actual = metric_history[split]
            pred = ForecastingEngine.forecast_horizons(train, horizons=[1])[1]["predicted_value"]
            errors.append(abs(actual - pred))
        mae = round(float(np.mean(errors)), 3)
        reliability = "HIGH" if mae < 5.0 else ("MEDIUM" if mae < 15.0 else "LOW")
        return {
            "status": "EVALUATED",
            "samples": len(metric_history),
            "walk_forward_mae": mae,
            "reliability": reliability,
        }
