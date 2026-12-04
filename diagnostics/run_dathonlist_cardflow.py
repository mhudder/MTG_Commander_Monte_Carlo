#!/usr/bin/env python3
"""Cards against mana in the owner's Dathon list (§0z300): why a draw
engine's ablation row is negative in a list that needs its cards.

    python -m diagnostics.run_dathonlist_cardflow [--n=1000] [--seed0=5000]
                                                  [--out=PATH]

The owner, 2026-12-04: "why these cards that are required to draw the
cards that actually win the game are ranked so negatively still?" Per
game, under the default pilot: cards drawn, spells cast (`on_cast`), mana
spent, the cards discarded to hand size at cleanup (514.1,
`engine._discard_to_hand_size`) and the turns with a discard, the
nonland cards in hand at the end of your turn, and the mana value left
uncast in hand at each turn's end (`stranded_mv`, per turn).
"""
import sys
from multiprocessing import Pool

import numpy as np


def _job(args):
    lo, hi = args
    import edhmc.engine as EN
    import edhmc.saga as SA
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    deck, cmd = build_pending("dathonlist")
    tally = {"casts": 0, "discards": 0, "discard_turns": 0}
    hands = []
    real_cast, real_discard = SA.SagaGame.on_cast, EN._discard_to_hand_size
    real_turn = SA.take_turn

    def on_cast(g, card):
        tally["casts"] += 1
        return real_cast(g, card)

    def discard(g, pick=None, after=None):
        n = real_discard(g, pick, after)
        tally["discards"] += n
        tally["discard_turns"] += n > 0
        return n

    def take_turn(g):
        real_turn(g)
        hands.append(sum(1 for c in g.hand if not c.is_land))
    SA.SagaGame.on_cast, EN._discard_to_hand_size = on_cast, discard
    SA.take_turn = take_turn
    rows = []
    for s in range(lo, hi):
        before = dict(tally)
        r = SA.simulate(deck, cmd, dict(DEFAULT_CFG, turns=20,
                                        watch=frozenset()), s)
        rows.append((r["won"], r["cards_drawn"],
                     tally["casts"] - before["casts"], r["mana_spent"],
                     tally["discards"] - before["discards"],
                     tally["discard_turns"] - before["discard_turns"],
                     r["stranded_mv"] / max(1, r["turns_played"]),
                     r["turns_played"]))
    return rows, hands


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 1000))
    seed0 = int(opts.get("--seed0", 5000))
    bounds = np.linspace(seed0, seed0 + n, 9).astype(int)
    rows, hands = [], []
    with Pool(4) as pool:
        for r, h in pool.map(_job, list(zip(bounds[:-1], bounds[1:]))):
            rows += r
            hands += h
    a = np.array(rows, float).mean(0)
    text = "\n".join([
        f"Cards against mana in the owner's Dathon list (§0z300), {n} games, "
        f"seeds {seed0}..{seed0 + n - 1}, the default pilot",
        f"   won {a[0]:.3f}, turns played {a[7]:.1f}",
        f"   cards drawn {a[1]:.1f} (plus the opening seven), spells cast "
        f"{a[2]:.1f}, mana spent {a[3]:.1f}",
        f"   discarded to hand size at cleanup {a[4]:.2f} a game, on "
        f"{a[5]:.2f} turns",
        f"   nonland cards in hand at the end of your turn: mean "
        f"{np.mean(hands):.1f}, median {np.median(hands):.0f}, p90 "
        f"{np.percentile(hands, 90):.0f}",
        f"   mana value uncast in hand at a turn's end {a[6]:.1f}"])
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
