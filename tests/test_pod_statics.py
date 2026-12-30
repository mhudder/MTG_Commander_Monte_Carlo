#!/usr/bin/env python3
"""What the pod's cards do by being there, and what each trigger hears
(§0z360, §0z361).

    python -m tests.test_pod_statics
    python -m tests.test_pod_statics --mutate    # 15 mutations, exact

CASES
  A  a lord grows its tribe and not itself or others; when it dies they shrink
  B  a team keyword: a creature cast with a haste lord is not sick, one that
     flies by it blocks as a flier; with neither, sick
  C  an Equipment: the creature cast this turn puts the Greaves on and is not
     sick; at main phase 2 they are on the commander, who is no target; gone,
     it is one again
  D  a spell that costs less: paid less, the coloured part never
  E  land drops: two with an Exploration, out of the graveyard and off the
     library with what says so, one without
  F  a spell off the top of the library, if the filter names it
  G  twice the tokens, twice the counters or one more, a Treasure more
  H  a trigger once more: Panharmonicon for an entering creature, Roaming
     Throne for its tribe alone
  I  on Grand Abolisher's turn no rival counters and you cast nothing
  J  a spell that can't be countered is not
  K  Skullclamp: a 1/1 token and {1} are two cards
  L  `pod_static_text` off: none of A, D, E, G
  M  the filters: power, subtype, chosen type, token
  N  the limits: a player's first and second of a turn, once a turn, one or
     more, not the draw step's, a price
  O  your creature that entered, your creature that died, the life you lost
  P  The One Ring: one card, then two, for as much life as counters
  Q  the census's reader, a text a rule
  R  more tokens than any board holds stop at `MOST_BODIES` (§0z388)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  every filter fits                             -> A, F, H, M, O
  no body is read again                         -> A, B, C
  an Equipment moves nothing                    -> C
  nothing costs less                            -> D
  one land a turn                               -> E
  nothing off the library                       -> F
  no more than it says                          -> G
  a trigger is one trigger                      -> H
  no turn is quiet                              -> I
  every spell can be countered                  -> J
  a token is no food                            -> K
  the knob is not read                          -> L
  nobody counts the turn's events               -> N
  nobody looks at you                           -> O
  a small bound on a board                      -> R
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_events as EV
import edhmc.pod_statics as SX
from tests import test_pod_colours as C
from tests import test_pod_decks as T
from tools import pod_deck_census as CENSUS
from tools import pod_deck_statics as GRAMMAR

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CARD = T.CARD
G = 16


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def beast(name="Beast", p=3, t=3, mv=3, kin=(), effects=(), pips=(), kws=()):
    return PD.Card((name, "C", mv, "creature",
                    (mv, p, t, False, False, False, tuple(kws), False, False,
                     None), tuple(effects), pips, 0, G, tuple(kin), False))


def thing(name="Thing", effects=(), mv=2, role="other", types="E", a=0, b=0):
    return PD.Card((name, types, mv, "perm", (types, mv, role, a, b, False),
                    tuple(effects), (), 0, 0, (), False))


def static(*what):
    return (("static",) + what,)


def game(*perms, living=1, lands=0, bodies=(), **cfg):
    g, o = T.game(living=living, lands=lands, **cfg)
    C.hears(g)
    for p in perms:
        C.perm(o, p)
    C.onto(o, *bodies)
    o.deck.library = [T.FOREST] * 30
    o.deck.coloured = False
    o.deck.tribe = "elf"
    return g, o


def body(g, o, card):
    return next((b for b in OPP.pod_bodies(g, o) if b.card is card), None)


def size(g, o, *cards):
    return [(b.power, b.toughness) for b in (body(g, o, c) for c in cards)]


LORD = ("static", "lord", 1, 1, (), "kin:elf", True)
GREAVES = CARD["Lightning Greaves"]
PAN = thing("Panharmonicon", static("again", ("etb", "enters"), ""), types="A")
THRONE = thing("Throne", static("again", (), "chosen"), types="A")


def run_cases():
    PASS.clear()
    FAIL.clear()

    # -- A
    elf, cat = beast("Elf", kin=("elf",)), beast("Cat", kin=("cat",))
    lord = beast("Lord", 2, 2, kin=("elf",), effects=(LORD,))
    g, o = game(bodies=(lord, elf, cat))
    got = [size(g, o, lord, elf, cat)]
    PD.kill_body(g, o, body(g, o, lord))
    got.append(size(g, o, elf, cat))
    check("A a lord", got, [[(2, 2), (4, 4), (3, 3)], [(3, 3), (3, 3)]])

    # -- B
    got = []
    for kws in ((), ("haste",), ("flying",)):
        g, o = game(thing("Banner", static("lord", 0, 0, kws, "creature",
                                           False)))
        g.pod_seat = 0
        PD.enter(g, o, cat)
        b = body(g, o, cat)
        got.append((OPP.is_sick(o, b), b.reach and not b.reach_only))
    check("B a team keyword", got, [(True, False), (False, False),
                                    (True, True)])

    # -- C
    g, o = game(GREAVES, lands=6)
    g.pod_seat = 0
    o.deck.hand = [cat]
    PD.haste(g, o)
    fresh = body(g, o, cat)
    got = [fresh is not None and OPP.is_sick(o, fresh)]
    boss = beast("Boss", mv=2)
    T.give(o, boss.body._replace(cmdr=True))
    SX.dress(g, o, 0)
    got += [OPP.aimable(g, body(g, o, boss)), OPP.aimable(g, body(g, o, cat))]
    PD.PP.leave(g, o, o.perms[0], "dies")
    got.append(OPP.aimable(g, body(g, o, boss)))
    check("C an Equipment", got, [False, False, True, True])

    # -- D
    got = []
    dear = beast("Dear", mv=5, pips=(G,))
    cheap = beast("Cheap", mv=2, pips=(G, G))
    for card in (dear, cheap):
        g, o = game(*[thing("Medal", static("less", 1, "green"))] * 2, lands=5)
        o.deck.hand = [card]
        PD.cast(g, o, card)
        got.append(o.mana_left)
    check("D a spell that costs less", got, [2.0, 3.0])

    # -- E
    got = []
    for perms, hand, grave in (((), 2, 0), (("lands", 1), 2, 0),
                               (("play", "graveyard"), 0, 2),
                               (("play", "library"), 0, 0)):
        g, o = game(*([thing("Land", static(*perms))] if perms else ()))
        o.deck.hand = [T.FOREST] * hand
        o.deck.graveyard = [T.FOREST] * grave
        PD.play_lands(g, o)
        got.append((o.deck.lands, len(o.deck.hand), len(o.deck.graveyard),
                    len(o.deck.library)))
    check("E land drops", got, [(1, 1, 0, 30), (2, 0, 0, 30), (1, 0, 1, 30),
                                (1, 0, 0, 29)])

    # -- F
    got = []
    for top in (elf, cat):
        g, o = game(thing("Realm", static("top", "creature+kin:elf")), lands=3)
        o.deck.library.insert(0, top)
        PD.main2(g, o)
        got.append((len(o.bodies), len(o.deck.library)))
    check("F the top of the library", got, [(1, 30), (0, 31)])

    # -- G
    got = []
    grower = beast("Grower")
    for what in (("tokens", 2, 0), ("counters", 2, 0), ("counters", 1, 1),
                 ("treasure", 1)):
        g, o = game(thing("More", static(*what)), bodies=(grower,))
        PD.resolve(g, o, ("token", 1, 1, 1, False))
        PD.resolve(g, o, ("grow", 1), 0, grower)
        PD.resolve(g, o, ("treasure", 1))
        got.append((len(o.bodies) - 1, body(g, o, grower).power, o.treasures))
    check("G more of the same", got, [(2, 4, 2.0), (1, 5, 1.0), (1, 5, 1.0),
                                      (1, 4, 2.0)])

    # -- H
    got = []
    for perm in (PAN, THRONE):
        for kin in ("elf", "cat"):
            g, o = game(perm)
            PD.enter(g, o, beast("Drawer", kin=(kin,),
                                 effects=(("etb", "draw", 1),)))
            got.append(len(o.deck.hand))
    check("H a trigger once more", got, [2, 2, 2, 1])

    # -- I, J
    roll, EN.crn_random = EN.crn_random, lambda g, stream: 0.0
    try:
        got = []
        for perms, card in (((), dear), ((thing("Quiet", static("quiet")),),
                                         dear),
                            ((), beast("Sure", 8, 8, 5,
                                       effects=static("sure", "self")))):
            g, o = game(*perms, living=2, lands=9)
            r = g.opponents[1]
            C.with_mana(r, 2, 2)
            r.deck.hand = [CARD["Counterspell"]]
            g.pod_seat = 0
            big = card if card.name == "Sure" else beast("Big", 8, 8, 5)
            o.deck.hand = [big]
            PD.cast(g, o, big)
            got.append((len(o.bodies), SX.quiet(g), SX.quiet(g, but=o)))
        g.hand = [c for c in g.library if "Instant" in c.types][:1]
        C.perm(o, thing("Quiet", static("quiet")))
        spell = OPP.pay_response(g, g.hand[0], "x") if g.hand else False
    finally:
        EN.crn_random = roll
    check("I a quiet turn", (got[:2], spell, g.m["you_were_silenced"] > 0),
          ([(0, False, False), (1, True, False)], False, True))
    check("J it can't be countered", got[2][0], 1)

    # -- K
    g, o = game(lands=2)
    C.perm(o, CARD["Skullclamp"])
    OPP.pod_token(g, o, "Token", 1, 1)
    OPP.pod_token(g, o, "Token", 2, 2)
    SX.clamp(g, o, 0)
    check("K Skullclamp", (len(o.bodies), len(o.deck.hand), o.mana_left),
          (1, 2, 1.0))

    # -- L
    g, o = game(thing("Medal", static("less", 1, "green")),
                thing("Land", static("lands", 1)),
                thing("More", static("tokens", 2, 0)), bodies=(lord, elf),
                pod_static_text=False)
    check("L off", (size(g, o, elf), SX.cost(o, dear), SX.land_drops(o),
                    SX.tokens(g, o, 1)), ([(3, 3)], 5, 1, 1))

    # -- R
    g, o = game()
    OPP.pod_token(g, o, "Token", 1, 1, n=60)
    few = len(o.bodies)
    OPP.pod_token(g, o, "Token", 1, 1, n=2 ** 34)
    check("R a board has a bound", (few, len(o.bodies)), (60, 1000))

    # -- M
    big, small = EV.of_card(beast(p=4, kin=("elf",))), EV.of_card(cat)
    token = EV.of_body(OPP.PodBody(1, 0, False, 1, kin=("elf",)))
    shape = EV.of_card(beast(p=1, kin=("shapeshifter", "*")))
    check("M the filters", [[EV.fits(f, s, o) for s in (big, small, token,
                                                        shape)] for f in (
        "creature+power>=4", "power<=2", "kin:elf", "chosen",
        "nontoken+kin:elf", "token", "kin:cat|token")], [
        [True, False, False, False], [False, False, True, True],
        [True, False, True, True], [True, False, True, True],
        [True, False, False, True], [False, False, True, False],
        [False, True, True, True]])

    # -- N
    def heard(when, filt, events, mana=0):
        g, o = game(bodies=(beast("Ear", effects=(
            (when, "drain", filt, 1) + ((0,) if when in EV.TAXED else ()),)),),
            living=2)
        o.mana_left = float(mana)
        life = g.your_life
        for event, seat, who, n in events:
            g.pod_seat = seat
            EV.tell(g, event, g.opponents[who], EV.of_card(cat)
                    if event != "draw" else None, n=n)
        return life - g.your_life
    three = [("cast", 1, 1, 1)] * 3
    check("N the limits", [
        heard("ocast", "@1", three), heard("ocast", "@2", three),
        heard("ocast", "@1", three + [("cast", 0, 1, 1)]),
        heard("enters", "@once", [("enters", 0, 0, 2)] * 2),
        heard("enters", "@batch", [("enters", 0, 0, 2)] * 2),
        heard("odraw", "@extra", [("draw", 1, 1, 1)]),
        heard("odraw", "@extra", [("draw", 1, 1, 3)]),
        heard("odraw", "@extra", [("draw", 0, 1, 1)]),
        heard("enters", "$2", [("enters", 1, 0, 3)], mana=5)],
        [1, 1, 2, 1, 2, 0, 2, 1, 2])

    # -- O
    g, o = game(bodies=(beast("Ear", effects=(
        ("oenters", "drain", "creature+power>=4", 1),
        ("odies", "life", "creature", 10),
        ("olose", "treasure", "", EV.AMOUNT))),))
    g.your_life = 30.0
    g.pod_looked = ([], [(None, 30.0), (o, o.life)])
    mine, less = T.yours(4, 4), T.yours(2, 2)
    g.board += [mine, less]
    EV.look(g)
    got = [30.0 - g.your_life, o.treasures]
    g.board.remove(mine)
    g.graveyard.append(mine.card)
    EV.look(g)
    got += [o.life, o.treasures]
    check("O what happened to you", got, [1.0, 0.0, 50.0, 1.0])

    # -- P
    g, o = game()
    ring = CARD["The One Ring"]
    got = []
    for _ in range(3):
        PD.trigger(g, o, ring, "turn")
        got.append((len(o.deck.hand), o.life))
    check("P The One Ring", got, [(1, 40.0), (3, 39.0), (6, 37.0)])

    # -- Q
    GRAMMAR.KINS |= {"elf", "dragon", "human", "zombie"}

    def read(text, line="Enchantment", **kw):
        return CENSUS.row_of(dict({
            "name": "Card", "oracle_text": text, "type_line": line,
            "mana_cost": "{2}", "cmc": 2, "colors": [], "keywords": []},
            **kw))[5]
    check("Q the reader", [
        read("Other Elves you control get +1/+1 and have trample."),
        read("Dragon spells you cast cost {2} less to cast."),
        read("You may play an additional land on each of your turns."),
        read("Whenever a creature you control with power 4 or greater enters, "
             "draw a card."),
        read("Whenever an opponent casts their first noncreature spell each "
             "turn, draw a card unless that player pays {1}."),
        read("Whenever another nontoken Zombie you control enters, draw a "
             "card. This ability triggers only once each turn."),
        read("Whenever a creature dies, each opponent loses 1 life."),
        read("Whenever you cast an Elf spell, you may pay {G}. If you do, "
             "draw a card."),
        read("{T}, Sacrifice ten nonland permanents: Each opponent loses 10 "
             "life."),
        read("Whenever a frobnicating creature you control enters, draw a "
             "card."),
    ], [
        (("static", "lord", 1, 1, ("trample",), "kin:elf", True),),
        (("static", "less", 2, "kin:dragon"),),
        (("static", "lands", 1),),
        (("enters", "draw", "creature+power>=4", 1),),
        (("ocast", "draw", "noncreature@1", 1, 1),),
        (("enters", "draw", "nontoken+kin:zombie@once", 1),),
        (("death", "drain", 1), ("odies", "drain", "creature", 1)),
        (("ycast", "draw", "kin:elf$1", 1),),
        (),
        ()])                       # until §0z396 a card a turn
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    def one(*a, **k):
        return 1
    muts = {
        "every filter fits": ({"A", "F", "H", "M", "O"},
                              [(EV, "fits", lambda f, s, o: True)]),
        "no body is read again": ({"A", "B", "C"}, [
            (SX, "shifted", lambda o, b, s, worn=(): (s[0], s[1], set()))]),
        "an Equipment moves nothing": ({"C"}, [
            (SX, "put_on", lambda *a: None)]),
        "nothing costs less": ({"D"}, [(SX, "cost", lambda o, c: c.mv)]),
        "one land a turn": ({"E"}, [(SX, "land_drops", one)]),
        "nothing off the library": ({"F"}, [(SX, "top_spell",
                                             lambda o: [])]),
        "no more than it says": ({"G"}, [
            (SX, "tokens", lambda g, o, n, treasure=False: n),
            (SX, "counters", lambda g, o, n: n)]),
        "a trigger is one trigger": ({"H"}, [(SX, "times", one)]),
        "no turn is quiet": ({"I"}, [(SX, "quiet",
                                      lambda g, but=None: False)]),
        "every spell can be countered": ({"J"}, [(SX, "sure",
                                                  lambda o, c: False)]),
        "a token is no food": ({"K"}, [(SX, "CLAMPS", 0)]),
        "the knob is not read": ({"L"}, [
            (SX, "of", lambda o: [(s, x.card) for x in (*o.perms, *o.bodies)
                                  if x.card is not None
                                  for s in x.card.statics])]),
        "nobody counts the turn's events": ({"N"}, [
            (EV, "so_far", lambda g, e, by, what, n: [])]),
        "a small bound on a board": ({"R"}, [(OPP, "MOST_BODIES", 40)]),
        "nobody looks at you": ({"O"}, [(EV, "look", lambda g: None)]),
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
