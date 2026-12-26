"""Settings come from environment variables (see .env.example). Nothing secret lives in code."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", BACKEND_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    gemini_api_key: str = ""
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_embed_model: str = "gemini-embedding-001"
    embed_dim: int = 768

    openrouter_api_key: str = ""
    openrouter_model: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_fallback_enabled: bool = True

    mongodb_uri: str = "mongodb://localhost:27017/?directConnection=true"
    mongodb_db: str = "grounds"

    backend_self_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:3000"
    log_level: str = "info"

    model_path: str = "app/ml/artifacts/model_v1.joblib"
    docs_dir: str = "seed_data/docs"
    seed_dir: str = "seed_data"
    reports_dir: str = "/tmp/grounds_reports"

    rag_top_k: int = 6
    rag_num_candidates: int = 100
    rag_min_score: float = 0.82

    agent_max_steps: int = 12
    agent_timeout_seconds: int = 240

    @property
    def model_file(self) -> Path:
        p = Path(self.model_path)
        return p if p.is_absolute() else BACKEND_DIR / p

    @property
    def docs_path(self) -> Path:
        p = Path(self.docs_dir)
        return p if p.is_absolute() else BACKEND_DIR / p

    @property
    def seed_path(self) -> Path:
        p = Path(self.seed_dir)
        return p if p.is_absolute() else BACKEND_DIR / p


@lru_cache
def get_settings() -> Settings:
    return Settings()
