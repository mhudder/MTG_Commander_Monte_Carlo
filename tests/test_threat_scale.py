#!/usr/bin/env python3
"""Threat scores mean the same thing in every active list (§0z358).

    python -m tests.test_threat_scale
    python -m tests.test_threat_scale --mutate    # 3 mutations, exact

`Card.threat` is how badly the pod wants a card countered or destroyed, typed by
hand, list by list. The owner, 2026-12-22: lists may differ ("some decks value
different components more than others"), but should be comparable. So this does
not ask that two lists agree on a card. It asks that a point is a point: each
list is read against ONE line through every list's scores (a constant, the mana
value, the card's types), which is what a card of that size and kind scores.

CASES
  A  each list's scored cards are within `BAND` of the line on average
  B  every artifact, enchantment and planeswalker that is not a mana source has
     a score, swap candidates included (an unscored one looks harmless next to
     the scored card it would replace)
  C  a card two lists share is within `SHARED` of itself (unscored: its
     stand-in)

`BAND` is 1.0: at the commit that wrote this the lists sit at -0.6 to +0.7, and
Dathon's sat at -1.6 (§0z358). Karlov is the high one and is left so: its scores
are on its combo pieces, and the cards it shares agree.

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  one list's scores are two points low        -> A, C
  one list's Sagas are unscored               -> B
  one copy of a shared card is three and a half higher -> C
A list two points low was written as A alone; the first run showed C reads it
too, through Revel in Riches, 2.5 apart already. A fourth, one list flat at 1,
broke the same two and was dropped.
"""
import dataclasses
import sys

import numpy as np

from edhmc.ledger import catalogs
from edhmc.pending import build_pending
from edhmc.registry import ACTIVE

MUTATE = "--mutate" in sys.argv
BAND, SHARED = 1.0, 3.0
TYPES = ("Creature", "Enchantment", "Artifact", "Planeswalker", "Instant",
         "Sorcery")
WORKS = {"Artifact", "Enchantment", "Planeswalker"}
# Auras whose mana is the engine's, not the card's own ability.
LAND_AURAS = {"Wild Growth", "Utopia Sprawl", "Fertile Ground",
              "Wolfwillow Haven", "Overgrowth"}


def lists():
    return {d: [c for c in build_pending(d)[0] if not c.is_land]
            for d in ACTIVE}


def traits(c):
    return [1.0, c.mv] + [float(t in c.types) for t in TYPES]


def drift(decks):
    """Each list's mean distance from the line through all of them."""
    rows = [(d, c) for d, cs in decks.items() for c in cs if c.threat]
    x = np.array([traits(c) for _d, c in rows])
    y = np.array([float(c.threat) for _d, c in rows])
    off = y - x @ np.linalg.lstsq(x, y, rcond=None)[0]
    return {d: float(np.mean([o for o, (e, _c) in zip(off, rows) if e == d]))
            for d in decks}


def stands_for(c):
    """What the pod reads (`opponents.counter_threat`)."""
    return float(c.threat) or max(c.power * 0.8, c.mv * 0.5)


def run_cases(decks):
    failed = set()

    def check(label, bad, said):
        print(f"  {'FAIL' if bad else 'PASS'}  {label}\n        {said}")
        if bad:
            failed.add(label[0])
    off = drift(decks)
    check("A a point is a point", [d for d in off if abs(off[d]) > BAND],
          "  ".join(f"{d} {v:+.2f}" for d, v in off.items()))
    pool = {d: cs + [c for c in catalogs()[d][1].values() if not c.is_land]
            for d, cs in decks.items()}
    blank = [f"{d}: {c.name}" for d, cs in pool.items() for c in cs
             if not c.threat and c.types & WORKS and not c.mana_ability
             and "Creature" not in c.types and c.name not in LAND_AURAS]
    check("B nothing that works is unscored", blank, blank[:5] or "none")
    seen = {}
    for d, cs in decks.items():
        for c in cs:
            seen.setdefault(c.name, {})[d] = stands_for(c)
    apart = {n: v for n, v in seen.items()
             if max(v.values()) - min(v.values()) > SHARED}
    check("C a shared card is near itself", apart, apart or "none")
    return failed


def main():
    decks = lists()
    if not MUTATE:
        failed = run_cases(decks)
        print(f"\n{3 - len(failed)} passed, {len(failed)} failed")
        return 1 if failed else 0

    def changed(deck, f):
        return {d: [f(c) if d == deck else c for c in cs]
                for d, cs in decks.items()}

    def to(c, v):
        return dataclasses.replace(c, threat=float(v))
    muts = {
        "one list's scores are two points low":
            ({"A", "C"}, changed("shilgengar",
                            lambda c: to(c, c.threat - 2) if c.threat else c)),
        "one list's Sagas are unscored":
            ({"B"}, changed("dathonlist", lambda c: to(c, 0)
                            if "Enchantment" in c.types
                            and "Creature" not in c.types
                            and c.name != "Exploration" and c.threat < 6.6
                            else c)),
        "one copy of a shared card is three and a half higher":
            ({"C"}, changed("rendmaw", lambda c: to(c, c.threat + 3.5)
                            if c.name == "Sol Ring" else c)),
    }
    bad = 0
    for label, (want, d) in muts.items():
        print(f"-- {label}")
        broke = run_cases(d)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
