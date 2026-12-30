#!/usr/bin/env python3
"""Did each card do its job? How often every line of its text was played, over
whole games, when it could have been (§0z400).

    python -m tools.job_report azusa 400        # the suspects of one deck
    python -m tools.job_report azusa 400 --all  # every played line
    python -m tools.job_report azusa 400 --card="Idol of Oblivion"
    python -m tools.job_report --decks=karlov,tivit 300 -j 4

A card's text is marked with the line of code that plays it
(`tools.text_check`). This plays the deck's staged list and counts how often
each of those lines RAN, against the card's chances: the games it was used in
(on the battlefield, or a spell that left your hand) and the turns of yours it
was out for. Two failures show here that no test asks about:

  SILENT     the card was used and the line never ran, in any game
  RARE       it ran in under `--rare` (10%) of the games the card was used in
  NOT ITS    the line runs as often in games the card was never used in: it is
             some other card's too, so the count says nothing (read it)

`a turn` is runs for each turn of yours the card was out. A LOW NUMBER IS A
QUESTION, NOT A FAULT: Clone Legion is cast once a game, and an Idol asked once
a turn that draws 0.2 cards a game is a misplay (§0z399). Read the text, then
the line, then a game (`--seed=N` prints each run of `--card`'s lines).

WHAT IT CANNOT SEE: a line that runs and does the wrong thing, a choice made
badly but often, and a chance the pilot never had (an opponent's card nobody
played). "Left out" lines are not in it.
"""
import argparse
import os
import sys
import types
from collections import Counter, defaultdict
from multiprocessing import Pool

SEED0 = 11_000_000
CHUNK = 25
TOOL = 4                                       # a free `sys.monitoring` id


class Watch:
    """The game being played: which names were used, and which lines ran."""

    def begin(self):
        self.ran = Counter()                   # (path, line) -> times
        self.out = Counter()                   # name -> your turns it was out
        self.used = set()
        self.hand = {}
        self.at = []                           # (turn, place), for `--seed`
        self.g = None
        self.last = None

    def look(self, g):
        self.g = g
        here = {p.card.name for p in g.board}
        for p in g.board:                      # a card turned over is itself
            front = getattr(p.card, "front", None)
            if front is not None:
                here.add(front.name)
        if self.last != g.turn:
            self.last, self.seen = g.turn, set()
        for n in here - self.seen:
            self.out[n] += 1
        self.seen |= here
        self.used |= here
        now = {id(c): c.name for c in g.hand}
        lib = {id(c) for c in g.library}
        for i, n in self.hand.items():         # it left your hand: cast, or used
            if i not in now and i not in lib:
                self.used.add(n)
        self.hand = now


W = Watch()
_PLACES = {}


def _codes():
    """Every code object of the simulator that is live, nested ones too."""
    import gc
    todo = [f.__code__ for f in gc.get_objects()
            if isinstance(f, types.FunctionType)
            and os.sep + "edhmc" + os.sep in f.__code__.co_filename]
    seen = set()
    while todo:
        c = todo.pop()
        if c in seen:
            continue
        seen.add(c)
        todo += [k for k in c.co_consts if isinstance(k, types.CodeType)]
    return seen


def runs_at(path, line, codes) -> int:
    """The line a snippet's statement starts on: a snippet may sit on a
    continuation, and a LINE event fires where code does."""
    best = None
    for c in codes:
        if not c.co_filename.endswith(path):
            continue
        for *_, n in c.co_lines():
            if n and n <= line and (best is None or n > best):
                best = n
    return best if best is not None else line


def arm(places) -> None:
    """Count each of `places` {(path, line)} as it runs."""
    mon = sys.monitoring
    if mon.get_tool(TOOL) is None:
        mon.use_tool_id(TOOL, "job_report")
    codes = [c for c in _codes()
             if any(c.co_filename.endswith(p) for p, _ in places)]
    want = defaultdict(set)
    for p, n in places:
        want[p].add(n)

    def ran(code, line):
        for p in want:
            if code.co_filename.endswith(p):
                if line in want[p]:
                    W.ran[(p, line)] += 1
                    if _PLACES.get("trace") and W.g is not None:
                        W.at.append((W.g.turn, p, line))
                    return None
        return mon.DISABLE
    mon.register_callback(TOOL, mon.events.LINE, ran)
    for c in codes:
        lines = {n for *_, n in c.co_lines()}
        if any(c.co_filename.endswith(p) and lines & want[p] for p in want):
            mon.set_local_events(TOOL, c, mon.events.LINE)


def install() -> None:
    from edhmc import engine as EN
    from edhmc import opponents as OPP
    real_sba, real_pod = OPP.state_based, OPP.pod_phase

    def settled(g):
        real_sba(g)
        W.look(g)

    def pod_round(g, *a, **k):
        out = real_pod(g, *a, **k)
        W.look(g)
        return out
    OPP.state_based, OPP.pod_phase = settled, pod_round
    real_play = EN.BaseGame.play_your_turn

    def play(self, *a, **k):
        W.look(self)
        return real_play(self, *a, **k)
    EN.BaseGame.play_your_turn = play


def hear_spells(deck) -> None:
    """A spell that resolves was used, whatever zone it came from: a card
    drawn and miracled in one step was never in the hand `look` compares."""
    from edhmc.pending import engine_modules
    from edhmc.registry import DECKS
    import importlib
    DECKS[deck].sim
    engine = importlib.import_module(f"edhmc.{DECKS[deck].engine}")
    for mod in {engine, *engine_modules(engine)}:
        homes = [mod] + [v for v in vars(mod).values() if isinstance(v, type)]
        for home in homes:
            for name in ("resolve", "resolve_spell"):
                real = vars(home).get(name)
                if not isinstance(real, types.FunctionType) \
                        or getattr(real, "heard", False):
                    continue

                def heard(*a, _real=real, **k):
                    W.used.update(x.name for x in a[:3]
                                  if hasattr(x, "is_land") and hasattr(x, "name"))
                    return _real(*a, **k)
                heard.heard = True
                setattr(home, name, heard)


def played_lines(deck) -> list:
    """[(card, text, where, path, line)] of a deck's `played` marks."""
    from tools import text_check as TC
    codes, out = _codes(), []
    cards = TC.deck_cards(deck)
    for name, marks in TC.load(deck).items():
        if name not in cards:
            continue
        for m in marks:
            if m[1] == "played":
                path, line = TC.locate(m[2], m[3])
                out.append((name, m[0], m[2], path, runs_at(path, line, codes)))
    return out


def _init(trace=False):
    install()
    _PLACES["trace"] = trace


def play_seeds(job):
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, lo, hi = job
    sim = DECKS[deck].sim                      # imports the engine first
    hear_spells(deck)
    rows = played_lines(deck)
    if _PLACES.get("deck") != deck:
        if sys.monitoring.get_tool(TOOL) is not None:
            sys.monitoring.free_tool_id(TOOL)  # and every event with it
        arm({(p, n) for *_, p, n in rows})
        _PLACES["deck"] = deck
    cards, cmd = build_pending(deck)
    cfg = dict(DEFAULT_CFG, turns=20)
    stat = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    trace = []
    for s in range(lo, hi):
        W.begin()
        sim(list(cards), cmd, cfg, s)
        for i, (name, _, _, p, n) in enumerate(rows):
            st, k = stat[i], W.ran[(p, n)]
            if name in W.used:
                st[0] += 1                     # games it was used in
                st[1] += k > 0                 # ... in which the line ran
                st[2] += k                     # ... times
                st[3] += W.out[name]           # ... turns out
            else:
                st[4] += 1
                st[5] += k > 0
        trace += [(s, *a) for a in W.at]
    return deck, {i: v for i, v in stat.items()}, trace


def run(decks, n, seed0=SEED0, jobs=4) -> dict:
    """{deck: [(card, text, where, games, games it ran in, runs, turns out,
    games without the card, games it ran in without it)]}"""
    tasks = [(d, lo, min(lo + CHUNK, seed0 + n))
             for d in decks for lo in range(seed0, seed0 + n, CHUNK)]
    total = {d: defaultdict(lambda: [0] * 6) for d in decks}
    done = 0
    with Pool(jobs, _init) as p:
        for d, stat, _ in p.imap_unordered(play_seeds, tasks):
            done += 1
            for i, v in stat.items():
                total[d][i] = [a + b for a, b in zip(total[d][i], v)]
    if done != len(tasks):
        raise SystemExit(f"{len(tasks) - done} chunks never came back")
    from edhmc.registry import DECKS
    out = {}
    for d in decks:
        DECKS[d].sim
        out[d] = [(c, t, w, *total[d][i])
                  for i, (c, t, w, _, _) in enumerate(played_lines(d))]
    return out


def verdict(r, rare=0.10, few=5) -> str:
    _, _, _, games, ran_in, _, _, without, ran_without = r
    if games < few:
        return "unseen"
    if ran_in == 0:
        return "SILENT"
    if without and ran_without / without >= 0.8 * ran_in / games:
        return "NOT ITS"
    return "RARE" if ran_in / games < rare else ""


def render(rows, everything=False, card=None, rare=0.10) -> list:
    out = [f"{'':8} {'used':>5} {'ran in':>7} {'a game':>7} {'a turn':>7}  card: text"]
    for r in sorted(rows, key=lambda r: (r[4] / max(1, r[3]), r[0])):
        v = verdict(r, rare)
        if card and r[0] != card or not (everything or card or v):
            continue
        c, t, w, games, ran_in, runs, turns, *_ = r
        out.append(f"{v:8} {games:5d} {ran_in / max(1, games):7.0%} "
                   f"{runs / max(1, games):7.2f} "
                   + (f"{runs / turns:7.2f}" if turns else f"{'-':>7}")
                   + f"  {c}: {t[:90]}  [{w}]")
    return out


def main(argv=None) -> int:
    from tools.check_games import active
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("deck", nargs="?")
    ap.add_argument("n", nargs="?", type=int, default=400)
    ap.add_argument("--decks")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--card")
    ap.add_argument("--rare", type=float, default=0.10)
    ap.add_argument("--seed", type=int, help="one game: each run of --card's lines")
    ap.add_argument("--seed0", type=int, default=SEED0)
    ap.add_argument("-j", type=int, default=4)
    a = ap.parse_args(argv)
    if a.deck and a.deck.isdigit():
        a.deck, a.n = None, int(a.deck)
    decks = a.decks.split(",") if a.decks else [a.deck] if a.deck else active()
    if a.seed is not None:
        _init(trace=True)
        d, _, at = play_seeds((decks[0], a.seed, a.seed + 1))
        for c, t, w, p, n in played_lines(d):
            if not a.card or c == a.card:
                turns = [x[1] for x in at if x[2:] == (p, n)]
                print(f"{c}: {t[:70]}  [{w}]  turns {turns}")
        return 0
    for d, rows in run(decks, a.n, a.seed0, a.j).items():
        print(f"\n== {d}, {a.n} games from seed {a.seed0}")
        print("\n".join(render(rows, a.all, a.card, a.rare)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
