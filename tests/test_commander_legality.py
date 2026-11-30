#!/usr/bin/env python3
"""Commander legality is data from Scryfall (§0z283): the generated
`edhmc/decks/_legality.py`, the audit's check of it, and the ledger's use.

    python -m tests.test_commander_legality
    python -m tests.test_commander_legality --mutate   # 5 mutations

Pearl Collector (Arena-only: "conjure", "perpetually"; Scryfall
`legalities.commander` = not_legal, 2026-11-30) was proposed, measured,
head-to-headed in karlov and shilgengar and recommended for purchase, and
nothing asked whether the format allows it.

CASES
  A  `validate` refuses karlov's staged list with Pearl Collector in a slot
  B  ... and accepts the staged list as it is
  C  the funnel counts (karlov, Pearl Collector) REJECTED, though it has a
     live head-to-head
  D  ... and a legal card with one, (karlov, Selenia), SIMULATED
  E  `check_legality_coverage` raises on a name never checked
  F  ... and passes on every name the project holds (the file is current)
  G  `legality_errors`: a non-legal card IN A LIST is an ERR, recorded or not
  H  ... a non-legal CANDIDATE already recorded is a NOTE
  I  ... a non-legal candidate NOT recorded is an ERR
  J  ... a recorded card Scryfall now calls legal is an ERR (the file is stale)
  K  ... a legal, unrecorded card is nothing
  L  `--summary` lists Pearl Collector under NOT LEGAL IN COMMANDER and not
     under SIMULATED

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  NOT_COMMANDER_LEGAL is empty in pending         -> A, C, L
  CHECKED is empty                                -> F, L
    (CORRECTED AFTER THE FIRST RUN, said (§0z11): written as F alone, and the
    run raised out of L -- `--summary` runs the coverage check itself, so an
    empty CHECKED makes the CLI refuse, which is the behaviour wanted. L now
    records that as a failure instead of crashing.)
  legality_errors ignores in_deck                 -> G
  legality_errors never flags a stale record      -> J
  legality_errors ignores what is recorded        -> H, J

UNMUTATED, and written down (§0z15): B, D and K are the negative cases, each
broken by the mutation that would make its neighbour pass. E is the coverage
check's raise, which only removing the check could break, and F is its other
side. The Scryfall fetch itself is not exercised (no network in a test): the
audit's own run is that evidence.
"""
import contextlib
import io
import sys

import edhmc.pending as P
import tools.audit_cards as AU

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
NOT_LEGAL = {"legalities": {"commander": "not_legal"}}
LEGAL = {"legalities": {"commander": "legal"}}
PEARL = "Pearl Collector"


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def refuses(deck, cmd):
    try:
        P.validate(deck, cmd)
    except AssertionError as e:
        return "not legal in Commander" in str(e) and PEARL in str(e)
    return False


def run_cases():
    global PASS, FAIL
    PASS, FAIL = [], []
    deck, cmd = P.build_pending("karlov")
    pearl = P.DECKS["karlov"][1][PEARL]
    swapped = [pearl if c.name == "Swiftfoot Boots" else c for c in deck]
    check("A validate refuses a list holding Pearl Collector",
          refuses(swapped, cmd), True)
    check("B validate accepts the staged list", refuses(list(deck), cmd), False)

    where = {k: st for st, ks in P.funnel().items() for k in ks}
    check("C the funnel: Pearl Collector REJECTED", where[("karlov", PEARL)],
          "REJECTED")
    check("D the funnel: Selenia SIMULATED",
          where[("karlov", "Selenia, the Cursed Heart")], "SIMULATED")

    try:
        P.check_legality_coverage({"No Such Card, Never Checked"})
        raised = False
    except AssertionError:
        raised = True
    check("E coverage raises on an unchecked name", raised, True)
    try:
        P.check_legality_coverage()
        raised = False
    except AssertionError:
        raised = True
    check("F coverage passes on the project's names", raised, False)

    rec = {PEARL: "not_legal"}
    sev = lambda out: [s for s, _ in out]
    check("G in a list: ERR",
          sev(AU.legality_errors(PEARL, NOT_LEGAL, True, rec)), ["ERR"])
    check("H recorded candidate: NOTE",
          sev(AU.legality_errors(PEARL, NOT_LEGAL, False, rec)), ["NOTE"])
    check("I unrecorded candidate: ERR",
          sev(AU.legality_errors(PEARL, NOT_LEGAL, False, {})), ["ERR"])
    check("J recorded but legal now: ERR",
          sev(AU.legality_errors(PEARL, LEGAL, False, rec)), ["ERR"])
    check("K legal, unrecorded: nothing",
          sev(AU.legality_errors("Sol Ring", LEGAL, True, rec)), [])

    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            P.summary()
    except AssertionError:
        buf = io.StringIO("")             # the CLI's own checks refused
    text = buf.getvalue() or "\nSIMULATED (\nMOOT ("
    sim = text.split("\nSIMULATED (")[1].split("\nMOOT (")[0]
    barred = text.split("\nNOT LEGAL IN COMMANDER (")
    check("L summary: under NOT LEGAL, not under SIMULATED",
          (PEARL in sim, len(barred) > 1 and PEARL in barred[1].split("\n\n")[0]),
          (False, True))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Commander legality from Scryfall (§0z283)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real = AU.legality_errors
    muts = {
        "NOT_COMMANDER_LEGAL is empty in pending":
            ({"A", "C", "L"}, P, "NOT_COMMANDER_LEGAL", {}),
        "CHECKED is empty":
            ({"F", "L"}, P, "LEGALITY_CHECKED", frozenset()),
        "legality_errors ignores in_deck":
            ({"G"}, AU, "legality_errors",
             lambda n, sc, in_deck, rec: real(n, sc, False, rec)),
        "legality_errors never flags a stale record":
            ({"J"}, AU, "legality_errors",
             lambda n, sc, in_deck, rec: [] if AU.commander_status(sc) == "legal"
             else real(n, sc, in_deck, rec)),
        "legality_errors ignores what is recorded":
            ({"H", "J"}, AU, "legality_errors",
             lambda n, sc, in_deck, rec: real(n, sc, in_deck, {})),
    }
    bad = 0
    for label, (want, mod, name, fn) in muts.items():
        print(f"-- {label}")
        saved = getattr(mod, name)
        setattr(mod, name, fn)
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                broke = run_cases()
        finally:
            setattr(mod, name, saved)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
