"""WHAT YOUR CARDS PUT ON THE POD'S (§0z382, the owner, 2026-12-25): four cards
that were cast for nothing, each a rule on what an opponent may do. Texts
verified against Scryfall 2026-12-25.

  Trap the Trespassers   secret council: a stun counter a vote, and tapped
  Lignify                a 0/4 Treefolk with no abilities, while the Aura lasts
  Hall of Gemstone       a player's lands make one colour a turn, for everybody
  Angelic Arbiter        an opponent's turn is for attacking or for casting

Your own half of each is its engine's. What is left out is said under each.
"""
import copy
from collections import Counter

import edhmc.opponents as OPP
import edhmc.pod_colours as CO
import edhmc.pod_statics as SX


# --------------------------------------------------------------------------
# Trap the Trespassers (tivit)
# --------------------------------------------------------------------------
def awake(b_of, x) -> bool:
    """A creature a stun counter does something to now."""
    k = next((k for k, b in enumerate(b_of.bodies) if b is x), None)
    return k is not None and not (
        k < len(b_of.body_tapped) and b_of.body_tapped[k] >= OPP.STUNNED)


def trap_pick(g):
    """Your vote: the biggest attacker that is not stunned already."""
    return max(((o, b) for o in OPP.living(g) for b in OPP.pod_bodies(g, o)
                if not b.utility and awake(o, b)),
               key=lambda ob: (ob[1].power, ob[1].mv), default=None)


def trap(g) -> int:
    """"Secret council -- Each player secretly votes for a creature you don't
    control, then those votes are revealed. For each creature with one or more
    votes, put that many stun counters on it, then tap it." Nothing is
    targeted. Returns the counters."""
    from edhmc import voting as V
    pick = trap_pick(g)
    votes = V.tally(g, pick, creatures=True, must=True, ok=awake)
    V._vote_payoffs(g, g.voted_against)
    n = 0
    for o, b, k in votes:
        at = next((j for j, x in enumerate(o.bodies) if x is b), None)
        if at is not None and OPP.stun_body(g, o, at, k):
            n += k
    g.m["trespassers_stunned"] += n
    return n


# --------------------------------------------------------------------------
# Lignify (rendmaw)
# --------------------------------------------------------------------------
def lignify_target(g):
    """(opponent, body): a creature worth a card for its text first, then the
    one the table fears most. None when nothing can be targeted, and when
    nothing out is worth `lignify_min` on `spell_threat`'s scale."""
    from edhmc import voting as V
    best, key = None, None
    for o in OPP.living(g):
        for b in OPP.pod_bodies(g, o):
            if not OPP.aimable(g, b, "Lignify") or _aura(b) is not None:
                continue
            hot = OPP.W.hot(g, o, b)
            worth = V.body_worth(b)
            if worth < g.cfg.get("lignify_min", 0.0) and not hot:
                continue
            k = (hot, OPP.PD.engine_body(g, b), worth, b.power)
            if key is None or k > key:
                best, key = (o, b), k
    return best


def _aura(b):
    """The Lignify on this body, or None."""
    p = getattr(b.card, "mine", None)      # `pod_theft` fills it in
    return p if p is not None and p.card.name == "Lignify" else None


def lignify(g, aura) -> bool:
    """Your Lignify resolves: "Enchanted creature is a Treefolk with base
    power and toughness 0/4 and loses all abilities." False when it had no
    target left, or its ward was not paid: the Aura is not on the
    battlefield. The +1/+1 counters it had go with its size (a body is one
    number): a small ceiling."""
    from edhmc import pod_theft as TH
    pick = lignify_target(g)
    if pick is None or not OPP.pay_ward(g, pick[1]):
        return False
    o, b = pick
    k = next(k for k, x in enumerate(o.bodies) if x is b)
    base = o.pt_base.pop(id(b), (b, b))[1]
    was = base.card
    if was is not None and was.taken:
        card = copy.copy(was)
    else:
        card = TH._taken(was or OPP.PD.Card(("Token", "C", 0, "token", None,
                                             ())), o)
    card.name = f"Lignified {card.name}"        # no combo's piece (§0z374)
    card.effects, card.heard, card.statics = {}, {}, ()
    card.busy = card.tricky = False
    card.guard = card.hexed = frozenset()
    card.makes, card.kin, card.mine = 0, ("treefolk",), aura
    wood = OPP.PodBody(4, base.mv, base.black, 0, True, cmdr=base.cmdr,
                       card=card, kin=("treefolk",),
                       kw=base.kw & {OPP.VOW})
    card.body = wood
    aura.wood = (o, base, was)
    _put(g, o, k, wood)
    g.lignified.append(aura)
    g.m["lignified"] += 1
    return True


def _put(g, o, k, base) -> None:
    """Body `k` of `o` is `base`, under whatever shifts it (613.4)."""
    old = o.bodies[k]
    kws = SX.worn_by(o).get(id(old), ())
    shift = OPP.PP.body_shift(g, o)
    OPP.same_body(o, k, base if shift == OPP.NO_SHIFT and not kws
                  else OPP._shift_body(o, base, shift, kws))


def lignify_check(g) -> None:
    """The creature left: the Aura goes to your graveyard (704.5m). The Aura
    left: the creature is what it was. Asked at each player's upkeep and as
    your main phases begin, so either is up to a turn late."""
    from edhmc import pod_theft as TH
    for aura in list(g.lignified):
        on = next(((o, k, b) for o in g.opponents if o.alive
                   for k, b in enumerate(OPP.pod_bodies(g, o))
                   if _aura(b) is aura), None)
        out = any(p is aura for p in g.board)
        if on is not None and out:
            continue
        g.lignified.remove(aura)
        if on is None:
            if out:
                g.board.remove(aura)
                g.graveyard.append(aura.card)
            continue
        o, k, b = on
        owner, base, was = aura.wood
        o.pt_base.pop(id(b), None)
        if o is not owner:
            was = (was if was is not None and was.taken
                   else TH._taken(was, owner) if was is not None else None)
        _put(g, o, k, base._replace(card=was))
        g.m["lignify_undone"] += 1


# --------------------------------------------------------------------------
# Hall of Gemstone (azusa)
# --------------------------------------------------------------------------
HALL = "Hall of Gemstone"
LAND, OWN = 64, 7       # a pool's unit from a land carries what the land makes


def hall(g, chooser=None) -> None:
    """"At the beginning of each player's upkeep, that player chooses a color.
    Until end of turn, lands tapped for mana produce mana of the chosen color
    instead of any other color." Colourless mana stays colourless (the 2020
    ruling), and rocks, creatures and Treasures are no lands. `chooser`: whose
    upkeep it is, None yours -- you name green, your deck's only colour, so
    nothing of yours changes; an opponent names what lets it cast the most.
    A land it untaps in somebody else's turn is that turn's colour."""
    out = g.has(HALL)
    if not out and not g.hall_on:
        return
    g.hall_on = out
    colour = 0
    if out:
        colour = CO.LETTERS["G"] if chooser is None else _named(chooser)
        g.m["hall_upkeeps"] += 1
    for o in OPP.living(g):
        if o.deck.coloured:
            o.deck.pool = [_dyed(m, colour) for m in _landed(o)]


def _landed(o) -> list:
    """Its pool with the units its lands made marked. After its untap step no
    unit is: the lands' come first there (`pod_colours.untap`), and what is
    left later is matched to them."""
    pool = CO.sync(o)
    if any(m & LAND for m in pool):
        return pool
    lands = Counter(m or CO.COLOURLESS for m in o.deck.sources)
    out = []
    for m in pool:
        if lands[m] > 0:
            lands[m] -= 1
            m |= LAND | m << OWN
        out.append(m)
    return out


def _dyed(m, colour) -> int:
    if not m & LAND:
        return m
    own = m >> OWN
    now = colour if colour and own & CO.ANY else own
    return now | LAND | own << OWN


def _named(o) -> int:
    """The colour that casts the most of its hand, by worth."""
    if not o.deck.coloured:
        return CO.LETTERS["G"]
    pool = _landed(o)
    held = [c for c in o.deck.hand if c.needs]
    if o.commander is not None and o.commander.card is not None \
            and not o.commander_away:
        held.append(o.commander.card)

    def worth(colour):
        dyed = [_dyed(m, colour) for m in pool]
        return sum(OPP.PD.spell_threat(c) for c in held
                   if CO.fits(dyed, c.needs))
    return max(CO.LETTERS.values(), key=lambda c: (worth(c), -c))


# --------------------------------------------------------------------------
# Angelic Arbiter (shilgengar)
# --------------------------------------------------------------------------
def arbiter(g, o) -> None:
    """"Each opponent who cast a spell this turn can't attack with creatures.
    Each opponent who attacked with a creature this turn can't cast spells."
    One or the other, on its own turn, and it chooses as the turn begins:
    `o.yoke` is "attack" (no spell until the turn ends) or "cast" (no
    attack). It attacks when that kills somebody, else when what is ready to
    attack has more power than the mana it could spend on spells
    (`arbiter_attack_ratio`, 1). A creature it answers the Arbiter with that
    turn frees it (`arbiter_gone`)."""
    from edhmc import pod_kills as KL
    o.yoke = ""
    if not g.has("Angelic Arbiter"):
        return
    bodies = OPP.pod_bodies(g, o)
    ready = [bodies[k] for k in OPP.combat_bodies(bodies)
             if not (k < len(o.body_tapped)
                     and o.body_tapped[k] >= OPP.STUNNED)]
    held = [c for c in o.deck.hand if c.kind not in ("land", "counter")
            and CO.can_pay(o, c)]
    could = min(o.mana_left, sum(SX.cost(o, c) for c in held)
                + (OPP.commander_cost(g, o) or 0.0))
    kills = (OPP.TR.has(o, "pod_alpha_strikes") and bool(ready)
             and KL.lethal(g, o, KL.order_of(g, o)) is not None)
    strong = sum(b.power for b in ready) > could * g.cfg.get(
        "arbiter_attack_ratio", 1.0)
    o.yoke = "attack" if ready and (kills or strong) else "cast"
    g.m[f"arbiter_{o.yoke}"] += 1


def arbiter_gone(g, o, attacked=None) -> None:
    """It binds only while it is out, and an opponent that kept its spells to
    attack and then did not attack may cast them."""
    if o.yoke and (not g.has("Angelic Arbiter")
                   or o.yoke == "attack" and attacked is False):
        o.yoke = ""
