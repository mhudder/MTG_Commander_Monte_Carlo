#!/usr/bin/env python3
"""§0z236 (queue item 50): the pod's opening hands and its first draw.

    python -m tests.test_pod_library
    python -m tests.test_pod_library --mutate   # 2 mutations, exact sets

The mulligan cases hand `opponents.opening_hand` a stand-in shuffle that
deals the hands a case names, from 37 lands and 62 spells. A rock that makes
mana at once and a ramp land that enters tapped are `test_pod_decks` C.

CASES
  C1 a first hand of three lands is kept: seven cards
  C2 one land, then two: the FREE mulligan (103.5c), seven cards kept
  C3 six lands, then one, then three: one counted mulligan, six kept
  C4 no hand ever has two lands: kept at five cards, never below (the rule)
  C5 six lands, then six again: the second hand is kept, seven cards
  F  103.8c: on the game's first turn each opponent draws -- a hand with no
     land and a land on top of the library has one on the battlefield

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the first mulligan is counted            -> C2, C3, C5
  no draw step                             -> F

UNMUTATED (§0z15): C1 and C4 are kept by every rule mutated.
"""
import random
import sys

import edhmc.opponents as O
import edhmc.pod_decks as PD
import edhmc.rendmaw as RM_
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
TEMPLATE = ["land"] * 37 + ["other"] * 62


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


class Deal:
    """A shuffle that deals the next named hand: `lands` lands then spells
    in the first seven, and the rest of the template after."""

    def __init__(self, *land_counts):
        self.left = list(land_counts)

    def shuffle(self, lib):
        n = self.left.pop(0)
        lands = [c for c in lib if c == "land"]
        rest = [c for c in lib if c != "land"]
        lib[:] = lands[:n] + rest[:7 - n] + lands[n:] + rest[7 - n:]


def kept(*land_counts):
    hand, library = O.opening_hand(Deal(*land_counts), TEMPLATE)
    return len(hand), len(hand) + len(library)


def run_cases():
    PASS.clear()
    FAIL.clear()

    check("C1 three lands: kept, seven cards", kept(3), (7, 99))
    check("C2 one land, then two: the free mulligan, seven", kept(1, 2),
          (7, 99))
    check("C3 six, one, three: one counted, six kept", kept(6, 1, 3),
          (6, 99))
    check("C4 never two lands: kept at five", kept(0, 1, 0, 1), (5, 99))
    check("C5 six, then six: the second is kept, seven", kept(6, 6), (7, 99))

    deck, cmd = RM.build()
    g = P.quiet(RM_.Game(list(deck), cmd, dict(DEFAULT_CFG),
                         random.Random(1), seed_for_pod=1))
    g.turn = 1
    O.pod_phase(g)
    check("F 103.8c: the first turn draws, and finds the land",
          [(o.deck.lands, len(o.deck.hand)) for o in g.opponents],
          [(1, 0)] * 3)
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("§0z236: the pod's opening hands and its first draw\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    muts = {
        "the first mulligan is counted": (
            {"C2", "C3", "C5"}, O, "FREE_MULLIGANS", 0),
        "no draw step": ({"F"}, PD, "draw_step", lambda g, i: None),
    }
    bad = 0
    for label, (want, module, name, val) in muts.items():
        print(f"-- {label}")
        saved = getattr(module, name)
        setattr(module, name, val)
        try:
            broke = run_cases()
        finally:
            setattr(module, name, saved)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if ok else 'MISMATCH'}\n")
    print(f"{len(muts) - bad} of {len(muts)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
