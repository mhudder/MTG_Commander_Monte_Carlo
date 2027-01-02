#!/usr/bin/env python3
"""§0z400: rendmaw's card lines that no code played, one state each.

    python -m tests.test_text_rendmaw
    python -m tests.test_text_rendmaw --mutate    # 6 mutations, exact sets
"""
import random
import sys

import edhmc.attach as AT
import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.rendmaw as RE
import edhmc.staples as SC
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
LIST, CMD = build_pending("rendmaw")
KNOWN = P.known("rendmaw")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def card(g, name):
    c = next((c for c in g.library if c.name == name), None)
    if c is not None:
        EN.remove_card(g.library, c)
        return c
    return EN._replace(KNOWN[name])


def game(lands=(), hand=(), board=(), out=False, **cfg):
    g = P.quiet(RE.Game(list(LIST), CMD, dict(
        DEFAULT_CFG, turns=20, watch=frozenset(), **cfg), random.Random(1234)))
    g.turn = 6
    for n in tuple(lands) + tuple(board):
        put(g, n)
    if out:
        g.commander_cast = True
        g.board.append(EN.Permanent(card=CMD, sick=False))
    g.hand = [card(g, n) for n in hand]
    return g


def put(g, name, sick=False):
    p = EN.Permanent(card=card(g, name), sick=sick)
    g.board.append(p)
    return p


def tokens(g, name):
    return [p for p in g.board if p.is_token and p.card.name == name + " token"]


FIVE = ["Forest"] * 3 + ["Swamp"] * 2


# -- group 1 -----------------------------------------------------------------
def h1():
    g = game(board=["The Great Henge"])
    life = g.your_life
    ok = g.pay({"gen": 1, "G": 1})
    return ok, g.your_life - life


def h2():
    g = game(board=["The Great Henge"])
    life = g.your_life
    RE.henge_life_tap(g)
    RE.henge_life_tap(g)
    return g.your_life - life


def c1():
    g = game(lands=FIVE, board=["Biotransference"])
    life = g.your_life
    RE.main_phase(g)
    return g.commander_cast, len(tokens(g, "Necron")), life - g.your_life


def c2():
    g = game(lands=FIVE, board=["The Great Henge"])
    RE.main_phase(g)
    rm = next(p for p in g.board if p.card is g.commander)
    return rm.counters, len(g.hand)


def c3():
    g = game(board=["Foundry Inspector"])
    return g.commander_cost()["gen"]


def f1():
    g = game(lands=["Swamp"] * 2, board=["Dockside Chef"])
    EN.make_everywhere(g)
    for p in g.board:
        p.sick, p.tapped = False, False
    RE.chef_and_backwoods(g, g.available_mana())
    return len(tokens(g, "Everywhere"))


def f2():
    g = game(lands=["Swamp", "Forest", "Swamp", "Forest", "Grim Backwoods"])
    EN.make_everywhere(g)
    for p in g.board:
        p.sick, p.tapped = False, False
    RE.chef_and_backwoods(g, g.available_mana())
    return len(tokens(g, "Everywhere")), g.m["backwoods_activations"]


def f3():
    g = game(lands=["Swamp"] * 6, board=["Dockside Chef"])
    g.make_tokens(6, 1, 1, "Saproling")
    for p in g.board:
        p.sick = False
    RE.chef_and_backwoods(g, g.available_mana())
    return g.m["chef_activations"]


def k1():
    g = game(board=["Arasta of the Endless Web", "Ophiomancer"])
    RE.arasta_spider(g)
    RE.ophiomancer_snake(g)
    return (OPP.reach_of(g, tokens(g, "Spider")[0]),
            OPP.own_deathtouch(g, tokens(g, "Snake")[0]))


def p1():
    g = game()
    for o in g.opponents:
        o.goaded_birds = 2.0
    kavu = put(g, "Pygmy Kavu")
    RE.etb(g, kavu)
    return len(g.hand)


# -- group 2 -----------------------------------------------------------------
def e1():
    g = game(lands=["Swamp"])
    EN.make_everywhere(g)
    RE.everywhere_is_land(g)
    t = tokens(g, "Everywhere")[0]
    return t.card.is_land, sorted(t.card.produces)


def e2():
    g = game(board=["Dryad Arbor", "Enduring Vitality"])
    g.board[1].sick = True           # so only the Arbor can tap
    return len(g.available_mana())


def v1():
    g = game(board=["Enduring Vitality"])
    p = g.board[0]
    OPP.destroy(g, p, destroys=True)
    back = [q for q in g.board if q.card.name == "Enduring Vitality"]
    return (len(back), "Creature" in back[0].card.types,
            sum(c.name == "Enduring Vitality" for c in g.graveyard))


def a1():
    g = game(board=["Coat of Arms"])
    g.goaded_birds(2)
    b = tokens(g, "Bird")[0]
    return g.power_of(b), g.toughness_of(b)


def a2():
    g = game()
    g.make_tokens(1, 1, 1, "Snake")
    g.stampede_bonus = 3
    s = tokens(g, "Snake")[0]
    return g.power_of(s), g.toughness_of(s)


def t1():
    g = game(board=["Tendershoot Dryad"] + ["Forest"] * 8)
    RE.tendershoot_saprolings(g, 1)
    s = tokens(g, "Saproling")[0]
    before = g.toughness_of(s)
    g.board.remove(next(p for p in g.board if p.card.name == "Forest"))
    still = g.toughness_of(s)
    g.board.remove(g.board[0])
    return before, still, g.toughness_of(s)


def g1():
    g = game()
    g.goaded_birds(1)
    for p in g.board:
        p.sick = p.tapped = False
    g.cfg["hold_back"] = "none"
    real = OPP.hold_back
    OPP.hold_back = lambda g, a: []          # a pilot that sends nothing
    try:
        return len(g.choose_attackers())
    finally:
        OPP.hold_back = real


def r1():
    g = game(out=True)
    g.response_cast(card(g, "Eyeblight's Ending"))
    return len(tokens(g, "Bird"))


def d1():
    g = game(board=["Twitching Doll"])
    g.board[0].nest, g.board[0].counters = 3, 2
    RE.twitching_doll_sacrifice(g)
    return len(tokens(g, "Spider"))


# -- group 3 -----------------------------------------------------------------
def grist(g):
    p = put(g, "Grist, the Hunger Tide")
    RE.etb(g, p)
    return p


def i1():
    g = game()
    g.library = [card(g, "Forest") for _ in range(9)] + [card(g, "Haywire Mite")]
    p = grist(g)
    creature = EN.is_battlefield_creature(g, p)
    RE.grist_step(g)
    RE.grist_step(g)
    return (creature, p.counters, len(tokens(g, "Insect")), len(g.graveyard))


def i2():
    g = game()
    g.make_tokens(1, 1, 1, "Saproling")
    p = grist(g)
    o = P.field(g.opponents[0], P.body(6, 6, mv=6))
    real = OPP.answer_target
    OPP.answer_target = lambda g, r: (o, o.bodies[0]) if o.bodies else None
    real_answer = OPP.answer_pieces
    OPP.answer_pieces = lambda g, n, r: (P.field(o), 1)[1]
    try:
        RE.grist_step(g)
    finally:
        OPP.answer_target, OPP.answer_pieces = real, real_answer
    return p.counters, len(tokens(g, "Saproling")), o.creatures


def i3():
    g = game()
    p = grist(g)
    p.counters = 5
    g.graveyard = [card(g, "Grave Titan"), card(g, "Blood Artist")]
    for o in g.opponents:
        o.life = 2.0
    RE.grist_step(g)
    return [o.life for o in g.opponents], p in g.board


def y1():
    g = game(board=["Bow of Nylea", "Forest", "Forest", "Sakura-Tribe Elder"])
    RE.bow_of_nylea(g)
    return max(p.counters for p in g.board), g.board[0].tapped


def y2():
    g = game(board=["Bow of Nylea", "Forest", "Forest"])
    g.opponents[0].goaded_birds = 2.0
    RE.bow_of_nylea(g)
    return g.opponents[0].goaded_birds


def y3():
    g = game(board=["Bow of Nylea", "Forest", "Forest"])
    g.your_life = 8
    RE.bow_of_nylea(g)
    return g.your_life


def z1():
    g = game(board=["Idol of Oblivion"] + ["Forest"] * 8)
    SC.idol_eldrazi(g)
    e = tokens(g, "Eldrazi")[0]
    return g.power_of(e), g.has("Idol of Oblivion"), RE.creature_colours(e)


def s1():
    g = game(board=["Forest"] * 2 + ["Swamp"] * 4,
             hand=["Shigeki, Jukai Visionary"])
    g.graveyard = [card(g, "Grave Titan"), card(g, "Blood Artist"),
                   card(g, "Forest")]
    RE.shigeki_channel(g)
    return sorted(c.name for c in g.hand)


def w1():
    g = game(board=["Sakura-Tribe Elder"])
    g.__dict__["whip_returned"] = {id(g.board[0]): g.board[0]}
    RE.rendmaw_sacrifice(g, g.board[0])
    return len(g.graveyard), len(g.board)


def w2():
    g = game(board=["Swamp"] * 3, hand=["Witch's Cottage"])
    g.graveyard = [card(g, "Grave Titan")]
    g.land_drops, g.land_drops_used = 1, 0
    RE.play_land(g)
    return g.library[-1].name, len(g.graveyard)


def w3():
    g = game(board=["Whip of Erebos"] + ["Swamp"] * 4)
    g.graveyard = [card(g, "Massacre Wurm")]
    for o in g.opponents:
        o.goaded_birds = 2.0
    RE.whip_of_erebos(g)
    return [o.goaded_birds for o in g.opponents]


def w4():
    g = game(board=["The Meathook Massacre"])
    g.opponents[0].goaded_birds = 2.0
    RE.meathook_etb(g, g.board[0].card, 2)
    return g.opponents[0].goaded_birds


def t2():
    g = game(board=["Overlord of the Hauntwoods", "Copper Myr"])
    g.board[0].impending = RE.NEVER
    RE.etb(g, put(g, "Verdurous Gearhulk"))
    return g.board[0].counters, sum(p.counters for p in g.board[1:])


def t3():
    g = game(board=["Scrap Trawler"], out=True)
    g.graveyard = [card(g, "Sol Ring")]
    OPP.destroy(g, next(p for p in g.board if p.card is g.commander))
    return [c.name for c in g.hand]


CASES = [
    (h1, "H1 the Henge pays {G}{1}, and 2 life", (True, 2)),
    (h2, "H2 the Henge untapped at the last end step: 2 life once", 2),
    (c1, "C1 Rendmaw cast under Biotransference", (True, 1, 1)),
    (c2, "C2 Rendmaw enters under the Henge", (1, 1)),
    (c3, "C3 Foundry Inspector and the commander", 2),
    (f1, "F1 the Chef does not eat a land token", 1),
    (f2, "F2 Grim Backwoods does not eat a land token", (1, 0)),
    (f3, "F3 the Chef again while tokens are spare", 3),
    (k1, "K1 Spider reach, Snake deathtouch", (True, True)),
    (p1, "P1 Pygmy Kavu counts the Birds", 6),
    (e1, "E1 Everywhere is a land of every type", (True, list("BGRUW"))),
    (e2, "E2 Dryad Arbor under Vitality taps once", 1),
    (v1, "V1 Vitality dies and returns, an enchantment", (1, False, 0)),
    (a1, "A1 Coat of Arms raises a Bird's toughness too", (3, 3)),
    (a2, "A2 Stampede's +X is toughness too", (4, 4)),
    (t1, "T1 Tendershoot: a static, blessing kept, gone with her", (3, 3, 1)),
    (g1, "G1 a goaded Bird attacks", 1),
    (r1, "R1 an instant Kindred cast on the pod's turn: a Bird", 1),
    (d1, "D1 the Doll's Spiders count every counter", 5),
    (i1, "I1 Grist +1 once: an Insect milled repeats it", (False, 5, 2, 2)),
    (i2, "I2 Grist -2: a token for a creature", (1, 0, 0.0)),
    (i3, "I3 Grist -5 kills the table", ([0.0, 0.0, 0.0], False)),
    (y1, "Y1 the Bow's counter", (1, True)),
    (y2, "Y2 the Bow shoots a Bird", 1.0),
    (y3, "Y3 the Bow gains 3 when low", 11),
    (z1, "Z1 the Idol's 10/10", (10, False, "")),
    (s1, "S1 Channel returns two cards", ["Blood Artist", "Grave Titan"]),
    (w1, "W1 a Whip creature sacrificed is exiled", (0, 0)),
    (w2, "W2 Witch's Cottage untapped: a creature on top", ("Grave Titan", 0)),
    (w3, "W3 a Whipped Massacre Wurm kills the Birds", [0.0, 0.0, 0.0]),
    (w4, "W4 Meathook at X=2 kills the Birds", 0.0),
    (t2, "T2 Gearhulk's counters miss an impending Overlord", (0, 4)),
    (t3, "T3 Scrap Trawler hears the commander die", ["Sol Ring"]),
]


def run_cases():
    PASS.clear()
    FAIL.clear()
    for fn, label, want in CASES:
        try:
            got = fn()
        except Exception as e:                      # a mutant may break a case
            got = f"{type(e).__name__}: {e}"
        check(label, got, want)
    return set(FAIL)


# Written before the run.
MUTS = (
    ("statics add nothing", {"A1", "T1"},
     [(RE.Game, "static_bonus", lambda self, perm: 0)]),
    ("your Birds are not marked goaded", {"G1"},
     [(RE.Game, "goaded_birds",
       lambda self, n: self.make_tokens(n, 2, 2, "Bird", tapped=True))]),
    ("etb is engine.run_etb alone", {"P1", "I1", "I2", "T2"},
     [(RE, "etb", lambda g, p: EN.run_etb(g, p))]),
    ("your effects cannot take the Birds", {"Y2", "W3", "W4"},
     [(OPP, "kill_birds", lambda g, o, n=None, exiled=False: 0)]),
    ("Vitality does not return", {"V1"},
     [(RE, "vitality_returns", lambda g, p: None)]),
    ("a pod-turn cast is not a play", {"R1"},
     [(RE.Game, "response_cast", lambda self, card: None)]),
)


def main() -> int:
    if not MUTATE:
        print("§0z400: rendmaw's card lines\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for label, want, patches in MUTS:
        print(f"-- {label}")
        saved = [(o, n, getattr(o, n)) for o, n, _v in patches]
        for o, n, v in patches:
            setattr(o, n, v)
        try:
            broke = run_cases()
        finally:
            for o, n, v in saved:
                setattr(o, n, v)
        bad += broke != want
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(MUTS)} mutations, {len(MUTS) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
