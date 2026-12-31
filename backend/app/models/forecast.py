from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import DateTime, Float, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.models.base import Base


class ForecastRecord(Base):
    """
    Projected resource demand across horizons (5m, 15m, 30m).
    """
    __tablename__ = "forecast_records"

    server_id: Mapped[str] = mapped_column(String(36), ForeignKey("servers.id", ondelete="CASCADE"), index=True, nullable=False)
    metric_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    horizon_minutes: Mapped[int] = mapped_column(nullable=False)  # 5, 15, 30
    predicted_value: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_lower_95: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_upper_95: Mapped[float] = mapped_column(Float, nullable=False)
    model_version: Mapped[str] = mapped_column(String(32), default="v1.0.0", nullable=False)
    prediction_for_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    actual_value_observed: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # Populated later during closed-loop verification
    error_mae: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
