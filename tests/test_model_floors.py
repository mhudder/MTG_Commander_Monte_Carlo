#!/usr/bin/env python3
"""The floors §0z192 found holding, pinned (queue item 43).

    python -m tests.test_model_floors
    python -m tests.test_model_floors --mutate   # 2 mutations, exact sets

The core review (§0z192, `diagnostics/diag_core_review.py anatomy`) checked
two facts about the model that nothing else checks, and that would be loud if
a pod change broke them. This makes them permanent, at a few hundred seeds a
deck instead of 1,500, on every ACTIVE deck's staged list (`build_pending`),
T20, `DEFAULT_CFG`, seeds 5000.. (the tables' block).

"nothing" is the list with every NONLAND card replaced by a do-nothing
sorcery of its cost -- the deck that does not play. It still casts its
commander and plays its lands (every engine casts the commander by its own
rule), which is where its few wins come from.

"share@kill" is `opponents.your_share` at the moment an opponent's attack
or finisher for the kill picks whom to take first, with three opponents alive
(two rivals), read by wrapping `pod_kills.order_of` without changing it. 1/3
is the share of a board no scarier than the rivals'. It is read in the same
games as the win rates, some thousands of reads a leg.

CASES (every active deck in each; a case fails if any deck is outside)
  A  FLOOR: "nothing" wins under 0.08 and loses over 0.88 at T20.
     §0z192 at N=1,500: wins 0.000-0.047, losses 0.917-0.964.
  B  SCALE: a real list's mean share@kill is in [0.22, 0.55]. At this
     writing 0.30-0.42.
  C  SEPARATION: "nothing"'s mean share@kill is under 0.20 -- the threat
     scale tells a board from no board. At this writing 0.03-0.17.
  D  A REAL LIST PLAYS: it wins at least 0.20 at T20 and at least 0.15 more
     than "nothing". §0z192: 0.31-0.62.

THE BANDS ARE WIDER THAN THE MEASURED RANGES ON PURPOSE. The seeds are
fixed, so a run is deterministic; what the margin absorbs is an engine change
that moves a few of 300 games. At N=300 a win rate of 0.5 has a standard
error of ~0.03. The values each run measures are printed beside the bands.

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  `threat_of` returns 0 (the table sees creature power only)  -> B
    (A is not asked there since §0z357: a table that fears nothing of yours
    aims elsewhere, so "nothing" wins more, at the edge of A's band; either
    result would be a coin flip, and the band is not widened for it.)
  the whole pod aims at you (`your_share` and `chip_share` 1) -> D
    (the share is still read with the real `your_share`)

UNMUTATED (§0z15): A and C. A floor that only falls when the deck plays is
what A is; this file does not know a mutation that lifts a do-nothing deck's
win rate without breaking D first, and says so rather than inventing one.
"""
import sys

import edhmc.opponents as OPP
import edhmc.pod_kills as KL
from edhmc.engine import Card
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import ACTIVE, DECKS

MUTATE = "--mutate" in sys.argv
N = 300
SEED0 = 5000
PASS, FAIL = [], []

FLOOR_WIN, FLOOR_LOSS = 0.08, 0.88
SHARE_BAND = (0.22, 0.55)
NOTHING_SHARE = 0.20
REAL_WIN, REAL_MARGIN = 0.20, 0.15

_READS = []
_REAL_ORDER = KL.order_of
_REAL_SHARE = OPP.your_share


def counting_order(g, o):
    """`order_of`, unchanged, recording your share when the pod aims a kill
    with three opponents alive."""
    others = [x for x in g.opponents if x is not o and x.alive]
    if len(others) == 2:
        _READS.append(_REAL_SHARE(g, o, others))
    return _REAL_ORDER(g, o)


def do_nothing(deck):
    return [c if c.is_land else
            Card(name="(blank)", types=frozenset({"Sorcery"}),
                 cost=dict(c.cost), priority=1.0) for c in deck]


def play(deck_name, nothing):
    lst, cmd = build_pending(deck_name)
    if nothing:
        lst = do_nothing(lst)
    cfg = dict(DEFAULT_CFG, turns=20, watch=frozenset())
    sim = DECKS[deck_name].sim
    del _READS[:]
    won = lost = 0
    for s in range(N):
        r = sim(lst, cmd, dict(cfg), SEED0 + s)
        won += r["result"] == "win"
        lost += r["result"] == "loss"
    share = sum(_READS) / len(_READS) if _READS else float("nan")
    return won / N, lost / N, share, len(_READS)


def check(label, ok, detail):
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}\n        {detail}")


def run_cases():
    del PASS[:], FAIL[:]
    KL.order_of = counting_order
    try:
        got = {d: (play(d, False), play(d, True)) for d in ACTIVE}
    finally:
        KL.order_of = _REAL_ORDER

    def row(fn):
        return "  ".join(f"{d} {fn(*got[d])}" for d in ACTIVE)

    check(f"A floor: nothing wins < {FLOOR_WIN}, loses > {FLOOR_LOSS}",
          all(n[0] < FLOOR_WIN and n[1] > FLOOR_LOSS
              for _r, n in got.values()),
          row(lambda r, n: f"{n[0]:.3f}/{n[1]:.3f}"))
    check(f"B scale: real share@kill in {list(SHARE_BAND)}",
          all(SHARE_BAND[0] <= r[2] <= SHARE_BAND[1]
              for r, _n in got.values()),
          row(lambda r, n: f"{r[2]:.3f}({r[3]})"))
    check(f"C separation: nothing share@kill < {NOTHING_SHARE}",
          all(n[2] < NOTHING_SHARE or n[3] == 0 for _r, n in got.values()),
          row(lambda r, n: f"{n[2]:.3f}({n[3]})"))
    check(f"D a real list plays: wins >= {REAL_WIN} and >= nothing + "
          f"{REAL_MARGIN}",
          all(r[0] >= REAL_WIN and r[0] - n[0] >= REAL_MARGIN
              for r, n in got.values()),
          row(lambda r, n: f"{r[0]:.3f}"))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print(f"The model's floors (§0z192), N={N} a leg, T20\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")

    real_threat, real_chip = OPP.threat_of, OPP.chip_share
    muts = {
        "threat_of returns 0": ({"B"}, "threat"),
        "the whole pod aims at you": ({"D"}, "aim"),
    }
    bad = 0
    for label, (want, what) in muts.items():
        print(f"-- {label}")
        if what == "threat":
            OPP.threat_of = lambda g, perm: 0.0
        else:
            OPP.your_share = lambda g, opp, others: 1.0
            OPP.chip_share = lambda g, opp, others: 1.0
        try:
            broke = run_cases()
        finally:
            OPP.threat_of, OPP.chip_share = real_threat, real_chip
            OPP.your_share = _REAL_SHARE
        if what == "threat":
            broke = broke - {"A"}                # not asked (docstring)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
