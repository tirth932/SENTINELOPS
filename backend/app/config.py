"""Runtime configuration. Secrets come from the environment, never from code."""

from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRETS = {
    "dev-only-change-me",
    "change-me-in-production",
    "changeme",
    "secret",
}
_SSL_MODES = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
_SSL_ALIASES = {"true": "require", "1": "require", "false": "disable", "0": "disable"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_version: str = "0.1.0"
    git_sha: str = ""
    secret_key: str = "dev-only-change-me"
    database_url: str = "postgresql+asyncpg://sentinel:sentinel@localhost:5432/sentinelops"
    database_url_pooled: str = ""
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
        derive_database_urls(value)
        if not _direct_database_host(value):
            raise ValueError("DATABASE_URL must use the direct Postgres host, not the transaction pooler.")
        return value.strip()

    @field_validator("database_url_pooled")
    @classmethod
    def _database_url_pooled(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            return ""
        derive_database_urls(cleaned)
        host = (_postgres_parts(cleaned).hostname or "").lower()
        if "-pooler" not in host:
            raise ValueError("DATABASE_URL_POOLED must use the Neon transaction pooler hostname.")
        return cleaned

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
        if self.database_url_pooled and _database_name(self.database_url) != _database_name(self.database_url_pooled):
            raise ValueError("DATABASE_URL_POOLED must use the same database name as DATABASE_URL.")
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
        if self.llm_provider != "deterministic":
            problems.append("LLM_PROVIDER must be deterministic in production.")
        if not _production_tls(self.database_url):
            problems.append("DATABASE_URL must use sslmode=require, verify-ca, or verify-full in production.")
        if "sentinel:sentinel@" in self.database_url_pooled:
            problems.append("DATABASE_URL_POOLED uses the Compose development password.")
        if self.database_url_pooled and not _production_tls(self.database_url_pooled):
            problems.append(
                "DATABASE_URL_POOLED must use sslmode=require, verify-ca, or verify-full in production."
            )
        if self.storage_backend != "s3":
            problems.append("STORAGE_BACKEND must be s3 in production.")
        elif self.storage_s3_endpoint.startswith("http://"):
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
    def async_database_url(self) -> str:
        async_url, _, _ = derive_database_urls(self.database_url)
        return async_url

    @property
    def sync_database_url(self) -> str:
        _, sync_url, _ = derive_database_urls(self.database_url)
        return sync_url

    @property
    def checkpointer_url(self) -> str:
        _, _, checkpointer_url = derive_database_urls(self.database_url)
        return checkpointer_url

    @property
    def engine_async_url(self) -> str:
        """SQLAlchemy URL. The pooler is used only when DATABASE_URL_POOLED is set."""

        if self.database_url_pooled:
            async_url, _, _ = derive_database_urls(self.database_url_pooled)
            return async_url
        return self.async_database_url

    @property
    def live_llm_configured(self) -> bool:
        return self.llm_provider == "groq" and bool(self.groq_api_key.strip())


def _postgres_parts(url: str):
    raw = url.strip()
    for prefix in ("postgresql+asyncpg://", "postgresql+psycopg://"):
        if raw.startswith(prefix):
            raw = "postgresql://" + raw[len(prefix) :]
            break
    return urlsplit(raw)


def _direct_database_host(url: str) -> bool:
    host = _postgres_parts(url).hostname or ""
    return "-pooler" not in host


def _database_name(url: str) -> str:
    return (_postgres_parts(url).path or "").rstrip("/").rsplit("/", 1)[-1]


def _production_tls(url: str) -> bool:
    query = dict(parse_qsl(_postgres_parts(url).query, keep_blank_values=True))
    mode = query.get("sslmode") or _SSL_ALIASES.get(query.get("ssl", ""), query.get("ssl", ""))
    return mode in {"require", "verify-ca", "verify-full"}


def alembic_config_url(url: str) -> str:
    """Escape percent signs. Alembic stores the URL in ConfigParser, which treats % as interpolation."""

    return url.replace("%", "%%")


def derive_database_urls(value: str) -> tuple[str, str, str]:
    """Return asyncpg, psycopg, and checkpointer URLs for one DATABASE_URL.

    asyncpg receives ``ssl``. psycopg and the LangGraph saver receive ``sslmode``.
    ``channel_binding`` stays on the psycopg URLs because asyncpg rejects that keyword.
    """

    raw = value.strip()
    if raw.startswith("postgresql+asyncpg://"):
        base = "postgresql://" + raw[len("postgresql+asyncpg://") :]
    elif raw.startswith("postgresql://"):
        base = raw
    else:
        raise ValueError("DATABASE_URL must start with postgresql+asyncpg:// or postgresql://")
    parts = urlsplit(base)
    if parts.scheme != "postgresql" or not parts.path or parts.path == "/":
        raise ValueError("DATABASE_URL must include a database name.")
    ssl_mode: str | None = None
    kept: list[tuple[str, str]] = []
    for key, item in parse_qsl(parts.query, keep_blank_values=True):
        if key == "sslmode":
            ssl_mode = item
            continue
        if key == "ssl":
            if ssl_mode is None:
                ssl_mode = _SSL_ALIASES.get(item, item)
            continue
        kept.append((key, item))
    if ssl_mode is not None and ssl_mode not in _SSL_MODES:
        raise ValueError("DATABASE_URL sslmode is not a recognized value.")
    async_pairs = [(key, item) for key, item in kept if key != "channel_binding"]
    sync_pairs = list(kept)
    if ssl_mode is not None:
        async_pairs.append(("ssl", ssl_mode))
        sync_pairs.append(("sslmode", ssl_mode))

    def build(scheme: str, query_pairs: list[tuple[str, str]]) -> str:
        return urlunsplit((scheme, parts.netloc, parts.path, urlencode(query_pairs), ""))

    return (
        build("postgresql+asyncpg", async_pairs),
        build("postgresql+psycopg", sync_pairs),
        build("postgresql", sync_pairs),
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
