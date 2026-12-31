#!/usr/bin/env python3
"""Search every one-card swap a deck's own card pool allows.

    python -m tools.swap_search karlov
    python -m tools.swap_search karlov --pool            # the pool, no games
    python -m tools.swap_search karlov --check           # is its result current?
    python -m tools.swap_search karlov --swaps="A>B;C>D" # cut > add: confirm these
    python -m tools.swap_search karlov --lock="Sol Ring;Land Tax"
    python -m tools.swap_search karlov --screen=20 --race=6,100 --tune=2,100 \\
        --confirm=2,200 --pods=100                       # a smoke run

WHAT IT PRINTS IS EVIDENCE, NOT A DECISION. A finalist is a head-to-head like
any other: file it SIMULATED in `edhmc/ledger/<deck>.py`; staging is the
owner's. Nothing here writes to the ledger or to a deck.

THE POOL
  adds  every nonland Card the deck's module or its ledger catalog defines
        that is not in the staged list. Left out, and printed with the reason:
        one Commander bars or nothing checked (§0z283), one the ledger
        REJECTED, one whose cost is outside the commander's colours, one
        the engine cannot see (`triage`'s BLIND), and one with a line of
        text nobody marked as played or left out (`tools.text_check`, §0z400).
  cuts  every nonland card of the staged list the ablation notes call
        MODEL-EVALUATED. A PARTLY MODELLED or MODEL-BLIND card is LOCKED:
        its low row is not evidence (§0z36), and a search left free to cut it
        would cut exactly the cards the model does not understand.
        `--lock=` keeps more.
  Lands are neither: the harness flatters a land cut.

THE FUNNEL, each stage on seeds no earlier one saw (§0z170)
  screen   every cut with every add, a few games each, scattered over many
           seeds (`scatter`). A swap's own 100 games say almost nothing; the
           grid does, because each add is met by every cut and each cut by
           every add. `fit_grid` reads a swap as its add's effect plus its
           cut's, and adds back the part of the remainder that is more than
           noise, so two cards that work together are not averaged away.
  race     the best of those on common seeds, at most PER_ADD cuts an add.
  tune     `priority` is typed by hand for a card nobody has played, and it is
           worth as much as a card (§0z44): each leading add at -2 and +2 in
           its best slot. A move is taken only past its own bar.
  confirm  the finalists, N=15,000, T10 and T20: THE NUMBER TO QUOTE. A tuned
           card is confirmed at both priorities. Finalists are compared with
           each other directly, on the same seeds, never by subtracting two
           rows (§0e).
  pods     the finalists again against a weaker and a stronger pod. A size
           moves with the pod (§0z195); a sign that turns is a warning.

THE CHECKS ON ITSELF. In every stage the first seeds are also played with one
card replaced by a copy of itself, and the whole output must be identical, or
the run stops. A swap that changed no game at all is reported as NOT APPLIED,
never as zero. The untouched list is played once a seed and shared by every
swap on it, which is sound because nothing in a game reads `cfg["watch"]` but
a counter; `tests/test_swap_search.py` holds a row to `run_ab`'s, game by game.

WHICH ENGINE IT IS A RESULT OF. It plays the live engine, so a change to the
rules, the pod, a deck's pilot, its cards or its staged swaps is in the next run
and in no earlier one. The first line of a result is its STAMP: the deck's
fingerprint (`cache_manifest.fingerprint`, every file that can move a game) and
the commit. `--check` compares it with the code as it is now, and so does
docs/STATUS.md. STALE is not wrong: it is about an engine that has moved. POOL
MOVED: the same games, but a card has since become one to add or to cut.

WHAT IT IS BLIND TO (§0z15)
  - An add that is PARTLY modelled is a floor, and one with an uncharged
    drawback is a CEILING. The first is marked; the second is known only in
    prose: read `python -m edhmc.pending --card NAME` before believing one.
  - The PILOT. A card the engine plays badly reads as a good cut, and every
    add in its slot as a good add: karlov's first run paid two finalists for
    the Aetherflux Reservoir's misplay (§0z410). When finalists share a cut,
    audit how that card is played first.
  - One swap at a time. Two finalists together are their own measurement, and
    so is any swap after another is staged (§0z27): run it again.
  - The incumbents' priorities are not re-tuned
    (`diagnostics/run_priority_sweep.py` does that).
  - The best list THIS pilot can play against THIS pod, from cards somebody
    has implemented. A card nobody has written down is not in the pool.

Finished stages are kept in results/.swap_search/ (untracked), keyed on the
code, the arms and the seeds, so a cut run resumes at the stage it had reached.
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import os
import platform
import random
import re
import signal
import subprocess
import sys
import time
from multiprocessing import Pool

import numpy as np

from edhmc import pending as P
from edhmc.engine import Card
from edhmc.experiment import DEFAULT_CFG, _swap_many
from edhmc.registry import DECKS
from tools import ablation, text_check, triage
from tools.cache_manifest import fingerprint
from tools.card_notes import KNOWN_BLIND, SCRIPTED_BY_DECK, partly_for

HORIZONS = (10, 20)
STORE = os.path.join("results", ".swap_search")
# Below this: the tables' (5000 to 19999), the diagnostics' and the screen's. And
# `tools.tune` fits the casting orders on 2000000 on: there the cards of the list
# would be playing the games their priorities were picked on.
SEED0 = 7_000_000
BLOCK = 100_000              # seeds a stage may use; the next starts after them
STAGES = ("screen", "race", "tune", "confirm", "weaker pod", "stronger pod")
PODS = {"weaker pod": {"pod_brackets": (2, 2, 3)},
        "stronger pod": {"pod_brackets": (3, 4, 4)}}
ARMS_PER_SEED = 8            # swaps that share one untouched game in the screen
PER_ADD = 4                  # cuts an add may bring to the race
DELTA = 2.0                  # §0z44's step for a priority
NOOP_SEEDS = 24              # seeds a stage also plays with a copy of a card
CHUNK_GAMES = 400            # about ten seconds of one worker
CHUNK_TIMEOUT = 900          # a hung job is a failure, not a slow one (§0z37)


@dataclasses.dataclass(frozen=True)
class Swap:
    cut: str
    add: str
    delta: float = 0.0       # moved from the add's written priority

    def __str__(self):
        at = f" (priority {self.delta:+g})" if self.delta else ""
        return f"-{self.cut} +{self.add}{at}"


# ---------------------------------------------------------------- the stamp --

STAMP = re.compile(r"^ENGINE (\w+) of (\w+), at (\S+)", re.M)


def stamp(deck_name) -> str:
    """One line: which engine, list and interpreter a result is of."""
    def git(*args):
        return subprocess.run(["git", *args], capture_output=True, text=True,
                              check=True).stdout.strip()
    try:
        at = git("rev-parse", "--short", "HEAD")
        at += "+edits" if git("status", "--porcelain", "-uno", "--", "edhmc",
                              "tools") else ""
    except (OSError, subprocess.CalledProcessError):
        at = "unknown"
    return (f"ENGINE {fingerprint(deck_name)[0]} of {deck_name}, at {at}, "
            f"python {platform.python_version()}, "
            f"{time.strftime('%Y-%m-%d', time.gmtime())}")


def result_path(deck_name) -> str:
    return os.path.join("results", f"swap_search_{deck_name}.txt")


def currency(deck_name, text=None):
    """(state, engine it was played on, engine now): CURRENT, STALE, POOL MOVED
    (the same engine, other cards to choose from) or UNSTAMPED; None with no
    result on disk."""
    if text is None:
        if not os.path.exists(result_path(deck_name)):
            return None
        with open(result_path(deck_name), encoding="utf-8") as fh:
            text = fh.read()
    live, found = fingerprint(deck_name)[0], STAMP.search(text)
    if not found:
        return "UNSTAMPED", "", live
    if found[1] != live:
        return "STALE", found[1], live
    same = "\n".join(pool_lines(deck_name, *pool(deck_name))) in text
    return ("CURRENT" if same else "POOL MOVED"), found[1], live


# ----------------------------------------------------------------- the pool --

def defined_cards(deck_name) -> dict:
    """{name: Card} for every Card the deck's module or its catalog defines."""
    module, catalog = P.DECKS[deck_name]
    out = {}

    def walk(v, depth=0):
        if isinstance(v, Card):
            out.setdefault(v.name, v)
        elif depth < 3 and isinstance(v, dict):
            for x in v.values():
                walk(x, depth + 1)
        elif depth < 3 and isinstance(v, (list, tuple, set, frozenset)):
            for x in v:
                walk(x, depth + 1)
    walk(catalog)
    for key, v in vars(module).items():
        if not key.startswith("__"):
            walk(v)
    return out


def model_of(deck_name, name, partly) -> str:
    """What the ablation notes say of a card: evaluated, partly, blind or, for
    a card no table has held, unclassified."""
    if name in KNOWN_BLIND[deck_name]:
        return "blind"
    if name in partly:
        return "partly"
    return ("evaluated" if name in SCRIPTED_BY_DECK[deck_name]
            else "unclassified")


def why_not(deck_name, card, rejected, marks) -> str:
    """Why this card may not be added, or ""."""
    if card.name in P.NOT_COMMANDER_LEGAL:
        return "not legal in Commander"
    if card.name not in P.LEGALITY_CHECKED:
        return "its legality was never checked (tools.audit_cards)"
    if card.name in rejected:
        return "REJECTED in the ledger"
    if {c for c in card.cost if c in "WUBRG"} - DECKS[deck_name].identity:
        return "outside the commander's colours"
    if triage.structural_verdict(card, deck_name) == "BLIND":
        return "the engine cannot see it"
    if marks and text_check.card_faults(card, marks.get(card.name, []),
                                        deck_name):
        return "a line of its text is not marked (tools.text_check)"
    return ""


def pool(deck_name, lock=()):
    """(cuts, adds, left_out, locked): names, {name: Card}, {name: reason} and
    {name: reason}. Lands are in none of them."""
    deck, commander = P.build_pending(deck_name)
    here = {c.name for c in deck} | {commander.name}
    cards = defined_cards(deck_name)
    partly = partly_for(deck_name, list(deck) + list(cards.values()))
    rejected = {n for d, n in P.funnel()["REJECTED"] if d == deck_name}
    stray = set(lock) - here
    if stray:
        raise SystemExit(f"--lock names {sorted(stray)}, not in {deck_name}")
    cuts, locked = [], {}
    for c in deck:
        if c.is_land:
            continue
        model = model_of(deck_name, c.name, partly)
        if model != "evaluated":
            locked[c.name] = model
        elif c.name in lock:
            locked[c.name] = "--lock"
        else:
            cuts.append(c.name)
    adds, left_out, marks = {}, {}, text_check.load(deck_name)
    for name, c in sorted(cards.items()):
        if name in here or c.is_land:
            continue
        why = why_not(deck_name, c, rejected, marks)
        if why:
            left_out[name] = why
        else:
            adds[name] = c
    return cuts, adds, left_out, locked


def pool_lines(deck_name, cuts, adds, left_out, locked) -> list:
    """The pool as a result prints it, every name in it."""
    out = [f"SWAP SEARCH, {deck_name}, the staged list. {len(cuts)} cards may "
           f"be cut, {len(locked)} are locked, {len(adds)} may be added.",
           f"  may be cut: {', '.join(cuts)}"]
    out += [f"  locked, {why}: "
            + ", ".join(n for n, w in locked.items() if w == why)
            for why in sorted(set(locked.values()))]
    out.append(f"  may be added: {', '.join(adds)}")
    return out + [f"  left out: {n} -- {why}" for n, why in left_out.items()]


def ledger_note(deck_name, swap) -> str:
    """What the ledger already says about this very swap."""
    for state, records in (("WITHDRAWN", P.WITHDRAWN),
                           ("SIMULATED", P.SIMULATED)):
        for r in records:
            if (r.deck, r.remove, r.add) == (deck_name, swap.cut, swap.add):
                return f"{state} {getattr(r, 'measured', '') or r.staged}"
    return ""


# ---------------------------------------------------------------- the seeds --

def block(stage, seed0=SEED0) -> int:
    """Where a stage's seeds start. No two stages share one."""
    return seed0 + STAGES.index(stage) * BLOCK


def scatter(arms, n, first, per_seed=ARMS_PER_SEED) -> list:
    """[(seed, arm indices)]: every arm on `n` different seeds, `per_seed` of
    them to a seed, dealt afresh each time round. Were all the arms on the same
    seeds, a cut that was lucky there would be lucky with every add, and the
    grid would have learnt nothing by asking it of each."""
    rng, plan = random.Random(first), []
    for _ in range(n):
        order = list(range(len(arms)))
        rng.shuffle(order)
        for i in range(0, len(order), per_seed):
            plan.append((first + len(plan), tuple(order[i:i + per_seed])))
    return plan


def common(arms, n, first) -> list:
    """[(seed, arm indices)]: every arm on the same `n` seeds, so any two of
    them can be compared with each other."""
    return [(first + i, tuple(range(len(arms)))) for i in range(n)]


# ---------------------------------------------------------------- the games --

_W = {}


def swapped(deck, adds, swap) -> list:
    """The list with one slot changed IN PLACE, which is what pairs the rest."""
    card = adds[swap.add]
    if swap.delta:
        card = dataclasses.replace(card, priority=card.priority + swap.delta)
    return _swap_many(deck, [swap.cut], [card])


def noop_deck(deck) -> list:
    """The same list, its first nonland card replaced by a copy of itself."""
    c = next(c for c in deck if not c.is_land)
    return _swap_many(deck, [c.name], [dataclasses.replace(c)])


def _init(deck_name, arms, over):
    deck, commander = P.build_pending(deck_name)
    adds = defined_cards(deck_name)
    _W.update(sim=DECKS[deck_name].sim, deck=deck, commander=commander,
              lists=[swapped(deck, adds, a) for a in arms], arms=arms,
              noop=noop_deck(deck),
              cfg=dict(DEFAULT_CFG, turns=max(HORIZONS), watch=frozenset(),
                       snapshot_rounds=tuple(h for h in HORIZONS
                                             if h != max(HORIZONS)), **over))


def _game(deck, seed, what) -> dict:
    """One game's whole output. What it raises is raised with its seed, and
    never as a `StopIteration`, which a pool reads as its own end (§0z370)."""
    try:
        return _W["sim"](deck, _W["commander"], _W["cfg"], seed)
    except Exception as err:
        raise RuntimeError(f"{what}, seed {seed}: {err!r}") from err


def won(out) -> list:
    """[won by T10, won by T20] of one game's output."""
    return [float((out if h == max(HORIZONS) else out["at_rounds"][h])["won"])
            for h in HORIZONS]


def _alarm(_sig, _frame):
    raise TimeoutError(f"a chunk of games took over {CHUNK_TIMEOUT}s")


def _chunk(args):
    """[(untouched row, [(arm, row, changed), ...])] for a run of the plan."""
    at, part, noops = args
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(CHUNK_TIMEOUT)
    try:
        out = []
        for i, (seed, arms) in enumerate(part):
            base = _game(_W["deck"], seed, "the list as it stands")
            if at + i < noops and _game(_W["noop"], seed, "NOOP") != base:
                raise RuntimeError(
                    f"NOOP CHANGED A GAME at seed {seed}: a card's copy plays "
                    f"unlike the card, so no row of this run means anything")
            rows = []
            for a in arms:
                got = _game(_W["lists"][a], seed, str(_W["arms"][a]))
                rows.append((a, won(got), got != base))
            out.append((won(base), rows))
        return at, out
    finally:
        signal.alarm(0)


@dataclasses.dataclass
class Rows:
    """A stage's games: `base[seed index]`, and for each arm the seed indices
    it was played on, its rows there, and how many games it changed."""
    base: np.ndarray
    at: list
    rows: list
    changed: list

    def diff(self, a, h=max(HORIZONS)) -> np.ndarray:
        """Arm `a` minus the untouched list, game by game, at horizon `h`."""
        k = HORIZONS.index(h)
        return self.rows[a][:, k] - self.base[self.at[a], k]


def stage_key(deck_name, arms, plan, over) -> str:
    code = ablation.store_key(ablation.Run(deck_name, len(plan), HORIZONS), ())
    with open(__file__, "rb") as fh:
        mine = hashlib.sha256(fh.read()).hexdigest()
    text = repr((code, mine, arms, plan, sorted(over.items())))
    return hashlib.sha256(text.encode()).hexdigest()[:20]


def play(deck_name, arms, plan, over=None, procs=None, label="",
         store=True) -> Rows:
    """Play a stage's plan, or read it back if this exact stage is on disk."""
    over, arms = dict(over or {}), list(arms)
    path = os.path.join(STORE, stage_key(deck_name, arms, plan, over) + ".npz")
    if store and os.path.exists(path):
        with np.load(path) as z:
            print(f"  {label}: read from {path}", file=sys.stderr)
            return Rows(z["base"], [z[f"at{a}"] for a in range(len(arms))],
                        [z[f"rows{a}"] for a in range(len(arms))],
                        z["changed"].tolist())
    width = max(1, CHUNK_GAMES // (1 + max(len(a) for _, a in plan)))
    jobs = [(i, plan[i:i + width], NOOP_SEEDS)
            for i in range(0, len(plan), width)]
    games = sum(1 + len(a) for _, a in plan)
    t0 = last = time.time()
    done, procs = {}, procs or os.cpu_count() or 1
    print(f"  {label}: {games:,} games", file=sys.stderr)
    with Pool(min(procs, len(jobs)), _init, (deck_name, arms, over)) as workers:
        for at, out in workers.imap_unordered(_chunk, jobs):
            done[at] = out
            if time.time() - last > 60:
                last = time.time()
                share = len(done) / len(jobs)
                print(f"  {label}: {share:4.0%}, about "
                      f"{(last - t0) * (1 / share - 1) / 60:.0f} min left",
                      file=sys.stderr)
    flat = [x for at in sorted(done) for x in done[at]]
    if len(flat) != len(plan):
        raise RuntimeError(f"{label}: {len(flat)} of {len(plan)} seeds came "
                           f"back (§0z370)")
    at, rows = [[] for _ in arms], [[] for _ in arms]
    changed = [0] * len(arms)
    for i, (_, played) in enumerate(flat):
        for a, row, moved in played:
            at[a].append(i)
            rows[a].append(row)
            changed[a] += moved
    got = Rows(np.array([b for b, _ in flat]),
               [np.array(x, dtype=np.int64) for x in at],
               [np.array(x, float) for x in rows], changed)
    print(f"  {label}: {(time.time() - t0) / 60:.1f} min", file=sys.stderr)
    if store:
        os.makedirs(STORE, exist_ok=True)
        with open(path + ".tmp", "wb") as fh:
            np.savez_compressed(
                fh, base=got.base, changed=np.array(got.changed),
                **{f"at{a}": x for a, x in enumerate(got.at)},
                **{f"rows{a}": x for a, x in enumerate(got.rows)})
        os.replace(path + ".tmp", path)
    return got


# --------------------------------------------------------------- the reading --

def bar(d) -> float:
    """The 95% half-width of a mean of paired differences (`ablation.paired`)."""
    return float(1.96 * d.std(ddof=1) / np.sqrt(len(d)))


def fit_grid(raw, noise):
    """(estimate of every swap, share of the remainder kept).

    `raw[cut, add]` is each swap's own mean and `noise` the variance of one.
    The estimate is the add's average plus the cut's average, plus the share of
    what is left over that its spread says is real: 0 when the remainder is no
    wider than noise, 1 when noise is nothing."""
    raw = np.asarray(raw, float)
    n_cut, n_add = raw.shape
    plain = (raw.mean(0, keepdims=True) + raw.mean(1, keepdims=True)
             - raw.mean())
    df = (n_cut - 1) * (n_add - 1)
    if not df:
        return raw.copy(), 1.0
    rest = raw - plain
    spread = float((rest ** 2).sum() / df)
    keep = max(0.0, spread - noise) / spread if spread > 0 else 0.0
    return plain + keep * rest, keep


def shortlist(swaps, est, k, per_add=PER_ADD) -> list:
    """The best `k` swaps by estimate, at most `per_add` of them for one add."""
    out, used = [], {}
    for i in np.argsort(-np.asarray(est), kind="stable"):
        s = swaps[i]
        if used.get(s.add, 0) < per_add:
            used[s.add] = used.get(s.add, 0) + 1
            out.append(s)
        if len(out) == k:
            break
    return out


def pick_delta(gains) -> float:
    """The priority move to take, from {delta: paired gain over no move, game
    by game}: the best of those past their own bar, else none."""
    good = {d: g.mean() for d, g in gains.items() if g.mean() > bar(g)}
    return max(good, key=good.get) if good else 0.0


def cell(d) -> str:
    m, b = float(d.mean()), bar(d)
    return f"{m:+.4f} +-{b:.4f}{'*' if abs(m) > b else ' '}"


# --------------------------------------------------------------- the stages --

def note(changed, text="") -> str:
    return "NOT APPLIED: it changed no game" if not changed else text


def screen(deck_name, cuts, adds, n, seed0, procs):
    swaps = [Swap(c, a) for c in cuts for a in adds]
    got = play(deck_name, swaps, scatter(swaps, n, block("screen", seed0)),
               procs=procs, label="screen")
    d = [got.diff(i) for i in range(len(swaps))]
    shape = (len(cuts), len(adds))
    raw = np.array([x.mean() for x in d]).reshape(shape)
    noise = float(np.mean([x.var(ddof=1) / len(x) for x in d]))
    est, keep = fit_grid(raw, noise)
    print(f"\nSCREEN: {len(cuts)} cuts x {len(adds)} adds = {len(swaps)} swaps, "
          f"{n} games each, T{max(HORIZONS)}.\nEach add averaged over every "
          f"cut, each cut over every add; {keep:.0%} of what neither explains "
          f"is kept.")
    by = np.array(d, dtype=float).reshape(*shape, n)
    for title, names, axis in (("add", list(adds), 0), ("cut", cuts, 1)):
        mean = by.mean(axis=(axis, 2))
        half = 1.96 * by.std(axis=(axis, 2)) / np.sqrt(by.shape[axis] * n)
        order = np.argsort(-mean, kind="stable")
        shown = order if title == "add" else order[:12]
        print(f"  {title:<34} win rate, over the {'cuts' if axis == 0 else 'adds'}"
              + ("" if len(shown) == len(order)
                 else f"   (the best {len(shown)} of {len(order)})"))
        for i in shown:
            print(f"  {names[i]:<34} {mean[i]:+.4f} +-{half[i]:.4f}")
    return swaps, est.ravel()


def race(deck_name, swaps, n, seed0, procs):
    got = play(deck_name, swaps, common(swaps, n, block("race", seed0)),
               procs=procs, label="race")
    order = sorted(range(len(swaps)), key=lambda i: -got.diff(i).mean())
    print(f"\nRACE: {len(swaps)} swaps, N={n:,} on common seeds.")
    for i in order[:15]:
        print(f"  {str(swaps[i]):<62} T10 {cell(got.diff(i, 10))}  "
              f"T20 {cell(got.diff(i))} {note(got.changed[i])}")
    return [swaps[i] for i in order if got.changed[i]]


def best_per_add(ranked, k) -> list:
    out = {}
    for s in ranked:
        out.setdefault(s.add, s)
    return list(out.values())[:k]


def tune(deck_name, leaders, n, seed0, procs) -> list:
    arms = [dataclasses.replace(s, delta=x) for s in leaders
            for x in (0.0, -DELTA, DELTA)]
    got = play(deck_name, arms, common(arms, n, block("tune", seed0)),
               procs=procs, label="tune")
    print(f"\nTUNE: each leading add {DELTA:g} either side of its written "
          f"priority, N={n:,}, T{max(HORIZONS)}, against the same swap unmoved.")
    out = []
    for i, s in enumerate(leaders):
        zero = got.diff(3 * i)
        gains = {arms[3 * i + j].delta: got.diff(3 * i + j) - zero
                 for j in (1, 2)}
        take = pick_delta(gains)
        print(f"  {s.add:<34} " + "  ".join(
            f"{x:+g}: {cell(g)}" for x, g in gains.items())
            + f"  -> {f'{take:+g}' if take else 'as written'}")
        out.append(dataclasses.replace(s, delta=take))
    return out


def confirm(deck_name, finalists, n, seed0, procs) -> list:
    """The finalists, and each tuned one as written beside it. Returns the arms
    worth putting to another pod: past their bar at T20."""
    arms = []
    for s in finalists:
        arms.append(s)
        if s.delta:
            arms.append(dataclasses.replace(s, delta=0.0))
    got = play(deck_name, arms, common(arms, n, block("confirm", seed0)),
               procs=procs, label="confirm")
    k = HORIZONS.index(max(HORIZONS))
    first = block("confirm", seed0)
    print(f"\nCONFIRM: N={n:,}, seeds {first}..{first + n - 1}, which chose "
          f"nothing above. The list as it stands wins "
          f"{got.base[:, 0].mean():.4f} at T10, {got.base[:, k].mean():.4f} at "
          f"T20.  * = past its bar.")
    partly = partly_for(deck_name, list(defined_cards(deck_name).values()))
    for i, s in enumerate(arms):
        about = [f"the add is {model_of(deck_name, s.add, partly)}",
                 ledger_note(deck_name, s)]
        print(f"  {str(s):<62} T10 {cell(got.diff(i, 10))}  "
              f"T20 {cell(got.diff(i))}  "
              f"{note(got.changed[i], '; '.join(x for x in about if x))}")
    for cut in dict.fromkeys(s.cut for s in finalists):
        if len({s.add for s in finalists if s.cut == cut}) > 1:
            print(f"  ** {cut} is cut by more than one finalist: check how the "
                  f"engine PLAYS it before believing them (§0z410).")
    order = sorted(range(len(arms)), key=lambda i: -got.diff(i).mean())
    if len(order) > 1:
        top = order[0]
        print(f"\n  The first against each other one, game by game at T20:\n"
              f"    {arms[top]}")
        for i in order[1:]:
            same = ("the same slot" if arms[i].cut == arms[top].cut
                    else "another slot")
            print(f"    beats {str(arms[i]):<60} by "
                  f"{cell(got.diff(top) - got.diff(i))} ({same})")
    return [arms[i] for i in order if got.diff(i).mean() > bar(got.diff(i))]


def other_pods(deck_name, arms, n, seed0, procs) -> None:
    print(f"\nOTHER PODS: the confirmed swaps, N={n:,}, T{max(HORIZONS)}. A size "
          f"moves with the pod; a sign that turns is a warning.")
    for name, over in PODS.items():
        got = play(deck_name, arms, common(arms, n, block(name, seed0)), over,
                   procs, name)
        print(f"  {name}, brackets {over['pod_brackets']}: the list wins "
              f"{got.base[:, -1].mean():.4f}")
        for i, s in enumerate(arms):
            d = got.diff(i)
            turned = "  ** THE SIGN TURNS **" if d.mean() < -bar(d) else ""
            print(f"    {str(s):<60} {cell(d)}{turned}")


def pair(text):
    k, n = (int(x) for x in text.split(","))
    return k, n


def named(text, cuts, adds) -> list:
    """The swaps of "cut > add; cut > add", each of them from the pool."""
    out = [Swap(*(x.strip() for x in one.split(">")))
           for one in text.split(";") if one.strip()]
    bad = [str(s) for s in out if s.cut not in cuts or s.add not in adds]
    if bad:
        raise SystemExit(f"not in the pool (--pool prints it): {', '.join(bad)}")
    return out


def parse(argv):
    ap = argparse.ArgumentParser(
        prog="python -m tools.swap_search",
        description="Search every one-card swap of a deck's own card pool.")
    ap.add_argument("deck", choices=sorted(DECKS))
    ap.add_argument("--pool", action="store_true",
                    help="print the pool and stop")
    ap.add_argument("--check", action="store_true",
                    help="is the deck's result of the engine as it is now?")
    ap.add_argument("--lock", default="", help="cards never to cut, ; between")
    ap.add_argument("--swaps", default="",
                    help='only confirm these: "cut > add; cut > add"')
    ap.add_argument("--screen", type=int, default=100, metavar="N",
                    help="games a swap")
    ap.add_argument("--race", type=pair, default=(40, 1500), metavar="K,N")
    ap.add_argument("--tune", type=pair, default=(6, 3000), metavar="K,N")
    ap.add_argument("--confirm", type=pair, default=(4, 15000), metavar="K,N")
    ap.add_argument("--pods", type=int, default=5000, metavar="N")
    ap.add_argument("--seed0", type=int, default=SEED0)
    ap.add_argument("-j", type=int, default=None, metavar="WORKERS")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    o = parse(argv)
    if o.check:
        state = currency(o.deck)
        if state is None:
            print(f"{o.deck}: no result at {result_path(o.deck)}")
            return 1
        print(f"{result_path(o.deck)}: {state[0]} (played on "
              f"{state[1] or 'an engine it does not name'}; the engine is now "
              f"{state[2]})")
        return 0 if state[0] == "CURRENT" else 1
    lock = tuple(x.strip() for x in o.lock.split(";") if x.strip())
    cuts, adds, left_out, locked = pool(o.deck, lock)
    print(stamp(o.deck))
    print("\n".join(pool_lines(o.deck, cuts, adds, left_out, locked)))
    if o.pool:
        return 0
    if not adds or not cuts:
        print("nothing to search")
        return 1
    deck, commander = P.build_pending(o.deck)
    text_check.refuse(o.deck, deck)
    for a in adds:                       # 99 cards, singleton, legal
        P.validate(swapped(deck, adds, Swap(cuts[0], a)), commander)
    k_race, n_race = o.race
    k_tune, n_tune = o.tune
    k_final, n_final = o.confirm
    for n in (o.screen * -(-len(cuts) * len(adds) // ARMS_PER_SEED), n_race,
              n_tune, n_final, o.pods):
        if n > BLOCK:
            raise SystemExit(f"{n:,} seeds is more than a stage's {BLOCK:,}")
    if o.swaps:
        final = named(o.swaps, cuts, adds)
    else:
        swaps, est = screen(o.deck, cuts, adds, o.screen, o.seed0, o.j)
        ranked = race(o.deck, shortlist(swaps, est, k_race), n_race, o.seed0,
                      o.j)
        leaders = best_per_add(ranked, max(k_tune, k_final))
        final = tune(o.deck, leaders[:k_tune], n_tune, o.seed0, o.j)[:k_final]
    held = confirm(o.deck, final, n_final, o.seed0, o.j)
    if held and o.pods:
        other_pods(o.deck, held, o.pods, o.seed0, o.j)
    print(f"\n{len(held)} swap(s) past their bar at T20 on fresh seeds. "
          f"Evidence, not a decision: file one SIMULATED in "
          f"edhmc/ledger/{o.deck}.py.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
