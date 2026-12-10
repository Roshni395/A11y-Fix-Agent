"""Offline evaluation of three ways to write alt text, run on the gold dataset.

A = image only, B = image + saved context, C = the full agent pipeline without applying
anything to a page. Everything is read from data/gold and written to data/eval.
"""

import re
from pathlib import Path

from app.config import Settings

VARIANTS = ("A", "B", "C")
DEFAULT_LABELLER = "Roshni"
SEED = 42
RATING_COUNT = 60
TEMPERATURE = 0.0


def eval_dir(settings: Settings) -> Path:
    return Path(settings.data_dir) / "eval"


def model_id(settings: Settings) -> str:
    """Names the provider, model and temperature, so a changed model never reuses answers."""
    model = {"gemini": settings.gemini_model, "groq": settings.groq_model}[settings.llm_provider]
    return f"{settings.llm_provider}:{model}:t{TEMPERATURE:g}"


def run_dir(root: Path, model: str) -> Path:
    return root / "runs" / re.sub(r"[^\w.-]+", "_", model)
