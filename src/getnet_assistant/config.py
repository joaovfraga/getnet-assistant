"""Runtime configuration. Every value comes from the environment (FR-023), see `.env.example`."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Keys. OPENAI_API_KEY is optional at load time so tests run without keys; the API and the
    # ingestion job check it when they build real clients.
    OPENAI_API_KEY: SecretStr | None = None
    TAVILY_API_KEY: SecretStr | None = None

    ROUTER_MODEL: str = "openai:gpt-6-luna"
    KNOWLEDGE_MODEL: str = "openai:gpt-6-luna"
    SUPPORT_MODEL: str = "openai:gpt-6-luna"
    PERSONALITY_MODEL: str = "openai:gpt-6-luna"
    ESCALATION_MODEL: str = "openai:gpt-6-luna"
    MODEL_REASONING_EFFORT: str = "none"
    EMBEDDING_MODEL: str = "text-embedding-3-small"

    QDRANT_URL: str = "http://qdrant:6333"
    QDRANT_COLLECTION: str = "getnet_kb"
    KB_TOP_K: int = Field(default=5, ge=1, le=50)
    KB_MIN_SCORE: float = Field(default=0.40, ge=0.0, le=1.0)

    MAX_TOOL_CALLS_PER_AGENT: int = Field(default=5, ge=1)
    TOOL_TIMEOUT_SECONDS: float = Field(default=10, gt=0)
    REQUEST_TIMEOUT_SECONDS: float = Field(default=45, gt=0)
    MAX_RETRIES: int = Field(default=2, ge=0)
    PERSONALITY_RESERVE_SECONDS: float = Field(default=8, ge=0)
    # Spec 004 (research R13): startup warm-up limit, and the knowledge-base search cap per task
    # (FR-043 sets 3 as the maximum, so configuration can only lower it).
    WARMUP_TIMEOUT_SECONDS: float = Field(default=5, gt=0)
    KB_MAX_SEARCHES_PER_TASK: int = Field(default=3, ge=1, le=3)

    INGEST_DELAY_SECONDS: float = Field(default=1.0, ge=0)
    INGEST_CACHE_TTL_HOURS: float = Field(default=24, ge=0)

    MOCK_DATA_PATH: str = "data/mock/merchants.json"
    SOURCES_PATH: str = "data/sources.yaml"

    @model_validator(mode="after")
    def _check_reserve(self) -> Settings:
        if self.PERSONALITY_RESERVE_SECONDS >= self.REQUEST_TIMEOUT_SECONDS:
            raise ValueError(
                "PERSONALITY_RESERVE_SECONDS must be smaller than REQUEST_TIMEOUT_SECONDS"
            )
        return self

    def openai_key(self) -> str | None:
        return self.OPENAI_API_KEY.get_secret_value() if self.OPENAI_API_KEY else None

    def tavily_key(self) -> str | None:
        value = self.TAVILY_API_KEY.get_secret_value() if self.TAVILY_API_KEY else ""
        return value or None

    def model_for(self, node: str) -> str:
        return {
            "router": self.ROUTER_MODEL,
            "knowledge": self.KNOWLEDGE_MODEL,
            "customer_support": self.SUPPORT_MODEL,
            "personality": self.PERSONALITY_MODEL,
            "escalation": self.ESCALATION_MODEL,
        }[node]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
