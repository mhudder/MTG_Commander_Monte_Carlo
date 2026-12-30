#!/usr/bin/env python3
"""
Leave-one-out ablation for the Lorehold deck.

For each nonland card, replace it with a neutral blank of the same mana value
and measure the paired difference. Common random numbers make a one-card
ablation measurable; the blank occupies the same library slot, so the other 98
cards are dealt identically in both branches.

    contribution = metric(with card) - metric(with blank)

Positive means the card earns its slot. Near zero means it does nothing the
model can see.

READ THE CAVEAT
---------------
The engine scripts roughly 30 of the 65 nonland cards. The rest are modelled
faithfully as a mana cost, a type line and a body, which is correct for a
creature but blind for a removal spell: Swords to Plowshares kills nothing here,
because the opponents' boards are abstracted to a blocker count.

So the output is split into THREE groups (the third added 2026-09-10):

  MODEL-EVALUATED  the engine implements the card. A low score is evidence
                   about the card.
  PARTLY MODELLED  the engine implements PART of the card, and the missing
                   part can only add. A HIGH score is evidence; A LOW SCORE IS
                   NOT. Each row prints the specific gap. Never cut on one --
                   two swaps have already been withdrawn or refused on exactly
                   this (§0z, §0z2).
  MODEL-BLIND      the engine does not implement the card at all. A low score
                   is evidence about the MODEL. Not a cut list.

Usage:  python ablation.py [deck] [n_games] [turns]

RUNTIME
-------
Three things make this fast, and NONE changes a number (§0z377).

1. THE UNTOUCHED DECK IS PLAYED ONCE A SEED, NOT ONCE A CARD. Every card's
   paired difference is `metric(real deck) - metric(deck with this slot
   blanked)`, and the first term does not depend on the card.

2. A GAME THE BLANK DOES NOT CHANGE IS NOT PLAYED AGAIN, AND ONE IT DOES IS
   PLAYED FROM WHERE IT CHANGES (`tools/replay.py`). The untouched game is
   played with every ablated card watched: until a question it asks is
   answered differently by the card and by its blank, the blanked game is the
   same game. At that point the process forks, and the child plays the blanked
   game on. A share of both kinds is played whole as well (`ABLATE_AUDIT`, one
   in 50) and must come back identical or the run stops. `ABLATE_BRANCH=0`,
   and any system with no `os.fork`, plays a changed game from its start.

3. SEEDS ARE PLAYED IN PARALLEL, in chunks of `CHUNK_GAMES`. `ABLATE_PROCS`
   sets the worker count and defaults to every core; `ABLATE_PROCS=1` plays
   them in this process, which is the one to use when debugging and which
   writes the identical cache.

A RESTART PLAYS ONLY THE CHUNKS IT LACKS (§0z280): each finished one is kept in
`<cache>.games/` until the table is complete. `ABLATE_KEEP_GAMES=0` neither
reads nor writes it.

VERIFIED OUTPUT-IDENTICAL. The check that matters is not this comment -- it is
that `ablate`, which plays every game of both decks whole, gives the same rows
to the last bit (`tests/test_ablation_skip.py`), and that a cache built from
empty is the committed one.
"""
import gc
import glob
import hashlib
import json
import os
import shutil
import sys
import textwrap
import time
import zipfile
import zlib
from dataclasses import dataclass
from multiprocessing import Pool, cpu_count

import numpy as np

# Card names carry non-ASCII (Olórin's Searing Light). On Windows a redirected
# stdout defaults to the console codepage and writes cp1252, which makes the
# saved table invalid UTF-8. Force it.
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")

from edhmc.engine import Card
from edhmc.pending import build_pending
from edhmc.registry import DECKS
from edhmc.experiment import DEFAULT_CFG, BLANK_PRIORITY, repl_priority
from tools import replay

# Derived from edhmc/registry.py (§0z32): one place names an engine and its
# metric columns, and a seventh deck cannot be simulated without a table
# definition or vice versa.
SIMS = {name: spec.sim for name, spec in DECKS.items()}


@dataclass(frozen=True)
class Run:
    """One ablation run's parameters, passed explicitly to everything.

    Until 2026-09-17 (M4 of that day's review) these were module globals
    derived from `sys.argv` AT IMPORT -- `DECK = sys.argv[1]` -- and rebound
    a second time inside `_worker_init` so a spawned worker could not measure
    a different deck than the parent asked for. Importing the module from
    anywhere else (a test of the classification checker, a re-render of a
    table from its cache, `pending.py` wanting to know whether a proposed cut
    is MODEL-BLIND) picked up whatever argv the importer had, and three docs
    described working around that. Now `main()` parses argv into one of
    these and hands it down; a worker gets the same object in its
    initializer; nothing reads argv but `parse_args`.
    """
    deck: str
    n: int
    # Report a RANGE of horizons rather than one. The cutoff turn is a free
    # parameter created by the fact that opponents have no win condition, and
    # it systematically favours slow, accumulating cards. A conclusion is only
    # trustworthy if its SIGN and RANK survive the whole range.
    horizons: tuple = (20,)   # games end on their own around T10
    # See blank_like(). True isolates a card's text from its type line.
    blank_keeps_types: bool = False
    # ONE RUN, EVERY HORIZON (§0z93): play each game to the longest horizon
    # and read the shorter ones off it (`engine.Snapshots`). Bit-identical to
    # running each horizon separately -- `tests/test_horizon_prefix.py` --
    # so it is NOT in the cache key. ABLATE_PREFIX=0 runs them separately.
    prefix: bool = True
    # PLAY ONLY WHAT THE BLANK CHANGES (`tools.replay`, §0z377). Bit-identical
    # to playing every game whole, so NOT in the cache key either.
    # ABLATE_BRANCH=0 plays a game the blank changes from its start instead of
    # from where it changes (as a system with no `os.fork` does). `audit`: one
    # in this many of the games not played, and of the games branched, is
    # played whole too and compared, every metric at every horizon; a
    # difference stops the run. 0 audits nothing.
    branch: bool = hasattr(os, "fork")
    audit: int = 50
    # ONE DECK OVER SEVERAL SESSIONS (§0z376): (k, n) measures the k-th of n
    # shares of the deck's cards (`share_of`) into a cache of its own, which
    # `cache_manifest --merge-shards` joins with the others. Every row is a
    # function of the deck, its card and the seeds, so which session measured
    # it changes no number.
    part: tuple = None

    @property
    def sim(self):
        return SIMS[self.deck]

    @property
    def metrics(self):
        return METRIC_SETS[self.deck]

    @property
    def scripted(self):
        return SCRIPTED_BY_DECK[self.deck]

    @property
    def cache(self):
        # The key MUST include every parameter that changes what a cached
        # number MEANS. It used to key on deck and horizons only, so resuming
        # a run at a different sample size silently merged two sample sizes
        # into one table; hence `_n{N}`. `_medblank` / `_deadblank` is here
        # for the same reason: the 2026-09-06 blank priority change moves
        # every number, and the pre-change files carry NEITHER suffix, so
        # they can no longer be picked up by a run that would misread them.
        #
        # The directory is part of the path and NOT part of the key:
        # `results/caches/` is where every cache has lived since the
        # 2026-09-09 reorganisation, and the name inside it is unchanged, so
        # a cache from before the move is still picked up by a run that
        # should pick it up. Moving these files was allowed to change where
        # they are and forbidden to change what they mean.
        part = "part{}of{}.".format(*self.part) if self.part else ""
        return os.path.join(
            "results", "caches",
            f"{part}ablation_cache_{self.deck}_{'-'.join(map(str, self.horizons))}"
            f"_n{self.n}"
            f"{'_sametype' if self.blank_keeps_types else ''}"
            f"{'_deadblank' if BLANK_PRIORITY == 'dead' else '_medblank'}.json")


def parse_args(argv) -> Run:
    """`deck [N [h1,h2,...]]`, plus BLANK_KEEPS_TYPES from the environment, and
    ABLATE_PART=k/n for one share of the cards."""
    part = os.environ.get("ABLATE_PART")
    if part:
        part = tuple(int(x) for x in part.split("/"))
        if len(part) != 2 or not 1 <= part[0] <= part[1]:
            raise SystemExit(f"ABLATE_PART is k/n with 1 <= k <= n, not "
                             f"{os.environ['ABLATE_PART']!r}")
    deck = argv[0] if argv else "lorehold"
    n = int(argv[1]) if len(argv) > 1 else 4000
    horizons = (tuple(int(x) for x in argv[2].split(","))
                if len(argv) > 2 else (20,))
    return Run(deck, n, horizons,
               os.environ.get("BLANK_KEEPS_TYPES", "0") == "1",
               os.environ.get("ABLATE_PREFIX", "1") == "1",
               (os.environ.get("ABLATE_BRANCH", "1") == "1"
                and hasattr(os, "fork")),
               int(os.environ.get("ABLATE_AUDIT", "50")), part or None)
METRIC_SETS = {name: spec.metrics for name, spec in DECKS.items()}

# The lists of what the engines implement, and the notes a table prints beside
# a card, are DATA in tools/card_notes.py, outside every fingerprint (§0z376).
from tools.card_notes import (                                   # noqa: E402
    BLIND_BUT_LIVE, KNOWN_BLIND, PARTLY_MODELLED, SCRIPTED_BY_DECK,
    SCRIPTED_RENDMAW, partly_for)


def blank_like(card, priority, keep_types=False):
    """A do-nothing replacement-level card of the same cost.

    `keep_types` (BLANK_KEEPS_TYPES in the environment, via `Run`) controls
    what the ablation actually measures, and for a typal-payoff commander the
    difference is large:

      True  - the blank copies the card's type line, so for Rendmaw an Artifact
              Creature blank still triggers the commander. This isolates the
              card's TEXT, with the type-line payoff cancelling out on both
              sides. Right question for "is this card's ability any good".
      False - the blank is a single-type body, so the swapped card's type line
              counts toward its score. Right question for "is this SLOT pulling
              its weight", which is the deckbuilding question.

    Default is False, because a card's type line is part of what it does.

    `priority` comes from `repl_priority()` -- read it before changing this.
    """
    if keep_types:
        types = card.types
    elif card.is_creature:
        types = frozenset({"Creature"})
    elif card.is_land:
        types = card.types
    else:
        types = frozenset({"Sorcery"})
    return Card(name="(blank)", types=types, cost=dict(card.cost),
                power=1 if card.is_creature else 0,
                toughness=1 if card.is_creature else 0,
                priority=priority)


def columns(run, deck, commander, turns, lo, hi):
    """One metric column per `run.metrics`, over seeds [lo, hi).

    The seeds are `5000 + i` and nothing else reads the RNG, so this is a pure
    function of (deck, commander, turns, lo, hi) — which is what lets the
    baseline be shared and the cards be split across processes.
    """
    cfg = dict(DEFAULT_CFG, turns=turns, watch=frozenset())
    rows = [run.sim(deck, commander, cfg, 5000 + i) for i in range(lo, hi)]
    return {m: np.array([r[m] for r in rows], float) for m in run.metrics}


def columns_all(run, deck, commander, lo, hi):
    """{horizon: columns} for every horizon in the run, over seeds [lo, hi).

    With `run.prefix` each game is played ONCE, to the longest horizon, and
    the shorter horizons are read from its snapshots (§0z93) -- the same
    numbers `columns` returns per horizon, at the cost of the longest run
    alone: a T10 game costs ~75% of a T20 one, so T10+T20 goes from ~1.75
    T20-games to 1.0.
    """
    return play(run, deck, commander, range(lo, hi))


def play(run, deck, commander, idx):
    """{horizon: columns} for the games at seeds `5000 + i`, i in `idx`, in
    that order: `columns_all` over any list of seeds."""
    if not run.prefix:
        out = {}
        for t in run.horizons:
            cfg = dict(DEFAULT_CFG, turns=t, watch=frozenset())
            rows = [_game(run, deck, commander, cfg, 5000 + i) for i in idx]
            out[t] = {m: np.array([r[m] for r in rows], float)
                      for m in run.metrics}
        return out
    rows = np.array([game_row(run, deck, commander, 5000 + i) for i in idx],
                    float).reshape(-1, len(run.horizons), len(run.metrics))
    return as_columns(run, rows)


def as_columns(run, rows) -> dict:
    """{horizon: {metric: column}} from an array of `game_row`s."""
    return {t: {m: rows[:, h, k].copy() for k, m in enumerate(run.metrics)}
            for h, t in enumerate(run.horizons)}


def game_row(run, deck, commander, seed) -> list:
    """One game to the longest horizon: a list of `run.metrics` for each of
    `run.horizons`, the shorter ones off its snapshots (§0z93)."""
    top = max(run.horizons)
    rest = tuple(t for t in run.horizons if t != top)
    cfg = dict(DEFAULT_CFG, turns=top, watch=frozenset(),
               **({"snapshot_rounds": rest} if rest else {}))
    r = _game(run, deck, commander, cfg, seed)
    return [[float((r if t == top else r["at_rounds"][t])[m])
             for m in run.metrics] for t in run.horizons]


def _game(run, deck, commander, cfg, seed):
    """One game; what it raises is raised again WITH ITS SEED, and never as a
    `StopIteration`: a pool's result iterator reads one as its own end, so a
    rebuild ended early, without a word, twelve cards short (§0z370)."""
    try:
        return run.sim(deck, commander, cfg, seed)
    except Exception as err:
        raise RuntimeError(f"{run.deck}, seed {seed}: {err!r}") from err


def paired(run, keep, drop):
    """{metric: (mean_diff, 95% CI half-width)} from two metric-column dicts."""
    cell = {}
    for m in run.metrics:
        d = keep[m] - drop[m]
        cell[m] = (d.mean(), 1.96 * d.std(ddof=1) / np.sqrt(len(d)))
    return cell


def blanked(run, deck, card_name):
    deck_b = list(deck)
    idx = next(i for i, c in enumerate(deck) if c.name == card_name)
    deck_b[idx] = blank_like(deck[idx], repl_priority(deck),
                             keep_types=run.blank_keeps_types)
    return deck_b


def ablate(run, deck, commander, card_name, baseline=None):
    """Returns {horizon: {metric: (mean_diff, ci)}}, every game of both decks
    played whole: the slow way to one row, and what `ablation_stream`'s rows
    must equal.

    `baseline` is {turns: metric columns for the UNMODIFIED deck}, measured
    here if it is not passed."""
    if baseline is None:
        baseline = columns_all(run, deck, commander, 0, run.n)
    drop = columns_all(run, blanked(run, deck, card_name), commander, 0, run.n)
    return {str(t): paired(run, baseline[t], drop[t]) for t in run.horizons}


# ---------------------------------------------------------------------------
# One seed, every card (§0z377)
# ---------------------------------------------------------------------------
# The work is split by SEED, not by card: a worker plays the untouched deck's
# game once with every ablated card watched (`tools.replay`), and each card
# whose blank changes that game gets its own game from the point of the change.
# A card its blank does not change has the untouched game's row. Every row of
# the table is then a mean over the same seeds as before, to the last bit.

_W = {}


def _worker_init(run, names):
    # The run's parameters arrive as ONE OBJECT, the same one the parent
    # parsed, so a worker cannot measure a different deck or sample size than
    # the parent asked for. `build_pending` is deterministic, so every worker
    # holds an equal deck.
    deck, commander = build_pending(run.deck)
    _W.update(run=run, deck=deck, commander=commander, names=tuple(names),
              decks={n: blanked(run, deck, n) for n in names})
    pairs = []
    for n in names:
        slot = next(i for i, c in enumerate(deck) if c.name == n)
        pairs.append((deck[slot], _W["decks"][n][slot]))
    _W["watch"] = (replay.Branch if run.branch else replay.Watch)(pairs)
    # What is loaded now is read by every forked game and freed by none:
    # out of the collector's sight, its pages are not copied.
    game_row(run, deck, commander, 5000)
    gc.collect()
    gc.freeze()


def _audited(run, name, i) -> bool:
    """Fixed per card and seed, so a rerun audits the same games."""
    return bool(run.audit) and (
        (zlib.crc32(name.encode()) + i) % run.audit == 0)


def play_seed(i):
    """(the untouched game's row, {card: its blanked game's row} for the cards
    whose blank the game tells apart, how many games fell back to being played
    whole) at seed `5000 + i`."""
    run, names, seed = _W["run"], _W["names"], 5000 + i
    fell = 0

    def whole(name=None):
        return game_row(run, _W["decks"][name] if name else _W["deck"],
                        _W["commander"], seed)
    try:
        base, got = _W["watch"].game(whole)
    except Exception:
        # A stand-in was used as a value it cannot be. The answer is still to
        # be had, by playing everything; if the game itself is what fails,
        # this raises with its seed.
        base, got, fell = whole(), dict.fromkeys(range(len(names))), 1
    out = {}
    for k, name in enumerate(names):
        row = got.get(k)
        if k in got and (row is None or isinstance(row, str)):
            fell += isinstance(row, str)       # the branched game raised
            out[name] = whole(name)
            continue
        if k in got:
            out[name] = row
        if _audited(run, name, i) and whole(name) != (row if k in got
                                                      else base):
            raise RuntimeError(
                f"ABLATION REPLAY UNSOUND (§0z377): without {name!r} the game "
                f"at seed {seed} is not the one "
                f"{'branched' if k in got else 'copied from the baseline'}. "
                f"Something tells the card from its blank unseen -- find it.")
    return base, out, fell


def _play_chunk(args):
    """The games [lo, hi): what `save_chunk` keeps."""
    lo, hi = args
    run = _W["run"]
    shape = (-1, len(run.horizons), len(run.metrics))
    base, idx, rows, fell = [], {}, {}, 0
    for i in range(lo, hi):
        b, out, f = play_seed(i)
        base.append(b)
        fell += f
        for name, row in out.items():
            idx.setdefault(name, []).append(i)
            rows.setdefault(name, []).append(row)
    return lo, {"base": np.array(base, float).reshape(shape),
                "fell": np.array(fell),
                **{f"i|{n}": np.array(v, dtype=np.int64)
                   for n, v in idx.items()},
                **{f"r|{n}": np.array(v, float).reshape(shape)
                   for n, v in rows.items()}}


# How many seeds one task plays: under a minute's work, so little is lost when
# a run is cut, and the workers finish together.
CHUNK_GAMES = 25


def _chunks(n, size) -> list:
    return [(lo, min(n, lo + size)) for lo in range(0, n, size)]


# THE BASELINE'S OWN NUMBERS, kept in the cache under a reserved key (queue
# item 41, §0z195): the unmodified list's mean win rate and damage per horizon,
# so a table can say what its rows are measured against and `docs/STATUS.md`
# can show the pod's fit drifting. Its value has no per-horizon (diff, ci)
# rows, so a reader that walks `results.values()` for `["20"]["won"]` skips
# it; `cache_manifest` leaves it out of its card count. Parenthesised so no
# card can be named it.
BASELINE_KEY = "(baseline)"


def baseline_record(baseline) -> dict:
    """{"won": {"10": mean, ...}, "damage": {...}} from `measure_baseline`."""
    return {m: {str(t): float(np.mean(baseline[t][m])) for t in baseline}
            for m in ("won", "damage") if all(m in baseline[t] for t in baseline)}


# THE GAMES, KEPT BETWEEN RESTARTS (§0z280, §0z377). A row needs every seed, so
# the cache gets its rows only at the end; until then each finished chunk is a
# file in `<cache>.games/`, never committed (.gitignore), for the life of one
# table: `main` deletes them once no card is left.
#
# WHAT THE KEY COVERS: the content of every file under edhmc/ (engines, decks,
# the ledger, generated sets such as decks/_return_rank.py, which no cache
# fingerprint covers, §0z279), this file and `tools/replay.py`, the run's
# parameters, metrics and cards, and the interpreter and numpy versions
# (§0z119). Any change there and the store is thrown away. WHAT IT IS BLIND TO
# (§0z15): anything a game reads from outside those files. The spot check is
# the guard for that: stored games are used only once `STORE_CHECK_GAMES` of
# them, spread over the seeds, play back to the same rows.
STORE_CHECK_GAMES = 6
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORE_KEY_FILES = ("edhmc", os.path.join("tools", "ablation.py"),
                   os.path.join("tools", "replay.py"))


def store_path(run) -> str:
    """`<cache>.games`: one store per cache, so per deck, N, horizons and
    blank mode."""
    return run.cache[:-len(".json")] + ".games"


def store_key(run, names) -> str:
    """The sha256 of everything the stored games depend on (see above)."""
    h = hashlib.sha256()
    h.update(repr((run.deck, run.n, tuple(run.horizons), tuple(run.metrics),
                   run.blank_keeps_types, BLANK_PRIORITY, sorted(names),
                   sys.version, np.__version__)).encode())
    paths = []
    for rel in STORE_KEY_FILES:
        full = os.path.join(_ROOT, rel)
        if os.path.isdir(full):
            for d, dirs, files in os.walk(full):
                dirs[:] = sorted(x for x in dirs if x != "__pycache__")
                paths += [os.path.join(d, f) for f in files
                          if not f.endswith((".pyc", ".pyo"))]
        else:
            paths.append(full)
    for path in sorted(paths):
        with open(path, "rb") as fh:
            body = fh.read().replace(b"\r\n", b"\n")
        h.update(os.path.relpath(path, _ROOT).replace(os.sep, "/").encode())
        h.update(hashlib.sha256(body).digest())
    return h.hexdigest()


def store_enabled() -> bool:
    return os.environ.get("ABLATE_KEEP_GAMES", "1") == "1"


def save_chunk(run, key, lo, chunk) -> None:
    """Write one chunk of games, atomically."""
    path = os.path.join(store_path(run), f"{lo}.npz")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "wb") as fh:
        np.savez_compressed(fh, key=np.array(key), **chunk)
    os.replace(path + ".tmp", path)


def load_chunks(run, key) -> dict:
    """{lo: chunk} of the stored chunks this run wrote; the rest are deleted.
    Not yet checked: see `check_store`."""
    out = {}
    for path in glob.glob(os.path.join(glob.escape(store_path(run)), "*.npz")):
        try:
            with np.load(path, allow_pickle=False) as z:
                if str(z["key"]) != key:
                    raise ValueError("another run's")
                out[int(os.path.basename(path)[:-4])] = {
                    k: z[k] for k in z.files if k != "key"}
        except (KeyError, ValueError, OSError, zipfile.BadZipFile):
            os.remove(path)
    return out


def check_store(run, done) -> None:
    """Play `STORE_CHECK_GAMES` of the stored seeds again, whole, spread over
    them -- the untouched deck, and one card the seed was replayed for -- and
    raise unless every metric at every horizon is the stored one."""
    deck, commander = build_pending(run.deck)
    at = [(lo, j) for lo in sorted(done) for j in range(len(done[lo]["base"]))]
    for k in sorted(set(np.linspace(0, len(at) - 1, STORE_CHECK_GAMES)
                        .astype(int).tolist())):
        lo, j = at[k]
        chunk, i = done[lo], lo + j
        bad = game_row(run, deck, commander, 5000 + i) != chunk["base"][
            j].tolist()
        played = sorted(n[2:] for n in chunk if n.startswith("i|")
                        and i in chunk[n])
        if played and not bad:
            name = played[k % len(played)]
            row = chunk[f"r|{name}"][chunk[f"i|{name}"].tolist().index(i)]
            bad = game_row(run, blanked(run, deck, name), commander,
                           5000 + i) != row.tolist()
        if bad:
            raise RuntimeError(
                f"STORED GAMES DO NOT REPLAY (§0z280) at seed {5000 + i}. "
                f"Something the games read is outside the store's key; find "
                f"it. Delete {store_path(run)} (or set ABLATE_KEEP_GAMES=0) "
                f"to play them again meanwhile.")


def drop_store(run) -> None:
    if os.path.isdir(store_path(run)):
        shutil.rmtree(store_path(run))


# ---------------------------------------------------------------------------
# One deck over several sessions
# ---------------------------------------------------------------------------
# What a card costs before its first game: small, and it keeps the cards that
# play no game from all landing in one share.
SHARE_OVERHEAD = 1
# How many games say what each card costs. Every session plays the same ones.
SHARE_GAMES = 60


def share_of(costs, part) -> list:
    """The names in share `part` = (k, n) of `costs` {name: games it plays}:
    the dearest card goes to the share that has the least so far. Every
    session works it out from the same games, so together they cover each
    card once; `cache_manifest.merge_parts` checks that they did."""
    k, n = part
    load, mine = [0] * n, []
    for name in sorted(costs, key=lambda c: (-costs[c], c)):
        at = min(range(n), key=lambda j: (load[j], j))
        load[at] += costs[name] + SHARE_OVERHEAD
        if at == k - 1:
            mine.append(name)
    return mine


def in_share(run, todo) -> list:
    """`todo`, or with `run.part` the ones of it in this share. The shares are
    of the WHOLE deck, so a resumed session keeps the one it had."""
    if not run.part:
        return list(todo)
    deck, commander = build_pending(run.deck)
    names = [c.name for c in deck if not c.is_land]
    watch = replay.Watch([(c, blanked(run, deck, c.name)[i])
                          for i, c in enumerate(deck) if not c.is_land])
    costs = dict.fromkeys(names, 0)
    for i in range(min(run.n, SHARE_GAMES)):
        for k in watch.game(lambda: game_row(run, deck, commander,
                                             5000 + i))[1]:
            costs[names[k]] += 1
    mine = set(share_of(costs, run.part))
    return [n for n in todo if n in mine]


def ablation_stream(run, todo, procs, store=False):
    """Yield None after each chunk of games, then (BASELINE_KEY,
    `baseline_record`), then (card, {horizon: {metric: (diff, ci)}}) for each
    of `todo` (of its share of them, with `run.part`). Breaking out of this
    generator closes the pool.

    `store` (`main` passes it): keep each finished chunk on disk, and start
    from the ones there if they are this run's and replay (§0z280)."""
    names = in_share(run, todo)
    store = store and store_enabled()
    key = store_key(run, names) if store else None
    done = load_chunks(run, key) if store else {}
    if done:
        check_store(run, done)
        print(f"  {len(done)} chunks of games read from {store_path(run)} "
              f"(§0z280)", file=sys.stderr)
    want = [c for c in _chunks(run.n, CHUNK_GAMES) if c[0] not in done]

    def keep(results):
        for lo, chunk in results:
            done[lo] = chunk
            if store:
                save_chunk(run, key, lo, chunk)
            yield None
    if procs == 1:
        if want:
            _worker_init(run, names)
        yield from keep(map(_play_chunk, want))
    elif want:
        with Pool(min(procs, len(want)), initializer=_worker_init,
                  initargs=(run, names)) as pool:
            yield from keep(pool.imap_unordered(_play_chunk, want))
    parts = [done[lo] for lo, _ in _chunks(run.n, CHUNK_GAMES)]
    if len(parts) * CHUNK_GAMES < run.n:
        raise RuntimeError("chunks of games are missing")
    fell = sum(int(c["fell"]) for c in parts)
    if fell:
        print(f"  {fell} watched game(s) raised and were played whole "
              f"(`tools.replay`)", file=sys.stderr)
    rows = np.concatenate([c["base"] for c in parts])
    baseline = as_columns(run, rows)
    yield BASELINE_KEY, baseline_record(baseline)
    for name in names:
        mine = rows.copy()
        for c in parts:
            if f"i|{name}" in c:
                mine[c[f"i|{name}"]] = c[f"r|{name}"]
        drop = as_columns(run, mine)
        yield name, {str(t): paired(run, baseline[t], drop[t])
                     for t in run.horizons}


def known_names(deck_name, deck):
    """Every name a classification may legitimately hold for this deck.

    The list being measured, AND the deck module (a card staged OUT --
    Vampiric Rites, Soulmender -- is back the moment its swap is unstaged),
    AND every card the ledger holds for the deck (a withdrawn add, a
    simulated or measured candidate: each keeps its label for when it
    returns). A stale-name note used to compare against the measured list
    alone, so it named staged-out cards on every run and nobody read it --
    and the one truly stale name among them, a card committed out, went
    unpruned for a week (§0z80).
    """
    from edhmc import pending as P
    known = {c.name for c in deck}
    known |= {c.name for c in DECKS[deck_name].build()[0]}
    known |= {card for d, card in (k for ks in P.funnel().values() for k in ks)
              if d == deck_name}
    return known


def check_scripted_coverage(deck_name, deck, partly):
    """Every nonland card must be classified ON PURPOSE.

    `deck_name` picks the SCRIPTED_* and KNOWN_BLIND sets; `partly` is
    `partly_for(deck_name, deck)`, derived from the deck after it is built.

    The SCRIPTED_* sets are hand-maintained name sets and NOTHING used to check
    them against the deck. On 2026-09-04 five newly added cards were
    implemented in full and then printed under MODEL-BLIND, because adding a
    card to a deck is two edits and only one of them got made. The numbers were
    right; the label was wrong, and the label is the part that tells you whether
    a low score means anything.

    A name in SCRIPTED that is no longer in the deck is stale rather than
    dangerous, so it warns. A card in the deck that is in none of the three
    categories is the failure that actually bit, so it raises.

    THREE CATEGORIES SINCE 2026-09-10, and a card must be in EXACTLY ONE. A
    card in both SCRIPTED and PARTLY_MODELLED is the worse kind of ambiguity:
    it would print under MODEL-EVALUATED, where a low score is evidence, while
    something elsewhere claims it is not. Both halves of that are checked here.
    """
    # LANDS ARE EXEMPT, EXCEPT WHEN THEY CARRY A SCRIPT. A basic Forest needs
    # no classification and putting 36 of them in a name set would be noise.
    # But a `script` on a land IS a claim that the engine does something with
    # it, and that claim went unchecked: Rogue's Passage sat in tivit with
    # `script="rogues_passage"` that nothing dispatched and nothing
    # implemented, in NONE of the three categories, because this line skipped
    # it. §0q's shape in the checker itself — a check with a blind spot reads
    # like coverage and is not.
    SCRIPTED, PARTLY, DECK = SCRIPTED_BY_DECK[deck_name], partly, deck_name
    names = {c.name for c in deck if not c.is_land or c.script}
    known = known_names(deck_name, deck)
    stale = SCRIPTED - known                    # lands may be scripted too
    if stale:
        print(f"  NOTE: {len(stale)} name(s) in SCRIPTED_{DECK.upper()} are no "
              f"longer in the deck: {', '.join(sorted(stale))}", file=sys.stderr)
    overlap = (set(PARTLY) & SCRIPTED) | (set(PARTLY) & KNOWN_BLIND[DECK])
    if overlap:
        raise SystemExit(
            f"\n{len(overlap)} card(s) are in PARTLY_MODELLED AND in another "
            f"category, so their row would be printed under a heading that "
            f"contradicts it:\n"
            + "".join(f"    {n}\n" for n in sorted(overlap))
            + "A card is in exactly one of the three.\n"
            + "If the card is a SYMMETRIC WIPE it is put in PARTLY_MODELLED "
              "automatically by symmetric_wipes() and must not also be listed "
              "by hand -- remove the hand-written entry rather than the "
              "derivation. If you believe it is NOT a symmetric wipe, say so "
              "in WIPE_NOT_SYMMETRIC with the reason.")
    no_reason = [n for n, why in PARTLY.items() if not (why or "").strip()]
    if no_reason:
        raise SystemExit(
            f"\n{len(no_reason)} card(s) in PARTLY_MODELLED have no reason:\n"
            + "".join(f"    {n}\n" for n in sorted(no_reason))
            + "The reason is the category's whole content -- it is printed in "
              "the table so the row carries its own caveat. 'Partly modelled' "
              "with no statement of WHICH part is a label, not a finding.")
    stale_partly = set(PARTLY) - known
    if stale_partly:
        print(f"  NOTE: {len(stale_partly)} name(s) in PARTLY_MODELLED are no "
              f"longer in the {DECK} deck: {', '.join(sorted(stale_partly))}",
              file=sys.stderr)
    unclassified = names - SCRIPTED - KNOWN_BLIND[DECK] - set(PARTLY)
    if unclassified:
        raise SystemExit(
            f"\n{len(unclassified)} card(s) in the {DECK} deck are in none of "
            f"SCRIPTED_{DECK.upper()}, PARTLY_MODELLED or KNOWN_BLIND:\n"
            + "".join(f"    {n}\n" for n in sorted(unclassified))
            + "Add each to SCRIPTED_ if the engine implements its text, to "
              "PARTLY_MODELLED (with the reason) if it implements part of it, "
              "or to KNOWN_BLIND if it does not. The split is a CLAIM, and it "
              "has to be made deliberately.")
    # BLIND_BUT_LIVE qualifies KNOWN_BLIND; it is not a fourth category. A
    # name there that is not KNOWN_BLIND would print its reason under a
    # heading that contradicts it (§0z78). Whether the engine really acts on
    # each is a game-playing question, so tests/test_blind_labels.py asks it.
    live = BLIND_BUT_LIVE.get(DECK, {})
    wrong = {n for n in live if n not in KNOWN_BLIND[DECK]}
    empty = {n for n, why in live.items() if not (why or "").strip()}
    if wrong or empty:
        raise SystemExit(
            f"\nBLIND_BUT_LIVE[{DECK!r}] is inconsistent:\n"
            + "".join(f"    {n}  (not in KNOWN_BLIND)\n" for n in sorted(wrong))
            + "".join(f"    {n}  (no reason)\n" for n in sorted(empty)))


def main(argv=None):
    run = parse_args(sys.argv[1:] if argv is None else argv)
    deck, commander = build_pending(run.deck)
    # Derived from the deck, so it exists only once the deck does — and it is
    # needed BEFORE check_scripted_coverage, which is what enforces the split.
    partly = partly_for(run.deck, deck)
    nonlands = [c.name for c in deck if not c.is_land]
    check_scripted_coverage(run.deck, deck, partly)
    from tools.text_check import refuse      # every line of text, §0z400
    refuse(run.deck, deck)
    CACHE = run.cache

    results = {}
    # A run that starts with NO cache file is a rebuild: its numbers are new
    # and its provenance stamp must be too (§0z29 -- a rebuild from an empty
    # cache once kept the previous stamp). A run that resumes keeps the stamp
    # of the run that created the cache, which is the fact being recorded.
    fresh = {"run": not os.path.exists(CACHE)}
    if os.path.exists(CACHE):
        results = json.load(open(CACHE))
    todo = [n for n in nonlands if n not in results]
    budget = float(os.environ.get("ABLATE_BUDGET", "240"))
    t0 = time.time()

    def save():
        # Written in DECK ORDER, not completion order, so the file is the same
        # bytes whichever worker finishes first and whether or not the run was
        # resumed. Names no longer in the deck are kept, at the end.
        ordered = {n: results[n] for n in nonlands if n in results}
        ordered.update({k: v for k, v in results.items() if k not in ordered})
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        json.dump(ordered, open(CACHE, "w"))       # resumable across runs
        # STAMP WHAT THIS CACHE WAS BUILT AT, once, on creation. The manifest
        # used to record the fingerprint computed when the MANIFEST was
        # generated, which says nothing about what produced the numbers and
        # made regenerating the manifest a way to certify any cache at all.
        # Written here because here is the only place that knows the numbers
        # are new. Idempotent within a run: the first save of a rebuild
        # stamps fresh (superseding the deleted cache's record), every later
        # save and every resumed run is a no-op.
        try:
            from tools.cache_manifest import stamp_built
            stamp_built(os.path.basename(CACHE), run.deck, fresh=fresh["run"])
            fresh["run"] = False
        except Exception as exc:                      # never fail a measurement
            print(f"  WARNING: could not stamp cache provenance: {exc}",
                  file=sys.stderr)

    if todo:
        # NOT capped at len(todo): a resume with two cards left still wants
        # every core for the baseline, which is the same size either way.
        procs = max(1, int(os.environ.get("ABLATE_PROCS", "0")) or cpu_count() or 1)
        print(f"  {len(todo)} card(s) to measure on {procs} process(es)",
              file=sys.stderr)
        stream = ablation_stream(run, todo, procs, store=True)
        cut, chunks = False, 0
        try:
            for got in stream:
                if got is None:                 # one more chunk of games
                    chunks += 1
                    if chunks % 40 == 0:
                        print(f"  {chunks * CHUNK_GAMES} games of {run.n} in "
                              f"{(time.time() - t0) / 60:.0f} min",
                              file=sys.stderr, flush=True)
                    if time.time() - t0 > budget:
                        cut = True
                        break
                    continue
                results[got[0]] = got[1]
            if not cut:
                save()
        finally:
            stream.close()             # shuts the pools down on the way out
    if run.part and (not todo or not cut):
        # The stream ran out: this share is measured. Its rows are no table;
        # `cache_manifest --merge-shards` makes the one cache out of the parts.
        drop_store(run)
        rows = len(results) - (BASELINE_KEY in results)
        print(f"PART {run.part[0]}/{run.part[1]} COMPLETE: {rows} of "
              f"{len(nonlands)} cards")
        return
    if [n for n in nonlands if n not in results]:
        print("\ngames still to play — rerun to resume.", file=sys.stderr)
        return
    drop_store(run)                    # its table is complete (§0z280)
    sys.stdout.write(render_table(run, results, nonlands, partly))


def flips(res, hz) -> bool:
    """Does this card's DAMAGE effect genuinely reverse between horizons?

    Only when damage is SIGNIFICANT at every horizon and the signs disagree
    (§0z24). The override used to read `np.sign()` of the raw point estimate
    at each horizon, with no significance test, so a card whose damage was
    statistically zero -- a coin-flip sign -- was labelled FLIP whenever the
    two coins disagreed. 11 of 22 FLIP rows in the committed tables would have
    read `--` on their own merits: the strongest-sounding label on the rows
    with the least evidence, overriding the one label that says "unmeasured".

    A GATE, NOT A REMOVAL. Damn, Wrath of God, Promise of Loyalty and
    Mechanized Production are significant at both horizons with opposite
    signs -- a wipe costs damage early and repays it late -- and that is a
    real horizon effect, which is what this label is for.

    A function rather than an inline condition for §0z38's reason: a mutation
    has to be able to switch this rule off alone.
    """
    if len(hz) < 2:
        return False
    dmg = [res[h]["damage"] for h in hz]
    if not all(abs(m) > ci for m, ci in dmg):
        return False
    return len({np.sign(m) for m, _ci in dmg}) > 1


def signal(res, hz) -> str:
    """The row's signal. A score inside its own error bar is indistinguishable
    from a blank -- say so, rather than letting the sign imply a ranking."""
    last = hz[-1]
    d_sig = abs(res[last]["damage"][0]) > res[last]["damage"][1]
    w, wci = res[last]["won"]
    w_sig = abs(w) > wci
    sig = ("both" if d_sig and w_sig else
           "dmg" if d_sig else "win" if w_sig else "--")
    return "FLIP" if flips(res, hz) else sig


def render_table(run, results, nonlands, partly) -> str:
    """The table, as the text `main()` prints. A pure function of the cache
    contents and the classification sets, so a test can re-render a committed
    table from its committed cache and diff the two (§0z4's check, made
    repeatable) without running a game."""
    out = []

    def print(*parts, **_kw):           # shadows the builtin on purpose:
        out.append(" ".join(str(x) for x in parts) + "\n")   # same bytes

    HORIZONS, N, SCRIPTED, PARTLY = (run.horizons, run.n, run.scripted,
                                     partly)
    # The table did not used to say what N it was run at, so `ablation_tivit.txt`
    # at N=2000 looked exactly like the other three at N=6000 and CLAUDE.md had
    # to carry the warning in prose. A table should describe its own precision.
    floor = float(np.median([results[n][str(HORIZONS[-1])]["won"][1]
                             for n in nonlands]))
    # The baseline's win rate, when the cache recorded it (§0z195): a row's
    # size is a fact about this number, its sign is not. A cache built before
    # the key existed prints nothing here, so its table re-renders unchanged.
    base = results.get(BASELINE_KEY, {}).get("won")
    base_line = ("" if not base else
                 "\nBASELINE: the list as staged wins " + ", ".join(
                     f"{base[str(h)]:.4f} at T{h}" for h in HORIZONS
                     if str(h) in base)
                 + ". Row SIZES are relative to it; signs carry (§0z195).")
    print(f"""
Horizons: {HORIZONS}.  N = {N:,} paired games per card, seeds 5000..{5000 + N - 1}.
All figures are paired differences with 95% CIs.{base_line}

NOISE FLOOR: the median win-rate CI half-width over this deck is +-{floor:.4f}.
Two cards closer together than that are not ranked by this table, however their
point estimates happen to fall. Halving it costs FOUR TIMES the games.
Rows are listed by win rate at T{HORIZONS[-1]}, the objective; inside the noise
floor that order is not a ranking (§0e).

  signal = both : the card beats its error bars on damage AND win rate
           dmg  : significant on damage only
           win  : significant on win rate only
           --   : INSIDE its own error bars - indistinguishable from a blank.
                  Not a weak card, an unmeasured one. Do not rank these.
           FLIP : damage is SIGNIFICANT at every horizon and changes sign
                  between them -- a real horizon effect (a wipe costs
                  damage early and repays it late). Read win rate for
                  the verdict; the sign is the finding, not a ranking.

Win rate is the objective; damage is a proxy. Where they disagree, follow win
rate. And before cutting anything, check whether another card does the same job
- leave-one-out understates every member of an interchangeable group. Pass a
list of names to ablate() to score a package together.""")
    for title, group in (("MODEL-EVALUATED — a low score is evidence about the card",
                          [n for n in nonlands if n in SCRIPTED]),
                         ("PARTLY MODELLED — a HIGH score is evidence; a LOW score is NOT.\n"
                          "Every gap below UNDERSTATES, so these rows are floors. NEVER CUT ON ONE.",
                          [n for n in nonlands if n in PARTLY]),
                         ("MODEL-BLIND — a low score is evidence about the MODEL, not the card",
                          [n for n in nonlands
                           if n not in SCRIPTED and n not in PARTLY])):
        if not group:
            continue
        last = str(HORIZONS[-1])
        # By WIN RATE at the last horizon, the objective (queue item 40,
        # §0z192 finding 5, the owner 2026-11-11); damage only breaks ties.
        # It was damage at T20 -- the proxy -- so a deck's largest win-rate
        # row could print last in its section.
        rows = sorted(group, key=lambda n: (-results[n][last]["won"][0],
                                            -results[n][last]["damage"][0]))
        print(f"\n{'=' * 84}\n{title}\n{'=' * 84}")
        hz = [str(h) for h in HORIZONS]
        last = hz[-1]
        head = "".join(f"{'damage T' + h:>20}" for h in hz)
        print(f"{'card':<30}{head}{'win rate':>21}{'signal':>10}")
        for n in rows:
            cells = ""
            for h in hz:
                m, ci = results[n][h]["damage"]
                cells += f"{m:>+13.2f}+-{ci:<5.2f}"
            w, wci = results[n][last]["won"]
            sig = signal(results[n], hz)
            print(f"{n:<30}{cells}{w:>+14.4f}+-{wci:<5.4f}{sig:>10}")
            # THE REASON TRAVELS WITH THE ROW. A heading is read once and a
            # row is read on its own -- and the row is the thing somebody
            # copies into a cut list. Wrapped under its own card rather than
            # collected in a footnote for that reason.
            if n in PARTLY:
                for line in textwrap.wrap(PARTLY[n], 76):
                    print(f"      {line}")
            elif n in BLIND_BUT_LIVE.get(run.deck, {}):
                for line in textwrap.wrap(BLIND_BUT_LIVE[run.deck][n], 76):
                    print(f"      {line}")
            note = threat_note(run.deck, n)
            if note:
                for line in textwrap.wrap(note, 76):
                    print(f"      {line}")
    return "".join(out)


def threat_note(deck_name, card_name):
    """The line printed under a row that rests on its typed `threat`
    (§0z194, the owner's choice of 2026-11-11 for queue item 39), from the
    GENERATED `tools/_threat_notes.py`; "" for every other row. A note
    names the number it was measured at, so a reader can see when it no
    longer matches the deck (`tests/test_threat_notes.py` fails then)."""
    from tools._threat_notes import THREAT_NOTES
    e = THREAT_NOTES.get(deck_name, {}).get(card_name)
    if e is None:
        return ""
    t = e["threat"]
    moves = "; ".join(f"{t:g} -> {t + d:g} moves it {w:+.4f}"
                      for d, w in e["moves"])
    tail = (" The move could carry it across zero." if e["sign"] else "")
    return (f"THREAT-SENSITIVE (§0z194): this row rests partly on the card's "
            f"hand-typed threat, which is how the table sees it, not the "
            f"pilot's choice. {moves} (T20 win rate, N=15,000 "
            f"paired).{tail}")


if __name__ == "__main__":
    from edhmc.registry import refuse_if_frozen
    refuse_if_frozen("python -m tools.ablation")    # the rebuild freeze
    main()
