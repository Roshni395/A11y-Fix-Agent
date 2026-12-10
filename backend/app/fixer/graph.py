"""The loop for one element:

gather -> lookup caches -> classify (images) -> draft -> review -> apply and check
A rejected answer is redrafted with the reason, up to MAX_ATTEMPTS attempts.
"""

from dataclasses import dataclass
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from playwright.sync_api import ElementHandle
from pydantic import BaseModel
from sqlmodel import Session

from app.fixer import cache, prompts
from app.fixer.context import ElementContext, gather_context
from app.fixer.dom import apply_fix, check_element
from app.fixer.guardrails import borrowed_from_nearby, check
from app.fixer.rules import IMAGE_RULES
from app.fixer.schemas import Attributes, Classification, FixDraft, Role, Status
from app.fixer.third_party import REASON
from app.llm.base import LLMError, LLMOutputError, LLMProvider, LLMUnavailableError
from app.scanner.session import PageSession

MAX_ATTEMPTS = 3  # the first try and two retries
CONFIDENCE_THRESHOLD = 0.7


class State(TypedDict, total=False):
    rule_id: str
    element: ElementHandle
    context: ElementContext
    classification: Classification
    draft: FixDraft
    cached: bool
    classification_cached: bool
    retry: bool
    # A draft made without the model, dropped if it is rejected.
    shortcut: bool
    feedback: str
    attempts: int
    tokens: int
    status: Status
    reason: str
    # Every answer turned down on the way, as (kind, why); kept for evaluation.
    rejections: list[tuple[str, str]]
    # Set when review held the draft back: "low_confidence" or "nearby_text".
    gate: str


@dataclass
class Tools:
    # page and db are None when the graph runs offline on saved context.
    page: PageSession | None
    db: Session | None
    provider: LLMProvider


def _rejected(
    state: State, reason: str, attempts: int, kind: str = "guardrail"
) -> State:
    update: State = {
        "rejections": [*state.get("rejections", []), (kind, reason)],
        "retry": True,
        "cached": False,
        "shortcut": False,
        "feedback": reason,
        "attempts": attempts,
    }
    if attempts >= MAX_ATTEMPTS:
        update |= {"status": Status.FAILED, "reason": reason}
    return update


def _decorative(rule_id: str) -> FixDraft:
    attributes = (
        Attributes(alt="")
        if rule_id == "image-alt"
        else Attributes(aria_hidden="true")
    )
    return FixDraft(
        role=Role.DECORATIVE,
        attributes=attributes,
        confidence=1,
        reasoning="The link or button around it already has a name.",
    )


def _next_writer(state: State) -> str:
    needs_role = state["rule_id"] in IMAGE_RULES and "classification" not in state
    return "classify" if needs_role else "draft"


def build_graph(tools: Tools, offline: bool = False):
    """offline: the state already holds the context. Nothing is gathered from a page,
    no cache is used, and a verified draft is not applied to any element."""

    def ask(state: State, prompt: str, schema: type[BaseModel], key: str) -> State:
        attempts, tokens = state.get("attempts", 0), state.get("tokens", 0)
        try:
            response = tools.provider.generate(prompt, schema, state["context"].image)
        except LLMOutputError as error:
            update = _rejected(state, str(error), attempts + 1, "invalid_output")
            return update | {"tokens": tokens + error.tokens}
        except LLMUnavailableError:
            raise
        except LLMError as error:
            return {
                "status": Status.FAILED,
                "reason": str(error),
                "tokens": tokens + error.tokens,
            }
        return {key: response.data, "retry": False, "tokens": tokens + response.tokens}

    def gather(state: State) -> State:
        if offline:
            context = state["context"]
        else:
            context = gather_context(tools.page, state["element"], state["rule_id"])
        rule_id = state["rule_id"]
        if rule_id == "image-alt" and context.tracking_pixel:
            return {"context": context, "draft": _decorative(rule_id), "shortcut": True}
        if context.third_party:
            return {"context": context, "status": Status.THIRD_PARTY, "reason": REASON}
        if rule_id in IMAGE_RULES and context.parent_named:
            return {"context": context, "draft": _decorative(rule_id), "shortcut": True}
        return {"context": context}

    def lookup(state: State) -> State:
        update: State = {"cached": False, "classification_cached": False}
        if offline:
            return update
        key = cache.draft_key(state["rule_id"], state["context"])
        if draft := cache.load_draft(tools.db, key):
            update |= {"draft": draft, "cached": True}
        # Loaded even with a cached draft: review needs the text seen in the image.
        if state["rule_id"] in IMAGE_RULES:
            if found := cache.load_classification(tools.db, state["context"]):
                update |= {"classification": found, "classification_cached": True}
        return update

    def classify(state: State) -> State:
        prompt = prompts.classify_prompt(state["context"])
        update = ask(state, prompt, Classification, "classification")
        if found := update.get("classification"):
            cache.store_classification(tools.db, state["context"], found)
        return update

    def draft(state: State) -> State:
        prompt = prompts.draft_prompt(
            state["rule_id"],
            state["context"],
            state.get("classification"),
            state.get("feedback", ""),
            state.get("classification_cached", False),
        )
        update = ask(state, prompt, FixDraft, "draft")
        if "draft" in update:
            update["attempts"] = state.get("attempts", 0) + 1
        return update

    def review(state: State) -> State:
        proposal = state["draft"]
        classification = state.get("classification")
        seen = classification.visible_text if classification else ""
        if problem := check(state["rule_id"], proposal, state["context"], seen):
            return _rejected(state, problem, state.get("attempts", 0))
        if proposal.confidence < CONFIDENCE_THRESHOLD:
            return {
                "status": Status.NEEDS_REVIEW,
                "gate": "low_confidence",
                "reason": f"Confidence below {CONFIDENCE_THRESHOLD}; not applied.",
            }
        if borrowed := borrowed_from_nearby(
            state["rule_id"], proposal, state["context"], seen
        ):
            return {
                "status": Status.NEEDS_REVIEW,
                "gate": "nearby_text",
                "reason": f'"{borrowed}" comes only from nearby text; not applied.',
            }
        return {"retry": False}

    def apply(state: State) -> State:
        if offline:
            return {"status": Status.VERIFIED, "reason": ""}
        revert = apply_fix(state["element"], state["draft"].attributes.to_dom())
        if failure := check_element(state["element"], state["rule_id"]):
            revert()
            reason = f"axe still fails: {failure}"
            return _rejected(state, reason, state.get("attempts", 0), "axe")
        return {"status": Status.VERIFIED, "reason": ""}

    def route(otherwise: str):
        def choose(state: State) -> str:
            if state.get("status"):
                return END
            return _next_writer(state) if state.get("retry") else otherwise

        return choose

    def after_gather(state: State) -> str:
        if state.get("status"):
            return END
        return "apply" if state.get("shortcut") else "lookup"

    def after_lookup(state: State) -> str:
        return "review" if state["cached"] else _next_writer(state)

    graph = StateGraph(State)
    for node in (gather, lookup, classify, draft, review, apply):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "gather")
    graph.add_conditional_edges("gather", after_gather, ["lookup", "apply", END])
    writers = ["classify", "draft"]
    graph.add_conditional_edges("lookup", after_lookup, ["review", *writers])
    graph.add_conditional_edges("classify", route("draft"), [*writers, END])
    graph.add_conditional_edges("draft", route("review"), ["review", *writers, END])
    graph.add_conditional_edges("review", route("apply"), ["apply", *writers, END])
    graph.add_conditional_edges("apply", route(END), [*writers, END])
    return graph.compile()
