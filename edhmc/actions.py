"""KEYWORD ACTIONS (CR 701), ONE RULE EACH, FOR EVERY ENGINE (§0z393).

`edhmc.effects` says what an effect does to a game; this says what the words a
card uses for a bundle of them mean: investigate, explore, amass, venture. An
engine that plays one itself (saga's proliferate and earthbend, lorehold's
discover, trostani's populate, tivit's Clues and Food) is asked for its own.

What an action leaves behind that is used later -- a Clue, a Food, a face-down
card, the Ring's bearer -- is played by `edhmc.keywords` with the mana main
phase 2 leaves, so the action wakes that module in a game whose deck prints no
keyword (`keywords.wake`).

    ACTIONS = {word: f(g, perm, n)}     what `tools.screen_read` may name

THE PILOT: scry and surveil by `engine.scry_bottoms`; a Clue is cracked and a
Food eaten only with mana nothing else took; manifest dread keeps the creature.

LEFT OUT: daybound, attractions, dice (house's own), and what else a card does
"when you do". Goad and energy are `tools.screen_play`'s.
"""
from edhmc import effects as FX
from edhmc import engine as EN
from edhmc import keywords as KW
from edhmc import opponents as OPP

CLUE, FOOD, BLOOD, MAP = "Clue token", "Food token", "Blood token", "Map token"
INCUBATOR = "Incubator token"
ARTIFACT = frozenset({"Artifact"})


def _artifact(g, name, n, **k) -> list:
    out = []
    for _ in range(min(int(n), 20)):
        p = EN.Permanent(card=EN.Card(name=name, types=ARTIFACT, cost={}),
                         is_token=True, sick=True, **k)
        g.board.append(p)
        g.m["tokens_made"] += 1
        out.append(p)
    return out


def _own_pile(g, kind, n) -> bool:
    """The engine's own Clues and Food, where it cracks them itself."""
    eng = FX.engine_of(g)
    if eng in ("saga", "house"):
        g.tokens(getattr(FX._module(g), kind.upper()), n)
    elif eng == "tivit":
        FX._module(g).make_token(g, kind, n)
    elif eng == "azusa" and kind == "Clue":
        g.clues = getattr(g, "clues", 0) + n
    else:
        return False
    return True


def investigate(g, _perm=None, n=1) -> None:
    KW.wake(g)
    KW.note(g, "clues", n)
    _own_pile(g, "Clue", n) or _artifact(g, CLUE, n)


def food(g, _perm=None, n=1) -> None:
    KW.wake(g)
    KW.note(g, "food", n)
    _own_pile(g, "Food", n) or _artifact(g, FOOD, n)


def blood(g, _perm=None, n=1) -> None:
    KW.wake(g)
    _artifact(g, BLOOD, n)


def maps(g, _perm=None, n=1) -> None:
    KW.wake(g)
    _artifact(g, MAP, n)


def incubate(g, _perm=None, n=1) -> None:
    """701.53: an Incubator token with n +1/+1 counters; {2} turns it into a
    0/0 Phyrexian artifact creature."""
    KW.wake(g)
    p, = _artifact(g, INCUBATOR, 1)
    p.counters = EN.plus_counters(g, n)
    KW.note(g, "incubate")


def crack(g) -> None:
    """The tokens' abilities, main phase 2, after every other sink: draw,
    then the creature, then life."""
    for p in [p for p in g.board if p.is_token]:
        if g.result is not None:
            return
        name = p.card.name
        if name == INCUBATOR and not p.card.is_creature:
            if g.pay({"gen": 2}):
                g.board.recard(p, EN.Card(
                    name="Phyrexian token", power=0, toughness=0, cost={},
                    types=frozenset({"Artifact", "Creature"})))
                KW.note(g, "incubated")
        elif name == CLUE:
            if EN.draw_is_safe(g, 1) and g.pay({"gen": 2}):
                g.board.remove(p)
                g.draw(1)
                KW.note(g, "clues_cracked")
        elif name == BLOOD and not p.tapped:
            if g.hand and EN.draw_is_safe(g, 1) and g.pay({"gen": 1}):
                g.board.remove(p)
                toss(g, 1)
                g.draw(1)
        elif name == MAP and not p.tapped:
            to = KW.best(g)
            if to is not None and g.pay({"gen": 1}):
                g.board.remove(p)
                explore(g, to)
        elif name == FOOD and not p.tapped:
            if g.pay({"gen": 2}):
                g.board.remove(p)
                FX.gain(g, 3)
                KW.note(g, "food_eaten")


def toss(g, n) -> list:
    """Discard the n cards wanted least."""
    out = EN.want_order(g, list(g.hand))[::-1][:n]
    for c in out:
        KW.take(g.hand, c)
        EN.put_discarded(g, c)
    return out


def scry(g, _perm=None, n=1) -> None:
    KW.note(g, "scry", n)
    EN.scry(g, n)


def mill(g, _perm=None, n=1) -> None:
    for _ in range(min(int(n), len(g.library))):
        g.graveyard.append(g.library.pop())


def surveil(g, _perm=None, n=1) -> None:
    """701.42: as scry, but what is not wanted goes to the graveyard."""
    n = min(int(n), len(g.library))
    if n <= 0:
        return
    top = [g.library.pop() for _ in range(n)]
    gone = [EN.scry_bottoms(g, c) for c in top]
    g.graveyard.extend(c for c, x in zip(top, gone) if x)
    g.library.extend(c for c, x in reversed(list(zip(top, gone))) if not x)
    KW.note(g, "surveil", n)


def explore(g, perm=None, n=1) -> None:
    """701.40: a land to your hand; else a +1/+1 counter, and the card stays or
    goes to the graveyard."""
    for _ in range(n):
        if not g.library:
            return
        c = g.library.pop()
        if c.is_land:
            g.hand.append(c)
        else:
            (g.graveyard if EN.scry_bottoms(g, c) else g.library).append(c)
            if perm is not None and KW.on_board(g, perm):
                KW.counters(g, perm, 1)
        KW.note(g, "explore")


def connive(g, perm=None, n=1) -> None:
    """701.47: draw n, discard n; a +1/+1 counter for each nonland card."""
    if not FX.draw(g, n, may=False):
        return
    k = sum(not c.is_land for c in toss(g, n))
    if perm is not None and KW.on_board(g, perm):
        KW.counters(g, perm, k)
    KW.note(g, "connive")


def learn(g, _perm=None, n=1) -> None:
    """701.45, and any "discard a card. If you do, draw a card": for a card
    the hand does not want."""
    if len(g.hand) > 1 and EN.draw_is_safe(g, 1):
        toss(g, 1)
        g.draw(1)
        KW.note(g, "learn")


def proliferate(g, _perm=None, n=1) -> None:
    """701.34 on your creatures' +1/+1 counters, planeswalkers, a Spacecraft
    and the opponents' poison (saga's own also grows its Sagas)."""
    KW.note(g, "proliferate")
    own = getattr(g, "proliferate", None)
    if own is not None:
        own()
    else:
        for p in list(g.board):
            if "Planeswalker" in p.card.types and p.counters > 0:
                p.counters += 1
            elif p.counters > 0:
                KW.counters(g, p, 1)
    for o in OPP.living(g):
        if o.poison > 0:
            o.poison += 1
    if g.kw is not None:
        for i, k in list(g.kw.charge.items()):
            if k > 0:
                g.kw.charge[i] = k + 1


def bolster(g, _perm=None, n=1) -> None:
    """701.39: on the creature with the least toughness."""
    mine = KW.creatures(g)
    if mine:
        KW.counters(g, min(mine, key=lambda p: (
            g.toughness_of(p), -g.power_of(p))), n)
        KW.note(g, "bolster")


def support(g, perm=None, n=1) -> None:
    """701.41: a +1/+1 counter on each of up to n OTHER creatures."""
    mine = sorted((p for p in KW.creatures(g) if p is not perm),
                  key=lambda p: (p.sick, -g.power_of(p)))
    for p in mine[:n]:
        KW.counters(g, p, 1)
    KW.note(g, "support")


def amass(g, _perm=None, n=1) -> None:
    """701.47 (as it is now): counters on your Army, made first if none."""
    army = next((p for p in g.board if p.is_token and p.card.is_creature
                 and "Army" in p.card.name), None)
    if army is None:
        made = FX.tokens(g, 1, 0, 0, "Army")
        army = made[0] if made else None
    if army is not None:
        KW.counters(g, army, n)
    KW.note(g, "amass")


def populate(g, _perm=None, n=1) -> None:
    KW.note(g, "populate")
    if hasattr(g, "populate"):
        g.populate("card")
        return
    mine = [p for p in KW.creatures(g) if p.is_token]
    if mine:
        FX.copy_token(g, max(mine, key=g.power_of).card)


def endure(g, _perm=None, n=1) -> None:
    """701.63: the counters or an n/n Spirit; the body."""
    FX.tokens(g, 1, n, n, "Spirit")
    KW.note(g, "endure")


def earthbend(g, _perm=None, n=1) -> None:
    """701.66: the engine's own where it has one. Elsewhere the land is a body
    beside it, an n/n with haste: a land that dies comes back, so nothing is at
    risk; that it cannot attack and tap for mana both is not charged."""
    KW.note(g, "earthbend")
    if hasattr(g, "earthbend"):
        g.earthbend(n)
        return
    g.board.append(EN.Permanent(
        sick=False, is_token=True, counters=EN.plus_counters(g, n),
        card=EN.Card(name="Earthbent land", cost={}, haste=True,
                     types=frozenset({"Creature"}))))


def manifest(g, _perm=None, n=1, dread=False) -> None:
    """701.34, 701.60, 701.58 (cloak, its ward aside): the top card as a 2/2,
    turned up for its mana cost if it is a creature. Dread: the better of two,
    the other to the graveyard."""
    KW.wake(g)
    for _ in range(n):
        top = [g.library.pop() for _ in range(min(1 + dread, len(g.library)))]
        if not top:
            return
        card = max(top, key=lambda c: (c.is_creature, c.free_mv))
        g.graveyard.extend(c for c in top if c is not card)
        FX.put(g, KW.face_down(card))
        KW.note(g, "manifest")


def dread(g, _perm=None, n=1) -> None:
    manifest(g, None, 1, dread=True)


def discover(g, _perm=None, n=1) -> None:
    KW.wake(g)
    KW.cascade(g, n, hand=True)


def monarch(g, _perm=None, n=1) -> None:
    OPP.become_monarch(g)


def ring(g, _perm=None, n=1) -> None:
    """701.54, the Ring tempts you: the first four add skulk, a loot when the
    bearer attacks, (the blocker's sacrifice: left out), 3 life each when it
    connects. The bearer is your smallest creature that can attack."""
    KW.wake(g)
    st = g.kw
    st.ring = min(4, st.ring + 1)
    mine = KW.creatures(g)
    if mine and (st.bearer is None or not KW.on_board(g, st.bearer)):
        st.bearer = min(mine, key=lambda p: (p.sick, g.power_of(p)))
    KW.note(g, "ring")


def venture(g, _perm=None, n=1) -> None:
    """701.46, by one way through the Lost Mine of Phandelver: scry 1, a
    Treasure, each opponent loses 1 and you gain 1, a card."""
    KW.wake(g)
    st = g.kw
    room, st.room = st.room, (st.room + 1) % 4
    KW.note(g, "venture")
    if room == 0:
        EN.scry(g, 1)
    elif room == 1:
        FX.treasures(g, 1)
    elif room == 2:
        FX.each(g, 1)
        FX.gain(g, 1)
    else:
        FX.draw(g, 1, may=False)
        KW.note(g, "dungeons")


def initiative(g, _perm=None, n=1) -> None:
    """720: you take the initiative and venture into Undercity, now and at
    each upkeep of yours, by one way through it: a basic land to your hand,
    each opponent loses 5 (Trap!, one of them), two counters, then Throne: the
    best creature of ten cards with three counters. Lost with the crown's rule,
    a creature connecting with you: about as often, so it is lost with it."""
    KW.wake(g)
    KW.note(g, "initiative")
    if not g.kw.initiative:
        g.kw.initiative = True
    undercity(g)


def undercity(g) -> None:
    st = g.kw
    room, st.cellar = st.cellar, (st.cellar + 1) % 4
    if room == 0:
        land = next((c for c in g.library
                     if c.name in EN.BASIC_LAND_NAMES), None)
        if land is not None:
            KW.take(g.library, land)
            g.hand.append(land)
            EN.crn_shuffle(g, "undercity", g.library)
    elif room == 1:
        FX.one(g, 5)
    elif room == 2:
        to = KW.best(g)
        if to is not None:
            KW.counters(g, to, 2)
    else:
        top = [g.library.pop() for _ in range(min(10, len(g.library)))]
        pick = max((c for c in top if c.is_creature),
                   key=lambda c: (c.free_mv, c.power), default=None)
        rest = [c for c in top if c is not pick]
        EN.crn_shuffle(g, "undercity", rest)
        g.library[:0] = rest
        if pick is not None:
            p = FX.put(g, pick)
            if p is not None:
                KW.counters(g, p, 3)
        KW.note(g, "dungeons")


def role(g, _perm=None, n=1) -> None:
    """A Role token on your best creature: +1/+1, whatever else it does."""
    KW.wake(g)
    to = KW.best(g)
    if to is not None:
        KW.grow(g, to, 1, 1)
        KW.note(g, "role")


def suspect(g, perm=None, n=1) -> None:
    """701.59 on your own creature: menace, and it can't block."""
    KW.wake(g)
    if perm is not None:
        g.kw.lasting.add((id(perm), "menace"))
        g.kw.no_block.add(id(perm))


ACTIONS = {f.__name__: f for f in (
    investigate, food, blood, maps, incubate, scry, mill, surveil, explore,
    connive, learn, proliferate, bolster, support, amass, populate, endure,
    earthbend, manifest, dread, discover, monarch, ring, venture,
    initiative, role, suspect)}
