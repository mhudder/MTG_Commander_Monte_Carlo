"""WHAT THE POD'S CARDS COST THEIR OWN PLAYER, AND ASK FIRST (§0z396).

`tools.pod_deck_prices` has the grammar. Until §0z396 an opponent's Reanimate,
Phyrexian Arena and Village Rites were free, a trigger with a condition nobody
read happened every turn, and an Entomb's creature went to its hand.

  PRICES      an additional cost is paid as the spell is cast (601.2f, 601.2h):
              one that can't be is not cast (`payable`, asked by
              `pod_colours.can_pay`)
  CONDITIONS  "if you gained life this turn" is asked as the ability resolves
              (603.4), `holds`; "you may pay ... if you do" is paid then
  LIFE        "you lose 2 life" is lost, by that player
  LIBRARIES   on top, into the graveyard, cascade (702.85) and discover
  SWEEPERS    X is chosen for the most it wins (`sized`), Toxic Deluge's paid
              in life

THE JUDGEMENTS, said out loud. What it gives up is the least it has, and no
more than `FODDER_WORTH`; the last `LAST_LANDS` lands are kept; life is paid
down to `LIFE_KEPT`. What must be lost ("you lose 1 life") is not asked.
"""
import edhmc.opponents as OPP
import edhmc.pod_events as EV
import edhmc.pod_razing as RZ
import edhmc.pod_statics as SX
import edhmc.pod_theft as TH

LIFE_KEPT = 6           # it pays no life that would leave it with less
LAST_LANDS = 4          # it sacrifices no land of its last four
FODDER_WORTH = 2.5      # the most a thing it sacrifices is worth to it
CITY = 10               # 702.131a
OLD = 3                 # a cumulative upkeep it pays is less than this


# The effects `resolve` here has.
WORDS = frozenset({
    "if", "oneof", "lose", "sacs", "topdeck", "bury", "landhand", "putland",
    "reclaim", "everydraw", "amass", "construct", "cascade", "discover",
    "clue", "mill", "ages", "vanish", "tally", "dig", "unload", "etali",
    "necro", "fetchplay", "torment", "toss", "crackle"})
AGING = frozenset({"ages", "vanish"})
CRACK = 2               # mana a Clue costs
KEPT_LIBRARY = 15       # it mills itself no lower


def _pd():
    return OPP.PD


def kinds(e) -> frozenset:
    """What this effect is, or those behind a condition or a choice are."""
    if e[0] in ("if", "oneof"):
        return frozenset().union(*(kinds(one) for one in e[-1]))
    return frozenset((e[0],))


# --------------------------------------------------------------------------
# What has happened this turn
# --------------------------------------------------------------------------
def did(o, what, n=1) -> None:
    if o.deck is not None:
        o.deck.did[what] = o.deck.did.get(what, 0) + n


# --------------------------------------------------------------------------
# Prices
# --------------------------------------------------------------------------
def fodder(o, types, other=False, card=None) -> list:
    """[(worth, "treasure", "body" or "perm", it)] it could sacrifice, the
    least first."""
    out = []
    if set(types) & set("AT"):
        n = int(min(o.treasures, o.mana_left))
        out += [(1.0, "treasure", None)] * max(0, n)
    for b in o.bodies:
        token = b.card is None
        kinds = "CT" if token else b.card.types
        if not set(kinds) & set(types) or b.cmdr or (
                other and card is not None and b.card is card):
            continue
        out.append((b.power * 0.8 + (0.0 if token else 0.4 * b.mv
                                     + 2.0 * b.card.busy + 1.0 * b.mana),
                    "body", b))
    for p in o.perms:
        if set(p.types) & set(types) and not (other and p.card is card):
            out.append((0.4 * p.mv + 2.0 * (p.role != "other"), "perm", p))
    out.sort(key=lambda t: t[0])
    return [t for t in out if t[0] <= FODDER_WORTH]


def able(o, price, card=None) -> bool:
    """Can, and would, `o` pay this one?"""
    what, n = price[0], price[2] if price[0] == "sac" else price[1]
    if what == "mana":
        return o.mana_left >= n
    if what == "life":
        return n == "x" or o.life - n >= LIFE_KEPT
    if what == "discard":
        hand = sum(c is not card for c in o.deck.hand)
        return n == 99 or hand >= n
    if "L" in price[1] and o.deck.lands - n >= LAST_LANDS:
        return True
    return len(fodder(o, price[1], price[3], card)) >= n


def choice(o, prices, card=None):
    """The first of the alternatives it can pay, or None."""
    return next((p for p in prices if able(o, p, card)), None)


def payable(o, card) -> bool:
    """The additional costs of this spell (601.2f), what it needs to do
    anything, and the life it takes."""
    if card.toll and o.life <= card.toll:
        return False
    if not all(holds(None, o, c, card) for e in card.effects.get("needs", ())
               for c in e[0]):
        return False
    return all(choice(o, e[0], card) is not None
               for e in card.effects.get("cost", ()))


def pay(g, o, price, card=None) -> None:
    PD = _pd()
    what = price[0]
    g.m["pod_prices_paid"] += 1
    if what == "mana":
        o.mana_left -= price[1]
    elif what == "life":
        if price[1] != "x":
            lose(g, o, price[1])
    elif what == "discard":
        PD.discard(g, o, min(price[1], len(o.deck.hand)))
    else:
        for _ in range(price[2]):
            give(g, o, price[1], price[3], card)


def give(g, o, types, other=False, card=None) -> None:
    """It sacrifices the least it has of these."""
    from edhmc import pod_permanents as PP
    found = fodder(o, types, other, card)
    if not found or "L" in types and found[0][0] > 1.5 \
            and o.deck.lands > LAST_LANDS:
        if "L" in types:
            RZ.lose(g, o, 1)
        return
    _worth, kind, thing = found[0]
    g.m["pod_sacrificed"] += 1
    if kind == "treasure":
        o.treasures -= 1
        o.mana_left -= 1
        EV.tell(g, "ysac", o, EV.Spell("A", token=True, kin=("treasure",)))
    elif kind == "body":
        told = EV.of_body(thing)
        _pd().kill_body(g, o, thing)
        EV.tell(g, "ysac", o, told)
    else:
        told = EV.of_card(thing.card)
        PP.leave(g, o, thing, "dies")
        EV.tell(g, "ysac", o, told)


def pay_costs(g, o, card) -> None:
    """601.2h: as it is cast, countered or not."""
    for e in card.effects.get("cost", ()):
        price = choice(o, e[0], card)
        if price is not None:
            pay(g, o, price, card)


def lose(g, o, n) -> None:
    """`o` loses life for its own card."""
    if n > 0:
        g.m["pod_life_paid"] += n
        _pd().ping_player(g, o, o, n)


# --------------------------------------------------------------------------
# Conditions
# --------------------------------------------------------------------------
def permanents(o) -> int:
    return int(o.deck.lands + len(o.bodies) + len(o.perms) + o.treasures)


def holds(g, o, cond, card=None) -> bool:
    what, d = cond[0], o.deck
    if what in ("gained", "attacked", "toked"):
        return d.did.get(what, 0) >= (cond[1] if len(cond) > 1 else 1)
    if what == "commander":
        return any(b.cmdr for b in o.bodies)
    if what == "city":
        d.did_ever = d.did_ever or permanents(o) >= CITY         # for good
        return d.did_ever
    if what in ("have", "lack"):
        n = SX.count(o, cond[1]) + (int(o.treasures)
                                    if cond[1] in ("artifact", "token") else 0)
        return (n >= cond[2]) == (what == "have")
    if what == "lands":
        return d.lands >= cond[1]
    if what == "fewlands":
        return d.lands < cond[1]
    if what == "behind":
        return max([RZ.your_lands(g)] + [r.deck.lands for r in OPP.living(g)
                                         if r is not o]) > d.lands
    if what == "hand":
        return len(d.hand) < cond[1]
    if what == "graveyard":
        return SX.count(o, cond[1]) >= cond[2]
    if what == "notturn":                       # the drawer's: never its own
        return True
    if what == "paid":
        price = choice(o, cond[1], card)
        if price is None:
            return False
        pay(g, o, price, card)
        return not OPP.game_over(g) and o.alive
    raise KeyError(what)


def might(g, o, conds, card=None) -> bool:
    """Would all of these hold? Nothing is paid."""
    return all(choice(o, c[1], card) is not None if c[0] == "paid"
               else holds(g, o, c, card) for c in conds)


def guarded(g, o, e, x, card) -> None:
    """("if", conditions, effects): all of them hold, then all of these."""
    if might(g, o, e[1], card) and all(
            [holds(g, o, c, card) for c in e[1]]):
        for one in e[2]:
            if OPP.game_over(g) or not o.alive:
                return
            _pd().resolve(g, o, one, x, card)


# --------------------------------------------------------------------------
# Effects
# --------------------------------------------------------------------------
def resolve(g, o, e, x, card) -> None:
    PD, d = _pd(), o.deck
    what, n = e[0], e[1]
    if what == "if":
        guarded(g, o, e, x, card)
    elif what == "lose":
        lose(g, o, getattr(g, "pod_worth_hit", 0) if n == "mv" else n)
    elif what == "sacs":
        sacrifices(g, o, n, e[2])
    elif what == "topdeck":
        got = PD.sought(g, o, card)
        if got is not None:
            PD.drop(d.library, got)
            d.library.insert(0, got)
            g.m["pod_topdecked"] += 1
    elif what == "bury":
        for _ in range(n):
            fits = [c for c in d.library if c.body is not None]
            if not fits:
                return
            got = max(fits, key=lambda c: c.mv)
            PD.drop(d.library, got)
            d.graveyard.append(got)
            g.m["pod_buried"] += 1
    elif what == "landhand":
        for _ in range(n):
            got = next((c for c in d.library if c.kind == "land"), None)
            if got is not None:
                PD.drop(d.library, got)
                d.hand.append(got)
    elif what == "putland":
        for _ in range(n):
            got = next((c for c in d.hand if c.kind == "land"), None)
            if got is not None:
                PD.drop(d.hand, got)
                PD.land_enters(g, o, got, tapped=True)
    elif what == "reclaim":
        lands = [c for c in d.graveyard if c.kind == "land"][:n]
        for c in lands:
            PD.drop(d.graveyard, c)
            d.hand.append(c)
        if lands:
            EV.tell(g, "yleave", o, EV.of_card(lands[0]))
    elif what == "everydraw":
        for r in OPP.living(g):
            PD.draw(g, r, n)
        if not OPP.phased_out(g) and not OPP.game_over(g):
            g.draw(n)
    elif what == "amass":
        amass(g, o, n)
    elif what == "construct":
        size = SX.count(o, "artifact") + int(o.treasures) + 1
        OPP.pod_token(g, o, "Token", size, size, False, SX.tokens(g, o, n),
                      kin=("construct",))
    elif what == "cascade":
        for _ in range(n):
            reveal(g, o, card.mv - 1)
    elif what == "discover":
        reveal(g, o, n)
    elif what == "oneof":
        for one in e[2]:                       # "that hasn't been chosen"
            key = (id(card), "oneof", one)
            if d.onces.get(key) != EV.turn_of(g):
                d.onces[key] = EV.turn_of(g)
                PD.resolve(g, o, one, x, card)
                return
    elif what == "clue":
        d.clues += SX.tokens(g, o, n)
        did(o, "toked", n)
    elif what == "mill":
        n = min(n, len(d.library) - KEPT_LIBRARY)
        if n > 0:
            d.library[:n], gone = [], d.library[:n]
            d.graveyard += gone
            g.m["pod_self_milled"] += n
    elif what in ("ages", "vanish"):
        ages(g, o, what, n, card)
    elif what == "tally":
        d.burdens[id(card)] = d.burdens.get(id(card), 0) + n
        SX.shrunk(g, o)
    elif what == "dig":                        # the top n: all, or one, of these
        top, d.library = d.library[:n], d.library[n:]
        fits = sorted((c for c in top if c.body is not None
                       and EV.fits(e[2], EV.of_card(c), o)),
                      key=lambda c: -c.mv)[:e[3]]
        d.library += [c for c in top if not any(c is f for f in fits)]
        put_in(g, o, fits)
    elif what == "unload":
        fits = [c for c in d.hand if c.kind == "creature"]
        for c in fits:
            PD.drop(d.hand, c)
        put_in(g, o, fits)
    elif what == "etali":                      # yours, exiled, is not cast
        for r in OPP.living(g):
            if OPP.game_over(g) or not o.alive:
                return
            got = next((c for c in r.deck.library if c.kind != "land"), None)
            if got is not None:
                PD.drop(r.deck.library, got)       # exiled, and still theirs
                PD.cast_free(g, o, got if r is o else TH._taken(
                    got, r, cast=True))
    elif what == "necro":
        k = int(min(PD.HAND_SIZE - len(d.hand), o.life - 2 * LIFE_KEPT))
        if k > 0:
            lose(g, o, k)
            PD.draw(g, o, k)
    elif what == "fetchplay":
        fits = [c for c in d.library if c.body is not None and c.mv <= n
                and EV.fits(e[2], EV.of_card(c), o)]
        if fits:
            got = max(fits, key=lambda c: c.mv)
            PD.drop(d.library, got)
            put_in(g, o, [got])
    elif what == "torment":
        torment(g, o, n)
    elif what == "toss":                       # at random (701.8c)
        from edhmc.engine import crn_randrange
        for _ in range(min(n, len(d.hand))):
            c = d.hand.pop(crn_randrange(g, "pod_toss", len(d.hand)))
            d.graveyard.append(c)
            EV.tell(g, "discard", o, EV.of_card(c))
    elif what == "crackle":
        for _ in range(n // 3):
            if not OPP.game_over(g):
                PD.ping(g, o, 5 * (n // 3), card)


def put_in(g, o, cards) -> None:
    """Creature cards enter under its control; one that would die does not."""
    PD = _pd()
    for c in cards:
        if OPP.game_over(g) or not o.alive or not PD.lives(g, o, c):
            o.deck.library.append(c)
        else:
            PD.enter(g, o, c)


def ages(g, o, what, n, card) -> None:
    """Cumulative upkeep (702.24a), paid while it costs less than `OLD`, and
    vanishing (702.63a)."""
    from edhmc import pod_permanents as PP
    d = o.deck
    age = d.burdens[id(card)] = d.burdens.get(id(card), 0) + 1
    if what == "ages" and age * n < OLD and o.mana_left >= age * n:
        o.mana_left -= age * n
        return
    if what == "vanish" and age < n:
        return
    d.burdens.pop(id(card))
    body = next((b for b in OPP.pod_bodies(g, o) if b.card is card), None)
    perm = next((p for p in o.perms if p.card is card), None)
    if body is not None:
        _pd().kill_body(g, o, body)
    elif perm is not None:
        PP.leave(g, o, perm, "dies")


def torment(g, o, x) -> None:
    """Torment of Hailfire at everyone else: a card, then a permanent that does
    nothing, else 3 life."""
    from edhmc import pod_permanents as PP
    PD = _pd()
    for r in [r for r in OPP.living(g) if r is not o]:
        left = x
        while left and PD.discard(g, r):
            left -= 1
        while left and PP.spare_permanent(g, r) is not None:
            PP.leave(g, r, PP.spare_permanent(g, r), "dies")
            left -= 1
        if left and not OPP.game_over(g):
            PD.ping_player(g, o, r, 3 * left)
    if OPP.game_over(g) or OPP.phased_out(g):
        return
    k = min(x, len(g.hand))
    PD.you_discard(g, k)
    if x > k:
        PD.ping_player(g, o, None, 3 * (x - k))


def crack(g, o, keep) -> None:
    """Its Clues, with the last of its mana (701.36a)."""
    d = o.deck
    while (d.clues and o.mana_left - keep >= CRACK and len(d.library) > 3
           and o.alive and not OPP.game_over(g)):
        d.clues -= 1
        o.mana_left -= CRACK
        g.m["pod_clues_cracked"] += 1
        EV.tell(g, "ysac", o, EV.Spell("A", token=True, kin=("clue",)))
        _pd().draw(g, o, SX.drawn(o))


def sacrifices(g, o, n, filt) -> None:
    """Its half of "each player sacrifices a creature": its least."""
    for _ in range(n):
        able_ = [b for b in OPP.pod_bodies(g, o)
                 if filt != "nontoken" or b.card is not None]
        if not able_ or not o.alive:
            return
        b = min(able_, key=lambda b: (b.cmdr, b.power, b.mv))
        told = EV.of_body(b)
        g.m["pod_sacrificed"] += 1
        _pd().kill_body(g, o, b)
        EV.tell(g, "ysac", o, told)


def amass(g, o, n) -> None:
    """701.47: counters on its Army, or a new one."""
    n = SX.counters(g, o, n)
    for k, b in enumerate(OPP.pod_bodies(g, o)):
        if b.card is None and "army" in b.kin:
            _pd().bigger(g, o, k, n)
            return
    OPP.pod_token(g, o, "Army", n, n, kin=("army",))


def reveal(g, o, most) -> None:
    """Cards off the top until a nonland of mana value `most` or less, cast
    free; the rest go to the bottom."""
    PD, d = _pd(), o.deck
    seen, got = [], None
    while d.library:
        c = d.library.pop(0)
        if c.kind != "land" and c.mv <= most:
            got = c
            break
        seen.append(c)
    d.library += seen
    if got is None:
        return
    g.m["pod_cascaded"] += 1
    if not PD.cast_free(g, o, got):
        d.library.append(got)


# --------------------------------------------------------------------------
# X
# --------------------------------------------------------------------------
def sized(g, o, card, a, left):
    """(the answer with its X chosen, X). A sweeper's is the one that wins the
    most power; one creature's damage is all the mana `left`."""
    if a[4] >= 0:
        return a, 0
    PD = _pd()
    how = next((e[1] for e in card.effects.get("static", ())
                if e[0] == "x"), "mana") if card is not None else "mana"
    if how == "power":                                  # Chandra's Ignition
        x = max((b.power for b in OPP.pod_bodies(g, o)), default=0)
        return a[:4] + (x,) + a[5:], 0
    if how == "creatures":                              # Chain Reaction
        x = sum(len(OPP.pod_bodies(g, r)) for r in OPP.living(g)) + sum(
            OPP.is_creature_now(g, p) for p in g.board)
        return a[:4] + (x,) + a[5:], 0
    most = int(o.life - LIFE_KEPT if how == "life" else left)
    if most <= 0:
        return a[:4] + (0,) + a[5:], 0
    if a[0] == "one":
        return a[:4] + (most,) + a[5:], most
    best, key = 0, None
    for x in range(1, min(most, 13) + 1):
        w = PD.wrath_margin(g, o, a[:4] + (x,) + a[5:]) - 0.5 * x
        if key is None or w > key:
            best, key = x, w
    return a[:4] + (best,) + a[5:], best


def pay_x(g, o, card, x) -> None:
    how = next((e[1] for e in card.effects.get("static", ())
                if e[0] == "x"), "mana")
    if how == "life":
        lose(g, o, x)
    elif how == "mana":
        o.mana_left = max(0.0, o.mana_left - x)


def bound(o, a) -> tuple:
    """An answer's filter with "the chosen type" named: the caster's."""
    if len(a) < 8 or "chosen" not in a[7]:
        return a
    return a[:7] + (a[7].replace("chosen", "kin:" + (o.deck.tribe or "-")),)
