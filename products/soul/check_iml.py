#!/usr/bin/env python3
"""Checks for the published SOUL, one thin wrapper over products/check_product.py.

The A2, A5 and A6 items of products/soul/ACCEPTANCE.ilang.md call this path without
--dir, so it stays. The checks themselves live in one place, so the two entry points
cannot drift in their exit codes, network-error handling or round-trip rules.

    python products/soul/check_iml.py --iml [--codec DIR]
    python products/soul/check_iml.py --length
    python products/soul/check_iml.py --site URL

Exit code 0 when the check passes, 1 when it fails, 2 when it could not run.
Without --codec the codec is cloned at the pinned commit into a temporary directory
and removed afterwards.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PRODUCTS = os.path.dirname(HERE)
MAX_CHARS = 2000

sys.path.insert(0, PRODUCTS)
import check_product as cp  # noqa: E402  (the path is anchored to this file)


def main():
    p = argparse.ArgumentParser(description="SOUL product acceptance checks")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--iml", action="store_true")
    g.add_argument("--length", action="store_true")
    g.add_argument("--site", metavar="URL")
    p.add_argument("--codec", metavar="DIR")
    a = p.parse_args()
    if a.codec and not a.iml:
        p.error("--codec applies to --iml only")
    if a.iml:
        return cp.check_iml(HERE, a.codec)
    if a.length:
        return cp.check_length(HERE, MAX_CHARS)
    return cp.check_site(HERE, a.site)


if __name__ == "__main__":
    sys.exit(main())
