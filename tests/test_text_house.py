#!/usr/bin/env python3
"""Mr. House's card text, line by line (§0z400): the lines `tools.text_check`
found unplayed.

    python -m tests.test_text_house
    python -m tests.test_text_house --mutate
"""
import sys

from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc import pod_decks as PD
from edhmc.saga import TREASURE, CLUE, FOOD
from edhmc import house as H
from edhmc import staples as SC
from tests import _pod as P
from tests import test_house as T

MUTATE = "--mutate" in sys.argv
CARD_POD = P.CARD
REAL_COUNTERED = OPP.countered
PASS, FAIL = [], []
CARD, CMD = T.CARD, T.CMD
game, count = T.game, T.count


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def case_a():
    g = game()
    check("A Teferi's Protection is held, never a main-phase card",
          OPP.pure_response(g, CARD["Teferi's Protection"]), True)


def case_b():
    g = game()
    g.comet_step()                              # none out
    p = g.make_permanent(CARD["Comet, Stellar Pup"], sick=False)
    g.loyalty[id(p)] = 5
    g.comet_step()
    n = g.m["comet_activations"]
    g.comet_step()
    check("B Comet cast after the main phase's look activates that turn, once",
          (n >= 1, g.m["comet_activations"] == n), (True, True))


def case_c():
    g = game()
    OPP.owe(g, "tithe", 2)
    check("C an unpaid Tithe makes its Treasures at once",
          (count(g, TREASURE), OPP.take_owed(g, "tithe")), (2, 0))


def case_d():
    """Every nonland card of every list that prints the damage is in the one
    table that charges it (§0z402: house had a table of its own)."""
    from edhmc.registry import DECKS
    from tools.text_check import deck_cards, lines_of, row
    hurts = {c.name for d in DECKS for c in deck_cards(d).values()
             if c.mana_ability and row(c.name)
             and "This artifact deals 1 damage to you." in lines_of(
                 row(c.name)["text"])}
    check("D every Talisman that hurts is in the shared table",
          (len(hurts) >= 3, hurts - set(EN.PAIN_ON_COLOURED_TAP)),
          (True, set()))


def case_e():
    g = game("Mirkwood Bats")
    g.tokens(TREASURE, 1)
    before = g.m["bats_drain"]
    foes = len(OPP.living(g))
    OPP.sacrifice_yours(g, next(p for p in g.board if p.card is TREASURE))
    check("E a token their card makes you sacrifice is heard by Mirkwood Bats",
          g.m["bats_drain"] - before, foes)


def table(*bodies, **cfg):
    """A game whose pod has only these creatures, all at one seat."""
    g = game(pod_threats=False, **cfg)
    P.quiet(g)
    P.field(g.opponents[0], *bodies)
    return g, g.opponents[0]


def rolls(g, *values):
    g.roll = lambda *a, **k: list(values)


HEX = frozenset({"hexproof"})


def case_f():
    g, o = table(P.body(9, kw=HEX), P.body(2))
    aim = g.aim_creature("Six-Sided Die")
    check("F a hexproof creature is not targeted", aim[1].power, 2)


def case_g():
    g, o = table(P.nontoken(5))
    g.hand.append(CARD["Contraband Livestock"])
    rolls(g, 1)
    dead = g.m["pod_bodies_killed"]
    g.resolve(g.hand.pop())
    check("G Contraband Livestock exiles: no death, and an Ox comes back",
          (g.m["pod_bodies_killed"] - dead, g.m["pod_bodies_exiled"],
           [b.power for b in OPP.pod_bodies(g, o)]), (0, 1, [4]))


def case_h():
    g, o = table(P.body(8))
    g.x_for["Attempted Murder"] = 3
    rolls(g, 2, 4, 5)
    g.resolve(CARD["Attempted Murder"])
    check("H two evens: four -1/-1 counters on an 8/8, and one Storm Crow",
          ([(b.power, b.toughness) for b in OPP.pod_bodies(g, o)],
           count(g, H.STORM_CROW)), ([(4, 4)], 1))


def case_i():
    out = []
    for face in (1, 4, 5):
        g, o = table(P.body(4, kw=frozenset({"indestructible"})))
        rolls(g, face)
        g.six_sided_die()
        out.append(len(OPP.pod_bodies(g, o)))
    check("I the die's faces: -4/-4 takes an indestructible 4/4, destroy not",
          out, [1, 0, 1])


def lands(g, n, name="Mountain"):
    return [g.make_permanent(CARD[name], sick=False) for _ in range(n)]


def case_j():
    g, o = table()
    g.make_permanent(CARD["Reckless Fireweaver"], sick=False)
    before = g.m["fireweaver_damage"]
    g.landfall(g.make_permanent(CARD["Treasure Vault"], sick=False))
    check("J an artifact land entering is an artifact entering",
          g.m["fireweaver_damage"] - before, len(OPP.living(g)))


def case_k():
    g = game("Marionette Apprentice")
    g.tokens(H.ROBOT, 1)
    rolls(g, 5, 6)
    before = g.m["apprentice_drain"]
    g.resolve(CARD["Reckless Endeavor"])
    check("K Reckless Endeavor's dead die together: the dead Apprentice sees the Robot",
          g.m["apprentice_drain"] - before, len(OPP.living(g)))


def case_l():
    g, o = table()
    lands(g, 8)
    v = lands(g, 1, "Treasure Vault")[0]
    SC.treasure_vault(g)
    check("L Treasure Vault: X=4 from eight other lands, the Vault sacrificed",
          (count(g, TREASURE), any(p is v for p in g.board)), (4, False))


def case_m():
    g, o = table()
    P.perms(o, "Sol Ring")
    g.cfg["answer_permanents"] = "all"
    lands(g, 5)
    lands(g, 1, "Underdark Rift")
    o.deck.library = [CARD_POD["Forest"]] * 20
    rolls(g, 3)
    g.underdark_rift()
    names = [c.name for c in o.deck.library]
    check("M Underdark Rift puts it beneath the top X cards",
          (len(o.perms), "Sol Ring" in names and names.index("Sol Ring")),
          (0, 3))


def case_n():
    g = game("Idol of Oblivion")
    lands(g, 8)
    g.dice_sinks()
    check("N Idol of Oblivion's {8}: a 10/10 Eldrazi, the Idol gone",
          (sum(p.card.name == "Eldrazi token" for p in g.board), any(p.card.name == "Idol of Oblivion"
                                    for p in g.board)), (1, False))


def case_o():
    g = game("Mondrak, Glory Dominus")
    lands(g, 3, "Plains")
    g.tokens(TREASURE, 3)
    p = g.board[0]
    g.mondrak_counter()
    check("O Mondrak's indestructible counter, two tokens sacrificed",
          (OPP.is_hardy(g, p), count(g, TREASURE)), (True, 4))


def case_p():
    g, o = table()
    for other in g.opponents:
        other.deck.fields = [CARD_POD["Forest"]]
    lands(g, 1, "Exotic Orchard")
    check("P Exotic Orchard makes only what their lands could",
          [set(u) for u in g.available_mana()], [{"G"}])


def case_q():
    g, o = table()
    g.tokens(TREASURE, 1)
    lands(g, 2, "Swamp")
    OPP.countered = lambda *a: True
    try:
        g.cast_and_resolve(CARD["Deadly Dispute"])
    finally:
        OPP.countered = REAL_COUNTERED
    check("Q a countered Deadly Dispute has still cost its sacrifice",
          count(g, TREASURE), 0)


def case_r():
    g, o = table()
    g.hand.append(CARD["Swamp"])
    OPP.countered = lambda *a: True
    try:
        g.cast_and_resolve(CARD["Big Score"])
    finally:
        OPP.countered = REAL_COUNTERED
    check("R a countered Big Score has still cost its discard",
          [c.name for c in g.graveyard if c.name == "Swamp"], ["Swamp"])


def case_s():
    g, o = table()
    d = g.make_permanent(CARD["Chaos Dragon"], sick=False)
    rolls(g, 1)                                  # every opponent beats a 1
    g.begin_combat()
    far = OPP.living(g)
    allowed = [x for x in far if id(x) not in g.dragon_barred]
    barred = [x for x in far if id(x) in g.dragon_barred]
    out = g.aim_attackers([[barred[0], [d]]], far)
    went = [x for x, grp in out if grp]
    check("S Chaos Dragon can't attack the highest roller",
          (bool(barred), [id(x) for x in went] == [id(x) for x in
                                                   went if x in allowed]),
          (True, True))


def case_t():
    g, o = table()
    g.hexed = None
    for other in g.opponents[1:]:
        other.alive = False
    g.make_permanent(CARD["Maddening Hex"], sick=False)
    g.hexed = o
    g.on_pod_cast(o, "spell")
    check("T with one opponent left, Maddening Hex stays on it",
          g.hexed is o, True)


def case_u():
    g, o = table()
    o.deck.graveyard = [CARD_POD["Forest"], P.PLAIN]
    g.deck_reanimate()
    perm = next(p for p in g.board if p.card.is_creature)
    g.sacrifice(perm)
    check("U the Deck's 20: their creature, and its death beats them",
          (o.alive, g.m["deck_of_many_kills"]), (False, 1))


def case_v():
    g = game("Black Market Connections")
    g.your_life = 5
    SC.black_market(g)
    check("V Black Market Connections takes one mode at least",
          (count(g, TREASURE), g.your_life), (1, 4))


def case_w():
    g = game("Jan Jansen, Chaos Crafter")
    g.tokens(TREASURE, 8)
    g.jan_jansen()
    check("W Jan Jansen makes Constructs of a spare Treasure",
          (count(g, TREASURE), count(g, H.CONSTRUCT)), (7, 2))


def case_x():
    g, o = table(P.body(3))
    g.make_permanent(CARD["Goldspan Dragon"], sick=False)
    rolls(g, 15)
    g.resolve(CARD["Berserker's Frenzy"])
    check("X Berserker's Frenzy 15+: nothing of theirs blocks",
          len(g.cant_be_blocked()), 1)


def case_y():
    g, o = table()
    for other in g.opponents:
        other.deck.library = [CARD_POD["Forest"]] * 5
    spell = next(c for c in PD.cards() if c.name == "Cut a Deal")
    o.deck.library = [CARD_POD["Forest"], spell, CARD_POD["Forest"]]
    g.library = [CARD["Mountain"]] * 60
    rolls(g, 4)
    g.wand()
    check("Y Wand of Wonder casts their draw spell and keeps the rest",
          (len(g.hand), len(o.deck.library), spell in o.deck.graveyard),
          (3, 2, True))


def case_z():
    g, o = table(P.body(6))
    g.tokens(H.ROBOT, 1)
    mine = g.board[-1]
    g.hand.append(CARD["Wyll's Reversal"])
    g.cfg["response_threat"] = 0.0
    lands(g, 3)
    rolls(g, 3)
    saved = g.self_protects(mine)
    check("Z Wyll's Reversal turns their removal onto their creature",
          (saved, len(OPP.pod_bodies(g, o)), len(g.hand)), (True, 0, 0))
    got = []
    for roll in (3, 20):
        g, o = table(P.body(6))
        g.tokens(H.ROBOT, 1)
        mine, g.pod_fate = g.board[-1], "steal"
        g.hand.append(CARD["Wyll's Reversal"])
        g.cfg["response_threat"] = 0.0
        lands(g, 3)
        rolls(g, roll)
        n = len(g.creatures())
        got.append((g.self_protects(mine), len(OPP.pod_bodies(g, o)),
                    len(g.creatures()) - n))
    check("Z2 a theft turned aside takes nothing; on 15 your copy takes theirs",
          got, [(True, 1, 0), (True, 0, 1)])


CASES = [case_x, case_y, case_z, case_q, case_r, case_s, case_t, case_u, case_v, case_w, case_a, case_b, case_c, case_d, case_e, case_f, case_g, case_h,
         case_i, case_j, case_k, case_l, case_m, case_n, case_o, case_p]


def run_cases():
    PASS.clear()
    FAIL.clear()
    for case in CASES:
        case()
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    good = 0
    for label, (obj, attr, value, want) in MUTATIONS.items():
        with T.Patch(obj, attr, value):
            broke = run_cases()
        ok = broke == want
        good += ok
        print(f"   {label}: broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    n = len(MUTATIONS)
    print(f"{good} passed, {n - good} failed ({n} mutations, exact sets)")
    return 0 if good == n else 1


MUTATIONS = {
    "Tithe waits for the upkeep": (
        H.HouseGame, "collect_tax", lambda self, kind: None, {"C"}),
    "Indulgence is painless": (
        EN, "PAIN_ON_COLOURED_TAP",
        {k: v for k, v in EN.PAIN_ON_COLOURED_TAP.items()
         if k != "Talisman of Indulgence"}, {"D"}),
    "you_sacrificed unheard": (
        H.HouseGame, "you_sacrificed", lambda self, perm: None, {"E"}),
    "no -1/-1 counters are left": (
        H.HouseGame, "shrink", lambda self, o, b, n: False, {"H"}),
    "nothing is aimable-checked": (
        OPP, "aimable", lambda g, b, name=None: True, {"F"}),
    "an artifact land is no artifact entering": (
        H.HouseGame, "entry_burn", lambda self, perm: None, {"J"}),
    "nothing is spare": (
        H.HouseGame, "spare_mana", lambda self, but=None: 0, {"L", "M", "N"}),
    "Orchard makes any colour": (
        H.HouseGame, "orchard", lambda self, units: units, {"P"}),
    "no cost is paid at the cast": (
        H.HouseGame, "cast_and_resolve",
        lambda self, c, from_hand=True: H.SagaGame.cast_and_resolve(
            self, c, from_hand), {"Q", "R"}),
    "Chaos Dragon goes anywhere": (
        H.HouseGame, "aim_attackers", lambda self, groups, alive: groups,
        {"S"}),
    "the Deck's loss clause unread": (
        H.HouseGame, "lose_by_deck", lambda self, o: None, {"U"}),
    "Wand only rolls": (H.HouseGame, "wand_worth", lambda self, c: 0, {"Y"}),
    "Wyll's Reversal is never cast": (
        H.HouseGame, "self_protects", lambda self, v: False, {"Z", "Z2"}),
    "Frenzy stops no blocker": (
        H.HouseGame, "cant_be_blocked",
        lambda self: H.SagaGame.cant_be_blocked(self), {"X"}),
}


if __name__ == "__main__":
    sys.exit(main())
