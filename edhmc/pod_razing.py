"""LANDS DESTROYED, PERMANENTS SACRIFICED (queue item 62, §0z366; CR 701.8,
701.21, 702.86).

What an opponent's cards do to lands, yours and a rival's, and what they make a
player give up. Until §0z366 no answer of the pod's could choose a land --
Beast Within says "target permanent" -- an artifact land survived every
artifact sweeper, Armageddon was read as a wrath, and annihilator did nothing.

  ANSWERS     "L" in an answer's types is a land it may choose; what one is
              worth to them is `land_worth`, on `opponents.threat_of`'s scale,
              so a card worth casting at an engine is not spent on a Forest.
              A card that can hit nothing else is cast at the best land.
  STRIP       Strip Mine and its kin (`strip`): used on a land worth `WORTH_ONE`
              of its own.
  ARMAGEDDON  cast by the player whose creatures are ahead (`ahead`).
  TOLL        annihilator, "each opponent sacrifices a permanent": each its
              least (`you_give`, `rival_gives`).

A land a rival loses is a source fewer (`lose`): a land card of its battlefield
goes to its graveyard, where Splendid Reclamation finds it.

JUDGEMENTS, said out loud. A rival's utility lands have no text here, so all of
a rival's lands are worth the same. Annihilator resolves once the attack's
damage is dealt, not before blocks: a floor. LEFT OUT: what locks lands without
taking them (Winter Orb, Blood Moon, Back to Basics), and `LEFT_OUT` of
`tools.pod_deck_razing`.

`pod_destroys_lands` False: the pod before.
"""
import edhmc.opponents as OPP

LAND = "a land"                 # a rival's, as an answer's target
WORTH_ONE = 3.0                 # what a land must be worth for one of theirs
FEW = 3                         # lands a player with no more is choked at
THIRD = -3


def _pd():
    from edhmc import pod_decks as PD
    return PD


def on(g) -> bool:
    return bool(OPP.pod_knob(g.cfg, "pod_destroys_lands"))


# --------------------------------------------------------------------------
# What a land is worth
# --------------------------------------------------------------------------
def land_worth(g, p) -> float:
    """Your land, to an opponent with an answer: 1 for a basic, 1.5 for
    another, 3 for one that is worth two (a karoo, which put a land back in
    your hand), and 1.5 more while you have few."""
    from edhmc.decks import _evasion
    from edhmc.engine import BASIC_LANDS
    base = (1.0 if p.card.name in BASIC_LANDS
            else 3.0 if "karoo" in _evasion.LAND_RULES.get(p.card.name, ())
            else 1.5)
    return base + 1.5 * (your_lands(g) <= FEW)


def your_lands(g) -> int:
    return sum(p.card.is_land for p in g.board)


def rival_land_worth(o) -> float:
    n = o.deck.lands if o.deck is not None else 0
    return 0.0 if n < 1 else 1.5 + 1.5 * (n <= FEW)


def letters(p) -> str:
    """What may choose your land: "destroy target artifact" an artifact land."""
    return "L" + "".join(k for k, t in (("A", "Artifact"), ("E", "Enchantment"))
                         if t in p.card.types)


def chosen(g, p, a) -> bool:
    """Can the answer `a` choose your land `p`, no creature?"""
    return on(g) and bool(set(letters(p)) & set(a[2])) and a[5] <= 0


# --------------------------------------------------------------------------
# A rival's lands
# --------------------------------------------------------------------------
def lose(g, o, n=1, back=False) -> int:
    """`n` of opponent `o`'s lands are gone, the least useful colour first;
    `back`: it finds a basic for each, tapped. How many went."""
    d = o.deck
    if d is None:
        o.lands_lost += n
        return n
    n = min(int(n), d.lands)
    for _ in range(n):
        d.lands -= 1
        if d.fields:
            many = {m: d.sources.count(m) for m in d.sources}
            at = max(range(len(d.fields)), key=lambda k: many.get(
                d.fields[k].makes, 0))
            card = d.fields.pop(at)
            if card.makes in d.sources:
                d.sources.remove(card.makes)
            d.graveyard.append(card)
    if n and o.mana_rows:
        o.mana_rows[-1] = o.mana_rows[-1]._replace(lands=float(d.lands))
    g.m["pod_lands_lost"] += n
    if back and n:
        _pd().fetch_lands(g, o, n)
    return n


def one_lost(g, o) -> None:
    """A land of `o`'s is gone, whatever kind of opponent it is."""
    if o.deck is not None and on(g):
        lose(g, o)
    else:
        o.lands_lost += 1


def gone(o, card) -> None:
    """`o` sacrifices this land of its battlefield."""
    d = o.deck
    d.lands -= 1
    d.fields.remove(card)
    if card.makes in d.sources:
        d.sources.remove(card.makes)
    d.graveyard.append(card)


# --------------------------------------------------------------------------
# Strip Mine
# --------------------------------------------------------------------------
def strip(g, i) -> None:
    """Main phase 1: a land that destroys a land, on one worth its own."""
    o = g.opponents[i]
    if not on(g) or o.deck is None:
        return
    PD = _pd()
    for card in [c for c in o.deck.fields if "strip" in c.effects]:
        if OPP.game_over(g) or not o.alive:
            return
        mana, nonbasic, back = card.effects["strip"][0]
        if mana + 1 > o.mana_left:                     # its own mana with it
            continue
        others = [x for x in g.opponents if x is not o and x.alive]
        mine = max((land_worth(g, p) for p in OPP._spot_targets(g, "L")
                    if p.card.is_land and not (nonbasic and basic(p))),
                   default=0.0)
        rival = max(others, key=rival_land_worth, default=None)
        theirs = rival_land_worth(rival) if rival is not None else 0.0
        r = PD.rolls(g, i)
        at_you = r[3] < OPP.your_share(g, o, others)
        if (mine if at_you else theirs) < WORTH_ONE:
            at_you = not at_you
        if (mine if at_you else theirs) < WORTH_ONE:
            continue
        o.mana_left -= mana + 1
        gone(o, card)
        g.m["pod_strips"] += 1
        if not at_you:
            lose(g, rival, back=back)
            continue
        have = your_lands(g)
        OPP._spot_at_you(g, r, opp=o, source=card, answer=(
            ("one", "destroy", "L*" if nonbasic else "L", 1, 99, 0, 0),
            "ability"))
        if back and your_lands(g) < have:
            OPP.GF.your_basic(g)


def basic(p) -> bool:
    from edhmc.engine import BASIC_LANDS
    return p.card.name in BASIC_LANDS


# --------------------------------------------------------------------------
# Armageddon
# --------------------------------------------------------------------------
def ahead(g, o) -> bool:
    """Is this the player who wins with no lands on the table? Its creatures
    have the most power, by half as much again."""
    own = sum(b.power for b in OPP.pod_bodies(g, o))
    most = max([sum(g.power_of(p) for p in g.board
                    if OPP.is_creature_now(g, p))]
               + [sum(b.power for b in OPP.pod_bodies(g, r))
                  for r in OPP.living(g) if r is not o])
    return own >= max(4.0, 1.5 * most)


# --------------------------------------------------------------------------
# Sacrifices
# --------------------------------------------------------------------------
def resolve(g, o, e, card) -> None:
    what, n, who = e
    if who == "defender":
        for at in {id(x): x for x in o.deck.against.get(
                id(card), ())}.values():
            you_give(g, n) if at is g else rival_gives(g, at, n)
        return
    for r in OPP.living(g):
        if r is not o or who == "players":
            if what == "toll":
                rival_gives(g, r, n)
            else:
                lose(g, r, r.deck.lands // 3 if n == THIRD else n)
    if what == "toll":
        you_give(g, n)
    else:
        n = your_lands(g) // 3 if n == THIRD else n
        lands = sorted((p for p in g.board if p.card.is_land),
                       key=lambda p: land_worth(g, p))
        with OPP.simultaneous(g):
            for p in lands[:n]:
                give(g, p)


def give(g, p) -> None:
    if OPP.destroy(g, p, destroys=False):
        g.m["you_sacrificed_to_pod"] += 1


def price(g, p) -> float:
    """What losing this permanent of yours costs you."""
    if p.is_token:
        return OPP.threat_of(g, p)
    if p.card.is_land:
        n = your_lands(g)
        return land_worth(g, p) / 10 + (0.6 if n > 7 else 2.0 if n > 5 else 5.0)
    return 1.0 + OPP.threat_of(g, p) + 3.0 * (p.card is g.commander)


def you_give(g, n) -> None:
    """You sacrifice `n` permanents of your choice (701.21a): a Treasure or a
    Clue kept as a count, then whatever costs you least."""
    if OPP.phased_out(g):
        return
    for _ in range(int(n)):
        counted = getattr(g, "tokens", None)
        if isinstance(counted, dict) and any(counted.values()):     # tivit
            import sys
            sys.modules[type(g).__module__].sacrifice_tokens(g, next(
                k for k in ("Food", "Clue", "Treasure") if counted.get(k)), 1)
            g.m["you_sacrificed_to_pod"] += 1
            continue
        for at in ("clues", "blood", "treasures"):
            if type(getattr(g, at, None)) is int and getattr(g, at) > 0:
                setattr(g, at, getattr(g, at) - 1)
                g.m["you_sacrificed_to_pod"] += 1
                break
        else:
            if not g.board:
                return
            give(g, min(g.board, key=lambda p: price(g, p)))
        if OPP.game_over(g):
            return


def rival_gives(g, o, n) -> None:
    """A rival's choice: a permanent that does nothing for it, a Treasure, a
    small creature, a land it can spare, then the smallest it has."""
    from edhmc import pod_permanents as PP
    for _ in range(int(n)):
        if not o.alive or OPP.game_over(g):
            return
        g.m["pod_perms_sacrificed"] += 1
        spare = PP.spare_permanent(g, o)
        small = min((b.power for b in OPP.pod_bodies(g, o)), default=99)
        if spare is not None:
            PP.leave(g, o, spare, "dies")
        elif o.treasures >= 1:
            o.treasures -= 1
        elif small <= 1 or not o.deck or o.deck.lands <= 4:
            if not PP.sacrifice_body(g, o) and not (o.deck and lose(g, o)):
                return
        else:
            lose(g, o)
