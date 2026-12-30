"""Opponents set up by hand, for the tests.

Every opponent plays a real deck (`edhmc.pod_decks`), so a game built with
`Game(...)` has three opponents who draw, cast and attack with cards the test
never asked for. A test that wants to know what is there says so here:

    g = quiet(Game(...))                 three opponents with nothing
    out(g, 1, 2)                         two of them have left the game
    field(o, body(3, 3), body(1, 1))     its creatures, exactly these
    holds(o, "Counterspell", lands=2)    its hand, and its untapped lands

`body(power, toughness, ...)` is a creature with no card behind it, so no text;
`CARD[name]` is a card of the pod's census, `CARD[name].body` its creature.
"""
from edhmc import opponents as OPP
from edhmc import pod_decks as PD
from edhmc import pod_permanents as PP

CARD = {c.name: c for c in PD.cards()}
LIBRARY = 60            # lands: it draws them, plays one a turn, casts nothing


def known(deck):
    """{name: Card} of a deck: its list as staged and as committed, its
    commander, and every card its module keeps as a constant -- a card that was cut still has its
    rule in the engine, and a test may still pin it."""
    from edhmc.engine import Card
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    cards, cmd = build_pending(deck)
    module = DECKS[deck].module
    out = {v.name: v for v in vars(module).values() if isinstance(v, Card)}
    out.update((c.name, c) for c in module.build()[0])
    return {**out, **{c.name: c for c in cards}, cmd.name: cmd}


def quiet(g):
    """Every opponent's hand, graveyard, battlefield and command zone emptied,
    its library all Forests. It still takes its turns: it draws a Forest and
    plays it, and has nothing to cast. Returns `g`."""
    for o in g.opponents:
        d = o.deck
        d.hand, d.graveyard, d.held = [], [], []
        d.library = [CARD["Forest"]] * LIBRARY
        d.lands, d.fields, d.sources, d.pool = 0, [], [], []
        d.combos, d.in_hand = [], frozenset()
        o.commander, o.goaded_birds = None, 0.0
        o.perms, o.treasures, o.mana_left = [], 0.0, 0.0
        o.mana_rows = [OPP.PodMana(0.0, 0, 0.0, 0.0)]
        field(o)
    return g


def out(g, *seats):
    """The opponents in these seats have lost and left the game (800.4a)."""
    for i in seats:
        o = g.opponents[i]
        o.alive, o.life = False, 0.0
        field(o)


def body(power, toughness=None, mv=2, **more):
    """A creature of the pod's with no card behind it. `more` is any other
    field of `opponents.PodBody`: `kw=frozenset({"flying"})`, `utility=True`
    (stays home), `reach=True` (a flier has it too), `mana=True`, `ward=2`."""
    return OPP.PodBody(power if toughness is None else toughness, mv,
                       power=power, **more)


PLAIN = next(c for c in PD.cards() if c.kind == "creature"
             and not c.effects and not c.statics)


def nontoken(power, toughness=None, mv=2, **more):
    """`body`, with a creature card behind it: not a token (Kalitas asks)."""
    return body(power, toughness, mv, card=PLAIN, **more)


def field(o, *bodies, tapped=()):
    """`o`'s creatures are exactly these, in this order: a `PodBody`, or the
    name of a card. `tapped`: the places of the tapped ones."""
    o.bodies = [CARD[b].body._replace() if isinstance(b, str) else b
                for b in bodies]
    o.body_tapped = [k in tapped for k in range(len(bodies))]
    o.creatures, o.sick = float(len(bodies)), []
    return o


def perms(o, *names):
    """These artifacts, enchantments and planeswalkers join its battlefield."""
    for n in names:
        p = PP.PodPerm(CARD[n].data)
        p.card = CARD[n]
        o.perms.append(p)
    return o


def holds(o, *names, lands=None, mana=None):
    """`o`'s hand is exactly these cards; `lands`, how many lands it has, all
    untapped; `mana`, what it has untapped now if that is something else."""
    o.deck.hand = [CARD[n] for n in names]
    if lands is not None:
        o.deck.lands, o.mana_left = lands, float(lands)
        PD.note_row(o)
    if mana is not None:
        o.mana_left = float(mana)
    return o
