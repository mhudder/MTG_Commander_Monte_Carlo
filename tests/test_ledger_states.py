#!/usr/bin/env python3
"""The ledger's SIMULATED/STAGED split and the PREPARED flag (§0z79).

    python -m tests.test_ledger_states
    python -m tests.test_ledger_states --mutate   # 5 mutations, exact sets

docs/LEDGER_STATES.md designed both and the owner confirmed the split on
2026-09-22: a head-to-head against a named cut is EVIDENCE (SIMULATED), and
putting the swap in is a DECISION (STAGED). A staged Change's head-to-head is
its `evidence`, derived as `Change.simulated`; SIMULATED holds the rest.

CASES
  A  the real ledger passes `check_simulated`
  B  a SIMULATED record that is also staged is refused
  C  a staged Change with no evidence is refused
  D  a SIMULATED record with no result is refused
  E  PREPARED naming a test on disk passes
  F  PREPARED naming a file that does not exist is refused
  G  `Change.simulated` carries the Change's evidence as its result
  H  check_docs derives SIMULATED and PREPARED from pending.py
  I  the funnel counts a card at its FURTHEST state: Bloodthirsty Conqueror
     has a Proposal and a SIMULATED record, and is COMMITTED (since
     2026-12-20, §0z338; it was STAGED, with a Candidate, before)
  J  the funnel counts every card exactly once
  K  a REJECTED proposal nothing took further stays REJECTED (Felidar
     Retreat, off-colour in azusa)
  L  MOOT is derived: a head-to-head whose cut is not in the staged list
     reads moot, and one whose add is already in it reads moot (2026-11-22)
  M  a live head-to-head is not moot: lorehold -Reforge the Soul +Raphael's
     Technique, both where the record says
  N  the funnel counts a card whose only head-to-head is moot as MOOT:
     Chief Magistrate of Mercadia, measured in lorehold's Lightning Greaves
     slot, and Greaves has left the list

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the "not both SIMULATED and staged" rule is off    -> B
  the "staged needs evidence" rule is off            -> C
  PREPARED is never checked                          -> F
  the funnel keeps the LAST record, not the furthest -> I, N
  MOOT is never derived (`moot` returns "")         -> L, N
    (added with I-K, §0z80; J and K survive it because each of their cards
    is marked once or the last mark is the furthest)

THE FIRST RUN FAILED E, AND THE CODE WAS WRONG, NOT THE EXPECTATION.
`check_prepared` split the note on whitespace, so "tests/x.py, 2026-09-29"
became "tests/x.py," -- which does not end in ".py" -- and a real test was
refused. It matches the path now. (The two mutation sets that also broke E
on that run were right about everything else.)

N WAS ADDED TO THE LAST-RECORD MUTATION AFTER ITS FIRST RUN (2026-11-22),
said so: written as {I}, it broke {I, N}. Chief Magistrate of Mercadia has
a MEASURED record after its moot head-to-head, so keeping the last record
reads it MEASURED -- N is a furthest-state case, as I is. The rule was
right and the expected set was not.

UNMUTATED (§0z15): A is the real data; D, G and H are neighbours -- the
completeness rule, the derivation, and the doc check's input.
"""
import sys

import edhmc.pending as P
import tools.check_docs as CD

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def refused(fn, *a) -> bool:
    try:
        fn(*a)
    except AssertionError:
        return True
    return False


def run_cases():
    global PASS, FAIL
    PASS, FAIL = [], []
    check("A the real ledger passes", refused(P.check_simulated), False)
    ch = P.Change(deck="karlov", remove="X", add="Y", staged="2026-09-29",
                  rationale="r", evidence="+0.01 +-0.002 at T10 and T20")
    dup = P.Simulated(deck="karlov", remove="X", add="Y",
                      measured="2026-09-29", result="+0.01 at T20")
    check("B simulated AND staged is refused",
          refused(P.check_simulated, [dup], [ch]), True)
    bare = P.Change(deck="karlov", remove="X", add="Y", staged="2026-09-29",
                    rationale="r")
    check("C staged with no evidence is refused",
          refused(P.check_simulated, [], [bare]), True)
    empty = P.Simulated(deck="karlov", remove="X", add="Z",
                        measured="2026-09-29", result="")
    check("D a SIMULATED record with no result is refused",
          refused(P.check_simulated, [empty], [ch]), True)
    base = dict(deck="karlov", card="Test Card", cost="{1}", identity="",
                type_line="Artifact", oracle="text", verified="2026-09-29",
                rationale="r", implement="i")
    ok = P.Proposal(**base, prepared="tests/test_ledger_states.py, 2026-09-29")
    check("E PREPARED naming a test on disk passes",
          refused(P.check_prepared, ok), False)
    bad = P.Proposal(**base, prepared="tests/test_no_such_file.py")
    check("F PREPARED naming a missing test is refused",
          refused(P.check_prepared, bad), True)
    check("G Change.simulated carries the evidence",
          (ch.simulated.result, ch.simulated.remove), (ch.evidence, "X"))
    check("H check_docs derives SIMULATED, PREPARED and MOOT",
          {"SIMULATED", "PREPARED", "MOOT"} <= CD.ledger_states(), True)
    f = P.funnel()
    where = {k: st for st, ks in f.items() for k in ks}
    check("I the funnel counts Conqueror as COMMITTED",
          where.get(("karlov", "Bloodthirsty Conqueror")), "COMMITTED")
    keys = [k for ks in f.values() for k in ks]
    check("J every card is counted exactly once",
          len(keys) == len(set(keys)), True)
    check("K an untouched rejected proposal stays REJECTED",
          where.get(("azusa", "Felidar Retreat")), "REJECTED")
    gone_cut = P.Simulated(deck="lorehold", remove="No Such Card",
                           add="Raphael's Technique", measured="2026-11-22",
                           result="r")
    gone_add = P.Simulated(deck="lorehold", remove="Reforge the Soul",
                           add="Storm Herd", measured="2026-11-22", result="r")
    check("L a gone cut and an add already in both read moot",
          [bool(P.moot(gone_cut)), bool(P.moot(gone_add))], [True, True])
    live = P.Simulated(deck="lorehold", remove="Reforge the Soul",
                       add="Raphael's Technique", measured="2026-11-22",
                       result="r")
    check("M a live head-to-head is not moot", P.moot(live), "")
    check("N a card whose only head-to-head is moot counts MOOT",
          where.get(("lorehold", "Chief Magistrate of Mercadia")), "MOOT")
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Ledger states: SIMULATED / STAGED, and PREPARED\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    muts = {
        "the not-both rule is off":
            ({"B"}, "_not_simulated_and_staged", lambda sim, st: None),
        "the staged-needs-evidence rule is off":
            ({"C"}, "_staged_have_evidence", lambda st: None),
        "PREPARED is never checked":
            ({"F"}, "check_prepared", lambda pr: None),
        "the funnel keeps the last record":
            ({"I", "N"}, "_further", lambda state, than: True),
        "MOOT is never derived":
            ({"L", "N"}, "moot", lambda r, names=None: ""),
    }
    bad = 0
    for label, (want, name, fn) in muts.items():
        print(f"-- {label}")
        real = getattr(P, name)
        setattr(P, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(P, name, real)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
