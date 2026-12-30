#!/usr/bin/env python3
"""Pin the card screen's leaders, eighteen candidates in seven decks (§0z388).

    python -m tests.test_screen_leaders
    python -m tests.test_screen_leaders --mutate   # 17 mutations, exact sets

Oracle text from api.scryfall.com, 2026-12-26, verbatim on each Proposal.

CASES
  AZ1  Primeval Bounty: a creature spell makes a 3/3 Beast, a noncreature one
       puts three counters on a creature
  AZ2  Primeval Bounty: 3 life for a land entering
  AZ3  Lumra: four milled, and every graveyard land enters tapped with its
       landfall; she is as big as your lands
  SH1  Angel of Invention: +1/+1 for the others, not for herself
  SH2  her fabricate is two Servos by default
  SH3  Linvala behind on life and creatures: 5 life and an Angel; ahead on
       both: neither
  SH4  Angel of Destiny: her unblocked 4 damage gives you and that player 4
       each; another creature's damage does too
  SH5  her end step at 55 life ends the player she attacked and no other; at
       54, nobody; with her gone, nobody
  SH6  once she would end a player she attacks the one with the most life
  TV1  Alela: a Faerie for an artifact and for an enchantment, none for an
       instant; the Faerie is 2/1, she is 2/3
  TV2  Teysa: a Clue for each LIVING opponent that lost life this turn
  TV3  a Clue used makes a Spirit, once each turn
  TV4  Ethereal Investigator: a Clue an opponent, and a Spirit for the second
       card drawn in a turn, the first drawn before it came
  LH1  Dance with Calamity: three 3-drops cast free; two 7-drops are 14, a
       bust, and nothing is cast
  LH2  Impulsivity casts the best instant or sorcery in the graveyard, exiled
  LH3  Increasing Devotion: five Humans from hand, ten by flashback
  LH4  Dance with Calamity is not cast into the last 15 cards
  RM1  Poison-Tip Archer: another creature of yours dying costs each opponent
       1, so does one of theirs, and its own death costs nobody
  RM2  Creakwood Liege: a black Bird +1/+1, a black and green Insect +2/+2, a
       colourless Wurm and itself nothing, Dryad Arbor +1/+1
  RM3  its Worm in your upkeep, a 3/3 beside it
  RM4  every token `rendmaw.py` and `run_etb` make, and every kind the pod's
       removal gives you, has a colour on record
  RM5  the lethal death step counts the Archer
  HO1  Adeline: power is your creatures, herself included; toughness 4
  HO2  she stays home and one creature attacks: a tapped, attacking Human for
       each living opponent
  DL1  Doubling Season: a Saga enters with two lore counters, I and II resolve
  DL2  the turn-based counter is still one
  DL3  Dathon's {2} puts two
  DL4  tokens and +1/+1 counters doubled
  DL5  a Saga two counters from its end is one the sink leaves alone

MUTATIONS, WRITTEN BEFORE THE FIRST RUN, exact sets:
  Primeval Bounty hears no spell            -> AZ1
  Lumra returns nothing                     -> AZ3
  the anthem reaches its own Angel          -> SH1
  fabricate takes the counters              -> SH2
  combat damage tells Destiny nothing       -> SH4
  nobody can be made to lose                -> SH5
  destiny_aim off                           -> SH6
  Alela hears nothing                       -> TV1
  "each turn" ignored                       -> TV3, TV4
  calamity_stop 99                          -> LH1
  a graveyard cast is not remembered        -> LH3
  the Archer sees itself die                -> RM1
  a black and green creature is only black  -> RM2, RM3
  Adeline is a stranger                     -> HO1, HO2
  Doubling Season is out of the lore rules  -> DL1, DL3
  the turn-based counter is doubled         -> DL1, DL2
  Doubling Season does nothing              -> DL1, DL3, DL4, DL5

UNMUTATED (§0z15): AZ2, SH3, TV2, LH2, LH4, RM4 and RM5 are inline readings a
mutation would restate; each has its own negative inside the case, or (RM4,
RM5) reads the source and the drain table.
"""
import ast
import inspect
import itertools
import random
import sys

import edhmc.actions as AC
import edhmc.azusa as AZ
import edhmc.engine as EN
import edhmc.house as HO
import edhmc.keywords as KW
import edhmc.lorehold as LH
import edhmc.rendmaw as RM
import edhmc.saga as SA
import edhmc.sagas as S
import edhmc.shilgengar as SH
import edhmc.tivit as TV
from edhmc import opponents as OPP
from edhmc import pod_decks as PD
from edhmc.decks import (azusa_v1, dathonlist_v1, house_v1, lorehold_v17,
                         rendmaw_v12, shilgengar_v1, tivit_v1)
from edhmc.engine import Card, Permanent
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
EXTRA = {}
BUILT = {m: m.build() for m in (azusa_v1, dathonlist_v1, house_v1,
                                lorehold_v17, rendmaw_v12, shilgengar_v1,
                                tivit_v1)}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def cfg(**kw):
    return dict(DEFAULT_CFG, turns=20, **{**EXTRA, **kw})


def bare(g):
    """An empty board and hand, turn 6, three opponents at 40."""
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.turn = 6
    for o in g.opponents:
        o.life = 40.0
    return g


def game(cls, module, **kw):
    EN.begin_game()
    deck, cmd = BUILT[module]
    return bare(cls(list(deck), cmd, cfg(**kw), 1))


def put(g, card, **kw):
    p = Permanent(card=card, sick=False, **kw)
    if p.is_token:
        p.base_p, p.base_t = card.power, card.toughness
    g.board.append(p)
    return p


def bear(name="Bear", p=2, t=2, **kw):
    return Card(name=name, types=frozenset({"Creature"}), power=p, toughness=t,
                cost={"gen": 2}, **kw)


def spell(kind, mv, name):
    return Card(name=name, types=frozenset({kind}), cost={"gen": mv})


def land(name="Forest", c="G"):
    return Card(name=name, types=frozenset({"Land"}), is_land=True,
                produces=frozenset({c}))


def named(g, name):
    return [p for p in g.board if p.card.name.startswith(name)]


def size(g, p):
    return g.power_of(p), g.toughness_of(p)


# ---------------------------------------------------------------- azusa
def azusa():
    def g_(**kw):
        return game(AZ.AzusaGame, azusa_v1, **kw)
    BOUNTY, LUMRA = azusa_v1.PRIMEVAL_BOUNTY, azusa_v1.LUMRA
    g = g_()
    put(g, BOUNTY)
    b = put(g, bear())
    g.spell_cast(spell("Sorcery", 2, "A sorcery"))
    first = b.counters, len(named(g, "Beast"))
    g.spell_cast(bear("Another"))
    check("AZ1 counters for a sorcery, a Beast for a creature",
          (first, [size(g, p) for p in named(g, "Beast")]), ((3, 0), [(3, 3)]))
    g = g_()
    put(g, BOUNTY)
    life = g.your_life
    c = land()
    g.make_permanent(c)
    g.land_entered(c, played=True)
    check("AZ2 three life a land", g.your_life - life, 3)
    g = g_()
    g.library = [spell("Sorcery", 9, f"F{i}") for i in range(20)] + [
        land(), spell("Sorcery", 2, "x"), land(), spell("Sorcery", 2, "y")]
    g.graveyard = [land()]
    put(g, land())
    lumra = put(g, LUMRA)
    put(g, BOUNTY)
    life = g.your_life
    g.lumra_enters()
    check("AZ3 three lands back, tapped, each a landfall; she is 4/4",
          (len(g.library), sum(p.tapped for p in g.board if p.card.is_land),
           sum(1 for x in g.graveyard if x.is_land), size(g, lumra),
           g.your_life - life), (20, 3, 0, (4, 4), 9))


# ----------------------------------------------------------- shilgengar
def shilgengar():
    def g_(**kw):
        return game(SH.ShilgengarGame, shilgengar_v1, **kw)
    DESTINY, INVENTION, LINVALA = (shilgengar_v1.ANGEL_OF_DESTINY,
                                   shilgengar_v1.ANGEL_OF_INVENTION,
                                   shilgengar_v1.LINVALA)
    g = g_()
    a, b = put(g, INVENTION), put(g, bear())
    check("SH1 the bear 3/3, the Angel 2/1", (size(g, b), size(g, a)),
          ((3, 3), (2, 1)))
    g = g_()
    a = put(g, INVENTION)
    g.screen_etb(a)
    check("SH2 two Servos, no counters",
          (len(named(g, "Servo")), a.counters), (2, 0))
    seen = []
    for mine, theirs in ((20.0, 5.0), (60.0, 0.0)):
        g = g_()
        g.your_life = mine
        for o in g.opponents:
            o.creatures = theirs
        p = put(g, LINVALA)
        g.screen_etb(p)
        seen.append((g.your_life - mine, len(named(g, "Angel token"))))
    check("SH3 behind: 5 life and an Angel; ahead: neither",
          seen, [(5.0, 1), (0.0, 0)])

    def swing(life=30.0, lives=(10.0, 40.0, 40.0), extra=(), **kw):
        g = g_(**kw)
        g.your_life = life
        for o, n in zip(g.opponents, lives):
            o.life, o.creatures = n, 0.0
        att = [put(g, DESTINY)] + [put(g, c) for c in extra]
        OPP.combat_damage(g, att)
        return g, att
    g, _ = swing(lives=(40.0, 40.0, 40.0))
    g.destiny_damage()
    one = g.your_life, sorted(o.life for o in g.opponents)
    g, _ = swing(lives=(40.0, 40.0, 40.0),
                 extra=(bear("Flier", 3, 3, flying=True),))
    g.destiny_damage()
    check("SH4 four each for her, three more for the other",
          (one, g.your_life, sorted(o.life for o in g.opponents)),
          ((34.0, [40.0, 40.0, 40.0]), 37.0, [40.0, 40.0, 40.0]))
    seen = []
    for life, stays in ((55.0, True), (54.0, True), (55.0, False)):
        g, (angel, *_rest) = swing(destiny_aim=False)
        g.destiny_damage()
        g.your_life = life
        if not stays:
            g.board.remove(angel)
        g.destiny_end()
        seen.append([o.alive for o in g.opponents])
    check("SH5 at 55 life the attacked player loses, else nobody",
          (sorted(seen[0]), seen[1], seen[2]),
          ([False, True, True], [True] * 3, [True] * 3))
    hit = []
    for life in (30.0, 52.0):
        g, _ = swing(life=life, lives=(3.0, 20.0, 35.0))
        hit.append([o is g.opponents[2] for o, grp in g.attacked if grp])
    check("SH6 short of the life, the plan's target; there, the healthiest",
          hit, [[False], [True]])


# ---------------------------------------------------------------- tivit
def tivit():
    def g_(**kw):
        g = game(TV.TivitGame, tivit_v1, **kw)
        g.pod_seat = None
        return g
    ALELA, TEYSA, INV = (tivit_v1.ALELA, tivit_v1.TEYSA,
                         tivit_v1.ETHEREAL_INVESTIGATOR)
    g = g_()
    a = put(g, ALELA)
    for kind in ("Artifact", "Enchantment", "Instant"):
        TV.on_cast(g, spell(kind, 2, kind))
    check("TV1 two Faeries, each 2/1; Alela 2/3",
          ([size(g, p) for p in named(g, "Faerie")], size(g, a)),
          ([(2, 1), (2, 1)], (2, 3)))
    g = g_()
    put(g, TEYSA)
    for o in g.opponents[:2]:
        g.on_opponent_lost_life(o, 1)
    g.opponents[0].alive = False
    TV.teysa_end(g)
    check("TV2 two lost life, one is out: one Clue", g.tokens["Clue"], 1)
    g = g_()
    put(g, TEYSA)
    seen = []
    for turn in (6, 6, 7):
        g.turn = turn
        TV.teysa_clue_died(g)
        seen.append(len(named(g, "Spirit")))
    check("TV3 a Spirit, not a second that turn, one the next",
          seen, [1, 1, 2])
    g = g_()
    g.library = [spell("Sorcery", 9, f"F{i}") for i in range(20)]
    g.draw(1)
    put(g, INV)
    TV.investigator_enters(g)
    seen = [g.tokens["Clue"]]
    for _ in range(2):
        g.draw(1)
        seen.append(len(named(g, "Spirit")))
    check("TV4 three Clues; the second card a Spirit, the third none",
          seen, [3, 1, 1])


# ------------------------------------------------------------- lorehold
def lorehold():
    def g_(**kw):
        g = game(LH.LoreholdGame, lorehold_v17, **kw)
        g.library = [spell("Sorcery", 9, f"F{i}") for i in range(20)]
        g.dream_exile, g.treasures = [], 0
        return g
    CALAMITY, IMPULSE, DEVOTION = lorehold_v17.SCREEN_CANDIDATES
    seen = []
    for mv in (3, 7):
        g = g_()
        g.library = [spell("Artifact", mv, f"A{i}") for i in range(20)]
        LH.dance_with_calamity(g)
        seen.append((20 - len(g.library), len(named(g, "A")),
                     g.m["calamity_busts"]))
    check("LH1 three 3-drops cast; two 7-drops bust",
          seen, [(3, 3, 0), (2, 0, 1)])
    g = g_()
    small, big = spell("Sorcery", 2, "Small"), spell("Instant", 6, "Big")
    g.graveyard = [small, big]
    LH.enters_battlefield(g, IMPULSE)
    check("LH2 the six-drop cast and exiled, the two-drop left",
          (g.m["impulsivity_casts"], [c.name for c in g.graveyard]),
          (1, ["Small"]))
    g = g_()
    LH.resolve_spell(g, DEVOTION, 5)
    hand = len(named(g, "Human"))
    held = DEVOTION in g.graveyard
    for _ in range(6):
        put(g, land("Plains", "W"))
    for _ in range(6):
        put(g, land("Mountain", "R"))
    g.commander_cast = True
    LH.main_phase(g)
    check("LH3 five from hand, ten more by flashback, then exiled",
          (hand, held, len(named(g, "Human")), DEVOTION in g.graveyard),
          (5, True, 15, False))
    seen = []
    for n in (15, 16):
        g = g_()
        g.library = g.library[:n]
        seen.append(LH.pilot_may_cast(g, CALAMITY))
    check("LH4 not at 15 cards, yes at 16", seen, [False, True])


# -------------------------------------------------------------- rendmaw
def rendmaw():
    def g_():
        EN.begin_game()
        deck, cmd = BUILT[rendmaw_v12]
        g = bare(RM.Game(list(deck), cmd, cfg(), random.Random(1),
                         seed_for_pod=1))
        g.library = [spell("Sorcery", 9, f"F{i}") for i in range(20)]
        return g
    ARCHER, LIEGE = rendmaw_v12.SCREEN_CANDIDATES

    def lives(g):
        return tuple(o.life for o in g.opponents)
    g = g_()
    a, b = put(g, ARCHER), put(g, bear())
    g.board.remove(b)
    g.on_creature_death(1, b)
    other = lives(g)
    g.on_pod_creature_deaths(g.opponents[0], 2)
    theirs = lives(g)
    g.board.remove(a)
    g.on_creature_death(1, a)
    check("RM1 yours 1 each, two of theirs 2 each, its own none",
          (other, theirs, lives(g)), ((39.0,) * 3, (37.0,) * 3, (37.0,) * 3))

    g = g_()
    lord = put(g, LIEGE)
    got = [size(g, g.make_tokens(1, 2, 2, kind)[0])
           for kind in ("Bird", "Insect", "Wurm")]
    arbor = put(g, next(c for c in BUILT[rendmaw_v12][0]
                        if c.name == "Dryad Arbor"))
    check("RM2 Bird 3/3, Insect 4/4, Wurm 2/2, the Liege 2/2, Arbor 2/2",
          got + [size(g, lord), size(g, arbor)],
          [(3, 3), (4, 4), (2, 2), (2, 2), (2, 2)])
    g = g_()
    put(g, LIEGE)
    RM.upkeep(g)
    check("RM3 a Worm, 3/3 beside the Liege",
          [size(g, p) for p in named(g, "Worm")], [(3, 3)])

    made = set()
    for path, only in ((RM.__file__, None), (EN.__file__, "run_etb")):
        tree = ast.parse(open(path, encoding="utf-8").read())
        for top in ast.walk(tree):
            if only and getattr(top, "name", None) != only:
                continue
            for n in ast.walk(top):
                if (isinstance(n, ast.Call)
                        and getattr(n.func, "attr", "") == "make_tokens"
                        and len(n.args) > 3):
                    name = next((k.value.value for k in n.keywords
                                 if k.arg == "name"), n.args[3].value)
                    made.add(name)
            if only:
                break
    # ... and every kind the pod gives you, named as `pod_gifts.to_you` does.
    gifts = {(e[5] or ("gift",))[0].title() for c in PD.cards()
             for e in c.effects.get("gift", ()) if e[0] == "token"}
    # ... and every kind a keyword makes (§0z393): the fifth argument of
    # `FX.tokens`, or the names of the loop that passes it.
    kept = set()
    for mod in (AC, KW):
        for n in ast.walk(ast.parse(inspect.getsource(mod))):
            if isinstance(n, ast.Call) and getattr(
                    n.func, "attr", "") == "tokens" and len(n.args) > 4:
                kept |= {n.args[4].value} if isinstance(
                    n.args[4], ast.Constant) else {
                        "Phyrexian Germ", "Rebel", "Hero"}
    check("RM4 every token's colour is on record; makers, gifts and keywords "
          "found", (sorted((made | gifts | kept) - set(RM.TOKEN_COLOURS)),
                    len(made) > 10, "Beast" in gifts,
                    {"Army", "Servo", "Hero"} <= kept), ([], True, True, True))
    seen = []
    for archer in (False, True):
        g = g_()
        for o in g.opponents:
            o.life = 2.0
        if archer:
            put(g, ARCHER)
        for _ in range(4):
            g.make_tokens(1, 1, 1, "Saproling")
        seen.append(len(RM.altar_death_victims(g)))
    check("RM5 two tokens finish the table with the Archer, none without",
          (seen, RM.drains_out(g)), ([0, 2], True))


# ---------------------------------------------------------------- house
def house():
    def g_():
        return game(HO.HouseGame, house_v1)
    g = g_()
    a = put(g, house_v1.ADELINE)
    alone = size(g, a)
    put(g, bear())
    g.tokens(HO.ROBOT, 2)
    check("HO1 1/4 alone, 4/4 with three more",
          (alone, size(g, a)), ((1, 4), (4, 4)))
    seen = []
    for out in (0, 1):
        g = g_()
        a, b = put(g, house_v1.ADELINE), put(g, bear())
        g.opponents[0].alive = not out
        att = g.declare_attackers([b])
        humans = [p for p in g.board if p.card is HO.HUMAN]
        seen.append((len(humans), all(p.tapped for p in humans),
                     all(any(p is q for q in att) for p in humans), a.tapped))
    check("HO2 three Humans attacking, two when a player is out",
          seen, [(3, True, True, False), (2, True, True, False)])


# ----------------------------------------------------------- dathonlist
def dathonlist():
    cards = {c.name: c for c in BUILT[dathonlist_v1][0]}
    SEASON = dathonlist_v1.DOUBLING_SEASON
    TIDE = dathonlist_v1.THE_HUNGER_TIDE_RISES

    def g_(*more, season=True):
        g = game(SA.SagaGame, dathonlist_v1)
        g.lore = {}
        if season:
            g.make_permanent(SEASON, sick=False)
        for c in more:
            g.make_permanent(c, sick=False)
        return g

    def tide(g):
        p = g.make_permanent(TIDE, sick=False)
        g.etb(p)
        return p
    g = g_()
    p = tide(g)
    n = len(named(g, "Insect"))
    plain = g_(season=False)
    q = tide(plain)
    check("DL1 two lore counters, chapters I and II, two Insects each",
          (S.lore_of(g, p), n, S.lore_of(plain, q),
           len(named(plain, "Insect"))), (2, 4, 1, 1))
    was = S.lore_of(g, p)
    S.precombat_main(g)
    check("DL2 the turn-based counter is one", S.lore_of(g, p) - was, 1)
    seen = []
    for season in (False, True):
        g = g_(BUILT[dathonlist_v1][1], land("Island", "U"),
               land("Island", "U"), season=season)
        saga = g.make_permanent(cards["The Mending of Dominaria"], sick=False)
        long = g.make_permanent(TIDE, sick=False)
        g.lore = {id(long): 1}
        g.board.remove(saga)
        g.dathon_step()
        seen.append((g.m["dathon_lore"], S.lore_of(g, long)))
    check("DL3 Dathon's {2} puts one, or two", seen, [(1, 2), (1, 3)])
    g = g_()
    b = g.make_permanent(bear(), sick=False)
    g.add_counters(b, 3)
    check("DL4 two tokens for one, six counters for three",
          (len(g.tokens(SA.KNIGHT, 1)), b.counters), (2, 6))
    seen = []
    for season in (False, True):
        g = g_(season=season)
        p = g.make_permanent(TIDE, sick=False)
        g.lore = {id(p): 2}
        seen.append(g.dathon_skips(p))
    check("DL5 at two of four: taken, or left with Doubling Season",
          seen, [False, True])


def run_cases():
    PASS.clear()
    FAIL.clear()
    for part in (azusa, shilgengar, tivit, lorehold, rendmaw, house,
                 dathonlist):
        part()
    return set(FAIL)


def main():
    global EXTRA
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    ticks = itertools.count()
    watching, colours, put_lore = OPP.watching, RM.creature_colours, S.put_lore

    def mill_only(self):
        for _ in range(4):
            self.graveyard.append(self.library.pop())

    def deaf(self):
        self.destiny_marks = [(p, o) for o, grp in self.attacked for p in grp
                              if p.card.name == SH.DESTINY]

    muts = {
        "Primeval Bounty hears no spell": (
            {"AZ1"}, {}, [(AZ, "BOUNTY", "x")]),
        "Lumra returns nothing": (
            {"AZ3"}, {}, [(AZ.AzusaGame, "lumra_enters", mill_only)]),
        "the anthem reaches its own Angel": (
            {"SH1"}, {}, [(SH.ShilgengarGame, "invention_anthem",
                           lambda self, p: self.count(SH.INVENTION))]),
        "fabricate takes the counters": (
            {"SH2"}, {"invention_servos": False}, []),
        "combat damage tells Destiny nothing": (
            {"SH4"}, {}, [(SH.ShilgengarGame, "destiny_damage", deaf)]),
        "nobody can be made to lose": (
            {"SH5"}, {}, [(OPP, "loses_the_game", lambda g, o: False)]),
        "destiny_aim off": ({"SH6"}, {"destiny_aim": False}, []),
        "Alela hears nothing": ({"TV1"}, {}, [(TV, "ALELA", "x")]),
        "each turn ignored": (
            {"TV3", "TV4"}, {},
            [(TV, "kambal_turn_key", lambda g: next(ticks))]),
        "calamity_stop 99": ({"LH1"}, {"calamity_stop": 99}, []),
        "a graveyard cast is not remembered": (
            {"LH3"}, {}, [(LH, "cast_from_yard",
                           lambda g, c: EN.remove_card(g.graveyard, c))]),
        "the Archer sees itself die": (
            {"RM1"}, {}, [(OPP, "watching",
                           lambda g, n, perm=None, another=False:
                           watching(g, n, perm))]),
        "a black and green creature is only black": (
            {"RM2", "RM3"}, {}, [(RM, "creature_colours",
                                  lambda p: str("".join(colours(p)))
                                  .replace("G", "") or colours(p))]),
        "Adeline is a stranger": (
            {"HO1", "HO2"}, {}, [(HO, "ADELINE", "x")]),
        "Doubling Season is out of the lore rules": (
            {"DL1", "DL3"}, {}, [(S, "effect_counters", lambda g, k: k)]),
        "the turn-based counter is doubled": (
            {"DL1", "DL2"}, {},
            [(S, "put_lore", lambda g, p, k=1, only=None, replaced=False:
              put_lore(g, p, k, only))]),
        "Doubling Season does nothing": (
            {"DL1", "DL3", "DL4", "DL5"}, {},
            [(SA.SagaGame, "season", lambda self, n: n)]),
    }
    bad = 0
    for label, (want, extra, patches) in muts.items():
        print(f"-- {label}")
        EXTRA = extra
        old = [(o, k, getattr(o, k)) for o, k, _v in patches]
        for o, k, v in patches:
            setattr(o, k, v)
        try:
            broke = run_cases()
        finally:
            EXTRA = {}
            for o, k, v in old:
                setattr(o, k, v)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
