#!/usr/bin/env python3
"""§0z240 (queue item 50): the pod's own-turn removal and wraths are cast
only when it has their cost untapped.

    python -m tests.test_pod_removal_mana
    python -m tests.test_pod_removal_mana --mutate   # 2 mutations, exact sets

Each case: a rendmaw game on emptied opponents, your battlefield set by hand,
opponent 0 holding the one card the case names with the lands the case
names, and its removal run (`pod_decks.removal`).

CASES
  A  a wrath (Wrath of God, 4): with 3 it is not cast -- your creatures live;
     with 4 it is cast, charged
  B  spot removal at a RIVAL (Vindicate, 3): with 2, not cast and not
     charged; with 3, charged
  C  spot removal at YOU: with 2 your permanent stays; with 3 it goes and
     the opponent is left 0
  D  artifact removal at you (Krosan Grip on Ashnod's Altar, 3): with 2 it
     stays; with 3 it goes
  E  two answers and the mana for both, the second discarded as the first is
     cast: it is not cast from where it was (§0z393)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a wrath costs nothing                       -> A
  any spot answer can be paid (`can_pay`)     -> B, C, D
"""
import random
import sys

import edhmc.engine as EN
import edhmc.pod_colours as CO
import edhmc.pod_decks as PD
import edhmc.pod_statics as SX
import edhmc.rendmaw as RM_
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(card, lands, mine=()):
    deck, cmd = RM.build()
    # any target of yours is worth it, and no instant waits
    g = P.quiet(RM_.Game(
        list(deck), cmd,
        {**DEFAULT_CFG, "pod_answer_bar": 0.1, "held_answer_bar": 0.0},
        random.Random(1), seed_for_pod=1))
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.commander_cast = True
    g.turn, g.pod_seat = 6, 0
    for name in mine:
        c = (next(c for c in g.library if c.name == name)
             if name != "Beast" else
             EN.Card(name="Beast", types=frozenset({"Creature"}),
                     cost={"gen": 6}, power=6, toughness=6))
        g.board.append(EN.Permanent(card=c, sick=False))
    return g, P.holds(g.opponents[0], card, lands=lands)


def has(g, name):
    return any(p.card.name == name for p in g.board)


def run_cases():
    PASS.clear()
    FAIL.clear()

    got = []
    for lands in (3, 4):
        g, o = game("Wrath of God", lands, mine=("Beast", "Beast"))
        PD.removal(g, 0)
        got.append((has(g, "Beast"), o.mana_left))
    check("A a wrath: not with 3, cast with 4", got,
          [(True, 3.0), (False, 0.0)])

    got = []
    for lands in (2, 3):
        g, o = game("Vindicate", lands)
        P.field(g.opponents[1], "Grave Titan")
        PD.removal(g, 0)
        got.append((g.m["pod_spent_spot"], o.mana_left))
    check("B at a rival: not with 2, charged with 3", got,
          [(0, 2.0), (3.0, 0.0)])

    got = []
    for lands in (2, 3):
        g, o = game("Vindicate", lands, mine=("Blood Artist",))
        PD.removal(g, 0)
        got.append((has(g, "Blood Artist"), o.mana_left))
    check("C at you: stays with 2, goes with 3", got,
          [(True, 2.0), (False, 0.0)])

    got = []
    for lands in (2, 3):
        g, o = game("Krosan Grip", lands, mine=("Ashnod's Altar",))
        PD.removal(g, 0)
        got.append(has(g, "Ashnod's Altar"))
    check("D artifact removal at you: stays with 2, goes with 3", got,
          [True, False])

    # What the first answer costs it (a wheel, your discard) may be the second.
    g, o = game("Vindicate", 6, mine=("Blood Artist", "Ashnod's Altar"))
    P.holds(o, "Vindicate", "Krosan Grip", lands=6)
    real, cast = PD.EV.tell, []

    def tell(g, event, who, what=None, *a, **k):
        if event == "cast":
            cast.append(what)
            if len(cast) == 1:
                PD.discard(g, o, 9)
        return real(g, event, who, what, *a, **k)
    PD.EV.tell = tell
    try:
        PD.removal(g, 0)
    finally:
        PD.EV.tell = real
    check("E a card it discarded in between is not cast, and is one card",
          (len(cast), sorted(c.name for c in o.deck.graveyard),
           has(g, "Blood Artist") + has(g, "Ashnod's Altar")),
          (1, ["Krosan Grip", "Vindicate"], 1))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("§0z240: the pod's own-turn removal needs its cost\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real = SX.cost

    def free_wraths(o, card):
        a = card.data
        if card.kind == "answer" and a[0] in ("all", "theirs"):
            return 0
        return real(o, card)

    muts = {
        "a wrath costs nothing": ({"A"}, SX, "cost", free_wraths),
        "any spot answer can be paid": (
            {"B", "C", "D"}, CO, "can_pay", lambda *a, **k: True),
    }
    bad = 0
    for label, (want, module, name, val) in muts.items():
        print(f"-- {label}")
        saved = getattr(module, name)
        setattr(module, name, val)
        try:
            broke = run_cases()
        finally:
            setattr(module, name, saved)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if ok else 'MISMATCH'}\n")
    print(f"{len(muts) - bad} of {len(muts)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
