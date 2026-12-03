"""Application settings loaded from environment variables or a local ``.env`` file."""

from functools import lru_cache

from cryptography.fernet import Fernet
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings mapped one-to-one with SPEC.md section 2."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_ENV: str = Field(default="development", description="development | production")
    APP_PORT: int = Field(default=8000, ge=1, le=65535)
    CORS_ORIGINS: str = Field(
        default="http://localhost:5173,http://localhost:3000",
        description="Comma-separated list of allowed CORS origins",
    )

    DATABASE_URL: str = (
        "mysql+pymysql://sellerpilot:sellerpilot@mysql:3306/sellerpilot?charset=utf8mb4"
    )
    REDIS_URL: str = "redis://redis:6379/0"
    CELERY_BROKER_URL: str = "redis://redis:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/2"

    JWT_SECRET_KEY: str = Field(..., min_length=32, description="HS256 signing secret")
    JWT_EXPIRE_MINUTES: int = Field(default=1440, gt=0)

    ENCRYPTION_KEY: str = Field(..., description="Fernet key used for SP-API refresh tokens")

    DEMO_USERNAME: str = "demo@sellerpilot.ai"
    DEMO_PASSWORD: str = "SellerPilot2026!"

    LLM_PROVIDER: str = "openai"
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_API_KEY: str = Field(..., min_length=1, description="LLM API key; never log or commit")
    LLM_MODEL: str = "gpt-4o-mini"

    SP_API_CLIENT_ID: str = ""
    SP_API_CLIENT_SECRET: str = ""
    SP_API_REDIRECT_URI: str = ""
    SP_API_SANDBOX: bool = True

    @field_validator("APP_ENV")
    @classmethod
    def _normalize_app_env(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"development", "production"}:
            raise ValueError("APP_ENV must be 'development' or 'production'")
        return normalized

    @field_validator("ENCRYPTION_KEY")
    @classmethod
    def _validate_encryption_key(cls, value: str) -> str:
        try:
            Fernet(value.encode("utf-8"))
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "ENCRYPTION_KEY must be a valid Fernet key "
                "(44-character urlsafe base64, generate with Fernet.generate_key())"
            ) from exc
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        """Return ``CORS_ORIGINS`` as a clean list of origins."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()


settings = get_settings()