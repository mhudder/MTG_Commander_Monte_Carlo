#!/usr/bin/env python3
"""§0z400: the lines of the Dathon list's cards its engine did not play.

    python -m tests.test_text_dathonlist
    python -m tests.test_text_dathonlist --mutate   # 8 mutations, exact sets

CASES
  T1 a copied Treasure counts towards The Misty Mountains Cold's four
  B1 a flipped Saga keeps its front's mana value (202.3b)
  C1 a token copy of that back face has mana value 0
  F1 Fenrir II's counter reaches Dathon from the command zone
  G1 Geist of Saint Thalia takes {1} off Cyclonic Rift's overload
  M1 Maximum Carnage I: Dathon attacks too
  S1 Song of Freyalise: a Monk token taps for any colour
  R1 Remnant: a flying counter is a modification
  O1 Boseiju's channel destroys
  K1 The Wrath of Khan I borrows a creature the 4 damage leaves, then returns it
  K2 NEIGHBOUR: a small creature only: it is killed, nothing borrowed
  W1 Sanctum Weaver's unused mana floats
  N1 Kiora III: a stolen engine is a permanent of yours
  N2 Kiora III with no nonland permanent takes a land
  H1 There and Back Again I holds the same creature down
  A1 Likeness of the Seeker blocked: three lands untap
  I1 Kyoshi II's land taps for {U}
  J1 Remnant: spare mana becomes +1/+1 counters on a creature entering
  D1 Dathon's {2} on an enchantment creature's +1/+1 counter

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a copy keeps the back face's cost     -> C1
  no counter reaches the commander      -> F1
  Likeness untaps nothing               -> A1
  khan_borrow=False                     -> K1
  dathon_counters=False                 -> D1
  jugan_pay=False                       -> J1
  There and Back picks afresh           -> H1
  nothing floats (pay_from floats lost) -> W1
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_permanents as PP
import edhmc.saga as SA
import edhmc.sagas as S
from edhmc.decks import dathonlist_v1 as DL
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, CMD = DL.build()
CARD = {**P.known("dathonlist"), **{c.name: c for c in DECK}}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def perm(types, mv):
    """A noncreature permanent of the pod's that draws it cards."""
    p = PP.PodPerm((types, mv, "draw", 0, 0, False))
    p.card = next(c for c in P.PD.cards() if c.kind == "perm")
    return p


def game(dathon=False, lands=(), **cfg):
    g = P.quiet(SA.SagaGame(list(DECK), CMD, dict(
        DEFAULT_CFG, turns=20, counter_threshold=99.0, **{**cfg, **CFG}), 1))
    g.board = EN.Board()
    g.hand, g.graveyard, g.lore = [], [], {}
    g.turn = 3
    if dathon:
        g.commander_cast = True
        g.make_permanent(CMD, sick=False)
    for n in lands:
        put(g, n)
    return g


def put(g, name):
    p = EN.Permanent(card=CARD[name], sick=False)
    g.board.append(p)
    return p


def token(g, card):
    p = g.tokens(card, 1)[0]
    p.sick = False
    return p


def chapter(g, name, fn):
    s = put(g, name)
    g.lore[id(s)] = 1
    fn(g, s)
    return s


def run_cases():
    PASS.clear()
    FAIL.clear()

    g = game()
    t = token(g, SA.TREASURE)
    for _ in range(2):
        g.tokens(SA.copy_of(t.card), 1)
    s = put(g, "The Misty Mountains Cold")
    SA._misty(g, s)
    check("T1 three Treasures, two of them copies, and III's: a Dragon",
          (s in g.board, g.board.names[SA.DRAGON.name]), (False, 1))

    g = game()
    back = g.flip(put(g, "The Legend of Kyoshi"))
    check("B1 Avatar Kyoshi's mana value", back.card.mv, 6)
    copy = g.tokens(SA.copy_of(back.card), 1)[0]
    check("C1 a copy of the back face", copy.card.mv, 0)

    g = game(lands=["Forest", "Island", "Mountain"])
    SA._fenrir_2(g, None)
    g.cast_commander(g.available_mana())
    check("F1 Dathon enters with Fenrir's counter",
          [p.counters for p in g.board if p.card is g.commander], [1])

    g = game(lands=["Island"] * 6, rift_overload_min=0)
    put(g, "Geist of Saint Thalia")
    g.hand = [CARD["Cyclonic Rift"]]
    g.rift_step()
    check("G1 the overload is paid with six", g.m["rift_overloads"], 1)

    g = game(dathon=True)
    g.attacks_turned_away = True
    check("M1 Dathon attacks under Maximum Carnage",
          [p.card.name for p in g.attackers()], [CMD.name])

    g = game()
    token(g, SA.MONK)
    g.freyalise_until = g.turn + 1
    check("S1 the Monk taps for any colour",
          [u == SA.ANY for u in g.available_mana()], [True])

    g = game()
    rem = g.make_permanent(EN.turned(SA.REMNANT, CARD["Jugan Defends the Temple"]),
                           sick=False)
    others = [token(g, SA.SOLDIER) for _ in range(4)]
    for p in others:
        g.flying_counters.add(id(p))
    g.add_counters(rem, 1)
    check("R1 five modified creatures: +5/+5", g.remnant_on(), True)

    g = game(lands=["Forest"] * 5)
    g.hand = [CARD["Boseiju, Who Endures"]]
    g.opponents[0].perms = [perm("A", 4)]
    seen, real = [], OPP.answer_pieces
    OPP.answer_pieces = lambda g, n, reach, **k: seen.append(reach) or 1
    try:
        g.channel_step()
    finally:
        OPP.answer_pieces = real
    check("O1 Boseiju destroys", [r.destroys for r in seen], [True])

    g = game()
    o = g.opponents[0]
    P.field(o, P.body(6, 6), P.body(1, 1))
    g.precombat = True
    chapter(g, "The Wrath of Khan", SA._khan_1)
    g.take_borrowed()
    mine = [g.power_of(p) for p in g.attackers()]
    theirs = len(OPP.pod_bodies(g, o))
    g.give_borrowed_back()
    check("K1 the 6/6 attacks for you, then goes back",
          (mine, theirs, len(OPP.pod_bodies(g, o)), len(g.attackers())),
          ([6], 1, 2, 0))

    g = game()
    o = g.opponents[0]
    P.field(o, P.body(3, 3))
    g.precombat = True
    chapter(g, "The Wrath of Khan", SA._khan_1)
    g.take_borrowed()
    check("K2 a 3/3 is killed", (len(OPP.pod_bodies(g, o)),
                                g.m["khan_borrowed"]), (0, 0))

    g = game()
    put(g, "Sanctum Weaver")
    put(g, "Rhystic Study")
    put(g, "Wild Growth")
    g.pay({"gen": 1})
    check("W1 three enchantments, {1} spent: two float", len(g.floating), 2)

    g = game()
    o = g.opponents[0]
    o.perms = [perm("E", 3)]
    SA._kiora_3(g, None)
    check("N1 the stolen enchantment is yours",
          (len(o.perms),
           [p.card.mv for p in g.board if "Enchantment" in p.card.types]),
          (0, [3]))

    g = game()
    g.opponents[0].deck.lands = 3
    SA._kiora_3(g, None)
    check("N2 a land is taken", [p.card.is_land for p in g.board], [True])

    g = game()
    o = g.opponents[0]
    P.field(o, P.body(3, 3))
    s = chapter(g, "There and Back Again", SA._there_1)
    P.field(o, o.bodies[0], P.body(9, 9))
    o.body_tapped = [False, False]
    g.hold_back(s)
    check("H1 the same creature is held", o.body_tapped, [True, False])

    g = game(lands=["Forest"] * 4)
    for p in g.board:
        p.tapped = True
    like = g.make_permanent(
        EN.turned(SA.LIKENESS, CARD["Azusa's Many Journeys"]), sick=False)
    g.attacked, g.hits_now = [(g.opponents[0], [like])], []
    g.likeness_untaps()
    check("A1 three lands untap",
          sum(1 for p in g.board if p.card.is_land and not p.tapped), 3)

    g = game(lands=["Forest"])
    g.hand = [CARD["Forest"]]
    SA._kyoshi_2(g, None)
    g.precombat = False
    check("I1 the Forest makes {U} too",
          [sorted(u) for u in g.available_mana()], [["G", "U"]])

    g = game(lands=["Forest"] * 4)
    g.make_permanent(EN.turned(SA.REMNANT, CARD["Jugan Defends the Temple"]),
                     sick=False)
    p = g.tokens(SA.SOLDIER, 1)[0]
    check("J1 four spare mana: four counters", p.counters, 4)

    g = game(dathon=True, lands=["Forest"] * 2)
    e = put(g, "Weaver of Harmony")
    g.add_counters(e, 1)
    g.dathon_counters()
    check("D1 a second counter", e.counters, 2)
    return set(FAIL)


def _keeps_cost(card):
    return EN.token_of(card)


def _no_howl(self, card):
    return self.enter_permanent(card)


def _no_float(self, cost, units, idx):
    EN.spend(self, idx, units)


def _afresh(self, saga):
    OPP.cant_block_bodies(self, 1)
    o = self.opponents[0]
    o.body_tapped = [False] * (len(o.bodies) - 1) + [True]


MUTS = [
    ("a copy keeps the back face's cost", {"C1"},
     [(SA, "copy_of", _keeps_cost)], {}),
    ("no counter reaches the commander", {"F1"},
     [(SA.SagaGame, "enter_with_howl", _no_howl)], {}),
    ("Likeness untaps nothing", {"A1"},
     [(SA.SagaGame, "likeness_untaps", lambda self: None)], {}),
    ("khan_borrow=False", {"K1"}, [], {"khan_borrow": False}),
    ("dathon_counters=False", {"D1"}, [], {"dathon_counters": False}),
    ("jugan_pay=False", {"J1"}, [], {"jugan_pay": False}),
    ("There and Back picks afresh", {"H1"},
     [(SA.SagaGame, "hold_back", _afresh)], {}),
    ("nothing floats", {"W1"}, [(SA.SagaGame, "pay_from", _no_float)], {}),
]


def main() -> int:
    if not MUTATE:
        print("§0z400: the Dathon list's card text\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for label, want, patches, cfg in MUTS:
        print(f"-- {label}")
        saved = [(o, n, getattr(o, n)) for o, n, _v in patches]
        CFG.clear()
        CFG.update(cfg)
        for o, n, v in patches:
            setattr(o, n, v)
        try:
            broke = run_cases()
        finally:
            CFG.clear()
            for o, n, v in saved:
                setattr(o, n, v)
        bad += broke != want
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(MUTS)} mutations, {len(MUTS) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
