from app.models import Violation, ViolationNode


def _selector(target: list) -> str:
    # axe nests the list for elements inside iframes and shadow roots.
    return " >>> ".join(
        part if isinstance(part, str) else _selector(part) for part in target
    )


def _failure_summary(node: dict) -> str:
    # Incomplete results may have no summary; the reasons are in the checks.
    if summary := node.get("failureSummary"):
        return summary
    checks = [*node.get("any", []), *node.get("all", []), *node.get("none", [])]
    return "; ".join(check["message"] for check in checks)


def to_violations(raw: list[dict]) -> list[Violation]:
    return [
        Violation(
            rule_id=item["id"],
            impact=item.get("impact"),
            wcag_tags=[tag for tag in item["tags"] if tag.startswith("wcag")],
            help=item["help"],
            help_url=item["helpUrl"],
            nodes=[
                ViolationNode(
                    selector=_selector(node["target"]),
                    html=node["html"],
                    failure_summary=_failure_summary(node),
                )
                for node in item["nodes"]
            ],
        )
        for item in raw
    ]
