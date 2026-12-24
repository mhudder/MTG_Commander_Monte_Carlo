#!/usr/bin/env python3
"""An opponent wins with the cards it holds (queue item 65, §0z374).

    python -m tests.test_pod_wins
    python -m tests.test_pod_wins --mutate    # 20 mutations, exact

Opponent 0 holds the cards a case names; its combos are those EDHREC lists of
just these cards (`arm`). Mana is a count of lands, of any colour.

CASES
  A  the census: every combo a deck has is of its cards, and the reader takes
     zones, mana, a tapped creature and a land drop, and refuses a card it
     cannot name; a card that turns over pays for it once
  B  Exquisite Blood out, Sanguine Bond in hand: at 5 lands everybody else is
     dead, at 4 nobody. With Teferi's Protection live you are not
  C  Hidetsugu needs to tap: not the turn it enters, then yes
  D  the last piece is a spell: your Counterspell stops it, with the mana for
     it, and not another spell of that player's; a rival's Counterspell does
  E  the loop is under way: your Beast Within takes a piece, and the piece
     stays gone; without the mana it does not
  F  a tutor finds the piece a winning combo lacks, not the dearest card; one
     for creatures finds no enchantment
  G  Exsanguinate waits: it kills nobody at 5 mana, and at 12 the players at
     10 life or less
  H  40 life at Felidar Sovereign's upkeep wins, 39 does not; ten Treasures
     with Revel in Riches
  I  the second Approach of the Second Sun wins, the first goes seventh
  J  Laboratory Maniac draws from an empty library
  K  a mana loop pays for the X spell that ends it; with nothing to spend it
     on it is not begun
  L  a swarm is a hundred creatures on its board
  M  your answer takes half a combo before a dearer engine
  N  Chain of Smog is kept for Witherbloom Apprentice, and wins with it
  O  no clock: no route, no piece, and a kill turn that has come is nothing;
     the pod before has them
  P  milled: every library but its own
  Q  a combo that is one card short needs the tutor FIRST: it is cast before
     a dearer spell

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  any card is in any combo                 -> A
  a card has one side                      -> A
  Teferi's Protection stops nothing        -> B
  a creature need not be awake             -> C
  you never counter                        -> D
  rivals never counter                     -> D
  a loop is never answered                 -> E
  a tutor finds anything                   -> F
  nothing is kept                          -> G, N
  a finisher is cast at anybody            -> G
  no upkeep                                -> H
  Approach is a gain-life spell            -> I
  an empty library is an empty library     -> J
  a mana loop makes no mana                -> K
  a mana loop is always worth it           -> K
  a swarm is ten                           -> L
  the table sees no combo                  -> M
  the route stays                          -> O
  nobody is milled                         -> P
  no tutor comes first                     -> Q
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_wins as W
from edhmc.decks import _pod_decks as DATA
from tests import test_pod_decks as T
from tools import pod_combo_census as CENSUS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CARD = T.CARD


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def pod(lands=0, hand=(), bodies=(), perms=(), living=3, library=("Forest",) * 9,
        yours=(), held=0, commander=None, **cfg):
    """`held`: the mana you have up on their turn; `yours`, your hand."""
    g, o = T.game(hand, living=living, lands=lands, bodies=bodies,
                  perms=perms, library=library, **cfg)
    T.own_turn(g)
    g.in_pod_phase = True
    names = [*hand, *bodies, *perms, *library]
    if commander:
        o.commander = CARD[commander].leader
        names.append(commander)
    have = {id(CARD[n]) for n in names if isinstance(n, str)}
    o.deck.combos = [c for c in W.load()
                     if all(id(x) in have for x, _z in c.where)]
    o.deck.combos.sort(key=lambda c: c.rank)
    o.deck.in_hand = {id(x) for c in o.deck.combos for x, z in c.where
                      if "B" not in z}
    up = [held]

    def pay(cost, dry=False, now=False):
        n = sum(cost.values())
        if n > up[0]:
            return False
        if not dry:
            up[0] -= n
        return True
    g.response_pay = pay
    g.hand = [EN.Card(name=n, types=frozenset({"Instant"}), cost={"gen": 2})
              for n in yours]
    g.your_life = 40.0
    return g, o


def state(g):
    return (g.result, g.m["loss_route"],
            sum(x.alive for x in g.opponents[1:]))


def on_board(g, o):
    return sorted(c.name for c in W._on_board(g, o))


def run_cases():
    PASS.clear()
    FAIL.clear()
    W._BY_DECK.clear()

    # -- A
    table = PD.cards()
    ok = found = 0
    for b in DATA.DECKS:
        for d in DATA.DECKS[b][:60]:
            cards = [table[k] for k in d[2]]
            have = {c.name for c in cards} | {table[d[1]].name}
            got, _ = W.of_deck(table[d[1]], cards)
            found += len(got)
            ok += all({x.name for x, _z in c.where} <= have for c in got)
    read = [CENSUS.read(*q) for q in (
        (["Krenko, Mob Boss", "Umbral Mantle"], [
            [["B"], "Umbral Mantle on the battlefield."],
            [["B"], "Krenko on the battlefield (Krenko without summoning "
                    "sickness on the battlefield)."],
            [["M"], "{2}{R} available"]]),
        (["Scapeshift"], [[["H"], "Scapeshift in hand."],
                          [[], "You are able to play a land this turn."]]),
        (["Carrion Feeder"], [[["B"], "All permanents on the battlefield "
                               "(Persist Creature without a -1/-1 counter on "
                               "it on the battlefield)."]]))]
    kefka, terra = "Kefka, Court Mage", "Terra, Magical Adept"
    turn = [CENSUS.turned([c], {c}, pre, 0, ()) for c, pre in (
        (kefka, []), ("Avatar Aang", []), (terra, []),
        (terra, [[["M"], "{4}{R}{G} available"]]))]
    check("A the census", (turn, ok, found > 100, read[:2], type(read[2])), (
        [(8, ()), None, (6, (("awake", terra),)), (0, ())], 180, True, [
            ((("Krenko, Mob Boss", "B"), ("Umbral Mantle", "B")), 3,
             (("awake", "Krenko, Mob Boss"),)),
            ((("Scapeshift", "H"),), 0, (("drop",),))], str))

    # -- B
    def blood(lands, saved=False, **kw):
        g, o = pod(lands, ["Sanguine Bond"], perms=["Exquisite Blood"], **kw)
        if saved:
            OPP.start_teferi(g)
        W.go(g, o)
        return state(g)
    check("B it goes off when it can pay", (blood(5), blood(4), blood(5, True)),
          (("loss", 7, 0), (None, 0, 2), (None, 0, 0)))

    # -- C
    g, o = pod(5, ["Heartless Hidetsugu"], bodies=["Archfiend of Despair"])
    W.go(g, o)
    PD.cast(g, o, CARD["Heartless Hidetsugu"])
    W.go(g, o)
    first = state(g)
    o.sick.clear()
    W.go(g, o)
    check("C a creature that must tap", (first, state(g)),
          ((None, 0, 2), ("loss", 7, 0)))

    # -- D
    g, o = pod(4, ["Grave Titan"], yours=["Counterspell"], held=2)
    o.mana_left = 6.0
    PD.cast(g, o, CARD["Grave Titan"])
    other = len(g.hand)
    rival = pod(5, ["Sanguine Bond"], perms=["Exquisite Blood"])
    r = rival[0].opponents[1]
    r.deck.hand, r.deck.lands, r.mana_left = [CARD["Counterspell"]], 9, 9.0
    W.go(*rival)
    got = []
    for held in (2, 1):
        g, o = pod(5, ["Sanguine Bond"], perms=["Exquisite Blood"],
                   yours=["Counterspell"], held=held)
        W.go(g, o)
        got.append((state(g)[0], len(g.hand), on_board(g, o)))
    check("D a counterspell", (got, other, state(rival[0])[0],
                               len(r.deck.hand)),
          ([(None, 0, ["Exquisite Blood"]),
            ("loss", 1, ["Exquisite Blood", "Sanguine Bond"])], 1, None, 0))

    # -- E
    got = []
    for held in (3, 1):
        g, o = pod(5, ["Sanguine Bond"], perms=["Exquisite Blood"],
                   yours=["Beast Within"], held=held)
        W.go(g, o)
        got.append((state(g)[0], len(on_board(g, o)), len(g.hand)))
    check("E an instant in answer", got, [(None, 1, 0), ("loss", 2, 1)])

    # -- F
    lib = ["Forest", "Grave Titan", "Sanguine Bond"]
    got = []
    for name in ("Demonic Tutor", "Worldly Tutor"):
        g, o = pod(9, [], perms=["Exquisite Blood"], library=lib)
        PD.tutor(g, o, CARD[name])
        got.append(T.names(o.deck.hand))
    check("F a tutor", got, [["Sanguine Bond"], ["Grave Titan"]])

    # -- G
    got = []
    for mana in (5, 12):
        g, o = pod(mana, ["Exsanguinate"])
        g.opponents[1].life, g.opponents[2].life = 10.0, 11.0
        W.go(g, o)
        got.append((state(g), T.names(o.deck.hand), len(PD.options(
            g, o, o.mana_left))))
    g, o = pod(12, ["Exsanguinate"])
    g.your_life = 10.0
    W.go(g, o)
    check("G an X spell waits until it kills", (got, state(g)),
          ([((None, 0, 2), ["Exsanguinate"], 0), ((None, 0, 1), [], 0)],
           ("loss", 8, 2)))

    # -- H
    got = []
    for life in (40, 39):
        g, o = pod(bodies=["Felidar Sovereign"])
        o.life = float(life)
        PD.upkeep(g, 0)
        got.append(state(g)[:2])
    g, o = pod(perms=["Revel in Riches"])
    o.treasures = 10
    PD.upkeep(g, 0)
    check("H at its upkeep", (got, state(g)[:2]),
          ([("loss", 8), (None, 0)], ("loss", 8)))

    # -- I
    g, o = pod(14, ["Approach of the Second Sun"])
    card = CARD["Approach of the Second Sun"]
    PD.cast(g, o, card)
    one = (state(g)[0], o.deck.library.index(card)
           if card in o.deck.library else None, o.life)
    o.deck.hand.append(card)
    PD.drop(o.deck.library, card)
    PD.cast(g, o, card)
    check("I Approach", (one, state(g)[:2]), ((None, 6, 47.0), ("loss", 8)))

    # -- J
    got = []
    for who in (["Laboratory Maniac"], ["Grave Titan"]):
        g, o = pod(bodies=who, library=[])
        PD.draw(g, o)
        got.append((state(g)[0], o.alive))
    check("J an empty library", got, [("loss", True), (None, False)])

    # -- K
    got = []
    for hand in (["Exsanguinate"], []):
        g, o = pod(6, ["Pemmin's Aura", *hand], bodies=["Zaxara, the Exemplary"])
        W.go(g, o)
        got.append((state(g)[0], g.m["pod_combo_mana"]))
    check("K all the mana there is", got, [("loss", 1), (None, 0)])

    # -- L
    g, o = pod(5, ["Thornbite Staff"], bodies=["Marrow-Gnawer", "Pack Rat"])
    W.go(g, o)
    n = len(o.bodies)
    OPP.kill_pod_bodies(g, o, lambda b: b.toughness <= 1)
    check("L a swarm is creatures", (n, state(g)[0], len(o.bodies)),
          (100, None, 2))

    # -- M
    reach = OPP.ANSWERS["Beast Within"]
    g, o = pod(perms=["Exquisite Blood", "Sandwurm Convergence"],
               library=["Sanguine Bond"])
    plain = OPP.answer_target(g, reach)[1].card.name
    g, o = pod(perms=["Nim Deathmantle", "Ashnod's Altar",
                      "Sandwurm Convergence"], library=["Marionette Master"])
    check("M your answer sees half a combo",
          (plain, OPP.answer_target(g, reach)[1].card.name
           in ("Nim Deathmantle", "Ashnod's Altar")),
          ("Sandwurm Convergence", True))

    # -- N
    smog, witch = "Chain of Smog", "Witherbloom Apprentice"
    g, o = pod(9, [smog], library=[witch])
    kept = [c.name for c in PD.options(g, o, o.mana_left)]
    g, o = pod(9, [smog, witch])
    W.go(g, o)
    check("N kept for the combo", (kept, state(g)), ([], ("loss", 7, 0)))

    # -- O
    got = []
    for on in (True, False):
        g = T.pod(pod_card_kills=on)
        g.turn, g.in_pod_phase = 6, True
        for x in g.opponents:
            x.kill_turn, x.route = 1, "combo"
        OPP.resolve_clock_seat(g, 0)
        got.append((any(x.pieces for x in g.opponents),
                    g.result is not None
                    or not all(x.alive for x in g.opponents)))
    check("O no clock", got, [(False, False), (True, True)])

    # -- P
    g, o = pod(5, ["Altar of Dementia"], bodies=["Luminous Broodmoth"])
    g.library = [CARD["Forest"]] * 5
    W.give(g, o, "mill", o.deck.combos[0] if o.deck.combos else None)
    check("P milled", (len(g.library), [len(x.deck.library)
                                       for x in g.opponents[1:]],
                       len(o.deck.library)), (0, [0, 0], 9))

    # -- Q
    g, o = pod(7, ["Demonic Tutor", "Grave Titan"], perms=["Exquisite Blood"],
               library=["Sanguine Bond", "Forest"])
    PD.main1(g, 0)
    check("Q the tutor first", (state(g)[0], on_board(g, o)),
          ("loss", ["Exquisite Blood", "Sanguine Bond"]))
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return sorted(set(FAIL))


def mutate():
    give, deal = W.give, W.deal

    def met(g, o, need, real=W.met):
        return need[0] == "awake" or real(g, o, need)

    def of_deck(head, cards):
        return W.load(), set()

    def without(word):
        def out(g, o, what, combo):
            if what != word:
                give(g, o, what, combo)
        return out

    def routed(o, cards):
        kept = o.route, o.pieces, o.piece_lands, o.rearm_routes
        deal(o, cards)
        o.route, o.pieces, o.piece_lands, o.rearm_routes = kept

    def no(*_a, **_k):
        return False

    def yes(*_a, **_k):
        return True
    muts = {
        "any card is in any combo": ("A", W, "of_deck", of_deck),
        "a card has one side": ("A", CENSUS, "turned",
                                lambda cards, turns, pre, mana, needs:
                                (mana, needs)),
        "Teferi's Protection stops nothing": ("B", OPP, "teferi_saves", no),
        "a creature need not be awake": ("C", W, "met", met),
        "you never counter": ("D", W, "you_counter", no),
        "rivals never counter": ("D", OPP.ST, "rivals_stop", no),
        "a loop is never answered": ("E", W, "stopped", no),
        "a tutor finds anything": ("F", W, "finds", yes),
        "nothing is kept": ("GN", W, "saved", no),
        "a finisher is cast at anybody": (
            "G", W, "victims", lambda g, o, card: OPP.KL.order_of(g, o)),
        "no upkeep": ("H", W, "upkeep", no),
        "Approach is a gain-life spell": ("I", W, "resolved", no),
        "an empty library is an empty library": ("J", W, "empties", no),
        "a mana loop makes no mana": ("K", W, "give", without("mana")),
        "a mana loop is always worth it": ("K", W, "outlet", yes),
        "a swarm is ten": ("L", W, "HORDE", 10),
        "the table sees no combo": ("M", W, "hot", no),
        "the route stays": ("O", W, "deal", routed),
        "nobody is milled": ("P", W, "give", without("mill")),
        "no tutor comes first": ("Q", W, "dig", no),
    }
    good = 0
    for name, (want, where, what, new) in muts.items():
        print(f"\n-- {name}")
        old = getattr(where, what)
        setattr(where, what, new)
        try:
            got = run_cases()
        finally:
            setattr(where, what, old)
        exact = got == sorted(want)
        good += exact
        print(f"   broke {got}  expected {sorted(want)}  "
              f"{'OK' if exact else 'WRONG'}")
    print(f"\n{good} passed, {len(muts) - good} failed "
          f"({len(muts)} mutations, exact sets)")
    return good == len(muts)


if __name__ == "__main__":
    print("An opponent wins with the cards it holds\n")
    sys.exit(not mutate() if MUTATE else bool(run_cases()))
