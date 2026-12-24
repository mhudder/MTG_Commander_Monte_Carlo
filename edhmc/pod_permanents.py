"""THE POD'S OTHER PERMANENTS AS OBJECTS (queue item 62, §0z344).

Each opponent's artifacts, enchantments and planeswalkers are cards of its own
library (`decks/_pod_permanents.py`, GENERATED from what Commander decks
play): drawn on the turn the shuffle says, cast for their real cost from the
same mana as its creatures, kept on the battlefield, doing what their text
does for it each turn, and gone when something destroys them. Its mana rocks
are the same objects: one that leaves takes its mana along.

`opponents.py` calls in here at one place per step and keeps the turn's
order; everything is off with `pod_permanents` False, bit for bit.

THE JUDGEMENTS, said out loud. A repeating trigger ("whenever ...") goes off
once on each of its controller's turns, never more, so an engine is worth its
upkeep-trigger twin; a planeswalker is a card a turn; a card drawn is one
more roll of that turn's interaction (§0z291's rule); nothing of the pod's
that reads as "other" does anything for it. NOT MODELLED: your creatures
attacking the pod's planeswalkers, haste and hexproof from boots, colour
identity (each card is drawn as often as a random deck plays it), and an
Equipment's or Aura's bonus while its creature blocks: it is read on its
controller's own attacks, a floor on the pod.

CRN: the cards and their order come from the opponent's own streams before
the game, so both legs meet the same ones; what is cast depends on its mana.
"""
import bisect
import itertools
import random

import edhmc.opponents as OPP
import edhmc.pod_statics as SX
from edhmc import pod_decks as PD
from edhmc import pod_tricks as TR
from edhmc import pod_wins as W

# What a card of the pod's library is to `opponents.land_drops`: a string, so
# every rule there reads it as before, that also says which card it is.


class LibCard(str):
    """"rock" or "other" with the census row it stands for."""
    def __new__(cls, kind, row):
        s = super().__new__(cls, kind)
        s.row = row
        return s


class PodPerm:
    """One permanent of an opponent's that is no creature."""
    __slots__ = ("types", "mv", "role", "a", "b", "hardy", "on", "card")

    def __init__(self, row):
        self.types, self.mv, self.role, self.a, self.b, self.hardy = row
        self.on = None                      # the body an Equipment or Aura is on
        self.card = None                    # `pod_decks.Card`, §0z348

    def __repr__(self):
        return f"<{self.types}{self.mv} {self.role} {self.a}/{self.b}>"


# What you would spend a card on: it makes something every turn, or shuts
# your attack off. A rock, a blade or an unread card is not worth one.
ENGINES = frozenset({"draw", "walker", "treasure", "tokens", "drain",
                     "anthem", "tax"})
LETTER = {"Artifact": "A", "Enchantment": "E", "Planeswalker": "P"}
ORDERS = 64                             # shuffles of the cards, by `suite`
_TABLE = {}


def on(cfg) -> bool:
    return bool(OPP.pod_knob(cfg, "pod_permanents")
                and OPP.pod_knob(cfg, "pod_mana"))


def table() -> dict:
    """The census as running totals of copies per deck, rocks and the rest
    apart, in `ORDERS` shuffled orders of the cards, and each route-piece
    type's cards. Built once."""
    if not _TABLE:
        from edhmc.decks import _pod_permanents as C
        for key, keep in (("rock", lambda r: r[2] == "mana"),
                          ("other", lambda r: r[2] != "mana")):
            cards = [(n / C.DECKS_COUNTED, r) for n, r in C.PERMANENTS
                     if keep(r)]
            r, orders = random.Random(344), []
            for _ in range(ORDERS):
                r.shuffle(cards)
                orders.append((list(itertools.accumulate(
                    n for n, _row in cards)), [row for _n, row in cards]))
            _TABLE[key] = orders
        for name, letter in LETTER.items():
            _TABLE[name] = OPP._running(
                [(n, r) for n, r in C.PERMANENTS
                 if letter in r[0] and r[2] not in ("spent", "mana")])
    return _TABLE


def suite(r, kind) -> list:
    """One deck's cards of this kind: ONE random point and every whole copy
    past it, down a shuffled list of the cards, so each card is in as many of
    the decks drawn as of the decks counted, never twice (a rock in 84% of
    decks was twice in 7% of them with a random point per copy), and the size
    of the suite is a real deck's."""
    ends, rows = table()[kind][r.randrange(ORDERS)]
    out, u = [], r.random()
    while u < ends[-1]:
        out.append(LibCard(kind, rows[bisect.bisect_right(ends, u)]))
        u += 1.0
    return out


def library(cfg, seed, i, template) -> list:
    """`opponents.pod_library_template` with opponent `i`'s own cards in it:
    its rocks in place of the census's median four, its other permanents in
    place of as many cards the model does not name."""
    if not on(cfg):
        return template
    r = random.Random((seed * 1000003) ^ (0x9E3A1 + 7919 * i))
    rocks, perms = suite(r, "rock"), suite(r, "other")
    keep = [c for c in template if c != "rock"]
    others = keep.count("other") - len(perms) + template.count("rock") - len(
        rocks)
    return ([c for c in keep if c == "land"] + rocks
            + [c for c in keep if c == "ramp"] + perms + ["other"] * others)


def real_piece(piece, r):
    """A route piece that is no creature is a played card too: its mana value
    and whether destruction leaves it (as §0z342 for the creatures)."""
    if piece.type not in LETTER:
        return piece
    row = OPP._weighted(table()[piece.type], r)
    return piece._replace(mv=row[1], hardy=row[5])


# --------------------------------------------------------------------------
# Its turn
# --------------------------------------------------------------------------
def untap(g, o) -> float:
    """At its untap step: the cards it has drawn since, and the rocks its
    mana row casts this turn, come in. Returns the mana missing from that
    row: rocks you destroyed, or tapped for a turn."""
    if not on(g.cfg):
        return 0.0
    t = OPP.pod_turn(g)
    while o.perm_turn < t:
        o.perm_turn += 1
        o.perm_hand += [PodPerm(c.row) for c in o.perm_draws.get(
            o.perm_turn, ())]
        for c in o.rock_casts.get(o.perm_turn, ()):
            o.perms.append(PodPerm(c.row))
            o.rocks_new += 1
    short, o.rocks_tapped = o.mana_lost + o.rocks_tapped, 0.0
    return short


def upkeep(g, i) -> None:
    """What its permanents give it this turn, and the rocks its row cast are
    heard as spells. The cards they draw are played in main phase 1
    (`play_drawn`)."""
    o = g.opponents[i]
    if not on(g.cfg) or not o.alive:
        return
    drain = made = 0
    o.engine_cards = 0
    real = o.deck is not None
    if real:
        PD.upkeep(g, i)
    for p in list(o.perms):
        if real and PD.has_text(g, p):       # its own text did it, above
            continue
        if p.role in ("draw", "walker"):
            o.engine_cards += 1
        elif p.role == "treasure":
            made += p.a
        elif p.role == "drain":
            drain += p.a
        elif p.role == "tokens" and OPP.pod_bodies_on(g):
            _token(g, o, p)
    if real and o.engine_cards:
        PD.draw(g, o, o.engine_cards)
    if made:
        o.treasures += made
        o.mana_left += made
        g.m["pod_perm_treasures"] += made
        hook = getattr(g, "pod_tokens_enter", None)
        if hook is not None:
            hook("Treasure", made)
    if drain:
        _drain(g, o, drain)


def _drain(g, o, n) -> None:
    """Its drain: `n` life from each of its opponents, you among them."""
    if OPP.phased_out(g):
        g.m["teferi_spared"] += 1
    else:
        g.your_life -= n
        g.m["pod_perm_drained_you"] += n
    losses = []
    for r in OPP.living(g):
        if r is not o:
            loss = OPP.life_loss(r, n)
            r.life -= loss
            losses.append((r, loss))
    if losses:
        OPP._check_eliminations(g)
        OPP.lost_life(g, losses)


def _token(g, o, p) -> None:
    """A creature token of the size its maker prints, beside its cards."""
    if len(OPP.pod_bodies(g, o)) >= OPP.board_cap(g, o) or p.b <= 0:
        return
    g.m["pod_perm_tokens"] += 1
    OPP.pod_token(g, o, "Token", p.a, p.b, n=SX.tokens(o, 1))  # §0z347


def heard_rocks(g, o) -> None:
    """The rocks its row cast this turn are spells (601.2i)."""
    n, o.rocks_new = o.rocks_new, 0
    for p in o.perms[len(o.perms) - n:] if n else ():
        g.m["pod_rocks_cast"] += 1
        OPP.pod_cast(g, o, "rock", p)


def play_drawn(g, i) -> None:
    """The cards its engines drew: each one more roll of this turn's
    interaction (`opponents.play_extra`). From its third turn, as its own
    removal is."""
    o = g.opponents[i]
    n, o.engine_cards = getattr(o, "engine_cards", 0), 0
    n *= g.cfg.get("pod_engine_cards", 1.0)
    if OPP.pod_turn(g) < 3 or not o.alive:
        return
    for k in range(int(n + 1e-9)):
        if g.result is not None:
            return
        g.m["pod_engine_cards_played"] += 1
        OPP.play_extra(g, i, f"pod_engine{i}")


def develop(g, o, reserve=0.0, least=0.0) -> None:
    """Main phase 2: it casts the permanents in its hand that cost at least
    `least`, dearest first, from the mana above `reserve` and, as before its
    creatures, what it keeps up for your turn (`opponents.answer_reserve`)."""
    if not o.perm_hand:
        return
    reserve += kept_up(g, o)
    for p in sorted(o.perm_hand, key=lambda p: -p.mv):
        if p.mv < least or p.mv > o.mana_left - reserve + 1e-9:
            continue
        o.perm_hand.remove(p)
        g.m["pod_perms_cast"] += 1
        if p.mv > 0:
            OPP.pod_spend(g, o, float(p.mv), "perm", floor=reserve, piece=p)
        else:
            OPP.pod_cast(g, o, "perm", p)
        if p.role == "spent":
            continue
        o.perms.append(p)
        if p.role == "mana":                  # a rock back from its hand
            o.mana_lost -= p.a
            o.mana_left += p.a


def kept_up(g, o) -> float:
    return (OPP.answer_reserve(g, o)
            if OPP.pod_knob(g.cfg, "pod_gate_reserve") else 0.0)


def dearest_body(g, o) -> float:
    """The mana value of the creature it would cast next, 0 for none: a
    permanent that costs as much goes first, a cheaper one waits."""
    if not isinstance(o.body_pool, OPP.BodyPool) or not OPP.pod_bodies_on(g):
        return 0.0
    plan = OPP.curve_plan(g, o, o.next_body, 1,
                          o.mana_left - kept_up(g, o))
    return float(o.body_pool[plan[0] % len(o.body_pool)].mv) if plan else 0.0


def body_shift(g, o, extra=None) -> tuple:
    """`opponents.pod_pt_shift`, this opponent's own anthems, its creatures'
    included, and its lords and what its creatures wear (`pod_statics`)."""
    dp, dt = OPP.pod_pt_shift(g)[:2]
    for p in o.perms:
        if p.role == "anthem":
            dp, dt = dp + p.a, dt + p.b
    if o.deck is not None and PD.text_on(g, "creature"):      # a lord, §0z349
        for b in o.bodies:
            if b.card is not None and "static" in b.card.effects:
                for e in b.card.effects["static"]:
                    if e[0] == "anthem":
                        dp, dt = dp + e[1], dt + e[2]
    return SX.Shift(dp, dt, SX.rules(o, g, extra))


def armed(g, o, bodies, combat) -> list:
    """Its combat: the bodies with its Equipment and Auras on, as this
    attack sees them. Each stays on the creature it is on; one that is on
    none goes to the best attacker, an Equipment for its equip cost. An Aura
    whose creature is gone goes with it (704.5m)."""
    if not o.perms or not combat:
        return bodies
    from edhmc.decks._pod_permanents import EQUIP_COST
    best = max(combat, key=lambda k: bodies[k].power)
    out = bodies
    for p in list(o.perms):
        if p.role not in ("equip", "aura") or not (p.a or p.b):
            continue
        at = next((k for k, b in enumerate(bodies) if b is p.on), None)
        kws = SX.wear(p) if o.deck is not None and o.deck.statics else None
        if at is None:
            if p.role == "aura" and p.on is not None:
                leave(g, o, p, "dies")
                continue
            if p.role == "equip":
                cost = kws[1] if kws else EQUIP_COST
                if o.mana_left < cost:
                    continue
                OPP.pod_spend(g, o, cost, "equip")
            g.m["pod_attached"] += 1
            at, p.on = best, bodies[best]
        if out is bodies:
            out = list(bodies)
        out[at] = out[at]._replace(power=out[at].power + p.a,
                                   toughness=out[at].toughness + p.b,
                                   kw=out[at].kw | set(kws[0] if kws else ()))
    return out


# --------------------------------------------------------------------------
# One leaves
# --------------------------------------------------------------------------
def leave(g, o, p, fate) -> bool:
    """`p` leaves `o`'s battlefield: "destroy" (an indestructible one stays,
    702.12b), "dies", "exile", "library", or "hand", from where it is cast
    again. Whether it left."""
    if fate == "destroy":
        if p.hardy:
            g.m["pod_perms_spared"] += 1
            return False
        fate = "dies"
    o.perms.remove(p)
    if p.on is not None and o.deck is not None:
        o.deck.worn += 1                       # what it granted is gone
    p.on = None
    if p.role == "mana":
        o.mana_lost += p.a
    if o.deck is not None:                                    # §0z348
        PD.perm_left(g, o, p, fate)
    elif fate == "hand":
        o.perm_hand.append(p)
    if (p.role == "anthem" or p.card is not None and any(
            s[0] == "lord" for s in p.card.statics)) and OPP.pod_bodies_on(g):
        OPP.kill_pod_bodies(g, o, lambda b: b.toughness <= 0)
    if fate == "dies":
        hook = getattr(g, "on_pod_permanent_died", None)
        if hook is not None:
            hook(o, p)
    return True


def worth(mv) -> float:
    """A permanent in the wipe gate's unit, a creature's power: what its mana
    would have bought as one (the census's power per mana)."""
    if "power" not in _TABLE:
        from edhmc.decks._pod_bodies import BODIES
        _TABLE["power"] = (sum(n * r[1] for n, r in BODIES)
                           / sum(n * r[0] for n, r in BODIES))
    return _TABLE["power"] * mv


def _your_worth(g, letters) -> float:
    return sum(worth(p.card.mv) for p in g.board
               if not p.card.is_land and not p.is_token
               and not OPP.is_creature_now(g, p)
               and any(w in p.card.types for w, k in LETTER.items()
                       if k in letters))


def modes(g, card) -> str:
    """FAREWELL: "Choose one or more -- exile all artifacts; exile all
    creatures; exile all enchantments; exile all graveyards". The letters of
    the noncreature modes the pilot adds: each whose toll on the pod beats
    yours by the wipe gate's own ratio (`wipe_threshold`). Read once for one
    casting (`g.wipe_modes`, set as it resolves)."""
    if (card is None or card.name != "Farewell" or not on(g.cfg)
            or not g.cfg.get("farewell_modes", True)):
        return ""
    held = getattr(g, "wipe_modes", None)
    if held is not None:
        return held
    out = ""
    for k in "AE":
        theirs = sum(worth(p.mv) for o in OPP.living(g) for p in o.perms
                     if k in p.types)
        if theirs > _your_worth(g, k) * g.cfg.get("wipe_threshold", 1.4) + 1:
            out += k
    return out


def swept(g, card, scope, x=None) -> list:
    """(opponent, permanent) for each one this sweeper's text takes, by
    `opponents.wipe_takes`'s scopes."""
    if not on(g.cfg):
        return []
    letters = modes(g, card)

    def goes(p):
        if scope == "nonland":
            return True
        if scope == "mv2":
            return p.mv <= 2
        if scope == "artifacts_creatures":
            return "A" in p.types
        if scope == "artifacts_enchantments":
            return "A" in p.types or "E" in p.types
        if scope == "damage_x":               # "each creature and planeswalker"
            return p.role == "walker" and p.a <= OPP.gyre_x(g)
        return any(k in p.types for k in letters)
    return [(o, p) for o in OPP.living(g) for p in o.perms if goes(p)]


def sweep(g, card, scope, x=None) -> int:
    """Your sweeper takes them. Returns how many left."""
    if not on(g.cfg):
        return 0
    if card is not None and OPP.wipe_exiles(g, card):
        fate = "exile"
    else:
        fate = "destroy" if OPP.wipe_destroys(card) else "dies"
    n = sum(leave(g, o, p, fate) for o, p in list(swept(g, card, scope, x))
            if not TR.braced(o, card, creature=False))
    g.m["pod_perms_swept"] += n
    return n


def gate(g, card) -> tuple:
    """What this sweeper takes besides creatures, (theirs, yours), in the
    wipe gate's unit (`wipe_gate_perms`)."""
    if (card is None or not on(g.cfg)
            or not g.cfg.get("wipe_gate_perms", True)):
        return 0.0, 0.0
    scope = OPP.own_wipe_scope(g, card)
    theirs = sum(worth(p.mv) for _o, p in swept(g, card, scope))
    if not theirs or "onesided" in card.tags:
        return theirs, 0.0
    yours = sum(worth(p.card.mv) for p in OPP.own_wipe_victims(g, card)
                if not p.is_token and not OPP.is_creature_now(g, p))
    return theirs, yours


# --------------------------------------------------------------------------
# Your answers, and the pod's own
# --------------------------------------------------------------------------
def answer_perm(g, reach, anything=False):
    """(opponent, permanent) an answer with no route piece to hit is spent
    on, or None: the dearest of what the pilot finds worth a card
    (`answer_permanents`: "engines", `ENGINES`; "all", any; "off").
    `anything`: this answer costs no card, so any will do (§0z347)."""
    policy = g.cfg.get("answer_permanents", "engines")
    if not on(g.cfg) or policy == "off":
        return None
    if anything:
        policy = "all"
    letters = {LETTER[t] for t in reach.types if t in LETTER}
    best, key = None, None
    for i, o in enumerate(g.opponents):
        if not o.alive:
            continue
        if "Creature" in reach.types and o.deck is not None:  # §0z349
            for b in OPP.pod_bodies(g, o):
                hot = W.hot(g, o, b)                             # §0z374
                if ((policy != "all" and not hot
                     and not PD.engine_body(g, b))
                        or b.toughness > reach.max_toughness
                        or b.mv < reach.min_mv
                        or (reach.destroys and OPP.hardy_body(b))
                        or (reach.targets and not OPP.aimable(
                            g, b, reach.name))):
                    continue
                kk = (hot, PD.engine_body(g, b), b.mv, o.bracket, -i)
                if key is None or kk > key:
                    best, key = (o, b), kk
        for p in o.perms:
            if (not letters & set(p.types) or p.mv < reach.min_mv
                    or (reach.destroys and p.hardy)):
                continue
            hot = W.hot(g, o, p)
            if policy != "all" and not hot and p.role not in ENGINES:
                continue
            kk = (hot, p.role in ENGINES, p.mv, o.bracket, -i)
            if key is None or kk > key:
                best, key = (o, p), kk
    return best


def answer_fate(name, reach) -> str:
    """How your answer makes a permanent leave, by its census clause."""
    if reach.destroys:
        return "destroy"
    entry = OPP._removal.INTERACTION.get(name)
    clause = entry[2] if entry else "exile"
    return ("hand" if "return" in clause and "hand" in clause else
            "library" if "library" in clause else "exile")


def answered(g, name, reach, anything=False) -> bool:
    """Your answer `name` takes a permanent no kill route needs."""
    pick = answer_perm(g, reach, anything)
    if pick is None:
        return False
    o, p = pick
    if isinstance(p, OPP.PodBody):
        if reach.targets and not OPP.pay_ward(g, p):
            return False
        if TR.spared(g, o, p, answer_fate(name, reach), reach.targets):
            return True                              # saved, §0z363
        PD.take(g, o, p, answer_fate(name, reach), by_you=True)
        g.m["pod_engines_answered"] += 1
        OPP.pod_gift(g, o, name)
        return True
    if TR.spared(g, o, p, answer_fate(name, reach), reach.targets):
        return True
    leave(g, o, p, answer_fate(name, reach))
    g.m["pod_perms_answered"] += 1
    OPP.pod_gift(g, o, name)
    return True


def rival_ae(g, opp, others, rolls) -> None:
    """The artifact and enchantment removal `opp` aimed at a rival takes that
    rival's dearest such permanent; a sweeper, every one of every rival's."""
    if not on(g.cfg):
        return
    pool = [(p.mv, -k, o, p) for k, o in enumerate(others) for p in o.perms
            if p.types != "P"]
    if not pool:
        return
    sweeper = opp.bracket >= 3 and rolls[4] < 0.20
    fate = OPP.pod_answer_fate(g, "wipe" if sweeper else "ae", rolls[7])
    if not sweeper:
        pool = [max(pool, key=lambda t: t[:2])]
    for _mv, _k, o, p in pool:
        g.m["pod_perms_lost_to_pod"] += leave(g, o, p, fate)


def destroy_land(g, nonbasic) -> bool:
    """Your "destroy target land" (or nonbasic land) at the opponent with the
    most lands: a source fewer for the rest of the game
    (`Opponent.lands_lost`). A nonbasic is there in its share of a real
    deck's lands."""
    from edhmc.decks import _pod_mana as M
    from edhmc.decks import _pod_permanents as C
    if not on(g.cfg) or not g.cfg.get("strip_pod_lands", True):
        return False
    t = OPP.pod_turn(g) - 1
    best = max(OPP.living(g), key=lambda o: OPP.pod_lands(g, o, t),
               default=None)
    if best is None:
        return False
    n = OPP.pod_lands(g, best, t)
    if nonbasic:
        n = int(n * C.NONBASIC_LANDS / M.POD_LANDS)
    if n < 1:
        return False
    OPP.RZ.one_lost(g, best)
    g.m["pod_lands_destroyed"] += 1
    return True


def spare_permanent(g, o):
    """What `o` sacrifices when it must lose a nontoken permanent of its
    choice: its cheapest one that does nothing for it, or None."""
    if not on(g.cfg):
        return None
    return min((p for p in o.perms if p.role == "other"),
               key=lambda p: p.mv, default=None)


def sacrifice_body(g, o) -> bool:
    """`o` sacrifices its smallest creature. Whether it had one."""
    if not OPP.pod_bodies_on(g):
        return False
    bodies = OPP.pod_bodies(g, o)
    if not bodies:
        return False
    at = min(range(len(bodies)),
             key=lambda k: (bodies[k].power, bodies[k].toughness))
    OPP.kill_pod_bodies(g, o, OPP.at_places({at}))
    return True


def torment(g, x) -> None:
    """TORMENT OF HAILFIRE: "Repeat the following process X times. Each
    opponent loses 3 life unless that player sacrifices a nonland permanent
    of their choice or discards a card." Each opponent's choice: a permanent
    that does nothing for it goes first; anything else, cheapest first, then
    its creatures, smallest first, only while the rest would kill it. A card
    of its hand goes before any of those (§0z348)."""
    for o in OPP.living(g):
        left, paid = int(x), 0
        while left > 0:
            doomed = OPP.life_loss(o, 3.0 * left) >= o.life
            p = spare_permanent(g, o)
            if p is None and doomed:
                p = min(o.perms, key=lambda p: p.mv, default=None)
            if o.deck is not None and (p is None or p.role != "other") \
                    and PD.discard(g, o):                     # §0z348
                pass
            elif p is not None:
                leave(g, o, p, "dies")
            elif not (doomed and sacrifice_body(g, o)):
                break
            left, paid = left - 1, paid + 1
        g.m["torment_paid"] += paid
        if left:
            g.deal_pod_damage(3.0 * left, each=False, target=o)


def tap_rocks(g, o) -> None:
    """Its rocks are tapped through its next untap step."""
    if on(g.cfg):
        o.rocks_tapped = float(sum(p.a for p in o.perms if p.role == "mana"))


# --------------------------------------------------------------------------
# Your attack into a Propaganda
# --------------------------------------------------------------------------
def tax_of(o) -> int:
    return sum(p.a for p in o.perms if p.role == "tax")


def can_pay(g, n) -> bool:
    pay = getattr(g, "response_pay", None)
    return n <= 0 or (pay is not None
                      and pay({"gen": n}, dry=True, now=True))


def walker_attack(g, o, group, scale=1.0, cmdr=None):
    """YOU ATTACK A PLANESWALKER of the player you are attacking (508.1b;
    §0z352, `attack_pod_walkers`): of an attack that does not kill the player,
    the fewest attackers, the strongest first, that could take its most loyal
    walker they can finish -- the pod's own rule at yours (`split_for_walker`,
    A5). It still does what every other attacker does: the defending player
    blocks it as before. (walker, the ids of the attackers sent), or None. A
    commander aimed at the player goes at the player."""
    if not group or not on(g.cfg) or not g.cfg.get("attack_pod_walkers", True):
        return None
    if sum(g.power_of(p) for p in group) * scale >= o.life:
        return None
    for w in sorted((p for p in o.perms if p.role == "walker" and p.a > 0),
                    key=lambda p: -p.a):
        sent, power = set(), 0.0
        for p in sorted((p for p in group if p is not cmdr),
                        key=g.power_of, reverse=True):
            if power >= w.a:
                break
            sent.add(id(p))
            power += g.power_of(p)
        if power >= w.a:
            g.m["pod_walker_attacks"] += 1
            return w, sent
    return None


def walker_hit(g, o, w, group, sent, blocks, unblocked) -> float:
    """The damage the attackers `sent` at walker `w` got past the blocks,
    which comes off its loyalty (120.3c) and not off the player's life; at 0 it
    dies (704.5i). Returns it, to be taken off the player's."""
    dmg = 0.0
    if blocks is not None:
        for a, blks in blocks:
            if id(a.perm) in sent and id(a.perm) not in unblocked:
                dmg += OPP.got_through(a, blks)             # trample
    for p in group:
        if id(p) in sent and id(p) in unblocked:
            dmg += max(0, g.power_of(p)) * (2 if OPP.double_strike_of(g, p)
                                            else 1)
    w.a -= int(dmg)
    g.m["pod_walker_damage"] += dmg
    if w.a <= 0 and any(w is p for p in o.perms):
        g.m["pod_walkers_killed"] += 1
        leave(g, o, w, "dies")
    return dmg


def open_defenders(alive) -> list:
    """THE PILOT'S RULE: attack a player behind a Propaganda only when every
    living opponent has one."""
    free = [o for o in alive if not tax_of(o)]
    return free or alive


def affordable(g, attackers) -> list:
    """The attackers you can send: all, unless every living opponent taxes
    them; then the strongest your untapped mana pays for (508.1a, 508.1j)."""
    if not attackers or not on(g.cfg):
        return attackers
    alive = OPP.living(g)
    if not alive or any(not tax_of(o) for o in alive):
        return attackers
    tax = min(tax_of(o) for o in alive)
    n = 0
    while n < len(attackers) and can_pay(g, tax * (n + 1)):
        n += 1
    if n == len(attackers):
        return attackers
    g.m["attackers_taxed_home"] += len(attackers) - n
    keep = {id(p) for p in sorted(attackers, key=g.power_of,
                                  reverse=True)[:n]}
    return [p for p in attackers if id(p) in keep]


def pay_attack_tax(g, groups) -> list:
    """Each taxed defender's group is paid for as it is declared; one the mana
    no longer covers does not attack."""
    out = []
    for o, group in groups:
        tax = tax_of(o) if group else 0
        while group and tax and not can_pay(g, tax * len(group)):
            group = sorted(group, key=g.power_of)[1:]
            g.m["attackers_taxed_home"] += 1
        if tax and group:
            g.response_pay({"gen": tax * len(group)}, now=True)
            g.m["attack_tax_you_paid"] += tax * len(group)
        out.append([o, group])
    return out
