"""The three ways to write alt text.

A: the image alone. B: the image and the saved page context, one call. C: the agent's
own graph (classify, draft, guardrails, up to three attempts), run offline.

C2 is C after the caption, name and length fixes, and C3 is C2 with a reworded caption
instruction. Each is stored under its own name, so earlier results stay to compare with.
"""

from dataclasses import dataclass, replace

from pydantic import Field

from app.evaluation.calls import CachingProvider
from app.evaluation.inputs import EvalImage
from app.fixer.graph import Tools, build_graph
from app.fixer.prompts import ROLES, WRITING, link_note
from app.fixer.prompts import _describe as describe
from app.fixer.schemas import Role, Status, Strict
from app.llm.base import LLMError, LLMUnavailableError

TASK = (
    "Write the text alternative for this image. First decide the role the image plays "
    "on its page, then write alt. For a decorative image alt is an empty string."
)
ANSWERED = ("ok", Status.VERIFIED.value)
PIPELINES = ("C", "C2", "C3")


class EvalAnswer(Strict):
    role: Role
    alt: str = Field(description="The text alternative; empty if decorative")


def prompt_a() -> str:
    return "\n\n".join(
        [TASK, ROLES, WRITING, "Only the image is attached. No page information is available."]
    )


def prompt_b(image: EvalImage) -> str:
    return "\n\n".join(
        [TASK, ROLES, link_note(image.context.links), WRITING, describe(image.context, True)]
    )


@dataclass
class Result:
    variant: str
    image_id: str
    role: str | None
    alt: str
    # ok (A and B); for C verified, needs_review or failed. failed also means an error.
    status: str
    reason: str = ""
    tokens: int = 0
    seconds: float = 0
    calls: int = 0
    # C only
    shortcut: bool = False
    attempts: int = 0
    rejections: list | None = None
    gate: str = ""

    @property
    def answered(self) -> bool:
        return self.status in ANSWERED


def _clean(role: Role, alt: str) -> str:
    return "" if role == Role.DECORATIVE else " ".join(alt.split())


def _spent(provider: CachingProvider, start: int) -> dict:
    calls = provider.log[start:]
    return {
        "tokens": sum(c.tokens for c in calls),
        "seconds": sum(c.seconds for c in calls),
        "calls": len(calls),
    }


def run_single(variant: str, image: EvalImage, provider: CachingProvider) -> Result:
    start = len(provider.log)
    prompt = prompt_a() if variant == "A" else prompt_b(image)
    try:
        answer = provider.generate(prompt, EvalAnswer, image.context.image).data
    except LLMError as error:
        # An unavailable model is not an answer: LLMUnavailableError is left to the caller.
        if isinstance(error, LLMUnavailableError):
            raise
        return Result(variant, image.id, None, "", "failed", str(error), **_spent(provider, start))
    return Result(
        variant, image.id, answer.role.value, _clean(answer.role, answer.alt), "ok",
        **_spent(provider, start),
    )  # fmt: skip


def run_pipeline(image: EvalImage, provider: CachingProvider) -> Result:
    start = len(provider.log)
    graph = build_graph(Tools(None, None, provider), offline=True)
    state = graph.invoke({"rule_id": "image-alt", "context": image.context})
    draft, classification = state.get("draft"), state.get("classification")
    role = draft.role if draft else classification.role if classification else None
    return Result(
        "C",
        image.id,
        role.value if role else None,
        " ".join((draft.attributes.alt or "").split()) if draft else "",
        Status(state["status"]).value,
        state.get("reason", ""),
        shortcut=bool(state.get("shortcut")),
        attempts=state.get("attempts", 0),
        rejections=[list(r) for r in state.get("rejections", [])],
        gate=state.get("gate", ""),
        **_spent(provider, start),
    )


def run_variant(variant: str, image: EvalImage, provider: CachingProvider) -> Result:
    if variant in PIPELINES:
        return replace(run_pipeline(image, provider), variant=variant)
    return run_single(variant, image, provider)
