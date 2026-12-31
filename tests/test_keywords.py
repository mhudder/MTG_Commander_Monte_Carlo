"""`edhmc.keywords`: every keyword it plays, on a card built for it (§0z393).

    python -m tests.test_keywords           # plain
    python -m tests.test_keywords --mutate

  A  every engine: `effects` puts a card in, makes tokens and Treasures, gains
     life, resolves and copies a spell, and casts free; the card ends in one
     zone
  B  entering: counters, haste, sizes, time counters
  C  the enter triggers
  D  casting: the ways offered, which is chosen, what else is paid
  E  on the stack: copies, cascade, split second, buyback, rebound
  F  attacking: triggers, evasion, poison, ninjas
  G  crew, saddle, station
  H  leaving: persist, undying and the rest; regeneration
  I  the graveyard and the hand: what the leftover mana buys
  J  the turn: upkeep costs, suspend, warp, dash, blitz, cleanup
  M  the keyword actions (`edhmc.actions`)
  N  the rarer ones: awaken, prowl, amplify, champion, bloodrush, cipher,
     dredge, mutate, umbra armor
  K  every keyword in `PLAYED` is named by a check here, and every `BY_ENGINE`
     entry names a keyword the card prints and a card the engine names
  L  a game with no keyword keeps `kw` None and its class's `power_of`

MUTATIONS, expected sets written before they were run (§0z14): `EXPECT`.
"""
import re
import sys

from edhmc import actions as AC
from edhmc import effects as FX
from edhmc import engine as EN
from edhmc import keywords as KW
from edhmc import opponents as OPP
from edhmc.engine import Card, Permanent
from edhmc.pending import build_pending
from edhmc.registry import DECKS

MUTATE = "--mutate" in sys.argv
QUIET = False
TESTED = set()
FAILED = []
passed = failed = 0


def check(name, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    if not ok:
        FAILED.append(name.split()[0])
    if not QUIET:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}"
              + ("" if ok else f"   got {got!r}, want {want!r}"))


def kw(name, spec, p=2, t=2, cost=None, types=("Creature",), **more):
    """A card with keywords, known to the module as the census would."""
    KW.KEYWORDS[name] = spec
    TESTED.update(spec)
    return Card(name=name, types=frozenset(types), power=p, toughness=t,
                cost={"gen": 2} if cost is None else cost, priority=5.0,
                **more)


def bear(name="Bear", p=2, t=2, **more):
    return Card(name=name, types=frozenset({"Creature"}), power=p,
                toughness=t, cost={"gen": 2}, priority=3.0, **more)


def land(name="Wastes land", colours="WUBRG"):
    return Card(name=name, types=frozenset({"Land"}), is_land=True,
                produces=frozenset(colours))


PLAIN = "dathonlist"          # the engine most cases run on: no reactions


def game(*cards, deck=PLAIN, lands=0, library=None, cfg=None):
    """A game of that deck's engine with nothing but what is given: `cards`
    only make their keywords known."""
    listed, cmd = build_pending(deck)
    spec = DECKS[deck]
    mod = spec.engine_module
    # The engine's own way of building its game, without playing it.
    where = mod if "run_game" in vars(mod) else EN
    real, where.run_game = where.run_game, lambda make, *a, **k: make()
    EN.begin_game()
    try:
        g = mod.simulate(listed, cmd, {"turns": 20, **(cfg or {})}, 7)
    finally:
        where.run_game = real
    g.opening_hand()
    EN.seal_rng(g)
    g.turn = 5
    g.hand, g.graveyard = [], []
    g.library = list(library) if library is not None else [
        bear(f"Filler {k}") for k in range(40)]
    for p in list(g.board):
        g.board.remove(p)
    g.commander_cast = True
    g.library.extend(cards)
    KW.start(g)
    for _ in cards:
        g.library.pop()
    for o in g.opponents:
        o.bodies, o.creatures = [], 0.0
        o.deck.hand = []
        o.mana_left = 0
    for _ in range(lands):
        g.board.append(Permanent(card=land(), sick=False))
    return g


def on(g, card, sick=False, **k):
    p = Permanent(card=card, sick=sick, **k)
    g.board.append(p)
    return p


def names(zone):
    return sorted(c.name for c in zone)


def board(g):
    return sorted(p.card.name for p in g.board if not p.card.is_land)


def way(g, card):
    """The mode the caster takes, as (cost, tag)."""
    return EN.choose_mode_cost(card, dict(card.cost), g.available_mana(), g)


def cast(g, card):
    """As a main phase casts it: choose, pay, report, resolve."""
    cost, _tag = way(g, card)
    g.hand.append(card)
    assert g.pay(cost)
    KW.take(g.hand, card)
    ok = FX.cast_free(g, card)
    KW.settle(g)
    return ok


# --------------------------------------------------------------------------
def a_engines():
    seen = set()
    check("A every registered engine is one `effects` knows",
          sorted({s.engine for s in DECKS.values()} - set(FX.ENGINES)), [])
    for deck, spec in DECKS.items():
        if spec.engine in seen:
            continue
        seen.add(spec.engine)
        c = kw("Modular Bear", {"modular": 2}, 0, 0,
               types=("Artifact", "Creature"))
        g = game(c, deck=deck)
        e = spec.engine
        p = FX.put(g, c)
        check(f"A {e}: put, once, with its counters",
              (board(g).count("Modular Bear"), g.power_of(p) >= 2,
               p.counters >= 2), (1, True, True))
        got = FX.tokens(g, 2, 1, 1, "Warrior")
        check(f"A {e}: two tokens or their doubling", len(got) >= 2, True)
        life = g.your_life
        FX.gain(g, 3)
        check(f"A {e}: life", g.your_life >= life + 3, True)
        s = Card(name="Sorcery X", types=frozenset({"Sorcery"}),
                 cost={"gen": 1})
        g.graveyard = []
        FX.cast_free(g, s)
        check(f"A {e}: a spell cast free is in the graveyard",
              names(g.graveyard), ["Sorcery X"])
        FX.copy_spell(g, s)
        check(f"A {e}: its copy is nowhere", names(g.graveyard),
              ["Sorcery X"])
        FX.treasures(g, 2)
        check(f"A {e}: two Treasures pay", len(g.available_mana()) >= 2, True)
        q = FX.copy_token(g, c, power=1, toughness=1)
        check(f"A {e}: a token copy", (q.is_token, q.card.power), (True, 1))


def b_entering():
    def enters(spec, tag=None, before=None, sick=True, **k):
        c = kw("B card", spec, **k)
        g = game(c)
        if before:
            before(g)
        if tag is not None:
            g.kw.casting = (c, tag)
        p = on(g, c, sick=sick)
        return g, p

    def hurt(g):
        g.opponents[0].life -= 3
    g, p = enters({"modular": 3}, p=0, t=0)
    check("B modular 3 enters with three counters", p.counters, 3)
    check("B graft 2", enters({"graft": 2}, p=0, t=0)[1].counters, 2)
    check("B tribute 3 is paid", enters({"tribute": 3})[1].counters, 3)
    g, p = enters({"unleash": 1})
    check("B unleash: a counter, and it can't block",
          (p.counters, OPP.your_blockers(g)), (1, []))
    check("B bloodthirst 2 with a rival hurt",
          enters({"bloodthirst": 2}, before=hurt)[1].counters, 2)
    check("B bloodthirst with none hurt",
          enters({"bloodthirst": 2})[1].counters, 0)
    g, p = enters({"riot": 1}, before=lambda g: setattr(g.kw, "main", 1))
    check("B riot before combat is haste", (p.sick, p.counters), (False, 0))
    g, p = enters({"riot": 1}, before=lambda g: setattr(g.kw, "main", 2))
    check("B riot after it is a counter", (p.sick, p.counters), (True, 1))
    check("B ravenous counts X",
          enters({"ravenous": 1}, (None, None), x_pips=3)[1].counters, 3)
    g, p = enters({"sunburst": 1}, (None, None),
                  before=lambda g: g.kw.colours.update(W=1, B=1),
                  cost={"gen": 4})
    check("B sunburst counts the deck's colours", p.counters,
          min(4, len(g.kw.colours)))
    check("B kicked counters, kicked twice",
          enters({"kicked counters": 1}, ("kicked", 2))[1].counters, 2)
    g, p = enters({"prototype": ({"gen": 2}, 1, 1)}, ("prototype", (1, 1)),
                  p=5, t=5)
    check("B prototype is small", (g.power_of(p), g.toughness_of(p)), (1, 1))
    g, p = enters({"impending": (4, {"gen": 1})}, ("impending", 4))
    check("B impending is no creature for four turns",
          (OPP.is_creature_now(g, p), p.impending - g.turn), (False, 4))
    p = on(game(), bear("Hasty", haste=True), sick=True)
    check("B haste, whoever puts it in", p.sick, False)
    g = game()
    wall = on(g, bear("Wall of Omens", 5, 5))
    from edhmc.decks import _evasion as EV
    EV.DEFENDER = EV.DEFENDER | {"Wall of Omens"}
    other = on(g, bear("Attacker", 5, 5))
    check("B a defender does not attack",
          [p.card.name for p in OPP.hold_back(g, [wall, other])],
          ["Attacker"])


def c_triggers():
    def comes(spec, setup=None, **k):
        c = kw("C card", spec, **k)
        g = game(c)
        first = setup(g) if setup else None
        p = on(g, c, sick=True)
        KW.settle(g)
        return g, p, first
    check("C fabricate 2 makes two Servos",
          sum("Servo" in n for n in board(comes({"fabricate": 2})[0])), 2)
    for k, n in (("living weapon", "Germ"), ("for mirrodin!", "Rebel"),
                 ("job select", "Hero")):
        g = comes({k: 1}, types=("Artifact",))[0]
        check(f"C {k}", sum(n in x for x in board(g)), 1)
    g, p, b = comes({"backup": 2}, lambda g: on(g, bear("Old", 3, 3)))
    check("C backup on a creature that attacks", (p.counters, b.counters),
          (0, 2))
    check("C backup alone is its own", comes({"backup": 1})[1].counters, 1)

    def tokens(g):
        FX.tokens(g, 3, 1, 1, "Goblin")
    g, p, _ = comes({"devour": 2}, tokens)
    check("C devour 2 eats three", (p.counters, board(g)), (6, ["C card"]))
    g, p, _ = comes({"exploit": 1}, tokens)
    check("C exploit takes one token", len(board(g)), 3)
    g, p, _ = comes({"exploit": 1}, lambda g: on(g, bear("Dear", 5, 5,
                                                         threat=9.0)))
    check("C exploit or a two-drop, never less",
          "C card" in board(g), True)
    e = kw("Evolver", {"evolve": 1}, 1, 1)
    g = game(e)
    p = on(g, e)
    KW.settle(g)
    on(g, bear("Big", 3, 1))
    KW.settle(g)
    on(g, bear("Small", 1, 1))
    KW.settle(g)
    check("C evolve hears the bigger one only", p.counters, 1)


def d_casting():
    def ways(spec, lands, setup=None, **k):
        c = kw("D card", spec, **k)
        g = game(c, lands=lands)
        if setup:
            setup(g, c)
        return g, c, way(g, c)
    dear = {"cost": {"gen": 6}}
    for k in ("evoke", "dash", "blitz", "warp", "spectacle", "surge",
              "freerunning"):
        def ready(g, c, k=k):
            g.opponents[0].life -= 1 * (k == "spectacle")
            g.spells_this_turn = int(k == "surge")
            g.kw.cmd_hit = k == "freerunning"
        g, c, w = ways({k: {"gen": 2}}, 3, ready, **dear)
        check(f"D {k} when the full cost is out of reach",
              w and (w[0], w[1][0]), ({"gen": 2}, k))
        w = ways({k: {"gen": 2}}, 6, ready, **dear)[2]
        cheaper = k in ("spectacle", "surge", "freerunning")
        check(f"D {k} with six lands", w[0]["gen"], 2 if cheaper else 6)
        if cheaper:
            check(f"D {k} asks for its condition",
                  ways({k: {"gen": 2}}, 3, **dear)[2], None)
    check("D impending", ways({"impending": (4, {"gen": 2})}, 2, **dear)[2],
          ({"gen": 2}, ("impending", 4)))
    check("D prototype",
          ways({"prototype": ({"gen": 3}, 1, 2)}, 3, **dear)[2],
          ({"gen": 3}, ("prototype", (1, 2))))
    for k in ("morph", "megamorph", "disguise"):
        g, c, w = ways({k: {"gen": 4}}, 3, **dear)
        check(f"D {k} face down for three", w, ({"gen": 3},
                                               ("face down", k)))
        cast(g, c)
        p = next(p for p in g.board if not p.card.is_land)
        check(f"D {k}: a 2/2", (p.card.name, g.power_of(p)),
              (KW.FACE_DOWN, 2))
        for q in g.board:
            q.tapped = False
        g.board.append(Permanent(card=land(), sick=False))
        KW.sinks(g)
        check(f"D {k}: turned up", (p.card.name, p.counters),
              ("D card", int(k == "megamorph")))
    w = ways({"kicker": {"gen": 2}, "kicked counters": 2}, 4)[2]
    check("D kicker is paid when it can be", w, ({"gen": 4}, ("kicked", 1)))
    check("D kicker of a clause nobody plays is not",
          ways({"kicker": {"gen": 2}}, 4)[2][1], None)
    check("D multikicker takes what is there",
          ways({"multikicker": {"gen": 1}}, 5)[2][1], ("kicked", 3))
    check("D squad", ways({"squad": {"gen": 2}}, 6)[2][1], ("squad", 2))
    check("D offspring", ways({"offspring": {"gen": 1}}, 3)[2][1],
          ("offspring", None))
    check("D buyback", ways({"buyback": {"gen": 1}}, 3)[2][1],
          ("buyback", None))
    check("D replicate", ways({"replicate": {"gen": 2}}, 6)[2][1],
          ("copied", 2))

    def four(g, c):
        FX.tokens(g, 4, 1, 1, "Goblin")
        for p in g.board:
            p.sick = not p.card.is_land
    check("D affinity for tokens",
          ways({"affinity": "token"}, 2, four, **dear)[2][0], {"gen": 2})
    check("D undaunted, three opponents",
          ways({"undaunted": 1}, 3, **dear)[2][0], {"gen": 3})
    g, c, w = ways({"convoke": 1}, 2, four, **dear)
    check("D convoke with four sick tokens", (w[0], len(w[1][3])),
          ({"gen": 2}, 4))
    cast(g, c)
    check("D convoke taps them", sum(p.tapped for p in g.board), 6)

    def rocks(g, c):
        for _ in range(3):
            on(g, bear("Trinket")).card = Card(
                name="Trinket", types=frozenset({"Artifact"}))
    check("D improvise with three artifacts",
          ways({"improvise": 1}, 3, rocks, **dear)[2][0], {"gen": 3})

    def dead(g, c):
        g.graveyard = [bear(f"Dead {k}") for k in range(5)]
    g, c, w = ways({"delve": 1}, 2, dead, **dear)
    cast(g, c)
    check("D delve exiles all five", (w[0], len(g.graveyard)),
          ({"gen": 1}, 0))
    g, c, w = ways({"emerge": {"gen": 5}}, 3,
                   lambda g, c: on(g, bear("Food")), cost={"gen": 7})
    cast(g, c)
    check("D emerge eats the two-drop", (w[0], names(g.graveyard)),
          ({"gen": 3}, ["Food"]))
    g, c, w = ways({"web-slinging": {"gen": 1}}, 1, lambda g, c: setattr(
        on(g, bear("Tapped")), "tapped", True))
    cast(g, c)
    check("D web-slinging returns a tapped creature", names(g.hand),
          ["Tapped"])
    g, c, w = ways({"bargain": 1, "kicked": 1}, 2, four)
    check("D bargain gives a token", w[1][0], "bargained")
    g, c, w = ways({"casualty": 1}, 2, four, types=("Sorcery",))
    check("D casualty gives a creature", w[1][0], "casualty")
    red = {"cost": {"R": 1}}
    g, c, w = ways({"conspire": 1}, 1, lambda g, c: [
        on(g, bear("Red", p=0), sick=True) for _ in range(2)], types=(
            "Sorcery",), **red)
    check("D conspire needs two of its colour", w[1], None)


def e_stack():
    def spell(spec, setup=None, **k):
        c = kw("E spell", spec, types=("Sorcery",), **k)
        g = game(c, lands=4, library=[land("Forest")] * 5 + [
            bear("Costs two")] + [land(f"Land {k}") for k in range(3)])
        g.library = [EN._replace(x) for x in g.library]
        if setup:
            setup(g)
        cast(g, c)
        return g
    count = {}

    def tally(g, card):
        count["n"] = count.get("n", 0) + 1
    real, FX.copy_spell = FX.copy_spell, tally
    try:
        for spec, n, before in (({"storm": 1}, 3, 3), ({"demonstrate": 1}, 1,
                                                       0),
                                ({"replicate": {"gen": 1}}, 2, 0)):
            count.clear()
            spell(spec, lambda g: setattr(g, "spells_this_turn", before))
            check(f"E {next(iter(spec))} copies", count.get("n", 0), n)
    finally:
        FX.copy_spell = real
    g = spell({"cascade": 1}, cost={"gen": 3})
    check("E cascade casts the first cheaper card",
          (board(g), len(g.library)), (["Costs two"], 8))
    g = spell({"cascade": 1}, cost={"gen": 2})
    check("E cascade is strictly less", board(g), [])
    g = spell({"buyback": {"gen": 1}})
    check("E buyback returns to the hand", (names(g.hand),
                                           names(g.graveyard)),
          (["E spell"], []))
    g = spell({"rebound": 1})
    check("E rebound waits in exile", (names(g.graveyard),
                                      len(g.kw.rebound)), ([], 1))
    KW.upkeep(g)
    check("E rebound is cast once more, then exiled",
          (g.m["kw_rebounded"], len(g.kw.rebound), names(g.graveyard)),
          (1, 0, []))
    # A rival holds a counterspell and always casts it.
    stubs = ((OPP.PD, "counter_for", lambda opp, **k: "Counterspell"),
             (OPP.PD, "spend_answer", lambda *a: None),
             (OPP.PD, "trigger", lambda *a: None),
             (OPP.SX, "cost", lambda *a: 0),
             (OPP.ST, "counter_stands", lambda *a: True),
             (OPP.GF, "give", lambda *a: None))
    kept = [(m, n, getattr(m, n)) for m, n, _f in stubs]
    for m, n, f in stubs:
        setattr(m, n, f)
    try:
        out = []
        for spec in ({"split second": 1}, {}):
            c = kw("Threat", spec, threat=9.0)
            g = game(c, kw("Any", {"evolve": 1}))
            g.counter_rolls = [[[0.0] * 3] * 9] * 30
            out.append(OPP._countered(g, c, 0))
        check("E split second is not countered", out, [False, True])
    finally:
        for m, n, f in kept:
            setattr(m, n, f)
    p = kw("Monk", {"prowess": 1})
    g = game(p)
    m = on(g, p)
    FX.cast_free(g, Card(name="Shock", types=frozenset({"Instant"})))
    FX.cast_free(g, bear())
    check("E prowess hears the noncreature", g.power_of(m), 3)
    x = kw("Pontiff", {"extort": 1})
    g = game(x, lands=2)
    on(g, x)
    for _ in range(3):
        FX.cast_free(g, bear())
    life = g.your_life
    KW.sinks(g)
    check("E extort, twice for two mana",
          (g.your_life - life, [o.life for o in g.opponents]),
          (6, [o.life for o in g.opponents]))
    check("E extort drained", g.m["kw_extort"], 2)
    m = kw("Maniac", {"madness": {"gen": 1}})
    g = game(m, lands=1)
    EN.put_discarded(g, m)
    check("E madness", board(g), ["Maniac"])


def f_attacking():
    def swing(spec, others=(), setup=None, **k):
        c = kw("F card", spec, **k)
        g = game(c)
        p = on(g, c)
        rest = [on(g, bear(f"Other {i}", q, q)) for i, q in enumerate(others)]
        if setup:
            setup(g)
        out = KW.attacked(g, [p] + rest)
        return g, p, rest, out
    c = kw("Lone", {"exalted": 1}, 3, 3)
    g = game(c)
    ps = [on(g, c) for _ in range(3)] + [on(g, bear("Weak", 1, 1))]
    one = KW.choose(g, [ps[0], ps[3]])
    check("F exalted sends one alone", len(one), 1)
    KW.attacked(g, one)
    check("F exalted, three of them", g.power_of(ps[0]), 6)
    check("F exalted stays with a wide board", len(KW.choose(g, ps)), 4)
    g, p, r, _ = swing({"battle cry": 1}, (1, 1))
    check("F battle cry", [g.power_of(x) for x in (p, *r)], [2, 2, 2])
    g, p, r, _ = swing({"melee": 1})
    check("F melee", g.power_of(p), 3)
    g, p, r, _ = swing({"mentor": 1}, (1, 5))
    check("F mentor helps the smaller", [x.counters for x in r], [1, 0])
    g, p, r, _ = swing({"training": 1}, (5,))
    check("F training", p.counters, 1)
    check("F training alone", swing({"training": 1})[1].counters, 0)
    g, p, r, _ = swing({"dethrone": 1}, setup=lambda g: setattr(
        g, "your_life", 10))
    check("F dethrone", p.counters, 1)
    e = kw("Enlister", {"enlist": 1})
    g = game(e)
    p, home = on(g, e), on(g, bear("Home", 4, 4))
    KW.attacked(g, [p])
    check("F enlist taps who stayed home", (g.power_of(p), home.tapped),
          (6, True))
    g, p, r, out = swing({"mobilize": 2})
    check("F mobilize: two more attackers, tapped",
          (len(out), all(q.tapped for q in out[1:])), (3, True))
    KW.end_step(g)
    check("F mobilize: gone at the end step", board(g), ["F card"])
    g, p, r, out = swing({"myriad": 1})
    check("F myriad: one for each other opponent", len(out), 3)
    KW.after_combat(g)
    check("F myriad: exiled", board(g), ["F card"])
    lost = []
    real, OPP.RZ.rival_gives = OPP.RZ.rival_gives, \
        lambda g, o, n: lost.append(n)
    swing({"annihilator": 4})
    OPP.RZ.rival_gives = real
    check("F annihilator 4", lost, [4])
    g, p, r, _ = swing({"decayed": 1})
    check("F decayed can't block", KW.cant_block(g, p), True)
    KW.after_combat(g)
    check("F decayed is sacrificed", board(g), [])
    got = []
    swing({"firebending": 3}, setup=lambda g: setattr(
        g, "combat_mana", got.append))
    check("F firebending", got, [3])

    def hit(spec, **k):
        g, p, r, out = swing(spec, **k)
        life = [o.life for o in g.opponents]
        g.combat_hits = []
        OPP.combat_damage(g, out)
        KW.hits(g, out)
        foe = g.attacked[0][0]
        i = next(i for i, o in enumerate(g.opponents) if o is foe)
        return g, p, life[i] - foe.life, foe.poison
    check("F infect is poison, not life", hit({"infect": 1}, p=3)[2:],
          (0, 3))
    check("F toxic 2 is both", hit({"toxic": 2}, p=3)[2:], (3, 2))
    check("F poisonous 1", hit({"poisonous": 1}, p=3)[2:], (3, 1))
    check("F renown once", hit({"renown": 1})[1].counters, 1)
    a = kw("Afflictor", {"afflict": 3})
    g = game(a)
    p, foe = on(g, a), g.opponents[0]
    g.combat_losses, g.attacked = [], [(foe, [p])]
    KW.hits(g, [p])
    check("F afflict when blocked", 40 - foe.life, 3)

    quality = {"black": OPP.CO.quality(4, "C"), "green": OPP.CO.quality(
        16, "C"), "grey": OPP.CO.quality(0, "CA")}
    for spec, turned in (({"fear": 1}, {"green"}),
                         ({"intimidate": 1}, {"black"}),
                         ({"shadow": 1}, {"black", "green", "grey"}),
                         ({"unblockable": 1}, {"black", "green", "grey"}),
                         ({"horsemanship": 1}, {"black", "green", "grey"})):
        c = kw("F evader", spec, cost={"G": 1})
        g = game(c)
        f = OPP.attack_facts(g, on(g, c), 0, g.opponents[0])
        check(f"F {next(iter(spec))} turns away",
              {k for k, q in quality.items() if f.guard & q}, turned)
    for k, bit in KW.WALKS.items():
        c = kw("F walker", {k: 1})
        g = game(c)
        p, o = on(g, c), g.opponents[0]
        o.deck.sources = [bit]
        yes = bool(KW.evades(g, p, o))
        o.deck.sources = [32]
        check(f"F {k}", (yes, bool(KW.evades(g, p, o))), (True, False))
    c = kw("F small", {"skulk": 1, "bushido": 2, "flanking": 1}, 1, 1)
    g = game(c)
    f = OPP.attack_facts(g, on(g, c), 0, g.opponents[0])
    check("F skulk, bushido, flanking", (f.skulk, f.tough), (True, 4))
    blk = OPP._Blk(0, 3, 3, False, False, 1.0)
    check("F a bigger creature can't block a skulker", [
        bool(OPP.plan_blocks(g, 1, [x], [blk], 1, 0.0))
        for x in (f, f._replace(skulk=False))], [False, True])
    TESTED.add("wither")                  # lethal damage as any other
    for k in ("ninjutsu", "commander ninjutsu", "sneak"):
        n = kw("Ninja", {k: {"gen": 2}}, 4, 4)
        g = game(n, lands=2)
        g.hand = [n]
        p = on(g, bear("Runner", 1, 1))
        out = KW.swap(g, [p])
        check(f"F {k}", (names(g.hand), [q.card.name for q in out],
                         {id(q) for q in out} == OPP.unblockable_ids(g)),
              (["Runner"], ["Ninja"], True))


def g_vehicles():
    v = kw("Car", {"crew": 2}, 4, 4, types=("Artifact",))
    g = game(v)
    car, new = on(g, v), on(g, bear("New"), sick=True)
    KW.precombat(g)
    check("G crew by the sick one",
          (OPP.is_creature_now(g, car), new.tapped, g.board.names.get("Car")),
          (True, True, 1))
    KW.cleanup(g)
    check("G crew ends", (car.card is v, OPP.is_creature_now(g, car)),
          (True, False))
    g = game(v)
    car, big = on(g, v), on(g, bear("Better", 5, 5))
    KW.precombat(g)
    check("G no crew by a better attacker", big.tapped, False)
    m = kw("Mount", {"saddle": 1}, 3, 3)
    g = game(m)
    p = on(g, m)
    on(g, bear("Sick", 1, 1), sick=True)
    KW.precombat(g)
    check("G saddle", id(p) in g.kw.saddled, True)
    s = kw("Ship", {"station": 5, "station flies": 1}, 6, 6,
           types=("Artifact",))
    g = game(s)
    p = on(g, s)
    for n in (2, 3):
        on(g, bear(f"Crew {n}", n, n))
    KW.sinks(g)
    check("G station by five power",
          (OPP.is_creature_now(g, p), OPP.flying_of(g, p)), (True, True))


def h_leaving():
    def dies(spec, setup=None, **k):
        c = kw("H card", spec, **k)
        g = game(c)
        if setup:
            setup(g)
        p = on(g, c)
        OPP.destroy(g, p, destroys=True)
        KW.settle(g)
        return g, c
    g, c = dies({"persist": 1})
    p = next(iter(g.board))
    check("H persist returns with a -1/-1", (p.counters, names(g.graveyard)),
          (-1, []))
    OPP.destroy(g, p, destroys=True)
    KW.settle(g)
    check("H persist once", (board(g), names(g.graveyard)), ([], ["H card"]))
    g, c = dies({"undying": 1})
    p = next(iter(g.board))
    check("H undying returns with a +1/+1", p.counters, 1)
    OPP.destroy(g, p, destroys=True)
    KW.settle(g)
    check("H undying once", board(g), [])
    g = dies({"afterlife": 2})[0]
    check("H afterlife 2", [OPP.flying_of(g, p) for p in g.board],
          [True, True])
    c = kw("H robot", {"modular": 2}, 0, 0, types=("Artifact", "Creature"))
    g = game(c)
    a, b = on(g, c), on(g, c)
    OPP.destroy(g, a, destroys=True)
    KW.settle(g)
    check("H modular moves its counters", b.counters, 4)
    from edhmc.engine import CREATURE_SUBTYPES
    CREATURE_SUBTYPES["Ghost"] = ("Spirit",)
    g, c = dies({"soulshift": 3}, lambda g: g.graveyard.extend(
        [bear("Ghost"), bear("Man")]))
    check("H soulshift 3 takes the Spirit", names(g.hand), ["Ghost"])
    r = kw("Troll", {"regenerate": {"gen": 1}})
    g = game(r, lands=1)
    p = on(g, r)
    check("H regenerate, once for one mana",
          (OPP.destroy(g, p, destroys=True), p.tapped,
           OPP.destroy(g, p, destroys=True)), (False, True, True))
    g = game(r, lands=1)
    p = on(g, r)
    check("H regenerate does not stop a sacrifice",
          OPP.destroy(g, p, destroys=False), True)


def i_zones():
    def yard(spec, lands=5, extra=(), step=KW.sinks, **k):
        c = kw("I card", spec, **k)
        g = game(c, lands=lands)
        g.graveyard = [c, *extra]
        step(g)
        KW.settle(g)
        return g
    two = {"gen": 2}
    g = yard({"embalm": two})
    check("I embalm", ([p.is_token for p in g.board if not p.card.is_land],
                       names(g.graveyard)), ([True], []))
    g = yard({"eternalize": two})
    check("I eternalize is 4/4", [g.power_of(p) for p in g.board
                                  if not p.card.is_land], [4])
    g = yard({"escape": (two, 2)}, extra=[bear("x"), bear("y"), bear("z")])
    check("I escape exiles two others", (board(g), len(g.graveyard)),
          (["I card"], 1))
    g = yard({"escape": (two, 2)}, extra=[bear("x")])
    check("I escape needs them", board(g), [])
    for k in ("flashback", "harmonize"):
        g = yard({k: two}, types=("Sorcery",))
        check(f"I {k}: cast once and exiled", (g.m[f"kw_{k}"],
                                               names(g.graveyard)), (1, []))
    c = kw("I card", {"mayhem": two})
    g = game(c, lands=2)
    g.graveyard = [c]
    KW.sinks(g)
    check("I mayhem not unless discarded", board(g), [])
    EN.put_discarded(g, KW.take(g.graveyard, c) and c)
    KW.sinks(g)
    check("I mayhem", board(g), ["I card"])
    for k in ("jump-start", "retrace"):
        c = kw("I card", {k: 1}, types=("Sorcery",))
        g = game(c, lands=9)
        g.graveyard, g.hand = [c], [land("Spare")]
        KW.sinks(g)
        check(f"I {k} discards a land", ("Spare" in names(g.graveyard),
                                         g.m["kw_" + k.replace("-", "_")]),
              (True, 1))
    for k, v, n in (("scavenge", two, 2), ("renew", (3, two), 3)):
        c = kw("I card", {k: v})
        g = game(c, lands=2)
        g.graveyard = [c]
        p = on(g, bear())
        KW.sinks(g)
        check(f"I {k}", (p.counters, names(g.graveyard)), (n, []))
    c = kw("I card", {"unearth": two})
    g = game(c, lands=2)
    g.graveyard = [c]
    KW.precombat(g)
    check("I unearth, hasty", [p.sick for p in g.board
                               if not p.card.is_land], [False])
    KW.end_step(g)
    check("I unearth is exiled", (board(g), names(g.graveyard)), ([], []))
    c = kw("I card", {"encore": two})
    g = game(c, lands=2)
    g.graveyard = [c]
    KW.precombat(g)
    check("I encore: three hasty tokens", [
        (p.is_token, p.sick) for p in g.board if not p.card.is_land],
        [(True, False)] * 3)
    KW.end_step(g)
    check("I encore: sacrificed", board(g), [])

    def body(spec, lands=6, turns=1, **k):
        c = kw("I body", spec, **k)
        g = game(c, lands=lands)
        p = on(g, c)
        for _ in range(turns):
            KW.sinks(g)
        return g, p
    check("I monstrosity 3, once",
          body({"monstrosity": (3, two)}, turns=2)[1].counters, 3)
    check("I adapt 2, while it has none",
          body({"adapt": (2, two)}, turns=2)[1].counters, 2)
    g, p = body({"outlast": two})
    check("I outlast taps", (p.counters, p.tapped), (1, True))
    g, p = body({"level up": {"gen": 1}, "levels": ((1, 3, 3), (4, 6, 6))})
    check("I level up to six", (g.power_of(p), g.m["kw_level_up"]), (6, 4))

    def held(spec, lands, extra=(), **k):
        c = kw("I held", spec, **k)
        g = game(c, lands=lands)
        g.hand = [c]
        p = on(g, bear()) if extra else None
        KW.sinks(g)
        return g, c, p
    g, c, p = held({"reinforce": (2, two)}, 2, (1,), cost={"gen": 6})
    check("I reinforce", (p.counters, names(g.graveyard)), (2, ["I held"]))
    g, c, _ = held({"suspend": (2, {"gen": 1})}, 1, cost={"gen": 6})
    check("I suspend", (g.hand, len(g.kw.suspended)), ([], 1))
    KW.upkeep(g)
    KW.upkeep(g)
    check("I suspend: cast on the last, with haste",
          [p.sick for p in g.board if not p.card.is_land], [False])
    g, c, _ = held({"foretell": two}, 2, cost={"gen": 6})
    now = way(g, c)
    g.turn += 1
    for q in g.board:
        q.tapped = False
    check("I foretell pays next turn", (now, way(g, c)),
          (None, (two, ("foretold", None))))
    g, c, _ = held({"plot": two}, 2, cost={"gen": 6})
    g.turn += 1
    check("I plot is free next turn", way(g, c), ({}, ("plotted", None)))
    c = kw("I held", {"transmute": two})
    want = bear("Wanted")
    want.priority = 9.0
    g = game(c, lands=2)
    g.hand = [c]
    g.library.append(want)
    KW.sinks(g)
    check("I transmute for the same mana value", names(g.hand), ["Wanted"])


def j_turn():
    def later(spec, tag=None, lands=0, ups=1, **k):
        c = kw("J card", spec, **k)
        g = game(c, lands=lands)
        g.kw.casting = (c, tag)
        p = on(g, c, sick=True)
        KW.settle(g)
        out = []
        for _ in range(ups):
            KW.upkeep(g)
            out.append("J card" in board(g))
            for q in g.board:
                q.tapped = False
        return g, p, out
    check("J vanishing 2", later({"vanishing": 2}, ups=2)[2], [True, False])
    check("J fading 2", later({"fading": 2}, ups=3)[2], [True, True, False])
    cost = {"gen": 2}
    check("J echo unpaid", later({"echo": cost})[2], [False])
    check("J echo paid, once", later({"echo": cost}, lands=2, ups=2)[2],
          [True, True])
    check("J cumulative upkeep, two turns",
          later({"cumulative upkeep": {"gen": 1}}, lands=5, ups=3)[2],
          [True, True, False])
    for how, home in (("dash", "hand"), ("blitz", "yard"), ("warp", "warp")):
        g, p, _ = later({how: cost}, (how, None), ups=0)
        check(f"J {how}: hasty or not", p.sick, how == "warp")
        KW.end_step(g)
        KW.settle(g)
        where = {"hand": names(g.hand).count("J card"),
                 "yard": len(g.graveyard), "warp": len(g.kw.warped)}
        check(f"J {how}: where it goes", where, {
            k: int(k == home) for k in where})
        if how == "blitz":
            check("J blitz draws", len(g.hand), 1)
        if how == "warp":
            KW.begin(g)
            check("J warp: castable again", names(g.hand), ["J card"])
    g, p, _ = later({"evoke": cost}, ("evoke", None), ups=0)
    check("J evoke is sacrificed", names(g.graveyard), ["J card"])
    g, p, _ = later({"squad": cost}, ("squad", 2), ups=0)
    check("J squad 2", board(g), ["J card"] * 3)
    g, p, _ = later({"offspring": cost}, ("offspring", None), ups=0)
    check("J offspring is a 1/1", sorted(g.power_of(q) for q in g.board),
          [1, 2])
    g, p, _ = later({"start your engines!": 1, "ascend": 1}, ups=0)
    for _ in range(3):
        KW.end_step(g)
        KW.begin(g)
        g.opponents[0].life -= 1
    check("J speed", (g.kw.speed, g.kw.blessed), (3, False))
    f = kw("Flasher", {"flash": 1})
    g = game(f, lands=2)
    g.hand = [f]
    check("J flash waits", KW.flash_held(g, f), True)
    g.hand.append(bear("Sorcery speed"))
    check("J flash, unless the mana is wanted", KW.flash_held(g, f), False)
    g.hand.pop()
    g.in_pod_phase = True
    KW.flash_in(g)
    g.in_pod_phase = False
    check("J flash: in at the end of the round", board(g), ["Flasher"])


    g, p, _ = later({"bestow": cost}, ("bestow", None), ups=0)
    c = kw("Nymph", {"bestow": {"gen": 4}}, 3, 1, cost={"gen": 2},
           flying=True)
    g = game(c, lands=4)
    host = on(g, bear("Host"))
    w = way(g, c)
    cast(g, c)
    aura = next(p for p in g.board if p.card.name == "Nymph")
    check("J bestow: +3/+1 and its flying on the host, no creature",
          (w[1][0], g.power_of(host), g.toughness_of(host),
           OPP.flying_of(g, host), OPP.is_creature_now(g, aura)),
          ("bestow", 5, 3, True, False))
    OPP.destroy(g, host, destroys=True)
    KW.settle(g)
    check("J bestow: a creature once the host is gone",
          (OPP.is_creature_now(g, aura), g.power_of(aura)), (True, 3))
    c = kw("Bot", {"living metal": 1}, 4, 4, types=("Artifact",))
    g = game(c)
    p = on(g, c)
    KW.precombat(g)
    now = OPP.is_creature_now(g, p)
    KW.cleanup(g)
    check("J living metal: on your turn alone",
          (now, OPP.is_creature_now(g, p)), (True, False))
    c = kw("Wonder", {"miracle": {"gen": 1}}, cost={"gen": 7})
    g = game(c, lands=1, library=[c])
    KW.phase_begins(g, "draw")
    g.draw(1)
    KW.phase_ends(g, "draw")
    check("J miracle", board(g), ["Wonder"])
    c = kw("Grave storm", {"gravestorm": 1}, types=("Sorcery",),
           cost={"gen": 1})
    g = game(c)
    FX.tokens(g, 2, 1, 1, "Goblin")
    for p in list(g.board):
        KW.die(g, p)
    FX.cast_free(g, c)
    check("J gravestorm: a copy for each", g.m["kw_copies"], 2)
    c = kw("Shield", {"absorb": 2})
    g = game(c)
    check("J absorb", OPP.attack_facts(g, on(g, c), 0,
                                       g.opponents[0]).tough, 4)


def n_rarer():
    """Awaken, prowl, amplify, champion, bloodrush, cipher, dredge, mutate,
    umbra armor."""
    KIN = EN.CREATURE_SUBTYPES
    KIN.update({"N card": ("Merfolk", "Rogue"), "Kin": ("Merfolk",),
                "Man": ("Human",), "Other": ("Elf",)})
    c = kw("N wake", {"awaken": (4, {"gen": 5})}, types=("Sorcery",))
    g = game(c, lands=5)
    cast(g, c)
    check("N awaken 4", max(p.counters for p in g.board), 4)
    g = game(c, lands=2)
    cast(g, c)
    check("N awaken unpaid", max(p.counters for p in g.board), 0)

    c = kw("N card", {"prowl": {"gen": 1}}, cost={"gen": 6})
    g = game(c, lands=2)
    check("N prowl, nothing connected", way(g, c), None)
    p = on(g, bear("Other"))
    g.combat_losses = [(g.opponents[0], 2, [p])]
    KW.hits(g, [p])
    check("N prowl, an Elf connected", way(g, c), None)
    p = on(g, bear("Kin"))
    g.combat_losses = [(g.opponents[0], 2, [p])]
    KW.hits(g, [p])
    check("N prowl, a Merfolk connected", way(g, c),
          ({"gen": 1}, ("prowl", None)))
    KW.begin(g)
    check("N prowl, the next turn", way(g, c), None)

    c = kw("N card", {"amplify": 2})
    g = game(c)
    g.hand = [bear("Kin"), bear("Other"), bear("Kin")]
    check("N amplify 2 by two in hand", on(g, c).counters, 4)

    c = kw("N card", {"champion": "kin:Merfolk"}, 5, 5)
    g = game(c)
    on(g, bear("Other"))
    on(g, c, sick=True)
    KW.settle(g)
    check("N champion with none to exile", (board(g), names(g.graveyard)),
          (["Other"], ["N card"]))
    g = game(c)
    on(g, bear("Kin"))
    p = on(g, c, sick=True)
    KW.settle(g)
    check("N champion exiles it", (board(g), names(g.graveyard)),
          (["N card"], []))
    KW.die(g, p)
    KW.settle(g)
    check("N champion gives it back", board(g), ["Kin"])

    c = kw("N card", {"bloodrush": ({"G": 1}, 3, 1)}, cost={"gen": 6})
    g = game(c, lands=1)
    p = on(g, bear())
    g.hand = [c]
    KW.attacked(g, [p])
    check("N bloodrush", (g.power_of(p), names(g.graveyard)), (5, ["N card"]))
    g = game(c, lands=6)
    p = on(g, bear())
    g.hand = [c]
    KW.attacked(g, [p])
    check("N bloodrush, or cast it after combat", names(g.hand), ["N card"])

    c = kw("N hack", {"cipher": 1}, types=("Sorcery",))
    g = game(c, lands=2)
    p = on(g, bear())
    q = on(g, bear("Small", 1, 1))
    cast(g, c)
    check("N cipher is exiled on the best body", (
        names(g.graveyard), [(x.name, y is p) for x, y in g.kw.cipher]),
        ([], [("N hack", True)]))
    said = []
    real, FX.copy_spell = FX.copy_spell, lambda g, x: said.append(x.name)
    try:
        for hitter in (q, p):
            g.combat_losses = [(g.opponents[0], 1, [hitter])]
            KW.hits(g, [hitter])
    finally:
        FX.copy_spell = real
    check("N cipher copies when that one connects", said, ["N hack"])

    c = kw("N card", {"dredge": 3})
    drawn = Card(name="Drawn", types=frozenset({"Sorcery"}),
                 cost={"gen": 9}, priority=0.1)
    for deep, want in ((40, (["N card"], 3)), (12, (["Drawn"], 1))):
        g = game(c, library=[bear(f"Deep {k}") for k in range(deep)])
        g.graveyard, g.hand = [c], [drawn]
        g.kw.held = 0
        KW.dredge(g)
        check(f"N dredge 3, a library of {deep}",
              (names(g.hand), len(g.graveyard)), want)

    c = kw("N card", {"mutate": {"gen": 1}}, 4, 4, cost={"gen": 5})
    KW.KEYWORDS["N card"]["trample"] = 1
    g = game(c, lands=1)
    on(g, bear("Man"))
    check("N mutate not onto a Human", way(g, c), None)
    host = on(g, bear("Kin"))
    cast(g, c)
    check("N mutate: one creature, the bigger size", (
        board(g), g.power_of(host), g.toughness_of(host),
        g.m["kw_mutate"]), (["Kin", "Man"], 4, 4, 1))
    KW.die(g, host)
    KW.settle(g)
    check("N mutate: both cards die", names(g.graveyard), ["Kin", "N card"])

    c = kw("N aura", {"umbra armor": 1}, types=("Enchantment",))
    g = game(c)
    p, aura = on(g, bear()), on(g, c)
    check("N umbra armor, not known to be on it", KW.regenerates(g, p), False)
    KW.wears(g, aura, p)
    check("N umbra armor dies instead, once", (
        KW.regenerates(g, p), board(g), KW.regenerates(g, p)),
        (True, ["Bear"], False))


def m_actions():
    def after(what, n=1, lands=0, setup=None, body=True, **k):
        g = game(lands=lands, **k)
        p = on(g, bear("Actor")) if body else None
        if setup:
            setup(g)
        done.add(what)
        AC.ACTIONS[what](g, p, n)
        if g.kw is not None:
            KW.sinks(g)
        return g, p
    done = set()
    for deck in ("karlov", "tivit", "house", "azusa", "rendmaw"):
        for what, key in (("investigate", "hand"), ("food", "life")):
            g = game(deck=deck, lands=2)
            KW.wake(g)
            life = g.your_life
            AC.ACTIONS[what](g)
            if deck in ("karlov", "rendmaw") or what == "food" \
                    and deck == "azusa":
                KW.sinks(g)
                got = len(g.hand) if key == "hand" else g.your_life - life
                check(f"M {what} in {deck}, cracked for two", got,
                      1 if key == "hand" else 3)
            else:
                pile = getattr(g, "tokens", None)
                n = pile[{"food": "Food"}.get(what, "Clue")] \
                    if isinstance(pile, dict) else getattr(
                        g, "clues", 0) or len(board(g))
                check(f"M {what} in {deck}: its own pile", n, 1)
    g, p = after("blood", lands=1, setup=lambda g: g.hand.append(
        bear("Chaff", 0, 0)))
    check("M blood: discard, draw", (names(g.graveyard), len(g.hand)),
          (["Chaff"], 1))
    g, p = after("maps", lands=1)
    check("M a map explores", (p.counters, g.m["kw_explore"]), (1, 1))
    g, p = after("incubate", 3, lands=2, body=False)
    check("M incubate 3 turned for two", [
        g.power_of(q) for q in g.board if not q.card.is_land], [3])
    dear = [Card(name="Dear", types=frozenset({"Sorcery"}),
                 cost={"gen": 9}), bear("Cheap")]
    g, p = after("scry", 2, library=dear[::-1])
    check("M scry 2 bottoms what it cannot cast",
          [c.name for c in g.library], ["Dear", "Cheap"])
    g, p = after("surveil", 2, library=dear[::-1])
    check("M surveil 2 bins it", (names(g.library), names(g.graveyard)),
          (["Cheap"], ["Dear"]))
    g, p = after("mill", 3)
    check("M mill 3", len(g.graveyard), 3)
    g, p = after("explore", library=[land("Found")])
    check("M explore a land", (names(g.hand), p.counters), (["Found"], 0))
    g, p = after("explore", library=[bear("Seen")])
    check("M explore a spell", (names(g.hand), p.counters), ([], 1))
    g, p = after("connive", 2, library=[bear("a"), land("b"), bear("c")])
    check("M connive 2", (len(g.graveyard), p.counters >= 1), (2, True))
    g, p = after("learn", setup=lambda g: g.hand.extend(
        [bear("x"), bear("y")]))
    check("M learn", (len(g.graveyard), len(g.hand)), (1, 2))

    def grown(g):
        g.board[0].counters = 2
        g.opponents[0].poison = 3
    g, p = after("proliferate", setup=grown)
    check("M proliferate", (p.counters, g.opponents[0].poison), (3, 4))
    g, p = after("bolster", 2, setup=lambda g: on(g, bear("Small", 1, 1)))
    check("M bolster the smallest", (p.counters, g.board[1].counters), (0, 2))
    g, p = after("support", 2, setup=lambda g: [
        on(g, bear(f"S{k}")) for k in range(3)])
    check("M support others", (p.counters, sum(
        q.counters for q in g.board)), (0, 2))
    g, p = after("amass", 2)
    AC.amass(g, None, 1)
    check("M amass 2, then 1: one Army", [
        g.power_of(q) for q in g.board if q.is_token], [3])
    g, p = after("populate", setup=lambda g: FX.tokens(g, 1, 3, 3, "Ox"))
    check("M populate", sum("Ox" in n for n in board(g)), 2)
    g, p = after("endure", 2)
    check("M endure 2", [g.power_of(q) for q in g.board if q.is_token], [2])
    g, p = after("earthbend", 2, deck="karlov", body=False)
    check("M earthbend 2", [(g.power_of(q), q.sick) for q in g.board],
          [(2, False)])
    g, p = after("manifest", library=[bear("Real", 5, 5)], body=False)
    check("M manifest", [(q.card.name, g.power_of(q)) for q in g.board],
          [(KW.FACE_DOWN, 2)])
    g, p = after("manifest", library=[bear("Real", 5, 5)], body=False,
                 lands=2)
    check("M manifest, turned up for its cost", board(g), ["Real"])
    g, p = after("dread", library=[bear("Real", 5, 5), dear[0]], body=False)
    check("M dread keeps the creature", (names(g.graveyard),
                                         board(g)), (["Dear"],
                                                     [KW.FACE_DOWN]))
    g, p = after("discover", 2, library=[bear("Hit"), dear[0]])
    check("M discover 2", board(g), ["Actor", "Hit"])
    g, p = after("monarch")
    check("M monarch", g.monarch, True)
    g, p = after("ring")
    for _ in range(3):
        AC.ring(g)
    f = OPP.attack_facts(g, p, 0, g.opponents[0])
    KW.attacked(g, [p])
    check("M the Ring: skulk, a loot", (f.skulk, len(g.graveyard)), (True, 1))
    lives = [o.life for o in g.opponents]
    g.combat_losses = [(g.opponents[0], 2, [p])]
    KW.hits(g, [p])
    check("M the Ring: three each", [a - o.life for a, o in zip(
        lives, g.opponents)], [3, 3, 3])
    g, p = after("venture")
    for _ in range(3):
        AC.venture(g)
    check("M a dungeon in four", (g.m["kw_dungeons"], len(g.hand)), (1, 1))
    g, p = after("role")
    g, p = after("initiative", library=[bear("Giant", 6, 6)] + [
        land("Forest")] * 9)
    check("M the initiative: a basic land first", names(g.hand), ["Forest"])
    foe = [o.life for o in g.opponents]
    for _ in range(3):
        KW.upkeep(g)
    check("M the initiative: Trap!, Forge, Throne", (
        sum(foe) - sum(o.life for o in g.opponents), p.counters,
        [g.power_of(q) for q in g.board if q.card.name == "Giant"]),
        (5, 2, [9]))
    OPP.crown_on_combat_damage(g, 1)
    KW.upkeep(g)
    check("M the initiative is lost in combat", g.kw.cellar, 0)
    g, p = after("role")
    check("M a Role", (g.power_of(p), g.toughness_of(p)), (3, 3))
    g, p = after("suspect")
    check("M suspect", (OPP.keyword_granted(g, p, "menace"),
                        KW.cant_block(g, p)), (True, True))
    check("M every action is here", sorted(set(AC.ACTIONS) - done),
          ["food", "investigate"])
    g = game()
    KW.wake(g)
    p = on(g, bear())
    g.kw.asleep.add(id(p))
    KW.begin(g)
    check("M exerted: it does not untap", (p.tapped, g.kw.asleep),
          (True, set()))


def k_covered():
    check("K every keyword played is tested here",
          sorted(set(KW.PLAYED) - TESTED), [])
    from edhmc.decks._keywords import KEYWORDS as real
    bad = []
    for eng, cards in KW.BY_ENGINE.items():
        src = re.sub(r"\s+#?\s*", " ", open(f"edhmc/{eng}.py").read())
        for card, ks in cards.items():
            if card == "*":
                continue
            if card not in real or card.split(" // ")[0] not in src:
                bad.append((eng, card))
            bad += [(eng, card, k) for k in ks if k not in real[card]]
    check("K BY_ENGINE is real", bad, [])


def l_none():
    # karlov until Splinter's Technique (sneak) went in, §0z401
    g = game(deck="rendmaw", library=build_pending("rendmaw")[0])
    check("L no keyword, no state", (g.kw, "power_of" in vars(g)),
          (None, False))


CASES = [a_engines, b_entering, c_triggers, d_casting, e_stack, f_attacking,
         g_vehicles, h_leaving, i_zones, j_turn, m_actions, n_rarer,
         k_covered, l_none]


def run():
    global passed, failed
    from edhmc.decks import _keywords
    keep = dict(_keywords.KEYWORDS)
    passed = failed = 0
    FAILED.clear()
    TESTED.clear()
    for case in CASES:
        try:
            case()
        except Exception:                 # a broken rule may leave no board
            if not QUIET:
                raise
            FAILED.append(case.__name__[0].upper())
            TESTED.update(KW.PLAYED)      # K cannot tell what it would have
    _keywords.KEYWORDS.clear()
    _keywords.KEYWORDS.update(keep)
    return set(FAILED)


def nothing(*a, **k):
    return None


# mutation -> (the cases that must fail, [(object, name, replacement)])
EXPECT = {
    "no trigger ever settles": ("CEHJN", [(KW, "settle", nothing)]),
    "the caster forgets how it cast": ("DEJN", [(KW, "chose", nothing)]),
    "infect and toxic are plain damage": (
        "F", [(KW, "poison", lambda g, o, t, dealt, scale=1.0: dealt)]),
    "a crewed Vehicle stays a creature": ("GJ", [(KW, "cleanup", nothing)]),
    "an engine's own keywords are played twice": (
        "L", [(KW, "BY_ENGINE", {})]),
    "nobody hears a permanent enter": (
        "ABCDHJN", [(KW.State, "entered", nothing)]),
    "flash is cast in the main phase": (
        "J", [(KW, "flash_held", lambda g, c: False)]),
    "split second is countered": (
        "E", [(KW, "split_second", lambda g, c: False)]),
    "evasion turns nobody away": (
        "F", [(KW, "evades", lambda g, p, d: frozenset())]),
    "no Clue is cracked": ("M", [(AC, "crack", nothing)]),
    "nothing is granted": ("JM", [(KW, "granted", lambda g, p, k: False)]),
    # (EN was written first; `on_cast` is also what reads how it was cast, so
    # D and J fall with it, as in "the caster forgets".)
    "no spell is encoded, awakened or bought back": ("DEJN", [
        (KW, "on_cast", nothing)]),
    "the initiative stays in its first room": (
        "M", [(AC, "undercity", nothing)]),
    "a mutation is a creature of its own": ("N", [
        (KW, "_mutated", nothing)]),
    "nobody dredges": ("N", [(KW, "dredge", nothing)]),
    "nothing regenerates": ("HN", [(KW, "regenerates", lambda g, p: False)]),
    "the leftover mana is left": ("DEGIM", [(KW, "sinks", nothing)]),
}


def mutate() -> int:
    global QUIET
    QUIET, bad = True, 0
    for name, (want, patches) in EXPECT.items():
        old = [(o, n, getattr(o, n)) for o, n, _f in patches]
        for o, n, f in patches:
            setattr(o, n, f)
        try:
            got = run()
        finally:
            for o, n, f in old:
                setattr(o, n, f)
        ok = got == set(want)
        bad += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  {name}: "
              f"{''.join(sorted(got))} (want {want})")
    print(f"\n{len(EXPECT) - bad} passed, {bad} failed")
    return 1 if bad else 0


def main() -> int:
    if MUTATE:
        return mutate()
    run()
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
