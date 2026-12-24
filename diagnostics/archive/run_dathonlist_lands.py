#!/usr/bin/env python3
"""The owner's Dathon list: three land policies (§0z301), alone and
together, each arm paired against the default pilot.

    python -m diagnostics.run_dathonlist_lands [--n=15000] [--seed0=5000]
                                               [--pilot] [--ref=ARM]
                                               [--out=PATH]

The owner, 2026-12-04: "I believe the deck should always keep at least 1
land in hand for next turn (utility or not)... it should always play
tower". Read off the games (seeds 5000..6999): the list missed its land
drop on 1.9 turns a game; on 1.0 of them a land was in hand by cleanup,
drawn in main phase 1 AFTER the land step -- the Saga engine took no late
land drop (§0z182 fixed four engines; this one came after) -- and on 0.5
the last cleanup had discarded every land in hand. The arms:

  saga_late_land       §0z182's late land drop, through this engine's
                       land step (`SagaGame.late_land`)
  cleanup_keep_lands   cleanup keeps one land (`SagaGame.cleanup_pick`)
  tower_first          Reliquary Tower is the land played, and the land
                       cleanup keeps (`play_one_land`, `land_rank`)

`--pilot` runs every arm on top of §0z293's five picks instead of the
default pilot. `--ref=ARM` also prints each arm minus ARM, paired on the
same seeds (§0e: two arms are compared to each other, never by their rows
against a common baseline). T20, with T10 read off the same games.
"""
import sys
from multiprocessing import Pool

import numpy as np

PICKS = {
    "saga_late_land": {"saga_late_land": True},
    "cleanup_keep_lands=1": {"cleanup_keep_lands": 1},
    "tower_first": {"tower_first": True},
}
ARMS = {"default": {}}
ARMS.update(PICKS)
ARMS["late + keep"] = {"saga_late_land": True, "cleanup_keep_lands": 1}
ARMS["late + tower"] = {"saga_late_land": True, "tower_first": True}
ARMS["ALL THREE"] = {k: v for d in PICKS.values() for k, v in d.items()}
# §0z293's five picks, the better pilot (`--pilot`).
FIVE = {"remora_keep": 0, "weaver_copies": False, "decking_reserve": 10,
        "library_life_floor": 99, "counter_remove": "off"}
CHUNKS = 16


def _job(args):
    label, cfg_extra, lo, hi, base = args
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, cmd = build_pending("dathonlist")
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 2))
    for i, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset(), **base, **cfg_extra), s)
        out[i] = (float(r["at_rounds"][10]["won"]), float(r["won"]))
    return label, lo, out


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    pilot = FIVE if "--pilot" in sys.argv else {}
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    jobs = [(label, extra, int(lo), int(hi), pilot) for label, extra in ARMS.items()
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base = cols["default"]
    lines = [f"The owner's Dathon list's land policies (§0z301), each arm "
             f"minus {'the five picks' if pilot else 'the default'} pilot, "
             f"paired, N={n}, seeds {seed0}..{seed0 + n - 1}, T10 off the "
             f"same games",
             f"   default: won T10 {base[:, 0].mean():.4f}, "
             f"T20 {base[:, 1].mean():.4f}", ""]
    for label in ARMS:
        if label == "default":
            continue
        bits = []
        for j, h in ((0, "T10"), (1, "T20")):
            d = cols[label][:, j] - base[:, j]
            hw = 1.96 * d.std(ddof=1) / np.sqrt(n)
            star = "*" if hw > 0 and abs(d.mean()) > hw else " "
            bits.append(f"{h} {d.mean():+.4f} +-{hw:.4f}{star}")
        lines.append(f"   {label:24s} " + "   ".join(bits))
    ref = opts.get("--ref")
    if ref:
        lines += ["", f"   each arm minus {ref!r}, paired:"]
        for label in ARMS:
            if label == ref:
                continue
            bits = []
            for j, h in ((0, "T10"), (1, "T20")):
                d = cols[label][:, j] - cols[ref][:, j]
                hw = 1.96 * d.std(ddof=1) / np.sqrt(n)
                star = "*" if hw > 0 and abs(d.mean()) > hw else " "
                bits.append(f"{h} {d.mean():+.4f} +-{hw:.4f}{star}")
            lines.append(f"   {label:24s} " + "   ".join(bits))
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
