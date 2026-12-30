#!/usr/bin/env python3
"""`tools.job_report` counts what ran (§0z400).

    python -m tests.test_job_report
    python -m tests.test_job_report --mutate    # 4 mutations, exact sets

  R1 a line's runs in whole games equal the counter written beside it
  R2 the verdicts: never ran, rarely, somebody else's line, too few games, fine
  R3 a snippet on a statement's second line is counted where the code starts
  R4 a spell that never touched the hand was still used

MUTATIONS, WRITTEN BEFORE THE RUN
  the counts are kept from the last game    -> R1
  a silent line is only rare                -> R2
  the snippet's own line is watched         -> R3
  only the hand is watched                  -> R4
"""
import sys
from collections import Counter

import edhmc.engine as EN
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import DECKS
from tools import job_report as JR
from tools import text_check as TC

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def counted(seeds=6):
    """(runs counted, the engine's own count) of Karlov's lifegain events."""
    deck = "karlov"
    sim = DECKS[deck].sim
    path, line = TC.locate("engine.scry", "n = min(int(n), len(g.library))")
    if sys.monitoring.get_tool(JR.TOOL) is not None:
        sys.monitoring.free_tool_id(JR.TOOL)
    JR.arm({(path, line)})
    cards, cmd = build_pending(deck)
    mine, real, runs = 0, EN.scry, []

    def scry(g, n):
        nonlocal mine
        mine += 1
        return real(g, n)
    EN.scry = scry
    try:
        for s in range(seeds):
            JR.W.begin()
            sim(list(cards), cmd, dict(DEFAULT_CFG, turns=20), s)
            for _ in range(2):
                class G:
                    library = []
                EN.scry(G, 1)
            runs.append(JR.W.ran[(path, line)])
    finally:
        EN.scry = real
        sys.monitoring.free_tool_id(JR.TOOL)
    return sum(runs), mine


def row(games, ran_in, without=100, ran_without=0):
    return ("c", "t", "w", games, ran_in, ran_in, games, without, ran_without)


def second_line():
    """The first line of engine.py with no code of its own, after one that
    has: what a snippet on a continuation points at."""
    path = "edhmc/engine.py"
    codes = [c for c in JR._codes() if c.co_filename.endswith(path)]
    lines = {n for c in codes for *_, n in c.co_lines() if n}
    gap = next(n + 1 for n in sorted(lines) if n + 1 not in lines)
    return JR.runs_at(path, gap, codes) - gap, JR.runs_at(path, gap - 1, codes) - gap


def used():
    JR.W.begin()
    JR.hear_spells("lorehold")
    from edhmc import lorehold as L
    card = EN.Card(name="Heard", types=frozenset({"Sorcery"}))
    try:
        L.resolve_spell(None, card)
    except Exception:
        pass                                   # no game: only the ear is asked
    return "Heard" in JR.W.used


def run_cases():
    PASS.clear()
    FAIL.clear()
    runs, mine = counted()
    check("R1 the count is the engine's", (runs == mine, mine > 0), (True, True))
    check("R2 verdicts", [JR.verdict(r) for r in (
        row(100, 0), row(100, 5), row(100, 50, 100, 60), row(3, 0),
        row(100, 50))], ["SILENT", "RARE", "NOT ITS", "unseen", ""])
    check("R3 where the statement starts", second_line(), (-1, -1))
    check("R4 heard as it resolved", used(), True)
    return set(FAIL)


def no_reset(self):
    self.ran = getattr(self, "ran", None) or Counter()
    self.used, self.hand, self.out = set(), {}, Counter()
    self.at, self.g, self.last = [], None, None


def soft(r, rare=0.10, few=5):
    said = REAL(r, rare, few)
    return "RARE" if said == "SILENT" else said


REAL = JR.verdict
MUTS = (
    ("the counts are kept from the last game", {"R1"}, JR.Watch, "begin",
     no_reset),
    ("a silent line is only rare", {"R2"}, JR, "verdict", soft),
    ("the snippet's own line is watched", {"R3"}, JR, "runs_at",
     lambda p, n, c: n),
    ("only the hand is watched", {"R4"}, JR, "hear_spells", lambda d: None),
)


def main() -> int:
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    import importlib

    from edhmc import lorehold as L
    for label, want, where, name, new in MUTS:
        importlib.reload(L)                    # no ear left on it
        old = getattr(where, name)
        setattr(where, name, new)
        try:
            broke = run_cases()
        finally:
            setattr(where, name, old)
        bad += broke != want
        print(f"[{'ok' if broke == want else 'FAIL'}] {label}: broke "
              f"{sorted(broke)}, want {sorted(want)}\n")
    print(f"{len(MUTS) - bad} of {len(MUTS)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
