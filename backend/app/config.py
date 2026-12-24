from datetime import timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from limits import parse_many
from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent

MIN_JWT_SECRET_BYTES = 32
MIN_JWT_SECRET_DISTINCT_CHARS = 8
PLACEHOLDER_PREFIX = "replace-with"
LOCAL_HOSTS = ("localhost", "127.0.0.1")


class ConfigurationError(RuntimeError):
    pass


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
        hide_input_in_errors=True,
    )

    environment: Literal["development", "test", "production"] = "development"
    render: bool = False
    client_ip_header: str | None = None
    database_url: str
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_recycle_seconds: int = Field(default=300, ge=30)
    db_pool_timeout_seconds: float = Field(default=10, gt=0, le=60)
    db_connect_timeout_seconds: float = Field(default=10, gt=0, le=60)
    db_command_timeout_seconds: float = Field(default=15, gt=0, le=120)
    readiness_timeout_seconds: float = Field(default=5, gt=0, le=30)

    jwt_secret: SecretStr
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_ttl_minutes: int = Field(default=120, ge=5, le=10080)
    bcrypt_rounds: int = Field(default=12, ge=12, le=16)

    allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)

    rate_limit_enabled: bool = True
    rate_limit_auth: str = "10/minute;60/hour"
    rate_limit_login_account: str = "10/minute;50/hour"
    rate_limit_eval: str = "60/minute;300/hour"
    rate_limit_chat: str = "20/minute;300/hour"
    rate_limit_chat_user: str = "15/minute;150/hour"
    rate_limit_chat_global: str = "60/minute;2000/day"
    rate_limit_mcp: str = "120/minute"
    rate_limit_mcp_user: str = "120/minute"
    rate_limit_public: str = "30/minute"
    rate_limit_api_ip: str = "600/minute"
    rate_limit_api_user: str = "180/minute"
    rate_limit_api_write: str = "90/minute"
    rate_limit_ready: str = "60/minute"

    max_request_body_bytes: int = Field(default=65_536, ge=1024, le=1_048_576)
    request_body_timeout_seconds: float = Field(default=15, gt=0, le=120)
    max_concurrent_chats_per_user: int = Field(default=3, ge=1, le=20)
    max_order_streams_per_user: int = Field(default=5, ge=1, le=50)
    order_stream_max_seconds: float = Field(default=1800, gt=0, le=86400)
    group_order_max_items: int = Field(default=50, ge=1, le=500)
    chat_messages_max: int = Field(default=200, ge=1, le=1000)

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
    llm_max_output_tokens: int = Field(default=4096, ge=256, le=65_536)
    llm_timeout_seconds: float = Field(default=20, gt=0, le=120)
    llm_connect_timeout_seconds: float = Field(default=5, gt=0, le=60)
    llm_max_retries: int = Field(default=2, ge=0, le=2)
    llm_backoff_base_seconds: float = Field(default=0.5, ge=0, le=10)
    llm_backoff_max_seconds: float = Field(default=4, ge=0, le=30)
    llm_failover_timeout_seconds: float = Field(default=10, gt=0, le=60)
    llm_retry_after_max_seconds: float = Field(default=60, ge=0, le=60)
    groq_api_key: SecretStr | None = None
    groq_model: str | None = None
    agent_turn_timeout_seconds: float = Field(default=180, gt=0, le=300)
    agent_max_tool_calls: int = Field(default=8, ge=1, le=8)
    agent_max_message_chars: int = Field(default=1000, ge=1, le=1000)
    agent_search_page_size: int = Field(default=8, ge=1, le=50)
    agent_menu_page_size: int = Field(default=15, ge=1, le=100)
    agent_full_catalog_results: int = Field(default=2, ge=1, le=8)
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
        secret = value.get_secret_value()
        if len(secret.encode()) < MIN_JWT_SECRET_BYTES:
            raise ValueError(f"JWT_SECRET must be at least {MIN_JWT_SECRET_BYTES} bytes")
        if (
            secret.lower().startswith(PLACEHOLDER_PREFIX)
            or len(set(secret)) < MIN_JWT_SECRET_DISTINCT_CHARS
        ):
            raise ValueError("JWT_SECRET must be random, not a placeholder or repeated characters")
        return value

    @field_validator(
        "rate_limit_auth",
        "rate_limit_login_account",
        "rate_limit_eval",
        "rate_limit_chat",
        "rate_limit_chat_user",
        "rate_limit_chat_global",
        "rate_limit_mcp",
        "rate_limit_mcp_user",
        "rate_limit_public",
        "rate_limit_api_ip",
        "rate_limit_api_user",
        "rate_limit_api_write",
        "rate_limit_ready",
    )
    @classmethod
    def _valid_rate(cls, value: str) -> str:
        parse_many(value)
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
    def groq_models(self) -> tuple[str, ...]:
        names = (name.strip() for name in (self.groq_model or "").split(","))
        return tuple(dict.fromkeys(name for name in names if name))

    @property
    def groq_requested(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key.get_secret_value())

    @property
    def is_production(self) -> bool:
        return self.environment == "production" or self.render

    def production_errors(self) -> list[str]:
        problems = []
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL must point to PostgreSQL in production")
        if not self.allowed_origins:
            problems.append("ALLOWED_ORIGINS must list the web app's origin in production")
        return problems

    def production_warnings(self) -> list[str]:
        problems = []
        if any(not origin.startswith("https://") for origin in self.allowed_origins):
            problems.append("ALLOWED_ORIGINS contains an origin that is not https")
        if all(host.split(":")[0] in LOCAL_HOSTS for host in self.mcp_allowed_hosts):
            problems.append("MCP_ALLOWED_HOSTS has no public host, so /mcp rejects remote clients")
        if not self.llm_configured:
            problems.append("LLM_API_KEY or LLM_MODEL is missing, so Genie is unavailable")
        if not self.rate_limit_enabled:
            problems.append("RATE_LIMIT_ENABLED is false")
        return problems

    @property
    def trusted_ip_header(self) -> str | None:
        if self.client_ip_header:
            return self.client_ip_header.lower()
        return "cf-connecting-ip" if self.render else None

    @property
    def local_timezone(self) -> timezone:
        return timezone(timedelta(minutes=self.local_utc_offset_minutes))


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings.model_validate({})
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']).upper()}: {error['msg']}"
            for error in exc.errors(include_input=False, include_url=False)
        )
        raise ConfigurationError(f"Invalid configuration. {problems}") from None
