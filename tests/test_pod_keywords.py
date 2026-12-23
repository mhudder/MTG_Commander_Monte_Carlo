#!/usr/bin/env python3
"""Item 62: the pod's creatures have keywords and its players commanders (§0z341).

    python -m tests.test_pod_keywords
    python -m tests.test_pod_keywords --mutate    # 14 mutations, exact sets

Rules read: 702.2b (deathtouch), 702.4/510.4 (double strike), 702.7 (first
strike), 702.9b/702.17b (flying, reach), 702.15b (lifelink), 702.19b
(trample), 702.20b (vigilance), 702.111b (menace), 903.8 (the command zone
and its tax), 903.9 (back to it), 903.10a (21 from one commander).

§0z341's own draw (A, B, S): `pod_real_bodies` off throughout, since §0z342
draws each body whole (`tests/test_real_bodies.py`).

One opponent alive with the bodies named, every body attacks
(`pod_attack_rate` 1), you at 40 unless named. A body is written
power/toughness.

CASES
  A  the switches: off, no body has a keyword and no opponent a commander;
     on, every body is the body it was but for its keywords (CRN)
  B  the rolled keywords are the census's: over 14,400 bodies each keyword's
     share is within 0.01 of the table's, and trample is commoner on ground
     bodies of power 5+ than on small ones
  C  MENACE: a 3/3 menace body walks past your one 6/6 (3 through); at 3
     life two of your creatures block it (0 through)
  D  TRAMPLE: at 12 life your 2/2 chumps a 6/6: 4 through, not 0
  E  DEATHTOUCH: a 1/1 deathtouch body attacks into your 6/6, which will
     not trade with it (1 through); a plain 1/1 stays home
  F  FIRST STRIKE: at 3 life your 3/3 blocks a 3/3 first striker and dies,
     and the body lives; NEIGHBOUR: a plain 3/3 trades
  G  DOUBLE STRIKE: an unblocked 3/3 deals 6; and its two hits kill a 0/5
     blocker that one would not
  H  LIFELINK, attacking: 3 unblocked damage puts it at 43; blocked by your
     1/5, 3 damage to the blocker is 43 too; prevented damage gains nothing
  I  LIFELINK, blocking: at 3 life its 4/6 lifelinker blocks your 4/4 while
     your 3/3 gets through -- 3 + 4 - 3, it lives; without lifelink it dies
  J  DEATHTOUCH, blocking: its 1/1 kills your 6/6; FIRST STRIKE, blocking:
     its 3/3 kills your 3/3 and lives
  K  VIGILANCE: a vigilant attacker is untapped after its attack, a plain
     one tapped; and the hold-back never keeps the vigilant one home
  L  REACH ONLY: it blocks your flier, and your ground 1/5 blocks it; a
     flier is not blocked by the 1/5
  M  THE COMMANDER IS CAST from the mana left: mana value 4 with 4 is cast
     (0 left, one more creature, its trigger heard as a creature spell and
     one entry), with 3 it is not
  N  903.8: killed, it costs 6 the second time -- 5 is not enough
  O  903.10a: 18 already dealt and a 3-power hit loses you the game at 37
     life (`loss_route` 5); 17 and 3 does not
  P  ...so at 18 your UTILITY creature chumps it; at 0 it does not
  Q  between rivals: 18 and 3 eliminates the rival, at 37 life
  R  the board cap is seven, and eight with the commander out
  S  the commanders are the census's, the same for a seed, and one of power
     2 or less is a utility creature
  T  A COMBAT KILL's force has its keywords: a 40-power trampler chumped by
     your 1/1 deals 39, a plain one 0
  U  the forecast reads them: a chumped 6/6 trampler is worth 4 of damage
     at 12 life, a double striker its power twice

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  no body has a keyword (`roll_keywords`)            -> A, B
  trample gets nothing past a blocker                -> D, T, U
  double strike deals once                           -> G, U
  the pod gains no life                              -> H, I
  attacking always taps                              -> K
  every body that reaches flies                      -> L
  the commander costs the same every time            -> N
  the commander is never cast                        -> M, N, R
  commander damage to you is not counted             -> O
  a rival's is not read                              -> Q
  the commander is not blocked first                 -> P
  the board cap ignores the commander                -> R
  the pod's blockers have no keywords                -> I, J
  a kill's force has no keywords                     -> T
"""
import random
import sys
from collections import Counter

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.rendmaw as RM_
from edhmc.decks import _pod_bodies as PB
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG

# These cases set the pod's board by hand: a pod with no deck (§0z348).
DEFAULT_CFG = dict(DEFAULT_CFG, pod_real_decks=False)

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
B = OPP.PodBody


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def body(p, t, *kw, mv=2, reach=False, utility=False, only=False,
         cmdr=False):
    return B(t, mv, False, p, utility, reach, False, frozenset(kw), only,
             cmdr)


def fresh(seed=1, **cfg):
    deck, cmd = RM.build()
    g = RM_.Game(list(deck), cmd, dict(DEFAULT_CFG, pod_attack_rate=1.0,
                                       pod_hold_back=False,
                                       pod_real_bodies=False, **cfg),
                 random.Random(1), seed_for_pod=seed)
    return g


def game(*bodies, life=40.0, theirs=40.0, rivals=0, **cfg):
    g = fresh(**cfg)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.library = [EN.Card(name=f"L{i}", types=frozenset({"Creature"}))
                 for i in range(30)]
    g.turn, g.your_life, g.monarch = 6, life, False
    for k, o in enumerate(g.opponents):
        o.commander = None
        o.bodies, o.body_tapped, o.next_body = [], [], 0
        o.creatures = 0.0
        if k > rivals:
            o.alive, o.life = False, 0.0
    o = g.opponents[0]
    o.life, o.creatures = theirs, float(len(bodies))
    o.body_pool = tuple(bodies) or (body(1, 1),)
    OPP.pod_bodies(g, o)
    return g, o


def mine(g, power, tough=None, name=None, **kw):
    c = EN.Card(name=name or f"Y{power}", types=frozenset({"Creature"}),
                power=power, toughness=power if tough is None else tough,
                **kw)
    p = EN.Permanent(card=c, sick=False, base_p=c.power, base_t=c.toughness)
    g.board.append(p)
    return p


def seat(g):
    """Your creatures block, the pod's bodies attack: its combat step."""
    g.in_pod_phase = True
    try:
        OPP.chip_damage_seat(g, 0)
    finally:
        g.in_pod_phase = False


def attacked(*bodies, you=(), **kw):
    """(your life, bodies left, your creatures left) after its attack."""
    g, o = game(*bodies, **kw)
    for y in you:
        mine(g, *y)
    seat(g)
    return g.your_life, len(o.bodies), len(g.board)


def commander(g, o, c):
    o.commander = c
    return c


def run_cases():
    PASS.clear()
    FAIL.clear()

    off = fresh(pod_keywords=False, pod_commanders=False)
    on = fresh()
    bare = [b._replace(kw=frozenset(), reach_only=False)
            for o in on.opponents for b in o.body_pool]
    check("A off: no keyword, no commander; on: the same bodies, some with",
          (any(b.kw or b.reach_only for o in off.opponents
               for b in o.body_pool),
           [o.commander for o in off.opponents],
           bare == [b for o in off.opponents for b in o.body_pool],
           any(b.kw for o in on.opponents for b in o.body_pool),
           all(o.commander is not None for o in on.opponents)),
          (False, [None] * 3, True, True, True))

    bodies = [b for s in range(50) for o in fresh(seed=s).opponents
              for b in o.body_pool]
    # What the table gives THESE bodies: each at its own row.
    want = Counter()
    for b in bodies:
        k = next(i for i, (_l, hi) in enumerate(PB.POWER_BUCKETS)
                 if b.power <= hi)
        rows = PB.BODY_KEYWORDS[(b.reach, k)]
        total = sum(n for _k, n in rows)
        for kws, n in rows:
            for w in kws:
                want[w] += n / total
    got = Counter(w for b in bodies for w in b.kw)
    off_by = max(abs(got[w] - want[w]) / len(bodies) for w in want)
    big = [("trample" in b.kw) for b in bodies if b.power >= 5
           and not b.reach]
    small = [("trample" in b.kw) for b in bodies if b.power <= 2
             and not b.reach]
    check("B the rolled shares are the census's, trample on big bodies",
          (len(bodies), off_by < 0.01,
           sum(big) / len(big) > 3 * sum(small) / len(small)),
          (14400, True, True))

    check("C menace: past one blocker; at 3 life two block",
          (attacked(body(3, 3, "menace"), you=[(6,)])[0],
           attacked(body(3, 3, "menace"), you=[(6,), (6,)], life=3.0,
                    pod_attack_safety=False)[0]), (37.0, 3.0))

    check("D trample: a 6/6 over your 2/2 is 4 through; without it 0",
          (attacked(body(6, 6, "trample"), you=[(2,)], life=12.0)[0],
           attacked(body(6, 6), you=[(2,)], life=12.0)[0]), (8.0, 12.0))

    check("E deathtouch: your 6/6 does not trade with a 1/1",
          (attacked(body(1, 1, "deathtouch"), you=[(6,)]),
           attacked(body(1, 1), you=[(6,)])),
          ((39.0, 1, 1), (40.0, 1, 1)))

    check("F first strike: your 3/3 dies and the body lives; plain, both die",
          (attacked(body(3, 3, "first strike"), you=[(3,)], life=3.0),
           attacked(body(3, 3), you=[(3,)], life=3.0,
                    pod_attack_safety=False)),
          ((3.0, 1, 0), (3.0, 0, 0)))

    check("G double strike: 6 unblocked, and two hits kill a 0/5",
          (attacked(body(3, 3, "double strike"))[0],
           attacked(body(3, 3, "double strike"), you=[(0, 5)], life=6.0)[2],
           attacked(body(3, 3), you=[(0, 5)], life=3.0)[2]), (34.0, 0, 1))

    def link(you=(), angel=False, **kw):
        g, o = game(body(3, 3, "lifelink"), **kw)
        for y in you:
            mine(g, *y)
        if angel:
            mine(g, 5, name="Angel of Suffering").tapped = True
        seat(g)
        return o.life, g.your_life
    check("H lifelink attacking: unblocked, blocked, prevented",
          (link(), link(you=[(1, 5)]), link(angel=True)),
          ((43.0, 37.0), (43.0, 40.0), (40.0, 40.0)))

    def my_attack(blocker, theirs, *powers):
        g, o = game(blocker, theirs=theirs)
        mine_ = [mine(g, p) for p in powers]
        OPP.combat_damage(g, mine_)
        return o.alive, o.life, sum(p in g.board for p in mine_), len(o.bodies)
    check("I lifelink blocking: 3 + 4 - 3 lives, without it dies",
          (my_attack(body(4, 6, "lifelink"), 3.0, 4, 3)[:2],
           my_attack(body(4, 6), 3.0, 4, 3)[0]), ((True, 4.0), False))

    check("J blocking: deathtouch kills your 6/6, first strike your 3/3",
          (my_attack(body(1, 1, "deathtouch"), 40.0, 6)[2:],
           my_attack(body(3, 3, "first strike"), 40.0, 3)[2:],
           my_attack(body(3, 3), 40.0, 3)[2:]),
          ((0, 0), (0, 1), (0, 0)))

    g, o = game(body(3, 3, "vigilance"), body(3, 3))
    seat(g)
    tapped = list(o.body_tapped)
    # The hold-back, asked: your 9/9 would kill it from 9, and its vigilant
    # 3/3 blocks either way.
    g2, o2 = game(body(3, 3, "vigilance"), body(3, 3), theirs=9.0,
                  hold_back_pad=0.0)
    mine(g2, 9)
    mine(g2, 9)
    o2.body_tapped = [False, False]
    home = OPP.pod_hold_back(g2, o2, o2.bodies, [0, 1])
    check("K vigilance: untapped after attacking; never held back",
          (tapped, 0 in home), ([False, True], False))

    def flier(b):
        g, o = game(b)
        p = mine(g, 1, 5)
        seat(g)
        return g.your_life
    reach = body(2, 2, reach=True, only=True)
    g, o = game(reach)
    check("L reach only: your ground 1/5 blocks it, not a flier; it blocks "
          "yours",
          (flier(reach), flier(body(2, 2, reach=True)),
           OPP.available_blockers(g, o)[0][0].reach), (40.0, 38.0, True))

    CMD = body(4, 4, mv=4, cmdr=True)

    def cast(mana, casts=0):
        g, o = game(body(1, 1))
        commander(g, o, CMD)
        o.cmdr_casts, o.mana_left = casts, mana
        heard = []
        g.on_pod_cast = lambda o_, what, piece: heard.append(what)
        g.on_pod_bodies_entered = lambda o_, n: heard.append(n)
        done = OPP.cast_pod_commander(g, o)
        return done, o.mana_left, o.creatures, len(o.bodies), heard
    check("M cast with its mana, not without; the triggers hear it",
          (cast(4.0), cast(3.0)),
          ((True, 0.0, 2.0, 2, ["body", 1]), (False, 3.0, 1.0, 1, [])))

    g, o = game(body(1, 1))
    commander(g, o, CMD)
    o.mana_left = 4.0
    OPP.cast_pod_commander(g, o)
    out = OPP.commander_out(g, o)
    OPP.kill_pod_bodies(g, o, lambda b: b.cmdr)
    o.mana_left = 5.0
    five = OPP.cast_pod_commander(g, o)
    o.mana_left = 6.0
    check("N killed, the second cast is 6",
          (out, OPP.commander_out(g, o), five, OPP.cast_pod_commander(g, o)),
          (True, False, False, True))

    def hit(before, *you, utility=False):
        g, o = game(body(3, 3, cmdr=True))
        o.cmdr_to_you = before
        for y in you:
            p = mine(g, *y)
            if utility:
                g.your_utility_ = p
        seat(g)
        return g.result, g.m["loss_route"], g.your_life
    check("O 21 from one commander loses at 37 life; 20 does not",
          (hit(18.0), hit(17.0)), (("loss", 5, 37.0), (None, 0, 37.0)))

    def chumped(before):
        g, o = game(body(3, 3, cmdr=True), pod_attack_safety=False)
        o.cmdr_to_you = before
        p = mine(g, 1, name="Elf")
        real = OPP.your_utility
        OPP.your_utility = lambda g_, q: q is p
        try:
            seat(g)
        finally:
            OPP.your_utility = real
        return g.your_life, p in g.board
    check("P one hit from 21 your utility creature chumps it",
          (chumped(18.0), chumped(0.0)), ((40.0, False), (37.0, True)))

    def rival(before):
        g, o = game(body(3, 3, cmdr=True), rivals=1)
        r = g.opponents[1]
        r.life, r.rival_cmdr = 40.0, {0: before}
        OPP.untap_bodies(o, 1)
        OPP._attack_rival(g, o, o.bodies, r, [0], set())
        OPP._check_eliminations(g)
        return r.alive, r.life, g.m["rival_commander_kills"]
    check("Q between rivals: 21 eliminates at 37 life",
          (rival(18.0), rival(17.0)), ((False, 37.0, 1), (True, 37.0, 0)))

    def capped(with_commander):
        g, o = game(*[body(1, 1)] * 7)
        if with_commander:
            commander(g, o, CMD)
            o.mana_left = 4.0
            OPP.cast_pod_commander(g, o)
        for _ in range(3):
            OPP.grow_board(g, o)
        return o.creatures
    check("R the cap: seven, eight with the commander out",
          (capped(False), capped(True)), (7.0, 8.0))

    pods = [[o.commander for o in fresh(seed=s).opponents] for s in range(60)]
    again = [[o.commander for o in fresh(seed=s).opponents]
             for s in range(60)]
    known = {(c[0], c[1], c[2]) for c in PB.COMMANDERS}
    flat = [c for p in pods for c in p]
    check("S the census's commanders, the same per seed, small ones stay home",
          (pods == again, all((c.mv, c.power, c.toughness) in known
                              for c in flat),
           all(c.utility == (c.power <= 2) and c.cmdr for c in flat),
           len(set(flat)) > 60), (True, True, True, True))

    def kill(*kw):
        g, o = game(body(1, 1))
        o.route = "combat"
        mine(g, 1)
        OPP.route_kill(g, o, force=[body(40, 40, *kw)])
        return g.your_life
    check("T a combat kill's trampler goes over your chump",
          (kill("trample"), kill()), (1.0, 40.0))

    def worth(b, **kw):
        g, o = game(b, **kw)
        if kw:
            mine(g, 2)
        return OPP.attack_values(g, OPP._body_facts(o.bodies, [0]))[0]
    check("U the forecast: 4 over a chump, a double striker twice",
          (worth(body(6, 6, "trample"), life=12.0),
           worth(body(3, 3, "double strike"))), (4.0, 6.0))

    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Item 62: pod keywords and pod commanders (§0z341)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_through, real_atk = OPP.got_through, OPP._pod_atk
    real_blockers = OPP.available_blockers

    def no_trample(a, blks):
        return 0.0 if blks else real_through(a, blks)

    def once(a, blks):
        return real_through(a._replace(ds=False), blks)

    def all_fly(k, ref, b, dealt=0.0, left=None):
        return real_atk(k, ref, b, dealt, left)._replace(fly=b.reach)

    def no_must(k, ref, b, dealt=0.0, left=None):
        return real_atk(k, ref, b, dealt, left)._replace(must=False)

    def plain_blockers(g, d):
        out, cap = real_blockers(g, d)
        return [b._replace(fs=False, dt=False, link=False) for b in out], cap

    muts = {
        "no body has a keyword":
            ({"A", "B"}, "roll_keywords",
             lambda r, p, reach: (r.random(), r.random(),
                                  (frozenset(), False))[2]),
        "trample gets nothing past a blocker":
            ({"D", "T", "U"}, "got_through", no_trample),
        "double strike deals once": ({"G", "U"}, "got_through", once),
        "the pod gains no life":
            ({"H", "I"}, "pod_gain_life", lambda g, o, n, why="": None),
        "attacking always taps":
            ({"K"}, "body_taps_to_attack", lambda b: True),
        "every body that reaches flies": ({"L"}, "_pod_atk", all_fly),
        "the commander costs the same every time":
            ({"N"}, "COMMANDER_TAX", 0.0),
        "the commander is never cast":
            ({"M", "N", "R"}, "cast_pod_commander", lambda g, o: False),
        "commander damage to you is not counted":
            ({"O"}, "commander_hits_you", lambda g, o, n: None),
        "a rival's is not read":
            ({"Q"}, "commander_damage_lethal",
             lambda g, o: o.cmdr_damage >= 21),
        "the commander is not blocked first": ({"P"}, "_pod_atk", no_must),
        "the board cap ignores the commander":
            ({"R"}, "board_cap", lambda g, o: OPP.BOARD_CAP),
        "the pod's blockers have no keywords":
            ({"I", "J"}, "available_blockers", plain_blockers),
        "a kill's force has no keywords":
            ({"T"}, "_kill_atks",
             lambda g, force: [real_atk(k, ("kill", k),
                                        b._replace(kw=frozenset()))
                               for k, b in enumerate(force)]),
    }
    bad = 0
    for label, (want, name, fn) in muts.items():
        print(f"-- {label}")
        orig = getattr(OPP, name)
        setattr(OPP, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(OPP, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
