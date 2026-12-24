#!/usr/bin/env python3
"""The owner's rules for the Saga lock and Weaver of Harmony (§0z297),
against the pilot as it was, on the list as it is (Llanowar Elves, §0z296).

    python -m diagnostics.run_dathonlist_lock [--n=15000] [--seed0=5000]
                                              [--out=PATH]

The owner, 2026-12-04: the counter removers "allow the sagas to go to
chapter 3, and with the chapter 3 trigger on the stack remove the lore
counter so the chapter 3 effect can keep triggering every turn without
sacrificing the saga"; Weaver should "copy the most valuable trigger that
has or will occur that turn on the basis of CMC". Each arm paired against
the default pilot (`counter_remove` "rewind", `weaver_copies` True), T20
with T10 read off the same games: the new rules, the old alternatives
("off", never copy) and the two new rules together.
"""
import sys
from multiprocessing import Pool

import numpy as np

ARMS = {
    "default": {},
    "counter_remove='lock'": {"counter_remove": "lock"},
    "counter_remove='off'": {"counter_remove": "off"},
    "weaver_copies='best'": {"weaver_copies": "best"},
    "weaver_copies='batch'": {"weaver_copies": "batch"},
    "weaver_copies=False": {"weaver_copies": False},
    "lock + best": {"counter_remove": "lock", "weaver_copies": "best"},
    "lock + never copy": {"counter_remove": "lock", "weaver_copies": False},
}
# The results' first words (`run_dathonlist_witness` sets its own).
TITLE = "The Saga lock and Weaver's best trigger (§0z297)"
# `--arms=a;b;...` runs a subset (the default arm always), and
# `--pairs=a|b;c|d` prints those arms' paired difference, row minus row,
# on the same seeds (§0e: two arms against a common reference are not
# ranked by their rows).
CHUNKS = 16


def _job(args):
    label, cfg_extra, lo, hi = args
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, cmd = build_pending("dathonlist")
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 2))
    for i, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset(), **cfg_extra), s)
        out[i] = (float(r["at_rounds"][10]["won"]), float(r["won"]))
    return label, lo, out


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    arms = dict(ARMS)
    if opts.get("--arms"):
        keep = {"default"} | set(opts["--arms"].split(";"))
        arms = {k: v for k, v in ARMS.items() if k in keep}
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    jobs = [(label, extra, int(lo), int(hi)) for label, extra in arms.items()
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base = cols["default"]
    lines = [f"{TITLE}, each arm "
             f"minus the default pilot, paired, N={n}, seeds "
             f"{seed0}..{seed0 + n - 1}, T10 off the same games",
             f"   default: won T10 {base[:, 0].mean():.4f}, "
             f"T20 {base[:, 1].mean():.4f}", ""]
    for label in arms:
        if label == "default":
            continue
        bits = []
        for j, h in ((0, "T10"), (1, "T20")):
            d = cols[label][:, j] - base[:, j]
            hw = 1.96 * d.std(ddof=1) / np.sqrt(n)
            star = "*" if hw > 0 and abs(d.mean()) > hw else " "
            bits.append(f"{h} {d.mean():+.4f} +-{hw:.4f}{star}")
        lines.append(f"   {label:24s} " + "   ".join(bits))
    pairs = [p.split("|") for p in opts.get("--pairs", "").split(";") if p]
    if pairs:
        lines += ["", "Head to head, first minus second, the same seeds:"]
    for a, b in pairs:
        bits = []
        for j, h in ((0, "T10"), (1, "T20")):
            d = cols[a][:, j] - cols[b][:, j]
            hw = 1.96 * d.std(ddof=1) / np.sqrt(n)
            star = "*" if hw > 0 and abs(d.mean()) > hw else " "
            bits.append(f"{h} {d.mean():+.4f} +-{hw:.4f}{star}")
        lines.append(f"   {a} - {b}: " + "   ".join(bits))
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
