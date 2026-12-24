#!/usr/bin/env python3
"""The removal census reads card text, and indestructible survives only an
answer that destroys (§0z87).

    python -m tests.test_destroy_share
    python -m tests.test_destroy_share --mutate   # 3 mutations, exact sets

`tools.removal_census` classifies every targeted answer and wipe in your
lists from Scryfall text into `decks/_removal.py`. Every answer of the pod's
is a card with a fate, and `opponents.leaves_by` takes your permanent by it.

CASES
  F  an indestructible creature leaves to "dies" (a sacrifice, -X/-X)
  G  the same creature survives "destroy"
  H  the census classifies known text: Swords to Plowshares spot/other,
     Beast Within spot/destroy, Wrath of God wipe/destroy, Farewell
     wipe/other, Lightning Bolt ("any target") nothing
  I  the census does not count YOUR OWN "target creature you control":
     Ephemerate is not an answer

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  every fate destroys                          -> F
  indestructible is not read                   -> G
  the census counts "you control" targets      -> I

UNMUTATED (§0z15): H pins the classifier's rules against text, and each rule
is its own seam.
"""
import random
import re
import sys

import edhmc.engine as EN
import edhmc.rendmaw as RM_
import edhmc.opponents as OPP
import tools.removal_census as RC
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
RDECK, RCMD = RM.build()

TEXT = {   # oracle text, api.scryfall.com, 2026-09-30
    "Swords to Plowshares":
        "Exile target creature. Its controller gains life equal to its power.",
    "Beast Within":
        "Destroy target permanent. Its controller creates a 3/3 green Beast "
        "creature token.",
    "Wrath of God": "Destroy all creatures. They can't be regenerated.",
    "Farewell":
        "Choose one or more —\n• Exile all artifacts.\n• Exile all creatures."
        "\n• Exile all enchantments.\n• Exile all graveyards.",
    "Lightning Bolt": "Lightning Bolt deals 3 damage to any target.",
    "Ephemerate":
        "Exile target creature you control, then return it to the battlefield "
        "under its owner's control.\nRebound (If you cast this spell from "
        "your hand, exile it as it resolves. At the beginning of your next "
        "upkeep, you may cast this card from exile.)",
}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game():
    g = RM_.Game(list(RDECK), RCMD, dict(DEFAULT_CFG),
                 random.Random(1), seed_for_pod=1)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.turn = 6
    return P.quiet(g)


def hardy():
    c = EN.Card(name="Hardy", types=frozenset({"Creature"}), power=4,
                toughness=4, indestructible=True)
    return EN.Permanent(card=c, base_p=4, base_t=4, sick=False)


def run_cases():
    PASS.clear()
    FAIL.clear()
    for label, fate, want in (
            ("F a 'dies' answer takes an indestructible", "dies", False),
            ("G a 'destroy' answer does not", "destroy", True)):
        g = game()
        p = hardy()
        g.board.append(p)
        OPP.leaves_by(g, p, fate)
        check(label, p in g.board, want)

    got = {n: (RC.classify(TEXT[n]) or (None, None))[:2]
           for n in ("Swords to Plowshares", "Beast Within", "Wrath of God",
                     "Farewell", "Lightning Bolt")}
    check("H the census classifies known text", got, {
        "Swords to Plowshares": ("spot", "other"),
        "Beast Within": ("spot", "destroy"),
        "Wrath of God": ("wipe", "destroy"),
        "Farewell": ("wipe", "other"),
        "Lightning Bolt": (None, None)})
    check("I Ephemerate is not an answer", RC.classify(TEXT["Ephemerate"]),
          None)
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The removal census, and what indestructible survives\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_leaves = OPP.leaves_by
    muts = {
        "every fate destroys":
            ({"F"}, OPP, "leaves_by",
             lambda g, perm, fate: real_leaves(g, perm, "destroy")),
        "indestructible is not read":
            ({"G"}, OPP, "is_hardy", lambda g, perm: False),
        "the census counts \"you control\" targets":
            ({"I"}, RC, "MINE", re.compile(r"(?!)")),
    }
    bad = 0
    for label, (want, owner, name, fn) in muts.items():
        print(f"-- {label}")
        real = getattr(owner, name)
        setattr(owner, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(owner, name, real)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
