"""Runtime configuration. Secrets come from the environment, never from code."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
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
