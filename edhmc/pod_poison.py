"""POISON (queue item 62, §0z367; CR 104.3d, 702.90, 702.164, 704.5c).

A player with ten poison counters loses. Until §0z367 infect was a word on a
card: Blightsteel Colossus, in 16 of the pod's 855 decks, hit you for eleven
damage out of forty.

  INFECT      its damage to a player is that many poison counters and no life
              (120.3b). To a WALKER it is damage.
  TOXIC N     N counters besides the damage, however much of it there is.
  READ        by everyone who weighs an attack: your blocks and a rival's
              (`opponents.plan_blocks`), the pod's kills (`kills`), the swing
              your pilot expects -- a counter is worth a share of the life left,
              as ten of them are all of it (`hurt`).
  PROLIFERATE gives each poisoned opponent another (701.27).

A FLOOR, said out loud: a creature that survives infect's damage does not keep
the -1/-1 counters, and one that is indestructible survives them.

`pod_poison` False: the pod before.
"""
import edhmc.opponents as OPP

LETHAL = 10


def on(g) -> bool:
    return bool(OPP.pod_knob(g.cfg, "pod_poison"))


def has(who) -> int:
    """`who`: a rival, or the game itself for you."""
    return getattr(who, "poison", 0)


def left(g, who):
    """How many counters from losing; None when poison is not played."""
    return max(1, LETHAL - has(who)) if on(g) else None


def venom(b) -> tuple:
    """(infect, toxic N) of a body: its keywords, or its token's (a Mite has
    toxic 1, a Phyrexian Insect infect)."""
    infect, toxic = "infect" in b.kw, 0
    for k in b.kw:
        if k.startswith("toxic "):
            toxic += int(k[6:])
    if b.card is None and "phyrexian" in b.kin:
        toxic += "mite" in b.kin
        infect = infect or "insect" in b.kin
    return infect, toxic


def poisons(atk) -> bool:
    return any(a.infect or a.toxic for a in atk)


def hurt(a, blks, life) -> float:
    """What gets through, in life: a poison counter is the share of `life` it
    is of the counters left."""
    dealt = OPP.got_through(a, blks)
    if dealt <= 0 or not (a.infect or a.toxic):
        return dealt
    each = max(life, 0.0) / a.left
    return (each * dealt if a.infect else dealt) + each * a.toxic


def dealt(atk, asg) -> tuple:
    """(the damage that is poison and not life, all the counters)."""
    infect = toxic = 0
    for a in atk:
        if a.infect or a.toxic:
            n = OPP.got_through(a, asg.get(a.k))
            if n > 0:
                infect += n * a.infect
                toxic += a.toxic
    return infect, infect + toxic


def kills(atk, asg, life) -> bool:
    """Is this attack, blocked so, the end of its defender?"""
    total = sum(OPP.got_through(a, asg.get(a.k)) for a in atk)
    if not poisons(atk):
        return total >= life - 1e-9
    infect, counters = dealt(atk, asg)
    return total - infect >= life - 1e-9 or counters >= atk[0].left


def could_kill(g, who, bodies, ks) -> bool:
    """A quick no before the blocks are planned."""
    return on(g) and sum(
        t + i * bodies[k].power * (1 + ("double strike" in bodies[k].kw))
        for k in ks for i, t in (venom(bodies[k]),)) >= LETHAL - has(who)


def give(g, who, n) -> None:
    n = int(n)
    if n <= 0 or not on(g):
        return
    who.poison = has(who) + n
    if who is g:
        g.m["you_poisoned"] += n
        OPP.life_check(g)
        return
    g.m["pod_rivals_poisoned"] += n
    if who.poison >= LETHAL:
        OPP._check_eliminations(g)


def resolve(g, o, e) -> None:
    _what, n, who = e
    rivals = [r for r in OPP.living(g) if r is not o]
    if who == "self":
        give(g, o, n)
    elif who in ("opponents", "players"):
        for r in rivals + [g] + ([o] if who == "players" else []):
            give(g, r, n)
    else:
        from edhmc import pod_decks as PD
        i = next(k for k, x in enumerate(g.opponents) if x is o)
        at_you = PD.rolls(g, i)[3] < OPP.your_share(g, o, rivals)
        if OPP.phased_out(g):
            at_you = False
        if not at_you and not rivals:
            return
        r = g if at_you else max(rivals, key=lambda x: (
            has(x), OPP.rival_threat(g, x)))
        give(g, r, n - has(r) if who == "nine" else n)


def proliferate(g, o) -> int:
    """`o` proliferates: each other player who is poisoned."""
    sick = [r for r in [g, *OPP.living(g)] if r is not o and has(r) > 0]
    for r in sick if on(g) else ():
        give(g, r, 1)
    return len(sick) if on(g) else 0
