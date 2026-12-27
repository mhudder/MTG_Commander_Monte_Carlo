"""WHAT AN EFFECT DOES TO A GAME, the same call for every engine (§0z393).

Each engine has its own token path, Treasure pile and life-gain event; a rule
written once for all of them -- a keyword (`edhmc.keywords`), a card the screen
reads (`tools.screen_play`) -- says "two Treasures" here and gets the engine's
own. What was done is returned, so a caller can count it.

    tokens(g, n, p, t, sub)   creature tokens: the permanents made
    treasures(g, n)           the engine's Treasures
    gain(g, n)                a life-gain event
    each(g, n) / one(g, n)    each opponent, or one of them, loses n
    draw(g, n, may)           a "may" asks `draw_is_safe` first
    put(g, card)              a card onto the battlefield, its ETB fired
    copy_token(g, card)       a token that is a copy of it, likewise
    copy_spell(g, card)       a copy of an instant or sorcery resolves
    bury(g, perm)             sacrificed for its own ability
    cast_free(g, card)        cast without paying its mana cost
"""
import dataclasses
import functools
import importlib

from edhmc import engine as EN
from edhmc import opponents as OPP


ENGINES = ("rendmaw", "lorehold", "karlov", "tivit", "shilgengar", "azusa",
           "trostani", "saga", "house")


@functools.lru_cache(None)
def _engine(cls) -> str:
    """The engine a class is, or is built on: one that inherits another's
    game (`deck_template`) makes its tokens the same way (§0z325)."""
    mine = [c.__module__.rsplit(".", 1)[-1] for c in cls.__mro__]
    return next((m for m in mine if m in ENGINES), mine[0])


def engine_of(g) -> str:
    return _engine(type(g))


def _module(g):
    return importlib.import_module("edhmc." + engine_of(g))


def _lethal(g):
    if g.result == "win" and g.m["turn_lethal"] == 99:
        g.m["turn_lethal"] = g.turn


def each(g, n) -> float:
    if n <= 0 or g.result is not None:
        return 0.0
    d = OPP.damage_each(g, float(n))
    g.m["damage"] += d
    _lethal(g)
    return d


def one(g, n, target=None) -> float:
    if n <= 0 or g.result is not None:
        return 0.0
    d = OPP.damage_single(g, float(n), target=target)
    g.m["damage"] += d
    _lethal(g)
    return d


def gain(g, n) -> bool:
    """True if the engine has a life-gain event of its own."""
    if n <= 0:
        return True
    if engine_of(g) == "karlov":
        _module(g).gain_life(g, n)
    elif callable(getattr(g, "gain_life", None)):
        g.gain_life(n)
    else:
        g.your_life += n
        return False
    return True


def draw(g, n=1, may=True) -> int:
    n = int(n)
    if n <= 0 or (may and not EN.draw_is_safe(g, n)):
        return 0
    g.draw(n)
    return n


def tokens(g, n, p, t, sub, artifact=False, tags=(), **flags) -> list:
    """n creature tokens through the engine's own token path."""
    n = min(int(n), 40)
    if n <= 0:
        return []
    before = {id(q) for q in g.board}
    eng = engine_of(g)
    types = frozenset({"Creature", "Artifact"} if artifact else {"Creature"})
    if eng in ("saga", "house", "shilgengar"):
        c = EN.Card(name=f"{sub} token", types=types, power=p, toughness=t,
                 tags=frozenset(tags), **flags)
        if eng == "shilgengar":
            for _ in range(n):
                g.make_creature_token(c)
        else:
            g.tokens(c, n)
        return [q for q in g.board if id(q) not in before
                and q.card.name == c.name]
    if eng == "trostani":
        c = EN.Card(name=f"{sub} token", types=types, power=p, toughness=t,
                 tags=frozenset(tags), **flags)
        return list(g.create_tokens(c, n) or ())
    if eng != "lorehold" and type(g).make_tokens is EN.BaseGame.make_tokens:
        out = []                    # an engine with no token maker of its own
        for _ in range(n):
            out.append(EN.Permanent(card=EN.Card(
                name=f"{sub} token", types=types, power=p, toughness=t,
                tags=frozenset(tags), **flags), is_token=True))
            g.board.append(out[-1])
        g.m["tokens_made"] += n
        return out
    kw = {"artifact": True} if artifact and eng in ("tivit", "rendmaw") else {}
    if eng == "lorehold":              # its method is a stub: "makes none"
        _module(g).make_tokens(g, n, p, t, sub)
    else:
        g.make_tokens(n, p, t, sub, **kw)
    made = [q for q in g.board if id(q) not in before and q.is_token
            and q.card.name.startswith(sub)]
    want = dict(flags)
    if artifact and not kw:
        want["types"] = types
    if want:
        for q in made:
            q.card = dataclasses.replace(q.card, **want)
    return made


def treasures(g, n) -> int:
    n = int(n)
    if n <= 0:
        return 0
    if engine_of(g) in ("saga", "house"):
        g.tokens(_module(g).TREASURE, n)
    else:
        OPP.GF.your_treasure(g, n)
    return n


def put(g, card, tapped=False):
    """A nonland permanent card, already out of the zone it was in, onto the
    battlefield under your control."""
    _enter(g, card, tapped)
    perm = next((p for p in reversed(g.board) if p.card is card), None)
    if perm is not None and tapped:
        perm.tapped = True
    return perm


def _enter(g, card, tapped) -> None:
    """The engine's own way for a permanent that is put, not cast."""
    eng, mod = engine_of(g), _module(g)
    if eng == "karlov":
        mod.enter_permanent(g, card)
    elif eng == "lorehold":
        mod.enters_battlefield(g, card)
    elif eng in ("saga", "house", "trostani"):
        g.enter_permanent(card)
    else:
        from edhmc.pod_copies import your_enter
        if hasattr(g, "make_permanent"):
            perm = g.make_permanent(card, sick=True, tapped=tapped)
        else:
            perm = EN.Permanent(card=card, sick=True, tapped=tapped)
            EN.enter_loyalty(perm)
            g.board.append(perm)
        if eng != "shilgengar" or card.is_creature:
            your_enter(g, perm)


def bury(g, perm) -> None:
    """Sacrificed for its own ability: a card to the graveyard, a token to
    nowhere (111.7)."""
    g.board.remove(perm)
    if not perm.is_token:
        g.graveyard.append(perm.card)


def resolve(g, card) -> None:
    """`card` resolves, whatever was paid for it, by the engine's own
    resolution: a permanent enters, an instant or sorcery does what the
    engine knows of it and goes to the graveyard."""
    eng, mod = engine_of(g), _module(g)
    if eng in ("karlov", "tivit"):
        mod.resolve(g, card)
    elif eng == "lorehold":
        mod.cast_free(g, card)
    elif eng != "rendmaw":
        g.resolve(card)
    elif card.is_permanent:
        put(g, card)
    else:
        if "wipe" in card.tags:
            mod.resolve_wipe_spell(g, card)
        g.graveyard.append(card)


def copy_token(g, card, tapped=False, **except_):
    """A token that is a copy of `card`, `except_` its Card fields ("except
    it's a 1/1"), entering as the card does. It is made as a card and then
    marked a token: an ETB that asks for a nontoken creature hears one."""
    perm = put(g, dataclasses.replace(card, front=None, **except_), tapped)
    if perm is not None:
        perm.is_token = True
        g.m["tokens_made"] += 1
    return perm


def copy_spell(g, card) -> None:
    """A copy of an instant or sorcery resolves; it is in no zone after. In
    karlov its resolution also fires the cast triggers, one too many."""
    c = EN.token_of(card)
    if engine_of(g) == "lorehold":
        _module(g).apply_spell_effects(g, c, from_hand=False)
        return
    resolve(g, c)
    for zone in (g.graveyard, g.library, g.hand):
        for i, x in enumerate(zone):
            if x is c:
                del zone[i]
                return


def cast_free(g, card, exile=False) -> bool:
    """Cast `card`, already out of its zone, without paying its mana cost
    (601.2, 118.9): it can be countered. False if it was. `exile`: it goes
    there and not to the graveyard."""
    idx = g.spells_this_turn
    g.spells_this_turn += 1
    if OPP.countered(g, card, idx):
        g.spell_countered(card)
    else:
        resolve(g, card)
        idx = None
    if exile:
        for i, x in enumerate(g.graveyard):
            if x is card:
                del g.graveyard[i]
                break
    return idx is None
