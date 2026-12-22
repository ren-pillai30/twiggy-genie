from datetime import timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent

MIN_JWT_SECRET_BYTES = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    database_url: str
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_recycle_seconds: int = Field(default=300, ge=30)

    jwt_secret: SecretStr
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_ttl_minutes: int = Field(default=720, ge=5, le=10080)
    bcrypt_rounds: int = Field(default=12, ge=12, le=16)

    allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    rate_limit_enabled: bool = True
    rate_limit_auth: str = "10/minute"
    rate_limit_eval: str = "60/minute"
    rate_limit_chat: str = "20/minute"
    rate_limit_mcp: str = "120/minute"
    rate_limit_public: str = "30/minute"

    order_sim_step_seconds: int = Field(default=15, ge=1, le=3600)
    confirmation_ttl_seconds: int = Field(default=600, ge=30, le=3600)
    high_value_threshold: int = Field(default=2000, ge=0)
    eta_base_minutes: int = Field(default=8, ge=0)
    eta_minutes_per_km: float = Field(default=3.5, ge=0)
    local_utc_offset_minutes: int = Field(default=330, ge=-720, le=840)
    vendor_description_max_chars: int = Field(default=280, ge=40, le=2000)
    search_default_limit: int = Field(default=10, ge=1, le=50)
    city_aliases: dict[str, str] = Field(
        default_factory=lambda: {
            "bangalore": "Bengaluru",
            "bengalooru": "Bengaluru",
            "bombay": "Mumbai",
            "new delhi": "Delhi",
            "madras": "Chennai",
            "poona": "Pune",
            "secunderabad": "Hyderabad",
        }
    )
    eval_email_domain: str = "eval.twiggy.invalid"
    data_dir: Path = PROJECT_DIR / "data"

    llm_api_key: SecretStr | None = None
    llm_model: str | None = None
    llm_temperature: float = Field(default=0.3, ge=0, le=2)
    llm_timeout_seconds: float = Field(default=20, gt=0, le=120)
    llm_max_retries: int = Field(default=2, ge=0, le=2)
    llm_backoff_base_seconds: float = Field(default=0.5, ge=0, le=10)
    agent_turn_timeout_seconds: float = Field(default=60, gt=0, le=300)
    agent_max_tool_calls: int = Field(default=8, ge=1, le=8)
    agent_max_message_chars: int = Field(default=1000, ge=1, le=1000)
    agent_history_messages: int = Field(default=20, ge=0, le=100)
    past_orders_window: int = Field(default=20, ge=1, le=200)

    weather_timeout_seconds: float = Field(default=2.0, gt=0, le=10)
    weather_cache_seconds: int = Field(default=600, ge=0, le=86400)

    sse_ping_seconds: float = Field(default=15, gt=0, le=120)
    order_events_poll_seconds: float = Field(default=2, gt=0, le=60)

    mcp_allowed_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["localhost:*", "127.0.0.1:*"]
    )

    @field_validator("jwt_secret")
    @classmethod
    def _secret_strength(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode()) < MIN_JWT_SECRET_BYTES:
            raise ValueError(f"JWT_SECRET must be at least {MIN_JWT_SECRET_BYTES} bytes")
        return value

    @field_validator("allowed_origins", "mcp_allowed_hosts", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("city_aliases")
    @classmethod
    def _lowercase_alias_keys(cls, value: dict[str, str]) -> dict[str, str]:
        return {" ".join(key.split()).lower(): target for key, target in value.items()}

    @field_validator("allowed_origins")
    @classmethod
    def _no_wildcard(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("ALLOWED_ORIGINS must list explicit origins")
        return value

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key and self.llm_api_key.get_secret_value() and self.llm_model)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def local_timezone(self) -> timezone:
        return timezone(timedelta(minutes=self.local_utc_offset_minutes))


@lru_cache
def get_settings() -> Settings:
    return Settings.model_validate({})
