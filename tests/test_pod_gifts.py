"""What the pod's cards give their victim, and what else it does from hand
(§0z368): `edhmc.pod_gifts`, `tools.pod_deck_gifts`, `pod_tricks.save_in_combat`.

  A  Swords to Plowshares on your 5/5: five life
  B  Path to Exile: a basic, tapped
  C  Beast Within on your engine: a 3/3 Beast, sick
  D  An Offer You Can't Refuse counters your spell: two Treasures
  E  the same at a rival: life, a land, a body, Treasures
  F  Boseiju from hand at your engine; you find a basic; not with four lands,
     nor at nothing worth it
  G  Otawara returns a creature to your hand
  H  Heroic Intervention saves its attackers your blocks would kill, and a
     rival's blockers; none in hand, they die
  I  Perch Protection: the turn it promised goes to whoever threatens least
  J  the reader
  K  a pod's Living Death returns your Woe Strider, whose trigger makes a Goat
  O  `pod_gives` off

8 mutations, exact (`main`).
"""
import sys

import edhmc.opponents as OPP
import edhmc.pod_copies as CP
import edhmc.pod_decks as PD
import edhmc.pod_gifts as GF
import edhmc.pod_tricks as TR
from edhmc.engine import Card, Permanent
from tests import test_pod_colours as C
from tests import test_pod_decks as T
from tests.test_pod_poison import sick, table
from tools import pod_deck_gifts as READ

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CARD = T.CARD
LAND = frozenset({"Land"})


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def you(*things, hand=(), mana=6, lands=6, living=1, **cfg):
    g, o = table(hand=hand, mana=mana, living=living, **cfg)
    o.deck.lands = lands
    g.library = [Card(name="Forest", types=LAND, is_land=True,
                      produces=frozenset("G")) for _ in range(9)]
    for t in things:
        g.board.append(Permanent(t))
    return g, o


def ogre():
    return Card(name="Ogre", types=frozenset({"Creature"}), power=5,
                toughness=5, threat=8.0)


def engine():
    return Card(name="Engine", types=frozenset({"Enchantment"}), threat=9.0)


def board(g):
    return sorted((p.card.name, p.tapped, p.sick) for p in g.board)


def fight(hand, who="you", **cfg):
    """Its 6/6 attacks and your 8/8 blocks: (its dead, saved); or its 9/9
    attacks a rival's 6/6: (the rival's bodies left, saved)."""
    cfg["pod_attack_safety"] = False
    golem = Card(name="Golem", types=frozenset({"Creature"}), power=8,
                 toughness=8)
    g, o = you(*([golem] if who == "you" else []), hand=hand, living=2,
               **cfg)
    r = g.opponents[1]
    for x in (o, r):
        x.bodies, x.creatures = [], 0.0
    C.onto(o, sick("Ox", *((6, 6) if who == "you" else (9, 9))))
    b, dead = OPP.pod_bodies(g, o), set()
    OPP.untap_bodies(o, 1)
    if who == "you":
        OPP._attack_you(g, o, b, [0], dead)
        kept = TR.save_in_combat(g, o, [b[k] for k in dead])
        return len(dead), kept
    C.onto(r, sick("Cub", 6, 6))
    r.deck.hand, r.mana_left = [CARD[c] for c in hand], 6.0
    OPP.untap_bodies(r, 1)
    r.life = 1.0
    OPP._attack_rival(g, o, b, r, [0], dead)
    return len(OPP.pod_bodies(g, r)), g.m["pod_saved_in_combat"]


def run_cases():
    PASS.clear(), FAIL.clear()
    g, o = you(ogre(), hand=("Swords to Plowshares",))
    PD.answer(g, 0, o.deck.hand[0])
    check("A Swords", (board(g), g.your_life), ([], 45.0))
    g, o = you(ogre(), hand=("Path to Exile",))
    PD.answer(g, 0, o.deck.hand[0])
    check("B Path", (board(g), g.your_life), ([("Forest", True, True)], 40.0))
    g, o = you(engine(), hand=("Beast Within",))
    OPP._spot_at_you(g, PD.rolls(g, 0), opp=o, answer=(o.deck.hand[0], "spot"))
    check("C Beast Within", (board(g), [g.power_of(p) for p in g.board]),
          ([("Beast token", False, True)], [3]))
    g, o = you()
    had = g.treasures
    GF.give(g, g, CARD["An Offer You Can't Refuse"])
    check("D An Offer", g.treasures - had, 2)
    g.make_treasures = None                # an engine that keeps no count
    del g.treasures
    GF.give(g, g, CARD["An Offer You Can't Refuse"])
    made = len(g.board)
    for p in g.board[:1]:
        p.tapped = True
    GF.treasures_spent(g)
    check("D An Offer", (made, len(g.board)), (2, 1))
    g, o = you(living=2)
    r = g.opponents[1]
    r.bodies, r.creatures, r.treasures, r.life = [], 0.0, 0.0, 30.0
    r.deck.library = [T.FOREST] * 5
    lands = r.deck.lands
    for c, p in (("Swords to Plowshares", 4), ("Path to Exile", 0),
                 ("Pongify", 0), ("An Offer You Can't Refuse", 0)):
        GF.give(g, r, CARD[c], p)
    check("E a rival", (r.life, r.deck.lands - lands, [
        (b.power, b.toughness) for b in OPP.pod_bodies(g, r)], r.treasures),
        (34.0, 1, [(3, 3)], 2.0))
    out = []
    for lands, thing in ((6, engine()), (4, engine()),
                         (6, Card(name="Trinket", threat=1.0,
                                  types=frozenset({"Artifact"})))):
        g, o = you(thing, hand=("Boseiju, Who Endures",), lands=lands)
        GF.channel(g, 0)
        out.append((len(o.deck.hand), [n for n, *_ in board(g)]))
    check("F Boseiju", out, [(0, ["Forest"]), (1, ["Engine"]),
                             (1, ["Trinket"])])
    g, o = you(ogre(), hand=("Otawara, Soaring City",))
    GF.channel(g, 0)
    check("G Otawara", (len(o.deck.hand), board(g), [
        c.name for c in g.hand]), (0, [], ["Ogre"]))
    check("H Heroic Intervention", [
        fight(()), fight(("Heroic Intervention",)),
        fight((), "rival"), fight(("Heroic Intervention",), "rival")],
        [(1, False), (1, True), (0, 0), (1, 1)])
    g, o = you(living=2)
    C.onto(o, sick("Ox", 9, 9))
    GF.gifted_turn(g, Card(name="Perch Protection",
                           types=frozenset({"Instant"})))
    GF.gifted_turn(g, Card(name="Dawn's Truce", types=frozenset({"Instant"})))
    check("I Perch Protection", g.turns_owed, (1,))
    check("J the reader", [READ.read(t) for t in (
        "Counter target spell. Its controller may draw up to two cards at the "
        "beginning of the next turn's upkeep.",
        "Destroy target creature. Its controller gains 4 life.",
        "Its controller creates a 2/2 blue Bird creature token with flying.",
        "Destroy target creature.")],
        [[("gift", "draw", 2)], [("gift", "life", 4)],
         [("gift", "token", 1, 2, 2, True, ("bird",))], []])
    g, o = you()
    g.graveyard = [Card(name="Woe Strider", types=frozenset({"Creature"}),
                        power=3, toughness=2, script="woe_strider")]
    CP.exchange(g, o)
    check("K Living Death", sorted(p.card.name for p in g.board),
          ["Goat token", "Woe Strider"])
    g, o = you(ogre(), hand=("Swords to Plowshares",), pod_gives=False)
    PD.answer(g, 0, o.deck.hand[0])
    check("O off", (board(g), g.your_life), ([], 40.0))
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    def nothing(*a, **k):
        return None
    muts = {
        "you are given nothing": (set("ABCDF"), [
            (GF, "to_you", nothing)]),
        "rivals are given nothing": ({"E"}, [(GF, "to_rival", nothing)]),
        "power is not read": ({"A"}, [
            (GF, "power_of", lambda g, x: 0)]),
        "no land is kept back": ({"F"}, [(GF, "ENOUGH_LANDS", 0)]),
        "nothing is saved in combat": ({"H"}, [
            (TR, "save_in_combat", lambda *a, **k: False)]),
        "no turn is owed": ({"I"}, [(GF, "gifted_turn", nothing)]),
        "no enter trigger hears it": ({"K"}, [(CP, "your_enter", nothing)]),
        "the knob is not read": ({"O"}, [(GF, "on", lambda g: True)]),
    }
    bad = 0
    for label, (want, patches) in muts.items():
        print(f"-- {label}")
        old = [(w, n, getattr(w, n)) for w, n, _f in patches]
        for w, n, f in patches:
            setattr(w, n, f)
        try:
            broke = run_cases()
        finally:
            for w, n, f in old:
                setattr(w, n, f)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
