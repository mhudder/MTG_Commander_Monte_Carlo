"""COPIES, BLINKS AND FULL GRAVEYARDS (queue item 62, §0z363).

A copy has the text and the size printed on what it copies (707.2), and is
still its own card, which goes to its owner's graveyard when it leaves; a token
that is a copy is nowhere then (111.7). `pod_theft`'s cards that are not what
they are cover both: `Card.taken`, with the pod's own opponent as the owner.

WHAT IS COPIED, a judgement: of what the text allows, the creature that does
something as it enters or again and again, then the dearest. A copy of a
legend you control dies to the legend rule (704.5j), so its own are left out.
YOURS copied is a card of the pod's census if the census has it by name, else
its size.

A BLINK is the enter trigger again (`blink`): the creature's counters and
Auras, and its summoning sickness, are left out. RETURNING CREATURES from
every graveyard brings yours back too where the text says each player
(`returned_to_you`).
"""
import copy

import edhmc.opponents as OPP
import edhmc.pod_events as EV
import edhmc.pod_poison as PO
import edhmc.pod_prices as PR
import edhmc.pod_statics as SX
import edhmc.pod_theft as TH
import edhmc.pod_tricks as TR

MOST = 40               # creatures of one opponent past which no copy is made
ENOUGH = 3              # tokens, lands: how many make a mass effect worth it


def as_copy(o, src, base):
    """Card `src` as `base`'s copy, `base` None for a token."""
    c = copy.copy(src)
    c.base, c.owner, c.mine = base or src, o, None
    if base is not None and base.taken:        # another's clone, cast by `o`
        c.base, c.owner = base.base, base.owner
    c.taken, c.cmdr, c.back = True, False, False
    c.cast = base is not None and base.cast
    if base is None:
        c.kind = "token"
    o.deck.copies.append(c)                    # held: abilities are keyed by id
    return c


def plain(o, b):
    """The body as printed, without what its board gives it."""
    if b.card is not None and b.card.body is not None:
        return b.card.body
    return getattr(o, "pt_base", {}).get(id(b), (b, b))[1]


def worth(b) -> tuple:
    c = b.card
    enters = c is not None and any(e[0] != "copy" for e in
                                   c.effects.get("etb", ()))
    return (enters or c is not None and c.busy, b.mv, b.power)


def models(g, o, whose, by=None) -> list:
    """[(body as printed, its card or None)] of what may be copied; not one
    called `by`, which would copy itself for ever."""
    out = []
    for r in OPP.living(g) if whose == "any" else [o]:
        for b in OPP.pod_bodies(g, r):
            if whose == "token" and not (b.card is None
                                         or b.card.kind == "token"):
                continue
            if by is not None and b.card is not None and b.card.name == by:
                continue
            if r is o and (b.cmdr or b.card is not None and b.card.legend):
                continue
            out.append((plain(r, b)._replace(cmdr=False), b.card))
    if whose == "any" and not OPP.phased_out(g):
        for p in g.board:
            if p.card.is_creature and not OPP.untargetable(g, p):
                c = TH._as_card(g, p)
                body = c.body or OPP.PodBody(
                    max(1, p.card.toughness or 1), p.card.mv, False,
                    p.card.power or 0, False, OPP.flying_of(g, p))
                out.append((body, c))
    return out


def model(g, o, e):
    """What a creature that enters as a copy copies, or None."""
    found = models(g, o, "mine" if e[2] == "mine" else "any")
    return max(found, key=lambda t: worth(t[0]._replace(card=t[1])),
               default=None)


def arrives_as(g, o, card, e):
    """(card, body) of `card` entering as a copy, or None."""
    got = model(g, o, e)
    if got is None:
        return None
    body, src = got
    c = as_copy(o, src, card) if src is not None else card
    n = 1 if e[3] else 0
    g.m["pod_clones"] += 1
    return c, body._replace(card=c, power=body.power + n,
                            toughness=body.toughness + n)


def token_copy(g, o, body, src, n=1, haste=False) -> None:
    from edhmc import pod_decks as PD
    for _ in range(SX.tokens(g, o, n)):
        if len(o.bodies) >= MOST or OPP.game_over(g) or not o.alive:
            return
        g.m["pod_token_copies"] += 1
        if src is None or src.kind == "token" and src.body is None:
            OPP.pod_token(g, o, "Token", body.power, body.toughness,
                          body.reach and not body.reach_only, 1, kin=body.kin)
            continue
        c = as_copy(o, src, None)
        b = body._replace(card=c, cmdr=False, kw=body.kw | (
            {"haste"} if haste else frozenset()))
        PD.enter(g, o, c, b)
        if haste:                              # gone at the end of the turn
            o.deck.temps.append(c)


def blinkable(g, o) -> list:
    """Its creatures with something to say as they enter, the best first."""
    return sorted((b for b in OPP.pod_bodies(g, o) if b.card is not None and any(
        e[0] not in ("copy", "pump", "blink") for e in
        b.card.effects.get("etb", ()))), key=worth, reverse=True)


def blink(g, o, n, card) -> None:
    from edhmc import pod_decks as PD
    for b in [b for b in blinkable(g, o) if b.card is not card][:n]:
        if OPP.game_over(g) or not o.alive:
            return
        g.m["pod_blinks"] += 1
        PD.trigger(g, o, b.card, "etb")
        EV.tell(g, "enters", o, EV.of_body(b))


# --------------------------------------------------------------------------
# Graveyards
# --------------------------------------------------------------------------
def dead(o, most=0) -> list:
    return [c for c in o.deck.graveyard if c.body is not None
            and (not most or c.mv <= most)]


def dead_yours(g) -> list:
    return [c for c in g.graveyard if c.is_creature]


def gain(g, o, e) -> float:
    """What this mass return is worth to it, in mana value, over what the best
    other player gets of it."""
    if e[0] == "exchange":
        mine = sum(c.mv for c in dead(o)) - sum(
            b.mv for b in OPP.pod_bodies(g, o))
        others = [sum(c.mv for c in dead(r)) - sum(
            b.mv for b in OPP.pod_bodies(g, r))
                  for r in OPP.living(g) if r is not o]
        others.append(sum(c.mv for c in dead_yours(g)) - sum(
            p.card.mv for p in g.board if p.card.is_creature))
        return mine - max(others)
    whose, most = e[2], e[3]
    mine = sorted((c.mv for c in dead(o, most)), reverse=True)
    if whose == "victim":
        food = min((b.mv for b in OPP.pod_bodies(g, o)), default=None)
        return sum(mine[:2]) - food if len(mine) >= 2 and food is not None \
            else 0
    if whose == "all":
        return sum(mine) + sum(c.mv for r in OPP.living(g) if r is not o
                               for c in dead(r)) + sum(
            c.mv for c in dead_yours(g))
    if whose == "each":
        return sum(mine) - max([sum(c.mv for c in dead(r))
                                for r in OPP.living(g) if r is not o]
                               + [sum(c.mv for c in dead_yours(g))])
    return sum(mine)


def raised(g, o, e) -> None:
    """"raise n whose most"."""
    from edhmc import pod_decks as PD
    whose, most = e[2], e[3]
    if whose == "victim":
        food = min(OPP.pod_bodies(g, o), key=lambda b: (b.mv, b.power),
                   default=None)
        if food is None:
            return
        PD.kill_body(g, o, food)
    picks = [(o, sorted(dead(o, most), key=lambda c: -c.mv)[:e[1]])]
    if whose in ("all", "each"):
        picks += [(r, dead(r, most)) for r in OPP.living(g)
                  if r is not o]
    yours = dead_yours(g) if whose in ("all", "each") else []
    for r, cards in picks:
        for c in cards:
            PD.drop(r.deck.graveyard, c)
    for c in yours:                    # all leave at once, before any trigger
        g.graveyard.remove(c)
        OPP.yard_hears(g, "card_left_yard", [c])
    for r, cards in picks:
        for c in cards:
            if OPP.game_over(g):
                return
            g.m["pod_recurred"] += 1
            if r is o or whose == "each":
                PD.enter(g, r, c)
            else:
                taken = TH._taken(c, r)
                PD.enter(g, o, taken, c.body._replace(card=taken))
    if whose == "all":
        from edhmc.engine import Permanent
        for c in yours:
            p = Permanent(card=c, sick=True)
            mine = TH._as_card(g, p)
            taken = TH._taken(mine, None, mine=p)
            body = mine.body or OPP.PodBody(
                max(1, c.toughness or 1), c.mv, False, c.power or 0, False)
            PD.enter(g, o, taken, body._replace(card=taken))
    else:
        returned_to_you(g, yours)


def grace(g) -> None:
    """MAGISTER OF WORTH, grace: "each player returns each creature card from
    their graveyard to the battlefield" (§0z372). All leave at once."""
    from edhmc import pod_decks as PD
    theirs = [(r, dead(r)) for r in OPP.living(g) if r.deck is not None]
    yours = dead_yours(g)
    for r, cards in theirs:
        for c in cards:
            PD.drop(r.deck.graveyard, c)
    for c in yours:
        g.graveyard.remove(c)
        OPP.yard_hears(g, "card_left_yard", [c])
    returned_to_you(g, yours)
    for r, cards in theirs:
        for c in cards:
            if OPP.game_over(g):
                return
            if r.alive:
                g.m["pod_recurred"] += 1
                PD.enter(g, r, c)


def returned_to_you(g, cards) -> None:
    """"Each player returns ...": your half, cards already out of the
    graveyard. All enter together, then your engine's enter triggers hear
    them (603.6a, §0z368)."""
    from edhmc.engine import Permanent
    more = getattr(g, "enters_with", None) or (lambda c: 0)
    back = [Permanent(card=c, sick=True, counters=more(c)) for c in cards]
    g.board.extend(back)
    g.m["pod_returned_yours"] += len(back)
    for p in back:
        if any(p is q for q in g.board) and not OPP.game_over(g):
            your_enter(g, p)


def your_enter(g, p) -> None:
    """Your engine's own enter triggers: a method (azusa's takes the card
    too), its module's `run_etb`, or the shared one."""
    import inspect
    import sys
    etb = getattr(g, "etb", None)
    if etb is not None:
        if len(inspect.signature(etb).parameters) > 1:
            etb(p.card, p, cast=False)
        else:
            etb(p)
        return
    from edhmc import engine
    own = sys.modules[type(g).__module__]
    if hasattr(g, "returned_etb"):                                # shilgengar
        g.creature_entered(p)
        g.returned_etb(p.card)
        return
    if hasattr(own, "creature_entered"):                          # karlov
        own.creature_entered(g, True, p)
    getattr(own, "run_etb", engine.run_etb)(g, p)


def exchange(g, o) -> None:
    """LIVING DEATH: "Each player exiles all creature cards from their
    graveyard, then sacrifices all creatures they control, then puts all cards
    they exiled this way onto the battlefield." """
    from edhmc import pod_decks as PD
    theirs = [(r, dead(r)) for r in OPP.living(g) if r.deck is not None]
    yours = dead_yours(g)
    for r, cards in theirs:
        for c in cards:
            PD.drop(r.deck.graveyard, c)
    for c in yours:
        g.graveyard.remove(c)
        OPP.yard_hears(g, "card_left_yard", [c])
    for r in OPP.living(g):
        OPP.kill_pod_bodies(g, r)
    if not OPP.phased_out(g):
        with OPP.simultaneous(g):
            for p in [p for p in g.board if OPP.is_creature_now(g, p)
                      and not p.card.is_land]:
                OPP.destroy(g, p, destroys=False)
    returned_to_you(g, yours)
    for r, cards in theirs:
        for c in cards:
            if OPP.game_over(g):
                return
            if r.alive:
                PD.enter(g, r, c)


def lands_back(g, o) -> None:
    d = o.deck
    lands = [c for c in d.graveyard if c.kind == "land"]
    d.graveyard = [c for c in d.graveyard if c.kind != "land"]
    d.lands += len(lands)
    d.sources += [c.makes for c in lands]
    d.fields += lands
    EV.tell(g, "landfall", o, n=len(lands))


def proliferate(g, o, n) -> None:
    """701.27: another counter on each of its creatures that has one, on each
    planeswalker and on The One Ring."""
    from edhmc import pod_decks as PD
    for _ in range(n):
        grown = 0
        for b in list(OPP.pod_bodies(g, o)):
            c = b.card
            if c is not None and c.body is not None \
                    and plain_now(o, b).toughness > c.body.toughness:
                PD.grow(g, o, c, 1)
                grown += 1
        for p in o.perms:
            if p.role == "walker":
                p.a += 1
                grown += 1
            elif id(p.card) in o.deck.burdens and not PR.kinds(
                    ("if", p.card.effects.get("turn", ()))) & PR.AGING:
                o.deck.burdens[id(p.card)] += 1
                grown += 1
        g.m["pod_proliferated"] += grown + PO.proliferate(g, o)


def plain_now(o, b):
    """The body with its counters and without what its board gives it."""
    return getattr(o, "pt_base", {}).get(id(b), (b, b))[1]


# --------------------------------------------------------------------------
def useful(g, o, e, card) -> bool:
    """Would this effect of a spell do something now?"""
    what = e[0]
    if what == "if":
        return PR.might(g, o, e[1], card) and any(
            useful(g, o, one, card) for one in e[2])
    if what == "lose":
        return False
    if what in ("torment", "fetchplay", "crackle"):              # X
        return o.mana_left - card.mv >= 4
    if what == "reclaim":
        return any(c.kind == "land" for c in o.deck.graveyard)
    if what not in TR.WORDS or not TR.has(o, TR.WORDS[what]):
        return True
    if what == "twin":
        return bool(models(g, o, e[3], card.name))
    if what == "blink":
        return bool(blinkable(g, o))
    if what in ("raise", "exchange"):
        return gain(g, o, e) >= card.mv
    if what == "doubletokens":
        return sum(b.card is None for b in OPP.pod_bodies(g, o)) \
            + o.treasures >= ENOUGH
    if what == "landsback":
        return sum(c.kind == "land" for c in o.deck.graveyard) >= ENOUGH
    return True


def resolve(g, o, e, card) -> None:
    """The effects of this module, by `pod_decks.resolve`."""
    from edhmc import pod_decks as PD
    what = e[0]
    if what == "twin":
        got = models(g, o, e[3], card.name if card is not None else None)
        if got:
            body, src = max(got, key=lambda t: worth(t[0]._replace(card=t[1])))
            token_copy(g, o, body, src, e[1], e[4])
    elif what == "copythat":
        heard = getattr(g, "pod_heard", None)
        src = heard.card if heard is not None else card
        if heard is None and card is not None and card.kind == "token":
            return                             # "if it isn't a token"
        if src is not None and src.body is not None:
            token_copy(g, o, src.body, src, e[1])
    elif what == "copythis":
        if o.deck.lands >= 6 and card is not None and card.body is not None:
            token_copy(g, o, card.body, card)
        else:
            OPP.pod_token(g, o, "Token", 1, 1, n=SX.tokens(g, o, 1),
                          kin=card.kin if card is not None else ())
    elif what == "doubletokens":
        for b in [b for b in OPP.pod_bodies(g, o) if b.card is None
                  or b.card.kind == "token"]:
            token_copy(g, o, plain_now(o, b), b.card)
        if o.treasures >= 1:
            PD.treasure(g, o, int(o.treasures))
    elif what == "blink":
        blink(g, o, e[1], card)
    elif what == "raise":
        raised(g, o, e)
    elif what == "exchange":
        exchange(g, o)
    elif what == "landsback":
        lands_back(g, o)
