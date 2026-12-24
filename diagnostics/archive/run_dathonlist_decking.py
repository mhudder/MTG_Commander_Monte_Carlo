#!/usr/bin/env python3
"""Are the owner's Dathon list's negative draw rows library exhaustion?
(§0z292)

    python -m diagnostics.run_dathonlist_decking [N]     # default 3000

NO LONGER RUNS: its "no decking" arm was `decking_loss=False`, a switch
Stage 3.4 removed (§0z335: a rules correction keeps no switch). Its numbers
are under §0z292. What it did, as it ran:

Each card against the ablation's own blank (`ablation.blank_like` at the
deck's median priority), paired on seeds 5000.., T20, in two pods: the
table's, and one with no decking rule (`decking_loss` and the pilot's
`cast_draw_guard` off, so nothing makes the pilot hold back). A row that
rises with the rule off owes that much of its cost to the library running
out; one that does not owes it to something else (Remora's upkeep, Sylvan
Library's life). Also printed: in the games WITH the card, how often it
decked and how often the guard held back a cast at least once.
"""
import sys
from multiprocessing import Pool
import numpy as np

CARDS = ["Mystic Remora", "Verduran Enchantress", "Enchantress's Presence",
         "Sylvan Library", "Argothian Enchantress", "Herald of the Pantheon"]
ARMS = {"table": {}, "no decking": {"decking_loss": False,
                                    "cast_draw_guard": False}}
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3000


def job(args):
    card, arm = args
    from edhmc.experiment import DEFAULT_CFG, repl_priority
    from edhmc.registry import DECKS
    from tools.ablation import blank_like
    from edhmc import saga
    from edhmc.decks.dathonlist_v1 import with_remora
    deck, cmd = DECKS["dathonlist"].build()
    from edhmc.decks.dathonlist_v1 import before_swaps
    deck = before_swaps(with_remora(deck))  # the list §0z290 measured
    out = next(c for c in deck if c.name == card)
    blank = blank_like(out, repl_priority(deck))
    d = []
    for s in range(5000, 5000 + N):
        cfg = dict(DEFAULT_CFG, turns=20, **ARMS[arm])
        a = saga.simulate(deck, cmd, cfg, s)
        b = saga.simulate([blank if c is out else c for c in deck], cmd,
                          cfg, s)
        d.append((a["won"] - b["won"], a["loss_route"] == 3,
                  a["casts_declined_decking"] > 0, len(a.get("damage_by_turn", []))))
    w = np.array([x[0] for x in d], float)
    return card, arm, w.mean(), 1.96 * w.std(ddof=1) / np.sqrt(N), \
        np.mean([x[1] for x in d]), np.mean([x[2] for x in d])


if __name__ == "__main__":
    raise SystemExit("the 'no decking' arm set `decking_loss=False`, a switch "
                     "Stage 3.4 removed (§0z335); the numbers are under §0z292")
    with Pool(4) as p:
        for card, arm, m, ci, decked, held in p.map(
                job, [(c, a) for c in CARDS for a in ARMS]):
            print(f"{card:24s} {arm:11s} win {m:+.4f} +-{ci:.4f}   "
                  f"(with the card: decked {decked:.1%}, a cast held {held:.1%})")
