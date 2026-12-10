from fastapi import Depends

from app.config import Settings, get_settings
from app.errors import LLMNotConfigured
from app.llm.base import LLMProvider
from app.llm.gemini import GeminiProvider
from app.llm.groq import GroqProvider


def build_provider(settings: Settings, temperature: float | None = None) -> LLMProvider:
    """The provider and model chosen in .env; temperature is left to the API if None."""
    key, model, provider = {
        "gemini": (settings.gemini_api_key, settings.gemini_model, GeminiProvider),
        "groq": (settings.groq_api_key, settings.groq_model, GroqProvider),
    }[settings.llm_provider]
    if not key or not key.get_secret_value():
        name = f"{settings.llm_provider.upper()}_API_KEY"
        raise LLMNotConfigured(f"Set {name} in .env to generate fixes.")
    return provider(key.get_secret_value(), model, temperature=temperature)


def get_provider(settings: Settings = Depends(get_settings)) -> LLMProvider:
    return build_provider(settings)
