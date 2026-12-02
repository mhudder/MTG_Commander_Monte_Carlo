#!/usr/bin/env python3
"""The Saga commanders, head to head on one draft list (§0z286).

    python -m diagnostics.run_saga_commanders [--n=15000] [--seed0=5000]
                                              [--out=PATH] [--cfg=k=v,...]

Every commander in `decks/saga_v1.LEGAL_UNDER` plays the SAME seeds: the
same shuffle (the 99 differ only in the commander's own six lands, Arcane
Signet and Command Tower, at the same positions -- `saga_v1.build`) and the
same pod. A row is a PAIRED difference, A minus B, so it is one comparison
measured once, not two rows against a common baseline (§0e). T20, with T10
read off the same game (§0z93).

DATHON (§0z287) plays his own list, `decks/dathon_v1.py`, on the same seeds:
50 of its 99 slots hold the green-white draft's card, the rest its swaps.
His rows are DECK AGAINST DECK -- the commander and 49 cards -- and are
labelled so.

THE OWNER'S DATHON LIST (§0z290), `decks/dathonlist_v1.py`, is a fifth
arm on the same seeds, labelled "DathonL": deck against deck again, and
against the draft above it is the owner's 99 against the simulator's.

WHAT THIS IS NOT. It is not the owner's list, and it is a draft engine:
`edhmc/saga.py`'s docstring says what is a policy and what is blind. A
commander whose deck would use colours this 99 does not (Narci's black,
Sigurd's red) is UNDERSOLD. The winner of three arms is graded by the seeds
that picked it: re-run with `--seed0` on a fresh block before quoting a size
(§0z170). And a row's sign is a fact about the deck, its size a fact about the
pod's fit (§0z195).
"""
import ast
import itertools
import sys
from multiprocessing import Pool

import numpy as np

MECH = ("chapters_resolved", "final_chapters", "cards_drawn", "tokens_made",
        "combat_damage", "drain_damage", "narci_drains", "sigurd_counters",
        "garnet_rewinds", "dathon_saga_damage", "cast_proliferates",
        "final_life")


# The fifth arm's label: its commander is Dathon too (§0z290).
OWNER = "DathonL (the owner's list)"


def _play(job):
    seeds, seed0, base = job
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.decks import saga_v1 as D
    from edhmc.decks import dathon_v1 as DD
    from edhmc import saga
    from edhmc.decks import dathonlist_v1 as DL
    arms = [(cmd.name, cmd, D.build(cmd)[0]) for cmd in D.LEGAL_UNDER]
    arms.append((DD.COMMANDER.name, DD.COMMANDER, DD.build()[0]))
    arms.append((OWNER, DL.COMMANDER, DL.build()[0]))
    out = []
    for s in seeds:
        row = {}
        for label, cmd, deck in arms:
            r = saga.simulate(deck, cmd, dict(DEFAULT_CFG, turns=20,
                                              snapshot_rounds=(10,), **base),
                              seed0 + s)
            nums = {k: float(r[k]) for k in MECH}
            nums["won T10"] = float(r["at_rounds"][10]["won"])
            nums["won T20"] = float(r["won"])
            row[label] = nums
        out.append(row)
    return out


def _literal(v):
    try:
        return ast.literal_eval(v)
    except (ValueError, SyntaxError):
        return v


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    base = {}
    for kv in filter(None, opts.get("--cfg", "").split(",")):
        k, v = kv.split("=", 1)
        base[k] = _literal(v)
    out_path = opts.get("--out", "results/saga_commanders.txt")
    with Pool(4) as pool:
        chunks = [(list(range(i, n, 16)), seed0, base) for i in range(16)]
        rows = [r for part in pool.map(_play, chunks) for r in part]

    from edhmc.decks import saga_v1 as D
    from edhmc.decks import dathon_v1 as DD
    names = [c.name for c in D.LEGAL_UNDER] + [DD.COMMANDER.name, OWNER]
    short = {nm: nm.split(",")[0].split(" ")[0] for nm in names}
    py = sys.version.split()[0]
    lines = [f"Saga commanders on the draft list (saga_v1), N={n} paired, "
             f"seeds {seed0}..{seed0 + n - 1}, today's pod, python {py} / "
             f"numpy {np.__version__}" + (f", cfg {base}" if base else ""),
             "", "WIN RATE (each commander's own mean)"]
    for nm in names:
        lines.append(f"   {short[nm]:8s}  T10 {np.mean([r[nm]['won T10'] for r in rows]):.4f}"
                     f"   T20 {np.mean([r[nm]['won T20'] for r in rows]):.4f}")
    lines += ["", "PAIRED DIFFERENCES, A minus B (±1.96 SE; * outside its own "
                  "error bars)"]
    for a, b in itertools.combinations(names, 2):
        bits = []
        for k in ("won T10", "won T20"):
            dd = np.array([r[a][k] - r[b][k] for r in rows])
            hw = 1.96 * dd.std(ddof=1) / np.sqrt(n)
            star = "*" if hw > 0 and abs(dd.mean()) > hw else " "
            bits.append(f"{k} {dd.mean():+.4f} ±{hw:.4f}{star}")
        tag = ("  (deck vs deck)" if {DD.COMMANDER.name, OWNER} & {a, b}
               else "")
        lines.append(f"   {short[a]:6s} - {short[b]:6s}  " + "   ".join(bits)
                     + tag)
    lines += ["", "MECHANISM COUNTERS (mean per game, T20)"]
    lines.append("   " + " " * 22 + "".join(f"{short[nm]:>10s}" for nm in names))
    for k in MECH:
        lines.append(f"   {k:22s}" + "".join(
            f"{np.mean([r[nm][k] for r in rows]):10.2f}" for nm in names))
    text = "\n".join(lines) + "\n"
    print(text)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
