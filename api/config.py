import logging

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    anthropic_api_key: str = ""
    api_token: str = "change-me"
    database_url: str = "postgresql+asyncpg://lexai:lexai_pass@localhost:5432/lexai"
    environment: str = "development"
    auto_seed: bool = True
    sentry_dsn: str = ""
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_dim: int = 384
    rag_similarity_threshold: float = 0.35
    courtlistener_api_key: str = ""
    allowed_origins: list[str] = ["http://localhost:3000"]

    model_config = SettingsConfigDict(
        env_file=(_ROOT_ENV, ".env"),
        extra="ignore",
    )


settings = Settings()


def setup_logging() -> logging.Logger:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    )
    return logging.getLogger("lexai-api")
