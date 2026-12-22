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

`pod_event_triggers` False is the pod before: each once in its upkeep.

THE JUDGEMENTS. "Unless that player pays" is paid out of mana that player had
no use for: an opponent pays when it can still cast its best card, and you
settle at the end of your turn, as the pod does with your Rhystic Study
(§0z246), unless the mana is held for an instant in your hand. Your own draws
are told then too. What would take a permanent or a card from you waits for
the end of your main phases, as the engines cast from a snapshot of them: late,
never lost. A loop (Sanguine Bond with Exquisite Blood) stops at `CAP` triggers
of one ability a round.

NOT HEARD, said out loud: a permanent of yours entering, a spell you copy, a
trigger with a limit or a filter the census does not read (once each turn
still).
"""
import edhmc.opponents as OPP
import edhmc.pod_colours as CO

WHENS = frozenset({"ycast", "ocast", "acast", "landfall", "enters", "ydraw",
                   "odraw", "gain", "swing"})
FILTERED = frozenset({"ycast", "ocast", "acast", "enters"})
TAXED = frozenset({"ocast", "acast", "odraw"})
CAP = 20                # triggers of one card, a round
DEPTH = 6               # one trigger's effect setting off the next
WAITS = frozenset({"answer", "steal", "discard", "wheel"})
FOR = {"cast": ("ycast", "ocast", "acast"), "draw": ("ydraw", "odraw", None)}


def read(when, e) -> tuple:
    """A census effect after its `when`: (the effect, its filter, its tax)."""
    what, args, filt, tax = e[0], e[1:], "", 0
    if when in FILTERED:
        filt, args = args[0], args[1:]
    if when in TAXED:
        args, tax = args[:-1], args[-1]
    return (what,) + tuple(args), filt, tax


class Spell:
    """A spell or a creature as a trigger's filter sees it."""
    __slots__ = ("types", "colours", "legend", "token", "card")

    def __init__(self, types, colours=0, legend=False, token=False,
                 card=None):
        self.types, self.colours, self.legend = types, colours, legend
        self.token, self.card = token, card


def of_card(card, legend=False) -> Spell:
    return Spell(card.types, card.colours, legend, card=card)


def of_yours(card) -> Spell:
    from edhmc.engine import colours_of
    letters = "".join(k for k, word in (
        ("C", "Creature"), ("A", "Artifact"), ("E", "Enchantment"),
        ("P", "Planeswalker"), ("I", "Instant"), ("S", "Sorcery"))
        if word in card.types)
    return Spell(letters, sum(CO.LETTERS[c] for c in colours_of(card)),
                 "Legendary" in card.tags or "Legendary" in card.types)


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
}


def tell(g, event, by, what=None, n=1) -> None:
    """`event` happened `n` times to `by`, an opponent or None for you."""
    if n <= 0 or OPP.game_over(g):
        return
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
                waiting.append((hear, (g, o, when, by, what, n)))
            else:
                hear(g, o, when, by, what, n)


def hear(g, o, when, by, what, n) -> None:
    from edhmc import pod_decks as PD
    cards = []
    if PD.text_on(g, "creature"):
        cards += [b.card for b in OPP.pod_bodies(g, o)
                  if b.card is not None and when in b.card.effects]
    if PD.text_on(g, "perm"):
        cards += [p.card for p in o.perms
                  if p.card is not None and when in p.card.effects]
    for card in cards:
        if when == "enters" and what is not None and what.card is card:
            continue                             # "another creature"
        for e, filt, tax in card.heard[when]:
            if what is not None and not TESTS[filt](what):
                continue
            for _ in range(n):
                if OPP.game_over(g) or not o.alive:
                    return
                fire(g, o, card, when, e, tax, by)


def fire(g, o, card, when, e, tax, by) -> None:
    d, of = o.deck, id(card.base if card.taken else card)    # held for good
    if d.fired.get(of, 0) >= CAP or g.pod_event_depth >= DEPTH:
        g.m["pod_events_capped"] += 1
        return
    d.fired[of] = d.fired.get(of, 0) + 1
    g.m["pod_events"] += 1
    g.m[f"pod_event_{when}"] += 1
    if tax and by is not None:
        if pays(g, by, tax):
            return
    elif tax or (e[0] in WAITS and getattr(g, "pod_seat", None) is None):
        d.owed.append((card, e, tax, when in TAXED))
        return
    settle(g, o, card, e, when in TAXED, by)


def settle(g, o, card, e, that_player, by) -> None:
    from edhmc import pod_decks as PD
    g.pod_event_depth += 1
    try:
        if that_player and e[0] == "ping":
            PD.ping_player(g, o, by, e[1])
        elif that_player and e[0] == "discard":
            if by is None:
                PD.you_discard(g, e[1])
            else:
                PD.discard(g, by, e[1])
        else:
            PD.resolve(g, o, e, 0, card)
    finally:
        g.pod_event_depth -= 1


def pays(g, o, tax) -> bool:
    """Does opponent `o` pay {tax}? Out of what its best card leaves."""
    from edhmc import pod_decks as PD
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
    if not any(o.deck is not None and o.deck.listens for o in g.opponents):
        return
    drawn, g.pod_draws_told = g.m["cards_drawn"] - g.pod_draws_told, \
        g.m["cards_drawn"]
    tell(g, "draw", None, n=int(drawn))
    for o in g.opponents:
        if o.deck is None:
            continue
        owed, o.deck.owed = o.deck.owed, []
        for card, e, tax, that_player in owed:
            if OPP.game_over(g):
                return
            if not o.alive:
                break
            if tax and you_pay(g, tax):
                continue
            settle(g, o, card, e, that_player, None)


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
