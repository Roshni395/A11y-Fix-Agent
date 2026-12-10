"""Checks your labels against the link rule, and sets up a second look at the ones it contradicts.

Usage: python -m app.gold.audit [--labeller Roshni] [--make-pass NAME] [--apply NAME]

The rule (see app.fixer.links): a link that only leads to the image itself is ignored; an
image in a link with text or a name of its own is decorative; an image alone in a link is
functional. An image the link does not settle is judged by its content, so it is never
functional. Skips never contradict anything.

--make-pass NAME  makes a pass of the contradicted images only. Label them at /label under
                  that name (the card shows the link facts).
--apply NAME      once that pass is finished, gives the labeller those new labels. The
                  old labels stay in labels.jsonl, each new line saying what it replaced.
"""

import argparse
import sys
from collections import Counter

from app.config import get_settings
from app.fixer.links import LinkFacts
from app.gold import SKIP
from app.gold.collect import gold_dir
from app.gold.links import candidate_links
from app.gold.store import GoldStore, PassError

DEFAULT_LABELLER = "Roshni"


def contradicts(label: str, facts: LinkFacts) -> bool:
    if label == SKIP:
        return False
    settled = facts.decided_role
    return label != settled if settled else label == "functional"


def expected(facts: LinkFacts) -> str:
    return facts.decided_role or "not functional"


def audit(store: GoldStore, labeller: str) -> list[dict]:
    mine = store.current().get(labeller, {})
    found = []
    for candidate in store.candidates():
        event = mine.get(candidate["id"])
        facts = candidate_links(candidate)
        if event and contradicts(event["label"], facts):
            found.append(
                {"id": candidate["id"], "site": candidate["site"], "label": event["label"],
                 "expected": expected(facts), "facts": facts}
            )
    return found


def describe(facts: LinkFacts) -> str:
    return (
        f"link:{'yes' if facts.in_link else 'no'} text:{'yes' if facts.link_has_own_text else 'no'} "
        f"self:{'yes' if facts.link_to_self else 'no'}"
    )


def report(found: list[dict], labelled: int, labeller: str) -> str:
    lines = [
        f"{labeller}: {len(found)} of {labelled} labels contradict the link facts.",
        "",
        f"{'label':<12} {'rule says':<15} count",
    ]
    for (label, rule), count in sorted(Counter((f["label"], f["expected"]) for f in found).items()):
        lines.append(f"{label:<12} {rule:<15} {count}")
    lines += ["", f"{'id':<18} {'site':<28} {'label':<12} {'rule says':<15} facts"]
    lines += [
        f"{f['id']:<18} {f['site'][:27]:<28} {f['label']:<12} {f['expected']:<15} {describe(f['facts'])}"
        for f in found
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--labeller", default=DEFAULT_LABELLER)
    parser.add_argument("--make-pass", metavar="NAME")
    parser.add_argument("--apply", metavar="NAME")
    args = parser.parse_args()
    store = GoldStore(gold_dir(get_settings()))
    try:
        if args.apply:
            changes = store.apply_recheck(args.apply, args.labeller)
            moved = sum(old != new for _, old, new in changes)
            print(f"Applied {len(changes)} labels to {args.labeller}; {moved} changed.")
            return
        mine = store.current().get(args.labeller, {})
        found = audit(store, args.labeller)
        print(report(found, sum(e["label"] != SKIP for e in mine.values()), args.labeller))
        if args.make_pass:
            store.create_recheck(args.make_pass, args.labeller, [f["id"] for f in found])
            print(f"\nPass {args.make_pass!r}: {len(found)} images. Label them at /label under that name.")
    except PassError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
