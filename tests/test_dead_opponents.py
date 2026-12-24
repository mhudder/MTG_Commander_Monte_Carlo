#!/usr/bin/env python3
"""Eliminated opponents take no turns (§0z133).

    python -m tests.test_dead_opponents
    python -m tests.test_dead_opponents --mutate   # 2 mutations, exact sets

An eliminated player is out of the game (800.4a): it takes no turn, its
threat is not counted when a living opponent picks a target, it casts no
counterspell, its board blocks nothing, and your effects do not reach it.

CASES (opponents set up by hand, `tests._pod`)
  A  a dead opponent holding a removal spell, a creature card and the mana:
     nothing enters for it and your creature survives the pod's round
  B  a living opponent's spot removal, its share roll set between the share
     with the dead counted and without: it is aimed at you
  C  a dead opponent holding a counterspell does not counter
  D  `damage_through` with no defender named: the weakest LIVING board
     blocks your attacker
  E  `living` -- the pod's turns, lorehold's windows: two with one player
     out
  F  Ezuri's Predation with seat 0 dead: the Horrors are sized off and
     fight the living

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  `living` counts every seat                        -> D, E, F
  a player at 0 life keeps its seat (`alive` set)   -> A, B, C

UNMUTATED (§0z15): nothing; every case fails under one of the two.
"""
import random
import sys

import edhmc.engine as EN
import edhmc.rendmaw as RM_
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
# The mutation that leaves an eliminated player its seat: `alive` never cleared.
KEEP_SEAT = False
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game():
    deck, cmd = RM.build()
    g = RM_.Game(list(deck), cmd, dict(DEFAULT_CFG),
                random.Random(1), seed_for_pod=1)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.library = [EN.Card(name=f"L{i}", types=frozenset({"Creature"}))
                 for i in range(30)]
    g.turn = 6
    P.quiet(g)
    for o in g.opponents:
        o.life = 40.0
    dead = g.opponents[0]
    dead.alive, dead.life = KEEP_SEAT, 0.0
    return g


def body(power=4, name="Bear"):
    c = EN.Card(name=name, types=frozenset({"Creature"}), power=power,
                toughness=power, threat=5.0)
    return EN.Permanent(card=c, sick=False, base_p=power, base_t=power)


def run_cases():
    global PASS, FAIL
    PASS, FAIL = [], []

    g = game()
    g.board.append(body())
    dead = P.holds(g.opponents[0], "Vindicate", "Goblin Wardriver", lands=5)
    OPP.pod_phase(g)
    check("A the dead do not act: nothing enters, nothing removed",
          (len(g.board), dead.creatures), (1, 0.0))

    g = game()
    g.board.append(body())
    live, other = g.opponents[1], g.opponents[2]
    P.holds(live, "Vindicate", lands=3)
    P.field(other, P.body(5))
    P.field(g.opponents[0], P.body(20))       # a board that would be counted
    with_dead = OPP.your_share(g, live, [g.opponents[0], other])
    without = OPP.your_share(g, live, [other])
    real_rolls = PD.rolls
    PD.rolls = lambda g, i: (0.0, 0.0, 0.0, (with_dead + without) / 2,
                             0.0, 0.0, 0.0, 0.0)
    try:
        OPP.pod_phase(g)
    finally:
        PD.rolls = real_rolls
    check("B a living opponent's share does not count the dead",
          (without > with_dead, g.m["removal_eaten"]), (True, 1))

    g = game()
    P.holds(g.opponents[0], "Counterspell", lands=2)
    g.counter_rolls = [[[0.0] * 3 for _ in range(OPP.N_COUNTER_SLOTS)]
                       for _ in range(30)]
    spell = EN.Card(name="Big Spell", types=frozenset({"Sorcery"}),
                    threat=9.0)
    check("C a dead player casts no counterspell",
          OPP.countered(g, spell, 0), False)

    g = game()
    P.field(g.opponents[1], P.body(6))          # the fewest creatures
    P.field(g.opponents[2], P.body(6), P.body(6))
    check("D the weakest LIVING board blocks",
          OPP.damage_through(g, [body(5)]), 0.0)

    check("E living: two seats with one out", len(OPP.living(game())), 2)

    g = game()
    P.field(g.opponents[1], P.body(2), P.body(2))
    P.field(g.opponents[2], *[P.body(2) for _ in range(5)])
    EN.run_etb(g, EN.Permanent(card=RM.EZURIS_PREDATION, sick=False))
    horrors = sum(1 for p in g.board if p.card.name.startswith("Horror")
                  or "Horror" in p.card.name)
    check("F Predation: sized off the living, fights a living player",
          (horrors, g.opponents[0].creatures, g.opponents[1].creatures),
          (2, 0.0, 0.0))

    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Eliminated opponents take no turns (§0z133)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    muts = {
        "living counts every seat":
            ({"D", "E", "F"}, OPP, "living", lambda g: list(g.opponents)),
        "a player at 0 life keeps its seat":
            ({"A", "B", "C"}, sys.modules[__name__], "KEEP_SEAT", True),
    }
    bad = 0
    for label, (want, mod, name, stand_in) in muts.items():
        print(f"-- {label}")
        orig = getattr(mod, name)
        setattr(mod, name, stand_in)
        try:
            broke = run_cases()
        finally:
            setattr(mod, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
