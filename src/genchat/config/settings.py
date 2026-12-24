# src/genchat/config/settings.py

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Типизированная конфигурация приложения genchat."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Общие настройки приложения
    app_name: str = "genchat"
    app_env: Literal["dev", "prod", "test"] = "dev"
    debug: bool = True

    # База данных PostgreSQL
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@127.0.0.1:5432/genchat",
        description="DSN подключения к PostgreSQL для SQLAlchemy async.",
    )

    # Файловое хранилище и лимиты вложений
    storage_dir: Path = Field(
        default=Path("data/uploads"),
        description="Корневая директория для сохранения загруженных файлов.",
    )
    max_upload_size_bytes: int = 20 * 1024 * 1024  # 20 МБ

    # Настройки корпоративного vLLM: генеративная и Vision модель
    llm_generative_url: str = Field(
        default="http://du.iba",
        description="OpenAI-compatible base URL генеративной модели (без /chat/completions).",
    )
    llm_generative_model: str = Field(
        default="generative-model",
        description="Имя генеративной модели на vLLM endpoint.",
    )
    llm_api_key: SecretStr = Field(
        default=SecretStr("EMPTY"),
        description="API-ключ для генеративного vLLM.",
    )
    llm_temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    llm_max_context_tokens: int = Field(default=131_072, ge=1024)

    # Настройки корпоративного vLLM: модель эмбеддингов (Qwen3-Embedding-8B)
    llm_embedding_url: str = Field(
        default="http://du.iba",
        description="OpenAI-compatible base URL модели эмбеддингов.",
    )
    llm_embedding_model: str = Field(
        default="embedding-model",
        description="Имя embedding-модели на vLLM endpoint.",
    )
    llm_embedding_api_key: SecretStr = Field(
        default=SecretStr("EMPTY"),
        description="API-ключ для embedding vLLM.",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Возвращает кэшированный экземпляр настроек приложения."""
    return Settings()
