#!/usr/bin/env python3
"""A card played by HANDLERS hung on the committed engines (§0z389).

`tools.screen` plays a card no engine has code for: its text, read by the pod's
census grammar, becomes handlers here, called by wrappers round the engine's
own methods. The engines are not edited and no fingerprint moves; with no
candidate the wrapped engine plays the unwrapped game (`tests/test_screen.py`).
`install` changes the engine's class for the life of the process: call it in a
worker or a test, never beside a measurement of something else.

EVENTS a handler may name (`src` is the candidate's permanent):
  enter(g,src) sees(g,src,perm) left(g,src,perm,died) gone(g,perm,died)
  batch(g,src,info) upkeep pre main main2 combat end (g,src)
  attack(g,src,attackers) dmg(g,src,attackers,lost) cast(g,src,card)
  spell(g,card) gain(g,src,n) draw(g,src,n) poddeaths(g,src,o,n)
  pod(g,src,event,o,what)   an opponent's "cast", "draw", "enters",
                            "discard" (`pod_events.tell`), or your discard,
                            `o` None
  pump(g,src,perm) -> (power, toughness)

The harness is §0z387's (`diagnostics/archive/card_screen_20261226`), less the
hooks only its hand-written cards used.
"""
import dataclasses
import importlib
import sys
from collections import Counter

from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc import pod_events as PE
from edhmc.engine import BaseGame, Card, Permanent
from edhmc.registry import DECKS


# A trigger inside a trigger, this many deep, is a combo with the deck's own
# cards (a drain on lifegain beside Exquisite Blood): far enough to kill a
# table, and no further.
LOOP = 120
sys.setrecursionlimit(20000)


class Cur:
    """The candidate being played now, and the counters of its own text."""
    card = None
    on = {}
    fires = 0
    name = ""


def S(g):
    s = g.__dict__.get("_scr")
    if s is None:
        s = g.__dict__["_scr"] = dict(
            seen={}, eot={}, busy=False, deep=0, spells=[], tok=None, turn={},
            host=None, var={}, moved=Counter())
    return s


def fire(k=1):
    Cur.fires += k


def srcs(g):
    n = Cur.name
    return [p for p in g.board if p.card.name == n]


_FAST = [None, ()]


def fsrcs(g):
    """`srcs` for the power reads, thousands to a combat: kept while the
    board's length and its last permanent are the same."""
    b = g.board
    if not b:
        return ()
    k = (id(b), len(b), id(b[-1]), g.turn, Cur.name)
    if _FAST[0] != k:
        _FAST[0], _FAST[1] = k, srcs(g)
    return _FAST[1]


def is_c(g, p):
    return EN.is_battlefield_creature(g, p)


def call(g, ev, *a):
    f = Cur.on.get(ev)
    if f is None or g.result is not None:
        return
    s = S(g)
    if s["deep"] >= LOOP:               # a loop that has not won by now
        return
    s["deep"] += 1
    try:
        for p in srcs(g):
            if g.result is not None:
                return
            f(g, p, *a)
    finally:
        s["deep"] -= 1


def snapshot_tokens(g):
    t = getattr(g, "tokens", None)
    return dict(t) if isinstance(t, dict) else {}


def flush(g):
    if Cur.card is None or g.result is not None:
        return
    s = S(g)
    if s["busy"]:
        return
    s["busy"] = True
    try:
        for _ in range(60):
            if g.result is not None:
                return
            seen = s["seen"]
            now = {id(p): p for p in g.board}
            ent = [p for p in g.board if id(p) not in seen]
            lef = [p for i, p in seen.items() if i not in now]
            tok, was = snapshot_tokens(g), s["tok"] or {}
            s["seen"], s["tok"] = now, tok
            up = {k: v - was.get(k, 0) for k, v in tok.items()
                  if v > was.get(k, 0)}
            dn = {k: was[k] - v for k, v in tok.items() if v < was.get(k, 0)}
            spells, s["spells"] = s["spells"], []
            if not (ent or lef or up or dn or spells):
                break
            step(g, ent, lef, up, dn, spells)
    finally:
        s["busy"] = False


def step(g, ent, lef, up, dn, spells):
    on = Cur.on
    if "spell" in on:
        for c in spells:
            if g.result is None:
                on["spell"](g, c)
    if "enter" in on:
        for p in ent:
            if p.card.name == Cur.name and g.result is None:
                on["enter"](g, p)
    if "sees" in on:
        for q in ent:
            for p in srcs(g):
                if p is not q and g.result is None:
                    on["sees"](g, p, q)
    fates = []
    if lef:
        yard = {id(c) for c in g.graveyard}
        for q in lef:
            died = (q.is_token or id(q.card) in yard
                    or q.card is getattr(g, "commander", None))
            fates.append((q, died))
        if "left" in on:
            watchers = srcs(g) + [q for q in lef if q.card.name == Cur.name]
            for q, died in fates:
                for p in watchers:
                    if g.result is None:
                        on["left"](g, p, q, died)
        if "gone" in on:
            for q, died in fates:
                if q.card.name == Cur.name and g.result is None:
                    on["gone"](g, q, died)
    if "batch" in on:
        info = dict(
            tokens=sum(up.values()) + sum(1 for p in ent if p.is_token),
            artifacts=sum(up.values()) + sum(
                1 for p in ent if "Artifact" in p.card.types),
            art_out=sum(dn.values()) + sum(
                1 for q, d in fates if d and "Artifact" in q.card.types),
            tok_out=sum(dn.values()) + sum(1 for q, d in fates if q.is_token),
            kinds_out=dn, ent=ent, fates=fates)
        for p in srcs(g):
            if g.result is None:
                on["batch"](g, p, info)


def once(g, key):
    """True the first time `key` is asked this turn (yours or the pod's)."""
    t = S(g)["turn"]
    if t.get(key):
        return False
    t[key] = True
    return True


# ---- what a handler does to the game -------------------------------------

def _lethal(g):
    if g.result == "win" and g.m["turn_lethal"] == 99:
        g.m["turn_lethal"] = g.turn


def each(g, n):
    if n > 0 and g.result is None:
        d = OPP.damage_each(g, float(n))
        g.m["damage"] += d
        fire()
        _lethal(g)
        return d
    return 0.0


def one(g, n, target=None):
    if n > 0 and g.result is None:
        d = OPP.damage_single(g, float(n), target=target)
        g.m["damage"] += d
        fire()
        _lethal(g)
        return d
    return 0.0


def gain(g, n):
    if n <= 0:
        return
    mod = importlib.import_module(type(g).__module__)
    if type(g).__module__.endswith("karlov"):
        mod.gain_life(g, n)
    elif callable(getattr(g, "gain_life", None)):
        g.gain_life(n)
    else:
        g.your_life += n
        note_gain(g, n)
    fire()


def note_gain(g, n):
    t = S(g)["turn"]
    t["gained"] = t.get("gained", 0) + n


def draw(g, n=1, may=True):
    n = int(n)
    if n <= 0 or (may and not EN.draw_is_safe(g, n)):
        return False
    g.draw(n)
    fire(n)
    return True


def mill(g, n):
    out = []
    for _ in range(int(n)):
        if not g.library:
            break
        c = g.library.pop()
        g.graveyard.append(c)
        out.append(c)
    return out


def take(zone, card):
    for i, c in enumerate(zone):
        if c is card:
            return zone.pop(i)
    return None


def tokens(g, n, p, t, sub, artifact=False, tags=(), **flags):
    """n creature tokens through the engine's own token path."""
    n = int(n)
    if n <= 0:
        return []
    n = min(n, 40)
    before = {id(q) for q in g.board}
    eng = type(g).__module__.rsplit(".", 1)[1]
    types = frozenset({"Creature", "Artifact"} if artifact else {"Creature"})
    if eng in ("saga", "house", "shilgengar"):
        c = Card(name=f"{sub} token", types=types, power=p, toughness=t,
                 tags=frozenset(tags), **flags)
        if eng == "shilgengar":
            for _ in range(n):
                g.make_creature_token(c)
        else:
            g.tokens(c, n)
        made = [q for q in g.board if id(q) not in before
                and q.card.name == c.name]
    else:
        kw = {"artifact": True} if artifact and eng in ("tivit", "rendmaw") else {}
        if eng == "lorehold":          # its method is a stub: "makes none"
            importlib.import_module(type(g).__module__).make_tokens(
                g, n, p, t, sub)
        else:
            g.make_tokens(n, p, t, sub, **kw)
        made = [q for q in g.board if id(q) not in before and q.is_token
                and q.card.name.startswith(sub)]
        want = {k: v for k, v in flags.items()}
        if artifact and not kw:
            want["types"] = types
        if want:
            for q in made:
                q.card = dataclasses.replace(q.card, **want)
    fire(len(made))
    return made


def treasures(g, n):
    n = int(n)
    if n <= 0:
        return
    eng = type(g).__module__.rsplit(".", 1)[1]
    mod = importlib.import_module(type(g).__module__)
    if eng == "tivit":
        mod.make_token(g, "Treasure", n)
    elif eng in ("saga", "house"):
        g.tokens(mod.TREASURE, n)
    elif eng == "rendmaw":
        g.make_treasures(n)
    elif eng == "azusa":                     # it keeps them as mana (§0z153)
        g.bonus_mana += [mod.TreasureMana(frozenset("WUBRGC"))
                         for _ in range(n)]
    else:
        g.treasures += n
    fire(n)


def spare(g):
    return len(g.available_mana())


def eot(g, perm, k):
    e = S(g)["eot"]
    e[id(perm)] = e.get(id(perm), 0) + k


def creatures(g):
    return [p for p in g.board if is_c(g, p)]


def best(g, pool=None):
    pool = creatures(g) if pool is None else pool
    return max(pool, key=lambda p: (g.power_of(p) + 2 * OPP.flying_of(g, p)
                                    - 3 * bool(p.sick), g.power_of(p)),
               default=None)


def put(g, card, tapped=False):
    """A card from your graveyard (already taken out) onto the battlefield."""
    eng = type(g).__module__.rsplit(".", 1)[1]
    mod = importlib.import_module(type(g).__module__)
    fire()
    if eng == "shilgengar":
        perm = g.make_permanent(card, sick=True, tapped=tapped)
        if card.is_creature:
            g.creature_entered(perm)
        return perm
    if eng == "karlov":
        mod.enter_permanent(g, card)
    elif eng == "lorehold":
        mod.enters_battlefield(g, card)
    elif eng in ("saga", "house"):
        g.enter_permanent(card)
    elif eng == "azusa":
        g.make_permanent(card, tapped=tapped)
    else:
        perm = Permanent(card=card, sick=not card.haste, base_p=card.power,
                         base_t=card.toughness)
        g.board.append(perm)
        (mod.run_etb if eng == "tivit" else EN.run_etb)(g, perm)
    return next((p for p in g.board if p.card is card), None)


def yard(g, ok=lambda c: True):
    return [c for c in g.graveyard if ok(c)]


def rank(c):
    return (c.priority, c.free_mv)


def die(g, perm):
    """Sacrifice/destroy one of your creatures, the engine's own way."""
    g.sacrifice(perm)


# ---- the wrappers ---------------------------------------------------------

def install(deck):
    eng = DECKS[deck].sim.__module__.rsplit(".", 1)[1]
    m = importlib.import_module("edhmc." + eng)
    cls = [v for v in vars(m).values() if isinstance(v, type)
           and issubclass(v, BaseGame) and v is not BaseGame
           and v.__module__ == m.__name__][0]
    if getattr(cls, "_screened", False):
        return m, cls
    cls._screened = True

    def wrap(name, make):
        setattr(cls, name, make(getattr(cls, name)))

    def after(name, *evs, pre=()):
        def make(old):
            def f(g, *a, **k):
                if Cur.card is not None and pre:
                    flush(g)
                    for e in pre:
                        act(g, e)
                r = old(g, *a, **k)
                if Cur.card is not None:
                    flush(g)
                    for e in evs:
                        act(g, e)
                return r
            return f
        wrap(name, make)

    def act(g, e):
        if g.result is not None:
            return
        s = S(g)
        f = Cur.on.get(e)
        if f is not None:
            s["busy"] = True
            try:
                call(g, e)
            finally:
                s["busy"] = False
        flush(g)

    def mana(old):
        def f(g, *a, **k):
            if Cur.card is not None and not S(g)["busy"]:
                flush(g)
            return old(g, *a, **k)
        return f
    wrap("available_mana", mana)

    def paying(old):
        """Nothing resolves between choosing and paying (601.2, 602.2): a
        candidate's trigger taking the card an ability had picked crashed."""
        def f(g, *a, **k):
            s = S(g) if Cur.card is not None else None
            if s is None or s["busy"]:
                return old(g, *a, **k)
            s["busy"] = True
            try:
                return old(g, *a, **k)
            finally:
                s["busy"] = False
        return f
    wrap("pay", paying)

    def begin(old):
        def f(g, *a, **k):
            if Cur.card is not None:
                flush(g)
                S(g)["turn"] = {}
                S(g)["eot"] = {}
            return old(g, *a, **k)
        return f
    wrap("turn_begin", begin)
    after("turn_upkeep", "upkeep")
    after("turn_main1", "main", pre=("pre",))
    after("combat_begins", pre=("combat",))
    after("turn_main2", "main2")
    after("turn_end", pre=("end",))

    def cleanup(old):
        def f(g, *a, **k):
            r = old(g, *a, **k)
            if Cur.card is not None:
                s = S(g)
                s["eot"], s["turn"] = {}, {}
            return r
        return f
    wrap("turn_cleanup", cleanup)

    def declare(old):
        def f(g, attackers):
            a = old(g, attackers)
            if Cur.card is not None and a and "attack" in Cur.on:
                s = S(g)
                s["busy"] = True
                try:
                    call(g, "attack", a)
                finally:
                    s["busy"] = False
            return a
        return f
    wrap("declare_attackers", declare)

    def damage(old):
        def f(g, attackers):
            if Cur.card is None:
                return old(g, attackers)
            life = [(o, o.life) for o in OPP.living(g)]
            r = old(g, attackers)
            S(g)["lost"] = [(o, b - o.life) for o, b in life if o.life < b]
            return r
        return f
    wrap("combat_damage_step", damage)

    def eoc(old):
        def f(g, attackers, dmg):
            r = old(g, attackers, dmg)
            if Cur.card is not None:
                flush(g)
                if "dmg" in Cur.on and g.result is None:
                    s = S(g)
                    s["busy"] = True
                    try:
                        call(g, "dmg", attackers, s.get("lost", []))
                    finally:
                        s["busy"] = False
                    flush(g)
            return r
        return f
    wrap("end_of_combat", eoc)

    def power(old):
        def f(g, perm):
            r = old(g, perm)
            if Cur.card is not None:
                e = S(g)["eot"]
                if e:
                    r += e.get(id(perm), 0)
                f2 = Cur.on.get("pump")
                if f2 is not None:
                    for p in fsrcs(g):
                        r += f2(g, p, perm)[0]
            return r
        return f
    wrap("power_of", power)

    def tough(old):
        def f(g, perm):
            r = old(g, perm)
            f2 = Cur.on.get("pump") if Cur.card is not None else None
            if f2 is not None:
                for p in fsrcs(g):
                    r += f2(g, p, perm)[1]
            return r
        return f
    wrap("toughness_of", tough)

    def drawn(old):
        def f(g, *a, **k):
            if Cur.card is None or "draw" not in Cur.on:
                return old(g, *a, **k)
            b = g.m["cards_drawn"]
            r = old(g, *a, **k)
            n = g.m["cards_drawn"] - b
            if n > 0:
                call(g, "draw", n)
            return r
        return f
    wrap("draw", drawn)

    # a cast, from the one place every engine reports it
    counter = OPP.countered

    def countered(g, card, idx):
        r = counter(g, card, idx)
        if Cur.card is not None:
            if "cast" in Cur.on and eng != "lorehold":
                call(g, "cast", card)
            if (not r and card.name == Cur.name and eng != "lorehold"
                    and not card.is_permanent):
                S(g)["spells"].append(card)
        return r
    if not getattr(OPP, "_screened", False):
        OPP._screened = True
        OPP.countered = countered
    for modname in ("countered",):
        if getattr(m, modname, None) is counter:
            setattr(m, modname, countered)

    # a gain of life
    def gained(old, karlov=False):
        def f(g, amount, *a, **k):
            if Cur.card is None or amount <= 0:
                return old(g, amount, *a, **k)
            gm = Cur.on.get("gainmod")
            if gm is not None and srcs(g):
                amount = gm(g, amount)
            r = old(g, amount, *a, **k)
            note_gain(g, amount)
            if "gain" in Cur.on and g.result is None:
                call(g, "gain", amount)
            return r
        return f
    if eng == "karlov":
        m.gain_life = gained(m.gain_life)
    elif callable(getattr(cls, "gain_life", None)):
        wrap("gain_life", gained)

    old_pod = getattr(cls, "on_pod_creature_deaths", None)

    def pod_deaths(g, o, n):
        if old_pod is not None:
            old_pod(g, o, n)
        if Cur.card is not None and "poddeaths" in Cur.on:
            call(g, "poddeaths", o, n)
    if old_pod is not None:
        cls.on_pod_creature_deaths = pod_deaths

    if not getattr(PE, "_screened", False):
        PE._screened = True
        told = PE.tell

        def tell(g, event, by, what=None, n=1, amount=0):
            told(g, event, by, what, n, amount)
            if Cur.card is not None and "pod" in Cur.on and (
                    by is not None or event == "discard"):
                for _ in range(int(n)):
                    call(g, "pod", event, by, what)
        PE.tell = tell

    if eng == "lorehold":
        octs = m.on_cast_triggers

        def oct2(g, card, is_copy=False):
            r = octs(g, card, is_copy)
            if Cur.card is not None and "cast" in Cur.on:
                call(g, "cast", card)
            return r
        m.on_cast_triggers = oct2
        ase = m.apply_spell_effects

        def ase2(g, card, *a, **k):
            r = ase(g, card, *a, **k)
            if (Cur.card is not None and card.name == Cur.name
                    and "spell" in Cur.on and g.result is None):
                Cur.on["spell"](g, card)
            return r
        m.apply_spell_effects = ase2
    return m, cls
