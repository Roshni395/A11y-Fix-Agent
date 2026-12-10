"""Routes for the labelling page. No model is called and no suggestion is given."""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, StringConstraints
from starlette.exceptions import HTTPException

from app.config import Settings, get_settings
from app.gold import LABELS, SKIP
from app.gold.collect import gold_dir
from app.gold.links import candidate_links
from app.gold.store import AlreadyLabelled, GoldStore, NothingToUndo

router = APIRouter(prefix="/gold")

Labeller = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Label = Literal[LABELS + (SKIP,)]  # type: ignore[valid-type]

# Image files come from other sites, and an SVG can hold script: never run any.
FILE_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
    "X-Content-Type-Options": "nosniff",
}


class LabelRequest(BaseModel):
    image_id: str
    labeller: Labeller
    label: Label


class UndoRequest(BaseModel):
    labeller: Labeller


def get_store(settings: Settings = Depends(get_settings)) -> GoldStore:
    return GoldStore(gold_dir(settings))


def _view(candidate: dict | None) -> dict | None:
    if candidate is None:
        return None
    base = f"/gold/files/{candidate['id']}"
    return {
        "id": candidate["id"],
        "page_url": candidate["page_url"],
        "alt": candidate["alt"],
        "alt_kind": candidate["alt_kind"],
        "width": candidate["width"],
        "height": candidate["height"],
        "context": candidate["context"],
        "links": candidate_links(candidate).as_dict(),
        "image_url": f"{base}/image",
        "screenshot_url": f"{base}/screenshot" if candidate["screenshot"] else None,
    }


def _state(store: GoldStore, labeller: str, show: dict | None = None) -> dict:
    progress = store.progress(labeller)
    return {
        **progress,
        "candidate": _view(show or progress["candidate"]),
        "choices": store.roles(labeller),
    }


@router.get("/next")
def next_image(
    labeller: Annotated[str, Query(min_length=1, max_length=40)],
    store: GoldStore = Depends(get_store),
) -> dict:
    return _state(store, labeller.strip())


@router.post("/labels")
def add_label(request: LabelRequest, store: GoldStore = Depends(get_store)) -> dict:
    if request.image_id not in {c["id"] for c in store.queue(request.labeller)}:
        raise HTTPException(404, f"No image {request.image_id} for {request.labeller}.")
    if request.label not in (*store.roles(request.labeller), SKIP):
        raise HTTPException(422, f"{request.label} is not one of the choices for {request.labeller}.")
    try:
        store.label(request.image_id, request.labeller, request.label)
    except AlreadyLabelled as error:
        raise HTTPException(409, str(error)) from None
    return _state(store, request.labeller)


@router.post("/undo")
def undo(request: UndoRequest, store: GoldStore = Depends(get_store)) -> dict:
    try:
        image_id = store.undo(request.labeller)
    except NothingToUndo as error:
        raise HTTPException(409, str(error)) from None
    return _state(store, request.labeller, store.candidate(image_id))


@router.get("/files/{image_id}/{kind}")
def read_file(
    image_id: str,
    kind: Literal["image", "screenshot"],
    store: GoldStore = Depends(get_store),
) -> FileResponse:
    candidate = store.candidate(image_id)
    relative = candidate and candidate[kind]
    path = store.root / relative if relative else None
    if path is None or not path.is_file():
        raise HTTPException(404, f"No {kind} for {image_id}.")
    media_type = "image/svg+xml" if path.suffix == ".svg" else None
    return FileResponse(Path(path), media_type=media_type, headers=FILE_HEADERS)
