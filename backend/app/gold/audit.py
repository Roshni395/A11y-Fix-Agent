"""Checks your labels against the link rule, and sets up a second look at the ones it contradicts.

Usage: python -m app.gold.audit [--labeller Roshni] [--auto-label]
                                [--make-pass NAME [--content-only] [--replace-pass]]
                                [--apply NAME]

The rule (see app.fixer.links): a link that only leads to the image itself is ignored; an
image in a link with text or a name of its own is decorative; an image alone in a link is
functional. An image the link does not settle is judged by its content, so it is never
functional. Skips never contradict anything.

--make-pass NAME  makes a pass of the contradicted images only. Label them at /label under
                  that name (the card shows the link facts).
--content-only   with --make-pass: only the images the rule leaves to their content (the
                  pass then offers decorative, informative, text-image and complex).
--replace-pass   with --make-pass: make an existing pass again (not once it has labels).
--auto-label     gives your label to every image the link rule settles (decorative or
                  functional), recorded as "auto: link rule". Skips and labels that already
                  agree are left alone; old labels stay in labels.jsonl.
--apply NAME      once that pass is finished, gives the labeller those new labels. The
                  old labels stay in labels.jsonl, each new line saying what it replaced.
"""

import argparse
import sys
from collections import Counter

from app.config import get_settings
from app.fixer.links import LinkFacts
from app.gold import LABELS, SKIP
from app.gold.collect import gold_dir
from app.gold.links import candidate_links
from app.gold.store import GoldStore, PassError

DEFAULT_LABELLER = "Roshni"
AUTO_SOURCE = "auto: link rule"
CONTENT_ROLES = ("decorative", "informative", "text-image", "complex")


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


def settled_answers(store: GoldStore) -> dict[str, str]:
    """image id -> the role the link rule settles, for the images it settles."""
    answers = {}
    for candidate in store.candidates():
        if role := candidate_links(candidate).decided_role:
            answers[candidate["id"]] = role
    return answers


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
    parser.add_argument("--auto-label", action="store_true")
    parser.add_argument("--content-only", action="store_true")
    parser.add_argument("--replace-pass", action="store_true")
    args = parser.parse_args()
    store = GoldStore(gold_dir(get_settings()))
    try:
        if args.apply:
            changes = store.apply_recheck(args.apply, args.labeller)
            moved = sum(old != new for _, old, new in changes)
            print(f"Applied {len(changes)} labels to {args.labeller}; {moved} changed.")
            return
        if args.auto_label:
            answers = settled_answers(store)
            changes = store.auto_label(args.labeller, answers, AUTO_SOURCE)
            mine = store.current().get(args.labeller, {})
            skipped = sum(mine.get(i, {}).get("label") == SKIP for i in answers)
            print(
                f"The link rule settles {len(answers)} images. Changed {len(changes)} of "
                f"{args.labeller}'s labels to its answer ({AUTO_SOURCE}); "
                f"{len(answers) - len(changes) - skipped} already agreed; {skipped} skips left alone."
            )
            for (old, new), count in sorted(Counter((o, n) for _, o, n in changes).items()):
                print(f"  {old:<12} -> {new:<12} {count}")
            return
        mine = store.current().get(args.labeller, {})
        found = audit(store, args.labeller)
        if args.make_pass and args.content_only:
            found = [f for f in found if f["facts"].decided_role is None]
        print(report(found, sum(e["label"] != SKIP for e in mine.values()), args.labeller))
        if args.make_pass:
            roles = CONTENT_ROLES if args.content_only else LABELS
            store.create_recheck(
                args.make_pass, args.labeller, [f["id"] for f in found], roles, args.replace_pass
            )
            print(
                f"\nPass {args.make_pass!r}: {len(found)} images to label, "
                f"choices: {', '.join(roles)}. Label them at /label under that name."
            )
    except PassError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
