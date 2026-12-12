#!/usr/bin/env python3
"""Any set of swaps in the owner's Dathon list, together and apart (§0z319).

    python -m diagnostics.run_dathonlist_swaps \\
        --arms="CUT>ADD; CUT>ADD; CUT>ADD + CUT>ADD" [--n=15000] [--seed0=5000]
        [--out=PATH] [--as-of=0z319]

`run_dathonlist_pairs` (§0z311) hard-codes its four cards, so it still
reproduces that section; this is the same measurement for any cards. Each arm
is one or more swaps joined by "+", each swap "CUT>ADD" naming a card in the
committed list (`build_pending("dathonlist")`) and a card in the ledger's
CATALOG. Every arm plays the same seeds beside the list itself, so an arm of
two swaps whose two singles are also arms is read against each of them and
against their sum (0 = the two swaps add; below 0 = they overlap, §0z27).
T20, with T10 read off the same games. `--as-of=0z319` plays the list as
§0z319 measured it, O'aka back in Geist of Saint Thalia's position
(`before_geist`, §0z320); a cut is then named against that list.
"""
import sys
from multiprocessing import Pool

import numpy as np

CHUNKS = 16


def parse(text):
    """[(label, ((cut, add), ...)), ...] from "A>B; C>D + E>F"."""
    arms = []
    for arm in [a.strip() for a in text.split(";") if a.strip()]:
        swaps = tuple(tuple(s.strip() for s in sw.split(">"))
                      for sw in arm.split("+"))
        assert all(len(s) == 2 for s in swaps), arm
        label = ", ".join(f"-{c} +{a}" for c, a in swaps)
        arms.append((label, swaps))
    return arms


def _job(args):
    label, swaps, lo, hi, as_of = args
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.ledger import dathonlist as LD
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, cmd = build_pending("dathonlist")
    deck = list(deck)
    if as_of == "0z319":
        from edhmc.decks.dathonlist_v1 import before_geist
        deck = before_geist(deck)
    for cut, add in swaps:
        i = next(i for i, c in enumerate(deck) if c.name == cut)
        deck[i] = LD.CATALOG[1][add]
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
    arms = parse(opts["--arms"])
    from edhmc.ledger import dathonlist as LD
    from edhmc.pending import build_pending
    as_of = opts.get("--as-of")
    if as_of not in (None, "0z319"):
        raise SystemExit(f"--as-of: only 0z319 is known, not {as_of}")
    base_list = build_pending("dathonlist")[0]
    if as_of == "0z319":
        from edhmc.decks.dathonlist_v1 import before_geist
        base_list = before_geist(list(base_list))
    names = {c.name for c in base_list}
    bad = [s for _l, sw in arms for s in sw
           if s[0] not in names or s[1] not in LD.CATALOG[1]]
    if bad:
        raise SystemExit(f"a cut not in the list or an add not catalogued: "
                         f"{bad}")
    arms = [("(the list)", ())] + arms
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    jobs = [(label, swaps, int(lo), int(hi), as_of) for label, swaps in arms
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base = cols["(the list)"]
    lines = [f"Swaps in the owner's Dathon list, together and apart (§0z319), "
             f"paired, N={n}, seeds {seed0}..{seed0 + n - 1}, T10 off the "
             f"same games (* = outside its 95% bar)",
             f"   the list: won T10 {base[:, 0].mean():.4f}, "
             f"T20 {base[:, 1].mean():.4f}", "", "each arm minus the list:"]
    for label, _sw in arms[1:]:
        lines.append(f"   {label:60s} {_fmt(cols[label] - base, n)}")
    single = {sw[0]: label for label, sw in arms if len(sw) == 1}
    pairs = [(label, sw) for label, sw in arms if len(sw) == 2
             and all(s in single for s in sw)]
    if pairs:
        lines += ["", "each pair against its parts:"]
    for label, (s1, s2) in pairs:
        a, b = single[s1], single[s2]
        p = cols[label]
        lines.append(f"   {label}")
        lines.append(f"      minus {a:48s} {_fmt(p - cols[a], n)}")
        lines.append(f"      minus {b:48s} {_fmt(p - cols[b], n)}")
        lines.append(f"      minus the sum of both"
                     f"{'':29s}{_fmt(p - cols[a] - cols[b] + base, n)}")
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
