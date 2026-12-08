"""Makes a repeat labelling pass, to measure how consistent one labeller is.

Usage: python -m app.gold.passes --from roshni --name roshni-pass2 [--count 50] [--seed 7]

Picks count images the first labeller labelled (skips left out) and puts them in a new
random order. Then label at /label under the pass name: only those images appear, and
the first-pass labels are never shown. Compare the two with:
python -m app.gold.kappa --a roshni --b roshni-pass2
"""

import argparse
import sys

from app.config import get_settings
from app.gold.collect import gold_dir
from app.gold.store import GoldStore, PassError


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from", dest="source", required=True, help="first-pass labeller")
    parser.add_argument("--name", required=True, help="name to label the repeat pass under")
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    store = GoldStore(gold_dir(get_settings()))
    try:
        ids = store.create_pass(args.name, args.source, args.count, args.seed)
    except PassError as error:
        sys.exit(str(error))
    print(f"Pass {args.name!r}: {len(ids)} images from {args.source}'s labels, new order.")
    print(f"Label them at /label with the name {args.name!r}.")


if __name__ == "__main__":
    main()
