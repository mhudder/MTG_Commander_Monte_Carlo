#!/usr/bin/env python3
"""The rebuild freeze: no table rebuilt, and none asked for, during the engine refactor.

    python -m tests.test_rebuild_freeze
    python -m tests.test_rebuild_freeze --mutate   # 1 mutation, exact set

The owner, 2026-12-15: "no tables are to be rebuilt and no reminders about
rebuilding are to be sent until the engine work is done."
`edhmc/registry.py`'s `REBUILD_FREEZE` says so once; `cache_manifest`
reads a moved, unchecked cache as FROZEN rather than SUSPECT (so
`check_docs` does not demand the rebuild), and every table builder refuses.

CASES
  A  the freeze is ON (this test is deleted with it, when the owner lifts it)
  B  a karlov cache whose fingerprint moved reads FROZEN
  C  check_docs passes that cache -- asked about KARLOV'S CACHE ALONE
     (§0z123: another deck's state must not decide it)
  D  `python -m tools.ablation` refuses, exit 3, before measuring anything
  E  `regen_tables.sh` refuses, exit 3, before deleting a cache (read,
     not run: a missing guard would start a real rebuild)
  F  NEIGHBOUR: with the freeze cleared, the same cache reads SUSPECT --
     the freeze DEFERS the question, it does not answer it
  G  NEIGHBOUR: a VERIFIED cache still reads VERIFIED under the freeze --
     a bit-identical refactor stage's evidence is still recorded

MUTATION, WRITTEN BEFORE THE RUN, exact set:
  cache_manifest forgets the freeze (its REBUILD_FREEZE is "")  -> B, C

UNMUTATED (§0z15): D and E run in subprocesses that read the registry
itself, which the mutation does not touch; F and G are neighbours and must
hold either way.
"""
import subprocess
import sys

import edhmc.registry as R
import tools.cache_manifest as CM
import tools.check_docs as CD

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CACHE = "ablation_cache_{}_10-20_n15000_medblank.json"


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def moved(prov, deck, verified_at=None):
    out = {k: dict(v) for k, v in prov.items()}
    out[CACHE.format(deck)]["built_at"] = "0" * 16
    out[CACHE.format(deck)]["verified"] = (
        [] if verified_at is None else
        [{"fingerprint": verified_at, "commit": "test", "utc": "test",
          "evidence": "test"}])
    return out


def run_cases():
    PASS.clear()
    FAIL.clear()
    real = CM.load_provenance()
    name = CACHE.format("karlov")

    check("A the freeze is on", bool(R.REBUILD_FREEZE), True)

    prov = moved(real, "karlov")
    check("B a moved karlov cache reads FROZEN",
          CM.status_of(name, prov)[0], "FROZEN")

    saved = CM.load_provenance, CM.caches, CM.shards
    CM.load_provenance = lambda: moved(real, "karlov")
    CM.caches = lambda: [c for c in saved[1]() if c[0] == name]
    CM.shards = lambda: [p for p in saved[2]() if "karlov" in p]
    try:
        res = CD.check_caches_recorded()
    finally:
        CM.load_provenance, CM.caches, CM.shards = saved
    check("C check_docs passes a moved karlov cache", res.ok, True)

    r = subprocess.run([sys.executable, "-m", "tools.ablation", "karlov",
                        "10", "20"], capture_output=True, text=True)
    check("D tools.ablation refuses", (r.returncode, "REFUSED" in r.stderr),
          (3, True))

    # NOT RUN: if the guard were missing, running the script would delete
    # every cache and start a four-hour rebuild. So: the guard line comes
    # before the script's first `rm` and first ablation call, and the guard
    # command itself exits 3.
    lines = open("tools/regen_tables.sh").read().splitlines()
    first = lambda pat: next((i for i, l in enumerate(lines)
                              if pat in l and not l.lstrip().startswith("#")),
                             len(lines))
    guard = first("--refuse-if-frozen")
    r = subprocess.run([sys.executable, "-m", "edhmc.registry",
                        "--refuse-if-frozen", "regen_tables.sh"],
                       capture_output=True, text=True)
    check("E regen_tables.sh refuses before deleting anything",
          (r.returncode, guard < first("rm -f") and guard < first("ablation")),
          (3, True))

    live = CM.fingerprint("karlov")[0]
    keep = CM.REBUILD_FREEZE
    CM.REBUILD_FREEZE = ""
    try:
        check("F NEIGHBOUR: freeze cleared, the cache reads SUSPECT",
              CM.status_of(name, prov)[0], "SUSPECT")
    finally:
        CM.REBUILD_FREEZE = keep
    check("G NEIGHBOUR: a verified cache reads VERIFIED under the freeze",
          CM.status_of(name, moved(real, "karlov", verified_at=live))[0],
          "VERIFIED")
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The rebuild freeze (2026-12-15)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact set\n")
    want = {"B", "C"}
    saved = CM.REBUILD_FREEZE
    CM.REBUILD_FREEZE = ""
    try:
        broke = run_cases()
    finally:
        CM.REBUILD_FREEZE = saved
    ok = broke == want
    print(f"   broke {sorted(broke) or 'nothing'}  expected {sorted(want)}  "
          f"{'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{int(ok)} passed, {int(not ok)} failed (1 mutation, exact set)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
