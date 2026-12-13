"""Routes for the blind rating page, and the report's figures.

Nothing sent to the rating page names a variant; /summary holds aggregates only."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, StringConstraints
from starlette.exceptions import HTTPException

from app.config import Settings, get_settings
from app.evaluation import eval_dir, model_id, run_dir
from app.evaluation.inputs import TEXT_FIELDS, load_images
from app.evaluation.rate import RatingError, RatingStore, read_rating_set
from app.evaluation.summary import build_summary
from app.gold.collect import gold_dir

router = APIRouter(prefix="/eval")

Rater = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
SHOWN = (*TEXT_FIELDS, "file_name", "source_url")


class SlotRating(BaseModel):
    slot: int
    accuracy: int = Field(ge=1, le=5)
    usefulness: int = Field(ge=1, le=5)
    made_up: bool


class RatingRequest(BaseModel):
    rater: Rater
    image_id: str
    ratings: list[SlotRating]


def get_store(settings: Settings = Depends(get_settings)) -> RatingStore:
    root = eval_dir(settings)
    if read_rating_set(root) is None:
        raise HTTPException(
            409, "No rating set yet. Run: python -m app.evaluation rating-set"
        )
    return RatingStore(root, run_dir(root, model_id(settings)))


def _state(store: RatingStore, rater: str, settings: Settings) -> dict:
    progress = store.progress(rater)
    image_id = progress.pop("image_id")
    item = None
    if image_id:
        image = load_images(
            gold_dir(settings), eval_dir(settings), _labeller(settings), False, {image_id}
        )[0]
        fields = image.context.text_fields()
        base = f"/gold/files/{image_id}"
        item = {
            "image_id": image_id,
            "page_url": image.page_url,
            "image_url": f"{base}/image",
            "screenshot_url": f"{base}/screenshot",
            "context": {name: fields[name] for name in SHOWN if name in fields},
            "texts": store.view(image_id, rater),
        }
    return {**progress, "item": item}


def _labeller(settings: Settings) -> str:
    path = eval_dir(settings) / "rating_set.json"
    return json.loads(path.read_text(encoding="utf-8"))["labeller"]


@router.get("/summary")
def summary(settings: Settings = Depends(get_settings)) -> dict:
    return build_summary(settings)


@router.get("/next")
def next_item(
    rater: Annotated[str, Query(min_length=1, max_length=40)],
    store: RatingStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> dict:
    return _state(store, rater.strip(), settings)


@router.post("/ratings")
def add_rating(
    request: RatingRequest,
    store: RatingStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> dict:
    try:
        store.rate(request.image_id, request.rater, [r.model_dump() for r in request.ratings])
    except RatingError as error:
        raise HTTPException(409, str(error)) from None
    return _state(store, request.rater, settings)
