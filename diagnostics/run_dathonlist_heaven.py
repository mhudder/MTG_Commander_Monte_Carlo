#!/usr/bin/env python3
"""Heaven Sent in the owner's Dathon list (§0z299): in each named cut's
slot, paired against the list, and the cuts against each other.

    python -m diagnostics.run_dathonlist_heaven [--n=15000] [--seed0=5000]
                                                [--cfg=k=v,...] [--out=PATH]

The owner, 2026-12-04: "Heaven Sent looks like an excellent card for this
deck and worth investigating." The cuts are the list's lowest rows with a
win signal in `results/ablation_dathonlist.txt` (§0z297's rebuild):
Enchantress's Presence, Verduran Enchantress, Sylvan Library, Argothian
Enchantress, and O'aka (the owner's next-cut candidate). The add takes
the cut's position, so common random numbers cancel the other 98 cards'
shuffle; every arm is on the same seeds, so two arms' difference is a
paired head-to-head of the two cuts (§0e). T20 with T10 read off the same
games. `--cfg` sets knobs on every arm (`return_by_row=True` before it was
the default); `--cuts=a;b` runs a subset of the cuts.

`--slot=CUT --adds=A;B;...` turns it round: ONE cut, several cards in its
slot -- Heaven Sent, `(blank)` (the ablation table's blank, median
priority) or any card the list's module defines -- to ask whether the
gain is the add's or the cut's (§0z36).

`--combos=CUT>ADD&CUT>ADD;...` runs whole multi-card swaps as arms (each
add in its cut's slot), for two swaps measured together (§0z27: two adds
can overlap).
"""
import sys
from multiprocessing import Pool

import numpy as np

CHUNKS = 16
CUTS = ("Enchantress's Presence", "Verduran Enchantress", "Sylvan Library",
        "Argothian Enchantress", "O'aka, Traveling Merchant")


def _lit(v):
    return {"True": True, "False": False}.get(v, v)


def _add_card(name, out, deck):
    from edhmc.decks import dathonlist_v1 as DL
    from edhmc.experiment import repl_priority
    from tools.ablation import blank_like
    if name == "(blank)":
        return blank_like(out, repl_priority(deck))
    for v in vars(DL).values():
        for c in (v if isinstance(v, (list, tuple)) else (v,)):
            if getattr(c, "name", None) == name:
                return c
    raise KeyError(name)


def _job(args):
    cut, extra, lo, hi = args
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    from edhmc.decks.dathonlist_v1 import before_swaps
    deck, cmd = build_pending("dathonlist")
    deck = before_swaps(deck)             # the list §0z299 measured (§0z302)
    if cut is not None:
        pairs = (cut if isinstance(cut, tuple) and isinstance(cut[0], tuple)
                 else (cut if isinstance(cut, tuple)
                       else (cut, "Heaven Sent"),))
        deck = list(deck)
        for slot, add in pairs:
            i = next(i for i, c in enumerate(deck) if c.name == slot)
            deck[i] = _add_card(add, deck[i], deck)
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 2))
    for k, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset(), **extra), s)
        out[k] = (float(r["at_rounds"][10]["won"]), float(r["won"]))
    return cut, lo, out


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
    extra = {k: _lit(v) for k, v in (kv.split("=", 1) for kv in
                                     opts.get("--cfg", "").split(",") if kv)}
    cuts = tuple(opts["--cuts"].split(";")) if opts.get("--cuts") else CUTS
    if opts.get("--slot"):
        cuts = tuple((opts["--slot"], a) for a in opts["--adds"].split(";"))
    if opts.get("--combos"):
        cuts = tuple(tuple(tuple(p.split(">")) for p in combo.split("&"))
                     for combo in opts["--combos"].split(";"))
    arms = (None,) + cuts
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    jobs = [(cut, extra, int(lo), int(hi)) for cut in arms
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for cut, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(cut, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base = cols[None]
    lines = [f"Heaven Sent in the owner's Dathon list (§0z299), paired, N={n}, "
             f"seeds {seed0}..{seed0 + n - 1}, T10 off the same games"
             + (f", cfg {extra}" if extra else "")
             + " (* = outside its 95% bar)",
             f"   the list: won T10 {base[:, 0].mean():.4f}, "
             f"T20 {base[:, 1].mean():.4f}", "",
             "the swap, minus the list:"]

    def label(c):
        if isinstance(c, tuple) and isinstance(c[0], tuple):
            return ", ".join(f"-{a} +{b}" for a, b in c)
        return (f"-{c[0]} +{c[1]}" if isinstance(c, tuple)
                else f"-{c} +Heaven Sent")
    for cut in cuts:
        lines.append(f"   {label(cut):44s} {_diff(cols[cut], base, n)}")
    lines += ["", "Swap against swap, row minus column, the same seeds:"]
    for i, a in enumerate(cuts):
        for b in cuts[i + 1:]:
            lines.append(f"   {label(a)} vs {label(b)}: "
                         f"{_diff(cols[a], cols[b], n)}")
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
