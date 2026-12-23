"""THE POD'S CARDS THAT WORK FOR A MOMENT (queue item 62, §0z363).

What `tools.pod_deck_tricks` reads and nothing here used until §0z363: the
cards an opponent casts in answer, for mana, or to win a combat.

  MANA        rituals and what untaps its lands (`resolve`'s "mana", "untap",
              "later"); a ritual is cast only to reach a card it could not
              cast this turn (`boost`), its fodder fed to an altar with it
  FREE        "If you control a commander, you may cast this spell without
              paying its mana cost" is `pod_statics.free`; a Force of Will is
              paid for with a card of the hand (`pitch`) when what it stops is
              worth `PITCH_FOR`
  PROTECTION  its answer to your removal and sweepers, and to a rival's
              (`save`): indestructible against what destroys, hexproof and new
              targets against what targets, phasing out against everything
  SHIELDS     Teferi's Protection, also cast as an attack would kill it
              (`last_stand`): no life change and nothing on its battlefield
              until its next turn; The One Ring: nobody attacks it
  PUMPS       "until end of turn", on `Deck.pumps`, which `pod_statics.rules`
              reads; those of an attack trigger as it attacks (`on_attack`)
  OUTLETS     a creature about to be lost is sacrificed first (`cash_in`), and
              an outlet with a drain on every death kills with it (`feast`)

`pod_kills.overrun` casts what makes an attack kill. An EXTRA TURN is
`Deck.extra`, taken by `opponents.seat_turns`.

JUDGEMENTS, said out loud. A protection spell is cast for what is worth
`counter_threshold` (4 of 9), the bar its counterspells use. Anger of the
Gods' kind of answer to a pump is not looked for. Rituals chain only toward
one card. NOT MODELLED: a protection spell cast to win a combat or to stop a
counterspell; an outlet that costs mana used in answer; Greater Good's
discard is, a sacrificed creature's size otherwise is not.
"""
import edhmc.opponents as OPP
import edhmc.pod_colours as CO
import edhmc.pod_combats as CB
import edhmc.pod_razing as RZ
import edhmc.pod_poison as PO
import edhmc.pod_events as EV
import edhmc.pod_statics as SX

WORDS = {"mana": "pod_mana_text", "untap": "pod_mana_text",
         "later": "pod_mana_text", "pump": "pod_overruns",
         "again": "pod_extra_turns", "shield": "pod_protects",
         "none": "pod_sac_outlets", "proliferate": "pod_more_statics",
         "copy": "pod_copies", "twin": "pod_copies", "copythat": "pod_copies",
         "copythis": "pod_copies", "doubletokens": "pod_copies",
         "blink": "pod_copies", "raise": "pod_copies",
         "exchange": "pod_copies", "landsback": "pod_copies",
         "combat": "pod_extra_combats", "toll": "pod_destroys_lands",
         "raze": "pod_destroys_lands", "poison": "pod_poison"}
PITCH_FOR = 6.0         # what a spell must be worth to cost a card besides
WORTH_A_RITUAL = 2      # mana value more than it could cast without
FODDER = 1              # power at most of a token it feeds to an altar
PAYS = frozenset({"treasure", "draw", "drain", "ping", "answer", "token",
                  "life", "recur", "tutor", "ramp"})


def knobs(cfg) -> frozenset:
    """Which of them are on, as `Deck.tricks` keeps them."""
    knob = OPP.pod_knob
    return frozenset(k for k, yes in (
        ("pod_mana_text", knob(cfg, "pod_mana_text")),
        ("pod_free_spells", knob(cfg, "pod_free_spells")),
        ("pod_protects", knob(cfg, "pod_protects")),
        ("pod_overruns", knob(cfg, "pod_overruns")),
        ("pod_alpha_strikes", knob(cfg, "pod_alpha_strikes")),
        ("pod_extra_turns", knob(cfg, "pod_extra_turns")),
        ("pod_sac_outlets", knob(cfg, "pod_sac_outlets")),
        ("pod_copies", knob(cfg, "pod_copies")),
        ("pod_extra_combats", knob(cfg, "pod_extra_combats")),
        ("pod_destroys_lands", knob(cfg, "pod_destroys_lands")),
        ("pod_poison", knob(cfg, "pod_poison")),
        ("pod_more_statics", knob(cfg, "pod_more_statics"))) if yes)


def has(o, knob) -> bool:
    return o.deck is not None and knob in o.deck.tricks


def _pd():
    from edhmc import pod_decks as PD
    return PD


def cards_of(g, o) -> list:
    """The cards of its creatures and permanents whose text is on."""
    PD, out = _pd(), []
    if PD.text_on(g, "creature"):
        out += [b.card for b in OPP.pod_bodies(g, o) if b.card is not None]
    if PD.text_on(g, "perm"):
        out += [p.card for p in o.perms if p.card is not None]
    return out


def size(o, n, card=None, x=0, fight=()) -> int:
    """A number of a card's text: itself, X (-1), or what it counts."""
    if isinstance(n, tuple):
        return SX.count(o, n[1], n[2], card, fight) * n[3]
    return x if n == -1 else n


# --------------------------------------------------------------------------
# Mana
# --------------------------------------------------------------------------
def add_mana(g, o, card, n) -> None:
    n = size(o, n, card)
    if n > 0:
        o.mana_left += n
        CO.add(o, (card.colours if card is not None else 0) or CO.ANY, n)
        g.m["pod_ritual_mana"] += n


def untap(g, o, n, what) -> None:
    """Untap `n` lands or rocks: as many as it has tapped, at most."""
    d = o.deck
    most = d.lands if what == "lands" else sum(
        p.a for p in o.perms if p.role == "mana")
    n = int(min(n, most, max(0.0, d.made - o.mana_left)))
    if n > 0:
        o.mana_left += n
        CO.sync(o) if d.coloured else None
        g.m["pod_untapped_mana"] += n


def is_ritual(o, card) -> bool:
    """A spell that is mana and nothing else."""
    todo = card.effects.get("cast")
    return (card.kind == "spell" and bool(todo) and has(o, "pod_mana_text")
            and all(e[0] in ("mana", "untap") for e in todo))


def mana_abilities(g, o) -> None:
    """Main phase 1: abilities that make more mana than they cost, once a
    turn."""
    if not has(o, "pod_mana_text"):
        return
    for c in cards_of(g, o):
        for e in c.effects.get("act", ()):
            if e[0] == "mana":
                n = size(o, e[2], c) - e[1]
                if n > 0 and e[1] <= o.mana_left:
                    add_mana(g, o, c, n)


def boost(g, o, keep) -> bool:
    """Rituals, and tokens for an altar, when they reach a card worth
    `WORTH_A_RITUAL` more mana than the dearest it can cast without them.
    Whether anything was done."""
    PD, d = _pd(), o.deck
    if not has(o, "pod_mana_text") or OPP.game_over(g):
        return False
    have = o.mana_left - keep
    rites = [(c, sum(size(o, e[1], c) for e in c.effects["cast"]
                     if e[0] == "mana"))
             for c in d.hand if is_ritual(o, c) and not PD.reserved(o, c)]
    altar = next(((c, e) for c, e in outlets(g, o) if e[0] == "mana"), None) \
        if has(o, "pod_sac_outlets") else None
    food = [b for b in OPP.pod_bodies(g, o) if b.card is None
            and b.power <= FODDER] if altar else []
    if not rites and not food:
        return False
    now = max((c.mv for c in PD.options(g, o, have)), default=0)
    rites.sort(key=lambda t: SX.cost(o, t[0]) - t[1])
    most = have
    chain = []
    for c, n in rites:
        cost = SX.cost(o, c)
        if cost <= most and n > cost and CO.can_pay(o, c, most):
            chain.append((c, n))
            most += n - cost
    each = altar[1][4] if altar else 0
    top = most + each * len(food)
    pool = (list(CO.sync(o)) + [c.colours or CO.ANY for c, n in chain
                                for _ in range(n)]
            + [CO.ANY] * (each * len(food))) if d.coloured else None
    wants = [(SX.cost(o, c), c.mv, c) for c in d.hand
             if c.kind in ("creature", "perm", "spell")
             and not PD.reserved(o, c) and not is_ritual(o, c)
             and worth_casting(g, o, c)]
    price = commander_price(g, o)
    if price is not None:
        wants.append((price, o.commander.mv + 1, o.commander.card))
    wants = [w for w in wants if have < w[0] <= top
             and w[1] >= now + WORTH_A_RITUAL
             and (pool is None or CO.fits(pool, w[2].needs))]
    if not wants:
        return False
    need = max(wants, key=lambda w: w[1])[0]
    done = False
    for c, _n in chain:
        if o.mana_left - keep >= need:
            break
        PD.cast(g, o, c)
        g.m["pod_rituals"] += 1
        done = True
        if OPP.game_over(g) or not o.alive:
            return False
    for b in food:
        if o.mana_left - keep >= need or OPP.game_over(g):
            break
        sacrifice(g, o, b, *altar)
        done = True
    return done


def commander_price(g, o):
    """What its commander costs, whatever it has; None while it is out."""
    pool, left = list(o.deck.pool), o.mana_left
    o.mana_left = 99.0
    try:
        return OPP.commander_cost(g, o)
    finally:
        o.mana_left, o.deck.pool = left, pool


# --------------------------------------------------------------------------
# What a card is held for
# --------------------------------------------------------------------------
def another_turn(o, card) -> bool:
    """An extra turn is worth a card and its mana by itself."""
    return has(o, "pod_extra_turns") and any(
        e[0] == "again" for e in card.effects.get("cast", ()))


def held_for(g, o) -> list:
    """What it keeps mana up for beside a counterspell: a card that saves its
    whole board, once the board is worth one."""
    if not has(o, "pod_protects"):
        return []
    costs = [SX.cost(o, c) for c in o.deck.hand if c.kind == "protect"
             and c.data[0] in ("all", "creatures")
             and set(c.data[1]) & {"phase", "indestructible"}]
    costs = [n for n in costs if n > 0]
    return costs if costs and OPP.ST.board_stake(g, o) >= g.cfg.get(
        "counter_threshold", 4.0) else []


def worth_casting(g, o, card) -> bool:
    """Is this a card it casts for its own sake, now?"""
    from edhmc import pod_copies as CP
    if card.kind == "creature":
        for e in card.effects.get("etb", ()):
            if e[0] == "pump" and has(o, "pod_overruns") and e[4] != "self" \
                    and (isinstance(e[1], tuple) or e[1] >= 2):
                return False                       # held for the kill
            if e[0] == "copy" and has(o, "pod_copies"):
                return CP.model(g, o, e) is not None
        return True
    if card.kind != "spell":
        return True
    todo = [e for e in card.effects.get("cast", ())
            if e[0] not in WORDS or has(o, WORDS[e[0]])]
    if not todo:
        return True                                # a blank, cast as one
    return any(e[0] not in ("mana", "untap", "pump")
               and CP.useful(g, o, e, card) for e in todo)


# --------------------------------------------------------------------------
# A card instead of mana
# --------------------------------------------------------------------------
def pitch(g, o, card):
    """The cards it would exile to cast `card`, or None: the colour asked for,
    the ones it misses least."""
    PD = _pd()
    e = next((e for e in card.statics if e[0] == "free"
              and e[1] != "commander"), None)
    if e is None or not has(o, "pod_free_spells") or o.life <= e[3] + 5 or (
            e[1] == "notmine" and OPP.on_own_turn(g, o)):
        return None
    able = sorted((c for c in o.deck.hand if c is not card and c.kind != "land"
                   and c.colours & e[2] and not PD.reserved(o, c)),
                  key=lambda c: (c.kind in ("answer", "counter"), c.mv))
    return able[:e[4]] if len(able) >= e[4] else None


def pay_pitch(g, o, card, gone) -> None:
    PD = _pd()
    for c in gone:
        PD.drop(o.deck.hand, c)
    o.life -= next(e[3] for e in card.statics if e[0] == "free")
    g.m["pod_pitched"] += 1


# --------------------------------------------------------------------------
# Protection
# --------------------------------------------------------------------------
def stake_of(x) -> float:
    """What a body or permanent of its is worth to it, out of 9."""
    PD = _pd()
    if isinstance(x, OPP.PodBody):
        out = PD.spell_threat(x.card) if x.card is not None \
            and x.card.kind != "token" else x.power * 0.8
        return min(PD.TOP_THREAT, max(out, x.power * 0.8) + 2.0 * x.cmdr)
    return PD.spell_threat(x.card) if x.card is not None else x.mv * 0.5


def works(card, fate, targeted, creature, many) -> bool:
    """Would this protection spell save what is about to go by `fate`?"""
    scope, ways = card.data
    if many and scope == "one" or not creature and scope == "creatures":
        return False
    return ("phase" in ways or fate == "destroy" and "indestructible" in ways
            or targeted and bool({"hexproof", "redirect"} & set(ways)))


def save(g, o, stake, fate, targeted=True, creature=True, many=False,
         by=None):
    """`o` answers a removal or a sweeper with a protection spell: the scope
    of what it saved, or None. `by` the opponent whose spell it is, None for
    yours."""
    PD = _pd()
    if (not has(o, "pod_protects") or not o.alive or OPP.game_over(g)
            or stake < g.cfg.get("counter_threshold", 4.0)
            or SX.quiet(g, but=o)):
        return None
    held = [c for c in o.deck.hand if c.kind == "protect"
            and not PD.reserved(o, c)
            and works(c, fate, targeted, creature, many) and CO.can_pay(o, c)]
    if not held:
        return None
    card = min(held, key=lambda c: ("life" in c.data[1], SX.cost(o, c), c.mv))
    PD.spend_answer(g, o, card, SX.cost(o, card), "protect")
    g.m["pod_protects"] += 1
    if by is None:
        if not OPP.ST.counter_stands(g, o, card, stake):
            return None                            # you answered it
    elif OPP.ST.rivals_stop(g, o, card.name,
                            lambda r: stake if r is by else 0.0):
        return None
    if "phase" in card.data[1] and card.data[0] == "all":
        phase_out(g, o)
    if "life" in card.data[1]:
        o.shield = "life"
    for e in card.effects.get("cast", ()):
        if e[0] != "pump":
            PD.resolve(g, o, e, 0, card)
    return card.data[0]


def save_in_combat(g, o, dying, by=None) -> bool:
    """Combat is about to kill these bodies of `o`'s: a protection spell that
    makes them indestructible or phases them out (§0z368, 510.2). Cast once
    blocks are known, so it saves them and changes no damage dealt."""
    if not dying or not OPP.pod_knob(g.cfg, "pod_saves_in_combat") \
            or o.deck is None:
        return False
    if save(g, o, max(map(stake_of, dying)), "destroy", targeted=False,
            many=len(dying) > 1, by=by) is None:
        return False
    g.m["pod_saved_in_combat"] += 1
    return True


def brace(g, card) -> None:
    """Your sweeper is on the stack: each opponent's answer to it, kept on
    `Opponent.braced` for the parts of it that ask (`braced`)."""
    for o in g.opponents:
        o.braced = None
        if not has(o, "pod_protects") or not o.alive:
            continue
        fate = ("exile" if card is not None and OPP.wipe_exiles(g, card)
                else "destroy" if card is not None
                and OPP.wipe_destroys(card) else "dies")
        saved = save(g, o, OPP.ST.board_stake(g, o), fate, targeted=False,
                     many=True)
        if saved is None:
            cash_in(g, o, OPP.pod_bodies(g, o), fate)
        o.braced = (card, saved)


def braced(o, card, creature=True) -> bool:
    kept = getattr(o, "braced", None)
    return (kept is not None and kept[0] is card
            and kept[1] in (("all", "creatures") if creature else ("all",)))


def spared(g, o, thing, fate, targeted=True, by=None) -> bool:
    """One body or permanent of `o`'s is about to go by `fate`: it is saved,
    or sacrificed first, and the spell finds nothing (608.2b)."""
    if o.deck is None:
        return False
    body = isinstance(thing, OPP.PodBody)
    if save(g, o, stake_of(thing), fate, targeted, body, by=by):
        g.m["pod_saved"] += 1
        return True
    return body and cash_in(g, o, [thing], fate) > 0


def piece_spared(g, o, k, fate, targeted) -> bool:
    """The same for piece `k` of its route."""
    p = o.pieces[k]
    if o.deck is None or not save(g, o, _pd().piece_threat(p), fate, targeted,
                                  p.body is not None):
        return False
    g.m["pod_saved"] += 1
    return True


def tap(o, k) -> None:
    """Its creature `k` is tapped until its next untap step."""
    o.body_tapped += [False] * (k + 1 - len(o.body_tapped))
    o.body_tapped[k] = o.body_tapped[k] or True


def phase_out(g, o) -> None:
    """702.26: its permanents are not there until its next untap step."""
    bodies = OPP.pod_bodies(g, o)
    base = getattr(o, "pt_base", {})
    plain = [base.pop(id(b), (b, b))[1] for b in bodies]
    o.phased = (plain, o.perms, [
        next((k for k, b in enumerate(bodies) if b is p.on), None)
        for p in o.perms])
    o.bodies, o.body_tapped, o.creatures, o.perms = [], [], 0.0, []
    o.flash_commander = False
    g.m["pod_phased_out"] += 1


def phase_in(g, o) -> None:
    """502.1, and what lasted until its next turn ends."""
    o.shield = None
    if o.phased is None:
        return
    (plain, perms, on), o.phased = o.phased, None
    o.bodies += plain
    o.creatures += len(plain)
    for p, k in zip(perms, on):
        p.on = plain[k] if k is not None else None
    o.perms = perms + o.perms
    if not hasattr(o, "pt_base"):
        o.pt_base = {}
    OPP._reshift(o, OPP.PP.body_shift(g, o))


def last_stand(g, o, damage) -> bool:
    """An attack would kill it: Teferi's Protection, if it holds one."""
    PD = _pd()
    if (damage < o.life or not has(o, "pod_protects") or o.shield
            or SX.quiet(g, but=o)):
        return False
    card = next((c for c in o.deck.hand if c.kind == "protect"
                 and "life" in c.data[1] and not PD.reserved(o, c)
                 and CO.can_pay(o, c)), None)
    if card is None:
        return False
    PD.spend_answer(g, o, card, SX.cost(o, card), "protect")
    seat = getattr(g, "pod_seat", None)
    if seat is None and not OPP.ST.counter_stands(g, o, card, 9.0):
        return False
    if "phase" in card.data[1]:
        phase_out(g, o)
    o.shield = "life"
    g.m["pod_last_stands"] += 1
    return True


def open_to(players) -> list:
    """Of these opponents, the ones an attack can hurt."""
    return [o for o in players if not o.shield]


# --------------------------------------------------------------------------
# Until end of turn
# --------------------------------------------------------------------------
def pump(g, o, e, card, x=0) -> None:
    """`e`: ("pump", power, toughness, keywords, whom). After its combat, or on
    another player's turn, it changes nothing the model asks about."""
    d = o.deck
    if not OPP.on_own_turn(g, o) or d.fought:
        return
    p, t, kws, whom = size(o, e[1], card, x), size(o, e[2], card, x), e[3], \
        e[4]
    target = None
    if whom == "self":
        target = card
    elif whom in ("one", "that", "attackers"):
        heard = getattr(g, "pod_heard", None)
        if whom == "that" and heard is not None:
            target = heard.card
        else:
            best = max((b for b in OPP.pod_bodies(g, o)
                        if b.card is not None), key=lambda b: b.power,
                       default=None)
            target = best.card if best is not None else None
        if target is None:
            return
        whom = "one"
    d.pumps.append(("pump", p, t, tuple(kws), whom, target))
    g.m["pod_pumps"] += 1
    if "haste" in kws:
        OPP.pod_bodies(g, o)
        o.sick[:] = [b for b in o.sick if "haste" not in b.kw]


def pumped_by(o, bodies, e, card, x=0, fight=()) -> list:
    """`bodies` as they would be with the effect `e` on them."""
    p, t = size(o, e[1], card, x, fight), size(o, e[2], card, x, fight)
    whom = e[4]
    if card is not None and card.body is not None and isinstance(
            e[1], tuple) and not e[1][2] and not any(
                b.card is card for b in o.bodies) and EV.fits(
                    e[1][1], EV.of_card(card), o):
        p, t = p + e[1][3], t + (e[1][3] if isinstance(e[2], tuple) else 0)
    best = max(bodies, key=lambda b: b.power, default=None)
    out = []
    for b in bodies:
        mine = (b.card is card and card is not None if whom == "self" else
                b is best if whom in ("one", "that") else
                True if whom in ("creature", "attackers") else
                EV.fits(whom, EV.of_body(b), o))
        out.append(b._replace(power=b.power + p, toughness=b.toughness + t,
                              kw=b.kw | set(e[3])) if mine else b)
    return out


def on_attack(g, o, bodies, ks) -> list:
    """`bodies` with what their attack triggers give them (508.1m: before
    blocks), and their damage doubled where something doubles it."""
    if o.deck is None or not ks:
        return bodies
    fight, out = [bodies[k] for k in ks], bodies

    def give(at, e, card):
        nonlocal out
        p, t = size(o, e[1], card, 0, fight), size(o, e[2], card, 0, fight)
        if out is bodies:
            out = list(bodies)
        for k in at:
            b = out[k]
            out[k] = b._replace(power=max(0, b.power + p),
                                toughness=max(1, b.toughness + t),
                                kw=b.kw | set(e[3]))
        g.m["pod_attack_pumps"] += 1

    def aimed(whom, k, card):
        """Which attackers: `k` the one it is about."""
        if whom in ("self", "that"):
            return [k] if k is not None else []
        if whom == "one":
            return [max(ks, key=lambda j: out[j].power)]
        if whom in ("creature", "attackers"):
            return ks
        return [j for j in ks if EV.fits(whom, EV.of_body(bodies[j]), o)]
    if has(o, "pod_overruns"):
        PD = _pd()
        if PD.text_on(g, "creature"):
            for k in ks:
                c = bodies[k].card
                for e in c.effects.get("attack", ()) if c is not None else ():
                    if e[0] == "pump":
                        give(aimed(e[4], k, c), e, c)
        for c in cards_of(g, o):
            for when in ("swing", "attacks"):
                for told in c.heard.get(when, ()):
                    if told.effect[0] != "pump" or told.price:
                        continue
                    e = told.effect
                    if when == "swing" or told.limit:
                        give(aimed(e[4], None, c), e, c)
                        continue
                    for k in ks:
                        if EV.fits(told.filt, EV.of_body(bodies[k]), o):
                            give(aimed(e[4], k, c), e, c)
    many = SX.doubling(o, combat=True)
    if many > 1:
        if out is bodies:
            out = list(bodies)
        for k in ks:
            out[k] = out[k]._replace(power=out[k].power * many)
        g.m["pod_damage_doubled"] += 1
    return out


# --------------------------------------------------------------------------
# Sacrifice outlets
# --------------------------------------------------------------------------
def outlets(g, o, free=True) -> list:
    """[(card, ("mana", ..., mana, taps, itself, *args))] of its outlets; the
    `free` ones cost neither mana nor {T}."""
    if not has(o, "pod_sac_outlets"):
        return []
    out = []
    for c in cards_of(g, o):
        for e in c.effects.get("food", ()):
            if not free or not e[1] and not e[2]:
                out.append((c, e))
    return out


def sacrifice(g, o, body, card, e) -> None:
    """`body` is the cost of `card`'s ability, and the ability resolves."""
    PD = _pd()
    power = body.power
    PD.kill_body(g, o, body)
    g.m["pod_sacrificed"] += 1
    if body.card is None:
        EV.tell(g, "ysac", o, EV.of_body(body))
    if OPP.game_over(g) or not o.alive or e[0] == "none":
        return
    if e[0] == "draw" and e[4] == 3:         # Greater Good: its power
        PD.draw(g, o, power)
        PD.discard(g, o, 3)
        return
    PD.resolve(g, o, (e[0],) + tuple(e[4:]), 0, card)


def cash_in(g, o, doomed, fate) -> int:
    """Its creatures `doomed` are about to be lost: a free outlet takes them
    first, when that pays, or when they would not have died. How many."""
    if g.result is not None or not has(o, "pod_sac_outlets"):
        return 0
    found = outlets(g, o)
    if not found:
        return 0
    gone = 0
    for b in list(doomed):
        if fate == "destroy" and OPP.hardy_body(b):
            continue
        at = next(((c, e) for c, e in found
                   if (e[0] in PAYS or fate not in ("destroy", "dies"))
                   and (e[0] != "draw" or e[4] != 3 or b.power >= 4)
                   and (e[3] or c is not b.card)), None)
        if at is None or not any(b is x for x in o.bodies):
            continue
        sacrifice(g, o, b, *at)
        gone += 1
        if OPP.game_over(g) or not o.alive:
            break
    g.m["pod_cashed_in"] += gone
    return gone


def graze(g, o, keep) -> None:
    """Main phase 2: an outlet that costs mana or {T}, once a turn each, for a
    token that is no loss."""
    for card, e in outlets(g, o, free=False):
        if not (e[1] or e[2]) or e[0] not in PAYS or OPP.game_over(g) \
                or not o.alive or e[1] > o.mana_left - keep:
            continue
        food = next((b for b in OPP.pod_bodies(g, o) if b.card is None
                     and b.power <= FODDER), None)
        if food is None:
            return
        o.mana_left -= e[1]
        sacrifice(g, o, food, card, e)


def feast(g, o) -> None:
    """A free outlet and a drain or a Blood Artist on every death: when its creatures are enough
    to kill somebody that way, it does."""
    PD = _pd()
    found = outlets(g, o)
    if not found:
        return
    cards = cards_of(g, o)
    drain = sum(e[1] for c in cards for e in c.effects.get("death", ())
                if e[0] in ("drain", "ping"))
    card, e = max(found, key=lambda t: _burn(t[1]))
    burn = _burn(e)
    if drain + burn <= 0:
        return
    food = [b for b in OPP.pod_bodies(g, o) if b.card is None or not (
        b.cmdr or "death" in b.card.effects or b.card is card)]
    food.sort(key=lambda b: (b.card is not None, b.power))
    marks = [(r.life, r) for r in open_to(OPP.living(g)) if r is not o]
    if not OPP.phased_out(g):
        marks.append((g.your_life, None))
    if not marks:
        return
    life, who = min(marks, key=lambda t: t[0])
    if life > len(food) * (drain + burn):
        return
    g.m["pod_feasts"] += 1
    o.deck.mark = (who,)
    try:
        for b in food:
            if OPP.game_over(g) or not o.alive or (
                    who is not None and not who.alive):
                return
            if not any(b is x for x in o.bodies):
                continue
            PD.kill_body(g, o, b)
            g.m["pod_sacrificed"] += 1
            if burn and not OPP.game_over(g):
                PD.ping_player(g, o, who, burn)
    finally:
        o.deck.mark = ()


def _burn(e) -> int:
    """The damage an outlet's ability does to a player."""
    if e[0] == "ping":
        return max(0, e[4])
    return e[8] if e[0] == "answer" and e[5] == "destroy" and e[8] < 90 else 0


# --------------------------------------------------------------------------
def end_of_turn(g, o) -> None:
    """514.2, and the copies made for a turn go."""
    d = o.deck
    if d.temps:
        gone, d.temps = d.temps, []
        OPP.kill_pod_bodies(g, o, lambda b: any(b.card is c for c in gone),
                            exiled=True)
    d.pumps = []
    if "pod_more_statics" in d.tricks:
        SX.shrunk(g, o)


def resolve(g, o, e, x, card) -> None:
    """The effects of this module and `pod_copies`, by `pod_decks.resolve`."""
    from edhmc import pod_copies as CP
    what = e[0]
    if what == "mana":
        if OPP.on_own_turn(g, o):              # else it empties unused, 500.4
            add_mana(g, o, card, e[1])
    elif what == "later":
        o.deck.later += e[1]
    elif what == "untap":
        untap(g, o, e[1], e[2])
    elif what == "pump":
        if not (e[1] == x and x and x < 10 and card is not None and any(
                t[0] == "tutor" for t in card.effects.get("cast", ()))):
            pump(g, o, e, card, x)             # Finale of Devastation: X >= 10
    elif what == "again":
        o.deck.extra += 1
    elif what == "shield":
        o.shield = o.shield or "ring"
        g.m["pod_shields"] += 1
    elif what == "combat":
        CB.gain(g, o, card, e)
    elif what in ("toll", "raze"):
        RZ.resolve(g, o, e, card)
    elif what == "poison":
        PO.resolve(g, o, e)
    elif what == "proliferate":
        CP.proliferate(g, o, e[1])
    elif what not in ("none", "copy"):
        CP.resolve(g, o, e, card)
