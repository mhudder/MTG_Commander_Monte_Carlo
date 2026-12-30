#!/usr/bin/env python3
"""§0z399: a game is its seed, not the games played before it in the process.

A Card is shared: a list's by every game played on it, a token's by every token
of its kind. A rule that writes on one changes later games, and no A/A run sees
it, since both legs play the seeds in the same order.

    python -m tests.test_seed_order
    python -m tests.test_seed_order --mutate   # 1 mutation, an exact set

CASES, one of each per deck
  <deck>-order  the seeds forwards, then backwards: every output key the same
  <deck>-cards  no Card of the list, or that a module keeps, was written on
  G1            a flying token given to you flies; a Soldier made with it does
                not, and nor does the Soldier every game shares

MUTATION, WRITTEN BEFORE THE RUN: the flying token writes on every new
creature's Card (the old rule) -> G1
"""
import sys
from multiprocessing import Pool

import edhmc.engine as EN
from edhmc import pod_gifts as GF
from edhmc import trostani as TR
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import DECKS
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
SEEDS = range(9000095, 9000113)
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def kept_cards(lst):
    out = {f"list {i} {c.name}": repr(c) for i, c in enumerate(lst)}
    for name, mod in list(sys.modules.items()):
        if name.startswith("edhmc") and mod is not None:
            out.update((f"{name}.{k}", repr(v)) for k, v in vars(mod).items()
                       if isinstance(v, EN.Card))
    return out


def one(deck):
    lst, cmd = build_pending(deck)
    cfg = dict(DEFAULT_CFG, turns=20)

    def play(seed):
        return {k: repr(v) for k, v in
                DECKS[deck].sim(lst, cmd, dict(cfg), seed).items()}
    before = kept_cards(lst)
    there = {s: play(s) for s in SEEDS}
    back = {s: play(s) for s in reversed(SEEDS)}
    after = kept_cards(lst)
    return deck, [s for s in SEEDS if there[s] != back[s]], [
        k for k in before if after[k] != before[k]]


def gift():
    lst, cmd = build_pending("trostani")
    g = P.quiet(TR.TrostaniGame(list(lst), cmd, dict(
        DEFAULT_CFG, turns=20, watch=frozenset()), 1234))
    g.opening_hand()
    real = g.create_tokens

    def with_soldier(card, n):
        real(card, n)
        g.board.append(EN.Permanent(card=TR.SOLDIER, is_token=True))
    g.create_tokens = with_soldier
    try:
        GF.your_token(g, 1, 3, 3, "Bird", fly=True)
        check("G1 the Bird flies, the Soldier does not",
              (sorted((p.card.name, p.card.flying) for p in g.board
                      if p.is_token), TR.SOLDIER.flying),
              ([("Bird token", True), ("Soldier token", False)], False))
    finally:
        TR.SOLDIER.flying = False


def writes_on_all(g, n, p, t, kind, fly=False):
    old = {id(x) for x in g.board}
    REAL(g, n, p, t, kind, fly=False)
    for x in g.board:
        if fly and id(x) not in old:
            x.card.flying = True


REAL = GF.your_token


def main() -> int:
    if MUTATE:
        print("MUTATION RUN -- exact set\n")
        GF.your_token = writes_on_all
        gift()
        ok = set(FAIL) == {"G1"}
        print(f"   broke {sorted(set(FAIL))}, want ['G1']: "
              f"{'ok' if ok else 'MISMATCH'}\n1 mutations, {int(ok)} exact")
        return 0 if ok else 1
    print("§0z399: a game does not depend on the games before it\n")
    gift()
    with Pool(2) as pool:
        for deck, moved, written in pool.imap(one, sorted(DECKS)):
            check(f"{deck}-order", moved, [])
            check(f"{deck}-cards", written, [])
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
