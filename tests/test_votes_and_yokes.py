#!/usr/bin/env python3
"""The owner's batch of 2026-12-25 (§0z382): votes in the voter's own interest
(`voting.BALLOTS`, `voting.tally`), `edhmc.pod_yokes`, Swords' life, Call Forth
the Tempest and Sensei's Divining Top's draw.

    python -m tests.test_votes_and_yokes
    python -m tests.test_votes_and_yokes --mutate

  A  Expropriate: a voter with a 9-power creature votes time while you are no
     threat; one with a token votes money, and so does the first once you are
  B  Capital Punishment: a worthless land in hand is given before a creature;
     a creature already doomed by your votes costs nothing more
  C  Bite of the Black Rose: small creatures against its two worst cards
  D  Magister of Worth: grace for the player with the great graveyard
  E  Council's Judgment: a permanent at a time, never yours, nobody its own,
     and every one tied for the most goes
  F  Vault 11 with no creature anywhere: everybody draws
  G  Trial of a Time Lord: guilty, the card is on the bottom of its library;
     the Saga gone, it is back; its owner alone votes innocent
  H  Trap the Trespassers: a stun counter a vote, one off at each untap step
  I  Swords to Plowshares: its controller gains the power it had
  J  Reap: X is one opponent's black permanents, Rendmaw's Birds included
  K  Lignify: 0/4, no keyword, no text; the Aura gone, it is what it was; the
     creature gone, the Aura is in your graveyard and the card in its owner's
  L  Hall of Gemstone: in your turn its Islands make green, so no blue spell;
     in its own, the colour that casts its hand; a rock is no land; gone, blue
  M  Angelic Arbiter: big attackers, no spell; small ones and a hand, no attack
  N  Call Forth the Tempest: two cascades below 8, and damage for them and for
     what was cast before it; a countered one still cascades
  O  Sensei's Divining Top's draw: the card is in hand, Top is off the
     battlefield and is the card drawn next -- karlov and lorehold
  P  in response to its removal and to a wrath; not once it is tapped
  Q  a land it knows is on top, with a land drop and no land in hand; not a
     card no spin put there; not with Lorehold out
  R  no hand to rummage: Top's draw is the turn's first, and a miracle

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets: `main`.
"""
import dataclasses
import random
import sys

import edhmc.engine as EN
import edhmc.lorehold as LH
import edhmc.opponents as OPP
import edhmc.pod_colours as CO
import edhmc.pod_decks as PD
import edhmc.pod_gifts as GF
import edhmc.pod_yokes as YO
import edhmc.rendmaw as RM
import edhmc.tivit as TV
import edhmc.voting as V
from edhmc.decks import azusa_v1, lorehold_v17, rendmaw_v12, shilgengar_v1
from edhmc.experiment import DEFAULT_CFG
from edhmc.registry import DECKS
from tests import test_pod_decks as T
from tests.test_card_clauses import YOURS, mine, table
from tests.test_pod_colours import beast as black_beast
from tests.test_pod_statics import beast

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CARD = T.CARD
MODULES = {"azusa": azusa_v1, "lorehold": lorehold_v17,
           "rendmaw": rendmaw_v12, "shilgengar": shilgengar_v1}
THEIRS = {}
for _m in MODULES.values():
    for _c in _m.build()[0]:
        THEIRS.setdefault(_c.name, _c)
TOP = next(c for c in lorehold_v17.build()[0] if c.name == EN.TOP)
HUGE = beast("Huge", 9, 9, 9)
SMALL = beast("Small", 1, 1, 1)
BEAR = beast("Bear", 2, 2, 2)
FLIER = beast("Flier", 4, 4, 5, kws=("flying", "trample"),
              effects=(("turn", "draw", 1),))


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(engine, living=1, bodies=(), board=(), **cfg):
    """A game of `engine`'s with an empty table, as `T.game` clears one."""
    deck, cmd = MODULES[engine].build()
    mod = DECKS[engine].engine_module
    cls = next(c for c in vars(mod).values()
               if isinstance(c, type) and issubclass(c, EN.BaseGame)
               and c.__module__ == mod.__name__ and hasattr(c, "turn_main1"))
    seed = (random.Random(1), 1) if engine == "rendmaw" else (1,)
    g, o = T.game(g=cls(list(deck), cmd, dict(DEFAULT_CFG, **cfg), *seed),
                  living=living, lands=0)
    g.graveyard, g.commander_cast, g.hand = [], False, []
    for c in bodies:
        T.give(o, c.body)
    for n in board:
        put(g, n)
    g.library = [spell(f"L{k}", 3) for k in range(20)]
    return g, o


def put(g, name):
    p = (EN.Permanent(card=THEIRS.get(name) or YOURS[name], sick=False)
         if isinstance(name, str) else name)
    g.board.append(p)
    return p


def spell(name, mv, kind="Sorcery"):
    return EN.Card(name=name, types=frozenset({kind}), cost={"gen": mv},
                   priority=mv)


def land(name="Plains"):
    return EN.Card(name=name, types=frozenset({"Land"}), is_land=True,
                   produces=frozenset("W"))


def bodies_of(*lists, **cfg):
    """Tivit's game, each opponent with its list of creatures."""
    g, _o = table("tivit", living=len(lists), **cfg)
    for o, cards in zip(g.opponents, lists):
        for c in cards:
            T.give(o, c.body)
    return g


def named(o):
    return [b.card.name for b in o.bodies]


def run_cases():
    PASS.clear(), FAIL.clear()
    votes_cases()
    yoke_cases()
    own_cases()
    top_cases()
    return set(FAIL)


def votes_cases():
    out = []
    for threat in (6.0, 60.0):
        g = bodies_of([HUGE], [SMALL])
        g.board.append(mine("Horror", 2, 2, threat=threat))
        out.append([V.BALLOTS["expropriate"](g, o) for o in OPP.living(g)])
    check("A Expropriate, money?", out, [[False, True], [True, True]])

    g = bodies_of([HUGE] * 4, [SMALL] * 4, [HUGE])
    for o in g.opponents:
        o.deck.lands = 9
    g.opponents[0].deck.hand = [CARD["Island"]]
    g.opponents[1].deck.hand = [CARD["Craterhoof Behemoth"]]
    g.opponents[2].deck.hand = [CARD["Island"]]
    check("B Capital Punishment, taxes?",
          [V.BALLOTS["capital"](g, o) for o in OPP.living(g)],
          [True, False, False])

    g = bodies_of([SMALL], [BEAR] * 6, [HUGE])
    for o in g.opponents:
        o.deck.lands, o.deck.hand = 9, [CARD["Counterspell"]] * 2
    check("C Bite, sickness?", [V.BALLOTS["bite"](g, o)
                                for o in OPP.living(g)], [True, False, True])

    g = bodies_of([SMALL], [HUGE])
    g.opponents[0].deck.graveyard = [HUGE, HUGE]
    check("D Magister, grace?", [V.BALLOTS["magister"](g, o)
                                 for o in OPP.living(g)], [True, False])

    # Yours is on the Flier, the engine; its owner names Huge and Huge's
    # owner the Flier. With no engine out you name nothing: one vote each.
    out = []
    for first in (FLIER, HUGE):
        g = bodies_of([first], [HUGE])
        g.board.append(mine("Horror", 9, 9, threat=9.0))
        V.judgment(g, "Council's Judgment")
        out.append(([named(o) for o in g.opponents[:2]], len(g.board)))
    check("E Council's Judgment", out, [([[], ["Huge"]], 1), ([[], []], 1)])

    g = bodies_of([], [])
    for o in g.opponents:
        o.deck.library, o.deck.hand = [BEAR] * 3, []
    g.library, g.hand = [spell("Mine", 1)], []
    V.dilemma_vault(g, "Vault 11: Voter's Dilemma")
    check("F Vault 11, no creature", (
        len(g.hand), [len(o.deck.hand) for o in OPP.living(g)]), (1, [1, 1]))

    out = []
    for gone in (False, True):
        g = bodies_of([HUGE], [])
        saga = EN.Permanent(card=YOURS[TV.TRIAL], sick=False)
        g.board.append(saga)
        TV._chapter_exile(g, saga)
        o = g.opponents[0]
        out.append((named(o), [V.BALLOTS["trial"](g, r) for r in OPP.living(g)]))
        if gone:
            g.board.remove(saga)
            TV.trial_ends(g)
        else:
            o.deck.library = [SMALL]
            TV._chapter_vote(g, saga)
        out.append((named(o), any(c is HUGE for c in o.deck.library),
                    g.exiled_by[TV.TRIAL]))
    check("G Trial of a Time Lord", out, [
        ([], [True, False]), ([], True, []),
        ([], [True, False]), (["Huge"], False, [])])


def yoke_cases():
    g = bodies_of([HUGE], [BEAR], [])
    n = YO.trap(g)
    o = g.opponents[0]
    states = [list(o.body_tapped)]
    for _ in range(4):
        OPP.untap_bodies(o, 1)
        states.append(list(o.body_tapped))
    # You (one vote) and the two others name Huge; its owner names the Bear.
    check("H Trap the Trespassers", (
        n, [bool(s[0]) for s in states], g.opponents[1].body_tapped),
        (4, [True, True, True, True, False], [OPP.STUNNED]))

    g, o = table("tivit", bodies=[beast("Engine", 5, 5, 5,
                                        effects=(("turn", "draw", 1),))])
    OPP.answer_pieces(g, "Swords to Plowshares",
                      OPP.ANSWERS["Swords to Plowshares"])
    path = GF.life_for(g, "Path to Exile", HUGE.body)
    check("I Swords to Plowshares", (o.bodies, o.life, path), ([], 45.0, 0.0))

    g, o = game("rendmaw", living=2)
    g.opponents[1].goaded_birds = 1.0
    T.give(g.opponents[1], black_beast("Zombie", 2, 2, 2, colours=4).body)
    T.give(o, BEAR.body)
    g.graveyard = [spell("Best", 9), land(), spell("Next", 5), spell("Low", 1)]
    check("J Reap", sorted(c.name for c in RM.reap_picks(g)),
          ["Best", "Next"])

    out = []
    for gone in ("aura", "body"):
        g, o = game("rendmaw", bodies=[FLIER, BEAR])
        aura = put(g, "Lignify")
        ok = YO.lignify(g, aura)
        b = o.bodies[0]
        out.append((ok, b.power, b.toughness, sorted(b.kw), b.reach,
                    b.card.busy, o.creatures))
        if gone == "aura":
            g.board.remove(aura)
        else:
            OPP.kill_pod_bodies(g, o, lambda x: x is b)
        YO.lignify_check(g)
        out.append((o.bodies[0] == FLIER.body,
                    [c.name for c in o.deck.graveyard],
                    [c.name for c in g.graveyard], g.lignified))
    wood = (True, 0, 4, [], False, False, 2.0)
    check("K Lignify", out, [wood, (True, [], [], []),
                             wood, (False, ["Flier"], ["Lignify"], [])])

    g, o = game("azusa", board=["Hall of Gemstone"])
    d = o.deck
    d.coloured, d.sources = True, [2, 2, 2]
    o.mana_left, d.pool = 3.0, [2, 2, 2]
    d.hand = [CARD["Counterspell"]]
    out = []
    YO.hall(g)
    out.append(CO.can_pay(o, d.hand[0]))
    YO.hall(g, o)
    out.append(CO.can_pay(o, d.hand[0]))
    YO.hall(g)
    o.mana_left, d.sources, d.pool = 5.0, [2, 2, 2], [2, 2, 2, 2, 2]
    YO.hall(g)                                    # two of the five are rocks'
    out.append(CO.can_pay(o, d.hand[0]))
    o.mana_left, d.pool = 3.0, [2, 2, 2]
    YO.hall(g)
    g.board.clear()
    YO.hall(g)
    out.append(CO.can_pay(o, d.hand[0]))
    check("L Hall of Gemstone", out, [False, True, True, True])

    out = []
    for bodies, hand in (([HUGE, HUGE], 1), ([SMALL], 5)):
        g, o = game("shilgengar", bodies=bodies, board=["Angelic Arbiter"])
        o.deck.lands, o.mana_left = 6, 6.0
        o.deck.hand = [BEAR] * hand
        YO.arbiter(g, o)
        yoke = o.yoke
        g.pod_seat, g.turn = 0, 8
        life, was = g.your_life, g.m["arbiter_no_attack"]
        OPP.chip_damage_seat(g, 0)
        out.append((yoke, CO.can_pay(o, BEAR),
                    g.m["arbiter_no_attack"] - was,
                    g.your_life <= life))
        g.board.clear()
        YO.arbiter_gone(g, o)
        out.append((o.yoke, CO.can_pay(o, BEAR)))
    check("M Angelic Arbiter", out, [
        ("attack", False, 0, True), ("", True),
        ("cast", True, 1, True), ("", True)])


def own_cases():
    tempest = THEIRS["Call Forth the Tempest"]
    out = []
    for countered in (False, True):
        g, o = game("lorehold", bodies=[HUGE, BEAR])
        g.library = [spell("Deep", 4), land(), spell("Four", 4), land(),
                     spell("Nine", 9), spell("Three", 3)]
        LH.note_cast(g, 1)                       # a spell cast before it
        if countered:
            LH.countered_cast_triggers(g, tempest)
        else:
            LH.resolve_spell(g, tempest, 8)
        out.append((sorted(c.name for c in g.graveyard if c is not tempest),
                    [c.name for c in g.library][-1:], named(o),
                    g.m["tempest_damage"]))
    check("N Call Forth the Tempest", out, [
        (["Four", "Three"], ["Plains"], ["Huge"], 8.0),
        (["Four", "Three"], ["Plains"], ["Huge", "Bear"], 0)])


def with_top(engine, **cfg):
    if engine == "karlov":
        g, _o = table(living=1, **cfg)
        g.hand = []
        g.library = [spell(f"L{k}", 3) for k in range(20)]
    else:
        g, _o = game(engine, living=1, **cfg)
    top = EN.Permanent(card=TOP, sick=False)
    g.board.append(top)
    return g, top


def top_cases():
    out = []
    for engine in ("karlov", "lorehold"):
        g, top = with_top(engine)
        first = g.library[-1].name
        EN.tap_top(g, top, "test")
        got = ([c.name for c in g.hand], g.has(EN.TOP),
               g.library[-1] is TOP)
        g.draw(1)
        out.append((got == ([first], False, True), g.hand[-1] is TOP))
    check("O the next draw is Top", out, [(True, True), (True, True)])

    out = []
    for engine in ("karlov", "lorehold"):
        for tapped in (False, True):
            g, top = with_top(engine)
            top.tapped = tapped
            o = g.opponents[0]
            OPP.resolve_wrath(g, o, [1.0] * 9, "destroy", lambda: None,
                              lambda p: "Artifact" in p.card.types)
            out.append((len(g.hand), g.library[-1] is TOP,
                        any(c is TOP for c in g.graveyard)))
    g, top = with_top("karlov")
    top.card = dataclasses.replace(TOP, threat=9.0)
    o = g.opponents[0]
    o.deck.hand, o.mana_left, o.deck.lands = [CARD["Nature's Claim"]], 6.0, 6
    life = g.your_life
    PD.answer(g, 0, o.deck.hand[0])
    out.append((len(g.hand), g.library[-1] is top.card, g.your_life == life,
                len(o.deck.hand)))
    check("P in response to a wrath, or to its removal", out,
          [(1, True, False), (0, False, True)] * 2 + [(1, True, True, 0)])

    out = []
    for engine, known, cast in (("karlov", True, False),
                                ("karlov", False, False),
                                ("lorehold", True, False),
                                ("lorehold", True, True)):
        g, top = with_top(engine)
        g.commander_cast = cast
        g.land_drops, g.land_drops_used = 1, 0
        g.library.append(land())
        g.top_known = (id(g.library[-1]),) if known else ()
        out.append((EN.late_land_drop(g), g.library[-1] is TOP))
    check("Q a land known on top", out,
          [(True, True), (False, False), (True, True), (False, False)])

    out = []
    for mana, hand in ((3, 0), (1, 0), (3, 1)):
        g, top = with_top("lorehold")
        g.commander_cast = True
        put(g, EN.Permanent(card=lorehold_v17.build()[1], sick=False))
        g.float_mana, g.hand = mana, [land()] * hand
        g.library.append(spell("Miracle", 7))
        g.top_known = tuple(id(c) for c in g.library[-3:])
        LH.rummage_window(g, 0)
        out.append((g.m["top_taps_miracle"], g.m["miracles_cast"],
                    g.library[-1] is TOP))
    check("R Top's draw as a miracle", out,
          [(1, 1, True), (0, 0, False), (0, 1, False)])


def mutations():
    """WRITTEN BEFORE THE RUN."""
    def no(*a, **k):
        return False

    def nothing(*a, **k):
        return None
    return {
        "everybody votes against you": (set("ABCDG"), [
            (V.BALLOTS, k, lambda g, o: True) for k in list(V.BALLOTS)]),
        "nobody wants anything gone": (set("EH"), [
            (V, "wanted_gone", nothing)]),
        "nobody draws from the Vault": ({"F"}, [(PD, "they_draw", nothing)]),
        "Trial keeps what it took": ({"G"}, [(TV, "trial_ends", nothing)]),
        "one stun counter, whatever the votes": ({"H"}, [
            (OPP, "stun_body", _one_counter)]),
        "Swords gives no life": ({"I"}, [(GF, "life_for", lambda *a: 0.0)]),
        "Reap does not see the Birds": ({"J"}, [
            (RM, "black_permanents", lambda g, o: sum(
                b.black for b in o.bodies))]),
        "the Aura is never looked at again": ({"K"}, [
            (YO, "lignify_check", nothing)]),
        "Hall is not in play": ({"L"}, [(YO, "hall", nothing)]),
        "every land makes the named colour, rocks too": ({"L"}, [
            (YO, "_landed", lambda o: [
                m | YO.LAND | m << YO.OWN if not m & YO.LAND else m
                for m in CO.sync(o)])]),
        "the Arbiter binds nobody": ({"M"}, [(YO, "arbiter", nothing)]),
        "no cascade": ({"N"}, [(LH, "cascade", nothing)]),
        "the first cascade only": ({"N"}, [(LH, "cascades", _one_cascade)]),
        "Top stays on the battlefield": (set("OPQR"), [
            (EN, "top_goes_up", nothing)]),
        "Top is not saved": ({"P"}, [(EN, "top_saved", no)]),
        "the pilot taps for a card it does not know": ({"Q"}, [
            (EN, "top_card_known", lambda g: g.library[-1])]),
        "no miracle off Top": ({"R"}, [(LH, "top_miracle", no)]),
    }


_STUN = OPP.stun_body


def _one_counter(g, o, k, counters=1):
    return _STUN(g, o, k)


def _one_cascade(g, card):
    if card.name == "Call Forth the Tempest":
        LH.cascade(g, card.free_mv)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    muts = mutations()
    bad = 0
    for label, (want, patches) in muts.items():
        print(f"-- {label}")
        old = [(w, n, w[n] if isinstance(w, dict) else getattr(w, n))
               for w, n, _f in patches]

        def put_back(w, n, f):
            if isinstance(w, dict):
                w[n] = f
            else:
                setattr(w, n, f)
        for w, n, f in patches:
            put_back(w, n, f)
        try:
            broke = run_cases()
        finally:
            for w, n, f in old:
                put_back(w, n, f)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
