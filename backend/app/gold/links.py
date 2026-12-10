"""Link facts for a collected image, from its saved HTML (see app.fixer.links)."""

from app.fixer.links import LinkFacts, link_facts


def candidate_links(candidate: dict) -> LinkFacts:
    saved = candidate["context"]
    return link_facts(
        saved.get("parent_interactive", ""), saved.get("parent_text", ""), candidate["page_url"]
    )
