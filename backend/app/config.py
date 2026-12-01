from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./a11y.db"
    data_dir: str = "data"
    scan_timeout_seconds: float = 30
    network_idle_timeout_seconds: float = 10
    allow_private_urls: bool = False
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_api_key: SecretStr | None = None
    groq_model: str = "qwen/qwen3.8-27b"
    frontend_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    llm_provider: Literal["gemini", "groq"] = "gemini"


@lru_cache
def get_settings() -> Settings:
    return Settings()
