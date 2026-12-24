"""Run every pinned test module and fail if any of them fails.

    python -m tests            # every tests/test_*.py, plain mode
    python -m tests --mutate   # the mutation mode of every module that has one
    python -m tests -k henge   # only modules whose name contains the substring
    python -m tests -j 1       # one module at a time (default: one per CPU)

WHY THIS EXISTS. Each test module was runnable on its own and honest about its
exit code, and nothing ran them: no runner, no CI, no line in the closing
protocol. A test that pins The Great Henge's draw failed for three commits
while the card it pinned was being reported as measured. A test that is not
run does not exist.

Each module runs in its OWN SUBPROCESS, for two reasons. The modules mutate
engine module attributes in `--mutate` mode and restore them in `finally`,
which is fine in isolation and not something to trust across thirteen modules
in one interpreter. And a module's `--mutate` flag is read from `sys.argv`,
so importing a test module is not the same as running it.

TWO SIGNALS, CROSS-CHECKED. The exit code is the verdict. The "N passed, M
failed" line each module prints is read as well, and a module that prints
failures and exits 0 is reported as a failure OF THE MODULE: an exit code that
disagrees with the module's own tally is the one way this runner could be
fooled, so it refuses to be.

PARALLEL, AND THE OUTPUT IS STILL IN ORDER. The modules are independent
processes, so `-j N` runs N at once (default: one per CPU; `-j 1` is the old
serial run). Results print in the same sorted order as ever, each as soon as
it and every module before it have finished. The slowest modules are STARTED
first, by their last recorded wall time (`tests/.timings.json`, untracked;
a module with no record counts as slowest), because the run takes as long as
its longest tail. The schedule decides only when a module starts, never
whether it runs or what it reports. A module that reads wall time, or shares
a file outside a temporary directory with another, would make this unsafe;
none does (§0z333).
"""
from __future__ import annotations

import os
import re
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from tools._generated import implements_mutate

TALLY = re.compile(r"(\d+) passed, (\d+) failed")
HERE = os.path.dirname(os.path.abspath(__file__))
TIMINGS = os.path.join(HERE, ".timings.json")


def load_timings() -> dict:
    """{mode: {module: seconds}} from the last runs; {} if none or unreadable."""
    try:
        with open(TIMINGS, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_timings(data: dict) -> None:
    try:
        with open(TIMINGS, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
    except OSError:
        pass                                  # a speed hint, never a verdict


def modules(substr: str = "") -> list[str]:
    out = []
    for f in sorted(os.listdir(HERE)):
        if f.startswith("test_") and f.endswith(".py") and substr in f:
            out.append(f"tests.{f[:-3]}")
    return out


def run(module: str, mutate: bool) -> tuple[bool, str, str, float]:
    """(ok, one-line summary, the module's output if it failed, seconds)."""
    args = [sys.executable, "-m", module] + (["--mutate"] if mutate else [])
    t0 = time.time()
    proc = subprocess.run(args, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    secs = time.time() - t0
    text = proc.stdout + proc.stderr
    m = None
    for m in TALLY.finditer(text):
        pass                                  # keep the LAST tally line
    tally = f"{m.group(1)} passed, {m.group(2)} failed" if m else "no tally"
    printed_fail = bool(m and int(m.group(2)) > 0)
    ok = proc.returncode == 0 and not printed_fail
    if proc.returncode == 0 and printed_fail:
        tally += "  ** printed failures but exited 0 -- the module's exit code is dishonest **"
    shown = "" if ok else (text if text.endswith("\n") else text + "\n")
    return ok, f"{tally}  ({secs:.0f}s, exit {proc.returncode})", shown, secs


def main() -> int:
    args = sys.argv[1:]
    known = {"--mutate", "-k", "-j"}
    odd = [a for i, a in enumerate(args) if a not in known
           and (i == 0 or args[i - 1] not in ("-k", "-j"))]
    if odd:                     # `--help` ran the whole suite (§0z376)
        print(__doc__)
        print(f"not an option: {' '.join(odd)}")
        return 2
    mutate = "--mutate" in args
    substr = ""
    if "-k" in args:
        substr = args[args.index("-k") + 1]
    jobs = os.cpu_count() or 1
    if "-j" in args:
        jobs = max(1, int(args[args.index("-j") + 1]))
    mods = modules(substr)
    if mutate:
        # Only the modules that implement --mutate; the others would run their
        # plain mode and report success for a question nobody asked. One that
        # names the flag and is not read as having the mode would be skipped
        # in silence, as `"--mutate" not in sys.argv` was (§0z371).
        paths = [os.path.join(HERE, m.split(".")[1] + ".py") for m in mods]
        lost = [p for p in paths if not implements_mutate(p)
                and "--mutate" in open(p, encoding="utf-8").read()]
        if lost:
            print("names --mutate, but not read as having the mode (write "
                  "`\"--mutate\" in sys.argv`):", *map(os.path.basename, lost))
            return 1
        mods = [m for m in mods
                if implements_mutate(os.path.join(HERE, m.split(".")[1] + ".py"))]
    if not mods:
        print("no test modules matched")
        return 2
    jobs = min(jobs, len(mods))
    print(f"running {len(mods)} test module(s)"
          f"{' in --mutate mode' if mutate else ''}, {jobs} at a time\n")
    mode = "mutate" if mutate else "plain"
    timings = load_timings()
    past = timings.get(mode, {})
    # Longest first; a module never timed is treated as the longest.
    start = sorted(mods, key=lambda m: -past.get(m, float("inf")))
    t0 = time.time()
    failed = []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = {m: pool.submit(run, m, mutate) for m in start}
        for mod in mods:                      # report in sorted order
            ok, summary, shown, secs = futures[mod].result()
            sys.stdout.write(shown)
            print(f"  [{'ok  ' if ok else 'FAIL'}] {mod:<36} {summary}",
                  flush=True)
            past[mod] = round(secs, 1)
            if not ok:
                failed.append(mod)
    timings[mode] = past
    save_timings(timings)
    print(f"\nwall time {time.time() - t0:.0f}s\n")
    if failed:
        print(f"{len(failed)} of {len(mods)} test module(s) FAILED: "
              + ", ".join(failed))
        return 1
    print(f"all {len(mods)} test module(s) passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
