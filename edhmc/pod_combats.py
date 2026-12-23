"""AN OPPONENT'S ADDITIONAL COMBAT PHASES (queue item 62, §0z365; CR 500.8,
505.1a, 508.1a).

`tools.pod_deck_combats` reads who gives one and when. What gives one puts it
here (`gain`), and the opponent's turn attacks again while one is owed
(`another`, from `opponents._pod_seat_round`): after its combat, and after its
second main phase, where a spell or an ability of a main phase may have made
one. Each is the same combat step as the first -- its rolls, its blocks, its
triggers, its kill if everything attacking is one (`pod_kills.overrun`) -- but
for the untap step it does not have: a creature that attacked is tapped unless
the card untaps it, or it has vigilance.

IT PAYS for one -- a sorcery of its hand, Aggravated Assault, Hellkite Charger --
when its attack got through and what could attack again has at least the power
the mana could have cast (`worth`), before the creatures of its second main
phase. A route's card is the route's.

JUDGEMENTS, said out loud. Attack triggers resolve after the damage
(`pod_decks.after_combat`), so the first strike Karlach gives is not read. A
land for Moraug is played after combat, where its extra one is worth more: its
combat comes after the usual one whichever phase the land came in. "Can't
attack a player it has already attacked" is one combat a player. An additional
main phase is not played. Energy is Lightning Runner's own. You do not see a
second attack coming when you choose what to keep home. At most `MOST` a turn.

`pod_extra_combats` False: the pod before, one combat a turn.
"""
import edhmc.opponents as OPP
import edhmc.pod_colours as CO
import edhmc.pod_statics as SX

MOST = 8
ENERGY = (2, 8)                # Lightning Runner's: gained, and the price


def _pd():
    from edhmc import pod_decks as PD
    return PD


def on(o) -> bool:
    return o.deck is not None and "pod_extra_combats" in o.deck.tricks


def new_turn(d) -> None:
    d.fights, d.fight_no, d.fight_by = [], 0, {}


def first(o) -> bool:
    """Is its next combat the turn's first, with an untap step behind it?"""
    return o.deck is None or o.deck.fight_no == 0


def spent(o, k) -> bool:
    """Is body `k` tapped, now that its untap step is behind it?"""
    tapped = o.body_tapped
    return k < len(tapped) and bool(tapped[k]) and (
        tapped[k] == OPP.STUNNED or not first(o))


def allowed(g, o, card, limit) -> bool:
    d = o.deck
    n = d.fight_by.get(id(card), 0)
    if limit in ("", "blocked"):
        return True
    if limit == "energy":
        d.energy += ENERGY[0]
        if d.energy < ENERGY[1]:
            return False
        d.energy -= ENERGY[1]
        return True
    if limit == "player":                  # its last combat has nobody for it
        return n + 1 < sum(1 for x in g.opponents if x.alive)
    if n:
        return False
    if limit == "delirium":
        return len({t for c in d.graveyard for t in c.types}) >= 4
    if limit == "power12":
        return sum(b.power for b in d.swung) >= 12
    if limit == "power7":
        return any(b.power >= 7 for b in d.landed)
    if limit == "most":
        return d.at_most
    return True                                               # "turn"


def gain(g, o, card, e) -> None:
    """A card says there is an additional combat phase."""
    _w, n, untap, limit, price = e
    d = o.deck
    if not OPP.on_own_turn(g, o) or d.fight_no + len(d.fights) >= MOST:
        return
    if limit == "blocked" and not any(
            b.card is card for b in d.stopped):
        return
    if not allowed(g, o, card, limit):
        return
    if price:
        if not worth(g, o, price, untap, card):
            return
        OPP.pod_spend(g, o, float(price), "ability")
        CO.sync(o) if d.coloured else None
    d.fight_by[id(card)] = d.fight_by.get(id(card), 0) + 1
    d.fights += [(untap, card)] * n


def ready(g, o, untap, card) -> list:
    """The bodies that could attack after that untap."""
    bodies = OPP.pod_bodies(g, o)
    up = untapped(o, bodies, untap, card)
    return [bodies[k] for k in OPP.combat_bodies(bodies)
            if (k in up or not (k < len(o.body_tapped) and o.body_tapped[k]))
            and not OPP.is_sick(o, bodies[k])]


def untapped(o, bodies, untap, card) -> set:
    """Which bodies this untaps."""
    tapped = [k for k in range(len(bodies))
              if k < len(o.body_tapped) and o.body_tapped[k]]
    if untap == "all":
        return set(tapped)
    if untap == "attackers":
        went = {id(b.card) for b in o.deck.swung if b.card is not None}
        return {k for k in tapped if id(bodies[k].card) in went}
    if untap == "others":
        return {k for k in tapped if bodies[k].card is not card}
    if untap == "one" or untap == "self" and card.kind == "perm":
        return {max(tapped, key=lambda k: bodies[k].power)} if tapped else set()
    if untap == "self":
        return {k for k in tapped if bodies[k].card is card}
    return set()


def worth(g, o, price, untap, card=None, n=1) -> bool:
    """Are `n` more attacks worth this mana?"""
    if price > o.mana_left or not o.deck.landed:
        return False
    return n * sum(b.power for b in ready(g, o, untap, card)) >= max(1, price)


def buy(g, o) -> None:
    """Main phase 2: the cheapest it can pay for that is worth it."""
    PD, d = _pd(), o.deck
    keep = PD.keep_up(g, o)
    plans = []
    for c in d.hand:
        for e in c.effects.get("cast", ()):
            if e[0] == "combat" and not PD.reserved(o, c) \
                    and CO.can_pay(o, c):
                plans.append((SX.cost(o, c) + e[4], c, e))
    from edhmc import pod_tricks as TR
    for c in TR.cards_of(g, o):
        for e in c.effects.get("fight", ()):
            plans.append((e[4], None, e, c))
    for cost, c, e, *own in sorted(plans, key=lambda p: p[0]):
        card = c or own[0]
        if cost + keep > o.mana_left or not worth(g, o, cost, e[2], card, e[1]):
            continue
        g.m["pod_combats_bought"] += 1
        if c is None:
            OPP.pod_spend(g, o, float(cost), "ability")
            CO.sync(o) if d.coloured else None
            d.fights.append((e[2], card))
        else:
            o.mana_left -= e[4]                 # Great Train Heist's spree
            PD.cast(g, o, c)                    # it may be countered
        return


def another(g, o, main=False) -> bool:
    """Begin its next combat phase, if it has one."""
    d = o.deck
    if not on(o) or not o.alive or OPP.game_over(g):
        return False
    if d.fight_no == 0:
        d.fight_no = 1                          # the one it had
    if not d.fights and not main and d.fight_no < MOST:
        buy(g, o)
        if OPP.game_over(g) or not o.alive:
            return False
    if not d.fights:
        return False
    untap, card = d.fights.pop(0)
    bodies = OPP.pod_bodies(g, o)
    o.body_tapped += [False] * (len(bodies) - len(o.body_tapped))
    for k in untapped(o, bodies, untap, card):
        # 122.1d: a stun counter goes instead
        o.body_tapped[k] = o.body_tapped[k] == OPP.STUNNED
    if untap == "others":                       # exerted: 701.39a
        for k, b in enumerate(bodies):
            if b.card is card:
                o.body_tapped[k] = OPP.STUNNED
    d.fight_no += 1
    d.swung, d.landed, d.stopped = [], [], []
    g.m["pod_extra_combats"] += 1
    return True
