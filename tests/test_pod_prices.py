#!/usr/bin/env python3
"""What the pod's cards cost their own player and ask first (§0z396):
`edhmc.pod_prices`, `tools.pod_deck_prices`, `tools.pod_deck_fixes`.

    python -m tests.test_pod_prices
    python -m tests.test_pod_prices --mutate   # 15 mutations, exact sets

CASES
  A  Village Rites with nothing to sacrifice is not cast (601.2h); with a
     token it takes the token and draws two; the last creature worth keeping
     is not fodder
  B  Phyrexian Arena's life; a shock land's 2 while it has them to spare, else
     tapped; a fetch land's 1 always
  C  a condition is asked as the ability resolves (603.4); the city's blessing
     is for good (702.131b)
  D  "you may pay {2}. If you do": with the mana, else nothing; life never
     below its floor
  E  a card on top is no card in hand; one buried is in the graveyard; cascade
     (702.85a) casts the first cheaper nonland and puts the rest on the bottom
  F  X of Toxic Deluge: what kills the rivals' creatures and spares its own,
     paid in life
  G  two copies of one basic are two cards: a land drop leaves the other
  H  the reader: conditions, prices, "deals combat damage" for each creature,
     a trigger nobody can read is nothing, "nonartifact, nonblack"
  I  Mystic Remora leaves when its upkeep costs 3 (702.24a)
  J  every entry of `pod_deck_fixes` is a card of the lists, and one whose
     text has changed is refused
  K  an end-step trigger at the end step, an upkeep's not
  L  a Clue is cracked with the last two mana (701.36a)
  M  Unnatural Growth doubles after the lord's +1/+1; Jodah counts
  N  a rival's card cast from its library is still its own: spell, creature
     and permanent leave for its graveyard (108.3, 400.7)

MUTATIONS, WRITTEN BEFORE THE RUN: beside each one below.
"""
import sys

import edhmc.opponents as OPP
import edhmc.pod_colours as CO
import edhmc.pod_decks as PD
import edhmc.pod_prices as PR
import edhmc.pod_statics as SX
import edhmc.pod_theft as TH
from tests import test_pod_statics as Z
from tools import pod_deck_census as CENSUS
from tools import pod_deck_fixes as FX
from tools import pod_deck_prices as P
from tools import pod_deck_statics as GRAMMAR

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CARD = Z.CARD
FOREST = Z.T.FOREST


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def spell(name="Spell", mv=1, effects=()):
    return PD.Card((name, "S", mv, "spell", None, tuple(effects), (), 0, 0, (),
                    False))


def hand(o):
    return [c.name for c in o.deck.hand]


def run_cases():
    PASS.clear()
    FAIL.clear()
    rites = CARD["Village Rites"]

    # -- A
    got = []
    for board in ("nothing", "a token", "a dragon"):
        g, o = Z.game(lands=3, bodies=(
            [Z.beast("Dragon", 6, 6, 6)] if board == "a dragon" else []))
        if board == "a token":
            OPP.pod_token(g, o, "Token", 1, 1)
        o.deck.hand = [rites]
        can = CO.can_pay(o, rites)
        if can:
            PD.cast(g, o, rites)
        got.append((can, len(o.bodies), len(o.deck.hand)))
    check("A a creature is the price", got,
          [(False, 0, 1), (True, 0, 2), (False, 1, 1)])

    # -- B
    g, o = Z.game()
    PD.trigger(g, o, CARD["Phyrexian Arena"], "turn")
    got = [(len(o.deck.hand), o.life)]
    for name, life in (("Blood Crypt", 40.0), ("Blood Crypt", 7.0),
                       ("Bloodstained Mire", 7.0)):
        g, o = Z.game()
        o.life = life
        o.deck.hand = [CARD[name]]
        PD.play_lands(g, o)
        got.append((o.life, o.mana_left))
    check("B life is paid", got, [(1, 39.0), (38.0, 1.0), (7.0, 0.0),
                                  (6.0, 1.0)])

    # -- C
    g, o = Z.game(lands=6)
    asks = {"gained": ("gained", 3), "lands": ("lands", 7),
            "artifacts": ("have", "artifact", 2), "none": ("lack", "kin:elf", 1),
            "hand": ("hand", 2), "city": ("city",)}

    def now():
        return "".join("01"[PR.holds(g, o, c)] for c in asks.values())
    one = now()
    PR.did(o, "gained", 3)
    o.deck.lands, o.treasures = 9, 2
    C_ELF = Z.beast("Elf", kin=("elf",))
    Z.C.onto(o, C_ELF)
    o.deck.hand = [FOREST, FOREST]
    two = now()
    o.deck.lands, o.treasures, o.bodies = 1, 0, []
    check("C what it asks", (one, two, now()), ("000110", "111001", "100101"))

    # -- D
    got = []
    for price, mana, life in ((("mana", 2), 1, 40.0), (("mana", 2), 3, 40.0),
                              (("life", 3), 0, 8.0), (("life", 3), 0, 9.0)):
        g, o = Z.game(lands=mana)
        o.life = life
        PD.resolve(g, o, ("if", (("paid", (price,)),), (("draw", 1),)), 0,
                   rites)
        got.append((len(o.deck.hand), o.mana_left, o.life))
    check("D may pay; if it does", got, [
        (0, 1.0, 40.0), (1, 1.0, 40.0), (0, 0.0, 8.0), (1, 0.0, 6.0)])

    # -- E
    big, small = Z.beast("Big", 5, 5, 5), Z.beast("Small", 2, 2, 2)
    got = []
    for what in ("topdeck", "bury", "cascade"):
        g, o = Z.game(lands=7)
        o.deck.library = [FOREST, small, FOREST, big] if what != "cascade" \
            else [FOREST, big, small, FOREST]
        PD.resolve(g, o, (what, 1), 0, spell(mv=4))
        got.append((o.deck.library[0].name, len(o.deck.library), hand(o),
                    [c.name for c in o.deck.graveyard],
                    [b.card.name for b in o.bodies]))
    check("E the library", got, [
        ("Big", 4, [], [], []), ("Forest", 3, [], ["Big"], []),
        ("Forest", 3, [], [], ["Small"])])

    # -- F
    deluge = CARD["Toxic Deluge"]
    g, o = Z.game(living=2, bodies=[Z.beast("Own", 5, 5, 5)])
    Z.C.onto(g.opponents[1], *[Z.beast(f"R{k}", 3, 2, 3) for k in range(3)])
    a, x = PR.sized(g, o, deluge, deluge.data, 0)
    PR.pay_x(g, o, deluge, x)
    check("F X is two", (a[4], x, o.life), (2, 2, 38.0))

    # -- G
    g, o = Z.game()
    o.deck.hand = [FOREST] * 2
    PD.play_lands(g, o)
    check("G the other Forest", (o.deck.lands, hand(o)), (1, ["Forest"]))

    # -- H
    GRAMMAR.KINS |= {"elf"}

    def read(text, line="Enchantment"):
        r = CENSUS.row_of({
            "name": "Card", "oracle_text": text, "type_line": line,
            "mana_cost": "{2}", "cmc": 2, "colors": [], "keywords": []})
        return r[5] or r[4]
    check("H the reader", [
        read("At the beginning of your end step, if you gained life this turn, "
             "draw a card."),
        read("Whenever a creature you control deals combat damage to a player, "
             "draw a card."),
        read("At the beginning of your upkeep, you may pay {2}. If you do, "
             "draw a card."),
        read("Whenever you frob the widget, draw a card.")[2:3],
        read("As an additional cost to cast this spell, sacrifice a creature."
             "\nDraw two cards.", "Sorcery"),
        read("Destroy target nonartifact, nonblack creature.", "Instant"),
    ], [
        (("end", "if", (("gained", 1),), (("draw", 1),)),),
        (("hits", "draw", "creature", 1),),
        (("turn", "if", (("paid", (("mana", 2),)),), (("draw", 1),)),),
        ("other",),
        (("cast", "draw", 2), ("cost", (("sac", "C", 1, False),))),
        ("one", "destroy", "C", 1, 99, 0, 0, "!artifact+!black"),
    ])

    # -- I
    g, o = Z.game(CARD["Mystic Remora"])
    got = []
    for _ in range(3):
        o.mana_left = 5.0
        PD.trigger(g, o, CARD["Mystic Remora"], "turn")
        got.append((len(o.perms), o.mana_left))
    check("I it gets old", got, [(1, 4.0), (1, 3.0), (0, 5.0)])

    # -- J
    known = {c.name for c in PD.cards()}
    row = ("Gamble", "S", 1, "spell", None, (), (), 0, 0, (), False)
    try:
        FX.apply(row, {"oracle_text": "Discard your hand."})
        refused = False
    except SystemExit:
        refused = True
    check("J the one-card table",
          ([n for n in FX.FIXES if n not in known], refused,
           FX.apply(row, {"oracle_text": "Search. Discard a card at random."})
           [5]), ([], True, (("cast", "toss", 1),)))

    # -- K
    ends = Z.thing("Ends", (("end", "draw", 1), ("turn", "life", 1)))
    g, o = Z.game(ends)
    PD.cleanup(g, o)
    one = len(o.deck.hand), o.life
    PD.upkeep(g, 0)
    check("K at its own step", (one, (len(o.deck.hand), o.life)),
          ((1, 40.0), (1, 41.0)))

    # -- L
    got = []
    for mana in (1, 3):
        g, o = Z.game(lands=mana)
        PD.resolve(g, o, ("clue", 1), 0, rites)
        PR.crack(g, o, 0)
        got.append((o.deck.clues, len(o.deck.hand), o.mana_left))
    check("L a Clue", got, [(1, 0, 1.0), (0, 1, 1.0)])

    # -- M
    elf = Z.beast("Elf", 3, 3, kin=("elf",))
    lord = Z.beast("Lord", 2, 2, kin=("elf",), effects=(Z.LORD,))
    g, o = Z.game(CARD["Unnatural Growth"], bodies=(lord, elf))
    got = [Z.size(g, o, lord, elf)]
    g, o = Z.game(bodies=(CARD["Jodah, the Unifier"], elf))
    got.append(Z.size(g, o, CARD["Jodah, the Unifier"], elf))
    check("M sizes", got, [[(4, 4), (8, 8)], [(6, 6), (3, 3)]])
    # -- N
    g, o = Z.game(living=2)
    r = g.opponents[1]
    r.deck.graveyard.clear()
    elf = Z.beast("Elf", 3, 3)
    thing = Z.thing("Thing", (("turn", "life", 1),))
    for c in (elf, thing, spell()):
        PD.cast_free(g, o, TH._taken(c, r, cast=True))
    OPP.kill_pod_bodies(g, o, lambda b: b.card is not None
                        and b.card.name == "Elf")
    PD.perm_left(g, o, o.perms.pop(), "dies")
    check("N another's card", (sorted(c.name for c in r.deck.graveyard),
                               [c.name for c in o.deck.graveyard]),
          (["Elf", "Spell", "Thing"], []))
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    def nothing(*a, **k):
        return None
    real_holds, real_land = PR.holds, PD.land_enters
    real_free = PD.cast_free

    def twice(g, o, land, tapped=False):
        PD.drop(o.deck.hand, land)
        return real_land(g, o, land, tapped)
    muts = {
        "nothing is paid": ({"A", "D"}, [(PR, "pay", nothing)]),
        "every price can be paid": ({"A", "B", "D"}, [
            (PR, "able", lambda *a: True), (PR, "LIFE_KEPT", -99)]),
        "life is free": ({"B", "D", "F"}, [(PR, "lose", nothing)]),
        "every condition holds": ({"C"}, [
            (PR, "holds", lambda g, o, c, card=None: c[0] != "paid"
             or real_holds(g, o, c, card))]),
        "nothing is revealed": ({"E"}, [(PR, "reveal", nothing)]),
        "X is one": ({"F"}, [(PR, "sized", lambda g, o, c, a, left: (
            a[:4] + (1,) + a[5:], 1))]),
        "a land leaves the hand twice": ({"G"}, [(PD, "land_enters", twice)]),
        "nothing guards a trigger": ({"H"}, [
            (P, "gate", lambda rest: [((), rest)])]),
        "nothing gets old": ({"I"}, [(PR, "ages", nothing)]),
        "the table is not read": ({"J"}, [
            (FX, "apply", lambda row, card: row)]),
        "no end step": ({"K"}, [(PD, "end_step", nothing)]),
        "no Clue is cracked": ({"L"}, [(PR, "crack", nothing)]),
        "nothing moves a body": ({"M"}, [(SX, "rules", lambda *a: ())]),
        "a card cast is the caster's": ({"N"}, [
            (PD, "cast_free", lambda g, o, c: real_free(
                g, o, c.base if c.taken else c))]),
        "the least it has is a dragon": ({"A"}, [(PR, "FODDER_WORTH", 99)]),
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
