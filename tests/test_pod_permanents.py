#!/usr/bin/env python3
"""The pod's artifacts, enchantments and planeswalkers as objects (§0z344).

    python -m tests.test_pod_permanents
    python -m tests.test_pod_permanents --mutate    # 12 mutations, exact

CASES
  B  the census's reader, a card a role
  C  a rock gives its mana as it resolves; destroyed, that mana is gone from
     the next untap on; bounced, it is cast again and back; tapped, gone for
     one turn
  D  main phase 2: dearest first, only what its mana pays, never the mana it
     keeps up; a one-shot does not stay; each is heard as a rock or a
     permanent spell
  E  its upkeep: a drain takes a life from you, from each rival and here from
     itself, a Treasure is a mana, a token a body, a card costs the life it
     says, an unread planeswalker is a card; an unread trigger does nothing
  F  an anthem makes its creatures bigger while it is there, no longer; the
     creature that lived by it dies with it
  G  an Equipment is attached for its cost and stays; unpaid, it is not; an
     Aura goes with its creature
  H  destruction leaves an indestructible one, exile does not; an artifact
     that dies is heard by the engine, one exiled is not
  I  each sweeper takes what its text names
  J  Farewell adds the mode that costs the pod more than you, and yours go
     with it; the wipe gate counts both sides
  K  an answer takes the dearest engine; "off" holds it,
     "all" takes a rock
  L  a rival's artifact removal takes the dearest, its sweeper all but the
     walker
  M  Strip Mine takes a land's mana; The Wrath of Khan the permanent it misses
     least, else a land; Torment is paid with those, and with everything when
     it would kill
  N  you attack past a Propaganda while someone has none; else you pay {2}
     each for as many attackers as your mana covers

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a one-shot stays, being read as anything else    -> B
  a lost rock's mana stays                         -> C
  it casts whatever it holds                       -> D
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

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_permanents as PP
import edhmc.pod_statics as SX
import edhmc.rendmaw as RM_
from edhmc.decks import _pod_permanents as DATA
from edhmc.decks import karlov_v2 as KV
from edhmc.decks import lorehold_v17 as LV
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P
from tools import pod_permanent_census as CENSUS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECK, CMD = RM.build()
CARDS = {c.name: c for d in (KV, LV, RM) for c in d.build()[0]}
CARDS["Immolating Gyre"] = LV.IMMOLATING_GYRE
LAND = EN.Card(name="Forest", types=frozenset({"Land"}), is_land=True,
               produces=frozenset("G"))
def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def pod(seed=1, module=RM_, deck=DECK, cmd=CMD, **cfg):
    return module.Game(list(deck), cmd, dict(DEFAULT_CFG, **cfg),
                       random.Random(1), seed_for_pod=seed)


def game(names=(), living=1, mana=0, bodies=(), turn=6, **cfg):
    """`living` opponents, the first with these permanents and bodies."""
    g = P.quiet(pod(**cfg))
    g.board, g.turn, g.hand = EN.Board(), turn, []
    P.out(g, *range(living, len(g.opponents)))
    o = g.opponents[0]
    P.perms(o, *names)
    P.field(o, *bodies)
    o.mana_left = float(mana)
    return g, o


def names(o):
    return sorted(p.card.name for p in o.perms)


def held(o):
    return sorted(c.name for c in o.deck.hand)


def hears(g):
    heard = []
    g.on_pod_cast = lambda o, what, piece=None: heard.append(what)
    return heard


def run_cases():
    PASS.clear()
    FAIL.clear()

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
    g, o = game(["Sol Ring"])
    P.holds(o, lands=5)
    seen = []

    def untap():
        OPP.pod_untap(g, 0)
        seen.append(o.mana_left)
    untap()
    PP.leave(g, o, o.perms[0], "hand")
    back = held(o)
    untap()
    PD.cast(g, o, o.deck.hand[0])
    at_once = o.mana_left
    untap()
    PP.tap_rocks(g, o)
    untap()
    untap()
    PP.leave(g, o, o.perms[0], "destroy")
    untap()
    check("C a rock's mana comes and goes with it",
          (back, at_once, seen),
          (["Sol Ring"], 6.0, [7.0, 5.0, 7.0, 5.0, 7.0, 5.0]))

    # -- D
    def cast(hand, mana, lands=6):
        g, o = game()
        P.holds(o, *hand, lands=lands, mana=mana)
        heard = hears(g)
        PD.main2(g, o)
        return names(o), held(o), o.mana_left, heard
    arena, signet = "Phyrexian Arena", "Arcane Signet"
    tithe, counter = "Smothering Tithe", "Counterspell"
    check("D cast from what its mana pays, dearest first",
          (cast([signet, arena, tithe], 6),
           cast([arena, signet, counter], 5),
           cast([arena, counter], 3)[:3],
           cast(["Tormod's Crypt", "Welding Jar"], 1)),
          (([signet, tithe], [arena], 1.0, ["perm", "rock"]),
           ([arena], [signet, counter], 2.0, ["perm"]),
           ([], [counter, arena], 3.0),
           ([], [], 1.0, ["perm", "perm"])))

    # -- E
    g, o = game(["Outpost Siege", "Nuka-Cola Vending Machine", "Folk Hero",
                 "Roiling Vortex", "Bitterblossom", "Black Market Connections",
                 "Dovin, Hand of Control"], living=2, mana=3)
    r = g.opponents[1]
    me, them, his = g.your_life, r.life, o.life
    PP.upkeep(g, 0)
    check("E what its engines give each turn",
          (me - g.your_life, them - r.life, his - o.life, o.mana_left,
           [(b.power, b.toughness) for b in o.bodies], len(o.deck.hand)),
          (1, 1, 5, 4.0, [(1, 1)], 2))

    # -- F
    g, o = game(["Banner of Kinship"],
                bodies=[P.body(2, 2), P.body(1, 0, 1)])

    def sizes():
        return [(b.power, b.toughness) for b in OPP.pod_bodies(g, o)]
    first = sizes()
    PP.leave(g, o, o.perms[0], "destroy")
    check("F an anthem is read while it is there", (first, sizes()),
          ([(3, 3), (2, 1)], [(2, 2)]))

    # -- G
    heirloom = "Hero's Heirloom"
    g, o = game([heirloom, "Rancor"], bodies=[P.body(2, 2), P.body(3, 3)],
                mana=2)

    def attack():
        bodies = OPP.pod_bodies(g, o)
        return [(b.power, b.toughness) for b in PP.armed(
            g, o, bodies, list(range(len(bodies))))]
    one, two = attack(), attack()
    left = o.mana_left
    OPP.kill_pod_bodies(g, o, lambda b: b.power == 3)
    three = attack()
    after = names(o)
    o.mana_left = 2.0
    check("G what its creatures wear", (one, two, left, three, after, attack()),
          ([(2, 2), (7, 4)], [(2, 2), (7, 4)], 0.0, [(2, 2)], [heirloom],
           [(4, 3)]))

    # -- H
    ingot, elixir = "Darksteel Ingot", "Thousand-Year Elixir"
    study, signet = "Rhystic Study", "Arcane Signet"
    g, o = game([ingot, elixir, study, signet])
    died = []
    g.on_pod_permanent_died = lambda o, p: died.append(p.mv)
    p = {q.card.name: q for q in o.perms}
    done = [PP.leave(g, o, p[ingot], "destroy"),
            PP.leave(g, o, p[elixir], "destroy"),
            PP.leave(g, o, p[signet], "exile")]
    kept = names(o)
    done.append(p[ingot] in o.perms and PP.leave(g, o, p[ingot], "exile"))
    check("H how each leaves", (done, kept, names(o), died),
          ([False, True, True, True], [ingot, study], [study], [3]))

    # -- I
    walker, small = "Elspeth, Sun's Champion", "Niko Aris"
    every = [walker, elixir, signet, small, study]

    def swept(card, scope):
        g, o = game(every)
        real, OPP.gyre_x = OPP.gyre_x, lambda g: 3
        try:
            PP.sweep(g, card and CARDS[card], scope)
        finally:
            OPP.gyre_x = real
        return names(o)

    def left_of(*them):
        return sorted(them)
    check("I each sweeper takes what it names",
          (swept("Ondu Inversion", "nonland"), swept("Culling Ritual", "mv2"),
           swept("Ultima", "artifacts_creatures"),
           swept(None, "artifacts_enchantments"),
           swept("Immolating Gyre", "damage_x"),
           swept("Damnation", None)),
          ([], left_of(walker, elixir, small, study),
           left_of(walker, small, study), left_of(walker, small),
           left_of(walker, elixir, signet, study), left_of(*every)))

    # -- J
    def farewell(theirs, mine):
        g, o = game(theirs)
        for n in mine:
            g.board.append(EN.Permanent(card=CARDS[n], sick=False))
        card = CARDS["Farewell"]
        modes, gate = PP.modes(g, card), PP.gate(g, card)
        OPP.resolve_own_wipe(g, card=card)
        return modes, gate[0] > 0, gate[1] > 0, names(o), len(g.board)
    check("J Farewell's other modes",
          (farewell([ingot, elixir, study], ["Sol Ring"]),
           farewell([signet, walker], ["Sol Ring", "Arcane Signet"])),
          (("AE", True, True, [], 0),
           ("", False, False, left_of(walker, signet), 2)))

    # -- K
    def answer(theirs, policy="engines"):
        g, o = game(theirs, answer_permanents=policy)
        card = CARDS["Beast Within"]
        held_up = OPP.hold_answer(g, card)
        n = OPP.answer_pieces(g, card.name, OPP.ANSWERS[card.name])
        return held_up, n, names(o)
    check("K a spare answer takes an engine",
          (answer([study, tithe, elixir]), answer([elixir, signet]),
           answer([study], "off"), answer([elixir, signet], "all"),
           answer(["The One Ring"])),
          ((False, 1, left_of(elixir, study)),
           (True, 0, left_of(elixir, signet)),
           (True, 0, [study]), (False, 1, [signet]),
           (True, 0, ["The One Ring"])))

    # -- L
    mine = [walker, elixir, tithe, signet, "Howling Mine"]

    def rival(card, lands):
        g, o = game(mine, living=2)
        opp = P.holds(g.opponents[1], card, lands=lands)
        g.pod_seat = 1
        PD.removal(g, 1)
        return names(o), held(opp)
    check("L a rival's removal",
          (rival("Disenchant", 2), rival("Fade from History", 4)),
          ((left_of(walker, elixir, signet, "Howling Mine"), []),
           ([walker], [])))

    # -- M
    g, o = game([elixir, study])
    P.holds(o, lands=5)
    hit = PP.destroy_land(g, False)
    OPP.pod_untap(g, 0)
    short = o.mana_left
    OPP.pod_edict(g)
    spared = names(o), 5 - o.deck.lands
    OPP.pod_edict(g)
    gone = names(o), 5 - o.deck.lands

    def torment(life, x):
        g, o = game([elixir, study], bodies=[P.body(2, 2)])
        o.life = float(life)
        PP.torment(g, x)
        return life - o.life, names(o), len(OPP.pod_bodies(g, o)), o.alive
    check("M a land, an edict, a Torment",
          (hit, short, spared, gone, torment(40, 3), torment(6, 4)),
          (True, 4.0, ([study], 1), ([study], 2),
           (6.0, [study], 1, True), (3.0, [], 0, True)))

    # -- N
    def attackers(free, lands):
        g, o = game(["Ghostly Prison"], living=2)
        if not free:
            P.perms(g.opponents[1], "Ghostly Prison")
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
        out = real_leave(g, o, p, fate)
        if out and p.role == "mana":
            o.gift_lands += p.a
        return out

    def free(g, o, mana):
        return [c for c in o.deck.hand if c.kind == "perm"]

    muts = {
        "a one-shot stays":
            ({"B"}, CENSUS, "read", no_spent),
        "a lost rock's mana stays":
            ({"C"}, PP, "leave", keep_mana),
        "it casts whatever it holds":
            ({"D"}, PD, "options", free),
        "its engines do nothing":
            ({"E"}, PP, "upkeep", lambda g, i: None),
        "no anthem is read":
            ({"F"}, PP, "body_shift",
             lambda g, o, extra=None: SX.Shift(*OPP.pod_pt_shift(g)[:2], ())),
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
            ({"L"}, PD, "best_of_rivals",
             lambda *a, **k: (None, None, 0.0)),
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
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
