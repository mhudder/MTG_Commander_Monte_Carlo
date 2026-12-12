#!/usr/bin/env python3
"""§0z42's draw guard on the Saga commanders' optional abilities (§0z321):
Satsuki's tap, Sigurd's boast, Garnet's rewind each force chapter draws, and
each now asks `draws_ok`, as Dathon's sink and every optional activation in
the Saga engine already did (`commander_trigger_guard`).

    python -m tests.test_commander_guard
    python -m tests.test_commander_guard --mutate   # 1 mutation, exact set

The Sagas: History of Benalia draws nothing; Of Herbs and Stewed Rabbit's II
draws one; Summon: Bahamut's III draws two and it is the dearest. A 10-card
library is the Saga engine's reserve (`decking_reserve` 10, §0z303): one
more draw passes it. A 30-card library is safe.

CASES:
  CG1 Satsuki: with Herbs at lore 1 and 10 cards left, no tap; with 30, the
      tap, a counter on each Saga
  CG2 Sigurd's boast: with Bahamut at lore 2 and 10 cards left, the counter
      goes on Benalia; with 30, on Bahamut, the dearest
  CG3 Garnet's rewind: with 10 cards left, Benalia is rewound and Herbs
      (its chapter II would trigger again) is not; with 30, both

MUTATIONS, WRITTEN BEFORE THE RUN, exact set:
  commander_trigger_guard False (cfg)          -> CG1, CG2, CG3
"""
import sys

import edhmc.engine as EN
import edhmc.saga as SA
import edhmc.sagas as S
from edhmc.decks import saga_v1 as D
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, _ = D.build(D.NARCI)
CARD = {c.name: c for c in DECK}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(cmd, library, lands=0):
    g = SA.SagaGame(list(DECK), cmd, dict(DEFAULT_CFG, turns=20, **CFG), 1)
    g.board = EN.Board()
    g.hand, g.graveyard, g.lore = [], [], {}
    g.turn = 3
    g.library = g.library[:library]
    g.commander_cast = True
    perm = g.make_permanent(cmd, sick=False)
    for _ in range(lands):
        g.board.append(EN.Permanent(card=CARD["Forest"], sick=False))
    return g, perm


def saga(g, name, lore):
    """A Saga on the battlefield at `lore`, no chapter fired."""
    p = g.make_permanent(CARD[name], sick=False)
    g.lore[id(p)] = lore
    return p


def run_cases():
    PASS.clear()
    FAIL.clear()
    got = {}
    for lib in (10, 30):
        g, _ = game(D.NARCI, lib)
        sat = g.make_permanent(CARD["Satsuki, the Living Lore"], sick=False)
        a, b = saga(g, "History of Benalia", 1), saga(
            g, "Of Herbs and Stewed Rabbit", 1)
        g.satsuki_step()
        got[lib] = (sat.tapped, S.lore_of(g, a), S.lore_of(g, b))
    check("CG1 Satsuki: no tap with 10 cards left, the tap with 30",
          (got[10], got[30]), ((False, 1, 1), (True, 2, 2)))

    for lib in (10, 30):
        g, _ = game(D.SIGURD, lib, lands=1)
        g.attacked, g.boasted = True, False
        a, b = saga(g, "History of Benalia", 1), saga(g, "Summon: Bahamut", 2)
        g.sigurd_boast()
        got[lib] = (S.lore_of(g, a), S.lore_of(g, b))
    check("CG2 Sigurd's boast: on Benalia with 10 cards left, on Bahamut "
          "with 30", (got[10], got[30]), ((2, 2), (1, 3)))

    for lib in (10, 30):
        g, garnet = game(D.GARNET, lib)
        a, b = saga(g, "History of Benalia", 2), saga(
            g, "Of Herbs and Stewed Rabbit", 2)
        g.garnet_attacks(garnet)
        got[lib] = (S.lore_of(g, a), S.lore_of(g, b), garnet.counters)
    check("CG3 Garnet: Herbs not rewound with 10 cards left; both with 30",
          (got[10], got[30]), ((1, 2, 1), (1, 1, 2)))
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return set(FAIL)


def main():
    if not MUTATE:
        return 1 if run_cases() else 0
    muts = [("commander_trigger_guard False", {"CG1", "CG2", "CG3"},
             {"commander_trigger_guard": False})]
    bad = 0
    for label, want, cfg in muts:
        CFG.clear()
        CFG.update(cfg)
        try:
            got = run_cases()
        finally:
            CFG.clear()
        ok = got == want
        bad += not ok
        print(f"\n{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    print(f"{len(muts) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
