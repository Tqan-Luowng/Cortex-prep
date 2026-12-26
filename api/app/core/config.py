from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CortexPrep API"
    app_version: str = "2.0.0"
    env: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000

    # Security
    auth_enabled: bool = False
    internal_api_key: str = ""
    cors_origins: str = "http://localhost:5173,http://localhost:3001,http://127.0.0.1:5173,http://127.0.0.1:3001"

    # Gemini API (Free-Tier friendly defaults)
    gemini_api_key: str = ""
    default_gemini_model: str = "gemini-2.5-flash"
    max_llm_concurrency: int = Field(default=2, ge=1, le=20)
    llm_min_interval_sec: float = Field(default=0.5, ge=0.0, le=30.0)
    llm_timeout_sec: float = Field(default=60.0, ge=5.0, le=300.0)
    llm_max_retries: int = Field(default=3, ge=0, le=10)

    # Storage paths
    data_dir: str = "data"
    max_upload_mb: int = Field(default=25, ge=1, le=200)

    # Parsing & Chunking thresholds
    min_chars_per_page: int = Field(default=40, ge=1, le=500)
    max_ocr_pages_per_upload: int = Field(default=15, ge=0, le=200)
    chunk_min_words: int = Field(default=250, ge=20, le=2000)
    chunk_max_words: int = Field(default=2200, ge=200, le=10000)
    chunk_overlap_chars: int = Field(default=150, ge=0, le=1000)
    dedup_jaccard_threshold: float = Field(default=0.82, ge=0.5, le=1.0)
    max_target_questions: int = Field(default=200, ge=10, le=500)

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir)

    @property
    def db_path(self) -> Path:
        return self.data_path / "tutor.db"

    @property
    def markdown_dir(self) -> Path:
        return self.data_path / "markdown"

    @property
    def assets_dir(self) -> Path:
        return self.data_path / "assets"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
