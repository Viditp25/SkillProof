"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime settings for the SkillProof backend."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: Literal["ollama", "api", "mock"] = "mock"

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    local_models_dir: str = ""

    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    skillproof_db_path: str = str(REPO_ROOT / "backend" / "skillproof.db")
    skillproof_samples_dir: str = str(REPO_ROOT / "samples")

    max_files: int = 60
    max_file_bytes: int = 100_000
    max_total_bytes: int = 1_500_000
    github_token: str = ""

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    default_time_limit_sec: int = 90

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
