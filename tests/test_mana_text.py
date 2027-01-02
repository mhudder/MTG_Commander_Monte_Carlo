#!/usr/bin/env python3
"""§0z403: what a mana ability's text says, and the payment it makes possible.

    python -m tests.test_mana_text
    python -m tests.test_mana_text --mutate   # 21 mutations, exact sets

CASES
  A  the solver against a search that plays every order of taps: 1,500 random
     boards of basics, duals, a Sol Ring, a Karoo, Signets, a filter land,
     Opal Palace, a Sanctum Weaver and a Component Pouch, a random cost each
     (a third of them duals paying as many pips as they make mana). The same
     yes or no, `can_afford` with it, and every payment real (a pip by a mana
     of its colour, no mana twice)
  B  every card in a list whose text is "{..}, {T}: Add" is in `CONVERTERS`,
     with the colours its text says
  C  a Swamp and a Dimir Signet: {U}{B} yes, {U}{U} no; the Signet alone: none
  D  the same paying {U}: both are tapped and {B} floats; it pays {B}, and it
     is gone when the phase ends
  E  a Sol Ring paying {1}: one {C} floats, on your turn and not on theirs
  F  a painland feeding a Signet does it with its {C}: no life
  G  Cavern of Souls: {C} for a sorcery, any colour for a creature of your
     commander's type; what it paid for can't be countered, and the next
     spell can
  H  Plaza of Heroes: your legends' colours for anything, any for a legend
  I  Exotic Orchard and Fellwar Stone: the colours of the pod's lands; none,
     no mana
  J  Archway of Innovation: four Clues and four Islands cast a seven-drop;
     with two Clues they do not
  K  Opal Palace: three Plains and it cast Karlov's {W}{B}, by either pip
  L  every engine's main phase casts a creature of its commander's type off
     Cavern and two lands that make {C}: what it found castable is what it
     pays (azusa crashed on its own `pay_of`, which no engine has now, and
     lorehold on one game in 500, §0z405)
  S  a Cavern names Scute Swarm's Insect when Azusa is out and the Swarm can
     be cast soon, and the Swarm it pays for can't be countered; Azusa's Human
     when she waits, when what you hold is out of reach, when you hold nothing
     and under `cavern_names` "commander" (§0z405)
  M  under Dryad of the Ilysian Grove a Cavern pays {R} for a sorcery, and
     still makes the Human it pays for uncounterable
  N  a {W/U} land and a {W/B} land pay {W}{U} whichever is listed first (the
     greedy gave the {W} to the first and had no {U})
  O  Sanctum Weaver with three enchantments: {U}{U} or {R}{R}, never {U}{R};
     {U} leaves two {U}; {1} leaves two of either, and {R} then makes the
     other {R} too
  P  Component Pouch pays {W}{B}, not {W}{W}
  Q  an Island and two Signets pay {2}: both run, and the mana left floats
     (one alone left the second with nothing to feed it)
  R  a Plains and five Signets are asked for {W}{W}{W}{W}{B}{B}: no, in under
     100 tries (two alike are one question; seven took half a minute)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a converter is a plain dual                    -> A, C, D, F, Q, R
  what fed a Signet stays untapped               -> A, D, Q
  nothing floats                                 -> D, E, O, Q
  the pool outlasts the phase                    -> D
  nobody knows what a Signet put where           -> A, F
  a Cavern makes any colour for anything         -> G, M, S
  a Cavern's spell can be countered              -> G, M, S
  the Plaza makes {R} or {W}                     -> H
  the Orchard makes every colour                 -> I
  the Archway grants nothing                     -> J
  Opal Palace makes {C}                          -> K
  the price of a card forgets whose it is        -> L
  Lorehold pays from the plain pool              -> L
  a Cavern names the commander's type always     -> S
  the type is not chosen as it enters            -> S
  a Dryad's Cavern is a plain land               -> M
  no pip passes its land along                   -> A, N
  each of a Weaver's mana has its own colour     -> A, O, P
  a colour named is not named for the rest       -> O
  a Pouch's two are of one colour                -> A, P
  two alike Signets are two questions            -> R
UNMUTATED (§0z15): B compares a table with the texts; its failing is a card
whose row is not there.
"""
import pathlib
import random
import re
import sys
from itertools import combinations, count

import edhmc.engine as EN
import edhmc.karlov as KA
import edhmc.lorehold as LO
import edhmc.opponents as OPP
import edhmc.tivit as TV
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import ACTIVE, DECKS
from tests import _pod as P
from tests.test_hook_protocol import engine_classes
from tools.text_check import deck_cards, lines_of, row

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
S = frozenset
# A source is its options: (what it costs, what it makes). "1" is any mana.
SOURCES = {
    "Plains": [("", "W")], "Swamp": [("", "B")], "Island": [("", "U")],
    "Wastes": [("", "C")], "Dual": [("", "W"), ("", "B")],
    "Tundra": [("", "W"), ("", "U")], "Underground Sea": [("", "U"), ("", "B")],
    "Tri": [("", "W"), ("", "U"), ("", "B")], "Sol Ring": [("", "CC")],
    "Karoo": [("", "WB")], "Orzhov Signet": [("1", "WB")],
    "Dimir Signet": [("1", "UB")], "Azorius Signet": [("1", "WU")],
    "Opal Palace": [("", "C"), ("1", "W"), ("1", "B")],
    "Fetid Heath": [("", "C")] + [(c, o) for c in "WB" for o in ("WW", "WB", "BB")],
    "Weaver": [("", c * 3) for c in "WUBG"],
    "Pouch": [("", a + b) for a, b in combinations("WUBG", 2)],
}
FLEXIBLE = ["Dual", "Tundra", "Underground Sea", "Tri", "Pouch"]
PALACE = EN.Converts(None, (S("WB"), S()), S("C"))


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def covers(cost, mana) -> bool:
    mana = list(mana)
    for c in "WUBRG":
        for _ in range(cost.get(c, 0)):
            if c not in mana:
                return False
            mana.remove(c)
    return len(mana) >= cost.get("gen", 0)


def search(cost, sources) -> bool:
    """Can it be paid? Every order of taps, and what each leaves floating."""
    seen, todo = set(), [(tuple(sorted(sources)), ())]
    while todo:
        state = todo.pop()
        if state in seen:
            continue
        seen.add(state)
        up, mana = state
        if covers(cost, mana):
            return True
        for s in set(up):
            rest = list(up)
            rest.remove(s)
            for need, out in SOURCES[s]:
                fed = [mana] if not need else [
                    mana[:i] + mana[i + 1:] for i in range(len(mana))
                    if need == "1" or mana[i] == need]
                todo += [(tuple(rest), tuple(sorted(f + tuple(out))))
                         for f in fed]
    return False


def units_of(name):
    if name == "Opal Palace":
        return [PALACE]
    if name in EN.CONVERTERS:
        return [EN.CONVERTERS[name]]
    if name == "Sol Ring":
        return [S("C")] * 2
    if name == "Karoo":
        return [S("W"), S("B")]
    if name in ("Weaver", "Pouch"):
        two = name == "Pouch"
        return [EN.OneOf(EN.ANY_COLOUR, object(), two)] * (2 if two else 3)
    return [S("".join(out for _, out in SOURCES[name]))]


def pool(names):
    units, owners = [], []
    for n in names:
        perm = EN.Permanent(card=EN.Card(name=n, types=S({"Land"})))
        units += units_of(n)
        owners += [perm] * len(units_of(n))
    return EN.ManaUnits(units, owners, [(0, 0, 0)] * len(units))


def one_colour(units, pay, pips) -> bool:
    """A Weaver's mana, paid and left, is one colour; a Pouch's is two. (Not
    asked where a Signet ran: its mana stands in the slot that fed it.)"""
    if any(type(units[i]) is EN.Converts for i in pay.made):
        return True
    taps = {}
    for i, u in enumerate(units):
        if type(u) is EN.OneOf:
            taps.setdefault(id(u.key), []).append(i)
    for at in taps.values():
        mana = [S(pips[i]) if i in pips else pay.made.get(i, units[i]) for i in at]
        if units[at[0]].differ:
            ok = any(a != b for a in mana[0] for b in mana[1])
        else:
            ok = bool(S.intersection(*map(S, mana)))
        if not ok:
            return False
    return True


def real(cost, units, pay) -> bool:
    pips = [c for c in EN.COLORS for _ in range(cost.get(c, 0))]
    mana = [pay.made.get(i, units[i]) for i in pay]
    if not one_colour(units, pay, dict(zip(pay, pips))):
        return False
    return (len(set(pay)) == len(pay) == sum(cost.values())
            and not set(pay) & set(pay.also)
            and all(m and c in m for c, m in zip(pips, mana)))


def solver():
    r = random.Random(403)
    wrong = []
    for k in range(1500):
        tight = k % 3 == 0          # all lands, all pips, no mana to spare
        names = [r.choice(FLEXIBLE if tight else list(SOURCES))
                 for _ in range(r.randint(2, 4) if tight else r.randint(1, 6))]
        units = pool(names)
        cost = {}
        for _ in range(len(units) if tight else r.randint(1, 5)):
            c = r.choice("WUB" if tight else ("gen", "gen", "W", "U", "B"))
            cost[c] = cost.get(c, 0) + 1
        pay = EN.can_pay(cost, units)
        if ((pay is not None) != search(cost, names)
                or EN.can_afford(cost, units) != (pay is not None)
                or pay is not None and not real(cost, units, pay)):
            wrong.append((names, cost))
    check("A the solver is the search", wrong[:2], [])


def texts():
    said, have = {}, {}
    for d in DECKS:
        for n in deck_cards(d):
            r = row(n)
            for t in lines_of(r["text"]) if r else ():
                m = re.match(r"\{([^}]+)\}, \{T\}: Add (.*)\.$", t)
                if not m or n == EN.PALACE:
                    continue
                outs = S(re.findall(r"\{([WUBRG])\}", m[2]))
                need = None if m[1] == "1" else S(m[1].split("/"))
                said[n] = (need, outs, need is not None)
                u = EN.CONVERTERS.get(n)
                have[n] = u is not None and (
                    u.needs, u.outs[0] | u.outs[1], u.plain is not None)
    check("B every converter is played as its text",
          (len(said) >= 8, have), (True, said))


LISTS = {d: build_pending(d) for d in (*ACTIVE, "house")}


def game(deck, *names, turn=8):
    lst, cmd = LISTS[deck]
    cls = next(c for c in engine_classes()
               if c.__module__ == f"edhmc.{DECKS[deck].engine}")
    g = P.quiet(cls(list(lst), cmd, dict(DEFAULT_CFG, turns=20,
                                         watch=S()),
                    random.Random(7) if deck == "rendmaw" else 7))
    g.opening_hand()
    g.library.extend(g.hand)
    g.hand, g.board, g.turn = [], EN.Board(), turn
    for n in names:
        g.board.append(EN.Permanent(card=card(deck, n), sick=False))
    return g


def card(deck, name):
    basic = {"Plains": "W", "Island": "U", "Swamp": "B"}
    if name in basic:
        return EN.Card(name=name, types=S({"Land"}), is_land=True,
                       produces=S(basic[name]))
    return EN._replace(P.known(deck)[name])


def spell(name, kind, **cost):
    return EN.Card(name=name, types=S({kind}), cost=cost)


def up(g):
    return sorted(p.card.name for p in g.board if not p.tapped)


def signets():
    def can(names, **cost):
        return game("tivit", *names).can_afford(cost)
    check("C a Signet needs its {1}, and makes one of each",
          (can(["Swamp", "Dimir Signet"], U=1, B=1),
           can(["Swamp", "Dimir Signet"], U=2), can(["Dimir Signet"], gen=1)),
          (True, False, False))
    g = game("tivit", "Swamp", "Dimir Signet")
    paid = g.pay({"U": 1})
    was = up(g), [f.unit for f in g.floated]
    again = g.pay({"B": 1}), len(g.floated)
    h = game("tivit", "Swamp", "Dimir Signet")
    h.pay({"U": 1})
    h.turn_main1 = lambda: None
    h.TURN_PHASES = ("main1",)
    h.turn_begin = h.turn_cleanup = lambda *a, **k: None
    h.play_your_turn()
    check("D the other half of a Signet floats to the phase's end",
          (paid, was, again, len(h.floated)),
          (True, ([], [S("B")]), (True, 0), 0))
    out = []
    for seat in (None, 0):
        g = game("karlov", "Sol Ring")
        g.pod_seat = seat
        g.pay({"gen": 1})
        out.append(len(g.floated))
    check("E a Sol Ring's other {C}", out, [1, 0])
    g = game("karlov", "Caves of Koilos", "Orzhov Signet")
    life = g.your_life
    g.pay({"W": 1, "B": 1})
    check("F a painland feeds a Signet free", (life - g.your_life, up(g)),
          (0, []))


def restricted():
    g = game("karlov", "Cavern of Souls", "Plains")
    kin = next(c for c in g.library if EN.cavern_type(g)
               in EN.CREATURE_SUBTYPES.get(c.name, ()))
    dull = spell("Ritual", "Sorcery")

    def can(c, **cost):
        return EN.can_afford(cost, EN.for_card(g.available_mana(), c))
    got = can(dull, B=1), can(dull, C=1, W=1), can(kin, B=1)
    g.pay({"gen": 1}, kin)
    sure = OPP.cavern_covers(g, kin), up(g)
    g.pay({"W": 1}, dull)
    check("G Cavern of Souls: your type, uncounterable",
          (got, sure, OPP.cavern_covers(g, dull), OPP.cavern_covers(g, kin)),
          ((False, True, True), (True, ["Plains"]), False, False))
    g = game("lorehold", "Plaza of Heroes")
    legend = g.commander
    blue = can(dull, U=1), can(dull, R=1), can(legend, U=1)
    g.board.append(EN.Permanent(card=legend))
    check("H Plaza of Heroes", (blue, can(dull, R=1)),
          ((False, False, True), True))
    out = []
    for field in (["Island", "Mountain"], []):
        for deck, name in (("tivit", "Exotic Orchard"), ("karlov", None)):
            g = game(deck, *([name] if name else []))
            if not name:
                g.board.append(EN.Permanent(card=EN.Card(
                    name="Fellwar Stone", types=S({"Artifact"}),
                    mana_ability=(1, S("WB")))))
            g.opponents[1].deck.fields = [P.CARD[n] for n in field]
            out.append([tuple(sorted(u)) for u in g.available_mana()])
    check("I their lands' colours", out, [[("R", "U")]] * 2 + [[]] * 2)


def archway():
    out = []
    for clues in (4, 2):
        g = game("tivit", TV.ARCHWAY, *["Island"] * 4)
        g.tokens["Clue"] = clues
        seven = spell("Seven", "Sorcery", gen=6, U=1)
        way = TV.archway_way(g, seven)
        if way is not None:
            TV.archway_pay(g, seven, way)
        out.append((way, len(up(g))))
    check("J four Clues and four Islands cast a seven-drop, two Clues do not",
          out, [(({"gen": 2, "U": 2}, 4, 0), 0), (None, 5)])
    got = []
    for land in ("Plains", "Swamp"):
        g = game("karlov", "Opal Palace", *[land] * 3)
        cost = {"W": 1, "B": 1}
        got.append((g.can_afford(cost), KA.palace_pay(g, cost)))
    check("K Opal Palace pays either pip", got, [(True, 1)] * 2)


def azusa():
    human, said = spell("Human", "Creature", gen=2, G=1), {}
    EN.CREATURE_SUBTYPES["Human"] = ("Human",)
    for deck in LISTS:
        g = game(deck)
        for c in (card("azusa", "Cavern of Souls"), *(spell(
                "Dusty Bowl", "Land") for _ in "12")):
            g.board.append(EN.Permanent(card=EN._replace(
                c, is_land=True, produces=c.produces or S("C")), sick=False))
        kin = spell("Human", "Creature", gen=2, **{sorted(
            set(g.commander.cost) & set("WUBRG"))[0]: 1})
        EN.CREATURE_SUBTYPES["Human"] = EN.CREATURE_SUBTYPES[g.commander.name]
        g.commander_cast, g.hand = True, [kin]
        try:
            g.turn_main1()
            g.turn_main2()
            said[deck] = any(p.card is kin for p in g.board)
        except Exception as e:                      # noqa: BLE001
            said[deck] = type(e).__name__
    EN.CREATURE_SUBTYPES["Human"] = ("Human",)
    h = game("azusa", "Cavern of Souls")
    h.board.append(EN.Permanent(card=spell("Dryad of the Ilysian Grove",
                                           "Creature")))
    red = h.can_afford({"R": 1})
    h.pay({"R": 1}, human)
    sure = OPP.cavern_covers(h, human)
    del EN.CREATURE_SUBTYPES["Human"]
    check("M a Dryad's Cavern is every basic, and a Cavern", (red, sure),
          (True, True))
    own = [p.name for p in sorted(pathlib.Path("edhmc").glob("*.py"))
           if "def pay_of" in p.read_text() and p.name != "engine.py"]
    check("L every engine pays what it found castable", (said, own),
          ({d: True for d in LISTS}, []))


def named():
    swarm, cave = card("azusa", "Scute Swarm"), card("azusa", "Cavern of Souls")
    out = {}
    for label, cast, lands, hand, names in (
            ("the Swarm", True, 2, [swarm], "wanted"),
            ("Azusa first", False, 2, [swarm], "wanted"),
            ("out of reach", True, 2, [card("azusa", "Avenger of Zendikar")],
             "wanted"),
            ("nobody", True, 2, [], "wanted"),
            ("always hers", True, 2, [swarm], "commander")):
        g = game("azusa", *["Tectonic Edge"] * lands)
        g.cfg["cavern_names"] = names
        g.commander_cast, g.hand = cast, list(hand)
        perm = g.make_permanent(cave)
        g.hand = []
        g.pay({"G": 1}, swarm)
        out[label] = (perm.named, OPP.cavern_covers(g, swarm))
    hers = ("Human", False)
    check("S a Cavern names the creature you want most", out,
          {"the Swarm": ("Insect", True), "Azusa first": hers,
           "out of reach": hers, "nobody": hers, "always hers": hers})


def one_of():
    cost = {"W": 1, "U": 1}
    boards = [pool(n) for n in (("Tundra", "Dual"), ("Dual", "Tundra"))]
    check("N a {W/U} and a {W/B} land pay {W}{U}",
          [(EN.can_afford(cost, u), list(EN.can_pay(cost, u) or ()))
           for u in boards], [(True, [1, 0]), (True, [0, 1])])

    def weaver():
        return game("dathonlist", "Sanctum Weaver", "Exploration", "Rhystic Study")
    g, h = weaver(), weaver()
    can = [g.can_afford(c) for c in ({"U": 2}, {"R": 2}, {"U": 1, "R": 1})]
    g.pay({"U": 1})
    h.pay({"gen": 1})
    free = h.can_afford({"U": 1}), h.can_afford({"R": 1})
    h.pay({"R": 1})
    check("O Sanctum Weaver's mana is of one colour",
          (can, [f.unit for f in g.floated], free, [f.unit for f in h.floated]),
          ([True, True, False], [S("U")] * 2, (True, True), [S("R")]))
    g = game("house", "Component Pouch")
    g.pouch[id(g.board[0])] = 1
    check("P a Component Pouch's two are of different colours",
          (g.can_afford({"W": 1, "B": 1}), g.can_afford({"W": 2})), (True, False))


def rocks():
    g = game("tivit", "Island", "Dimir Signet", "Azorius Signet")
    g.pay({"gen": 2})
    check("Q an Island and two Signets pay {2} and keep one",
          (len(g.floated), up(g)), (1, []))
    asked, old = [], EN._can_pay
    EN._can_pay = lambda *a, **k: asked.append(1) or old(*a, **k)
    try:
        pay = EN.can_pay({"W": 4, "B": 2}, pool(
            ["Plains"] + ["Orzhov Signet"] * 3 + ["Dimir Signet"] * 2))
    finally:
        EN._can_pay = old
    check("R five Signets are not 120 questions", (pay, len(asked) < 100),
          (None, True))


def run_cases():
    PASS.clear()
    FAIL.clear()
    solver()
    texts()
    signets()
    restricted()
    archway()
    azusa()
    named()
    one_of()
    rocks()
    return set(FAIL)


class _Sticky:
    """`floated`, emptied by nobody."""
    def __get__(self, g, cls=None):
        return () if g is None else g.__dict__.get("_f", ())

    def __set__(self, g, v):
        if v != ():
            g.__dict__["_f"] = v


REAL_CONVERT, REAL_RESTRICTED, REAL_OWN = (
    EN._can_convert, EN.restricted, EN.own_mana)


def _nameless(cost, units, weights=None):
    pay = REAL_CONVERT(cost, units, weights)
    if pay is not None:
        pay.made = {}
    return pay


class _alike(EN.OneOf):
    """A `OneOf` deaf to "different"."""
    __slots__ = ()

    def __new__(cls, colours, key, differ=False):
        return super().__new__(cls, colours, key)


MUTS = (
    ("a converter is a plain dual", {"A", "C", "D", "F", "Q", "R"}, EN,
     "converts",
     lambda units: (False, any(type(u) is EN.OneOf for u in units))),
    ("what fed a Signet stays untapped", {"A", "D", "Q"}, EN, "_run_with",
     lambda used, fed: []),
    ("nothing floats", {"D", "E", "O", "Q"}, EN, "leftovers",
     lambda units, pay: []),
    ("the pool outlasts the phase", {"D"}, EN.BaseGame, "floated", _Sticky()),
    ("nobody knows what a Signet put where", {"A", "F"}, EN, "_can_convert",
     _nameless),
    ("a Cavern makes any colour for anything", {"G", "M", "S"}, EN, "restricted",
     lambda g, n, p=None: EN.ANY_COLOUR if n.startswith("Cavern")
     else REAL_RESTRICTED(g, n, p)),
    ("a Cavern's spell can be countered", {"G", "M", "S"}, EN, "_covered",
     lambda pay, units: None),
    ("the Plaza makes {R} or {W}", {"H"}, EN, "restricted",
     lambda g, n, p=None: S("RW") if n.startswith("Plaza")
     else REAL_RESTRICTED(g, n, p)),
    ("the Orchard makes every colour", {"I"}, EN, "their_colours",
     lambda g: EN.ANY_COLOUR),
    ("the Archway grants nothing", {"J"}, TV, "archway_way",
     lambda g, c: None),
    ("Opal Palace makes {C}", {"K"}, EN, "own_mana",
     lambda g, n, p=None: EN.COLOURLESS if n == EN.PALACE
     else REAL_OWN(g, n, p)),
    ("the price of a card forgets whose it is", {"L"}, EN, "lazy_pay_of",
     lambda costs, pool, pools=None, slot=1: lambda it: it[slot] or EN.can_pay(
         costs[id(it[0])], (pools or {}).get(id(it[0]), pool))),
    ("Lorehold pays from the plain pool", {"L"}, LO, "for_card",
     lambda units, card: units),
    ("a Cavern names the commander's type whatever you hold", {"S"}, EN,
     "cavern_type", lambda g: EN.CREATURE_SUBTYPES[g.commander.name][0]),
    ("the type is not chosen as it enters", {"S"}, EN, "as_enters",
     lambda g, perm: None),
    ("a Dryad's Cavern is a plain land", {"M"}, EN, "with_basics",
     lambda src: src | EN.BASIC_COLOURS),
    ("no pip passes its land along", {"A", "N"}, EN, "_reassign",
     lambda *a: None),
    ("each of a Weaver's mana has its own colour", {"A", "O", "P"}, EN,
     "_one_tap", lambda cost, units, weights, conv, pay: pay),
    ("a colour named is not named for the rest", {"O"}, EN, "named_floats",
     lambda units, pay: None),
    ("a Pouch's two are of one colour", {"A", "P"}, EN, "OneOf", _alike),
    ("two alike Signets are two questions", {"R"}, EN, "_mask",
     lambda colours, n=count(): next(n)),
)


def main() -> int:
    if not MUTATE:
        print("§0z403: what a mana ability's text says\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for label, want, where, name, new in MUTS:
        print(f"-- {label}")
        old = where.__dict__[name]
        setattr(where, name, new)
        try:
            broke = run_cases()
        finally:
            setattr(where, name, old)
        bad += broke != want
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(MUTS)} mutations, {len(MUTS) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
