#!/usr/bin/env python3
"""Catalogued candidates in one slot of the owner's Dathon list AS IT STANDS
(§0z318).

    python -m diagnostics.run_dathonlist_slot --slot=CARD --cards="A;B;C"
                                              [--n=15000] [--seed0=5000]
                                              [--out=PATH] [--as-of=0z319]

A ranking is a head-to-head (§0e): every candidate in the SAME slot of
`build_pending("dathonlist")`, on the same seeds, beside the list itself and
the table's blank in that slot (median priority, `ablation.blank_like`), so
each reads as a swap, as a card over a blank (§0z36), and against each other.
Unlike `run_dathonlist_four`, which rebuilds the list before §0z312 to
reproduce §0z304-§0z311, this plays the committed list. The candidates come
from the ledger's catalogue for the deck (`edhmc/ledger/dathonlist.py`
CATALOG), so a name that is not there fails at once. T20, with T10 read off
the same games. `--as-of=0z319` plays the list as §0z318 and §0z319 measured
it, O'aka back in Geist of Saint Thalia's position (`before_geist`, §0z320).
"""
import sys
from multiprocessing import Pool

import numpy as np

CHUNKS = 16


def _catalog():
    from edhmc.ledger import dathonlist as LD
    return LD.CATALOG[1]


def _job(args):
    label, slot, add, lo, hi, as_of = args
    from edhmc.experiment import DEFAULT_CFG, repl_priority
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    from tools.ablation import blank_like
    deck, cmd = build_pending("dathonlist")
    deck = list(deck)
    if as_of == "0z319":
        from edhmc.decks.dathonlist_v1 import before_geist
        deck = before_geist(deck)
    if slot is not None:
        i = next(i for i, c in enumerate(deck) if c.name == slot)
        deck[i] = (blank_like(deck[i], repl_priority(deck)) if add == "(blank)"
                   else _catalog()[add])
    assert len({id(c) for c in deck}) == len(deck)          # §0z112
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 2))
    for k, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset()), s)
        out[k] = (float(r["at_rounds"][10]["won"]), float(r["won"]))
    return label, lo, out


def _fmt(d, n):
    bits = []
    for j, h in ((0, "T10"), (1, "T20")):
        hw = 1.96 * d[:, j].std(ddof=1) / np.sqrt(n)
        star = "*" if hw > 0 and abs(d[:, j].mean()) > hw else " "
        bits.append(f"{h} {d[:, j].mean():+.4f} +-{hw:.4f}{star}")
    return "   ".join(bits)


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    slot = opts["--slot"]
    cards = [c for c in opts["--cards"].split(";") if c]
    missing = [c for c in cards if c not in _catalog()]
    if missing:
        raise SystemExit(f"not in the dathonlist catalogue: {missing}")
    arms = ([("(the list)", None, None), ("(blank)", slot, "(blank)")]
            + [(c, slot, c) for c in cards])
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    as_of = opts.get("--as-of")
    if as_of not in (None, "0z319"):
        raise SystemExit(f"--as-of: only 0z319 is known, not {as_of}")
    jobs = [(label, s, add, int(lo), int(hi), as_of) for label, s, add in arms
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base, blank = cols["(the list)"], cols["(blank)"]
    lines = [f"Candidates in {slot}'s slot of the owner's Dathon list as "
             f"committed (§0z318), paired, N={n}, seeds {seed0}.."
             f"{seed0 + n - 1}, T10 off the same games (* = outside its 95% "
             f"bar)",
             f"   the list: won T10 {base[:, 0].mean():.4f}, "
             f"T20 {base[:, 1].mean():.4f}", "",
             f"the swap (-{slot} +card), minus the list:"]
    for label, _s, _c in arms[1:]:
        lines.append(f"   {label:28s} {_fmt(cols[label] - base, n)}")
    lines += ["", "the card over the blank in the slot:"]
    for c in cards:
        lines.append(f"   {c:28s} {_fmt(cols[c] - blank, n)}")
    lines += ["", "card against card, row minus column, the same seeds:"]
    for i, a in enumerate(cards):
        for b in cards[i + 1:]:
            lines.append(f"   {a} vs {b}: {_fmt(cols[a] - cols[b], n)}")
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
