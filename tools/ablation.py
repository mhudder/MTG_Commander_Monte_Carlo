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
Two things make this fast, and NEITHER changes a single simulated game.

1. THE BASELINE IS SIMULATED ONCE, NOT ONCE PER CARD. Every card's paired
   difference is `metric(real deck) - metric(deck with this slot blanked)`,
   and the first term does not depend on which card is under test. The old
   loop re-simulated the untouched deck for all 65 cards, so exactly half of
   every run was spent recomputing one fixed number. Cards are never mutated
   anywhere in edhmc and `simulate` copies the deck it is handed, so the
   baseline really is identical — see the verification note below.

2. CARDS ARE ABLATED IN PARALLEL. Each card is an independent, deterministic
   function of (deck, seed), so the work splits across cores with no shared
   state. `ABLATE_PROCS` sets the worker count and defaults to every core;
   `ABLATE_PROCS=1` forces the old single-process path, which is the one to
   use when debugging and which writes the identical cache.

3. A GAME THE BLANK CANNOT CHANGE IS NOT PLAYED AGAIN (§0z145). The baseline
   records, per game, which fields of each library card the game READ. If
   none of them differs between the card and its blank, the blanked game
   reads the same values at the same points and is the same game, so its row
   is the baseline's row. Only the other games are simulated, plus one
   skipped game in `ABLATE_AUDIT` (50), which is played anyway and must come
   back identical or the run stops. `ABLATE_SKIP=0` plays every game.

4. A RESTART DOES NOT RE-PLAY THE BASELINE (§0z280). `main` stores the
   whole baseline -- every metric column at every horizon, and the read
   masks -- beside the cache (`<cache>.baseline.npz`, never committed),
   keyed on every file under `edhmc/`, this file, the run's parameters and
   the interpreter; a resumed run reads it back, plays a few of its games
   again and stops unless they match, and the file is deleted once the
   table is complete. Before it, each restart under `regen_tables.sh`'s
   30-minute budget re-played the tracked baseline, which for azusa took
   longer than the budget (§0z279). `ABLATE_KEEP_BASELINE=0` neither reads
   nor writes it.

5. THE HEAVIEST CARDS GO FIRST (§0z307). Once the baseline is in, the read
   masks say exactly how many games each card will play, and the pool is
   handed the cards in that order, most first (`longest_first`), so the run
   does not end on one long card with the other workers idle. The cache is
   written in deck order, so its bytes do not depend on the order.

VERIFIED OUTPUT-IDENTICAL. Both changes are pure scheduling: the same seeds
feed the same engines and the arrays are subtracted in the same order, so the
numbers are bit-for-bit what the serial code produced. The check that matters
is not this comment — it is that regenerating a cache from empty reproduces
the committed one to the last digit.
"""
import hashlib
import json
import os
import sys
import textwrap
import time
import zlib
from contextlib import contextmanager
from dataclasses import dataclass, fields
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
    horizons: tuple = (20,)   # with the opponent clock, games end around T12
    # See blank_like(). True isolates a card's text from its type line.
    blank_keeps_types: bool = False
    # ONE RUN, EVERY HORIZON (§0z93): play each game to the longest horizon
    # and read the shorter ones off it (`engine.Snapshots`). Bit-identical to
    # running each horizon separately -- `tests/test_horizon_prefix.py` --
    # so it is NOT in the cache key. ABLATE_PREFIX=0 runs them separately.
    prefix: bool = True
    # SKIP THE GAMES THE BLANK CANNOT CHANGE (§0z145). Bit-identical to
    # playing them -- the skipped games are the baseline's games, read for
    # read -- so it is NOT in the cache key either. ABLATE_SKIP=0 plays
    # every game. `audit`: one skipped game in this many is played anyway
    # and compared with the baseline, every metric at every horizon; a
    # difference stops the run. 0 audits nothing.
    skip: bool = True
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
        if os.environ.get("ABLATE_SKIP", "1") != "1":
            raise SystemExit("ABLATE_PART shares the cards out by the games "
                             "each one plays, which ABLATE_SKIP=0 never counts")
    deck = argv[0] if argv else "lorehold"
    n = int(argv[1]) if len(argv) > 1 else 4000
    horizons = (tuple(int(x) for x in argv[2].split(","))
                if len(argv) > 2 else (20,))
    return Run(deck, n, horizons,
               os.environ.get("BLANK_KEEPS_TYPES", "0") == "1",
               os.environ.get("ABLATE_PREFIX", "1") == "1",
               os.environ.get("ABLATE_SKIP", "1") == "1",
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


def play(run, deck, commander, idx, reads=None):
    """{horizon: columns} for the games at seeds `5000 + i`, i in `idx`, in
    that order: `columns_all` over any list of seeds.

    `reads`, when a list, gets one row per game: for each slot of `deck`, the
    `read_mask` of what the game read of that card (§0z145) -- OR'd over the
    horizons when they are played separately."""
    idx = list(idx)
    top = max(run.horizons)
    rest = tuple(t for t in run.horizons if t != top)
    if not run.prefix or not rest:
        out, masks = {}, None
        for t in run.horizons:
            cfg = dict(DEFAULT_CFG, turns=t, watch=frozenset())
            seen = [] if reads is not None else None
            rows = _games(run, deck, commander, cfg, idx, seen)
            out[t] = {m: np.array([r[m] for r in rows], float)
                      for m in run.metrics}
            if seen is not None:
                masks = seen if masks is None else [
                    [a | b for a, b in zip(x, y)] for x, y in zip(masks, seen)]
        if reads is not None:
            reads.extend(masks)
        return out
    cfg = dict(DEFAULT_CFG, turns=top, watch=frozenset(), snapshot_rounds=rest)
    rows = _games(run, deck, commander, cfg, idx, reads)
    out = {top: {m: np.array([r[m] for r in rows], float)
                 for m in run.metrics}}
    for t in rest:
        out[t] = {m: np.array([r["at_rounds"][t][m] for r in rows], float)
                  for m in run.metrics}
    return out


def _game(run, deck, commander, cfg, seed):
    """One game; what it raises is raised again WITH ITS SEED, and never as a
    `StopIteration`: a pool's result iterator reads one as its own end, so a
    rebuild ended early, without a word, twelve cards short (§0z370)."""
    try:
        return run.sim(deck, commander, cfg, seed)
    except Exception as err:
        raise RuntimeError(f"{run.deck}, seed {seed}: {err!r}") from err


def _games(run, deck, commander, cfg, idx, reads):
    if reads is None:
        return [_game(run, deck, commander, cfg, 5000 + i) for i in idx]
    slots = [id(c) for c in deck]
    rows = []
    with tracking_reads() as seen:
        for i in idx:
            seen.clear()
            rows.append(_game(run, deck, commander, cfg, 5000 + i))
            reads.append([seen.get(k, 0) for k in slots])
    return rows


# ---------------------------------------------------------------------------
# Which games a blank cannot change (§0z145)
# ---------------------------------------------------------------------------
# A game is a deterministic function of what it reads. Blanking a card swaps
# one object in the library for another; if the game never READ a field on
# which the two differ, every read it made returns the same value on the
# blank, the game takes the same path, and the blanked game IS the baseline
# game -- the same row, to the last bit. So the baseline records what each
# card's fields were read for, and `ablate` plays only the games where a
# differing field was read.
#
# WHAT COUNTS AS A READ. Every attribute access on a Card goes through
# `Card.__getattribute__`, which `tracking_reads` replaces for the baseline
# only: a FIELD sets its bit; a method defined on Card itself (the dataclass
# `__eq__`, `__repr__`...) sets nothing, because the fields IT reads go
# through the same hook; `__class__` sets nothing, because the blank is a
# Card too. A PROPERTY sets its OWN bit and nothing for the fields it reads
# (§0z146): `differs_mask` compares the property's VALUE on card and blank,
# so `is_creature` asked of a noncreature in the library, whose Sorcery
# blank has other `types` but the same answer, no longer forces the game to
# be played. ANY OTHER NAME -- `__dict__`, `__getstate__`,
# `__deepcopy__`, an attribute set on a card mid-game -- sets UNSAFE, which
# every card differs on, and so does any write. `dataclasses.replace` (a
# token copy) reads every field and so reads `name`.
#
# WHAT IT IS BLIND TO, written down (§0z15): state about a card that outlives
# its game -- a module-level cache keyed by card or by name, filled in one
# game and read in the next without touching the card -- a Card PROPERTY
# whose value is not a pure function of its own card's fields (each of
# today's six is: `mv`, `free_mv`, `multitype`, `is_creature`,
# `is_enchantment`, `is_permanent`) -- and anything keyed
# on `id(card)` whose ORDER, not membership, decides play. Neither exists in
# edhmc today (audited 2026-10-18). The audit games are the guard: one
# skipped game in `run.audit` is played anyway and must match.
CARD_FIELDS = tuple(f.name for f in fields(Card))
CARD_PROPS = tuple(name for name, v in vars(Card).items()
                   if isinstance(v, property))
_FIELD_BIT = {name: 1 << k for k, name in enumerate(CARD_FIELDS)}
_PROP_BIT = {name: 1 << (len(CARD_FIELDS) + k)
             for k, name in enumerate(CARD_PROPS)}
UNSAFE = 1 << (len(CARD_FIELDS) + len(CARD_PROPS))
_NEUTRAL = frozenset(
    {name for name, v in vars(Card).items()
     if name not in _FIELD_BIT and callable(v)}
    | {"__class__"})


@contextmanager
def tracking_reads():
    """While open, every Card records what is read of it: yields the
    {id(card): read_mask} dict, which the caller clears between games."""
    seen = {}
    ga = object.__getattribute__
    sa = object.__setattr__
    inside = [0]                  # > 0 while a property is being evaluated

    def getattribute(self, name):
        if inside[0]:
            return ga(self, name)
        pbit = _PROP_BIT.get(name)
        if pbit is not None:
            k = id(self)
            seen[k] = seen.get(k, 0) | pbit
            inside[0] += 1
            try:
                return ga(self, name)
            finally:
                inside[0] -= 1
        bit = _FIELD_BIT.get(name)
        if bit is None:
            bit = 0 if name in _NEUTRAL else UNSAFE
        if bit:
            k = id(self)
            seen[k] = seen.get(k, 0) | bit
        return ga(self, name)

    def setattr_(self, name, value):
        k = id(self)
        seen[k] = seen.get(k, 0) | UNSAFE
        sa(self, name, value)

    Card.__getattribute__ = getattribute
    Card.__setattr__ = setattr_
    try:
        yield seen
    finally:
        del Card.__getattribute__
        del Card.__setattr__


def differs_mask(card, blank) -> int:
    """The fields and properties on which `card` and its `blank` differ, plus
    UNSAFE."""
    mask = UNSAFE
    for table in (_FIELD_BIT, _PROP_BIT):
        for name, bit in table.items():
            if getattr(card, name) != getattr(blank, name):
                mask |= bit
    return mask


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


def ablate(run, deck, commander, card_name, baseline=None, reads=None):
    """Returns {horizon: {metric: (mean_diff, ci)}}.

    `baseline` is {turns: metric columns for the UNMODIFIED deck}. Passing it
    is what saves half the work; omitting it measures the baseline here, which
    is what the old code did for every card in turn.

    `reads` is the baseline's read masks, one row per game and one column per
    slot of `deck` (§0z145). Passing it with `baseline` plays only the games
    the blank can change; the rest are the baseline's rows.
    """
    deck_b = blanked(run, deck, card_name)
    if baseline is None:
        baseline = columns_all(run, deck, commander, 0, run.n)
        reads = None
    if reads is None:
        drop = columns_all(run, deck_b, commander, 0, run.n)
    else:
        drop = skipping_columns(run, deck, deck_b, commander, card_name,
                                baseline, reads)
    return {str(t): paired(run, baseline[t], drop[t]) for t in run.horizons}


def skip_plan(run, deck, deck_b, card_name, reads):
    """(the games ablating `card_name` must play, the skipped games it
    audits): the seeds whose baseline read a field the blank differs on, and
    one skipped game in `run.audit`."""
    slot = next(i for i, c in enumerate(deck) if c.name == card_name)
    must = (reads[:, slot] & differs_mask(deck[slot], deck_b[slot])) != 0
    play_idx = np.flatnonzero(must)
    audit = np.empty(0, dtype=play_idx.dtype)
    if run.audit:
        # Which skipped games are audited is fixed per card, so a rerun
        # audits the same ones.
        k = zlib.crc32(card_name.encode()) % run.audit
        seeds = np.arange(len(must))
        audit = np.flatnonzero(~must & (seeds % run.audit == k))
    return play_idx, audit


def skipping_columns(run, deck, deck_b, commander, card_name, baseline,
                     reads):
    """`columns_all(run, deck_b, ...)` over every seed, playing only the games
    whose baseline read a field the blank differs on (§0z145), plus the audit
    games. The other rows are the baseline's."""
    play_idx, audit = skip_plan(run, deck, deck_b, card_name, reads)
    idx = np.concatenate([play_idx, audit])
    got = play(run, deck_b, commander, idx.tolist())
    n_play = len(play_idx)
    out = {}
    for t in run.horizons:
        out[t] = {}
        for m in run.metrics:
            col = baseline[t][m].copy()
            col[play_idx] = got[t][m][:n_play]
            if len(audit) and not np.array_equal(got[t][m][n_play:],
                                                  baseline[t][m][audit]):
                bad = audit[got[t][m][n_play:] != baseline[t][m][audit]]
                raise RuntimeError(
                    f"ABLATION SKIP UNSOUND (§0z145): blanking {card_name!r} "
                    f"changed game(s) at seed(s) {[5000 + int(i) for i in bad[:5]]} "
                    f"({m} at T{t}) that read no field the blank differs on. "
                    f"Something reads a card without touching it -- find it; "
                    f"ABLATE_SKIP=0 plays every game meanwhile.")
            out[t][m] = col
    return out


# ---------------------------------------------------------------------------
# Worker processes
# ---------------------------------------------------------------------------
# Each worker builds the deck once and keeps the shared baseline, so a task is
# just a card name. build_pending() is deterministic, so every worker holds an
# equal deck and a card ablated in worker 7 scores exactly what it would have
# scored in the parent.

_W = {}


def _worker_init(run, baseline, reads=None):
    # The run's parameters arrive as ONE OBJECT, the same one the parent
    # parsed, so a worker cannot measure a different deck or sample size than
    # the parent asked for. (Until 2026-09-17 they were module globals derived
    # from sys.argv at import and re-derived here; a worker only measures, so
    # the classification sets it used to rebind as well are not needed.)
    _W["run"] = run
    _W["deck"], _W["commander"] = build_pending(run.deck)
    _W["baseline"] = baseline
    _W["reads"] = reads


def _baseline_chunk(args):
    """A slice of the untouched deck's games, for every horizon, and with
    `run.skip` what each game read of each card (§0z145)."""
    lo, hi = args
    run = _W["run"]
    reads = [] if run.skip else None
    cols = play(run, _W["deck"], _W["commander"], range(lo, hi), reads)
    return lo, cols, (np.array(reads, dtype=np.int64).reshape(hi - lo, -1)
                      if reads is not None else None)


def _ablate_card(name):
    return name, ablate(_W["run"], _W["deck"], _W["commander"], name,
                        _W["baseline"], _W["reads"])


def _chunks(n, parts):
    """Split range(n) into `parts` contiguous slices, largest first remainder."""
    step, extra = divmod(n, parts)
    lo, out = 0, []
    for k in range(parts):
        hi = lo + step + (1 if k < extra else 0)
        if hi > lo:
            out.append((lo, hi))
        lo = hi
    return out


def measure_baseline(run, pool, procs):
    """The untouched deck, once per horizon, split over the pool, and the
    read masks (None without `run.skip`).

    Concatenating the slices reproduces the single-process array exactly —
    seeds 5000..5000+N-1 in order, one float64 per game — so every downstream
    mean and standard deviation is bit-identical.
    """
    slices = _chunks(run.n, procs)
    parts = {t: {} for t in run.horizons}
    masks = {}
    runner = (pool.imap_unordered(_baseline_chunk, slices) if pool
              else map(_baseline_chunk, slices))
    for lo, by_t, reads in runner:
        for t, cols in by_t.items():
            parts[t][lo] = cols
        masks[lo] = reads
    baseline = {t: {m: np.concatenate([parts[t][lo][m] for lo, _ in slices])
                    for m in run.metrics}
                for t in run.horizons}
    reads = (np.concatenate([masks[lo] for lo, _ in slices])
             if run.skip else None)
    return baseline, reads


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


# THE BASELINE, KEPT BETWEEN RESTARTS (§0z280). The cache holds each card's
# row and only the baseline's summary (BASELINE_KEY), so every resumed run
# used to measure the baseline again, with read tracking (§0z145) -- about an
# hour for azusa at `6c9a661`, longer than `regen_tables.sh`'s 30-minute
# budget, so each restart saved about one card (§0z279). The store keeps the
# baseline itself, beside the cache and never committed (.gitignore), for the
# life of one table: `main` deletes it once no card is left.
#
# WHAT THE KEY COVERS: the content of every file under edhmc/ (engines, decks,
# the ledger, generated sets such as decks/_return_rank.py, which no cache
# fingerprint covers, §0z279), this file, the run's parameters and metrics,
# and the interpreter and numpy versions (§0z119). Any change there and the
# store is not read. WHAT IT IS BLIND TO (§0z15): anything a game reads from
# outside those files. The spot check is the guard for that: a stored
# baseline is used only once `STORE_CHECK_GAMES` of its games, spread over
# the seeds, play back to the same rows and the same read masks.
STORE_CHECK_GAMES = 6
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORE_KEY_FILES = ("edhmc", os.path.join("tools", "ablation.py"))


def baseline_store_path(run) -> str:
    """`<cache>.baseline.npz`: one store per cache, so per deck, N, horizons
    and blank mode."""
    return run.cache[:-len(".json")] + ".baseline.npz"


def baseline_store_key(run) -> str:
    """The sha256 of everything the stored baseline depends on (see above)."""
    h = hashlib.sha256()
    h.update(repr((run.deck, run.n, tuple(run.horizons), run.prefix,
                   run.skip, tuple(run.metrics), sys.version,
                   np.__version__)).encode())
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
    return os.environ.get("ABLATE_KEEP_BASELINE", "1") == "1"


def save_baseline_store(run, baseline, reads) -> None:
    """Write the baseline and its read masks, atomically."""
    arrays = {f"col|{t}|{m}": baseline[t][m]
              for t in run.horizons for m in run.metrics}
    if reads is not None:
        arrays["reads"] = reads
    path = baseline_store_path(run)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        np.savez_compressed(fh, key=np.array(baseline_store_key(run)), **arrays)
    os.replace(tmp, path)


def load_baseline_store(run):
    """(baseline, reads) from the store, or None if there is none or its key
    is not this run's. Not yet checked: see `check_baseline_store`."""
    path = baseline_store_path(run)
    if not os.path.exists(path):
        return None
    try:
        with np.load(path, allow_pickle=False) as z:
            if str(z["key"]) != baseline_store_key(run):
                return None
            baseline = {t: {m: z[f"col|{t}|{m}"] for m in run.metrics}
                        for t in run.horizons}
            reads = z["reads"] if run.skip else None
    except (KeyError, ValueError, OSError):
        return None
    return baseline, reads


def check_baseline_store(run, baseline, reads) -> None:
    """Play `STORE_CHECK_GAMES` of the stored baseline's games again, spread
    over the seeds, and raise unless every metric at every horizon and every
    read mask is the stored one."""
    deck, commander = build_pending(run.deck)
    idx = sorted(set(np.linspace(0, run.n - 1, STORE_CHECK_GAMES)
                     .astype(int).tolist()))
    seen = [] if reads is not None else None
    got = play(run, deck, commander, idx, seen)
    bad = [f"{m} at T{t}" for t in run.horizons for m in run.metrics
           if not np.array_equal(got[t][m], baseline[t][m][idx])]
    if seen is not None and not np.array_equal(
            np.array(seen, dtype=np.int64).reshape(len(idx), -1), reads[idx]):
        bad.append("the read masks")
    if bad:
        raise RuntimeError(
            f"STORED BASELINE DOES NOT REPLAY (§0z280): {', '.join(bad[:4])} "
            f"differ at seeds {[5000 + i for i in idx]}. Something the games "
            f"read is outside the store's key; find it. Delete "
            f"{baseline_store_path(run)} (or set ABLATE_KEEP_BASELINE=0) to "
            f"measure the baseline again meanwhile.")


def drop_baseline_store(run) -> None:
    path = baseline_store_path(run)
    if os.path.exists(path):
        os.remove(path)


def share_of(costs, part) -> list:
    """The names in share `part` = (k, n) of `costs` {name: games it plays}:
    the dearest card goes to the share that has the least so far. Every
    session works it out from the same baseline, so together they cover each
    card once; `cache_manifest.merge_parts` checks that they did."""
    k, n = part
    load, mine = [0] * n, []
    for name in sorted(costs, key=lambda c: (-costs[c], c)):
        at = min(range(n), key=lambda j: (load[j], j))
        load[at] += costs[name] + SHARE_OVERHEAD
        if at == k - 1:
            mine.append(name)
    return mine


# What a card costs before its first game: small, and it keeps the cards that
# play no game from all landing in one share.
SHARE_OVERHEAD = 20


def ablation_stream(run, todo, procs, store=False):
    """Yield (card, {horizon: {metric: (diff, ci)}}) in completion order,
    preceded by (BASELINE_KEY, `baseline_record`) once the baseline is in.

    One pool measures the baseline; a second carries it to every worker in an
    initializer, so it crosses the process boundary once per worker rather than
    once per card. Breaking out of this generator closes both pools.

    `store` (`main` passes it): read the baseline from the store when it is
    this run's and replays, else measure it and write the store (§0z280).
    """
    store = store and store_enabled()
    stored = load_baseline_store(run) if store else None
    if stored is not None:
        check_baseline_store(run, *stored)
        print(f"  the baseline read from {baseline_store_path(run)} "
              f"(§0z280)", file=sys.stderr)
    if procs == 1:
        _worker_init(run, None)
        if stored is not None:
            _W["baseline"], _W["reads"] = stored
        else:
            _W["baseline"], _W["reads"] = measure_baseline(run, None, 1)
            if store:
                save_baseline_store(run, _W["baseline"], _W["reads"])
        yield BASELINE_KEY, baseline_record(_W["baseline"])
        for name in in_share(run, todo, _W["reads"]):
            yield _ablate_card(name)
        return

    if stored is not None:
        baseline, reads = stored
    else:
        with Pool(procs, initializer=_worker_init,
                  initargs=(run, None)) as scout:
            baseline, reads = measure_baseline(run, scout, procs)
        if store:
            save_baseline_store(run, baseline, reads)
    yield BASELINE_KEY, baseline_record(baseline)
    todo = longest_first(run, in_share(run, todo, reads), reads)
    with Pool(procs, initializer=_worker_init,
              initargs=(run, baseline, reads)) as work:
        yield from work.imap_unordered(_ablate_card, todo)


def games_to_play(run, deck, reads, name) -> int:
    """How many games ablating `name` plays: the ones its baseline read a
    field its blank differs on (`skipping_columns`), plus the audit games."""
    play_idx, audit = skip_plan(run, deck, blanked(run, deck, name), name,
                                reads)
    return len(play_idx) + len(audit)


def in_share(run, todo, reads) -> list:
    """`todo`, or with `run.part` the ones of it in this share. The shares are
    of the WHOLE deck, so a resumed session keeps the one it had."""
    if not run.part:
        return list(todo)
    deck, _ = build_pending(run.deck)
    mine = set(share_of({c.name: games_to_play(run, deck, reads, c.name)
                         for c in deck if not c.is_land}, run.part))
    return [n for n in todo if n in mine]


def longest_first(run, todo, reads) -> list:
    """`todo` with the cards that play the most games first.

    The pool hands out one card at a time in this order, so a heavy card
    dispatched last runs alone while the other workers sit idle; longest
    first, the run ends on the light ones. A card plays between a few
    hundred and all N games, so the difference is minutes on a slow deck.
    The ORDER CHANGES NO NUMBER: each card is a deterministic function of
    the deck and the seeds, and the cache is written in deck order (`main`).
    Ties keep deck order. Without the skip's read masks every card plays
    every game, and the order is left as it is."""
    if reads is None or len(todo) < 2:
        return list(todo)
    deck, _ = build_pending(run.deck)
    cost = {n: games_to_play(run, deck, reads, n) for n in todo}
    return sorted(todo, key=lambda n: -cost[n])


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
        cut = False
        try:
            for name, cell in stream:
                results[name] = cell
                if name == BASELINE_KEY:   # recorded with the first card's save
                    continue
                save()
                print(f"  done {len(results) - (BASELINE_KEY in results)}/"
                      f"{len(nonlands)}: {name}", file=sys.stderr)
                if time.time() - t0 > budget:
                    cut = True
                    break
        finally:
            stream.close()             # shuts the pools down on the way out
    if run.part and (not todo or not cut):
        # The stream ran out: this share is measured. Its rows are no table;
        # `cache_manifest --merge-shards` makes the one cache out of the parts.
        drop_baseline_store(run)
        rows = len(results) - (BASELINE_KEY in results)
        print(f"PART {run.part[0]}/{run.part[1]} COMPLETE: {rows} of "
              f"{len(nonlands)} cards")
        return
    remaining = [n for n in nonlands if n not in results]
    if not remaining:
        drop_baseline_store(run)       # its table is complete (§0z280)
    if remaining:
        print(f"\n{len(remaining)} cards still to do — rerun to resume.",
              file=sys.stderr)
        return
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
