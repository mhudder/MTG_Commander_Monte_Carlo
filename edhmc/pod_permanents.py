"""THE POD'S OTHER PERMANENTS AS OBJECTS (queue item 62, §0z344).

Each opponent's artifacts, enchantments and planeswalkers are cards of its
deck (`pod_decks`): cast for their cost, kept on the battlefield, doing what
their text does for it, and gone when something destroys them. Its mana rocks
are the same objects: one that leaves takes its mana along.

THE JUDGEMENTS, said out loud. A repeating trigger ("whenever ...") goes off
once on each of its controller's turns, never more, so an engine is worth its
upkeep-trigger twin; a planeswalker is a card a turn; nothing of the pod's
that reads as "other" does anything for it. NOT MODELLED: your creatures
attacking the pod's planeswalkers without their text, and an
Equipment's or Aura's bonus while its creature blocks: it is read on its
controller's own attacks, a floor on the pod.

"""

import edhmc.opponents as OPP
import edhmc.pod_statics as SX
from edhmc import pod_decks as PD
from edhmc import pod_tricks as TR
from edhmc import pod_wins as W
from edhmc.decks._pod_bodies import POWER_PER_MANA
from edhmc.decks._pod_mana import POD_LANDS
from edhmc.decks._pod_permanents import EQUIP_COST, NONBASIC_LANDS

class LibCard(str):
    """A card of a library being dealt, as `opponents._opening` reads it --
    "land", "rock", "ramp" or "other" -- with the card it stands for."""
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


# --------------------------------------------------------------------------
# Its turn
# --------------------------------------------------------------------------
def upkeep(g, i) -> None:
    """What its permanents give it this turn, and the rocks its row cast are
    heard as spells. The cards they draw are played in main phase 1
    (`play_drawn`)."""
    o = g.opponents[i]
    if not o.alive:
        return
    drain = made = drawn = 0
    PD.upkeep(g, i)
    for p in list(o.perms):
        if PD.has_text(g, p):       # its own text did it, above
            continue
        if p.role in ("draw", "walker"):
            drawn += 1
        elif p.role == "treasure":
            made += p.a
        elif p.role == "drain":
            drain += p.a
        elif p.role == "tokens":
            _token(g, o, p)
    if drawn:
        PD.draw(g, o, drawn)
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
    if p.b <= 0:
        return
    g.m["pod_perm_tokens"] += 1
    OPP.pod_token(g, o, "Token", p.a, p.b, n=SX.tokens(o, 1))  # §0z347


def body_shift(g, o, extra=None) -> tuple:
    """`opponents.pod_pt_shift`, this opponent's own anthems, its creatures'
    included, and its lords and what its creatures wear (`pod_statics`)."""
    dp, dt = OPP.pod_pt_shift(g)[:2]
    d = o.deck
    if d is not None and extra is None and not d.pumps and not d.worn:
        # Nothing of its own moves a body (most boards, most of the time).
        for p in o.perms:
            c = p.card
            if p.role == "anthem" or (c is not None and "static" in c.effects):
                break
        else:
            for b in o.bodies:
                if b.card is not None and "static" in b.card.effects:
                    break
            else:
                return SX.Shift(dp, dt, ())
    for p in o.perms:
        if p.role == "anthem":
            dp, dt = dp + p.a, dt + p.b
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
    best = max(combat, key=lambda k: bodies[k].power)
    out = bodies
    for p in list(o.perms):
        if p.role not in ("equip", "aura") or not (p.a or p.b):
            continue
        at = next((k for k, b in enumerate(bodies) if b is p.on), None)
        kws = SX.wear(p) if o.deck.statics else None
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
    if p.on is not None:
        o.deck.worn += 1                       # what it granted is gone
    p.on = None
    PD.perm_left(g, o, p, fate)
    if (p.role == "anthem" or p.card is not None and any(
            s[0] == "lord" for s in p.card.statics)):
        OPP.kill_pod_bodies(g, o, lambda b: b.toughness <= 0)
    if fate == "dies":
        hook = getattr(g, "on_pod_permanent_died", None)
        if hook is not None:
            hook(o, p)
    return True


def worth(mv) -> float:
    """A permanent in the wipe gate's unit, a creature's power: what its mana
    would have bought as one."""
    return POWER_PER_MANA * mv


def _your_worth(g, letters) -> float:
    """What a mode takes from you. An artifact token kept as a count is a mana
    or a card not cracked yet: one mana."""
    return worth(OPP.counted_tokens(g) if "A" in letters else 0) + sum(worth(p.card.mv) for p in g.board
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
    if card is None or card.name != "Farewell":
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


TOKEN_SCOPES = ("nonland", "mv2", "artifacts_creatures",
                "artifacts_enchantments")


def sweep(g, card, scope, x=None) -> int:
    """Your sweeper takes them. Returns how many left."""
    if card is not None and OPP.wipe_exiles(g, card):
        fate = "exile"
    else:
        fate = "destroy" if OPP.wipe_destroys(card) else "dies"
    n = sum(leave(g, o, p, fate) for o, p in list(swept(g, card, scope, x))
            if not TR.braced(o, card, creature=False))
    g.m["pod_perms_swept"] += n
    if scope in TOKEN_SCOPES or "A" in modes(g, card):       # §0z380
        n += sum(OPP.rival_treasures_lost(g, o) for o in OPP.living(g)
                 if not TR.braced(o, card, creature=False))
    return n


def gate(g, card) -> tuple:
    """What this sweeper takes besides creatures, (theirs, yours), in the
    wipe gate's unit (`wipe_gate_perms`)."""
    if (card is None or not g.cfg.get("wipe_gate_perms", True)):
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
    """(opponent, permanent) your answer is spent
    on, or None: the dearest of what the pilot finds worth a card
    (`answer_permanents`: "engines", `ENGINES`; "all", any; "off").
    `anything`: this answer costs no card, so any will do (§0z347)."""
    policy = g.cfg.get("answer_permanents", "engines")
    if policy == "off":
        return None
    if anything:
        policy = "all"
    letters = {LETTER[t] for t in reach.types if t in LETTER}
    best, key = None, None
    for i, o in enumerate(g.opponents):
        if not o.alive:
            continue
        if "Creature" in reach.types:  # §0z349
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
    """Your answer `name` takes a creature or permanent of the pod's."""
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
        OPP.piece_exiled(g, o, p, name)                      # §0z269
        g.m["pod_engines_answered"] += 1
        OPP.pod_gift(g, o, name, thing=p)
        return True
    if TR.spared(g, o, p, answer_fate(name, reach), reach.targets):
        return True
    leave(g, o, p, answer_fate(name, reach))
    g.m["pod_perms_answered"] += 1
    OPP.pod_gift(g, o, name, thing=p)
    return True


def destroy_land(g, nonbasic) -> bool:
    """Your "destroy target land" (or nonbasic land) at the opponent with the
    most lands: a source fewer for the rest of the
    game. A nonbasic is there in its share of a real
    deck's lands."""
    t = OPP.pod_turn(g) - 1
    best = max(OPP.living(g), key=lambda o: OPP.pod_lands(g, o, t),
               default=None)
    if best is None:
        return False
    n = OPP.pod_lands(g, best, t)
    if nonbasic:
        n = int(n * NONBASIC_LANDS / POD_LANDS)
    if n < 1:
        return False
    OPP.RZ.lose(g, best)
    g.m["pod_lands_destroyed"] += 1
    return True


def spare_permanent(g, o):
    """What `o` sacrifices when it must lose a nontoken permanent of its
    choice: its cheapest one that does nothing for it, or None."""
    return min((p for p in o.perms if p.role == "other"),
               key=lambda p: p.mv, default=None)


def sacrifice_body(g, o) -> bool:
    """`o` sacrifices its smallest creature. Whether it had one."""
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
            if (p is None or p.role != "other") \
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
    if not group or not g.cfg.get("attack_pod_walkers", True):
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
    if not attackers:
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
