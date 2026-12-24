#!/usr/bin/env python3
"""Eternal Witness's return in the owner's Dathon list (§0z298): the card
with the highest row in the list's own table (`return_by_row` True, azusa's
rule, §0z277) against the tutor's want order (False), paired.

    python -m diagnostics.run_dathonlist_witness [--n=15000] [--seed0=5000]
                                                 [--out=PATH]

The owner, 2026-12-04: "Go ahead with the witness fix". The want order
took a two-mana land search on turn 9 in 604 of 866 returns. The
machinery is `run_dathonlist_lock`'s (each arm paired against the
default pilot, T20 with T10 read off the same games); only the arms
differ.
"""
import sys

from diagnostics.archive import run_dathonlist_lock as LOCK

ARMS = {"default": {}, "return_by_row=True": {"return_by_row": True}}


def main():
    LOCK.ARMS = ARMS
    LOCK.TITLE = "Eternal Witness's return (§0z298)"
    return LOCK.main()


if __name__ == "__main__":
    sys.exit(main())
