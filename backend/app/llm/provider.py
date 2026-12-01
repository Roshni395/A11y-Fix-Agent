from fastapi import Depends

from app.config import Settings, get_settings
from app.errors import LLMNotConfigured
from app.llm.base import LLMProvider
from app.llm.gemini import GeminiProvider


def get_provider(settings: Settings = Depends(get_settings)) -> LLMProvider:
    if not settings.gemini_api_key:
        raise LLMNotConfigured("Set GEMINI_API_KEY in .env to generate fixes.")
    return GeminiProvider(
        settings.gemini_api_key.get_secret_value(), settings.gemini_model
    )
