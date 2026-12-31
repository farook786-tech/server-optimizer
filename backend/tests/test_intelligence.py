import pytest
from httpx import ASGITransport, AsyncClient
from backend.app.main import app
from backend.app.services.baseline_service import BaselineEngine
from backend.app.services.forecast_service import ForecastingEngine
from backend.app.services.risk_service import RiskAssessmentEngine


def test_baseline_engine_statistical_profile():
    samples = [10.0, 12.0, 15.0, 14.0, 18.0, 20.0, 22.0, 16.0]
    profile = BaselineEngine.compute_statistical_profile(samples)
    assert profile["sample_count"] == 8
    assert profile["median"] > 0
    assert profile["iqr"] > 0
    assert profile["lower_threshold"] <= profile["median"]
    assert profile["upper_threshold"] >= profile["median"]


def test_forecasting_engine_horizons():
    history = [15.0, 18.0, 20.0, 22.0, 25.0, 28.0]
    forecast = ForecastingEngine.forecast_horizons(history)
    assert 5 in forecast
    assert 15 in forecast
    assert 30 in forecast
    assert forecast[5]["predicted_value"] > 0
    assert forecast[5]["lower_95"] <= forecast[5]["upper_95"]


def test_risk_assessment_engine():
    # Low risk condition
    low_risk = RiskAssessmentEngine.calculate_risk_score(
        cpu_utilization=25.0,
        memory_utilization=30.0,
        disk_utilization=40.0,
        anomaly_score=0.1,
        forecast_30m_cpu=28.0
    )
    assert low_risk["severity"] == "LOW"
    assert low_risk["risk_score"] < 35.0

    # Critical saturation condition
    crit_risk = RiskAssessmentEngine.calculate_risk_score(
        cpu_utilization=96.0,
        memory_utilization=92.0,
        disk_utilization=90.0,
        anomaly_score=0.9,
        forecast_30m_cpu=98.0
    )
    assert crit_risk["severity"] == "CRITICAL"
    assert crit_risk["risk_score"] >= 85.0


@pytest.mark.asyncio
async def test_intelligence_overview_api():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/api/intelligence/overview")
        assert res.status_code == 200
        data = res.json()
        assert "telemetry" in data
        assert "baseline" in data
        assert "anomaly" in data
        assert "forecast" in data
        assert "risk_assessment" in data
