import json
from typing import List, Optional, Union
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application Settings powered by Pydantic v2 Settings.
    Strictly validates required environment variables with fail-fast capabilities in production.
    """
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )

    # Core Application
    APP_NAME: str = "InfraMind"
    APP_ENV: str = Field(default="development", description="Environment: development, staging, production")
    DEBUG: bool = Field(default=False, description="Debug mode flag")
    LOG_LEVEL: str = Field(default="INFO", description="Logging level: DEBUG, INFO, WARNING, ERROR, CRITICAL")
    API_V1_STR: str = "/api"

    # Server Bindings
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # CORS Settings
    CORS_ORIGINS: Union[List[str], str] = Field(
        default=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
        description="Allowed CORS origin URLs"
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                try:
                    return json.loads(v)
                except Exception:
                    pass
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        elif isinstance(v, list):
            return v
        raise ValueError(f"Invalid CORS_ORIGINS format: {v}")

    # Database Configuration (PostgreSQL Async)
    POSTGRES_USER: str = "inframind"
    POSTGRES_PASSWORD: str = "inframind_secure_password"
    POSTGRES_DB: str = "inframind_db"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://inframind:inframind_secure_password@localhost:5432/inframind_db",
        description="Async SQLAlchemy database connection string"
    )

    # Redis Configuration
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: str = ""
    REDIS_URL: str = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL"
    )

    # Prometheus Monitoring
    PROMETHEUS_URL: str = Field(
        default="http://localhost:9090",
        description="Prometheus base URL"
    )
    PROMETHEUS_SCRAPE_INTERVAL_SECONDS: int = 5
    PROMETHEUS_USER: Optional[str] = None
    PROMETHEUS_TOKEN: Optional[str] = None
    GRAFANA_OTLP_URL: Optional[str] = None
    GRAFANA_OTLP_USER: Optional[str] = None
    GRAFANA_OTLP_TOKEN: Optional[str] = None
    GRAFANA_METRICS_INTERVAL_SECONDS: int = Field(default=60, ge=30, le=600)
    # Operator-owned Slack incoming webhook (never supplied by a tenant).
    SUPPORT_SLACK_WEBHOOK_URL: Optional[str] = None

    # Orion AI Intelligence Engine (Optional OpenAI LLM Grounding)
    OPENAI_API_KEY: Optional[str] = Field(default=None, description="OpenAI API Key for Orion reasoning")
    ORION_MODEL: str = Field(default="gpt-4o-mini", description="Model name for Orion reasoning")

    # Security & Authentication
    SECRET_KEY: str = Field(default="inframind-dev-secret-change-in-production", description="JWT signing secret")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    AGENT_SECRET: Optional[str] = Field(default=None, description="Shared agent secret if not using per-org API keys")
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 240

    # Telemetry Collector Agent
    COLLECTOR_ENABLED: bool = True
    COLLECTOR_INTERVAL_SECONDS: int = 2
    SERVER_HEARTBEAT_TIMEOUT_SECONDS: int = 30

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    def validate_production_secrets(self) -> None:
        """Fail fast if insecure default secrets or SQLite URL are configured in production."""
        if not self.is_production:
            return
        errors: List[str] = []
        if self.SECRET_KEY == "inframind-dev-secret-change-in-production" or len(self.SECRET_KEY) < 32:
            errors.append("SECRET_KEY must be set to a random value of at least 32 characters in production.")
        if self.POSTGRES_PASSWORD == "inframind_secure_password" or len(self.POSTGRES_PASSWORD) < 12:
            errors.append("POSTGRES_PASSWORD must be changed from default and be at least 12 characters in production.")
        if "inframind_secure_password" in self.DATABASE_URL:
            errors.append("DATABASE_URL contains the insecure default password.")
        if "sqlite" in self.DATABASE_URL.lower():
            errors.append("SQLite DATABASE_URL is forbidden in production.")
        if errors:
            raise ValueError("Insecure production configuration: " + " ".join(errors))


# Global singleton instance
settings = Settings()
