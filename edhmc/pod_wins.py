"""AN OPPONENT WINS WITH THE CARDS IT HOLDS (queue item 65, §0z374).

Until §0z374 an opponent that did not kill you by attacking did it when its
CLOCK said so: a turn rolled before the game, fitted so the seven decks won
half their games, with "pieces" of a kill to answer. Its deck, hand and mana
had been real since §0z348. Here there is no clock (`pod_card_kills`):

  COMBAT     its board, its overruns, its extra combats, its poison: as they
             were (`pod_kills.overrun`).
  A COMBO    every combo EDHREC lists whose cards are in ITS deck
             (`decks/_pod_combos.py`, GENERATED), with what EDHREC says it
             requires: which cards on the battlefield, in hand or graveyard,
             the mana, a creature that is not summoning sick, a land drop. It
             casts what is missing and goes off the turn it can (`go`).
  A FINISHER an X spell aimed at players, cast the turn it kills somebody and
             kept until then (`finish`).
  A CARD     that says "you win the game": ten Treasures with Revel in
             Riches, 40 life with Felidar Sovereign, a second Approach, an
             empty library with Laboratory Maniac (`upkeep`, `empties`).

WHAT STOPS IT is what stops any play. Its pieces are permanents: your removal,
your wraths and a rival's take them, and your answers aim first at a combo
that is a card short of done (`hot`). A spell of the turn it goes off may be
countered by you or a rival, and when the loop starts each of you may answer
with an instant that takes a piece (`stopped`).

THE PILOT. A tutor looks for the one card a winning combo lacks
(`missing_one`), by what its text can find, else as before. A card a combo
needs in HAND is kept while the rest is within one card (`saved`). It goes off
in its first main phase, before anything else is paid for, the combo that ends
the game first.

WHAT A LOOP GIVES (`give`). "win": the game. "kill": all the life of everybody
else. "mill": every library but its own. "one": one player. "mana": enough for
its hand and its abilities, which must then win by themselves. "draw": its
library. "swarm", "hasty": 100 creatures, on its board, that your wrath kills.
"grow": a creature of +100/+100. "fights": attacks until nothing is left to
fight. "life": 10,000 of it.

LEFT OUT, each a floor on the pod: combos whose requirements the census cannot
read (a quarter of them, by decks), loops that only make triggers, locks, and
combos of cards that never share a deck of the census. A bracket's promise not
to win early is not modelled: a deck wins when its cards do.

`pod_card_kills` False (`experiment.POD_PRE_0Z374`) is the rolled clock.
"""
import edhmc.opponents as OPP
from edhmc import pod_colours as CO
from edhmc import pod_prices as PR
from edhmc import pod_statics as SX

# Worth a tutor and the turn; and the order they are tried in.
WINNING = ("win", "kill", "fights", "hasty", "mill", "one", "swarm")
RANK = WINNING + ("draw", "mana", "colourless", "grow", "life")
PLENTY = 200                    # the mana, and how often an ability is used
HORDE, BIG, AGES = 100, 100, 10000.0
_COMBOS, _TUTORS, _WINS, _BY_CARD = [], {}, {}, {}


def _pd():
    return OPP.PD


def on(cfg) -> bool:
    return _pd().on(cfg)


def active(o) -> bool:
    return True


class Combo:
    """One published combo. `where` is ((card, zones), ...)."""
    __slots__ = ("where", "mana", "needs", "gives", "rank", "out")

    def __init__(self, where, mana, needs, gives):
        self.where, self.mana, self.needs = where, mana, needs
        self.gives = gives
        self.rank = min(RANK.index(w) for w in gives)
        self.out = [c for c, z in where if "B" in z and c.kind != "land"]

    @property
    def winning(self) -> bool:
        return self.rank < len(WINNING)

    def __repr__(self):
        return f"<{' + '.join(c.name for c, _z in self.where)}>"


def load() -> list:
    if not _COMBOS:
        from edhmc.decks._pod_combos import COMBOS, TUTORS, WINS
        by = {c.name: c for c in _pd().cards()}
        for where, mana, needs, gives in COMBOS:
            _COMBOS.append(Combo(tuple((by[n], z) for n, z in where), mana,
                                 needs, gives))
        _TUTORS.update(TUTORS)
        _WINS.update(WINS)
    return _COMBOS


def of_deck(head, cards) -> tuple:
    """(its combos, the best first; the cards a combo wants in hand). A combo
    that names its commander is one only a deck it leads has.

    WORKED OUT FOR EVERY DECK, never kept (§0z377): it was remembered by the
    commander, the size and the first and last card, which two decks can
    share, so one game in fifty of a long run gave a deck another's combos."""
    if not _BY_CARD:
        for k, c in enumerate(load()):
            _BY_CARD.setdefault(id(c.where[0][0]), []).append((k, c))
    have = {id(c) for c in cards} | {id(head)}
    got = [(k, c) for i in have for k, c in _BY_CARD.get(i, ())
           if all(id(x) in have for x, _z in c.where)
           and all(w != "head" or n[0] == head.name for w, *n in c.needs)]
    got = [c for _k, c in sorted(got, key=lambda kc: (
        kc[1].rank, len(kc[1].where), kc[0]))]
    return got, {id(x) for c in got for x, z in c.where
                 if "B" not in z and x.kind != "land"}


def deal(o, cards) -> None:
    """Before the game: the combos of its deck."""
    d = o.deck
    d.combos, d.in_hand = of_deck(d.head, cards)


# --------------------------------------------------------------------------
# Where its cards are
# --------------------------------------------------------------------------
def permanent(g, o, card):
    """Its body or permanent that is this card, or None."""
    for b in OPP.pod_bodies(g, o):
        if b.card is card:
            return b
    return next((p for p in o.perms if p.card is card), None)


def among(card, where) -> bool:
    return any(c is card for c in where)


def in_zone(g, o, card, zones) -> bool:
    d = o.deck
    if "B" in zones and (among(card, d.fields) if card.kind == "land"
                         else permanent(g, o, card) is not None):
        return True
    return ("H" in zones and among(card, d.hand)
            or "G" in zones and among(card, d.graveyard)
            or "C" in zones and at_command(g, o, card))


def at_command(g, o, card) -> bool:
    return (o.commander is not None and o.commander.card is card
            and not OPP.commander_out(g, o))


def lacking(g, o, combo) -> list:
    """The cards of it that are not where it needs them."""
    return [(c, z) for c, z in combo.where if not in_zone(g, o, c, z)]


def castable(g, o, card) -> bool:
    """In hand or the command zone, a permanent it may cast this turn."""
    return card.kind != "land" and (among(card, o.deck.hand)
                                    or at_command(g, o, card))


def price(g, o, card) -> float:
    if at_command(g, o, card):
        return OPP.commander_cost(g, o) or 999.0
    return float(SX.cost(o, card)) if CO.can_pay(o, card) else 999.0


def met(g, o, need) -> bool:
    what, *a = need
    d = o.deck
    if what == "drop":
        return any(c.kind == "land" for c in d.hand) \
            and d.dropped < SX.land_drops(o)
    if what == "life":
        return o.life >= a[0]
    if what == "types":
        return len({t for c in d.graveyard for t in c.types}) >= a[0]
    if what == "lands":
        return d.lands >= a[0]
    if what == "bodies":
        return len(OPP.pod_bodies(g, o)) > a[0]
    if what == "kin":
        if a[1] == "treasure":
            return o.treasures >= a[0]
        letter = {"artifact": "A", "enchantment": "E"}.get(a[1])
        if letter:
            return sum(letter in c.types for c in _on_board(g, o)) >= a[0]
        return sum(a[1] in (b.card.kin if b.card is not None else b.kin)
                   for b in OPP.pod_bodies(g, o)) + sum(
            a[1] in p.card.kin for p in o.perms
            if p.card is not None) >= a[0]
    if what == "energy":
        return d.energy >= a[0]
    if what == "grave":
        return any(c.body is not None for c in d.graveyard)
    if what == "open":
        return any(not OPP.available_blockers(g, r)[0]
                   for r in OPP.living(g) if r is not o) \
            or not OPP.your_blockers(g)
    if what == "awake":
        k = next((k for k, b in enumerate(OPP.pod_bodies(g, o))
                  if b.card is not None and b.card.name == a[0]), None)
        return k is not None and not OPP.is_sick(o, o.bodies[k]) and not (
            k < len(o.body_tapped) and o.body_tapped[k])
    return what == "head"                       # `of_deck` has asked


# --------------------------------------------------------------------------
# The pilot
# --------------------------------------------------------------------------
def plan(g, o, combo):
    """The permanents to cast for it this turn, when that and the loop's own
    mana are there; None when it cannot go off now."""
    todo = []
    cost = float(combo.mana or sum(SX.cost(o, c) for c, z in combo.where
                                   if "B" not in z and "H" in z
                                   and c.kind != "land"))
    if cost > o.mana_left + 1e-9:
        return None
    for card, zones in lacking(g, o, combo):
        if "B" not in zones or not castable(g, o, card):
            return None
        cost += price(g, o, card)
        if cost > o.mana_left + 1e-9:
            return None
        todo.append(card)
    new = {c.name for c in todo if c.body is not None
           and "haste" not in c.body.kw and not SX.gives_haste(o, c)}
    for need in combo.needs:
        if need[0] == "awake" and need[1] in new:
            return None
        if not (need[0] == "awake" and any(c.name == need[1] for c in todo)
                or met(g, o, need)):
            return None
    return sorted(todo, key=lambda c: c.mv)


def useful(g, o, combo) -> bool:
    """Would it do anything now that it has not done?"""
    d = o.deck
    if any(combo is c for c in d.went):
        return False
    first = RANK[combo.rank]
    if first == "fights":
        return not d.fought
    if first in ("mana", "colourless"):
        return not d.endless and outlet(g, o)
    if first == "draw":
        return len(d.library) > 1
    if first == "swarm":
        return o.creatures < HORDE
    if first == "life":
        return o.life < AGES
    return True


def outlet(g, o) -> bool:
    """Has it anything to do with all the mana there is?"""
    return (len([c for c in o.deck.hand if c.kind != "land"]) > 1
            or any(c.name in _WINS and _WINS[c.name][0] == "x"
                   for c in o.deck.hand)
            or any(PR.kinds((e[0],) + e[2:]) & {"draw", "ping", "drain",
                                                "token", "tutor"}
                   for c in _on_board(g, o) for e in c.effects.get("act", ())))


def _on_board(g, o) -> list:
    return [b.card for b in OPP.pod_bodies(g, o) if b.card is not None] + [
        p.card for p in o.perms if p.card is not None]


def go(g, o) -> None:
    """Whatever wins now, or leads to it: until nothing does."""
    if not active(o):
        return
    for _ in range(12):
        if not o.alive or OPP.game_over(g) or not (
                begin(g, o) or finish(g, o) or dig(g, o)):
            return


def begin(g, o) -> bool:
    for combo in o.deck.combos:
        if not useful(g, o, combo):
            continue
        todo = plan(g, o, combo)
        if todo is None:
            continue
        o.deck.went.append(combo)
        g.m["pod_combos_tried"] += 1
        if assemble(g, o, combo, todo):
            g.m["pod_combos"] += 1
            for what in combo.gives:
                if OPP.game_over(g) or not o.alive:
                    break
                give(g, o, what, combo)
        return True
    return False


def assemble(g, o, combo, todo) -> bool:
    """Cast what is missing, then the spells of it, then let the table answer
    the loop. Whether it goes off."""
    PD, d = _pd(), o.deck
    d.all_in = True              # each spell of this turn may be yours to stop
    try:
        for card in todo:
            if at_command(g, o, card):
                if not OPP.cast_pod_commander(g, o):
                    return False
            elif CO.can_pay(o, card):
                PD.cast(g, o, card)
            if OPP.game_over(g) or not o.alive \
                    or permanent(g, o, card) is None:
                return False
    finally:
        d.all_in = False
    if lacking(g, o, combo) or not all(met(g, o, n) for n in combo.needs):
        return False
    spells = [c for c, z in combo.where if "B" not in z and c.kind != "land"
              and among(c, d.hand)]
    own = sum(SX.cost(o, c) for c in spells)
    for card in spells:
        PD.drop(d.hand, card)
        CO.pay(o, card)
        OPP.pod_spend(g, o, float(SX.cost(o, card)), "spell", card=card)
        if countered(g, o, card):
            d.graveyard.append(card)
            return False
        if card.body is not None:
            PD.enter(g, o, card)
        else:
            d.graveyard.append(card)
    if combo.mana > own:
        OPP.pod_spend(g, o, float(combo.mana - own), "ability")
        if d.coloured:
            CO.sync(o)
    return not OPP.game_over(g) and not stopped(g, o, combo)


def missing_one(g, o, reach=None):
    """The one card in its library that a winning combo of its lacks, the
    rest being where it should or castable from hand; that a tutor of this
    `reach` finds."""
    d = o.deck
    for combo in d.combos:
        if not combo.winning:
            break
        gone = [c for c, z in lacking(g, o, combo)
                if not ("B" in z and (castable(g, o, c)
                                      or c.kind == "land"
                                      and among(c, d.hand)))]
        if len(gone) == 1 and among(gone[0], d.library) and (
                reach is None or finds(reach, gone[0])):
            return gone[0]
    return None


def finds(reach, card) -> bool:
    """A tutor's text (`_pod_combos.TUTORS`) and a card."""
    kinds, most = reach
    if kinds == "?":
        return card.kind == "land"
    if kinds.startswith("?"):
        return card.kind != "land" and any(k in kinds for k in card.kin)
    return card.mv <= most and (not kinds
                                or bool(set(kinds) & set(card.types)))


def reach_of(card):
    return _TUTORS.get(card.name, ("", 99)) if card is not None else ("", 99)


def dig(g, o) -> bool:
    """A tutor in hand that finds the last card of a winning combo."""
    d = o.deck
    for c in sorted((c for c in d.hand if c.kind in ("spell", "creature",
                                                     "perm")
                     and any(PR.kinds(e) & {"tutor", "topdeck"}
                             for w in ("cast", "etb")
                             for e in c.effects.get(w, ()))
                     and CO.can_pay(o, c)), key=lambda c: c.mv):
        got = missing_one(g, o, reach_of(c))
        if got is not None and (got is not d.library[0] or not any(
                "topdeck" in PR.kinds(e) for w in ("cast", "etb")
                for e in c.effects.get(w, ()))):               # already there
            _pd().cast(g, o, c)
            g.m["pod_combo_tutors"] += 1
            return True
    return False


def saved(g, o, card) -> bool:
    """Kept in hand: a combo needs it there and is within a card of done, or
    it does nothing else; an X spell that kills nobody yet."""
    d = o.deck
    if not active(o):
        return False
    if card.name in _WINS and _WINS[card.name][0] in ("x", "ignite",
                                                      "oracle"):
        return True
    if id(card) not in d.in_hand:
        return False
    if card.kind == "spell" and not card.effects:
        return True
    for combo in d.combos:
        if any(c is card and "B" not in z for c, z in combo.where):
            gone = [c for c, z in lacking(g, o, combo) if c is not card
                    and not castable(g, o, c)]
            if len(gone) <= 1:
                return True
    return False


def hot(g, o, thing) -> bool:
    """Is this permanent of `o`'s half of a combo, or more, that the table
    can see: all its other permanents but one are out, and at least one?"""
    card = getattr(thing, "card", None)
    if card is None or not active(o):
        return False
    for combo in o.deck.combos:
        if combo.winning and any(c is card for c in combo.out):
            out = sum(permanent(g, o, c) is not None for c in combo.out)
            if out >= 2 and out >= len(combo.out) - 1:
                return True
    return False


# --------------------------------------------------------------------------
# What the table can do about it
# --------------------------------------------------------------------------
def countered(g, o, card) -> bool:
    """A spell that wins, on the stack: the rivals, then you."""
    if SX.sure(o, card):
        return False
    if OPP.pod_knob(g.cfg, "pod_rivals_counter") and OPP.ST.rivals_stop(
            g, o, card.name, lambda r: OPP.ST.TOP, card.types):
        g.m["pod_wins_stopped_by_rivals"] += 1
        return True
    return you_counter(g, o, card)


def kind_of(card) -> str:
    return ("instant_sorcery" if set("IS") & set(card.types) else "Creature"
            if "C" in card.types else "Enchantment" if "E" in card.types
            else "Artifact")


def you_counter(g, o, card) -> bool:
    if not OPP.responses_on(g) or SX.sure(o, card):
        return False
    for c in OPP._by_cost([c for c in g.hand
                           if OPP.counter_hits(c.name, kind_of(card))
                           or kind_of(card) == "instant_sorcery"
                           and OPP.vote_counters(g, c.name)]):
        if OPP._cast_response(g, c, "counter_piece", o, OPP.ST.TOP):
            OPP.pod_gift(g, o, c.name)
            g.m["pod_wins_stopped_by_you"] += 1
            return True
    return False


def seen_coming(g, o, card) -> bool:
    """`pod_decks.cast`'s question of a spell cast to go off this turn."""
    return active(o) and o.deck.all_in and you_counter(g, o, card)


def view(thing):
    """This body or permanent as your answers read a target."""
    if isinstance(thing, OPP.PodBody):
        return OPP.ThreatPiece("Creature", thing.toughness, thing.mv,
                               OPP.hardy_body(thing), thing.ward, thing)
    kind = next((k for k, letter in OPP.PP.LETTER.items()
                 if letter in thing.types), "Artifact")
    return OPP.ThreatPiece(kind, 0, thing.mv, thing.hardy)


def out_still(g, o, thing) -> bool:
    return any(x is thing for x in o.bodies) or any(
        x is thing for x in o.perms)


def stopped(g, o, combo) -> bool:
    """The loop is under way: anyone with an instant that takes a piece of it
    does (117.3d), you by every way your deck has."""
    PD = _pd()
    things = [t for t in (permanent(g, o, c) for c in combo.out)
              if t is not None]
    if not things:
        return False

    def broken():
        return not all(out_still(g, o, t) for t in things)
    for r in OPP.living(g):
        if r is o:
            continue
        for card in sorted(PD.held_instants(g, r), key=lambda c: c.mv):
            a = card.data
            hit = next((t for t in things if (
                PD.hits_body(g, t, a) and "hexproof" not in t.kw
                and not CO.body_guarded(t, card.quality)
                if isinstance(t, OPP.PodBody) else PD.hits_perm(t, a))), None)
            if hit is None:
                continue
            PD.spend_answer(g, r, card, SX.cost(r, card), "spot")
            if countered(g, r, card) or OPP.TR.spared(g, o, hit, a[1], by=r):
                continue
            PD.take(g, o, hit, a[1])
            g.m["pod_wins_stopped_by_rivals"] += 1
            return True
    if not OPP.responses_on(g):
        return False
    g.going_off = (o, things)
    try:
        for c in OPP._by_cost([c for c in g.hand if "Instant" in c.types
                               and c.name in OPP.ANSWERS]):
            pick = target_now(g, OPP.ANSWERS[c.name], OPP.response_cost_of(
                g, c))
            if pick is None or not OPP._cast_response(
                    g, c, "answer_piece", o, OPP.ST.TOP):
                continue
            if OPP.pay_ward(g, OPP.aimed(*pick)):
                OPP.remove_threat_piece(g, *pick, OPP.PP.answer_fate(
                    c.name, OPP.ANSWERS[c.name]))
                OPP.piece_exiled(g, *pick, c.name)
                OPP.pod_gift(g, o, c.name, thing=pick[1])
            if broken():
                g.m["pod_wins_stopped_by_you"] += 1
                return True
        window = getattr(g, "pod_pieces_window", None)
        if window is not None:                     # the engine's own answers
            window()
        if broken():
            g.m["pod_wins_stopped_by_you"] += 1
            return True
    finally:
        g.going_off = None
    return False


def target_now(g, reach, cost=None):
    """(the opponent going off, a piece of its loop `reach` hits), or None."""
    now = getattr(g, "going_off", None)
    if now is None:
        return None
    o, things = now
    for t in things:
        if out_still(g, o, t) and OPP.aims_at(g, reach, view(t), cost):
            return o, t
    return None


# --------------------------------------------------------------------------
# What a loop gives
# --------------------------------------------------------------------------
def give(g, o, what, combo) -> None:
    PD, d = _pd(), o.deck
    g.m[f"pod_combo_{what}"] += 1
    if what == "win":
        you_lose(g, o)
    elif what == "kill":
        for r in OPP.living(g):
            if r is not o and not r.shield:
                r.life = 0.0
        OPP._check_eliminations(g)
        if g.result is None and not OPP.teferi_saves(g, o):
            you_lose(g, o)
    elif what == "mill":
        for r in OPP.living(g):
            if r is not o:
                r.deck.graveyard += r.deck.library
                r.deck.library = []
        g.graveyard.extend(g.library)
        g.library.clear()
    elif what == "one":
        kill_one(g, o)
    elif what == "fights":
        d.fights += [("all", combo.where[0][0])] * 20
    elif what in ("swarm", "hasty"):
        n = HORDE - int(min(HORDE, o.creatures))
        before = len(OPP.pod_bodies(g, o))
        if n > 0:
            OPP.pod_token(g, o, "Token", 1, 1, False, n)
        for k in range(before, len(o.bodies)):     # these do attack
            OPP.same_body(o, k, o.bodies[k]._replace(utility=False))
        if what == "hasty":
            new = {id(b) for b in o.bodies[before:]}
            o.sick[:] = [b for b in o.sick if id(b) not in new]
    elif what in ("mana", "colourless"):
        d.endless = True
        o.mana_left += PLENTY
        CO.add(o, CO.ANY if what == "mana" else CO.COLOURLESS, PLENTY)
    elif what == "draw":
        PD.draw(g, o, len(d.library) - 1)
    elif what == "grow":
        fits = [b for b in OPP.pod_bodies(g, o) if b.card is not None]
        if fits:
            best = max(fits, key=lambda b: (among(b.card, combo.out),
                                            not OPP.is_sick(o, b), b.power))
            PD.grow(g, o, best.card, BIG)
    elif what == "life":
        OPP.pod_gain_life(g, o, AGES, "text_life")


def you_lose(g, o, route=7) -> None:
    """The game is `o`'s."""
    if OPP.game_over(g):
        return
    g.result = "loss"
    g.m["loss_route"] = route
    g.your_life = min(g.your_life, 0.0)


def kill_one(g, o) -> None:
    who = OPP.KL.order_of(g, o)[0]
    if who == "you":
        if not OPP.teferi_saves(g, o):
            you_lose(g, o)
    elif not who.shield:
        who.life = 0.0
        OPP._check_eliminations(g)


# --------------------------------------------------------------------------
# Cards that win by themselves
# --------------------------------------------------------------------------
def escapes(r, g) -> int:
    """Torment of Hailfire: what a player gives up instead of 3 life."""
    if r == "you":
        return len(g.hand) + sum(not p.card.is_land for p in g.board)
    return len(r.deck.hand) + len(OPP.pod_bodies(g, r)) + len(r.perms)


def dealt(g, o, card, who) -> float:
    """The life `who` loses to `card` cast now for all the mana there is."""
    what, *a = _WINS[card.name]
    if what == "ignite":
        return float(max((b.power for b in OPP.pod_bodies(g, o)), default=0))
    how, per, more, xs = a
    x = int((o.mana_left - SX.cost(o, card)) // xs)
    if x <= 0:
        return 0.0
    if how == "hail":
        return float(per * max(0, x - escapes(who, g)))
    return float(per * x + more)


def victims(g, o, card) -> list:
    """Whom it kills, cast now: everybody it can, or the first choice."""
    what, *a = _WINS[card.name]
    dead = [w for w in OPP.KL.order_of(g, o)
            if dealt(g, o, card, w) >= (g.your_life if w == "you"
                                        else w.life) - 1e-9
            and not (w == "you" and OPP.phased_out(g)
                     or w != "you" and w.shield)]
    if what == "ignite" or a[0] in ("each", "hail"):
        return dead
    if a[0] == "some":
        return dead[:int((o.mana_left - SX.cost(o, card)) // a[3])]
    return dead[:1]


def finish(g, o) -> bool:
    """A spell in its hand that kills somebody now."""
    PD, d = _pd(), o.deck
    for card in list(d.hand):
        w = _WINS.get(card.name)
        if w is None or not CO.can_pay(o, card):
            continue
        if w[0] == "oracle":
            if len(d.library) > devotion(g, o) + 2:
                continue
            d.all_in = True
            try:
                PD.cast(g, o, card)
            finally:
                d.all_in = False
            if permanent(g, o, card) is not None:
                g.m["pod_card_wins"] += 1
                you_lose(g, o, 8)
            return True
        if w[0] not in ("x", "ignite"):
            continue
        dead = victims(g, o, card)
        if not dead:
            continue
        lost = {id(v) if v != "you" else 0: dealt(g, o, card, v)
                for v in dead}
        PD.drop(d.hand, card)
        d.graveyard.append(card)
        CO.pay(o, card)
        OPP.pod_spend(g, o, float(o.mana_left if w[0] == "x"
                                  else SX.cost(o, card)), "spell", card=card)
        g.m["pod_finishers_cast"] += 1
        if countered(g, o, card):
            return True
        for v in dead:
            if v != "you":
                v.life -= lost[id(v)]
        OPP._check_eliminations(g)
        OPP.lost_life(g, [(v, lost[id(v)]) for v in dead if v != "you"])
        g.m["pod_finisher_kills"] += len(dead)
        if g.result is None and "you" in dead \
                and not OPP.teferi_saves(g, o):
            you_lose(g, o, 8)
        return True
    return False


def devotion(g, o) -> int:
    """Blue mana symbols among its permanents (700.5)."""
    return sum(bool(p & 2) for c in _on_board(g, o) for p in c.pips)


def resolved(g, o, card) -> None:
    """Approach of the Second Sun: the second one it casts wins; the first
    goes seventh from the top (its 7 life is the census's)."""
    if not active(o) or _WINS.get(card.name) != ("approach",):
        return
    d = o.deck
    if d.approached:
        g.m["pod_card_wins"] += 1
        you_lose(g, o, 8)
        return
    d.approached = True
    if _pd().drop(d.graveyard, card):
        d.library.insert(min(6, len(d.library)), card)


def upkeep(g, o) -> None:
    """"At the beginning of your upkeep, if you control ten or more
    Treasures, you win the game." """
    if not active(o):
        return
    for card in _on_board(g, o):
        w = _WINS.get(card.name)
        if w is None or w[0] != "upkeep":
            continue
        _u, n, what = w
        have = (o.life if what == "life" else o.treasures
                if what == "treasure" else sum(
                    "A" in c.types for c in _on_board(g, o)) + o.treasures
                if what == "artifact" else len({
                    c.name for c in _on_board(g, o) if what in c.kin}))
        if have >= n:
            g.m["pod_card_wins"] += 1
            you_lose(g, o, 8)
            return


def empties(g, o) -> bool:
    """It must draw from an empty library: does that win it the game?"""
    if active(o) and any(_WINS.get(c.name) == ("empty",)
                         for c in _on_board(g, o)):
        g.m["pod_card_wins"] += 1
        you_lose(g, o, 8)
        return True
    return False


def new_turn(d) -> None:
    d.went, d.endless, d.all_in = [], False, False
