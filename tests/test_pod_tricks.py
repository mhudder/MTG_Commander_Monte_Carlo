#!/usr/bin/env python3
"""The pod's cards that work for a moment, copy, or count (§0z363).

    python -m tests.test_pod_tricks
    python -m tests.test_pod_tricks --mutate    # 22 mutations, exact

CASES
  A  a ritual is cast for the card it reaches, and held when there is none
  B  mana creatures: one that counts Elves, creatures tapped by a Cryptolith
     Rite, a Nyxbloom Ancient's three for one
  C  Seedborn Muse: its mana and its attacker are back for your turn
  D  free: Fierce Guardianship with its commander out, {3} without; Force of
     Will for a life and a blue card, only for what is worth it
  E  Heroic Intervention answers a spell that destroys or targets, not one that
     exiles without a target, not for a 1/1, not without the mana
  F  your sweeper: Heroic Intervention keeps the board; Teferi's Protection
     phases it out until its next turn
  G  an attack that would kill it: Teferi's Protection, and nothing changes its
     life; a smaller one, not
  H  The One Ring: nobody attacks it until its next turn
  I  as it attacks: Goblin Piledriver counts the others; Fiery Emancipation
  J  Craterhoof Behemoth is cast when the attack kills, held when it does not
  K  an extra turn, right after the turn that made it
  L  Goblin Bombardment and Blood Artist: the tokens that kill you do; Viscera
     Seer eats the creature you are stealing, not the one a wrath leaves
  M  a clone is what it copies, enters as that, and dies as itself
  N  token copies: twice the tokens; Miirym's Dragon, nowhere once dead
  O  Ephemerate: Mulldrifter's cards again
  P  Rise of the Dark Realms: a rival's creature, whose graveyard it goes back
     to; Living Death trades the boards for the graveyards
  Q  a creature as big as its lands are many, now and after it loses some
  R  your creature and a rival's enter tapped, its own do not
  S  proliferate: a counter more on what has one, on a planeswalker
  T  a hand whose land casts none of its cheap cards is no hand
  U  every knob off: none of A, C, D, E, I, J, L, M, Q, S
  V  the census's reader, a text a rule
  W  heard: your artifact entering, a token sacrificed
  X  Promise of Bunrei: three die, four Spirits come, once, and it is gone

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  no ritual is cast                             -> A
  a mana creature makes one                     -> B
  nothing untaps for your turn                  -> C
  no spell is free                              -> D
  no card is pitched                            -> D
  nobody saves anything                         -> E, F
  nothing phases out                            -> F, G
  a protected player is attacked                -> G, H
  an attack trigger comes too late              -> I
  no overrun                                    -> J
  no turn is extra                              -> K
  no outlet                                     -> L
  a clone finds nothing                         -> M
  no token is a copy                            -> N
  nothing blinks                                -> O
  every graveyard is empty                      -> P
  nothing is counted                            -> B, I, J, Q
  nothing enters tapped                         -> R
  no proliferate                                -> S
  the knobs are not read                        -> U
  nobody looks at your board                    -> W
  a one-shot trigger never runs out             -> X
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_copies as CP
import edhmc.pod_decks as PD
import edhmc.pod_events as EV
import edhmc.pod_kills as KL
import edhmc.pod_statics as SX
import edhmc.pod_tricks as TR
from tests import test_pod_decks as T
from tests.test_pod_statics import beast, body, game, size, static, thing
from tools import pod_deck_tricks as GRAMMAR

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CARD = T.CARD
KNOBS = ("pod_mana_text", "pod_free_spells", "pod_protects", "pod_overruns",
         "pod_alpha_strikes", "pod_extra_turns", "pod_sac_outlets",
         "pod_copies", "pod_more_statics")
OFF = {k: False for k in KNOBS}
WRATH = EN.Card(name="Wrath of God", types=frozenset({"Sorcery"}),
                cost={"gen": 4})


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def held(o, *cards, mana=0):
    o.deck.hand = [CARD[c] if isinstance(c, str) else c for c in cards]
    o.mana_left = float(mana)
    o.deck.lands = max(o.deck.lands, mana)


def lead(o, card):
    """`card` is its commander, on the battlefield."""
    b = card.body._replace(cmdr=True)
    o.bodies.insert(0, b)
    o.body_tapped.insert(0, False)
    o.creatures += 1.0
    return b


def token(g, o, n, p=2, t=2):
    OPP.pod_token(g, o, "Token", p, t, n=n)


def on_turn(g, seat=0):
    g.pod_seat = seat


def sizes(o):
    return sorted((b.power, b.toughness) for b in o.bodies)


def case_a(cfg):
    out = []
    for hand in (("Dark Ritual", beast(mv=3)), ("Dark Ritual",)):
        g, o = game(**cfg)
        on_turn(g)
        held(o, *hand, mana=1)
        PD.main2(g, o)
        out.append((len(o.bodies), len(o.deck.graveyard)))
    return out


def case_c(cfg):
    g, o = game(bodies=(CARD["Seedborn Muse"],), **cfg)
    o.deck.made, o.mana_left, o.body_tapped = 5.0, 0.0, [True]
    SX.untaps(g, o)
    return o.mana_left, o.body_tapped


def case_d(cfg):
    cat, out = beast("Cat"), []
    for led in (True, False):
        g, o = game(**cfg)
        if led:
            lead(o, cat)
        out.append(SX.cost(o, CARD["Fierce Guardianship"]))
    g, o = game(**cfg)
    held(o, "Force of Will", "Counterspell")
    out += [PD.counter_for(o, g=g, stake=n) is not None for n in (4.0, 7.0)]
    if out[-1]:
        PD.spend_answer(g, o, o.deck.hand[0], 5, "counter")
    return out + [o.life, len(o.deck.hand)]


def case_e(cfg):
    out = []
    big, small = beast(p=6, t=6, mv=6), beast(p=1, t=1, mv=1)
    for card, fate, aimed, mana in (
            (big, "destroy", False, 2), (big, "exile", True, 2),
            (big, "exile", False, 2), (small, "destroy", True, 2),
            (big, "destroy", True, 0)):
        g, o = game(bodies=(card,), **cfg)
        held(o, "Heroic Intervention", mana=mana)
        out.append(TR.spared(g, o, body(g, o, card), fate, aimed))
    return out


def attacked(cfg, extra=(), kin=("goblin",)):
    pile = CARD["Goblin Piledriver"]
    pals = [beast(f"Pal {k}", 1, 1, kin=kin) for k in range(2)]
    g, o = game(*extra, bodies=(pile, *pals), **cfg)
    on_turn(g)
    return [b.power for b in TR.on_attack(g, o, OPP.pod_bodies(g, o),
                                          [0, 1, 2])]


def case_j(cfg):
    out = []
    for life in (28.0, 60.0):
        g, o = game(**cfg)
        token(g, o, 4)
        on_turn(g)
        g.your_life = life
        held(o, "Craterhoof Behemoth", mana=8)
        out.append((KL.overrun(g, 0), g.your_life <= 0, len(o.deck.hand)))
    return out


def case_l(cfg):
    g, o = game(CARD["Goblin Bombardment"], bodies=(CARD["Blood Artist"],),
                **cfg)
    token(g, o, 3)
    g.your_life = 6.0
    TR.feast(g, o)
    out = [g.your_life]
    cat = beast()
    for fate in ("steal", "destroy"):
        g, o = game(bodies=(CARD["Viscera Seer"], cat), **cfg)
        out.append((TR.spared(g, o, body(g, o, cat), fate),
                    cat in o.deck.graveyard))
    return out


def case_m(cfg):
    ox = beast("Ox", 4, 5, mv=5, effects=(("etb", "draw", 1),))
    meta = CARD["Phyrexian Metamorph"]
    g, o = game(bodies=(ox,), **cfg)
    o.deck.hand = []
    PD.enter(g, o, meta)
    out = [len(o.deck.hand)]
    if len(o.bodies) > 1:
        new = o.bodies[-1]
        out += [(new.power, new.toughness, new.card.name)]
        PD.kill_body(g, o, new)
    return out + [[c.name for c in o.deck.graveyard]]


BIG = beast("Maro", 2, 2, effects=static("size", "lands", False, True, True, 1,
                                         1, True))


def case_q(cfg):
    g, o = game(lands=5, bodies=(BIG,), **cfg)
    out = size(g, o, BIG)
    o.deck.lands = 3
    return out + size(g, o, BIG)


def case_s(cfg):
    cat, dog = beast("Cat"), beast("Dog")
    g, o = game(thing("Walker", role="walker", types="P", a=3),
                bodies=(cat, dog), **cfg)
    PD.grow(g, o, cat, 1)
    PD.resolve(g, o, ("proliferate", 2))
    return size(g, o, cat, dog) + [o.perms[0].a]


def run_cases():
    PASS.clear()
    FAIL.clear()
    on = {}

    check("A a ritual", case_a(on), [(1, 2 - 1), (0, 0)])

    # -- B
    elf = beast("Elf", 1, 1, kin=("elf",))
    priest = CARD["Priest of Titania"]
    g, o = game(bodies=(priest, elf, beast("Elf 2", 3, 3, kin=("elf",))))
    got = [OPP.mana_creature_mana(g, o)]
    g, o = game(CARD["Cryptolith Rite"], bodies=(beast("Big", 5, 5),))
    token(g, o, 2, 1, 1)
    got.append(OPP.mana_creature_mana(g, o))
    g, o = game(lands=4, bodies=(CARD["Nyxbloom Ancient"],))
    PD.untap(g, o)
    check("B mana creatures", got + [o.mana_left], [3, 2, 12.0])

    check("C Seedborn Muse", case_c(on), (5.0, [False]))
    check("D free spells", case_d(on), [0, 3, False, True, 39.0, 0])
    check("E a protection spell", case_e(on),
          [True, True, False, False, False])

    # -- F
    got = []
    for name in ("Heroic Intervention", "Teferi's Protection"):
        cat = beast("Ox", 8, 8, mv=6)
        g, o = game(CARD["Sol Ring"], bodies=(cat,))
        held(o, name, mana=3)
        TR.brace(g, WRATH)
        n = OPP.own_wipe_pod_kill(g, WRATH, o)
        got.append((n, len(o.bodies), len(o.perms)))
        PD.untap(g, o)
        got.append((sizes(o), len(o.perms), o.shield))
    check("F your sweeper", got, [
        (0.0, 1, 1), ([(8, 8)], 1, None), (0.0, 0, 0), ([(8, 8)], 1, None)])

    # -- G
    got = []
    for n in (10, 50):
        g, o = game(bodies=(beast(),))
        held(o, "Teferi's Protection", mana=3)
        got.append((TR.last_stand(g, o, n), len(o.bodies),
                    OPP.life_loss(o, 5.0), len(TR.open_to([o]))))
    check("G a last stand", got, [(False, 1, 5.0, 1), (True, 0, 0.0, 0)])

    # -- H
    g, o = game()
    on_turn(g)
    held(o, "The One Ring", mana=4)
    PD.cast(g, o, CARD["The One Ring"])
    g.pod_seat = None
    mine = T.yours()
    g.board.append(mine)
    got = [o.shield, OPP._attack_groups(g, [mine])[0]]
    PD.untap(g, o)
    got += [o.shield, len(OPP._attack_groups(g, [mine])[0])]
    check("H The One Ring", got, ["ring", None, None, 1])

    check("I as it attacks", [
        attacked(on), attacked(on, kin=("cat",)),
        attacked(on, (CARD["Fiery Emancipation"],))],
        [[5, 1, 1], [1, 1, 1], [15, 3, 3]])
    check("J an overrun", case_j(on), [(True, True, 0), (False, False, 1)])

    # -- K
    g, o = game(living=3)
    on_turn(g)
    PD.resolve(g, o, ("again", 1))
    got = [(i, again) for i, _o, again in OPP.seat_turns(g)]
    check("K an extra turn", got, [(0, False), (0, True), (1, False),
                                   (2, False)])

    check("L sacrifice outlets", case_l(on),
          [0.0, (True, True), (False, False)])
    check("M a clone", case_m(on),
          [1, (4, 5, "Ox"), ["Phyrexian Metamorph"]])

    # -- N
    g, o = game()
    token(g, o, 2)
    PD.resolve(g, o, ("doubletokens", 1))
    got = [sizes(o)]
    drake = beast("Drake", 4, 4, kin=("dragon",))
    g, o = game(bodies=(CARD["Miirym, Sentinel Wyrm"],))
    PD.enter(g, o, drake)
    got.append(sizes(o))
    if len(o.bodies) > 2:
        PD.kill_body(g, o, o.bodies[-1])
    check("N token copies", got + [o.deck.graveyard], [
        [(2, 2)] * 4, [(4, 4), (4, 4), (6, 6)], []])

    # -- O
    g, o = game(bodies=(CARD["Mulldrifter"],))
    PD.trigger(g, o, CARD["Ephemerate"], "cast")
    check("O a blink", len(o.deck.hand), 2)

    # -- P
    g, o = game(living=2)
    r, ox, cat = g.opponents[1], beast("Ox", 5, 5, mv=6), beast("Cat")
    r.deck.graveyard = [ox]
    PD.resolve(g, o, ("raise", 99, "all", 0))
    got = [(sizes(o), len(r.deck.graveyard))]
    for b in list(o.bodies):
        PD.kill_body(g, o, b)
    got.append([c.name for c in r.deck.graveyard])
    g, o = game(living=1, bodies=(cat,))
    o.deck.graveyard = [ox]
    PD.resolve(g, o, ("exchange", 1))
    got.append((sizes(o), [c.name for c in o.deck.graveyard]))
    check("P graveyards", got, [([(5, 5)], 0), ["Ox"], ([(5, 5)], ["Cat"])])

    check("Q a size that counts", case_q(on), [(5, 5), (3, 3)])

    # -- R
    g, o = game(CARD["Authority of the Consuls"], living=2)
    mine, r = T.yours(sick=True), g.opponents[1]
    g.board.append(mine)
    SX.tap_yours(g)
    for x in (o, r):
        PD.enter(g, x, beast())
    check("R enters tapped", (mine.tapped, any(o.body_tapped),
                              r.body_tapped), (True, False, [True]))

    check("S proliferate", case_s(on), [(6, 6), (3, 3), 5])

    # -- T
    def hand(*cards):
        return [PD.PP.LibCard("land" if c.kind == "land" else "other", c)
                for c in cards]
    blue = CARD["Counterspell"]
    check("T a hand's colours", (
        PD.playable(hand(T.FOREST, blue)),
        PD.playable(hand(T.FOREST, blue, CARD["Sol Ring"])),
        PD.playable(hand(CARD["Island"], CARD["Island"], blue)),
        PD.playable(hand(T.FOREST, CARD["Force of Will"]))),
        (False, True, True, True))

    check("U the knobs", [
        case_a(OFF)[0][0], case_c(OFF), case_d(OFF)[0], any(case_e(OFF)),
        attacked(OFF), case_j(OFF)[0], case_l(OFF)[0], len(case_m(OFF)),
        case_q(OFF), case_s(OFF)[0]],
        [0, (0.0, [True]), 3, False, [1, 1, 1], (False, False, 1), 6.0, 2,
         [(2, 2), (2, 2)], (4, 4)])

    # -- V
    def read(text, when="cast"):
        return GRAMMAR.effects(text, when)
    check("V the reader", [
        read("target player takes an extra turn after this one."),
        read("proliferate."),
        read("creatures you control get +3/+3 and gain trample until end of "
             "turn."),
        read("each opponent takes an extra turn after this one."),
        GRAMMAR.saves("permanents you control gain hexproof and "
                      "indestructible until end of turn."),
        GRAMMAR.saves("draw a card."),
        GRAMMAR.statics(["creatures your opponents control enter tapped."]),
        GRAMMAR.count_of("the number of lands you control")], [
        [("again", 1)], [("proliferate", 1)],
        [("pump", 3, 3, ("trample",), "creature")], [],
        ("all", ("hexproof", "indestructible")), None,
        [("static", "tapped", "C")], ("lands", False)])

    # -- W
    g, o = game(thing("Ear", (("oenters", "life", "artifact", 1),)),
                CARD["Goblin Bombardment"], bodies=(CARD["Mirkwood Bats"],))
    EV.look(g)
    g.board.append(T.yours(types=("Artifact",), name="Rock"))
    EV.look(g)
    got = [o.life]
    token(g, o, 1)
    mine = g.your_life
    TR.sacrifice(g, o, o.bodies[-1], *TR.outlets(g, o)[0])
    check("W what is heard", got + [mine - g.your_life >= 1], [41.0, True])

    # -- X
    three = [beast(f"Cat {k}") for k in range(3)]
    g, o = game(CARD["Promise of Bunrei"], bodies=three)
    gone = list(o.bodies)
    o.bodies, o.body_tapped, o.creatures = [], [], 0.0
    PD.died(g, o, gone)
    check("X a one-shot", (len(o.bodies), len(o.perms),
                           [c.name for c in o.deck.graveyard][-1]),
          (4, 0, "Promise of Bunrei"))
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    def no(*a, **k):
        return False

    def none(*a, **k):
        return None

    def empty(*a, **k):
        return []
    muts = {
        "no ritual is cast": ({"A"}, [(TR, "boost", no)]),
        "a mana creature makes one": ({"B"}, [(SX, "tap_mana",
                                               lambda o, b: 1)]),
        "nothing untaps for your turn": ({"C"}, [(SX, "untaps", none)]),
        "no spell is free": ({"D"}, [(SX, "free", no)]),
        "no card is pitched": ({"D"}, [(TR, "pitch", none)]),
        "nobody saves anything": ({"E", "F"}, [(TR, "save", none)]),
        "nothing phases out": ({"F", "G"}, [(TR, "phase_out", none)]),
        "a protected player is attacked": ({"G", "H"}, [
            (TR, "open_to", lambda players: list(players))]),
        "an attack trigger comes too late": ({"I"}, [
            (TR, "on_attack", lambda g, o, bodies, ks: bodies)]),
        "no overrun": ({"J"}, [(KL, "lethal", none)]),
        "no turn is extra": ({"K"}, [(OPP, "MOST_EXTRA_TURNS", 0)]),
        "no outlet": ({"L"}, [(TR, "feast", none), (TR, "cash_in",
                                                    lambda *a: 0)]),
        "a clone finds nothing": ({"M"}, [(CP, "model", none)]),
        "no token is a copy": ({"N"}, [(CP, "token_copy", none)]),
        "nothing blinks": ({"O"}, [(CP, "blink", none)]),
        "every graveyard is empty": ({"P"}, [(CP, "dead", empty)]),
        "nothing is counted": ({"B", "I", "J", "Q"}, [
            (SX, "count", lambda *a, **k: 0)]),
        "nothing enters tapped": ({"R"}, [(SX, "enters_tapped", no)]),
        "no proliferate": ({"S"}, [(CP, "proliferate", none)]),
        "the knobs are not read": ({"U"}, [
            (TR, "knobs", lambda cfg: frozenset(KNOBS))]),
        "nobody looks at your board": ({"W"}, [(EV, "look", none)]),
        "a one-shot trigger never runs out": ({"X"}, [(EV, "used_up", no)]),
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
