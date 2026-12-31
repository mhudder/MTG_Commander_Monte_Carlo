#!/usr/bin/env python3
"""The swap search (`tools/swap_search.py`, §0z410) measures what it says.

    python -m tests.test_swap_search
    python -m tests.test_swap_search --mutate   # 9 mutations, exact sets

CASES
  A  only a MODEL-EVALUATED nonland may be cut, in every active deck: no
     PARTLY, no MODEL-BLIND card, no land
  B  `lock` keeps an evaluated card too, and refuses a name not in the list
  C  no add is in the list, a land, barred in Commander, REJECTED in the
     ledger, outside the colours or invisible to the engine -- and karlov's
     pool still leaves out Pearl Collector and Heliod, with the reason
  D  a swap's rows are `run_ab`'s, game by game, at T20 and at T10
  E  a tuned swap puts the add in its slot at the moved priority, and its rows
     are `run_ab`'s with the add at that priority
  F  NOOP: a card's copy that plays unlike the card stops the run
  G  `scatter` puts every arm on n different seeds, none twice on one seed
  H  no two stages share a seed, at the most seeds a stage may have
  I  `fit_grid`: a grid of pure sums comes back as it is; a grid with no noise
     too, whatever is in it; and on a noisy grid of sums the estimate is
     nearer the truth than each swap's own mean
  J  `shortlist` takes the best, and no more than `per_add` for one add
  K  a priority move inside its bar is not taken, one past it is, and of two
     the better
  L  a swap that changed no game is reported as NOT APPLIED
  M  an exact stage is read back from disk, and the same stage under another
     pod, or on other seeds, is not

  N  no add has a line of text nobody marked, and one whose marks are taken
     away is left out with the reason
  O  a result is CURRENT under the engine and the pool it was played on, STALE
     once the engine's fingerprint moves, POOL MOVED once a card to add does,
     and UNSTAMPED without its first line
  P  `--swaps` names swaps of the pool, and refuses a cut or an add that is
     not in it

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  every card reads as evaluated                                     -> A
  the swapped-in card goes to the end of the list, not the slot     -> D, E
  the priority move is dropped on the way to the deck               -> E
  every stage starts at the same seed                               -> H
  `fit_grid` returns each swap's own mean                           -> I
  the best priority move is taken whatever its bar                  -> K
  no text is ever unmarked                                          -> N
  a stamped result is always CURRENT                                -> O
  a named swap is not looked up in the pool                         -> P

UNMUTATED (§0z15): B, C, G, J, L and M are neighbours; F is itself a mutation
(the copy is made unlike its card, and the run must stop).
"""
import dataclasses
import os
import sys
import tempfile
import types

import numpy as np

from edhmc import pending as P
from edhmc.experiment import run_ab
from edhmc.registry import ACTIVE, DECKS
from tools import swap_search as S
from tools.card_notes import KNOWN_BLIND, partly_for

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECK = "karlov"
SWAP = S.Swap("Syr Konrad, the Grim", "Liliana the Faultless")
# Seeds where, on the day this was written, both the swap and the priority move
# change who wins: 40 seeds from 31000 held neither, and a dropped priority move
# passed E.
SEED, N = 31_200, 26


def check(label, ok, detail=""):
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   {detail}"))


def raises(fn, kind):
    try:
        fn()
    except kind as err:
        return str(err) or kind.__name__
    return ""


def rows_as_run_ab(swap, priority=None):
    """Do `play`'s rows for `swap` equal `run_ab`'s, at both horizons?"""
    got = S.play(DECK, [swap], S.common([swap], N, SEED), procs=2,
                 label="test", store=False)
    deck, commander = P.build_pending(DECK)
    card = S.defined_cards(DECK)[swap.add]
    if priority is not None:
        card = dataclasses.replace(card, priority=priority)
    a, b, _ = run_ab(deck, commander, swap.cut, card, n=N, base_seed=SEED,
                     cfg={"snapshot_rounds": (10,)}, turns=20,
                     sim=DECKS[DECK].sim)
    ok = got.changed[0] > 0
    for h, of in ((20, lambda r: r), (10, lambda r: r["at_rounds"][10])):
        want = np.array([of(y)["won"] - of(x)["won"] for x, y in zip(a, b)],
                        float)
        ok &= bool((got.diff(0, h) == want).all())
    return ok


def cases():
    PASS.clear()
    FAIL.clear()

    pools, bad = {d: S.pool(d) for d in ACTIVE}, []
    for d, (cuts, _, _, _) in pools.items():
        deck, _ = P.build_pending(d)
        lands = {c.name for c in deck if c.is_land}
        bad += [f"{d}: {c}" for c in cuts if c in lands
                or c in KNOWN_BLIND[d] or c in partly_for(d, deck)]
    check("A only evaluated nonlands may be cut", not bad, bad[:4])

    first = pools[DECK][0][0]
    check("B lock keeps a card, and refuses a stranger",
          first not in S.pool(DECK, (first,))[0]
          and "Black Lotus" in raises(
              lambda: S.pool(DECK, ("Black Lotus",)), SystemExit))

    bad = []
    for d, (_, adds, _, _) in pools.items():
        here = {c.name for c in P.build_pending(d)[0]}
        dead = {n for dk, n in P.funnel()["REJECTED"] if dk == d}
        bad += [f"{d}: {n}" for n, c in adds.items()
                if n in here or c.is_land or n in dead
                or n in P.NOT_COMMANDER_LEGAL
                or ({x for x in c.cost if x in "WUBRG"} - DECKS[d].identity)
                or S.triage.structural_verdict(c, d) == "BLIND"]
    out = pools[DECK][2]
    check("C what may be added", not bad and pools[DECK][1]
          and "not legal" in out.get("Pearl Collector", "")
          and "REJECTED" in out.get("Heliod, Sun-Crowned", ""), bad[:4])

    check("D a swap's rows are run_ab's", rows_as_run_ab(SWAP))
    tuned, cards = dataclasses.replace(SWAP, delta=-6.0), S.defined_cards(DECK)
    low = cards[SWAP.add].priority - 6.0
    slot = next(c for c in S.swapped(P.build_pending(DECK)[0], cards, tuned)
                if c.name == SWAP.add)
    check("E a tuned swap plays the add at that priority",
          slot.priority == low and rows_as_run_ab(tuned, low))

    real = S.noop_deck
    S.noop_deck = lambda deck: S._swap_many(
        deck, [SWAP.cut], [S.defined_cards(DECK)[SWAP.add]])
    try:
        said = raises(lambda: S.play(DECK, [SWAP], S.common([SWAP], 24, SEED),
                                     procs=2, label="test", store=False),
                      RuntimeError)
    finally:
        S.noop_deck = real
    check("F a copy that plays unlike its card stops the run",
          "NOOP CHANGED A GAME" in said, said)

    arms = list(range(45))
    plan = S.scatter(arms, 30, 7_000)
    on = {a: [s for s, x in plan if a in x] for a in arms}
    check("G scatter: n different seeds an arm",
          all(len(v) == len(set(v)) == 30 for v in on.values())
          and all(len(x) == len(set(x)) <= S.ARMS_PER_SEED for _, x in plan)
          and len({s for s, _ in plan}) == len(plan))

    starts = [S.block(x) for x in S.STAGES]
    check("H no two stages share a seed",
          all(b - a >= S.BLOCK for a, b in zip(starts, starts[1:])), starts)

    rng = np.random.default_rng(3)
    sums = rng.normal(0, .01, (1, 16)) - rng.normal(0, .01, (44, 1))
    odd = sums + rng.normal(0, .01, sums.shape)
    noisy = sums + rng.normal(0, .02, sums.shape)
    est, _ = S.fit_grid(noisy, .02 ** 2)
    miss = [float(((x - sums) ** 2).mean() ** .5) for x in (est, noisy)]
    check("I fit_grid", np.allclose(S.fit_grid(sums, 1e-6)[0], sums)
          and np.allclose(S.fit_grid(odd, 0.0)[0], odd)
          and miss[0] < miss[1] / 2, miss)

    swaps = [S.Swap(c, a) for a in "xyz" for c in "123456"]
    est = [9, 8, 7, 6, 5, 4] + [3, 2, 1, 0, 0, 0] + [0] * 6
    got = [(s.cut, s.add) for s in S.shortlist(swaps, est, 6, per_add=4)]
    check("J shortlist", got == [("1", "x"), ("2", "x"), ("3", "x"),
                                 ("4", "x"), ("1", "y"), ("2", "y")], got)

    flat = np.tile([1.0, -1.0], 500)
    check("K a priority move is taken only past its bar",
          S.pick_delta({-2.0: flat + .01, 2.0: flat - .01}) == 0.0
          and S.pick_delta({-2.0: flat + .01, 2.0: flat * .1 + .05}) == 2.0
          and S.pick_delta({-2.0: flat * .1 + .09,
                            2.0: flat * .1 + .05}) == -2.0)

    check("L a swap that changed nothing says so",
          "NOT APPLIED" in S.note(0, "x") and S.note(3, "x") == "x")

    who, load = "Dr. Beverly Crusher", S.text_check.load
    unmarked = [n for d in ACTIVE for n, c in pools[d][1].items()
                if S.text_check.card_faults(c, load(d).get(n, []), d)]
    S.text_check.load = lambda d: {n: m for n, m in load(d).items() if n != who}
    try:
        _, adds, out, _ = S.pool(DECK)
    finally:
        S.text_check.load = load
    check("N unmarked text keeps a card out", not unmarked
          and who in pools[DECK][1] and who not in adds
          and "not marked" in out.get(who, ""), unmarked[:4])

    text = "\n".join([S.stamp(DECK), *S.pool_lines(DECK, *pools[DECK])])
    said, real = [S.currency(DECK, text)[0]], S.fingerprint
    S.fingerprint = lambda d: ("0123456789abcdef", [])
    try:
        said.append(S.currency(DECK, text)[0])
    finally:
        S.fingerprint = real
    said.append(S.currency(DECK, text.replace(who, "Black Lotus"))[0])
    said.append(S.currency(DECK, text.split("\n", 1)[1])[0])
    check("O which engine a result is of",
          said == ["CURRENT", "STALE", "POOL MOVED", "UNSTAMPED"], said)

    def refused(text):
        try:
            S.named(text, *pools[DECK][:2])
        except SystemExit:
            return True
        return False
    a, b = SWAP.cut, SWAP.add
    check("P named swaps are of the pool",
          S.named(f"{a} > {b}; {a}>{who};", *pools[DECK][:2])
          == [S.Swap(a, b), S.Swap(a, who)]
          and refused(f"Black Lotus > {b}") and refused(f"{a} > Black Lotus"))

    real = S.STORE
    with tempfile.TemporaryDirectory() as tmp:
        S.STORE = tmp
        try:
            plan = S.common([SWAP], 4, SEED)
            pod = S.PODS["stronger pod"]
            one = S.play(DECK, [SWAP], plan, procs=1, label="test")
            two = S.play(DECK, [SWAP], plan, procs=1, label="test")
            kept = len(os.listdir(tmp))
            S.play(DECK, [SWAP], plan, pod, 1, "test")
            S.play(DECK, [SWAP], S.common([SWAP], 4, SEED + 9), procs=1,
                   label="test")
            check("M a stage is read back, and only that stage",
                  (one.base == two.base).all()
                  and (one.rows[0] == two.rows[0]).all()
                  and one.changed == two.changed and kept == 1
                  and len(os.listdir(tmp)) == 3, os.listdir(tmp))
        finally:
            S.STORE = real
    return set(FAIL)


def at_the_end(deck, adds, swap):
    card = adds[swap.add]
    if swap.delta:
        card = dataclasses.replace(card, priority=card.priority + swap.delta)
    return [c for c in deck if c.name != swap.cut] + [card]


MUTATIONS = [
    ("every card reads as evaluated", "model_of",
     lambda deck_name, name, partly: "evaluated", {"A"}),
    ("the swapped-in card goes to the end of the list", "swapped",
     at_the_end, {"D", "E"}),
    ("the priority move is dropped", "swapped",
     lambda deck, adds, swap: S._swap_many(deck, [swap.cut],
                                           [adds[swap.add]]), {"E"}),
    ("every stage starts at the same seed", "block",
     lambda stage, seed0=S.SEED0: seed0, {"H"}),
    ("fit_grid returns each swap's own mean", "fit_grid",
     lambda raw, noise: (np.asarray(raw, float), 1.0), {"I"}),
    ("the best priority move is taken whatever its bar", "pick_delta",
     lambda gains: max(gains, key=lambda d: gains[d].mean()), {"K"}),
    ("no text is ever unmarked", "text_check",
     types.SimpleNamespace(load=S.text_check.load,
                           card_faults=lambda *a: []), {"N"}),
    ("a stamped result is always CURRENT", "currency",
     lambda deck, text=None: ("CURRENT", "", ""), {"O"}),
    ("a named swap is not looked up in the pool", "named",
     lambda text, cuts, adds: [
         S.Swap(*(x.strip() for x in one.split(">")))
         for one in text.split(";") if one.strip()], {"P"}),
]


def main():
    if not MUTATE:
        cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    good = 0
    for what, name, stand_in, want in MUTATIONS:
        real = getattr(S, name)
        setattr(S, name, stand_in)
        print(f"\nMUTATION: {what}")
        try:
            got = cases()
        finally:
            setattr(S, name, real)
        ok = got == want
        good += ok
        print(f"  -> failed {sorted(got)}, expected {sorted(want)}: "
              f"{'as written' if ok else 'NOT AS WRITTEN'}")
    print(f"\n{good} passed, {len(MUTATIONS) - good} failed")
    return 0 if good == len(MUTATIONS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
