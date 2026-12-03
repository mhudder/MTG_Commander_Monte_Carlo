#!/usr/bin/env python3
"""HOW the owner's Dathon list runs out of library, turn by turn (§0z294).

    python -m diagnostics.run_dathonlist_library [--n=2000] [--seed0=5000]
                                                 [--cfg=k=v,...] [--out=PATH]

The owner, 2026-12-03: "review exactly how the deck is running out of
cards ... is there a 'critical mass' where the deck overdraws after a set
number of turns, or is this just too much card value?"

Every card that leaves the library on YOUR turn is attributed:
  * a DRAW to the card whose text drew it -- read off the call stack: the
    draw step, Sylvan Library, Dathon, each enchantress by name (the
    enchantress loop's `name`), constellation by the permanent that
    triggered (`q`), a Saga chapter by its Saga (`resolve_chapter`'s
    `perm`; "+ Weaver" when Weaver of Harmony's copy drew it), Rhystic Study
    and Mystic Remora in the upkeep, O'aka, Rydia, Wildsear's cascade;
  * the rest by the change in library size: land searches (fetchlands,
    Cultivate, Three Visits, Pia...), mill, Roku's exile, less the cards
    shuffled back (The Bath Song III, Mending III). Cascade's misses go to
    the bottom and stay in the library.
The pod's turns take nothing from your library (the draws they owe you are
taken in your upkeep).

Printed: the library by turn (the median, the 10th and 90th percentiles,
the games still running); the mean cards that left it each turn, by source;
when the decking guard first held a cast back; and DRAWS PER TURN BY THE
NUMBER OF DRAW ENGINES ON THE BATTLEFIELD at the turn's start -- the
critical-mass question.
"""
import ast
import inspect
import sys
from collections import Counter, defaultdict
from multiprocessing import Pool

import numpy as np

# Permanents whose text draws on an enchantment cast or entering, or every
# turn: the "engines" the critical-mass table counts (Dathon included).
ENGINES = ("Dathon, His Heart Open", "Enchantress's Presence",
           "Verduran Enchantress", "Argothian Enchantress",
           "Eidolon of Blossoms", "Setessan Champion", "Rhystic Study",
           "Mystic Remora", "Sylvan Library", "O'aka, Traveling Merchant")
TURNS = 15


def _label(frame, metric_lines):
    """The source of a draw, from the innermost frame that names one."""
    weaver = False
    f = frame
    while f is not None:
        name = f.f_code.co_name
        loc = f.f_locals
        if name == "weaver_copy":
            weaver = True
        if name == "resolve_chapter":
            return "chapter: " + loc["perm"].card.name + (
                " (Weaver copy)" if weaver else "")
        if name == "weaver_copy":
            return "chapter (Weaver copy): " + loc["perm"].card.name
        if name == "draw_step":
            return "draw step"
        if name == "sylvan_library":
            return "Sylvan Library"
        if name == "cascade":
            return "Wildsear's cascade (the free spell's draws)"
        if name == "on_cast":
            key = metric_lines.get(("on_cast", f.f_lineno))
            if key == "dathon_draws":
                return "Dathon"
            if "name" in loc:
                return loc["name"]
            return "on_cast: " + str(key)
        if name == "etb":
            q = loc.get("q")
            return (q.card.name + " (constellation)") if q is not None \
                else "etb"
        if name == "upkeep":
            key = metric_lines.get(("upkeep", f.f_lineno))
            return {"rhystic_draws": "Rhystic Study",
                    "remora_draws": "Mystic Remora"}.get(key, "upkeep")
        if name == "counter_removal":
            return "O'aka, Traveling Merchant"
        if name == "landfall":
            return "Rydia, Summoner of Mist"
        f = f.f_back
    return "other"


def _metric_lines(cls):
    """(method, line) of each draw call -> the counter it increments next."""
    out = {}
    for meth in ("on_cast", "upkeep"):
        lines, start = inspect.getsourcelines(getattr(cls, meth))
        for i, text in enumerate(lines):
            if "draw(" not in text:
                continue
            for nxt in lines[i:i + 4]:
                if 'self.m["' in nxt:
                    key = nxt.split('self.m["')[1].split('"]')[0]
                    out[(meth, start + i)] = key
                    break
    return out


def _job(args):
    seeds, extra = args
    import edhmc.saga as SA
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.registry import DECKS
    deck, cmd = DECKS["dathonlist"].build()
    mlines = _metric_lines(SA.SagaGame)
    real_draw = SA.SagaGame.draw
    real_turn = SA.take_turn

    def draw(g, n=1):
        before = g.m["cards_drawn"]
        real_draw(g, n)
        got = g.m["cards_drawn"] - before
        if got and g.turn >= 1 and getattr(g, "_trace", None) is not None:
            src = _label(sys._getframe(1), mlines)
            g._trace[g.turn]["draws"][src] += got

    def take_turn(g):
        t = g.turn + 1
        rec = {"lib0": len(g.library), "draws": Counter(),
               "engines": sum(1 for p in g.board
                              if p.card.name in ENGINES),
               "held0": g.m["casts_declined_decking"],
               "ench_cast": 0}
        g._trace[t] = rec
        real_turn(g)
        rec["lib1"] = len(g.library)
        rec["held"] = g.m["casts_declined_decking"] > rec["held0"]

    real_cast = SA.SagaGame.on_cast

    def on_cast(g, card):
        tr = getattr(g, "_trace", None)
        if tr is not None and g.turn in tr and "Enchantment" in card.types:
            tr[g.turn]["ench_cast"] += 1           # every enchantment cast
        return real_cast(g, card)

    SA.SagaGame.draw = draw
    SA.take_turn = take_turn
    SA.SagaGame.on_cast = on_cast
    games = []
    try:
        for s in seeds:
            g_holder = {}
            real_init = SA.SagaGame.__init__

            def init(self, *a, **k):
                real_init(self, *a, **k)
                self._trace = {}
                g_holder["g"] = self
            SA.SagaGame.__init__ = init
            try:
                r = SA.simulate(deck, cmd, dict(DEFAULT_CFG, turns=20,
                                                **extra), s)
            finally:
                SA.SagaGame.__init__ = real_init
            g = g_holder["g"]
            games.append({"trace": g._trace, "result": r["result"],
                          "loss_route": r["loss_route"],
                          "turns": r["turns_played"]})
    finally:
        SA.SagaGame.draw = real_draw
        SA.take_turn = real_turn
        SA.SagaGame.on_cast = real_cast
    return games


def _lit(v):
    try:
        return ast.literal_eval(v)
    except (ValueError, SyntaxError):
        return v


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 2000))
    seed0 = int(opts.get("--seed0", 5000))
    extra = {}
    for kv in filter(None, opts.get("--cfg", "").split(",")):
        k, v = kv.split("=", 1)
        extra[k] = _lit(v)
    seeds = list(range(seed0, seed0 + n))
    with Pool(4) as pool:
        games = [g for part in pool.map(_job, [(seeds[i::16], extra)
                                               for i in range(16)])
                 for g in part]
    L = []
    w = L.append
    w(f"How the owner's Dathon list runs out of library: {n} games, seeds "
      f"{seed0}..{seed0 + n - 1}, T20"
      + (f", cfg {extra}" if extra else ", the default pilot"))
    w(f"Library after the opening hand: 92 (99 less 7). Games end on turn "
      f"{np.mean([g['turns'] for g in games]):.1f} on average "
      f"(median {np.median([g['turns'] for g in games]):.0f}); "
      f"{np.mean([g['loss_route'] == 3 for g in games]):.1%} decked.")
    w("")
    w("THE LIBRARY AT THE END OF EACH OF YOUR TURNS (games still running)")
    w("  turn  running   median   p10   p90   left this turn (mean)   "
      "of it drawn   guard held a cast")
    for t in range(1, TURNS + 1):
        recs = [g["trace"][t] for g in games if t in g["trace"]
                and "lib1" in g["trace"][t]]
        if not recs:
            break
        lib = np.array([r["lib1"] for r in recs])
        left = np.mean([r["lib0"] - r["lib1"] for r in recs])
        drawn = np.mean([sum(r["draws"].values()) for r in recs])
        held = np.mean([r["held"] for r in recs])
        w(f"  {t:4d}  {len(recs):7d}   {np.median(lib):6.0f}   "
          f"{np.percentile(lib, 10):3.0f}   {np.percentile(lib, 90):3.0f}   "
          f"{left:20.2f}   {drawn:11.2f}   {held:15.1%}")
    w("")
    # Sources, by turn bands.
    bands = ((1, 3), (4, 6), (7, 9), (10, 12), (13, 15))
    srcs = Counter()
    for g in games:
        for t, r in g["trace"].items():
            srcs.update(r["draws"])
    top = [s for s, _ in srcs.most_common()]
    w("CARDS DRAWN A TURN, BY SOURCE (mean over the games still running in "
      "each band)")
    w("  " + f"{'source':48s}" + "".join(f"  T{a}-{b:<3d}" for a, b in bands)
      + "   all turns")
    for s in top:
        cells = []
        for a, b in bands:
            recs = [g["trace"][t] for g in games for t in range(a, b + 1)
                    if t in g["trace"] and "lib1" in g["trace"][t]]
            cells.append(np.mean([r["draws"].get(s, 0) for r in recs])
                         if recs else 0.0)
        tot = sum(sum(r["draws"].get(s, 0) for r in g["trace"].values())
                  for g in games) / len(games)
        w("  " + f"{s[:48]:48s}" + "".join(f"  {c:7.2f}" for c in cells)
          + f"   {tot:6.2f}/game")
    other = []
    for a, b in bands:
        recs = [g["trace"][t] for g in games for t in range(a, b + 1)
                if t in g["trace"] and "lib1" in g["trace"][t]]
        other.append(np.mean([r["lib0"] - r["lib1"] - sum(r["draws"].values())
                              for r in recs]) if recs else 0.0)
    w("  " + f"{'NOT A DRAW: searches, mill, exile, less shuffles':48s}"
      + "".join(f"  {c:7.2f}" for c in other))
    w("")
    w("DRAWS A TURN BY DRAW ENGINES ON THE BATTLEFIELD AT THE TURN'S START")
    w("  (Dathon, the five enchantress/constellation cards, Rhystic Study, "
      "Mystic Remora, Sylvan Library, O'aka)")
    w("  engines   turns   draws/turn   enchantments cast/turn   "
      "draws per enchantment cast")
    by = defaultdict(list)
    for g in games:
        for t, r in g["trace"].items():
            if "lib1" in r:
                by[min(r["engines"], 7)].append(r)
    for k in sorted(by):
        recs = by[k]
        d = np.mean([sum(r["draws"].values()) for r in recs])
        e = np.mean([r["ench_cast"] for r in recs])
        dpe = (np.mean([sum(v for s, v in r["draws"].items()
                            if s != "draw step") for r in recs]) / e
               if e > 0 else 0.0)
        w(f"  {k if k < 7 else '7+':>7}   {len(recs):5d}   {d:10.2f}   "
          f"{e:22.2f}   {dpe:22.2f}")
    w("")
    first = [min((t for t, r in g["trace"].items() if r.get("held")),
                 default=None) for g in games]
    hit = [t for t in first if t is not None]
    w(f"THE GUARD: {len(hit) / len(games):.1%} of games hold a cast back at "
      f"least once; the first time on turn "
      f"{np.median(hit) if hit else 0:.0f} (median), "
      f"p10 {np.percentile(hit, 10) if hit else 0:.0f}, "
      f"p90 {np.percentile(hit, 90) if hit else 0:.0f}.")
    lib_at = [g["trace"][t]["lib0"] for g, t in zip(games, first)
              if t is not None]
    if lib_at:
        w(f"  The library as that turn began: median {np.median(lib_at):.0f} "
          f"cards.")
    w("")
    w("CRITICAL MASS: the first turn that BEGINS with k or more engines out, "
      "the library then, and the turns from it to the guard's first hold")
    w("  k   games reaching it   turn (median, p10-p90)   library then "
      "(median)   turns to the guard (median, of games that hold)")
    for k in (2, 3, 4):
        reach, lib, gap = [], [], []
        for g, held in zip(games, first):
            t0 = min((t for t, r in g["trace"].items()
                      if r["engines"] >= k), default=None)
            if t0 is None:
                continue
            reach.append(t0)
            lib.append(g["trace"][t0]["lib0"])
            if held is not None and held >= t0:
                gap.append(held - t0)
        if not reach:
            continue
        w(f"  {k}   {len(reach) / len(games):17.1%}   {np.median(reach):5.0f} "
          f"({np.percentile(reach, 10):.0f}-{np.percentile(reach, 90):.0f})"
          f"{'':12s}{np.median(lib):6.0f}{'':18s}"
          + (f"{np.median(gap):.0f} ({len(gap)} games)" if gap else "--"))
    text = "\n".join(L)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
