#!/usr/bin/env python3
"""Pin what "any colour" means in `engine.available_mana`.

    python -m tests.test_dryad_mana
    python -m tests.test_dryad_mana --mutate   # 2 mutations, exact sets

Dryad of the Ilysian Grove: "Lands you control are every basic land type in
addition to their other types." CR 305.6 gives each basic land type its
intrinsic mana ability, so every land makes W, U, B, R and G; CR 305.7's last
sentence keeps the land's own rules text, so a land that made {C} still does.
`available_mana` used to give every land {B, G, C} -- Rendmaw's identity,
hard-coded -- so another engine reading Dryad through it read a different
card (§0u). The same constant serves Enduring Vitality ("one mana of any
color") and Overlord of the Hauntwoods' Everywhere token ("every basic land
type"), whose units are pinned here too.

CASES
  A Dryad out: a Forest's unit is the five colours
  B Dryad out: Llanowar Wastes keeps its own {C} as well as the five
  C Dryad out: a Forest cannot pay a {C} pip (colourless is not a colour)
  D no Dryad: a Forest makes {G} only
  E Enduring Vitality: a creature token's unit is the five colours
  F the Everywhere token's unit is the five colours

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  ANY_COLOUR = {B, G, C}  (the old constant)  -> A B C E F
  land_colours -> empty   (the land's own text dropped) -> B D

UNMUTATED (§0z15): D is the no-Dryad control. Blind to the engines with
their own `available_mana` (azusa, saga, trostani): they do not call this one.
"""
import random
import sys

import edhmc.engine as EN
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECK, CMD = build_pending("rendmaw")
CARD = {c.name: c for c in DECK}
FIVE = frozenset("WUBRG")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(board=()):
    g = EN.Game(list(DECK), CMD, dict(DEFAULT_CFG), random.Random(1),
                seed_for_pod=1)
    g.board, g.hand, g.graveyard = EN.Board(), [], []
    for c in board:
        g.board.append(EN.Permanent(card=c, sick=False))
    g.turn = 3
    return g


def unit_of(g, name):
    """The colour set of the (single) unit `name` contributes."""
    units = EN.available_mana(g)
    got = {units[i] for i, o in enumerate(units.owners)
           if o is not None and o.card.name == name}
    assert len(got) == 1, (name, got)
    return got.pop()


def run_cases():
    PASS.clear()
    FAIL.clear()
    dryad, forest = CARD["Dryad of the Ilysian Grove"], CARD["Forest"]
    wastes = CARD["Llanowar Wastes"]
    g = game([dryad, forest])
    check("A Dryad: a Forest makes the five colours",
          unit_of(g, "Forest"), FIVE)
    g = game([dryad, wastes])
    check("B Dryad: Llanowar Wastes keeps its {C}",
          unit_of(g, "Llanowar Wastes"), FIVE | {"C"})
    g = game([dryad, forest])
    check("C Dryad: a Forest cannot pay {C}",
          EN.can_afford({"C": 1}, EN.available_mana(g)), False)
    g = game([forest])
    check("D no Dryad: a Forest makes {G}", unit_of(g, "Forest"),
          frozenset({"G"}))
    g = game([CARD["Enduring Vitality"]])
    g.make_tokens(1, 1, 1, "Saproling")
    for p in g.board:
        p.sick = False
    toks = [p for p in g.board if p.is_token]
    check("E Enduring Vitality: a token taps for the five colours",
          unit_of(g, toks[0].card.name), FIVE)
    g = game()
    EN.make_everywhere(g)
    for p in g.board:
        p.tapped = False
    check("F the Everywhere token makes the five colours",
          unit_of(g, "Everywhere token"), FIVE)
    return set(FAIL)


def main():
    if not MUTATE:
        print('"any colour" in available_mana: Dryad, Vitality, Everywhere\n')
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    muts = [("ANY_COLOUR = {B, G, C}", set("ABCEF"),
             "ANY_COLOUR", frozenset("BGC")),
            ("land_colours -> empty", set("BD"),
             "land_colours", lambda g, c: frozenset())]
    bad = 0
    for label, want, attr, stub in muts:
        print(f"-- {label}")
        orig = getattr(EN, attr)
        setattr(EN, attr, stub)
        try:
            broke = run_cases()
        finally:
            setattr(EN, attr, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
