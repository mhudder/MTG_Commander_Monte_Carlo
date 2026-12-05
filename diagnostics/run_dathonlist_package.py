#!/usr/bin/env python3
"""The owner's Dathon list's draw engines, ablated TOGETHER (§0z293).

    python -m diagnostics.run_dathonlist_package [--n=15000] [--cfg=k=v,...]
                                                 [--out=PATH]

Leave-one-out is blind to redundancy (§0z27): five cards that each draw on
an enchantment cast are one job, and a row for each says what the OTHER
four leave of it. Here a package is blanked at once -- each card replaced by
the ablation's own blank (`ablation.blanked`'s rule: `blank_like` at the
deck's median priority) -- and played by the ablation's own game loop
(`ablation.play`), paired on the table's seeds (5000..), T20 with T10 read
off the same games. A row is the package's value: the list WITH it minus
the list without it, as the table's rows are.

THE FIRST ROW REPRODUCES THE TABLE (§0z35): Verduran Enchantress alone,
which must equal its row in `results/ablation_dathonlist.txt` to the last
digit under the default cfg. Under `--cfg` it is that cfg's single row.

THE PACKAGES:
  ENCHANTRESSES  Enchantress's Presence, Verduran, Argothian Enchantress,
                 Eidolon of Blossoms, Setessan Champion -- a card per
                 enchantment cast or entering
  DRAW ENGINES   Rhystic Study, Mystic Remora, Sylvan Library, O'aka
  BOTH           the nine

Beside each package: the SUM of its members' single rows from the table's
cache (default cfg only). A package well below that sum is redundancy the
single rows hid (§0z27); above it, the members need each other.
"""
import ast
import json
import sys
from multiprocessing import Pool

import numpy as np

ENCHANTRESSES = ("Enchantress's Presence", "Verduran Enchantress",
                 "Argothian Enchantress", "Eidolon of Blossoms",
                 "Setessan Champion")
DRAW_ENGINES = ("Rhystic Study", "Mystic Remora", "Sylvan Library",
                "O'aka, Traveling Merchant")
ARMS = {
    "Verduran Enchantress (the table's row)": ("Verduran Enchantress",),
    "ENCHANTRESSES": ENCHANTRESSES,
    "DRAW ENGINES": DRAW_ENGINES,
    "BOTH": ENCHANTRESSES + DRAW_ENGINES,
}
CHUNKS = 16
CACHE = "results/caches/ablation_cache_dathonlist_10-20_n15000_medblank.json"


def _run(n):
    import tools.ablation as AB
    return AB.parse_args(["dathonlist", str(n), "10,20"])


def _job(args):
    label, names, extra, n, lo, hi = args
    import tools.ablation as AB
    AB.DEFAULT_CFG.update(extra)          # this worker's pod and pilot
    run = _run(n)
    from edhmc.decks.dathonlist_v1 import with_remora
    deck, cmd = AB.build_pending("dathonlist")
    from edhmc.decks.dathonlist_v1 import before_swaps
    deck = before_swaps(with_remora(deck))  # the list §0z293 measured
    for name in names:
        deck = AB.blanked(run, deck, name)
    return label, lo, AB.play(run, deck, cmd, range(lo, hi))


def _lit(v):
    try:
        return ast.literal_eval(v)
    except (ValueError, SyntaxError):
        return v


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    extra = {}
    for kv in filter(None, opts.get("--cfg", "").split(",")):
        k, v = kv.split("=", 1)
        extra[k] = _lit(v)
    out_path = opts.get("--out")
    run = _run(n)
    arms = {"BASE": ()}
    arms.update(ARMS)
    bounds = np.linspace(0, n, CHUNKS + 1).astype(int)
    jobs = [(label, names, extra, n, int(lo), int(hi))
            for label, names in arms.items()
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, cols in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, cols))
    cols = {}
    for label, got in parts.items():
        got.sort(key=lambda x: x[0])
        cols[label] = {t: {m: np.concatenate([c[t][m] for _lo, c in got])
                           for m in run.metrics} for t in run.horizons}
    import tools.ablation as AB
    singles = {}
    if not extra:
        try:
            singles = json.load(open(CACHE))
        except OSError:
            pass
    lines = [f"The owner's Dathon list, packages ablated together, N={n} "
             f"paired, seeds 5000..{5000 + n - 1}, T10 and T20"
             + (f", cfg {extra}" if extra else ", default cfg"), ""]
    base = cols["BASE"]
    lines.append(f"BASELINE: won T10 {base[10]['won'].mean():.4f}, "
                 f"T20 {base[20]['won'].mean():.4f}")
    lines.append("")
    for label, names in ARMS.items():
        cell = {t: AB.paired(run, base[t], cols[label][t])
                for t in run.horizons}
        w10, c10 = cell[10]["won"]
        w20, c20 = cell[20]["won"]
        d20, dc20 = cell[20]["damage"]
        lines.append(f"{label}")
        lines.append(f"   won T10 {w10:+.4f} +-{c10:.4f}   won T20 "
                     f"{w20:+.4f} +-{c20:.4f}   damage T20 {d20:+.2f} "
                     f"+-{dc20:.2f}")
        if singles and all(nm in singles for nm in names):
            s20 = sum(singles[nm]["20"]["won"][0] for nm in names)
            lines.append(f"   the sum of its members' single rows at T20: "
                         f"{s20:+.4f}")
        lines.append("")
    text = "\n".join(lines)
    print(text)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
