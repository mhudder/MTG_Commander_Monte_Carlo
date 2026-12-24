#!/usr/bin/env python3
"""An A/A control that finds a difference fails the run (§0z376).

    python -m tests.test_validate
    python -m tests.test_validate --mutate   # 3 mutations, exact sets

`tools.validate` printed three metrics' means and exited 0 whatever they were.

CASES
  A  a real engine against itself: identical, and the run exits 0
  B  an engine that carries state from one game to the next: not identical,
     and the run exits 1
  C  a leak in a counter no line prints is found all the same
  D  NEIGHBOUR: a key one leg lacks is a difference, a NaN on both sides is not

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the legs are never compared                        -> B, C, D
  only the printed metrics are compared (the old way) -> C, D
  compared by ==, not by repr                        -> D
"""
import contextlib
import io
import sys

import tools.validate as V

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
KARLOV = next(i for i, c in enumerate(V.AA_CASES) if c[5] == "karlov")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def run(leak=None):
    """(identical, the run's exit code) of a validate that holds one short
    karlov case, `leak` added to a counter once a game, over the games."""
    import edhmc.karlov as K
    real, cases, crn = K.simulate, V.AA_CASES, V.CRN_CASES
    played = [0]

    def sim(*a):
        out = real(*a)
        played[0] += 1
        if leak:
            out[leak] = out.get(leak, 0) + played[0]
        return out

    case = list(cases[KARLOV])
    case[3] = 200                                    # 20 games
    K.simulate, V.AA_CASES = sim, [tuple(case)]
    argv, sys.argv = sys.argv, ["validate", "-j", "1"]
    V.CRN_CASES = {}
    was, V.missing_cases = V.missing_cases, lambda: []
    try:
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            return V.aa_control(0)[0], V.main()
    finally:
        K.simulate, V.AA_CASES, V.CRN_CASES = real, cases, crn
        V.missing_cases = was
        sys.argv = argv


def run_cases():
    PASS.clear()
    FAIL.clear()
    check("A a clean engine passes", run(), (True, 0))
    check("B a leak in a printed metric fails the run", run("damage"),
          (False, 1))
    check("C a leak in any other counter fails it too", run("stranded_mv"),
          (False, 1))
    check("D a missing key differs, a NaN does not",
          [i for i, _k in V.differing([{"a": 1}, {"a": float("nan")}],
                                         [{}, {"a": float("nan")}])],
          [0])
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("An A/A control that finds a difference fails (§0z376)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    printed = V.AA_CASES[KARLOV][6]

    def only_printed(ra, rb):
        return [(i, []) for i, (a, b) in enumerate(zip(ra, rb))
                if any(a.get(k) != b.get(k) for k in printed)]

    def by_eq(ra, rb):
        return [(i, []) for i, (a, b) in enumerate(zip(ra, rb)) if a != b]

    muts = {
        "the legs are never compared": (lambda ra, rb: [], set("BCD")),
        "only the printed metrics are compared": (only_printed, set("CD")),
        "compared by ==, not by repr": (by_eq, set("D")),
    }
    real, good = V.differing, 0
    for label, (fn, want) in muts.items():
        V.differing = fn
        try:
            broke = run_cases()
        finally:
            V.differing = real
        ok = broke == want
        good += ok
        print(f"   {label}: broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{good} passed, {len(muts) - good} failed "
          f"({len(muts)} mutations, exact sets)")
    return 0 if good == len(muts) else 1


if __name__ == "__main__":
    sys.exit(main())
