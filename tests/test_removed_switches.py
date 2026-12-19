#!/usr/bin/env python3
"""A switch that restored a rules violation is gone, and cannot come back
quietly (the engine refactor's Stage 3.4, §0z335).

    python -m tests.test_removed_switches
    python -m tests.test_removed_switches --mutate   # 2 mutations, exact sets

CLAUDE.md: a rules correction gets no switch -- the old behaviour lives only
in git history and its measurement, so it cannot come back by accident.
`engine.REMOVED_SWITCHES` names each removed one and where its numbers are.

CASES
  A  `engine.run_game` REFUSES a cfg that sets any removed switch, naming
     it: a removed key would otherwise be ignored, and an old diagnostic's
     "rule off" arm would measure the rule twice and report no difference
  B  no engine reads a removed switch: none is a knob in `tools.knobs`'s
     scan of every `cfg.get` (a removed switch read again is the old
     behaviour back)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  `run_game` no longer refuses a removed switch   -> A
  an engine reads `decking_loss` again            -> B

UNMUTATED (§0z15): none. What this cannot see: a game built without
`run_game` (a test that constructs a Game by hand) is not refused -- the
cfg key is simply never read, which B holds.
"""
import sys

import edhmc.engine as EN
import tools.knobs as K
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import DECKS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def refused(name) -> bool:
    deck, cmd = build_pending("rendmaw")
    cfg = dict(DEFAULT_CFG, turns=2, **{name: False})
    try:
        DECKS["rendmaw"].sim(deck, cmd, cfg, 1)
    except ValueError as exc:
        return name in str(exc)
    return False


def run_cases(scan=None):
    PASS.clear()
    FAIL.clear()
    check("A run_game refuses every removed switch, by name",
          sorted(n for n in EN.REMOVED_SWITCHES if not refused(n)), [])
    reads = set((scan or K.scan)())
    check("B no engine reads a removed switch",
          sorted(reads & set(EN.REMOVED_SWITCHES)), [])
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Removed switches (Stage 3.4)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    real = EN.refuse_removed
    real_scan = K.scan

    def reads_decking():
        out = dict(real_scan())
        out["decking_loss"] = []
        return out

    muts = [("run_game no longer refuses a removed switch", {"A"},
             ("guard", lambda cfg: None)),
            ("an engine reads decking_loss again", {"B"},
             ("scan", reads_decking))]
    bad = 0
    for label, want, (kind, fn) in muts:
        print(f"-- {label}")
        if kind == "guard":
            EN.refuse_removed = fn
        try:
            broke = run_cases(scan=fn if kind == "scan" else None)
        finally:
            EN.refuse_removed = real
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
