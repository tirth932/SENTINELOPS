"""Runtime configuration. Secrets come from the environment, never from code."""

from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRETS = {
    "dev-only-change-me",
    "change-me-in-production",
    "changeme",
    "secret",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_version: str = "0.1.0"
    git_sha: str = ""
    secret_key: str = "dev-only-change-me"
    database_url: str = "postgresql+asyncpg://sentinel:sentinel@localhost:5432/sentinelops"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:3000"
    cookie_secure: bool = False
    seed_demo: bool = True

    llm_provider: str = "deterministic"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    llm_temperature: float = 0.1
    llm_max_tokens: int = 2048
    llm_timeout_seconds: float = 30

    embedding_backend: str = "hash"
    embedding_dimensions: int = 384

    otel_enabled: bool = False
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"

    tool_timeout_seconds: float = 10
    tool_retries: int = 1
    agent_tool_budget: int = 4
    max_investigation_rounds: int = 2
    max_graph_steps: int = 24
    run_timeout_seconds: int = 180
    agent_timeout_seconds: float = 20
    investigation_token_budget: int = 24000

    auth_rate_limit: int = 30
    auth_rate_window_seconds: int = 60
    investigation_rate_limit: int = 60
    session_ttl_hours: int = 12

    # Approximate USD per 1M tokens. Groq list prices change; this is an estimate, labelled as such.
    groq_input_cost_per_million: float = 0.59
    groq_output_cost_per_million: float = 0.79

    mcp_port: int = Field(default=8001)
    upload_dir: str = "var/uploads"
    groq_vision_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"

    storage_backend: str = "local"
    storage_s3_endpoint: str = ""
    storage_s3_bucket: str = ""
    storage_s3_access_key_id: str = ""
    storage_s3_secret_access_key: str = ""
    storage_s3_region: str = "us-east-1"
    backup_s3_endpoint: str = ""
    backup_s3_bucket: str = ""
    backup_s3_access_key_id: str = ""
    backup_s3_secret_access_key: str = ""
    backup_s3_region: str = "us-east-1"
    backup_s3_sse: str = ""
    backup_retention_days: int = 7

    @field_validator("llm_timeout_seconds", "tool_timeout_seconds", "agent_timeout_seconds")
    @classmethod
    def _positive_timeout(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("Timeouts must be greater than zero.")
        return value

    @field_validator(
        "llm_max_tokens",
        "embedding_dimensions",
        "tool_retries",
        "agent_tool_budget",
        "max_investigation_rounds",
        "max_graph_steps",
        "run_timeout_seconds",
        "investigation_token_budget",
        "auth_rate_limit",
        "auth_rate_window_seconds",
        "investigation_rate_limit",
        "backup_retention_days",
    )
    @classmethod
    def _positive_int(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Numeric configuration must be greater than zero.")
        return value

    @field_validator("session_ttl_hours")
    @classmethod
    def _session_ttl(cls, value: int) -> int:
        if not 1 <= value <= 168:
            raise ValueError("SESSION_TTL_HOURS must be between 1 and 168.")
        return value

    @field_validator("mcp_port")
    @classmethod
    def _port(cls, value: int) -> int:
        if not 1 <= value <= 65535:
            raise ValueError("MCP_PORT must be between 1 and 65535.")
        return value

    @field_validator("database_url")
    @classmethod
    def _database_url(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must start with postgresql+asyncpg://")
        return value

    @field_validator("redis_url")
    @classmethod
    def _redis_url(cls, value: str) -> str:
        if not value.startswith(("redis://", "rediss://")):
            raise ValueError("REDIS_URL must start with redis:// or rediss://")
        return value

    @field_validator("upload_dir")
    @classmethod
    def _upload_dir(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("UPLOAD_DIR must not be empty.")
        return value

    @field_validator("storage_backend")
    @classmethod
    def _storage_backend(cls, value: str) -> str:
        if value not in {"local", "s3"}:
            raise ValueError("STORAGE_BACKEND must be local or s3.")
        return value

    @model_validator(mode="after")
    def _production_guard(self) -> "Settings":
        if self.storage_backend == "s3" and not (
            self.storage_s3_endpoint.strip()
            and self.storage_s3_bucket.strip()
            and self.storage_s3_access_key_id.strip()
            and self.storage_s3_secret_access_key.strip()
        ):
            raise ValueError("STORAGE_BACKEND=s3 requires an endpoint, a bucket, and keys.")
        if self.backup_s3_bucket.strip() and not (
            self.backup_s3_endpoint.strip()
            and self.backup_s3_access_key_id.strip()
            and self.backup_s3_secret_access_key.strip()
        ):
            raise ValueError("BACKUP_S3_BUCKET requires an endpoint and keys.")
        if self.app_env != "production":
            return self
        problems: list[str] = []
        if self.secret_key.strip() in _INSECURE_SECRETS or len(self.secret_key.strip()) < 32:
            problems.append("SECRET_KEY is a development default or shorter than 32 characters.")
        if not self.cookie_secure:
            problems.append("COOKIE_SECURE must be true in production.")
        if self.seed_demo:
            problems.append("SEED_DEMO must be false in production.")
        if "sentinel:sentinel@" in self.database_url:
            problems.append("DATABASE_URL uses the Compose development password.")
        if self.llm_provider == "groq" and not self.groq_api_key.strip():
            problems.append("GROQ_API_KEY is required when LLM_PROVIDER=groq in production.")
        if self.storage_backend == "s3" and self.storage_s3_endpoint.startswith("http://"):
            problems.append("STORAGE_S3_ENDPOINT must use https in production.")
        if self.backup_s3_bucket.strip() and self.backup_s3_endpoint.startswith("http://"):
            problems.append("BACKUP_S3_ENDPOINT must use https in production.")
        if problems:
            raise ValueError(" ".join(problems))
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def sync_database_url(self) -> str:
        return self.database_url.replace("+asyncpg", "+psycopg")

    @property
    def checkpointer_url(self) -> str:
        return self.database_url.replace("+asyncpg", "")

    @property
    def live_llm_configured(self) -> bool:
        return self.llm_provider == "groq" and bool(self.groq_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
