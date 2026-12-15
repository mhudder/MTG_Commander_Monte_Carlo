#!/usr/bin/env python3
"""Is a refactor a refactor? Every output key, every registered deck, game by game.

The engine refactor (docs/ENGINE_REFACTOR.md) moves code that every deck
runs, and its claim is "nothing moved". `check_unchanged_decks` is not
enough to prove that: it averages eight metrics over the ACTIVE decks only
(trostani, saga, dathon, dathonlist and house are out of it), from the deck
MODULE. §0z32 and §0z187 proved their refactors the stricter way -- every
output key, every game -- by hand, each time. This is that check, as a tool.

    git worktree add ../edhmc_base <ref>           # a FRESH directory (§0z137)
    (cd ../edhmc_base && PYTHONPATH=. python $OLDPWD/tools/check_refactor.py \\
        --out=$OLDPWD/old.json)
    python -m tools.check_refactor --out=new.json
    python -m tools.check_refactor --diff old.json new.json --old-at=<ref>

The old side runs THIS file against the OLD tree's `edhmc` (it imports only
`edhmc.registry`, `edhmc.pending` and `edhmc.experiment`, which the old tree
has), so the tool need not exist at the old commit.

What it plays, per deck in `registry.DECKS` (drafts and suspended decks
included): the STAGED list (`build_pending`, what the tables measure), seeds
5000.., T20 with `snapshot_rounds=(10,)` -- the ablation's own horizons, so
`engine.Snapshots` is exercised -- and, unless `--no-module`, the deck
MODULE's list as well. Each game's whole output dict is hashed (sorted keys,
`repr` of every value), and every numeric key is summed, so a diff names
the games AND the keys that moved.

Pass condition: `IDENTICAL` on every deck. A refactor that is meant to move
something (a shared fix taken behind a knob) states which deck and which
keys, and `--cfg=k=v` on the new side reproduces the old with the knob off.

Exit status: 0 identical, 1 something moved, 2 the comparison refused (the
old side was not measured at `--old-at`, clean, with the same N and turns).
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from multiprocessing import Pool

SEED0 = 5000
TURNS = 20
SNAPS = (10,)


def _git(*args) -> str:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True,
                              check=True).stdout.strip()
    except Exception:
        return ""


def _canon(v):
    if isinstance(v, dict):
        return "{" + ",".join(f"{k!r}:{_canon(v[k])}"
                              for k in sorted(v, key=repr)) + "}"
    if isinstance(v, (list, tuple)):
        return "[" + ",".join(_canon(x) for x in v) + "]"
    if isinstance(v, (set, frozenset)):
        return "{" + ",".join(sorted(_canon(x) for x in v)) + "}"
    return repr(v)


def _play(job):
    deck, which, n, cfg_extra = job
    from edhmc.registry import DECKS
    from edhmc.pending import build_pending
    from edhmc.experiment import DEFAULT_CFG
    spec = DECKS[deck]
    lst, cmd = build_pending(deck) if which == "staged" else spec.build()
    hashes, sums = [], {}
    for s in range(n):
        cfg = dict(DEFAULT_CFG, turns=TURNS, watch=frozenset(),
                   snapshot_rounds=SNAPS, **cfg_extra)
        r = spec.sim(lst, cmd, cfg, SEED0 + s)
        hashes.append(hashlib.sha256(_canon(dict(r)).encode()).hexdigest()[:16])
        for k, v in dict(r).items():
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                continue
            sums[k] = sums.get(k, 0.0) + float(v)
    return deck, which, hashes, sums


def measure(n: int, cfg_extra: dict, module: bool) -> dict:
    from edhmc.registry import DECKS
    jobs = [(d, "staged", n, cfg_extra) for d in DECKS]
    if module:
        jobs += [(d, "module", n, cfg_extra) for d in DECKS]
    out = {"meta": {"commit": _git("rev-parse", "HEAD"),
                    "dirty": bool(_git("status", "--porcelain",
                                       "--untracked-files=no")),
                    "cwd": os.getcwd(), "n": n, "turns": TURNS,
                    "snapshot_rounds": list(SNAPS), "cfg": cfg_extra,
                    "python": sys.version.split()[0]},
           "games": {}}
    with Pool() as pool:
        for deck, which, hashes, sums in pool.imap_unordered(_play, jobs):
            out["games"][f"{deck}/{which}"] = {"hashes": hashes, "sums": sums}
            print(f"  measured {deck}/{which}", flush=True)
    return out


def diff(old: dict, new: dict, old_at: str | None) -> int:
    om, nm = old["meta"], new["meta"]
    for side, m in (("old", om), ("new", nm)):
        print(f"{side}: {m['commit'][:9]}{' (DIRTY)' if m['dirty'] else ''} "
              f"N={m['n']} T{m['turns']} cfg={m['cfg']} python {m['python']}")
    if old_at is not None:
        want = _git("rev-parse", old_at)
        if om["commit"] != want or om["dirty"]:
            print(f"REFUSED: the old side was not measured clean at {old_at}")
            return 2
    if (om["n"], om["turns"]) != (nm["n"], nm["turns"]):
        print("REFUSED: N or turns differ between the two sides")
        return 2
    moved = 0
    for key in sorted(set(old["games"]) | set(new["games"])):
        o, n = old["games"].get(key), new["games"].get(key)
        if o is None or n is None:
            print(f"{key:24s} ONLY ON ONE SIDE")
            moved += 1
            continue
        games = sum(a != b for a, b in zip(o["hashes"], n["hashes"]))
        keys = sorted(k for k in set(o["sums"]) | set(n["sums"])
                      if o["sums"].get(k) != n["sums"].get(k))
        if not games and not keys:
            print(f"{key:24s} IDENTICAL ({len(o['hashes'])} games)")
            continue
        moved += 1
        print(f"{key:24s} MOVED: {games} of {len(o['hashes'])} games")
        for k in keys:
            print(f"    {k}: {o['sums'].get(k)} -> {n['sums'].get(k)}")
    print("ALL IDENTICAL" if not moved else f"{moved} deck/list pairs MOVED")
    return 1 if moved else 0


def main(argv) -> int:
    args = [a for a in argv if not a.startswith("--")]
    opts = dict(a[2:].split("=", 1) if "=" in a else (a[2:], "")
                for a in argv if a.startswith("--"))
    if "diff" in opts:
        old, new = (json.load(open(p)) for p in args[:2])
        return diff(old, new, opts.get("old-at"))
    cfg = {}
    for kv in filter(None, opts.get("cfg", "").split(",")):
        k, v = kv.split("=", 1)
        cfg[k] = json.loads(v) if v not in ("True", "False") else v == "True"
    out = measure(int(opts.get("n", 1000)), cfg, "no-module" not in opts)
    path = opts.get("out", "refactor_check.json")
    with open(path, "w") as f:
        json.dump(out, f)
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
