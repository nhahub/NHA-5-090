"""Configuration settings for GEM backend."""
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings placeholder."""

    app_name: str = "GEM Backend"
    app_env: str = "development"
    debug: bool = True
    host: str = "0.0.0.0"
    port: int = 8000
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/gem_db"
    max_chat_message_length: int = 1000
    idempotency_window_seconds: int = 600
    content_environment: str = "public"
    chat_rate_limit_per_minute: int = 20
    max_nearby_places: int = 5
    tours_page_size_default: int = 20
    tours_page_size_max: int = 100
    content_retrieval_backend: Literal["seed", "postgres"] = "seed"
    # Character Guide retrieval: "seed" keeps the existing evidence source; "uc7" uses the UC-7 corpus
    # (Arabic-aware keyword search, plus pgvector/e5 hybrid when uc7_embeddings="e5").
    character_retrieval_backend: Literal["seed", "uc7"] = "seed"
    uc7_embeddings: Literal["none", "e5"] = "none"
    uc7_pg_dsn: str | None = None            # psycopg DSN; defaults to database_url without "+asyncpg"
    uc7_vector_min_sim: float | None = None  # None -> GEM_VECTOR_MIN_SIM or 0.80 (tuned for multilingual-e5-small only)
    uc7_dev_index_drafts: bool = False       # serve Draft records (never when content_environment is "public")
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-6.2-astra"
    sovereign_api: SecretStr | None = None
    sovereign_base_url: str = "https://backend.sovereigneg.com/v1"
    sovereign_model: str = "SovereignEG/Qwen3.8-27B-FP8"
    llm_provider: Literal["openai", "sovereign"] = "sovereign"
    llm_generation_enabled: bool = False
    llm_translation_enabled: bool = False
    llm_generation_timeout_seconds: float = 8.0
    speech_models_dir: str = ".models"
    speech_stt_model: str = "small"
    speech_tts_ar_model: str = "facebook/mms-tts-ara"
    speech_tts_voice_en: str = "en_US-lessac-medium"
    speech_max_audio_bytes: int = 10_000_000
    speech_max_audio_seconds: int = 30

    concierge_retry_limit: int = 2
    concierge_repair_limit: int = 2
    uc11_test_mode: bool = False

    def validate_uc11_test_mode(self) -> None:
        if self.uc11_test_mode and getattr(self, "content_environment", "public") == "production":
            raise ValueError("uc11_test_mode cannot be enabled when content_environment == 'production'")

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
settings.validate_uc11_test_mode()
