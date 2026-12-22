#!/usr/bin/env python3
"""The pod's colours, thefts and triggers, and rivals' counterspells
(§0z353-§0z357).

    python -m tests.test_pod_colours
    python -m tests.test_pod_colours --mutate    # 15 mutations, exact

CASES
  A  a spell needs a source for each coloured symbol at once: {1}{U}{U} off
     Island, Forest, Forest no, off two Islands and a Forest yes; a hybrid
     symbol takes either; a dual pays one symbol, not two; off, only the count
  B  paying takes the source the symbol needs and leaves the flexible one
  C  the land it plays, and the land it searches for, is the colour it lacks
  D  a rock makes its own colours, a Treasure any, a colourless source none
  E  protection: your black removal has no target in a creature with
     protection from black, a white one has; a wrath takes it; theirs cannot
     aim at your Karmic Guide with a black card
  F  a creature with protection from black is not blocked by a black one, and
     takes no damage from one it blocks
  G  a stealing card takes your creature: it is theirs at its size, sick, has
     not died, and goes to YOUR graveyard when it does
  H  a creature borrowed attacks this turn and is back at the cleanup step;
     the spell is cast before combat, and not for nothing
  I  your commander stolen cannot be cast from the command zone; when it dies
     it is there, for {2} more
  J  a rival's creature stolen keeps its text, and its owner gets the card
     when it dies; a stolen commander is not in its owner's command zone
  K  the thief leaves the game: you have your creature back; its owner does:
     it is gone
  L  a trigger works each time: three creature spells draw three cards off
     Beast Whisperer, a noncreature none; off, one a turn in the upkeep
  M  yours are heard: your spell gives Rhystic Study a card unless you pay,
     settled when the pod's round begins; your draws are heard then; what
     would take your permanent waits too
  N  landfall, a token entering, their draws, life gained, an attack
  O  a rival pays a tax it can spare and not one it cannot
  P  a loop stops at `CAP`
  Q  an opponent counters a rival's dear spell, the card gone to its
     graveyard and nothing entered; a cheap one it lets go; off, neither

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  every source makes every colour               -> A, B, D
  a payment takes any source                    -> B
  every land is as good                         -> C
  nothing has protection                        -> E, F
  what is stolen has died too                   -> G, I
  a stolen creature is its thief's card         -> G, I, J
  nothing goes back                             -> H, K
  a stealing spell is always worth it           -> H
  nobody leaves the game                        -> K
  nothing is heard                              -> J, L, M, N, O
  every spell passes the filter                 -> L, N
  nothing waits for the end of your turn        -> M
  nobody pays                                   -> M, O
  there is no cap                               -> P
  rivals fear nothing                           -> Q
Two were corrected after the first run: a land is chosen by the sources that
stand, not by this turn's mana, so C does not read the first; and P compared
with `CAP` itself, which the mutation had moved.
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_colours as CO
import edhmc.pod_decks as PD
import edhmc.pod_events as EV
import edhmc.pod_theft as TH
from tests import test_pod_decks as T

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CARD = T.CARD
W, U, B, R, G = 1, 2, 4, 8, 16


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def made(name="Card", types="I", mv=2, kind="spell", data=None, effects=(),
         pips=(), makes=0, colours=0):
    return PD.Card((name, types, mv, kind, data, tuple(effects), pips, makes,
                    colours))


def beast(name="Beast", p=3, t=3, mv=3, kws=(), effects=(), colours=G,
          fly=False):
    return made(name, "C", mv, "creature",
                (mv, p, t, fly, False, bool(colours & B), tuple(kws), False,
                 False, None), effects, (), 0, colours)


def with_mana(o, *masks):
    o.deck.sources = list(masks)
    o.deck.pool, o.deck.lands = list(masks), len(masks)
    o.mana_left = float(len(masks))


def hears(g):
    """Every opponent listens for everything, and nothing is owed yet."""
    for o in g.opponents:
        o.deck.listens, o.deck.fired, o.deck.owed = EV.WHENS, {}, []
    g.pod_event_depth, g.pod_draws_told = 0, g.m["cards_drawn"]
    return g


def onto(o, *cards):
    for c in cards:
        T.give(o, c.body._replace())


def perm(o, card):
    p = PD.PP.PodPerm(card.data)
    p.card = card
    o.perms.append(p)
    return p


def aimed(g):
    """Every roll of an opponent's is 0: it picks you."""
    PD.rolls = lambda g, i: (0.0,) * 8
    return g


def run_cases():
    PASS.clear()
    FAIL.clear()

    # -- A
    uu = made(mv=3, pips=(U, U))
    mix = made(mv=2, pips=(W | U, G))
    g, o = T.game()
    got = []
    for card, masks in ((uu, (U, G, G)), (uu, (U, U, G)), (mix, (U, G)),
                        (mix, (G, G)), (uu, (U | G, U | G, R)),
                        (made(mv=2, pips=(U, G)), (U | G, R))):
        with_mana(o, *masks)
        got.append(CO.can_pay(o, card))
    with_mana(o, U, G, G)
    o.deck.coloured = False
    got.append(CO.can_pay(o, uu))
    o.deck.coloured = True
    check("A a source for each coloured symbol", got,
          [False, True, True, False, True, False, True])

    # -- B
    with_mana(o, U | G, U, R)
    CO.pay(o, made(mv=2, pips=(U,)))
    o.mana_left -= 2
    check("B the flexible source is left", CO.sync(o), [U | G])

    # -- C
    g, o = T.game(living=1)
    lands = {c: CARD[c] for c in ("Forest", "Island", "Swamp")}
    with_mana(o, G, G)
    o.deck.hand = [lands["Forest"], lands["Swamp"], lands["Island"],
                   made(mv=3, pips=(U,))]
    first = PD.land_to_play(g, o).name
    o.deck.library = [lands["Forest"], lands["Swamp"], lands["Island"]]
    PD.take_lands(g, o, 1)
    check("C the colour it lacks",
          (first, o.deck.sources[-1], len(o.deck.library)), ("Island", U, 2))

    # -- D
    g, o = T.game(living=1, perms=["Arcane Signet", "Sol Ring"])
    o.deck.sources, o.deck.lands, o.treasures = [G], 1, 1.0
    o.mana_left = 1.0
    PD.untap(g, o)
    check("D what each source makes", (o.mana_left, sorted(o.deck.pool)),
          (5.0, [G, CO.ANY, CO.ANY, CO.COLOURLESS, CO.COLOURLESS]))

    # -- E
    g, o = T.game(living=2)
    wall = beast("Walled", kws=("pro:B",))
    onto(o, wall)
    b = o.bodies[0]
    black = next(c.name for c in PD.cards() if c.colours == B
                 and c.kind == "answer" and c.data[0] == "one")
    white = next(c.name for c in PD.cards() if c.colours == W
                 and c.kind == "answer" and c.data[0] == "one")
    guide = T.yours(2, 2, 5, "Karmic Guide")
    aims = [OPP.aimable(g, b, black), OPP.aimable(g, b, white),
            PD.best_of_rivals(g, g.opponents[1],
                              ("one", "destroy", "C", 1, 99, 0, 0),
                              CARD[black])[1] is None,
            PD.aims(guide, CARD[black]), PD.aims(guide, CARD[white])]
    PD.sweep(g, o, ("all", "destroy", "C", 99, 99, 0, 0), (0.0,) * 8, "Wrath")
    check("E protection stops the aim, not a wrath", (aims, len(o.bodies)),
          ([False, True, True, False, True], 0))

    # -- F
    def fight(attacker, blocker):
        g, o = T.game(living=1)
        onto(o, attacker, blocker)
        a = OPP._pod_atk(0, 0, o.bodies[0])
        blk = [x for x in OPP.available_blockers(g, o)[0] if x.ref == 1]
        asg = OPP.plan_blocks(g, 1.0, [a], blk, 1)
        return bool(asg.get(0)), OPP._blocker_dies(a, blk[0])
    dark, plain = beast("Dark", colours=B), beast("Plain", colours=G)
    check("F not blocked by it, not hurt by it",
          (fight(wall, dark)[0], fight(wall, plain)[0], fight(dark, wall)[1],
           fight(plain, wall)[1]), (False, True, False, True))

    # -- G
    rolls = PD.rolls
    try:
        thief = made("Thief", "S", 4, effects=(
            ("cast", "steal", "C", True, "one"),))
        g, o = T.game(living=1, lands=4)
        aimed(g).pod_seat = 0
        p = T.yours(5, 4, 5)
        g.board.append(p)
        o.deck.hand = [thief]
        PD.cast(g, o, thief)
        b = o.bodies[0]
        got = (len(g.board), b.power, b.toughness, OPP.is_sick(o, b),
               g.m["stolen_from_you"], len(g.graveyard))
        PD.kill_body(g, o, b)
        check("G your creature is theirs, and yours when it dies",
              got + ([c.name for c in g.graveyard],
                     T.names(o.deck.graveyard)),
              (0, 5, 4, True, 1, 0, ["Your Beast"], ["Thief"]))

        # -- H
        loan = made("Loan", "S", 3, effects=(
            ("cast", "steal", "C", False, "one"),))
        g, o = T.game(living=1, lands=6)
        aimed(g).pod_seat = 0
        o.deck.hand = [loan]
        PD.haste(g, o)
        PD.main2(g, o)
        kept = len(o.deck.hand)
        g.board.append(p := T.yours(5, 4, 5))
        PD.main2(g, o)
        kept += len(o.deck.hand)
        PD.haste(g, o)
        got = (kept, len(o.bodies), any(OPP.is_sick(o, x) for x in o.bodies),
               len(g.board))
        PD.cleanup(g, o)
        check("H borrowed for the turn", got + (
            len(o.bodies), any(q is p for q in g.board)),
            (2, 1, False, 0, 0, True))

        # -- I
        g, o = T.game(living=1, lands=4)
        aimed(g).pod_seat = 0
        g.board.append(EN.Permanent(card=g.commander))
        g.commander_cast, tax = True, g.commander_tax
        TH.from_you(g, o, g.board[0], "steal")
        away = (g.commander_cast, g.commander_tax - tax >= 50)
        PD.kill_body(g, o, o.bodies[0])
        check("I your commander", away + (
            g.commander_cast, g.commander_tax - tax, len(g.graveyard)),
            (False, True, False, 2, 0))

        # -- J
        g, o = T.game(living=2)
        r = g.opponents[1]
        hears(g)
        singer = beast("Singer", effects=(("ycast", "draw", "", 1),))
        onto(r, singer)
        TH.from_rival(g, o, r, r.bodies[0], "steal")
        before = len(o.deck.hand)
        EV.tell(g, "cast", o, EV.of_card(singer))
        drew = len(o.deck.hand) - before
        PD.kill_body(g, o, o.bodies[0])
        r.commander = beast("Chief").leader
        T.give(r, r.commander)
        TH.from_rival(g, o, r, r.bodies[0], "steal")
        gone = OPP.commander_out(g, r)
        PD.kill_body(g, o, o.bodies[0])
        check("J a rival's", (drew, T.names(r.deck.graveyard), gone,
                              OPP.commander_out(g, r)),
              (1, ["Singer"], True, False))

        # -- K
        g, o = T.game(living=2)
        r = g.opponents[1]
        g.board.append(p := T.yours())
        TH.from_you(g, o, p, "steal")
        onto(r, singer)
        TH.from_rival(g, o, r, r.bodies[0], "steal")
        r.life = 0.0
        OPP._check_eliminations(g)
        left = len(o.bodies)
        onto(o, singer)
        o.life = 0.0
        OPP._check_eliminations(g)
        check("K someone leaves the game",
              (left, any(q is p for q in g.board)), (1, True))
    finally:
        PD.rolls = rolls

    # -- L
    g, o = T.game(living=1, bodies=["Beast Whisperer"], lands=20)
    hears(g).pod_seat = 0
    o.deck.library = [T.FOREST] * 9
    o.deck.hand = [beast("One"), beast("Two"), beast("Three")]
    for c in list(o.deck.hand):
        PD.cast(g, o, c)
    drew = len(o.deck.hand)
    PD.cast(g, o, made("Rite", "S", 1))
    g2, o2 = T.game(living=1, bodies=["Beast Whisperer"], lands=20,
                    pod_event_triggers=False)
    n = len(o2.deck.hand)
    PD.cast(g2, o2, beast("One"))
    during = len(o2.deck.hand) - n
    PD.upkeep(g2, 0)
    check("L each time", (drew, len(o.deck.hand), during,
                          len(o2.deck.hand) - n), (3, 3, 0, 1))

    # -- M
    got = []
    for mana in (0, 1):
        g, o = T.game(living=1, perms=["Rhystic Study"])
        hears(g)
        paid = []
        g.response_pay = lambda cost, dry=False, now=False: (
            mana >= cost.get("gen", 0) and (dry or not paid.append(1)))
        spell = T.yours().card
        EV.tell(g, "cast", None, EV.of_yours(spell))
        early = len(o.deck.hand)
        EV.end_of_your_turn(g)
        got += [early, len(o.deck.hand)]
    g, o = T.game(living=1)
    hears(g)
    onto(o, beast("Ear", effects=(("odraw", "drain", "", 2, 0),)),
         beast("Claw", effects=(("ocast", "answer", "", "one", "destroy", "C",
                                 1, 99, 0, 0, 0),)))
    g.board.append(T.yours())
    life = g.your_life
    g.m["cards_drawn"] += 3
    EV.tell(g, "cast", None, EV.of_yours(T.yours().card))
    early = (len(g.board), life - g.your_life)
    PD.rolls = lambda g, i: (0.0,) * 8
    try:
        EV.end_of_your_turn(g)
    finally:
        PD.rolls = rolls
    check("M yours, at the end of your turn",
          (got, early, len(g.board), life - g.your_life),
          ([0, 1, 0, 0], (1, 0), 0, 6))

    # -- N
    def after(when, act, filt=("",)):
        g, o = T.game(living=2, lands=1)
        hears(g)
        onto(o, beast("Ear", effects=((when, "drain") + filt + (1,)
                                      + ((0,) if when == "odraw" else ()),)))
        life = g.your_life
        act(g, o)
        return life - g.your_life

    def swing(g, o):
        PD.fought(o, o.bodies, [0], [])
        PD.after_combat(g, o)
    check("N the other events", [
        after("landfall", lambda g, o: PD.fetch_lands(g, o, 2)),
        after("enters", lambda g, o: OPP.pod_token(g, o, "Token", 1, 1, n=3)),
        after("enters", lambda g, o: OPP.pod_token(g, o, "Token", 1, 1),
              ("nontoken",)),
        after("ydraw", lambda g, o: PD.draw(g, o, 2)),
        after("odraw", lambda g, o: PD.draw(g, g.opponents[1], 2)),
        after("odraw", lambda g, o: PD.draw(g, o, 2)),
        after("gain", lambda g, o: OPP.pod_gain_life(g, o, 5)),
        after("swing", swing)], [2, 3, 0, 2, 2, 0, 1, 1])

    # -- O
    g, o = T.game(living=2, perms=["Rhystic Study"])
    hears(g)
    r = g.opponents[1]
    g.pod_seat = 1
    got = []
    for mana, hand in ((1, []), (0, []), (3, [beast("Next", mv=3)])):
        with_mana(r, *[G] * mana)
        r.deck.hand = hand
        n = len(o.deck.hand)
        EV.tell(g, "cast", r, EV.of_card(beast("One")))
        got.append((len(o.deck.hand) - n, r.mana_left))
    check("O a tax", got, [(0, 0.0), (1, 0.0), (1, 3.0)])

    # -- P
    g, o = T.game(living=1)
    hears(g)
    onto(o, beast("Bond", effects=(("gain", "drain", "", 1),
                                 ("gain", "life", "", 1))))
    life = g.your_life
    for _ in range(100):
        OPP.pod_gain_life(g, o, 1)
    check("P a loop ends", life - g.your_life <= 20, True)

    # -- Q
    got = []
    from edhmc import engine
    roll = engine.crn_random
    engine.crn_random = lambda g, stream: 0.0
    try:
        for mv, power, on in ((6, 8, True), (2, 2, True), (6, 8, False)):
            g, o = T.game(living=2, lands=9, pod_rivals_counter=on)
            r = g.opponents[1]
            with_mana(r, U, U)
            r.deck.hand = [CARD["Counterspell"]]
            big = beast("Big", p=power, t=power, mv=mv)
            o.deck.hand = [big]
            g.pod_seat = 0
            PD.cast(g, o, big)
            got.append((len(o.bodies), T.names(o.deck.graveyard),
                        T.names(r.deck.graveyard)))
    finally:
        engine.crn_random = roll
    check("Q a rival's counterspell", got, [
        (0, ["Big"], ["Counterspell"]), (1, [], []), (1, [], [])])
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    real_theft = TH.from_you

    def dies(g, o, p, fate):
        g.graveyard.append(p.card)
        return real_theft(g, o, p, fate)

    def theirs(g, card, zone):
        g.opponents[0].deck.graveyard.append(card)
    nothing = frozenset()
    muts = {
        "every source makes every colour":
            ({"A", "B", "D"}, [(CO, "sync", lambda o: _anything(o))]),
        "a payment takes any source":
            ({"B"}, [(CO, "pay", lambda o, card: None),
                     (CO, "_spare", lambda pool: pool[0])]),
        "every land is as good":
            ({"C"}, [(CO, "worth_of_land", lambda g, o, m, base: 0)]),
        "nothing has protection":
            ({"E", "F"}, [(CO, "body_guarded", lambda b, s: False),
                          (CO, "guard_of_body", lambda b: nothing),
                          (CO, "guard_of_yours", lambda p: nothing)]),
        "what is stolen has died too":
            ({"G", "I"}, [(TH, "from_you", dies)]),
        "a stolen creature is its thief's card":
            ({"G", "I", "J"}, [(TH, "home", theirs)]),
        "nothing goes back":
            ({"H", "K"}, [(TH, "give_back", lambda *a, **k: None)]),
        "a stealing spell is always worth it":
            ({"H"}, [(TH, "wanted", lambda g, o, c: True)]),
        "nobody leaves the game":
            ({"K"}, [(TH, "left_the_game", lambda g, o: None)]),
        "nothing is heard":
            ({"J", "L", "M", "N", "O"}, [(EV, "tell", lambda *a, **k: None)]),
        "every spell passes the filter":
            ({"L", "N"}, [(EV, "TESTS", dict.fromkeys(EV.TESTS,
                                                      lambda s: True))]),
        "nothing waits for the end of your turn":
            ({"M"}, [(EV, "WAITS", frozenset())]),
        "nobody pays":
            ({"M", "O"}, [(EV, "pays", lambda g, o, t: False),
                          (EV, "you_pay", lambda g, t: False)]),
        "there is no cap": ({"P"}, [(EV, "CAP", 10 ** 6)]),
        "rivals fear nothing":
            ({"Q"}, [(PD, "spell_threat", lambda card: 0.0)]),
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


def _anything(o):
    o.deck.pool = [CO.ANY] * int(o.mana_left + 1e-9)
    return o.deck.pool


if __name__ == "__main__":
    sys.exit(main())
