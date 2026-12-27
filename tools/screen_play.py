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
  hand(g,card,phase) yard   the candidate in your hand or graveyard, as main
                            phase 1 begins ("pre") and ends ("main"), and
                            after main phase 2 ("main2")
  mine(g) -> generic mana less for the candidate itself
  reply(g,card,spell)       in your hand as you cast an instant or sorcery
  lore(g,src,n)             a Saga's chapter, where the engine keeps the lore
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
from edhmc import sagas as SG
from edhmc.decks._evasion import LEGENDARY
from edhmc.engine import BaseGame, Permanent
from edhmc.registry import DECKS
from tools import card_db as DB
from tools import screen_mana as MA


# A trigger inside a trigger, this many deep, is a combo with the deck's own
# cards (a drain on lifegain beside Exquisite Blood): far enough to kill a
# table, and no further.
LOOP = 120
sys.setrecursionlimit(20000)


ASKED = set()        # the keyword being asked of a permanent, at this moment


class Cur:
    """The candidate being played now, and the counters of its own text."""
    card = None
    spell = None            # the spell of yours last cast, for "copy it"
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


# {candidate: its cost with no mana in it, on the pod's turn}, as
# `keywords._alternative` takes it
ALTS = {}
FACES = {}              # {candidate: the other face, a Card, if it turns}
CYCLES_ITSELF = ("karlov", "saga", "house", "shilgengar", "tivit")


def _cycling():
    from edhmc.decks._evasion import CYCLING
    return CYCLING


def fire(k=1):
    Cur.fires += k


def faces() -> tuple:
    """The names the candidate has on the battlefield."""
    back = FACES.get(Cur.name)
    return (Cur.name,) if back is None else (Cur.name, back.name)


def srcs(g):
    n = faces()
    return [p for p in g.board if p.card.name in n]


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
            out = ()
            if "out" in Cur.on:                  # left your graveyard
                was, s["yard"] = s.get("yard") or {}, {
                    id(c): c for c in g.graveyard}
                out = [c for i, c in was.items() if i not in s["yard"]]
            if not (ent or lef or up or dn or spells or out):
                break
            if out:
                call(g, "out", out)
            step(g, ent, lef, up, dn, spells)
    finally:
        s["busy"] = False


def step(g, ent, lef, up, dn, spells):
    on = Cur.on
    if up or any(p.is_token for p in ent):
        S(g)["turn"]["made"] = True
    if "spell" in on:
        for c in spells:
            if g.result is None:
                on["spell"](g, c)
    if "enter" in on:
        for p in ent:
            if p.card.name in faces() and g.result is None:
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
            if died and q.card.is_creature:
                S(g)["turn"]["dead"] = S(g)["turn"].get("dead", 0) + 1
        if "left" in on:
            watchers = srcs(g) + [q for q in lef if q.card.name in faces()]
            for q, died in fates:
                for p in watchers:
                    if g.result is None:
                        on["left"](g, p, q, died)
        if "gone" in on:
            for q, died in fates:
                if q.card.name in faces() and g.result is None:
                    on["gone"](g, q, died)
    if "sacked" in on:
        # Only what nothing but its own cost takes off the battlefield: a
        # Treasure, a Clue, Food (a floor: not a creature sacrificed).
        for q, _died in fates:
            if q.is_token and "Artifact" in q.card.types \
                    and not q.card.is_creature:
                call(g, "sacked", q.card.name.lower())
        for kind, n in dn.items():
            for _ in range(n):
                call(g, "sacked", str(kind).lower())
    if "made" in on:
        new = [p for p in ent if p.is_token]
        if new or up:
            call(g, "made", any(p.card.is_creature for p in new))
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


def once_ever(g, key):
    v = S(g)["var"]
    if v.get(key):
        return False
    v[key] = True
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


class Tints(dict):
    """Rendmaw's `TOKEN_COLOURS`, which asks the colour of every creature: a
    token no list of ours makes is what the screened card's text says, or has
    none."""
    def __missing__(self, kind):
        return ""


def tokens(g, n, p, t, sub, tint="", **flags):
    seen = getattr(sys.modules[type(g).__module__], "TOKEN_COLOURS", {})
    if tint and sub not in seen:
        seen[sub] = tint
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


def mark(g, src, kind, n=1):
    """`n` quest, charge, oil ... counters on it: a number and no more."""
    if src is not None and n:
        d = S(g)["var"].setdefault("marks", {})
        d[id(src), kind] = d.get((id(src), kind), 0) + n
        fire()


def marked(g, src, kind) -> int:
    return S(g)["var"].get("marks", {}).get((id(src), kind), 0)


def unmark(g, src):
    """All its marks go: "remove those counters"."""
    d = S(g)["var"].get("marks", {})
    for key in [k for k in d if k[0] == id(src)]:
        del d[key]


def away(g, src, yard=True):
    """It is sacrificed, or exiled, by its own effect."""
    if src is not None and any(p is src for p in g.board):
        FX.bury(g, src) if yard else g.board.remove(src)


def transform(g, src, *_):
    """It turns over where it is, as it was: the same permanent (712.18)."""
    face = FACES.get(Cur.name)
    if face is None or src is None or src.card.name not in faces() \
            or not any(p is src for p in g.board):
        return
    front = src.card.front
    g.board.recard(src, front if src.card.name == face.name and front
                   is not None else EN.turned(face, src.card))
    fire()


def come_back(g, src, tapped=False):
    """"Exile it, then return it to the battlefield transformed", or from the
    graveyard it died to: a new object, sick (712.14a)."""
    face, card = FACES.get(Cur.name), None
    if src is not None and any(p is src for p in g.board):
        g.board.remove(src)
        card = src.card.front or src.card
        if src.is_token:
            return
    else:
        card = next((c for c in g.graveyard if c.name == Cur.name), None)
        if card is not None:
            take(g.graveyard, card)
    if card is not None and face is not None:
        put(g, EN.turned(face, card), tapped)
        fire()


def disturb(cost):
    """Cast from the graveyard transformed, exiled when it would go back
    there (702.146)."""
    def f(g, c, _phase):
        if FACES.get(Cur.name) is None or not pays(g, cost):
            return
        take(g.graveyard, c)
        q = put(g, EN.turned(FACES[Cur.name], c))
        q = q if q is not None else next(
            (p for p in reversed(g.board) if p.card.front is c), None)
        if q is not None:
            KW.wake(g)
            g.kw.gone_for_good.add(id(q))
        fire()
    return f


def craft(cost, ok):
    """Exile this and another such permanent, or such a card in your
    graveyard: it comes back transformed (702.167). From the graveyard first,
    then a token, then the least of yours."""
    def f(g, src):
        if src.card.name != Cur.name or src.is_token:
            return
        dead = [c for c in g.graveyard if ok(g, c)]
        pool = [p for p in g.board if p is not src and ok(g, p.card)
                and not p.card.is_land]
        if not (dead or pool) or not pays(g, cost):
            return
        if dead:
            take(g.graveyard, min(dead, key=rank))
        else:
            g.board.remove(min(pool, key=lambda p: (not p.is_token,
                                                    rank(p.card))))
        come_back(g, src)
    return f


def search(g, wanted, n, to, lands):
    """"Search your library for n ... cards" (701.19), put where the text says:
    "hand", "top", "yard" or "play". A land only where the text names lands,
    and then one making a colour the battlefield has fewest sources of."""
    for _ in range(n):
        pool = [c for c in g.library if (lands or not c.is_land)
                and wanted(g, c)]
        c = None
        if lands and any(c.is_land for c in pool):
            made = [p.card.produces for p in g.board if p.card.is_land]
            c = min((c for c in pool if c.is_land), key=lambda c: (min(
                (sum(col in m for m in made) for col in c.produces),
                default=99), c.name))
            take(g.library, c)
            EN.crn_shuffle(g, "screen", g.library)
        elif pool:
            c = EN.tutor_take(g, pool, "screen")
        if c is None:
            return
        if to == "play" and not c.is_land:
            put(g, c)
            continue
        if to == "play":
            g.board.append(EN.Permanent(card=c, tapped=True, sick=True))
        else:
            {"hand": g.hand, "yard": g.graveyard, "top": g.library}[
                to].append(c)
        fire()


def fight(g, src, own):
    """Each deals damage equal to its power to the other (701.14): yours is
    `src` (`own`), or your strongest creature. The best body it kills, one that
    does not kill it back first; none, and it does not fight."""
    mine = src if own else best(g)
    if mine is None or not is_c(g, mine) or not any(
            p is mine for p in g.board):
        return
    p, t = g.power_of(mine), g.toughness_of(mine)
    if OPP.deathtouch_of(g, mine) and p > 0:
        p = 99
    hardy = OPP.indestructible_of(g, mine)
    found, key = None, None
    for o in OPP.living(g):
        for b in OPP.pod_bodies(g, o):
            if b.toughness > p or OPP.hardy_body(b):
                continue
            back = not hardy and (b.power >= t or b.power > 0
                                  and "deathtouch" in b.kw)
            k = (not back, b.power, b.toughness)
            if (key is None or k > key) and not (back and b.power < g.power_of(
                    mine)):
                found, key = (o, b), k
    if found is None:
        return
    o, b = found
    OPP.kill_pod_bodies(g, o, lambda x: x is b, destroy=True)
    if not key[0]:
        OPP.destroy(g, mine, destroys=True)
    fire()


def twice(g, src, who):
    """"Double the number of +1/+1 counters on ..." """
    pool = [p for p in g.board if p.counters > 0]
    if who == "self":
        pool = [p for p in pool if p is src]
    elif who == "one":
        pool = sorted(pool, key=lambda p: -p.counters)[:1]
    for p in pool:
        p.counters += EN.plus_counters(g, p.counters)
        fire()


def bigger(g, src, who):
    """"Double its power until end of turn." """
    pool = {"self": [src], "worn": [S(g)["host"]], "one": [best(g)]}.get(
        who, creatures(g))
    for p in [p for p in pool if p is not None and is_c(g, p)]:
        eot(g, p, max(0, g.power_of(p)))
        fire()


def old_wolf(g, src):
    """"At the beginning of each upkeep, if no spells were cast last turn,
    transform": the same count, each creature's own, its front on entering."""
    S(g)["var"].pop("night", None)
    day_and_night(g, src)


def day_and_night(g, src):
    """DAYBOUND (702.145): day when the first one is there; at your upkeep,
    from the spells each player cast on its own turn since the last: none and
    it is night, two and it is day. Turned then, and not a turn earlier."""
    v = S(g)["var"]
    if "night" not in v:
        v["night"], v["said"] = False, {"you": 1}         # itself, cast
        return
    if v.get("asked") == g.turn:
        return
    v["asked"], said = g.turn, v["said"]
    v["said"] = {}
    for who in ("you", *(id(o) for o in OPP.living(g))):
        n = said.get(who, 0)
        v["night"] = n == 0 if not v["night"] else n < 2
    face = FACES.get(Cur.name)
    for p in list(srcs(g)):
        if face is not None and (p.card.name == face.name) != v["night"]:
            transform(g, p)


def spell_said(g, who):
    said = S(g)["var"].get("said")
    if said is not None:
        said[who] = said.get(who, 0) + 1


def converted(cost):
    """MORE THAN MEETS THE EYE (702.162): cast from the hand as its other
    face, when the front cannot be cast this turn."""
    def f(g, c, phase):
        face = FACES.get(Cur.name)
        if phase == "main2" and face is not None and pays(g, cost):
            take(g.hand, c)
            put(g, EN.turned(face, c))
    return f


def win(g):
    """"You win the game" (104.2b)."""
    if g.result is None:
        g.result = "win"
        g.m["turn_won"] = g.turn
        g.m["screen_wins"] += 1
        fire()


def confide(g, may=False):
    """The top card into your hand (not a draw), for life equal to its mana
    value."""
    if g.library and (not may or g.your_life - g.library[-1].free_mv > max(
            10, OPP.clock_floor(g))):
        c = g.library.pop()
        g.hand.append(c)
        bleed(g, c.free_mv)
        fire()


def boost(g, team, p, kws=(), haste=False):
    """"... get +p/+p and gain K until end of turn", before you attack."""
    if not team:
        return
    for q in team:
        if p:
            eot(g, q, p)
        if haste:
            q.sick = False
    if kws:
        S(g)["turn"].setdefault("lent", []).append(
            ({id(q) for q in team}, kws))
    fire()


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
            and p.card.name not in faces()]
    if pool:
        p = max(pool, key=lambda p: (p.tapped or p.sick, p.card.priority))
        KW.leave(g, p)
        FX.put(g, p.card)
        fire()


def copied(g, src=None, legend=False, cap=99):
    """The creature of yours a copy is made of: the most expensive one, no
    legend unless the copy isn't one (704.5j)."""
    pool = [p for p in creatures(g) if p is not src and p.card.front is None
            and (legend or p.card.name not in LEGENDARY)
            and p.card.free_mv <= cap]
    return max(pool, key=lambda p: (p.card.free_mv, g.power_of(p)),
               default=None)


def twin(g, src=None, legend=False, worn=False):
    """`worn`: of the creature this Equipment is on, or of nobody."""
    p = copied(g, src, legend) if not worn else next(
        (q for q in g.board if q is S(g)["host"]), None)
    if p is not None:
        FX.copy_token(g, p.card)
        fire()


def bleed(g, n):
    """You lose life: a loss, not a payment (119.4 does not ask)."""
    g.your_life -= -(-g.your_life // 2) if n == "half" else n


def combat_more(g) -> bool:
    """An additional combat phase, once a turn: after the one still to come,
    or now if this turn's is over."""
    t = S(g)["turn"]
    if t.get("fought") or t.get("combats") or not creatures(g):
        return False
    t["combats"] = 1
    if "passed" in t:
        t["passed"]()
    return True


def clone(g, src, cap=99):
    """It entered as a copy of your best other creature."""
    p = copied(g, src, cap=cap)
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


def pays(g, cost) -> bool:
    """`cost` in mana, from what the turn has left."""
    n = sum(cost.values())
    return not n or spare(g) >= n and bool(g.pay(dict(cost)))


def idle_mana(g, n) -> bool:
    """Is `n` more than what the hand still wants this turn? An ability paid
    for before the spells is a spell not cast (§0z375)."""
    have = spare(g)
    if have < n:
        return False
    wants = [sum(c.cost.values()) for c in g.hand if not c.is_land]
    return max([w for w in wants if w <= have], default=0) <= have - n


def half(kind, cost, act, back):
    """THE OTHER HALF, a spell with a cost of its own: an ADVENTURE (715, then
    the creature, from exile: it stays in the hand here), an OMEN (shuffled
    in), a split card's or a modal double-faced card's other side ("split"),
    AFTERMATH (from the graveyard, then exiled). Before main phase 1's spells
    when both halves can be paid for; else with what they leave."""
    n = sum(cost.values())

    def f(g, c, phase):
        v = S(g)["var"]
        if v.get(("half", id(c))):
            return
        if phase == "pre" and (kind == "aftermath" or sum(
                c.cost.values()) + n > spare(g) or kind == "split"):
            return
        if not pays(g, cost):
            return
        idx = g.spells_this_turn
        g.spells_this_turn += 1
        take(g.graveyard if kind == "aftermath" else g.hand, c)
        side = EN.turned(EN.Card(name=back, cost=dict(cost),
                                 types=frozenset({"Sorcery"})), c)
        if OPP.countered(g, side, idx):
            g.graveyard.append(c)
            return
        act(g, None, 1)
        fire()
        g.m["screen_halves"] += 1
        if kind == "adventure":
            v["half", id(c)] = True
            g.hand.append(c)
        elif kind == "omen":
            g.library.append(c)
            EN.crn_shuffle(g, "omen", g.library)
        elif kind == "split":
            g.graveyard.append(c)
    return f


def prepare(g, src, *_):
    """It becomes prepared: a copy of its spell may be cast once."""
    if src is not None:
        S(g)["var"]["prepared", id(src)] = True


def prepared(cost, act):
    def f(g, src):
        v = S(g)["var"]
        if v.get(("prepared", id(src))) and pays(g, cost):
            v["prepared", id(src)] = False
            act(g, src, 1)
            fire()
    return f


def forecast(cost, act):
    """"Forecast": from the hand, revealed and kept, once a turn (paid here
    from what the turn leaves)."""
    def f(g, c, phase):
        if phase == "main2" and once(g, ("forecast", id(c))) \
                and pays(g, cost):
            act(g, None, 1)
    return f


def channel(cost, act):
    """"[Cost], Discard this card: ...": for a card the next turn cannot cast
    either."""
    def f(g, c, phase):
        lands = sum(p.card.is_land for p in g.board)
        if phase == "main2" and sum(c.cost.values()) > lands + 1 \
                and pays(g, cost):
            take(g.hand, c)
            EN.put_discarded(g, c)
            act(g, None, 1)
    return f


def energy(g, n) -> bool:
    """{E}: n more, or fewer when there are as many (107.14)."""
    v = S(g)["var"]
    if v.get("energy", 0) + n < 0:
        return False
    v["energy"] = v.get("energy", 0) + n
    return True


def dig(g, n, k, ok, yard=False):
    """"Look at the top n: k of them (`ok`) to your hand, the rest on the
    bottom", or into the `yard`."""
    top = [g.library.pop() for _ in range(min(n, len(g.library)))]
    good = sorted((c for c in top if ok(c)), key=rank, reverse=True)
    if EN.lands_short(g, sum(c.is_land for c in g.hand)):
        good.sort(key=lambda c: not c.is_land)
    for c in good[:k]:
        take(top, c)
        g.hand.append(c)
        fire()
    if yard:
        g.graveyard.extend(top)
    else:
        g.library[:0] = top


def pair(g, src):
    """SOULBOND: the creature it is paired with, the best other one."""
    v = S(g)["var"]
    p = v.get(("pair", id(src)))
    if p is None or not any(q is p for q in g.board):
        p = v["pair", id(src)] = max(
            (q for q in creatures(g) if q is not src), key=lambda q: (
                not q.sick, q.card.power, q.card.free_mv), default=None)
    return p


def hold_down(g, n, stay):
    """"Tap target creature an opponent controls" on your turn, or (`stay`)
    goad, detain, "doesn't untap": it is not there to block you, nor, then, to
    attack you. What a goaded creature does to somebody else is left out."""
    if stay:
        most = sum(len(OPP.pod_bodies(g, o)) for o in OPP.living(g))
        for _ in range(min(n, most)):
            if OPP.stun_best_body(g):
                fire()
    elif OPP.cant_block_bodies(g, n):
        fire()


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


def risen(n):
    """A LEVELER (711.2): what a band says is true once its counters reach it."""
    return lambda g, src: g.kw is not None and g.kw.level.get(id(src), 0) >= n


def level_first(g, src):
    """A leveler whose first level is a mana ability: once it can tap, the
    level is paid before the turn's spells, since it pays for itself."""
    s = KW.spec(g, src)
    if s and not src.sick and not src.tapped and not risen(1)(g, src) \
            and KW._levels(g, g.kw, src, s):
        fire()


def chapter(last, acts):
    """A SAGA (714): its lore counter as it enters and each main phase 1; the
    chapter's text; gone after the last."""
    def f(g, s):
        if getattr(g, "_keeps_lore", False) and SG.is_saga(s.card):
            return                                # `edhmc.sagas` plays it
        lore = S(g)["var"]
        at = lore[id(s)] = lore.get(id(s), 0) + 1
        for act in acts.get(at, ()):
            if g.result is None:
                act(g, s, 1)
        if at >= last and KW.on_board(g, s):
            FX.bury(g, s)
    return f


def copy_it(g, *_):
    """"Copy that spell": a permanent's is a token (707.10f)."""
    c = Cur.spell
    if c is None or c.name == Cur.name and c.is_permanent:
        return
    if c.is_permanent:
        FX.copy_token(g, c)
    elif "wipe" not in c.tags:
        FX.copy_spell(g, c)
    fire()


def reply(cost, times=1):
    """An instant that copies a spell of yours (a rival's is left out): the
    next one worth as much as it costs."""
    def f(g, c, spell):
        if spell.free_mv < max(2, sum(cost.values())) or "wipe" in spell.tags \
                or not pays(g, cost):
            return
        take(g.hand, c)
        g.spells_this_turn += 1
        if c.is_permanent:                        # Dualcaster Mage
            FX.put(g, c)
        else:
            g.graveyard.append(c)
        for _ in range(times):
            if g.result is None:
                FX.copy_spell(g, spell)
                fire()
    return f


def from_hand(ok):
    """"You may cast a spell from your hand without paying its mana cost"."""
    def f(g, *_):
        c = max((c for c in g.hand if not c.is_land and c.name != Cur.name
                 and ok(g, c) and not OPP.pure_response(g, c)),
                key=lambda c: (c.free_mv, c.priority), default=None)
        if c is not None:
            take(g.hand, c)
            FX.cast_free(g, c)
            fire()
    return f


def recast(ok, free=False):
    """An instant or sorcery cast from the graveyard, then exiled, for its
    cost or `free`: Snapcaster Mage, Flashback."""
    def f(g, *_):
        have = 99 if free else spare(g)
        pool = [c for c in g.graveyard if c.name != Cur.name
                and c.types & {"Instant", "Sorcery"} and ok(c)
                and "wipe" not in c.tags and sum(c.cost.values()) <= have
                and not OPP.pure_response(g, c)]
        for c in sorted(pool, key=rank, reverse=True):
            if free or g.pay(dict(c.cost)):
                take(g.graveyard, c)
                FX.cast_free(g, c, exile=True)
                fire()
                return
    return f


def off_the_top(lands, ok, most=20):
    """"You may play lands / cast ... from the top of your library": a land
    while there is a land drop, a spell with the mana the hand left."""
    def land(g, src):
        for _ in range(3):
            if not (g.library and lands and g.library[-1].is_land
                    and sum(c.is_land for c in g.hand)
                    < g.land_drops - g.land_drops_used):
                return
            g.hand.append(g.library.pop())
            fire()

    def cast(g, src):
        left = most - S(g)["turn"].get("off the top", 0)
        while left > 0 and g.library and g.result is None:
            c = g.library[-1]
            if c.is_land or ok is None or not ok(g, c) \
                    or OPP.pure_response(g, c) or not pays(g, c.cost):
                return
            g.library.pop()
            left -= 1
            S(g)["turn"]["off the top"] = most - left
            FX.cast_free(g, c)
            fire()
    return land, cast


def tapped_for(count, colours):
    """"{T}: Add X mana, where X is ...": the engine's mana ability, of the
    size it has now."""
    def f(g, src):
        n = count(g, src)
        have = src.card.mana_ability
        if (have[0] if have else 0) != n and not src.card.is_land:
            c = src.card
            g.board.recard(src, EN.turned(EN._replace(
                c, mana_ability=(n, colours) if n else None, front=None),
                c.front or c))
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
    if hasattr(m, "TOKEN_COLOURS"):
        m.TOKEN_COLOURS = Tints(m.TOKEN_COLOURS)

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
        if e in ("upkeep", "combat", "end"):
            MA.empties(g)
        f = Cur.on.get(e)
        if f is not None:
            s["busy"] = True
            try:
                call(g, e)
            finally:
                s["busy"] = False
        for ev, zone in (("hand", g.hand), ("yard", g.graveyard)):
            f = Cur.on.get(ev) if e in ("pre", "main", "main2") else None
            for c in list(zone) if f is not None else ():
                if c.name == Cur.name and g.result is None:
                    s["busy"] = True
                    try:
                        f(g, c, e)
                    finally:
                        s["busy"] = False
        if e == "main2" and Cur.name in _cycling() \
                and eng not in CYCLES_ITSELF and g.result is None:
            EN.cycle_step(g, lambda cost: bool(g.pay(cost)))
        flush(g)
        if e in ("main", "main2"):
            MA.empties(g)

    def mana(old):
        def f(g, *a, **k):
            if Cur.card is None:
                return old(g, *a, **k)
            if not S(g)["busy"]:
                flush(g)
            lends = Cur.on.get("taps") if srcs(g) else None
            if lends is None or lends in g.board.names:
                return MA.pool(g, old, *a, **k)
            g.board.names[lends] = 1            # as the card that says it
            try:
                units = MA.pool(g, old, *a, **k)
            finally:
                del g.board.names[lends]
            for i, p in enumerate(getattr(units, "owners", ())):
                if getattr(p, "card", None) is not None and p.card.is_creature \
                        and not p.card.mana_ability:
                    units[i] = MA.FULL      # the rule's own is Rendmaw's two
            return units
        return f
    wrap("available_mana", mana)

    def more_counters(old):
        def f(g, n):
            n = old(g, n)
            if Cur.card is not None and "plus" in Cur.on:
                for _ in srcs(g):
                    n = Cur.on["plus"](n)
            return n
        return f
    if not getattr(EN.plus_counters, "_screened", False):
        EN.plus_counters = more_counters(EN.plus_counters)
        EN.plus_counters._screened = True
        sure = OPP.uncounterable
        OPP.uncounterable = lambda g, card: sure(g, card) or bool(
            Cur.card is not None and "sure" in Cur.on and srcs(g)
            and Cur.on["sure"](g, card))
    if "plus_counters" in vars(m):
        m.plus_counters = lambda g, n: EN.plus_counters(g, n)

    def paying(old):
        """Nothing resolves between choosing and paying (601.2, 602.2): a
        candidate's trigger taking the card an ability had picked crashed."""
        def f(g, *a, **k):
            s = S(g) if Cur.card is not None else None
            if s is None or s["busy"]:
                return old(g, *a, **k)
            s["busy"] = True
            try:
                return MA.pay_first(g, old, *a, **k)
            finally:
                s["busy"] = False
        return f
    wrap("pay", paying)

    def begin(old):
        def f(g, *a, **k):
            if Cur.card is not None:
                if "wake" in Cur.on:
                    KW.wake(g)
                held = g.cfg.get("protection_cards", ("Heroic Intervention",))
                if Cur.name in OPP.PROTECTION and Cur.name not in held:
                    g.cfg = dict(g.cfg, protection_cards=(*held, Cur.name))
                flush(g)
                S(g)["turn"] = {}
                S(g)["eot"] = {}
                S(g)["var"]["drew"] = g.m["cards_drawn"]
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
                if Cur.card is not None:         # one paid for after it
                    S(g)["turn"]["passed"] = lambda: again(g, a, k)
                return r
            return again(g, a, k)

        def again(g, a, k):
            r = S(g)["turn"].pop("combats", None)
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
            if Cur.card is not None:
                for p, how in S(g)["turn"].pop("doomed", ()):
                    if any(p is q for q in g.board):
                        (FX.bury if how == "sacrifice" else KW.leave)(g, p)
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

    cls._keeps_lore = cls.resolve_chapter is not BaseGame.resolve_chapter
    if cls._keeps_lore:
        def told_chapter(old):
            own = next((vars(m)[k] for k in ("CHAPTERS", "TIVIT_CHAPTERS")
                        if k in vars(m)), None)

            def f(g, perm, n):
                if perm.card.name in faces() and "lore" in Cur.on:
                    Cur.on["lore"](g, perm, n)
                elif own is None or perm.card.name in own \
                        or Cur.card is None:
                    old(g, perm, n)
            return f
        wrap("resolve_chapter", told_chapter)

    def replies(g, spell):
        f = Cur.on.get("reply")
        if f is None or spell.name == Cur.name or g.result is not None \
                or not spell.types & {"Instant", "Sorcery"}:
            return
        s = S(g)
        if s["deep"]:
            return
        s["deep"] += 1
        try:
            for c in list(g.hand):
                if c.name == Cur.name and g.result is None:
                    f(g, c, spell)
        finally:
            s["deep"] -= 1

    # a cast, from the one place every engine reports it
    counter = OPP.countered

    def countered(g, card, idx):
        r = counter(g, card, idx)
        if Cur.card is not None:
            Cur.spell = card
            S(g)["turn"].setdefault("spells", []).append(card)
            if eng != "lorehold" and not r:
                replies(g, card)
            if "cast" in Cur.on and eng != "lorehold":
                call(g, "cast", card)
            if (not r and card.name == Cur.name and eng != "lorehold"
                    and not card.is_permanent):
                S(g)["spells"].append(card)
        return r
    if not getattr(OPP, "_screened", False):
        OPP._screened = True
        pure, respond = OPP.pure_response, OPP.pay_response
        OPP.pure_response = lambda g, c: pure(g, c) or (
            Cur.card is not None and c.name == Cur.name and "reply" in Cur.on)

        def responds(g, card, *a, **k):
            """The candidate cast on the pod's turn: what else it does, and
            its alternative cost (`ALTS`, what `_alternative` takes)."""
            how = None
            if Cur.card is not None and card.name == Cur.name and ALTS.get(
                    Cur.name):
                how = KW._alternative(g, card, *ALTS[Cur.name])
            if how is None:
                r = respond(g, card, *a, **k)
            else:
                price, OPP.response_cost_of = OPP.response_cost_of, (
                    lambda g, c: {})
                try:
                    r = respond(g, card, *a, **k)
                finally:
                    OPP.response_cost_of = price
                if not any(c is card for c in g.hand):
                    KW.pay_alternative(g, *how)
            if r and Cur.card is not None and card.name == Cur.name:
                fire()
                if "spell" in Cur.on and g.result is None:
                    Cur.on["spell"](g, card)
            return r
        OPP.pay_response = responds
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
        if Cur.card is not None:
            t = S(g)["turn"]
            t["poddead"] = t.get("poddead", 0) + int(n)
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
            if Cur.card is None:
                return False
            for ids, kws in S(g)["turn"].get("lent", ()):
                if k in kws and id(perm) in ids:
                    return True
            f = Cur.on.get("grant")
            if f is None or (id(perm), k) in ASKED:   # it asks itself
                return False
            ASKED.add((id(perm), k))
            try:
                return any(f(g, p, perm, k) for p in fsrcs(g))
            finally:
                ASKED.discard((id(perm), k))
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
            if Cur.card is None:
                return 0
            f, mine = Cur.on.get("less"), Cur.on.get("mine")
            return (sum(f(g, p, card) for p in fsrcs(g)) if f else 0) + (
                mine(g) if mine and card.name == Cur.name else 0)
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
            if Cur.card is not None and not is_copy:
                Cur.spell = card
                replies(g, card)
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
