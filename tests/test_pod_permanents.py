#!/usr/bin/env python3
"""The pod's artifacts, enchantments and planeswalkers as objects (§0z344).

    python -m tests.test_pod_permanents
    python -m tests.test_pod_permanents --mutate    # 13 mutations, exact

CASES
  A  each opponent's library is 99 cards with the lands it had; Sol Ring is in
     as many of 900 as of the decks counted (within 0.04), never twice; a deck's rocks
     and other permanents are the census's number; off, the library is the
     template itself and nobody ever has a permanent
  B  the census's reader, a card a role
  C  a rock is cast for its own price and gives its own mana; destroyed, that
     mana is gone from the next untap on; bounced, it is cast again and back;
     tapped, gone for one turn
  D  main phase 2: dearest first, only what its mana pays, never the mana it
     keeps up; a one-shot does not stay; each is heard as a spell that is no
     creature
  E  its upkeep: a drain takes a life from you and from each rival, a Treasure
     is a mana, a token a body, and a draw one more interaction roll, from its
     third turn
  F  an anthem makes its creatures bigger while it is there, no longer; the
     creature that lived by it dies with it
  G  an Equipment is attached for its cost and stays; unpaid, it is not; an
     Aura goes with its creature
  H  destruction leaves an indestructible one, exile does not; an artifact
     that dies is heard by the engine, one exiled is not
  I  each sweeper takes what its text names
  J  Farewell adds the mode that costs the pod more than you, and yours go
     with it; the wipe gate counts both sides
  K  an answer with no piece to hit takes the dearest engine; "off" holds it,
     "all" takes a rock; a piece in reach comes first
  L  a rival's artifact removal takes the dearest, its sweeper all but the
     walker
  M  Strip Mine takes a land's mana; The Wrath of Khan the permanent it misses
     least, else a land; Torment is paid with those, and with everything when
     it would kill
  N  you attack past a Propaganda while someone has none; else you pay {2}
     each for as many attackers as your mana covers

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the switch does nothing                          -> A
  a one-shot stays, being read as anything else    -> B
  a lost rock's mana stays                         -> C
  it casts whatever it holds                       -> C, D
  its engines do nothing                           -> E
  no anthem is read                                -> F
  nothing is ever attached                         -> G
  nothing is indestructible                        -> H, K
  every sweeper takes everything                   -> I, J
  no permanent is worth an answer                  -> K
  a rival's removal finds nothing                  -> L
  it never has one to spare                        -> M
  nobody taxes you                                 -> N
"""
import random
import sys
from types import SimpleNamespace as NS

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_permanents as PP
import edhmc.rendmaw as RM_
from edhmc.decks import _pod_permanents as DATA
from edhmc.decks import karlov_v2 as KV
from edhmc.decks import lorehold_v17 as LV
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tools import pod_permanent_census as CENSUS

# These cases set the pod's board by hand: a pod with no deck (§0z348).
DEFAULT_CFG = dict(DEFAULT_CFG, pod_real_decks=False)

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECK, CMD = RM.build()
CARDS = {c.name: c for d in (KV, LV, RM) for c in d.build()[0]}
CARDS["Immolating Gyre"] = LV.IMMOLATING_GYRE
LAND = EN.Card(name="Forest", types=frozenset({"Land"}), is_land=True,
               produces=frozenset("G"))
SOL = ("A", 1, "mana", 2, 0, False)
STUDY = ("E", 3, "draw", 1, 0, False)
ROW = {
    "sol": SOL, "study": STUDY,
    "signet": ("A", 2, "mana", 1, 0, False),
    "horn": ("A", 3, "other", 0, 0, False),
    "petal": ("A", 0, "spent", 0, 0, False),
    "bauble": ("A", 1, "spent", 0, 0, False),
    "elspeth": ("P", 6, "walker", 4, 0, False),
    "small": ("P", 3, "walker", 2, 0, False),
    "banner": ("A", 5, "anthem", 1, 1, False),
    "sword": ("A", 2, "equip", 2, 1, False),
    "rancor": ("E", 1, "aura", 2, 0, False),
    "tithe": ("E", 4, "treasure", 2, 0, False),
    "drain": ("E", 2, "drain", 1, 0, False),
    "hive": ("E", 2, "tokens", 1, 1, False),
    "prison": ("E", 3, "tax", 2, 0, False),
    "forge": ("A", 4, "draw", 1, 0, True),
}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def body(p=2, t=2, mv=2):
    return OPP.PodBody(t, mv, False, p, False, False, False, frozenset(),
                       False, False)


def perm(name):
    return PP.PodPerm(ROW[name])


def pod(seed=1, module=RM_, deck=DECK, cmd=CMD, **cfg):
    return module.Game(list(deck), cmd, dict(DEFAULT_CFG, **cfg),
                       random.Random(1), seed_for_pod=seed)


def game(names=(), living=1, mana=0, bodies=(), turn=6, **cfg):
    """`living` opponents, the first with these permanents and bodies; no
    route piece, commander or held counterspell anywhere."""
    g = pod(**cfg)
    g.board, g.turn, g.hand = EN.Board(), turn, []
    for k, o in enumerate(g.opponents):
        o.piece_lands, o.kill_turn = [99] * len(o.pieces), 99
        o.commander = None
        o.perms, o.perm_hand, o.goaded_birds = [], [], 0.0
        o.perm_draws, o.rock_casts, o.mana_lost = {}, {}, 0.0
        o.bodies, o.body_tapped, o.creatures = [], [], 0.0
        o.counters_left, o.held_rolls = 0, None
        o.lands_lost, o.next_body, o.body_debt = 0, 0, 0
        if k >= living:
            o.alive, o.life = False, 0.0
    o = g.opponents[0]
    o.perms = [perm(n) for n in names]
    o.bodies, o.body_tapped = list(bodies), [False] * len(bodies)
    o.creatures, o.mana_left = float(len(bodies)), float(mana)
    return g, o


def names(o, where="perms"):
    out = []
    for p in getattr(o, where):
        row = (p.types, p.mv, p.role, p.a, p.b, p.hardy)
        out.append(next(n for n, r in ROW.items() if r == row))
    return sorted(out)


def hears(g):
    heard = []
    g.on_pod_cast = lambda o, what, piece=None: heard.append(what)
    return heard


def run_cases():
    PASS.clear()
    FAIL.clear()
    PP._TABLE.clear()

    # -- A
    rows = [r for _n, r in DATA.PERMANENTS]
    template = OPP.pod_library_template()
    libs = [PP.library(DEFAULT_CFG, s, i, template)
            for s in range(300) for i in range(3)]
    want = (sum(n for n, r in DATA.PERMANENTS if r == SOL)
            / DATA.DECKS_COUNTED)
    twice = any(sum(getattr(c, "row", None) == SOL for c in lib) > 1
                for lib in libs)
    got = sum(any(getattr(c, "row", None) == SOL for c in lib)
              for lib in libs) / len(libs)

    def mean(kind, data):
        n = sum(sum(c == kind and hasattr(c, "row") for c in lib)
                for lib in libs) / len(libs)
        return abs(n - sum(k for k, r in DATA.PERMANENTS if data(r))
                   / DATA.DECKS_COUNTED) < 0.02
    off = pod(pod_permanents=False)
    gone = PP.library(dict(DEFAULT_CFG, pod_permanents=False), 1, 0, template)
    check("A real decks' permanents, 99 cards, and off they are gone",
          ({len(lib) for lib in libs},
           {lib.count("land") for lib in libs} == {template.count("land")},
           abs(got - want) < 0.04 and not twice, len(rows) > 300,
           mean("rock", lambda r: r[2] == "mana"),
           mean("other", lambda r: r[2] != "mana"),
           gone is template,
           any(o.perm_draws or o.rock_casts for o in off.opponents)),
          ({99}, True, True, True, True, True, True, False))

    # -- B
    def read(line, text, mv=2, **kw):
        r = CENSUS.read(dict(name="X", type_line=line, oracle_text=text,
                             cmc=mv, keywords=[], **kw))
        return r and r[2:5]
    check("B the reader", [
        read("Artifact", "{T}: Add {C}{C}.", 1),
        read("Artifact", "{T}, Sacrifice this artifact: Add one mana of any "
             "color.", 0),
        read("Enchantment", "Creatures can't attack you unless their "
             "controller pays {2} for each creature they control that's "
             "attacking you."),
        read("Artifact \u2014 Equipment", "Equipped creature gets +2/+1.\n"
             "Equip {2}"),
        read("Enchantment \u2014 Aura", "Enchant creature\nEnchanted creature "
             "gets +2/+0."),
        read("Enchantment", "Creatures you control get +1/+1."),
        read("Enchantment", "Whenever an opponent casts a spell, you may draw "
             "a card unless that player pays {1}."),
        read("Enchantment \u2014 Saga", "I \u2014 Draw a card."),
        read("Legendary Planeswalker \u2014 Jace", "+1: Draw a card.",
             loyalty="4"),
        read("Artifact Creature \u2014 Golem", "")],
        [("mana", 2, 0), ("spent", 0, 0), ("tax", 2, 0), ("equip", 2, 1),
         ("aura", 2, 0), ("anthem", 1, 1), ("draw", 1, 0), ("spent", 0, 0),
         ("walker", 4, 0), None])

    # -- C
    log = {}, {}
    sol = PP.LibCard("rock", SOL)
    mana = [r.sources for r in OPP.land_drops(
        ["land", "land", sol], ["other"] * 9, 3, (2, 1, 2, 1), log)]
    g, o = game(["sol"], mana=9)
    o.mana_rows = [OPP.PodMana(5.0, 1, 7.0, 7.0)] * 30
    seen = []

    def untap():
        OPP.pod_untap(g, 0)
        seen.append(o.mana_left)
    untap()
    PP.leave(g, o, o.perms[0], "hand")
    untap()
    PP.develop(g, o)
    untap()
    PP.tap_rocks(g, o)
    untap()
    untap()
    PP.leave(g, o, o.perms[0], "destroy")
    untap()
    check("C a rock's mana comes and goes with it",
          (mana[1:], {t: len(c) for t, c in log[1].items()}, seen),
          ([1.0, 4.0, 4.0], {1: 1}, [7.0, 5.0, 7.0, 5.0, 7.0, 5.0]))

    # -- D
    def cast(hand, mana, reserve=0.0, held=0):
        g, o = game(mana=mana, pod_gate_reserve=True)
        o.counters_left = held
        o.perm_hand = [perm(n) for n in hand]
        heard = hears(g)
        PP.develop(g, o, reserve)
        return names(o), names(o, "perm_hand"), o.mana_left, heard
    check("D cast from what its mana pays, dearest first",
          (cast(["signet", "study", "tithe"], 6),
           cast(["study", "horn"], 5, reserve=2),
           cast(["study"], 3, held=1)[:3],
           cast(["bauble", "petal"], 1)),
          ((["signet", "tithe"], ["study"], 1.0, ["perm", "perm"]),
           (["study"], ["horn"], 2.0, ["perm"]),
           ([], ["study"], 3.0),
           ([], [], 0.0, ["perm", "perm"])))

    # -- E
    def upkeep(turn):
        g, o = game(["drain", "tithe", "hive", "study", "elspeth"], living=2,
                    mana=3, turn=turn)
        r = g.opponents[1]
        me, them, his = g.your_life, r.life, o.life
        rolls = []
        real, OPP.play_extra = OPP.play_extra, lambda g, i, s: rolls.append(s)
        try:
            PP.upkeep(g, 0)
            PP.play_drawn(g, 0)
        finally:
            OPP.play_extra = real
        return (me - g.your_life, them - r.life, his - o.life, o.mana_left,
                [(b.power, b.toughness) for b in o.bodies], len(rolls))
    late, early = upkeep(6), upkeep(1)
    check("E what its engines give each turn", (late, early[5]),
          ((1, 1, 0, 5.0, [(1, 1)], 2), 0))

    # -- F
    g, o = game(["banner"], bodies=[body(), body(1, 0, 1)])

    def sizes():
        return [(b.power, b.toughness) for b in OPP.pod_bodies(g, o)]
    first = sizes()
    PP.leave(g, o, o.perms[0], "destroy")
    check("F an anthem is read while it is there", (first, sizes()),
          ([(3, 3), (2, 1)], [(2, 2)]))

    # -- G
    g, o = game(["sword", "rancor"], bodies=[body(), body(3, 3)],
                mana=DATA.EQUIP_COST)

    def attack():
        bodies = OPP.pod_bodies(g, o)
        return [(b.power, b.toughness) for b in PP.armed(
            g, o, bodies, list(range(len(bodies))))]
    one, two = attack(), attack()
    left = o.mana_left
    OPP.kill_pod_bodies(g, o, lambda b: b.power == 3)
    three = attack()
    after = names(o)
    o.mana_left = float(DATA.EQUIP_COST)
    check("G what its creatures wear", (one, two, left, three, after, attack()),
          ([(2, 2), (7, 4)], [(2, 2), (7, 4)], 0.0, [(2, 2)], ["sword"],
           [(4, 3)]))

    # -- H
    g, o = game(["forge", "horn", "study", "signet"])
    died = []
    g.on_pod_permanent_died = lambda o, p: died.append(p.mv)
    p = {n: next(q for q in o.perms if (q.types, q.mv) == ROW[n][:2])
         for n in ("forge", "horn", "study", "signet")}
    done = [PP.leave(g, o, p["forge"], "destroy"),
            PP.leave(g, o, p["horn"], "destroy"),
            PP.leave(g, o, p["signet"], "exile")]
    kept = names(o)
    done.append(p["forge"] in o.perms
                and PP.leave(g, o, p["forge"], "exile"))
    check("H how each leaves", (done, kept, names(o), died),
          ([False, True, True, True], ["forge", "study"], ["study"], [3]))

    # -- I
    every = ["elspeth", "horn", "signet", "small", "study"]

    def swept(card, scope):
        g, o = game(every)
        real, OPP.gyre_x = OPP.gyre_x, lambda g: 3
        try:
            PP.sweep(g, card and CARDS[card], scope)
        finally:
            OPP.gyre_x = real
        return names(o)
    check("I each sweeper takes what it names",
          (swept("Ondu Inversion", "nonland"), swept("Culling Ritual", "mv2"),
           swept("Ultima", "artifacts_creatures"),
           swept(None, "artifacts_enchantments"),
           swept("Immolating Gyre", "damage_x"),
           swept("Damnation", None)),
          ([], ["elspeth", "horn", "small", "study"],
           ["elspeth", "small", "study"], ["elspeth", "small"],
           ["elspeth", "horn", "signet", "study"], every))

    # -- J
    def farewell(theirs, mine):
        g, o = game(theirs)
        for n in mine:
            g.board.append(EN.Permanent(card=CARDS[n], sick=False))
        card = CARDS["Farewell"]
        modes, gate = PP.modes(g, card), PP.gate(g, card)
        OPP.resolve_own_wipe(g, card=card)
        return modes, gate[0] > 0, gate[1] > 0, names(o), len(g.board)
    rock = "Sol Ring"
    check("J Farewell's other modes",
          (farewell(["forge", "horn", "study"], [rock]),
           farewell(["signet", "elspeth"], [rock, "Arcane Signet"])),
          (("AE", True, True, ["elspeth"][:0], 0),
           ("", False, False, ["elspeth", "signet"], 2)))

    # -- K
    def answer(theirs, policy="engines", piece=False):
        g, o = game(theirs, answer_permanents=policy)
        if piece:
            o.piece_lands = [0] + o.piece_lands[1:]
            o.pieces = (o.pieces[0]._replace(
                type="Artifact", hardy=False, ward=None),) + tuple(o.pieces[1:])
        card = CARDS["Beast Within"]
        held = OPP.hold_answer(g, card)
        n = OPP.answer_pieces(g, card.name, OPP.ANSWERS[card.name])
        return held, n, names(o)
    check("K a spare answer takes an engine",
          (answer(["study", "tithe", "horn"]), answer(["horn", "signet"]),
           answer(["study"], "off"), answer(["horn", "signet"], "all"),
           answer(["forge"]), answer(["study"], piece=True)),
          ((False, 1, ["horn", "study"]), (True, 0, ["horn", "signet"]),
           (True, 0, ["study"]), (False, 1, ["signet"]),
           (True, 0, ["forge"]), (False, 1, ["study"])))

    # -- L
    def rival(sweeper):
        g, o = game(["elspeth", "horn", "tithe", "signet"], living=2)
        opp = g.opponents[1]
        opp.bracket = 3
        real, OPP.pod_answer_fate = OPP.pod_answer_fate, \
            lambda *a, **k: "destroy"
        try:
            PP.rival_ae(g, opp, [o], [0.0] * 4 + [0.1 if sweeper else 0.9]
                        + [0.0] * 3)
        finally:
            OPP.pod_answer_fate = real
        return names(o)
    check("L a rival's removal", (rival(False), rival(True)),
          (["elspeth", "horn", "signet"], ["elspeth"]))

    # -- M
    g, o = game(["horn", "study"])
    o.mana_rows = [OPP.PodMana(5.0, 0, 5.0, 5.0)] * 30
    hit = PP.destroy_land(g, False)
    OPP.pod_untap(g, 0)
    short = o.mana_left
    OPP.pod_edict(g)
    spared = names(o), o.lands_lost
    OPP.pod_edict(g)

    def torment(life, x):
        g, o = game(["horn", "study"], bodies=[body()])
        o.life = float(life)
        PP.torment(g, x)
        return life - o.life, names(o), len(OPP.pod_bodies(g, o)), o.alive
    check("M a land, an edict, a Torment",
          (hit, short, spared, (names(o), o.lands_lost),
           torment(40, 3), torment(6, 4)),
          (True, 4.0, (["study"], 1), (["study"], 2),
           (6.0, ["study"], 1, True), (3.0, [], 0, True)))

    # -- N
    def attackers(free, lands):
        g, o = game(["prison"], living=2)
        if not free:
            g.opponents[1].perms = [perm("prison")]
        for _ in range(lands):
            g.board.append(EN.Permanent(card=LAND, sick=False))
        mine = [EN.Permanent(card=EN.Card(name=f"B{k}", types=frozenset(
            {"Creature"}), power=k, toughness=k), sick=False)
            for k in (1, 2, 3)]
        for p in mine:
            g.board.append(p)
        go = PP.affordable(g, mine)
        at = PP.open_defenders(OPP.living(g))
        paid = PP.pay_attack_tax(g, [[o, list(go)]]) if not free else []
        return (sorted(p.card.power for p in go), len(at),
                [len(x) for _o, x in paid], g.m["attack_tax_you_paid"])
    check("N your attack into a Propaganda",
          (attackers(True, 0), attackers(False, 4), attackers(False, 0)),
          (([1, 2, 3], 1, [], 0), ([2, 3], 2, [2], 4), ([], 2, [0], 0)))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The pod's other permanents as objects (§0z344)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_read, real_row = CENSUS.read, PP.PodPerm.__init__
    real_leave = PP.leave

    def no_spent(card):
        r = real_read(card)
        return r and (r[:2] + ("other",) + r[3:] if r[2] == "spent" else r)

    def soft(self, row):
        real_row(self, row)
        self.hardy = False

    def keep_mana(g, o, p, fate):
        lost = o.mana_lost
        out = real_leave(g, o, p, fate)
        o.mana_lost = lost
        return out

    def free(g, o, reserve=0.0, least=0.0):
        for p in o.perm_hand:
            OPP.pod_cast(g, o, "perm", p)
        o.perms += o.perm_hand
        o.perm_hand = []

    muts = {
        "the switch does nothing":
            ({"A"}, PP, "on", lambda cfg: True),
        "a one-shot stays":
            ({"B"}, CENSUS, "read", no_spent),
        "a lost rock's mana stays":
            ({"C"}, PP, "leave", keep_mana),
        "it casts whatever it holds":
            ({"C", "D"}, PP, "develop", free),
        "its engines do nothing":
            ({"E"}, PP, "upkeep", lambda g, i: None),
        "no anthem is read":
            ({"F"}, PP, "body_shift", lambda g, o: OPP.pod_pt_shift(g)),
        "nothing is ever attached":
            ({"G"}, PP, "armed", lambda g, o, bodies, combat: bodies),
        "nothing is indestructible":
            ({"H", "K"}, PP.PodPerm, "__init__", soft),
        "every sweeper takes everything":
            ({"I", "J"}, PP, "swept",
             lambda g, card, scope, x=None: [
                 (o, p) for o in OPP.living(g) for p in o.perms]),
        "no permanent is worth an answer":
            ({"K"}, PP, "answer_perm",
             lambda g, reach, anything=False: None),
        "a rival's removal finds nothing":
            ({"L"}, PP, "rival_ae", lambda *a: None),
        "it never has one to spare":
            ({"M"}, PP, "spare_permanent", lambda g, o: None),
        "nobody taxes you":
            ({"N"}, PP, "tax_of", lambda o: 0),
    }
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
    PP._TABLE.clear()
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
