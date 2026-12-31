#!/usr/bin/env python3
"""§0z398: how a pilot plays Tireless Tracker's Clues and Sylvan Awakening
(azusa), and Viscera Seer in response (`stack.sacrifice_in_response`).

    python -m tests.test_play_patterns
    python -m tests.test_play_patterns --mutate   # 6 mutations, exact sets

CASES
  C1 two Tireless Trackers, one Clue cracked: a counter on EACH
  C2 a Clue in main 1 draws a Forest with a drop unused: it is played
  C3 Mind's Eye (ranked 2) in hand, five Forests, a Clue: the Clue first
  C4 NEIGHBOUR: Harmonize (6.5) in hand, five Forests, a Clue: the spell first
  A1 the main phase alone never casts Sylvan Awakening
  A2 two opponents left, one at 10 life, 12 lands: cast, as an attack
  A3 ... three left: not cast
  A4 ... two left, nobody dies: not cast
  A5 after the spells: cast with four lands left over, not with three
  S1 the pod destroys a creature beside Viscera Seer: sacrificed, scry 1
  S2 NEIGHBOUR: no Seer, no sacrifice
  S3 NEIGHBOUR: the creature is returned to hand: no sacrifice

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  clue_step=False                -> C2
  clue_rank=0                    -> C3
  only the first Tracker grows   -> C1
  awakening_policy="greedy"      -> A1, A2, A5
  awakening_need="kill"          -> A3
  seer_in_response=False         -> S1
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
from edhmc import stack as ST
from edhmc.azusa import AzusaGame
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.shilgengar import ShilgengarGame
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
EXTRA = {}
LISTS = {d: build_pending(d) for d in ("azusa", "shilgengar")}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def take(g, name):
    c = next((c for c in g.library if c.name == name), None)
    if c is None:                              # cut since, its rule still here
        return next(k[name] for k in map(P.known, LISTS) if name in k)
    EN.remove_card(g.library, c)
    return c


def game(cls=AzusaGame, deck="azusa", forests=0, hand=(), **cfg):
    lst, cmd = LISTS[deck]
    g = P.quiet(cls(list(lst), cmd, dict(
        DEFAULT_CFG, turns=20, watch=frozenset(), **{**EXTRA, **cfg}), 1234))
    g.opening_hand()
    g.library.extend(g.hand)
    g.hand, g.board, g.turn = [], EN.Board(), 6
    g.commander_cast = True
    if cls is AzusaGame:
        g.bonus_mana, g.clues = [], 0
        g.land_drops_used = 9                 # none left unless a case says
        for _ in range(forests):
            put(g, "Forest")
    g.hand = [take(g, n) for n in hand]
    return g


def put(g, name):
    p = EN.Permanent(card=take(g, name), sick=False)
    g.board.append(p)
    return p


def pod(g, *lives):
    """The living opponents' life totals, no creatures out; the rest dead."""
    for i, o in enumerate(g.opponents):
        o.life = float(lives[i]) if i < len(lives) else 0.0
        o.alive = i < len(lives)
    return g


def strike(*lives, forests=12, **cfg):
    g = pod(game(forests=forests, hand=("Sylvan Awakening",), **cfg), *lives)
    return g.awakening_step(), g.m["awakenings"]


def run_cases():
    PASS.clear()
    FAIL.clear()
    g = game(forests=2)
    first = put(g, "Tireless Tracker")
    twin = EN.Permanent(card=first.card, sick=False, is_token=True)
    g.board.append(twin)
    g.clues = 1
    g.crack_clues(g.available_mana())
    check("C1 one Clue, a counter on each Tracker",
          (first.counters, twin.counters), (1, 1))

    g = game(forests=2)
    g.clues, g.land_drops_used = 1, 0
    g.library.append(take(g, "Forest"))
    g.clue_step()
    check("C2 the Forest a Clue drew is played",
          (g.clues, g.land_count(), g.hand), (0, 3, []))

    for tag, name, want in (("C3", "Mind's Eye", (0, True)),
                            ("C4", "Harmonize", (1, False))):
        g = game(forests=5, hand=(name,))
        g.clues = 1
        g.library.append(take(g, "Ulamog, the Infinite Gyre"))
        g.main_phase()
        check(f"{tag} a Clue against {name}: cracked, the spell still held",
              (g.clues, any(c.name == name for c in g.hand)), want)

    g = pod(game(forests=6, hand=("Sylvan Awakening",)), 40, 40, 40)
    g.main_phase()
    check("A1 the main phase holds it", g.m["awakenings"], 0)
    check("A2 two left, one dies: cast", strike(10, 40), (True, 1))
    check("A3 three left: held", strike(10, 40, 40), (False, 0))
    check("A4 nobody dies: held", strike(40, 40), (False, 0))
    left = []
    for n in (7, 6):
        g = pod(game(forests=n, hand=("Sylvan Awakening",)), 40, 40, 40)
        left.append(g.awakening_step(leftover=True))
    check("A5 four lands left over, or three", left, [True, False])

    for tag, seer, fate in (("S1", True, "destroy"), ("S2", False, "destroy"),
                            ("S3", True, "hand")):
        g = game(ShilgengarGame, "shilgengar")
        g.commander_cast = False
        victim = put(g, "Bishop of Wings")
        if seer:
            put(g, "Viscera Seer")
        n = ST.sacrifice_in_response(g, [victim], fate)
        check(f"{tag} Seer out: {seer}, {fate}",
              (n, g.m["seer_scrys"], victim in g.board),
              (1, 1, False) if tag == "S1" else (0, 0, True))
    return set(FAIL)


def one_grows(self, units, where=None, most=None):
    REAL(self, units, where, most)
    for p in [p for p in self.board
              if p.card.name == "Tireless Tracker"][1:]:
        p.counters = 0


REAL = AzusaGame.crack_clues


def main() -> int:
    if not MUTATE:
        print("§0z398: play patterns\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    muts = (
        ("clue_step=False", {"C2"}, {"clue_step": False}),
        ("clue_rank=0", {"C3"}, {"clue_rank": 0}),
        ("only the first Tracker grows", {"C1"}, None),
        ("awakening_policy greedy", {"A1", "A2", "A5"},
         {"awakening_policy": "greedy"}),
        ("awakening_need kill", {"A3"}, {"awakening_need": "kill"}),
        ("seer_in_response=False", {"S1"}, {"seer_in_response": False}),
    )
    bad = 0
    for label, want, cfg in muts:
        print(f"-- {label}")
        EXTRA.clear()
        EXTRA.update(cfg or {})
        if cfg is None:
            AzusaGame.crack_clues = one_grows
        try:
            broke = run_cases()
        finally:
            EXTRA.clear()
            AzusaGame.crack_clues = REAL
        bad += broke != want
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(muts)} mutations, {len(muts) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
