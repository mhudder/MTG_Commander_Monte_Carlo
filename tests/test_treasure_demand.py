#!/usr/bin/env python3
"""A Treasure's unit carries the hand's demand for its colours (item 60,
§0z334, after §0z331).

    python -m tests.test_treasure_demand
    python -m tests.test_treasure_demand --mutate   # 3 mutations, exact sets

`can_pay` pays generic from the biggest SURPLUS first: a colour's supply
minus the hand's demand for it, read off each unit's weight. A Treasure
appended as `ManaUnits.FOREIGN` carries demand 0, so with a {W}{W} card in
hand a Plains (surplus 2 - 2 = 0) was kept and the Treasure (rarest colour
1 - 0 = 1) spent on a {1} -- the one-shot source gone, the land that comes
back next turn kept. `engine.treasure_weight` gives the Treasure the demand
an any-colour land gets; tivit's pool does so always, and the other four
engines that append Treasures do it under `treasure_demand` (ON since the
owner flipped it, 2026-12-18; every case below sets it explicitly).

THE BOARD, in every case: one untapped Plains and one Treasure, a {W}{W}
sorcery in hand, and the question "which unit pays {1}?".

CASES
  S0 R0 L0 A0  shilgengar, rendmaw, lorehold, azusa, `treasure_demand`
               OFF: the Treasure pays (the old engine, unchanged)
  S1 R1 L1 A1  the same, ON: the Plains pays and the Treasure is kept
  T            tivit (always weighted, §0z331): the Plains pays
  C            ON with the white card: `treasure_demand_weighted` is
               written (rendmaw), the reach `run_knob_ab` reads
  N            ON with a hand that wants no colour: the Treasure's weight
               is FOREIGN and `treasure_demand_weighted` is NOT in the
               metrics (a key the OFF game never writes, §0z333)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  `treasure_unit_weight` ignores the switch (always FOREIGN)
                                              -> S1, R1, L1, A1, C
  `treasure_weight` reads no demand (want 0)  -> S1, R1, L1, A1, T, C
  the counter counts every unit, demand or not -> N

UNMUTATED (§0z15): S0, R0, L0 and A0 are the switch-OFF engine, which no
mutation of the ON rule can reach -- they are what says OFF is the old
weight. What this cannot see: a pool where the Treasure ties a land on
surplus and the solver's later keys decide; the measurement is §0z334's.
"""
import random
import sys

import edhmc.engine as EN
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []

PLAINS = EN.Card(name="Plains", types=frozenset({"Land"}), is_land=True,
                 produces=frozenset({"W"}))
WHITE = EN.Card(name="Test Wrath", types=frozenset({"Sorcery"}),
                cost={"W": 2})
GREY = EN.Card(name="Test Relic", types=frozenset({"Artifact"}),
               cost={"gen": 4})


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def _base(g, hand):
    g.board = EN.Board()
    g.hand = list(hand)
    g.commander_cast = True
    g.turn = 6
    plains = EN.Permanent(card=PLAINS, sick=False)
    g.board.append(plains)
    return plains


def game(engine, on, hand=(WHITE,)):
    """(game, the Plains) for `engine`, one Treasure, `treasure_demand=on`."""
    cfg = dict(DEFAULT_CFG, turns=20, watch=frozenset(), treasure_demand=on)
    if engine == "rendmaw":
        import edhmc.rendmaw as M
        from edhmc.decks import rendmaw_v12 as D
        deck, cmd = D.build()
        g = M.Game(list(deck), cmd, cfg, random.Random(1), seed_for_pod=1)
        plains = _base(g, hand)
        g.treasures = 1
    elif engine == "shilgengar":
        import edhmc.shilgengar as M
        from edhmc.decks import shilgengar_v1 as D
        deck, cmd = D.build()
        g = M.ShilgengarGame(list(deck), cmd, cfg, 1)
        plains = _base(g, hand)
        g.treasures = 1
    elif engine == "lorehold":
        import edhmc.lorehold as M
        from edhmc.decks import lorehold_v17 as D
        deck, cmd = D.build()
        g = M.LoreholdGame(list(deck), cmd, cfg, 1)
        plains = _base(g, hand)
        g.treasures = 1
        g.apex_mana = 0
    elif engine == "azusa":
        import edhmc.azusa as M
        from edhmc.decks import azusa_v1 as D
        deck, cmd = D.build()
        g = M.AzusaGame(list(deck), cmd, cfg, 1)
        plains = _base(g, hand)
        g.bonus_mana = [M.TreasureMana(frozenset("WUBRGC"))]
    elif engine == "tivit":
        import edhmc.tivit as M
        from edhmc.decks import tivit_v1 as D
        deck, cmd = D.build()
        g = M.TivitGame(list(deck), cmd, cfg, 1)
        plains = _base(g, hand)
        g.tokens["Treasure"] = 1
        g.treasures_tapped = 0
    return g, plains


def payer(engine, on, hand=(WHITE,)):
    """Which unit `can_pay` takes for {1}: "Plains" or "Treasure"."""
    g, plains = game(engine, on, hand)
    units = g.available_mana()
    idx = EN.can_pay({"gen": 1}, units)
    assert idx is not None and len(units) == 2, (engine, list(units))
    return "Plains" if units.owners[idx[0]] is plains else "Treasure"


def run_cases():
    global PASS, FAIL
    PASS, FAIL = [], []
    for tag, eng in (("S", "shilgengar"), ("R", "rendmaw"),
                     ("L", "lorehold"), ("A", "azusa")):
        check(f"{tag}0 {eng}, OFF: the Treasure pays {{1}} (the old weight)",
              payer(eng, False), "Treasure")
        check(f"{tag}1 {eng}, ON: the Plains pays {{1}}, the Treasure kept",
              payer(eng, True), "Plains")
    check("T tivit (always weighted): the Plains pays {1}",
          payer("tivit", False), "Plains")

    g, _ = game("rendmaw", True)
    g.available_mana()
    check("C ON, a {W}{W} card in hand: treasure_demand_weighted written",
          g.m["treasure_demand_weighted"] > 0, True)

    g, _ = game("rendmaw", True, hand=(GREY,))
    units = g.available_mana()
    check("N ON, a hand that wants no colour: FOREIGN, and no counter key",
          (units.weights[-1], "treasure_demand_weighted" in g.m),
          (EN.ManaUnits.FOREIGN, False))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("A Treasure's unit carries the hand's demand (item 60)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_unit, real_weight = EN.treasure_unit_weight, EN.treasure_weight

    def always_foreign(g, src, demand=None):
        return EN.ManaUnits.FOREIGN

    def no_demand(g, src, demand=None):
        return (EN.ManaUnits.FOREIGN[0], 0, 0)

    def counts_all(g, src, demand=None):
        if not g.cfg.get("treasure_demand", True):
            return EN.ManaUnits.FOREIGN
        g.m["treasure_demand_weighted"] += 1
        return real_weight(g, src, demand)

    muts = {
        "treasure_unit_weight ignores the switch":
            ({"S1", "R1", "L1", "A1", "C"}, "treasure_unit_weight",
             always_foreign),
        "treasure_weight reads no demand":
            ({"S1", "R1", "L1", "A1", "T", "C"}, "treasure_weight", no_demand),
        "the counter counts every unit":
            ({"N"}, "treasure_unit_weight", counts_all),
    }
    bad = 0
    for label, (want, name, fn) in muts.items():
        print(f"-- {label}")
        setattr(EN, name, fn)
        try:
            broke = run_cases()
        finally:
            EN.treasure_unit_weight = real_unit
            EN.treasure_weight = real_weight
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
