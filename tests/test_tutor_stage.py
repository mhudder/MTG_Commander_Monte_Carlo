#!/usr/bin/env python3
"""Lorehold's Enlightened Tutor: what the pilot looks for, by turn (§0z371).

    python -m tests.test_tutor_stage
    python -m tests.test_tutor_stage --mutate   # 3 mutations, exact sets

CASES
  A  on turns 1 and 4 it is Land Tax, though six-drops are in the library
  B  on turn 5 it is Arcane Bombardment, also over Sunbird's Invocation at the
     same mana value and in front of it in the library
  C  early, with Land Tax gone, Sol Ring; with none of the named cards left,
     the highest mana value
  D  the card is put ON TOP, one copy, and the library keeps its size
  E  NEIGHBOURS: `tutor_order` still overrides the turn, and `tutor_policy`
     "mv" is the rule before (the first of the highest mana value)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the turn is not read, always late   -> A, C, D
  always early                        -> B
  no stage at all (the rule before)   -> A, B, C, D
"""
import sys

import edhmc.lorehold as LH
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending

MUTATE = "--mutate" in sys.argv
FAIL = []
DECK, CMD = build_pending("lorehold")
CARD = {c.name: c for c in DECK}
B, SUN, TAX, RING, VISION = ("Arcane Bombardment", "Sunbird's Invocation",
                             "Land Tax", "Sol Ring", "Double Vision")


def check(label, got, want):
    ok = got == want
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))
    if not ok:
        FAIL.append(label[0])


def fetch(turn, names, **cfg):
    """The library after the tutor resolves on `turn`, top card first."""
    g = LH.LoreholdGame(list(DECK), CMD, dict(DEFAULT_CFG, **cfg), 1)
    g.turn = turn
    g.library = [CARD[n] for n in names]
    LH.resolve_spell(g, CARD["Enlightened Tutor"], 1, from_hand=False)
    return [c.name for c in reversed(g.library)]


def run_cases() -> set:
    FAIL.clear()
    full = [SUN, B, VISION, RING, TAX, "Smothering Tithe", "Arcane Signet"]
    check("A early it is Land Tax",
          [fetch(t, full)[0] for t in (1, 4)], [TAX, TAX])
    check("B later it is Bombardment", fetch(5, full)[0], B)
    check("C the next one named, else the dearest",
          [fetch(2, [B, SUN, RING])[0],
           fetch(2, ["Arcane Signet", VISION])[0]], [RING, VISION])
    lib = fetch(1, [TAX, B, SUN])
    check("D on top, once", (lib[0], len(lib), lib.count(TAX)), (TAX, 3, 1))
    check("E the overrides",
          [fetch(1, full, tutor_order=(VISION,))[0],
           fetch(1, full, tutor_policy="mv")[0]], [VISION, SUN])
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Enlightened Tutor by turn (§0z371)\n")
        bad = run_cases()
        print(f"\n{5 - len(bad)} passed, {len(bad)} failed")
        return 1 if bad else 0
    staged = LH.tutor_stage

    def fixed(order):
        return lambda g: order if staged(g) else ()

    muts = {
        "the turn is not read, always late":
            ({"A", "C", "D"}, fixed(LH.TUTOR_LATE)),
        "always early": ({"B"}, fixed(LH.TUTOR_EARLY)),
        "no stage at all": ({"A", "B", "C", "D"}, lambda g: ()),
    }
    wrong = 0
    for label, (want, fn) in muts.items():
        print(f"-- {label}")
        LH.tutor_stage = fn
        try:
            broke = run_cases()
        finally:
            LH.tutor_stage = staged
        ok = broke == want
        wrong += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - wrong} passed, {wrong} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
