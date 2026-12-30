#!/usr/bin/env python3
"""§0z400: the lines of karlov's cards the text audit found unplayed, each on
a game state built by hand.

    python -m tests.test_text_karlov
    python -m tests.test_text_karlov --mutate   # 8 mutations, exact sets

CASES
  K1 Kalitas exiles a nontoken creature of the pod's: a Zombie, no Blood Artist
  K2 NEIGHBOUR: a token dies under Kalitas: no Zombie, Blood Artist drains
  K3 Kalitas eats a Zombie token when Blood Artist hears it: two counters
  D1 Dawn of Hope with one land: nothing tapped, no card; with two, a card
  V1 Vizkopa's drain is over on the pod's turns
  S1 Sorin's +1: +1/+0 and lifelink, on the pod's turn too, not next turn
  S2 Sorin's -2 with nothing to attack: a 2/2 flying Vampire
  S3 Sorin's -6 at loyalty 6: the emblem, and an opponent sacrifices
  J1 a blocker with the Jitte puts two counters on it
  J2 the equipped attacker dies as it deals damage: the counters still come
  J3 +2/+2 when it is what kills
  W1 Well of Lost Dreams pays X = the life gained
  W2 ... never the mana of a castable spell
  F1 Fountain of Renewal: {3}, a card, with no spell in hand
  A1 Austere Command takes the pod's artifacts when that is worth most
  G1 Farewell exiles all graveyards
  T1 Toxic Deluge shrinks your survivors until the turn ends
  R1 Aetherflux Reservoir fires as often as the life allows
  R2 its count of the pod-turn spells starts again each opponent's upkeep
  O1 a commander cast with Opal Palace enters with a counter
  Z1 Shizo's fear: no black blocker, the commander cannot be blocked
  C1 Syr Konrad hears a card the pod makes you bin, and Tenacity's return

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  kalitas_text False                         -> K1
  kalitas_sac False                          -> K3
  Sorin's +1 reaches nobody (patched)        -> S1
  the Jitte is never charged (patched)       -> J1, J2
  well_x_max 2                               -> W1
  fountain_sac False                         -> F1
  Austere always takes the creatures (patched) -> A1
  konrad_text False                          -> C1
"""
import sys

import edhmc.engine as EN
import edhmc.karlov as K
import edhmc.opponents as OPP
from edhmc.decks import karlov_v2 as KM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, CMD = KM.build()
POOL = {c.name: c for c in list(DECK) + [v for v in vars(KM).values()
                                         if isinstance(v, EN.Card)]}
SMALL, BIG = "Vampire Socialite", "Fandaniel, Telophoroi Ascian"


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def filler(i):
    return EN.Card(name=f"Filler{i}", types=frozenset({"Sorcery"}),
                   cost={"gen": 3})


def game(*names, lands=(), life=30.0):
    g = P.quiet(K.KarlovGame(list(DECK), CMD,
                             dict(DEFAULT_CFG, turns=20, **CFG), 7))
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.library = [filler(i) for i in range(30)]
    g.turn, g.my_turn, g.your_life = 6, True, life
    for o in g.opponents:
        o.life = 40.0
    for n in list(names) + list(lands):
        c = CMD if n == CMD.name else POOL[n]
        if n == CMD.name:
            g.commander_cast = True
        g.board.append(EN.Permanent(card=c, sick=False))
    return g


def perm(g, name):
    return next((p for p in g.board if p.card.name == name), None)


def named(g, name):
    return sum(p.card.name == name for p in g.board)


def untapped(g):
    return sum(p.card.is_land and not p.tapped for p in g.board)


def token(g, name, p=2, t=2):
    g.board.append(EN.Permanent(card=EN.Card(
        name=name, types=frozenset({"Creature"}), power=p, toughness=t),
        is_token=True, sick=False))
    return g.board[-1]


def total_life(g):
    return sum(o.life for o in g.opponents)


def run_cases():
    PASS.clear()
    FAIL.clear()

    g = game("Kalitas, Traitor of Ghet", "Blood Artist")
    o = g.opponents[0]
    P.field(o, SMALL)
    life = total_life(g)
    OPP.kill_pod_bodies(g, o)
    check("K1 a Zombie, and the creature never died",
          (named(g, "Zombie token"), total_life(g) - life,
           len(o.deck.graveyard)), (1, 0, 0))

    g = game("Kalitas, Traitor of Ghet", "Blood Artist")
    o = g.opponents[0]
    P.field(o, P.body(1))
    OPP.kill_pod_bodies(g, o)
    check("K2 a token gives no Zombie", (named(g, "Zombie token"),
          g.m["artist_pod_drains"]), (0, 1))

    g = game("Kalitas, Traitor of Ghet", "Blood Artist",
             lands=("Swamp",) * 3)
    token(g, "Zombie token")
    K.kalitas_step(g)
    k = perm(g, "Kalitas, Traitor of Ghet")
    check("K3 the Zombie is eaten for two counters",
          (k.counters, named(g, "Zombie token")), (2, 0))

    g = game("Dawn of Hope", lands=("Plains",))
    K.gain_life(g, 1)
    first = (len(g.hand), untapped(g))
    g = game("Dawn of Hope", lands=("Plains", "Plains"))
    K.gain_life(g, 1)
    check("D1 all {2} or nothing", (first, len(g.hand)), ((0, 1), 1))

    g = game("Vizkopa Guildmage")
    g.vizkopa_drains = (g.turn, 1)
    g.in_pod_phase = True
    check("V1 'this turn' was yours", K.vizkopa_drains(g), 0)

    g = game("Sorin, Solemn Visitor", "Blood Artist")
    K.walker_step(g, late=True)
    a = perm(g, "Blood Artist")
    mine = (g.power_of(a), OPP.lifelink_of(g, a))
    g.in_pod_phase = True
    theirs = (g.power_of(a), OPP.lifelink_of(g, a))
    g.in_pod_phase = False
    g.turn += 1
    check("S1 the +1 lasts until your next turn",
          (mine, theirs, (g.power_of(a), OPP.lifelink_of(g, a))),
          ((1, True), (1, True), (0, False)))

    g = game("Sorin, Solemn Visitor")
    K.walker_step(g, late=True)       # the owner's policy, §0z153: never
    kept = perm(g, "Sorin, Solemn Visitor").counters
    g = game("Sorin, Solemn Visitor")
    g.cfg["sorin_minus"] = True
    K.walker_step(g, late=True)
    v = perm(g, "Vampire token")
    check("S2 the -2 makes a flying Vampire",
          (v is not None and v.card.flying,
           perm(g, "Sorin, Solemn Visitor").counters, kept), (True, 2, 5))

    g = game("Sorin, Solemn Visitor")
    g.cfg["sorin_minus"] = True
    perm(g, "Sorin, Solemn Visitor").counters = 6
    K.walker_step(g, late=True)
    o = g.opponents[0]
    P.field(o, BIG, SMALL)
    g.pod_upkeep(0)
    check("S3 the emblem takes their choice each upkeep",
          (g.sorin_emblem, perm(g, "Sorin, Solemn Visitor"),
           [b.card.name for b in o.bodies]), (True, None, [BIG]))

    g = game("Umezawa's Jitte", "Blood Artist")
    a = perm(g, "Blood Artist")
    wear(g, "Umezawa's Jitte", a)
    g.blockers_dealt([a])
    check("J1 blocking charges it", g.jitte_counters, 2)

    g = game("Umezawa's Jitte", "Blood Artist")
    a = perm(g, "Blood Artist")
    wear(g, "Umezawa's Jitte", a)
    g.jitte_struck = a
    g.board.remove(a)
    life = g.m["jitte_life_events"]
    K.jitte_combat(g, [a])
    check("J2 the dead attacker's counters come all the same",
          g.m["jitte_life_events"] - life, 2)

    g = game("Umezawa's Jitte", "Serra Ascendant")
    a = perm(g, "Serra Ascendant")
    wear(g, "Umezawa's Jitte", a)
    g.jitte_counters = 2
    for o in g.opponents[1:]:
        o.alive = False
    g.opponents[0].life = 10.0
    before = g.power_of(a)
    K.jitte_pump(g, [a])
    check("J3 pumped to lethal", (before, g.power_of(a), g.jitte_counters),
          (6, 10, 0))

    g = game("Well of Lost Dreams", lands=("Plains",) * 6)
    K.gain_life(g, 4)
    check("W1 X is the life gained", len(g.hand), 4)

    g = game("Well of Lost Dreams", lands=("Plains",) * 4)
    g.hand = [filler(99)]
    K.gain_life(g, 4)
    check("W2 the castable spell keeps its mana",
          (len(g.hand) - 1, untapped(g)), (1, 3))

    g = game("Fountain of Renewal", lands=("Plains",) * 3)
    K.fountain_step(g)
    check("F1 the Fountain is a card",
          (len(g.hand), named(g, "Fountain of Renewal")), (1, 0))

    g = game()
    o = g.opponents[0]
    P.perms(o, "Sol Ring", "Mind Stone")
    K.austere_command(g, POOL["Austere Command"])
    check("A1 the pod's artifacts go", len(o.perms), 0)

    g = game()
    o = g.opponents[0]
    o.deck.graveyard = [P.CARD[BIG]]
    K.farewell_graveyards(g)
    check("G1 their graveyard is exiled", len(o.deck.graveyard), 0)

    g = game(CMD.name)
    g.karlov_counters = 6
    k = perm(g, CMD.name)
    there = list(g.board)
    late = EN.Permanent(card=EN.Card(name="Zombie token", types=frozenset(
        {"Creature"}), power=2, toughness=2), sick=True, is_token=True)
    g.board.append(late)
    K.deluge_minus(g, 3, there)
    mine = (g.power_of(k), g.toughness_of(k), g.toughness_of(late))
    g.in_pod_phase = True
    check("T1 -X/-X until the turn ends, not for what comes later",
          (mine, g.toughness_of(k)), ((5, 5, 2), 8))

    g = game("Aetherflux Reservoir", life=120.0)
    for o in g.opponents:
        o.life = 200.0
    life = total_life(g)
    K.aetherflux_fire(g)
    check("R1 two shots from 120, down to the floor (§0z410)", (life - total_life(g), g.your_life),
          (100.0, 20.0))

    g = game("Aetherflux Reservoir")
    g.pod_spells = 3
    g.pod_upkeep(1)
    check("R2 a new turn, a new count", g.pod_spells, 0)

    g = game(lands=("Opal Palace", "Plains", "Swamp"))
    g.commander_cast = False
    g.cfg["opponents"] = False
    K.main_phase(g)
    c = perm(g, CMD.name)
    check("O1 Karlov enters with a counter",
          None if c is None else c.counters, 1)

    g = game(CMD.name, lands=("Shizo, Death's Storehouse", "Swamp"))
    k = perm(g, CMD.name)
    P.field(g.opponents[0], P.body(3, 3))
    P.field(g.opponents[1], P.body(3, 3))
    P.field(g.opponents[2], P.body(3, 3))
    K.shizo_fear(g, [k])
    check("Z1 fear gets him through",
          id(k) in OPP.unblockable_ids(g), True)

    g = game("Syr Konrad, the Grim")
    g.card_binned(POOL["Blood Artist"])
    one = g.m["konrad_card_triggers"]
    g = game("Syr Konrad, the Grim", "Enduring Tenacity")
    OPP.destroy(g, perm(g, "Enduring Tenacity"))
    check("C1 Konrad hears both", (one, g.m["konrad_card_triggers"]), (1, 1))
    return set(FAIL)


def wear(g, name, host):
    K.jitte_holder(g)
    K.AT.attach(g, perm(g, name), host)




MUTS = [
    ("kalitas_text False", {"K1"}, [], {"kalitas_text": False}),
    ("kalitas_sac False", {"K3"}, [], {"kalitas_sac": False}),
    ("Sorin's +1 reaches nobody", {"S1"},
     [(K, "sorin_buffed", lambda g, p: False)], {}),
    ("the Jitte is never charged", {"J1", "J2"},
     [(K, "jitte_charge", lambda g: None)], {}),
    ("well_x_max 2", {"W1"}, [], {"well_x_max": 2}),
    ("fountain_sac False", {"F1"}, [], {"fountain_sac": False}),
    ("Austere keeps the creatures", {"A1"},
     [(K, "austere_modes", lambda g: ("low", "high"))], {}),
    ("konrad_text False", {"C1"}, [], {"konrad_text": False}),
]


def main() -> int:
    if not MUTATE:
        print("§0z400: karlov's card text\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for label, want, patches, cfg in MUTS:
        print(f"-- {label}")
        saved = [(o, n, getattr(o, n)) for o, n, _v in patches]
        CFG.clear()
        CFG.update(cfg)
        for o, n, v in patches:
            setattr(o, n, v)
        try:
            broke = run_cases()
        finally:
            CFG.clear()
            for o, n, v in saved:
                setattr(o, n, v)
        bad += broke != want
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(MUTS)} mutations, {len(MUTS) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
