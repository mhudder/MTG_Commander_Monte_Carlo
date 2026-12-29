"""WHAT THE POD'S CARDS HEAR (queue item 62, §0z357).

"Whenever you cast a spell", "whenever a land enters", "whenever an opponent
draws": each such ability of an opponent's creatures and permanents triggers
every time its event happens (603.2), on anyone's turn, and not once a turn as
until §0z349. The events are told by the code that makes them (`tell`):

  cast       a spell, by its caster, as it is cast (601.2i), so a countered
             one counts: theirs, and yours (`opponents.countered`,
             `pay_response`)
  landfall   a land enters under its control
  enters     a creature enters under its control, a token included
  draw, gain, swing    a card drawn, life gained, an attack declared
  attacks    each creature of its that attacked, after the combat (§0z361)
  hits       each creature of its that dealt combat damage to a player
  dies, discard        a creature died, a card was discarded, by whom
  ysac, asac a permanent sacrificed, Treasures too (§0z363), by it or anyone
  ycount     counters put on a creature of its
  yleave     a creature card left its graveyard
  lose       life lost since the last look, as much as that (`look`)

A trigger may hear only some of them: what its filter names (`fits`), a
player's first or second of a turn, once a turn (§0z361).

`pod_event_triggers` False is the pod before: each once in its upkeep.

THE JUDGEMENTS. "Unless that player pays" is paid out of mana that player had
no use for: an opponent pays when it can still cast its best card, and you
settle at the end of your turn, as the pod does with your Rhystic Study
(§0z246), unless the mana is held for an instant in your hand. Your own draws
are told then too. What would take a permanent or a card from you waits for
the end of your main phases, as the engines cast from a snapshot of them: late,
never lost. A loop (Sanguine Bond with Exquisite Blood) stops at `CAP` triggers
of one ability a round.

NOT HEARD, said out loud: a spell you copy, a trigger whose event or filter the census does not read, which does
nothing (a floor, §0z396).
"""
from collections import namedtuple
from functools import lru_cache

import edhmc.opponents as OPP
import edhmc.pod_colours as CO
import edhmc.pod_statics as SX

WHENS = frozenset({"ycast", "ocast", "acast", "landfall", "enters", "ydraw",
                   "odraw", "gain", "swing", "oenters", "attacks", "ydies",
                   "odies", "ydiscard", "odiscard", "olose", "ysac",
                   "hits", "asac", "ycount", "yleave"})
TAXED = frozenset({"ocast", "acast", "odraw"})
THAT = TAXED | {"oenters", "odies", "odiscard"}    # "that player"
SEEN = frozenset({"oenters", "odies", "olose"})     # what `look` tells
AMOUNT = -3             # "that much"
CAP = 20                # triggers of one card set off by others, a round
DEPTH = 6               # one trigger's effect setting off the next
WAITS = frozenset({"answer", "steal", "discard", "wheel"})
FOR = {"cast": ("ycast", "ocast", "acast"), "draw": ("ydraw", "odraw", None),
       "enters": ("enters", "oenters", None), "dies": ("ydies", "odies", None),
       "discard": ("ydiscard", "odiscard", None),
       "ysac": ("ysac", None, "asac"), "lose": (None, "olose", None), "landfall": ("landfall", "oenters", None)}
Heard = namedtuple("Heard", "effect filt tax limit price")


def read(when, e) -> Heard:
    """A census effect after its `when`. Its filter ends with a limit ("@1",
    "@once") and a price ("$2"), if it has them (`tools.pod_deck_statics`)."""
    what, filt, args, tax = e[0], e[1], e[2:], 0
    if when in TAXED:
        args, tax = args[:-1], args[-1]
    filt, _, price = filt.partition("$")
    filt, _, limit = filt.partition("@")
    return Heard((what,) + tuple(args), filt, tax, limit, int(price or 0))


class Spell:
    """A spell or a creature as a trigger's filter sees it."""
    __slots__ = ("types", "colours", "legend", "token", "card", "kin", "power",
                 "mv", "flies", "cmdr")

    def __init__(self, types, colours=0, legend=False, token=False,
                 card=None, kin=(), power=0, mv=0, flies=False):
        self.types, self.colours, self.legend = types, colours, legend
        self.token, self.card, self.kin = token, card, kin
        self.power, self.mv, self.flies = power, mv, flies
        self.cmdr = False


def of_card(card, legend=False, power=None) -> Spell:
    b = card.body
    return Spell(card.types, card.colours, legend or card.legend,
                 token=card.kind == "token", card=card, kin=card.kin, mv=card.mv,
                 power=(b.power if b is not None else 0)
                 if power is None else power,
                 flies=b is not None and b.reach and not b.reach_only)


def of_body(b) -> Spell:
    """A creature on the pod's battlefield, a token included."""
    if b.card is not None:
        out = of_card(b.card, b.cmdr, b.power)
        out.flies, out.cmdr = b.reach and not b.reach_only, b.cmdr
        return out
    return Spell("C", token=True, kin=b.kin, power=b.power,
                 flies=b.reach and not b.reach_only)


def of_yours(card) -> Spell:
    from edhmc.engine import colours_of
    letters = "".join(k for k, word in (
        ("C", "Creature"), ("A", "Artifact"), ("E", "Enchantment"),
        ("P", "Planeswalker"), ("I", "Instant"), ("S", "Sorcery"),
        ("L", "Land")) if word in card.types)
    return Spell(letters, sum(CO.LETTERS[c] for c in colours_of(card)),
                 "Legendary" in card.tags or "Legendary" in card.types,
                 power=card.power or 0, mv=card.mv)


TESTS = {
    "": lambda s: True,
    "creature": lambda s: "C" in s.types,
    "noncreature": lambda s: "C" not in s.types,
    "instant_sorcery": lambda s: "I" in s.types or "S" in s.types,
    "artifact": lambda s: "A" in s.types,
    "enchantment": lambda s: "E" in s.types,
    "historic": lambda s: "A" in s.types or s.legend,
    "multicolored": lambda s: CO._width(s.colours) > 1,
    "colorless": lambda s: not s.colours,
    "nontoken": lambda s: not s.token,
    "token": lambda s: s.token,
    "legendary": lambda s: s.legend,
    "nonlegendary": lambda s: not s.legend,
    "land": lambda s: "L" in s.types,
    "nonland": lambda s: "L" not in s.types,
    "planeswalker": lambda s: "P" in s.types,
    "instant": lambda s: "I" in s.types,
    "sorcery": lambda s: "S" in s.types,
    "flying": lambda s: s.flies,
    "commander": lambda s: s.cmdr,
    "pumped": lambda s: s.card is not None and s.card.body is not None
    and s.power > s.card.body.power,
}
TESTS.update({word: (lambda s, bit=bit: bool(s.colours & bit)) for word, bit in (
    ("white", 1), ("blue", 2), ("black", 4), ("red", 8), ("green", 16))})
NUMBER = {"power>=": lambda s, n: s.power >= n,
          "power<=": lambda s, n: s.power <= n, "mv>=": lambda s, n: s.mv >= n,
          "mv<=": lambda s, n: s.mv <= n}


@lru_cache(maxsize=None)
def _parsed(filt) -> tuple:
    """A filter as alternatives, each a tuple of (test, its argument)."""
    def one(word):
        if word.startswith("kin:"):
            return "kin", word[4:]
        if word == "chosen":
            return word, None
        if word.startswith("!"):
            return "!", one(word[1:])
        for name in NUMBER:
            if word.startswith(name):
                return name, int(word[len(name):])
        if word not in TESTS:
            raise KeyError(f"no test for the filter {word!r}")
        return TESTS[word], None
    return tuple(tuple(one(w) for w in alt.split("+")) for alt in
                 filt.split("|"))


def fits(filt, s, o) -> bool:
    """Is `s` what this filter of `o`'s card names?"""
    for alt in _parsed(filt) if filt else ((),):
        for test, arg in alt:
            if not _passes(test, arg, s, o):
                break
        else:
            return True
    return False


def _passes(test, arg, s, o) -> bool:
    if test == "!":
        return not _passes(*arg, s, o)
    if test == "kin" or test == "chosen":
        kin = arg if test == "kin" else o.deck.tribe
        return "*" in s.kin or kin in s.kin
    if arg is not None:
        return NUMBER[test](s, arg)
    return test(s)


def turn_of(g) -> tuple:
    return g.turn, getattr(g, "pod_seat", None)


def so_far(g, event, by, what, n) -> list:
    """This player's events of this kind this turn, before these `n`."""
    log = getattr(g, "pod_event_log", None)
    if log is None or log[0] != turn_of(g):
        log = g.pod_event_log = (turn_of(g), {})
    got = log[1].setdefault((event, -1 if by is None else next(
        k for k, o in enumerate(g.opponents) if o is by)), [])
    before = list(got)
    got.extend([what] * n)
    return before


def tell(g, event, by, what=None, n=1, amount=0) -> None:
    """`event` happened `n` times to `by`, an opponent or None for you.
    `amount`: how much life."""
    if n <= 0 or OPP.game_over(g):
        return
    if event == "landfall" and what is None:
        what = Spell("L")
    before = so_far(g, event, by, what, n) if event in ("cast", "draw") else ()
    waiting = getattr(g, "deaths_waiting", None)
    for o in g.opponents:
        d = o.deck
        if d is None or not o.alive or not d.listens:
            continue
        mine, theirs, anyone = FOR.get(event, (event, None, None))
        for when in (mine if o is by else theirs, anyone):
            if when not in d.listens:
                continue
            if waiting is not None:              # a combat first (603.3)
                waiting.append((hear, (g, o, when, by, what, n, before,
                                       amount)))
            else:
                hear(g, o, when, by, what, n, before, amount)


def nth_draw(g, by, k) -> bool:
    """Is a player's draw number `k` of this turn more than its draw step's?"""
    own = OPP.on_own_turn(g, by) if by is not None else turn_of(g)[1] is None
    return k > 1 or not own


def hear(g, o, when, by, what, n, before=(), amount=0) -> None:
    PD = OPP.PD
    cards = []
    cards += [b.card for b in OPP.pod_bodies(g, o)
              if b.card is not None and when in b.card.effects]
    cards += [p.card for p in o.perms
              if p.card is not None and when in p.card.effects]
    for card in cards:
        if when == "enters" and what is not None and what.card is card:
            continue                             # "another creature"
        for e in card.heard[when]:
            if e.filt == "self":                     # its own +1/+1 counters
                if what.card is not card:
                    continue
            elif what is not None and not fits(e.filt, what, o):
                continue
            past = sum(1 for w in before if w is None or fits(e.filt, w, o)) \
                if before else 0
            many = 1 if e.limit in ("once", "batch") else n
            for k in range(past + 1, past + many + 1):
                if OPP.game_over(g) or not o.alive:
                    return
                if e.limit.isdigit() and k != int(e.limit) or (
                        e.limit == "extra" and not nth_draw(g, by, k)):
                    continue
                if e.limit == "once" or (e.limit == "batch"
                                         and when in ("attacks", "hits")):
                    key = (id(card), e.effect)       # whoever's event it was
                    if o.deck.onces.get(key) == turn_of(g):
                        continue
                    o.deck.onces[key] = turn_of(g)
                if e.price and not pays(g, o, e.price):
                    continue
                for _ in range(SX.times(o, card, when)):
                    fire(g, o, card, when, e.effect, e.tax, by, amount, what)


def fire(g, o, card, when, e, tax, by, amount=0, what=None) -> None:
    d, of = o.deck, id(card.base if card.taken else card)    # held for good
    if g.pod_event_depth:                # set off by another trigger: a loop?
        if d.fired.get(of, 0) >= CAP or g.pod_event_depth >= DEPTH:
            g.m["pod_events_capped"] += 1
            return
        d.fired[of] = d.fired.get(of, 0) + 1
    g.m["pod_events"] += 1
    g.m[f"pod_event_{when}"] += 1
    if tax and by is not None:
        if pays(g, by, tax):
            return
    elif tax or (waits(e) and getattr(g, "pod_seat", None) is None):
        d.owed.append((card, e, tax, when in THAT))
        return
    settle(g, o, card, e, when in THAT, by, amount, what)


def waits(e) -> bool:
    return bool(WAITS & OPP.PR.kinds(e))


def used_up(g, o, card) -> bool:
    """A trigger that sacrifices its own card (Promise of Bunrei): the first
    one does, and False; True for the others, whose card is not there."""
    PD = OPP.PD
    if ("once",) not in card.statics:
        return False
    p = next((p for p in o.perms if p.card is card), None)
    if p is None:
        return True
    o.perms.remove(p)
    PD.perm_left(g, o, p, "graveyard")
    return False


def settle(g, o, card, e, that_player, by, amount=0, what=None) -> None:
    PD = OPP.PD
    if used_up(g, o, card):
        return
    g.pod_event_depth += 1
    heard, g.pod_heard = getattr(g, "pod_heard", None), what
    try:
        if that_player and e[0] == "hurt":
            PD.ping_player(g, o, by, e[1])
        elif that_player and e[0] == "discard":
            if by is None:
                PD.you_discard(g, e[1])
            else:
                PD.discard(g, by, e[1])
        else:
            PD.resolve(g, o, e, amount, card)
    finally:
        g.pod_event_depth -= 1
        g.pod_heard = heard


def pays(g, o, tax) -> bool:
    """Does opponent `o` pay {tax}? Out of what its best card leaves."""
    PD = OPP.PD
    spare = o.mana_left - PD.keep_up(g, o)
    if OPP.on_own_turn(g, o):
        spare -= max((c.mv for c in PD.options(g, o, spare)), default=0)
    if spare < tax:
        return False
    o.mana_left -= tax
    g.m["pod_event_taxes_paid"] += 1
    return True


def end_of_your_turn(g) -> None:
    """Your draws since the last time, then what you owe."""
    if not any(o.deck.listens for o in g.opponents):
        return
    drawn, g.pod_draws_told = g.m["cards_drawn"] - g.pod_draws_told, \
        g.m["cards_drawn"]
    tell(g, "draw", None, n=int(drawn))
    look(g)
    for o in g.opponents:
        owed, o.deck.owed = o.deck.owed, []
        for card, e, tax, that_player in owed:
            if OPP.game_over(g):
                return
            if not o.alive:
                break
            if tax and you_pay(g, tax):
                continue
            settle(g, o, card, e, that_player, None)


def look(g) -> None:
    """What happened to you and to every player's life since the last time, for
    what the pod has that hears it: your creatures that entered or died, life
    lost. Whatever enters is heard, a land too (§0z363). Asked at the end of each turn, so these triggers come late, and what
    entered and died in between is not seen: a floor."""
    ears = [o for o in g.opponents if o.alive
            and o.deck.listens & SEEN]
    if not ears:
        return
    now = list(g.board)
    lives = [(None, g.your_life)] + [(o, o.life) for o in OPP.living(g)]
    was, g.pod_looked = getattr(g, "pod_looked", None), (now, lives)
    if was is None:
        was = [], [(who, 40.0) for who, _n in lives]
    old, new = {id(p) for p in was[0]}, {id(p) for p in now}
    for p in now:
        if id(p) not in old:
            tell(g, "enters", None, yours(p))
    for p in was[0]:
        if id(p) not in new and p.card.is_creature and (p.is_token or any(
                c is p.card for c in g.graveyard)):
            tell(g, "dies", None, yours(p))
    for who, life in lives:
        old = next((n for w, n in was[1] if w is who), life)
        if life < old:
            tell(g, "lose", who, amount=int(old - life))


def yours(p) -> Spell:
    out = of_yours(p.card)
    out.token = p.is_token
    return out


def you_pay(g, tax) -> bool:
    """You pay {tax} from mana you did not use, unless an instant you hold
    needs it."""
    pay = getattr(g, "response_pay", None)
    if pay is None or not pay({"gen": tax}, dry=True):
        return False
    for c in g.hand:
        if "Instant" not in c.types:
            continue
        cost = OPP.response_cost_of(g, c)
        if pay(cost, dry=True) and not pay(
                dict(cost, gen=cost.get("gen", 0) + tax), dry=True):
            return False
    if not pay({"gen": tax}):
        return False
    g.m["pod_event_taxes_you_paid"] += 1
    return True
