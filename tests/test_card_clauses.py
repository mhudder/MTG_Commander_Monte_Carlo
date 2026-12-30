#!/usr/bin/env python3
"""The free mulligan's two-land hand, and seven cards' missing clauses (§0z372).

    python -m tests.test_card_clauses
    python -m tests.test_card_clauses --mutate   # 9 mutations, exact sets

CASES
  A  the free seven: two lands and nothing cheap goes back; with a cheap rock,
     or three cheap spells, it stays; one that costs a card stays; the knob
  B  Authority of the Consuls, Blind Obedience: an opponent's creature enters
     tapped, without them not, and the census reads the same cards the same
  C  you take the strongest creature; without one the best rock; else a land;
     never what is another player's
  D  Expropriate, every opponent against you: one turn and three permanents
  E  Magister of Worth's grace: each player's creature cards, and only those
  F  a vow counter: it does not attack you, kills you with nobody, attacks a
     rival, and is still there when its size changes
  G  Trial of a Time Lord II takes a creature; I does it as it is cast
  H  the Jitte kills an engine creature its counters reach and gains life with
     the rest; a plain creature, or one too tough, is all life
  I  Vito's lifelink for two attackers; the Guildmage's for one, then her
     drain; the drain at once when an attacker has lifelink; the knob
  J  the drain: each opponent loses what you gain, this turn only; with
     Exquisite Blood it is the loop

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  every two-land hand works                 -> A
  nothing of yours taps                     -> B
  you take nothing                          -> C, D
  grace returns nothing                     -> E
  no vow                                    -> F
  chapter II is blind                       -> G
  the Jitte only gains life                 -> H
  no lifelink ability                       -> I
  no drain waits                            -> J
"""
import sys
from types import SimpleNamespace

import edhmc.engine as EN
import edhmc.karlov as KV
import edhmc.opponents as OPP
import edhmc.pod_copies as CP
import edhmc.pod_decks as PD
import edhmc.pod_kills as KL
import edhmc.pod_statics as SX
import edhmc.pod_theft as TH
import edhmc.tivit as TV
from edhmc import attach as AT
from edhmc.decks import karlov_v2 as KD
from edhmc.decks import tivit_v1 as TD
from edhmc.experiment import DEFAULT_CFG
from tests import test_pod_decks as T
from tests.test_pod_statics import beast, thing

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
KDECK, KCMD = KD.build()
TDECK, TCMD = TD.build()
YOURS = {c.name: c for c in [*KDECK, *TDECK]}
ENGINE = beast("Engine", 2, 2, 3, effects=(("turn", "draw", 1),))
PLAIN = beast("Plain", 2, 2, 3)
ROCK = thing("Rock", role="mana", types="A", a=2)
SWAMP = EN.Card(name="Swamp", types=frozenset({"Land"}), is_land=True,
                produces=frozenset("WB"))


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def mine(name=None, p=2, t=2, **kw):
    if name in YOURS:
        return EN.Permanent(card=YOURS[name], sick=False)
    return EN.Permanent(card=EN.Card(
        name=name or "Bear", types=frozenset({"Creature"}), power=p,
        toughness=t, cost={"gen": 2}, **kw), sick=False)


def table(engine="karlov", living=1, bodies=(), board=(), mana=0, **cfg):
    """`T.game` for your engine: the first opponent holds `bodies`."""
    cfg = dict(DEFAULT_CFG, **cfg)
    g = (KV.KarlovGame(list(KDECK), KCMD, cfg, 1) if engine == "karlov" else
         TV.TivitGame(list(TDECK), TCMD, cfg, 1))
    g, o = T.game(g=g, living=living, lands=0)
    g.graveyard, g.commander_cast = [], False
    for c in bodies:
        T.give(o, c.body)
    g.board.extend(mine(n) if isinstance(n, str) else n for n in board)
    g.board.extend(EN.Permanent(card=SWAMP, sick=False) for _ in range(mana))
    return g, o


def hand(kept, first, **cfg):
    """Is the seven `first` kept? `kept`: it is the free one."""
    land = SWAMP
    pick = {"L": land, "S": EN.Card(name="Six", types=frozenset({"Sorcery"}),
                                    cost={"gen": 6}),
            "c": EN.Card(name="Two", types=frozenset({"Sorcery"}),
                         cost={"gen": 2}),
            "r": EN.Card(name="Rock", types=frozenset({"Artifact"}),
                         cost={"gen": 2}, mana_ability=(1, frozenset("C")))}
    todo = [first] if kept else ["SSSSSSS", first]
    todo = [[pick[x] for x in h] for h in [*todo, "LLLLSSS"]]
    g = SimpleNamespace(hand=[], library=[], cfg=cfg)

    def deal(library):
        library[:] = todo.pop(0)
    g.rng = SimpleNamespace(shuffle=deal)
    deal(g.library)
    EN.london_mulligan(g)
    return len(todo) == 1


def tapped(name):
    g, o = table(board=[name] if name else [])
    PD.enter(g, o, PLAIN)
    return o.body_tapped == [True]


def take(*bodies, perms=(), lands=0):
    g, o = table("tivit", bodies=bodies)
    for c in perms:
        p = PD.PP.PodPerm(c.data)
        p.card = c
        o.perms.append(p)
    o.deck.lands = lands
    TH.to_you(g, o)
    return ([p.card.name for p in g.board], len(o.bodies), len(o.perms),
            o.deck.lands, len(o.deck.graveyard))


def jitte(card):
    g, o = table(bodies=[card], board=["Umezawa's Jitte", mine()])
    AT.attach(g, g.board[0], g.board[1])
    life = g.your_life
    KV.jitte_combat(g, [g.board[1]])
    return len(o.bodies), g.your_life - life


def swing(*names, mana, links=0, **cfg):
    g, o = table(board=[*names, *(mine(p=3 + k, lifelink=k < links)
                                  for k in range(2))], mana=mana, **cfg)
    bears = [p for p in g.board if p.card.name == "Bear"]
    got = KV.lifelink_abilities(g, bears, set())
    return ([id(p) in got for p in bears], g.m["vizkopa_drains"])


def run_cases():
    PASS.clear()
    FAIL.clear()
    check("A the free seven with two lands",
          [hand(True, "LLSSSSS"), hand(True, "LLccSSS"),
           hand(True, "LLrSSSS"), hand(True, "LLcccSS"),
           hand(True, "LLLSSSS"), hand(False, "LLSSSSS"),
           hand(True, "LLSSSSS", free_mulligan_two_lands=True)],
          [False, False, True, True, True, True, True])

    census = {n: "".join(e[2] for e in next(
        c for c in PD.cards() if c.name == n).effects.get("static", [])
        and [("",) + e for e in next(c for c in PD.cards() if c.name == n)
             .effects["static"] if e[0] == "tapped"])
        for n in SX.YOUR_TAPPERS}
    check("B their creatures enter tapped",
          (tapped(None), [tapped(n) for n in ("Authority of the Consuls",
                                              "Blind Obedience")],
           census == SX.YOUR_TAPPERS), (False, [True, True], True))

    big = beast("Big", 6, 6, 6)
    stolen = beast("Yours Once", 9, 9, 9)
    stolen = stolen.body._replace(card=TH._taken(stolen, None))
    g, o = table("tivit", bodies=[PLAIN])
    T.give(o, stolen)
    TH.to_you(g, o)
    check("C what you take",
          [take(PLAIN, big, perms=[ROCK], lands=3),
           take(perms=[ROCK, thing("Rug")], lands=3), take(lands=3), take(),
           [p.card.name for p in g.board]],
          [(["Stolen Big"], 1, 1, 3, 0), (["Stolen Rock"], 0, 1, 3, 0),
           (["Stolen land"], 0, 0, 2, 0), ([], 0, 0, 0, 0),
           ["Stolen Plain"]])

    g, o = table("tivit", living=3, opp_vote_policy="adversarial")
    for r in g.opponents:
        T.give(r, PLAIN.body)
    TV.resolve(g, YOURS["Expropriate"])
    check("D Expropriate", (g.extra_turns, g.m["you_stole"],
                            sum(len(r.bodies) for r in g.opponents)),
          (1, 3, 0))

    g, o = table("tivit", living=2)
    o.deck.graveyard = [PLAIN, ROCK]
    g.graveyard = [mine("Dead Bear").card, YOURS["Expropriate"]]
    CP.grace(g)
    check("E grace", ([b.card.name for b in o.bodies], len(o.deck.graveyard),
                      [p.card.name for p in g.board], len(g.graveyard)),
          (["Plain"], 1, ["Dead Bear"], 1))

    g, o = table("tivit", living=2, bodies=[beast("Giant", 50, 5, 5)],
                 rival_combat=True)
    big = OPP.pod_bodies(g, o)
    free = KL.paid_for(g, o, big, [0], "you")
    OPP.vow(o, 0)
    r = g.opponents[1]
    OPP._reshift(o, (1, 1, *OPP.NO_SHIFT[2:]))
    big = o.bodies
    check("F the vow", (free, KL.paid_for(g, o, big, [0], "you"),
                        KL.paid_for(g, o, big, [0], r), big[0].power,
                        KL.lethal(g, o, ["you", r]) is r),
          ([0], [], [0], 51, True))

    got = []
    for chapter in (1, 2):
        g, o = table("tivit", bodies=[PLAIN])
        p = mine("Trial of a Time Lord")
        TV.TIVIT_CHAPTERS[p.card.name][chapter](g, p)
        got.append(len(o.bodies))
    check("G Trial of a Time Lord", got, [1, 0])

    check("H the Jitte", [jitte(ENGINE), jitte(PLAIN),
                          jitte(beast("Tough", 2, 3, 3, effects=(
                              ("turn", "draw", 1),))),
                          jitte(beast("Small", 1, 1, 1, effects=(
                              ("turn", "draw", 1),)))],
          [(0, 0), (1, 4), (1, 4), (0, 2)])

    V, Z = "Vito, Thorn of the Dusk Rose", "Vizkopa Guildmage"
    check("I the lifelink abilities",
          [swing(V, mana=5), swing(V, mana=4), swing(Z, mana=3),
           swing(Z, mana=6), swing(Z, mana=3, links=1),
           swing(V, Z, mana=8, lifelink_abilities=False)],
          [([True, True], 0), ([False, False], 0), ([False, True], 0),
           ([False, True], 1), ([False, False], 1), ([False, False], 0)])

    g, o = table(living=2)
    g.vizkopa_drains = (g.turn, 1)
    life = [r.life for r in g.opponents[:2]]
    KV.gain_life(g, 5)
    lost = [a - r.life for a, r in zip(life, g.opponents)]
    g.turn += 1
    KV.gain_life(g, 5)
    after = [a - r.life for a, r in zip(life, g.opponents)]
    g2, _o = table(living=2, board=["Exquisite Blood"])
    g2.vizkopa_drains = (g2.turn, 1)
    KV.gain_life(g2, 1)
    check("J the drain", (lost, after, g.result, g2.result),
          ([5, 5], [5, 5], None, "win"))
    return set(FAIL)


def main():
    if not MUTATE:
        print("Card clauses and the free mulligan (§0z372)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    chapters = TV.TIVIT_CHAPTERS["Trial of a Time Lord"]
    muts = {
        "every two-land hand works":
            ({"A"}, EN, "two_lander_works", lambda h: True),
        "nothing of yours taps": ({"B"}, SX, "YOUR_TAPPERS", {}),
        "you take nothing": ({"C", "D"}, TH, "to_you", lambda g, o, *a: False),
        "grace returns nothing": ({"E"}, CP, "grace", lambda g: None),
        "no vow": ({"F"}, OPP, "vow", lambda o, k: None),
        "chapter II is blind":
            ({"G"}, TV, "TIVIT_CHAPTERS",
             {"Trial of a Time Lord": {**chapters, 2: chapters[1]}}),
        "the Jitte only gains life":
            ({"H"}, KV, "jitte_shrink", lambda g: None),
        "no lifelink ability":
            ({"I"}, KV, "lifelink_abilities", lambda g, a, granted: granted),
        "no drain waits": ({"J"}, KV, "vizkopa_drains", lambda g: 0),
    }
    wrong = 0
    for label, (want, where, name, new) in muts.items():
        print(f"-- {label}")
        old = getattr(where, name)
        setattr(where, name, new)
        try:
            broke = run_cases()
        finally:
            setattr(where, name, old)
        ok = broke == want
        wrong += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - wrong} passed, {wrong} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
