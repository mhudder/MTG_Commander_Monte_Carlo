#!/usr/bin/env python3
"""A SCREEN of ~15 new cards per deck, each a PROTOTYPE outside the engines.

One candidate at a time takes one slot from a weak, model-evaluated card of
the deck, on the same seeds as the deck as it stands, so every number is a
real swap. The candidate's text is played by handlers in `card_screen_cards`
that hang on wrappers put round the engine's own methods; the engines are not
edited, no fingerprint moves, and with no candidate the wrapped engine plays
exactly the unwrapped game (`--check`).

    python -m <this> DECK N SEED0 [CARD ...]     # one deck
    python -m <this> --check                     # wrappers change nothing

A prototype is not an implementation: nothing here is a ledger entry, and a
good row is a reason to run the add-card procedure, not to swap.

EVENTS a handler may name (src is the candidate's permanent):
  enter(g,src) sees(g,src,perm) batch(g,src,info) left(g,src,perm,died)
  gone(g,perm,died) upkeep pre main combat attack(g,src,attackers)
  dmg(g,src,attackers,lost) end cast(g,src,card) spell(g,card)
  gain(g,src,n) gainmod(g,n) draw(g,src,n) poddeaths(g,src,o,n)
  land(g,src,card) dice(g,src,results) pump(g,src,perm) yard(g) hand(g)
"""
import dataclasses, importlib, json, math, multiprocessing as mp, os, re, signal, sys, time
from collections import Counter
from edhmc import engine as EN, opponents as OPP
from edhmc.decks import _evasion as EV
from edhmc.engine import Card, Permanent, BaseGame
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending

sys.setrecursionlimit(20000)
HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = {"dathonlist": "saga"}
CUT = {"house": None, "tivit": "Lightning Greaves", "karlov": "Mother of Runes",
       "lorehold": "Artist's Talent", "azusa": "Abundance",
       "dathonlist": "Enchantress's Presence", "shilgengar": "Dark Prophecy",
       "rendmaw": "Erebos, Bleak-Hearted"}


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
            seen={}, eot={}, busy=False, spells=[], tok=None, turn={},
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
    if f is None:
        return
    for p in srcs(g):
        if g.result is not None:
            return
        f(g, p, *a)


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
    fire()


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


def angels(g, n=1, vigilance=False):
    if type(g).__module__.endswith("shilgengar"):
        g.make_angel_tokens(int(n), vigilance=vigilance)
        fire(int(n))
    else:
        tokens(g, n, 4, 4, "Angel", flying=True, vigilance=vigilance)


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
    else:
        g.treasures += n
    fire(n)


def pay(g, **cost):
    ok = bool(g.pay({k: v for k, v in cost.items() if v}))
    if ok:
        fire()
    return ok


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


def fly_all(g):
    """Your creatures have flying until the turn ends."""
    old = g.__dict__.get("flying_granted")
    S(g)["var"]["flyall"] = (old,)
    g.flying_granted = lambda perm: True


def die(g, perm):
    """Sacrifice/destroy one of your creatures, the engine's own way."""
    g.sacrifice(perm)


# ---- the wrappers ---------------------------------------------------------

def install(deck):
    eng = ENGINE.get(deck, deck)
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
                if e in ("yard", "hand"):
                    f(g)
                else:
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
    after("turn_main1", "main", "yard", pre=("hand", "pre"))
    after("combat_begins", pre=("combat",))
    after("turn_main2", "main", "yard", "main2", pre=("hand",))
    after("turn_end", pre=("end",))

    def cleanup(old):
        def f(g, *a, **k):
            r = old(g, *a, **k)
            if Cur.card is not None:
                s = S(g)
                s["eot"], s["turn"] = {}, {}
                fa = s["var"].pop("flyall", None)
                if fa is not None:
                    if fa[0] is None:
                        g.__dict__.pop("flying_granted", None)
                    else:
                        g.flying_granted = fa[0]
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
                        r += f2(g, p, perm)
            return r
        return f
    wrap("power_of", power)

    def tough(old):
        def f(g, perm):
            r = old(g, perm)
            f2 = Cur.on.get("pump") if Cur.card is not None else None
            if f2 is not None and not Cur.on.get("pump_power_only"):
                for p in fsrcs(g):
                    r += f2(g, p, perm)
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

    if eng == "lorehold":
        octs = m.on_cast_triggers

        def oct2(g, card, is_copy=False):
            r = octs(g, card, is_copy)
            if Cur.card is not None and "cast" in Cur.on:
                call(g, "cast", card)
                fc = Cur.on.get("firstcopy")
                if fc and not is_copy:
                    call(g, "firstcopy", card)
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
        dpd = m.deal_pod_damage

        def dpd2(g, amount, each=True, **k):
            if Cur.card is not None and Cur.on.get("burn_x") \
                    and k.get("hits") and srcs(g):
                amount *= Cur.on["burn_x"]
                fire()
            return dpd(g, amount, each, **k)
        m.deal_pod_damage = dpd2

    if eng == "azusa":
        def lands(old):
            def f(g, card, *a, **k):
                r = old(g, card, *a, **k)
                if Cur.card is not None and "land" in Cur.on:
                    call(g, "land", card)
                return r
            return f
        wrap("_landfall_payoffs", lands)

        def drops(old):
            def f(g):
                n = old(g)
                if Cur.card is not None and Cur.on.get("drops"):
                    n += Cur.on["drops"] * len(srcs(g))
                return n
            return f
        wrap("land_drops_for_turn", drops)

        def access(old):
            def f(g):
                return old(g) or (Cur.card is not None
                                  and bool(Cur.on.get("yard_lands"))
                                  and bool(srcs(g)))
            return f
        wrap("yard_land_access", access)
    if eng in ("azusa", "rendmaw"):
        def mk(old):
            def f(g, n, p, t, subtype="", *a, **k):
                made = old(g, n, p, t, subtype, *a, **k)
                x = Cur.on.get("tokmod") if Cur.card is not None else None
                if x is not None and srcs(g):
                    made = list(made or []) + list(
                        x(g, old, n, p, t, subtype, a, k) or [])
                return made
            return f
        wrap("make_tokens", mk)
    if eng == "house":
        def dice(old):
            def f(g, results, source):
                r = old(g, results, source)
                if Cur.card is not None and "dice" in Cur.on:
                    call(g, "dice", results)
                return r
            return f
        wrap("on_dice_rolled", dice)
    if eng == "saga":
        from edhmc import sagas as SG
        pl = SG.put_lore

        def put_lore(g, perm, k=1, only=None):
            f = Cur.on.get("loremod") if Cur.card is not None else None
            if f is not None and srcs(g):
                k = f(g, k)
            return pl(g, perm, k, only)
        SG.put_lore = put_lore

        def addc(old):
            def f(g, perm, n, *a, **k):
                if Cur.card is not None and Cur.on.get("counters_x") and srcs(g):
                    n *= 2
                return old(g, perm, n, *a, **k)
            return f
        wrap("add_counters", addc)

        def chap(old):
            def f(g, perm, n):
                r = old(g, perm, n)
                h = Cur.on.get("chapter") if Cur.card is not None else None
                if h is not None and g.result is None:
                    call(g, "chapter", perm, n)
                return r
            return f
        wrap("resolve_chapter", chap)

        def toks(old):
            def f(g, card, n=1, *a, **k):
                if Cur.card is not None and Cur.on.get("tokens_x") and srcs(g):
                    n *= 2
                    fire()
                return old(g, card, n, *a, **k)
            return f
        wrap("tokens", toks)

        def cost(old):
            def f(g, card, *a, **k):
                h = Cur.on.get("costmod") if Cur.card is not None else None
                if h is not None:
                    c = h(g, card)
                    if c is not None:
                        return c
                return old(g, card, *a, **k)
            return f
        wrap("cost_of", cost)
    return m, cls


# ---- building a candidate -------------------------------------------------

ORACLE = None


def oracle():
    global ORACLE
    if ORACLE is None:
        ORACLE = json.load(open(os.path.join(HERE, "card_screen_oracle.json")))
    return ORACLE


def parse_cost(s, hybrid=None):
    cost, h = {}, 0
    for x in re.findall(r"\{([^}]+)\}", s):
        if x.isdigit():
            if int(x):
                cost["gen"] = cost.get("gen", 0) + int(x)
        elif x in "WUBRGC":
            cost[x] = cost.get(x, 0) + 1
        elif "/" in x:
            c = (hybrid or x)[h % len(hybrid or x[0])] if hybrid else x[0]
            h += 1
            if c != "0":
                cost[c] = cost.get(c, 0) + 1
    return cost


KEYSETS = {"Trample": "TRAMPLE", "Menace": "MENACE", "Deathtouch": "DEATHTOUCH",
           "Indestructible": "INDESTRUCTIBLE", "Vigilance": "VIGILANCE",
           "First strike": "FIRST_STRIKE", "Double strike": "DOUBLE_STRIKE",
           "Reach": "REACH", "Flying": "FLYING"}


def build(name, spec, prios):
    o = oracle()[name]
    assert o["legal"], name
    kw = set(o["kw"]) - set(spec.get("nokw", ()))
    for k, setname in KEYSETS.items():
        s = getattr(EV, setname, None)
        if k in kw and isinstance(s, set):
            s.add(name)
    if "Legendary" in o["type"] and isinstance(EV.LEGENDARY, set):
        EV.LEGENDARY.add(name)
    front = o["type"].split(" // ")[0]
    types = frozenset(t for t in ("Artifact", "Creature", "Enchantment",
                                  "Planeswalker", "Instant", "Sorcery")
                      if t in front.split("—")[0])
    if spec.get("notcreature"):
        types -= {"Creature"}
    pt = spec.get("pt") or [int(x) if x.isdigit() else 0
                            for x in (o["pt"] or "0/0").split("/")]
    q = spec.get("pri", 0.6)
    pr = prios[min(len(prios) - 1, int(q * len(prios)))]
    tags = set(spec.get("tags", ()))
    if "Legendary" in front:
        tags.add("legendary")
    if "Angel" in front:
        tags.add("angel")
    cost = spec.get("cost") or parse_cost(o["cost"].split(" // ")[0],
                                          spec.get("hybrid"))
    extra = dict(spec.get("fields", {}))
    if "SAGA" in spec:
        EV.SAGA[name] = (False, tuple(spec["SAGA"]))
    c = Card(name=name, types=types, cost=cost, power=pt[0], toughness=pt[1],
             priority=pr + 1e-3, flying="Flying" in kw,
             haste="Haste" in kw, lifelink="Lifelink" in kw,
             indestructible="Indestructible" in kw,
             tags=frozenset(tags), **extra)
    return c


# ---- running --------------------------------------------------------------

G = {}


def init(deck, names):
    import card_screen_cards as CC
    m, cls = install(deck)
    d, cmd = build_pending(deck)
    prios = sorted(c.priority for c in d if not c.is_land)
    cut = CC.CUTS.get(deck) or CUT[deck]
    at = next(i for i, c in enumerate(d) if c.name == cut)
    arms = {"(deck as it is)": (None, {}, list(d))}
    blank = Card(name="(blank)", types=frozenset({"Artifact"}), cost={"gen": 3},
                 priority=prios[len(prios) // 2])
    arms["(blank)"] = (None, {}, d[:at] + [blank] + d[at + 1:])
    for n in names:
        spec = CC.CARDS[deck][n]
        c = build(n, spec, prios)
        if "chapters" in spec:
            m.CHAPTERS[n] = spec["chapters"](m)
        L = d[:at] + [c] + d[at + 1:]
        arms[n] = (c, spec.get("on", {}), L)
    G.update(m=m, cmd=cmd, arms=arms, cfg=dict(DEFAULT_CFG, turns=20), CC=CC)


class TooLong(BaseException):
    pass


LIMIT = 45          # seconds for one game; its seed is dropped from every arm


def _late(*a):
    raise TooLong


def job(a):
    seed0, n, order = a
    out = []
    signal.signal(signal.SIGALRM, _late)
    for i in range(seed0, seed0 + n):
        row = []
        try:
            _seed(i, order, row)
        except TooLong:
            print(f"DROPPED seed {i}: {order[len(row)]} ran past {LIMIT}s",
                  flush=True)
            row = None
        finally:
            signal.alarm(0)
        out.append((i, row))
    return out


def _seed(i, order, row):
    if True:
        for name in order:
            card, on, L = G["arms"][name]
            Cur.card, Cur.on, Cur.fires = card, on, 0
            Cur.name = card.name if card else ""
            cfg = dict(G["cfg"], watch=frozenset({card.name}) if card
                       else frozenset())
            signal.alarm(LIMIT)
            r = G["m"].simulate(L, G["cmd"], cfg, i)
            row.append((r["won"], r["damage"], Cur.fires,
                        r.get("cast_test_card", 0)))


def run(deck, n, seed0, names=None, jobs=4):
    import card_screen_cards as CC
    names = names or list(CC.CARDS[deck])
    order = ["(deck as it is)", "(blank)"] + names
    t0 = time.time()
    chunk = 5
    tasks = [(s, min(chunk, seed0 + n - s), order)
             for s in range(seed0, seed0 + n, chunk)]
    rows = {}
    with mp.Pool(jobs, init, (deck, names)) as pool:
        for part in pool.imap_unordered(job, tasks):
            rows.update(part)
    assert len(rows) == n, (len(rows), n)
    return (order, [rows[s] for s in sorted(rows) if rows[s] is not None],
            time.time() - t0)


def table(deck, order, rows, secs, seed0):
    import card_screen_cards as CC
    n = len(rows)
    base = [r[0] for r in rows]
    cut = CC.CUTS.get(deck) or CUT[deck]
    out = [f"{deck}: {n} games a card, seeds {seed0}+, T20, one slot: "
           f"{cut} out ({secs:.0f}s)",
           f"  deck as it is: win {sum(b[0] for b in base) / n:.4f}",
           f"  {'card':36s} {'win':>18s}   {'damage':>14s}  cast  fires/game"
           f"  won when cast          win against the blank"]
    res = []
    for k, name in enumerate(order[1:], 1):
        dw = [r[k][0] - r[0][0] for r in rows]
        dd = [r[k][1] - r[0][1] for r in rows]

        def ms(x):
            mu = sum(x) / n
            return mu, 1.96 * math.sqrt(sum((v - mu) ** 2 for v in x)
                                        / (n - 1) / n)
        w, d = ms(dw), ms(dd)
        vb = ms([r[k][0] - r[1][0] for r in rows])
        cast = [r for r in rows if r[k][3]]
        res.append((w[0], w[1], d, name, len(cast) / n,
                    sum(r[k][2] for r in rows) / n,
                    (sum(r[k][0] - r[0][0] for r in cast) / len(cast))
                    if cast else 0.0, vb))
    for w, e, d, name, c, f, wc, vb in sorted(res, reverse=True):
        sig = "both" if abs(w) > e and abs(d[0]) > d[1] else (
            "win" if abs(w) > e else "dmg" if abs(d[0]) > d[1] else "--")
        out.append(f"  {name:36s} {w:+.4f} +-{e:.4f}   {d[0]:+6.2f} +-{d[1]:4.2f}"
                   f"  {c:.2f}  {f:8.2f}  {wc:+.3f}  {sig:4s}  {vb[0]:+.4f} +-{vb[1]:.4f}")
    return "\n".join(out)


def check(decks):
    """With no candidate the wrapped engine plays the unwrapped game."""
    bad = 0
    for deck in decks:
        ctx = mp.get_context("spawn")
        with ctx.Pool(2) as p:
            a = p.apply(plain, (deck, False))
            b = p.apply(plain, (deck, True))
        same = a == b
        bad += not same
        print(f"{deck:12s} wrapped == unwrapped, 40 games: {same}")
    return bad


def plain(deck, wrapped):
    m = importlib.import_module("edhmc." + ENGINE.get(deck, deck))
    if wrapped:
        m, _ = install(deck)
    d, cmd = build_pending(deck)
    cfg = dict(DEFAULT_CFG, turns=20)
    return [sorted((k, repr(v)) for k, v in m.simulate(d, cmd, cfg, s).items())
            for s in range(40)]


if __name__ == "__main__":
    sys.modules.setdefault("card_screen", sys.modules["__main__"])
    if sys.argv[1] == "--check":
        sys.exit(check(sys.argv[2:] or list(CUT)))
    deck, n, s0 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    o, r, t = run(deck, n, s0, sys.argv[4:] or None)
    if os.environ.get("ROWS"):
        json.dump(dict(deck=deck, n=n, seed0=s0, order=o, rows=r),
                  open(os.environ["ROWS"], "w"))
    print(table(deck, o, r, t, s0))
