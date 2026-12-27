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
  grant(g,src,perm,keyword) -> bool   `keywords.LENT`'s, while it is true
  less(g,src,card) -> generic mana less     lands(g) -> land drops more
  exploit, face up, monstrous (g,src)   what `keywords.tell` says of itself
  wake                      it reads `g.kw`, from the first turn on

The harness is §0z387's (`diagnostics/archive/card_screen_20261226`), less the
hooks only its hand-written cards used.
"""
import importlib
import sys
from collections import Counter

from edhmc import actions as AC
from edhmc import effects as FX
from edhmc import engine as EN
from edhmc import keywords as KW
from edhmc import opponents as OPP
from edhmc import pod_events as PE
from edhmc.decks._evasion import LEGENDARY
from edhmc.engine import BaseGame, Permanent
from edhmc.registry import DECKS
from tools import card_db as DB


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

# (`edhmc.effects`, the same for every engine; here they are counted.)

def each(g, n):
    if n > 0 and g.result is None:
        d = FX.each(g, n)
        fire()
        return d
    return 0.0


def one(g, n, target=None):
    if n > 0 and g.result is None:
        d = FX.one(g, n, target)
        fire()
        return d
    return 0.0


def gain(g, n):
    if n <= 0:
        return
    if not FX.gain(g, n):
        note_gain(g, n)
    fire()


def note_gain(g, n):
    t = S(g)["turn"]
    t["gained"] = t.get("gained", 0) + n


def draw(g, n=1, may=True):
    n = FX.draw(g, n, may)
    fire(n)
    return bool(n)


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


def tokens(g, n, p, t, sub, **flags):
    made = FX.tokens(g, n, p, t, sub, **flags)
    fire(len(made))
    return made


def treasures(g, n):
    fire(FX.treasures(g, n))


def action(g, what, src, n):
    """A keyword action, `edhmc.actions`."""
    AC.ACTIONS[what](g, src, n)
    fire()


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
    fire()
    return FX.put(g, card, tapped)


def blink(g):
    """Your creature with the most to say as it enters, out and back in."""
    pool = [p for p in creatures(g) if not p.is_token
            and p.card is not g.commander and p.card.front is None
            and "enters" in (DB.find(p.card.name) or {"text": ""})["text"]
            and p.card.name != Cur.name]
    if pool:
        p = max(pool, key=lambda p: (p.tapped or p.sick, p.card.priority))
        KW.leave(g, p)
        FX.put(g, p.card)
        fire()


def copied(g, src=None, legend=False):
    """The creature of yours a copy is made of: the most expensive one, no
    legend unless the copy isn't one (704.5j)."""
    pool = [p for p in creatures(g) if p is not src and p.card.front is None
            and (legend or p.card.name not in LEGENDARY)]
    return max(pool, key=lambda p: (p.card.free_mv, g.power_of(p)),
               default=None)


def twin(g, src=None, legend=False):
    p = copied(g, src, legend)
    if p is not None:
        FX.copy_token(g, p.card)
        fire()


def clone(g, src):
    """It entered as a copy of your best other creature."""
    p = copied(g, src)
    if p is not None:
        for i, q in enumerate(g.board):
            if q is src:
                g.board.pop(i)
                break
        FX.put(g, EN._replace(p.card, front=None))
        fire()


def doubled(times, plus):
    """"That many tokens are created" times or plus: the ones too few follow
    each batch as it is seen, and are not doubled themselves."""
    def f(g, src, q):
        if not q.is_token:
            return
        done = S(g)["var"].setdefault("doubled", set())
        if id(q) in done:
            return
        t = S(g)["turn"]
        more = times - 1
        if plus and not t.get(id(q.card)):           # once a batch, about
            t[id(q.card)] = True
            more = plus
        for _ in range(more):
            p = Permanent(card=EN._replace(q.card), is_token=True,
                          tapped=q.tapped, sick=q.sick, counters=q.counters)
            done.add(id(p))
            g.board.append(p)
            fire()
    return f


def level_up(cost, n):
    """A CLASS's "{cost}: Level n", from the mana the turn leaves."""
    def f(g, src):
        v = S(g)["var"]
        if v.get((id(src), "class"), 1) == n - 1 and spare(g) >= cost \
                and g.pay({"gen": cost}):
            v[id(src), "class"] = n
            fire()
    return f


def at_level(n):
    return lambda g, src: S(g)["var"].get((id(src), "class"), 1) >= n


def chapter(last, acts):
    """A SAGA (714): its lore counter as it enters and each main phase 1; the
    chapter's text; gone after the last."""
    def f(g, s):
        lore = S(g)["var"]
        at = lore[id(s)] = lore.get(id(s), 0) + 1
        for act in acts.get(at, ()):
            if g.result is None:
                act(g, s, 1)
        if at >= last and KW.on_board(g, s):
            FX.bury(g, s)
    return f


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
                if "wake" in Cur.on:
                    KW.wake(g)
                flush(g)
                S(g)["turn"] = {}
                S(g)["eot"] = {}
            return old(g, *a, **k)
        return f
    wrap("turn_begin", begin)
    after("turn_upkeep", "upkeep")

    def drops(old):
        def f(g):
            n = old(g)
            h = Cur.on.get("lands") if Cur.card is not None else None
            return n + (h(g) if h is not None else 0) * len(srcs(g))
        return f
    wrap("turn_land_drops", drops)

    def fights(old):
        """An additional combat phase (one a turn), all your creatures
        untapped for it."""
        def f(g, *a, **k):
            r = old(g, *a, **k)
            if Cur.card is None or not S(g)["turn"].pop("combats", 0):
                return r
            for p in creatures(g):
                p.tapped = False
            S(g)["turn"]["fought"] = True
            n = len(g.damage_by_turn)
            if g.result is None:
                r = old(g, *a, **k)
                g.m["screen_combats"] += 1
            for x in g.damage_by_turn[n:]:           # one turn, one number
                g.damage_by_turn[n - 1] += x
            del g.damage_by_turn[n:]
            return r
        return f
    wrap("turn_combat", fights)

    def round_(old):
        """An extra turn comes before the pod's (500.7)."""
        def f(g, extra=False):
            while Cur.card is not None and g.result is None \
                    and S(g)["var"].get("turns", 0) > 0:
                S(g)["var"]["turns"] -= 1
                g.m["extra_turns_taken"] += 1
                if g.play_your_turn(True):
                    return None
            return old(g, extra)
        return f
    wrap("turn_pod", round_)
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

    if not getattr(KW, "_screened", False):
        KW._screened = True
        granted = KW.granted

        def lent(g, perm, k):
            if granted(g, perm, k):
                return True
            f = Cur.on.get("grant") if Cur.card is not None else None
            return f is not None and any(f(g, p, perm, k) for p in fsrcs(g))
        KW.granted = lent

        def told_of(g, event, perm):
            """What `keywords` did with the candidate."""
            if Cur.card is None or perm.card.name != Cur.name:
                return
            if event == "worn":
                S(g)["host"] = g.kw.worn[1]
            elif event in Cur.on and g.result is None:
                Cur.on[event](g, perm)
        KW.HEAR.append(told_of)

        def less(g, card):
            f = Cur.on.get("less") if Cur.card is not None else None
            return sum(f(g, p, card) for p in fsrcs(g)) if f else 0
        KW.CHEAPER.append(less)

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
