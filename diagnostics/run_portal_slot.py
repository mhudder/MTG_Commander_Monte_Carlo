#!/usr/bin/env python3
"""Coercive Portal's slot in tivit: three candidates, one slot (§0z381; the
owner, 2026-12-25).

    python -m diagnostics.run_portal_slot 15000 OUTDIR
    python -m diagnostics.run_portal_slot --report OUTDIR [--out=PATH]

BASE is `build_pending("tivit")` with Portal in its slot (the ledger has staged
Tataru Taru there since); each ARM is that list with the card in
Portal's exact position. Seeds 5000.., T20 with T10 read off the same game, so
arm minus base is the real swap and arm minus arm is the head-to-head between
two candidates for one slot (§0e). "declined" is Tataru Taru with
`tataru_offer_taken` off: the opponent refuses the card she offers.

A chunk is saved as it finishes and skipped if it is there, so a run cut short
resumes; OUTDIR is one engine's. Every job has a timeout (§0z37).
"""
import os
import sys
from multiprocessing import Pool

import numpy as np

CUT = "Coercive Portal"
CARDS = {"Tataru": "Tataru Taru", "Stridehangar": "Stridehangar Automaton",
         "Fantastic": "Mister Fantastic, Reed Richards"}
ARMS = ("base", *CARDS, "declined")
COLS = ("won10", "won", "damage", "cast_test_card", "artifacts_made",
        "treasures_made", "cards_drawn", "extra_turns", "tataru_enters",
        "tataru_treasures", "stridehangar_thopters", "sieve_thopters",
        "fantastic_draws")
OWN = COLS[8:]
CHUNK, SEED0, TIMEOUT = 625, 5000, 1800


def build(arm):
    from edhmc.decks import tivit_v1
    from edhmc.experiment import _swap_many
    from edhmc.ledger.tivit import CATALOG
    from edhmc.pending import build_pending
    deck, cmd = build_pending("tivit")
    if CUT not in {c.name for c in deck}:                # staged since
        deck = _swap_many(deck, ["Tataru Taru"], [next(
            c for c in tivit_v1.build()[0] if c.name == CUT)])
    if arm != "base":
        card = CATALOG[1][CARDS["Tataru" if arm == "declined" else arm]]
        deck = _swap_many(deck, [CUT], [card])
    return list(deck), cmd


def job(task):
    outdir, arm, lo, hi = task
    path = os.path.join(outdir, f"{arm}_{lo}_{hi}.npy")
    if os.path.exists(path):
        return
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.tivit import simulate
    deck, cmd = build(arm)
    name = CUT if arm == "base" else CARDS["Tataru" if arm == "declined"
                                           else arm]
    cfg = dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
               watch=frozenset({name}), tataru_offer_taken=arm != "declined")
    rows = []
    for s in range(lo, hi):
        r = simulate(deck, cmd, cfg, s)
        rows.append([float(r["at_rounds"][10]["won"])]
                    + [float(r.get(k, 0)) for k in COLS[1:]])
    np.save(path + ".tmp.npy", np.array(rows))
    os.replace(path + ".tmp.npy", path)


def load(outdir, arm):
    got = sorted((int(f.split("_")[1]), f) for f in os.listdir(outdir)
                 if f.startswith(arm + "_") and not f.endswith(".tmp.npy"))
    return np.concatenate([np.load(os.path.join(outdir, f)) for _lo, f in got])


def cell(d):
    half = 1.96 * d.std(ddof=1) / np.sqrt(len(d))
    return f"{d.mean():+.4f} +-{half:.4f}{'*' if abs(d.mean()) > half else ' '}"


def report(outdir):
    x = {a: load(outdir, a) for a in ARMS}
    n = {len(v) for v in x.values()}
    assert len(n) == 1, f"arms of different lengths: {n}"
    col = {k: i for i, k in enumerate(COLS)}

    def line(label, a, b):
        d = x[a] - x[b]
        return (f"  {label:<34} T10 {cell(d[:, 0])}  T20 {cell(d[:, 1])}  "
                f"dmg {cell(d[:, 2])}")
    out = [f"tivit, {CUT}'s slot. N={n.pop():,} paired, seeds {SEED0}.., "
           f"base = build_pending('tivit'), T20 with T10 read off it.",
           f"Python {sys.version.split()[0]}. * = the 95% CI excludes zero.",
           f"base win rate: T10 {x['base'][:, 0].mean():.4f}, "
           f"T20 {x['base'][:, 1].mean():.4f}", "", "THE REAL SWAPS"]
    out += [line(f"-Portal +{CARDS[a]}", a, "base") for a in CARDS]
    out += [line("-Portal +Tataru, offer declined", "declined", "base"), "",
            "HEAD TO HEAD, same slot (positive = the first is better)"]
    out += [line(f"{a} minus {b}", a, b) for a, b in (
        ("Tataru", "Stridehangar"), ("Tataru", "Fantastic"),
        ("Stridehangar", "Fantastic"), ("declined", "Stridehangar"),
        ("declined", "Fantastic"))]
    out += ["", "COUNTERS, means a game (cast = share of games it was cast in)"]
    for a in ARMS:
        own = "  ".join(f"{k} {x[a][:, col[k]].mean():.3f}" for k in OWN
                        if x[a][:, col[k]].any())
        out.append(f"  {a:<13} cast {x[a][:, 3].mean():.3f}  "
                   + "  ".join(f"{k} {x[a][:, col[k]].mean():.2f}"
                               for k in COLS[4:8]) + ("  | " + own if own else ""))
    return "\n".join(out) + "\n"


def main():
    if sys.argv[1] == "--report":
        text = report(sys.argv[2])
        print(text, end="")
        for a in sys.argv[3:]:
            if a.startswith("--out="):
                open(a[6:], "w", encoding="utf-8").write(text)
        return
    n, outdir = int(sys.argv[1]), sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    tasks = [(outdir, a, lo, min(lo + CHUNK, SEED0 + n))
             for lo in range(SEED0, SEED0 + n, CHUNK) for a in ARMS]
    with Pool(4) as p:
        jobs = [p.apply_async(job, (t,)) for t in tasks]
        for j in jobs:
            j.get(timeout=TIMEOUT)
    print(report(outdir), end="")


if __name__ == "__main__":
    main()
