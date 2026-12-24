#!/usr/bin/env python3
"""How and when an opponent's cards win the game (§0z374).

    python -m diagnostics.run_pod_wins 200 485000      # games a deck, first seed

Every active deck's `build_pending()` list, to turn 20, with `pod_card_kills`
on. By bracket: the share of opponents that ever put a combo or a winning card
together, on what turn, and what stopped the others; then the losses by route,
and the combinations played most.
"""
import collections
import sys
from multiprocessing import Pool

import edhmc.opponents as OPP
import edhmc.pod_wins as W
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import ACTIVE, DECKS

ROUTES = {0: "turn 20", 1: "combat", 2: "an all-out attack", 3: "decked", 4: "your own life",
          5: "commander damage", 6: "poison", 7: "a combo", 8: "a card"}
LOG = []


def _init():
    combo, lose = W.assemble, W.you_lose

    def assemble(g, o, c, todo):
        at = OPP.pod_turn(g)
        did = combo(g, o, c, todo)
        LOG.append((g.opponents.index(o), "combo" if did else "stopped", at, str(c)))
        return did

    def you_lose(g, o, route=7):
        if route == 8:
            LOG.append((g.opponents.index(o), "card", OPP.pod_turn(g), str(o.deck.head)))
        return lose(g, o, route)
    W.assemble, W.you_lose = assemble, you_lose


def job(task):
    deck, seed = task
    cards, cmd = build_pending(deck)
    LOG.clear()
    seen = []
    real = OPP.before_your_first_turn

    def keep(g):
        seen.append([o.bracket for o in g.opponents])
        return real(g)
    OPP.before_your_first_turn = keep
    try:
        m = DECKS[deck].sim(cards, cmd, dict(DEFAULT_CFG, turns=20,
                                             watch=frozenset()), seed)
    finally:
        OPP.before_your_first_turn = real
    return (deck, list(LOG), seen[0] if seen else [], m["won"],
            int(m.get("loss_route", 0)), int(m["turns_played"]))


def main():
    n, base = int(sys.argv[1]), int(sys.argv[2])
    with Pool(4, _init) as pool:
        got = pool.map(job, [(d, s) for d in ACTIVE
                             for s in range(base, base + n)], chunksize=10)
    print(f"{n} games a deck, seeds {base}-{base + n - 1}")
    for b in (2, 3, 4):
        seats = sum(br.count(b) for _d, _l, br, *_ in got)
        first, stops = [], 0
        for _d, log, br, *_ in got:
            for i in range(len(br)):
                if br[i] != b:
                    continue
                own = [x for x in log if x[0] == i]
                stops += sum(x[1] == "stopped" for x in own)
                at = [x[2] for x in own if x[1] != "stopped"]
                if at:
                    first.append(min(at))
        first.sort()
        k = len(first)
        print(f"  bracket {b}: {seats} opponents, {k} ({k / seats:.1%}) won "
              f"with cards, turns {first[k // 10]}/{first[k // 2]}/"
              f"{first[k * 9 // 10]} (10th/median/90th), {stops} stopped")
    lost = [x for x in got if not x[3]]
    print(f"  you won {1 - len(lost) / len(got):.3f}; the losses:")
    for r, c in collections.Counter(x[4] for x in lost).most_common():
        at = sorted(x[5] for x in lost if x[4] == r)
        print(f"    {ROUTES.get(r, str(r)):18s} {c / len(lost):6.1%}  "
              f"median turn {at[len(at) // 2]}")
    names = collections.Counter(x[3] for _d, log, *_ in got for x in log
                                if x[1] == "combo")
    for c, k in names.most_common(12):
        print(f"    {k:4d}  {c}")


if __name__ == "__main__":
    main()
