#!/usr/bin/env python3
"""The census's reader of a creature (§0z342).

    python -m tests.test_real_bodies
    python -m tests.test_real_bodies --mutate    # 1 mutation, exact sets

What it reads of a card is what the pod's creature is
(`tools/pod_body_census.read`).

CASES
  I  a mana creature taps for mana and stays home; a 3/3 with a reminder-text
     {T} does neither; a defender stays home; a * is not read

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the reader does not strip reminder text       -> I
"""
import re
import sys

from tools import pod_body_census as CENSUS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def card(p, t, text, *kw):
    return CENSUS.read(dict(
        name="X", type_line="Creature", cmc=2.0, power=p, toughness=t,
        oracle_text=text, keywords=list(kw), colors=["G"]))


def run_cases():
    PASS.clear()
    FAIL.clear()
    check("I the reader: mana, reminder text, defender, a star",
          (card("1", "1", "{T}: Add {G}.")[7:],
           card("3", "3", "Flying (It has \"{T}: Add {G}.\")", "Flying")[7:],
           card("3", "3", "Defender", "Defender")[7:],
           card("*", "3", "")),
          ((True, True), (False, False), (False, True), None))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The census's reader of a creature (§0z342)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    orig = CENSUS.REMINDER
    CENSUS.REMINDER = re.compile(r"(?!x)x")
    try:
        broke = run_cases()
    finally:
        CENSUS.REMINDER = orig
    ok = broke == {"I"}
    print(f"\n   broke {sorted(broke) or 'nothing'}  expected ['I']  "
          f"{'OK' if ok else '!!! UNEXPECTED'}")
    print(f"{int(ok)} passed, {int(not ok)} failed (1 mutation, exact sets)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
