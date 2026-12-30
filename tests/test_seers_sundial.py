#!/usr/bin/env python3
"""Seer's Sundial is paid from spare mana (§0z375, azusa).

    python -m tests.test_seers_sundial
    python -m tests.test_seers_sundial --mutate   # 3 mutations, exact sets

"Landfall -- Whenever a land you control enters, you may pay {2}. If you do,
draw a card." The lands come before the spells, so paying each time spent the
turn's mana before anything was cast.

CASES (Azusa on the battlefield; the hand's spells cost what is written)
  A  no spell in hand: four lands pay for two draws, and a third trigger none
  B  a 4-drop with 4 lands up: nothing is paid; with 6 lands, one draw
  C  a spell it cannot cast anyway does not hold the mana back
  D  Azusa in the command zone counts as a spell
  E  "always" pays over the 4-drop; "first" keeps mana for the first spell
     only; "never" does not pay

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the rule is "always"            -> B, D, E
  the rule is "never"             -> A, B, C, E
  no mana is ever short           -> B, D, E
"""
import sys

import edhmc.azusa as AZ
import edhmc.engine as EN
from edhmc.decks import azusa_v1 as AM
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
FORCE = {}
DECK, CMD = AM.build()
BY = {c.name: c for c in (*DECK, AM.SEERS_SUNDIAL)}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def forest():
    return EN.Card(name="Forest", types=frozenset({"Land"}), is_land=True,
                   produces=frozenset({"G"}))


def spell(mv):
    return EN.Card(name=f"Spell {mv}", types=frozenset({"Sorcery"}),
                   cost={"gen": mv}, priority=mv)


def draws(lands, *hand, triggers=3, azusa=True, **cfg):
    g = AZ.AzusaGame(list(DECK), CMD, dict(
        DEFAULT_CFG, turns=20, watch=frozenset(), **{**cfg, **FORCE}), 99)
    g.board, g.graveyard, g.bonus_mana = EN.Board(), [], []
    g.library = [spell(99) for _ in range(30)]
    g.hand = [spell(mv) for mv in hand]
    g.commander_cast = azusa
    g.board.append(EN.Permanent(card=BY["Seer's Sundial"], sick=False))
    for _ in range(lands):
        g.board.append(EN.Permanent(card=forest(), sick=False))
    for _ in range(triggers):
        g._landfall_payoffs(forest())
    return g.m["sundial_draws"], g.m["cards_drawn"]


def run_cases():
    PASS.clear()
    FAIL.clear()
    check("A nothing else to cast", draws(4), (2, 2))
    check("B the spell comes first", (draws(4, 4), draws(6, 4)),
          ((0, 0), (1, 1)))
    check("C it cannot cast it anyway", draws(4, 7), (2, 2))
    check("D the commander is a spell", draws(3, azusa=False), (0, 0))
    check("E the other rules", [draws(6, 6, 2, sundial_pay=r)[0]
                                for r in ("always", "first", "never")],
          [3, 0, 0])
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return sorted(set(FAIL))


def mutate():
    real = AZ.can_pay
    muts = {
        'the rule is "always"': ("BDE", {"sundial_pay": "always"}, None),
        'the rule is "never"': ("ABCE", {"sundial_pay": "never"}, None),
        "no mana is ever short": ("BDE", {}, lambda cost, units: (
            real(cost, units) if cost == {"gen": 2} else [])),
    }
    good = 0
    for name, (want, force, pay) in muts.items():
        print(f"\n-- {name}")
        FORCE.update(force)
        AZ.can_pay = pay or real
        try:
            got = run_cases()
        finally:
            FORCE.clear()
            AZ.can_pay = real
        exact = got == sorted(want)
        good += exact
        print(f"   broke {got}  expected {sorted(want)}  "
              f"{'OK' if exact else 'WRONG'}")
    print(f"\n{good} passed, {len(muts) - good} failed "
          f"({len(muts)} mutations, exact sets)")
    return good == len(muts)


if __name__ == "__main__":
    print("Seer's Sundial is paid from spare mana\n")
    sys.exit(not mutate() if MUTATE else bool(run_cases()))
