"""
edhmc.opponents — a three-opponent interaction model.

Replaces the previous flat `block_rate` haircut with modelled opponents who
hold removal, counterspells, and board wipes, and who block.

DESIGN NOTE ON RANDOMNESS
-------------------------
Opponent decisions must not break common random numbers. If the opponents drew
from the game RNG, deck A and deck B would consume a different number of
draws as soon as their boards diverged, and every subsequent roll would
decorrelate — destroying the variance reduction that makes a one-card swap
measurable at all.

So opponents get their own RNG stream, seeded identically for A and B, and the
entire game's worth of rolls is pre-generated into a fixed grid at setup. Slot
(turn, opponent, k) holds the same number in both branches no matter how the
boards differ. The opponents therefore "draw the same hands" in A and B, and
only *respond* differently.
"""

from __future__ import annotations

import bisect
import itertools
import math
import random
import re
import functools
from contextlib import contextmanager
from collections import namedtuple
from dataclasses import dataclass, field

# GENERATED from Scryfall by tools.removal_census: the destroy share per
# kind of pod answer (§0z87). In every cache fingerprint.
from edhmc.decks import _removal
from edhmc.decks import _evasion
from edhmc.decks._pod_bodies import MEAN_SWING
from edhmc.decks._pod_mana import POD_GIFTS
from edhmc import pod_permanents as PP            # §0z344; it reads this module
from edhmc import stack as ST                     # §0z345; so does this
from edhmc import pod_kills as KL                 # §0z346; and this
from edhmc import pod_decks as PD                 # §0z348; and this
from edhmc import pod_colours as CO               # §0z354, §0z355
from edhmc import pod_statics as SX               # §0z360; so does this
from edhmc import pod_prices as PR                # §0z396
from edhmc import pod_events as EV                # §0z357; reads this module
from edhmc import pod_theft as TH                 # §0z356; so does this
from edhmc import pod_tricks as TR                # §0z363; so does this
from edhmc import pod_wins as W                  # §0z374; so does this
from edhmc import pod_combats as CB               # §0z365; and this
from edhmc import pod_razing as RZ                # §0z366; and this
from edhmc import pod_poison as PO                # §0z367; and this
from edhmc import pod_gifts as GF                 # §0z368; and this
from edhmc import pod_yokes as YO                 # §0z382; and this
from edhmc import timesifter as SIFT              # §0z364; so does this
from edhmc import keywords as KW                  # §0z393; so does this
from edhmc import attach as AT                    # §0z400; so does this

# Asked of a card's types in one question, not two (`tools.replay`): an instant
# and the sorcery an ablation blanks it with answer it alike.
INSTANT_SORCERY = frozenset({"Instant", "Sorcery"})


def at_once(step):
    """Everything `step(g, ...)` kills dies together: the triggers wait until
    it is done (510.2, 603.3). One that resolved inside a combat would kill a
    creature the combat still counts by its place."""
    @functools.wraps(step)
    def run(g, *args, **kw):
        if getattr(g, "deaths_waiting", None) is not None:
            return step(g, *args, **kw)
        g.deaths_waiting = []
        try:
            out = step(g, *args, **kw)
        finally:
            waiting, g.deaths_waiting = g.deaths_waiting, None
        for trigger, about in waiting:
            trigger(*about)
        return out
    return run

# `make_pod` draws one roll from this range (the turn an opponent once won on)
# and reads it nowhere (§0z374), so that every later roll stays where it was.
OLD_CLOCK = {2: (13, 18), 3: (10, 14), 4: (8, 12)}

# ---------------------------------------------------------------------------
# Archetypes
# ---------------------------------------------------------------------------
# A bracket says how POWERFUL an opponent is; its archetype, what KIND of deck
# it plays: `pod_decks` deals it a real deck of that class, and its attack
# reads its `power` multiplier. The multipliers are normalised so their
# WEIGHTED MEAN is exactly 1: archetypes add variance between pods, not
# strength. The raw numbers and the mix are judgement
# (cfg["archetype_weights"] overrides the mix).
ARCHETYPE_WEIGHTS = {"aggro": 0.25, "midrange": 0.40, "control": 0.25,
                     "combo": 0.10}

_POWER_RAW = {"aggro": 1.35, "midrange": 1.0, "control": 0.80, "combo": 0.70}
ARCHETYPE_POWER = {a: v / sum(ARCHETYPE_WEIGHTS[k] * _POWER_RAW[k]
                              for k in _POWER_RAW)
                   for a, v in _POWER_RAW.items()}


def pick_archetype(roll: float, weights=None) -> str:
    """Choose an archetype from a single pre-rolled uniform, so CRN survives."""
    w = weights or ARCHETYPE_WEIGHTS
    acc = 0.0
    for name, weight in w.items():
        acc += weight
        if roll < acc:
            return name
    return list(w)[-1]


N_SLOTS = 8          # random slots per opponent per turn
N_COUNTER_SLOTS = 10  # spells we might cast in one turn


@dataclass
class Opponent:
    bracket: int
    archetype: object = None            # None: archetypes are off
    creatures: float = 0.0
    life: float = 40.0
    alive: bool = True
    # Rendmaw gives EVERY player a goaded 2/2 flying Bird on each trigger.
    # Kept separate from `creatures`: they are yours to goad, not its deck's.
    goaded_birds: float = 0.0
    # Combat damage YOUR COMMANDER has dealt this player (CR 104.3j: 21 or
    # more from the same commander and they lose). §0z65.
    cmdr_damage: float = 0.0
    # SELENIA'S CURSE (Mystery Booster Commander Edition, §0z74): "If
    # enchanted player would lose life, they lose twice that much life
    # instead." A replacement on this player's LIFE LOSS, so it is read by
    # `life_loss()` at every place an opponent's life goes down, and by
    # nothing else. The token is LEGENDARY and you only ever control one, so
    # this is a flag and not a count.
    cursed: bool = False
    # ITS CREATURES (`PodBody`), and how many: `pod_bodies` cuts the list to the
    # count where a path took one from the count alone.
    bodies: list = field(default_factory=list)
    # A2 (§0z199, `you_block`): `body_tapped[k]` -- body k attacked on this
    # opponent's turn and stays tapped until its next untap step (502.3), so
    # it does not block on yours. Kept beside `bodies` by `pod_bodies` and
    # `kill_pod_bodies`, the only two writers; a shorter list reads untapped.
    body_tapped: list = field(default_factory=list)
    # §0z347: the bodies that entered on this opponent's OWN turn before its
    # combat -- its token makers', your answer's Beast -- which cannot attack
    # until its next (302.6). Emptied at its untap step.
    sick: list = field(default_factory=list)
    # Turns it has had more than the rounds say: 1 if it is seated before you
    # (§0z362).
    ahead: int = 0
    # Its mana on each of its turns, a `PodMana` row a turn
    # (`pod_decks.note_row`).
    mana_rows: tuple = ()
    # The mana this opponent has untapped now (§0z237).
    mana_left: float = 0.0
    # §0z241 (`pod_gifts`): lands your removal handed it (each a source on
    # every later turn) and the Treasures it holds (one-shot, 111.10a).
    gift_lands: float = 0.0
    treasures: float = 0.0
    # §0z291: lands your edict made it sacrifice (`pod_edict`).
    # ITEM 52, PART A (§0z246): the spells this opponent has cast THIS turn
    # (`cast_turn` names the turn: the game turn and the seat, or "you"),
    # and the Rhystic Study triggers of its own turn, settled at its end
    # step from what it has left over (`settle_pod_taxes`).
    cast_turn: tuple = ()
    yoke: str = ""          # what Angelic Arbiter leaves it (`pod_yokes`)
    casts: int = 0
    cast_card: object = None           # the card just cast, if it is one
    rhystic_pending: int = 0
    # Does it hold its flash commander, to cast at the end of the turn before
    # its own (`pod_decks.flash_in`)?
    flash_commander: bool = False
    # ITEM 62 (§0z341, `pod_commanders`): its commander -- a `PodBody` with
    # `cmdr` set, or None -- how often it
    # has been cast from the command zone (903.8), and the combat damage it
    # has dealt you and, by victim, that rivals' commanders have dealt THIS
    # player (903.10a: 21 from one commander loses the game).
    commander: object = None
    cmdr_casts: int = 0
    cmdr_to_you: float = 0.0
    poison: int = 0                                 # §0z367
    rival_cmdr: dict = field(default_factory=dict)
    # Its artifacts, enchantments and planeswalkers on the battlefield
    # (`pod_permanents.PodPerm`, §0z344), and the mana its rocks tapped for one
    # turn would have made.
    perms: list = field(default_factory=list)
    rocks_tapped: float = 0.0
    # Its library, hand, graveyard and lands (`pod_decks.Deck`, §0z348).
    deck: object = None
    commander_away: bool = False        # stolen (§0z356)
    # §0z363 (`pod_tricks`): "life" or "ring", what protects it until its next
    # turn; what phased out; and its answer to your sweeper on the stack.
    shield: object = None
    pt_base: dict = field(default_factory=dict)     # `_shift_body`
    phased: object = None
    braced: object = None

    @property
    def power(self) -> float:
        """How hard its creatures attack, by its archetype."""
        return 1.0 if self.archetype is None else ARCHETYPE_POWER[
            self.archetype]


def make_pod(cfg: dict, seed: int) -> tuple[list[Opponent], list, list]:
    """Build the pod and pre-roll every random number it will ever need."""
    r = random.Random(seed ^ 0x5EED)          # dedicated stream
    brackets = cfg.get("pod_brackets", (2, 3, 4))
    # Only consume randomness when archetypes are ON, so the disabled path
    # draws the identical stream it always did and old numbers reproduce.
    use_arch = cfg.get("archetypes", False)
    arch_weights = cfg.get("archetype_weights") or ARCHETYPE_WEIGHTS
    opps = []
    for b in brackets:
        # Was it blue, and once, below, the turn this opponent won on
        # (§0z374). Nothing reads either; the draws stay, so every roll after
        # them is the one it always was.
        r.random()
        arch = pick_archetype(r.random(), arch_weights) if use_arch else None
        opps.append(Opponent(
            bracket=b, archetype=arch,
            life=float(cfg.get("starting_life", 40))))
        r.randint(*OLD_CLOCK[b])

    # THE GRID IS SIZED INDEPENDENTLY OF THE HORIZON (§0z93). It used to be
    # `turns + 2` rows, and the counter rolls are drawn AFTER the main rolls,
    # so a T10 game and a T20 game on the same seed met different counter
    # rolls -- and a T10 game was not the first ten rounds of the T20 one.
    # With `pod_grid_rounds` (20) rows or more it is, which is what lets one
    # T20 run report T10 as well (`engine.Snapshots`). Same distributions,
    # so this resamples T10 rather than changing the model; T20 and above
    # are bit-identical. 0 restores the horizon-sized grid.
    turns = max(cfg.get("turns", 10), cfg.get("pod_grid_rounds", 20)) + 2
    rolls = [[[r.random() for _ in range(N_SLOTS)] for _ in opps]
             for _ in range(turns)]
    counter_rolls = [[[r.random() for _ in opps] for _ in range(N_COUNTER_SLOTS)]
                     for _ in range(turns)]
    PD.deal(cfg, seed, opps)
    return opps, rolls, counter_rolls


# ---------------------------------------------------------------------------
# The pod's creatures as bodies
# ---------------------------------------------------------------------------
# One creature of the pod's: a played card (`card`, `pod_decks.Card`), a token,
# or its controller's commander (`cmdr`). `utility` stays home from combat;
# `reach` can block a flier, and `reach_only` says that is reach and not
# flying; `mana` taps for mana; `kw` is its combat keywords; `kin` its
# creature types.
PodBody = namedtuple("PodBody", "toughness mv black power utility reach mana "
                                "kw reach_only cmdr ward card kin",
                     defaults=(False, 0, False, False, False,
                               frozenset(), False, False, None, None, ()))




def _running(rows) -> list:
    """[(weight, row)] as [(running total, row)]."""
    out, run = [], 0
    for n, row in rows:
        run += n
        out.append((run, row))
    return out


def _weighted(running, r):
    u = r.random() * running[-1][0]
    return running[bisect.bisect_right(running, u, key=lambda x: x[0])][1]


def hardy_body(b) -> bool:
    """Does destruction leave this body (702.12b)?"""
    return "indestructible" in b.kw


def real_body(row, cmdr=False) -> "PodBody":
    """A creature's census row (`decks/_pod_decks.py`) as a body."""
    mv, p, t, fly, reach, black, kws, taps, home, ward = row
    return PodBody(t, mv, black, p, home, fly or reach, taps, frozenset(kws),
                   bool(reach and not fly), cmdr, ward)


# POD_V4 IS THE DEFAULT POD (§0z140, the owner, 2026-10-15). Item 24's
# changes 1-3, read in ONE place: every read of these knobs goes through
# `pod_knob`, so the default cannot be said twice (§0u).
# `experiment.POD_PRE_V4` turns them off.
POD_DEFAULTS = {
    "pod_threats": True,
    "pod_responses": True,
    # ITEM 44'S COMBAT (§0z204): your attackers die to the pod's blockers
    # (§0z198), you block and the pod declares its attacks (§0z199), rivals
    # lose life to each other (§0z200), and the pod keeps blockers home
    # (§0z202). `experiment.POD_PRE_COMBAT` turns them off.
    "attacker_deaths": True,
    "you_block": True,
    "rival_combat": True,
    "pod_hold_back": True,
    # ITEM 45 (§0z222): the pod attacks your walkers, and holds an answer
    # only to gain by it.
    "pod_attacks_walkers": True,
    # §0z353-§0z357 (the owner, 2026-12-22: "fix those gaps"): it counters a
    # rival's spell as it does yours, needs the colours its cards cost
    # (`edhmc.pod_colours`), and its abilities trigger each time (`pod_events`).
    "pod_rivals_counter": True,
    "pod_coloured_mana": True,
    "pod_event_triggers": True,
    # 103.1: the starting player is chosen at random. None rolls your seat;
    # 0 to 3 is a seat, 0 going first (§0z362).
    "your_seat": None,
    # What their cards do by being there (`pod_statics`, §0z360).
    "pod_static_text": True,
    # §0z363, `pod_tricks` and `pod_copies`: rituals, untapped lands and mana
    # creatures that make more than one; spells that are free with a commander
    # or for a card; protection spells; overruns and what a creature gets as it
    # attacks; extra turns; free sacrifice outlets; copies, blinks and mass
    # reanimation; sizes that count, doubled damage, "enters tapped" and
    # proliferate; and hands whose lands cast nothing thrown back.
    "pod_mana_text": True,
    "pod_free_spells": True,
    "pod_protects": True,
    "pod_overruns": True,
    "pod_alpha_strikes": True,      # an attack that kills as its board stands
    "pod_extra_turns": True,
    "pod_sac_outlets": True,
    "pod_copies": True,
    "pod_extra_combats": True,                    # §0z365
    "pod_destroys_lands": True,                   # §0z366
    "pod_poison": True,                           # §0z367
    "pod_gives": True,                            # §0z368
    "pod_saves_in_combat": True,                  # §0z368
    "pod_more_statics": True,
    "pod_colour_mulligans": True,
}


def pod_knob(cfg, name):
    return cfg.get(name, POD_DEFAULTS[name])


NO_SHIFT = (0, 0, ())


def pod_pt_shift(g) -> tuple:
    """A STATIC power/toughness change to every creature the pod controls
    (§0z268): the game's optional `pod_static_pt()` -- shilgengar's Elesh
    Norn, (-2, -2) -- else none."""
    hook = getattr(g, "pod_static_pt", None)
    return (*hook()[:2], ()) if hook is not None else NO_SHIFT


def turn_stamp(g) -> tuple:
    """Which turn it is: yours (an extra one is another), or a seat's."""
    return g.turn, getattr(g, "pod_seat", None), g.m.get("extra_turns_taken", 0)


def until_end_of_turn(g, n, card=None, theirs=True, mine=None) -> None:
    """"... get -N/-N until end of turn", on what it did not kill (§0z402):
    the pod's creatures (`theirs`; an opponent whose answer `braced` them
    aside), and those of yours in `mine`. Only what was there as it resolved
    (611.2c), which is why it is asked at once and names each creature. Theirs
    is a pump of their own (`Deck.pumps`, over as the turn is, 514.2); yours is
    read by every engine's `power_of` and `toughness_of` (`shrunk_to`)."""
    if n <= 0:
        return
    for o in living(g) if theirs else ():
        if TR.braced(o, card):
            continue
        bodies = pod_bodies(g, o)
        if bodies and getattr(o, "deck", None) is not None:
            was = tuple(getattr(o, "pt_base", {}).get(id(b), (b, b))[1]
                        for b in bodies)
            o.deck.pumps.append(("pump", -n, -n, (), "those", was))
            g.m["pod_shrunk"] += len(was)
    ids = {id(p) for p in mine or () if is_creature_now(g, p)
           and any(p is q for q in g.board)}
    if ids:
        now = turn_stamp(g)
        kept = g.own_shrink[1] if g.own_shrink and g.own_shrink[0] == now else {}
        g.own_shrink = (now, {i: kept.get(i, 0) + (n if i in ids else 0)
                              for i in ids | set(kept)})
        g.shrunk_on = g.turn
        g.m["own_shrunk"] += len(ids)


def shrunk_to(g, perm, v, floor=-99) -> int:
    """`v`, a power or toughness of your creature `perm`, less what
    `until_end_of_turn` took from it. Every engine's `power_of` (`floor` 0:
    less than that deals no damage either, 510.1a) and `toughness_of` end
    here."""
    s = g.own_shrink
    if not s or s[0] != turn_stamp(g):
        return v
    n = s[1].get(id(perm), 0)
    return max(floor, v - n) if n else v


def _shift_body(o, base, shift, worn=()):
    """`base` under `shift`, power floored at 0 (a negative power deals no
    damage, 510.1a); the original kept on `o.pt_base` to come back when the
    shift ends -- keyed by id, the shifted body held so the id stays its
    (§0z98)."""
    dp, dt, kws = SX.shifted(o, base, shift, worn)              # §0z360
    b = base._replace(power=max(0, base.power + dp),
                      toughness=base.toughness + dt)
    if kws:
        b = b._replace(kw=b.kw | kws)
        if "flying" in kws:
            b = b._replace(reach=True, reach_only=False)
    o.pt_base[id(b)] = (b, base)
    return b


def _reshift(o, shift) -> None:
    """Every body on `o`'s battlefield from its old shift to `shift`, in
    place: the list's order, and `body_tapped` beside it, are unchanged."""
    if not hasattr(o, "pt_base"):
        o.pt_base = {}
    worn = SX.worn_by(o)
    for i, b in enumerate(o.bodies):
        base, kws = o.pt_base.pop(id(b), (b, b))[1], worn.get(id(b), ())
        same_body(o, i, base if shift == NO_SHIFT and not kws
                  else _shift_body(o, base, shift, kws))
    o.pt_shift = shift


def state_based(g) -> None:
    """704.5f, both sides of the table: a creature whose toughness is 0 or
    less goes to the graveyard. Asked as each phase of your turn and each
    opponent's turn ends, which is later than the rules' "at once" and in time
    for the next combat (§0z389). It was asked of an opponent once a turn, of
    you never: Greensleeves lived on with no land. Asked again while one dies
    (704.3): a lord's death shrinks the rest."""
    if g.kw is not None:
        KW.settle(g)                                             # §0z393
    for _ in range(10):
        if not [o for o in g.opponents
                if o.alive and o.bodies and SX.shrunk(g, o)]:
            break
    clamped = AT.bearer(g, AT.CLAMP) if g.has(AT.CLAMP) else None
    small = [p for p in g.board if (p.card.toughness <= 0 or p.counters < 0
                                    or p is clamped or g.shrunk_on == g.turn)
             and is_creature_now(g, p) and g.toughness_of(p) <= 0]
    if small:
        with simultaneous(g):
            for p in small:
                g.m["died_of_no_toughness"] += 1
                destroy(g, p, destroys=False)
        if g.kw is not None:
            KW.settle(g)


def same_body(o, k, new) -> None:
    """Body `k` of `o` is now `new`, the same creature at another size: what it
    wears stays on (§0z344), and it is as summoning-sick as it was."""
    old, o.bodies[k] = o.bodies[k], new
    for p in o.perms:
        if p.on is old:
            p.on = new
    for where in (o.sick, *(o.deck.struck)):
        for j, b in enumerate(where):
            if b is old:
                where[j] = new


def pod_bodies(g, o) -> list:
    """This opponent's creatures. When the count falls by a path that names
    no body (an elimination), the newest leave first. Callers read; they kill
    through `kill_pod_bodies`.

    Every body is read under the game's static shift (`pod_pt_shift`,
    §0z268): the ones on the battlefield when it changes, here, and each new
    one by what puts it there (`pod_decks.enter`, `pod_token`)."""
    shift = PP.body_shift(g, o)
    if shift != getattr(o, "pt_shift", NO_SHIFT):
        _reshift(o, shift)
    n = int(o.creatures + 1e-9)
    del o.bodies[n:]
    del o.body_tapped[n:]                     # §0z199: the flags follow
    return o.bodies


def exile_greatest_power(g, o):
    """Opponent `o` exiles "a creature with the greatest power among
    creatures that player controls" (Olórin's Searing Light; item 56,
    §0z284), under `pod_bodies`: that body leaves, and the count with it.
    EXILE, NOT DEATH: no `on_pod_creature_deaths` (the hook
    `kill_pod_bodies` tells). A tie is the player's choice; the model reads
    only power, so the first. Returns the body, or None when `o` has no
    whole creature (a fraction of the count is not a creature)."""
    bodies = pod_bodies(g, o)
    if not bodies:
        return None
    k = max(range(len(bodies)), key=lambda i: bodies[i].power)
    body = _body_leaves(o, k)
    g.m["pod_bodies_exiled"] += 1
    return body


def _body_leaves(o, k):
    """Body k of `o` leaves the battlefield (not a death), the count with
    it. Returns the body."""
    body = o.bodies[k]
    del o.bodies[k]
    if k < len(o.body_tapped):
        del o.body_tapped[k]                  # §0z199: the flags follow
    o.creatures = max(0.0, o.creatures - 1)
    return body


def bounce_target(g, o, combo_only=False):
    """What a pilot returns to `o`'s hand with "target nonland permanent that
    player controls" (Venser, Visionary Traveler, §0z347): its dearest
    creature or permanent -- the mana it must spend again -- or, under
    `combo_only`, one its combo needs (§0z374). ("body", k), ("perm", p) or
    None. One whose ward you cannot pay is not chosen."""
    if combo_only:
        return next(
            ((kind, k if kind == "body" else x) for kind, where in (
                ("body", pod_bodies(g, o)), ("perm", o.perms))
             for k, x in enumerate(where) if W.hot(g, o, x)
             and (kind == "perm" or aimable(g, x))), None)
    best = [(p.mv, 1, "perm", p) for p in o.perms]
    best += [(b.mv, 0, "body", k) for k, b in enumerate(pod_bodies(g, o))
             if aimable(g, b)]
    top = max(best, key=lambda t: t[:2], default=None)
    return None if top is None or top[0] <= 0 else top[2:]


def bounce_one(g, o) -> bool:
    """`bounce_target`'s pick -- the card its combo needs, if it has one out
    (§0z376) -- goes to `o`'s hand, its ward paid, and is cast again from
    there."""
    pick = bounce_target(g, o, combo_only=True) or bounce_target(g, o)
    if pick is None:
        return False
    kind, x = pick
    if kind == "perm":
        PP.leave(g, o, x, "hand")
    else:
        if not pay_ward(g, o.bodies[x]):
            return False
        PD.to_hand(g, o, _body_leaves(o, x))
    g.m[f"bounced_{kind}"] += 1
    return True


def bounce_nonland(g) -> int:
    """"Return each nonland permanent you don't control to its owner's hand"
    (Cyclonic Rift, overloaded, §0z389). Returns how many."""
    n = 0
    for o in living(g):
        for b in list(pod_bodies(g, o)):
            k = next((k for k, x in enumerate(o.bodies) if x is b), None)
            if k is not None:
                PD.to_hand(g, o, _body_leaves(o, k))
                g.m["pod_bodies_bounced"] += 1
                n += 1
        for p in list(o.perms):
            if any(q is p for q in o.perms) and PP.leave(g, o, p, "hand"):
                n += 1
    return n


def nonland_worth(g) -> float:
    """The mana value of every nonland permanent the living opponents have."""
    return float(sum(x.mv for o in living(g)
                     for x in [*pod_bodies(g, o), *o.perms]))


def bounce_greatest_mv(g, o) -> bool:
    """§0z291, Summon: Valefor I: "Each opponent chooses a creature with the
    greatest mana value among creatures they control. Return those
    creatures to their owners' hands." Did `o` have one?"""
    bodies = pod_bodies(g, o)
    if not bodies:
        return False
    k = max(range(len(bodies)), key=lambda i: bodies[i].mv)
    PD.to_hand(g, o, _body_leaves(o, k))
    g.m["pod_bodies_bounced"] += 1
    return True


def exile_permanent(g, perm) -> bool:
    """Your permanent is EXILED from the battlefield by your own sweeper
    (§0z323, Farewell, `wipe_exiles`): it leaves without dying -- no
    `g.dying`, no `on_creature_death`, no graveyard, none of `destroy`'s
    after-death hooks; indestructible does not save it. The commander goes
    to the command zone by `destroy`'s rule (CR 903.9a, tax +2); a nontoken
    card goes to the engine's exile pile if it keeps one (`g.exile`, the
    Saga engine's), else leaves the game's zones. The engine's optional
    `on_creature_exiled(n)` hook is told, as `piece_exiled` tells it."""
    if not leave_undying(g, perm, "exile"):
        return False
    g.m["own_exiled"] += 1
    return True


def leave_undying(g, perm, to: str) -> bool:
    """Your permanent leaves the battlefield WITHOUT dying (700.4: dying is
    going to a graveyard from it), `to` "exile", "hand" or "library" -- your
    own Farewell's (`exile_permanent`) and, since §0z340, the pod's exile,
    bounce and tuck (`destroy`). No `g.dying`, no `on_creature_death`, no
    graveyard, none of `destroy`'s after-death hooks.

      a token           ceases to exist (111.7)
      your commander    the command zone, tax +2: 903.9a for exile, and for
                        a hand or a library 903.9b's "may", which this pilot
                        always takes -- no engine casts one from the hand
      "exile"           the engine's exile pile if it keeps one (`g.exile`),
                        else out of the game's zones; `on_creature_exiled`
      "library"         shuffled in (Chaos Warp). The card its owner reveals
                        and may put in play is NOT modelled: a floor for you

    The optional hook `exiled_if_it_leaves(perm)` turns a bounce or a tuck
    into an exile (rendmaw's Whip of Erebos: "If it would leave the
    battlefield, exile it instead of putting it anywhere else")."""
    if perm not in g.board:
        return False
    creature = is_creature_now(g, perm)
    instead = getattr(g, "exiled_if_it_leaves", None)
    if to != "exile" and instead is not None and instead(perm):
        to = "exile"
    g.board.remove(perm)
    if to != "exile":
        # A new object (400.7): a finality counter kept by CARD (shilgengar's
        # `finality`) does not come back with it from the hand or library.
        marked = getattr(g, "finality", None)
        if isinstance(marked, set):
            marked.discard(id(perm.card))
    if perm.card is g.commander:
        g.commander_cast = False          # back to the command zone
        g.commander_tax += 2
    elif perm.is_token:
        left = getattr(g, "on_token_left", None)
        if left is not None:
            left(perm)
    elif to == "hand":
        g.hand.append(perm.card)
    elif to == "library":
        from edhmc.engine import crn_shuffle
        g.library.append(perm.card)
        crn_shuffle(g, "pod_tuck", g.library)
    else:
        pile = getattr(g, "exile", None)
        if isinstance(pile, list):
            pile.append(perm.card)
    hook = getattr(g, "on_creature_exiled", None)
    if creature and to == "exile" and hook is not None:
        hook(1)
    return True


def at_places(places):
    """Which bodies die, by PLACE, for `kill_pod_bodies`: a body is a tuple a
    pump replaces, so it has no identity to ask for. One that arrived after
    the places were read (a token an attack trigger made, §0z370) stands
    behind them and lives. It was a list of flags that ran out there, and the
    `StopIteration` ended a worker pool's stream as if it were finished."""
    k = itertools.count()
    return lambda b: next(k) in places


def kill_pod_bodies(g, o, dies=None, exiled=False, destroy=False) -> int:
    """Kill this opponent's bodies that `dies(body)` names -- every one when
    `dies` is None, and then the count goes to 0 exactly, as every sweeper
    always set it. Each death is an event: the engine's optional
    `on_pod_creature_deaths(o, n)` hook is told (Massacre Wurm, Blood Artist,
    Revel in Riches...). Returns how many died.

    `exiled` (§0z323, Farewell's "Exile all creatures"): the bodies leave
    the battlefield WITHOUT dying -- removed and counted alike, but no death
    event, so no Blood Artist and no Kalitas replacement (it replaces dying);
    counted under `pod_bodies_exiled`, not `pod_bodies_killed`.

    `destroy` (§0z343): the effect DESTROYS or deals damage, so an
    indestructible body stays (702.12b, 704.5g). -X/-X, exile and a
    sacrifice take it like any other. A death in combat is judged where the
    blocks are (`_Atk.hardy`, `_Blk.hardy`)."""
    bodies = pod_bodies(g, o)
    if destroy and any(hardy_body(b) for b in bodies):
        named = dies
        g.m["pod_bodies_spared"] += sum(
            1 for b in bodies if hardy_body(b) and (named is None or named(b)))

        def dies(b):
            return not hardy_body(b) and (named is None or named(b))

        if named is None:
            o.creatures = float(len(bodies))      # the fraction goes, as below
    if dies is None:
        gone, n = bodies, len(bodies)
        o.bodies = []
        o.body_tapped = []
        o.creatures = 0.0
    else:
        flags = [bool(dies(b)) for b in bodies]
        keep = [b for b, f in zip(bodies, flags) if not f]
        gone = [b for b, f in zip(bodies, flags) if f]
        n = len(gone)
        o.body_tapped = [t for t, f in zip(o.body_tapped, flags) if not f]
        o.bodies = keep
        o.creatures = max(0.0, o.creatures - n)
    # Optional protocol hook (§0z400): "if a nontoken creature an opponent
    # controls would die, instead exile it" -- those it takes, of `gone`.
    instead = getattr(g, "exile_instead", None)
    if n and not exiled and instead is not None:
        taken = instead(o, gone)
        if taken:
            g.m["pod_bodies_exiled"] += len(taken)
            PD.exiled(g, o, taken)
            gone = [b for b in gone if not any(b is t for t in taken)]
    if n and exiled:
        g.m["pod_bodies_exiled"] += n
        hook = getattr(g, "on_creature_exiled", None)      # §0z400
        if hook is not None:
            hook(n)
        PD.exiled(g, o, gone)
    elif gone:
        g.m["pod_bodies_killed"] += len(gone)
        hook = getattr(g, "on_pod_creature_deaths", None)
        if hook is not None:
            hook(o, len(gone))
        PD.died(g, o, gone)
    return n


# ---------------------------------------------------------------------------
# What your answers read of a target
# ---------------------------------------------------------------------------
# A body or a permanent of an opponent's as a spot answer sees it
# (`pod_wins.view`): its type, size and cost, whether destruction leaves it
# (`hardy`), what its ward costs, and the `PodBody` it is, if it is one.
ThreatPiece = namedtuple("ThreatPiece", "type toughness mv hardy ward body",
                         defaults=(False, None, None))


# ---------------------------------------------------------------------------
# The pod's opening hands, and its mana turn by turn
# ---------------------------------------------------------------------------
# Seven cards (903.7); THE OWNER'S MULLIGAN RULE (2026-11-20): keep 2-5 lands
# in the first seven, else the FREE mulligan (103.5c); after it keep any hand
# with at least 2 lands, else mulligan again, never below five cards -- each
# counted mulligan bottoms one card (103.5), a land if the hand holds more
# than four. `PodMana` is a row a turn (`pod_decks.note_row`).
PodMana = namedtuple("PodMana", "lands rocks sources spare")
POD_HAND = 7
POD_MIN_HAND = 5
FREE_MULLIGANS = 1    # 103.5c: in multiplayer the first one is free, yours too (§0z340)


def _bottom(hand: list, k: int) -> tuple:
    """A counted mulligan's `k` cards to the bottom (103.5): lands if the
    hand holds more than four, else spells -- the pilot's judgement."""
    hand = list(hand)
    out = []
    for _ in range(k):
        lands = [c for c in hand if c == "land"]
        pick = ("land" if len(lands) > 4 else
                next((c for c in ("other", "ramp", "rock") if c in hand),
                     "land"))
        out.append(hand.pop(hand.index(pick)))     # the card itself, §0z344
    return hand, out


def opening_hand(r, template, playable=None) -> tuple:
    """(hand, library) under the owner's mulligan rule (2026-11-20), the
    library in draw order. `r` shuffles. `playable`: of a hand with the lands
    for it, does it do anything (§0z363)?"""
    for k in range(0, POD_HAND - POD_MIN_HAND + 2):
        lib = list(template)
        r.shuffle(lib)
        hand, rest = lib[:POD_HAND], lib[POD_HAND:]
        counted = max(0, k - FREE_MULLIGANS)  # 103.5c: the first is free
        lands = hand.count("land")
        last = POD_HAND - counted <= POD_MIN_HAND
        keep = (2 <= lands <= 5) if k == 0 else (lands >= 2 or last)
        if keep and playable is not None and not last:
            keep = playable(hand)
        if keep:
            hand, bottom = _bottom(hand, counted)
            return hand, rest + bottom
    raise AssertionError("unreachable: the last hand is always kept")


def pod_mana_row(g, o, t=None):
    """Opponent `o`'s mana on its turn `t` (default the pod's turn now,
    `pod_turn`): a `PodMana` row. ON YOUR TURN t the opponent has had t-1 turns
    (§0z234): a reader there asks for row t-1."""
    rows = o.mana_rows
    t = pod_turn(g) if t is None else t
    t += o.ahead                 # its own turns, one more than the rounds
    return rows[max(0, min(t, len(rows) - 1))]


# ---------------------------------------------------------------------------
# What the pod's lands and mana are, for your cards that read them
# ---------------------------------------------------------------------------
def pod_land_counts_on(g) -> bool:
    """QUEUE ITEM 56 (§0z284, `pod_land_counts`, ON since §0z359): do
    the cards that read an opponent's LANDS -- Land Tax (karlov, lorehold;
    `engine.land_tax`) and Polluted Bonds (karlov's candidate) -- read the
    pod's own land drops (`land_drops`, §0z236) in place of
    `opp_land_plateau`, one land a round until 8? Needs the pod's mana
    model, which is where the land drops live."""
    return (bool(g.cfg.get("pod_land_counts", True))     # item 56, §0z284
            and g.cfg.get("opponents", True))


def pod_lands(g, o, t: int) -> float:
    """The lands opponent `o` controls at the end of its turn `t`: its
    deck's and the lands your removal gave it (`gift_lands`, §0z241). ON YOUR
    TURN t it has had t-1 turns (`pod_mana_row`): a reader there asks for
    t-1."""
    return pod_mana_row(g, o, max(0, t)).lands + o.gift_lands


def pod_lands_dropped(g, o, t: int) -> int:
    """How many lands entered under `o`'s control on its own turn `t`: its
    land drop and its land ramp, the row's growth over the turn before
    (`gift_lands` is in both and cancels: a gift enters on YOUR turn,
    `pod_gift`'s hook). 0 past the pre-rolled rounds."""
    if t <= 0:
        return 0
    return int(round(pod_lands(g, o, t) - pod_lands(g, o, t - 1)))


def pod_tokens_given(g, o, card_name: str, announce: bool = True,
                     heard: bool = True, rolled=None) -> int:
    """§0z347: your `card_name` creates its creature token under `o`'s
    control -- Beast Within's Beast, Generous Gift's and Terastodon's
    Elephant, Swan Song's Bird -- the size and number its text says
    (`_evasion.POD_TOKENS`, generated). `rolled` is the die's result where
    the text is a table (Contraband Livestock). Returns how many."""
    row = _evasion.POD_TOKENS.get(card_name)
    if row is None or o is None or not o.alive:
        return 0
    if isinstance(row[0], tuple):
        if rolled is None:
            return 0                        # its caller rolls, then asks
        row = next(r for top, r in row if rolled <= top)
    n, p, t, fly, kind = row
    pod_token(g, o, kind, p, t, fly, n, announce, heard)
    g.m["pod_tokens_given"] += n
    return n


MOST_BODIES = 1000          # creatures of one opponent past which no token comes


def pod_token(g, o, kind, p, t, fly=False, n=1, announce=True,
              heard=True, kin=()) -> None:
    """`n` `p`/`t` creature tokens enter under `o`'s control: bodies of their
    own, not the next of its pool, which it would have had to pay for. One
    of 1 power stays home unless it flies. On `o`'s own turn it is sick
    (302.6), and every caller there comes before its combat. `announce`
    tells `pod_tokens_enter` (Kambal), `heard` the count's own hook
    (`bodies_entered`). `MOST_BODIES` is a bound on memory, not a rule: 34
    doublers (a copied Exalted Sunborn) made 2^34 Gnomes (§0z388)."""
    before = o.creatures
    bodies = pod_bodies(g, o)
    n = min(n, max(0, MOST_BODIES - len(bodies)))
    shift = PP.body_shift(g, o)
    seat = getattr(g, "pod_seat", None)
    for _ in range(n):
        body = PodBody(t, 0, False, p, p <= 1 and not fly, fly, kin=kin)
        if shift != NO_SHIFT:
            body = _shift_body(o, body, shift)
        bodies.append(body)
        if seat is not None and g.opponents[seat] is o \
                and "haste" not in body.kw:
            o.sick.append(body)
    o.creatures += n
    PR.did(o, "toked", n)
    hook = getattr(g, "pod_tokens_enter", None)
    if announce and hook is not None:
        hook(kind, n, p, t, fly)
    if heard:
        bodies_entered(g, o, before)
    if n > 0 and SX.enters_tapped(g, o):  # §0z363
        for k in range(max(0, len(o.bodies) - n), len(o.bodies)):
            TR.tap(o, k)
    EV.tell(g, "enters", o, EV.of_body(PodBody(t, 0, False, p, kin=kin,
                                               reach=fly)), n)


def aimable(g, b, name=None) -> bool:
    """Can and would you target this creature of the pod's with your card
    `name`: no hexproof or shroud (702.11b, 702.18a, §0z352), no protection
    from it (§0z355), and a ward you can pay (§0z343)."""
    return ("hexproof" not in b.kw
            and not CO.body_guarded(b, CO.of_name(name))
            and ward_cost_ok(g, b.ward))


def mark(g, what, n) -> None:
    """`n` damage is marked on this creature until the turn ends (120.6,
    514.2; §0z352): your Permanent, or a body of the pod's."""
    if n > 0:
        was = marked_on(g, what)
        g.marks = getattr(g, "marks", {})
        g.marks[id(what)] = (what, (g.turn, getattr(g, "pod_seat", None)),
                             was + n)


def marked_on(g, what) -> float:
    got = getattr(g, "marks", {}).get(id(what))
    return (got[2] if got is not None and got[0] is what
            and got[1] == (g.turn, getattr(g, "pod_seat", None)) else 0)


def is_sick(o, body) -> bool:
    """Did `body` enter on `o`'s own turn, this one, before its combat?"""
    return any(b is body for b in o.sick)


def pod_untap(g, i) -> None:
    """Opponent `i`'s untap step (502.3, `pod_decks.untap`)."""
    o = g.opponents[i]
    o.sick.clear()                                            # 302.6
    PD.untap(g, o)


MANA_CREATURE_MANA = 1.0       # §0z247: each taps for one -- a judgement


def mana_creature_mana(g, o) -> float:
    """ITEM 52 (§0z247): the mana `o`'s mana creatures
    make this turn. Every body on its battlefield at its untap step has been
    under its control since the turn began -- bodies arrive later in it, or
    on another player's turn (§0z343) -- so each taps (302.6). One mana each (`MANA_CREATURE_MANA`, a
    judgement: ten of the census's eleven make one). A body that died made
    none: the count is the board's."""
    n = sum(1 for b in pod_bodies(g, o) if b.mana)
    n = (sum(SX.tap_mana(o, b) for b in o.bodies if b.mana)
         + SX.tapped_for_mana(g, o) + SX.more_mana(o, n))
    if n:
        g.m["pod_mana_creature_mana"] += n * MANA_CREATURE_MANA
    return n * MANA_CREATURE_MANA


GIFT_LAND_TAPPED_READ = True   # §0z241: Path's land is tapped, Trophy's not
TREASURE_KEPT = True           # §0z241: an unspent Treasure stays
GIFTS_GIVEN = True             # §0z241: a gift due is given (the seam)


def give_land(g, o, n, tapped) -> None:
    """`n` lands enter under `o`'s control from your effect: `pod_gift`'s
    land branch, and Boseiju, Who Endures's search (§0z291), which no
    census reads."""
    n = PD.take_lands(g, o, n)
    if not n:
        return
    o.gift_lands += n
    seat = getattr(g, "pod_seat", None)
    if ((not tapped or not GIFT_LAND_TAPPED_READ) and seat is not None
            and g.opponents[seat] is o):
        o.mana_left += n
        CO.add(o, o.deck.sources[-1], n)
    EV.tell(g, "landfall", o, n=n)
    # The land ENTERS under `o`'s control: the engine's optional
    # `on_pod_lands_entered(o, n)` hears it (item 56: karlov's Polluted
    # Bonds under `pod_land_counts`, §0z284).
    hook = getattr(g, "on_pod_lands_entered", None)
    if hook is not None:
        hook(o, n)


def pod_edict(g) -> int:
    """§0z291: "Each opponent sacrifices a nontoken permanent of their
    choice" (The Wrath of Khan III). A permanent that does nothing for it
    goes first (`pod_permanents.spare_permanent`, §0z344). Never a creature
    -- the opponent
    chooses (`ANSWER_NOT_MODELLED`'s edicts). Its choice is read as a LAND
    (`edict_takes` "land"): the permanent a player loses least to, and the
    one this model can charge -- a source fewer on every later turn.
    "off" is a chapter that does nothing."""
    if g.cfg.get("edict_takes", "land") != "land":
        g.m["edicts_blind"] += 1
        return 0
    n = 0
    for o in living(g):
        spare = PP.spare_permanent(g, o)      # one that does nothing, §0z344
        if spare is not None:
            PP.leave(g, o, spare, "dies")
            g.m["pod_perms_sacrificed"] += 1
            continue
        RZ.lose(g, o)
        n += 1
    g.m["pod_lands_sacrificed"] += n
    return n


def pod_gift(g, o, card_name: str, announce: bool = True,
             thing=None) -> None:
    """Your `card_name` resolved against opponent `o`: the mana its text
    hands `o` (`_pod_mana.POD_GIFTS`, generated, §0z241). A basic land is a
    source from its next untap, and at once if untapped on `o`'s own turn;
    Treasure is mana at once and kept until spent.

    A Treasure gift is a TOKEN the opponent creates: `announce` hands it to the game's `pod_tokens_enter` (tivit's
    Kambal, §0z267); a caller that gives a batch one opponent at a time
    passes False and announces the batch itself. A CREATURE token the text
    gives (`pod_tokens_given`, §0z347) is given here too, and the life
    (`pod_gifts.life_for`, §0z382), which may read `thing`, the creature or
    permanent the card took."""
    if o is not None:
        pod_gain_life(g, o, GF.life_for(g, card_name, thing), "gift_life")
    if card_name == "Chaos Warp" and o is not None:
        own = getattr(thing, "card", None)
        PD.warped(g, o, None if getattr(thing, "cmdr", False) else own)
    if card_name == "Arcane Denial":
        # "Its controller may draw up to two cards at the beginning of the
        # next turn's upkeep. You draw a card at the beginning of the next
        # turn's upkeep": both now (`pod_gifts`'s judgement, §0z389).
        if o is not None:
            PD.they_draw(g, 2, [o])
        g.draw(1)
    if card_name not in POD_GIFTS:      # Master of Ceremonies: its caller's
        pod_tokens_given(g, o, card_name, announce=announce)
    gift = POD_GIFTS.get(card_name)
    if announce and gift is not None and gift[0] == "treasure":
        hook = getattr(g, "pod_tokens_enter", None)
        if hook is not None:
            hook("Treasure", gift[1])
    if o is None or gift is None:
        return
    g.m["pod_gifts_due"] += 1
    if not GIFTS_GIVEN:
        return
    kind, n, tapped, _clause = gift
    g.m[f"pod_gift_{kind}"] += n
    if kind == "land":
        give_land(g, o, n, tapped)
    else:
        o.treasures += n
        o.mana_left += n


POD_SPEND_CLAMP = True        # a deficit stops at 0: charged, not gated
KEEP_ANSWER_UP = True         # §0z239: decision 4's hold-up before bodies


def answer_reserve(g, o) -> float:
    """What `o` keeps up for YOUR turn before its bodies (§0z239,
    `pod_decks.keep_up`)."""
    if not KEEP_ANSWER_UP:
        return 0.0
    return PD.keep_up(g, o)


def pod_spend(g, o, amount: float, what: str, floor: float = 0.0,
              piece=None, card=None) -> None:
    """Charge opponent `o` `amount` mana for `what` (§0z237). Never gates:
    a deficit is counted and `mana_left` stops at `floor` -- 0, or the
    mana it keeps up for your turn (`answer_reserve`, §0z239). `piece` is
    the permanent cast, `card` the card itself where a real deck holds one
    (§0z359)."""
    if o is None or amount <= 0:
        return
    g.m[f"pod_spent_{what}"] += amount
    floor = min(floor, o.mana_left)
    left = o.mana_left - amount
    if left < floor - 1e-9 and POD_SPEND_CLAMP:
        g.m["pod_overspent"] += floor - left
        g.m[f"pod_overspent_{what}"] += floor - left
        g.m["pod_overspend_events"] += 1
        left = floor
    o.mana_left = left
    pod_cast(g, o, what, piece, card)


# ---------------------------------------------------------------------------
# ITEM 52, PART A: YOUR TAX CARDS READ THE POD'S MANA (§0z246)
# ---------------------------------------------------------------------------
# The owner, 2026-11-22: "A, I agree with your assessment, and please add
# minds eye." Rhystic Study and Smothering Tithe ask an opponent to pay
# ("unless that player pays", 118.12a: a choice); Monologue Tax counts its
# second spell each turn; Mind's Eye is yours to pay (azusa's engine). THE
# PAYMENT RULE, agreed: an opponent pays only from what is LEFT OVER after
# what it has planned to spend this turn -- its own turn's spending, and
# the mana it keeps up for your turn (`answer_reserve`, decision 4) -- so
# paying a tax never costs it a play. Its own turn's triggers are settled
# at its end step, when that is known (Tithe's draw first, the draw step
# being first); a trigger on YOUR turn is paid at once, from what is left
# after the spell. What you are owed is collected in your upkeep
# (`pod_owed`).
POD_SPELL_KINDS = frozenset({"body", "spot", "ae", "wipe", "counter",
                             "perm", "rock",
                             # An instant or sorcery that is none of these: a
                             # real deck's draw, ramp and tutors (§0z359).
                             "spell"})         # §0z344; a tax, a
#                                    ward and an equip cost are not spells
TAXES_SETTLED = True        # the seam a test switches off: nothing is paid


def pod_owed(g) -> dict:
    """What the pod's casting and drawing owes you since your last upkeep:
    Rhystic Study's and Mystic Remora's draws, Smothering Tithe's and
    Monologue Tax's Treasures."""
    owed = getattr(g, "pod_owed_", None)
    if owed is None:
        owed = g.pod_owed_ = {"rhystic": 0, "tithe": 0, "monologue": 0,
                               "remora": 0}
    return owed


def owe(g, kind: str, n: int) -> None:
    """You are owed `n` more. An engine that takes it as it triggers has the
    optional hook `g.collect_tax(kind)` and calls `take_owed` there (§0z400:
    a Treasure made on one opponent's turn is there for the next one's);
    without it, your upkeep collects."""
    pod_owed(g)[kind] += n
    hook = getattr(g, "collect_tax", None)
    if n and hook is not None and not game_over(g):
        hook(kind)


def take_owed(g, kind: str) -> int:
    owed = pod_owed(g)
    n, owed[kind] = owed[kind], 0
    return n


def pod_spare(g, o) -> float:
    """What `o` has left over after its plans: untapped mana less what it
    keeps up for your turn."""
    return o.mana_left - answer_reserve(g, o)


def _pay_unless(g, o, n: int, cost: float, kind: str) -> int:
    """`o` pays `cost` for each of `n` "unless" triggers it can afford from
    what it has left over; returns how many it did not pay."""
    paid = 0
    if TAXES_SETTLED:
        while paid < n and pod_spare(g, o) >= cost - 1e-9:
            o.mana_left -= cost
            paid += 1
    g.m[f"{kind}_triggers"] += n
    g.m[f"{kind}_paid"] += paid
    return n - paid


def on_own_turn(g, o) -> bool:
    """Is it opponent `o`'s own turn? Only inside the seat round
    (`g.pod_seat`, §0z179); outside it -- your turn, and the held answers
    at the round's close (`end_step_answers`) -- no opponent's. One rule
    for Rhystic Study's settling (`pod_cast`) and March of the World Ooze's
    "if it's not their turn" (`engine.pod_cast_heard`, item 56)."""
    seat = getattr(g, "pod_seat", None)
    return seat is not None and g.opponents[seat] is o


def pod_cast(g, o, what: str, piece=None, card=None) -> None:
    """Opponent `o` cast a spell (601.2i: cast triggers trigger now).

    The engine's own cast triggers hang on `g.on_pod_cast(o, what, piece)`,
    optional, called last (queue item 54: karlov's Kambal and Sunscorch
    Regent under `karlov_pod_events`; item 56: rendmaw's Arasta of the
    Endless Web and March of the World Ooze under `rendmaw_pod_casts`).
    `what` is the kind, one of
    POD_SPELL_KINDS -- "body" is a creature spell, the rest are noncreature."""
    if what not in POD_SPELL_KINDS:
        return
    o.cast_card = card
    seat = getattr(g, "pod_seat", None)
    own = on_own_turn(g, o)
    turn = (g.turn, "you" if seat is None else seat)
    if o.cast_turn != turn:
        o.cast_turn, o.casts = turn, 0
    o.casts += 1
    if o.casts == 2 and g.has("Monologue Tax"):
        g.m["monologue_triggers"] += 1
        owe(g, "monologue", 1)                           # "their second spell"
    if g.has("Rhystic Study"):
        if own:
            o.rhystic_pending += 1                       # settled at its end
        else:
            owe(g, "rhystic", _pay_unless(g, o, 1, 1.0, "rhystic"))
    hook = getattr(g, "on_pod_cast", None)
    if hook is not None:
        hook(o, what, piece)


def settle_pod_taxes(g, i) -> None:
    """Opponent `i`'s end step: what it pays from what it has left over.
    Smothering Tithe's trigger is its draw step's -- every turn, its first
    included (103.8c) -- and so is paid first; then Rhystic Study's for the
    spells of its turn. What it does not pay is owed to you."""
    o = g.opponents[i]
    if g.has("Smothering Tithe"):
        drew = o.deck.drew       # §0z348
        owe(g, "tithe", _pay_unless(g, o, drew, 2.0, "tithe"))
    n, o.rhystic_pending = o.rhystic_pending, 0
    if n:
        owe(g, "rhystic", _pay_unless(g, o, n, 1.0, "rhystic"))


def charge_ward(g, o, n: float) -> None:
    """A MANA ward paid on top of the spell (702.21a, 601.2h)."""
    pod_spend(g, o, n, "ward")


def bodies_entered(g, o, before: float) -> None:
    """`o`'s bodies that ENTERED as its count grew from `before` this turn
    (main phase 2): the integer crossings of the count. The engine's own ETB
    triggers hang on `g.on_pod_bodies_entered(o, n)`, optional (queue item
    54: karlov's soul sisters, Suture Priest and Authority of the Consuls
    under `karlov_pod_events`). A pod body carries no token flag, so nothing
    here can tell a token from a cast creature -- and for "whenever a
    creature enters" nothing needs to."""
    n = int(o.creatures + 1e-9) - int(before + 1e-9)
    if n > 0:
        from edhmc.engine import warden_hears
        warden_hears(g, n=n)                        # §0z401
        hook = getattr(g, "on_pod_bodies_entered", None)
        if hook is not None:
            hook(o, n)


def commander_out(g, o) -> bool:
    """Is `o`'s commander on the battlefield? Read off its bodies, so every
    path that takes one -- your removal, a wipe, combat, a bounce -- puts it
    back in the command zone (903.9a-b: its owner's choice, always taken)
    without having to say so."""
    return o.commander is not None and (o.commander_away or any(
        b.cmdr for b in pod_bodies(g, o)) or o.phased is not None and any(
        b.cmdr for b in o.phased[0]))                  # 702.26e, §0z389


COMMANDER_TAX = 2.0      # 903.8: {2} more for each earlier cast


def commander_cost(g, o, shift=None):
    """What `o`'s commander costs now if it would cast it now -- in the
    command zone, the mana there, no static (`shift`, `pod_pt_shift`) that
    kills it as it enters -- else None (`cast_pod_commander`)."""
    if o.commander is None or commander_out(g, o):
        return None
    if o.commander.toughness + (shift or PP.body_shift(g, o))[1] <= 0:
        return None
    cost = o.commander.mv + COMMANDER_TAX * o.cmdr_casts
    cost += SX.cost(o, o.commander.card) - o.commander.card.mv
    if not CO.can_pay(o, o.commander.card):
        return None
    return None if o.mana_left < cost - 1e-9 else cost


def cast_pod_commander(g, o) -> bool:
    """ITEM 62 (§0z341): `o` casts its commander in its main phase 2, before
    its other creatures, when it is in the command zone and the mana is
    there -- its mana value and {2} for each time it was cast before (903.8).
    Paid like a body (`pod_spend`: a creature spell to every trigger of
    yours), from the same mana, so the turn it is cast its other bodies
    wait. Not cast into a static that would kill it as it enters.

    YOUR ANSWER TO IT IS NOT MODELLED AS A COUNTERSPELL: yours counter a
    spell that wins (`pod_wins.you_counter`)."""
    if o.commander is None or commander_out(g, o):
        return False
    shift = PP.body_shift(g, o)
    cost = commander_cost(g, o, shift)
    if cost is None:
        return False
    before = o.creatures
    CO.pay(o, o.commander.card)
    pod_spend(g, o, cost, "body")
    o.cmdr_casts += 1
    g.m["pod_commander_casts"] += 1
    g.m["pod_commander_recasts"] += 1 if o.cmdr_casts > 1 else 0
    EV.tell(g, "cast", o, EV.of_card(o.commander.card, legend=True))
    if game_over(g) or not o.alive or PD.rivals_counter(
            g, o, o.commander.card) or W.seen_coming(
            g, o, o.commander.card):
        return True                   # 903.9a: back to the command zone
    pod_bodies(g, o)                      # reconciled before the insert
    # FIRST in the list, because a count that falls by a path naming no body
    # takes the newest: the commander is the last to go that way.
    o.bodies.insert(0, o.commander if shift == NO_SHIFT
                    else _shift_body(o, o.commander, shift))
    o.body_tapped.insert(0, SX.enters_tapped(g, o))
    o.creatures += 1.0
    if on_own_turn(g, o) and "haste" not in o.bodies[0].kw:   # 302.6
        o.sick.append(o.bodies[0])
    bodies_entered(g, o, before)
    PD.trigger(g, o, o.commander.card, "etb")
    EV.tell(g, "enters", o, EV.of_card(
        o.commander.card, True, next((b.power for b in o.bodies if b.cmdr),
                                     None)))
    return True


def flash_in(g, o, ambush=False) -> None:
    """§0z343, FLASH (702.8a): `o` casts the creatures it held in its main
    phase 2, from the mana it left up.
    WHEN IS A PILOT'S RULE: when you attack it, once attackers are declared
    -- `ambush`, a blocker you did not see -- and otherwise at the end step
    of the turn before its own, past your sorcery-speed wipes. A creature
    that stays home is not an ambusher. One the mana no longer pays for (it
    countered a spell, or paid a ward) is owed, and planned again on its
    turn. Not used: a flash creature cast in answer to anything else."""
    PD.flash_in(g, o, ambush)
    return


def pod_threats_on(g) -> bool:
    return bool(pod_knob(g.cfg, "pod_threats"))


def aimed(o, k):
    """What a pick (opponent, body or permanent) of `answer_target` names,
    read as a target (§0z374)."""
    return W.view(k)


def remove_threat_piece(g, o, k, fate="exile") -> None:
    """`o`'s body or permanent `k` leaves the battlefield by `fate`."""
    if W.out_still(g, o, k):
        PD.take(g, o, k, fate, by_you=True)
        g.m["threat_pieces_removed"] += 1


# YOUR ANSWERS, read from the census (`tools.removal_census`, GENERATED from
# Scryfall): every 'spot' card's deciding clause names what it can hit. The
# reach is DERIVED from that clause by `answer_reach`, which raises on a
# clause it cannot read, so a new card is classified or the import fails.
# The cards below are spot-kind in the census and are NOT a one-shot answer
# at cast, each for its stated reason; they stay blind under `pod_threats`.
ANSWER_NOT_MODELLED = {
    "Bow of Nylea": "an activated mode (rendmaw.bow_of_nylea)",
    "Grist, the Hunger Tide": "a loyalty ability (rendmaw.grist_step)",
    "Umezawa's Jitte": "counters spent one at a time",
    "Selesnya Eulogist": "exiles a creature CARD from a graveyard",
    "Capital Punishment": "an edict: the opponent chooses, never the piece",
    "Tyrant's Choice": "an edict: the opponent chooses, never the piece",
}

# §0z347: ANSWERS THAT ARE NOT A CAST -- a trigger on every creature that
# enters (Aura Shards, trostani) and an activated ability (Haywire Mite,
# rendmaw). Read by `answer_reach` like the rest, kept out of `ANSWERS`,
# which is what a CAST does; the engine resolves them (`ability_answers`).
ABILITY_ANSWER_NAMES = ("Aura Shards", "Haywire Mite")

# THE VOTING ANSWERS (item 24, §0z138): "each permanent / each creature with
# the most votes or tied for most votes". Not a target, so not `answer_reach`:
# what the vote can hit is the "each <type>" in the census clause, and who
# wins it is `edhmc.voting` (tivit resolves them). Council's Judgment's vote
# is for "a nonland permanent you don't control" -- every piece type is
# nonland.
VOTE_ANSWER_NAMES = ("Council's Judgment", "Vault 11: Voter's Dilemma")


def vote_reach(clause: str) -> Reach:
    c = clause.lower()
    m = re.search(r"each (permanent|creature) with the most votes", c)
    if not m:
        raise ValueError(f"no 'each <type> with the most votes' in {clause!r}")
    types = (frozenset(PIECE_TYPES) if m.group(1) == "permanent"
             else frozenset({"Creature"}))
    return Reach(types, 1, 99, 0, _destroys(c), False)

PIECE_TYPES = ("Creature", "Artifact", "Enchantment", "Planeswalker")
# `destroys` (§0z343): the answer destroys or deals damage, so an
# indestructible piece is out of its reach. `targets`: it targets, so a ward
# is owed; a vote does not.
# `name`: the card that aims it, for a protection to read (§0z355).
Reach = namedtuple("Reach", "types n max_toughness min_mv destroys targets "
                            "name", defaults=(False, True, None))
# "Target nonland permanent", returned: every piece type (§0z347, Venser's -2).


def _destroys(clause: str) -> bool:
    """Does this clause destroy or deal damage, by its own words?"""
    return bool(re.search(r"\bdestroys?\b|\bdeals? \S+ damage", clause.lower()))


def answer_reach(clause: str) -> Reach:
    """What a spot answer's deciding clause can hit, among PIECE_TYPES: the
    text after "target" up to the sentence's end. "noncreature permanent" is
    every non-creature type; any other "permanent" is all of them; otherwise
    the type words it names. "up to two/three" is how many;
    "mana value N or greater" and "+X/-N" are conditions."""
    c = clause.lower()
    at = c.find("target ")
    if at < 0:
        raise ValueError(f"no 'target' in {clause!r}")
    seg = c[at + len("target "):].split(".")[0]
    if "noncreature permanent" in seg:
        types = frozenset(PIECE_TYPES) - {"Creature"}
    elif "permanent" in seg:
        types = frozenset(PIECE_TYPES)
    else:
        # "noncreature artifact" is no creature (Haywire Mite, §0z347).
        types = frozenset(t for t in PIECE_TYPES
                          if re.search(rf"(?<!non){t.lower()}", seg))
    if not types:
        raise ValueError(f"no piece type in {clause!r}")
    # 20 characters, not 12 (§0z263): "up to three OTHER target" put "up to"
    # outside the old window, so Angel of Serenity read as one target.
    pre = c[max(0, at - 20):at]
    n = 3 if "up to three" in pre else 2 if "up to two" in pre else 1
    m = re.search(r"mana value (\d+) or greater", seg)
    min_mv = int(m.group(1)) if m else 0
    m = re.search(r"\+\d+/-(\d+)", seg)
    max_t = int(m.group(1)) if m else 99
    return Reach(types, n, max_t, min_mv, _destroys(c))


def _derive_answers() -> dict:
    out = {}
    for name, (kind, _cls, clause) in _removal.INTERACTION.items():
        if (kind != "spot" or name in ANSWER_NOT_MODELLED
                or name in VOTE_ANSWER_NAMES
                or name in ABILITY_ANSWER_NAMES):
            continue
        try:
            out[name] = answer_reach(clause)._replace(name=name)
            if out[name].destroys != (_cls == "destroy"):
                raise ValueError(f"the census calls it {_cls!r}")  # §0z343
        except ValueError as e:
            raise SystemExit(
                f"\n{name}: the census clause does not say what it hits ({e}).\n"
                "Classify it in ANSWER_NOT_MODELLED with a reason, or fix "
                "`answer_reach`. Do not guess -- the clause IS the evidence.")
    stale = set(ANSWER_NOT_MODELLED) - set(_removal.INTERACTION)
    if stale:
        raise SystemExit(f"\nANSWER_NOT_MODELLED names cards the census "
                         f"never read: {sorted(stale)}")
    return out


ANSWERS = _derive_answers()
VOTE_ANSWERS = {name: vote_reach(_removal.INTERACTION[name][2])
                for name in VOTE_ANSWER_NAMES}


ABILITY_ANSWERS = {name: answer_reach(
                       _removal.INTERACTION[name][2])._replace(name=name)
                   for name in ABILITY_ANSWER_NAMES}


def vote_answers_on(g) -> bool:
    return pod_threats_on(g)


def hits(reach: Reach, piece: ThreatPiece) -> bool:
    return (piece.type in reach.types
            and (piece.type != "Creature" or piece.toughness <= reach.max_toughness)
            and piece.mv >= reach.min_mv
            and not (reach.destroys and piece.hardy))


def ward_cost_ok(g, ward, cost=None) -> bool:
    """§0z343: can and would you pay this ward (702.21a) -- a (mana, life,
    another cost) from the census -- on top of `cost`, a spell or ability
    not paid for yet? Its mana from what you have untapped now; its life if
    that leaves the pilot's floor (`clock_floor`). Another cost (a discard,
    a sacrifice, a blight: about one warded creature in ten) is NOT
    MODELLED: the pilot aims elsewhere, a floor on its answers."""
    if ward is None:
        return True
    mana, life, other = ward
    if other or (life and g.your_life - life < clock_floor(g)):
        return False
    if not mana:
        return True
    pay = getattr(g, "response_pay", None)
    return pay is not None and pay(
        _add_costs(cost or {}, {"gen": mana}), dry=True,
        now=not getattr(g, "in_pod_phase", False))


def pay_ward(g, piece) -> bool:
    """Your spell or ability targeted `piece`: pay its ward, or be countered
    (702.21a). False when it was not paid."""
    if piece.ward is None:
        return True
    if not ward_cost_ok(g, piece.ward):
        g.m["answers_warded_off"] += 1
        return False
    mana, life, _other = piece.ward
    if mana and not g.response_pay(
            {"gen": mana}, now=not getattr(g, "in_pod_phase", False)):
        g.m["answers_warded_off"] += 1
        return False
    if life:
        from edhmc.engine import pay_life
        pay_life(g, life)
    g.m["wards_you_paid"] += 1
    g.m["ward_mana_you_paid"] += mana
    g.m["ward_life_you_paid"] += life
    return True


def aims_at(g, reach: Reach, piece: ThreatPiece, cost=None) -> bool:
    """Would the pilot aim this answer at `piece`: it can hit it, and the
    pilot can pay its ward on top of `cost`."""
    return hits(reach, piece) and (not reach.targets or (
        (piece.ward is None or ward_cost_ok(g, piece.ward, cost))
        and not (piece.body is not None and (
            "hexproof" in piece.body.kw
            or CO.body_guarded(piece.body, CO.of_name(reach.name))))))


def answer_target(g, reach: Reach):
    """(opponent, body or permanent) the pilot aims this answer at, or None
    (`pod_permanents.answer_perm`)."""
    return PP.answer_perm(g, reach)


# §0z323: SPOT ANSWERS WITH A MAIN-PHASE RIDER, and the targets the rider
# adds. The census keeps a clause's first sentence, so `answer_reach` cannot
# see a second one; each entry quotes it (Scryfall). Checked at import: a
# name here must be a census answer `answer_reach` reads (else it raises).
MAIN_PHASE_EXTRA = {
    "Return to Dust": (1, "If you cast this spell during your main phase, "
                          "you may exile up to one other target artifact or "
                          "enchantment."),
}
_stale = set(MAIN_PHASE_EXTRA) - set(ANSWERS)
if _stale:
    raise SystemExit(f"\nMAIN_PHASE_EXTRA names cards `ANSWERS` does not "
                     f"read: {sorted(_stale)}")


def main_phase_reach(g, name, reach):
    """`reach` with its main-phase rider's extra targets when the card is
    cast on YOUR turn (§0z323, `return_to_dust_two`): Return to Dust takes
    two targets there, one on the pod's turn. Your own casts on your own turn
    are your main phases' in every engine; `pod_phase` marks the pod's round,
    and the pod-turn paths (`pod_wins.stopped`, `end_step_answers`) read
    `ANSWERS` directly, one target. False: one target always, as before."""
    extra = MAIN_PHASE_EXTRA.get(name)
    if (reach is None or extra is None or getattr(g, "in_pod_phase", False)
            or not g.cfg.get("return_to_dust_two", True)):
        return reach
    return reach._replace(n=reach.n + extra[0])


def answer_pod_threat(g, card) -> int:
    """A spot answer resolves under `pod_threats`: it removes up to its `n`
    pieces. Called from `countered`, the one place every engine reports a
    spell going on the stack (§0z30), when the spell was NOT countered. A
    `wipe`-tagged card is not answered here: it resolves through
    `resolve_own_wipe`, and `wipe_permanents` takes its share."""
    if not pod_threats_on(g):
        return 0
    if "wipe" in card.tags:
        # §0z138: an overload card cast for its printed cost is a spot
        # answer, and its wrath half must not resolve after it.
        if not cast_single(g, card):
            return 0
        reach = SINGLE_TARGET[card.name]
        g.single_mode, g.single_cast = None, card
        g.m["single_target_casts"] += 1
    else:
        reach = main_phase_reach(g, card.name, ANSWERS.get(card.name))
    if reach is None:
        return 0
    done = answer_pieces(g, card.name, reach)
    g.m["threat_answers_cast"] += 1
    if not done:
        g.m["threat_answers_whiffed"] += 1
    return done


def piece_exiled(g, o, k, name: str) -> None:
    """§0z269: piece k of `o` just left the battlefield to `name`. If the
    census clause of `name` EXILES and the piece is a creature, a creature
    was exiled from the battlefield: the game's optional
    `on_creature_exiled(n)` hook is told (tivit's Soulherder). A piece
    countered on the stack never reaches here -- it was not on the
    battlefield."""
    held = getattr(g, "exiled_by", None)            # tivit's Trial, §0z382
    if held is not None and name in held and isinstance(k, PodBody) \
            and k.card is not None and not k.cmdr:
        held[name].append((o, k))
    hook = getattr(g, "on_creature_exiled", None)
    if hook is None:
        return
    entry = _removal.INTERACTION.get(name)
    if (entry is None or "exile" not in entry[2]
            or aimed(o, k).type != "Creature"):
        return
    hook(1)


def ability_answers(g, name: str, anything=False) -> int:
    """`name`'s trigger or ability (`ABILITY_ANSWERS`) resolves, its cost
    paid: a body or a permanent (§0z347). `anything`: one that is
    no engine will do, for an answer nothing is saved by holding."""
    if not pod_threats_on(g):
        return 0
    done = answer_pieces(g, name, ABILITY_ANSWERS[name], anything)
    g.m["ability_answers"] += done
    return done


def answer_pieces(g, name: str, reach: Reach, anything=False) -> int:
    """Take up to `reach.n` of the pod's bodies and permanents
    (`pod_permanents.answered`) -- the one loop a cast answer
    (`answer_pod_threat`) and an answer creature entering some other way
    (`answer_on_entry`) share, so the two cannot aim differently."""
    done = 0
    while done < reach.n and PP.answered(g, name, reach, anything):
        done += 1
    return done


# §0z252. The census's spot answers whose deciding clause is a creature's
# ETB ("when this creature enters, ..."): DERIVED from the census text, so a
# new one is in this set the day the census reads it. `answer_pod_threat`
# resolves the ETB only on a CAST (it runs from `countered`); an answer
# creature that enters any other way -- reanimated, returned, blinked --
# goes through `answer_on_entry`, which an engine calls from its own entry
# path. Shilgengar calls it (Angel of Despair, Angel of the Ruins) and azusa
# (Terastodon, §0z257); Acidic Slime and Angel of Sanctions (trostani,
# SUSPENDED) are in the set and their engine does not call it.
ETB_ANSWERS = frozenset(
    n for n in ANSWERS
    if "when this creature enters" in _removal.INTERACTION[n][2])


def answer_on_entry(g, card) -> int:
    """`card`, an ETB answer creature (`ETB_ANSWERS`), entered the
    battlefield by a path that is NOT its cast: its ETB resolves here, as
    the cast's does in `answer_pod_threat`. Aimed by `answer_target` --
    pieces out during YOUR turn -- whenever it runs, so a return in the
    pod's round (Avacyn's, at an opponent's end step) misses a piece cast
    earlier in that round: a floor, said. Counted apart from the cast
    answers (`entry_answers`, `entry_answers_whiffed`), so the cast path's
    counters keep their meaning."""
    if not pod_threats_on(g) or card.name not in ETB_ANSWERS:
        return 0
    done = answer_pieces(g, card.name, ANSWERS[card.name])
    g.m["entry_answers"] += 1
    if not done:
        g.m["entry_answers_whiffed"] += 1
    return done


def spell_kills_you(g, card) -> bool:
    """Would casting this spell take the last of YOUR life -- its own "you
    lose N life" (`SPELL_LIFE_LOSS`), or Biotransference's trigger on it?
    The pilot does not cast it (`engine.life_guard`, §0z340)."""
    n = _evasion.SPELL_LIFE_LOSS.get(card.name, 0)
    if g.has("Biotransference"):
        from edhmc.engine import biotransference_on, is_artifact
        if biotransference_on(g) and is_artifact(g, card):
            n += g.count("Biotransference")
    if not n or g.your_life > n:
        return False
    from edhmc.engine import life_guard
    return life_guard(g)


def hold_answer(g, card) -> bool:
    """THE PILOT HOLDS a pure answer -- an instant or sorcery whose only job
    is to answer -- while nothing it can hit is out (`threat_hold`, on).
    A creature that answers on entering is a body too and is cast as one.
    Off under `pod_threats=False`, so the main phases are untouched there;
    `threat_hold=False` is the naive pilot, which fires on priority: about
    two thirds of the held pilot's worth (§0z131).

    UNDER `pod_responses` (change 3, §0z134) it also holds every PURE
    RESPONSE -- a counterspell or a protection spell with nothing else
    modelled, cast only in a response window -- and, with `response_reserve`
    "hold", any card whose cost would leave the cheapest held response
    unpaid (`reserve_holds`)."""
    if spell_kills_you(g, card):
        return True                              # §0z340: not a hold, a no
    if g.kw is not None and KW.flash_held(g, card):              # §0z393
        return True
    if responses_on(g):
        if pure_response(g, card):
            return True
        if reserve_holds(g, card):
            return True
    if not pod_threats_on(g) or not g.cfg.get("threat_hold", True):
        return False
    reach = ANSWERS.get(card.name)
    if reach is None and vote_answers_on(g):
        reach = VOTE_ANSWERS.get(card.name)       # §0z138: Council's Judgment
    if (reach is None or "wipe" in card.tags
            or not card.types & INSTANT_SORCERY):
        return False
    return answer_target(g, reach) is None


def wipe_permanents(g, card, scope=None, x=None) -> int:
    """Your sweeper takes the pod's noncreature permanents its scope reaches
    (`OWN_WIPE_SCOPE`, §0z344). Returns how many. `scope` overrides the
    card's."""
    return PP.sweep(
        g, card, scope if scope is not None else own_wipe_scope(g, card), x)


# ---------------------------------------------------------------------------
# Threat assessment
# ---------------------------------------------------------------------------

def is_creature_now(g, perm) -> bool:
    """Is this permanent a creature ON THE BATTLEFIELD right now?

    `opponents.py` asked `perm.card.is_creature` — the TYPE LINE AS PLAYED —
    at every site below, and `engine.is_battlefield_creature` exists precisely
    because those are not the same question. Three cards in the rendmaw list
    are creature cards that are not creatures on the battlefield, and rendmaw
    also holds the two sweepers, so every one of them was live:

        Grist, the Hunger Tide      "As long as Grist ISN'T ON THE BATTLEFIELD,
                                    it's a 1/1 Insect creature" — a bare
                                    Planeswalker once it lands, and it was
                                    dying to every Wrath in the game.
        Overlord of the Hauntwoods  deployed for its Impending cost, it "isn't
                                    a creature until the last time counter is
                                    removed" — and it was being wrathed during
                                    the four turns it is an enchantment.
        Erebos, Bleak-Hearted       not a creature below devotion 5.

    The engine's combat step has always used `is_battlefield_creature` for its
    attacker filter. `opponents.py` never adopted it, so a permanent could be
    too-not-a-creature to attack and creature enough to die to a board wipe.

    IT NARROWS AND NEVER BROADENS, deliberately. The `card.is_creature` guard
    comes first, so this can only ever REMOVE a permanent from a victim list —
    it cannot add one. That matters for azusa, whose module docstring states as
    a deliberate fact that `spot_removal` and `board_wipe` "both exclude lands,
    so nothing the pod does can kill an animated land". An animated land really
    is a creature and really should die to a Wrath, and `azusa.counts_as_creature`
    already knows it — but that is the BROADENING half of the same question,
    it is inert today (all three of azusa's animation cards were cut on
    2026-09-10, §0y), and folding it in here would silently reverse a
    documented decision. Left open on purpose, said out loud.

    `pod_reads_battlefield_creatures=False` restores the type-line reading and
    is what any table published before this reproduces with. It is a NEW knob
    rather than a reuse of `battlefield_creature_types`, which was tempting and
    wrong: that one gates the NEVER *stamp* applied at ETB, and it does not
    gate the `impending` clause or the devotion clause at all — so flipping it
    would have restored some of the old behaviour and not the rest, which is
    worse than no switch. One correction, one knob.

    The import is deferred because `engine` imports this module, not the other
    way round. It used to run on every call, on the claim that this was not a
    hot path; measured (§0z149), the import statement was 0.8 of the call's
    1.15 microseconds, and the call is about 6% of a game -- every board scan
    in this module asks it. The MODULE is kept after the first call and the
    function read off it each time, so a mutation that replaces
    `engine.is_battlefield_creature` is still the function called.
    """
    if not perm.card.is_creature:
        return False
    if not g.cfg.get("pod_reads_battlefield_creatures", True):
        return True                      # the pre-fix reading: the type line
    global _ENGINE
    if _ENGINE is None:
        import edhmc.engine
        _ENGINE = edhmc.engine
    return _ENGINE.is_battlefield_creature(g, perm)


_ENGINE = None          # edhmc.engine, once `is_creature_now` has needed it


def animated_lands(g, targeted=False) -> list:
    """§0z291: lands an engine has made creatures that only IT knows are --
    the Saga engine's earthbend (701.66a). `is_creature_now` never broadens
    (its docstring says why), so the pod's wrath (`board_wipe`), your own
    (`own_wipe_victims`), its spot removal (`_spot_targets`) and
    `threat_of` ask the engine's optional `animated_lands(targeted)` hook
    instead; `targeted` asks for the ones a targeted spell may choose (a
    land with hexproof is left out). An engine without the hook has none."""
    hook = getattr(g, "animated_lands", None)
    return list(hook(targeted)) if hook is not None else []


def threat_of(g, perm) -> float:
    """How badly an opponent wants this specific permanent gone."""
    c = perm.card
    if c.threat:
        base = float(c.threat)
    elif c.is_creature or (c.is_land and any(
            p is perm for p in animated_lands(g))):
        base = g.power_of(perm) * 0.8
    elif c.is_land and RZ.on(g):
        base = RZ.land_worth(g, perm)
    else:
        base = c.mv * 0.5
    if perm.is_token:
        base *= 0.15          # nobody spends a card on a 2/2 Bird token
    return base


def board_threat(g) -> float:
    """Your total threat level, as the table perceives it."""
    power = sum(g.power_of(p) for p in g.board if is_creature_now(g, p))
    engines = sum(threat_of(g, p) for p in g.board if not p.is_token
                  and not p.card.is_land)
    return power + engines


def pod_turn(g) -> int:
    """THE POD'S CLOCK: the turns the pod has lived through, which is YOUR
    turns minus the EXTRA turns you took (§0z86).

    Every opponent-facing timer reads this -- the pre-rolled grid's row, when
    wipes, attacks and counterspells start, and threat growth. It used to read
    `g.turn`, which tivit advances
    on an extra turn, so every extra turn you took brought each opponent's
    timers one round closer while giving them no turn to take it in. Lorehold
    never had the bug: its extra turns do not advance `g.turn` at all -- the
    same concept, modelled two ways in two engines, which is §0u's shape and
    §0z86's finding.

    `extra_turns_taken` is the Metrics key tivit writes; an engine that
    takes no extra turns reads 0. `pod_clock_rounds=False` restores `g.turn`.
    """
    if not g.cfg.get("pod_clock_rounds", True):
        return g.turn
    try:
        taken = int(g.m["extra_turns_taken"])
    except (AttributeError, KeyError, TypeError):
        taken = 0
    return g.turn - taken


def rival_threat(g, o) -> float:
    """How scary the table finds opponent `o`: what `board_threat` is for you,
    read off its board on the same scale (§0z359) -- its creatures' power, and
    what each card of its on the battlefield scores (`pod_decks.spell_threat`,
    your scores' line), the pieces of its kill too. Mana sources are left out of both: yours carry no
    score."""
    bodies = pod_bodies(g, o)
    return (sum(b.power for b in bodies)
            + sum(PD.spell_threat(b.card) for b in bodies
                  if b.card is not None and not b.mana)
            + sum(PD.spell_threat(p.card) for p in o.perms
                  if p.card is not None and p.role != "mana")
)


def your_share(g, opp: Opponent, others: list[Opponent]) -> float:
    """P(this opponent's removal points at you rather than a rival).

    Threat-weighted: the more board you have relative to the rest of the table,
    the more of the pod's interaction you eat. This is the mechanism by which
    a card that makes your board scarier also makes it a bigger target.
    """
    mine = board_threat(g)
    theirs = sum(rival_threat(g, o) for o in others)
    share = 0.0 if mine + theirs <= 0 else mine / (mine + theirs)
    return known_win_share(g, share)


def known_win_share(g, share: float) -> float:
    """A WIN THE TABLE CAN SEE COMING draws everything at you (§0z62).

    `g.known_win` (optional protocol: read with getattr) names a card whose
    next resolution wins the game and whose existence the table has seen --
    Approach of the Second Sun, once it has resolved and gone seventh from the
    top. From then on a real pod stops weighing boards: every removal spell
    and every opponent's kill is pointed at the player about to win.
    `known_win_focus` is the floor this puts under your share of the pod's
    attention. THE KNOB IS A JUDGEMENT, NOT A CALIBRATION, and its sweep is
    in §0z62. The default is 0.8, the OWNER'S (2026-09-26, §0z67): "the
    whole table will gang up, but it's not 100 percent foolproof" -- it was
    1.0 when §0z62 shipped. Nothing in any other engine sets `known_win`, so
    their shares are untouched."""
    if getattr(g, "known_win", None):
        return max(share, g.cfg.get("known_win_focus", 0.8))
    return share


# ---------------------------------------------------------------------------
# Protection
# ---------------------------------------------------------------------------

def commander_shrouded(g) -> bool:
    """Equipment/abilities that make the commander an illegal target.

    Lightning Greaves and Swiftfoot Boots do not blank a removal spell once
    -- they take the commander off the table as a target for as long as they
    are around. Without this, a five-mana commander in a deck built to
    protect it gets destroyed on repeat and the whole engine never runs.

    Mother of Runes is NOT a shroud source (§0z118): her {T} answers ONE
    removal aimed at ANY creature of yours (`mother_protects`).
    """
    # Equipment protects who it is ON (§0z400); the rest, whoever is out.
    return any(g.has(n) and (n not in AT.GEAR
                             or (on := AT.bearer(g, n)) is not None
                             and on.card is g.commander)
               for n in g.cfg.get("shroud_sources", ())
               if n not in TAP_PROTECT)


# "{T}: Target creature you control gains protection from the color of your
# choice until end of turn." (Mother of Runes, Scryfall 2026-10-07.) An
# ACTIVATED ability on the battlefield: one use per untap, needing an
# untapped creature that has been yours since your turn began. THE OWNER'S
# RULE (2026-10-07): "she should always stay home and never attack ... used
# for one of two purposes: to protect an important creature, or to force a
# trade for an important creature on an opponent's side". So she never
# attacks (`holds_back`), and `mother_use` says which purpose takes her tap:
#   "defend"  THE DEFAULT. She is held through the pod's round and blanks the
#             first spot removal aimed at a creature you control -- the pod
#             aims at its biggest threat, so that is the important one. The
#             removal FIZZLES: it is not redirected, as a shroud would.
#   "attack"  In your combat, when an attacker would be chump-blocked, she
#             gives the commander (or, failing that, the biggest blocked
#             attacker) protection from the blockers' colour, so it cannot be
#             blocked -- Rogue's Passage's mechanism (§0z107). The TRADE the
#             owner describes (protection after the block, so the blocker
#             dies and yours lives) is not modelled: she acts before blocks,
#             and the damage that connects is what she buys. (This said "the
#             pod's blockers are a count that never dies"; they are bodies
#             that die since §0z132, and your attacker can since §0z198.)
#             She is then tapped through the pod's round and defends nothing.
# Opponents who play around an untapped Mother are not modelled either.
TAP_PROTECT = {"Mother of Runes"}


def mother_ready(g):
    """An untapped, non-sick Mother of Runes, or None."""
    return next((p for p in g.board if p.card.name in TAP_PROTECT
                 and not p.tapped and not p.sick), None)


def holds_back(g, perm) -> bool:
    """A creature the pilot never attacks with because its {T} ability is
    the card (`TAP_PROTECT`): the owner's rule. Read by the engines that run
    one."""
    return perm.card.name in TAP_PROTECT


def blockers_dealt(g, struck) -> None:
    """The optional hook `g.blockers_dealt(perms)`: your blockers that dealt
    combat damage, the dying ones too (Umezawa's Jitte, §0z400)."""
    hook = getattr(g, "blockers_dealt", None)
    if struck and hook is not None:
        hook(struck)


def yard_hears(g, what, cards) -> None:
    """The optional hooks `g.card_binned(card)`, a creature card put into a
    graveyard from anywhere but the battlefield by the pod's doing, and
    `g.card_left_yard(card)`, one leaving yours (Syr Konrad, §0z400)."""
    hook = getattr(g, "card_binned", None) if what == "card_binned" \
        else getattr(g, "card_left_yard", None)
    if hook is not None:
        for c in cards:
            if getattr(c, "is_creature", getattr(c, "kind", "") == "creature") \
                    and not game_over(g):
                hook(c)


def mother_protects(g, victim) -> bool:
    """The pod's spot removal is aimed at `victim`: Mother of Runes answers
    it if she is ready, the victim is a creature, and she is held for it
    (`mother_use="defend"`). Taps her; True if the removal fizzles."""
    if (g.cfg.get("mother_use", "defend") != "defend"
            or not is_creature_now(g, victim)):
        return False
    mother = mother_ready(g)
    if mother is None:
        return False
    mother.tapped = True
    g.m["mother_protects"] += 1
    return True


def mother_attack(g, attackers: list) -> bool:
    """`mother_use="attack"`: after attackers are declared, protection from
    the blockers' colour on the attacker that would otherwise be blocked --
    the commander first, else the biggest (`rogues_passage`'s choice). It
    then cannot be blocked this turn (`unblockable_ids`)."""
    if (not attackers
            or g.cfg.get("mother_use", "defend") != "attack"):
        return False
    mother = mother_ready(g)
    if mother is None:
        return False
    through: list = []
    damage_through(g, attackers, unblocked=through)
    got = {id(p) for p in through} | unblockable_ids(g)
    blocked = [p for p in attackers if id(p) not in got]
    if not blocked:
        return False
    cmdr = getattr(g, "commander", None)
    target = next((p for p in blocked if p.card is cmdr), None) \
        or max(blocked, key=g.power_of)
    mother.tapped = True
    g.unblockable = (g.turn, unblockable_ids(g) | {id(target)})
    g.m["mother_attacks"] += 1
    return True


# WHICH EVENT EACH PROTECTION SPELL ANSWERS, AND HOW (§0z118). Every line was
# read from `api.scryfall.com` on 2026-10-07. Until then `try_protect` read a
# name list and blanked WHATEVER event came first -- so Sejiri Shelter (one
# creature, protection from a colour) stopped a wrath, and Mother of Runes, a
# {T} ability on the battlefield, was discarded from HAND to do it.
#
#   "blank"           the event does not happen to you: hexproof, phasing,
#                     protection from the answer's colour
#   "indestructible"  the event happens, and each permanent survives it as one
#                     printed indestructible does -- an exile or an edict
#                     still takes it
#
# "creature": the grant covers one creature, or creatures only -- it answers a
# spot removal only when the victim is a creature.
# "exile": the spell exiles itself rather than going to the graveyard.
PROTECTION = {
    "Heroic Intervention": {   # "hexproof and indestructible"
        "spot": "blank", "ae": "blank", "wipe": "indestructible"},
    "Boros Charm": {           # "Permanents you control gain indestructible"
        "spot": "indestructible", "ae": "indestructible",
        "wipe": "indestructible"},
    # "You and permanents you control gain hexproof ... If the gift was
    # promised, permanents you control also gain indestructible." The gift is
    # promised only against a wrath; the card an opponent draws for it is not
    # modelled (they have no hand), a ceiling on that half.
    "Dawn's Truce": {"spot": "blank", "ae": "blank", "wipe": "indestructible"},
    "Sejiri Shelter": {        # "Target creature you control gains protection"
        "spot": "blank", "creature": True},
    # The gift (an opponent's extra turn) is promised: "all permanents you
    # control phase out". The turn is `pod_gifts.gifted_turn`'s (§0z368).
    "Perch Protection": {"spot": "blank", "ae": "blank", "wipe": "blank",
                         "exile": True},
    "Flawless Maneuver": {     # "Creatures you control gain indestructible"
        "spot": "indestructible", "wipe": "indestructible", "creature": True},
    "Teferi's Protection": {   # "All permanents you control phase out"
        "spot": "blank", "ae": "blank", "wipe": "blank", "exile": True},
    # §0z251 (Scryfall, 2026-11-23): "Choose target creature. You lose 2
    # life. Until end of turn, that creature gains 'When this creature dies,
    # return it to the battlefield tapped under its owner's control.'" A
    # creature's death answered, priced as "indestructible" is: survives a
    # destroy, not an exile -- a FLOOR, since it also beats an edict, damage
    # and -X/-X, which an indestructible creature does not. One creature, so
    # no wrath entry (a floor). Returning tapped and entering again (its ETB)
    # are not modelled. "life" is charged as it is cast.
    "Malakir Rebirth // Malakir Mire": {
        "spot": "indestructible", "creature": True, "life": 2.0},
}


# What a protection spell gives your side UNTIL END OF TURN, so past the one
# event it answered (§0z400): (hexproof, indestructible, creatures only).
TEAM_GRANT = {
    "Heroic Intervention": (True, True, False),
    "Boros Charm": (False, True, False),
    "Dawn's Truce": (True, False, False),
    "Flawless Maneuver": (False, True, True),
}


def farewell_graveyards(g) -> None:
    """FAREWELL: "Exile all graveyards", a fourth mode (§0z400, one rule for
    every deck since §0z402): chosen when the creatures in the pod's are worth
    more mana than what your own is to you (`g.yard_worth`)."""
    theirs = sum(c.mv for o in living(g) if o.deck is not None
                 for c in o.deck.graveyard if c.kind == "creature")
    if theirs <= g.yard_worth():
        return
    while exile_a_graveyard(g):
        pass
    gone, g.graveyard[:] = list(g.graveyard), []
    g.m["farewell_yards"] += 1
    yard_hears(g, "card_left_yard", gone)


def exile_a_graveyard(g) -> int:
    """"Exile target player's graveyard" (Bojuka Bog, §0z400): the opponent's
    with the most mana value of creatures in it, what the pod brings back."""
    foes = [o for o in living(g) if o.deck is not None and o.deck.graveyard]
    if not foes:
        return 0
    o = max(foes, key=lambda o: sum(c.mv for c in o.deck.graveyard
                                    if c.kind == "creature"))
    gone = list(o.deck.graveyard)
    o.deck.graveyard.clear()
    for c in gone:
        PD.put(g, o, c, "exile")
        if c.kind == "creature":
            EV.tell(g, "yleave", o, EV.of_card(c))
    g.m["pod_yard_exiled"] = g.m.get("pod_yard_exiled", 0) + len(gone)
    return len(gone)


def grant_team(g, card, how=None) -> None:
    """`card` resolves: its grant, for the turn it is cast in. Dawn's Truce's
    gift, promised against a wrath, is the indestructible."""
    grant = TEAM_GRANT.get(card.name)
    if grant is not None:
        g.team_grant = ((g.turn, getattr(g, "pod_seat", None)),
                        (grant[0], grant[1] or how == "indestructible",
                         grant[2]))


def team_granted(g, perm, k) -> bool:
    """Is `perm` hexproof (`k` 0) or indestructible (1) by such a grant now?"""
    grant = getattr(g, "team_grant", None)
    return (grant is not None and grant[1][k]
            and grant[0] == (g.turn, getattr(g, "pod_seat", None))
            and (not grant[1][2] or is_creature_now(g, perm)))


def protection_life(g, card) -> None:
    """A protection spell's life cost, paid as it is cast (`PROTECTION`'s
    "life": Malakir Rebirth's 2, §0z251)."""
    life = PROTECTION.get(card.name, {}).get("life", 0.0)
    if life:
        g.your_life -= life
        g.m["life_lost_to_own_cards"] += life


# §0z262: TEFERI'S PROTECTION, by its text (Scryfall, 2026-11-25): "Until
# your next turn, your life total can't change and you gain protection from
# everything. All permanents you control phase out." THE OWNER'S POLICY
# (2026-11-26): "whichever comes first ... Perhaps not avoiding a boardwipe
# with just a single meaningless creature" -- cast at a pod wrath that would
# kill `teferi_wipe_min` (2) of your nontoken creatures or your commander,
# or at an opponent's drain or combat kill aimed at you that would be lethal;
# never at one spot removal. The old rule, one event of any kind blanked and
# nothing after it, lost its switch in Stage 3.4 (§0z335).
TEFERI = "Teferi's Protection"


def phased_out(g) -> bool:
    """Is Teferi's Protection's round live -- cast on the pod's round after
    your turn `g.turn`, and over when your next turn begins?"""
    t = getattr(g, "teferi_turn", None)
    return t is not None and t == g.turn


def start_teferi(g) -> None:
    g.teferi_turn = g.turn
    g.m["teferi_rounds"] += 1


def teferi_wipe_worth(g) -> bool:
    """The owner's bar: the wrath would kill at least `teferi_wipe_min` (2)
    of your nontoken creatures, or your commander. Counted in both rules'
    games when the card is in hand (`teferi_wipe_offered`)."""
    dying = [p for p in g.board if is_creature_now(g, p) and not p.is_token
             and not indestructible_of(g, p)]
    cmd = getattr(g, "commander", None)
    return (len(dying) >= g.cfg.get("teferi_wipe_min", 2)
            or any(p.card is cmd for p in dying))


def teferi_saves(g, opp) -> bool:
    """An opponent is about to kill you. True if Teferi's Protection stops
    it: its round is live already, or it is in hand and cast now, from held
    mana (§0z262)."""
    if any(c.name == TEFERI for c in g.hand):
        g.m["teferi_seen"] += 1              # §0z262: the reach
    if not phased_out(g):
        card = next((c for c in g.hand if c.name == TEFERI), None)
        if card is None:
            return False
        g.m["teferi_kill_offered"] += 1          # the reach, either rule
        if not responses_on(g) or not _cast_response(g, card, "kill", opp):
            return False
        g.m["teferi_kill_cast"] += 1
    g.m["teferi_kills_survived"] += 1
    return True


def try_protect(g, roll: float, event=None, victim=None, spell=True):
    """A protection spell held up from hand against one event.

    Returns "blank" (the event is answered), "indestructible" (it resolves,
    and the caller wraps it in `event_indestructible`) or None. `event` is
    "spot", "ae" or "wipe"; a card answers only the events its text answers
    (`PROTECTION`); with no `event`, every listed card blanks it. `spell`
    False: the event is an ability, which a counterspell cannot hit."""
    names = g.cfg.get("protection_cards", ("Heroic Intervention",))
    keyed = event is not None

    def answers(c):
        if c.name not in names:
            return None
        if not keyed:
            return "blank"
        rule = PROTECTION.get(c.name, {})
        if c.name == TEFERI:
            g.m["teferi_seen"] += 1          # §0z262: the reach
        how = rule.get(event)
        if how is None:
            return None
        if c.name == TEFERI:
            if event != "wipe":
                return None                   # §0z262: never one removal
            g.m["teferi_wipe_offered"] += 1
            if not teferi_wipe_worth(g):
                return None
        if (rule.get("creature") and event == "spot" and victim is not None
                and not is_creature_now(g, victim)):
            return None
        return how
    if responses_on(g):                      # change 3, §0z134
        return respond_to_event(g, event, victim, answers, spell)
    held = [(c, answers(c)) for c in g.hand]
    held = [(c, how) for c, how in held if how is not None]
    if not held:
        return None
    lands = sum(1 for p in g.board if p.card.is_land)
    if lands < 4:
        return None                       # not enough mana to hold it up
    if roll >= g.cfg.get("hold_up_rate", 0.60):
        return None                       # you tapped out instead
    # A blank before an indestructible grant: it answers more.
    hi, how = min(held, key=lambda ch: ch[1] != "blank")
    g.hand.remove(hi)
    if hi.name == TEFERI:
        start_teferi(g)                       # §0z262
    grant_team(g, hi, how)                    # §0z400
    protection_life(g, hi)                    # §0z251
    GF.gifted_turn(g, hi)
    if not (keyed and PROTECTION.get(hi.name, {}).get("exile")):
        g.graveyard.append(hi)            # an "Exile <this>" card is gone
    g.m["protected"] += 1
    if how == "indestructible":
        g.m["protected_indestructible"] += 1
    return how


@contextmanager
def event_indestructible(g, on: bool):
    """Permanents you control are indestructible for one event -- the grant
    of a protection spell `try_protect` returned "indestructible" for. Read
    by `is_hardy`, so `destroy` prices it as every indestructible is."""
    before = getattr(g, "protected_event", False)
    g.protected_event = before or on
    try:
        yield
    finally:
        g.protected_event = before


# ---------------------------------------------------------------------------
# Holding mana up through the pod's turn (item 24, change 3)
# ---------------------------------------------------------------------------
# Until this change, an instant was a sorcery: every engine cast it in its
# main phase or not at all. A counterspell was cast into nothing (tivit's four
# were bodies), a protection spell was cast into nothing whenever mana was
# spare -- so it was often gone by the time the pod's wrath came -- and when
# it was still in hand `try_protect` asked a 60% roll (`hold_up_rate`) and
# four lands instead of the mana. And a threat that lands and wins in one
# round of the pod's turns (§0z131's lead 0) could not be answered.
#
# Under `pod_responses`:
#   * PURE RESPONSES are held: never cast in a main phase (`hold_answer`).
#   * MANA IS REAL: a held card is cast on the pod's turn only if what you
#     left untapped pays for it -- each engine's own `response_pay`. The
#     roll and the four lands are gone.
#   * THREE WINDOWS. The pod's removal and wraths aimed at you
#     (`respond_to_event`, from `try_protect`): a protection spell, or a
#     counterspell. A spell or loop that wins (`pod_wins.countered`,
#     `stopped`): a counterspell that can counter it, or an instant answer
#     that can hit a piece of it. And the end of the pod's round
#     (`end_step_answers`): a held instant answer at what is out, with what
#     is left.
#   * TEMPO: `response_reserve`. "leftover" (the default) spends only what
#     the main phase did not; "hold" keeps the cheapest held response
#     castable (`reserve_holds`). §0t is why both are measured: a reserve
#     that casts more of the card it holds for can still lose games.
#
# NOT MODELLED, floors: no deck runs a flash creature, so flash has no
# consumer.
def responses_on(g) -> bool:
    return bool(pod_knob(g.cfg, "pod_responses"))


_PURE_FIELDS = ("pod_damage", "drain", "lifegain", "tokens", "treasures",
                "script", "discards", "miracle_cost")


def pure_response(g, card) -> bool:
    """A card whose ONLY modelled use is a response: a counterspell
    (`_removal.COUNTERS`, generated), or a protection spell this engine
    lists with nothing else modelled -- Boros Charm's 4 damage keeps it a
    main-phase card. Pure responses are never cast in a main phase."""
    if card.name in _removal.COUNTERS or card.name in VOTE_COUNTERS:
        return True
    names = g.cfg.get("protection_cards", ("Heroic Intervention",))
    if card.name not in names or card.name not in PROTECTION:
        return False
    return all(not getattr(card, f, None) for f in _PURE_FIELDS)


# SPLIT DECISION {1}{U} instant: "Choose target instant or sorcery spell.
# Starting with you, each player votes for denial or duplication. If denial gets
# more votes, counter the spell. If duplication gets more votes or the vote is
# tied, copy the spell." (§0z399; it was cast in a main phase at nothing.)
VOTE_COUNTERS = frozenset({"Split Decision"})


def vote_counters(g, card_name) -> bool:
    """A counterspell the table votes on, aimed at what hurts everybody -- a
    wrath, or the spell a win hangs on: you and the others outvote its caster
    while there is another. Its copy of a removal spell, and of a spell of
    yours on a tie, are not modelled: a floor."""
    return card_name in VOTE_COUNTERS and len(living(g)) >= 2


def counter_hits(card_name, spell: str) -> bool:
    """Can this counterspell counter a spell of this kind? `spell` is
    "instant_sorcery" (the pod's removal and wraths) or a permanent
    type."""
    what = _removal.COUNTERS.get(card_name, (None,))[0]
    if what == "spell":
        return True
    if what == "noncreature":
        return spell != "Creature"
    if what == "instant_sorcery":
        return spell == "instant_sorcery"
    if what == "enchantment_instant_sorcery":      # Swan Song, §0z313
        return spell in ("instant_sorcery", "Enchantment")
    return False


# §0z261: "If you control a commander, you may cast this spell without
# paying its mana cost." Read from Scryfall (2026-11-25), held by hand.
# BLIND to any other card in the lists with this text: nothing derives the
# set, and none was searched for -- said, not checked.
FREE_WITH_COMMANDER = frozenset({"Flawless Maneuver"})


def free_with_commander(g, card) -> bool:
    """Is `card` free now -- one of FREE_WITH_COMMANDER, with your commander
    on the battlefield (`flawless_free`; False is the printed cost always)?"""
    if card.name not in FREE_WITH_COMMANDER:
        return False
    cmd = getattr(g, "commander", None)
    if cmd is None or not any(p.card is cmd for p in g.board):
        return False
    g.m["free_with_commander_offered"] += 1    # either rule: the reach
    return bool(g.cfg.get("flawless_free", True))


def response_cost_of(g, card) -> dict:
    """What `card` costs to cast now, on the pod's turn: the engine's optional
    `response_cost` hook (§0z322), else the printed cost."""
    rc = getattr(g, "response_cost", None)
    return dict(rc(card)) if rc is not None else dict(card.cost)


def _cast_response(g, card, kind, against=None, stake=9.0) -> bool:
    """You cast `card` from held mana, on the pod's turn; True if it
    RESOLVED. False, and nothing moves, if the mana is not there. `against`,
    the opponent whose spell it answers, may counter it by what hangs on it
    (`stake`, `stack.your_spell`, §0z345): then it is paid for, in the
    graveyard, and False."""
    return pay_response(g, card, kind,
                        lambda: ST.your_spell(g, card, stake, against))


def pay_response(g, card, kind, resolved=lambda: True, now=False) -> bool:
    """`_cast_response`'s cast: the cost, the zones, what resolving does.
    `now` pays as on your own turn. The caller's options are a snapshot
    (§0z19): one of them may have been cast in a war over an earlier one."""
    if ST.on(g) and not any(c is card for c in g.hand):
        return False
    if SX.quiet(g):                       # Grand Abolisher's turn, §0z360
        g.m["you_were_silenced"] += 1
        return False
    pay = getattr(g, "response_pay", None)
    # The engine's optional `response_cost(card)` hook (§0z322): what the
    # card costs to cast NOW, its reductions applied -- the Saga engine's
    # Geist of Saint Thalia ("Noncreature spells you cast cost {1} less")
    # reduced only main-phase casts, so every instant cast on the pod's turn
    # paid the printed cost. An engine without the hook pays the printed
    # cost, as every engine always did.
    cost = response_cost_of(g, card)
    free = free_with_commander(g, card)
    if free:
        cost = {}
    if pay is None or not (pay(cost, now=True) if now else pay(cost)):
        return False
    if free:
        g.m["free_with_commander"] += 1
    if ST.on(g):
        # Cast (601.2i, its triggers), then the stack, then what it does.
        g.hand.remove(card)
        g.m["responses_cast"] += 1
        g.m[f"responses_{kind}"] += 1
        hook = getattr(g, "response_cast", None)
        if hook is not None:
            hook(card)
        EV.tell(g, "cast", None, EV.of_yours(card))
        rule = PROTECTION.get(card.name, {})
        if not resolved():
            g.m["responses_countered"] += 1
            g.graveyard.append(card)
            return False
        if card.name == TEFERI:
            start_teferi(g)
        protection_life(g, card)
        if not rule.get("life"):
            spell_life_loss(g, card)
        if not rule.get("exile"):
            g.graveyard.append(card)
        return True
    if card.name == TEFERI:
        start_teferi(g)                       # §0z262
    g.hand.remove(card)
    protection_life(g, card)                  # §0z251
    if not PROTECTION.get(card.name, {}).get("exile"):
        g.graveyard.append(card)
    g.m["responses_cast"] += 1
    g.m[f"responses_{kind}"] += 1
    # §0z323: a spell cast HERE, on the pod's turn, is a
    # spell cast like any other. It used to skip the two things the main
    # phase's cast report (`countered`) does: the spell's own "You lose N
    # life." (Anguished Unmaking's 3 went uncharged on this path, 0 of 62)
    # and the engine's cast triggers (Aetherflux Reservoir, extort). Every
    # pod-turn cast in this module comes through here (`teferi_saves`,
    # `respond_to_event`, `end_step_answers`). A
    # protection spell's life is `protection_life`'s, already paid above, so
    # it is not charged twice (Malakir Rebirth is in both tables). The
    # engine's `response_cast(card)` hook is optional: an engine without
    # one has no cast triggers to fire here.
    if not PROTECTION.get(card.name, {}).get("life"):
        spell_life_loss(g, card)
    hook = getattr(g, "response_cast", None)
    if hook is not None:
        hook(card)
    return True


def _by_cost(cards):
    return sorted(cards, key=lambda c: (c.mv, c.name))


def respond_to_event(g, event, victim, protect_how, spell=True):
    """`try_protect` under `pod_responses`: the pod's removal (`event` spot
    or ae) or wrath is on the stack, aimed at you. A protection spell that
    answers it, else a counterspell -- a spot removal only when its target
    is worth one (`response_threat`, 4.0: the pod's own `counter_threshold`),
    an artifact removal or a wrath always. Cheapest first, a blank before an
    indestructible grant. Paid from held mana; None if nothing could be.
    A counterspell returns "countered", not "blank": a countered wrath never
    resolves, where a phased-out board only saves yours."""
    caster = getattr(g, "event_caster", None)
    stake = (threat_of(g, victim) if victim is not None else
             ST.TOP if event == "wipe" else 4.0)
    shield = [(c, protect_how(c)) for c in g.hand]
    shield = [(c, how) for c, how in shield if how is not None]
    for c, how in sorted(shield, key=lambda ch: (ch[1] != "blank", ch[0].mv)):
        if _cast_response(g, c, "protect", caster, stake):
            g.m["protected"] += 1
            grant_team(g, c, how)                        # §0z400
            GF.gifted_turn(g, c)
            if how == "indestructible":
                g.m["protected_indestructible"] += 1
            return how
    if not spell or (event == "spot" and victim is not None
                     and threat_of(g, victim) < g.cfg.get(
                         "response_threat", 4.0)):
        return None
    for c in _by_cost(c for c in g.hand
                      if counter_hits(c.name, "instant_sorcery")
                      or event == "wipe" and vote_counters(g, c.name)):
        if _cast_response(g, c, "counter_removal", caster, stake):
            g.m["protected"] += 1
            pod_gift(g, getattr(g, "event_caster", None), c.name)  # §0z241
            return "countered"
    return None


def end_step_answers(g) -> int:
    """At the end of the pod's round, a held instant answer is cast at what
    `answer_target` aims at, with whatever mana is still untapped -- the mana
    a sorcery-speed pilot would have wasted."""
    if not (responses_on(g) and pod_threats_on(g)) or g.result is not None:
        return 0
    n = 0
    for c in _by_cost([c for c in g.hand if "Instant" in c.types
                       and c.name in ANSWERS and "wipe" not in c.tags]):
        reach = ANSWERS[c.name]
        pick = answer_target(g, reach)
        if pick is None or not _cast_response(g, c, "end_step", pick[0], 4.0):
            continue
        n += sum(PP.answered(g, c.name, reach) for _ in range(reach.n))
    return n


def _add_costs(a, b):
    out = dict(a)
    for k, v in b.items():
        out[k] = out.get(k, 0) + v
    return out


def reserve_holds(g, card) -> bool:
    """`response_reserve="hold"`: the pilot will not cast `card` if paying
    for it would leave the cheapest held response unpaid -- the tempo a
    counterspell really costs. Not when that response could not be paid
    anyway, so a reserve never holds for nothing. "leftover" (the default)
    never holds. The card's printed cost, before any reduction: a floor on
    what the main phase can afford beside the reserve."""
    if g.cfg.get("response_reserve", "leftover") != "hold" or card.is_land:
        return False
    pay = getattr(g, "response_pay", None)
    if pay is None:
        return False
    held = [c for c in g.hand if c is not card and (
        pure_response(g, c) or ("Instant" in c.types and c.name in ANSWERS))]
    if not held:
        return False
    keep = _by_cost(held)[0]
    if not pay(dict(keep.cost), dry=True, now=True):
        return False
    return not pay(_add_costs(card.cost, keep.cost), dry=True, now=True)


# ---------------------------------------------------------------------------
# Interaction events
# ---------------------------------------------------------------------------

def ward_of(g, perm):
    """A permanent's own ward (§0z224, `_evasion.WARD`, generated): N for
    "Ward {N}", ("life", N) for "Ward--Pay N life", None without. The pod's
    removal paid no ward before §0z224."""
    from edhmc.decks._evasion import WARD
    own = WARD.get(perm.card.name)
    if own is not None:
        return own
    # HEXING SQUELCHER'S GRANT, by name (a grant is not in the generated set):
    # "Other creatures you control have 'Ward--Pay 2 life.'" (Scryfall,
    # 2026-11-16).
    if (perm.card.name != "Hexing Squelcher" and g.has("Hexing Squelcher")
            and is_creature_now(g, perm)):
        return ("life", 2)
    return None


def ward_payable(g, opp, perm, cost) -> bool:
    """Can and would `opp` pay the ward of your permanent, if it has one, on
    top of a spell that costs it `cost` (702.21a, 601.2h)? Mana from what it
    has untapped now; life if that leaves it any. An ability costs nothing
    more, so its `cost` is 0. The average removal spell's cost stood here
    until §0z380."""
    w = ward_of(g, perm)
    if w is None:
        return True
    if isinstance(w, tuple):
        return opp.life > w[1]
    return opp.mana_left >= cost + w - 1e-9


def ward_choice(g, opp, victim, targets, cost):
    """WARD (702.21a: "Whenever this permanent becomes the target of a spell
    or ability an opponent controls, counter it unless that player pays
    [cost]"), for the pod's spot removal (§0z224; Tivit's ward {3}, Roaming
    Throne's {2}, Hexing Squelcher's 2 life). A pod that cannot pay
    (`ward_payable`) does what a player does before casting: aims at your
    best target it can pay for instead, and holds the removal if there is
    none. Returns the victim, or None to cast nothing; `settle_ward` pays."""
    if ward_payable(g, opp, victim, cost):
        return victim
    rest = [p for p in targets if ward_payable(g, opp, p, cost)]
    g.m["ward_redirects"] += 1
    if not rest:
        g.m["ward_answers_held_back"] += 1
        return None
    return max(rest, key=lambda p: threat_of(g, p))


def settle_ward(g, opp, victim) -> None:
    """The spell is cast, the ward triggers, and `opp` pays."""
    w = ward_of(g, victim)
    if w is None:
        return
    if isinstance(w, tuple):
        lose = float(w[1])
        opp.life -= lose
        g.m["ward_life_paid"] += lose
        lost_life(g, [(opp, lose)])
    else:
        g.m["ward_paid"] += 1
        charge_ward(g, opp, float(w))                        # §0z237


def untargetable(g, perm) -> bool:
    """§0z291: a permanent with its OWN hexproof or shroud (`_evasion.
    HEXPROOF`, generated from Scryfall's keywords: Argothian Enchantress,
    Sylvan Caryatid) is never the pod's target. Grants are read where they
    live (`commander_shrouded`, `PROTECTION`). A TOKEN's is on its own card
    (`Card.hexproof`, set where the text makes it: Kiora's Kraken, §0z340).
    No switch (702.11b; Stage
    3.4, §0z335): the old engine's removal targeted it."""
    from edhmc.decks._evasion import HEXPROOF
    granted = getattr(g, "hexproof_granted", None)          # §0z400
    if granted is not None and granted(perm):
        return True
    return perm.card.hexproof or perm.card.name in HEXPROOF \
        or AT.protected(g, perm) or team_granted(g, perm, 0)    # §0z400


def worth_a_card(g, perm) -> bool:
    """THE POD'S CHOICE, not a rule: nobody spends a card on a token that
    threatens nothing -- a Treasure, a Clue (§0z340). A sweeper is not aimed
    and does not ask."""
    return not perm.is_token or threat_of(g, perm) > 0


def _spot_targets(g, types="") -> list:
    """What the pod's spot removal may target: your nonland permanents, less
    a shrouded commander and anything hexproof (`untargetable`). TOKENS
    INCLUDED since §0z340: no rule spares one, and the pod never pointed at a
    token before. Whether it WANTS one is `threat_of`'s (a token at 0.15 of a
    card, its pilot's choice) and `worth_a_card`'s. `types`: a card's own,
    which may name lands (§0z366)."""
    targets = [p for p in g.board
               if not p.card.is_land and worth_a_card(g, p)
               and not untargetable(g, p)]
    targets += animated_lands(g, targeted=True)               # §0z291
    if set(types) & set("LAE") and RZ.on(g):
        moving = animated_lands(g)
        targets += [p for p in g.board if p.card.is_land
                    and set(RZ.letters(p)) & set(types)
                    and not is_creature_now(g, p)
                    and not any(p is q for q in moving)
                    and not untargetable(g, p)]
    if commander_shrouded(g):
        targets = [p for p in targets if p.card is not g.commander]
    return targets


def _spot_at_you(g, rolls, opp, answer, victim=None, source=None,
                 text=None) -> None:
    """An opponent's answer aimed at you: `answer` is the card of its hand,
    with its counter's name, or an ability's text (`source`, whose). The
    victim is your most threatening legal target unless a held answer (A6)
    names one; a warded victim is paid for or re-aimed (§0z224)."""
    card, what = answer
    text = text or getattr(card, "data", card)          # §0z396: its X chosen
    if phased_out(g):
        g.m["teferi_spared"] += 1             # §0z262: nothing to target
        return
    targets = _spot_targets(g, text[2])
    by = source or (card if hasattr(card, "data") else None)
    targets = [p for p in targets if PD.hits_yours(g, p, text)
               and PD.aims(p, by)]
    if getattr(by, "kind", "") == "creature" and protected_from_creatures(g):
        targets = [p for p in targets                # Serra's Emissary, §0z400
                   if not is_creature_now(g, p)]
    if not targets:
        return
    if victim is None or victim not in targets:
        victim = max(targets, key=lambda p: threat_of(g, p))
    cost = 0 if what == "ability" else SX.cost(opp, card)
    victim = ward_choice(g, opp, victim, targets, cost)
    if victim is None:
        return
    if what != "ability":
        PD.spend_answer(g, opp, card, cost, what)
    settle_ward(g, opp, victim)
    if mother_protects(g, victim):        # her {T}, §0z118
        return
    # Optional protocol hook (§0z261): a creature that protects ITSELF at
    # the cost the engine pays -- shilgengar's Cartel Aristocrat. Absent,
    # nothing changes.
    g.pod_fate = text[1]                               # Wyll's Reversal, §0z400
    g.event_caster = opp                               # §0z241, §0z400
    self_protects = getattr(g, "self_protects", None)
    if self_protects is not None and self_protects(victim):
        return
    how = try_protect(g, rolls[5], what if what == "ae" else "spot", victim,
                      spell=what != "ability")
    if how in ("blank", "countered"):
        return
    # Optional protocol hook (§0z77): the pod's spot removal is a spell, and
    # "becomes the target of a spell" is a trigger condition -- Goldspan
    # Dragon's Treasure. Fired whether or not the spell then destroys it.
    # Not fired when `try_protect` blanks the event above: that path never
    # names a victim, a floor said out loud.
    targeted = getattr(g, "on_targeted", None)
    if targeted is not None and what != "ability":     # "of a spell", §0z400
        targeted(victim)
    fate, g.pod_worth_hit = text[1], victim.card.mv
    if how is None and is_creature_now(g, victim) and ST.sacrifice_in_response(
            g, [victim], fate):
        g.m["removal_fizzled"] += 1                    # 608.2b, §0z345
        return
    if _top_saved(g, [victim]):                        # §0z382
        g.m["removal_fizzled"] += 1
        return
    power = GF.power_of(g, victim)
    with event_indestructible(g, how == "indestructible"):
        if leaves_by(g, victim, fate):
            g.m["ae_removal_eaten" if what == "ae" else "removal_eaten"] += 1
            GF.give(g, g, by, power)                       # §0z368
    if what != "ability":
        PD.trigger(g, opp, card, "cast")


def leaves_by(g, perm, fate) -> bool:
    """Your permanent leaves by the fate the pod's own card names (§0z348):
    "destroy", "dies" (a sacrifice, -X/-X), "exile", "hand", "library", or
    one of `pod_theft.FATES`."""
    if fate in ("destroy", "dies"):
        return destroy(g, perm, destroys=fate == "destroy")
    if fate in TH.FATES:                                  # §0z356
        return TH.from_you(g, g.event_caster, perm, fate)
    g.m[f"pod_answer_{fate}"] += 1
    return leave_undying(g, perm, fate)


def _top_saved(g, doomed) -> bool:
    from edhmc.engine import top_saved
    return top_saved(g, doomed)


@at_once
def resolve_wrath(g, opp, rolls, fate, boards, yours, spell=True,
                  name="a wrath", tokens=False) -> None:
    """`opp`'s wrath, cast and paid for, resolves unless it is stopped. The
    card says what it takes (§0z348): `boards()` clears the opponents',
    `yours(p)` names your permanents, `fate` is how they leave (`leaves_by`).
    `spell` False: an ability, which no counterspell stops. `tokens`: it takes
    artifacts of mana value 0, so the tokens you keep as a count go too."""
    g.event_caster = opp                               # §0z241
    if spell and ST.rivals_stop(g, opp, name, lambda r: ST.board_stake(g, r)):
        g.m["rivals_stopped_wipe"] += 1                # §0z345
        return
    if phased_out(g):
        # §0z262: your permanents are phased out; the wrath resolves for
        # everyone else, as the "blank" branch below has it.
        g.m["teferi_spared"] += 1
        boards()
        g.m["wipes_suffered"] += 1
        return
    how = try_protect(g, rolls[5], "wipe", spell=spell)
    if how == "countered":
        # A COUNTERED wrath never resolves (§0z134): unlike phasing out
        # (below), nobody's creatures die, the pod's included.
        g.m["wipes_countered"] += 1
        return
    if how == "blank":
        # Phasing out saves YOUR permanents; the wrath still resolves for
        # everyone else (§0z118).
        boards()
        g.m["wipes_suffered"] += 1
        return
    # Optional protocol hook (2026-10-01, trostani): a response FROM THE
    # BATTLEFIELD -- Selfless Spirit, King Darien -- that grants indestructible
    # before the wrath resolves. `try_protect` above answers from HAND only.
    # The grant is read by `indestructible_of` through `indestructible_granted`.
    respond = getattr(g, "before_wipe", None)
    if respond is not None:
        respond()
    if how is None:                                    # §0z345
        ST.sacrifice_in_response(
            g, [p for p in g.board if is_creature_now(g, p)
                and not p.card.is_land and yours(p)], fate)
    _top_saved(g, [p for p in g.board if yours(p)])            # §0z382
    with simultaneous(g), event_indestructible(g, how == "indestructible"):
        doomed = [p for p in g.board if yours(p)]
        if tokens:                       # first: what hears them may die too
            g.m["pod_wipe_tokens"] += sweep_counted_tokens(g, fate)
        for p in doomed:
            leaves_by(g, p, fate)
    boards()
    g.m["wipes_suffered"] += 1


# Cards that grant indestructible to OTHER permanents you control, for as
# long as they are on the battlefield -- not a static per-card tag (that would
# say the GRANTED permanent is always indestructible, which tag_flying.py's
# generated set deliberately refuses to claim) and not "until end of turn"
# either, so it does not fit `try_protect`'s one-shot shape. Checked by name
# here, the same way `flying_of` special-cases three conditional fliers.
GRANTS_INDESTRUCTIBLE = {"Avacyn, Angel of Hope"}


# A WRATH THAT IS A CARD'S OVERLOAD (§0z118). "Destroy target creature ...
# Overload {2}{W}{W}": Damn is cast for {B}{B} as single-target removal --
# blind here, the pod's creatures are a count -- and is a wrath ONLY when
# overloaded. It carried the `wipe` tag at {B}{B}, a two-mana wrath. The main
# phases cast a gated wipe at THIS cost (`wipe_mode_cost`); a cast that cannot
# overload (Bolas's Citadel pays life INSTEAD of the mana cost, and overload
# is an alternative cost too) is not a wipe.
OVERLOAD_WIPES = {"Damn": {"gen": 2, "W": 2}}


def wipe_mode_cost(g, card, base, units=None):
    """What a `wipe`-tagged card costs when it is cast AS the wipe: its
    overload for an `OVERLOAD_WIPES` card, otherwise `base`, unchanged.

    UNDER `pod_threats` (§0z138) an overload card is priced at `base` -- its
    single-target mode -- when that mode is ready and either the wipe gate
    refuses the wrath or the overload cannot be paid from `units`: a pilot
    with {B}{B} and a creature piece out does not sit on Damn for four turns
    waiting to afford the wrath. The choice is noted on the game
    (`g.single_mode`) and read back when the spell resolves (`cast_single`),
    so the mode the cast was priced at is the mode it resolves in."""
    if not (card.name in OVERLOAD_WIPES and "wipe" in card.tags):
        return base
    over = dict(OVERLOAD_WIPES[card.name])
    single = single_target_ready(g, card) and (
        not should_cast_own_wipe(g, card)
        or (units is not None and _can_pay(over, units) is None))
    if single:
        g.single_mode = card
    elif getattr(g, "single_mode", None) is card:
        g.single_mode = None
    return base if single else over


def _can_pay(cost, units):
    from edhmc.engine import can_pay
    return can_pay(cost, units)


def overload_only(g, card) -> bool:
    """Is this card a wipe only when overloaded? A cast that pays some other
    cost (life, nothing) gets the single-target mode instead."""
    return card.name in OVERLOAD_WIPES


# THE OTHER MODE, UNDER `pod_threats` (item 24, §0z138). Without it, Damn
# for {B}{B} is "destroy target creature" against a pod whose creatures are a
# count, so the main phases cast it only as the wrath. Under `pod_threats` a
# creature PIECE is a target: when the wipe gate refuses the wrath and a piece
# the printed mode can hit is out, the pilot casts it for its printed cost as
# a spot answer. Its reach is derived from the census clause, as every other
# answer's is. `overload_single_target=False` is the wrath-only pilot.
# Through Bolas's Citadel too since §0z160 (`karlov.citadel_dead`): off the
# top Damn cannot be overloaded, so it is this mode or nothing.
SINGLE_TARGET = {name: answer_reach(
                     _removal.INTERACTION[name][2])._replace(name=name)
                 for name in OVERLOAD_WIPES}


def single_target_ready(g, card) -> bool:
    """Is the single-target mode of this overload card castable as an answer
    right now: `pod_threats` on, the knob on, and a piece it can hit out?"""
    if (card.name not in SINGLE_TARGET or not overload_only(g, card)
            or not pod_threats_on(g)
            or not g.cfg.get("overload_single_target", True)):
        return False
    return answer_target(g, SINGLE_TARGET[card.name]) is not None


def cast_single(g, card) -> bool:
    """Is THIS cast of `card` its single-target mode -- the mode
    `wipe_mode_cost` priced it at, and still ready? A pilot behind on board
    who can pay the overload takes the wrath, which also takes the pieces
    its scope reaches (`wipe_takes`)."""
    return (getattr(g, "single_mode", None) is card
            and single_target_ready(g, card))


def own_wipe_castable(g, card) -> bool:
    """The main phases' gate for a `wipe`-tagged card: the wipe gate agrees,
    or (§0z138) its single-target mode is ready. Any other card passes."""
    if "wipe" not in card.tags:
        return True
    return should_cast_own_wipe(g, card) or single_target_ready(g, card)


# YOUR OWN SWEEPERS, classified by whether INDESTRUCTIBLE stops them. Each
# entry quotes the clause that decides it -- not a judgement call, and not
# guessed: every line below was read from `api.scryfall.com` on 2026-09-11.
#
# CHECKED, not merely asserted -- see check_wipe_coverage(). A `wipe`-tagged
# card in a deck that is in neither set raises, because the failure mode is a
# card silently taking the wrong branch. §0q.
WIPE_IGNORES_INDESTRUCTIBLE = {
    "Toxic Deluge":
        "All creatures get -X/-X until end of turn.",
    "Farewell":
        "Choose one or more - Exile all artifacts. - Exile all creatures. ...",
    "Promise of Loyalty":
        "Each player puts a vow counter on a creature they control and "
        "SACRIFICES the rest.",
    "Massacre Wurm":
        "creatures your opponents control get -2/-2 until end of turn.",
}

WIPE_DESTROYS = {
    "Damn": "Overload {2}{W}{W} ... Destroy target creature -> each creature.",
    "Damnation": "Destroy all creatures. They can't be regenerated.",
    "Wrath of God": "Destroy all creatures. They can't be regenerated.",
    "Austere Command": "Choose two - ... Destroy all creatures with mana value "
                       "3 or less. - Destroy all creatures with mana value 4 "
                       "or greater.",
    "Ultima": "Destroy all artifacts and creatures. End the turn.",
    "Ondu Inversion": "Destroy all nonland permanents.",
    "Ruinous Ultimatum": "Destroy all nonland permanents your opponents "
                         "control.",                            # §0z325
    "Culling Ritual": "Destroy each nonland permanent with mana value 2 or "
                      "less.",
    # DAMAGE, not destruction -- and indestructible survives damage just as it
    # survives "destroy", so this belongs on this side of the split. It is the
    # one entry here whose clause does not contain the word.
    "Blasphemous Act": "Blasphemous Act deals 13 damage to each creature.",
    "Sadistic Shell Game": "each player chooses a creature you don't control. "
                           "DESTROY the chosen creatures.",
    "Magister of Worth": "If condemnation gets more votes or the vote is tied, "
                         "DESTROY all creatures other than this creature.",
    "Coercive Portal": "If carnage gets more votes, sacrifice this artifact "
                       "and DESTROY all nonland permanents.",
    # DAMAGE, Blasphemous Act's side of the split; one-sided, so it never
    # reaches your board (lorehold candidate, 2026-10-09).
    "Immolating Gyre": "Immolating Gyre deals X damage to each creature and "
                       "planeswalker you don't control, where X is the number "
                       "of instant and sorcery cards in your graveyard.",
}


def check_wipe_coverage(decks):
    """Every `wipe`-tagged card must be classified ON PURPOSE.

    `decks` is {name: [Card, ...]}. The two sets above decide which branch a
    sweeper takes in `resolve_own_wipe`, and a card in neither would silently
    take the destroys-branch and be wrong for exactly the cards that most need
    it right -- an exile or a -X/-X wipe that the model lets an indestructible
    creature walk away from.

    This is the §0q rule applied in the same change that introduces the set:
    a hand-maintained name set is a claim, so it gets a check, and the check is
    proved to fail (see tests/test_pod_damage_and_wipes.py --mutate).

    A name in a set that is in no deck is stale rather than dangerous, so it
    is reported and not raised on -- `Coercive Portal` is not `wipe`-tagged at
    all (it is a permanent with a script that calls `resolve_own_wipe`), so it
    is expected to show up there.
    """
    tagged = {c.name for deck in decks.values() for c in deck
              if "wipe" in c.tags}
    both = WIPE_IGNORES_INDESTRUCTIBLE.keys() & WIPE_DESTROYS.keys()
    if both:
        raise SystemExit(
            f"\n{len(both)} sweeper(s) are in BOTH wipe sets, so which branch "
            f"they take depends on lookup order:\n"
            + "".join(f"    {n}\n" for n in sorted(both))
            + "A sweeper either gets around indestructible or it does not.")
    unclassified = tagged - WIPE_IGNORES_INDESTRUCTIBLE.keys() - WIPE_DESTROYS.keys()
    if unclassified:
        raise SystemExit(
            f"\n{len(unclassified)} `wipe`-tagged card(s) are in neither "
            f"WIPE_IGNORES_INDESTRUCTIBLE nor WIPE_DESTROYS:\n"
            + "".join(f"    {n}\n" for n in sorted(unclassified))
            + "Read the oracle text and add it to one, WITH THE CLAUSE. A "
              "destroy effect is stopped by indestructible; exile, sacrifice "
              "and -X/-X are not, and damage IS. Do not guess -- "
              "api.scryfall.com is the source of truth.")
    no_clause = [n for n, why in
                 list(WIPE_IGNORES_INDESTRUCTIBLE.items()) + list(WIPE_DESTROYS.items())
                 if not (why or "").strip()]
    if no_clause:
        raise SystemExit(
            f"\n{len(no_clause)} sweeper(s) are classified with no clause:\n"
            + "".join(f"    {n}\n" for n in sorted(no_clause))
            + "The quoted clause IS the evidence. Without it the entry is an "
              "assertion that the next reader cannot check.")
    stale = ((WIPE_IGNORES_INDESTRUCTIBLE.keys() | WIPE_DESTROYS.keys())
             - tagged - {"Coercive Portal"})
    return sorted(stale)


# WHAT EACH OF YOUR SWEEPERS DESTROYS (§0z118). Every one of these resolved
# as "destroy all creatures" on both sides until then. Read from
# `api.scryfall.com` on 2026-10-07:
#
#   Culling Ritual      "Destroy each nonland permanent with mana value 2 or
#                       less. Add {B} or {G} for each permanent destroyed this
#                       way." Rendmaw (MV 5) used to die to it; Sol Ring, the
#                       signets, the Myr and every token did not.
#   Ondu Inversion      "Destroy all nonland permanents."
#   Ultima              "Destroy all artifacts and creatures. End the turn."
#   Promise of Loyalty  "Each player puts a vow counter on a creature they
#                       control and sacrifices the rest." The vow ("can't
#                       attack you") is a counter on the body (`vow`, §0z372).
#
# `own_wipe_scope=False` is the old creature wipe for all four.
OWN_WIPE_SCOPE = {
    "Culling Ritual": "mv2",
    "Ondu Inversion": "nonland",
    "Ruinous Ultimatum": "nonland",                 # one-sided, §0z325
    "Ultima": "artifacts_creatures",
    "Promise of Loyalty": "keep_one",
    # X damage, X = instants and sorceries in YOUR graveyard (2026-10-09).
    "Immolating Gyre": "damage_x",
    # "creatures your opponents control get -2/-2 until end of turn." A
    # one-sided wipe, so the scope only matters to the pod's side: every one
    # of their creatures dies on the count (the old rule, an overstatement
    # its BLIND_BUT_LIVE note names), toughness 2 or less under
    # `pod_bodies` (item 24, change 1).
    "Massacre Wurm": "minus_2",
}


def own_wipe_scope(g, card):
    if card is None or not g.cfg.get("own_wipe_scope", True):
        return None
    return OWN_WIPE_SCOPE.get(card.name)


def own_wipe_victims(g, card, deluge_at=None) -> list:
    """YOUR permanents this sweeper would take, before indestructible --
    the one list `resolve_own_wipe` destroys and the wipe gate prices.
    Toxic Deluge paid below the kill-everything X (§0z323, `deluge_paid`)
    spares your creatures tougher than the X paid; `deluge_at` is the X the
    resolution paid (read before the life left), None for the gate's."""
    if card is not None and card.name == "Toxic Deluge":
        x = deluge_paid(g) if deluge_at is None else deluge_at
        if x < deluge_x(g):
            return [p for p in own_wipe_victims(g, None)
                    if int(g.toughness_of(p)) <= x]
    scope = own_wipe_scope(g, card)
    if scope == "nonland":
        return [p for p in g.board if not p.card.is_land]
    if scope == "artifacts_creatures":
        return [p for p in g.board if not p.card.is_land
                and (is_creature_now(g, p) or "Artifact" in p.card.types)]
    if scope == "mv2":
        return [p for p in g.board if not p.card.is_land and p.card.mv <= 2]
    creatures = ([p for p in g.board if is_creature_now(g, p)]
                 + animated_lands(g))                          # §0z291
    if scope == "keep_one" and creatures:
        # The vow goes on the commander if it is there, else the biggest.
        keep = next((p for p in creatures if p.card is g.commander),
                    max(creatures, key=g.power_of))
        creatures = [p for p in creatures if p is not keep]
    modes = PP.modes(g, card)                  # Farewell's others, §0z344
    if modes:                      # an artifact land is an artifact, §0z402
        creatures += [p for p in g.board
                      if any(PP.LETTER.get(t, "-") in modes
                             for t in p.card.types)
                      and not any(p is q for q in creatures)]
    return creatures


def kill_pod_count(g, o, n, biggest=True, destroy=False) -> int:
    """Kill `n` of this opponent's creatures by a path that names how many
    and not which -- an edict, a fight, annihilator, Sadistic Shell Game --
    the toughest first when `biggest` (the pilot's pick,
    and what an opponent's best blocker is), else the smallest (what an
    opponent SACRIFICES). Each is a death event.
    `destroy` (§0z343): the path destroys or deals damage, so the pilot picks
    among the ones that can die; a sacrifice takes any."""
    bodies = pod_bodies(g, o)
    if destroy and any(hardy_body(b) for b in bodies):
        can = [i for i, b in enumerate(bodies) if not hardy_body(b)]
        doomed = set(sorted(can, key=lambda i: bodies[i].toughness,
                            reverse=biggest)[:max(0, int(n))])
        return kill_pod_bodies(g, o, at_places(doomed)) if doomed else 0
    k = min(int(n), len(bodies))
    if k <= 0:
        if n >= o.creatures:
            o.creatures = 0.0
        return 0
    order = sorted(range(len(bodies)), key=lambda i: bodies[i].toughness,
                   reverse=biggest)
    doomed = set(order[:k])
    zero = n >= o.creatures          # the count's own arithmetic hit 0
    killed = kill_pod_bodies(g, o, at_places(doomed))
    if zero:
        o.creatures = 0.0            # the fraction goes too, as it did
    return killed


def own_wipe_body_rule(g, card):
    """Which of an opponent's bodies your sweeper kills --
    ONE rule for the wipe gate and the resolution. X damage kills toughness
    X or less, -2/-2 toughness 2 or less, "mana value 2 or less" its own
    words; Promise of Loyalty ("keep_one") keeps the toughest; every other
    sweeper kills them all (None)."""
    scope = own_wipe_scope(g, card)
    if scope == "damage_x":
        x = gyre_x(g)
        return lambda b: b.toughness - marked_on(g, b) <= x
    if scope == "minus_2":
        return lambda b: b.toughness <= 2
    if scope == "mv2":
        return lambda b: b.mv <= 2
    if scope == "keep_one":
        return "keep_one"
    return None


def minus_two_pod(g, card, static=False) -> int:
    """"Creatures your opponents control get -2/-2" -- Massacre Wurm's ETB in
    shilgengar and Elesh Norn's static (§0z151). The bodies
    of toughness 2 or less die, each a death event
    (`wipe_permanents`, scope "minus_2") -- the rule
    rendmaw's Wurm already got through `resolve_own_wipe`. Returns the bodies
    killed. Bite of the Black Rose's sickness is this too (§0z402).

    `static` (§0z268): Elesh Norn's -2/-2, which the bodies already carry
    when `pod_pt_shift` reads it -- so it kills what that shift took to 0
    or less, the same bodies; a survivor keeps the -2/-2. Massacre Wurm's
    is not static: it kills toughness 2 or less as the bodies stand (on top
    of Norn's), and its survivors have it until end of turn
    (`until_end_of_turn`)."""
    wipe_permanents(g, card, scope="minus_2")
    limit = 2 + pod_pt_shift(g)[1] if static else 2
    killed = sum(kill_pod_bodies(g, o, lambda b: b.toughness <= limit)
                 + (kill_birds(g, o) if limit >= 2 else 0) for o in living(g))
    if not static:
        until_end_of_turn(g, 2, card)
    return killed


def vow(o, k) -> None:
    """A vow counter on body `k` (Promise of Loyalty, §0z372): it "can't
    attack you or planeswalkers you control for as long as it has a vow
    counter on it". On the object, so it is gone when the creature is."""
    old = o.bodies[k]
    base = o.pt_base.pop(id(old), None)
    new = old._replace(kw=old.kw | {VOW})
    if base is not None:
        o.pt_base[id(new)] = (new, base[1]._replace(kw=base[1].kw | {VOW}))
    same_body(o, k, new)


VOW = "vow counter"


def own_wipe_pod_kill(g, card, o) -> float:
    """Resolve your sweeper against one opponent. Returns
    how many of their creatures died."""
    before = o.creatures
    if TR.braced(o, card):                         # §0z363
        return 0.0
    rule = own_wipe_body_rule(g, card)
    exiled = wipe_exiles(g, card)                  # §0z323
    if rule == "keep_one":
        bodies = pod_bodies(g, o)
        if bodies:
            best = max(range(len(bodies)), key=lambda i: bodies[i].toughness)
            flags = iter([i != best for i in range(len(bodies))])
            kill_pod_bodies(g, o, lambda b: next(flags), exiled=exiled)
        o.creatures = min(o.creatures, 1.0)
        for k in range(len(o.bodies)):
            vow(o, k)
    else:
        kill_pod_bodies(g, o, rule, exiled=exiled,
                        destroy=wipe_destroys(card))
        if rule is None or rule(BIRD):
            before += kill_birds(g, o, exiled=exiled)
    return before - o.creatures


def gyre_x(g) -> int:
    """IMMOLATING GYRE's X: instants and sorceries in your graveyard, read as
    it resolves (it is on the stack, not in the yard)."""
    return sum(1 for c in g.graveyard
               if c.types & INSTANT_SORCERY)


COUNTED_TOKENS = ("treasures", "tapped_treasures", "clues", "blood")


def counted_tokens(g) -> int:
    """The artifact tokens you keep as a COUNT, not as permanents: tivit's
    piles, the others' Treasures, Clues and Blood."""
    piles = getattr(g, "tokens", None)
    if isinstance(piles, dict):
        return sum(piles.values())
    return sum(k for k in (getattr(g, a, 0) for a in COUNTED_TOKENS)
               if type(k) is int and k > 0)


def sweep_counted_tokens(g, fate) -> int:
    """An effect that takes every artifact, or every nonland permanent, takes
    those tokens: a token has mana value 0 (§0z340, §0z380). `fate` is
    `leaves_by`'s; indestructible survives only "destroy". An engine that
    hears them leave, or keeps them another way, answers
    `sweep_artifact_tokens` (tivit, azusa). Returns how many. NOT modelled:
    your response, cracking them for what they do -- a floor for you."""
    if fate == "destroy" and (getattr(g, "protected_event", False)
                              or any(g.has(n) for n in GRANTS_INDESTRUCTIBLE)):
        return 0
    own = getattr(g, "sweep_artifact_tokens", None)
    if own is not None:
        return own(fate in ("destroy", "dies"))
    n = counted_tokens(g)
    for a in COUNTED_TOKENS:
        if type(getattr(g, a, None)) is int:
            setattr(g, a, 0)
    return n


def rival_treasures_lost(g, o) -> int:
    """The same effect takes `o`'s Treasures, and with them the mana it had
    not made yet (`mana_left` counts it). Returns how many."""
    n = int(min(o.treasures, max(0.0, o.mana_left)) + 1e-9)
    o.treasures = 0.0
    o.mana_left -= n
    g.m["pod_treasures_swept"] += n
    return n


def own_wipe_tokens(g, card, modes) -> int:
    """How many of your counted artifact tokens your own sweeper takes.
    `modes`: Farewell's, as chosen before anything left."""
    if (own_wipe_scope(g, card) not in ("nonland", "artifacts_creatures",
                                        "mv2")
            and "A" not in modes):
        return 0
    return sweep_counted_tokens(
        g, "exile" if wipe_exiles(g, card)
        else "destroy" if wipe_destroys(card) else "dies")


def wipe_destroys(card) -> bool:
    """Does this sweeper destroy, in the sense indestructible cares about?

    None/unknown defaults to True -- a destroy effect -- because that is what
    the overwhelming majority of sweepers are and it is the conservative branch
    (it lets something survive rather than killing something it should not).
    `check_wipe_coverage` is what stops that default from being reached by a
    real card.
    """
    if card is None:
        return True
    return card.name not in WIPE_IGNORES_INDESTRUCTIBLE


def wipe_exiles(g, card) -> bool:
    """Does this sweeper EXILE its creatures (§0z323, `farewell_exiles`)?
    Read from the clause WIPE_IGNORES_INDESTRUCTIBLE already quotes, which
    `check_wipe_coverage` holds to every wipe in every list, so no second
    name set: "Exile all creatures" is Farewell's. An exiled creature does
    not die -- no death trigger, no Kalitas replacement, no graveyard -- and
    the commander goes to the command zone as from `destroy`. False: every
    sweeper's victims die, as before (Farewell fired Blood Artist, Elas,
    South Wind Avatar, Enduring Tenacity's return and Kalitas's Zombies)."""
    return (card is not None and g.cfg.get("farewell_exiles", True)
            and "exile all creatures" in
            WIPE_IGNORES_INDESTRUCTIBLE.get(card.name, "").lower())


@contextmanager
def simultaneous(g):
    """One event in which many creatures die at once -- a wipe (§0z76).

    CR 603.10a: leaves-the-battlefield abilities "look back in time", so
    every death trigger sees each permanent that left in the SAME event,
    itself included. `destroy` removes creatures one at a time, so without
    this a Blood Artist removed third missed every death after it. Inside the
    context `destroy` records each creature in `g.dying`, and `watching`
    counts them."""
    before = getattr(g, "dying", None)
    g.dying = [] if before is None else before
    try:
        with one_event(g):                         # 704.3, §0z340
            yield
    finally:
        g.dying = before


def watching(g, name, perm=None, another=False) -> int:
    """How many `name` a death trigger for `perm` SEES (CR 603.10a, §0z76).

    The board, plus everything that has died in the current simultaneous
    event (`simultaneous`), plus `perm` itself -- a leaves-the-battlefield
    trigger sees the permanent that is leaving. `another=True` is the
    "Whenever ANOTHER creature ... dies" wording: `perm` is excluded.
    `death_lookback=False` reads the live board only, which is what every
    engine did before §0z76.

    FOR WHETHER AN ABILITY TRIGGERS, not for what it does: an effect that
    resolves afterwards reads the board as it then is.
    """
    n = g.count(name)
    seen = {id(p) for p in g.board}
    for p in getattr(g, "dying", None) or ():
        if p.card.name == name and id(p) not in seen:
            n += 1
            seen.add(id(p))
    if perm is not None and perm.card.name == name:
        if id(perm) not in seen:
            n += 1
        if another:
            n -= 1
    return max(0, n)


def is_hardy(g, perm) -> bool:
    """Is this permanent indestructible right now -- printed, or granted by
    a card on your battlefield (Avacyn)? ONE rule, read by `destroy` and by
    the wipe gate's "cost" measure (§0z106), so the gate cannot believe a
    creature survives that `destroy` would kill (§0u)."""
    granted = (any(g.has(n) for n in GRANTS_INDESTRUCTIBLE)
               and perm.card.name not in GRANTS_INDESTRUCTIBLE)
    # A protection spell's grant for this one event (`event_indestructible`).
    granted = granted or getattr(g, "protected_event", False) \
        or team_granted(g, perm, 1)                              # §0z400
    return indestructible_of(g, perm) or granted


def sacrifice_yours(g, perm) -> bool:
    """You sacrifice it because a card of theirs says so. The optional
    `you_sacrificed(perm)` hears it (Mirkwood Bats, §0z400)."""
    if not destroy(g, perm, destroys=False):
        return False
    hook = getattr(g, "you_sacrificed", None)
    if hook is not None:
        hook(perm)
    return True


def destroy(g, perm, destroys=False):
    """Your permanent dies. `destroys`: by an effect that DESTROYS or deals
    lethal damage, which indestructible survives (702.12b); False is a
    sacrifice or -X/-X, which it does not. Exile, bounce and tuck are
    `leave_undying`. Returns whether it left the battlefield."""
    if perm not in g.board:
        return False
    if destroys and is_hardy(g, perm):
        return False
    if destroys and g.kw is not None and KW.regenerates(g, perm):
        return False                                   # 701.15b, §0z393
    creature = is_creature_now(g, perm) or perm.card.is_land and any(
        p is perm for p in animated_lands(g))          # §0z400
    g.board.remove(perm)
    # FINALITY (§0z75): "If a creature with a finality counter on it would
    # die, exile it instead." An optional protocol hook -- only shilgengar
    # puts the counter on anything -- so a finality creature fires no death
    # trigger and never reaches the graveyard.
    exiled = getattr(g, "exiled_instead_of_dying", None)
    if exiled is not None and exiled(perm):
        g.m["finality_exiled"] += 1
        return True
    if getattr(g, "dying", None) is not None:
        g.dying.append(perm)          # one simultaneous event (§0z76)
    returned = False
    if creature and getattr(g, "on_creature_death", None) is not None:
        # §0z323 `returned_not_graveyard`: a death trigger that puts the
        # card straight back (Enduring Tenacity: "return it to the
        # battlefield ... It's an enchantment") has moved it; it does not
        # ALSO go to the graveyard -- one card in two zones, and Phyrexian
        # Reclamation made a second Tenacity from the copy. Read as: a
        # NONTOKEN permanent the hook put onto the battlefield that is this
        # card, or carries its name (karlov builds the returned enchantment
        # as a new Card). The board before the hook is HELD while its ids
        # are compared (§0z98). False: the graveyard copy, as before.
        check = (not perm.is_token and perm.card is not g.commander
                 and g.cfg.get("returned_not_graveyard", True))
        held = list(g.board) if check else None
        g.on_creature_death(1, perm)
        if check:
            seen = {id(q) for q in held}
            returned = any(
                id(q) not in seen and not q.is_token
                and (q.card is perm.card or q.card.name == perm.card.name)
                for q in g.board)
            if returned:
                g.m["returned_not_graveyard"] += 1
    if perm.card is g.commander:
        g.commander_cast = False          # back to the command zone
        g.commander_tax += 2
    elif returned:
        pass
    elif not perm.is_token:
        g.graveyard.append(perm.card)
        # ARTIFACT RECURSION (§7 / §0z19). Discovered by `hasattr`, exactly as
        # `on_creature_death` above is: only the Rendmaw engine holds the three
        # cards that care, and the other five must not grow a method to say so.
        # Called AFTER the card reaches the graveyard, because Scrap Trawler
        # compares mana values against the artifact that just died and the
        # returned card must not be that card.
        if getattr(g, "artifact_died", None) is not None:
            g.artifact_died(perm.card)
        # Optional protocol hook (§0z84): the card is in the graveyard NOW --
        # `on_creature_death` ran before it got there. Persist lives in this
        # hook because it moves the card back out.
        after = getattr(g, "after_died", None)
        if after is not None and perm.card.is_creature:
            after(perm)
    elif not is_creature_now(g, perm):
        # A Treasure, a Clue or a Food kept as a permanent (§0z386).
        token_died = getattr(g, "on_token_died", None)
        if token_died is not None:
            token_died(perm)
    # Optional protocol hook (§0z400): "whenever a land you control is put
    # into a graveyard from the battlefield", however it was destroyed.
    if perm.card.is_land and getattr(g, "land_put_in_yard", None) is not None:
        g.land_put_in_yard(perm)
    return True


REAL_BODY_MV = 3.6    # a played creature's mean mana value, by decks (§0z342)


def forecast_growth(g, opp) -> float:
    """The bodies a pilot expects `opp` to add in a later round: what
    its hand and its mana allow (`pod_decks.forecast`)."""
    return PD.forecast(g, opp)


def held_answer_window(g, when, pieces=()) -> None:
    """A6's windows on YOUR turn, for every opponent holding an answer:

      "combo"   in response to a combo -- tivit's first Deadeye activation or
                Time Sieve, karlov's loop assembling: at the most threatening
                legal piece of `pieces`
      "combat"  at your beginning of combat: only at a permanent that entered
                THIS turn and out-threatens the best target there was when
                the answer was held -- "your biggest new threat"; else it is
                kept
      "end"     your end step (`BaseGame.play_your_turn`): whatever is still
                held, at your most threatening permanent

    A held answer is the removal it was, at a later time and a better
    target; it does nothing else."""
    if g.result is not None:
        return
    seen = getattr(g, "held_seen", None)
    for i, opp in enumerate(g.opponents):
        if opp.alive and g.result is None:
            PD.held_window(g, i, when, pieces, seen)


def pod_end_step_hook(g, i) -> None:
    """That opponent's END STEP, an event only under `pod_bodies`, where a
    death on their turn is one (§0z132; rendmaw's Deathreap Ritual)."""
    end = getattr(g, "pod_end_step", None)
    if end is not None and g.opponents[i].alive:
        end(i)


def goaded_combat(g, seat=None):
    """Rendmaw's Birds are goaded, and YOU are the goader.

    Goad reads "attacks each combat if able and attacks a player other than
    you if able", where "you" is the player who applied it. So every Bird an
    opponent controls is forced to swing at one of the OTHER opponents — never
    at Rendmaw's controller. The pod grinds itself down, which is the half of
    the card that pays you back for handing out free 2/2s.

    Blocking is deliberately light: the Birds fly, and most of what the
    opponent model abstracts into `creatures` does not. `goad_block_share`
    is the fraction of a defender's board assumed able to catch a flier.
    `seat` limits it to one attacker -- that opponent's combat step
    (§0z179).
    """
    birds = [o for o in living(g) if o.goaded_birds > 0
             and (seat is None or o is g.opponents[seat])]
    if not birds:
        return
    share = g.cfg.get("goad_block_share", 0.30)
    bodies_rule = goad_body_blocks_on(g)
    losses = []
    for att in birds:
        targets = [o for o in living(g) if o is not att]
        if not targets:
            birds_attack_you(g, att)     # 701.38b: nobody else is left
            continue
        victim = min(targets, key=lambda o: o.life)
        if bodies_rule:
            loss = _goaded_birds_attack(g, att, victim)
        else:
            blocked = min(att.goaded_birds, victim.creatures * share)
            through = max(0.0, att.goaded_birds - blocked)
            loss = life_loss(victim, 2.0 * through)       # 2/2 bodies
        victim.life -= loss
        losses.append((victim, loss))
    _check_eliminations(g)
    lost_life(g, losses)


def birds_attack_you(g, att) -> None:
    """The last opponent's goaded Birds "attack each combat if able", and you
    are the only player there is (§0z400). Your untapped fliers and reach
    block by the pilot's own rule. A combat of their own, after its bodies':
    a creature of yours can block in both, a floor on them."""
    from edhmc.engine import damage_you
    n = int(att.goaded_birds + 1e-9)
    if n < 1 or phased_out(g):
        return
    atk = [_Atk(k, ("goad", k), 2, 2, True, False, False, False, False,
                False, False, 0.0, False) for k in range(n)]
    blockers = your_blockers(g)
    asg = plan_blocks(g, g.your_life, atk, blockers, len(blockers),
                      count=True, prefix="goad_block_")
    dealt = damage_you(g, 2 * sum(1 for a in atk if a.k not in asg))
    g.your_life -= dealt
    g.m["goad_birds_hit_you"] += dealt
    dead, mine = 0, []
    for a in atk:
        blks = asg.get(a.k)
        if blks:
            dead += bool(_kills(a, blks))
            mine.extend(_blockers_killed(a, blks))
    kill_birds(g, att, dead)
    if mine:
        with simultaneous(g):
            for p in mine:
                destroy(g, p, destroys=True)


BIRD = PodBody(2, 0, black=True, power=2, reach=True, kw=frozenset({"flying"}))


def kill_birds(g, o, n=None, exiled=False) -> int:
    """`n` (all) of the Birds Rendmaw gave `o` leave: creatures like any other,
    which your sweepers never took until §0z400."""
    n = int(o.goaded_birds + 1e-9) if n is None else n
    o.goaded_birds = max(0.0, o.goaded_birds - n)
    hook = getattr(g, "on_pod_creature_deaths", None)
    if n and not exiled:
        g.m["pod_birds_killed"] += n
        if hook is not None:
            hook(o, n)
    return n


def goad_body_blocks_on(g) -> bool:
    """§0z225 (queue item 49): the goaded Birds' attack at a rival is a
    combat of bodies, as every rival-on-rival attack has been since A4
    (§0z200), instead of `goad_block_share`'s count. On by default where
    rivals fight with bodies (`rival_combat` and `you_block`);
    `goad_body_blocks` False is the old count share exactly."""
    return (g.cfg.get("goad_body_blocks", True) and rival_combat_on(g)
            and you_block_on(g))


def _goaded_birds_attack(g, att, victim) -> float:
    """`att`'s goaded Birds -- 2/2 fliers it must send at a player other than
    you -- attack `victim`, who blocks with its untapped bodies and its own
    Birds by the pod's rule (`plan_blocks` at its life, `pod_chump_floor`;
    only a flier or a body with reach can block a flier, 702.9b). The
    unblocked Birds' power is life loss; the Birds and bodies each side kills
    die. A Bird left over as a fraction of the expected count attacks
    unblocked. Returns the life `victim` lost (the caller subtracts it)."""
    n = int(att.goaded_birds + 1e-9)
    frac = att.goaded_birds - n
    atk = [_Atk(k, ("goad", k), 2, 2, True, False, False, False, False,
                False, False, 0.0, False) for k in range(n)]
    blockers, _cap = available_blockers(g, victim)
    asg = plan_blocks(g, victim.life, atk, blockers, len(blockers), count=True,
                      floor=g.cfg.get("pod_chump_floor", 10),
                      prefix="goad_block_")
    dmg = 2.0 * (sum(1 for a in atk if a.k not in asg) + frac)
    pod_gain_life(g, victim, _blocker_link(atk, asg))
    attackers_dead, their_dead = 0, set()
    for a in atk:
        blks = asg.get(a.k)
        if not blks:
            continue
        if _kills(a, blks):
            attackers_dead += 1
        for r in _attacker_kills(a, blks):
            their_dead.add(r)
    g.m["goad_birds_attacked"] += n
    g.m["goad_birds_blocked"] += len(asg)
    hook = getattr(g, "on_pod_creature_deaths", None)
    if attackers_dead:
        att.goaded_birds = max(0.0, att.goaded_birds - attackers_dead)
        g.m["goad_birds_died"] += attackers_dead
        if hook is not None:
            hook(att, attackers_dead)
    if their_dead:
        pod_bodies(g, victim)
        kill_pod_bodies(g, victim, at_places(their_dead))
    return life_loss(victim, dmg) if dmg > 0 else 0.0


# ---------------------------------------------------------------------------
# Counterspells
# ---------------------------------------------------------------------------

def counter_threat(g, card) -> float:
    """How much the table wants this spell countered. The card's own `threat`
    (or a stand-in from its power and mana value) -- raised to the cap, 9,
    when it is the KNOWN WIN (§0z62): the spell every counterspell at the
    table is being held for."""
    threat = float(card.threat) if card.threat else max(card.power * 0.8, card.mv * 0.5)
    if getattr(g, "known_win", None) == card.name:
        threat = max(threat, 9.0)
    return threat


def uncounterable(g, card) -> bool:
    """Can this spell be countered? (§0z151; `uncounterable`, default True.)

    Three sources, every one from its text. The card's own "This spell can't
    be countered." (`_evasion.UNCOUNTERABLE`, generated: Dovin's Veto, Void
    Rend, Rise of the Eldrazi, Hexing Squelcher); Hexing Squelcher's "Spells
    you control can't be countered" while it is on the battlefield; and
    Cavern of Souls' coloured mana, `cavern_covers`. Asked only of a spell the
    table would want countered (`counter_threshold`), so Cavern is spent on
    the spell at risk, which is the pilot's choice to make.
    """
    if not g.cfg.get("uncounterable", True):
        return False
    if card.name in _evasion.UNCOUNTERABLE or g.has("Hexing Squelcher"):
        return True
    # §0z290: Destiny Spinner, "Creature and enchantment spells you control
    # can't be countered." (Scryfall, 2026-12-02.)
    if g.has("Destiny Spinner") and (card.is_creature
                                     or "Enchantment" in card.types):
        return True
    return cavern_covers(g, card)


def cavern_covers(g, card) -> bool:
    """Cavern of Souls: "{T}: Add one mana of any color. Spend this mana only
    to cast a creature spell of the chosen type, and that spell can't be
    countered."

    TWO POLICIES, said out loud. The chosen type is the COMMANDER's (any of
    its subtypes, `_evasion.CREATURE_SUBTYPES`): in these six decks the
    commander is the creature cast most, taxed and recast, and no deck is
    tribal enough that another type covers more of its threats. And Cavern
    covers ONE spell a turn, the first at-risk creature spell of that type,
    whatever the solver tapped it for earlier: the mana half is modelled as
    an unrestricted coloured land in four decks and {C} in trostani, and
    nothing records which land paid for what. Lorehold's extra turns do not
    advance `g.turn`, so Cavern does not untap for them here.
    """
    if not card.is_creature or not g.has("Cavern of Souls"):
        return False
    if getattr(g, "cavern_turn", None) == g.turn:
        return False
    named = set(_evasion.CREATURE_SUBTYPES.get(g.commander.name, ()))
    if not named & set(_evasion.CREATURE_SUBTYPES.get(card.name, ())):
        return False
    g.cavern_turn = g.turn
    return True


def countered(g, card, spell_index: int) -> bool:
    """Checked as the spell goes on the stack.

    Weighted by the spell's threat and by how many blue opponents are sitting
    behind untapped mana. A turn-8 six-drop is a very different proposition
    from a turn-2 one-drop, which is most of why this matters here.

    THE ONE PLACE EVERY ENGINE REPORTS A CAST, so a spell that is NOT
    countered resolves its answer half here (`answer_pod_threat`, item 24
    change 2, a no-op unless `pod_threats`): ten cast sites in seven engines
    would be ten copies of one rule, which is §0z30's shape.
    """
    if not game_over(g):
        EV.tell(g, "cast", None, EV.of_yours(card))        # §0z357
        if game_over(g):
            return True
        if g.kw is not None:                               # §0z393
            KW.on_cast(g, card, spell_index)
            if game_over(g):
                return True
    if _countered(g, card, spell_index):
        if g.kw is not None:
            KW.cast_countered(g, card)
        if card.name == "Toxic Deluge":        # 601.2h: paid all the same
            pay_deluge(g)
        return True
    answer_pod_threat(g, card)
    spell_life_loss(g, card)
    return False


def spell_life_loss(g, card) -> None:
    """"You lose N life." on the instant or sorcery that resolves
    (`_evasion.SPELL_LIFE_LOSS`, generated: Anguished Unmaking 3, Malakir
    Rebirth 2). §0i's rule: a life drawback is a real cost, and uncharged it
    makes the card's row a ceiling (§0z151)."""
    n = _evasion.SPELL_LIFE_LOSS.get(card.name)
    if n:
        g.your_life -= n
        g.m["life_lost_to_own_cards"] += n


def deluge_x(g) -> int:
    """TOXIC DELUGE: "As an additional cost to cast this spell, pay X life.
    All creatures get -X/-X until end of turn." X is the toughness of the
    toughest creature it kills -- and `resolve_own_wipe` kills every creature
    on both sides, so X is the toughest of all of them (§0z151).

    WHAT THIS DOES NOT SEE, said out loud: a pilot can pay less and keep a
    big creature of their own, and the wipe gate does not price the life.
    Under `pod_bodies` the pod's side is its bodies' toughness;
    without, its creatures have no toughness and
    `deluge_pod_toughness` (4) stands in -- A JUDGEMENT, NOT A CENSUS.

    THIS IS THE KILL-EVERYTHING X, no longer the X paid (§0z323): the X
    paid is `deluge_paid`'s, the pod's toughest by default.
    """
    x = 0
    for p in g.board:
        if is_creature_now(g, p):
            x = max(x, int(g.toughness_of(p)))
    return max(x, deluge_pod_x(g))


def deluge_pod_x(g) -> int:
    """The X Toxic Deluge needs to kill every creature on the POD's side:
    `deluge_x`'s pod half, the X the wipe gate casts it for."""
    x = 0
    for o in living(g):
        x = max([x] + [b.toughness for b in pod_bodies(g, o)])
    return x


def deluge_cap_on(g) -> bool:
    return bool(g.cfg.get("deluge_life_cap", True))


def deluge_paid(g) -> int:
    """The X a pilot pays for Toxic Deluge (§0z323). Two rules, two knobs.

    `deluge_x_pod` (a POLICY, decided from the card): "All creatures get
    -X/-X" -- X is a choice, and the pilot casts Deluge (the wipe gate's
    reason) to kill the POD's creatures, so X is the pod's toughest
    (`deluge_pod_x`). Your creatures tougher than X survive it
    (`own_wipe_victims`, which the gate prices too), X smaller for the turn
    (`until_end_of_turn`, §0z402). False: X is `deluge_x`, every creature on both
    sides -- the rule since §0z151, which once Karlov's counters count as
    toughness paid 30 to 92 life to kill your own commander.

    `deluge_life_cap` (the rules): CR 119.4, "a player can pay life only if
    their life total is greater than or equal to the payment", and paying
    all of it puts you at 0 and loses the game (CR 704.5a). The pilot pays
    at most your life rounded up, less one. Where the X above is more than
    that, X falls to the pod's toughest (what the gate cast it for); where
    THAT is more, the gate refuses the card (`deluge_short`) and a cast that
    reaches the resolution anyway pays the capped X. False: X uncapped, as
    before (5 karlov games in 3,000 were lost to it) -- up to your whole
    life and no further since §0z340: 119.4 is not a pilot's choice."""
    pod = deluge_pod_x(g)
    x = pod if g.cfg.get("deluge_x_pod", True) else deluge_x(g)
    if not deluge_cap_on(g):
        # THE RULE is not the knob's (119.4, §0z340): the naive pilot may pay
        # its whole life, never more than it has.
        x = min(x, max(0, math.floor(g.your_life)))
        return x
    top = max(0, int(math.ceil(g.your_life)) - 1)
    if x <= top:
        return x
    return pod if pod <= top else top


def deluge_short(g) -> bool:
    """The life cap leaves Toxic Deluge short of the pod's toughest
    creature: it would not do what the wipe gate casts it for."""
    return deluge_cap_on(g) and deluge_paid(g) < deluge_pod_x(g)


def _countered(g, card, spell_index: int) -> bool:
    if spell_index >= N_COUNTER_SLOTS:
        return False
    threat = counter_threat(g, card)
    if threat < g.cfg.get("counter_threshold", 4.0):
        return False
    if g.kw is not None and KW.split_second(g, card):          # 702.61a
        return False

    shielded = uncounterable(g, card)
    rolls = g.counter_rolls[min(pod_turn(g), len(g.counter_rolls) - 1)][spell_index]
    for i, opp in enumerate(g.opponents):
        held = PD.counter_for(
            opp, creature="Creature" in card.types,
            instant=bool(card.types & INSTANT_SORCERY),
            enchantment="Enchantment" in card.types, g=g,
            stake=threat) if opp.alive else None
        if held is None:
            continue
        if rolls[i] < min(1.0, threat / 9.0):
            if shielded:
                # The table does not spend a counterspell on a spell that
                # can't be countered: it keeps it for the next one.
                g.m["counters_shielded"] += 1
                return False
            PD.spend_answer(g, opp, held, SX.cost(opp, held), "counter")
            PD.trigger(g, opp, held, "cast")
            # An opponent has just cast a spell ON YOUR TURN -- the only
            # opponent spell this model places there: removal and wipes
            # happen in `_pod_seat_round`, which is the opponents' own turns.
            # An engine with a card that reads that event defines the hook
            # (rendmaw: March of the World Ooze's Elephant, §0z47).
            hook = getattr(g, "opponent_cast_on_your_turn", None)
            if hook is not None:
                hook(i)
            if not ST.counter_stands(g, opp, card, threat):      # §0z345
                continue
            GF.give(g, g, held)                                  # §0z368
            return True
    return False


# ---------------------------------------------------------------------------
# Blocking
# ---------------------------------------------------------------------------

def flying_of(g, perm) -> bool:
    """Does this permanent have flying RIGHT NOW?

    Unconditional flying is a static tag generated from Scryfall's keywords
    array by `tag_flying.py`. The three conditional fliers in the three decks
    cannot be a tag and live here instead — their flying comes and goes with
    the game state, which is the whole reason they are worth modelling.
    """
    c = perm.card
    if c.flying:
        return True
    # Optional protocol hook (2026-10-01, trostani): flying GRANTED to the
    # team -- Elspeth, Sun's Champion's emblem ("Creatures you control get
    # +2/+2 and have flying"). An engine that does not define it is untouched.
    granted = getattr(g, "flying_granted", None)
    if granted is not None and granted(perm) \
            or KW.granted(g, perm, "flying"):
        return True
    n = c.name
    if n == "Serra Ascendant":
        # "As long as you have 30 or more life ... has flying." Same threshold
        # already used for its +5/+5 in KarlovGame.power_of.
        return getattr(g, "your_life", 0.0) >= 30
    if n == "Voice of the Blessed":
        # "As long as this creature has four or more +1/+1 counters on it, it
        # has flying and vigilance."
        return perm.counters >= 4
    if n == "Dragon's Rage Channeler":
        # "Delirium — ... has flying as long as there are four or more card
        # types among cards in your graveyard."
        return delirium(g)
    return False


def protected_from_creatures(g) -> bool:
    """Serra's Emissary: "As this creature enters, choose a card type. You
    and creatures you control have protection from the chosen card type."
    (Scryfall, 2026-09-29; §0z84.) The choice is `emissary_type` --
    "Creature", the usual pick at a Commander table, by default. What it
    does here: the pod's creatures cannot block yours (`damage_through`),
    and cannot deal combat damage to you (`chip_damage_seat`, which is also
    the path the crown is lost on). And no COMBAT kill attacks you
    (`pod_kills.kills_you`, §0z346); a drain or a combo is no combat. Any other `emissary_type` is modelled as nothing."""
    return (g.cfg.get("emissary_type", "Creature") == "Creature"
            and any(p.card.name == "Serra's Emissary"
                    for p in getattr(g, "board", ())))


def delirium(g) -> bool:
    """Delirium: four or more card types among cards in your graveyard.

    One function because Dragon's Rage Channeler reads it twice -- its
    flying here and its +2/+2 in `lorehold.power_of` (§0z83) -- and two
    copies of one rule drift (§0z30)."""
    return len({t for card in g.graveyard for t in card.types}) >= 4


def indestructible_of(g, perm) -> bool:
    """Is this permanent indestructible RIGHT NOW?

    `flying_of`'s twin, for the same reason it exists: unconditional
    indestructible is a static tag generated from Scryfall into
    `decks/_evasion.py`, and a CONDITIONAL one cannot be a tag. Voice of the
    Blessed was deliberately kept OUT of the generated INDESTRUCTIBLE set
    (§0n) because a static tag there would be a lie -- it is indestructible
    only at ten counters. Until 2026-09-25 that exclusion left the clause
    with nowhere to live, so the card was never indestructible at all.

    `destroy()` is the ONE place indestructible is read, so routing that read
    through here covers spot removal, the pod's wipes and your own wipes at
    once. A second read site written as `perm.card.indestructible` would
    silently skip this -- §0u's shape -- so add any new one here too.
    """
    if perm.card.indestructible:
        return True
    # Optional protocol hook (2026-10-01, trostani): indestructible GRANTED
    # until end of turn by a permanent's ability (Selfless Spirit, King
    # Darien). An engine that does not define it is untouched.
    granted = getattr(g, "indestructible_granted", None)
    if granted is not None and granted(perm):
        return True
    if perm.card.name == "Voice of the Blessed":
        # "As long as this creature has ten or more +1/+1 counters on it, it
        # has indestructible." Scryfall, verified 2026-09-25. The same
        # `counters` field `flying_of` reads for its four-counter clause.
        return perm.counters >= 10
    return False


def menace_of(g, perm) -> bool:
    """Does this permanent have menace -- "can't be blocked except by two or
    more creatures"? Unconditional menace is the generated MENACE set, from
    Scryfall's keywords array (§0z61). A CONDITIONAL grant (Edgar's "he gains
    menace until end of turn") is not in it: an engine's `keyword_granted`
    says so (house's Celebr-8000, §0z389)."""
    from edhmc.decks._evasion import MENACE
    return perm.card.name in MENACE or keyword_granted(g, perm, "menace")


def keyword_granted(g, perm, kw: str) -> bool:
    """A keyword an effect GRANTED this permanent -- "target creature gains
    trample / first strike / double strike until end of turn" -- through the
    engine's optional `keyword_granted(perm, kw)` hook (§0z321), as flying's
    is `flying_granted`. The generated sets hold only a card's own keywords
    by name, so a grant to one creature was blind. Only the Saga engine
    implements it. No switch (613; Stage 3.4, §0z335): the old engine read
    no grant."""
    hook = getattr(g, "keyword_granted", None)
    return bool(hook is not None and hook(perm, kw)
                or KW.granted(g, perm, kw))


def trample_of(g, perm) -> bool:
    """Does this attacker have trample RIGHT NOW? (§0z92)

    Unconditional trample is the generated TRAMPLE set, from Scryfall's
    keywords array (creatures only, grants and conditions excluded -- menace's
    rule). The rest is state, each named:

      * Lord of the Pit, a token (Thomil), "7/7 Demon ... with flying,
        trample" -- a token cannot be in a generated set of CARD names.
      * the whole team for the turn after Overwhelming Stampede (rendmaw's
        `stampede_bonus`) or Craterhoof Behemoth (azusa's `craterhoof_bonus`):
        "creatures you control gain trample and get +X/+X until end of turn".
      * a land animated WITH trample (azusa's Nissa, Worldwaker; the flag sat
        in `animate_lands` unread until this function).

    No switch (702.19; Stage 3.4, §0z335): the old engine let a chump block
    stop everything.
    """
    from edhmc.decks._evasion import TRAMPLE
    name = perm.card.name
    if name in TRAMPLE or name == "Lord of the Pit token":
        return True
    if keyword_granted(g, perm, "trample"):
        return True
    if getattr(g, "stampede_bonus", 0) > 0:
        return True
    if getattr(g, "craterhoof_bonus", 0) > 0:
        # §0z258: azusa reads which creatures its Craterhoof reached; an
        # engine with no such reader keeps the whole team.
        reaches = getattr(g, "craterhoof_reaches", None)
        if reaches is None or reaches(perm):
            return True
    animation_of = getattr(g, "animation_of", None)
    if animation_of is not None:
        anim = animation_of(perm)
        if anim is not None and anim.get("trample"):
            return True
    return False


def deathtouch_of(g, perm) -> bool:
    """Does this attacker have deathtouch RIGHT NOW? (item 24, §0z132)

    Unconditional deathtouch is the generated DEATHTOUCH set (trample's rule:
    creatures, grants excluded). The rest is state, each named:

      * Ohran Frostfang and Bow of Nylea: "Attacking creatures you control
        have deathtouch." Read only for attackers, which is the only place
        this is asked.
      * trostani's "Phyrexian Wurm token (deathtouch)", a token by name.
      * Vault of the Archangel: "Creatures you control gain deathtouch and
        lifelink until end of turn", on a turn it was activated
        (`engine.vault_active`, the lifelink tests' own reading; §0z206
        floor 1, §0z230).

    A FLOOR: rendmaw's Wurmcoil Engine makes two tokens both named "Wurm",
    so the deathtouch one cannot be told from the lifelink one and neither
    is read as deathtouch."""
    # Bow of Nylea's first line is Ohran Frostfang's, word for word (§0z151;
    # §0z116 found the one read and the other not).
    return (own_deathtouch(g, perm)
            or g.has("Ohran Frostfang")
            or g.has("Bow of Nylea")
            or _vault_active(g)
            or keyword_granted(g, perm, "deathtouch"))     # §0z389


def own_deathtouch(g, perm) -> bool:
    """The deathtouch a creature of yours has attacking OR blocking: the
    generated DEATHTOUCH set, trostani's deathtouch Wurm token by name, and
    The Swarmweaver's Insects and Spiders. `deathtouch_of` adds the grants
    that reach attackers only (Ohran Frostfang, Bow of Nylea) and the Vault's,
    which lasts until the end of YOUR turn; `your_blockers` reads this alone,
    so the two cannot disagree on a creature's own keyword (§0z309: the
    blocker side had its own copy, which missed the Wurm token)."""
    from edhmc.decks._evasion import DEATHTOUCH
    name = perm.card.name
    return (name in DEATHTOUCH or name == "Phyrexian Wurm token (deathtouch)"
            or perm.is_token and "deathtouch" in perm.card.tags   # §0z400
            or _swarmweaver_deathtouch(g, perm))


def _swarmweaver_deathtouch(g, perm) -> bool:
    from edhmc.engine import swarmweaver_deathtouch
    return swarmweaver_deathtouch(g, perm)


def _vault_active(g) -> bool:
    from edhmc.engine import vault_active
    return vault_active(g)


def pod_blocker_deaths(g, o, blocked) -> int:
    """Under `pod_bodies`, the pod's chump blockers die (item 24, §0z132).

    `blocked` are your attackers `o` blocked this combat (what
    `damage_through` did not let through). The defender chumps with its
    goaded Birds first, then its WEAKEST bodies, the biggest attackers first
    -- what a player throws in front of a 6/6 is the creature they value
    least. A menace attacker takes two. A blocker dies if the attacker has
    deathtouch, or if the attacker's power covers its toughness (weakest
    first, so a 4-power attacker kills a toughness 1 and a toughness 3 that
    double-block it). A block by the count's fraction is a floor: no death.
    Each death is an event the engine's hook hears. Returns how many.

    THE POD'S BLOCKING POLICY PREDATES THIS. `block_share` has 60% of a
    defender's board chump every combat, a rule written when a chump cost
    nothing. `pod_blocker_deaths=False` keeps bodies without these deaths,
    so the two can be measured apart (§0z132; §0z42's shape)."""
    if (not blocked or not o.alive
            or not g.cfg.get("pod_blocker_deaths", True)):
        return 0
    bodies = pod_bodies(g, o)
    order = sorted(range(len(bodies)), key=lambda i: bodies[i].toughness)
    dead, k = set(), 0
    for p in sorted(blocked, key=g.power_of, reverse=True):
        cost = 2 if menace_of(g, p) else 1
        mine = order[k:k + cost]
        k += cost
        if not mine:
            break
        touch = deathtouch_of(g, p)
        left = g.power_of(p)
        for i in mine:
            t = bodies[i].toughness
            if touch or t <= left:
                left -= 0 if touch else t
                if not hardy_body(bodies[i]):
                    dead.add(i)
    n = 0
    if dead:
        k = kill_pod_bodies(g, o, at_places(dead))
        g.m["pod_blockers_killed"] += k
        n += k
    return n


def chump(items, budget, blocked=None, need=None):
    """Blockers a defender assigns, and the power they stop.

    `items` is [(power, cost[, key[, priority[, stops]]]], cost being the
    blockers it takes to block that attacker: 1, or 2 for menace (§0z61).
    `stops` is what blocking it actually stops -- its power, unless it has
    TRAMPLE, when it is only what the blockers can absorb (§0z92). The
    defender stops the most per blocker first, the biggest first on a tie --
    with every cost 1 and no trample that is exactly "chump the biggest
    attackers", the rule `damage_through` has always had, so a board without
    menace or trample blocks as it always did. Returns (power stopped,
    blockers used).

    `blocked`, when given, collects the KEY of every item blocked -- so that
    commander damage (§0z65) reads the same blocking decision the damage
    total does, instead of a second copy of it. Python's sort is stable, so
    carrying a key changes no order.

    `need`, when given, is how much the defender NEEDS to stop (a
    cost-aware pod, §0z132): it stops chumping once it has, except for a
    priority item (a commander one hit from 21), which it always blocks.
    """
    stopped, used = 0.0, 0
    # An optional fourth element is a PRIORITY that outranks power per
    # blocker: a defender one hit from 21 commander damage blocks the
    # commander first (`commander_must_block`, §0z67).
    def stops(it):
        return it[4] if len(it) > 4 else it[0]
    for it in sorted(items, key=lambda it: ((it[3] if len(it) > 3 else 0),
                                            stops(it) / it[1], stops(it)),
                     reverse=True):
        cost = it[1]
        if (need is not None and stopped >= need
                and not (len(it) > 3 and it[3])):
            break
        if used + cost <= budget:
            used += cost
            stopped += stops(it)
            if blocked is not None:
                blocked.append(it[2])
    return stopped, used


# ---------------------------------------------------------------------------
# A1 -- YOUR ATTACKERS CAN DIE TO BLOCKERS (§0z198, queue item 44;
# `attacker_deaths`, OFF until the batch flips together)
# ---------------------------------------------------------------------------
# Until this, a block only ABSORBED: `chump` chose which of your attackers
# were stopped, and no blocker ever dealt its power back (§0z197 A1). Under
# the switch each
# defender EVALUATES its blocks from what it can see (the owner, 2026-11-13:
# "the opponents play as close to optimally as possible"), in this order:
#
#   0  a commander one hit from 21 is blocked first (`commander_must_block`),
#      by anything, utility creatures included
#   1  FREE KILLS: a blocker that kills the attacker and lives
#   2  TRADES: a blocker that kills the attacker and dies, when it is worth
#      no more than the attacker (`mv` against `threat_of`, a judgement)
#   3  SAFE BLOCKS: a blocker that lives and stops the damage
#   4  PRESSURE: chumps, the most damage stopped per blocker first, until the
#      swing would leave the defender above `pod_chump_floor` (10) -- the
#      cost-aware rule of §0z132, unchanged
#   5  LETHAL: if the swing still kills, the utility creatures chump too
#      ("utility creatures do not block normally unless under large
#      pressure", the owner)
#
# Most valuable attacker first in 1-2, so a defender kills what it most wants
# dead; the cheapest blocker that does the job, so it keeps the rest. Utility
# creatures take no part in 1-4. A menace attacker is blocked only in 0, 4
# and 5, by two (a double block that kills is not searched for: a floor on
# the defender). At most `(creatures + birds) * block_share` blockers act --
# the count's own cap, standing for the creatures tapped from attacking
# someone else until A2 makes that a fact; WHICH of them block is the
# defender's choice, which favours the defender (said, not hidden). Goaded
# Birds are 2/2 fliers worth nothing to it. Every decision reads the board,
# never a roll, so CRN cannot move.
#
# Combat damage (510): an unblocked attacker deals its power to the player;
# a blocked trampler what its blockers cannot absorb. A first striker (the
# generated FIRST_STRIKE, DOUBLE_STRIKE) deals its damage first and a blocker
# it kills deals none back (510.4); a double striker deals it twice. Your
# attacker dies to the blockers' total power past its toughness unless it is
# indestructible (`destroy`, `destroys=True`). The pod's bodies have the
# keywords played creatures have (`pod_keywords`, §0z341), so a deathtouch or
# first-striking blocker is one; none is indestructible, hexproof or
# protected: a floor on the pod, said here.

def trades_on(g) -> bool:
    """A1's switch (§0z198): your attackers can die to the pod's blockers.
    Needs `pod_bodies`, which carries the blockers' power."""
    return bool(pod_knob(g.cfg, "attacker_deaths"))


def first_strike_of(g, perm) -> bool:
    """First strike or double strike RIGHT NOW (510.4): the generated sets,
    and a grant (`keyword_granted`, §0z321)."""
    n = perm.card.name
    return (n in _evasion.FIRST_STRIKE or n in _evasion.DOUBLE_STRIKE
            or keyword_granted(g, perm, "first strike")
            or keyword_granted(g, perm, "double strike"))


def double_strike_of(g, perm) -> bool:
    return (perm.card.name in _evasion.DOUBLE_STRIKE
            or keyword_granted(g, perm, "double strike"))


_Atk = namedtuple("_Atk", "k perm power tough fly menace trample dt fs ds "
                          "hardy value must quality guard infect toxic left "
                          "skulk",
                  defaults=(CO.NOTHING, CO.NOTHING,      # §0z355: what it is,
                            False, 0, 10,                # §0z367: its poison
                            False))                      # §0z393: 702.118b
#                                       and what it has protection from
# A blocker: `fs`, `hardy` and `dt` are YOUR blockers' first strike,
# indestructible and deathtouch under A2 (§0z199). A pod body has first strike,
# deathtouch and lifelink (`link`) when it has the keyword (§0z341), and is
# never indestructible. A double-striking BLOCKER deals only its first hit: a
# floor on it.
_Blk = namedtuple("_Blk", "ref power tough reach utility value fs hardy dt "
                          "link quality guard",
                  defaults=(False, False, False, False, CO.NOTHING,
                            CO.NOTHING))


def attack_facts(g, perm, k, defender) -> "_Atk":
    """What a defender sees of one attacker -- read once, used by the plan
    and by the resolution alike, so the two cannot disagree (§0u).

    Inside `same_attack_facts` the facts are read once per (attacker,
    defender) and reused: a speedup, the same tuple either way."""
    memo = _ATK_MEMO[-1] if _ATK_MEMO else None
    if memo is not None:
        key = (id(perm), id(defender))
        hit = memo.get(key)
        if hit is not None:
            return hit._replace(k=k)
    facts = _Atk(k, perm, g.power_of(perm), g.toughness_of(perm),
                 flying_of(g, perm), menace_of(g, perm), trample_of(g, perm),
                 deathtouch_of(g, perm), first_strike_of(g, perm),
                 double_strike_of(g, perm), is_hardy(g, perm),
                 threat_of(g, perm),
                 bool(commander_must_block(g, perm, defender)),
                 CO.of_yours(perm.card), CO.guard_of_yours(perm))
    if g.kw is not None:                                       # §0z393
        facts = KW.in_combat(g, facts, defender)
    if memo is not None:
        memo[key] = facts
    return facts


# THE PILOT'S AND THE POD'S LOOKAHEADS ASK THE SAME QUESTION OF ONE BOARD
# SEVERAL TIMES: `safe_attackers` previews the blocks up to six times, and
# `pod_hold_back` reads your crack-back once per body it tries keeping home.
# Nothing an attacker's facts read changes between those passes -- the
# previews write nothing, and the pod's hold-back toggles only its OWN
# bodies' `body_tapped`, which no fact reads -- so inside the scope each
# (attacker, defender) is read once (a pure speedup; every game the same).
# A STACK, and a fresh memo per scope: a scope opened inside another
# (`hold_back`'s `crack` taps your attackers, then the pod's prediction asks
# `pod_hold_back`) must not see facts read on the outer board. The perms
# are alive for the whole scope, so `id` is identity there (§0z98).
_ATK_MEMO: list = []


@contextmanager
def same_attack_facts():
    _ATK_MEMO.append({})
    try:
        yield
    finally:
        _ATK_MEMO.pop()


def available_blockers(g, defender):
    """(blockers, cap): the defender's bodies, and how many may
    block -- the count's own `block_share` cap (`_blocker_counts`'s, without
    Ohran Frostfang's halving: a defender that weighs deathtouch does that
    by itself here). A body's ref is its index."""
    out = []              # its goaded Birds attacked: tapped (§0z400)
    a2 = you_block_on(g)
    for i, b in enumerate(pod_bodies(g, defender)):
        if a2 and body_tapped(defender, i):
            continue                  # it attacked on its turn (§0z199)
        out.append(_Blk(i, b.power, b.toughness, b.reach, b.utility,
                        body_value(b),
                        "first strike" in b.kw or "double strike" in b.kw,
                        hardy_body(b), "deathtouch" in b.kw,
                        "lifelink" in b.kw, CO.of_body(b),
                        CO.guard_of_body(b)))
    if a2:
        # A2 (§0z199): which bodies are tapped is a fact now, so every
        # untapped one may block -- the cap stood in for it.
        return out, len(out)
    share = g.cfg.get("block_share", 0.60)
    return out, int(defender.creatures * share)


def body_value(b) -> float:
    """What a body is worth to its controller in a block or a trade: its
    mana value, and for a commander the {2} more its next cast costs too."""
    return float(b.mv) + (COMMANDER_TAX if b.cmdr else 0.0)


def _hits(a, blks) -> int:
    """How many times `a` deals its power (510.4): twice with double strike;
    not at all when first-striking blockers kill it first; once when they
    kill a double striker in the step it strikes in too."""
    if _blockers_first(a, blks):
        return 0
    if not a.ds:
        return 1
    first = [b for b in blks if b.fs]
    if first and not a.hardy and (any(b.dt and b.power > 0 for b in first)
                                  or sum(b.power for b in first) >= a.tough):
        return 1
    return 2


def got_through(a, blks) -> float:
    """THE DAMAGE ATTACKER `a` DEALS THE PLAYER past its blockers `blks`
    (none, or an empty list, unblocked): one rule for your attack, the
    pod's at you, a rival and a walker, and every forecast of them (§0z341).
    A blocked trampler deals what is left after lethal to its blockers
    (702.19b), a double striker's second hit owing only what the first left:
    2P less what they absorb, once. It counted the whole second hit until
    §0z340, so a 3-power double striker blocked by a 0/8 dealt 3."""
    if not blks:
        return float(a.power * (2 if a.ds else 1))
    if a.trample:
        return max(0.0, float(a.power * _hits(a, blks) - _absorb(a, blks)))
    return 0.0


def _blockers_killed(a, blks) -> list:
    """The refs of the blockers `a` kills over the whole combat damage step:
    a double striker's two hits together, the first one's damage staying
    marked under the second (510.4, 120.6: each hit was judged alone until
    §0z341, so 3 power striking twice never killed a 0/5)."""
    hits = _hits(a, blks)
    if hits < 2:
        return _attacker_kills(a, blks)
    return _attacker_kills(a._replace(power=a.power * hits), blks)


def _one_kills(a, b) -> bool:
    """`_kills(a, [b])`, `b` alone in front of `a`, without the lists: a
    defender asks it of every blocker for every attacker."""
    if a.hardy:
        return False
    hits = b.dt and b.power > 0 or b.power >= a.tough
    if a.fs and not b.fs:             # does `a` kill it before it strikes?
        need = 1 if a.dt else b.tough
        if a.power >= need > 0 and not b.guard & a.quality:
            return 0 >= a.tough
    return bool(hits)


def _blocker_dies(a, b) -> bool:
    """Does `a`'s damage kill blocker `b`, `b` alone in front of it?
    `_blockers_killed(a, [b])`, without the lists."""
    if b.hardy or b.guard & a.quality:
        return False
    need = 1 if a.dt else b.tough
    if need <= 0:
        return False
    power = a.power
    if b.fs and not a.hardy and (b.dt and b.power > 0 or b.power >= a.tough):
        if not a.fs:                  # it dies before it strikes (510.4)
            return False
    elif a.ds:
        power *= 2
    return power >= need


def _blockers_first(a, blks) -> bool:
    """Do first-striking blockers kill `a` before it deals its damage (510.4)?
    Not an attacker that strikes first too: both deal in that step."""
    if a.fs or a.hardy:
        return False
    first = [b for b in blks if b.fs]
    return bool(first) and (any(b.dt and b.power > 0 for b in first)
                            or sum(b.power for b in first) >= a.tough)


def _dealers(a, blks):
    """The blockers that deal `a` damage: all of them, unless `a` strikes
    first, when those it kills in that step deal none (a first-striking
    blocker deals in the same step, 510.4)."""
    if not a.fs:
        return list(blks)
    killed = {id(r) for r in _first_strike_kills(a, blks)}
    return [b for b in blks if b.fs or id(b.ref) not in killed]


def _kills(a, blks) -> bool:
    """Do these blockers kill attacker `a`? A first striker kills what it can
    first, and those deal nothing back (510.4); a deathtouch blocker that
    deals damage kills (702.2b); an indestructible attacker lives."""
    if a.hardy:
        return False
    if _blockers_first(a, blks):
        return True
    dealers = _dealers(a, blks)
    return (any(b.dt and b.power > 0 for b in dealers)
            or _damage_back(a, blks) >= a.tough)


def _damage_back(a, blks) -> int:
    """The damage `blks` deal attacker `a`, after its first-strike damage."""
    return sum(b.power for b in _dealers(a, blks))


def _attacker_kills(a, blks):
    """The blockers `a`'s damage kills: none if first-striking blockers kill
    it first; an indestructible blocker takes its share and lives."""
    if _blockers_first(a, blks):
        return []
    hardy = {id(b.ref) for b in blks if b.hardy}
    return [r for r in _first_strike_kills(a, blks) if id(r) not in hardy]


def _first_strike_kills(a, blks):
    """The refs `a` kills with its damage, weakest blocker first."""
    left, dead = a.power, []
    for b in sorted(blks, key=lambda b: b.tough):
        if b.guard & a.quality:                 # 702.16e: prevented
            continue
        need = 1 if a.dt else b.tough
        if left >= need and need > 0:
            left -= need
            dead.append(b.ref)
    return dead


def damage_to_attacker(a, blks) -> int:
    """The damage your attacker `a` is DEALT by its blockers (§0z249): the
    first strikers' alone if they kill it first (510.4: the rest deal none),
    else what `_dealers` deal back -- the sum `_kills` reads."""
    if _blockers_first(a, blks):
        return sum(b.power for b in blks if b.fs)
    return _damage_back(a, blks)


def damage_to_blockers(a, blks) -> list:
    """(your blocker, damage) for each of your creatures blocking the pod's
    attacker `a` (§0z249): none if first-striking blockers kill it first
    (510.4); else its power assigned in `_first_strike_kills`' order,
    weakest first, lethal to each (1 with deathtouch, 702.2c) before the
    next (510.1c), the remainder on the last. An indestructible blocker is
    dealt its share like any other."""
    if _blockers_first(a, blks):
        return []
    left, out = a.power * _hits(a, blks), []
    order = sorted(blks, key=lambda b: b.tough)
    for i, b in enumerate(order):
        need = 1 if a.dt else b.tough
        d = left if i == len(order) - 1 else min(left, need)
        if d > 0:
            out.append((b.ref, d))
            left -= d
    return out


def your_creatures_damaged(g, hurt) -> None:
    """Tell the engine each of your creatures the combat dealt damage, once
    its deaths are done: the optional `on_your_creature_damaged(perm, n)`
    hook (Hexhaven Invigorator, §0z249). An engine without it sees nothing,
    which is every engine but azusa today."""
    for p, n in hurt:
        mark(g, p, n)
    hook = getattr(g, "on_your_creature_damaged", None)
    if hook is None:
        return
    for p, n in hurt:
        if n > 0:
            hook(p, n)


def _absorb(a, blks) -> int:
    """What blockers absorb of a trampler's damage (702.19c): lethal to each,
    1 against deathtouch (702.2c)."""
    return sum(1 if a.dt else b.tough for b in blks)


def plan_blocks(g, life, atk, blockers, cap, free_power=0.0,
                count=False, floor=None, prefix="pod_block_"):
    """The defender's blocks: {attacker k: [blocker, ...]} by the order in
    the A1 header, for a defender at `life` -- an opponent (A1) or you (A2,
    §0z199: the same rule, the owner's "same as 1"). Reads the board and
    writes nothing but, with `count`, the `<prefix><kind>` counters -- a
    question asked of it changes nothing. `floor` is the pressure floor
    (`pod_chump_floor`, 10, by default)."""
    m = g.m
    asg, used = {}, set()
    if floor is None:
        floor = g.cfg.get("pod_chump_floor", 10)
    room = max(0.0, life - floor)
    pos = {id(b): n for n, b in enumerate(blockers)}

    def left():
        return cap - len(used)

    def take(a, blks, kind):
        asg[a.k] = list(blks)
        used.update(id(b) for b in blks)
        if count:
            m[f"{prefix}{kind}"] += 1

    # The damage still coming, kept as blocks are taken, so the pressure
    # steps below are linear in the attackers, not quadratic (azusa's boards
    # reach thousands; §0z198).
    hurts = got_through
    if PO.poisons(atk):                                       # §0z367
        hurts = lambda a, blks: PO.hurt(a, blks, life)
    coming = [free_power + sum(hurts(a, ()) for a in atk)]

    def take_and_track(a, blks, kind):
        take(a, blks, kind)
        coming[0] -= hurts(a, ()) - hurts(a, blks)

    def cost(a):
        return 2 if a.menace else 1

    def cheapest(cands):
        return min(cands, key=lambda b: (b.value, b.power, b.tough,
                                         pos[id(b)]))

    def open_blockers(a, utility=False):
        return [b for b in blockers if id(b) not in used
                and (not a.fly or b.reach) and (utility or not b.utility)
                and not a.guard & b.quality                     # 702.16f
                and not (a.skulk and b.power > a.power)]

    # 0 -- a commander one hit from 21 (§0z67)
    for a in atk:
        if not a.must or a.k in asg or left() < cost(a):
            continue
        cands = open_blockers(a, utility=True)
        if len(cands) < cost(a):
            continue
        if cost(a) == 1:
            best = [b for b in cands if _one_kills(a, b)
                    and not _blocker_dies(a, b)] or cands
            take_and_track(a, [cheapest(best)], "must")
        else:
            take_and_track(a, sorted(cands, key=lambda b: (
                b.value, b.power, pos[id(b)]))[:2], "must")

    single = sorted((a for a in atk if not a.menace),
                    key=lambda a: (-a.value, -a.power, a.k))
    by_power = sorted(single, key=lambda a: (-hurts(a, ()), a.k))
    # 1 -- free kills, 2 -- trades, 3 -- safe blocks
    for kind, order in (("free", single), ("trade", single),
                        ("safe", by_power)):
        for a in order:
            if left() < 1 or not any(id(b) not in used and not b.utility
                                     for b in blockers):
                break
            if a.k in asg:
                continue
            cands = open_blockers(a)
            if kind == "free":
                cands = [b for b in cands
                         if _one_kills(a, b) and not _blocker_dies(a, b)]
            elif kind == "trade":
                cands = [b for b in cands
                         if b.value <= a.value and _one_kills(a, b)]
            else:
                cands = [b for b in cands if not _blocker_dies(a, b)]
            if cands:
                take_and_track(a, [cheapest(cands)], kind)

    # 4 -- pressure, 5 -- lethal: chump, the most stopped per blocker first
    order = sorted(atk, key=lambda a: (-(hurts(a, ()) / cost(a)), a.k))
    for kind, utility in (("chump", False), ("utility", True)):
        limit = room if kind == "chump" else max(0.0, life - 1e-9)
        for a in order:
            if coming[0] <= limit or left() < 1:
                break
            if a.k in asg or left() < cost(a):
                continue
            cands = open_blockers(a, utility)
            if not cands:
                if not any(id(b) not in used for b in blockers):
                    break
                continue
            if len(cands) < cost(a):
                continue
            take_and_track(a, sorted(cands, key=lambda b: (
                b.utility, b.value, b.power, pos[id(b)]))[:cost(a)], kind)
    return asg


def _trade_through(g, attackers, defender, unblocked, assign, count=None):
    """`damage_through` under A1 (§0z198): the evaluated blocks. `count`
    (default: whether `assign` was given) writes the block counters; the
    pilot's preview collects the blocks without them."""
    if count is None:
        count = assign is not None
    free = unblockable_ids(g)
    free_power, atk = 0.0, []
    for k, p in enumerate(attackers):
        if id(p) in free:
            free_power += g.power_of(p)
            continue
        atk.append(attack_facts(g, p, k, defender))
    if protected_from_creatures(g):
        blockers, cap = [], 0             # Serra's Emissary (§0z84)
    else:
        blockers, cap = available_blockers(g, defender)
    asg = plan_blocks(g, defender.life, atk, blockers, cap, free_power,
                      count=count)
    if assign is not None:                # the combat, or its preview
        assign.extend((a, asg[a.k]) for a in atk if a.k in asg)
    if unblocked is not None:
        unblocked.extend(p for k, p in enumerate(attackers)
                         if k not in asg)
    return float(free_power + sum(got_through(a, asg.get(a.k)) for a in atk))


def resolve_trades(g, defender, assigned) -> tuple:
    """The deaths of one defender's blocks (§0z198), after the damage has
    landed: its blockers that your attackers kill, and your attackers that
    its blockers kill. Returns (pod deaths, your deaths). One simultaneous
    event for your side (603.10a, §0z76)."""
    dead_bodies, mine = set(), []
    hurt = [(a.perm, damage_to_attacker(a, blks)) for a, blks in assigned]
    theirs = pod_bodies(g, defender) if assigned and defender.alive else ()
    for a, blks in assigned if theirs else ():
        for ref, n in damage_to_blockers(a, blks):
            if ref < len(theirs):
                mark(g, theirs[ref], n)
    for a, blks in assigned:
        killed = {id(r) for r in _blockers_killed(a, blks)}
        for b in blks:
            if id(b.ref) in killed:
                dead_bodies.add(b.ref)
        if _kills(a, blks):
            mine.append(a.perm)
    n = 0
    if dead_bodies:
        pod_bodies(g, defender)
        k = kill_pod_bodies(g, defender, at_places(dead_bodies))
        g.m["pod_blockers_killed"] += k
        n += k
    died = 0
    if mine:
        with simultaneous(g):
            for p in mine:
                if destroy(g, p, destroys=True):
                    died += 1
        g.m["attackers_died"] += died
        if any(p.card is g.commander for p in mine):
            g.m["commander_died_in_combat"] += 1
    your_creatures_damaged(g, hurt)                # §0z249
    return n, died


# ---------------------------------------------------------------------------
# A2 -- YOU BLOCK; THE POD DECLARES ITS ATTACKS (§0z199, queue item 44;
# `you_block`, OFF until the batch flips together)
# ---------------------------------------------------------------------------
# Until this, an opponent's attack at you was a formula -- `chip_amount`, an
# expectation dealt every pod turn -- and your creatures only lowered its
# share (§0z197 A2). Under the switch each opponent's
# combat step (`chip_damage_seat`) is a combat:
#
#   WHO ATTACKS.  Each of its untapped combat bodies (never a utility one)
#     attacks with `pod_attack_rate`, at you with the share the formula
#     used (`chip_share`: how open you are, the crown's floor), and past the
#     attack taxes with their through-rate -- three CRN-addressed draws a
#     body, always all three, so the streams stay aligned. A body that
#     attacks someone else goes nowhere -- unless `rival_combat` (A4,
#     §0z200), when it attacks that rival. THE RATE'S DEFAULT IS A BRIDGE, not a judgement
#     (`pod_attack_rate`): chosen each turn so the swing at you BEFORE your
#     blocks is, in expectation, the formula's, and A2 measures the blocks,
#     the deaths and the lumps -- not a recalibration (the pod is re-fitted
#     once at the batch's end, item 44).
#   WHAT IT SENDS.  The pod reads your blocks (`plan_blocks` from your side)
#     and keeps home a body that would die at a loss -- the pilot's own
#     `safe_attackers` rule, mirrored -- unless the attack kills you.
#   YOUR BLOCKS.  The same `plan_blocks` (the owner: "same as 1"), with your
#     untapped creatures that can block (not "can't block", the generated
#     CANT_BLOCK); a flier only by a flier or reach (the generated REACH);
#     your utility creatures -- the commander, a mana creature, an animated
#     land, a creature kept home for its tap ability -- only at lethal; the
#     pressure floor `your_chump_floor` (15); your creature valued at
#     `threat_of`, theirs at its mana value, as A1.
#   DAMAGE.  The unblocked bodies' power is dealt to you (`damage_you`:
#     Angel of Suffering prevents it); combat damage to you takes the crown
#     (an event now, not the old roll); your blockers die past their
#     toughness (indestructible lives; first strike and deathtouch on YOUR
#     blockers are read), through `destroy`; the bodies they kill die as
#     events (`kill_pod_bodies`); a lifelink blocker gains its damage
#     (`Card.lifelink`, Whip of Erebos). An attacking body taps and does not
#     block on your turn (`body_tapped`; A1's `block_share` cap is replaced
#     by that fact under this switch).
#
# The pod's bodies attack as fliers when they have the A1 `reach` flag, but
# for the ones that only reach (`reach_only`), and with the keywords the
# census gave them (`_pod_atk`, §0z341): trample, menace, deathtouch, first
# and double strike, lifelink, vigilance.
# `predicted_chip`, the pilot's read of the next swing, keeps the formula:
# by the bridge it is the swing's expectation before your blocks, so it
# reads high -- a cautious pilot, said.

def you_block_on(g) -> bool:
    """A2's switch (§0z199)."""
    return bool(pod_knob(g.cfg, "you_block"))


def body_tapped(o, i) -> bool:
    return i < len(o.body_tapped) and bool(o.body_tapped[i])


# STUNS (§0z291): your effect taps a body and it "doesn't untap during its
# controller's next untap step" -- Kiora Bests the Sea God II, Summon:
# Valefor's stun counters (122.1d: "If a permanent with a stun counter on it
# would become untapped, instead remove a stun counter from it"). The body's
# own `body_tapped` flag carries it, as STUNNED, so it follows the body
# through every deletion that already keeps that list in step: tapped now
# (it cannot block your attack, A2), and tapped through its controller's
# next untap step (`seat_attack`: it cannot attack). Only under A2
# (`you_block_on`); off, a stun does nothing here and is counted.
STUNNED = 2


def untap_bodies(o, n) -> None:
    """`o`'s untap step (502.3) for its `n` bodies: every one untaps but a
    STUNNED one, which stays tapped and loses the stun (122.1d)."""
    old = o.body_tapped
    o.body_tapped = [unstun(old[k]) if k < len(old) else False
                     for k in range(n)]


def unstun(tapped):
    """What a creature is after something would untap it: a stun counter goes
    instead (122.1d)."""
    return tapped - 1 if tapped >= STUNNED else False


def stun_body(g, o, k, counters=1) -> bool:
    """Tap body k of `o` and keep it tapped through `o`'s next untap step, or
    as many of them as it has `counters`."""
    if not you_block_on(g):
        g.m["stuns_blind"] += 1
        return False
    n = len(pod_bodies(g, o))
    if k >= n:
        return False
    if len(o.body_tapped) < n:
        o.body_tapped += [False] * (n - len(o.body_tapped))
    o.body_tapped[k] = max(1, int(o.body_tapped[k])) + counters
    g.m["bodies_stunned"] += 1
    return True


def cant_block_bodies(g, k: int) -> int:
    """"Up to k target creatures can't block this turn" (Summon: Kujata II,
    §0z322): the pod's untapped bodies of greatest power, the ones that would
    block, are marked tapped for this turn -- `available_blockers` skips a
    tapped body -- and untap at their controller's next untap step as any
    tapped body does (`untap_bodies`; not a stun). Under A2 (`you_block_on`)
    only; off, nothing and counted. BLIND TO what else reads a tapped body
    on your turn (no card in a list that runs this). Returns how many."""
    if not you_block_on(g):
        g.m["cant_block_blind"] += 1
        return 0
    pool = []
    for o in living(g):
        for i, b in enumerate(pod_bodies(g, o)):
            if not body_tapped(o, i):
                pool.append((b.power, b.toughness, o, i))
    pool.sort(key=lambda t: (t[0], t[1]), reverse=True)
    for _p, _t, o, i in pool[:k]:
        n = len(pod_bodies(g, o))
        if len(o.body_tapped) < n:
            o.body_tapped += [False] * (n - len(o.body_tapped))
        o.body_tapped[i] = True
    done = min(k, len(pool))
    g.m["bodies_cant_block"] += done
    return done


def stun_best_body(g) -> bool:
    """"Tap up to one target creature and put a stun counter on it": the
    pod's body with the greatest power, an untapped one first (it would
    block this turn)."""
    best, key = None, None
    for o in living(g):
        for k, b in enumerate(pod_bodies(g, o)):
            kk = (not body_tapped(o, k), b.power, b.toughness)
            if b.power > 0 and (key is None or kk > key):
                best, key = (o, k), kk
    return best is not None and stun_body(g, *best)


def stun_opponent(g) -> int:
    """"Tap all nonland permanents target opponent controls. They don't
    untap during their controller's next untap step": every body of the
    opponent whose bodies have the most power, and its rocks' mana (§0z344).
    Its creatures' MANA is not modelled."""
    pool = [o for o in living(g) if pod_bodies(g, o)]
    if not pool:
        return 0
    o = max(pool, key=lambda o: sum(b.power for b in pod_bodies(g, o)))
    PP.tap_rocks(g, o)                                           # §0z344
    return sum(stun_body(g, o, k) for k in range(len(pod_bodies(g, o))))


def your_utility(g, perm) -> bool:
    """A creature of yours that blocks only at lethal: the commander, a
    creature that taps for mana, an animated land, or one kept home for its
    tap ability (`holds_back`). A judgement, written once (§0z199)."""
    c = perm.card
    return (c is g.commander or bool(c.mana_ability) or c.is_land
            or holds_back(g, perm))


def reach_of(g, perm) -> bool:
    """Can this blocker of yours block a flier by REACH right now? The
    generated REACH set, by card name; or, through the optional protocol
    hook `g.reach_granted(perm)`, a reach the engine knows and a name cannot
    carry -- azusa's animated lands and Sapling Nursery's Treefolk tokens
    (§0z206 floors 2 and 4, §0z231). An engine without the hook is
    untouched."""
    from edhmc.decks._evasion import REACH
    if perm.card.name in REACH \
            or perm.is_token and "reach" in perm.card.tags:       # §0z400
        return True
    granted = getattr(g, "reach_granted", None)
    return granted is not None and bool(granted(perm))


def your_blockers(g):
    """Your creatures that can block right now, as `_Blk`s (ref: the
    Permanent): untapped (509.1a), not "can't block" (CANT_BLOCK)."""
    from edhmc.decks._evasion import CANT_BLOCK
    ask = getattr(g, "counts_as_creature", None)
    # The engine's optional `cant_block(perm)` hook (§0z322): a "can't
    # block" a name cannot carry -- the Saga engine's Avatar Kuruk Spirit
    # tokens ("can't block ... non-Spirit creatures"). Without it, untouched.
    cant = getattr(g, "cant_block", None)
    out = []
    for p in g.board:
        if not (ask(p) if ask is not None else is_creature_now(g, p)):
            continue
        n = p.card.name
        if p.tapped or n in CANT_BLOCK or (cant is not None and cant(p)) \
                or (g.kw is not None and KW.cant_block(g, p)):
            continue
        out.append(_Blk(p, g.power_of(p), g.toughness_of(p),
                        flying_of(g, p) or reach_of(g, p), your_utility(g, p),
                        threat_of(g, p), first_strike_of(g, p),
                        is_hardy(g, p), own_deathtouch(g, p), False,
                        CO.of_yours(p.card), CO.guard_of_yours(p)))
    return out


def pod_attack_rate(g, opp, combat_power) -> float:
    """P(an untapped combat body attacks this turn): `pod_attack_rate`, or
    THE BRIDGE (§0z199): `incidental_rate` x `p["power"]` x the creature
    COUNT / the summed power of the combat bodies, at most 1 -- so that,
    turn by turn and given the bodies actually there, the swing aimed at
    you before your blocks is in expectation the formula's
    (`chip_amount`). The count is fractional and the bodies are its floor,
    so a bridge on body averages would undershoot. Capped at 1 (a board of
    few, weak bodies), where it falls short and `chip_formula_equiv` against
    `pod_attack_offered` shows by how much."""
    rate = g.cfg.get("pod_attack_rate")
    if rate is not None:
        return float(rate)
    if combat_power <= 0:
        return 0.0
    return min(1.0, g.cfg.get("incidental_rate", 0.45)
               * opp.power * opp.creatures / combat_power)


def _pod_atk(k, ref, b, dealt=0.0, left=None) -> "_Atk":
    """A pod body as an attacker: its keywords (§0z341), a flier unless it
    only reaches. `must` when it is a commander whose hit takes a player it
    has dealt `dealt` to 21 (903.10a), so that player blocks it first
    (`plan_blocks`, §0z67's rule for yours). `left`: how many poison counters
    from losing the player it attacks is, None for a walker (§0z367)."""
    kw = b.kw
    infect, toxic = PO.venom(b) if left is not None else (False, 0)
    ds = "double strike" in kw
    return _Atk(k, ref, b.power, b.toughness, b.reach and not b.reach_only,
                "menace" in kw, "trample" in kw, "deathtouch" in kw,
                ds or "first strike" in kw, ds, hardy_body(b), body_value(b),
                b.cmdr and dealt + b.power * (2 if ds else 1) >= 21,
                CO.of_body(b), CO.guard_of_body(b), infect, toxic,
                left or PO.LETHAL)


def _body_facts(bodies, ks, dealt=0.0, left=None):
    """The pod's attacking bodies as `_Atk`s (ref: ("body", k)); `dealt` is
    the commander damage the defender has already taken from them."""
    return [_pod_atk(k, ("body", k), bodies[k], dealt, left) for k in ks]


def body_taps_to_attack(b) -> bool:
    """Attacking taps it (508.1f), but for vigilance (702.20b)."""
    return "vigilance" not in b.kw


def pod_gain_life(g, o, n: float, why: str = "lifelink") -> None:
    """Opponent `o` gains `n` life (119.3). Nothing of yours stops it: no
    deck holds a "can't gain life" (checked against Scryfall, §0z341)."""
    if n > 0 and o.alive and o.shield != "life":
        o.life += n
        g.m[f"pod_{why}"] += n
        PR.did(o, "gained", n)
        EV.tell(g, "gain", o)


def _blocker_link(atk, asg) -> float:
    """The life the DEFENDING opponent's lifelink blockers gain it: what
    each deals its attacker (702.15b)."""
    return float(sum(b.power for a in atk for b in
                     _landing(a, asg.get(a.k) or ()) if b.link))


def _landing(a, blks) -> list:
    """The blockers whose damage lands on `a`: the first strikers alone when
    they kill it first (510.4), else `_dealers`."""
    if _blockers_first(a, blks):
        return [b for b in blks if b.fs]
    return _dealers(a, blks)


def _pod_link(bodies_of, atk, asg, landed=1.0) -> float:
    """The life an attacking opponent's lifelink bodies gain it (702.15b):
    all the damage each deals, blockers' share included; `landed` is the
    share of the damage to the PLAYER that was dealt and not prevented."""
    total = 0.0
    for a in atk:
        if "lifelink" not in bodies_of(a).kw:
            continue
        blks = asg.get(a.k) or ()
        face = got_through(a, blks)
        total += face * landed
        if blks:
            total += max(0.0, a.power * _hits(a, blks) - face)
    return total


def _pod_commander_hit(bodies_of, atk, asg) -> float:
    """The combat damage this opponent's commander deals the player it
    attacks, from the same blocks the damage reads (903.10a)."""
    return float(sum(got_through(a, asg.get(a.k)) for a in atk
                     if bodies_of(a).cmdr))


def _your_lifelink(g, n) -> None:
    """Life a lifelink blocker gains, through the engine's own life gain
    where it has one (karlov's triggers count it)."""
    if n <= 0:
        return
    gain = getattr(g, "gain_life", None)
    if gain is None:
        import sys as _sys
        gain_fn = getattr(_sys.modules.get(type(g).__module__), "gain_life",
                          None)
        if gain_fn is not None:
            gain_fn(g, n)
            return
        g.your_life += n
        return
    gain(n)


def turned_away(g) -> bool:
    """"Until your next turn, each creature attacks each combat if able and
    attacks a player other than you if able" (Maximum Carnage I, §0z389)."""
    return getattr(g, "attacks_turned_away", False)


def pod_safe_attack(g, sent, plan, life=None) -> list:
    """THE POD'S READ OF YOUR BLOCKS (§0z199): of the bodies `sent`, keep
    home any that `plan` (the defender's blocks, from the board) would kill
    at a loss -- dying and taking no blocker worth as much -- unless the
    attack kills the defender (you, or a rival at `life`, A4 §0z200). The
    pilot's `safe_attackers`, mirrored; up to three passes."""
    if turned_away(g):                       # "attacks each combat if able"
        return sent
    if life is None:
        life = g.your_life
    for _ in range(3):
        atk, asg = plan(sent)
        if PO.kills(atk, asg, life):
            break
        waste = set()
        for a in atk:
            blks = asg.get(a.k)
            if not blks or not _kills(a, blks):
                continue
            killed = {id(r) for r in _blockers_killed(a, blks)}
            worth = max((b.value for b in blks if id(b.ref) in killed),
                        default=-1.0)
            if worth < a.value:
                waste.add(a.k)
        if not waste:
            break
        sent = [k for k in sent if k not in waste]
    return sent


def crown_on_combat_damage(g, dealt) -> None:
    """"Whenever a creature deals combat damage to the monarch, its
    controller becomes the monarch" (the monarch's rule): under A2 an event,
    where the formula rolled it against the share (§0z199)."""
    if dealt > 0 and g.monarch:
        g.monarch = False
        g.m["monarch_lost"] += 1
    if dealt > 0 and g.kw is not None:
        g.kw.initiative = False                    # 720.2, likewise (§0z393)


# ---------------------------------------------------------------------------
# A4 -- RIVALS LOSE LIFE TO EACH OTHER (§0z200, queue items 44/45;
# `rival_combat`, OFF until the batch flips together)
# ---------------------------------------------------------------------------
# Until this an opponent's life fell only to YOUR effects, and the only other
# way out was a rival eliminating it outright (§0z197 A4): the pod's
# attacks not aimed at you went nowhere. Under the switch, on A2's combat, a
# body whose aim roll did not pick you attacks a RIVAL, chosen as you were
# weighed (`attack_shares`; `rival_target`, from the same roll's remainder: no new draw). That
# rival blocks with its untapped bodies and Birds by the pod's own rule; the
# attacker reads those blocks first; the unblocked power is LIFE LOSS (CR
# 120.3a: Selenia's Curse doubles it, and karlov's "whenever an opponent
# loses life" hears it, Exquisite Blood included -- the rule, not a choice);
# each side's dead are events; a rival at 0 is eliminated, and the last
# opponent standing loses to nobody but you. Not modelled, said: attack
# taxes on a rival (yours apply to you only), and any crown but yours.

def rival_combat_on(g) -> bool:
    """A4's switch (§0z200, `rival_combat`): a body aimed at a rival attacks
    that rival. Rides A2's combat, so it needs `you_block` too."""
    return bool(pod_knob(g.cfg, "rival_combat")) and you_block_on(g)


def rival_target(g, others, u, shares=None):
    """The rival a body not aimed at you attacks, by `attack_shares` among the
    rest, read off the aim roll's remainder `u` in [0, 1), so A4 draws nothing
    new. `shares`: `others`' already read."""
    w = shares or attack_shares(g, others)[1:]
    total = sum(w)
    acc = 0.0
    for o, x in zip(others, w):
        acc += x / total if total > 0 else 1.0 / len(others)
        if u < acc:
            return o
    return others[-1]


# ---------------------------------------------------------------------------
# THE POD'S HOLD-BACK (§0z202, queue item 44; `pod_hold_back`, OFF until the
# batch flips together)
# ---------------------------------------------------------------------------
# Under A2 a body that attacks stays tapped through YOUR turn and does not
# block (§0z199), so an opponent that sends everything is open to your
# crack-back -- which nothing in the pod weighed. Under the switch, each
# opponent asks first: with these bodies tapped, would your next attack
# (`damage_through` against its untapped bodies, A1's evaluated blocks)
# take it to `pod_hold_back_pad` or below? If so it keeps home its best
# blockers -- toughest first, then strongest -- one at a time until it would
# not; if no number kept home saves it, it attacks with everything. Your
# pilot's rule (§0z186, `hold_back`), mirrored. It reads your WHOLE board as
# your next attack, every creature untapped and unsick and none held home:
# a worst case for the pod, said. Needs A1 (the blocks it reads) and A2
# (the tapped bodies).

def pod_hold_back_on(g) -> bool:
    return (bool(pod_knob(g.cfg, "pod_hold_back")) and you_block_on(g)
            and trades_on(g))


def your_next_attackers(g) -> list:
    """Your creatures as your next combat could send them: on the
    battlefield as creatures now, without defender (702.3b). Tapped and
    summoning-sick ones untap and recover in your untap step."""
    from edhmc.decks._evasion import DEFENDER
    return [p for p in g.board if is_creature_now(g, p)
            and p.card.name not in DEFENDER]


def pod_crack_back(g, opp, bodies, tapped) -> float:
    """The damage your next attack deals `opp` with its bodies `tapped`
    tapped. Every flag it sets is put back, and it writes no counter."""
    saved = list(opp.body_tapped)
    for k in tapped:
        opp.body_tapped[k] = True
    try:
        return damage_through(g, your_next_attackers(g), defender=opp)
    finally:
        opp.body_tapped = saved


def pod_hold_back(g, opp, bodies, ks) -> set:
    """The bodies of `ks` the opponent keeps home (§0z202): its best
    blockers first, until your crack-back would leave it above the pad; none
    if it is safe already, and none if nothing kept home saves it."""
    pad = g.cfg.get("pod_hold_back_pad", g.cfg.get("hold_back_pad", 10.0))
    # A vigilant attacker blocks on your turn all the same (702.20b, §0z341).
    ks = [k for k in ks if body_taps_to_attack(bodies[k])]
    with same_attack_facts():
        if opp.life - pod_crack_back(g, opp, bodies, ks) > pad:
            return set()
        home = set()
        for k in pod_keep_order(bodies, ks):
            home.add(k)
            if opp.life - pod_crack_back(
                    g, opp, bodies, [j for j in ks if j not in home]) > pad:
                g.m["pod_held_back"] += len(home)
                g.m["pod_hold_back_turns"] += 1
                return home
        return set()


def pod_keep_order(bodies, ks) -> list:
    """Which bodies the pod keeps home first: the best blockers -- the
    toughest, then the strongest."""
    return sorted(ks, key=lambda k: (-bodies[k].toughness, -bodies[k].power,
                                     k))


def most_life(g, opp, who) -> bool:
    """Has `who` (None is you) the most life of all, or as much?"""
    lives = [g.your_life] + [o.life for o in g.opponents if o.alive]
    return (g.your_life if who is None else who.life) >= max(lives)


@at_once
def seat_attack(g, i) -> None:
    """Opponent `i`'s combat step under A2 (§0z199), and A4's attacks at its
    rivals (§0z200): see the headers. The attacker's bodies that die are
    killed once, at the end, so the indices both halves read hold."""
    from edhmc.engine import crn_random
    opp = g.opponents[i]
    bodies = pod_bodies(g, opp)
    if CB.first(opp):
        untap_bodies(opp, len(bodies))           # its untap step (502.3)
    opp.body_tapped += [False] * (len(bodies) - len(opp.body_tapped))
    others = [o for j, o in enumerate(g.opponents) if j != i and o.alive]
    share = chip_share(g, opp, others)
    away = turned_away(g)
    if away and TR.open_to(others):
        share = 0.0
    through = attack_tax_through(g)
    combat = [k for k in combat_bodies(bodies) if not opp.body_tapped[k]
              and not is_sick(opp, bodies[k])]
    rate = 1.0 if away else pod_attack_rate(
        g, opp, sum(bodies[k].power for k in combat))
    # What the formula would have dealt this turn, before prevention: the
    # bridge's target, counted beside what the rolls offered (§0z199).
    g.m["chip_formula_equiv"] += chip_amount(g, opp, share)
    open_to = TR.open_to(others)                                 # §0z363
    rivals = rival_combat_on(g) and bool(open_to) and share < 1.0
    aims = attack_shares(g, open_to)[1:] if rivals else None
    sent, at_rival = [], {}
    bodies = PP.armed(g, opp, bodies, combat)                    # §0z344
    tax = tax_per_attacker(g)
    if tax > 0:
        g.m["tax_on_attack"] += 1                         # §0z238's reach
    by_mana = tax > 0 and tax_mana_on(g)
    for k in combat:
        r_attack = crn_random(g, f"pod_attack{i}")
        r_aim = crn_random(g, f"pod_aim{i}")
        r_tax = crn_random(g, f"pod_tax{i}")
        if r_attack >= rate:
            continue
        vowed = VOW in bodies[k].kw                       # §0z372, 508.1c
        if r_aim >= share or vowed:
            if rivals:                                    # A4, §0z200
                o = rival_target(g, open_to, r_aim / share if r_aim < share
                                 else (r_aim - share) / (1.0 - share), aims)
                at_rival.setdefault(id(o), (o, []))[1].append(k)
            continue
        if not by_mana and r_tax >= through:
            g.m["pod_attackers_taxed"] += 1
            continue
        sent.append(k)
    if not by_mana:
        g.m["pod_attack_offered"] += sum(bodies[k].power for k in sent)
    if pod_hold_back_on(g) and (sent or at_rival) and not away:   # §0z202
        everyone = sent + [k for _o, ks in at_rival.values() for k in ks]
        home = pod_hold_back(g, opp, bodies, everyone)
        if home:
            sent = [k for k in sent if k not in home]
            for key, (o, ks) in list(at_rival.items()):
                at_rival[key] = (o, [k for k in ks if k not in home])
    if by_mana and sent:                                  # §0z238, 508.1h-j
        atks = _body_facts(bodies, sent)
        values = attack_values(g, atks)
        paid = set(taxed_attack(g, values, opp.mana_left, tax, atks))
        g.m["pod_attackers_taxed"] += len(sent) - len(paid)
        pod_spend(g, opp, tax * len(paid), "tax")
        sent = [k for k in sent if k in paid]
        g.m["pod_attack_offered"] += sum(bodies[k].power for k in sent)
    dead = set()                       # the attacker's bodies that die
    bodies = TR.on_attack(g, opp, bodies, sorted(
        sent + [k for _o, ks in at_rival.values() for k in ks]))
    if sent:
        _attack_you(g, opp, bodies, sent, dead)
    rival_losses = []
    for o, ks in at_rival.values():
        loss = _attack_rival(g, opp, bodies, o, ks, dead)
        if loss > 0:
            rival_losses.append((o, loss))
    if rival_losses:
        # Counted on `alive`: `living` already leaves out a player at 0.
        before = sum(1 for o in g.opponents if o.alive)
        _check_eliminations(g)
        g.m["rival_combat_kills"] += before - sum(
            1 for o in g.opponents if o.alive)
        lost_life(g, rival_losses)        # "whenever an opponent loses life"
    if dead and not TR.save_in_combat(g, opp, [bodies[k] for k in dead]):
        g.m["pod_attackers_killed"] += kill_pod_bodies(
            g, opp, at_places(dead))


def your_walkers(g) -> list:
    """Your planeswalkers on the battlefield with loyalty left."""
    return [p for p in g.board
            if "Planeswalker" in p.card.types and p.counters > 0]


def split_for_walker(g, bodies, sent, plan):
    """A5, THE POD ATTACKS YOUR PLANESWALKERS (the owner, 2026-11-16,
    §0z221; `pod_attacks_walkers`, False is the old rule exactly). Of the
    bodies attacking you, the pod sends the fewest -- biggest first -- whose
    power reaches your most threatening walker's loyalty at that walker,
    unless the attack at you is lethal as declared (then every body goes at
    you: a pilot kills the player, not the walker). It is the same
    evaluation as for a player -- "where is this body's damage worth most"
    -- read the cheapest way: a walker it can kill is worth more than the
    same damage to a player who survives it. Returns (at you, the walker,
    at the walker)."""
    walkers = your_walkers(g)
    if not walkers or not sent:
        return sent, None, []
    atk, asg = plan(sent)
    if PO.kills(atk, asg, g.your_life):
        return sent, None, []
    walker = max(walkers, key=lambda p: (threat_of(g, p), p.counters))
    pick, power = [], 0
    for k in sorted(sent, key=lambda k: -bodies[k].power):
        if power >= walker.counters:
            break
        pick.append(k)
        power += bodies[k].power
    if power < walker.counters:
        return sent, None, []
    g.m["walker_attacks"] += 1
    return [k for k in sent if k not in pick], walker, pick


def _attack_walker(g, opp, bodies, ks, walker, dead, used) -> None:
    """A5's attack at one walker: your creatures not already blocking block
    for it by your rule (`plan_blocks`, the walker's loyalty as the life it
    defends, no chump floor), and the damage that gets through comes off its
    loyalty -- damage to a walker, not to you, so no Angel and no life. At
    0 it dies (704.5i)."""
    from edhmc.engine import walker_dies_at_zero
    atk = _body_facts(bodies, ks)
    blockers = [b for b in your_blockers(g) if id(b.ref) not in used]
    asg = plan_blocks(g, float(walker.counters), atk, blockers,
                      len(blockers), count=True, floor=0,
                      prefix="walker_block_")
    dmg = int(sum(got_through(a, asg.get(a.k)) for a in atk))
    pod_gain_life(g, opp, _pod_link(lambda a: bodies[a.k], atk, asg))
    mine, link, hurt, struck = [], 0, [], []
    for a in atk:
        blks = asg.get(a.k)
        if not blks:
            continue
        if _kills(a, blks):
            dead.add(a.k)
        mine.extend(_blockers_killed(a, blks))
        hurt.extend(damage_to_blockers(a, blks))     # §0z249
        mark(g, bodies[a.k], damage_to_attacker(a, blks))
        for b in _dealers(a, blks):
            struck.append(b.ref)
            if lifelink_of(g, b.ref):                    # §0z400
                link += b.power
    g.m["walker_damage"] += min(dmg, walker.counters)
    walker.counters -= dmg
    _your_lifelink(g, link)
    blockers_dealt(g, struck)
    if mine:
        with simultaneous(g):
            for p in mine:
                destroy(g, p, destroys=True)
    your_creatures_damaged(g, hurt)                # §0z249
    if walker.counters <= 0:
        g.m["walkers_killed"] += 1
        walker_dies_at_zero(g, walker)


def commander_hits_you(g, opp, n: float) -> None:
    """`opp`'s commander dealt you `n` combat damage (903.10a). At 21 from
    the one commander you lose, at any life total: `life_check` reads
    `g.commander_lethal`."""
    if n <= 0:
        return
    opp.cmdr_to_you += n
    g.m["pod_commander_damage"] += n
    if opp.cmdr_to_you >= 21:
        g.commander_lethal = True


def chump_floor(g) -> float:
    """The life below which you block with what will die for it, to stay above
    it (`plan_blocks`). 15 over 10 by the play-style screen (§0z391)."""
    return g.cfg.get("your_chump_floor", 15)


def _attack_you(g, opp, bodies, sent, dead) -> None:
    """A2's attack at you (§0z199), from `seat_attack`. Adds the attacker's
    bodies your blocks kill to `dead`."""
    from edhmc.engine import damage_you
    if phased_out(g):
        # §0z262: your creatures are phased out (no blocks), and the damage
        # cannot change your life total.
        g.m["teferi_spared"] += 1
        return
    blockers = your_blockers(g)
    floor = chump_floor(g)

    def plan(ks, count=False):
        atk = _body_facts(bodies, ks, opp.cmdr_to_you, PO.left(g, g))
        return atk, plan_blocks(g, g.your_life, atk, blockers, len(blockers),
                                count=count, floor=floor,
                                prefix="your_block_")

    first = len(sent)
    if g.cfg.get("pod_attack_safety", True):           # §0z199
        sent = pod_safe_attack(g, sent, plan)
    if first > len(sent):
        g.m["pod_attackers_held"] += first - len(sent)
    walker, at_walker = None, []
    if pod_knob(g.cfg, "pod_attacks_walkers"):         # A5, §0z221
        sent, walker, at_walker = split_for_walker(g, bodies, sent, plan)
    if not sent and not at_walker:
        return
    for k in sent + at_walker:
        opp.body_tapped[k] = body_taps_to_attack(bodies[k])       # 508.1f
    if not sent:
        PD.fought(opp, bodies, at_walker, [], most_life(g, opp, None), g)
        _attack_walker(g, opp, bodies, at_walker, walker, dead, set())
        return
    atk, asg = plan(sent, count=True)
    PD.fought(opp, bodies, sent + at_walker,
              [a.k for a in atk if got_through(a, asg.get(a.k)) > 0],
              most_life(g, opp, None), g)
    used = {id(b.ref) for blks in asg.values() for b in blks}
    g.m["pod_attacks"] += len(sent)
    dmg = float(sum(got_through(a, asg.get(a.k)) for a in atk))
    g.m["pod_trampled_over"] += dmg - sum(
        got_through(a, ()) for a in atk if a.k not in asg)
    landed = 1.0
    mine, link, hurt, struck = [], 0, [], []
    for a in atk:
        blks = asg.get(a.k)
        if not blks:
            continue
        if _kills(a, blks):
            dead.add(a.k)
        mine.extend(_blockers_killed(a, blks))
        hurt.extend(damage_to_blockers(a, blks))     # §0z249
        mark(g, bodies[a.k], damage_to_attacker(a, blks))
        for b in _dealers(a, blks):
            struck.append(b.ref)
            if lifelink_of(g, b.ref):                    # §0z400
                link += b.power
    if dmg > 0:
        dealt = damage_you(g, dmg)
        landed = dealt / dmg
        infect, venom = PO.dealt(atk, asg)                    # §0z367
        g.your_life -= dealt - landed * infect
        if landed > 0:
            PO.give(g, g, venom - (1 - landed) * infect)
        g.m["pod_attack_damage"] += dealt
        crown_on_combat_damage(g, dealt)
        commander_hits_you(
            g, opp, landed * _pod_commander_hit(lambda a: bodies[a.k], atk,
                                                asg))
    pod_gain_life(g, opp, _pod_link(lambda a: bodies[a.k], atk, asg, landed))
    _your_lifelink(g, link)
    blockers_dealt(g, struck)
    if mine:
        died = 0
        with simultaneous(g):
            for p in mine:
                if destroy(g, p, destroys=True):
                    died += 1
        g.m["your_blockers_died"] += died
    your_creatures_damaged(g, hurt)                # §0z249
    if at_walker:
        _attack_walker(g, opp, bodies, at_walker, walker, dead, used)


def _attack_rival(g, opp, bodies, rival, ks, dead) -> float:
    """A4 (§0z200): `opp`'s bodies `ks` attack `rival`. The rival blocks
    with its untapped bodies and Birds by the pod's own rule (`plan_blocks`
    at its life, `pod_chump_floor`), the attacker reads those blocks first
    (`pod_safe_attack`), the unblocked power is life loss (`life_loss`:
    Selenia's Curse doubles it), and the bodies each side kills die as
    events. `opp`'s commander adds to what it has dealt that rival (903.10a,
    §0z341; `_check_eliminations` reads it). Returns the life the rival lost;
    adds the attacker's dead to `dead`."""
    seat = next(i for i, o in enumerate(g.opponents) if o is opp)
    blockers, _cap = available_blockers(g, rival)
    floor = g.cfg.get("pod_chump_floor", 10)

    def plan(sel, count=False):
        atk = _body_facts(bodies, sel, rival.rival_cmdr.get(seat, 0.0),
                          PO.left(g, rival))
        return atk, plan_blocks(g, rival.life, atk, blockers, len(blockers),
                                count=count, floor=floor,
                                prefix="rival_block_")

    first = len(ks)
    if g.cfg.get("pod_attack_safety", True):
        ks = pod_safe_attack(g, ks, plan, life=rival.life)
    if first > len(ks):
        g.m["rival_attackers_held"] += first - len(ks)
    if not ks:
        return 0.0
    for k in ks:
        opp.body_tapped[k] = body_taps_to_attack(bodies[k])
    atk, asg = plan(ks, count=True)
    dmg = float(sum(got_through(a, asg.get(a.k)) for a in atk))
    infect, venom = PO.dealt(atk, asg)                            # §0z367
    if TR.last_stand(g, rival, max(rival.life, life_loss(rival, dmg))
                     if venom and PO.kills(atk, asg, rival.life)
                     else life_loss(rival, dmg - infect)):        # §0z363
        return 0.0
    PD.fought(opp, bodies, ks,
              [a.k for a in atk if got_through(a, asg.get(a.k)) > 0],
              most_life(g, opp, rival), rival)
    g.m["rival_attacks"] += len(ks)
    hit = _pod_commander_hit(lambda a: bodies[a.k], atk, asg)
    if hit > 0:
        rival.rival_cmdr[seat] = rival.rival_cmdr.get(seat, 0.0) + hit
    pod_gain_life(g, opp, _pod_link(lambda a: bodies[a.k], atk, asg))
    their_dead = set()
    for a in atk:
        blks = asg.get(a.k)
        if not blks:
            continue
        if _kills(a, blks):
            dead.add(a.k)
        for r in _blockers_killed(a, blks):
            their_dead.add(r)
    loss = life_loss(rival, dmg - infect) if dmg > infect else 0.0
    rival.life -= loss
    if venom:
        PO.give(g, rival, venom)
    pod_gain_life(g, rival, _blocker_link(atk, asg))
    g.m["rival_attack_damage"] += loss
    if their_dead and TR.save_in_combat(
            g, rival, [b for j, b in enumerate(pod_bodies(g, rival))
                       if j in their_dead], by=opp):
        their_dead = set()
    if their_dead:
        pod_bodies(g, rival)
        g.m["rival_bodies_killed"] += kill_pod_bodies(
            g, rival, at_places(their_dead))
    return loss


def _blocker_counts(g, defender):
    """How many of `defender`'s creatures block, and how many can catch a flier.

    Split out of `damage_through` 2026-09-08 so that `combat_damage`'s
    assignment step reads the SAME numbers the resolution step will, rather
    than a second copy that can drift from it. That drift is the exact failure
    KNOWN_ISSUES.md 0u is about — three copies of the miracle discount that had
    quietly stopped agreeing.
    """
    share = g.cfg.get("block_share", 0.60)
    fshare = g.cfg.get("flier_block_share", 0.30)
    n_block = int(defender.creatures * share)
    n_fly = int(defender.creatures * fshare * share)
    if g.has("Ohran Frostfang"):
        # deathtouch attackers make blocking miserable; fewer opponents do it
        n_block = int(n_block * 0.5)
        n_fly = int(n_fly * 0.5)
    return n_block, min(n_fly, n_block)


def unblockable_ids(g) -> set:
    """Ids of your permanents that "can't be blocked this turn" (§0z107).

    Stamped with the turn it was granted on, so a grant cannot outlive its
    turn without anything having to clear it -- the same shape as tivit's
    `cyberdrive_turn`. Ids are safe as keys because `engine.begin_game` holds
    every Permanent for the game (§0z100)."""
    grant = getattr(g, "unblockable", None)
    hook = getattr(g, "cant_be_blocked", None)          # §0z389
    always = {id(p) for p in hook()} if hook is not None else set()
    always |= {id(p) for p in AT.unblockable(g)}        # what it wears, §0z400
    if getattr(g, "kw", None) is not None:
        always |= KW.unblockable(g)             # a ninja, §0z393
    if grant is None:                  # nothing granted this game
        return always
    turn, ids = grant
    return ids | always if turn == g.turn else always


def rogues_passage(g, attackers: list, pay) -> bool:
    """Rogue's Passage: "{T}: Add {C}. {4}, {T}: Target creature can't be
    blocked this turn." (§0z107)

    A PILOT'S STEP, run after attackers are declared and before blocks. It
    fires only when it buys something: a dry run of the blocks
    (`damage_through` against the weakest board, as the planner reads it)
    must chump at least one attacker. The target is the commander when the
    commander would be blocked -- tivit's trigger and commander damage both
    need it to connect -- and otherwise the biggest attacker that would be,
    because chump blocks eat the biggest first.

    PAID FROM WHAT THE MAIN PHASE LEFT. `pay(cost) -> bool` is the engine's
    own payment; the Passage is tapped FIRST so it cannot pay for itself.
    Nothing holds mana back for it, so it fires only on turns the main phase
    did not spend down: a floor on the card, said out loud. Every table
    before §0z107 measured it as a plain colourless land."""
    if not attackers:
        return False
    passage = next((p for p in g.board if p.card.name == "Rogue's Passage"
                    and not p.tapped), None)
    if passage is None:
        return False
    through: list = []
    damage_through(g, attackers, unblocked=through)
    got = {id(p) for p in through}
    blocked = [p for p in attackers if id(p) not in got]
    if not blocked:
        return False
    cmdr = getattr(g, "commander", None)
    target = next((p for p in blocked if p.card is cmdr), None) \
        or max(blocked, key=g.power_of)
    passage.tapped = True
    if not pay({"gen": 4}):
        passage.tapped = False
        return False
    g.unblockable = (g.turn, unblockable_ids(g) | {id(target)})
    g.m["passage_activations"] += 1
    return True


def cost_aware_blocking(g) -> bool:
    """Does the pod weigh a chump block's cost? Only when it HAS one: under
    `pod_bodies` with `pod_blocker_deaths` (§0z132). `pod_block_policy=
    "always"` keeps the old rule, chump with every blocker, for measuring."""
    return (g.cfg.get("pod_blocker_deaths", True)
            and g.cfg.get("pod_block_policy", "cost") == "cost")


def chump_need(g, defender, fly, ground, free_power):
    """How much of this swing the defender must stop, or None for the old
    rule (block with everything). A COST-AWARE DEFENDER (§0z132) chumps only
    until the swing would leave it above `pod_chump_floor` life (10, A
    JUDGEMENT: a player at 40 takes a hit and keeps their creatures, a
    player facing lethal or near it throws them in front). Raw power, before
    an engine's `scale` or `bonus` and before Selenia's Curse -- what the
    defender sees on the board."""
    if not cost_aware_blocking(g):
        return None
    total = (sum(it[0] for it in fly) + sum(it[0] for it in ground)
             + free_power)
    room = max(0.0, defender.life - g.cfg.get("pod_chump_floor", 10))
    return max(0.0, total - room)


def damage_through(g, attackers: list, defender=None, unblocked=None,
                   assign=None) -> float:
    """Opponents chump-block your biggest attackers first — and CANNOT block
    your fliers with most of their board.

    Two things make this non-neutral between the cards under test. A small
    number of very large creatures loses far more to chump blocks than a wide
    board of small ones, because a 1/1 blocking a 6/6 eats six damage while a
    1/1 blocking a 2/2 eats two. And evasion sidesteps the whole mechanism:
    until 2026-09-04 there was no evasion term of any kind, so a 2/2 flier and
    a 2/2 ground creature were identical to the model.

    `flier_block_share` is the fraction of an abstract board assumed able to
    catch a flier — fliers plus reach. Rendmaw's goaded Birds are counted in
    full instead of by that share, because they demonstrably fly: the card
    says "2/2 black Bird creature token with flying".

    `defender` names whose blockers to count. The default of None keeps the
    original meaning — the weakest board at the table — which is right for a
    single undivided swing and is what every caller outside `combat_damage`
    still wants.

    `unblocked`, when a list, is filled with the attackers that got through
    -- what `commander_hit` reads (§0z65).

    `assign`, when a list, is filled with (attacker facts, blockers) for
    every block -- what `resolve_trades` kills from, under A1 (§0z198,
    `attacker_deaths`), which plans the blocks by `plan_blocks` instead of
    `chump`. Only `combat_damage` passes it; every other caller asks.
    """
    if not attackers:
        return 0.0
    # In a four-player game you send the swarm at whoever is least able to
    # stop it, so the relevant blocker count is the *weakest* opponent's board,
    # not the table's total. Some of their creatures are also tapped from
    # attacking someone else.
    if defender is None:
        # The weakest board AMONG THE LIVING (§0z133): a dead player's board
        # is empty for good, and would always be the weakest.
        pool = living(g) or g.opponents
        defender = min(pool, key=lambda o: o.creatures)
    if trades_on(g):                                           # §0z198
        return _trade_through(g, attackers, defender, unblocked, assign)
    n_block, n_fly = _blocker_counts(g, defender)
    if protected_from_creatures(g):
        n_block = n_fly = 0          # Serra's Emissary (§0z84)

    fly, ground = [], []
    # A blocker absorbs its toughness from a trampler (§0z92). The pod's
    # creatures are a count with no bodies, so their toughness is a knob:
    # `blocker_toughness`, 2, the 2/2 the goaded Birds already assume.
    tough = g.cfg.get("blocker_toughness", 2)
    # "Can't be blocked this turn" (Rogue's Passage, §0z107): never offered
    # to the chump assignment, so it always connects.
    free = unblockable_ids(g)
    free_power = 0
    for k, p in enumerate(attackers):
        if id(p) in free:
            free_power += g.power_of(p)
            continue
        power, cost = g.power_of(p), 2 if menace_of(g, p) else 1
        item = (power, cost, k,
                1 if commander_must_block(g, p, defender) else 0)
        if trample_of(g, p):
            item += (min(power, tough * cost),)
        (fly if flying_of(g, p) else ground).append(item)

    # A defender spends its flying-capable blockers on the biggest fliers, then
    # anything left over on the ground; ground-only blockers can never touch a
    # flier no matter how big it is. A MENACE attacker takes two blockers
    # (two flying-capable ones if it also flies), which `chump` prices (§0z61).
    blocked = [] if unblocked is not None else None
    need = chump_need(g, defender, fly, ground, free_power)
    stopped_fly, used_fly = chump(fly, n_fly, blocked, need)
    stopped_ground, _ = chump(ground, (n_block - n_fly) + (n_fly - used_fly),
                              blocked,
                              None if need is None else need - stopped_fly)
    if unblocked is not None:
        gone = set(blocked)
        unblocked.extend(p for k, p in enumerate(attackers) if k not in gone)
    total = (sum(it[0] for it in fly) + sum(it[0] for it in ground)
             + free_power)
    return float(total - stopped_fly - stopped_ground)


def commander_hit(g, through) -> float:
    """Combat damage your commander deals, given the attackers that got
    through a defender's blocks (CR 104.3j, §0z65).

    ITS OWN POWER, NOT SCALED. `combat_damage`'s `scale` spreads bonuses that
    belong to OTHER attackers across the swing -- Coat of Arms pumps Birds
    (engine.py), Cyberdrive Awakener animates artifacts (tivit.py) -- and
    lorehold's prowess `bonus` is a lump; none of them pumps the commander.
    So where a scale is live this is a floor, and it is exact everywhere else.

    No switch (704.6c; Stage 3.4, §0z335): every table before §0z65 had none."""
    cmdr = getattr(g, "commander", None)
    return float(sum(g.power_of(p) for p in through if p.card is cmdr))


def commander_damage_lethal(g, o) -> bool:
    """CR 104.3j: "Any player who's been dealt 21 or more combat damage by
    the same commander over the course of the game loses the game": yours
    (`cmdr_damage`), or a rival's (`rival_cmdr`, §0z341). The same rule
    pointed at you is `commander_hits_you`."""
    return (o.cmdr_damage >= 21
            or any(n >= 21 for n in o.rival_cmdr.values()))


def record_hits(g, through) -> None:
    """Report the attackers that dealt combat damage to a player, to an engine
    that asked (§0z74).

    "WHENEVER THIS DEALS COMBAT DAMAGE TO A PLAYER" needs to know WHICH
    attackers connected, and `damage_through` already knows -- it is how
    commander damage finds the commander (§0z65). An engine opts in by setting
    `g.combat_hits = []` before calling `combat_damage` and reads the list
    after; the five engines that never set it are untouched, which is why this
    is discovered with `getattr` rather than added to all six: an optional
    hook, declared on `engine.BaseGame` with its contract line.

    tivit.py's commander trigger asks too, since §0z91: it used to read
    `dmg > 0 and Tivit attacked`, which credited the trigger when Tivit was
    chump-blocked and something else got through."""
    hits = getattr(g, "combat_hits", None)
    if hits is not None:
        hits.extend(p for p in through if g.power_of(p) > 0)


def commander_must_block(g, perm, defender) -> bool:
    """A defender this commander would take to 21 blocks it FIRST (§0z67).

    Commander damage is public: a player on 16 facing a 5-power commander
    chumps it before anything else, whatever else is attacking.
    `commander_block_aware=False` is §0z65's defender, who blocks by power
    per blocker and does not know."""
    if not g.cfg.get("commander_block_aware", True) or defender is None:
        return False
    if perm.card is not getattr(g, "commander", None):
        return False
    return defender.cmdr_damage + g.power_of(perm) >= 21


def commander_target(g, attackers, alive):
    """(commander, defender) when the pilot AIMS the commander (§0z67).

    `commander_aim`:
      "off"     §0z65: the commander goes wherever its power sorts in the
                life-damage plan.
      "lethal"  if its hit takes someone to 21, it goes at them -- the one
                with the MOST life, the kill life damage is furthest from.
      "focus"   "lethal", and otherwise it keeps hitting whoever already has
                the most commander damage (the least life on a tie): a real
                pilot's habit, paid for in life damage the plan does not get.
    An aimed commander is taken OUT of the life-damage plan and added to its
    target's group, where it meets that defender's real blocks.

    ONLY WHERE IT GETS THROUGH. A candidate counts only if `damage_through`
    lets the commander past THAT defender's blocks on its own -- the same
    function the resolution calls, so the probe and the combat cannot
    disagree, and it rolls nothing. The first version skipped this and was
    measured: with `commander_block_aware` on, a defender one hit from 21
    blocks the commander first, so "lethal" aimed karlov's commander 1.1
    times a game into a chump block, took it out of the life plan, and
    killed FEWER players (§0z67).
    """
    mode = g.cfg.get("commander_aim", "lethal")
    if mode == "off":
        return None, None
    cmdr = next((p for p in attackers
                 if p.card is getattr(g, "commander", None)), None)
    if cmdr is None or g.power_of(cmdr) <= 0:
        return None, None
    pw = g.power_of(cmdr)
    lethal = [o for o in alive if o.cmdr_damage + pw >= 21
              and commander_gets_through(g, cmdr, o)]
    if lethal:
        return cmdr, max(lethal, key=lambda o: o.life)
    if mode == "focus":
        hit = [o for o in alive if o.cmdr_damage > 0
               and commander_gets_through(g, cmdr, o)]
        if hit:
            return cmdr, max(hit, key=lambda o: (o.cmdr_damage, -o.life))
    return None, None


def commander_gets_through(g, cmdr, defender) -> bool:
    """Would the commander, attacking this defender alone, be unblocked?"""
    through = []
    damage_through(g, [cmdr], defender=defender, unblocked=through)
    return cmdr in through



# ---------------------------------------------------------------------------
# Life totals and the four-player race
# ---------------------------------------------------------------------------

def init_life(g):
    g.your_life = float(g.cfg.get("starting_life", 40))
    g.result = None            # "win" | "loss" | None (game still running)


def living(g):
    return [o for o in g.opponents if o.alive and o.life > 0]


def pod_creatures(g) -> int:
    """The pod's creatures as a whole number: what a "for each creature
    on the battlefield" reads of the opponents (Blasphemous Act, lorehold's
    and the Saga engine's, §0z153). They were a flat 3 before."""
    return int(sum(o.creatures for o in living(g)) + 1e-9)


def life_loss(o, n: float) -> float:
    """How much life opponent `o` actually loses when an effect says `n`.

    ONE FUNCTION, for §0z30's reason: a replacement on life loss has to be
    said at EVERY site where an opponent's life goes down -- combat, "each
    opponent loses", focused drain, the goaded Birds, and the engines' own
    local drains -- or it is a doubler with holes in it (§0z4's shape, which
    a mana doubler had to learn in `available_mana` AND `spend`). Damage to a
    player IS life loss (CR 120.3a), so the curse doubles combat too.

    Selenia's Curse (§0z74) is the only replacement today. `o.cursed` is set
    only by `curse_opponent`, so every deck without Selenia reads `n` back
    unchanged and its numbers cannot move.
    """
    if o.shield == "life":
        return 0.0            # "your life total can't change" (§0z363)
    return 2.0 * n if o.cursed else n


def lost_life(g, losses) -> None:
    """"WHENEVER AN OPPONENT LOSES LIFE" -- the optional protocol hook
    `g.on_opponent_lost_life(o, loss)`, once per opponent per event (§0z90).

    Called by every site that lowers an opponent's life, AFTER the whole
    event has landed and eliminations are checked: the triggers go on the
    stack once the damage is dealt, one per player who lost life, and a
    player who just died still lost it. `losses` is [(opponent, loss)] with
    the loss as `life_loss` returned it -- the full amount, not the part that
    mattered, because Exquisite Blood gains "that much life".

    Only karlov defines the hook (Exquisite Blood, Bloodthirsty Conqueror), so
    every other engine returns here without reading anything.
    """
    hook = getattr(g, "on_opponent_lost_life", None)
    if hook is None:
        return
    for o, loss in losses:
        if loss > 0 and g.result is None:
            hook(o, loss)


def curse_opponent(g) -> bool:
    """SELENIA'S CURSE enters attached to target opponent (§0z74).

    "When Selenia dies, create a LEGENDARY black Aura Curse enchantment token
    named Selenia's Curse attached to target opponent." Two rules decide the
    whole policy, and neither is a guess:

      * LEGENDARY (704.5j): a second curse while you control the first means
        keeping one. Kept: the one already on a living player, so a second
        death while a curse is live makes nothing new. `curses_made` counts
        what the rule let through.
      * An Aura attached to a player who has LEFT THE GAME goes to the
        graveyard (704.5m / 800.4a), so a cursed player's elimination frees the
        slot -- read here as "no LIVING opponent is cursed".

    TARGET: the living opponent with the MOST life. The curse doubles every
    point that player loses for the rest of the game, so it is worth most on
    the player furthest from dying; the one closest to dying is killed by
    focused damage whether or not they are cursed. A pilot's choice, said out
    loud -- `selenia_curse_target="low"` is the other reading.
    """
    alive = living(g)
    if not alive or any(o.cursed for o in alive):
        return False
    if g.cfg.get("selenia_curse_target", "high") == "low":
        victim = min(alive, key=lambda o: o.life)
    else:
        victim = max(alive, key=lambda o: o.life)
    victim.cursed = True
    g.m["curses_made"] += 1
    return True


def pod_size(g) -> int:
    """How many opponents an 'each opponent loses N' POD TOTAL was quoted for.

    `deal_pod_damage(amount, each=True)` takes a pod total and divides it to get
    the per-opponent figure. It used to divide by the number of opponents still
    LIVING, and every caller writes its total for a full pod -- `9.0` with the
    comment "each of 3 opponents loses 3", `6.0` for Guttersnipe's 2 apiece. So
    the divisor shrank as the pod did while the numerator did not, and an
    effect that reads "each opponent loses 1" dealt 1.5 apiece with two players
    left and 3 with one:

        The Meathook Massacre, one creature dying
          3 opponents alive -> each lost 1.0     correct
          2 opponents alive -> each lost 1.5     oracle text says 1.0
          1 opponent  alive -> each lost 3.0     oracle text says 1.0

    The bias runs one way and it runs in the endgame, which is exactly where
    drain converts into a win. It hit Meathook and Cauldron of Essence
    (`engine.on_creature_death`), Baba Lysaga, Guttersnipe, Longshot and
    Tyrant's Choice.

    `tivit.py` was already right and got there differently -- its two call
    sites multiplied by `len(living(g))` before calling, which cancelled the
    divisor. That is the §0u drift shape again: the same rule, six copies of
    the function, and two call sites quietly compensating for what the other
    four did not. Those two now pass a full-pod total like everybody else.

    DERIVED, not the literal 3: `g.opponents` never shrinks -- elimination sets
    `alive`, it does not remove the opponent -- so this is the pod as built and
    stays correct if `pod_brackets` is ever given a different length.

    """
    return max(1, len(g.opponents))


def damage_each(g, n) -> float:
    """'Each opponent loses N' effects.

    RETURNS THE DAMAGE THAT COULD HAVE MATTERED, not the damage dealt: a drain
    for 50 into a player on 3 life is worth 3, and the other 47 is meaningless.
    Every caller records the return value in `m["damage"]` rather than the
    number it asked for, which is what makes the damage metric bounded. See
    `combat_damage` for the measurement that forced this.
    """
    if n <= 0:
        return 0.0
    dealt = 0.0
    losses = []
    for o in living(g):
        loss = life_loss(o, n)
        dealt += min(loss, max(0.0, o.life))
        o.life -= loss
        losses.append((o, loss))
    _check_eliminations(g)
    lost_life(g, losses)                  # §0z90
    return dealt


def damage_single(g, n, target=None) -> float:
    """Focused damage - combat, or a single-target burn spell. Goes at the
    opponent closest to dying, which is what a real pilot does.

    `target`: a caller that has already chosen (a spell with two targets that
    must differ -- lorehold's Explosive Welcome) names the opponent; a dead
    one takes nothing. None is the closest-to-dying pick.

    Returns the damage that could have mattered — see `damage_each`.
    """
    if n <= 0:
        return 0.0
    alive = living(g)
    if not alive:
        return 0.0
    if target is not None and target not in alive:
        return 0.0
    if target is None:
        target = min(alive, key=lambda o: o.life)
    loss = life_loss(target, n)
    dealt = min(loss, max(0.0, target.life))
    target.life -= loss
    _check_eliminations(g)
    lost_life(g, [(target, loss)])        # §0z90
    return dealt


def loses_the_game(g, o) -> bool:
    """An effect says opponent `o` loses the game (104.3e; Angel of Destiny,
    §0z388): no damage and no life lost, so nothing that reads either sees
    it. Leaves as any eliminated player does. False if it was already out."""
    if not o.alive:
        return False
    o.life = 0.0
    _check_eliminations(g)
    return True


def left_the_game(g, o) -> None:
    """800.4a, once no combat is counting bodies (`at_once`)."""
    if getattr(g, "deaths_waiting", None) is not None:
        g.deaths_waiting.append((TH.left_the_game, (g, o)))
    else:
        TH.left_the_game(g, o)


def _check_eliminations(g):
    for o in g.opponents:
        if o.alive and o.life <= 0:
            o.alive = False
            left_the_game(g, o)
            o.creatures = 0.0
        elif o.alive and o.poison >= PO.LETHAL:         # 704.5c
            o.alive = False
            left_the_game(g, o)
            o.creatures = 0.0
            g.m["rivals_dead_of_poison"] += 1
        elif o.alive and commander_damage_lethal(g, o):
            # 104.3j. Counted only where life alone would NOT have killed
            # them, so the counter is the rule's own contribution. §0z65.
            o.alive = False
            left_the_game(g, o)
            o.creatures = 0.0
            g.m["commander_damage_kills" if o.cmdr_damage >= 21
                else "rival_commander_kills"] += 1
    if not living(g) and g.result is None:
        g.result = "win"


def plan_blockers(g, opp) -> int:
    """How many of `opp`'s creatures the split plan insures against
    (`_attack_groups`'s `b`), by `split_blockers` (§0z205):

      "formula"   THE DEFAULT, the rule before §0z205: `_blocker_counts`,
                  `block_share` of every creature, tapped or not, halved for
                  Ohran Frostfang. Under A2 it plans against bodies that
                  attacked and are tapped -- and it measured BEST.
      "untapped"  under A1, `available_blockers`' count -- under A2 every
                  untapped body and Bird -- and Serra's Emissary's 0, as the
                  resolution reads. The coherent read, and the worst case:
                  the pod's evaluated blocks decline most of those blocks,
                  so it over-insures; -0.0020 at T20 (§0z205).
      "share"     under A1, `block_share` of that untapped count.

    Off A1 every mode is the formula's count."""
    mode = g.cfg.get("split_blockers", "formula")
    if mode != "formula" and trades_on(g):
        if protected_from_creatures(g):
            return 0
        n = available_blockers(g, opp)[1]
        if mode == "share":
            n = int(n * g.cfg.get("block_share", 0.60))
        return n
    return _blocker_counts(g, opp)[0]


def _attack_groups(g, attackers, scale=1.0, bonus=0.0):
    """`combat_damage`'s assignment plan, split out (§0z198) so the pilot's
    preview (`safe_attackers`) reads the split the combat will make: the
    groups [[defender, its attackers], ...] and the aimed commander, or
    (None, None) with nobody alive. Reads; writes nothing."""
    alive = sorted(living(g), key=lambda o: o.life)
    if not alive:
        return None, None
    alive = TR.open_to(alive)                   # §0z363: The One Ring
    if not alive:
        return None, None
    alive = PP.open_defenders(alive)            # §0z344: past a Propaganda

    # An AIMED commander (§0z67) is planned separately: out of the life-damage
    # plan here, into its target's group below.
    cmdr, aim = commander_target(g, attackers, alive)

    # Ascending power, with prefix sums, so the test above is O(log n).
    # `scale` multiplies each attacker here rather than the total afterwards,
    # so the plan is drawn on the same numbers the resolution will produce.
    pool = sorted((p for p in attackers if p is not cmdr), key=g.power_of)
    pre = [0.0]
    for p in pool:
        pre.append(pre[-1] + g.power_of(p) * scale)
    n = len(pool)

    plan, i = [], 0
    for slot, opp in enumerate(alive):
        if i >= n:
            break
        b = plan_blockers(g, opp)
        # The flat `bonus` lands on the first group, so that group needs that
        # much less out of the attackers themselves.
        need = opp.life - (bonus if slot == 0 else 0.0)
        if need <= 0:
            plan.append([opp, i, i])       # the lump alone is lethal
            continue
        # smallest j with pre[j] - pre[i] >= need; j is the index one PAST the
        # last attacker that has to connect, so m - 1 = j - i and k = m + b.
        j = bisect.bisect_left(pre, pre[i] + need, i, n + 1)
        k = (j - i) + 1 + b
        if j > n or i + k > n:
            # Cannot secure this one. Chip them with everything left, which is
            # where the old undivided swing went anyway.
            plan.append([opp, i, n])
            i = n
            break
        plan.append([opp, i, i + k])
        i += k
    # Every living opponent is covered and there is board left over: dealt
    # round the groups (`spread_surplus`, §0z389), so a blocker flashed in or
    # one more death saves nobody. It was all piled on the last: 5,488 Insects
    # at one player and 14 at the one who lived.
    over = pool[i:] if plan else []
    if over and not g.cfg.get("spread_surplus", True):
        plan[-1][2], over = n, []
    groups = [[opp, pool[lo:hi] + over[k::len(plan)]]
              for k, (opp, lo, hi) in enumerate(plan)]
    send = getattr(g, "aim_attackers", None)
    if send is not None:                        # §0z388: an engine's own aim
        groups = send(groups, alive)
    if cmdr is not None:
        mine = next((grp for grp in groups if grp[0] is aim), None)
        if mine is None:
            groups.append([aim, [cmdr]])
        else:
            mine[1] = mine[1] + [cmdr]
    return groups, cmdr


@at_once
def combat_damage(g, attackers: list, scale: float = 1.0,
                  bonus: float = 0.0) -> float:
    """One attack declared at the WHOLE POD, split across defenders.

    RETURNS THE DAMAGE THAT COULD HAVE MATTERED — the sum over defenders of
    min(dealt, that defender's life) — because damage past lethal is
    meaningless and, in a deck that can go arbitrarily wide, it is nearly all
    of the number. Measured on azusa before this: mean raw damage 4,379 against
    a MEDIAN of 67, ten games in three thousand carrying 69% of the total, and
    98.5% of the mean sitting past the pod's 120 combined life. That is not a
    heavy tail on a usable metric, it is a different quantity wearing its name.

    `scale` and `bonus` carry the two shapes the engines' own combat steps add
    on top of raw power, so that each keeps its existing arithmetic:
      scale   a multiplier on damage that got through (engine.py's Coat of Arms
              term, tivit.py's Cyberdrive burst) -- applied per attacker, so
              the assignment plan sees the same numbers the resolution does.
      bonus   a flat lump added to the swing (lorehold.py's prowess). It is not
              per-attacker, so it is credited to the FIRST group only -- the
              player closest to dying, where the old undivided swing put it.

    THE BUG THIS EXISTS TO FIX (2026-09-08). Every engine's combat did
    `damage_single(g, damage_through(g, attackers))`, which sends the entire
    swing at one player. Measured on azusa: 491 swings of 120+ damage — the
    pod's whole combined life total — and every single one killed EXACTLY ONE
    opponent while a mean of 1.82 were still alive. The largest single hit was
    933,017 damage and killed one player. A board that deals 933,017 was worth
    precisely as much as a board that deals 41, so the deck's entire payoff
    (go arbitrarily wide) was capped at one kill a turn when you need three.

    Two things were incoherent about the old path even for one defender:
    `damage_through` counted the WEAKEST opponent's blockers while
    `damage_single` applied the result to the LOWEST-LIFE opponent's life, and
    those are not usually the same player. Here each chunk is blocked by the
    player it is actually assigned to.

    THE ASSIGNMENT RULE IS A PILOT'S, NOT AN OPTIMISER'S. A real pilot does not
    assign exactly lethal — they assign extra, so that if the defender removes
    the biggest attacker in the assignment the swing still kills. So a defender
    is only taken on when the assignment is lethal WITHOUT its largest
    unblocked attacker. That is deliberately conservative: it kills fewer
    players per turn than a perfect-information split would, which is the
    point. Nothing here reads whether the opponent actually holds removal.

    WHY THE RULE IS EXACT RATHER THAN A SEARCH. Assign the k SMALLEST
    attackers: blockers eat the b biggest of them (`damage_through` chump-blocks
    from the top), so the m = k - b smallest get through. "Lethal without the
    largest of those" is

        (sum of the m that get through) - (the largest of them) >= life

    and a sum minus its own largest term IS the prefix one shorter, so the
    whole condition collapses to `prefix_sum(m-1) >= life` — one binary search
    over a prefix-sum array. That matters: azusa boards reach thousands of
    creatures and an O(n^2) incremental scan would dominate the runtime.

    Smallest-first is also the right play, not merely the cheap one: chump
    blocks eat your biggest attackers, so feeding a 5,000-power Craterhoofed
    creature to a 1/1 block wastes it. Small bodies secure a kill for the least
    power spent, leaving more for the next player.

    COMMANDER DAMAGE (CR 104.3j, §0z65) rides on the same blocks: each
    group's `damage_through` reports which attackers got through, and the
    commander's power among them is added to that defender's `cmdr_damage`;
    21 eliminates them in `_check_eliminations`. The ASSIGNMENT plan does not
    aim the commander at anyone -- it is a floor on what the rule is worth,
    because a pilot one hit from 21 would send the commander at that player.

    APPROXIMATION, SAID OUT LOUD: the closed form above ignores the fly/ground
    split, and MENACE (a menace attacker takes two blockers, §0z61), so the
    plan can misjudge a defender who blocks fliers and ground separately. It is EXACT for an all-ground or all-flying attack (azusa is
    all-ground, so it is exact there) and a slight misjudgement otherwise —
    which resolves as a defender surviving at 1 life, a pilot's error rather
    than a rules error. Resolution always uses the real `damage_through`.
    Under A1 (§0z198, `attacker_deaths`) the defender's blocks are
    `plan_blocks`'s, not chumps from the top, so the plan is the same kind of
    approximation of them, and the resolution is again exact.

    `m["combat_kills"]` IS NOT `out["opponents_killed"]`, AND IT USED TO SHARE
    ITS NAME (renamed 2026-09-11). Two different quantities:

        m["combat_kills"]        opponents YOUR ATTACK killed — counted here
        out["opponents_killed"]  opponents not alive AT ALL, from any cause,
                                 a rival's attack or combo included

    Both were written to `m["opponents_killed"]`, and every engine's
    `simulate()` overwrites that key with the second meaning on the way out —
    so the counter written here was dead weight, and the metric reported in
    `experiment.METRICS` has always been the any-cause one.
    """
    record_dealt(g, attackers)            # what lifelink reads (§0z309)
    g.attacked, g.combat_losses = [], []  # §0z388, filled below
    if not attackers:
        return 0.0

    groups, cmdr = _attack_groups(g, attackers, scale, bonus)
    if groups is None:
        g.combat_dealt = {}               # nobody alive to deal damage to
        return 0.0
    if any(PP.tax_of(opp) for opp, _group in groups):
        groups = PP.pay_attack_tax(g, groups)                    # §0z344
    at_walker = {}        # id(opp) -> (its planeswalker, ids sent at it)
    for opp, group in groups:
        aim = PP.walker_attack(g, opp, group, scale, cmdr)       # §0z352
        if aim is not None:
            at_walker[id(opp)] = aim
        if group:
            flash_in(g, opp, ambush=True)   # §0z343: attackers are declared

    # WHO ATTACKED WHICH PLAYER, and what each lost to whom (§0z388): the
    # facts "each player this creature attacked this turn" and "deals combat
    # damage to a player" read. An attacker sent at a planeswalker attacked no
    # player.
    g.attacked = [(opp, [p for p in group if id(opp) not in at_walker
                         or id(p) not in at_walker[id(opp)][1]])
                  for opp, group in groups]
    # `combat_losses` takes (opp, the life it lost, who connected).
    before_alive = len(living(g))
    effective, raw = 0.0, 0.0
    losses = []
    chumped = []          # (defender, the attackers it blocked), §0z132
    trades = trades_on(g)
    assigned = []         # (defender, its blocks), A1 (§0z198)
    for slot, (opp, group) in enumerate(groups):
        through = []
        blocks = [] if trades else None
        dealt = damage_through(g, group, defender=opp,
                               unblocked=through, assign=blocks) * scale
        if TR.last_stand(g, opp, life_loss(opp, dealt)):          # §0z363
            for p in group:
                g.combat_dealt[id(p)] = (p, 0, False)
            continue
        if trades:
            assigned.append((opp, blocks))
            pod_gain_life(g, opp, _blocker_link(     # §0z341, with 510.2
                [a for a, _b in blocks], {a.k: blks for a, blks in blocks}))
            for a, blks in blocks:
                if _blockers_first(a, blks):
                    # Killed by first-strike blockers before its own
                    # damage step (510.4): it dealt nothing (§0z309).
                    g.combat_dealt[id(a.perm)] = (a.perm, 0, False)
                elif a.ds and _hits(a, blks) == 1:
                    p, n, link = g.combat_dealt[id(a.perm)]
                    g.combat_dealt[id(a.perm)] = (p, n / 2, link)
        # 104.3j: the commander's unblocked power, from the same blocks
        # (§0z65). Before the `dealt <= 0` skip, though a commander that got
        # through has dealt something.
        got = {id(p) for p in through}
        if id(opp) in at_walker:
            walker, sent = at_walker[id(opp)]
            dealt -= PP.walker_hit(g, opp, walker, group, sent, blocks,
                                   got) * scale
            through = [p for p in through if id(p) not in sent]
        opp.cmdr_damage += commander_hit(g, through)
        chumped.append((opp, [p for p in group if id(p) not in got]))
        if slot == 0:
            dealt += bonus
        if dealt <= 0:
            continue
        record_hits(g, through)
        if g.kw is not None:                    # infect, toxic (§0z393)
            dealt = KW.poison(g, opp, through, dealt, scale)
        # Selenia's Curse (§0z74): combat damage is life loss, so it doubles
        # here too. `life_loss` is the identity for an uncursed player.
        dealt = life_loss(opp, dealt)
        # THE RETURNED NUMBER IS THE BOUNDED ONE. Damage past a player's life
        # total is meaningless, and in this deck it is nearly the whole figure,
        # so `m["damage"]` is fed from here rather than from `raw`.
        effective += min(dealt, max(0.0, opp.life))
        raw += dealt
        opp.life -= dealt
        losses.append((opp, dealt))
        g.combat_losses.append((opp, dealt, through))
    # Combat damage is simultaneous: everything lands, then deaths are checked.
    _check_eliminations(g)
    lost_life(g, losses)                  # §0z90
    # The blockers died in the same damage step; their death triggers resolve
    # with the rest, after it -- and a defender the swing killed has no board
    # left to die (a dead player's creatures are gone, not killed).
    if trades:
        # A1 (§0z198): the blockers your attackers kill and the attackers
        # theirs kill, from the same blocks the damage read. A defender the
        # swing killed has no board left to die (a dead player's creatures are
        # gone, not killed), and its blocks killed nothing of yours: it was dead first only in
        # the bookkeeping, so its blockers' damage still landed -- 510.2,
        # all combat damage at once. Both sides resolve.
        for opp, blocks in assigned:
            resolve_trades(g, opp, blocks)
    else:
        for opp, blocked in chumped:
            pod_blocker_deaths(g, opp, blocked)
    _check_eliminations(g)
    g.m["raw_damage"] += raw
    g.m["combat_kills"] += before_alive - len(living(g))
    g.m["attack_targets"] += len(groups)
    if cmdr is not None:
        g.m["commander_aimed"] += 1
    return effective


def record_dealt(g, attackers) -> None:
    """`g.combat_dealt`: {id(attacker): (attacker, the combat damage it
    deals, whether it has lifelink)}, read as the damage is dealt -- its
    power then (never below 0), twice for a double striker (702.4), and
    `lifelink_of` then, so a grant that dies in the same combat (Lyra
    Dawnbringer's) still counts; `combat_damage` zeroes one that
    first-striking blockers kill before it deals any (510.4). A blocked
    attacker deals its damage to its blockers, so it counts in full. What
    `combat_lifelink` gains (§0z309)."""
    g.combat_dealt = {
        id(p): (p, max(0, g.power_of(p)) * (2 if double_strike_of(g, p)
                                            else 1), lifelink_of(g, p))
        for p in attackers}


def combat_lifelink(g, attackers, has=None, gain=None) -> float:
    """LIFELINK IN COMBAT, ONE RULE FOR EVERY ENGINE (§0z309): each attacker
    with lifelink gains you the combat damage it DEALT (702.15b), from
    `g.combat_dealt` (`record_dealt`), so an attacker that died in the same
    damage step still gains -- combat damage is simultaneous (510.2) -- and
    one that dealt none gains none. One lifegain event per source, the
    amounts read before the first gain (Archangel of Thune's counters cannot
    feed a later one). Call it after `combat_damage`, on the same attackers.

    `has(perm)`: does it have lifelink in THIS combat -- the engine's own
    rule, one-combat grants included (karlov's Wind Crystal and Heliod);
    default `lifelink_of`, the pilot's read (an engine's `g.lifelink_of`
    hook, else the card or Whip of Erebos), as `record_dealt` read it when
    the damage was dealt. `gain(n)`: the engine's lifegain
    event; default `g.gain_life`, else a plain gain counted as `lifelinked`.
    Returns the life gained before replacement effects.

    Until §0z309 each of five engines did this itself, five ways: the
    shared engine before the damage, the rest after it, reading power after
    the combat's deaths, and saga and trostani only for attackers still on
    the battlefield -- so a lifelinker that traded gained nothing there."""
    dealt = getattr(g, "combat_dealt", {})
    if has is None:
        def has(p):
            got = dealt.get(id(p))
            return got is not None and got[0] is p and got[2]
    if gain is None:
        gain = getattr(g, "gain_life", None)
        if gain is None:
            def gain(n):
                g.your_life += n
                g.m["lifelinked"] += n
    events = []
    for p in attackers:
        if has(p):
            got = dealt.get(id(p))
            if got is not None and got[0] is p and got[1] > 0:
                events.append(got[1])
    for n in events:
        gain(n)
    return float(sum(events))


def your_creatures(g) -> int:
    """How many creatures you control RIGHT NOW, for the blocker count.

    Most of the time that is just the creature cards on your battlefield. The
    exception is an engine where something else is temporarily a creature —
    `azusa` animates its lands, and a board of twenty 2/2 lands is twenty
    blockers whether or not the cards say "Creature" on them. An engine
    declares that by defining `counts_as_creature`; the five that do not get the
    identical count they always got, which is why this is discovered with
    `hasattr` rather than added to every engine (the same way
    `on_creature_death` is discovered by `destroy`).
    """
    ask = getattr(g, "counts_as_creature", None)
    if ask is None:
        mine = [p for p in g.board if is_creature_now(g, p)]
    else:
        mine = [p for p in g.board if ask(p)]
    # ONLY AN UNTAPPED CREATURE BLOCKS (509.1a), and yours untap only in YOUR
    # untap step (502.3), so an attacker that tapped (508.1f) is no blocker
    # through the whole pod's round (§0z184 finding 1, §0z186).
    up = sum(1 for p in mine if not p.tapped)
    if up < len(mine):
        g.m["tapped_not_blocking"] += len(mine) - up
    return up


def vigilant(g, perm) -> bool:
    """Does this permanent have vigilance right now (702.20b)? The generated
    `_evasion.VIGILANCE` (Scryfall's keywords, never by hand), a token made
    with it (`Card.vigilance`), Voice of the Blessed's "as long as this
    creature has four or more +1/+1 counters on it, it has flying and
    vigilance" (as `flying_of` reads it), or an engine's until-end-of-turn
    grant (`g.grants_vigilance(perm)`: azusa's Glacier Godmaw)."""
    from edhmc.decks._evasion import VIGILANCE
    c = perm.card
    if c.name in VIGILANCE or getattr(c, "vigilance", False) \
            or KW.granted(g, perm, "vigilance"):
        return True
    if c.name == "Voice of the Blessed":
        return perm.counters >= 4
    grant = getattr(g, "grants_vigilance", None)
    return bool(grant is not None and grant(perm))


def taps_to_attack(g, perm) -> bool:
    """Does declaring this attacker tap it (508.1f)? Yes, unless it has
    vigilance. Every engine's attack taps through this. Your blockers on the
    pod's turns are your UNTAPPED creatures (509.1a, §0z186; no switch since
    Stage 3.4, §0z335: the old engine let a tapped creature block)."""
    if vigilant(g, perm):
        g.m["vigilant_attacks"] += 1
        return False
    return True



def preview_trades(g, attackers):
    """THE PILOT'S READ OF THE BLOCKS (§0z198): the split `combat_damage`
    would make (`_attack_groups`, at scale 1 -- the engines' Coat of Arms
    and prowess terms are not in it, a pilot's approximation), each
    defender's evaluated blocks, and from them (ids of attackers that would
    die at a loss, opponents the swing would kill).
    Writes nothing: a board the pilot can see, read the way the pod reads
    it -- the pod's choices are a function of the board, so this is not an
    oracle on anything hidden."""
    groups, _cmdr = _attack_groups(g, attackers)
    if groups is None:
        return set(), 0
    wasted, kills = set(), 0
    for opp, group in groups:
        blocks = []
        dealt = _trade_through(g, group, opp, None, blocks, count=False)
        if dealt >= opp.life:
            kills += 1
        for a, blks in blocks:
            if not _kills(a, blks):
                continue
            # It dies. Worth it only if it takes a blocker worth at least
            # itself with it, read in the defender's own units (`mv`
            # against `threat_of`): a trade the defender chose is, by its
            # own rule, one it wins on value.
            killed = {id(r) for r in _blockers_killed(a, blks)}
            worth = max((b.value for b in blks if id(b.ref) in killed),
                        default=-1.0)
            if worth + life_worth(g, a) < a.value:
                wasted.add(id(a.perm))
    return wasted, kills


def lifelink_of(g, perm) -> bool:
    """Does this attacker of yours have lifelink as your combat will read
    it? The engine's own `g.lifelink_of(perm)` where it has one (shilgengar:
    the card, the Vault, Pearl Collector; karlov: `has_lifelink`, the card,
    Pearl Collector and the team grants), else the card or Whip of Erebos.
    One-combat grants paid after the hold-back (karlov's Wind Crystal and
    Heliod) are not seen: the pilot decides first (§0z201)."""
    hook = getattr(g, "lifelink_of", None)
    if KW.granted(g, perm, "lifelink"):
        return True
    if hook is not None:
        return bool(hook(perm))
    return bool(perm.card.lifelink
                or g.has("Whip of Erebos"))


def life_worth(g, a) -> float:
    """THE LIFE A DOOMED LIFELINKER STILL GAINS, in the pilot's value units
    (§0z201, `pilot_life_value`, threat per life point): its damage is
    dealt to its blockers and gains that much life (702.15b) even as it
    dies, so the pilot's trade test counts it. 0 -- the default until the
    sweep -- is the pilot of §0z198, which counted only the blockers."""
    v = g.cfg.get("pilot_life_value", 0.0)
    if v <= 0 or not lifelink_of(g, a.perm):
        return 0.0
    return v * a.power * (2 if a.ds else 1)


def safe_attackers(g, attackers) -> list:
    """THE PILOT'S RULE UNDER A1 (§0z198, `attack_safety`, on under the
    switch): keep home an attacker the pod would kill at a loss -- one that
    dies taking no blocker worth as much as itself (`preview_trades`) --
    unless sending it buys an elimination the attack without it does not
    make. Up to three passes,
    because a defender that loses a target spends its blockers elsewhere.
    The owner's rule (2026-11-13): the pilot is upgraded with the pod, or
    the tables measure the pilot's errors (§0z184). Counted:
    `attack_kept_safe` creatures, `attack_safety_turns` turns."""
    if (not trades_on(g) or not g.cfg.get("attack_safety", True)  # §0z198
            or not attackers or not g.cfg.get("opponents", True)):
        return attackers
    send = list(attackers)
    kept = 0
    with same_attack_facts():
        for _ in range(3):
            wasted, kills = preview_trades(g, send)
            if not wasted:
                break
            cand = [p for p in send if id(p) not in wasted]
            if preview_trades(g, cand)[1] < kills:
                break                     # the doomed buy a kill: send them
            kept += len(send) - len(cand)
            send = cand
    if kept:
        g.m["attack_kept_safe"] += kept
        g.m["attack_safety_turns"] += 1
    return send


HOLD_BACK_ONE_BY_ONE = 64     # above it, the least number home is halved for


def hold_back(g, attackers) -> list:
    """THE PILOT'S HOLD-BACK (§0z186, `hold_back`): the attackers to SEND.

    Since a tapped creature does not block (509.1a, §0z186), attacking
    with everything has a price: every creature that taps is one fewer
    blocker in `combat_share` through the pod's whole round. The rule, a
    pilot's and not an optimiser's (§0v's shape):

      "lethal" (the default)  if the pod's next round (`predicted_chip`, read
          with these attackers tapped) would take you to `hold_back_pad` (10)
          life or below, keep the WEAKEST non-vigilant attackers home, one at a
          time, until it would not -- and if no number kept home saves you,
          attack with everything. Never from a swing whose damage through
          (`damage_through`) covers every living opponent's life.
      "none"  attack with everything: the old pilot.

    THE PAD IS 10 (§0z191, ADOPTED BY THE OWNER 2026-11-09): swept on six
    decks and re-measured on fresh seeds, +0.0010 at T20 and -0.0005 at T10
    against 0, the lethal-only pilot §0z186 adopted; `hold_back_pad=0`
    restores it.

    Off the rule, or with the pod off, it is "none". A creature kept home is
    counted (`held_back`, `hold_back_turns`). Every count the prediction
    writes is put back, so asking changes nothing."""
    # DEFENDER (702.3b), once for every engine (§0z393).
    attackers = [p for p in attackers
                 if p.card.name not in _evasion.DEFENDER]
    attackers = PP.affordable(g, attackers)                      # §0z344
    if turned_away(g):                       # yours attack too, if able
        return attackers
    attackers = safe_attackers(g, attackers)                     # §0z198
    mode = g.cfg.get("hold_back", "lethal")
    mode = {True: "lethal", False: "none"}.get(mode, mode)   # run_knob_ab
    if (mode == "none" or not attackers
            or not g.cfg.get("opponents", True) or g.result is not None):
        return attackers
    living_life = sum(o.life for o in living(g))
    if living_life <= 0 or damage_through(g, attackers) >= living_life:
        return attackers
    pad = g.cfg.get("hold_back_pad", 10.0)                       # §0z191
    life = g.your_life

    def crack(send):
        snap = dict(g.m)
        saved = [(p, p.tapped) for p in send]
        for p in send:
            if not vigilant(g, p):
                p.tapped = True
        try:
            return predicted_chip(g)
        finally:
            for p, t in saved:
                p.tapped = t
            g.m.clear()
            g.m.update(snap)

    if life - crack(attackers) > pad:
        return attackers
    least_first = sorted((q for q in attackers if not vigilant(g, q)),
                         key=g.power_of)

    def send(n):
        home = {id(p) for p in least_first[:n]}        # all held, right here
        return [q for q in attackers if id(q) not in home]

    def enough(n):
        return life - crack(send(n)) > pad
    most = len(least_first)
    if most <= HOLD_BACK_ONE_BY_ONE:
        n = next((n for n in range(1, most + 1) if enough(n)), None)
    elif not enough(most):
        n = None
    else:              # a board of thousands: halve it (§0z364)
        low, n = 0, most
        while n - low > 1:
            mid = (low + n) // 2
            low, n = (low, mid) if enough(mid) else (mid, n)
    if n is None:
        return attackers
    g.m["held_back"] += n
    g.m["hold_back_turns"] += 1
    return send(n)


def open_blockers(o) -> float:
    """Opponent `o`'s creatures that can block now: the untapped (509.1a), as
    `your_creatures` counts yours (§0z186). Yours alone were counted so until
    §0z383. Its goaded Birds attack every turn, so they are tapped."""
    return max(0.0, o.creatures - sum(1 for t in o.body_tapped if t))


def attack_shares(g, others) -> list:
    """How the attack of an opponent is spread: [your share, one for each of
    `others`], adding to 1 (§0z383). Two reasons to swing at a player:

      OPEN      1 / (1 + the creatures it has untapped): a wide board deters.
      WINNING   its share of the threat on the table, `board_threat` against
                `rival_threat`, a win the table has seen included (`your_share`).

    `attack_threat_weight` is how much of the choice is the second. 0.6, THE
    OWNER'S (2026-12-25): "my pod is fairly aggressive towards the winner".
    0 is the pod before §0z383, which never looked at who was ahead; 1 is
    threat alone, which §0v refused for a blocker being no deterrent then."""
    w = g.cfg.get("attack_threat_weight", 0.6)
    opened = [1.0 / (1.0 + your_creatures(g))] \
        + [1.0 / (1.0 + open_blockers(o)) for o in others]
    total = sum(opened)
    opened = [x / total for x in opened]
    if not w:
        return opened
    rivals = [rival_threat(g, o) for o in others]
    theirs = sum(rivals)
    if board_threat(g) + theirs <= 0:
        return opened                            # nobody is ahead
    you = your_share(g, None, others)
    ahead = [you] + [(1.0 - you) * (t / theirs if theirs else 1 / len(others))
                     for t in rivals]
    return [(1.0 - w) * a + w * b for a, b in zip(opened, ahead)]


def combat_share(g, opp, others) -> float:
    """P(this opponent's ATTACK comes at you): `attack_shares`' first."""
    return attack_shares(g, others)[0]


def pod_phase(g, before_act=None):
    """`_pod_phase` with A6's second edge (§0z221): the board your next turn
    starts from is remembered after it, so a held answer can tell a permanent
    that entered this turn. The first edge, the answers cast in your end
    step, is in your end step since §0z340 (`BaseGame.play_your_turn`)."""
    g.in_pod_phase = True                   # §0z323, `return_to_dust_two`
    try:
        _pod_phase(g, before_act)
        state_based(g)                      # the round's last end step's
        life_check(g)
    finally:
        g.in_pod_phase = False
    g.held_seen = {id(p): p for p in g.board}   # held, so no id is reused


def _pod_phase(g, before_act=None):
    """The opponents' part of a turn, ONCE, for all six engines (§0z30).

    Each opponent's turn whole, in seat order (`_pod_seat_round`).

    `before_act` is an engine's own model of what the opponents do on their
    turns (creatures entering, spells cast -- the events its taxes and drains
    read). It runs once a round, in the first acting seat's main phase.

    The `watch` accounting -- was the card under test removed this round --
    is the same in every engine and lives here for that reason.
    """
    g.pod_round_of = g.turn            # the pod's round is open, §0z134
    _pod_seat_round(g, before_act)


def before_your_first_turn(g) -> None:
    """103.1, 103.8: the starting player is chosen at random and turns go in
    order from there, so the opponents seated before you each take a turn
    before your first (§0z362).

    THE ROUND IS STILL "YOU, THEN THE SEATS IN ORDER": from seat s you follow
    the last s of them, whose first turns are the pod's round 0, so they are
    one turn ahead (`Opponent.ahead`) of the round (`pod_turn`)."""
    seat = pod_knob(g.cfg, "your_seat")
    if not g.cfg.get("opponents", True) or not g.opponents:
        return
    if seat is None:
        from edhmc.engine import crn_randrange
        seat = crn_randrange(g, "your_seat", len(g.opponents) + 1)
    g.m["your_seat"] = seat
    if not seat:
        return
    first = len(g.opponents) - seat
    for o in g.opponents[first:]:
        o.ahead = 1
    _pod_seat_round(g, seats=range(first, len(g.opponents)))
    g.held_seen = {id(p): p for p in g.board}


MOST_EXTRA_TURNS = 3        # in a row, of one opponent's


def your_turn_ended(g) -> None:
    """What the pod does as your turn ends, before the next one begins."""
    TR.pumps_end(g)                              # 514.2, §0z402
    EV.end_of_your_turn(g)                       # §0z357: owed since then
    SX.tap_yours(g)                              # §0z363


def close_round(g) -> None:
    """The end of the last turn before yours, and your untap step."""
    end_step_answers(g)
    if g.kw is not None:
        KW.flash_in(g)                                           # §0z393
    for o in g.opponents:              # Seedborn Muse, §0z363
        SX.untaps(g, o)


def seat_turns(g):
    """(seat, opponent, is it an extra turn) in turn order. An extra turn is
    taken right after the one that made it (500.7, §0z363), your own and a
    Timesifter's among them (`timesifter.after_turn`, §0z364)."""
    for i, o in enumerate(g.opponents):
        yield i, o, False
        for _ in range(MOST_EXTRA_TURNS):
            if not o.alive or o.deck.extra <= 0:
                break
            o.deck.extra -= 1
            g.m["pod_extra_turns"] += 1
            yield i, o, True
        SIFT.after_turn(g)


def _pod_seat_round(g, before_act=None, seats=None, closing=True) -> None:
    """THE POD'S ROUND AS THREE TURNS, IN SEAT ORDER (§0z179; the owner,
    2026-11-07). Each living opponent takes its turn whole:

      upkeep   the engine's `g.pod_upkeep(i)`, if it has one: what YOU do
               at the beginning of that opponent's upkeep
      main 1   the engine's `g.pod_main(i)` if it has one, then its removal
               (`pod_decks.removal`), then its haste creatures
      combat   its attack at you (`chip_damage_seat`) and its goaded Birds
               (`goaded_combat`), from the board it STARTED the turn with:
               what it casts this turn is summoning-sick
      main 2   what it casts after combat (`pod_decks.main2`)
      end      its end step (`pod_end_step_hook`)

    and the round closes with the held answers (`end_step_answers`), the end
    of the last seat's turn. `g.pod_seat` names the seat whose turn it is
    (None outside the round). `before_act` runs once a round, in the first
    acting seat's main phase. The engines' own steps for an opponent's turn
    hang on `g.pod_upkeep(i)` and `g.pod_main(i)`, both optional. `closing`
    False is a turn in the middle of one (§0z364): the round it is in does
    what a round's end does."""
    watch = g.cfg.get("watch", ())
    before = {p.card.name for p in g.board if p.card.name in watch}
    first = True
    if closing:
        your_turn_ended(g)
        if seats is None:
            SIFT.after_turn(g)                   # §0z364
    try:
        for i, opp, again in seat_turns(g):
            if game_over(g):
                break
            if not opp.alive:
                continue                  # an eliminated player has no turn
            if seats is not None and i not in seats:
                continue                  # 103.8: it goes after you (§0z362)
            flash_in(g, opp)       # §0z343: the end of the turn before its own
            if game_over(g):
                break
            g.pod_seat = i
            pod_untap(g, i)                   # 502.3; §0z237
            for o in g.opponents:             # Seedborn Muse, §0z363
                if o is not opp:
                    SX.untaps(g, o)
            PP.upkeep(g, i)                   # §0z344: what its engines give
            if game_over(g):
                break
            # -- upkeep: the engine's own "at the beginning of each opponent's
            # upkeep" (optional; lorehold's windows, §0z179) ------------------
            upkeep = getattr(g, "pod_upkeep", None)
            if upkeep is not None:
                upkeep(i)
                if game_over(g):
                    break
                if g.pod_turn_over:           # "End the turn", 724.1 (§0z400)
                    g.pod_turn_over = False
                    PD.cleanup_step(g, opp)
                    opp.yoke = ""
                    continue
            PD.draw_step(g, i)                                    # 504.1
            YO.arbiter(g, opp)                                    # §0z382
            PD.main1(g, i)
            if game_over(g):
                break
            if not opp.alive:
                continue
            # -- main phase 1 ---------------------------------------------------
            if first and before_act is not None:
                before_act(g)
                if game_over(g):
                    break
            first = False
            # The engine's own model of what THIS opponent does in its main
            # phase (optional; karlov's `seat_activity`, §0z179).
            main = getattr(g, "pod_main", None)
            if main is not None:
                main(i)
                if game_over(g):
                    break
            PD.removal(g, i)              # §0z348: from its hand
            if game_over(g):
                break
            YO.arbiter_gone(g, opp)
            if opp.yoke != "cast":
                PD.haste(g, opp)
            if game_over(g):
                break
            # -- combat ---------------------------------------------------------
            chip_damage_seat(g, i)
            if game_over(g):
                break
            goaded_combat(g, seat=i)
            PD.after_combat(g, opp)
            while CB.another(g, opp):         # 500.8, §0z365
                chip_damage_seat(g, i)
                if not game_over(g):
                    PD.after_combat(g, opp)
            if game_over(g):
                break
            # -- main phase 2, end step -----------------------------------------
            YO.arbiter_gone(g, opp, attacked=bool(opp.deck.swung))
            PD.main2(g, opp)
            while CB.another(g, opp, main=True):
                chip_damage_seat(g, i)
                if not game_over(g):
                    PD.after_combat(g, opp)
            if game_over(g):
                break
            # THE END STEP IS EVERY TURN'S (§0z184 finding 3, §0z185).
            settle_pod_taxes(g, i)            # §0z246: its end step
            pod_end_step_hook(g, i)
            PD.cleanup(g, opp)
            opp.yoke = ""
            EV.look(g)                # §0z361: your creatures, life lost
            if game_over(g):
                break
            state_based(g)
    finally:
        g.pod_seat = None
    if game_over(g) or not closing:
        return
    close_round(g)
    after = {p.card.name for p in g.board if p.card.name in watch}
    for _ in before - after:
        g.m["test_card_answered"] += 1
        g.m["test_card_removed"] += 1


def become_monarch(g):
    """You become the monarch. Idempotent -- taking the crown you already hold
    is not an event, which is what the rules say and what a card that grants it
    twice in a turn needs.

    THE CROWN IS A DESIGNATION, NOT A PERMANENT, so it cannot be removed by the
    pod's removal round and is not on `g.board`. It lives on the game
    (`engine.BaseGame.monarch`) and it is lost ONLY to combat, below.
    """
    if not g.monarch:
        g.monarch = True
        g.m["monarch_gained"] += 1


def monarch_attack_share(g, share: float) -> float:
    """The share of one opponent's swing that comes at you, crown included.

    A FUNCTION rather than an `if` inside `_chip_seat`, for §0z38's
    reason: a mutation check has to be able to switch this rule off on its own,
    and an inline condition could only be removed by disabling the whole
    monarch path -- which is exactly what the first version of
    `tests/test_monarch.py`'s mutation did, breaking six cases where it meant
    to break two.
    """
    if not g.monarch:
        return share
    return max(share, g.cfg.get("monarch_attack_floor", 0.75))


def monarch_end_step(g):
    """The crown's card, at the beginning of YOUR end step.

    Called once, by the shared turn (`BaseGame.play_your_turn`), as the end
    step begins: 725.2, so the card is in hand for the cleanup's discard to
    seven, and every turn of yours draws it, an extra turn too. Until §0z340
    it ran at the top of `pod_phase`, after the cleanup, when there was no
    shared turn to hold it. The opponents' creatures get their chance at the
    crown only after it, in the pod's round.

    `monarch_draws` is credited from what `draw()` actually did rather than
    assumed, so `cards_drawn` stays equal to the SUM of the draw counters even
    on an empty library. §0z28 is the finding: a draw credited to the wrong
    counter looks correct from the counter it was supposed to hit.
    """
    # `monarch_start_turn` grants the crown at a chosen turn instead of at the
    # opening. It exists because `monarch_start` alone hands you the crown on
    # TURN ONE, which is the most valuable window there is and which no real
    # card does -- a monarch card costs mana and arrives on turn 4-6. Measuring
    # the mechanic without this knob measures the harness. Granted ONCE: the
    # `monarch_gained` guard stops it being handed back after it is lost.
    start_turn = g.cfg.get("monarch_start_turn", 0)
    if (start_turn and pod_turn(g) >= start_turn and not g.monarch
            and not g.m["monarch_gained"] and g.result is None):
        become_monarch(g)
    if not g.monarch or g.result is not None:
        return
    g.m["monarch_turns"] += 1
    before = g.m["cards_drawn"]
    g.draw(1)
    g.m["monarch_draws"] += g.m["cards_drawn"] - before


def _chip_seat(g, i, loss_scale) -> bool:
    """ONE opponent's chip damage at you, and the crown roll that rides it, in
    its combat step (`chip_damage_seat`, §0z179). True when the crown changed
    hands."""
    opp = g.opponents[i]
    others = [o for j, o in enumerate(g.opponents) if j != i and o.alive]
    # THE CROWN IS A REASON TO ATTACK YOU THAT YOUR BOARD CANNOT DETER
    # (owner's correction, 2026-09-22). The first cut of this mechanic only
    # modelled the crown being LOST to the pod's EXISTING attack pattern,
    # and at a real table anyone who can profitably swing at the monarch
    # does, because taking the crown is worth too much to pass up.
    #
    # WHICH SHARE THIS CORRECTS, said precisely because the first version of
    # this comment named the wrong function: `combat_share` weighs how OPEN
    # each player is, and since §0z383 how far ahead. A wide board deters
    # ordinary combat and NOT AN ATTACK ON THE MONARCH: the crown is the
    # prize. Measured on openness alone at `creatures=4` each:
    # `combat_share` is 0.714 on an empty board, 0.385 at three creatures
    # and 0.238 at seven -- so this floor barely moves an empty board and
    # TRIPLES the share of a developed one, which is the case it exists for.
    #
    # A FLOOR RATHER THAN A MULTIPLIER, because a multiplier scales the very
    # deterrence being overridden: 3x of 0.238 and 3x of 0.714 move apart,
    # where the incentive at a real table does not care what you have.
    # (`monarch_attack_share`, inside `chip_share`.)
    share = chip_share(g, opp, others)
    from edhmc.engine import damage_you            # Angel, §0z135
    if phased_out(g):
        g.m["teferi_spared"] += 1             # §0z262: life can't change
    else:
        g.your_life -= damage_you(g, chip_amount(g, opp, share))
    # GATED ON HOLDING THE CROWN, which is what keeps this change worth
    # ZERO to all six decks: nothing grants the monarch yet, so the roll is
    # never consumed and no existing stream can shift. `crn_random` is
    # index-addressed per name (§0z17), so even once a card does grant it,
    # a new stream cannot move an old one.
    # AND THE SAME FLOORED SHARE SHORTENS THE REIGN, which is why these
    # two effects are one number and not two knobs. More of their swing
    # aimed at you is both more damage taken AND a better chance one of
    # them connects and takes the crown. The counterbalance is mechanical
    # rather than tuned: `share` above is the floored value.
    if g.monarch and (opp.creatures + opp.goaded_birds) > 0:
        from edhmc.engine import crn_random
        if crn_random(g, f"monarch{i}") < min(1.0, share * loss_scale):
            g.monarch = False
            g.m["monarch_lost"] += 1
            # THE CROWN CHANGING HANDS DOES NOT END THE ROUND (§0z97).
            # This was a `break`, so every opponent seated after the one
            # who took the crown dealt no chip damage that round -- found
            # by trostani's test T, whose per-opponent sum disagreed on
            # monarch boards (§0z96). The crown roll above is gated on
            # `g.monarch`, so the later opponents cannot take it again;
            # they only swing. `crown_loss_ends_chip=True` is the old
            # loop, kept so the fix can be measured against it.
            return True
    return False


def life_check(g) -> None:
    """704.5a: a player with 0 or less life loses. THE ONE CHECK (§0z340).

    704.3 asks it whenever a player would get priority. ON YOUR TURN that is
    after every loss of life, so `BaseGame.your_life` asks it as it is
    written; `one_event` holds it while one event is still landing. IN THE
    POD'S ROUND it is asked after each step of each opponent's turn
    (`game_over`), a combat's damage and lifelink together. Until §0z340 it
    was asked only after the pod's combat, from round 3: you could pay life
    to 0 on your own turn, gain it back and go on to win.

    704.5c: so does one with ten poison counters (§0z367, `loss_route` 6).

    `loss_route` 1 is ground down in the pod's round, 4 is on your turn, and
    5 is 21 combat damage from one opponent's commander (903.10a, §0z341) at
    a life total that was still above 0."""
    if g.result is not None:
        return
    if (g.your_life > 0 and getattr(g, "poison", 0) < PO.LETHAL
            and not getattr(g, "commander_lethal", False)):
        return
    if g.your_life > 0 and getattr(g, "commander_lethal", False):
        g.result = "loss"                       # 903.10a, §0z341
        g.m["loss_route"] = 5
    elif PO.has(g) >= PO.LETHAL:
        g.result = "loss"
        g.m["loss_route"] = 6
    elif g.your_life <= 0:
        g.result = "loss"
        g.m["loss_route"] = 1 if getattr(g, "in_pod_phase", False) else 4


def game_over(g) -> bool:
    """Is the game decided, your own life total included?"""
    life_check(g)
    return g.result is not None


@contextmanager
def one_event(g):
    """Life lost and gained inside this is ONE event, checked once, at its
    end: a combat's damage with its lifelink (510.2, 120.3), or a wipe whose
    death triggers you put on the stack in the order you like, gains first
    (603.3b)."""
    g.life_hold = getattr(g, "life_hold", 0) + 1
    try:
        yield
    finally:
        g.life_hold -= 1
        if not g.life_hold and not getattr(g, "in_pod_phase", False):
            life_check(g)


def first_attack(g) -> int:
    """The pod's first turn with a combat step that matters. No rule has one:
    a creature attacks when it has been there a turn (302.6), so with a real
    deck (§0z351) it is the first and the creatures decide. `first_attack_turn`
    sets one, and 3 stands for it where the pod's board was a count."""
    turn = g.cfg.get("first_attack_turn")
    return turn if turn is not None else 0


def chip_damage_seat(g, i) -> None:
    """Opponent `i`'s COMBAT STEP at you (§0z179), on its own turn -- so
    an earlier seat's wipe has already cleared your blockers, or the crown
    has already moved. The same gates: none before `first_attack_turn`, none
    through Serra's Emissary (counted per opponent's turn here, a turn being
    what `emissary_prevented_turns` names). `crown_loss_ends_chip` keeps its
    meaning: once the crown moves, no later seat chips that round."""
    if g.result is not None or pod_turn(g) < first_attack(g):
        return
    if not g.opponents[i].alive:
        return
    if g.opponents[i].yoke == "cast":             # Angelic Arbiter, §0z382
        g.m["arbiter_no_attack"] += 1
        return
    if at_once(KL.overrun)(g, i):                 # §0z363: its attack is its kill
        life_check(g)
        return
    if protected_from_creatures(g):
        g.m["emissary_prevented_turns"] += 1   # §0z84
        return
    if you_block_on(g):                  # a combat, not a formula (§0z199)
        seat_attack(g, i)
        life_check(g)
        return
    ends = g.cfg.get("crown_loss_ends_chip", False)
    if ends and getattr(g, "pod_chip_ended", None) == g.turn:
        return
    rate = g.cfg.get("incidental_rate", 0.45)
    if _chip_seat(g, i, g.cfg.get("monarch_loss_scale", rate)) and ends:
        g.pod_chip_ended = g.turn
    life_check(g)


def chip_share(g, opp, others) -> float:
    """The share of opponent `opp`'s attack aimed at you (`combat_share`),
    floored for the crown (`monarch_attack_share`). ONE function for the combat
    step and for the pilot who reads it (`predicted_chip`), so the two cannot
    drift (§0z30)."""
    return monarch_attack_share(g, combat_share(g, opp, others))


def chip_amount(g, opp, share, creatures=None) -> float:
    """What `opp`'s swing deals you before prevention: its creatures, the
    share at you, `incidental_rate`, its archetype's power, and the attack
    taxes' through-rate (§0z138; 1.0 off `pod_threats` or with no tax out).
    `creatures` asks about a board other than today's (`predicted_chip`)."""
    rate = g.cfg.get("incidental_rate", 0.45)
    n = opp.creatures if creatures is None else creatures
    return n * rate * share * opp.power * attack_tax_through(g)


def planned_attack(g):
    """The creatures YOUR coming combat will tap, read before it (§0z189),
    or None when there is no such reading to make.

    The pod's turns read your board as your turn LEFT it (§0z186): an
    attacker tapped in combat does not block. A pilot who reads the pod's
    damage in main phase 1 -- Bolas's Citadel's dig floor (§0z161), the first
    reader -- must read it with the attack it is about to make, or every
    creature that will tap counts as a blocker and the floor is too low.

    The attack is the engine's own: its `planned_attackers()` (the same
    list its `combat` starts from), then `hold_back` (§0z186), exactly as
    combat will choose, less the vigilant. None -- the old reading -- when
    the engine has no such hook, when its combat this turn has begun
    (`combat_declared`, which the engine sets before `hold_back`, so the
    hold-back's own prediction is never read twice), during the pod's
    round, or with `crack_back_planned=False`. Every count the planning writes is
    put back."""
    hook = getattr(g, "planned_attackers", None)
    if (hook is None or getattr(g, "combat_declared", True)
            or getattr(g, "pod_seat", None) is not None
            or getattr(g, "_planning_attack", False)
            or not g.cfg.get("crack_back_planned", True)):          # §0z189
        return None
    snap = dict(g.m)
    g._planning_attack = True
    try:
        send = hold_back(g, hook())
    finally:
        g._planning_attack = False
        g.m.clear()
        g.m.update(snap)
    return [p for p in send if not p.tapped and not vigilant(g, p)]


def combat_bodies(bodies) -> list:
    """The bodies that attack at all under A2: never a utility one, never
    one with no power (§0z199)."""
    return [k for k, b in enumerate(bodies) if not b.utility and b.power > 0]


def predicted_at_walker(g, loyalty: float) -> float:
    """THE POD'S NEXT SWING AT ONE OF YOUR PLANESWALKERS (§0z278), read as
    `predicted_from_bodies` reads it at you: for each opponent's combat
    body, the chance it attacks your side (`pod_attack_rate` x
    `chip_share`) times its power if your blocks for the walker would not
    stop it alone (`plan_blocks`, the walker's `loyalty` as the life it
    defends, no chump floor -- A5's rule, `_attack_walker`). An
    EXPECTATION, never a roll. Next round only; the attack taxes are not
    read (no deck with a walker runs one)."""
    if g.result is not None or not you_block_on(g):
        return 0.0
    if pod_turn(g) + 1 < first_attack(g):
        return 0.0
    blockers = your_blockers(g)
    total = 0.0
    for i, opp in enumerate(g.opponents):
        if not opp.alive:
            continue
        others = [o for j, o in enumerate(g.opponents) if j != i and o.alive]
        bodies = pod_bodies(g, opp)
        combat = combat_bodies(bodies)
        p = pod_attack_rate(g, opp, sum(bodies[k].power for k in combat))
        p *= chip_share(g, opp, others)
        for k in combat:
            atk = _body_facts(bodies, [k])
            asg = plan_blocks(g, float(loyalty), atk, blockers,
                              len(blockers), floor=0)
            total += p * got_through(atk[0], asg.get(k))
    return total


def predicted_from_bodies(g, rounds: int = 1) -> float:
    """THE POD'S NEXT SWING AS A PILOT READS IT UNDER A2 (§0z203,
    `predict_from_bodies`): for each opponent's combat body, the chance it
    attacks you (`pod_attack_rate` x `chip_share` x the taxes' through-rate)
    times what it would get through if it attacked ALONE against your
    blocks as they stand (`plan_blocks`: 0 if you block it). An
    EXPECTATION, never a roll -- the pilot knows the pod's habits, not its
    dice (§0z170). It cannot see two attackers contending for one blocker
    (optimistic for you when several come at once), the pod's own read
    and hold-back (which only lower the swing, so a cautious reading), or
    bodies not yet on the table: later rounds scale this round's estimate
    by the pod's growth, and an opponent with no body yet is read by the
    formula. Prevention is not counted, as before."""
    t0 = pod_turn(g)
    first = first_attack(g)
    blockers = your_blockers(g)
    floor = chump_floor(g)
    through = attack_tax_through(g)
    total = 0.0
    for i, opp in enumerate(g.opponents):
        if not opp.alive:
            continue
        others = [o for j, o in enumerate(g.opponents) if j != i and o.alive]
        share = chip_share(g, opp, others)
        bodies = pod_bodies(g, opp)
        combat = combat_bodies(bodies)
        p = pod_attack_rate(g, opp, sum(bodies[k].power for k in combat))
        tax = tax_per_attacker(g) if tax_mana_on(g) else 0.0
        p *= share * (1.0 if tax > 0 else through)
        est = 0.0
        if tax > 0:                                         # §0z238
            # the pod's own rule, read against its mana on its next turn
            row = pod_mana_row(g, opp)
            atks = _body_facts(bodies, combat, 0.0, PO.left(g, g))
            values = attack_values(g, atks)
            paid = taxed_attack(g, values, row.spare, tax,
                                atks)
            est = sum(p * values[k] for k in paid)
        for k in ([] if tax > 0 else combat):
            atk = _body_facts(bodies, [k], opp.cmdr_to_you, PO.left(g, g))
            asg = plan_blocks(g, g.your_life, atk, blockers, len(blockers),
                              floor=floor)
            est += p * PO.hurt(atk[0], asg.get(k), g.your_life)
        n0 = opp.creatures
        for r in range(rounds):
            if t0 + r < first:
                continue
            nr = n0 + forecast_growth(g, opp) * r
            if n0 >= 1.0:
                total += est * nr / n0
            else:
                # No body to read: the formula, but no more than its bodies
                # will have to swing with (`pod_attack_rate`'s cap, §0z343).
                swing = chip_amount(g, opp, share, nr)
                swing = min(swing, nr * MEAN_SWING * share * through)
                total += swing
    return total


def predicted_chip(g, rounds: int = 1) -> float:
    """`_predicted_chip`, read with your planned attack tapped when it is read
    before your combat (`planned_attack`, §0z189). When one is planned, the
    tapped flags and every count the reading writes are put back, and
    `crack_back_planned` counts it."""
    send = planned_attack(g)
    if not send:
        return _predicted_chip(g, rounds)
    snap = dict(g.m)
    saved = [(p, p.tapped) for p in send]
    for p in send:
        p.tapped = True
    try:
        return _predicted_chip(g, rounds)
    finally:
        for p, t in saved:
            p.tapped = t
        g.m.clear()
        g.m.update(snap)
        g.m["crack_back_planned"] += 1


def _predicted_chip(g, rounds: int = 1) -> float:
    """THE POD'S DAMAGE AS A PILOT READS IT (§0z161): the chip damage the
    next `rounds` rounds would deal you if nothing changed -- every living
    opponent's creatures, your share of their attention as your board stands
    now, and their power, all of which are on the table. Each later round
    adds the pod's forecast growth (`forecast_growth`).
    Prevention is not counted (Angel of Suffering mills
    instead), so this is what an unprotected life total must cover.

    WHAT IT CANNOT SEE, said out loud: an opponent that wins by its cards
    (`pod_wins`) does so at any life total, so no floor guards against it;
    and your share moves with your board, which the dig itself grows.

    Under A2 (`you_block`) the swing is the pod's bodies, not the formula,
    and the pilot reads THEM (`predicted_from_bodies`, §0z203); the formula
    is `_formula_chip`, which it always was off A2."""
    if g.result is not None or protected_from_creatures(g):
        return 0.0
    if you_block_on(g) and g.cfg.get("predict_from_bodies", True):
        return predicted_from_bodies(g, rounds)
    return _formula_chip(g, rounds)


def _formula_chip(g, rounds: int = 1) -> float:
    """`_predicted_chip`'s formula: `chip_amount` a round, over the
    living, with the pod's growth on later rounds (§0z161)."""
    t0 = pod_turn(g)
    first = first_attack(g)
    total = 0.0
    for r in range(rounds):
        if t0 + r < first:
            continue
        for i, opp in enumerate(g.opponents):
            if not opp.alive:
                continue
            others = [o for j, o in enumerate(g.opponents)
                      if j != i and o.alive]
            n = opp.creatures + forecast_growth(g, opp) * r
            total += chip_amount(g, opp, chip_share(g, opp, others), n)
    return total


def clock_floor(g, pad: float = 1.0, mult: float = 1.0, rounds: int = 1,
                minimum: float = 1.0) -> float:
    """THE LIFE A PILOT KEEPS when paying life for value, read off the pod's
    clock (§0z161, §0z162): `mult` x the chip damage the next `rounds` rounds
    would deal you (`predicted_chip`) + `pad`, never below `minimum`. ONE
    function for every card that pays life down to a floor -- Bolas's
    Citadel's dig and Necropotence so far -- so their floors cannot drift
    (§0z30). A win by cards (`pod_wins`) ends the game at any life total, so
    this guards the chip and nothing else."""
    return max(minimum, mult * predicted_chip(g, rounds) + pad)


# ATTACK TAXES (item 24, §0z138). Ghostly Prison and Propaganda: "Creatures
# can't attack you unless their controller pays {2} for each creature they
# control that's attacking you" (`_evasion.ATTACK_TAX`, generated). The
# pod's attacks at you are scaled by `attack_tax_through`. Without a mana
# model, whether an attacker pays is a judgement with no data:
# `attack_tax_deflect` (0.5), the chance one {2} of tax per attacker turns an
# attack elsewhere, compounding per {2}. Say it out loud with every result it
# moves.
def attack_tax_through(g) -> float:
    """The share of the pod's attacks at you that the taxes let through:
    1.0 off `pod_threats` or with no tax on your battlefield."""
    if not pod_threats_on(g):
        return 1.0
    tax = sum(_evasion.ATTACK_TAX.get(p.card.name, 0) for p in g.board)
    if not tax:
        return 1.0
    note_tax_read(g)
    d = g.cfg.get("attack_tax_deflect", 0.5)
    return (1.0 - d) ** (tax / 2.0)


# THE TAXES PAID FROM THE POD'S MANA (queue item 50, step 3, §0z238). The owner, 2026-11-20: "Propaganda and
# Ghostly Prison should be weighed against damage to be dealt (1 damage is
# not worth the mana, 20 trample damage is, for example)." The cost is
# paid as attackers are declared and locked in, no partial payment
# (508.1h-j), from what main phase 1 left (`mana_left`). Each attacker aimed
# at you is VALUED at the damage it would get through attacking alone
# against your blocks as they stand (`plan_blocks`, as your pilot reads the
# pod, §0z203) -- its power unblocked, a trampler's excess over its
# blockers' toughness (702.19b), else 0. The pod pays:
#   for the FEWEST strongest attackers whose damage covers your life, when
#     it can afford them -- a lethal attack is always worth the mana;
#   else for each attacker, strongest first, worth at least
#     `tax_damage_per_mana` (1.0, A JUDGEMENT, no data: {2} buys 2 damage)
#     times its tax, while its mana lasts.
# An attacker not paid for does not attack you. A COMBAT kill is lethal by
# construction: it pays for the lethal subset of its force or, if it
# cannot, goes to another opponent ("deflect is fine", the owner) -- with
# nobody else left, it pays what it can, as before.
TAX_NEEDS_MANA = True     # an attacker is paid for only from mana_left
LETHAL_JOINT = True       # lethal is judged against your blocks of the GROUP


def note_tax_read(g) -> None:
    """A tax on your battlefield was READ, under either rule: the reach of
    `pod_tax_mana` (§0z238). Kept on the game, not in `g.m`, because the
    pilot's predictions read the tax inside calls that put `g.m` back
    (`hold_back`, `predicted_chip`); `engine.finish` reports it."""
    g.tax_reads = getattr(g, "tax_reads", 0) + 1


def tax_per_attacker(g) -> float:
    """The mana each creature attacking you costs its controller: {2} for
    each Ghostly Prison and Propaganda on your battlefield."""
    tax = float(sum(_evasion.ATTACK_TAX.get(p.card.name, 0) for p in g.board))
    if tax:
        note_tax_read(g)
    return tax


def tax_mana_on(g) -> bool:
    return (pod_threats_on(g))


def attack_values(g, atks) -> dict:
    """k -> the damage `_Atk` k would get through attacking you ALONE
    against your blocks as they stand. Asks `plan_blocks` without counting,
    so asking changes nothing."""
    blockers = your_blockers(g)
    floor = chump_floor(g)
    out = {}
    for a in atks:
        asg = plan_blocks(g, g.your_life, [a], blockers, len(blockers),
                          floor=floor)
        out[a.k] = PO.hurt(a, asg.get(a.k), g.your_life)
    return out


def lethal_subset(g, values: dict, atks=None):
    """The fewest strongest attackers whose attack TOGETHER covers your
    life, or None when even all of them do not. With `atks` (the `_Atk`s
    the values are for), each prefix -- strongest alone first, then by power
    -- is planned against your blocks as a GROUP (`plan_blocks`), which is
    how the attack resolves: an attacker you would block alone gets through
    once your blockers are used up, and two you would not block alone may
    not both get through. Without `atks` there is nothing to block and the
    values add. CORRECTED AFTER THE FIRST MEASUREMENT (§0z238): summing the
    alone values made a "lethal" kill of 2.3 attackers that killed you in
    10 of 41 games."""
    if atks is None or not LETHAL_JOINT:
        acc, out = 0.0, []
        for k in sorted(values, key=lambda k: (-values[k], k)):
            if values[k] <= 0:
                break
            out.append(k)
            acc += values[k]
            if acc >= g.your_life - 1e-9:
                return out
        return None
    by_k = {a.k: a for a in atks}
    blockers = your_blockers(g)
    floor = chump_floor(g)
    group = []
    for k in sorted(values, key=lambda k: (-values[k], -by_k[k].power, k)):
        group.append(k)
        grp = [by_k[j] for j in group]
        asg = plan_blocks(g, g.your_life, grp, blockers, len(blockers),
                          floor=floor)
        if PO.kills(grp, asg, g.your_life):
            return group
    return None


def taxed_attack(g, values: dict, mana: float, tax: float,
                 atks=None) -> list:
    """The attackers the pod pays `tax` each for, from `mana` (the owner's
    rule, above). `atks` lets the lethal test plan your blocks of the group
    (`lethal_subset`)."""
    afford = (int((mana + 1e-9) // tax) if tax > 0 and TAX_NEEDS_MANA
              else len(values))
    lethal = lethal_subset(g, values, atks)
    if lethal is not None and len(lethal) <= afford:
        return lethal
    bar = g.cfg.get("tax_damage_per_mana", 1.0) * tax
    order = sorted(values, key=lambda k: (-values[k], k))
    return [k for k in order if values[k] > 0
            and values[k] >= bar - 1e-9][:afford]


def pod_left_for_gate(g, card, o) -> float:
    """How many of `o`'s creatures the wipe gate expects to survive: the
    count's share rule, or under `pod_bodies` the bodies themselves -- the
    same rule `resolve_own_wipe` will apply (item 24, change 1)."""
    rule = own_wipe_body_rule(g, card)
    if rule == "keep_one":
        return min(o.creatures, 1.0)
    spared = (sum(1 for b in pod_bodies(g, o) if hardy_body(b)
                  and (rule is None or rule(b)))
              if wipe_destroys(card)
              else 0)                                 # §0z343
    if rule is None:
        return float(spared)
    return o.creatures + spared - sum(
        1 for b in pod_bodies(g, o) if rule(b))


def should_cast_own_wipe(g, card=None) -> bool:
    """Would a real pilot fire their own sweeper right now?

    A wrath is a catch-up card. You cast it when you are behind on board, not
    when you are ahead — and a greedy "cast the biggest thing you can afford"
    policy will happily nuke its own winning position. So gate it on the board
    state: only sweep when the table's board meaningfully exceeds yours.

    WHAT "YOUR BOARD" MEANS is `wipe_gate_measure` (§0z106), "cost" by
    default since 2026-10-05:
      count   bodies against bodies -- the gate as it was written. A 13/13
              Karlov counts as one body, so karlov swept 82% of its wipes
              with its commander on board and the pilot ahead by power.
      power   power against power: theirs is `creatures * p["power"]`, the
              number chip damage already multiplies by.
      cost    power against power, but only YOUR creatures this sweeper
              would actually KILL: nothing for a one-sided wipe (Massacre
              Wurm), and nothing indestructible against a destroy effect
              (Avacyn's grant) -- `is_hardy` and `wipe_destroys`, the same
              two rules `resolve_own_wipe` applies. A wipe that costs you
              nothing is a catch-up card with no catch.
    Measured against "count" at N=15,000 (results/wipe_gate_power_20261005.txt),
    "cost" is +0.0143 karlov, +0.0136 lorehold, +0.0111 rendmaw and +0.0083
    tivit at T20, all significant; shilgengar and trostani inside their bars.
    "power" alone cost rendmaw and shilgengar, for the two reasons "cost"
    exists. `wipe_gate_measure="count"` restores every table before §0z106.
    `card` is the sweeper; without it the cost measure assumes a symmetric
    destroy, which is the conservative branch.
    """
    if card is not None and card.name == "Toxic Deluge" and deluge_short(g):
        g.m["deluge_life_short"] += 1        # §0z323, `deluge_life_cap`
        return False
    measure = g.cfg.get("wipe_gate_measure", "cost")
    if measure == "count":
        mine = sum(1 for p in g.board if is_creature_now(g, p))
        theirs = sum(o.creatures for o in living(g))
        dying = [p for p in g.board if is_creature_now(g, p)]
    else:
        if measure == "cost":
            # What THIS sweeper takes (§0z118): Culling Ritual spares the
            # commander, Promise of Loyalty keeps one creature a side.
            animated = animated_lands(g)                     # §0z291
            dying = [p for p in own_wipe_victims(g, card)
                     if is_creature_now(g, p)
                     or any(p is q for q in animated)]
            if card is not None and "onesided" in card.tags:
                dying = []
            elif wipe_destroys(card):
                # 702.12b: indestructible is not destroyed (Stage 3.4).
                dying = [p for p in dying if not is_hardy(g, p)]
        else:
            # The whole board, built only where it is read (§0z149): under
            # "cost" it was built and thrown away on every call.
            dying = [p for p in g.board if is_creature_now(g, p)]
        mine = sum(max(0, g.power_of(p)) for p in dying)
        theirs = sum((o.creatures - (pod_left_for_gate(g, card, o)
                                     if measure == "cost" else 0.0))
                     * o.power for o in living(g))
    if measure == "cost":                            # §0z344: the rest
        more, cost = PP.gate(g, card)
        theirs, mine = theirs + more, mine + cost
    mine = max(0.0, mine - wipe_refund(g, card, dying))
    return theirs > mine * g.cfg.get("wipe_threshold", 1.4) + 1


# SWEEPERS THAT GIVE BODIES BACK, and each body's power. JOIN THE COLLECTIVE
# (lorehold candidate, 2026-10-23): "Destroy all creatures. Create X 1/1
# colorless Borg artifact creature tokens, where X is the number of
# nonartifact creatures destroyed this way."
WIPE_REFUNDS = {"Join the Collective": 1}


def wipe_refund(g, card, dying) -> float:
    """What a sweeper in WIPE_REFUNDS hands back, in the gate's own unit:
    one body each (or its power, under "power" and "cost") for your
    nonartifact creatures in `dying` and the pod's creatures it kills. The
    gate prices a wipe by what it takes from YOU; a wipe that rebuilds you a
    board out of everyone's creatures costs only the difference, and pricing
    it as Farewell asserts the tokens do nothing (CLAUDE.md, "policy").
    The pod's creatures are all taken as nonartifact -- the card's own
    ceiling (§4). `wipe_gate_refund=False` restores the plain gate; zero for
    every other sweeper, so no list card's gate moves."""
    if (card is None or card.name not in WIPE_REFUNDS
            or not g.cfg.get("wipe_gate_refund", True)):
        return 0.0
    mine = sum(1 for p in dying if "Artifact" not in p.card.types)
    pod = sum(o.creatures - pod_left_for_gate(g, card, o) for o in living(g))
    each = 1 if g.cfg.get("wipe_gate_measure", "cost") == "count" \
        else WIPE_REFUNDS[card.name]
    return (mine + int(pod + 1e-9)) * each


def pay_deluge(g) -> int:
    """Toxic Deluge's X life, "as an additional cost". Returns X."""
    from edhmc.engine import pay_life
    x = deluge_paid(g)
    pay_life(g, x)
    g.m["life_lost_to_own_cards"] += x
    g.m["deluge_life_paid"] += x
    return x


@at_once
def resolve_own_wipe(g, spare_own=False, card=None):
    """Your sweeper resolves. It kills THEIR board and, unless it is one-sided,
    yours too — which the engine previously ignored entirely.

    IT USED TO IGNORE INDESTRUCTIBLE, and the pod's wipe never did. This path
    called `g.board.remove(p)` directly while `board_wipe` went through
    `destroy()`, so the same sweeper effect obeyed two different rules
    depending on which side of the table cast it — the §0u drift shape again,
    in the one place where the asymmetry favours nobody.

    LIVE IN TWO OF THE SIX LISTS, counted from the BUILT decks rather than by
    grepping the modules (`karlov_v2.HELIOD_SUN_CROWNED` is a candidate, not a
    deck member, and reading it as one is how this was first miscounted):

        shilgengar  Avacyn, Angel of Hope + Damn + Wrath of God
        rendmaw     Erebos, Bleak-Hearted + Culling Ritual

    Avacyn is the sharp case, because she grants indestructible to everything
    you control and your own Wrath was ignoring the grant outright. The other
    four lists hold either no indestructible permanent or no destroy-wipe, so
    the fix is inert in them today — and would stop being inert the moment
    Heliod is staged into karlov, which is why this is derived per game rather
    than hard-coded.

    `card` is the sweeper being cast, so the branch is taken from ITS oracle
    text: see `wipe_destroys` and
    WIPE_IGNORES_INDESTRUCTIBLE. Coercive Portal's upkeep mode passes none and
    gets the destroys-branch default, which is what its text says.

    NOTE WHAT THIS MAKES TRUE, because it reads like a regression and is not:
    with Avacyn on the battlefield, shilgengar's Damn and Wrath of God are now
    blanks. That is the card doing its job. `main_phase` is greedy and will
    still cast one (queued item 18), which is a POLICY gap, not this one.
    """
    if card is not None and getattr(g, "single_cast", None) is card:
        g.single_cast = None         # §0z138: cast as "destroy target creature"
        return
    paid = None
    if card is not None and card.name == "Toxic Deluge":
        # paid as it is cast, §0z151; never your whole life (§0z323,
        # `deluge_life_cap`: `deluge_paid`)
        paid = pay_deluge(g)
    # §0z323 `wipe_zombies_survive`: the sweeper's objects are fixed as it
    # resolves, so YOUR victims are read BEFORE the pod's side dies. Read
    # after, they took the creatures the pod's deaths made -- Kalitas's
    # Zombies, created by its replacement as the pod's creatures go, died in
    # the same wrath (90 made in 8 wipes, none survived) and fed Blood
    # Artist. False: read after, as before.
    early = g.cfg.get("wipe_zombies_survive", True)
    g.wipe_modes = PP.modes(g, card)             # one choice, both sides, §0z344
    victims = own_wipe_victims(g, card, paid) if early else None
    _top_saved(g, victims or ())                 # with it on the stack, §0z382
    TR.brace(g, card)                            # §0z363
    others = wipe_permanents(g, card)
    pod_killed = 0.0
    there = list(g.board)
    for o in living(g):
        pod_killed += own_wipe_pod_kill(g, card, o)
    if card is not None and own_wipe_scope(g, card) == "minus_2":
        until_end_of_turn(g, 2, card)            # rendmaw's Wurm, §0z402
    if victims is None and not spare_own:
        victims = own_wipe_victims(g, card, paid)
    modes, g.wipe_modes = g.wipe_modes, None
    if spare_own:
        return
    destroys = wipe_destroys(card)
    exiles = wipe_exiles(g, card)                # §0z323, Farewell
    killed = own_wipe_tokens(g, card, modes)
    with simultaneous(g):
        for p in victims:
            if early and not any(p is q for q in g.board):
                continue                 # left as the pod's side resolved
            if exiles:
                killed += exile_permanent(g, p)
                continue
            # FIXED 2026-09-04. Your own sweeper used to remove the commander from
            # the battlefield WITHOUT returning it to the command zone, so
            # `commander_cast` stayed True and it was never recast again.
            # destroy() always got this right; this path never did. Measured cost
            # of the bug, value of a wrath over a blank at 20 turns: Farewell
            # -2.05 -> -0.98 damage, Karlov's Damn -0.0107 -> -0.0032 win rate. It
            # was worth about a point of damage on every self-wipe and it hit
            # Lorehold hardest, where the commander IS the engine.
            # destroy() carries that rule for this path too (903.9a); no
            # switch since Stage 3.4 (§0z335).
            if not destroy(g, p, destroys=destroys):
                g.m["own_wipe_survivors"] += 1
                continue
            killed += 1
    if card is not None and card.name == "Farewell":
        farewell_graveyards(g)
    if paid is not None:                        # Toxic Deluge: each survivor
        until_end_of_turn(g, paid, card, mine=there)
    g.m["own_wipes_cast"] += 1
    if own_wipe_scope(g, card) == "mv2":
        # "Add {B} or {G} for each permanent destroyed this way": yours, and
        # the pod's creatures, rounded down, and its other permanents
        # (§0z344). The engine that runs the card spends it.
        n = killed + int(pod_killed) + (others)
        g.m["culling_mana"] += n
        add = getattr(g, "add_ritual_mana", None)
        if add is not None:
            add(n)
