#!/usr/bin/env python3
"""Ramp for Mystic Remora's slot in the owner's Dathon list (§0z296).

    python -m diagnostics.run_dathonlist_ramp [--n=15000] [--seed0=5000]
                                              [--arms=A,B,...] [--out=PATH]

The owner, 2026-12-03: "I would recommend removing Mystic Remora and
bringing in some type of ramp. I'll leave the ramp card to your suggestion.
If you would like to run a couple of head-to-heads, that's fine."

Every arm plays the list with ONE card in Mystic Remora's position (the
position is what lets common random numbers cancel the other 98 cards'
shuffle), on the same seeds, T20 with T10 read off the same games:

  Remora     the list as it was (`dathonlist_v1.with_remora`; Llanowar
             Elves took Remora's position after this run): the reference
             every arm is paired against
  (blank)    the ablation table's blank (`blank_like`, median priority):
             reproduces the table's Mystic Remora row, sign flipped, so the
             tool is checked against a number it did not make (§0z35)
  a candidate in the slot (`dathonlist_v1.RAMP_CANDIDATES`)

Then every candidate against every other: one paired difference on the
same seeds, the head-to-head §0e asks for (two rows measured against a
common reference are not ranked by their rows; their per-seed difference
is the comparison).
"""
import sys
from multiprocessing import Pool

import numpy as np

CHUNKS = 16
SLOT = "Mystic Remora"


def _arms():
    from edhmc.decks import dathonlist_v1 as DL
    return {"Remora": None, "(blank)": "blank",
            **{c.name: c for c in DL.RAMP_CANDIDATES}}


def _job(args):
    label, lo, hi = args
    from edhmc.experiment import DEFAULT_CFG, repl_priority
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    from tools.ablation import blank_like
    from edhmc.decks.dathonlist_v1 import with_remora
    deck, cmd = build_pending("dathonlist")
    deck = with_remora(deck)              # the list before this swap
    card = _arms()[label]
    if card is not None:
        i = next(i for i, c in enumerate(deck) if c.name == SLOT)
        if card == "blank":
            card = blank_like(deck[i], repl_priority(deck))
        deck = list(deck)
        deck[i] = card
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 2))
    for k, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset()), s)
        out[k] = (float(r["at_rounds"][10]["won"]), float(r["won"]))
    return label, lo, out


def _diff(a, b, n):
    bits = []
    for j, h in ((0, "T10"), (1, "T20")):
        d = a[:, j] - b[:, j]
        hw = 1.96 * d.std(ddof=1) / np.sqrt(n)
        star = "*" if hw > 0 and abs(d.mean()) > hw else " "
        bits.append(f"{h} {d.mean():+.4f} +-{hw:.4f}{star}")
    return "   ".join(bits)


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    arms = list(_arms())
    if opts.get("--arms"):
        arms = ["Remora"] + [a for a in opts["--arms"].split(",")
                             if a != "Remora"]
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    jobs = [(label, int(lo), int(hi)) for label in arms
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base = cols["Remora"]
    lines = [f"Ramp for Mystic Remora's slot in the owner's Dathon list "
             f"(§0z296), paired, N={n}, seeds {seed0}..{seed0 + n - 1}, "
             f"T10 off the same games (* = outside its 95% bar)",
             f"   Remora (the list): won T10 {base[:, 0].mean():.4f}, "
             f"T20 {base[:, 1].mean():.4f}", "",
             "Each arm minus the list (Remora in the slot):"]
    for label in arms[1:]:
        lines.append(f"   {label:18s} {_diff(cols[label], base, n)}")
    cands = [a for a in arms if a not in ("Remora", "(blank)")]
    if len(cands) > 1:
        lines += ["", "Head to head, row minus column, the same seeds:"]
        for i, a in enumerate(cands):
            for b in cands[i + 1:]:
                lines.append(f"   {a} - {b}: {_diff(cols[a], cols[b], n)}")
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
