#!/usr/bin/env python3
"""§0z239 (queue item 50): the pod's answers on YOUR turn read the mana it
left untapped.

    python -m tests.test_pod_answers
    python -m tests.test_pod_answers --mutate   # 3 mutations, exact sets

Each case: a rendmaw game on emptied opponents, your battlefield set by
hand, opponent 0 given the mana the case names, and one pod action called
directly. A counterspell that needs its cost is `test_pod_decks` J.

CASES
  A  ward reads mana: Tivit's {3} on a 3-mana removal needs 6 -- with 5
     left it is not paid, with 6 it is (on pod turn 6, where a reading by
     the turn pays it either way)
  D  no turn gate: on pod turn 2 with 2 mana left, a Counterspell is cast
  E  a held answer (Krosan Grip, 3) at your end step: 2 mana left, not cast,
     the permanent stays; 3 left, cast and charged

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  ward reads the turn (WARD_READS_MANA False)        -> A
  counterspells wait for pod turn 3                  -> D
  held answers ignore mana (`can_pay`)               -> E
"""
import random
import sys

import edhmc.engine as EN
import edhmc.opponents as O
import edhmc.pod_colours as CO
import edhmc.pod_decks as PD
import edhmc.rendmaw as RM_
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(mana, turn=6, **cfg):
    deck, cmd = RM.build()
    g = P.quiet(RM_.Game(list(deck), cmd, {**DEFAULT_CFG, **cfg},
                         random.Random(1), seed_for_pod=1))
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.commander_cast = True
    g.turn = turn
    o = g.opponents[0]
    o.mana_left = mana
    return g, o


def run_cases():
    PASS.clear()
    FAIL.clear()

    got = []
    for m in (5.0, 6.0):
        g, o = game(m)
        got.append(O.ward_payable(g, 3, o))
    check("A Tivit's {3}: not with 5 left, paid with 6", got, [False, True])

    g, o = game(2.0, turn=2)
    P.holds(o, "Counterspell", lands=2)
    g.counter_rolls = [[[0.0] * 3 for _ in range(O.N_COUNTER_SLOTS)]
                       for _ in range(30)]
    card = max(g.library, key=lambda c: O.counter_threat(g, c))
    check("D no turn gate: pod turn 2, 2 left, cast",
          O._countered(g, card, 0), True)

    got = []
    for m in (2, 3):
        g, o = game(float(m), pod_answer_bar=0.0)
        P.holds(o, "Krosan Grip", lands=m)
        g.board.append(EN.Permanent(
            card=next(c for c in g.library if c.name == "Ashnod's Altar"),
            sick=False))
        O.held_answer_window(g, "end")
        got.append((g.m["answers_spent_end"],
                    any(p.card.name == "Ashnod's Altar" for p in g.board),
                    o.mana_left))
    check("E a held answer: not cast with 2, cast with 3", got,
          [(0, True, 2.0), (1, False, 0.0)])
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("§0z239: the pod's answers on your turn read its mana\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real = PD.counter_for

    def late_counters(o, *a, **k):
        g = k.get("g")
        if g is not None and O.pod_turn(g) < 3:
            return None
        return real(o, *a, **k)

    muts = {
        "ward reads the turn": ({"A"}, O, "WARD_READS_MANA", False),
        "counterspells wait for pod turn 3": (
            {"D"}, PD, "counter_for", late_counters),
        "held answers ignore mana": (
            {"E"}, CO, "can_pay", lambda *a, **k: True),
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
