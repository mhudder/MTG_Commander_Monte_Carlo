#!/usr/bin/env python3
"""Each opponent plays a real deck from a hand (§0z348-§0z352).

    python -m tests.test_pod_decks
    python -m tests.test_pod_decks --mutate    # 18 mutations, exact

CASES
  A  each opponent has a commander and 99 cards of one deck of its bracket,
     the same ones for the same seed, its opening seven in hand; control decks
     hold more answers than the rest, aggro ones more power; off, no deck
  B  no card is made or lost: at every end step of 24 whole games library,
     hand, graveyard, lands and battlefield are at most 99, and exactly 99
     until something of its is exiled
  C  one land a turn; a tapped one is no mana this turn; a ramp spell takes a
     land out of the library; a rock makes mana at once
  D  drawing from an empty library loses; the hand is seven at the end step
  E  main phase 2 casts the dearest it can pay for, pays for it, and no more;
     what it casts is a sick body of that card
  F  its removal is a card: with none, nothing happens; Swords exiles your
     creature and is in its graveyard; a target below the bar is left alone
  G  an instant is held while nothing is worth it, and hits what you play
  H  the biggest rival's creature goes when you have nothing
  I  a wrath is cast when it takes more from others than from its caster; an
     indestructible body stays; damage reads toughness
  J  a counterspell must be in hand, paid for, and able to hit the spell
  K  a creature's text: enters (a card), dies and others' deaths (a drain),
     each turn; off, nothing
  L  a permanent's text: an Arena is a card, a planeswalker pays its loyalty
  M  a route's cards are not cast or discarded, and leave as they come down
  N  a creature that was there attacks on turn 2; `first_attack_turn` stops it
  O  you attack a planeswalker you can finish, for no life; never when the
     attack kills the player
  P  damage stays marked for the turn: 2 on a 5-toughness body and 3 damage
     kills it, next turn it does not
  Q  a hexproof creature is not a target, a sweeper takes it
  R  your cards: each draws, discards, mills; Jeska's Will is a red mana for
     each card in the fullest hand
  S  the census's reader, a text a rule
  T  what dies in one combat or wrath dies together: its triggers wait for
     the end of it, in all four of them

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  every deck is one class                       -> A, B (*)
  a card drawn stays in the library             -> B, D, K, R
  every land enters untapped                    -> C
  nobody loses to an empty library              -> D
  it casts for free                             -> B, C, E, J (*)
  nothing of yours is worth an answer           -> B, F, G (*)
  an answer does not leave the hand             -> B, F, G, I, J
  it never waits                                -> G
  a wrath is always worth it                    -> B, I, L  (B since §0z360:
    a Farewell cast on turn 2 exiles cards, and B counts those turns exactly)
  a counterspell hits anything                  -> J
  no text does anything                         -> K, L, T
  its route is any other card                   -> B, M  (B since §0z363: a
    piece cast early was exiled by turn 2, and B does not count exile)
  no turn is too early                          -> N
  you never attack a planeswalker               -> O
  no damage is marked                           -> P
  hexproof is nothing                           -> Q
  the pod never draws for your cards            -> R
  a trigger does not wait for the combat        -> T
(*) B joined after §0z368, the engine leaking no card: each run has one early
Swords or Path on a rival's creature (exile, which B does not count) or one early
copy of the owner's own creature (which it counts as a card).
Five sets were corrected after the first run, each to what the cases read: K
and R count the library, J the mana paid, G the hand and B every zone; H is a
rival's creature, which `threat_of` does not price; and Elspeth's -3 (L) is
the same sweep.
"""
import random
import sys

import edhmc.engine as EN
import edhmc.lorehold as LO
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_permanents as PP
import edhmc.rendmaw as RM_
from edhmc.decks import _pod_decks as DATA
from edhmc.decks import lorehold_v17 as LV
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tools import pod_deck_census as CENSUS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECK, CMD = RM.build()
LDECK, LCMD = LV.build()
CARD = {c.name: c for c in PD.cards()}
FOREST = next(c for c in PD.cards() if c.name == "Forest")
TAPPED = next(c for c in PD.cards() if c.kind == "land" and c.data)


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def yours(p=4, t=4, mv=4, name="Your Beast", types=("Creature",), sick=False):
    c = EN.Card(name=name, types=frozenset(types), cost={"gen": mv},
                power=p, toughness=t)
    return EN.Permanent(card=c, sick=sick)


def pod(seed=1, module=RM_, deck=DECK, cmd=CMD, **cfg):
    return module.Game(list(deck), cmd, dict(DEFAULT_CFG, **cfg),
                       random.Random(1), seed_for_pod=seed)


def lorehold():
    return LO.LoreholdGame(list(LDECK), LCMD, dict(DEFAULT_CFG), 1)


def game(hand=(), living=1, lands=0, bodies=(), perms=(), turn=6, g=None,
         library=None, **cfg):
    """`living` opponents with empty hands and boards and no route; the first
    holds `hand` and has `lands` lands, untapped, these bodies and perms."""
    g = g or pod(**cfg)
    g.board, g.turn, g.hand = EN.Board(), turn, []
    for k, o in enumerate(g.opponents):
        o.piece_lands, o.kill_turn = [99] * len(o.pieces), 99
        o.commander = None
        o.perms, o.goaded_birds = [], 0.0
        o.bodies, o.body_tapped, o.creatures = [], [], 0.0
        o.deck.hand, o.deck.graveyard, o.deck.pieces = [], [], []
        o.deck.lands = 0
        if k >= living:
            o.alive, o.life = False, 0.0
    o = g.opponents[0]
    o.deck.hand = [CARD[n] if isinstance(n, str) else n for n in hand]
    if library is not None:
        o.deck.library = [CARD[n] if isinstance(n, str) else n
                          for n in library]
    o.deck.lands, o.mana_left = lands, float(lands)
    for n in perms:
        p = PP.PodPerm(CARD[n].data)
        p.card = CARD[n]
        o.perms.append(p)
    give(o, *bodies)
    return g, o


def give(o, *names):
    for n in names:
        o.bodies.append(CARD[n].body._replace() if isinstance(n, str) else n)
        o.body_tapped.append(False)
        o.creatures += 1.0


def names(cards):
    return sorted(c.name for c in cards)


def held(o, *kinds):
    return sum(c.kind in kinds for c in everything(o))


def everything(o):
    return o.deck.hand + o.deck.library


def own_turn(g, i=0):
    g.pod_seat = i
    return g


def run_cases():
    PASS.clear()
    FAIL.clear()
    PD._CLASSES.clear()

    # -- A
    pods = [pod(seed=s) for s in range(60)]
    opps = [o for g in pods for o in g.opponents]
    again = pod(seed=7)
    size = {len(everything(o)) for o in opps}
    known = {b: {(d[1], tuple(d[2])) for d in ds}
             for b, ds in DATA.DECKS.items()}
    index = {id(c): k for k, c in enumerate(PD.cards())}
    real = all((index[id(o.deck.head)], tuple(sorted(
        index[id(c)] for c in everything(o)))) in known[o.bracket]
        for o in opps)

    def mean(arch, f):
        xs = [f(o) for o in opps if (o.archetype == arch)]
        ys = [f(o) for o in opps if (o.archetype != arch)]
        return sum(xs) / len(xs) - sum(ys) / len(ys)
    check("A a real deck each, by bracket and class",
          (size, real, {len(o.deck.hand) for o in opps} <= {5, 6, 7},
           [names(o.deck.hand) for o in again.opponents]
           == [names(o.deck.hand) for o in pods[7].opponents],
           all(o.commander.card is o.deck.head and o.commander.cmdr
               for o in opps),
           mean("control", lambda o: held(o, "answer", "counter")) > 2,
           mean("aggro", lambda o: sum(
               c.body.power for c in everything(o)
               if c.body is not None and not c.body.utility)) > 15,
           [o.deck for o in pod(pod_real_decks=False).opponents]),
          ({99}, True, True, True, True, True, True, [None] * 3))

    # -- B
    sizes, exact, hook, played = [], [], OPP.pod_end_step_hook, {}
    real_piece = PD.play_piece

    def piece(g, o, k):
        # With its graveyard: casting one can make its owner discard.
        before = len(everything(o)) + len(o.deck.graveyard)
        real_piece(g, o, k)
        played[id(o)] = (played.get(id(o), 0) + before - len(everything(o))
                         - len(o.deck.graveyard))

    def count(g, i):
        o = g.opponents[i]
        if o.alive:
            d = o.deck
            n = (len(everything(o)) + len(d.graveyard) + d.lands
                 + int(o.gift_lands) + sum(        # not what it stole
                     p.card is None or not p.card.taken for p in o.perms)
                 + sum(b.card is not None and not b.cmdr and (
                     not b.card.taken or b.card.owner is o     # its Clone
                     and b.card.kind != "token") for b in o.bodies)
                 + played.get(id(o), 0))
            sizes.append(n)
            if OPP.pod_turn(g) <= 2:
                exact.append(n)
        hook(g, i)
    OPP.pod_end_step_hook, PD.play_piece = count, piece
    try:
        for s in range(24):
            played.clear()
            RM_.simulate(list(DECK), CMD, dict(DEFAULT_CFG, turns=12), s)
    finally:
        OPP.pod_end_step_hook, PD.play_piece = hook, real_piece
    check("B no card is made or lost",
          (max(sizes) <= 99, set(exact) == {99}, len(sizes) > 300),
          (True, True, True))

    # -- C
    g, o = game([TAPPED, FOREST], lands=1)
    own_turn(g)
    PD.main1(g, 0)
    one = (o.deck.lands, o.mana_left, len(o.deck.hand))
    g, o = game(["Rampant Growth"], lands=2, library=["Forest", "Forest"])
    own_turn(g)
    PD.main1(g, 0)
    two = (o.deck.lands, o.mana_left, len(o.deck.library))
    g, o = game(["Sol Ring"], lands=1)
    own_turn(g)
    PD.main1(g, 0)
    PD_mana = o.mana_left
    PD.untap(g, o)
    check("C a land a turn, tapped or not; ramp; a rock",
          (one, two, PD_mana, o.mana_left),
          ((2, 1.0, 1), (3, 0.0, 1), 2.0, 3.0))

    # -- D
    g, o = game(library=["Forest"], living=2)
    PD.draw(g, o)
    alive = o.alive
    PD.draw(g, o)
    lost = o.alive
    g, o = game(["Forest"] * 9, library=["Forest"] * 5)
    PD.draw(g, o)
    PD.cleanup(g, o)
    check("D an empty library loses; seven at the end step",
          (alive, lost, len(o.deck.hand), len(o.deck.graveyard),
           len(o.deck.library)), (True, False, 7, 3, 4))

    # -- E
    g, o = game(["Grave Titan", "Blood Artist", "Llanowar Elves"], lands=3,
                pod_creature_text=False)
    own_turn(g)
    PD.main2(g, o)
    check("E dearest first, paid, and no more",
          (names(o.deck.hand), sorted(b.card.name for b in o.bodies),
           o.mana_left, all(OPP.is_sick(o, b) for b in o.bodies),
           int(o.creatures)),
          (["Grave Titan"], ["Blood Artist", "Llanowar Elves"], 0.0, True, 2))

    # -- F
    def removes(hand, *board, **kw):
        g, o = game(hand, lands=kw.pop("lands", 3), **kw)
        g.board.extend(board)
        own_turn(g)
        PD.removal(g, 0)
        return ([p.card.name for p in g.board], names(o.deck.hand),
                names(o.deck.graveyard), len(g.graveyard))
    check("F its removal is a card", [
        removes([], yours(9, 9)),
        removes(["Swords to Plowshares"], yours(9, 9)),
        removes(["Swords to Plowshares"], yours(9, 9), lands=0),
        removes(["Vindicate"], yours(1, 1, 1))],
        [(["Your Beast"], [], [], 0),
         ([], [], ["Swords to Plowshares"], 0),
         (["Your Beast"], ["Swords to Plowshares"], [], 0),
         (["Your Beast"], ["Vindicate"], [], 0)])

    # -- G
    g, o = game(["Swords to Plowshares"], lands=3)
    g.board.append(yours(5, 5))
    own_turn(g)
    PD.removal(g, 0)
    waited = names(o.deck.hand)
    g.pod_seat, g.held_seen = None, {id(p) for p in g.board}
    OPP.held_answer_window(g, "combat")
    kept = names(o.deck.hand)
    g.board.append(yours(9, 9, name="New"))
    OPP.held_answer_window(g, "combat")
    check("G an instant waits for something better",
          (waited, kept, [p.card.name for p in g.board], names(o.deck.hand)),
          (["Swords to Plowshares"], ["Swords to Plowshares"],
           ["Your Beast"], []))

    # -- H
    g, o = game(["Vindicate"], living=2, lands=3)
    give(g.opponents[1], "Grave Titan", "Blood Artist")
    own_turn(g)
    PD.removal(g, 0)
    check("H a rival's best creature goes",
          ([b.card.name for b in g.opponents[1].bodies],
           names(g.opponents[1].deck.graveyard), int(g.opponents[1].creatures)),
          (["Blood Artist"], ["Grave Titan"], 1))

    # -- I
    def wraths(name, mine, bodies=(), lands=9):
        g, o = game([name], lands=lands, bodies=bodies)
        g.board.extend(mine)
        own_turn(g)
        PD.removal(g, 0)
        return (len(g.board), [b.card.name for b in o.bodies],
                names(o.deck.hand))
    big = [yours(6, 6), yours(6, 6)]
    check("I a wrath when it takes more from the others", [
        wraths("Wrath of God", big, ["Blood Artist"]),
        wraths("Wrath of God", big[:1], ["Grave Titan"]),
        wraths("Wrath of God", big, ["Toski, Bearer of Secrets"]),
        wraths("Blasphemous Act", [yours(6, 6), yours(6, 6), yours(6, 14)])],
        [(0, [], []), (1, ["Grave Titan"], ["Wrath of God"]),
         (0, ["Toski, Bearer of Secrets"], []), (1, [], [])])

    # -- J
    def counters(hand, spell, lands=2):
        g, o = game(hand, lands=lands)
        g.counter_rolls = [[[0.0] * 3 for _ in range(OPP.N_COUNTER_SLOTS)]
                           for _ in range(30)]
        return OPP._countered(g, spell, 0), names(o.deck.hand), o.mana_left
    bomb = EN.Card(name="Bomb", types=frozenset({"Creature"}),
                   cost={"gen": 8}, threat=9)
    check("J a counterspell in hand, paid for, that hits it", [
        counters([], bomb), counters(["Counterspell"], bomb),
        counters(["Counterspell"], bomb, 1), counters(["Negate"], bomb)],
        [(False, [], 2.0), (True, [], 0.0),
         (False, ["Counterspell"], 1.0), (False, ["Negate"], 2.0)])

    # -- K
    def text(on):
        g, o = game(["Elvish Visionary"], living=2, lands=2,
                    library=["Forest"] * 9, bodies=["Zulaport Cutthroat"],
                    pod_creature_text=on)
        own_turn(g)
        PD.main2(g, o)
        drew = len(o.deck.library)
        PD.kill_body(g, o, o.bodies[-1])
        life = g.your_life, g.opponents[1].life, o.life
        g, o = game(library=["Forest"] * 9, bodies=["Oloro, Ageless Ascetic"],
                    pod_creature_text=on)
        PP.upkeep(g, 0)
        return drew, life, o.life
    check("K a creature's text", [text(True), text(False)],
          [(8, (39.0, 39.0, 41.0), 42.0), (9, (40.0, 40.0, 40.0), 40.0)])

    # -- L
    g, o = game(library=["Forest"] * 9, perms=["Phyrexian Arena"])
    PP.upkeep(g, 0)
    arena = len(o.deck.hand)
    g, o = game(library=["Forest"] * 9, perms=["Elspeth, Sun's Champion"])
    own_turn(g)
    PD.main1(g, 0)
    check("L a permanent's text",
          (arena, o.perms[0].a, len(o.bodies)), (1, 5, 3))

    # -- M
    g, o = game(["Grave Titan"] + ["Forest"] * 8, lands=9,
                library=["Forest"] * 3)
    o.deck.pieces = [o.deck.hand[0], None]
    own_turn(g)
    PD.main2(g, o)
    PD.cleanup(g, o)
    kept = "Grave Titan" in names(o.deck.hand)
    PD.play_piece(g, o, 0)
    check("M its route waits in hand", (kept, names(o.deck.hand)),
          (True, ["Forest"] * 6))

    # -- N
    def turn2(**cfg):
        g, o = game(bodies=["Grave Titan"], turn=2, **cfg)
        g.pod_turn_now = 2
        own_turn(g)
        OPP.chip_damage_seat(g, 0)
        return g.m["pod_attacks"]
    check("N a creature attacks when it can",
          (turn2(), turn2(first_attack_turn=9)), (1, 0))

    # -- O
    def swing(life):
        g, o = game(perms=["Teferi, Hero of Dominaria"])
        o.life = life
        a = [yours(4, 4), yours(3, 3)]
        g.board.extend(a)
        OPP.combat_damage(g, a)
        return o.life, [p.a for p in o.perms]
    check("O you attack its planeswalker", (swing(40.0), swing(7.0)),
          ((37.0, []), (0.0, [4])))

    # -- P
    g, o = game(bodies=[OPP.PodBody(5, 5, False, 5)])
    b = o.bodies[0]
    bolt = ("one", "destroy", "C", 1, 3, 0, 0)
    fresh = PD.hits_body(g, b, bolt)
    OPP.mark(g, b, 2)
    hurt = PD.hits_body(g, b, bolt)
    g.turn += 1
    check("P damage is marked for the turn",
          (fresh, hurt, PD.hits_body(g, b, bolt)), (False, True, False))

    # -- Q
    g, o = game(bodies=["Invisible Stalker"], living=2)
    g.your_life = 40.0
    a = ("one", "destroy", "C", 1, 99, 0, 0)
    check("Q hexproof", (OPP.aimable(g, o.bodies[0]),
                         PD.best_of_rivals(g, g.opponents[1], a)[1],
                         PD.hits_body(g, o.bodies[0], a)),
          (False, None, True))

    # -- R
    g, o = game(["Forest"] * 3, library=["Forest"] * 9)
    PD.they_draw(g, 2)
    drew = len(o.deck.hand)
    PD.they_discard(g, 1)
    PD.they_mill(g, 3)
    three = (drew, len(o.deck.hand), len(o.deck.library),
             len(o.deck.graveyard))
    g, o = game(["Forest"] * 4, g=lorehold(), library=["Forest"] * 9)
    g.commander_cast, g.in_main = True, True
    g.library = [c for c in g.library if c.is_land]
    LO.jeskas_will(g)
    PD.they_draw(g, 1)
    check("R your cards at its hand and library",
          (three, g.apex_mana, len(o.deck.hand)), ((5, 4, 4, 4), 4, 5))

    # -- S
    def read(line, text, mv=2, cost="{2}", **kw):
        r = CENSUS.row_of(dict(name="Test Card", type_line=line, oracle_text=text,
                               cmc=mv, mana_cost=cost, keywords=[], **kw))
        return r[3:]
    check("S the reader", [
        read("Sorcery", "Destroy all creatures.")[:2],
        read("Instant", "Counter target noncreature spell.")[:2],
        read("Sorcery", "Search your library for a basic land card, put that "
             "card onto the battlefield tapped, then shuffle.")[:2],
        read("Land", "This land enters tapped.\n{T}: Add {G}.")[:2],
        read("Sorcery", "Draw X cards.", 1, "{X}{U}")[2],
        read("Creature \u2014 Elf", "When this creature enters, draw a card.",
             power="1", toughness="1", colors=["G"])[2],
        read("Creature \u2014 Elf", "Whenever this creature attacks, create a "
             "Treasure token.", power="1", toughness="1", colors=["G"])[2]],
        [("answer", ("all", "destroy", "C", 99, 99, 0, 0)),
         ("counter", "noncreature"), ("ramp", 1), ("land", True),
         (("cast", "draw", -1),), (("etb", "draw", 1),),
         (("attack", "treasure", 1),)])

    # -- T
    g, o = game(living=2, bodies=["Zulaport Cutthroat", "Llanowar Elves"])

    def step(g):
        PD.kill_body(g, o, o.bodies[1])
        return g.your_life, len(o.bodies)
    during = OPP.at_once(step)(g)
    check("T triggers wait for the end of the combat",
          (during, g.your_life, all(
              getattr(OPP, f).__wrapped__.__name__ == f
              for f in ("seat_attack", "combat_damage", "resolve_wrath",
                        "resolve_own_wipe"))),
          ((40.0, 1), 39.0, True))
    return {x for x in FAIL}


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    real_draw, real_cards = PD.draw, PD.cards
    real_answer, real_waits = PD.spend_answer, PD.waits_free

    def one_class(bracket):
        table = PD.cards()
        assert table
        return {None: OPP._running([(d[0], d) for d in DATA.DECKS[bracket]])}

    def copies(g, o, n=1):
        for _ in range(int(n)):
            if not o.deck.library:
                o.life = 0.0
                OPP._check_eliminations(g)
                return
            o.deck.hand.append(o.deck.library[0])
            o.deck.drew += 1

    def no_loss(g, o, n=1):
        real_draw(g, o, min(n, len(o.deck.library)))

    def kept(g, o, card, cost, what):
        real_answer(g, o, card, cost, what)
        o.deck.hand.append(card)

    def untapped(g, o):
        from dataclasses import dataclass  # noqa: F401
        land = next((c for c in o.deck.hand if c.kind == "land"), None)
        return None if land is None else FOREST_LIKE(o, land)

    def FOREST_LIKE(o, land):
        PD.drop(o.deck.hand, land)
        o.deck.hand.insert(0, FOREST)
        return FOREST

    def any_counter(o, creature=False, instant=False, enchantment=False,
                    g=None, stake=0.0):
        return next((c for c in o.deck.hand if c.kind == "counter"
                     and c.mv <= o.mana_left), None)

    muts = {
        "every deck is one class": ({"A", "B"}, PD, "classes", one_class),
        "a card drawn stays in the library": ({"B", "D", "K", "R"}, PD, "draw", copies),
        "every land enters untapped": ({"C"}, PD, "land_to_play", untapped),
        "nobody loses to an empty library": ({"D"}, PD, "draw", no_loss),
        "it casts for free":
            ({"B", "C", "E", "J"}, OPP, "pod_spend",
             lambda g, o, amount, what, floor=0.0, piece=None, card=None:
             None),
        "nothing of yours is worth an answer":
            ({"B", "F", "G"}, OPP, "threat_of", lambda g, p: 0.0),
        "an answer does not leave the hand":
            ({"B", "F", "G", "I", "J"}, PD, "spend_answer", kept),
        "it never waits": ({"G"}, PD, "waits_free", lambda g, o, c: False),
        "a wrath is always worth it":
            ({"B", "I", "L"}, PD, "wrath_wanted", lambda g, o, a: True),
        "a counterspell hits anything":
            ({"J"}, PD, "counter_for", any_counter),
        "no text does anything":
            ({"K", "L", "T"}, PD, "trigger", lambda *a, **k: None),
        "its route is any other card":
            ({"B", "M"}, PD, "reserved", lambda o, c: False),
        "no turn is too early":
            ({"N"}, OPP, "first_attack", lambda g: 1),
        "you never attack a planeswalker":
            ({"O"}, PP, "walker_attack", lambda *a, **k: None),
        "no damage is marked": ({"P"}, OPP, "mark", lambda g, w, n: None),
        "hexproof is nothing":
            ({"Q"}, OPP, "aimable", lambda g, b, name=None: True),
        "the pod never draws for your cards":
            ({"R"}, PD, "they_draw", lambda g, n, who=None: None),
        "a trigger does not wait for the combat":
            ({"T"}, OPP, "at_once", lambda step: step),
    }
    assert real_cards and real_waits
    bad = 0
    for label, (want, where, name, fn) in muts.items():
        print(f"-- {label}")
        orig = getattr(where, name)
        setattr(where, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(where, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    PD._CLASSES.clear()
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
