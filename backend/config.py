"""All configuration comes from environment variables (12-factor). See .env.example."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", env_ignore_empty=True)

    # Model provider: anthropic | openai | gemini | ollama | fake (scripted, offline tests)
    llm_provider: str = "anthropic"
    llm_model: str | None = None  # empty = the provider's default model, see backend/graph/llm.py
    llm_api_key: str | None = None  # the key for LLM_PROVIDER, whichever it is
    llm_rpm: int | None = None  # cap model calls per minute, e.g. for a free tier; empty = no cap
    ollama_base_url: str = "http://localhost:11434"

    # One SQLite file holds data, vectors, sessions and result sets.
    database_url: str = f"sqlite:///{ROOT / 'backend' / 'data' / 'airports.db'}"

    # Optional tools
    tavily_api_key: str | None = None  # web search; tool is disabled without it
    opensky_client_id: str | None = None
    opensky_client_secret: str | None = None

    # Document search: a small local embedding model, so RAG needs no API key.
    embed_model: str = "BAAI/bge-small-en-v1.5"

    trace_dir: Path = ROOT / "traces"
    api_port: int = 8000

    @property
    def db_path(self) -> Path:
        return Path(self.database_url.removeprefix("sqlite:///"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
