#!/usr/bin/env python3
"""Dryad of the Ilysian Grove's "every basic land type", one shared rule
(§0z321): "Lands you control are every basic land type in addition to their
other types." 305.7: a land that gains types in addition to its own keeps its
rules text and gains each new type's mana ability (305.6).

    python -m tests.test_dryad_types
    python -m tests.test_dryad_types --mutate   # 2 mutations, exact sets

CASES, on rendmaw's engine (the one list that runs Dryad; the Saga engine's
reading is DY2/DY3 in `tests/test_dathon_edhrec.py`):
  DT1 under Dryad a Swamp taps for {B} and every colour, a colourless land
      for {C} and every colour; without it, each its own
  DT2 under Dryad you control an Island on a board of Forests; without it,
      not (`controls_type`, Tainted Field's "if you control a Swamp")
  DT3 a check land ("unless you control a Plains or a Swamp") enters
      untapped beside a Forest under Dryad, tapped without it
  (DT4, `dryad_basic_types` False as a neighbour, went with the switch in
      Stage 3.4, §0z335)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the old reading (no basic types; B/G/C units)  -> DT1, DT2, DT3
  land_types_now returns the land's own types    -> DT2, DT3
"""
import random
import sys

import edhmc.engine as EN
import edhmc.rendmaw as RM
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, CMD = build_pending("rendmaw")
DRYAD = P.known("rendmaw")[EN.DRYAD]
ANY = EN.BASIC_COLOURS


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def land(name, produces):
    return EN.Card(name=name, types=frozenset({"Land"}), is_land=True,
                   produces=frozenset(produces))


def game(board, dryad, **kw):
    g = RM.Game(list(DECK), CMD, dict(DEFAULT_CFG, turns=20,
                                      **{**kw, **CFG}),
                random.Random(1), seed_for_pod=1)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    for c in list(board) + ([DRYAD] if dryad else []):
        g.board.append(EN.Permanent(card=c, sick=False))
    return g


def land_units(g):
    units = EN.available_mana(g)
    return {o.card.name: frozenset(u) for u, o in zip(units, units.owners)
            if o is not None and o.card.is_land}


def run_cases():
    PASS.clear()
    FAIL.clear()
    swamp, tower = land("Swamp", "B"), land("Reliquary Tower", "C")
    on, off = (land_units(game([swamp, tower], d)) for d in (True, False))
    check("DT1 under Dryad a Swamp taps for {B} and every colour, a "
          "colourless land {C} and every colour; without it, its own",
          (on, off),
          ({"Swamp": ANY, "Reliquary Tower": ANY | {"C"}},
           {"Swamp": frozenset("B"), "Reliquary Tower": frozenset("C")}))

    forests = [land("Forest", "G"), land("Forest", "G")]
    check("DT2 under Dryad you control an Island on a board of Forests",
          (EN.controls_type(game(forests, True), "Island"),
           EN.controls_type(game(forests, False), "Island")), (True, False))

    chapel = land("Isolated Chapel", "WB")
    check("DT3 a check land enters untapped beside a Forest under Dryad, "
          "tapped without it",
          (EN.land_enters_tapped(game(forests[:1], True), chapel, True),
           EN.land_enters_tapped(game(forests[:1], False), chapel, True)),
          (False, True))
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return set(FAIL)


def _old_dryad():
    """The old Dryad reading, written out (its switch `dryad_basic_types`
    removed in Stage 3.4, §0z335): no basic land types, and under Dryad
    every land's unit rendmaw's hard-coded B/G/C. Returns its undo."""
    real_on, real_colours = EN.dryad_on, EN.land_colours
    EN.dryad_on = lambda g: False
    EN.land_colours = lambda g, card: (frozenset("BGC") if g.has(EN.DRYAD)
                                       else real_colours(g, card))

    def undo():
        EN.dryad_on, EN.land_colours = real_on, real_colours
    return undo


def main():
    if not MUTATE:
        return 1 if run_cases() else 0
    real_types = EN.land_types_now
    muts = [
        ("the old reading", {"DT1", "DT2", "DT3"}, None, _old_dryad),
        ("land_types_now returns the land's own types", {"DT2", "DT3"}, None,
         lambda: setattr(EN, "land_types_now",
                         lambda g, card: EN.land_types(card))),
    ]
    bad = 0
    for label, want, cfg, patch in muts:
        CFG.clear()
        if cfg:
            CFG.update(cfg)
        undo = patch() if patch else None
        try:
            got = run_cases()
        finally:
            if undo:
                undo()
            EN.land_types_now = real_types
            CFG.clear()
        ok = got == want
        bad += not ok
        print(f"\n{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    print(f"{len(muts) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
