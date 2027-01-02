"""WHAT THE POD'S CARDS GIVE (queue item 62, §0z368).

Beast Within leaves a Beast behind. The pod's removal and counterspells hold 2.8
cards a deck that give their victim something -- Swords to Plowshares life, Path
to Exile a land, An Offer You Can't Refuse two Treasures -- and until §0z368 the
victim, you or a rival, got nothing: `give`.

  CHANNEL     Boseiju and Otawara from its hand (`channel`), once it has the
              lands it wants: an ability, so no counterspell stops it.
  A GIFTED TURN  Perch Protection phases your permanents out only if an opponent
              is promised an extra turn (`gifted_turn`, 702.174); the pilot
              promises it to whoever threatens least.

A judgement: "at the beginning of the next turn's upkeep" (Arcane Denial) is now.
`pod_gives` False: the pod before. A gifted turn is a rules correction, no knob.
"""
import edhmc.opponents as OPP

POWER = -7
ENOUGH_LANDS = 5
TREASURE = "Treasure token"


def _pd():
    return OPP.PD


def on(g) -> bool:
    return bool(OPP.pod_knob(g.cfg, "pod_gives"))


def power_of(g, thing) -> float:
    if isinstance(thing, OPP.PodBody):
        return thing.power
    if hasattr(thing, "counters") and OPP.is_creature_now(g, thing):
        return g.power_of(thing)
    return 0


def give(g, who, card, power=0, n=1) -> None:
    """`card`'s gifts to `who`, a rival or the game itself for you: the player
    whose permanent or spell it took, `n` times."""
    gifts = card.effects.get("gift", ()) if card is not None else ()
    if not gifts or not on(g) or OPP.game_over(g):
        return
    for e in gifts:
        what, k = e[0], e[1] * n
        if e[1] == POWER:
            k = max(0, power)
        if who is g:
            g.m["pod_gifts_to_you"] += 1
            to_you(g, what, k, e)
        elif who.alive:
            g.m["pod_gifts_to_rivals"] += 1
            to_rival(g, who, what, k, e)


_LIFE = {}


def life_for(g, name, thing=None) -> float:
    """The life your card `name` gives whoever controlled what it took: "Its
    controller gains life equal to its power" (Swords to Plowshares, §0z382),
    by the pod census's own reading of the same card."""
    if not _LIFE:
        _LIFE.update({c.name: e[1] for c in _pd().cards()
                      for e in c.effects.get("gift", ()) if e[0] == "life"})
    n = _LIFE.get(name, 0)
    return float(max(0, power_of(g, thing)) if n == POWER else n)


def to_rival(g, o, what, n, e) -> None:
    PD = _pd()
    if what == "token":
        OPP.pod_token(g, o, "Token", e[2], e[3], e[4], n, kin=e[5])
    elif what == "treasure":
        PD.treasure(g, o, n)
    elif what == "land":
        PD.fetch_lands(g, o, n)
    elif what == "life":
        OPP.pod_gain_life(g, o, n, "text_life")
    else:
        PD.draw(g, o, n)


def to_you(g, what, n, e) -> None:
    if what == "token":
        your_token(g, n, e[2], e[3], (e[5] or ("gift",))[0].title(), e[4])
    elif what == "treasure":
        your_treasure(g, n)
    elif what == "land":
        your_basic(g)
    elif what == "life":
        OPP._your_lifelink(g, n)
    else:
        g.draw(min(n, len(g.library)))             # "may draw"


def your_treasure(g, n) -> None:
    """By your engine's own count of them; an engine that keeps none gets the
    tokens themselves, and `treasures_spent` takes those it tapped."""
    import sys
    from edhmc.engine import Card, Permanent
    make = getattr(g, "make_treasures", None)
    if make is not None:
        make(n)
    elif isinstance(getattr(g, "tokens", None), dict):              # tivit
        sys.modules[type(g).__module__].make_token(g, "Treasure", n)
    elif hasattr(g, "treasures"):
        g.count_treasures(n)
    else:
        g.board.extend(Permanent(card=Card(
            name=TREASURE, types=frozenset({"Artifact"}),
            mana_ability=(1, frozenset("WUBRG"))), is_token=True)
            for _ in range(n))


def treasures_spent(g) -> None:
    """Your untap step: a Treasure tapped for its mana was sacrificed for it."""
    for p in [p for p in g.board if p.tapped and p.is_token
              and p.card.name == TREASURE]:
        g.board.remove(p)


def your_token(g, n, p, t, kind, fly=False) -> None:
    """A token under your control, by whichever maker your engine has, so its
    own triggers hear it."""
    import sys
    from edhmc.engine import Card, Permanent, _replace
    old = {id(x) for x in g.board}
    shared = getattr(sys.modules[type(g).__module__], "make_tokens", None)
    of_card = getattr(g, "create_tokens", None) or getattr(g, "tokens", None)
    if shared is not None:
        shared(g, n, p, t, kind)
    elif hasattr(g, "make_creature_token"):                       # shilgengar
        for _ in range(n):
            g.make_creature_token(Card(
                name=f"{kind} token", types=frozenset({"Creature"}), power=p,
                toughness=t))
    elif callable(of_card):
        of_card(Card(name=f"{kind} token", types=frozenset({"Creature"}),
                     power=p, toughness=t, flying=fly), n)
    elif "make_tokens" in vars(type(g)):
        g.make_tokens(n, p, t, kind)
    else:
        for _ in range(n):
            g.board.append(Permanent(card=Card(
                name=f"{kind} token", types=frozenset({"Creature"}), power=p,
                toughness=t), sick=True, is_token=True))
    if fly:
        # A card of its own: writing on the token's Card wrote on the one every
        # token of that kind shares, in this game and every later one (§0z399).
        for x in list(g.board):
            if (id(x) not in old and x.is_token and not x.card.flying
                    and x.card.name.startswith(kind)):
                g.board.recard(x, _replace(x.card, flying=True))


def your_basic(g) -> None:
    """"Its controller may search for a basic land": found, tapped, and your
    landfall hears it (`on_land_given`)."""
    from edhmc.engine import fetch_basics
    if fetch_basics(g, 1):
        hook = getattr(g, "on_land_given", None)
        if hook is not None:
            hook(g.board[-1])


# --------------------------------------------------------------------------
# From its hand
# --------------------------------------------------------------------------
def channel(g, i) -> None:
    """Main phase 1, before its land drop: a land in its hand discarded for
    what it does, when its other lands are enough and it is worth it."""
    PD, o = _pd(), g.opponents[i]
    if not on(g) or o.deck.lands < ENOUGH_LANDS:
        return
    for card in [c for c in o.deck.hand if "channel" in c.effects]:
        e = card.effects["channel"][0]
        if e[1] > o.mana_left or OPP.game_over(g) or not o.alive \
                or not any(c is card for c in o.deck.hand):
            continue
        what = (e[0],) + tuple(e[2:])
        if what[0] == "answer" and max(
                PD.best_of_yours(g, what[1:], card),
                PD.best_of_rivals(g, o, what[1:], card, e[1])[2]) < float(
                    g.cfg.get("pod_answer_bar", 3.0)):
            continue
        o.mana_left -= e[1]
        PD.drop(o.deck.hand, card)
        o.deck.graveyard.append(card)
        g.m["pod_channelled"] += 1
        PD.resolve(g, o, what, 0, card)


# --------------------------------------------------------------------------
# Perch Protection
# --------------------------------------------------------------------------
def gifted_turn(g, card) -> None:
    """Your Perch Protection answered something: the turn it promised."""
    if card.name != "Perch Protection":
        return
    alive = [k for k, o in enumerate(g.opponents) if o.alive]
    if alive:
        # "all permanents you control phase out, and until your next turn,
        # your life total can't change and you gain protection from everything"
        OPP.start_teferi(g)                                 # §0z400
        g.turns_owed += (min(alive, key=lambda k: OPP.rival_threat(
            g, g.opponents[k])),)
        g.m["turns_gifted"] += 1
