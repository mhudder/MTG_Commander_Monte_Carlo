#!/usr/bin/env python3
"""§0z247 (queue item 52): the pod's mana creatures.

    python -m tests.test_pod_development
    python -m tests.test_pod_development --mutate   # 2 mutations, exact sets

CASES
  A  the untap step counts the mana creatures on the battlefield: with no
     land, two Llanowar Elves and a plain creature make 2
  B  a mana creature that died makes nothing: the same board after the Elves
     are killed makes 0

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  mana creatures make no mana (MANA_CREATURE_MANA 0)  -> A
  nothing dies                                        -> B
"""
import random
import sys

import edhmc.opponents as O
import edhmc.rendmaw as RM
from edhmc.decks import tivit_v1 as TV
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def run_cases():
    PASS.clear()
    FAIL.clear()

    deck, cmd = TV.build()
    g = P.quiet(RM.Game(list(deck), cmd, dict(DEFAULT_CFG), random.Random(1),
                        seed_for_pod=1))
    g.turn, g.pod_seat = 6, 0
    o = P.field(g.opponents[0], "Llanowar Elves", "Llanowar Elves",
                P.body(2, 2))
    O.pod_untap(g, 0)
    check("A the untap step counts two mana creatures", o.mana_left, 2.0)
    O.kill_pod_bodies(g, o, lambda b: b.mana)
    O.pod_untap(g, 0)
    check("B a dead mana creature makes nothing", o.mana_left, 0.0)
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("§0z247: the pod's mana creatures\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    muts = {
        "mana creatures make no mana": ({"A"}, "MANA_CREATURE_MANA", 0.0),
        "nothing dies": ({"B"}, "kill_pod_bodies", lambda *a, **k: 0),
    }
    bad = 0
    for label, (want, name, val) in muts.items():
        print(f"-- {label}")
        saved = getattr(O, name)
        setattr(O, name, val)
        try:
            broke = run_cases()
        finally:
            setattr(O, name, saved)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if ok else 'MISMATCH'}\n")
    print(f"{len(muts) - bad} of {len(muts)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
