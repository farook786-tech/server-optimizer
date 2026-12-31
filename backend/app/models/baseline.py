from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from backend.app.models.base import Base


class MetricBaseline(Base):
    """
    Statistical behavioral baseline calculated per server, metric, and hour-of-week.
    """
    __tablename__ = "metric_baselines"

    server_id: Mapped[str] = mapped_column(String(36), ForeignKey("servers.id", ondelete="CASCADE"), index=True, nullable=False)
    metric_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)  # cpu_usage, memory_usage, etc.
    hour_of_day: Mapped[int] = mapped_column(Integer, nullable=False)  # 0 - 23
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)  # 0 (Monday) - 6 (Sunday)

    # Statistical parameters
    sample_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mean: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    std_dev: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    median: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    p25: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    p75: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    p95: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    iqr: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    lower_threshold: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    upper_threshold: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
