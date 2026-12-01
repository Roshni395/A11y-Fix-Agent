from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./a11y.db"
    data_dir: str = "data"
    scan_timeout_seconds: float = 30
    network_idle_timeout_seconds: float = 10
    allow_private_urls: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
