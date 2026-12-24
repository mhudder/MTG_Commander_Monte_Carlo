#!/usr/bin/env python3
"""Your answers at the pod's creatures and permanents (item 24, change 2;
`pod_threats`).

    python -m tests.test_pod_threats
    python -m tests.test_pod_threats --mutate   # 7 mutations, exact sets

Your spot answers' reach is DERIVED from the census clause
(`edhmc/decks/_removal.py`, generated from Scryfall). Texts as the census
quotes them: Swords to Plowshares ("exile target creature"), Beast Within
("destroy target permanent"), Despark ("target permanent with mana value 4
or greater"), Nameless Inversion ("target creature gets +3/-3"), Terastodon
("up to three target noncreature permanents"), Angel of the Ruins ("up to
two target artifacts and/or enchantments"), Massacre Wurm ("-2/-2"), Ondu
Inversion ("destroy all nonland permanents"), Coercive Portal ("destroy
all nonland permanents").

CASES (their boards set by hand, any permanent a target)
  E  `answer_reach` reads the census clauses -- types, "up to", mana value
     and +X/-N conditions -- and raises on a clause naming no type
  F  the pilot aims at an engine before a dearer permanent, the dearest of
     the engines, then the higher bracket; a creature answer passes over
     artifacts
  G  a spell that resolves through `countered` answers (Beast Within); a
     countered one does not
  H  the hold: Swords waits while no creature is out and fires when one is;
     a creature that answers is never held; threat_hold=False and OFF never
     hold
  I  your sweepers: Damnation takes creatures only, Massacre Wurm toughness
     2 or less, Ondu Inversion everything
  J  OFF: `countered` answers nothing
  K  tivit's Coercive Portal (carnage) takes noncreature permanents too
  L  rendmaw's main phase holds Beast Within with nothing out and casts it
     at a permanent once one is out (the end-to-end hold and answer)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the pilot reads no permanent as an engine         -> F
  answer_reach ignores conditions (mv, toughness)   -> E
  countered no longer answers                       -> G, L
  never hold                                        -> H, L
  every sweeper takes every permanent               -> I
  the Portal takes creatures only                   -> K
  the hold ignores what is out (always holds)       -> H, L
"""
import random
import sys

import edhmc.engine as EN
import edhmc.rendmaw as RM_
import edhmc.opponents as OPP
import edhmc.pod_permanents as PP
import edhmc.tivit as T
from edhmc.decks import rendmaw_v12 as RM
from edhmc.decks import tivit_v1 as TM
from edhmc.decks import karlov_v2 as KM
from edhmc.decks import lorehold_v17 as LM
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
# Their noncreature permanents on, any of them a target; no decks, so their
# boards are what a case puts there (a creature target needs the decks).
TABLE = dict(pod_real_decks=False, pod_mana=True, pod_permanents=True,
             answer_permanents="all", pod_answer_mana=False)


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


def perm(mv=2, role="other", letter="A"):
    return PP.PodPerm((letter, mv, role, 1, 0, False))


def creature(o, toughness=3):
    o.bodies.append(OPP.PodBody(toughness, 3))
    o.body_tapped.append(False)
    o.creatures += 1.0


def out(o):
    """(the toughness of each creature, how many other permanents)."""
    return sorted(b.toughness for b in o.bodies), len(o.perms)


def ready(g):
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.library = [EN.Card(name=f"L{i}", types=frozenset({"Creature"}))
                 for i in range(30)]
    g.turn = 6
    g.your_life = 40.0
    for o in g.opponents:
        o.life, o.creatures, o.alive, o.counters_left = 40.0, 0.0, True, 0
        o.perms, o.bodies, o.body_tapped = [], [], []
    return g


def rgame(**cfg):
    deck, cmd = RM.build()
    return ready(RM_.Game(list(deck), cmd,
                         dict(DEFAULT_CFG, **{**TABLE, "pod_threats": True,
                                              **cfg}),
                         random.Random(1), seed_for_pod=1))


def tgame(**cfg):
    deck, cmd = TM.build()
    return ready(T.TivitGame(list(deck), cmd,
                             dict(DEFAULT_CFG, **{**TABLE,
                                                  "pod_threats": True,
                                                  **cfg}),
                             1))


def land(name):
    return EN.Permanent(card=find(RM, name), sick=False)


def run_cases():
    global PASS, FAIL
    PASS, FAIL = [], []

    R = OPP.answer_reach
    try:
        R("you gain 3 life and target player draws a card.")
        raised = False
    except ValueError:
        raised = True
    check("E answer_reach: types, up to, conditions; raises on no type",
          (sorted(R("exile target creature.").types),
           R("exile target permanent with mana value 4 or greater.").min_mv,
           R("target creature gets +3/-3 and loses all creature types "
             "until end of turn.").max_toughness,
           sorted(R("when this creature enters, you may destroy up to three "
                    "target noncreature permanents.").types),
           R("when this creature enters, you may destroy up to three "
             "target noncreature permanents.").n,
           R("exile up to two target artifacts and/or enchantments.").n,
           raised),
          (["Creature"], 4, 3, ["Artifact", "Enchantment", "Planeswalker"], 3,
           2, True))

    g = rgame(pod_real_decks=True)
    o0, o1, o2 = g.opponents
    o0.bracket, o1.bracket, o2.bracket = 2, 2, 3
    o0.perms = [perm(mv=2, role="draw")]
    o1.perms = [perm(mv=4, role="draw")]
    o2.perms = [perm(mv=9)]
    creature(o2)
    beast = OPP.ANSWERS["Beast Within"]
    t_bw = OPP.answer_target(g, beast)
    first = (g.opponents.index(t_bw[0]), t_bw[1].mv)
    o2.perms.append(perm(mv=4, role="draw"))
    t_tie = OPP.answer_target(g, beast)
    t_sw = OPP.answer_target(g, OPP.ANSWERS["Swords to Plowshares"])
    check("F aim: an engine, the dearest, the bracket; reach decides",
          (first, (g.opponents.index(t_tie[0]), t_tie[1].mv),
           (g.opponents.index(t_sw[0]), t_sw[1] is o2.bodies[0])),
          ((1, 4), (2, 4), (2, True)))

    bw = find(RM, "Beast Within")
    g = rgame()
    o = g.opponents[2]
    o.perms = [perm()]
    got = OPP.countered(g, bw, 0)
    g2 = rgame()
    o2 = g2.opponents[2]
    o2.perms = [perm()]
    for opp in g2.opponents:
        opp.counters_left = 5
    g2.counter_rolls = [[[0.0] * 3 for _ in range(OPP.N_COUNTER_SLOTS)]
                        for _ in range(40)]
    hard = EN.Card(name=bw.name, types=bw.types, cost=bw.cost, threat=9.0)
    got2 = OPP.countered(g2, hard, 0)
    check("G a resolving answer removes it; a countered one does not",
          (got, len(o.perms), got2, len(o2.perms)), (False, 0, True, 1))

    sw = find(KM, "Swords to Plowshares")
    angel = EN.Card(name="Angel of Despair", types=frozenset({"Creature"}))
    g = rgame(pod_real_decks=True)
    o = g.opponents[0]
    o.perms = [perm()]
    held_none = OPP.hold_answer(g, sw)
    held_angel = OPP.hold_answer(g, angel)
    creature(o)
    held_out = OPP.hold_answer(g, sw)
    naive = OPP.hold_answer(rgame(threat_hold=False), sw)
    off_hold = OPP.hold_answer(rgame(pod_threats=False), sw)
    check("H hold while nothing it hits is out; bodies, naive, OFF never",
          (held_none, held_angel, held_out, naive, off_hold),
          (True, False, False, False, False))

    damnation = find(KM, "Damnation")
    wurm = find(RM, "Massacre Wurm")
    ondu = find(LM, "Ondu Inversion")
    def board(o):
        creature(o, 2)
        creature(o, 5)
        o.perms = [perm(letter="E")]
    out_ = []
    for card in (damnation, wurm, ondu):
        g = rgame()
        o = g.opponents[0]
        board(o)
        OPP.resolve_own_wipe(g, spare_own=True, card=card)
        out_.append(out(o))
    check("I Damnation creatures, Massacre Wurm t<=2, Ondu everything",
          out_, [([], 1), ([5], 1), ([], 0)])

    g = rgame(pod_threats=False)
    o = g.opponents[2]
    o.perms = [perm()]
    OPP.countered(g, bw, 0)
    check("J OFF: the answer takes nothing", len(o.perms), 1)

    g = tgame()
    o = g.opponents[0]
    board(o)
    T.coercive_carnage(g)
    check("K Coercive Portal's carnage takes noncreature permanents too",
          out(o), ([], 0))

    g = rgame()
    g.board = EN.Board([land("Forest") for _ in range(3)])
    g.commander_cast = True
    g.hand = [bw]
    o = g.opponents[0]
    RM_.main_phase(g)
    held = bw in g.hand
    o.perms = [perm()]
    for p in g.board:
        p.tapped = False
    RM_.main_phase(g)
    check("L rendmaw holds Beast Within, then casts it at the permanent",
          (held, bw in g.hand, len(o.perms)), (True, False, 0))

    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Your answers at the pod's board (item 24, change 2)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_reach = OPP.answer_reach
    real_wipe = OPP.wipe_permanents

    def no_conditions(clause):
        r = real_reach(clause)
        return r._replace(max_toughness=99, min_mv=0)

    # Stand-ins copy the signature, `x` too (§0z248).
    def portal_creatures(g, card, scope=None, x=None):
        if scope == "nonland":
            return 0
        return real_wipe(g, card, scope=scope, x=x)

    def always_hold(g, card):
        if not OPP.pod_threats_on(g) or not g.cfg.get("threat_hold", True):
            return False
        if "wipe" in card.tags or not ({"Instant", "Sorcery"} & card.types):
            return False
        return card.name in OPP.ANSWERS

    muts = {
        "the pilot reads no permanent as an engine":
            ({"F"}, PP, "ENGINES", frozenset()),
        "answer_reach ignores conditions":
            ({"E"}, OPP, "answer_reach", no_conditions),
        "countered no longer answers":
            ({"G", "L"}, OPP, "answer_pod_threat", lambda g, card: 0),
        "never hold":
            ({"H", "L"}, OPP, "hold_answer", lambda g, card: False),
        "every sweeper takes every permanent":
            ({"I"}, PP, "swept",
             lambda g, card, scope, x=None: [
                 (o, p) for o in OPP.living(g) for p in o.perms]),
        "the Portal takes creatures only":
            ({"K"}, OPP, "wipe_permanents", portal_creatures),
        "the hold ignores what is out":
            ({"H", "L"}, OPP, "hold_answer", always_hold),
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
