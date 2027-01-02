#!/usr/bin/env python3
"""§0z406: the run GitHub makes of the checks fails when one of them does.

    python -m tests.test_ci
    python -m tests.test_ci --mutate   # 7 mutations, exact sets

`tools.ci` reads what the checks print and holds it to
`tools/accepted_failures.json`. Read wrong, it is a green tick on a broken
repo.

CASES
  A  a check that fails and is not accepted is a fault
  B  one that is accepted is none
  C  an accepted failure that no longer happens is a fault
  D  a test module accepted for one line, which fails another too, is a fault
  E  a run that exits 1 and names no failure is a fault (it crashed), and so
     is an accepted module that failed with no line to show for it
  F  the names are read from what `check_docs` prints (its own printer), its
     counts left out
  G  the failed lines of a test module are its own, not its neighbour's, in
     both of the forms the modules print
  H  every check accepted today is the name of a check, and every module one
     that is there
  I  the workflow runs every job `tools.ci` has, on a push to any branch
  J  two runs play different games, and no game twice

MUTATIONS, WRITTEN BEFORE THE RUN
  nothing unlisted is a fault           -> A
  an accepted failure may be gone       -> C
  any line will do for a listed module  -> D, E
  an exit code is not read              -> E
  the counts are kept in a check's name -> F
  lines are not cleared at a verdict    -> G
  every run starts at the same seed     -> J
"""
import contextlib
import io
import os
import re
import sys

from tools import ci as C

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
LIST = {"held": "a reason", "tests.test_x": {"lines": "^C ", "why": "one"}}
FLOW = os.path.join(".github", "workflows", "checks.yml")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def judged(failed, code=1, listed=LIST):
    return len(C.judge("k", failed, code, listed))


def printed() -> str:
    """What `check_docs` prints of two checks, one failed."""
    from tools import check_docs as CD
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        CD.report([CD.Result("the doc is current (3 files)", False, "x; y"),
                   CD.Result("no broken link (12)", True, "")])
    return said.getvalue()


TWO = """  PASS  A a thing
  FAIL  B of one   got 1, want 2
  [FAIL] tests.test_one            1 passed, 1 failed  (1s, exit 1)
  FAIL  C of two   got 1, want 2
  [FAIL] D of two   got 3
  [FAIL] tests.test_two            0 passed, 2 failed  (1s, exit 1)
  [ok  ] tests.test_three          2 passed, 0 failed  (1s, exit 0)
"""


def cases():
    fine = {"held": [], "tests.test_x": ["C the one line"]}
    check("A a failure nobody accepted", judged({**fine, "new": []}), 1)
    check("B the accepted ones", judged(fine), 0)
    check("C one that no longer fails", judged({"held": []}), 1)
    check("D a listed module that fails another line",
          judged({**fine, "tests.test_x": ["C the line", "D another"]}), 1)
    check("E it crashed: no name, and no line",
          (judged({}, 1, {}), judged({**fine, "tests.test_x": []}),
           judged({}, 0, {})), (1, 1, 0))
    check("F check_docs' own lines", C.doc_failures(printed()),
          {"the doc is current": []})
    got = C.test_failures(TWO)
    check("G each module's own lines",
          {k: [x[0] for x in v] for k, v in got.items()},
          {"tests.test_one": ["B"], "tests.test_two": ["C", "D"]})
    source = open(os.path.join("tools", "check_docs.py"),
                  encoding="utf-8").read()
    listed = C.accepted()
    check("H what is accepted is there",
          [k for k in listed["check_docs"] if k not in source]
          + [k for k in listed["tests"]
             if not os.path.exists(k.replace(".", "/") + ".py")], [])
    flow = open(FLOW, encoding="utf-8").read()
    jobs = re.search(r"job: \[([^\]]*)\]", flow)[1].split(", ")
    on = re.search(r"^on:\n((?:  .*\n)+)", flow, re.M)[1]
    check("I the workflow runs them all", (sorted(jobs), "  push:\n" in on),
          (sorted(C.JOBS), True))
    old = os.environ.get("GITHUB_RUN_NUMBER")
    try:
        at = []
        for n in ("7", "8"):
            os.environ["GITHUB_RUN_NUMBER"] = n
            at.append(C.seed0())
    finally:
        os.environ.pop("GITHUB_RUN_NUMBER")
        if old is not None:
            os.environ["GITHUB_RUN_NUMBER"] = old
    check("J fresh seeds a run", at[1] - at[0] >= C.GAMES, True)


def mutate() -> int:
    source = open(C.__file__, encoding="utf-8").read()
    todo = [
        ("nothing unlisted is a fault",
         '            bad.append(f"{kind}: {name} failed")',
         "            pass", {"A"}),
        ("an accepted failure may be gone",
         "for name in listed if name not in failed]",
         "for name in ()]", {"C"}),
        ("any line will do", "            if odd or not lines:",
         "            if False:", {"D", "E"}),
        ("an exit code is not read", "    if code and not failed:",
         "    if False:", {"E"}),
        ("the counts are kept", r're.sub(r" \([^()]*\)$", "", m)', "m",
         {"F"}),
        ("lines are not cleared", "            lines = []\n        elif",
         "            pass\n        elif", {"G"}),
        ("the same seeds every run", "    return FIRST + GAMES * int(",
         "    return FIRST + 0 * int(", {"J"}),
    ]
    right = dict(vars(C))
    bad = 0
    for label, old, new, want in todo:
        if source.count(old) != 1:
            print(f"  [FAIL] {label}: patches {source.count(old)} places")
            bad += 1
            continue
        PASS.clear(), FAIL.clear()
        exec(compile(source.replace(old, new), C.__file__, "exec"), vars(C))
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                cases()
        finally:
            vars(C).update(right)
        ok = set(FAIL) == want
        bad += not ok
        print(f"  [{'ok' if ok else 'FAIL'}] {label}: broke "
              f"{sorted(set(FAIL))}, expected {sorted(want)}")
    print(f"\n{len(todo) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    if MUTATE:
        sys.exit(mutate())
    cases()
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    sys.exit(1 if FAIL else 0)
