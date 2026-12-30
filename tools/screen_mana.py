#!/usr/bin/env python3
"""Mana for one turn, in the card screen (§0z393): "Add {B}{B}{B}."

`screen_play`'s wrapper of `available_mana` calls `pool`. A mana that floats is
an untapped source nobody else sees (`Drop`), beside the battlefield only while
the engine lists its sources, spent first, and gone as the phase ends (106.4);
so all eight engines pay with it by their own rules. A source that is spent
for good -- a ritual, Lotus Petal, a creature for Ashnod's Altar -- is spent
only when a permanent in your hand, or your commander, is castable with it and
not without (`enables`).
"""
import re

from edhmc import engine as EN
from edhmc import keywords as KW
from edhmc.engine import Card, Permanent, can_pay

FULL = frozenset("WUBRG")
WORD = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
# "Add {R}{R}", "add an additional {G}", "add two mana of any one color",
# "add three mana in any combination of colors", "add {C} for each ...".
ADDS = re.compile(
    r"\badds? (?:an additional )?(?:(?P<pips>(?:\{[wubrgc]\})+)(?P<alt>(?:, |,? or )"
    r"\{[wubrgc]\})*|(?P<n>one|two|three|four|five) mana (?:of any (?:one )?"
    r"(?:color|type)|of the chosen color|in any combination of "
    r"(?P<of>[^.,]*)))(?! for each| instead)")
CAST_WITH = "Floating mana"


def added(line):
    """(how many, colours) of a line that adds mana, or None."""
    m = ADDS.search(line)
    if m is None or re.search(r"\badds? [^.]*(?:for each|equal to|where x| instead)",
                              line):
        return None
    if m["n"]:
        said = frozenset(re.findall(r"\{([wubrg])\}", m["of"] or ""))
        return WORD[m["n"]], frozenset(c.upper() for c in said) or FULL
    pips = re.findall(r"\{(\w)\}", m["pips"])
    either = re.findall(r"\{(\w)\}", m[0]) if m["alt"] else pips
    return (len(pips), frozenset(c.upper() for c in either))


def drops(g) -> list:
    return [p for p in g.__dict__.get("_afloat", ()) if not p.tapped]


def add(g, n, colours) -> None:
    g.__dict__["_afloat"] = drops(g) + [Permanent(card=Card(
        name=CAST_WITH, types=frozenset(), mana_ability=(1, frozenset(
            colours))), sick=False) for _ in range(int(n))]


def empties(g) -> None:
    g.__dict__["_afloat"] = []


def pool(g, old, *a, **k):
    """`old`, the engine's own pool, with what floats in it, spent first."""
    loose = drops(g)
    if not loose:
        return old(g, *a, **k)
    n = len(g.board)
    list.extend(g.board, loose)          # not an entry: no index, no watcher
    try:
        units = old(g, *a, **k)
    finally:
        list.__delitem__(g.board, slice(n, None))
    ids = {id(p) for p in loose}
    for i, p in enumerate(getattr(units, "owners", ())):
        if id(p) in ids:
            units.weights[i] = (-1, 0, 0)
    return units


def pay_first(g, old, cost, *a, **k):
    """`old`, the engine's own payment, with what floats spent on the generic
    part before a land is tapped for it: it is gone with the phase, and the
    shared rule keeps the more colourful source."""
    loose = sorted(drops(g), key=lambda p: len(p.card.mana_ability[1]))
    loose = loose[:cost.get("gen", 0)] if loose else ()
    if loose:
        less = dict(cost, gen=cost["gen"] - len(loose))
        for p in loose:
            p.tapped = True
        if (not sum(less.values()) or can_pay(less, g.available_mana())
                is not None) and old(g, less, *a, **k):
            g.m["mana_spent"] += len(loose)
            return True
        for p in loose:
            p.tapped = False
    return old(g, cost, *a, **k)


def enables(g, n, colours, cost=None, mine="") -> bool:
    """Is there a permanent you can cast this turn with `n` more, `cost` paid,
    and not without? The land you have yet to play is counted."""
    now = g.available_mana()
    paid = can_pay(cost, now) if cost else ()
    if paid is None:
        return False
    after = [u for i, u in enumerate(now) if i not in set(paid)]
    before = list(now)
    if g.land_drops_used < g.land_drops:
        land = next((c for c in g.hand if c.is_land and c.produces), None)
        if land is not None:
            before.append(land.produces)
            after.append(land.produces)
    after += [frozenset(colours)] * n
    wants = [c.cost for c in g.hand if c.is_permanent and not c.is_land
             and not c.x_pips and c.name != mine]
    if not any(p.card is g.commander for p in g.board):
        wants.append(g.commander_cost())
    return any(sum(c.values()) <= len(after) and can_pay(c, before) is None
               and can_pay(c, after) is not None for c in wants)


def ritual(cost, n, colours, name, fire, then=(), also=None, cast=True):
    """A spell that adds mana, cast as main phase 1 begins. `also`: its
    additional cost, paid by a function. `cast` False: not a spell, it is
    exiled from the hand (Simian Spirit Guide)."""
    def f(g, c, phase):
        if phase != "pre" or not enables(g, n, colours, cost, name) \
                or also is not None and not also(g, None) \
                or cost and not g.pay(dict(cost)):
            return
        KW.take(g.hand, c)
        if cast:
            g.graveyard.append(c)
            g.spells_this_turn += 1
        add(g, n, colours)
        fire()
        for act in then:
            if g.result is None:
                act(g, c)
    return f


def burst(pay, n, colours, name, fire, most=1):
    """"[A cost that is not mana]: Add ...": paid as often as it takes to cast
    something, up to `most` times, or not at all."""
    def f(g, src):
        for k in range(1, most + 1):
            if enables(g, k * n, colours, None, name):
                for _ in range(k):
                    if not pay(g, src):
                        break
                    add(g, n, colours)
                    fire()
                return
    return f


def from_yard(g) -> int:
    """"You may play lands from your graveyard": one for each land you may
    still play and do not hold, into the hand it is then played from."""
    room = g.land_drops - g.land_drops_used - sum(c.is_land for c in g.hand)
    back = sorted((c for c in g.graveyard if c.is_land),
                  key=lambda c: (-len(c.produces), c.name))
    for c in back[:max(0, room)]:
        KW.take(g.graveyard, c)
        g.hand.append(c)
    return len(back[:max(0, room)])


def counters_more(times, plus):
    """"... that many plus one / twice that many +1/+1 counters are put on it
    instead" (614): `engine.plus_counters`, for the candidate on the
    battlefield."""
    return lambda n: n * times + plus if n > 0 else n


assert EN.can_pay is can_pay
