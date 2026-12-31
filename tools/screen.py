#!/usr/bin/env python3
"""Hundreds of new cards tried in a deck without writing code for any (§0z389).

    python -m tools.screen karlov                      # the whole funnel
    python -m tools.screen karlov --pool=60 --n=300 --top=8 --n2=1200
    python -m tools.screen karlov --list               # the pool alone, no games
    python -m tools.screen karlov --cards "Ocelot Pride" "Crested Sunmare"
    python -m tools.screen karlov --pool=600           # wide: hours; goes on
    python -m tools.screen --report                    # what is on disk

THE FUNNEL, for one deck:
  1  `card_db.for_deck`: legal, castable, not in the list, `--max` dollars,
     never named in this repo (`--known` lets those in), and at least half its
     text read by `tools.screen_read`. First the cards this commander's EDHREC
     decks play, then by EDHREC rank, to `--pool`.
  2  each takes ONE weak slot (`CUT`) of the deck as it stands, on the same
     `--n` games.
  3  the best `--top` again on `--n2` games nobody picked them on (§0z170).

TWO TO FIVE TIMES FEWER GAMES. A card in a slot changes nothing until it is
seen, so only seeds whose shuffle puts that slot in the opening hand or the
next cards, `DEPTH` deep in all, are played: one in five for karlov, one in two
for a deck that draws half its library. The win-rate difference
printed is over ALL games, the played ones' mean times their share of the
seeds; what a card does drawn later than that is left out, a floor.

WHAT A ROW IS. A reason to read the card and run the add-card procedure, never
a swap: the text is read by machine, `read` says how much of it, and the
casting priority is one number for every card (`PRIORITY`). `tests/test_screen`
pins the reading; §0z389 has how its rows compare with hand-written ones.

A run is saved to `results/screen/<deck>.json` after each stage and a finished
stage is not played again; `--fresh` starts over.
"""
import argparse
import hashlib
import json
import multiprocessing as mp
import os
import signal
import sys
import time

from edhmc.engine import BaseGame
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tools import card_db as DB
from tools import screen_play as P
from tools import screen_read as R

OUT = "results/screen"
# How deep the median game of each deck looks into its library, T20.
DEPTH = {"azusa": 36, "dathonlist": 50, "house": 21, "karlov": 19,
         "lorehold": 44, "rendmaw": 21, "shilgengar": 21, "tivit": 24}
PRIORITY = 0.65        # the quantile of the deck's own nonland priorities
LIMIT = 45             # seconds for one game; its seed leaves every arm
SEED1, SEED2 = 1_200_000, 1_600_000
# A weak card whose row is evidence, never one the model cannot see (§0z36).
# In the list as staged, or there is no slot (`tests.test_screen` K).
CUT = {"house": "Black Market Connections",
       "tivit": "Alela, Artful Provocateur",
       "karlov": "Mother of Runes", "lorehold": "Increasing Devotion",
       "azusa": "Exploration", "dathonlist": "Eidolon of Blossoms",
       "shilgengar": "Voldaren Bloodcaster // Bloodbat Summoner", "rendmaw": "Midnight Reaper"}


# ---- the pool --------------------------------------------------------------

PLAIN = {"haste", "flash", "defender"}           # a body's, not a text's


def pool(deck, size, dollars, known) -> list:
    """[Proto], best known to this commander's players first."""
    rows = [r for r in DB.for_deck(deck)
            if not {"Land", "Planeswalker", "Battle", "Conspiracy"} & set(
                r["type"].split(" // ")[0].split("\u2014")[0].split())
            and (r["usd"] is not None and r["usd"] <= dollars)]
    if not known:
        from tools.card_known import index
        old = index()[0]
        rows = [r for r in rows if r["name"] not in old
                and r["name"].split(" // ")[0] not in old]
    rows.sort(key=lambda r: DB.played(r, deck))
    out = []
    for r in rows:
        p = R.read(r["name"])
        says = {k for s in p.specs.values() for k in s} - PLAIN
        if p.share >= 0.5 and (p.on or says or "mana_ability" in p.fields):
            out.append(p)
            if len(out) == size:
                break
    return out


# ---- the games -------------------------------------------------------------

W = {}
BATCH = 40                                       # cards between two saves


class Peek(BaseException):
    pass


class TooLong(BaseException):
    pass


def _late(*_):
    raise TooLong


def init(deck, names):
    m, _cls = P.install(deck)
    cards, cmd = build_pending(deck)
    prios = sorted(c.priority for c in cards if not c.is_land)
    at = next(i for i, c in enumerate(cards) if c.name == CUT[deck])
    arms = [(None, {}, cards)]
    for n in names:
        p = R.read(n)
        c = p.card(prios[int(PRIORITY * len(prios))] + 1e-3)
        arms.append((c, p.handlers(), cards[:at] + [c] + cards[at + 1:]))
    W.update(sim=m.simulate, cmd=cmd, arms=arms, slot=cards[at], peek=False,
             depth=DEPTH[deck])
    opening = BaseGame.opening_hand

    def looked(g):
        opening(g)
        if W["peek"]:
            W["seen"] = any(c is W["slot"] for c in g.hand) or any(
                c is W["slot"] for c in g.library[7 - W["depth"]:])
            raise Peek
    if not getattr(BaseGame, "_peeked", False):
        BaseGame._peeked = True
        BaseGame.opening_hand = looked
    signal.signal(signal.SIGALRM, _late)


def play(k, seed) -> tuple:
    """(won, damage, times a text did something: this card's, or a keyword of
    any card's, which `job` takes the deck's own from) of arm `k`."""
    card, on, cards = W["arms"][k]
    P.Cur.card, P.Cur.on, P.Cur.fires = card, on, 0
    P.Cur.name = card.name if card else ""
    cfg = dict(DEFAULT_CFG, turns=20)
    r = W["sim"](list(cards), W["cmd"], cfg, seed)
    said = sum(v for k, v in r.items() if k.startswith("kw_"))
    return float(r["won"]), float(r["damage"]), P.Cur.fires + said


def seen_early(seed) -> bool:
    W["peek"] = True
    try:
        play(0, seed)
    except Peek:
        pass
    finally:
        W["peek"] = False
    return W["seen"]


def scan(seeds) -> list:
    return [s for s in seeds if seen_early(s)]


def job(seed):
    """Each arm's row of this game, or None if one of them ran too long. An
    arm whose card broke the game is the error's last line."""
    row = []
    try:
        for k in range(len(W["arms"])):
            signal.alarm(LIMIT)
            try:
                row.append(play(k, seed))
            except Exception as e:                # noqa: BLE001 -- told below
                if not k:                         # the deck itself: a real bug
                    raise
                row.append(f"{type(e).__name__}: {e} (seed {seed})")
    except TooLong:
        return None
    finally:
        signal.alarm(0)
    own = row[0][2]                    # the list's own keywords, §0z393
    return [r if isinstance(r, str) else (r[0], r[1], max(0.0, r[2] - own))
            for r in row]


def games(deck, names, n, seed0, jobs) -> tuple:
    """`n` games of every arm: ({card: [[dwin, ddamage, fires], ...]}, the
    deck's own win rate in them, their share of the seeds). A card that broke
    a game has the error in place of its rows: one bad reading does not end
    a search of hours."""
    with mp.Pool(jobs, init, (deck, names)) as workers:
        seeds, at = [], seed0
        while len(seeds) < n:
            parts = [range(at + k * 50, at + k * 50 + 50)
                     for k in range(4 * jobs)]
            seeds += [s for part in workers.map(scan, parts) for s in part]
            at += 200 * jobs
        share = len(seeds) / (at - seed0)
        rows = workers.map(job, seeds[:n], chunksize=4)
    if len(rows) != n:
        raise SystemExit(f"{deck}: {len(rows)} games of {n} (§0z370)")
    late = sum(r is None for r in rows)
    if late:
        print(f"  {late} game(s) ran past {LIMIT}s and left every arm")
    rows = [r for r in rows if r is not None]
    out = {}
    for k, name in enumerate(names, 1):
        bad = next((r[k] for r in rows if isinstance(r[k], str)), None)
        if bad:
            print(f"  {name}: left out, {bad}", flush=True)
        out[name] = bad or [[r[k][0] - r[0][0], r[k][1] - r[0][1], r[k][2]]
                            for r in rows]
    return (out,
            sum(r[0][0] for r in rows) / len(rows), share)


def tally(rows, share) -> dict:
    """The row of one card, over all games: `share` of them were played."""
    n = len(rows)

    def of(k):
        x = [r[k] for r in rows]
        m = sum(x) / n
        return m, 1.96 * (sum((a - m) ** 2 for a in x) / n / max(1, n - 1)) \
            ** 0.5
    (w, wb), (d, db), (f, _) = of(0), of(1), of(2)
    return dict(win=round(w * share, 5), bar=round(wb * share, 5),
                dmg=round(d * share, 3), dbar=round(db * share, 3),
                fires=round(f, 3), n=n)


# ---- the funnel ------------------------------------------------------------

def path(deck) -> str:
    return os.path.join(OUT, f"{deck}.json")


def stage(deck, key, names, n, seed0, jobs, saved) -> dict:
    """The stage's rows of `names`: read back, and the rest played, `BATCH` at
    a time and saved after each, so a wide pool can be stopped and gone on
    with. Every batch plays the same seeds. Rows of another list, slot or `n`
    are not mixed in: the stage starts again."""
    want = dict(n=n, seed0=seed0, cut=CUT[deck], depth=DEPTH[deck],
                list=list_id(deck))
    s = saved.get(key)
    if not s or s["want"] != want:
        s = saved[key] = dict(want=want, rows={}, seconds=0)
    todo = [x for x in names
            if x not in s["rows"] and x not in s.get("broke", {})]
    for i in range(0, len(todo), BATCH):
        t0 = time.time()
        diffs, base, share = games(deck, todo[i:i + BATCH], n, seed0, jobs)
        s["rows"].update((x, tally(r, share)) for x, r in diffs.items()
                         if not isinstance(r, str))
        s.setdefault("broke", {}).update(
            (x, r) for x, r in diffs.items() if isinstance(r, str))
        s.update(share=round(share, 4), base=round(base, 4),
                 date=time.strftime("%Y-%m-%d"),
                 seconds=s["seconds"] + round(time.time() - t0))
        os.makedirs(OUT, exist_ok=True)
        with open(path(deck) + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(saved, fh, indent=1, sort_keys=True)
            fh.write("\n")
        os.replace(path(deck) + ".tmp", path(deck))
    return {x: s["rows"][x] for x in names if x in s["rows"]}


def list_id(deck) -> str:
    """Eight letters for the list as staged: its names and casting order."""
    from edhmc.pending import build_pending
    cards, _cmd = build_pending(deck)
    return hashlib.sha1(repr(sorted((c.name, c.priority) for c in cards))
                        .encode()).hexdigest()[:8]


def screened(name) -> list:
    """[(deck, stage's title, row, date)] of a card, wherever it was tried;
    the fresh games' row where there is one."""
    out = []
    for deck in sorted(CUT):
        if os.path.exists(path(deck)):
            with open(path(deck), encoding="utf-8") as fh:
                saved = json.load(fh)
            for key in ("second", "first"):
                r = saved.get(key, {}).get("rows", {}).get(name)
                if r:
                    out.append((deck, key, r, saved[key].get("date", "")))
                    break
    return out


def show(deck, saved, limit=None) -> str:
    out = []
    for key, title in (("first", "every card"), ("second", "the best again, "
                                                 "on fresh games")):
        s = saved.get(key)
        if not s:
            continue
        w = s["want"]
        out.append(f"{deck}, {title}: {w['n']} games a card from seed "
                   f"{w['seed0']} ({s['share']:.0%} of seeds), T20, "
                   f"{w['cut']} out; {s['seconds']}s")
        out.append(f"  {'card':36} {'win':>8} {'bar':>8} {'damage':>8} "
                   f"{'bar':>6} {'fires':>6} {'read':>5} {'$':>6} {'played':>6}")
        ranked = sorted(s["rows"].items(), key=lambda kv: -kv[1]["win"])
        for name, r in ranked[:limit]:
            row = DB.find(name)
            pop = (row.get("pop") or {}).get(deck)
            out.append(
                f"  {name[:36]:36} {r['win']:+8.4f} {r['bar']:8.4f} "
                f"{r['dmg']:+8.2f} {r['dbar']:6.2f} {r['fires']:6.2f} "
                f"{R.read(name).share:5.0%} {row['usd'] or 0:6.2f} "
                f"{f'{pop[2]:.0%}' if pop else '-':>6}")
    return "\n".join(out)


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("deck", nargs="?", choices=sorted(CUT))
    a.add_argument("--pool", type=int, default=100)
    a.add_argument("--n", type=int, default=500)
    a.add_argument("--top", type=int, default=10)
    a.add_argument("--n2", type=int, default=2500)
    a.add_argument("--max", type=float, default=15.0)
    a.add_argument("--known", action="store_true")
    a.add_argument("--cards", nargs="+")
    a.add_argument("--again", action="store_true",
                   help="play these cards again: their reading changed")
    a.add_argument("--list", action="store_true")
    a.add_argument("--report", action="store_true")
    a.add_argument("--fresh", action="store_true")
    a.add_argument("-j", type=int, default=4)
    a = a.parse_args()
    if a.report or not a.deck:
        for deck in [a.deck] if a.deck else sorted(CUT):
            if os.path.exists(path(deck)):
                with open(path(deck), encoding="utf-8") as fh:
                    print(show(deck, json.load(fh)), "\n")
        return 0
    names = a.cards or [p.name for p in pool(a.deck, a.pool, a.max, a.known)]
    if a.list:
        for n in names:
            print(f"{R.read(n).share:5.0%}  {n}")
        return 0
    saved = {}
    if os.path.exists(path(a.deck)) and not a.fresh:
        with open(path(a.deck), encoding="utf-8") as fh:
            saved = json.load(fh)
    if a.again:                     # their reading changed: rows and errors go
        for s in saved.values():
            for part in ("rows", "broke"):
                for x in names:
                    s.get(part, {}).pop(x, None)
    first = stage(a.deck, "first", names, a.n, SEED1, a.j, saved)
    if a.top:
        best = sorted(first, key=lambda n: -first[n]["win"])[:a.top]
        stage(a.deck, "second", best, a.n2, SEED2, a.j, saved)
    print(show(a.deck, saved))
    return 0


if __name__ == "__main__":
    sys.exit(main())
