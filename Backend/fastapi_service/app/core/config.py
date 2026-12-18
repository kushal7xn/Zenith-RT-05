from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_ml_engine_dir() -> Path:
    workspace_root = Path(__file__).resolve().parents[4]
    return workspace_root / "ai"


def parse_cors_origins(value: str) -> list[str]:
    origins = [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
    if not origins or "*" in origins:
        raise ValueError("CORS_ORIGINS must contain explicit origins and cannot use '*'.")

    for origin in origins:
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError("Each CORS origin must be an origin without a path or credentials.")

    # Treat the two loopback hostnames as aliases only in local configurations.
    local = ("http://localhost:3000", "http://127.0.0.1:3000")
    if any(origin in origins for origin in local):
        origins.extend(origin for origin in local if origin not in origins)
    return origins


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    supabase_url: AnyHttpUrl
    supabase_anon_key: SecretStr = SecretStr("")
    supabase_publishable_key: SecretStr | None = None
    supabase_secret_key: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    groq_translation_model: str = "openai/gpt-oss-20b"
    openai_api_key: SecretStr | None = None
    openai_translation_model: str = "gpt-4.1-mini"
    pipeline_ingest_key: SecretStr | None = None
    database_url: SecretStr | None = None
    ml_engine_dir: Path = Field(default_factory=_default_ml_engine_dir)
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    request_timeout_seconds: float = 10.0
    rate_limit_requests: int = 60
    rate_limit_window_seconds: float = 60.0

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        parse_cors_origins(value)
        return value

    @model_validator(mode="after")
    def validate_supabase_url(self) -> "Settings":
        parsed = urlsplit(str(self.supabase_url))
        if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise ValueError("SUPABASE_URL must be the project root URL, without a path.")
        if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1"}:
            raise ValueError("SUPABASE_URL must use HTTPS outside localhost.")
        if self.request_timeout_seconds <= 0:
            raise ValueError("REQUEST_TIMEOUT_SECONDS must be greater than zero.")
        if self.rate_limit_requests <= 0:
            raise ValueError("RATE_LIMIT_REQUESTS must be greater than zero.")
        if self.rate_limit_window_seconds <= 0:
            raise ValueError("RATE_LIMIT_WINDOW_SECONDS must be greater than zero.")
        return self

    @property
    def supabase_base_url(self) -> str:
        return str(self.supabase_url).rstrip("/")

    @property
    def supabase_user_key(self) -> SecretStr:
        if self.supabase_publishable_key and self.supabase_publishable_key.get_secret_value():
            return self.supabase_publishable_key
        return self.supabase_anon_key

    @property
    def supabase_admin_key(self) -> SecretStr | None:
        if self.supabase_secret_key and self.supabase_secret_key.get_secret_value():
            return self.supabase_secret_key
        if self.supabase_service_role_key and self.supabase_service_role_key.get_secret_value():
            return self.supabase_service_role_key
        return None

    @property
    def allowed_origins(self) -> list[str]:
        return parse_cors_origins(self.cors_origins)


@lru_cache
def get_settings() -> Settings:
    return Settings()
