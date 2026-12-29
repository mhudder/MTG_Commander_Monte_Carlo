"""THE POD'S COLOURS (queue item 62): coloured mana (§0z354) and protection
(§0z355).

COLOURED MANA (106.1, 202.1, 601.2f-h). `Opponent.mana_left` is still how much
mana an opponent has. `Deck.pool` says what each point of it can be: a mask of
colours (W 1, U 2, B 4, R 8, G 16, colourless 32), one a source, from its real
lands, rocks and mana creatures; a Treasure is any colour. A spell needs a
source for each coloured symbol of its cost, all at once (Hall's condition over
the sets of its colours), and is paid for with the least flexible that fit; so
is the generic part. `pod_coloured_mana` False is the pod before.

NOT COLOURED, said out loud: an activated ability's cost, an overload.

PROTECTION (702.16b-e): what has it from a quality can't be targeted by, can't
be blocked by and takes no damage from a source with that quality; "hexproof
from" (702.11d) is the targeting alone. A wrath still kills it. Yours is
`_evasion.PROTECTION_FROM`, theirs is on their cards; both are generated.
NOT READ: Equipment and Auras falling off, and protection a card only grants.
"""
from functools import lru_cache
from itertools import combinations

import edhmc.pod_prices as PR
import edhmc.pod_statics as SX

ANY, COLOURLESS = 31, 32
LETTERS = {"W": 1, "U": 2, "B": 4, "R": 8, "G": 16}
KINDS = {"C": "creatures", "A": "artifacts", "E": "enchantments",
         "P": "planeswalkers", "I": "instants", "S": "sorceries"}


# --------------------------------------------------------------------------
# Mana
# --------------------------------------------------------------------------
@lru_cache(maxsize=None)
def needs_of(pips) -> tuple:
    """For each set of colours these symbols make: (the set, how many of the
    symbols nothing outside it pays)."""
    sets = {0}
    for p in set(pips):
        sets |= {s | p for s in sets}
    return tuple((s, sum(not p & ~s for p in pips)) for s in sorted(sets)
                 if s)


def _width(mask) -> int:
    return (mask & ANY).bit_count()


def _spare(pool) -> int:
    """The source it misses least: the least flexible, and of those the one it
    has most of."""
    return min(set(pool), key=lambda m: (_width(m), -pool.count(m), m))


def untap(g, o, creatures) -> None:
    """What this turn's mana can be. `creatures`: its mana creatures."""
    d = o.deck
    if not d.coloured:
        return
    d.pool = [m or COLOURLESS for m in d.sources]
    for p in o.perms:
        if p.role == "mana":
            d.pool += [rock_mask(p)] * int(p.a)
    d.pool += [(b.card.makes if b.card is not None else 0) or ANY
               for b in creatures for _ in range(SX.tap_mana(o, b))]
    sync(o)


def rock_mask(p) -> int:
    return (p.card.makes if p.card is not None else 0) or ANY


def sync(o) -> list:
    """The pool as long as `mana_left` says: mana spent on what has no colour
    is the least useful; mana from anywhere unnamed is any colour."""
    pool = o.deck.pool
    want = int(o.mana_left + 1e-9)
    while len(pool) > want:
        pool.remove(_spare(pool))
    pool += [ANY] * (want - len(pool))
    return pool


def add(o, mask, n=1) -> None:
    """`n` mana from a source of this mask, just counted in `mana_left`."""
    if o.deck.coloured:
        o.deck.pool += [mask or COLOURLESS] * int(n)
        sync(o)


def fits(pool, needs) -> bool:
    for s, n in needs:
        for m in pool:
            if n <= 0:
                break
            if m & s:
                n -= 1
        if n > 0:
            return False
    return True


def can_pay(o, card, mana=None) -> bool:
    """Can `o` cast this card for its cost with `mana` of what it has?"""
    if o.yoke == "attack":                          # Angelic Arbiter, §0z382
        return False
    if card.asks and not PR.payable(o, card):       # §0z396
        return False
    if SX.cost(o, card) > (o.mana_left if mana is None else mana) + 1e-9:
        return False
    return (not o.deck.coloured or not card.needs or SX.free(o, card)
            or fits(sync(o), card.needs))


def pay(o, card) -> None:
    """The coloured part of `card`'s cost, taken from the pool as its mana
    value leaves `mana_left` (the caller's next line)."""
    if not o.deck.coloured or not card.pips or SX.free(o, card):
        return
    pool = sync(o)
    for pip in sorted(card.pips, key=lambda q: sum(bool(m & q) for m in pool)):
        able = [m for m in pool if m & pip]
        if able:
            pool.remove(min(able, key=_width))


def worth_of_land(g, o, mask, base) -> int:
    """How many of the cards it holds, and its commander, its sources and this
    land would give the colours for."""
    pool = base + [mask]
    held = [c for c in o.deck.hand if c.needs]
    if o.commander is not None and o.commander.card is not None:
        held.append(o.commander.card)
    # A second symbol of a colour counts as soon as one source makes it: what
    # is asked is which colour is missing, not how much mana there is.
    makes = 0
    for m in pool:
        makes |= m
    n = 0
    for c in held:
        if all(makes & s for s, _n in c.needs):
            n += 101 if fits(pool, c.needs) else 100
    return n


def standing(o) -> list:
    """What every source it has makes, untapped or not."""
    return ([m or COLOURLESS for m in o.deck.sources]
            + [rock_mask(p) for p in o.perms if p.role == "mana"])


# --------------------------------------------------------------------------
# Protection
# --------------------------------------------------------------------------
@lru_cache(maxsize=None)
def quality(colours, types) -> frozenset:
    """What a source is, for a protection to name: its colours (a mask) and
    its card types (letters)."""
    out = {c for c, bit in LETTERS.items() if colours & bit}
    n = _width(colours)
    if n:
        out.add("multicolored" if n > 1 else "monocolored")
    out |= {word for letter, word in KINDS.items() if letter in types}
    if "A" not in types:          # 702.13b, 702.36b: fear is "unlike B"
        out |= {"unlike " + s for k in range(6)
                for s in map("".join, combinations(LETTERS, k))
                if not any(c in out for c in s)}
    return frozenset(out | {"everything"})


NOTHING = frozenset()


def of_body(b) -> frozenset:
    if b.card is not None:
        return b.card.quality
    return quality(4 if b.black else 0, "C")


@lru_cache(maxsize=None)
def _yours(colours, types) -> frozenset:
    return quality(sum(LETTERS[c] for c in colours), "".join(
        k for k, word in (("C", "Creature"), ("A", "Artifact"),
                          ("E", "Enchantment"), ("P", "Planeswalker"),
                          ("I", "Instant"), ("S", "Sorcery"))
        if word in types))


def of_yours(card) -> frozenset:
    from edhmc.engine import colours_of
    return _yours(colours_of(card), tuple(card.types))


def of_name(name) -> frozenset:
    """What your card called `name` is, by the pod's census, which has all but
    the least played; one it does not have, and an ability nobody named
    (None), is read as no protection's business."""
    if name is None:
        return NOTHING
    if not _NAMED:
        from edhmc.pod_decks import cards
        _NAMED.update({c.name: c.quality for c in cards()})
    return _NAMED.get(name, NOTHING)


_NAMED = {}


def guard_of_body(b) -> frozenset:
    return b.card.guard if b.card is not None else NOTHING


def guard_of_yours(perm) -> frozenset:
    from edhmc.decks._evasion import PROTECTION_FROM
    return PROTECTION_FROM.get(perm.card.name, NOTHING)


def body_guarded(b, source) -> bool:
    """Can't a source of this quality target `b`?"""
    return b.card is not None and bool(
        (b.card.guard | b.card.hexed) & source)
