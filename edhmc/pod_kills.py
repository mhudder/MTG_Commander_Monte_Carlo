"""A COMBAT KILL IS A COMBAT (queue item 62, §0z346; CR 506-511).

An opponent whose route (§0z140) is COMBAT wins by attacking. Until §0z346 its
kill resolved in its first main phase, with 40 power of creatures that were on
no battlefield; it then attacked as usual, and a rival it picked was simply
gone. Here the kill is that opponent's one attack of the turn, in its combat
step, with the creatures it has:

  THE FINISHER   the route's pieces are out and its turn has come (`due`): an
                 overrun. Its attackers get +X/+X and trample, X the creatures
                 it controls (Craterhoof Behemoth's text) and `kill_pump` more.
  THE ARMY       its creatures, and the route's own: a creature piece was paid
                 for and could be answered, and attacked nobody until §0z346.
  THE TARGET     picked as before, you by the threat you are (`your_share`) or
                 the rival furthest ahead -- but only a player the attack kills,
                 blocks and all, read the way the pod reads any attack. If it
                 kills nobody the finisher is HELD and the opponent attacks as
                 on any other turn: a wrath, a tax or a wall of blockers is now
                 an answer to it.
  THE COMBAT     `opponents._attack_you` / `_attack_rival`: blocks, damage,
                 deaths on both sides, lifelink, the commander's damage. Its
                 attackers are tapped on your turn.
  AFTER          the finisher is spent, whoever survived it: the next one is
                 `clock_rearm` rounds on, on the route's next pre-rolled pieces.

An opponent about to do this casts no wrath first (`going_in`).

JUDGEMENTS, said out loud: every combat finisher is an overrun; everything
that can attack does, at one player; Equipment is not read when it chooses,
only when it attacks; prevention on your board (Angel of Suffering) is not
seen coming. DRAIN and COMBO kills are not combats and resolve as they did.

`combat_kills` False (`experiment.POD_PRE_0Z346`) is the pod before.
"""
import edhmc.opponents as OPP
from edhmc import pod_combats as CB
from edhmc import pod_poison as PO
from edhmc import pod_permanents as PP
from edhmc import pod_statics as SX
from edhmc import pod_tricks as TR


def on(g) -> bool:
    return bool(OPP.pod_knob(g.cfg, "combat_kills")
                and OPP.pod_knob(g.cfg, "route_kills")
                and OPP.tax_mana_on(g) and OPP.you_block_on(g)
                and g.cfg.get("pod_seat_turns", True))


def by_combat(g, o) -> bool:
    """Does this opponent's kill wait for its combat step?"""
    return getattr(o, "route", None) == "combat" and on(g)


def due(g, o) -> bool:
    return (by_combat(g, o) and o.alive and g.result is None
            and OPP.pod_turn(g) >= o.kill_turn)


def army(g, o) -> tuple:
    """(its creatures, how many of them are bodies of its board): the board's,
    then the route's creature pieces that came down before this turn."""
    board = OPP.pod_bodies(g, o)
    t, (dp, dt) = OPP.pod_turn(g), PP.body_shift(g, o)[:2]
    pieces = [p.body._replace(power=max(0, p.body.power + dp),
                              toughness=p.body.toughness + dt)
              for p, lands in zip(o.pieces, o.piece_lands)
              if getattr(p, "body", None) is not None and lands < t
              and p.body.toughness + dt > 0]
    return [*board, *pieces], len(board)


def pump(g, o, bodies) -> int:
    return (len(bodies) + int(o.goaded_birds)
            + int(OPP.pod_knob(g.cfg, "kill_pump")))


def pumped(bodies, x) -> list:
    return [b._replace(power=b.power + x, toughness=b.toughness + x,
                       kw=b.kw | {"trample"}) for b in bodies]


def attackers(o, bodies) -> list:
    """What can attack once it has untapped (a stunned creature does not)."""
    return [k for k in OPP.combat_bodies(bodies)
            if not CB.spent(o, k)
            and not OPP.is_sick(o, bodies[k])]


def tax_at(g, who) -> float:
    """What each creature attacking `who` costs its controller."""
    return OPP.tax_per_attacker(g) if who == "you" else float(PP.tax_of(who))


def paid_for(g, o, bodies, ks, who) -> list:
    """Attacking into a tax: as many as its mana pays for, the strongest
    (508.1a, 508.1j). A creature with a vow counter can't attack you
    (`opponents.vow`)."""
    if who == "you":
        ks = [k for k in ks if OPP.VOW not in bodies[k].kw]
    tax = tax_at(g, who)
    if tax <= 0:
        return ks
    n = int((o.mana_left + 1e-9) // tax)
    return sorted(sorted(ks, key=lambda k: -bodies[k].power)[:n])


def kills_you(g, o, bodies, ks) -> bool:
    if not ks or (sum(b.power * (1 + ("double strike" in b.kw)) for b in (
            bodies[k] for k in ks)) < g.your_life
            and not PO.could_kill(g, g, bodies, ks)) or OPP.phased_out(g) or OPP.protected_from_creatures(g):
        return False
    blockers = OPP.your_blockers(g)
    atk = OPP._body_facts(bodies, ks, o.cmdr_to_you, PO.left(g, g))
    asg = OPP.plan_blocks(g, g.your_life, atk, blockers, len(blockers),
                          floor=g.cfg.get("your_chump_floor", 10))
    return PO.kills(atk, asg, g.your_life)


def kills_rival(g, o, r, bodies, ks) -> bool:
    if r.shield or (sum(b.power * (1 + ("double strike" in b.kw)) for b in (
            bodies[k] for k in ks)) < r.life - 1e-9
            and not PO.could_kill(g, r, bodies, ks)):
        return False
    blockers, _cap = OPP.available_blockers(g, r)
    seat = next(i for i, x in enumerate(g.opponents) if x is o)
    atk = OPP._body_facts(bodies, ks, r.rival_cmdr.get(seat, 0.0),
                          PO.left(g, r))
    asg = OPP.plan_blocks(g, r.life, atk, blockers, len(blockers),
                          floor=g.cfg.get("pod_chump_floor", 10))
    return PO.kills(atk, asg, r.life)


def target(g, o):
    """Whom the finisher kills: "you", a rival, or None -- it is held. The
    first choice is the pod's own (the round's pre-rolled aim), the next
    whoever else it kills, the most threatening first."""
    bodies, _n = army(g, o)
    ks = attackers(o, bodies)
    if not ks:
        return None
    big = pumped(bodies, pump(g, o, bodies))
    for who in order_of(g, o):
        sent = paid_for(g, o, bodies, ks, who)
        if (kills_you(g, o, big, sent) if who == "you"
                else kills_rival(g, o, who, big, sent)):
            return who
    return None


def order_of(g, o) -> list:
    """Whom it would kill, first choice first: "you" and its rivals."""
    i = next(k for k, x in enumerate(g.opponents) if x is o)
    others = [x for x in g.opponents if x is not o and x.alive]
    t = OPP.pod_turn(g)
    order = sorted(others, key=lambda x: -OPP.rival_threat(g, x))
    aim = g.opp_rolls[min(t, len(g.opp_rolls) - 1)][i][6]
    at_you = aim < OPP.your_share(g, o, others)
    order.insert(0 if at_you else 1, "you")
    return order


def going_in(g, o) -> bool:
    """Is this opponent about to win somebody's game by combat?"""
    return due(g, o) and target(g, o) is not None


def idle(g, o) -> bool:
    """Its turn has come and its attack kills nobody: its pieces are no more
    urgent than any other turn's."""
    return due(g, o) and target(g, o) is None


def spent(g, o) -> None:
    o.clock_fired = False
    o.kill_turn = OPP.pod_turn(g) + g.cfg.get("clock_rearm", 4)
    OPP.rearm_route(g, o)


def attack(g, i) -> bool:
    """Opponent `i`'s combat step, if it is a kill: True when that was its
    attack this turn."""
    o = g.opponents[i]
    if not due(g, o):
        return overrun(g, i)
    who = target(g, o)
    if who is None:
        g.m["pod_combat_kills_held"] += 1
        o.kill_turn = OPP.pod_turn(g) + 1
        return overrun(g, i)
    g.m["pod_combat_kills"] += 1
    bodies, n = army(g, o)
    strike(g, o, who, bodies, n, attackers(o, bodies),
           pump(g, o, bodies))
    spent(g, o)
    return True


def overrun(g, i) -> bool:
    """§0z363, `pod_overruns`, `pod_alpha_strikes`: an attack with everything that kills somebody,
    when there is one -- as its board stands, or with the cheapest card of its
    hand that makes it one (Craterhoof Behemoth, Akroma's Will), cast first.
    Judged with blocks, as `target` judges the route's finisher."""
    o = g.opponents[i]
    if o.deck is None or not o.alive:
        return False
    PD = TR._pd()
    plans = [(0, None, ())] if TR.has(o, "pod_alpha_strikes") else []
    for c in o.deck.hand if TR.has(o, "pod_overruns") else ():
        todo = [e for w in ("cast", "etb") for e in c.effects.get(w, ())
                if e[0] == "pump"]
        if todo and c.kind in ("creature", "spell", "protect", "finisher") \
                and not PD.reserved(o, c) and OPP.CO.can_pay(o, c):
            plans.append((SX.cost(o, c), c, todo))
    order = order_of(g, o)
    for _cost, card, todo in sorted(plans, key=lambda p: p[0]):
        who = lethal(g, o, order, card, todo)
        if who is None:
            continue
        if card is not None:
            PD.cast(g, o, card)
            g.m["pod_overruns_cast"] += 1
            if OPP.game_over(g) or not o.alive:
                return True
            who = lethal(g, o, order)              # it may be countered
            if who is None:
                return False
        else:
            g.m["pod_alpha_kills"] += 1
        bodies = OPP.pod_bodies(g, o)
        strike(g, o, who, bodies, len(bodies), attackers(o, bodies), 0,
               2 if card is not None else 1)
        return True
    return False


def lethal(g, o, order, card=None, todo=()):
    """The first of `order` that all its creatures kill, `card`'s pumps (its
    effects `todo`) on them, or None."""
    bodies = list(OPP.pod_bodies(g, o))
    if card is not None:
        x = int(o.mana_left - SX.cost(o, card))
        if card.body is not None:
            bodies.append(card.body)
        for e in todo:
            bodies = TR.pumped_by(o, bodies, e, card, x)
    ks = [k for k in OPP.combat_bodies(bodies)
          if not CB.spent(o, k)
          and ("haste" in bodies[k].kw
               or k < len(o.bodies) and not OPP.is_sick(o, o.bodies[k]))]
    if not ks:
        return None
    big = TR.on_attack(g, o, bodies, ks)
    for who in order:
        if who != "you" and not who.alive:
            continue
        sent = paid_for(g, o, bodies, ks, who)
        if (kills_you(g, o, big, sent) if who == "you"
                else kills_rival(g, o, who, big, sent)):
            return who
    return None


def strike(g, o, who, bodies, n, ks, more, route=2) -> None:
    """`o` attacks `who` with `ks` of `bodies`, the first `n` its board's, for
    the kill: +X/+X and trample if `more` is X. `route`: what a loss to it is
    called, 2 for a card that kills, 1 for the board alone."""
    ks = paid_for(g, o, bodies, ks, who)
    tax = tax_at(g, who)
    if tax > 0:
        OPP.pod_spend(g, o, tax * len(ks), "tax")
        g.m["tax_kills_paid"] += 1
    big = PP.armed(g, o, bodies, ks)
    if more:
        big = pumped(big, more)
    big = TR.on_attack(g, o, big, ks)
    if CB.first(o):
        OPP.untap_bodies(o, len(bodies))               # the pieces' too, for now
    else:
        o.body_tapped += [False] * (len(bodies) - len(o.body_tapped))
    g.m["pod_combat_kill_attackers"] += len(ks)
    dead = set()
    if who == "you":
        at_you(g, o, big, ks, dead, route)
    else:
        loss = OPP._attack_rival(g, o, big, who, ks, dead)
        OPP._check_eliminations(g)
        g.m["pod_combat_kills_rival" if more else "rival_combat_kills"] += (
            not who.alive)
        if loss > 0:
            OPP.lost_life(g, [(who, loss)])
    o.body_tapped = o.body_tapped[:n]
    if any(k < n for k in dead) and not TR.save_in_combat(
            g, o, [big[k] for k in dead if k < n]):
        g.m["pod_attackers_killed"] += OPP.kill_pod_bodies(
            g, o, OPP.at_places(dead))
    lost = sum(k >= n for k in dead)
    hook = getattr(g, "on_pod_creature_deaths", None)
    if lost and hook is not None:
        hook(o, lost)


def at_you(g, o, bodies, ks, dead, route=2) -> None:
    """The attack that kills you, unless Teferi's Protection answers it or
    something prevents its damage."""
    g.m["kills_routed"] += 1
    if OPP.teferi_saves(g, o, lethal=True):
        for k in ks:                                   # it attacked for nothing
            o.body_tapped[k] = OPP.body_taps_to_attack(bodies[k])
        return
    life = g.your_life
    OPP._attack_you(g, o, bodies, ks, dead)
    g.m["kill_damage_taken"] += max(0.0, life - g.your_life)
    if PO.has(g) >= PO.LETHAL:                         # `life_check` saw it
        return
    if g.your_life <= 0:
        g.result = "loss"
        g.m["loss_route"] = route                      # a kill picked YOU
        g.your_life = 0.0
        return
    g.m["kills_survived"] += 1
    g.m["kills_survived_combat"] += 1
