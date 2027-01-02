#!/usr/bin/env python3
"""The checks a push is held to, run the way GitHub runs them (§0z406).

    python -m tools.ci docs       # check_docs, text_check, the ledger's legality
    python -m tools.ci tests      # every pinned test
    python -m tools.ci validate   # the A/A control and the CRN audit
    python -m tools.ci mutate     # every test's mutations: can it fail?
    python -m tools.ci games      # whole games of every deck, on fresh seeds
    python -m tools.ci            # the five, one after the other

`.github/workflows/checks.yml` runs each as its own job on every push. They
had been run by hand, and a test nobody runs does not exist (§0z28).

FRESH GAMES. The `games` job plays `GAMES` games a deck on seeds no run before
it has played: they start at GitHub's run number. A crash that comes once in
500 games passed a fixed 300 (§0z405). The seed of whatever it finds is in the
output, and `tools.check_games 1 DECK --seed0=SEED` plays it again.

ACCEPTED FAILURES. A check may fail for a reason the owner accepts, and then
says so in `tools/accepted_failures.json`: which one, and why. The list is
EXACT. A failure not on it fails the run, and so does one on it that no longer
happens: a list only ever added to would hide the next real failure of the
same check. For a test module the `lines` it may fail are a pattern, and every
line it prints as failed must match.
"""
import json
import os
import re
import subprocess
import sys

ACCEPTED = os.path.join("tools", "accepted_failures.json")
GAMES = 600                      # a deck, a run
FIRST = 1_000_000                # where its seeds start, run number 0


def accepted() -> dict:
    with open(ACCEPTED, encoding="utf-8") as fh:
        return json.load(fh)


def call(*args) -> tuple:
    """(exit code, output), the output shown as it comes."""
    print(f"\n$ python -m {' '.join(args)}", flush=True)
    p = subprocess.Popen([sys.executable, "-m", *args], text=True,
                         encoding="utf-8", errors="replace",
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    out = []
    for line in p.stdout:
        sys.stdout.write(line)
        sys.stdout.flush()
        out.append(line)
    return p.wait(), "".join(out)


def judge(kind, failed: dict, code: int, listed: dict) -> list:
    """What is wrong with a run that failed `failed` ({name: its failed
    lines}) and exited `code`, given the accepted failures `listed`."""
    bad = []
    for name, lines in failed.items():
        ok = listed.get(name)
        if ok is None:
            bad.append(f"{kind}: {name} failed")
        elif isinstance(ok, dict):
            odd = [x for x in lines if not re.search(ok["lines"], x)]
            if odd or not lines:
                bad.append(f"{kind}: {name} failed more than it may: "
                           f"{odd[:3] or 'no failed line'}")
    bad += [f"{kind}: {name} no longer fails: take it off {ACCEPTED}"
            for name in listed if name not in failed]
    if code and not failed:
        bad.append(f"{kind}: exit {code} and no check named: it crashed")
    return bad


def doc_failures(out) -> dict:
    """{check: []} of `check_docs`' failures, its counts aside."""
    return {re.sub(r" \([^()]*\)$", "", m): []
            for m in re.findall(r"^\s*\[FAIL\] (.+)$", out, re.M)}


def test_failures(out) -> dict:
    """{module: [its failed lines]} of a `python -m tests` run: a module's
    output comes before its verdict."""
    got, lines = {}, []
    for line in out.splitlines():
        m = re.match(r"\s*\[(ok  |FAIL)\] (tests\.\w+)", line)
        if m:
            if m[1] == "FAIL":
                got[m[2]] = lines
            lines = []
        elif re.match(r"\s*\[?FAIL\b\]?\s", line):
            lines.append(re.sub(r"^\s*\[?FAIL\]?\s+", "", line))
    return got


def docs() -> list:
    code, out = call("tools.check_docs")
    bad = judge("check_docs", doc_failures(out), code,
                accepted().get("check_docs", {}))
    for mod in ("tools.text_check", "edhmc.pending"):
        args = {"tools.text_check": ["--quiet"],
                "edhmc.pending": ["--summary"]}[mod]
        code, out = call(mod, *args)
        if code:
            bad.append(f"{mod}: exit {code}")
    return bad


def tests() -> list:
    code, out = call("tests")
    return judge("tests", test_failures(out), code,
                 accepted().get("tests", {}))


def validate() -> list:
    code, _ = call("tools.validate", "-j", str(os.cpu_count() or 1))
    return [f"validate: exit {code}"] if code else []


def mutate() -> list:
    code, out = call("tests", "--mutate")
    bad = judge("mutate", test_failures(out), code, {})
    code, _ = call("tools.check_docs", "--mutate")
    return bad + ([f"check_docs --mutate: exit {code}"] if code else [])


def seed0() -> int:
    return FIRST + GAMES * int(os.environ.get("GITHUB_RUN_NUMBER") or 0)


def games() -> list:
    code, _ = call("tools.check_games", str(GAMES), f"--seed0={seed0()}",
                   "-j", str(os.cpu_count() or 1))
    return [f"check_games: exit {code}"] if code else []


JOBS = {"docs": docs, "tests": tests, "validate": validate, "mutate": mutate,
        "games": games}


def main() -> int:
    want = sys.argv[1:] or list(JOBS)
    if any(w not in JOBS for w in want):
        print(__doc__)
        return 2
    bad = [b for w in want for b in JOBS[w]()]
    print("\n" + ("\n".join(f"FAULT  {b}" for b in bad)
                  or "nothing failed that is not accepted"))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
