#!/usr/bin/env python3
"""The pod's creatures as bodies (item 24, change 1).

    python -m tests.test_pod_bodies
    python -m tests.test_pod_bodies --mutate   # 15 mutations, exact sets

Each opponent's creatures are bodies with a toughness and a mana value, for
the effects that ask about one, and each death is an event the engine's
`on_pod_creature_deaths` hook hears. Texts verified 2026-10-13: Immolating
Gyre ("X damage to each creature ... you don't control"), Massacre Wurm
("-2/-2" and "that player loses 2 life"), Culling Ritual ("mana value 2 or
less"), Promise of Loyalty ("sacrifices the rest"), Blood Artist ("this
creature or another creature dies"), Revel in Riches ("create a Treasure
token"), Volcanic Vision ("damage equal to that card's mana value to each
creature your opponents control").

CASES
  C  a count that falls by a path naming no body takes the newest: of three,
     at 2.7 the first two stay; at 1.0 the first
  D  `kill_pod_bodies` kills what its rule names, keeps the fraction, and
     tells the hook (opponent, n)
  E  Immolating Gyre at X=3 kills toughness 3 or less -- and the wipe gate
     expected the same survivors
  F  rendmaw's Massacre Wurm: toughness 2 or less die, and that player loses
     2 for each
  G  Culling Ritual kills mana value 2 or less
  H  Promise of Loyalty keeps the toughest, the count goes to 1
  I  an opponent's Wrath of God kills every body, each an event; its
     Farewell exiles them, which is no death
  K  tivit's Revel in Riches: a Treasure per death, doubled by Anointed
     Procession
  L  karlov's Blood Artist drains for an opponent's creature
  M  lorehold's Volcanic Vision returning a 4-drop kills toughness 4 or less
  N  shilgengar's Massacre Wurm: 2 per death, not twice that
  O  rendmaw resolves a sweeping permanent BEFORE it enters: Massacre Wurm
     cast from hand still drains for the deaths its own -2/-2 causes
  P  an edict for more than the board leaves 0, not a fraction (the count's
     own arithmetic)

  -- the deaths combat makes (§0z132) --
  Q  the pod's chump blockers die (pod_block_policy "always"): two blocked
     attackers, 5 and 3 power, kill the two weakest bodies
  R  deathtouch: a 1-power deathtouch attacker kills a toughness-4 blocker;
     the same attacker without it does not
  S  the cost-aware pod: at 40 life it takes an 8-power swing unblocked; at
     14 (floor 10) it chumps only the 5 and loses one body
  T  a goaded Bird chumps before the defender's own creatures, and dies
  U  Deathreap Ritual: your end step draws on a pod death; an opponent's end
     step draws on one and not without one (rate 0)
  V  Pygmy Kavu draws one per BLACK body
  W  pod_blocker_deaths=False: the same blocks as Q, no deaths

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  kill_pod_bodies never tells the hook           -> D, F, I, K, L, N, O, U
  every own sweeper kills every body             -> E, F, G, H, O
  bodies leave oldest-first                      -> C
  the wipe gate ignores bodies                   -> E
  an opponent's wrath zeroes without events      -> I
  Volcanic Vision's damage half is gone          -> M
  the entering source is not named               -> O
  an edict leaves the fraction                   -> P
  the pod's blockers never die                   -> Q, R, S, T
  deathtouch is never read                       -> R
  the pod always chumps (no cost-aware need)     -> S
  goaded Birds do not block first                -> T
  opponents' end steps are unheard               -> U
  a pod death is not a death at the table        -> U
  Pygmy Kavu counts every body, not black ones   -> V
"""
import random
import sys

import edhmc.engine as EN
import edhmc.rendmaw as RM_
import edhmc.karlov as K
import edhmc.lorehold as L
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.shilgengar as SH
import edhmc.tivit as T
from edhmc.decks import karlov_v2 as KM
from edhmc.decks import lorehold_v17 as LM
from edhmc.decks import rendmaw_v12 as RM
from edhmc.decks import shilgengar_v1 as SM
from edhmc.decks import tivit_v1 as TM
from edhmc.experiment import DEFAULT_CFG, POD_PRE_COMBAT
from tests import _pod as P
# The pre-flip pod, stated (§0z204): this file pins rules that live behind
# item 44's switches; the default pod's combat is pinned in
# test_attacker_deaths, test_you_block, test_rival_combat,
# test_pod_hold_back and test_predicted_bodies.
PRE_COMBAT_CFG = dict(DEFAULT_CFG, **POD_PRE_COMBAT)

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
B = OPP.PodBody


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def find(module, name):
    deck, cmd = module.build()
    pool = list(deck) + [cmd] + [v for v in vars(module).values()
                                 if isinstance(v, EN.Card)]
    return next(c for c in pool if c.name == name)


POOL = (B(1, 1), B(2, 3), B(3, 2), B(4, 4))


def stock(o, bodies, count=None):
    P.field(o, *bodies)
    if count is not None:
        o.creatures = count


def ready(g, creatures=(4, 0, 0), bodies=POOL):
    P.quiet(g)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.library = [EN.Card(name=f"L{i}", types=frozenset({"Creature"}))
                 for i in range(30)]
    g.turn = 6
    g.your_life = 40.0
    for o, n in zip(g.opponents, creatures):
        o.life = 40.0
        stock(o, bodies[:n])
    return g


def rgame(**cfg):
    deck, cmd = RM.build()
    return ready(RM_.Game(list(deck), cmd, dict(PRE_COMBAT_CFG, **cfg),
                         random.Random(1), seed_for_pod=1))


def put(g, card):
    g.board.append(EN.Permanent(card=card, sick=False, base_p=card.power,
                                base_t=card.toughness))


def instant(i):
    return EN.Card(name=f"I{i}", types=frozenset({"Instant"}))


def run_cases():
    global PASS, FAIL
    PASS, FAIL = [], []
    g = rgame()
    o = g.opponents[0]
    stock(o, POOL[:3], 2.7)
    two = list(OPP.pod_bodies(g, o))
    o.creatures = 1.0
    one = list(OPP.pod_bodies(g, o))
    check("C bodies follow the count, newest leave first",
          (two, one), (list(POOL[:2]), [POOL[0]]))

    seen = []
    g = rgame()
    g.on_pod_creature_deaths = lambda o, n: seen.append((o, n))
    o = g.opponents[0]
    o.creatures = 4.5
    n = OPP.kill_pod_bodies(g, o, lambda b: b.toughness <= 2)
    check("D the rule's bodies die, the fraction stays, the hook hears",
          (n, o.creatures, [b.toughness for b in o.bodies], seen),
          (2, 2.5, [3, 4], [(o, 2)]))

    gyre = find(LM, "Immolating Gyre")
    g = rgame()
    g.graveyard = [instant(i) for i in range(3)]
    o = g.opponents[0]                       # 4 bodies: t 1, 2, 3, 4
    expect = OPP.pod_left_for_gate(g, gyre, o)
    OPP.resolve_own_wipe(g, spare_own=True, card=gyre)
    check("E Gyre X=3 kills toughness 3 or less; the gate agreed",
          ([b.toughness for b in o.bodies], o.creatures, expect),
          ([4], 1.0, 1.0))

    wurm = find(RM, "Massacre Wurm")
    g = rgame()
    put(g, wurm)
    o = g.opponents[0]
    OPP.resolve_own_wipe(g, spare_own=True, card=wurm)
    check("F rendmaw Massacre Wurm: t<=2 die, 2 life each",
          ([b.toughness for b in o.bodies], o.life), ([3, 4], 36.0))

    culling = find(RM, "Culling Ritual")
    g = rgame()
    o = g.opponents[0]                       # mv 1, 3, 2, 4
    OPP.resolve_own_wipe(g, spare_own=True, card=culling)
    check("G Culling Ritual kills mana value 2 or less",
          [b.mv for b in o.bodies], [3, 4])

    promise = find(LM, "Promise of Loyalty")
    g = rgame()
    o = g.opponents[0]
    OPP.resolve_own_wipe(g, spare_own=True, card=promise)
    check("H Promise keeps the toughest",
          ([b.toughness for b in o.bodies], o.creatures), ([4], 1.0))

    got = []
    for name in ("Wrath of God", "Farewell"):
        seen = []
        g = rgame()
        g.on_pod_creature_deaths = lambda o, n: seen.append(n)
        for o in g.opponents:
            stock(o, POOL[:3])
        PD.sweep(g, g.opponents[0], P.CARD[name].data,
                 [0.99] * OPP.N_SLOTS, name)
        got.append((seen, [o.creatures for o in g.opponents],
                    [len(o.bodies) for o in g.opponents]))
    check("I a pod wrath: every body an event; exile is no death", got,
          [([3, 3, 3], [0.0] * 3, [0] * 3), ([], [0.0] * 3, [0] * 3)])

    revel = find(TM, "Revel in Riches")
    proc = find(TM, "Anointed Procession")
    deck, cmd = TM.build()
    g = ready(T.TivitGame(list(deck), cmd, dict(PRE_COMBAT_CFG), 1))
    put(g, revel)
    put(g, proc)
    t0 = g.tokens["Treasure"]
    OPP.kill_pod_bodies(g, g.opponents[0], lambda b: b.toughness <= 2)
    check("K Revel: a Treasure per death, doubled",
          (g.tokens["Treasure"] - t0, g.m["revel_treasures"]), (4, 4))

    deck, cmd = KM.build()
    g = ready(K.KarlovGame(list(deck), cmd, dict(PRE_COMBAT_CFG), 1))
    put(g, find(KM, "Blood Artist"))
    OPP.kill_pod_bodies(g, g.opponents[0], lambda b: b.toughness == 1)
    check("L karlov Blood Artist drains for a pod death",
          (g.m["artist_pod_drains"], g.your_life > 40.0), (1, True))

    deck, cmd = LM.build()
    g = ready(L.LoreholdGame(list(deck), cmd, dict(PRE_COMBAT_CFG), 1))
    four = EN.Card(name="Four", types=frozenset({"Sorcery"}), cost={"gen": 4})
    g.graveyard = [four]
    L.volcanic_vision(g)
    check("M Volcanic Vision on a 4-drop kills toughness 4 or less",
          (g.opponents[0].bodies, g.m["vision_pod_killed"]), ([], 4))

    deck, cmd = SM.build()
    g = ready(SH.ShilgengarGame(list(deck), cmd, dict(PRE_COMBAT_CFG), 1))
    swurm = find(SM, "Massacre Wurm")
    g.resolve(swurm)
    o = g.opponents[0]
    check("N shilgengar Wurm: 2 life per death, once",
          ([b.toughness for b in o.bodies], o.life, g.m["wurm_drains"]),
          ([3, 4], 36.0, 2))

    g = rgame()
    o = g.opponents[0]
    RM_.resolve_wipe_spell(g, wurm)           # the Wurm is NOT on g.board
    check("O a Wurm cast from hand drains for its own -2/-2",
          ([b.toughness for b in o.bodies], o.life), ([3, 4], 36.0))

    g = rgame()
    o = g.opponents[0]
    o.creatures = 2.6
    OPP.kill_pod_count(g, o, 4)
    check("P an edict past the board leaves 0", o.creatures, 0.0)

    def solo(g, life=40.0, creatures=4, bodies=POOL):
        P.out(g, 1, 2)
        o = g.opponents[0]
        o.life = life
        stock(o, bodies[:creatures])
        return o

    def attacker(power, name=None):
        c = EN.Card(name=name or f"A{power}", types=frozenset({"Creature"}),
                    power=power, toughness=power)
        return EN.Permanent(card=c, sick=False, base_p=power, base_t=power)

    g = rgame(pod_block_policy="always")
    o = solo(g)
    dealt = OPP.combat_damage(g, [attacker(5), attacker(3)])
    check("Q chump blockers die: the two weakest bodies",
          (dealt, [b.toughness for b in o.bodies], o.creatures,
           g.m["pod_blockers_killed"]),
          (0.0, [3, 4], 2.0, 2))

    tough = (B(4, 1), B(5, 1), B(6, 1), B(6, 2))
    g = rgame(pod_block_policy="always")
    o = solo(g, creatures=2, bodies=tough)
    OPP.combat_damage(g, [attacker(1, "Grave Titan")])
    with_dt = [b.toughness for b in o.bodies]
    g = rgame(pod_block_policy="always")
    o = solo(g, creatures=2, bodies=tough)
    OPP.combat_damage(g, [attacker(1)])
    check("R deathtouch kills a toughness-4 blocker; a 1/1 does not",
          (with_dt, [b.toughness for b in o.bodies]), ([5], [4, 5]))

    g = rgame()
    o = solo(g)
    at40 = OPP.combat_damage(g, [attacker(5), attacker(3)])
    left40 = len(OPP.pod_bodies(g, o))
    g = rgame()
    o = solo(g, life=14.0)
    OPP.combat_damage(g, [attacker(5), attacker(3)])
    check("S cost-aware: unblocked at 40; at 14 only the 5 is chumped",
          (at40, left40, 14.0 - o.life, [b.toughness for b in o.bodies]),
          (8.0, 4, 3.0, [2, 3, 4]))

    g = rgame(pod_block_policy="always")
    o = solo(g)
    o.goaded_birds = 2.0
    OPP.combat_damage(g, [attacker(5), attacker(3)])
    check("T goaded Birds chump first, and die",
          (o.goaded_birds, len(OPP.pod_bodies(g, o)), g.m["pod_birds_killed"]),
          (0.0, 4, 2))

    reap = find(RM, "Deathreap Ritual")
    g = rgame(opp_death_rate=0.0)
    put(g, reap)
    o = g.opponents[0]
    g.deaths_mark = g.table_deaths
    OPP.kill_pod_bodies(g, o, lambda b: b.toughness == 1)
    RM_.deathreap_end_step(g)                  # yours: a pod body died
    mine = g.m["deathreap_draws"]
    g.pod_end_step(1)                         # nothing died since
    quiet = g.m["deathreap_draws"]
    OPP.kill_pod_bodies(g, o, lambda b: b.toughness == 2)
    g.pod_end_step(2)
    theirs = g.m["deathreap_draws"]
    check("U Deathreap at your end step and theirs, on a pod death",
          (mine, quiet, theirs), (1, 1, 2))

    kavu = find(RM, "Pygmy Kavu")
    blacks = (B(1, 1, True), B(2, 3, False), B(3, 2, True), B(4, 4, False))
    g = rgame()
    solo(g, bodies=blacks)
    EN.run_etb(g, EN.Permanent(card=kavu, sick=True))
    check("V Pygmy Kavu: one card per black body", g.m["kavu_draws"], 2)

    g = rgame(pod_block_policy="always", pod_blocker_deaths=False)
    o = solo(g)
    dealt = OPP.combat_damage(g, [attacker(5), attacker(3)])
    check("W pod_blocker_deaths=False: the same blocks, no deaths",
          (dealt, len(OPP.pod_bodies(g, o))), (0.0, 4))

    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The pod's creatures as bodies (item 24, change 1)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_kill = OPP.kill_pod_bodies
    real_vision = L.volcanic_vision

    def silent_kill(g, o, dies=None, **kw):
        hook = getattr(g, "on_pod_creature_deaths", None)
        g.on_pod_creature_deaths = None
        try:
            return real_kill(g, o, dies, **kw)
        finally:
            if hook is not None:
                g.on_pod_creature_deaths = hook
            else:
                del g.on_pod_creature_deaths

    def oldest_first(g, o):
        n = int(o.creatures + 1e-9)
        del o.bodies[:max(0, len(o.bodies) - n)]
        del o.body_tapped[n:]
        return o.bodies

    def gate_blind(g, card, o):
        return 0.0

    def zero_board(g, o, a, r, name, spell=True):
        for x in g.opponents:
            x.bodies, x.body_tapped, x.creatures = [], [], 0.0

    real_count = OPP.kill_pod_count

    def edict_fraction(g, o, n, biggest=True):
        keep = o.creatures
        killed = real_count(g, o, n, biggest)
        o.creatures = max(0.0, keep - killed)
        return killed

    def vision_no_damage(g):
        kill = OPP.kill_pod_bodies
        OPP.kill_pod_bodies = lambda *a, **k: 0
        try:
            real_vision(g)
        finally:
            OPP.kill_pod_bodies = kill

    real_blockers = OPP.pod_blocker_deaths
    real_pod_deaths = RM_.Game.on_pod_creature_deaths

    def birdless(g, o, blocked):
        birds = o.goaded_birds
        o.goaded_birds = 0.0
        try:
            return real_blockers(g, o, blocked)
        finally:
            o.goaded_birds = birds

    def uncounted(self, o, n):
        real_pod_deaths(self, o, n)
        self.table_deaths -= n

    def every_kavu(g):
        n = sum(len(OPP.pod_bodies(g, o)) for o in OPP.living(g))
        before = g.m["cards_drawn"]
        g.draw(n)
        g.m["kavu_draws"] += g.m["cards_drawn"] - before
        return n

    muts = {
        "kill_pod_bodies never tells the hook":
            ({"D", "F", "I", "K", "L", "N", "O", "U"}, OPP, "kill_pod_bodies",
             silent_kill),
        "every own sweeper kills every body":
            ({"E", "F", "G", "H", "O"}, OPP, "own_wipe_body_rule",
             lambda g, card: None),
        "bodies leave oldest-first":
            ({"C"}, OPP, "pod_bodies", oldest_first),
        "the wipe gate ignores bodies":
            ({"E"}, OPP, "pod_left_for_gate", gate_blind),
        "an opponent's wrath zeroes without events":
            ({"I"}, PD, "sweep", zero_board),
        "Volcanic Vision's damage half is gone":
            ({"M"}, L, "volcanic_vision", vision_no_damage),
        "the entering source is not named":
            ({"O"}, RM_, "resolve_wipe_spell",
             lambda g, card: OPP.resolve_own_wipe(
                 g, spare_own="onesided" in card.tags, card=card)),
        "an edict leaves the fraction":
            ({"P"}, OPP, "kill_pod_count", edict_fraction),
        "the pod's blockers never die":
            ({"Q", "R", "S", "T"}, OPP, "pod_blocker_deaths",
             lambda g, o, blocked: 0),
        "deathtouch is never read":
            ({"R"}, OPP, "deathtouch_of", lambda g, p: False),
        "the pod always chumps":
            ({"S"}, OPP, "chump_need", lambda *a: None),
        "goaded Birds do not block first":
            ({"T"}, OPP, "pod_blocker_deaths", birdless),
        "opponents' end steps are unheard":
            ({"U"}, RM_.Game, "pod_end_step", lambda self, i: None),
        "a pod death is not a death at the table":
            ({"U"}, RM_.Game, "on_pod_creature_deaths", uncounted),
        "Pygmy Kavu counts every body":
            ({"V"}, EN, "pygmy_kavu", every_kavu),
    }
    bad = 0
    for label, (want, mod, name, fn) in muts.items():
        print(f"-- {label}")
        orig = getattr(mod, name)
        setattr(mod, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(mod, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
