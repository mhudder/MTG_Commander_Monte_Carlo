#!/usr/bin/env python3
"""Eliminated opponents take no turns (§0z133).

    python -m tests.test_dead_opponents
    python -m tests.test_dead_opponents --mutate   # 3 mutations, exact sets

An eliminated player is out of the game (800.4a): it takes no turn, its
threat is not counted when a living opponent picks a target, it casts no
counterspell, its board blocks nothing, and your effects do not reach it.

CASES
  A  a dead opponent whose removal roll fires (its wrath held back, which
     would also clear the board it regrows): its board stays empty and your
     creature survives the pod's round
  B  a living opponent's spot removal, its share roll set between the share
     with the dead counted and without: it is aimed at you
  C  a dead blue opponent with a counterspell left does not counter
  D  `damage_through` with no defender named: the weakest LIVING board
     blocks your attacker
  E  `acting` -- the pod's turns, lorehold's windows: two with one player
     out
  F  Ezuri's Predation with seat 0 dead: the Horrors are sized off and
     fight the living

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  `living` counts every seat                        -> D, E, F
  a player at 0 life keeps its seat (`alive` set)   -> A, B, C
  `acting` counts every seat                        -> E, F
    (written as E alone and corrected after the run (§0z14): Ezuri's
    Predation reads `acting` too)

UNMUTATED (§0z15): nothing; every case fails under one of the three.
"""
import random
import sys

import edhmc.engine as EN
import edhmc.rendmaw as RM_
import edhmc.opponents as OPP
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG, POD_PRE_V4

# Written on the pod before §0z140 and pinning that pod's mechanism: the
# old pod named, so POD_V4 becoming the default does not move it.
# And item 45 off (§0z222): the old pod held no answers, which these cases
# read.
DEFAULT_CFG = dict(DEFAULT_CFG, **POD_PRE_V4, pod_attacks_walkers=False,
                   held_answers=False)

# §0z243: THE POD BEFORE ITEM 50'S FLIP, NAMED. This file pins a mechanism
# that is not the pod's mana, on opponents set up by hand with none; under
# the flipped pod its event would be gated by that mana instead. Set after
# the flip, no expectation changed; the mana model's own tests are
# tests/test_pod_*.py.
from edhmc.experiment import POD_PRE_ITEM50 as _PRE_ITEM50  # noqa: E402
DEFAULT_CFG = dict(DEFAULT_CFG, **_PRE_ITEM50)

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
    for o in g.opponents:
        o.life, o.creatures, o.alive, o.counters_left = 40.0, 3.0, True, 0
    dead = g.opponents[0]
    dead.alive, dead.life, dead.creatures = KEEP_SEAT, 0.0, 0.0
    # every roll a miss, except where a case sets one
    g.opp_rolls = [[[0.99] * OPP.N_SLOTS for _ in g.opponents]
                   for _ in range(30)]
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
    g.opp_rolls[6][0] = [0.0] * OPP.N_SLOTS            # the dead seat fires:
    g.opp_rolls[6][0][2] = 0.99                        # removal, not a wrath
    OPP.pod_phase(g)
    check("A the dead do not act: no board regrown, nothing removed",
          (len(g.board), g.opponents[0].creatures > 0), (1, False))

    g = game()
    g.board.append(body())
    live, other = g.opponents[1], g.opponents[2]
    with_dead = OPP.your_share(g, live, [g.opponents[0], other])
    without = OPP.your_share(g, live, [other])
    g.opp_rolls[6][1][0] = 0.0                         # its spot removal fires
    g.opp_rolls[6][1][3] = (with_dead + without) / 2
    OPP.pod_phase(g)
    check("B a living opponent's share does not count the dead",
          (without > with_dead, len(g.board)), (True, 0))

    g = game()
    g.opponents[0].counters_left = 1
    g.counter_rolls = [[[0.0] * 3 for _ in range(OPP.N_COUNTER_SLOTS)]
                       for _ in range(30)]
    spell = EN.Card(name="Big Spell", types=frozenset({"Sorcery"}),
                    threat=9.0)
    check("C a dead player casts no counterspell",
          OPP.countered(g, spell, 0), False)

    g = game()
    g.opponents[1].creatures, g.opponents[2].creatures = 5.0, 6.0
    check("D the weakest LIVING board blocks",
          OPP.damage_through(g, [body(5)]), 0.0)

    check("E acting: two seats with one out", len(OPP.acting(game())), 2)

    g = game()
    g.opponents[1].creatures, g.opponents[2].creatures = 2.0, 5.0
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
        "acting counts every seat":
            ({"E", "F"}, OPP, "acting", lambda g: list(g.opponents)),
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
