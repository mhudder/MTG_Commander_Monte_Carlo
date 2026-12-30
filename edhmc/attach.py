"""EQUIPMENT, AURAS AND BLINKS, ONCE FOR EVERY ENGINE (§0z400; CR 301.5, 303.4,
400.7, 702.6).

Each engine that ran one of these cards wrote its own rule, and they disagreed:
tivit equipped Lightning Greaves, karlov had them on Karlov for being in play,
lorehold and trostani read the shroud and not the haste, house the reverse.
A deck says WHO wears a thing and WHEN (its policy); what wearing it means is
here.

    equip(g, name, target)      702.6: pays the cost, at sorcery speed, for a
                                creature you may target. False if it cannot.
    bearer(g, name)             the creature it is on, or None
    attach(g, it, host)         an Aura (or anything) enters attached
    host_of(g, it)              what permanent `it` is on, or None
    lost(g, perm)               a permanent has left: what it was wearing, with
                                the attachment still readable (603.10a)
    shrouded(g, perm)           you cannot target it either (702.18)
    protected(g, perm)          no opponent can (shroud or hexproof)
    unblockable(g)              your creatures nothing blocks, for wearing it
    bonus(g, perm)              (power, toughness) its gear adds
    wear_step(g)                who wears what, unless the engine says: the
                                base turn asks before combat and after main 2
    clamp_step, wearer_died, carrier_first     Skullclamp's
    bestow(g, it, host)         702.103; drop_auras(g) is 704.5m
    blink(g, perm)              exiled and returned: the Permanent it now is

ONE OBJECT, ONE ATTACHMENT (400.7): it is kept by the permanent, not the name,
so an Equipment that left and came back is on nobody, and a creature that left
wears nothing. HASTE IS THE WEARER'S, NOT A GIFT: `sick` is lifted while it is
worn and comes back when it moves on in the same turn, so one pair of Greaves
is not haste for a whole board's {T} abilities.

NOT HERE, on purpose: the pod's own Equipment and Auras (`pod_permanents`,
`pod_statics`), bestow (`keywords`), and what a trigger does (a deck's code, on
`bearer` or `lost`).
"""
import dataclasses
from dataclasses import dataclass, field

from edhmc import engine as EN
from edhmc import opponents as OPP


@dataclass(frozen=True)
class Gear:
    """What an Equipment prints (Scryfall)."""
    cost: dict = field(default_factory=dict)
    haste: bool = False
    shroud: bool = False
    hexproof: bool = False
    unblockable: bool = False
    power: int = 0
    toughness: int = 0


GEAR = {
    "Lightning Greaves": Gear(haste=True, shroud=True),
    "Swiftfoot Boots": Gear({"gen": 1}, haste=True, hexproof=True),
    "Whispersilk Cloak": Gear({"gen": 2}, shroud=True, unblockable=True),
    "Skullclamp": Gear({"gen": 1}, power=1, toughness=-1),
    "Umezawa's Jitte": Gear({"gen": 2}),
    "Blade of Selves": Gear({"gen": 4}),
}


# What an Aura of yours gives the creature it is on (its other text is its
# engine's, on `host_of`).
AURAS = {
    "Springheart Nantuko": Gear(power=1, toughness=1),      # bestowed
}
GIVES = {**GEAR, **AURAS}


def _on(g) -> dict:
    """{id of the attached permanent: (it, what it is on)} of this game."""
    if g.__dict__.get("attached") is None:
        g.attached = {}
    return g.attached


def _here(g, perm) -> bool:
    return any(p is perm for p in g.board)


def _find(g, name):
    return next((p for p in g.board if p.card.name == name), None)


def attach(g, it, host) -> None:
    """`it` becomes attached to `host`, off whatever it was on (301.5c)."""
    let_go(g, it)
    _on(g)[id(it)] = (it, host)
    gear = GEAR.get(it.card.name)
    if gear is not None and gear.haste and host.sick:
        host.sick = False
        g.__dict__.setdefault("lent_haste", {})[id(host)] = (g.turn, host)
        g.m["haste_given"] = g.m.get("haste_given", 0) + 1


def let_go(g, it) -> None:
    """`it` is attached to nothing. The haste it lent goes with it, unless
    another worn thing gives it (702.10)."""
    was = _on(g).pop(id(it), None)
    if was is None or not (gear := GEAR.get(it.card.name)) or not gear.haste:
        return
    host = was[1]
    lent = g.__dict__.get("lent_haste", {})
    turn, _ = lent.get(id(host), (None, None))
    if turn == g.turn and not any(
            (x := GEAR.get(p.card.name)) and x.haste for p in worn(g, host)):
        host.sick = True
        del lent[id(host)]


def host_of(g, it):
    """What `it` is attached to, or None: both are still the same objects on
    the battlefield (400.7)."""
    pair = _on(g).get(id(it))
    if pair is None:
        return None
    if not _here(g, it) or not _here(g, pair[1]):
        return None
    return pair[1]


def bearer(g, name):
    """The creature the Equipment (or Aura) called `name` is on, or None."""
    if not _on(g) or not g.has(name):
        return None
    for p in g.board:
        if p.card.name == name and (host := host_of(g, p)) is not None:
            return host
    return None


def worn(g, perm) -> list:
    """The permanents attached to `perm`."""
    return [it for it, host in _on(g).values()
            if host is perm and _here(g, it)]


def hosts(g) -> set:
    """Ids of what your attached permanents are on."""
    return {id(h) for it, h in (getattr(g, "attached", None) or {}).values()
            if host_of(g, it) is h}


def _gear_on(g, perm) -> list:
    if not getattr(g, "attached", None):
        return []
    return [x for p in worn(g, perm) if (x := GIVES.get(p.card.name))]


def shrouded(g, perm) -> bool:
    return any(x.shroud for x in _gear_on(g, perm))


def protected(g, perm) -> bool:
    return any(x.shroud or x.hexproof for x in _gear_on(g, perm))


def unblockable(g) -> list:
    return [host for it, host in _on(g).values()
            if (x := GEAR.get(it.card.name)) and x.unblockable
            and host_of(g, it) is host]


def bonus(g, perm) -> tuple:
    on = _gear_on(g, perm)
    return sum(x.power for x in on), sum(x.toughness for x in on)


def equip(g, name, target) -> bool:
    """"Equip {N}: Attach to target creature you control. Equip only as a
    sorcery." The caller is in your main phase. False, and nothing is spent:
    not in play, already there, no legal target, or no mana."""
    it = _find(g, name)
    if it is None or target is None or host_of(g, it) is target \
            or not _here(g, target) or not OPP.is_creature_now(g, target) \
            or shrouded(g, target):
        return False
    cost = GEAR[name].cost
    if cost and not g.pay(dict(cost)):
        return False
    attach(g, it, target)
    g.m["equips"] = g.m.get("equips", 0) + 1
    return True


def wear_step(g, before_combat=False) -> None:
    """THE PILOT'S RULE for what protects or hurries a creature (§0z399), the
    base's `wear_step`: on the commander whenever it is out; with no commander,
    on the strongest creature that gets something from it (haste for one that
    is summoning sick, the Cloak for an attacker). What costs nothing to move
    is lent for the attack to the strongest creature that needs the haste, and
    is back on the commander as main phase 2 ends."""
    for name, gear in GEAR.items():
        if not (gear.haste or gear.shroud) or not g.has(name):
            continue
        if before_combat and gear.haste and not gear.cost and equip(
                g, name, strongest(g, lambda p: p.sick)):
            continue
        cmd = next((p for p in g.board if p.card is g.commander), None)
        if cmd is None or not OPP.is_creature_now(g, cmd):
            on = bearer(g, name)
            if on is not None and not on.sick and not on.tapped:
                continue
            cmd = strongest(g, lambda p: p.sick or not gear.haste)
        equip(g, name, cmd)


def strongest(g, pred):
    """Your untapped creature of the greatest power for which `pred`, or None."""
    return max((p for p in g.board if OPP.is_creature_now(g, p)
                and not p.tapped and pred(p) and g.power_of(p) > 0
                and not OPP.holds_back(g, p)),
               key=g.power_of, default=None)


CLAMP = "Skullclamp"


def clamp_step(g) -> None:
    """SKULLCLAMP stays on somebody (§0z399). THE POLICY (`clamp_carry`): when
    nobody has it, the weakest creature token that survives the -1 -- the one
    the outlets, the pod's combat and a wipe take first."""
    if not g.has(CLAMP) or not g.cfg.get("clamp_carry", True) \
            or bearer(g, CLAMP) is not None:
        return
    cands = [p for p in g.board if p.is_token and p.card.is_creature
             and g.toughness_of(p) >= 2]
    if cands and equip(g, CLAMP, min(cands, key=g.power_of)):
        g.m["clamp_carries"] = g.m.get("clamp_carries", 0) + 1


def wearer_died(g, perm) -> None:
    """"Whenever equipped creature dies, draw two cards", however it dies: in
    combat, to the pod, to an outlet (603.10a). An engine's death hook calls it
    with the permanent that died."""
    if perm is None:
        return
    for it in lost(g, perm):
        if it.card.name == CLAMP and len(g.library) > 2:
            g.draw(2)
            g.m["clamp_death_draws"] = g.m.get("clamp_death_draws", 0) + 2


def carrier_first(g, chaff) -> list:
    """An outlet's candidates, Skullclamp's carrier at the front: its death
    is two cards."""
    holder = bearer(g, CLAMP)
    return sorted(chaff, key=lambda p: p is not holder) if holder else chaff


def lost(g, perm) -> list:
    """The things `perm` was wearing as it left the battlefield, for "whenever
    equipped creature dies"; and they are attached to nothing now."""
    if not _on(g):
        return []
    mine = [it for it, host in _on(g).values() if host is perm]
    for it in mine:
        del _on(g)[id(it)]
    return [it for it in mine if _here(g, it)]


def fallen(g) -> list:
    """704.5m: the Auras on the battlefield attached to nothing any more
    (`drop_auras` is what happens to them)."""
    return [it for it, host in list(_on(g).values())
            if it.card.name not in GEAR and _here(g, it) and not _here(g, host)]


def drop_auras(g) -> None:
    """704.5m, for the Auras that are not creatures: into the graveyard. A
    bestowed one becomes a creature again instead (702.103f)."""
    for it in fallen(g):
        let_go(g, it)
        front = getattr(it.card, "front", None)
        if front is not None and front.is_creature:
            g.board.recard(it, EN.turned(dataclasses.replace(
                it.card, types=it.card.types | {"Creature"}), it.card))
            continue
        g.board.remove(it)
        if not it.is_token:
            g.graveyard.append(it.card)
        g.m["auras_lost"] = g.m.get("auras_lost", 0) + 1


def bestow(g, it, host) -> None:
    """`it`, cast for its bestow cost, is an Aura on `host` and not a creature
    (702.103b)."""
    g.board.recard(it, EN.turned(dataclasses.replace(
        it.card, types=it.card.types - {"Creature"}), it.card))
    attach(g, it, host)


def blink(g, perm, tapped=False):
    """"Exile it, then return it to the battlefield": a NEW object (400.7),
    untapped, summoning sick, with no counters and nothing attached. A token
    stays in exile (111.7): None. The caller fires what it does as it enters."""
    if perm.is_token:
        g.board.remove(perm)
        lost(g, perm)
        return None
    lost(g, perm)
    g.board.remove(perm)
    new = EN.Permanent(card=getattr(perm.card, "front", None) or perm.card,
                       tapped=tapped, sick=not perm.card.haste)
    EN.enter_loyalty(new)
    g.board.append(new)
    return new
