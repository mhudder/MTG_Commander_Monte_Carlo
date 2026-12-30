"""THE POD TAKES CONTROL OF THINGS (queue item 62, §0z356).

A "steal" is an answer whose fate is "steal", or "borrow" for one that gives it
back at the end of the turn (Act of Treason): what it can hit, whose, and
whether you respond are the answers' own rules (`pod_decks.free_answer`). What
is taken changes controller and nothing else (110.2, 613.1b): it neither dies
nor enters, and it is still its owner's card, so it goes to its OWNER's
graveyard, hand or library when it leaves (108.3, 404.2), a commander to its
owner's command zone (903.9). It is summoning sick for the thief (302.6) but
for a borrowed one, which has haste and attacks this turn. When the thief
leaves the game its owner has it back, and when its owner does it goes too
(800.4a).

WHAT IS LEFT OUT, said out loud. Your permanent has in the thief's hands the
text the pod's census reads for its name (§0z363); one the census does not
have is its size and keywords, or nothing. The creature or Aura that does the stealing may
leave without the thing coming back.
"""
import copy

import edhmc.opponents as OPP
import edhmc.pod_colours as CO
import edhmc.pod_permanents as PP

FATES = ("steal", "borrow")
_ROWS = {}
AWAY = 100              # on the tax of a commander that is not there to cast


def _taken(base, owner, mine=None, cmdr=False, back=False, cast=False):
    """`base` (a `pod_decks.Card`) as a card under another player's control:
    `owner` its owner, None for you; `mine` your Permanent; `cast` when its
    controller cast it, and so never took it from anybody (800.4a)."""
    c = copy.copy(base)
    c.base, c.owner, c.mine = base, owner, mine
    c.cmdr, c.back, c.cast, c.taken = cmdr, back, cast, True
    return c


def _as_card(g, p):
    """Your permanent as a card of the pod's census, with the text the census
    has for its name (§0z363); one it does not have is its name and types."""
    from edhmc import pod_decks as PD
    if not _ROWS:
        _ROWS.update({c.name: c for c in PD.cards()
                      if c.kind in ("creature", "perm")})
    c = _ROWS.get(p.card.name)
    if c is not None:
        c = copy.copy(c)
        c.quality, c.guard = CO.of_yours(p.card), CO.guard_of_yours(p)
        return c
    c = PD.Card((p.card.name, "".join(
        k for k, word in (("C", "Creature"), ("A", "Artifact"),
                          ("E", "Enchantment"), ("P", "Planeswalker"))
        if word in p.card.types), p.card.mv, "yours", None, ()))
    c.quality, c.guard = CO.of_yours(p.card), CO.guard_of_yours(p)
    return c


def _arrive(g, o, body, haste) -> None:
    """A creature is now `o`'s. It did not enter: no trigger hears it."""
    from edhmc import pod_decks as PD
    bodies = OPP.pod_bodies(g, o)
    shift = PP.body_shift(g, o)
    if shift != OPP.NO_SHIFT:
        body = OPP._shift_body(o, body, shift)
    if body.toughness <= 0:                                # 704.5f
        PD.put(g, o, body.card, "graveyard")
        return
    bodies.append(body)
    o.creatures += 1.0
    if OPP.on_own_turn(g, o) and not haste and "haste" not in body.kw:
        o.sick.append(body)                                # 302.6


KEYWORDS = {"menace": "menace_of", "trample": "trample_of",      # by the
            "deathtouch": "deathtouch_of",       # name of its test in
            "first strike": "first_strike_of",   # `opponents`, which is
            "double strike": "double_strike_of",         # still loading here
            "indestructible": "is_hardy"}


def from_you(g, o, p, fate) -> bool:
    """`o` gains control of your permanent. Whether it left you."""
    if not any(p is q for q in g.board):
        return False
    creature = OPP.is_creature_now(g, p)
    card = _taken(_as_card(g, p), None, mine=p, cmdr=p.card is g.commander,
                  back=fate == "borrow")
    if creature:
        power, tough = g.power_of(p), g.toughness_of(p)
        flies = OPP.flying_of(g, p)
        body = OPP.PodBody(
            tough, p.card.mv, "B" in card.quality, power,
            power <= 1 and not flies, flies or OPP.reach_of(g, p), False,
            frozenset(k for k, has in KEYWORDS.items()
                      if getattr(OPP, has)(g, p)),
            not flies and OPP.reach_of(g, p), False, None, card)
    g.board.remove(p)
    if card.cmdr:                        # not in the command zone to be cast
        g.commander_cast = False
        g.commander_tax += AWAY
    g.m["stolen_from_you"] += 1
    if creature:
        _arrive(g, o, body, card.back)
    else:
        perm = PP.PodPerm(card.data if card.kind == "perm" and card.data
                          else (card.types, card.mv, "other", 0, 0, False))
        perm.card = card
        o.perms.append(perm)
    return True


def from_rival(g, o, r, thing, fate) -> bool:
    """`o` gains control of rival `r`'s body or permanent."""
    back = fate == "borrow"
    if isinstance(thing, OPP.PodBody):
        at = next((k for k, b in enumerate(OPP.pod_bodies(g, r))
                   if b is thing), None)
        if at is None:
            return False
        base = getattr(r, "pt_base", {}).pop(id(thing), None)
        body = OPP._body_leaves(r, at)
        body = base[1] if base is not None else body
        body = body._replace(cmdr=False, card=_hand_on(
            g, body.card, r, body.cmdr, back))
        if body.card is not None and body.card.cmdr \
                and body.card.owner is not None:
            body.card.owner.commander_away = True
        _arrive(g, o, body, back)
    else:
        if not any(p is thing for p in r.perms):
            return False
        r.perms.remove(thing)
        thing.on = None
        thing.card = _hand_on(g, thing.card, r, False, back)
        o.perms.append(thing)
    g.m["stolen_from_rival"] += 1
    return True


def _your_worth(g, o, thing) -> float:
    """What you would take of an opponent's: attackers first, then mana."""
    if isinstance(thing, OPP.PodBody):
        return thing.power + (1 if thing.reach and not thing.reach_only
                              else 0)
    return 1.5 * thing.a if thing.role == "mana" else 0.0


def your_copy(body):
    """A body of theirs as a card of yours: its size and its flying."""
    from edhmc.engine import Card
    return Card(name=f"Stolen {body.card.name if body.card else 'token'}",
                types=frozenset({"Creature"}), power=body.power,
                toughness=body.toughness, cost={"gen": int(body.mv)},
                flying=body.reach and not body.reach_only)


def to_you(g, o, thing=None) -> bool:
    """You gain control of the permanent `o` owns that is worth most to you
    (Expropriate's money vote, §0z372; not a target): a creature or a mana
    rock, else a land. It changes controller and nothing else: it does not
    enter, and it is summoning sick (302.6). In your hands it is its size,
    its flying or its mana; THE REST OF ITS TEXT IS LEFT OUT, and when it
    leaves you it is gone, not in `o`'s graveyard. `thing`: that body or
    permanent, chosen already (Kiora Bests the Sea God III, §0z389)."""
    from edhmc.engine import Card, Permanent
    from edhmc import pod_razing as PR
    mine = [x for x in [*OPP.pod_bodies(g, o), *o.perms]
            if x.card is None or not x.card.taken]             # "owned by"
    best = thing or max(mine, key=lambda x: _your_worth(g, o, x),
                        default=None)
    if best is None or thing is None and _your_worth(g, o, best) <= 0:
        if o.deck.lands <= 0:
            return False
        held = len(o.deck.graveyard)
        PR.lose(g, o)
        del o.deck.graveyard[held:]              # it is yours, not dead
        card = Card(name="Stolen land", types=frozenset({"Land"}),
                    is_land=True, produces=frozenset("C"))
    elif isinstance(best, OPP.PodBody):
        at = next(k for k, b in enumerate(OPP.pod_bodies(g, o)) if b is best)
        base = o.pt_base.pop(id(best), (best, best))[1]
        OPP._body_leaves(o, at)
        if best.cmdr:
            o.commander_away = True
        size = best if base.toughness <= 0 else base    # "*": what it counts
        card = your_copy(size)
    elif best.role != "mana":          # an engine of theirs: gone, no more
        return PP.leave(g, o, best, "exile")
    else:
        o.perms.remove(best)
        best.on = None
        card = Card(name=f"Stolen {best.card.name if best.card else 'rock'}",
                    types=frozenset({"Artifact"}),
                    mana_ability=(max(1, int(best.a)), frozenset("C")))
    g.board.append(Permanent(card=card, sick=True, is_token=True))
    g.m["you_stole"] += 1
    return True


def _hand_on(g, card, r, cmdr, back):
    """The card as it goes to the thief. One already stolen keeps its owner;
    a token has no card, only an owner to go back to."""
    if card is not None and card.taken:
        card = copy.copy(card)
        card.back = back
        return card
    if card is None:
        if not back:
            return None
        from edhmc import pod_decks as PD
        card = PD.Card(("Token", "C", 0, "token", None, ()))
    return _taken(card, r, cmdr=cmdr, back=back)


def home(g, card, zone) -> None:
    """A stolen card leaves the battlefield for `zone` of its owner's."""
    if card.owner is not None:
        r = card.owner
        if card.cmdr:
            r.commander_away = False                       # 903.9a-b
        elif card.kind != "token":
            where = {"hand": r.deck.hand, "library": r.deck.library,
                     "graveyard": r.deck.graveyard}.get(zone)
            if where is not None and r.alive:
                where.append(card.base)
        return
    p = card.mine
    if card.cmdr:
        g.commander_tax += 2 - AWAY
    elif p.is_token:
        return
    elif zone == "exile":
        pile = getattr(g, "exile", None)
        if isinstance(pile, list):
            pile.append(p.card)
    elif zone == "library":
        from edhmc.engine import crn_shuffle
        g.library.append(p.card)
        crn_shuffle(g, "pod_tuck", g.library)
    else:
        (g.hand if zone == "hand" else g.graveyard).append(p.card)


def give_back(g, card, body=None, perm=None) -> None:
    """Its owner controls it again, on the battlefield."""
    if card.owner is None:
        g.board.append(card.mine)
        if card.cmdr:
            g.commander_tax -= AWAY
            g.commander_cast = True
        g.m["stolen_returned"] += 1
        return
    r = card.owner
    if card.cmdr:
        r.commander_away = False
    if not r.alive:
        return
    own = None if card.kind == "token" else card.base
    if body is not None:
        _arrive(g, r, body._replace(card=own, cmdr=card.cmdr), False)
    else:
        perm.card = own
        r.perms.append(perm)


def _let_go(g, o, which, back) -> None:
    """`o` loses the stolen things `which(card)` names: to their owners'
    side of the battlefield (`back`), or out of the game."""
    bodies = o.bodies
    for b in [b for b in bodies if b.card is not None and b.card.taken
              and which(b.card)]:
        at = next(k for k, x in enumerate(bodies) if x is b)
        base = getattr(o, "pt_base", {}).pop(id(b), None)
        OPP._body_leaves(o, at)
        if back:
            give_back(g, b.card, body=base[1] if base is not None else b)
    for p in [p for p in o.perms if p.card is not None and p.card.taken
              and which(p.card)]:
        o.perms.remove(p)
        if back:
            give_back(g, p.card, perm=p)


def end_of_turn(g, o) -> None:
    """514.2: "until end of turn" ends."""
    _let_go(g, o, lambda c: c.back, True)


def left_the_game(g, o) -> None:
    """800.4a: what `o` stole goes back to its owners, and what it owned goes
    with it, whoever controls it. Called as it is eliminated, before its
    bodies are dropped."""
    from edhmc import pod_tricks as TR
    TR.phase_in(g, o)
    _let_go(g, o, lambda c: not c.cast, True)
    for r in g.opponents:
        if r is not o:
            _let_go(g, r, lambda c: c.owner is o, False)


def many(g, o, types, fate) -> None:
    """"Gain control of all": nothing is targeted. Until end of turn it is
    everyone's; for good it is one player's, you or a rival by your share of
    its attention (Hellkite Tyrant's "that player controls")."""
    from edhmc import pod_decks as PD
    a = ("one", fate, types, 1, 99, 0, 0)
    i = next(k for k, x in enumerate(g.opponents) if x is o)
    others = [r for r in OPP.living(g) if r is not o]
    everyone = fate == "borrow"
    at_you = PD.rolls(g, i)[3] < OPP.your_share(g, o, others) or not others
    if (everyone or at_you) and not OPP.phased_out(g):
        for p in [p for p in g.board if not p.card.is_land
                  and PD.hits_yours(g, p, a)]:
            from_you(g, o, p, fate)
    if everyone or not at_you:
        for r in others if everyone else [max(others, key=lambda r: sum(
                PD.hits_perm(p, a) for p in r.perms))]:
            for x in [b for b in OPP.pod_bodies(g, r)
                      if PD.hits_body(g, b, a)] + [
                    p for p in r.perms if PD.hits_perm(p, a)]:
                from_rival(g, o, r, x, fate)


def wanted(g, o, card) -> bool:
    """Is there something worth a stealing spell (`pod_answer_bar`)? One with
    no steal in it is not asked."""
    from edhmc import pod_decks as PD
    from edhmc import pod_statics as SX
    e = next((e for e in card.effects.get("cast", ()) if e[0] == "steal"),
             None)
    if e is None:
        return True
    a = ("one", "steal", e[1], 1, 99, 0, 0)
    return max(PD.best_of_yours(g, a), PD.best_of_rivals(
        g, o, a, card, SX.cost(o, card))[2]
               ) >= float(g.cfg.get("pod_answer_bar", 3.0))


def borrows(card) -> bool:
    """Does this spell take something for the turn? It is cast before
    combat."""
    return any(e[0] == "steal" and not e[2]
               for e in card.effects.get("cast", ()))
