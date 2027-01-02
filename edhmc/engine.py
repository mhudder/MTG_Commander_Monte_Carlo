"""
edhmc.engine — a Monte Carlo "goldfish+" engine for Commander decks.

Scope, stated honestly (rewritten for queue item 46, §0z197 D: the old
list called the pod's removal, counterspells, blockers and wipes unmodelled,
and all four were):
  MODELLED   shuffling, mulligans, land drops, tapped/untapped lands, colour
             requirements (incl. {C}), mana rocks/dorks, cost reduction,
             a greedy casting policy, card draw, token generation, static
             anthems / P-T setters, per-turn engine activations, and combat
             both ways: the pod's bodies block your attackers and can kill
             them (§0z198), and your untapped creatures block the attacks
             the pod declares (§0z199).
  THE POD    is `edhmc.opponents`, shared by every engine: three opponents
             that win with their cards (§0z374), life, bodies
             that attack you and each other (§0z200), removal and board
             wipes in each seat's main phase, and counterspells as you cast.
             The contract between it and an engine is `BaseGame`.
  NOT MODELLED  interaction outside an opponent's own main phase but a
             counterspell (§0z197 A6), politics, and your own decision skill
             beyond the written policies. Absolute numbers are a fact about
             the model's fit (§0z195). Use the *paired difference* between
             two configurations, never the absolute value.

WHAT THIS FILE IS, since 2026-12-15 (the engine refactor's Stage 0.1,
docs/ENGINE_REFACTOR.md, §0z328): the SHARED library every engine imports --
`Card`, `Permanent`, `Board`, `BaseGame`, the mana model, the casting and
want orders, the CRN streams, `finish` and `Snapshots`. Rendmaw's own engine,
which was the second half of this file, is `edhmc/rendmaw.py`. This file is
in every deck's cache fingerprint, so a Rendmaw-only change belongs there.

The engine is deliberately card-agnostic: a card is a bag of attributes plus
an optional scripted hook. ~30 cards in a 100-card deck actually need scripts;
the rest are correctly handled as "a body with a mana cost and a type line".
"""

from __future__ import annotations

import hashlib
import copy
from itertools import combinations, combinations_with_replacement, product
import random
from dataclasses import dataclass, field, replace as _replace
from typing import Optional

from edhmc import opponents as OPP
from edhmc import keywords as KW
from edhmc import attach as AT                    # §0z400
from edhmc import pod_colours as PC
from edhmc.decks._evasion import FOREST as _FOREST
from edhmc.decks._evasion import LAND_RULES, LAND_TYPES, MODAL_LANDS
from edhmc.decks._evasion import DEFENDER, INSECT_SPIDER, CREATURE_SUBTYPES
from edhmc.decks._evasion import NO_MAX_HAND_SIZE, LEGENDARY

COLORS = ("W", "U", "B", "R", "G", "C")


# ----------------------------------------------------------------------------
# Card model
# ----------------------------------------------------------------------------

# EVERY Card AND Permanent MADE DURING A GAME IS HELD UNTIL THE NEXT GAME
# STARTS (§0z98, §0z100). Engines key state on `id(obj)` in a dozen places, and
# an id is identity only while its object is alive: once a permanent or card
# is freed, CPython hands its id to the next object of its size, which then
# inherits the dead one's state -- and which object that is depends on the
# process's allocation history, so the same seed plays differently in two
# workers. Fixing each site found six more; holding every object for the
# game makes ANY id key safe, including ones not written yet. Each engine's
# `simulate` calls `begin_game()` first; the previous game's objects are
# released with its list.
_HELD: list = []


def begin_game() -> list:
    """A fresh hold list for the game about to start (§0z100)."""
    global _HELD
    _HELD = []
    return _HELD


@dataclass(eq=False)          # two Forests are two cards (§0z389)
class Card:
    name: str
    types: frozenset          # {"Artifact","Creature"} etc. — drives Rendmaw
    cost: dict = field(default_factory=dict)   # {"G":2, "B":1, "C":1, "gen":3}
    power: int = 0
    toughness: int = 0
    # land data
    is_land: bool = False
    produces: frozenset = frozenset()   # colours this land can tap for
    tapped: bool = False                # enters tapped
    # nonland mana ability
    mana_ability: Optional[tuple] = None  # (amount, frozenset(colors))
    # scripted behaviour
    script: Optional[str] = None
    miracle_cost: dict = field(default_factory=dict)  # printed miracle cost
    treasures: int = 0
    pod_damage: float = 0.0   # direct damage to the 3-opponent pod
    discards: int = 0         # cards discarded as part of casting it
    land_face: tuple = ()     # MDFC: (produces, enters_tapped) for the back
    lifegain: float = 0.0     # life gained on resolution
    drain: float = 0.0        # each opponent loses N and you gain N
    lifelink: bool = False
    indestructible: bool = False
    haste: bool = False
    flying: bool = False      # set from decks/_evasion.py, never by hand
    vigilance: bool = False   # TOKENS only, set where the text makes them
                              # (cards: `_evasion.VIGILANCE`, §0z186)
    hexproof: bool = False    # TOKENS only, likewise (cards: `_evasion.HEXPROOF`)
    x_pips: int = 0           # generic pips that are actually {X}
    # ((cost, "tag") | (cost, "tag", preference), ...) -- the OTHER ways this
    # card can be cast. See engine.choose_mode; KNOWN_ISSUES §1b.
    alt_costs: tuple = ()
    tokens: tuple = ()        # (count, power, toughness) made on resolution
    priority: float = 0.0     # higher = cast sooner when both are affordable
    threat: float = 0.0       # how badly opponents want it gone (0 = derive it)
    tags: frozenset = frozenset()
    # The card this one is another side of (`turned`): what it is again in
    # every zone but the battlefield.
    front: object = field(default=None, repr=False)

    def __post_init__(self):
        _HELD.append(self)                 # §0z100: an id key stays unique

    @property
    def mv(self) -> int:
        return sum(v for k, v in self.cost.items())

    @property
    def free_mv(self) -> float:
        """Mana value when copied or cast without paying its cost.

        X is 0 everywhere but the stack, so {X}{B}{B} has MV 2 in the
        graveyard -- not 0, and not its cast value either. `x_pips` records how
        much of `cost` stands in for {X}.

        Note what does NOT belong here. Toxic Deluge is {2}{B} and Culling
        Ritual is {2}{B}{G}; their X is a life payment and a count of destroyed
        permanents, not part of the mana cost, so their mana value is fixed at
        3 and 4. Scryfall says so directly for Toxic Deluge: "you'll still
        choose a value for X and pay X life. This is because it doesn't have
        {X} in its mana cost."
        """
        return float(max(0, self.mv - self.x_pips))

    @property
    def multitype(self) -> bool:
        return len(self.types) >= 2

    @property
    def is_creature(self) -> bool:
        return "Creature" in self.types

    @property
    def is_enchantment(self) -> bool:
        # A property, not `"Enchantment" in c.types` at the call site, so a
        # library scan for enchantments reads a value a non-enchantment and
        # its blank share, and the ablation skip need not replay (§0z146).
        return "Enchantment" in self.types

    @property
    def is_permanent(self) -> bool:
        return bool(self.types & {"Creature", "Artifact", "Enchantment",
                                  "Planeswalker", "Land", "Battle"})


def turned(side: Card, card: Card) -> Card:
    """`side`, what `card` is on the battlefield while it shows another face
    or has become something else: a card of its own, so two of them are two,
    that goes to any other zone as `card` (712.8a, 400.7; §0z389)."""
    return _replace(side, front=card.front or card)


def token_of(card: Card) -> Card:
    """The card of a token that is a copy of `card`: equal, and its own
    object (§0z175), with no other side to go back to."""
    return _replace(card, front=None)


class Zone(list):
    """A hand, a library or a graveyard. A double-faced card has only its
    front face there (712.8a): Nissa, Sage Animist dies into the graveyard as
    Nissa, Vastwood Seer, the creature card a reanimation can find."""
    __slots__ = ()

    def append(self, card):
        list.append(self, getattr(card, "front", None) or card)

    def insert(self, at, card):
        list.insert(self, at, getattr(card, "front", None) or card)

    def extend(self, cards):
        list.extend(self, [getattr(c, "front", None) or c for c in cards])

    def __iadd__(self, cards):
        self.extend(cards)
        return self


def _zone(name):
    """The property that keeps a game's `name` a `Zone`, however an engine
    assigns it."""
    slot = "_" + name

    def get(self):
        return self.__dict__[slot]

    def put(self, cards):
        if type(cards) is not Zone:
            new = Zone()
            new.extend(cards)
            cards = new
        self.__dict__[slot] = cards
    return property(get, put)


@dataclass(eq=False)
class Permanent:
    card: Card
    tapped: bool = False
    sick: bool = True
    counters: int = 0
    is_token: bool = False
    impending: int = 0        # turn on which it becomes a creature
    base_p: int | None = None         # None: the card's own (§0z389: 0/1,
    base_t: int | None = None         # so a stolen 6/5 came to you a 0/1)
    # A Class's level (CR 716.2a). "If a rule or effect refers to a
    # permanent's level and that permanent doesn't have a level, it is treated
    # as though its level is 1" (716.2d), so 1 is the default for everything.
    # A fresh Permanent is a fresh object: a Class that leaves and comes back
    # is level 1 again. Only Artist's Talent reads it (lorehold, §0z48).
    level: int = 1
    # NEST counters (Twitching Doll, §0z58). Not `counters`, which are +1/+1
    # counters and which `power_of` adds -- a nest counter is not a pump.
    nest: int = 0
    named: str = ""           # the creature type chosen as it entered (§0z405)

    def __post_init__(self):
        _HELD.append(self)                 # §0z100: an id key stays unique
        if self.base_p is None:
            self.base_p = self.card.power
        if self.base_t is None:
            self.base_t = self.card.toughness


def biotransference_on(g) -> bool:
    """BIOTRANSFERENCE (§0z117): "Creatures you control are artifacts in
    addition to their other types. The same is true for creature spells you
    control and creature cards you own that aren't on the battlefield." It
    was KNOWN_BLIND and unimplemented (§0z116 item 2). Every zone is yours in
    this model, so the rule is: while it is on your battlefield, every
    creature card is also an artifact."""
    return g.has("Biotransference")


def card_types(g, card) -> frozenset:
    """A card's types as the game sees them NOW: Biotransference adds
    Artifact to every creature. Read wherever a type is asked about -- the
    two-or-more-types Rendmaw trigger, Foundry Inspector, Steel Overseer,
    the artifact recursion, Baba Lysaga."""
    if "Creature" in card.types and biotransference_on(g):
        return card.types | {"Artifact"}
    return card.types


def is_artifact(g, card) -> bool:
    return "Artifact" in card_types(g, card)


class Board(list):
    """The battlefield, with an O(1) index from card name to count.

    PURELY A PERFORMANCE CHANGE. `Game.has(name)` was a linear scan over the
    board and it is the single hottest call in every one of the four engines —
    38% of total runtime in a Lorehold profile, 475,000 calls in 400 games,
    because almost every static ability in the project is expressed as
    `g.has("Some Card")` inside a loop.

    Safe because the battlefield is only ever `append`ed to and `remove`d from
    (checked across all four engines and opponents.py), and because a Card's
    `name` is never reassigned once built — nothing in edhmc mutates any Card
    field. The other list mutators are overridden anyway so that a future
    caller cannot silently desynchronise the index.

    `names` is the index: {card name: how many are on the battlefield}. It is
    READ-ONLY to everyone but this class, and the four `Game.has` methods read
    it directly rather than through an accessor — `has` is called often enough
    that a second Python-level call is a measurable share of the saving.
    """

    __slots__ = ("names", "watch", "hear")

    def __init__(self, iterable=()):
        super().__init__(iterable)
        self.names: dict[str, int] = {}
        self.watch = None      # who hears what enters and leaves (§0z393)
        self.hear = None       # (perm): it entered (`warden_hears`, §0z401)
        for p in self:
            self._add(p)

    def _add(self, perm):
        n = perm.card.name
        self.names[n] = self.names.get(n, 0) + 1

    def _drop(self, perm):
        n = perm.card.name
        c = self.names.get(n, 0) - 1
        if c > 0:
            self.names[n] = c
        else:
            self.names.pop(n, None)

    # -- mutators ------------------------------------------------------------

    def append(self, perm):
        super().append(perm)
        self._add(perm)
        if perm.card.haste:
            perm.sick = False                    # 702.10b, however it came
        if self.watch is not None:
            self.watch.entered(perm)
        if self.hear is not None:
            self.hear(perm)

    def taken(self, perm):
        """`perm` was on the battlefield already and changes controller: it
        does not ENTER (603.6a), so nothing here hears it."""
        hear, self.hear = self.hear, None
        self.append(perm)
        self.hear = hear

    def remove(self, perm):
        super().remove(perm)
        self._drop(perm)
        if self.watch is not None:
            self.watch.left(perm)

    def recard(self, perm, card):
        """`perm`, still here, is `card` now (a crewed Vehicle, a creature
        turned face up): the one way to change it and keep the index."""
        self._drop(perm)
        perm.card = card
        self._add(perm)

    def extend(self, it):
        for p in it:
            self.append(p)

    def insert(self, i, perm):
        super().insert(i, perm)
        self._add(perm)
        if self.watch is not None:
            self.watch.entered(perm)

    def pop(self, i=-1):
        p = super().pop(i)
        self._drop(p)
        if self.watch is not None:
            self.watch.left(p)
        return p

    def clear(self):
        super().clear()
        self.names.clear()

    def __setitem__(self, i, v):
        raise NotImplementedError("Board does not support item assignment")

    def __delitem__(self, i):
        raise NotImplementedError("Board does not support item deletion")

    def __iadd__(self, other):
        self.extend(other)
        return self

    def sort(self, *a, **k):
        # order-only, so the index is unaffected
        super().sort(*a, **k)


def devotion(g, color: str) -> int:
    """Devotion to `color`: that colour's pips among the mana costs of the
    permanents you control. Tokens have no mana cost and count for nothing.
    A HYBRID pip counts for each of its colours (CR 107.4e, 700.5), which is
    `hybrid_pips`.

    ONE RULE FOR EVERY ENGINE since §0z72. `karlov.devotion_white` used to be
    a second copy -- the one that counted hybrid -- while this one counted
    only plain pips; its docstring said they were kept apart because karlov
    passed Cards, which had stopped being true (both read `g.board`). Daxos,
    Blessed by the Sun is the card that made it worth merging: a devotion
    TOUGHNESS, where the two copies would have disagreed about Lurrus.
    """
    return sum(hybrid_pips(p.card, color) for p in g.board)


# Permanents whose creature-ness is CONDITIONAL ON BOARD STATE, with the clause
# that says so. Distinct from STACK_ONLY_CREATURES below, which is static and
# can therefore be stamped once at ETB; this has to be re-asked every time.
DEVOTION_CONDITIONAL_CREATURES = {
    "Erebos, Bleak-Hearted": (
        "B", 5,
        "As long as your devotion to black is less than five, "
        "Erebos isn't a creature."),
}


ESSENCE_WARDEN = "Essence Warden"


def warden_hears(g, perm=None, n=1) -> None:
    """ESSENCE WARDEN (candidate, §0z401; Scryfall 2026-12-30): "Whenever
    another creature enters, you gain 1 life." ANYBODY's creature, a token or
    a card, cast or not; one trigger for each that enters at once (ruling
    2025-01-24), and one for each Warden (a token copy is one too).

    Yours are heard by `Board.append`, the one way onto your battlefield, so
    no path an engine adds later is missed; `perm` is it, and no Warden hears
    itself. An opponent's are `n` of `opponents.bodies_entered`, and Rendmaw's
    Birds (`give_opponents_birds`). A permanent that is not a creature as it
    enters is not one: Grist, an impending Overlord, an animated land."""
    if not g.board.names.get(ESSENCE_WARDEN) or n <= 0:
        return
    if perm is not None and (perm.card.name in STACK_ONLY_CREATURES
                             or not is_battlefield_creature(g, perm)):
        return
    # By the board's own index: a Scute Swarm turn enters tens of thousands.
    hear = g.board.names[ESSENCE_WARDEN] - (
        perm is not None and perm.card.name == ESSENCE_WARDEN)
    for _ in range(hear):
        g.m["warden_life" if perm is not None else "warden_pod_life"] += n
        for _ in range(n):
            if g.gain_life is not None:
                g.gain_life(1)
            else:
                g.your_life += 1


def listen(g) -> None:
    """The game begins: who in this deck hears what enters your battlefield
    (`Board.append`, the one way onto it). Nobody, in most decks."""
    names = {c.name for z in (g.library, g.hand) for c in z} | set(g.board.names)
    warden, idol = ESSENCE_WARDEN in names, "Idol of Oblivion" in names
    if not (warden or idol):
        return

    def hear(perm):
        if idol and perm.is_token:
            g.made_token_this_turn = True
        if warden:
            warden_hears(g, perm)
    g.board.hear = hear


def is_battlefield_creature(g, p: Permanent) -> bool:
    """Creature-ness ON THE BATTLEFIELD, which is not the type line.

    `Card.types` is the type line as PLAYED, because that is what Rendmaw's
    "whenever you play a card with two or more card types" reads. Three cards in
    these lists are creatures on the stack or only sometimes, and the single
    `types` field cannot say so:

      Grist, the Hunger Tide  "As long as Grist ISN'T ON THE BATTLEFIELD, it's
                              a 1/1 Insect creature in addition to its other
                              types." So it triggers Rendmaw when cast and is a
                              bare Planeswalker afterwards -- it never attacks,
                              never taps for Enduring Vitality, and is not a
                              body for The Great Henge or Overwhelming
                              Stampede. Under March of the World Ooze the old
                              reading made it a 6/6 ATTACKER.
      Impending permanents    Overlord of the Hauntwoods cast for {1}{G}{G}
                              "isn't a creature until the last time counter is
                              removed" -- already modelled, and this is the
                              same question asked once for both.
      Erebos, Bleak-Hearted   "As long as your devotion to black is less than
                              five, Erebos isn't a creature." A {3}{B} 5/6 that
                              spent the early game as an ATTACKER it is not
                              allowed to be -- and a 6/6 one under March of the
                              World Ooze. Unlike the two above this is
                              CONDITIONAL ON BOARD STATE, so the `impending`
                              stamp cannot express it: devotion rises and falls
                              as permanents enter and die, and the question has
                              to be re-asked at every call site rather than
                              answered once at ETB.

    The NEVER stamp is applied at ETB, under
    cfg["battlefield_creature_types"].
    """
    if not p.card.is_creature:
        return False
    if p.impending and g.turn < p.impending:
        return False
    cond = DEVOTION_CONDITIONAL_CREATURES.get(p.card.name)
    if cond is not None:
        color, need, _clause = cond
        if devotion(g, color) < need:
            return False
    return True


# Creatures on the stack that are NOT creatures on the battlefield, with the
# clause that says so. Not a judgement call -- each is quoted oracle text.
STACK_ONLY_CREATURES = {
    "Grist, the Hunger Tide":
        "As long as Grist isn't on the battlefield, it's a 1/1 Insect creature",
}


# ----------------------------------------------------------------------------
# Common random numbers — the mid-game streams
# ----------------------------------------------------------------------------

def _substream_seed(seed: int, name: str) -> int:
    """A stable per-effect seed.

    `hash()` IS NOT USABLE HERE and the reason is not academic. Python salts
    string hashing per process unless PYTHONHASHSEED is set, and `ablation.py`
    runs its workers under `multiprocessing` — on Windows, SPAWNED
    interpreters, each with its own salt. A stream seeded from `hash(name)`
    would therefore produce different numbers in the parent and in every
    worker, and different numbers again on the next run: the cache would
    disagree with a fresh measurement for reasons no one could see. sha256 of
    the name is stable across processes, machines and runs.
    """
    h = hashlib.sha256(name.encode("utf-8")).digest()
    return (seed * 0x9E3779B1) ^ int.from_bytes(h[:8], "big")


class CRNStreams:
    """One independent, INDEX-ADDRESSED random stream per named effect.

    WHY THIS EXISTS (KNOWN_ISSUES §0z17, CLAUDE.md queued item 19). Common
    random numbers are the reason this project is affordable: deck A and deck B
    are the same list with one slot swapped, shuffled on the same seed, so the
    other ~97 cards are dealt identically and almost all variance cancels in
    the difference. That holds only while both branches CONSUME THE SAME RANDOM
    NUMBERS IN THE SAME ORDER.

    Eleven call sites in five files drew mid-game from the single game RNG.
    The moment two branches' boards diverged — one has Arasta out a turn
    earlier, one casts a spell the other cannot — they took a DIFFERENT NUMBER
    of draws, and from that point every later draw in both games read a
    different slot of the same sequence. The pairing was broken for the rest of
    the game. Measured before the fix: 17 of 400 seeds (4.2%) on one rendmaw
    swap, 46 of 300 (15.3%) on one lorehold swap, whose Sunbird's Invocation
    took 1,100 mid-game draws against the other branch's 132.

    THE FIX IS ADDRESSING RATHER THAN ORDERING. Each effect gets its own
    stream, and the Nth firing of that effect reads index N of it. Nothing any
    other effect does can shift it, so a divergence stays contained to the one
    effect that diverged instead of decorrelating the whole game. This is
    `azusa.shuffle_library`'s pre-rolled pattern — which was the only correct
    one in the project — generalised from shuffles to every draw and shared by
    all six engines rather than reimplemented per engine (§0u: the same rule
    written twice is written two different ways, six times over).

    WHAT IT DOES NOT AND CANNOT FIX. If an effect fires three times in branch A
    and four in branch B, the fourth read is a value A never saw. That is not a
    leak, it is the actual difference between the two decks, and it is confined
    to that effect's own stream. There is no scheme that removes it, because
    the branches genuinely did different things.

    Values are generated lazily and CACHED BY INDEX, never regenerated, so a
    stream is a growing list and index N is the same number for the life of the
    game no matter what order it is asked for.
    """

    __slots__ = ("seed", "_rolls", "_gens", "used")

    def __init__(self, seed: int):
        self.seed = seed
        self._rolls: dict[str, list[int]] = {}
        self._gens: dict[str, random.Random] = {}
        # How many times each effect has fired. Read by the CRN audit in
        # `tools/validate.py`, which compares these per seed across an A/B
        # pair -- that is the check the old A/A control structurally could not
        # perform, because an A/A pair cannot diverge.
        self.used: dict[str, int] = {}

    def _bits(self, name: str, i: int) -> int:
        rolls = self._rolls.get(name)
        if rolls is None:
            rolls = self._rolls[name] = []
            self._gens[name] = random.Random(_substream_seed(self.seed, name))
        gen = self._gens[name]
        while len(rolls) <= i:
            rolls.append(gen.getrandbits(32))
        return rolls[i]

    def _take(self, name: str) -> int:
        i = self.used.get(name, 0)
        self.used[name] = i + 1
        return self._bits(name, i)

    def random(self, name: str) -> float:
        """The next float in [0, 1) from this effect's own stream."""
        return self._take(name) / 4294967296.0

    def randrange(self, name: str, n: int) -> int:
        """The next index into a list of length n, from this effect's stream."""
        return int(self.random(name) * n) if n > 0 else 0

    def shuffle(self, name: str, seq: list) -> None:
        """Shuffle `seq` with this effect's Nth pre-rolled permutation."""
        random.Random(self._take(name)).shuffle(seq)

    def draws(self) -> int:
        """Total mid-game draws taken. The quantity §0z17 is measured in."""
        return sum(self.used.values())


# The three accessors every engine calls. They take the Game rather than the
# stream so that ONE knob can restore the old behaviour exactly at every site:
# `crn_streams=False` puts all eleven back on `g.rng` in the original order,
# which is how any number published before 2026-09-13 is reproduced.
class AuditRandom(random.Random):
    """A game RNG that counts what is drawn from it AFTER the opening hand.

    THE CHECK THE A/A CONTROL COULD NOT PERFORM. `tools/validate.py`'s control
    swaps a card for ITSELF, so the two branches never diverge, the call
    sequence is identical by construction, and every mid-game leak in the
    project passed it for months while printing `+0.00` on eighteen metrics.
    A check that cannot fail reads like assurance and is worse than none
    (§0z15, and this is that finding arriving in the one place it hurt most).

    What replaces it is not a cleverer A/A but a STRUCTURAL INVARIANT, which
    holds per game and needs no second branch to compare against: after the
    opening hand is decided, the game RNG is NEVER TOUCHED AGAIN. Every
    mid-game draw goes through `CRNStreams`, which is addressed rather than
    ordered and therefore cannot decorrelate. Nonzero here IS the §0z17 bug.

    Off unless `crn_audit` is set, so the production path pays nothing.
    """

    def __init__(self, seed):
        super().__init__(seed)
        self.sealed = False
        self.after_opening = 0

    def random(self):
        self.after_opening += self.sealed
        return super().random()

    def getrandbits(self, k):
        self.after_opening += self.sealed
        return super().getrandbits(k)

    def shuffle(self, seq):
        self.after_opening += self.sealed
        return super().shuffle(seq)

    def randrange(self, *a, **k):
        self.after_opening += self.sealed
        return super().randrange(*a, **k)


class Metrics(dict):
    """The per-game metrics dict: a counter that reads 0 for a name nobody
    has incremented yet, so `g.m["x"] += 1` never raises.

    WHY (M3 of the 2026-09-17 review). Each engine seeded `self.m` with a
    ~50-key literal and then incremented ~350 sites with `+=`. A site whose
    key was missing from the literal raised KeyError -- in a worker, twenty
    minutes into an ablation, on the one seed where the card fired. Four
    comments in `azusa.__init__` describe exactly that failure, and 35 sites
    in three files had grown a defensive `m.get(k, 0) + 1` instead, so the
    same operation was spelt two ways. The literals stay: they are the
    documented set of metrics and the reason `experiment.analyse` finds
    every METRICS key on both branches. This class is the safety net under
    them, and `simulate()` returns one too, so a metric only one branch ever
    touched reads 0 on the other instead of raising.

    A missing key is NOT inserted on read -- `"x" in m` stays False until
    something writes it -- so `dict(m)`, `json.dump(m)` and `m.keys()` are
    exactly what the game recorded.
    """
    __slots__ = ()

    def __missing__(self, key):
        return 0


def counts_as_land_in_hand(c) -> bool:
    """A land, or a modal double-faced card whose back is one. lorehold.py
    counted its MDFCs for the keep decision from the start; rendmaw,
    shilgengar and tivit carry MDFCs too (`land_face` is set on them) and
    did not, which was §0u's shape rather than a choice (§0z30)."""
    return c.is_land or bool(c.land_face)


def two_lander_works(hand) -> bool:
    """A two-land seven worth keeping when another seven is free: a mana
    source of mana value 2 or less, or three nonlands of 2 or less."""
    cheap = [c for c in hand
             if not counts_as_land_in_hand(c) and c.mv <= 2]
    return len(cheap) >= 3 or any(c.mana_ability for c in cheap)


def london_mulligan(g) -> None:
    """The opening hand, ONCE, for all six engines (§0z30).

    Draw seven; keep on 2-5 lands (MDFC backs count); otherwise shuffle the
    hand back and try again, up to three mulligans. THE FOURTH HAND IS KEPT
    WHATEVER IT HOLDS -- a pilot on their third mulligan keeps the next seven
    -- and then one card for each mulligan BUT THE FIRST goes to the bottom,
    worst first (highest-MV nonland, crudely), which is the London rule.
    THE FIRST IS FREE in a multiplayer game (103.5c): `opponents.
    FREE_MULLIGANS`, the pod's own number. Yours cost a card until §0z340,
    while the pod's was free.

    Six copies of this existed and they disagreed on exactly that last case:
    engine.py drew a FIFTH hand; lorehold.py cleared the hand and never
    redrew (0.11% of its games started with no cards); karlov, tivit,
    shilgengar and azusa neither cleared nor redrew, so the seven cards were
    in hand AND back in the library -- a 106-card deck, in 0.1-0.4% of games.
    CRN paired those games so the defect mostly cancelled in every A/B
    difference, which is how it survived; it is still a defect.

    A FREE SEVEN IS JUDGED HARDER (§0z372, the owner's yes 2026-12-23): with
    two lands it is kept only if they do something (`two_lander_works`). A
    pilot's choice, so a knob: `free_mulligan_two_lands=True` keeps any.
    So is how many lands a hand is kept on: `mulligan_lands` (2, 5).

    `g.rng` is the ONLY randomness here and this is the last place it is
    allowed: `seal_rng` follows this call in every `simulate`. §0z17.
    """
    mulls = 0
    least, most = g.cfg.get("mulligan_lands", (2, 5))
    for mulls in range(4):
        g.hand = [g.library.pop() for _ in range(7)]
        lands = sum(1 for c in g.hand if counts_as_land_in_hand(c))
        keep = least <= lands <= most
        if (lands == 2 and mulls < OPP.FREE_MULLIGANS
                and not g.cfg.get("free_mulligan_two_lands", False)):
            keep = two_lander_works(g.hand)
        if keep or mulls == 3:
            break
        g.library.extend(g.hand)
        g.rng.shuffle(g.library)
        g.hand = []
    for _ in range(max(0, mulls - OPP.FREE_MULLIGANS)):
        if g.hand:
            worst = max(g.hand, key=lambda c: (not c.is_land, c.mv))
            remove_card(g.hand, worst)
            g.library.insert(0, worst)


def make_rng(seed: int, cfg: dict) -> random.Random:
    """The game RNG. A plain `Random` unless the CRN audit is switched on."""
    return AuditRandom(seed) if cfg.get("crn_audit") else random.Random(seed)


def seal_rng(g) -> None:
    """Called once, right after the opening hand: nothing may draw from
    `g.rng` from here on. See AuditRandom."""
    if isinstance(g.rng, AuditRandom):
        g.rng.sealed = True


def crn_random(g, name: str) -> float:
    if not g.cfg.get("crn_streams", True):
        return g.rng.random()
    return g.crn.random(name)


def crn_randrange(g, name: str, n: int) -> int:
    if not g.cfg.get("crn_streams", True):
        return g.rng.randrange(n)
    return g.crn.randrange(name, n)


# The tags that say a token's colours; "token" alone is a colourless one.
COLOUR_TAGS = frozenset({"token", "col_none", "col_W", "col_U", "col_B",
                         "col_R", "col_G", "col_C"})


def colours_of(card: Card) -> frozenset:
    """A card's colours: a token's from its `col_` tags, a card's from its
    mana cost, hybrid spellings included (107.4e)."""
    if card.tags & COLOUR_TAGS:
        return frozenset(t[4:] for t in card.tags if t.startswith("col_")
                         and t != "col_none")
    out = {c for c in "WUBRG" if card.cost.get(c)}
    for entry in card.alt_costs:
        if entry[1] == "hybrid":
            out |= {c for c in "WUBRG" if entry[0].get(c)}
    return frozenset(out)


def convoke_pool(g, units, precombat):
    """CHORD OF CALLING's convoke: "each creature you tap while casting
    this spell pays for {1} or one mana of that creature's color".
    Convoke is not a {T} ability, so a summoning-sick creature can pay.
    Precombat only the SICK ones are offered -- the rest are about to
    attack; after combat, every untapped creature. A mana creature is
    left to its mana ability, which the shared pool already counts.

    SHARED SINCE §0z213: trostani's method moved here unchanged and azusa
    calls it too, so the card is one rule in both decks (§0u, §0z197 A7).
    A land that is a creature (Dryad Arbor, an animated land) is left out
    for the same reason as a mana creature: its mana is a land's, already
    in `units`. Trostani's list holds none, so the guard cannot move it."""
    extra, owners = [], []
    for p in g.board:
        if p.tapped or not OPP.is_creature_now(g, p):
            continue
        if p.card.mana_ability or p.card is g.commander or p.card.is_land:
            continue
        if precombat and not p.sick:
            continue
        extra.append(frozenset(colours_of(p.card) | {"C"}))
        owners.append(p)
    return ManaUnits(list(units) + extra, units.owners + owners,
                     units.weights + [(9, 0, 0)] * len(extra),
                     surplus=units.surplus)


X_SEARCH = {"Chord of Calling": "chord", "Green Sun's Zenith": "zenith"}


def x_plan(g, card, units):
    """Chord of Calling and Green Sun's Zenith: the best creature whose
    mana value X this pool affords. Returns (target, cost, pay) or None.
    A target below `tutor_floor` (6) priority is not worth the card.

    SHARED SINCE §0z213 (moved from trostani unchanged): azusa's Chord
    calls it, with `convoke_pool`'s units. The ranking is the cards' CAST
    priority, the order the pilot casts them from hand -- a judgement made
    for trostani's list and read here as it stands."""
    if card.name == "Chord of Calling":
        base, any_colour = {"G": 3}, True
    else:
        base, any_colour = {"G": 1}, False
    floor = g.cfg.get("tutor_floor", 6)
    # The floor before the sort, so a card below it is never ranked.
    pool = sorted((c for c in g.library if c.is_creature
                   and c.priority >= floor
                   and (any_colour or "G" in colours_of(c))),
                  key=lambda c: (c.priority, c.mv), reverse=True)
    names = fetch_order(g, X_SEARCH[card.name])
    if names:                                                   # §0z391
        pool.sort(key=lambda c: names.index(c.name) if c.name in names
                  else len(names))
    for c in pool:
        cost = dict(base)
        x = int(c.free_mv)
        if x:
            cost["gen"] = x
        pay = can_pay(cost, units)
        if pay is not None:
            return c, cost, pay
    return None


def x_cost(card, cost: dict, x: int) -> dict:
    """`cost` (a card's cost as the engine prices it, its {X} carried as
    `x_pips` generic) with that X replaced by `x`."""
    out = dict(cost)
    out["gen"] = max(0, cost.get("gen", 0) - card.x_pips) + x
    if not out["gen"]:
        del out["gen"]
    return out


def largest_x(card, cost: dict, units, ok=None, floor=None):
    """THE X A PILOT PAYS (item 45, §0z248): the largest X this pool affords
    for `card`, NEVER BELOW ITS MODELLED X (`card.x_pips`, the fixed X every
    deck used before) -- so the card is castable exactly when it was, and is
    only ever cast bigger. None if the modelled X is not affordable, or `ok`
    refuses it.

    `ok(x)` is the caller's own limit on X (Genesis Wave's reveal and the
    decking guard), and is assumed monotone: if it refuses X it refuses every
    bigger X. Affordability is monotone too, so this is a bisection over
    `can_afford`, which builds no payment (§0z147). A ONE-SHOT RULE: which X
    is worth paying, and what else the mana could have cast, is the caller's
    judgement, said where each card calls this.

    `floor` overrides the modelled X as the smallest X considered: The
    Meathook Massacre's rule may pay 0 or 1 (`meathook_x_ok`), where the
    old fixed X was 2."""
    floor = card.x_pips if floor is None else floor
    if not can_afford(x_cost(card, cost, floor), units):
        return None
    if ok is not None and not ok(floor):
        return None
    lo = floor
    hi = floor + max(0, len(units) - sum(x_cost(card, cost, floor).values()))
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if (can_afford(x_cost(card, cost, mid), units)
                and (ok is None or ok(mid))):
            lo = mid
        else:
            hi = mid - 1
    return lo


def spell_mastery(g) -> bool:
    """"Spell mastery -- If there are two or more instant and/or sorcery
    cards in your graveyard": ONE function for every card that reads it
    (§0z211), where lorehold held two copies of the expression and azusa's
    Animist's Awakening would have been a third (§0u). Read on resolution,
    when the spell itself is on the stack and not yet in the graveyard."""
    return sum(1 for c in g.graveyard
               if c.types & OPP.INSTANT_SORCERY) >= 2


def crn_shuffle(g, name: str, seq: list) -> None:
    if not g.cfg.get("crn_streams", True):
        g.rng.shuffle(seq)
        return
    g.crn.shuffle(name, seq)


# ----------------------------------------------------------------------------
# Mana
# ----------------------------------------------------------------------------

class Converts(frozenset):
    """A unit of a pool that turns mana into other mana (§0z403): a Signet
    ("{1}, {T}: Add {W}{B}.": no mana of its own, `plain` None) or a filter
    land ("{T}: Add {C}." or "{W/B}, {T}: Add {W}{W}, {W}{B}, or {B}{B}.").

    It is ONE unit, which is what it adds to what you can spend. `needs` is
    what may feed it (None: any mana), `outs` the two colour sets that come
    out, one in its own place and one in the place of the unit that fed it
    (`_can_convert`); an empty one is Opal Palace's, which makes one mana. As
    a set it is every colour it can make: what a reader that only asks "could
    this make {W}" sees."""
    __slots__ = ("needs", "outs", "plain")

    def __new__(cls, needs, outs, plain=None):
        u = super().__new__(cls, outs[0] | outs[1] | (plain or frozenset()))
        u.needs, u.outs, u.plain = needs, outs, plain
        return u


class Only(frozenset):
    """A unit whose better colours pay for some spells only (§0z403): Cavern
    of Souls, Plaza of Heroes. As a set, what it makes for anything; `rich`,
    what it makes for a card `test` takes (`for_card`). `marks`: what it pays
    for can't be countered."""
    __slots__ = ("rich", "test", "marks")

    def __new__(cls, plain, rich, test, marks=False):
        u = super().__new__(cls, plain)
        u.rich, u.test, u.marks = rich, test, marks
        return u


class OneOf(frozenset):
    """A unit of a source that makes several mana of any ONE colour (§0z403):
    Sanctum Weaver, The Legend of Kyoshi, a Treasure under Goldspan Dragon --
    or, `differ`, two of DIFFERENT colours: Component Pouch. The units of one
    `key` are one tap of it, and take their colours together (`_one_tap`)."""
    __slots__ = ("key", "differ")

    def __new__(cls, colours, key, differ=False):
        u = super().__new__(cls, colours)
        u.key, u.differ = key, differ
        return u


def named_floats(units, pay) -> None:
    """A floating mana whose sibling this payment took for a pip has that
    pip's colour now: a Weaver's three are three of ONE colour (`OneOf`)."""
    made = getattr(pay, "made", None)
    if not made or not any(type(u) is OneOf for u in units):
        return
    keys = {id(units[i].key) for i in [*pay, *pay.also] if type(units[i]) is OneOf}
    for i, (u, o) in enumerate(zip(units, units.owners)):
        if type(u) is OneOf and id(u.key) in keys and i in made \
                and type(o) is Floated and not o.used:
            o.unit = made[i]


class Floated:
    """One mana in your pool whose source is tapped already (106.4): the other
    half of a Sol Ring, of a Karoo, of a Signet. It owns its unit in the pools
    `available_mana` builds, and spending it (`tapped`) takes it out."""
    __slots__ = ("g", "unit", "used")
    card = Card(name="floating mana", types=frozenset())

    def __init__(self, g, unit):
        self.g, self.unit, self.used = g, unit, False

    @property
    def tapped(self):
        return self.used

    @tapped.setter
    def tapped(self, v):
        if v and not self.used:
            self.used = True
            self.g.floated = [f for f in self.g.floated if f is not self]
            self.g.m["float_spent"] += 1


class ManaUnits(list):
    """A mana pool that remembers where each unit came from.

    A plain `list[frozenset]` is what every engine has passed around since the
    beginning, and it forgets the two things a correct payment needs: WHICH
    permanent produced each unit, and how much we would rather not tap it. So
    `can_pay` chose a colour-correct assignment and `spend` -- handed those
    exact indices -- used only their count. §0z8.

    Subclassing `list` rather than changing the signature of `available_mana`
    is what keeps all six engines' `units = available_mana(g)` call sites
    working untouched, and it degrades safely: `units + [something]` yields a
    pool whose extra entries have NO owner, which is exactly what a Treasure
    or Castle Garenbrig's restricted mana is -- the caller taps those itself.
    """
    __slots__ = ("owners", "weights", "surplus", "spell")

    def __init__(self, units=(), owners=None, weights=None, surplus=True,
                 spell=None):
        super().__init__(units)
        self.spell = spell        # the card this pool pays for (`for_card`)
        self.owners = list(owners) if owners is not None else [None] * len(self)
        self.weights = (list(weights) if weights is not None
                        else [(9, 0, 0)] * len(self))
        # False = honour the assignment but leave the CHOICE of
        # assignment exactly as it was. See §0z8.
        self.surplus = surplus

    # An appended unit is OWNERLESS -- nothing on the battlefield taps for a
    # Treasure or for Castle Garenbrig's restricted pool, the caller handles
    # those itself -- and carries the highest reluctance, so a tie is broken
    # toward spending REAL mana first. That is what every caller wants: a
    # Treasure is one-shot and a land is not.
    FOREIGN = (9, 0, 0)

    def __add__(self, other):
        return ManaUnits(list(self) + list(other),
                         self.owners + [None] * len(other),
                         self.weights + [self.FOREIGN] * len(other),
                         surplus=self.surplus)

    # THE PARALLEL LISTS MUST SURVIVE IN-PLACE MUTATION. `lorehold.main_phase`
    # does `units.extend(...)` to add its Treasures, which on a plain list is
    # unremarkable and here would leave `weights` shorter than `self` -- an
    # IndexError inside can_pay, and it fired the first time this ran. Every
    # mutator that can grow the pool pads the other two.
    def append(self, unit):
        super().append(unit)
        self.owners.append(None)
        self.weights.append(self.FOREIGN)

    def extend(self, units):
        for u in units:
            self.append(u)

    def __iadd__(self, other):
        self.extend(other)
        return self

    def insert(self, i, unit):
        super().insert(i, unit)
        self.owners.insert(i, None)
        self.weights.insert(i, self.FOREIGN)

    # ... and every mutator that can SHRINK it, for the same reason.
    # `engine.activations` pops consumed units out of the pool so its
    # Skullclamp loop cannot spend the same mana twice; a pop that moved only
    # `self` would leave every later index pointing at the wrong owner, which
    # is silent rather than loud.
    def pop(self, i=-1):
        self.owners.pop(i)
        self.weights.pop(i)
        return super().pop(i)

    def __delitem__(self, i):
        super().__delitem__(i)
        del self.owners[i]
        del self.weights[i]

    def remove(self, unit):
        self.__delitem__(super().index(unit))

    def clear(self):
        super().clear()
        self.owners.clear()
        self.weights.clear()


class Payment(list):
    """`can_pay`'s answer: the unit indices it chose, CARRYING THE COST they
    pay (§0z115). A painland hurts only when it pays a coloured pip, and
    which pip a unit paid is recoverable only from the cost
    (`pip_assignment`), so the cost travels with the payment to `spend`,
    which charges it once (`charged`). A plain list -- a slice, a filtered
    copy -- carries nothing, and its caller charges explicitly."""
    __slots__ = ("cost", "charged", "made", "also", "covers")

    def __init__(self, used=(), cost=None, made=None, also=()):
        super().__init__(used)
        self.cost = cost
        self.charged = cost is None
        self.made = made or {}         # index: what a Converts put there
        self.also = also               # tapped too, and paying nothing
        self.covers = None             # the spell a Cavern's mana paid for

    def keep(self, want) -> "Payment":
        """The part of it an engine hands to `spend` (the indices `want`
        takes), its caller charging the whole (`charge_coloured_pain`)."""
        part = Payment([i for i in self if want(i)], None, self.made, self.also)
        part.covers = self.covers
        return part


def for_card(units, card):
    """The pool as `card` sees it: a Cavern of Souls or Plaza of Heroes that
    may pay for it makes any colour (§0z403). The same indices and owners, so
    a payment from it is one from `units`."""
    at = card is not None and [i for i, u in enumerate(units)
                               if type(u) is Only and u.test(card)]
    if not at:
        return units
    out = ManaUnits(units, getattr(units, "owners", None),
                    getattr(units, "weights", None),
                    getattr(units, "surplus", True), card)
    for i in at:
        out[i] = Only(units[i].rich, units[i].rich, units[i].test, units[i].marks)
    return out


def _covered(pay, units) -> None:
    """A Cavern that may pay for this spell does, whatever else could: "that
    spell can't be countered". It takes the place of the last mana picked."""
    if units.spell is None or not pay:
        return
    at = next((i for i, u in enumerate(units)
               if type(u) is Only and u.marks and u.test(units.spell)), None)
    if at is None:
        return
    if at not in pay:
        k = next((k for k in range(len(pay) - 1, -1, -1)
                  if pay[k] not in pay.made), None)
        if k is None or at in pay.also:
            return
        pay[k] = at
    pay.covers = units.spell


def _can_convert(cost, units, weights=None):
    """`can_pay` for a pool that holds a `Converts`: a `Payment`, or None.

    A Signet adds one mana and decides TWO of them: the {1} that fed it is
    gone and {W}{B} is there. So a payment is a choice of which converters run
    and what feeds each, and then `_can_pay` on the pool they leave. The
    pilot's order, and the first that pays: no filter land while the lands
    do; the FEWEST Signets that leave a mana to feed the others (one floating
    does); fed by the mana this cost, then the hand, wants least; and of
    those the one that leaves the least floating."""
    total = sum(cost.values())
    n = len(units)
    if total > n:
        return None
    owners = getattr(units, "owners", None) or [None] * n
    if weights is None:
        weights = getattr(units, "weights", None) or [ManaUnits.FOREIGN] * n
    conv = [i for i, u in enumerate(units) if type(u) is Converts]
    rocks = [i for i in conv if units[i].plain is None]
    lands = [i for i in conv if units[i].plain is not None]
    real = n - len(rocks)
    if total and not real:
        return None                          # a Signet needs its {1}
    for c in COLORS:                         # no payment makes a colour up
        need = cost.get(c, 0)
        if need and need > sum(
                (c in u.outs[0]) + (c in u.outs[1]) if type(u) is Converts
                else c in u for u in units):
            return None
    base = [u.plain if type(u) is Converts else u for u in units]
    surplus = getattr(units, "surplus", True)
    kind = {i: (id(units[i]), weights[i]) for i in conv}
    seen = set()

    def dread(i, pool):
        w = weights[i]
        return (owners[i] is None, w[0] == PAINFUL_RANK,
                sum(cost.get(c, 0) for c in pool[i]), w[1], len(pool[i]), w)

    def state(todo, pool, fed):
        """What can still come of it: the mana by the taps that made it, and
        the converters to run. Two Dimir Signets are one question."""
        taps = [sorted(_mask(pool[i]) for i in g) for g in _groups(fed)]
        mine = {i for pair in fed for i in pair}
        alone = [(_mask(pool[i]), weights[i], owners[i] is None)
                 for i in range(n) if i not in mine and i not in todo]
        return (tuple(sorted(map(tuple, taps))), tuple(sorted(alone)),
                tuple(sorted(kind[i] for i in todo)))

    def runs(todo, pool, made, fed):
        """Every pool the converters `todo` can leave, each once."""
        if fed:
            key = state(todo, pool, fed)
            if key in seen:
                return
            seen.add(key)
        if not todo:
            yield pool, made, fed
            return
        alike = set()
        for i in todo:
            if kind[i] in alike:
                continue
            alike.add(kind[i])
            u, rest = units[i], [j for j in todo if j != i]
            tried = set()
            for j in sorted((j for j in range(n) if j != i and j not in todo
                             and pool[j] is not None), key=lambda j: dread(j, pool)):
                if pool[j] in tried or (u.needs is not None
                                        and not u.needs & pool[j]):
                    continue
                tried.add(pool[j])
                p = list(pool)
                p[i], p[j] = u.outs[0], u.outs[1] or None
                yield from runs(rest, p, {**made, i: p[i], j: p[j]},
                                [*fed, (i, j)])
    fewest = max(0, min(len(rocks), total - real + 1))
    order = [*range(fewest, len(rocks) + 1), *range(fewest - 1, -1, -1)]
    for k_land in range(len(lands) + 1):
        for k in order:
            best = None
            least = max(0, k + k_land + 1 - total) if k + k_land else 0
            for some, filters in product(_unlike(rocks, k, kind),
                                         _unlike(lands, k_land, kind)):
                for pool, made, fed in runs([*some, *filters], base, {}, []):
                    live = [i for i in range(n) if pool[i] is not None]
                    used = _can_pay(cost, ManaUnits(
                        [pool[i] for i in live], [owners[i] for i in live],
                        [weights[i] for i in live], surplus))
                    if used is None:
                        continue
                    used = [live[i] for i in used]
                    also = _run_with(used, fed)
                    if any(owners[i] is None for i in also):
                        continue             # a Treasure's engine would not see it
                    if best is None or len(also) < len(best.also):
                        keep = set(used) | set(also)
                        best = Payment(used, cost, {i: c for i, c in made.items()
                                                    if i in keep}, also)
                        if len(also) <= least:
                            return best
            if best is not None:
                return best
    return None


_MASKS = {None: 0, **{frozenset(c for b, c in enumerate(COLORS) if m >> b & 1): m
                      for m in range(1 << len(COLORS))}}


def _mask(colours) -> int:
    """A set of colours as a number (they sort)."""
    return _MASKS[colours]


def _unlike(which, k, kind):
    """The ways to choose `k` of them that are not one way twice."""
    seen = set()
    for some in combinations(which, k):
        key = tuple(sorted(kind[i] for i in some))
        if key not in seen:
            seen.add(key)
            yield some


def _groups(fed) -> list:
    """The converters that ran and their sources, by the chain that joins them."""
    groups = []
    for pair in fed:
        joined = set(pair)
        for g in [g for g in groups if g & joined]:
            joined |= g
            groups.remove(g)
        groups.append(joined)
    return groups


def _run_with(used, fed) -> list:
    """What taps besides `used`: a converter that ran is tapped with the
    source that fed it, and what fed that one."""
    paid = set(used)
    return sorted(i for g in _groups(fed) if g & paid for i in g - paid)


def leftovers(units, pay) -> list:
    """The mana a payment's taps made and the payment does not take: the other
    units of every source it tapped (106.4)."""
    owners = getattr(units, "owners", None)
    if owners is None or len(owners) != len(units):
        return []
    paid = set(pay)
    made = getattr(pay, "made", {})
    also = set(getattr(pay, "also", ()))
    taps = {id(owners[i]) for i in paid | also if owners[i] is not None}
    left = [made.get(i, units[i]) for i, o in enumerate(owners)
            if i not in paid and o is not None and id(o) in taps]
    return [u for u in left if u]        # None: an Opal Palace ate it


def converts(units) -> tuple:
    """(does the pool hold a `Converts`, does it hold a `OneOf`)"""
    conv = one = False
    for u in units:
        if type(u) is Converts:
            conv = True
        elif type(u) is OneOf:
            one = True
    return conv, one


def _solve(cost, units, weights, conv):
    if conv:
        return _can_convert(cost, units, weights)
    used = _can_pay(cost, units, weights)
    return None if used is None else Payment(used, cost)


def _one_tap(cost, units, weights, conv, pay):
    """`pay`, found as if every mana of a `OneOf` source had a colour of its
    own, or the payment there is when each source names ITS colour: None if
    there is none. What it leaves floating is of the colour named."""
    taps = {}
    for i, u in enumerate(units):
        if type(u) is OneOf:
            taps.setdefault(id(u.key), []).append(i)
    feeds = {c for u in units if type(u) is Converts and u.needs for c in u.needs}
    if not feeds:
        pip_of = {i: c for i, c in pip_assignment(cost, pay) if i not in pay.made}
        made, fits = {}, True
        for at in taps.values():
            mine = [pip_of[i] for i in at if i in pip_of]
            if not mine:
                continue
            u = units[at[0]]
            if len(set(mine)) != (len(mine) if u.differ else 1):
                fits = False
                break
            rest = u - set(mine) if u.differ else frozenset(mine[:1])
            made.update({i: frozenset(pip_of[i]) if i in pip_of else rest
                         for i in at})
        if fits:
            pay.made = {**made, **pay.made}
            return pay
    want = [c for c in COLORS if cost.get(c) or c in feeds]
    alike = {}                      # ten Treasures are one question, not ten
    for at in taps.values():
        u = units[at[0]]
        alike.setdefault((len(at), frozenset(u), u.differ), []).append(at)
    ways = []
    for (n, can, differ), groups in alike.items():
        named = [[frozenset(c)] + [can - {c} if differ else frozenset(c)] * (n - 1)
                 for c in want if c in can] or [[can] * n]
        ways.append([list(zip(groups, pick)) for pick in
                     combinations_with_replacement(named, len(groups))])
    for choice in product(*ways):
        made = {i: c for way in choice for at, named in way
                for i, c in zip(at, named)}
        got = _solve(cost, ManaUnits([made.get(i, u) for i, u in enumerate(units)],
                                     units.owners, units.weights, units.surplus),
                     weights, conv)
        if got is not None:
            got.made = {**made, **got.made}
            return got
    return None


def can_afford(cost: dict, units: list[frozenset]) -> bool:
    """`can_pay(cost, units) is not None`, EXACTLY, without building the
    payment (§0z147).

    Whether a cost can be paid is decided by `_can_pay`'s coloured pips and
    one count; the generic assignment after them -- the supply snapshot, the
    per-unit keys, the sort -- never fails once that count passes, and it
    is most of the solver's work. A `main_phase` asks it of every card in
    hand on every pass and casts one, so a caller that needs only the yes
    or no asks this, and prices the card it actually casts with `can_pay`.
    """
    conv, one = converts(units)
    if conv or one:
        return can_pay(cost, units) is not None
    return _can_pay(cost, units, afford_only=True) is not None


def can_pay(cost: dict, units: list[frozenset],
            weights: Optional[list] = None) -> Optional[list[int]]:
    """`_can_pay`, with its answer wrapped as a `Payment` (§0z115)."""
    conv, one = converts(units)
    pay = _solve(cost, units, weights, conv)
    if one and pay is not None:
        pay = _one_tap(cost, units, weights, conv, pay)
    if pay is not None and getattr(units, "spell", None) is not None:
        _covered(pay, units)
    return pay


def _reassign(color, cost, used, remaining, units, lw) -> Optional[int]:
    """No unit left makes `color`: may the pips paid so far (`used`, in pip
    order) pass theirs along? A {W/U} land took the {W} and a {W/B} land is
    left for the {U}: they trade (§0z403). The unit this pip gets, in
    `remaining` for its caller to take, and `used` rewritten by the fewest
    trades. None is a proof: where a payment exists, a chain of trades does."""
    pips = [c for c in COLORS for _ in range(cost.get(c, 0))]
    wanted_by = {i: None for i in used if color in units[i]}
    todo = list(wanted_by)
    for held in todo:                        # breadth first: `todo` grows
        c = pips[used.index(held)]
        free = [i for i in remaining if c in units[i]]
        if not free:
            for i in used:
                if i not in wanted_by and c in units[i]:
                    wanted_by[i] = held
                    todo.append(i)
            continue
        new = min(free, key=lambda i: lw[i])
        remaining.remove(new)
        while held is not None:
            used[used.index(held)] = new
            new, held = held, wanted_by[held]
        remaining.append(new)
        return new
    return None


def _can_pay(cost: dict, units: list[frozenset],
             weights: Optional[list] = None,
             afford_only: bool = False) -> Optional[list[int]]:
    """The payment solver: greedy, and a matching where greed fails.

    `units` is a list of colour-sets, one entry per available mana. Returns the
    indices consumed, or None. Coloured pips are assigned before generic, and
    within a pip the most *constrained* source is spent first.

    SCARCITY, added 2026-09-11 (§0z8). Paying generic used to take "the least
    flexible leftovers", which is right about DUALS -- keep the flexible
    sources -- and blind about SCARCITY, because a Plains and an Island are
    both one colour and the tie therefore broke on board order. With one
    Plains and two Islands, paying {2} spent the Plains, and a white card in
    hand became uncastable for no reason anyone chose. Generic is now paid
    from the MOST PLENTIFUL colour first: for each candidate, score its rarest
    colour by how many units COULD PRODUCE IT AT THE START OF THIS PAYMENT,
    and spend the highest score first. That count is a snapshot on purpose and
    must not be decremented as picks are taken — see the note at the loop. No lookahead into the hand is needed -- "do not spend
    your last white source on a generic cost" is right whatever you hold.

    `weights` is an optional per-unit "reluctance to spend", used ONLY to
    break ties that colour and scarcity leave open. It is what preserves
    `spend`'s long-standing tap order -- lands before mana rocks before mana
    creatures, so a dork can still attack -- now that the assignment made here
    is the one actually tapped. Without it, honouring the assignment would
    silently discard that policy. `available_mana` supplies it.
    """
    # CAN THIS COST BE PAID AT ALL, asked before anything is built. A cost of
    # N mana needs N units however they are coloured, so a hand holding an
    # eight-drop on turn three answers this in one comparison instead of
    # building a candidate list per pip and discovering it at the generic
    # check. `main_phase` asks every card in hand on every pass of its casting
    # loop, so the unaffordable ones are the common case, not the rare one.
    # EXACT, not a heuristic: it can only reject costs the loops below would
    # also have rejected -- they never pay a pip from nothing.
    if sum(cost.values()) > len(units):
        return None

    # "CAN IT BE PAID" WITHOUT THE GREEDY, WHEN THE GREEDY CANNOT MATTER
    # (§0z147). The coloured loop below fails a colour only when no unit left
    # can make it, and a unit is taken only by a pip of a colour it makes. If
    # no unit makes TWO of the colours this cost needs, no pip can take a unit
    # another colour wanted, so each colour succeeds exactly when enough
    # units make it -- and what is left for generic is the rest. That is the
    # loop's answer, counted instead of played; a unit making two needed
    # colours (a dual paying a two-colour cost) falls through to the loop.
    # The placeholder returned is not a payment: only `can_afford` asks.
    if afford_only:
        pips = [(c, cost[c]) for c in ("W", "U", "B", "R", "G", "C")
                if cost.get(c, 0) > 0]
        have = dict.fromkeys([c for c, _ in pips], 0)
        shared = False
        for u in units:
            hit = None
            for c, _ in pips:
                if c in u:
                    if hit is not None:
                        shared = True
                        break
                    hit = c
            if shared:
                break
            if hit is not None:
                have[hit] += 1
        if not shared:
            taken = 0
            for c, n in pips:
                if have[c] < n:
                    return None
                taken += n
            return None if cost.get("gen", 0) > len(units) - taken else []

    remaining = list(range(len(units)))
    used: list[int] = []
    if weights is None:
        weights = getattr(units, "weights", None)
    # Tolerant of a short list as well as of none at all: a caller that built
    # its own pool gets the neutral weight rather than an IndexError, so a
    # missing weight degrades to the old tie-break instead of a crash.
    if weights:
        def w(i):
            return weights[i] if i < len(weights) else ManaUnits.FOREIGN
    else:
        def w(i):
            return 0

    # A SECOND UNIT FROM AN ALREADY-TAPPED PERMANENT IS FREE, and forgetting
    # that was the one real regression this change introduced. Crypt Ghast
    # makes a Swamp produce two units; Sol Ring, the bounce lands and Temple
    # of the False God do the same. The old count-based `spend` PACKED them
    # implicitly -- it decremented by the source's full amount, so one tap
    # covered two -- and honouring an assignment that had spread its picks
    # across two Swamps taps both and wastes a unit of each. Measured on
    # Karlov (the Crypt Ghast deck) at -1.69 mana a game before this.
    #
    # So selection is iterative rather than a single sort: a candidate whose
    # owner is ALREADY being tapped costs nothing extra and is taken first.
    owners = getattr(units, "owners", None)
    used_owners: set = set()

    def owner_free(i):
        if owners is None or i >= len(owners) or owners[i] is None:
            return 1
        return 0 if id(owners[i]) in used_owners else 1

    def take(i):
        remaining.remove(i)
        used.append(i)
        if owners is not None and i < len(owners) and owners[i] is not None:
            used_owners.add(id(owners[i]))

    # `len(units[i])` and `w(i)` are fixed for the whole call and both loops
    # below want them, so they are built once here rather than once per pip
    # per candidate. Pure hoisting: the tuples are the same tuples.
    lw = [(len(units[i]), w(i)) for i in range(len(units))]

    for color in ("W", "U", "B", "R", "G", "C"):
        need = cost.get(color, 0)
        for _ in range(need):
            # free mana first, then the least flexible source that works,
            # then the cheapest one to lose among those
            best = key = None
            for i in remaining:
                if color in units[i] and (best is None or lw[i] < key[1]
                                          or used_owners):
                    k = (owner_free(i) if used_owners else 1, lw[i])
                    if best is None or k < key:
                        best, key = i, k
            if best is None:
                best = _reassign(color, cost, used, remaining, units, lw)
                if best is None:
                    return None
                if owners is not None:
                    used_owners.update(id(owners[i]) for i in used
                                       if i < len(owners) and owners[i] is not None)
            take(best)

    gen = cost.get("gen", 0)
    if gen > len(remaining):
        return None
    # Every path below pays `gen` from `remaining` and cannot fail, so the
    # answer to "can it be paid" is settled here (`can_afford`, §0z147).
    if afford_only:
        return used

    if not getattr(units, "surplus", True):
        # Assignment-only mode: the old CHOICE, but still packed by owner so
        # a multi-unit source is not half-wasted.
        for _ in range(gen):
            best = min(remaining, key=lambda i: (owner_free(i), len(units[i])))
            take(best)
        return used

    # SURPLUS, NOT SCARCITY, and the difference was measured rather than
    # reasoned. Ranking by scarcity alone -- "spend the colour you have most
    # of" -- preserves the RAREST colour, which is wrong whenever the rare
    # colour is not the one the deck needs: on a Karlov list skewed toward
    # Swamps it hoarded the odd Plains and burned the black sources its own
    # {B}{B} costs wanted, and cost 0.0118 win rate at six lands skewed.
    #
    # What matters is supply RELATIVE TO DEMAND. `weights` carries, per unit,
    # how many coloured pips the cards in hand still want of its colours, so
    # surplus is supply minus that. Spend the biggest surplus first.
    supply: dict = {}
    for i in remaining:
        for c in units[i]:
            supply[c] = supply.get(c, 0) + 1

    # THE KEY IS ALMOST ALL CONSTANT, AND IT USED TO BE REBUILT PER PIP PER
    # UNIT. `supply` is a snapshot (see the note below), `len(units[i])` and
    # `w(i)` are fixed for the call, so the ONLY part of this key that changes
    # between picks is `owner_free(i)` -- which is 0 or 1. Building the rest
    # once per unit instead of once per unit per pip is what the loop below
    # does, and it is why `generic_key` no longer exists as a per-comparison
    # function.
    #
    # THIS IS A PURE SPEEDUP AND THE ORDERING IS UNCHANGED, which is the only
    # thing that could make it a behaviour change. `(owner_free, static)` and
    # the old `(owner_free, -surplus, len, w)` order identically -- tuple
    # comparison is lexicographic either way -- and a stable sort followed by
    # "first un-taken entry, preferring owner_free == 0" selects exactly what
    # repeated `min(remaining, key=...)` selected, including its tie-break:
    # `min` returns the FIRST minimal element in iteration order, `remaining`
    # is in increasing index order, and `sorted` is stable. Proved rather than
    # argued -- all six decks come back bit-identical against a HEAD worktree.
    # Two units with the SAME colour set have the same rarest-colour supply,
    # and a green deck's twenty Forests are all `frozenset({"G"})` -- the same
    # object, even. Memoising on the colour set turns one scan per unit into
    # one scan per DISTINCT colour set.
    rarest: dict = {}
    static: dict[int, tuple] = {}
    for i in remaining:
        src = units[i]
        have = rarest.get(src)
        if have is None:
            have = rarest[src] = min((supply[c] for c in src), default=0)
        n_colours, wi = lw[i]
        want = wi[1] if isinstance(wi, tuple) and len(wi) > 1 else 0
        # A SOURCE THAT HURTS IS SPENT LAST, ahead of surplus (§0z113).
        # Ancient Tomb's two {C} are two units of supply, so the surplus rule
        # read it as the most plentiful colour on a small board and spent it
        # -- for 2 life and a wasted {C} -- on a {1} a Plains could pay. The
        # flag is 0 for every other unit, so no other pool is reordered.
        hurts = 1 if isinstance(wi, tuple) and wi and wi[0] == PAINFUL_RANK \
            else 0
        static[i] = (hurts, -(have - want), n_colours, wi)

    # `supply` IS A SNAPSHOT OF THE START OF THIS PAYMENT, AND DELIBERATELY SO.
    # It is built once above and NOT decremented as picks are taken, which
    # reads like an oversight — `take` shrinks `remaining` on every pick, so
    # from the second pick on, `supply` counts units already spent.
    #
    # DECREMENTING IT IS A REGRESSION, measured rather than argued. One Plains
    # and three Mountains, paying {3}:
    #
    #   snapshot   W=1 R=3, W=1 R=3, W=1 R=3   -> Mountain, Mountain, Mountain
    #              the Plains survives.
    #   running    W=1 R=3, W=1 R=2, W=1 R=1   -> Mountain, Mountain, TIE
    #              and the tie falls through -surplus, len(units) and the
    #              weight to the order the lands happen to sit in. Board order
    #              decides it, which is the §0z8 defect coming back in the one
    #              function §0z8 exists to fix.
    #
    # The running count degrades exactly as the payment eats the plentiful
    # colour, so the last pip of a big generic cost is always the one at risk.
    # What the rank is FOR is "how replaceable is this unit across the whole
    # payment", and that question is asked once, about the position you are
    # paying from -- not re-asked against a pool you are halfway through
    # spending. `tests/test_mana_colour.py` pins both cases.
    order = sorted(remaining, key=static.__getitem__)
    taken: set = set()
    for _ in range(gen):
        first = pick = None
        for i in order:
            if i in taken:
                continue
            if first is None:
                first = i
            # All owner_free == 0 entries sort ahead of all owner_free == 1
            # entries, so the first one found IS the minimum; everything after
            # it can only be worse on the leading element of the key.
            if owner_free(i) == 0:
                pick = i
                break
        if pick is None:
            pick = first
        taken.add(pick)
        take(pick)
    return used


def castable_modes(card: Card, base_cost: dict):
    """Every way a card can be cast: (cost, tag, preference), printed first.

    KNOWN_ISSUES §1b — "cards can only have one cost" — is really TWO
    problems, and `alt_costs` only ever solved one of them.

    A card's alternatives are not all of a kind. Some are CHEAPER AND WORSE:
    Overlord of the Hauntwoods' Impending 4 deploys it for {1}{G}{G} instead
    of {3}{G}{G} and it is a noncreature enchantment for four turns. Some are
    just A DIFFERENT ROUTE to the same thing: Revitalizing Repast's hybrid pip
    is {B} or {G}, and neither is better. And some are DEARER AND BETTER:
    Mizzix's Mastery is {3}{R} to copy one instant or sorcery from the
    graveyard and {5}{R}{R}{R} to copy EVERY one.

    `alt_costs` was consulted only when the printed cost was unaffordable,
    which is right for the first two kinds and exactly backwards for the
    third. So overload could not be expressed at all and lived instead as a
    hand-written `if card.script == "mastery"` in `lorehold.main_phase`, with
    its cost typed out a second time -- the §0u shape, and precisely the
    "patching instances instead of closing the category" that §1b predicted.

    PREFERENCE closes it. Every mode carries one: the printed cost is 0.0, a
    two-tuple alternative defaults to **-1.0** (cheaper-and-worse, today's
    fallback behaviour, so nothing existing moves), and a dearer-and-better
    mode declares a positive one. The policy takes the best AFFORDABLE mode
    rather than the first one that fits.

    A keyword's ways (kicker, evoke, convoke, §0z393) are added by `_ways`,
    when `choose_mode` is handed the game; their tag is a tuple.

    Ties break toward the CHEAPEST, which is what makes a hybrid pip work
    without any preference at all: {B} and {G} are both preference 0 and both
    cost one, so whichever the pool can actually pay wins.
    """
    modes = [(base_cost, None, 0.0)]
    off = card.cost.get("gen", 0) - base_cost.get("gen", 0)
    for entry in card.alt_costs:
        cost, tag = entry[0], entry[1]
        if off:      # a reduction or a tax is on the spell, 601.2f (§0z400)
            cost = {**cost, "gen": max(0, cost.get("gen", 0) - off)}
        pref = entry[2] if len(entry) > 2 else -1.0
        modes.append((cost, tag, pref))
    return modes


def _ways(card, base_cost, units, g):
    """`castable_modes`, and the ways its keywords add (§0z393)."""
    modes = castable_modes(card, base_cost)
    if g is not None and g.kw is not None:
        return KW.modes(g, card, base_cost, modes, units)
    return modes


def hybrid_pips(card: Card, colour: str) -> int:
    """How many `colour` pips a card's MANA COST has, counting hybrid pips.

    Hybrid is written as the printed cost plus `alt_costs` tagged "hybrid"
    (Revitalizing Repast, Lurrus), which is right for PAYING and wrong for
    anything that reads the cost itself: a {W/B} pip is white AND black
    (CR 107.4e: "a hybrid mana symbol is all of its component colors"; 700.5),
    so {1}{W/B}{W/B} is two devotion to white. The most
    `colour` any hybrid spelling of the cost carries is that count. Only
    "hybrid" modes are read -- Impending and overload are other costs, not
    other spellings of this one. (§0z52)
    """
    n = card.cost.get(colour, 0)
    for entry in card.alt_costs:
        if entry[1] == "hybrid":
            n = max(n, entry[0].get(colour, 0))
    return n


def choose_mode(card: Card, base_cost: dict, units, g=None):
    """The best affordable mode. Returns (cost, tag, pay_idx) or None.

    THE ONE PLACE THIS DECISION IS MADE, for all six engines. Before §0z20 it
    was made in `engine.main_phase` and nowhere else, so the other five
    engines silently ignored `alt_costs` -- a card with a second cost put into
    the Karlov or Tivit list would have been cast at its printed cost with no
    error and no way to notice. `check_alt_cost_coverage` now raises on that.
    """
    best = None
    units = for_card(units, card)
    for cost, tag, pref in _ways(card, base_cost, units, g):
        pay = can_pay(cost, units)
        if pay is None:
            continue
        key = mode_key(cost, pref)
        if best is None or key > best[0]:
            best = (key, cost, tag, pay)
    if best is None:
        return None
    if g is not None and g.kw is not None:
        KW.chose(g, card, best[2])
    return best[1], best[2], best[3]


def mode_key(cost: dict, pref: float) -> tuple:
    """How affordable modes rank: preference, then the cheapest. ONE key for
    `choose_mode` and `choose_mode_cost`, so the two cannot rank apart."""
    return (pref, -sum(cost.values()))


def choose_mode_cost(card: Card, base_cost: dict, units, g=None):
    """`choose_mode` without the payment: (cost, tag) of the mode it would
    choose, or None (§0z147). For a caller that prices only the card it
    casts; `choose_mode` keeps pricing every mode in one pass, which is the
    cheaper shape when the payment is wanted."""
    best = None
    units = for_card(units, card)
    for cost, tag, pref in _ways(card, base_cost, units, g):
        if not can_afford(cost, units):
            continue
        key = mode_key(cost, pref)
        if best is None or key > best[0]:
            best = (key, cost, tag)
    if best is None:
        return None
    if g is not None and g.kw is not None:
        KW.chose(g, card, best[2])
    return best[1], best[2]


def lazy_pay_of(mode_cost: dict, pool, pools: Optional[dict] = None,
                slot: int = 1):
    """A `pay_of` for a main phase that prices only the card it casts
    (§0z149; azusa's since §0z147). An option is `(card, pay, ...)`, or its
    payment sits at `slot`; one whose payment is None is priced on first
    use, once, from `mode_cost[id(card)]`
    against the pool it was found affordable in -- `pools[id(card)]`, else
    `pool` -- and one that carries a payment returns it. It is the payment
    `choose_mode` would have built: `choose_mode_cost` picks `choose_mode`'s
    mode (`tests/test_payment_shortcuts.py` C) and `can_pay` is a function of
    the cost and the pool, so the pool must not change between the two."""
    pays = {}

    def pay_of(it):
        if it[slot] is not None:
            return it[slot]
        k = id(it[0])
        if k not in pays:
            pays[k] = can_pay(mode_cost[k], for_card(
                pools[k] if pools and k in pools else pool, it[0]))
        return pays[k]
    return pay_of


def engine_cfg(cfg: dict) -> dict:
    """A PRIVATE copy of the caller's cfg for an engine to stamp defaults into.

    Five of the six engines open with a block of `cfg.setdefault(...)` calls —
    `shroud_sources`, `protection_cards`, and their own knobs. Those ran
    against the CALLER'S dict, so a caller that built one cfg and handed it to
    several engines got the FIRST engine's defaults applied to all of them:
    construct a Lorehold game and then a Karlov one on the same dict, and
    Karlov silently ran with Lorehold's shroud sources and protection cards,
    because `setdefault` on an already-set key does nothing.

    NOTHING COMMITTED IS AFFECTED, and that was luck rather than design. Every
    tool in the repo builds a fresh cfg per deck — `compare_decks.run()` and
    `fit_pod.evaluate()` both construct theirs inside the per-deck loop, and
    `experiment.run_ab` does `dict(DEFAULT_CFG, **cfg)` on entry — so no table
    or cross-deck comparison ever shared one. It was a convention holding a
    latent bug still, and it was found by a verification script that shared a
    cfg across all six engines and got a different Karlov out of it.

    Stamping a copy also makes the mutation invisible from outside, which is
    what a caller passing a config dict is entitled to expect.
    """
    return dict(cfg)


# Sources that COST YOU LIFE when tapped for a COLOUR, with the clause that
# says so: (damage, the colours that hurt, oracle text). Quoted from
# api.scryfall.com, not from memory.
#
# Deliberately not a `Card` field, for the same reason
# DEVOTION_CONDITIONAL_CREATURES is not one: the cost is conditional on HOW the
# source was tapped, and a static flag cannot say "only when it made {R} or
# {W}". Talisman of Conviction's painless {C} mode is most of why it is played.
PAIN_ON_COLOURED_TAP = {
    "Talisman of Conviction": (
        1.0, frozenset({"R", "W"}),
        "{T}: Add {C}.  {T}: Add {R} or {W}. This artifact deals 1 damage "
        "to you."),
    "Talisman of Indulgence": (                         # house, §0z402
        1.0, frozenset({"B", "R"}),
        "{T}: Add {C}.  {T}: Add {B} or {R}. This artifact deals 1 damage "
        "to you."),
    "Talisman of Hierarchy": (                          # shilgengar, §0z400
        1.0, frozenset({"W", "B"}),
        "{T}: Add {C}.  {T}: Add {W} or {B}. This artifact deals 1 damage "
        "to you."),
    "Talisman of Unity": (
        1.0, frozenset({"G", "W"}),
        "{T}: Add {C}.  {T}: Add {G} or {W}. This artifact deals 1 damage "
        "to you."),
}

# THE PAINLANDS, 2026-10-06 (§0z115): every land whose text says "{T}: Add
# {W} or {B}. This land deals 1 damage to you" beside a painless "{T}: Add
# {C}." -- generated from Scryfall into `LAND_RULES` and merged here, so a
# painland added to a list is charged without anyone remembering to list it.
# The Talismans above are hand-written and stay so; nothing generates them.
for _name, _rule in LAND_RULES.items():
    _pain = _rule.get("pain")
    if _pain and not _pain[2]:
        PAIN_ON_COLOURED_TAP.setdefault(
            _name, (float(_pain[0]), frozenset(_pain[1]),
                    "a painland, from its oracle text (§0z115)"))

# Lands that hurt on EVERY tap, colour or not: Ancient Tomb ("{T}: Add
# {C}{C}. This land deals 2 damage to you.") and the horizon lands ("{T},
# Pay 1 life: Add {W} or {B}."), which have no painless mode. Charged per tap
# in `on_mana_tap`, which both of `spend`'s paths call (§0z115).
ALWAYS_PAIN = {_name: _rule["pain"][0] for _name, _rule in LAND_RULES.items()
               if _rule.get("pain") and _rule["pain"][2]}
# Of those, the ones whose life is a COST ("Pay 1 life"), which 119.4 can
# refuse; the Tomb's is damage and cannot be refused.
PAYS_LIFE = frozenset(ALWAYS_PAIN) - {"Ancient Tomb"}


def pip_assignment(cost: dict, pay_idx: list[int]) -> list[tuple]:
    """Which COLOURED PIP each of `can_pay`'s chosen indices was spent on.

    `can_pay` takes the coloured pips first, in COLORS order, and appends the
    generic picks afterwards — true of both its branches (the default
    surplus rule and `surplus=False`). So the pip an index covered
    is recoverable from the return value POSITIONALLY, with no change to
    `can_pay`'s signature and no second copy of its choice.

    Indices spent on GENERIC fall off the end of the zip and are not returned,
    which is exactly what the caller wants: a source with a drawback on its
    coloured mode was tapped for its painless one.
    """
    pips = [c for c in COLORS for _ in range(cost.get(c, 0))]
    return list(zip(pay_idx, pips))


def coloured_tap_life(g, cost: dict, pay_idx: list[int], units) -> float:
    """Life lost paying this cost, from sources that charge for a colour.

    THE STATED BLOCKER ON THIS WAS REMOVED BY §0z8 AND THE ISSUE WAS NEVER
    RE-READ. KNOWN_ISSUES §0i says Talisman of Conviction is still free and
    "cannot easily not be: `spend()` does not record which colour a source
    produced". That was true of the count-based payment. Since §0z8
    `available_mana` records each unit's OWNER and `can_pay` returns the exact
    indices it assigned, so the owner and the pip are both in hand at every
    payment site — and `pip_assignment` reads the pip off the existing return
    value rather than adding a second copy of the assignment.

    This is CLAUDE.md's standing finding 16b in its other direction: a policy
    written while a gap was open does not fix itself when the gap closes, and
    neither does a KNOWN_ISSUE that says something is hard.

    """
    if isinstance(pay_idx, Payment):
        pay_idx.charged = True         # whoever asked charges it; spend won't
    owners = getattr(units, "owners", None)
    if owners is None:
        return 0.0                     # a pool the caller built; no permanents
    lost = 0.0
    made = getattr(pay_idx, "made", {})
    for i, pip in pip_assignment(cost, pay_idx):
        if i >= len(owners) or owners[i] is None or i in made:
            continue                   # it fed a Signet, with its {C}
        card = getattr(owners[i], "card", None)
        if card is None:
            continue
        hurt = PAIN_ON_COLOURED_TAP.get(card.name)
        if hurt is None or pip not in hurt[1]:
            continue
        lost += hurt[0]
    return lost


def charge_coloured_pain(g, pay, units) -> float:
    """Charge the life a payment's coloured taps cost -- once (§0z115).

    `spend` calls this for every `Payment` it is handed. A caller that hands
    `spend` a FILTERED list (shilgengar's real-mana half, lorehold's board
    half) calls it itself with the whole `Payment`, whose indices into the
    real pool are the same ones."""
    if not isinstance(pay, Payment) or pay.charged:
        return 0.0
    lost = coloured_tap_life(g, pay.cost, pay, units)
    if lost:
        lost = damage_you(g, lost)        # "deals 1 damage to you", §0z135
        g.your_life -= lost
        g.m["life_lost_to_own_cards"] += lost
        g.m["painland_life"] += lost
        g.m["coloured_taps_paid"] += 1
    return lost


# ----------------------------------------------------------------------------
# Game state
# ----------------------------------------------------------------------------

class BaseGame:
    """THE CONTRACT between an engine and everything shared (§0z32, §0z328).

    Every engine's Game is a subclass. This class is what shared code --
    opponents.py, this file, sagas.py (CR 714), dice.py (CR 706) -- may ask
    of a game, and what an engine fills in. It replaced a protocol table in
    docs/ARCHITECTURE.md (the engine refactor's Stage 3.2): the contract is
    written here, beside the code that reads it, so a hook and its meaning
    cannot drift apart. `python -m tools.where --show BaseGame --in engine`.

    WHAT AN ENGINE MUST WRITE. `__init__` (its state, and `self.m`, a
    `Metrics` seeded with the metrics it documents); `turn_main1` and
    `turn_main2` (the base's raise: a main phase is the deck's own); and,
    in its module, `simulate` as one `return run_game(...)` and one-line
    `take_turn` / `combat` shims. `tests/test_shared_turn.py` holds all of
    that, and that no engine reaches `main_phase` or `combat` from outside
    the phase hooks. Everything else below is optional: `HouseGame
    (SagaGame)` is a deck written as hooks on another engine's turn, and
    `edhmc/deck_template.py` -- what a new deck's engine is copied from,
    with the procedure in its docstring -- is the same shape.

    WHAT THE BASE RUNS, each a section below with its own map:
      THE TURN     `take_turn`: CR 500-514 in one order, a hook per phase
                   (`turn_upkeep` ... `turn_pod`), `TURN_GATES` (where a
                   decided game stops), `TURN_STATE`, `EOT_STATE`
      COMBAT       `combat`: CR 506-511, a hook per step; the held-answer
                   window, the hold-back, the tap and lifelink are defaults
      MANA         `available_mana` / `pay_from` / `pay` / `can_afford`;
                   an engine adds sources by overriding the first two
      CASTING      `commander_cost`, `commander_countered`,
                   `spell_countered`; the wipe gate is `own_wipe_castable`
      SELECTION    `want_tier`, `lands_wanted`, `land_rank`: an engine's
                   inputs to the one want order (`want_order`, §0z139)
      THE GAME     `run_game` (one loop), `finish` (the output dict),
                   `opening_hand` (`london_mulligan`), `has`, `count`,
                   `draw`, `deal_pod_damage`

    THE STATE SHARED CODE READS OFF THE GAME. Zones: `board`, `hand`,
    `graveyard`, `library`; the command zone: `commander`, `commander_cast`,
    `commander_tax`. The pod finds commander damage's attacker by IDENTITY,
    `perm.card is g.commander` (§0z65), so an engine that rebuilds its
    commander's Card loses the rule silently. The race: `turn`, `your_life`,
    `result`, `opponents`, and the PRE-ROLLED grid `opp_rolls` /
    `counter_rolls` (`opponents.make_pod`, sized past the horizon so a T10
    game is the first ten rounds of the T20 one, §0z93). `cfg`, `m`. The
    one removal event: `dying` (`opponents.simultaneous`, §0z76).

    THE METHODS SHARED CODE CALLS on every game are declared below:
    `power_of` and `toughness_of` (every engine), `play_card_trigger`
    (default none), and `make_tokens`, `resolve_chapter`,
    `sacrifice`, which raise until an engine that reaches them defines them.

    THE POD'S CLOCK IS `opponents.pod_turn(g)`: `turn` minus
    `m["extra_turns_taken"]` (§0z86). An engine whose extra turns advance
    `turn` MUST count them there, or each one brings every kill a round
    closer.

    THE RULES A SITE GOES THROUGH. Not hooks: functions every engine calls,
    each of which is the ONE place its rule lives, so a site that skips it
    is a rule with a hole in it (§0z4's shape). Each docstring has the
    detail.
      `opponents.countered(g, card, idx)`  every cast you make: the pod's
          counterspell, "can't be countered", the spell's own life loss,
          its answer to a pod threat (§0z131, §0z151)
      `opponents.hold_answer(g, card)`  in the main phase's option filter:
          a pure answer waits while nothing it hits is out
      `damage_you(g, n)`  damage dealt to you (Angel of Suffering, §0z135);
          life LOSS and life payments do not go through it
      `opponents.life_loss(o, n)`  every drop in an opponent's life
          (Selenia's Curse, §0z74), and `opponents.lost_life(g, losses)`
          once the event has landed ("whenever an opponent loses life",
          §0z90)
      `opponents.simultaneous(g)` / `watching(g, name, perm, another)`  one
          removal event, and the look-back a death trigger reads (603.10a,
          §0z76)
      `opponents.leave_undying(g, perm, to)`  a permanent of yours exiled,
          bounced or tucked: it left, it did not die (700.4, §0z340)
      `opponents.one_event(g)`  a loss and a gain of YOUR life that are one
          event: `your_life` loses the game at 0 or less as it is written
          on your turn (704.5a, §0z340), and this holds the check to the end
      `opponents.trample_of`, `indestructible_of`, `flying_of`  a keyword
          NOW: the generated set, then the engine's `*_granted` hook
      `drew_from_empty` / `draw_is_safe`  a draw off an empty library loses
          (704.5b, §0z42); an OPTIONAL draw asks first, a mandatory one
          never does
      `crn_random` / `crn_randrange` / `crn_shuffle`  every mid-game roll
          (§0z17): `g.rng` is sealed after the opening hand

    THE OPTIONAL HOOKS are declared below, each None ("this engine has no
    such rule") with its line: what it is asked, when, and by whom. An
    engine with the rule defines a method (or attribute) of that name.
    `tests/test_hook_protocol.py` holds the protocol.
    """

    # THE MONARCH (2026-09-22). A designation, not a permanent, so it lives on
    # the game rather than the board. It is a CLASS attribute so all six
    # engines have it without six `__init__` edits -- the §0z30 lesson, which
    # is that a rule copied into six methods is a rule that drifts.
    #
    # The whole lifecycle is in `opponents.py` beside the damage path it is
    # tied to (`monarch_end_step`, and the pass check inside
    # `_chip_seat`), because who holds the crown is decided by the
    # pod's combat and nothing else.
    #
    # NOTHING GRANTS THIS YET. No card in any of the six lists makes you the
    # monarch, so `monarch` is False in every measured game and every code
    # path below it is unreached -- which is why this change moves no deck's
    # numbers. `monarch_start=True` drives it for tests and for measuring what
    # the crown is worth before a card exists. §0z12 is the reason that
    # distinction is written down rather than left to be discovered: a tag
    # nothing reads is not inert, it is a loaded gun, so the read side is
    # built and pinned FIRST and the cards come to a tested mechanism.
    monarch = False

    kw = None       # the state of `edhmc.keywords`, which plays the keywords your cards print; None in a game with none (§0z393)

    hand, library, graveyard = map(_zone, ("hand", "library", "graveyard"))

    # YOUR LIFE, and the state-based action that reads it (704.5a, §0z340).
    # Every engine writes `your_life` from dozens of places -- a painland, a
    # Necropotence, a drain -- so the rule lives in the write: on your turn a
    # total of 0 or less has lost, at once, and no later gain undoes it.
    # `opponents.life_check` is the check, `opponents.one_event` holds it
    # while one event lands, and in the pod's round the round asks it.
    life_hold = 0
    in_pod_phase = False
    _life = 0.0

    @property
    def your_life(self):
        return self._life

    @your_life.setter
    def your_life(self, n):
        self._life = n
        if n <= 0 and not self.life_hold and not self.in_pod_phase:
            OPP.life_check(self)

    # ITEM 24 CHANGE 4: an engine's two inputs to the shared want order
    # (`engine.want_key`). An engine overrides these; it never writes its own
    # order.
    def want_tier(self, card) -> int:
        """> 0 for a card that completes what the deck is built around."""
        return 0

    def lands_wanted(self, lands_in_hand: int):
        """True/False if this engine knows whether a land is wanted; None
        for the shared default (`engine.lands_short`)."""
        return None

    def land_rank(self, card) -> float:
        """Which land, among lands: larger is wanted more. 0 everywhere a
        deck has not said -- the first land found then wins."""
        return 0.0

    # WHAT EACH SEARCH LOOKS FOR FIRST (§0z391), read by `engine.fetch_order`:
    # {search: ((last turn, (names, best first)), ...)}. A deck's measured
    # list; what it does not name is the search's own rule.
    FETCH: dict = {}

    # THE METHODS SHARED CODE CALLS DIRECTLY (the engine refactor's Stage
    # 3.3). Not optional hooks: shared functions call these as `g.name(...)`
    # with no `getattr`, so an engine that lacks one crashes where it is
    # reached. Declared here so the contract is complete -- the Saga engine
    # crashed on rendmaw's list because `run_etb` called `make_tokens`, a
    # method only five engines had -- and `tests/test_engine_template.py`
    # fails on a `g.name(` call in shared code that names nothing here. A
    # REQUIRED one raises, naming its caller; a default one does nothing.
    def power_of(self, perm) -> int:
        """REQUIRED. `perm`'s power NOW: counters, anthems, animation. Read
        by the pod's combat, `finish` and every power-reading rule."""
        raise NotImplementedError("every engine defines power_of(perm)")

    def toughness_of(self, perm) -> int:
        """REQUIRED. `perm`'s toughness NOW. Read by the pod's blocks, your
        own wipe's victims (`own_wipe_victims`) and `deluge_x`."""
        raise NotImplementedError("every engine defines toughness_of(perm)")

    def play_card_trigger(self, card) -> None:
        """A card was PLAYED -- `engine.play_land` calls it for a land --
        for the engine's "whenever you play" triggers. Default: none."""
        return None

    def make_tokens(self, n, p, t, subtype="", **kw):
        """REQUIRED WHERE REACHED: n p/t creature tokens of `subtype`.
        `engine.run_etb` calls it for the scripted ETBs it holds (Khalni
        Garden, Woe Strider, The Swarmweaver with `flying=True`, Grave
        Titan); an engine whose list holds one defines it."""
        raise NotImplementedError(
            "make_tokens: engine.run_etb made tokens for this card; define "
            "make_tokens(n, p, t, subtype, **kw) on the engine")

    def resolve_chapter(self, perm, n) -> None:
        """REQUIRED WHERE REACHED: what chapter n of this Saga does.
        `sagas.py`'s protocol (CR 714): an engine that plays Sagas defines
        it, with `sacrifice`."""
        raise NotImplementedError("resolve_chapter: sagas.py's protocol")

    def sacrifice(self, perm) -> None:
        """REQUIRED WHERE REACHED: the engine's own sacrifice, firing its
        sacrifice triggers. `sagas.py` calls it for a Saga past its last
        chapter (714.4)."""
        raise NotImplementedError("sacrifice: define it on the engine")

    # THE OPTIONAL HOOKS, DECLARED (the engine refactor's Stage 0.3, §0z328;
    # their contract moved here from docs/ARCHITECTURE.md in Stage 3.2).
    # What shared code asks an engine and may get no answer to. Each is None
    # HERE: "this engine has no such rule". An engine with one defines a
    # method (or attribute) of the same name. Every read is
    # `getattr(g, name, None)`, never `hasattr` (always true now), and
    # `tests/test_hook_protocol.py` fails on an engine method SHAPED like a
    # hook (`on_*`, `pod_*`, `*_granted`) that is not declared here -- a
    # misspelt hook never fires, silently -- and on a declared hook nothing
    # reads, or one without its line. ADDING ONE: declare it here, None,
    # with a line saying what it is asked and when; read it with `getattr`.
    # Who defines a hook is not written here: `python -m tools.where --card`
    # or a grep says, and a list of engines would rot.
    #
    #   the pod's turn (opponents.pod_phase: each opponent's turn whole, in
    #   seat order, §0z179)
    pod_upkeep = None                 # (i): your step in opponent i's upkeep
    pod_main = None                   # (i): your step in opponent i's main phase
    pod_end_step = None               # (i): opponent i's end step, under pod_bodies (§0z132)
    pod_pieces_window = None          # (): a combo is going off, and your answer is not in hand (§0z160)
    pod_static_pt = None              # (): a static P/T shift on the pod's bodies
    pod_event_depth = 0               # nested triggers of the pod's (`pod_events`)
    pod_worth_hit = 0                 # mana value of what a pod card last hit
    attacks_turned_away = False       # "each creature attacks each combat if able and attacks a player other than you if able" (Maximum Carnage I, §0z389)
    pod_draws_told = 0                # your draws its cards have heard of
    pod_tokens_enter = None           # (kind, n[, p, t, fly]): tokens entered under an opponent (pod_gift's Treasures)
    #   the pod's events reported to you
    on_pod_cast = None                # (o, what, piece): each pod spell (pod_cast, §0z281)
    on_pod_draw = None                # (o): opponent o drew a card, each one, whoever's turn it is (pod_decks.draw, §0z381)
    on_pod_bodies_entered = None      # (o, n): bodies entered (bodies_entered, §0z281)
    on_pod_lands_entered = None       # (o, n): a land your removal gave o (pod_gift)
    on_pod_creature_deaths = None     # (o, n): o's creatures died -- bodies killed, or goaded chump-blockers (§0z132)
    sweep_artifact_tokens = None      # (to_graveyard) -> n: a wipe takes the artifact tokens you keep as a count (sweep_counted_tokens, §0z340, §0z380)
    on_pod_permanent_died = None      # (o, p): an opponent's artifact, enchantment or planeswalker went to its graveyard (pod_permanents.leave, §0z344)
    on_opponent_lost_life = None      # (o, loss): once per opponent, after lost_life lands the event (§0z90)
    opponent_cast_on_your_turn = None  # (i): opponent i countered on your turn (countered, §0z47)
    #   your permanents, as the pod's removal and combat touch them
    on_creature_death = None          # (n, perm): n creatures of yours died -- the pod's removal calls it, as an engine's own sacrifice may; BEFORE the card reaches the graveyard
    after_died = None                 # (perm): once the dead creature's card IS in the graveyard -- what moves it back out (persist, §0z84)
    on_creature_exiled = None         # (n): creatures exiled from the battlefield, theirs or yours
    leng_takes = None                 # (card) -> bool: an effect's discard goes on top of your library instead (put_discarded, §0z400)
    pod_turn_over = False             # a card of yours ended this turn of theirs (Ultima, §0z400)
    you_sacrificed = None             # (perm): to a card of theirs that said so (sacrifice_yours, §0z400)
    on_token_left = None              # (perm): a token of yours left without dying (leave_undying, §0z340)
    on_token_died = None              # (perm): a NONCREATURE token of yours was destroyed (destroy, §0z386); a creature token is on_creature_death's
    exiled_if_it_leaves = None        # (perm): a bounce or a tuck exiles it instead (Whip of Erebos; leave_undying, §0z340)
    enters_with = None                # (card): the +1/+1 counters a creature card enters with when shared code returns it (`pod_copies.returned_to_you`, §0z389)
    exiled_instead_of_dying = None    # (perm): destroy asks after removing it; True = exiled, no graveyard, NO death trigger (finality, §0z75)
    artifact_died = None              # (card): an artifact of yours went to the graveyard (recursion)
    on_targeted = None                # (perm): picked as the pod's spot removal's target, before destroy; not when try_protect blanked the event (§0z77)
    before_wipe = None                # (): the pod's wrath is about to resolve and no card from hand answered it -- a response from the battlefield
    on_your_creature_damaged = None   # (perm, n): damage that did not kill
    self_protects = None              # (perm): True = it protects ITSELF from the pod's spot removal, at a cost the engine pays (§0z261)
    #   what your permanents are and can do, read by the pod
    counts_as_creature = None         # (perm): a land that is a creature right now
    is_land_creature_now = None       # (perm): Autumn Willow's question, asked by on_mana_tap and spend (§0z74)
    animation_of = None               # (perm): an animated land's P/T
    animated_lands = None             # (): the lands animated now
    hexproof_granted = None           # (perm): a GRANT, read only by opponents.untargetable (Avatar Kyoshi's lands, §0z400)
    indestructible_granted = None     # (perm): a GRANT, read only by opponents.indestructible_of beside the generated set
    flying_granted = None             # (perm): a grant, read only by opponents.flying_of
    reach_granted = None              # (perm): a grant of reach, so it blocks the pod's fliers (opponents.reach_of)
    keyword_granted = None            # (perm, kw): trample, first strike (§0z321)
    grants_vigilance = None           # (perm): vigilance a name cannot carry, read by opponents.vigilant
    lifelink_of = None                # (perm): the pilot's lifelink read (§0z201)
    cant_be_blocked = None            # (): your permanents no creature of the pod's can block (opponents.unblockable_ids, §0z389)
    cant_block = None                 # (perm): a "can't block" a name cannot carry, read by opponents.your_blockers (§0z322)
    craterhoof_reaches = None         # (perm): Craterhoof's pump reaches it
    planned_attackers = None          # (): your attack, before the hold-back
    known_win = None                  # a card whose next resolution wins, which the pod has seen: known_win_share and countered read it (§0z62)
    aim_attackers = None              # (groups, defenders): move an attacker between the planned [[defender, attackers], ...]; returns the groups and writes nothing, for the pilot's preview reads it too (_attack_groups, §0z388)
    combat_hits = None                # set to [] before combat_damage: it fills with the attackers that CONNECTED (§0z74); combat_damage_step does
    #   paying, responding, gaining
    response_pay = None               # (cost, dry, now): pay from mana held up through the pod's turn; dry asks only, now asks about your main phase (§0z134). Without it, no responses, silently
    response_cost = None              # (card): what a response costs this engine
    land_mana_live = None             # (perm): may this land tap for mana now (§0z332)
    extra_mana = None                 # (perm): [(colours, n)] an engine's doublers add (§0z332)
    sacrifice_response = None         # (perm, fate) -> bool: sacrifice perm to the pod's removal on the stack (stack.sacrifice_in_response, §0z345)
    response_cast = None              # (card): an instant cast in response (§0z323)
    combat_mana = None                # (n): firebending's n {R}, gone at end of combat (keywords.attacked, §0z393)
    add_ritual_mana = None            # (n, colours): a ritual's floating mana
    land_tapped_for_mana = None       # (perm): on_mana_tap's report; queue anything it triggers, never act mid-payment (§0z135)
    gain_life = None                  # (n): this engine's lifegain event
    #   the shared rules modules: sagas.py (CR 714), dice.py (CR 706)
    on_land_given = None              # (perm): a land an opponent's card gave you, on the battlefield (pod_gifts, §0z368)
    on_lore_put = None                # (perm, n): lore counters added
    effect_counters = None            # (n) -> n: what an EFFECT's n become
    on_final_chapter = None           # (perm): the last chapter resolved
    on_dice_rolled = None             # (results): every roll's triggers
    die_gates = None                  # (): the results this engine nudges toward

    land_put_in_yard = None           # (perm): a land of yours went to the graveyard from play, destroyed (§0z400)
    collect_tax = None                # (kind): Rhystic Study, Smothering Tithe or Monologue Tax owes you now: `opponents.take_owed` (§0z400)
    on_pod_land_played = None         # (o): an opponent played a land (Horn of Greed, §0z400)
    blockers_dealt = None             # (perms): your blockers that dealt combat damage (Umezawa's Jitte, §0z400)
    card_binned = None                # (card): the pod put a creature card into a graveyard, not from play (Syr Konrad, §0z400)
    card_left_yard = None             # (card): the pod took a creature card out of your graveyard (Syr Konrad, §0z400)
    exile_instead = None              # (o, gone) -> bodies: those exiled instead of dying (Kalitas, §0z400)
    attached = None                   # {id: (it, host)}, `attach`'s, once anything is

    def wear_step(self, before_combat=False) -> None:
        """Who wears your Equipment, asked before combat and as main phase 2
        ends. The default is `attach.wear_step`: the commander."""
        AT.wear_step(self, before_combat)
        AT.clamp_step(self)

    pod_seat = None                   # whose turn of theirs it is
    token_turn = ()                   # `made_token_this_turn`'s
    floated = ()                      # `Floated` mana, this phase's (§0z403)
    covered = None                    # the spell a Cavern of Souls paid for
    shrunk_on = 0                     # a turn a spell of yours shrank your board
    own_shrink = ()                   # (turn, {id: n}): `opponents.until_end_of_turn`
    pod_fate = ""                     # what their removal, now aimed, does (§0z400)
    teferi_turn = None                # the turn whose round you are phased out

    def has(self, name: str) -> bool:
        """Phased out (Teferi's Protection, Perch Protection's gift), nothing
        you control is there to be asked (702.26b, §0z400)."""
        return name in self.board.names and self.teferi_turn != self.turn

    def count(self, name: str) -> int:
        return (0 if self.teferi_turn == self.turn
                else self.board.names.get(name, 0))

    def draw(self, n=1):
        for _ in range(int(n)):
            if not self.library:
                drew_from_empty(self)
                return
            self.hand.append(self.library.pop())
            self.m["cards_drawn"] += 1

    def opening_hand(self):
        london_mulligan(self)      # shared, §0z30; MDFC backs count as lands
        # `monarch_start` exists so the crown can be MEASURED before any card
        # grants it -- which is tier 2 of docs/TRIAGE.md, a count at low N,
        # and the only way to know what the mechanic is worth separately from
        # whatever card carries it. Applied here because this is the one hook
        # all six engines call exactly once per game; a per-engine `__init__`
        # edit would be six copies of one rule (§0z30). Default False, so no
        # measured game is touched.
        if self.cfg.get("monarch_start", False):
            self.monarch = True
            self.m["monarch_gained"] += 1

    def deal_pod_damage(self, amount: float, each: bool = True, target=None):
        """`each=True` means 'each opponent loses N' (amount is the pod total).
        `target` names the opponent for `each=False` (`damage_single`'s);
        None is the closest to dying, as it always was (§0z214)."""
        if amount <= 0:
            return
        # BOUNDED: record what could have mattered, not what was asked for --
        # a drain for 50 into a player on 3 life is worth 3. The divisor is
        # the FULL POD, not the living count -- see OPP.pod_size.
        n = OPP.pod_size(self)
        dealt = (OPP.damage_each(self, amount / n) if each
                 else OPP.damage_single(self, amount, target))
        self.m["damage"] += dealt
        self.m["drain_damage"] += dealt
        if self.damage_by_turn:
            self.damage_by_turn[-1] += dealt
        if self.result == "win" and self.m["turn_lethal"] == 99:
            self.m["turn_lethal"] = self.turn

    # ------------------------------------------------------------------
    # THE TURN, ONCE (the engine refactor's Stage 1, §0z328, docs/
    # ENGINE_REFACTOR.md). CR 500-514 in one place: every engine's turn is
    # these phases in this order, and an engine says what it does INSIDE a
    # phase by overriding the phase's hook, never by writing the order
    # again. Nine `take_turn` functions each wrote it, and the copies
    # drifted: §0z301 (a late land drop one engine never took), §0z184
    # (attackers never tapped, "until end of turn" outliving the cleanup).
    #
    # WHERE A DECIDED GAME STOPS THE TURN is the one thing the copies
    # differed in that is not a card's rule, so it is DATA: `TURN_GATES`
    # names the phases after which a turn ends once `result` is set. A
    # phase hook that must stop the turn MID-phase -- where the old turn
    # returned and later steps of the same phase ran unchecked -- returns
    # True there instead (tivit's and karlov's end steps: a cycle paid with
    # a Treasure can win, §0z328, and the old turn still counted its float).
    # The engines disagree today (rendmaw never stops; karlov stops almost
    # everywhere); the declared sets make that visible, and unifying them is
    # a measured behaviour change, not a refactor (the plan's Stage 1.3).
    #
    #   begin    turn += 1, spells_this_turn, TURN_STATE, untap (502.3),
    #            the land drops (305.2) -- `before_untap` / `after_untap`
    #   upkeep   503        draw     504
    #   main1    505 (precombat), the late land drop (§0z182) inside it
    #   combat   506-511    main2    505 (postcombat)
    #   end      513: the monarch's card, the end step's triggers and the
    #            turn's last sinks, then the pod's held answers (A6) --
    #            shared, every turn of yours, extra turns too (§0z340)
    #   -- the turn's leftover mana and hand, counted (`floated_mana`) --
    #   after_float  what must not count as spent, before the cleanup
    #   cleanup  514 (`engine.cleanup_step`), then `after_cleanup`
    #   pod      the pod's round, `opponents.pod_phase` (§0z30)
    TURN_PHASES = ("upkeep", "draw", "main1", "combat", "main2", "end")
    TURN_GATES: frozenset = frozenset()
    # An extra turn of yours made on an opponent's turn follows that turn
    # (500.7), inside the pod's round, and Timesifter works (§0z364). An
    # engine sets it once its own `turn_pod` leaves those turns to
    # `timesifter.after_turn`.
    OWN_TURNS_MID_ROUND: bool = False
    turns_owed: tuple = ()           # whose, the latest made last
    taking_turns: bool = False
    # Attributes reset at the start of each of your turns: name -> value, or
    # a type (`dict`, `set`, `list`) for a fresh empty one each turn.
    TURN_STATE: dict = {}
    # Attributes "until end of turn" (CR 514.2), ended in YOUR cleanup step
    # by `engine.end_turn_effects` (§0z187): a dict empties, a number goes
    # to 0. Each engine names its own.
    EOT_STATE: tuple = ()

    def take_turn(self, extra: bool = False):
        """One turn of yours and, unless a gate stopped it or `turn_pod` says
        otherwise, the pod's round after it. `extra` is an extra turn (CR
        500.7)."""
        if self.play_your_turn(extra):
            return
        self.turn_pod(extra)

    def play_your_turn(self, extra: bool = False) -> bool:
        """Your turn, untap to cleanup. True when a gate stopped it (the
        game is decided, and the pod's round does not follow)."""
        gates = self.TURN_GATES
        self.turn_begin(extra)
        kw = self.kw is not None                 # §0z393
        if kw:
            KW.begin(self)
        if "begin" in gates and self.result is not None:
            return True
        for phase in self.TURN_PHASES:
            if phase == "end":
                OPP.monarch_end_step(self)  # 725.2, before the cleanup, §0z340
            if kw:
                KW.phase_begins(self, phase)
            if phase == "combat" and self.result is None:
                self.wear_step(True)             # equip is sorcery speed, §0z400
            if getattr(self, "turn_" + phase)() is True:
                return True                # the hook stopped the turn
            if phase == "main2" and self.result is None:
                self.wear_step()
            if kw and self.result is None:
                KW.phase_ends(self, phase)
            self.floated = ()                # the pool empties (106.4, 500.5)
            self.covered = None
            OPP.state_based(self)
            if phase == "end" and self.cfg.get("opponents", True):
                # A6's last window: what an opponent still holds is cast in
                # YOUR END STEP (513), after its triggers and your own sinks
                # -- before the discard and before "until end of turn" ends.
                # It ran at the top of the pod's round, after both (§0z340).
                OPP.held_answer_window(self, "end")
            if phase in gates and self.result is not None:
                return True
            if self.result == "loss":
                return True                # a player who lost has no turn
                #                            left, whatever the gates (104.3)
        self.m["mana_floated"] += self.floated_mana()
        self.m["stranded_mv"] += sum(c.mv for c in self.hand if not c.is_land)
        self.after_float()
        if "float" in gates and self.result is not None:
            return True
        self.turn_cleanup()
        if kw:
            KW.cleanup(self)
        self.after_cleanup()
        return "cleanup" in gates and self.result is not None

    def turn_begin(self, extra: bool = False):
        self.turn += 1
        self.spells_this_turn = 0
        for name, v in self.TURN_STATE.items():
            setattr(self, name, v() if isinstance(v, type) else v)
        self.before_untap()
        OPP.GF.treasures_spent(self)       # §0z368
        for p in self.board:
            p.tapped = False
            p.sick = False
        self.land_drops = self.turn_land_drops()
        self.land_drops_used = 0
        self.after_untap()

    def before_untap(self):
        """Your turn's own resets that must run before the untap."""

    def after_untap(self):
        """Anything read off the untapped board before the upkeep."""

    def turn_land_drops(self) -> int:
        """305.2: one land a turn, unless something says more."""
        return 1

    def turn_upkeep(self):
        self.upkeep()

    def turn_draw(self):
        self.draw(1)

    def turn_main1(self):
        raise NotImplementedError("an engine fills its precombat main phase")

    def turn_combat(self):
        self.combat()

    def turn_main2(self):
        raise NotImplementedError("an engine fills its postcombat main phase")

    def turn_end(self):
        """The end step (513), and the sinks a pilot takes on what is left."""

    def floated_mana(self) -> int:
        """The mana left unspent as the turn ends, for `mana_floated`."""
        return len(available_mana(self))

    def after_float(self):
        """After the leftover mana is counted: a tap that is not spending."""

    def turn_cleanup(self):
        cleanup_step(self)                 # discard to seven, CR 514.1, §0z171

    def after_cleanup(self):
        """After 514, before the pod's round."""

    def turn_pod(self, extra: bool = False):
        if self.cfg.get("opponents", True):
            OPP.pod_phase(self)            # one order for every engine, §0z30

    # ------------------------------------------------------------------
    # THE CAST LOOP'S SHARED PIECES (the engine refactor's Stage 2.2,
    # §0z328). Every main phase wrote these lines itself; they are one rule
    # each, so they are one method each.
    def commander_cost(self) -> dict:
        """The commander's cost with its tax (903.8)."""
        ccost = dict(self.commander.cost)
        ccost["gen"] = ccost.get("gen", 0) + self.commander_tax
        return ccost

    def commander_countered(self):
        """The commander was countered: back to the command zone, +2 tax."""
        self.m["countered"] += 1
        self.commander_tax += 2

    def spell_countered(self, card):
        """A spell was countered: to the graveyard, and counted -- for the
        watched card, as answered and as countered (`cfg["watch"]`)."""
        self.m["countered"] += 1
        self.graveyard.append(card)
        if card.name in self.cfg.get("watch", ()):
            self.m["test_card_answered"] += 1
            self.m["test_card_countered"] += 1

    # ------------------------------------------------------------------
    # MANA: ONE POOL, ONE PAYMENT (the engine refactor's Stage 2.3, §0z328).
    # Trostani's and the Saga engine's pattern, made the default: the pool is
    # the shared `available_mana` plus whatever the engine's own sources add
    # (Treasures, doublers, floating mana), and every cost is paid through
    # `pay(cost)` -- `can_pay` proves the payment, `pay_from` makes it. An
    # engine overrides `available_mana` to add sources and `pay_from` for
    # what spending them does (a Treasure sacrificed, a painful Talisman);
    # `pay` only to choose BETWEEN pools (the Saga engine tries one without
    # its sacrificial tokens first). Shared code that needs a payer calls
    # `g.pay`.
    #
    #   available_mana()           the pool, a `ManaUnits` (owners, weights)
    #   pay_from(cost, units, idx) tap/spend what `can_pay` chose from `units`
    #   pay(cost) -> bool          prove, then pay; False and nothing spent
    #   can_afford(cost) -> bool   `pay`'s answer, spending nothing
    def available_mana(self):
        """The pool: the shared sources (lands, rocks, dorks, 106)."""
        return available_mana(self)

    def pay_from(self, cost, units, idx):
        """Make the payment `can_pay` proved: tap the units' owners."""
        spend(self, idx, units)

    def pay(self, cost, card=None) -> bool:
        """Pay `cost` from `available_mana()` (601.2g-h), for the spell `card`
        if it is one. False if it cannot be paid, and then nothing is spent."""
        units = for_card(self.available_mana(), card)
        idx = can_pay(cost, units)
        if idx is None:
            return False
        self.pay_from(cost, units, idx)
        return True

    def can_afford(self, cost) -> bool:
        """Could `pay(cost)` pay it? Nothing is spent."""
        return can_afford(cost, self.available_mana())

    def spare_mana(self, but=None) -> int:
        """The mana of your untapped lands and rocks, `but`'s aside and no
        Treasure: what an ability nothing else wants may take (§0z402)."""
        return sum(1 for o in available_mana(self).owners
                   if but is None or o is not but)

    def tapped_ability(self, p, cost) -> bool:
        """Tap `p` for an ability that costs `cost` and {T}, paid as
        `spare_mana` counts. False, and nothing spent, if it cannot be."""
        if p.tapped or self.result is not None:
            return False
        p.tapped = True
        units = available_mana(self)
        idx = can_pay(cost, units)
        if idx is None:
            p.tapped = False
            return False
        self.pay_from(cost, units, idx)
        return True

    def draws_ok(self, n) -> bool:
        """An ability the pilot may leave alone draws `n`: would it (§0z42)?"""
        return draw_is_safe(self, n)

    def yard_worth(self) -> float:
        """What your graveyard is worth to you, in mana: the creatures you may
        bring back (Farewell's fourth mode, `opponents`)."""
        return sum(c.mv for c in self.graveyard if c.is_creature)

    def token_multiplier(self) -> int:
        """How many tokens your effects make of one."""
        return 1

    # "Only if you created a token this turn" (Idol of Oblivion): whose turn
    # it was, yours or an opponent's, so no engine has to forget it.
    def count_treasures(self, n) -> None:
        """`n` Treasures created, for an engine that keeps them as a count."""
        self.treasures += n
        self.m["treasures_made"] += n
        if n:
            self.made_token_this_turn = True

    @property
    def made_token_this_turn(self) -> bool:
        """"If you created a token this turn" (Idol of Oblivion): a token that
        entered (`listen`), or a Treasure an engine keeps as a count."""
        return self.token_turn == OPP.turn_stamp(self)

    @made_token_this_turn.setter
    def made_token_this_turn(self, made) -> None:
        self.token_turn = OPP.turn_stamp(self) if made else ()

    # ------------------------------------------------------------------
    # COMBAT, ONCE (the engine refactor's Stage 2.1, §0z328). CR 506-511 in
    # one order; an engine fills the steps through hooks. What every engine
    # had to remember to call -- the held-answer window (§0z221), the
    # hold-back and safe attackers (§0z186, §0z198), the tap with vigilance
    # (§0z186), the "who connected" capture (§0z74), lifelink (§0z309), the
    # lethal turn -- is the DEFAULT, so an engine that writes nothing gets
    # all of it. Trostani, written before some of them, had none of the
    # first three until §0z328 measured it: twelve points of win rate.
    #
    #   held_window_on()       507: your beginning of combat, A6's window
    #   combat_begins()        507: the engine's own beginning-of-combat
    #                          triggers; True stops combat
    #   choose_attackers()     508.1a: candidates, then the hold-back
    #   (no attackers: the turn's damage is 0, and combat ends)
    #   declare_attackers(a)   508.1f the tap, 508.2 the attack triggers;
    #                          the attackers that go on, or None to stop
    #   combat_damage_step(a)  510: `opponents.combat_damage`; `hits_now`
    #                          holds the attackers that connected
    #   end_of_combat(a, dmg)  the damage recorded, lifelink, 511's
    #                          triggers, the lethal turn
    def combat(self):
        if self.held_window_on():
            OPP.held_answer_window(self, "combat")   # A6, §0z221
        if self.combat_begins() is True:
            return
        attackers = self.choose_attackers()
        if not attackers:
            self.damage_by_turn.append(0.0)
            return
        if self.kw is not None:
            attackers = KW.choose(self, attackers)
        attackers = self.declare_attackers(attackers)
        if attackers is None:
            return
        if self.kw is not None:                  # 508.3, then 702.49
            attackers = KW.swap(self, KW.attacked(self, attackers))
        dmg = self.combat_damage_step(attackers)
        if self.kw is not None:
            KW.hits(self, attackers)
        self.end_of_combat(attackers, dmg)

    def held_window_on(self) -> bool:
        return True

    def combat_begins(self):
        """507: the engine's beginning-of-combat triggers."""

    def attack_candidates(self) -> list:
        return [p for p in self.board
                if p.card.is_creature and not p.tapped and not p.sick]

    def choose_attackers(self) -> list:
        return OPP.hold_back(self, self.attack_candidates())   # §0z186, §0z198

    def declare_attackers(self, attackers):
        for p in attackers:
            if OPP.taps_to_attack(self, p):          # vigilance, §0z186
                p.tapped = True
        return attackers

    def combat_damage_step(self, attackers) -> float:
        self.combat_hits = []
        dmg = OPP.combat_damage(self, attackers)
        self.hits_now, self.combat_hits = self.combat_hits or [], None
        return dmg

    def record_combat(self, dmg: float):
        self.m["damage"] += dmg
        self.m["combat_damage"] += dmg
        self.damage_by_turn.append(dmg)

    def stamp_combat_lethal(self):
        """The turn the game was won, if combat won it. Keyed on the WIN:
        it asked "no result and no opponent alive" until §0z329, which never
        held -- the last opponent's death sets the result first -- so five
        engines never stamped a combat win."""
        if self.result == "win" and self.m["turn_lethal"] == 99:
            self.m["turn_lethal"] = self.turn

    def end_of_combat(self, attackers, dmg: float):
        self.record_combat(dmg)
        OPP.combat_lifelink(self, attackers)         # §0z309
        self.stamp_combat_lethal()


def drew_from_empty(g) -> None:
    """A draw was attempted from an EMPTY library: you lose (704.5b, 104.3c).

    QUEUED ITEM 17 (§0z42), and the one place the rule lives. Until 2026-09-22 every
    `draw` in six engines stopped silently at an empty library, so nothing in
    this project could lose to decking -- and every card that strips the
    library (Bolas's Citadel, Apex of Power, Discover) measured as a CEILING.
    Every draw path calls this: `BaseGame.draw`, karlov's Archive override,
    lorehold's `draw_card`. A path that pops the library WITHOUT drawing --
    exile, mill, reveal, "put it into your hand", a Citadel cast off the top
    -- does not call it, and must not: 704.5b is about DRAWING.

    TIMING. The rule is a state-based action, so the loss lands the next time
    SBAs are checked, not mid-resolution. It is recorded here at the moment
    of the draw with FIRST-RESULT-WINS semantics (the same `g.result is None`
    guard every other route uses), which is exact except for one case: a
    resolution that decks you AND then kills the last opponent is a DRAW at a
    real table (104.4a), and is scored here as a loss. Draws are not a result
    this project records; the case needs an empty library and a lethal in one
    resolution, and it is written down rather than modelled.

    No switch (Stage 3.4, §0z335): the old engine, where the draw stopped
    and nothing was lost, is in git history and §0z42's measurement.
    `drew_from_empty` counts every attempt; `loss_route` 3 is a game this
    rule ended.
    """
    g.m["drew_from_empty"] += 1
    if g.result is None:                                         # §0z42
        g.result = "loss"
        g.m["loss_route"] = 3          # decked: drew from an empty library


def scry_bottoms(g, card) -> bool:
    """THE SCRY RULE, one function (§0z271; it was written twice, as
    trostani's `scry1` and shilgengar's `seer_scry`, §0u): bottom a land
    once there are `scry_land_bottom` (5) lands out, and a spell the deck
    cannot yet cast -- two over the land count -- while there are few."""
    lands = sum(1 for p in g.board if p.card.is_land)
    return ((card.is_land and lands >= g.cfg.get("scry_land_bottom", 5))
            or (not card.is_land and card.mv > lands + 2))


def scry(g, n) -> int:
    """Scry n by `scry_bottoms`: of the top n, each it names goes to the
    bottom; the rest stay on top in their order. Returns how many went."""
    n = min(int(n), len(g.library))
    if n <= 0:
        return 0
    top = g.library[-n:]
    gone = [c for c in top if scry_bottoms(g, c)]
    if not gone:
        return 0
    del g.library[-n:]
    g.library.extend(c for c in top if not any(c is x for x in gone))
    g.library[:0] = gone
    g.m["scry_bottomed"] += len(gone)
    return len(gone)


def surveil(g, n) -> int:
    """Surveil n: what `scry` would put on the bottom goes to the graveyard."""
    gone = scry(g, n)
    cards, g.library[:gone] = g.library[:gone], []
    g.graveyard.extend(cards)
    g.m["surveil_binned"] = g.m.get("surveil_binned", 0) + gone
    return gone


def emeria_shield(g) -> None:
    """EMERIA'S CALL (§0z389): "Non-Angel creatures you control gain
    indestructible until your next turn." The creatures there as it resolves;
    `g.shielded` empties at your next untap step, and the engine's
    `indestructible_granted` reads it."""
    g.shielded = {id(p): p for p in g.board
                  if is_battlefield_creature(g, p)
                  and not {"Angel", "Shapeshifter"} & creature_types(g, p)}
    g.m["emeria_shielded"] += len(g.shielded)


def draw_is_safe(g, n) -> bool:
    """A PILOT'S check before an OPTIONAL draw: would it leave fewer than
    `decking_reserve` cards in the library?

    THE OTHER HALF OF QUEUED ITEM 17 (§0z42), and the reason the rule alone is not
    the change. Once drawing from an empty library loses (`drew_from_empty`),
    a pilot that draws every card it is offered decks itself -- and measured
    on 2026-09-22 it did, in exactly the games it was WINNING: azusa's decked
    games had drawn 68 cards and held a board of six-figure power, lorehold's
    had cast 54 spells in a chain. A real pilot stops drawing before the last
    card. Asserting otherwise is a POLICY written as conservatism that says
    those games' draw engines kill them, which is the shape of every large
    correction in CLAUDE.md's table.

    ONLY WHERE THE CARD TEXT GIVES A CHOICE. A "may" draw, an activation the
    pilot can decline, a modal choice with a non-draw mode, a spell the pilot
    need not cast. A MANDATORY draw -- the draw step, Horn of Greed, a spell
    already on the stack -- is never guarded: the rule applies to it in full.
    Callers own that distinction; this answers only the arithmetic.

    `decking_reserve` (default 5) is the number of cards the pilot keeps
    back. It was 1 -- "enough for the next draw step" -- until it was swept
    on 2026-09-22 (§0z42), N=15,000 paired: at T20 azusa went 0/+0.0022/
    +0.0035/+0.0039 and lorehold 0/+0.0013/+0.0015/+0.0010 for reserves
    1/3/5/8, significant from 3 on. One card is too few because the draws
    that come AFTER a declined optional one -- Horn of Greed, the draw step,
    a mandatory copy -- are not the pilot's to decline. 5 sits on the
    plateau in both decks.
    `decking_pilot=False` removes the caution (the rule stays): the naive
    pilot, so what the guard is worth can be measured apart from the rule.
    """
    # §0z42: the knob off-switches the caution; the reserve is a judgement.
    if not g.cfg.get("decking_pilot", True):
        return True
    return len(g.library) - n >= g.cfg.get("decking_reserve", 5)


def finish(g) -> "Metrics":
    """The output dict of a finished game -- the tail every `simulate()` had
    its own copy of (§0z32). An engine adds its own keys after this."""
    out = Metrics(g.m)      # reads 0 for a metric this game never touched
    # CRN instrumentation, read by tools/validate.py's audit. §0z17.
    out["crn_draws"] = g.crn.draws()
    out["rng_after_opening"] = getattr(g.rng, "after_opening", 0)
    out["damage_by_turn"] = g.damage_by_turn
    out["result"] = g.result or "timeout"
    out["turns_played"] = g.turn
    out["won"] = 1 if g.result == "win" else 0
    out["lost"] = 1 if g.result == "loss" else 0
    out["final_life"] = g.your_life
    out["opponents_killed"] = sum(1 for o in g.opponents if not o.alive)
    # The BATTLEFIELD question, not the type line: a Planeswalker Grist and
    # an Impending Overlord are not creatures and their power is not board
    # power. Same predicate the wipes use; `pod_reads_battlefield_creatures`
    # restores the old reading here too.
    out["final_board_power"] = sum(g.power_of(p) for p in g.board
                                   if OPP.is_creature_now(g, p))
    out["test_card_resolved"] = 1 if (out["cast_test_card"] and
                                      not out["test_card_answered"]) else 0
    if getattr(g, "tax_reads", 0):         # §0z238: kept off g.m, see there
        out["tax_reads"] = g.tax_reads
    return out


class Snapshots:
    """A game's output at EARLIER horizons, read off the same game (§0z93).

    `cfg["snapshot_rounds"]`, e.g. (10,), asks a T20 game for what a T10 game
    on the same seed would have returned. That is exact, not approximate,
    when nothing the game does before round 10 reads the horizon -- true of
    every engine once the pod's grid stopped being sized by it -- and
    `tests/test_horizon_prefix.py` checks it on every output key of all six
    engines. It is how one run measures both horizons at about 57% of the
    cost of two.

    Each engine's loop calls `after_round(g, rounds, outputs)` once a round
    is complete and the game is still running; `outputs(g)` is that engine's
    whole output builder (`finish` plus its own keys), and the snapshot is a
    deep copy, so later rounds cannot reach into it. `attach(g, out)` adds
    `out["at_rounds"]`: a round the game ended on or before reads the final
    output, which is what the shorter game would have returned. A round that
    was neither snapshotted nor reached by a game that ENDED is an error --
    the horizon was shorter than it, or the loop skipped it.
    """

    def __init__(self, cfg):
        # The rounds to report besides the last (§0z93).
        self.want = tuple(sorted(cfg.get("snapshot_rounds", ())))
        self.taken = {}

    def after_round(self, g, rounds, outputs) -> None:
        if rounds in self.want and g.result is None:
            self.taken[rounds] = copy.deepcopy(dict(outputs(g)))

    def attach(self, g, out):
        if not self.want:
            return out
        final = copy.deepcopy(dict(out))
        at = {}
        for k in self.want:
            if k in self.taken:
                at[k] = self.taken[k]
            elif g.result is not None:
                at[k] = final
            else:
                raise ValueError(f"no snapshot at round {k}: the game timed "
                                 f"out without reaching it")
        out["at_rounds"] = at
        return out


# THE GAME LOOP, once (the engine refactor's Stage 0.2, §0z328). Nine
# `simulate()` functions each carried this body: a fresh hold list (§0z100),
# the game built, the opening hand, the RNG sealed (§0z17), one round per
# turn with a snapshot after each (§0z93), the output assembled (§0z32). They
# differed in three places, which are the parameters below: the output
# function (lorehold, tivit and saga add keys to `finish`'s), a step after
# the last round (karlov stamps the win it did not stamp in play, §0z323),
# and a ROUND that is more than one turn (tivit's extra turns, `play_round`,
# which returns the rounds played so far). And in one place by accident:
# the turn count when a cfg names none was 10 in two engines and 20 in
# seven. `DEFAULT_TURNS` is the one number now, `experiment.DEFAULT_CFG`'s.
DEFAULT_TURNS = 10


# SWITCHES THAT RESTORED A RULES VIOLATION, REMOVED (the engine refactor's
# Stage 3.4, §0z335; CLAUDE.md: a rules correction gets no switch). The
# rules' behaviour is the only one; the old one is in git history and its
# measurement under its section. A cfg that still sets one is REFUSED by
# `run_game`: a removed key would otherwise be ignored, and an old
# diagnostic's arm would silently measure the same game twice.
REMOVED_SWITCHES = {
    "charge_life_costs": "§0z7 (119.4: a life cost is paid)",
    "talisman_coloured_tap": "§0z13 (card text: a Talisman's coloured tap deals 1 damage)",
    "painland_life": "§0z115 (card text: a painland's coloured tap deals 1 damage)",
    "spell_life_costs": "§0z323 (card text: a spell's \"you lose N life\")",
    "response_costs": "§0z323 (601.2: a spell cast on the pod's turn is cast like any other)",
    "mana_colour_legacy": "§0z8 (601.2h: a payment taps the mana it was assigned)",
    "combat_split": "§0v (508.1b: each attacker is declared at a player)",
    "combat_defender": "§0v (read only by combat_split's old path)",
    "pod_damage_full_pod": "§0z9 (card text: \"each opponent loses N\" is N apiece)",
    "dead_opponents_act": "§0z133 (800.4a: a player who has left takes no turn)",
    "pod_end_steps_early": "§0z185 (513.1: every turn has an end step)",
    "death_lookback": "§0z76 (603.10a: a leaves-the-battlefield trigger looks back)",
    "damn_overload": "§0z118 (702.96a: Damn is a wipe only when overloaded)",
    "vote_answers": "§0z138 (card text: Council's Judgment and Vault 11's votes)",
    "whip_text": "§0z85 (card text: Whip of Erebos's lifelink)",
    "whip_reanimate": "§0z85 (card text: Whip of Erebos's reanimation)",
    "rhystic_from_pod": "§0z246 (card text: Rhystic Study on the pod's own casts)",
    "remora_from_pod": "§0z246 (card text: Mystic Remora on the pod's own casts)",
    "pod_gifts_symmetric": "§0z245 (card text: each opponent's own Treasure)",
    "solemn_text": "§0z83 (card text: Solemn Simulacrum's land and draw)",
    "familiar_text": "§0z85 (card text: Filigree Familiar's life and draw)",
    "erebos_death_draw": "§0l (card text: Erebos draws on a death)",
    "artifact_recursion": "§0z19 (card text: rendmaw's artifacts that return)",
    "altar_mana": "§3 (card text: Ashnod's Altar's mana can be spent)",
    "wickerfolk_gy": "§0z125 (card text: Wickerfolk Indomitable's graveyard cast)",
    "attack_triggers": "§0g (card text: \"enters or attacks\")",
    "welcome_mana": "§0z124 (card text: Explosive Welcome's mana)",
    "queen_soldier": "§0z96 (card text: Queen Allenal's Soldier)",
    "devotion_creature_types": "§0l (card text: \"as long as your devotion ... isn't a creature\")",
    "everywhere_enters_tapped": "§0g (card text: Overlord's land enters tapped)",
    "everywhere_is_token": "§0g (card text: Overlord's land is a token)",
    "farewell_modes": "§0z344 (card text: Farewell's modes)",
    "strip_pod_lands": "§0z344 (card text: \"destroy target land\" at the pod)",
    "land_outlets": "§0z112 (card text: High Market and Phyrexian Tower)",
    "finality_aware_ult": "§0z82 (122.1h: a finality counter exiles)",
    "treasures_as_mana": "docs/HISTORY.md, 2026-09-10 (111.10a: a Treasure is one mana)",
    "jitte_stale_holder": "§0z136 (400.7: a returned Jitte is a new object)",
    "rude_awakening_modes": "docs/HISTORY.md, 2026-09-07 (card text: Rude Awakening's modes and entwine)",
    "animated_lands_block": "docs/HISTORY.md, 2026-09-07 (card text: Sylvan Awakening lasts until your next turn)",
    "pod_seat_turns": "§0z376 (500.1: an opponent's turn is taken whole, in seat order)",
    "pod_seat_grow": "§0z376 (500.1: its creatures come after its combat)",
    "pod_card_kills": "§0z374 (104.2: an opponent wins with its cards, no turn is rolled)",
    "clock_shift": "§0z376 (read only by the rolled kill turn, §0z374)",
    "threat_clock_shift": "§0z376 (read only by the rolled kill turn, §0z374)",
    "clock_rearm": "§0z376 (read only by the rolled kill turn, §0z374)",
    "rearm_rule": "§0z376 (read only by the rolled kill turn, §0z374)",
    "threat_rebuild_max": "§0z376 (read only by the rolled kill turn, §0z374)",
    "route_kills": "§0z376 (read only by the rolled kill turn, §0z374)",
    "combat_kills": "§0z376 (read only by the rolled kill turn, §0z374)",
    "kill_size": "§0z376 (read only by the rolled kill turn, §0z374)",
    "kill_pump": "§0z376 (read only by the rolled kill turn, §0z374)",
    "response_pieces": "§0z376 (read only by the rolled kill turn, §0z374)",
    "pod_gate_pieces": "§0z376 (read only by the rolled kill turn, §0z374)",
    "wipe_gate_pieces": "§0z376 (read only by the rolled kill turn, §0z374)",
    "wipe_gate_piece_weight": "§0z376 (read only by the rolled kill turn, §0z374)",
    "land_creature_sick": "§0z332 (302.6: a sick land creature taps for nothing)",
    "fetch_phantom_mana": "§0z332 (a land with no mana ability offers none)",
    "eot_at_cleanup": "§0z187 (514.2: until-end-of-turn effects end in your cleanup)",
    "hand_size_rule": "§0z171 (514.1: discard to the maximum hand size)",
    "decking_loss": "§0z42 (704.5b: a draw from an empty library loses)",
    "combat_targeting": "§0z383 (`attack_threat_weight` 0 is \"open\", 1 is \"threat\")",
    "untapped_blockers": "§0z186 (509.1a: a tapped creature does not block)",
    "commander_damage": "§0z65 (704.6c: 21 combat damage from one commander)",
    "trample": "§0z92 (702.19: trample assigns past a blocker)",
    "granted_keywords": "§0z321 (613: a granted keyword applies)",
    "hexproof_text": "§0z291 (702.11b: hexproof is not the pod's target)",
    "own_wipe_indestructible": "§0z10 (702.12b: indestructible is not destroyed)",
    "own_wipe_commander_returns": "docs/HISTORY.md, 2026-09-04 (903.9a: a commander may go to the command zone)",
    "extra_turn_full": "§0z153 (500.7: an extra turn is a whole turn, directly after)",
    "extra_turns_skip_opponents": "§0z86 (500.7: an extra turn is not the pod's round)",
    "extra_turns_before_pod": "§0z176 (500.7: the extra turns come before the pod)",
    "extra_turns_chain": "§0z86 (502.3: an extra turn untaps, so the chain goes on)",
    "extra_turn_cap": "§0z86 (read only by extra_turns_chain's old path)",
    "copy_etb": "§0z1 (603.6a: a token copy's ETB triggers)",
    "copy_legend_rule": "§0z1 (704.5j: the legend rule)",
    "legend_rule_dies": "§0z322 (704.5j: the legend rule's copy dies)",
    "token_copy_own_card": "§0z175 (707.2: a copy is not the copied object)",
    "tivit_sick_mana": "§0z187 (302.6: a sick creature's {T} waits)",
    "lifelink_snapshot": "§0z309 (510.2: combat damage is dealt at once)",
    "karlov_counters_toughness": "§0z323 (122.1a: a +1/+1 counter is toughness too)",
    "felidar_upkeep_first": "§0z323 (603.4: an intervening-if checks as the upkeep begins)",
    "extort_hybrid": "§0z153 (107.4e: a hybrid pip is its colours)",
    "response_cast_triggers": "§0z323 (601.2: a response is a spell you cast)",
    "flip_etb": "§0z322 (712.14a: a transformed permanent enters)",
    "fetch_two_landfalls": "§0z322 (603.2: each land entering triggers landfall)",
    "proliferate_choose": "§0z322 (701.34a: proliferate chooses any number)",
    "avacyn_text": "§0z335 (card text: Avacyn, Angel of Horror's return)",
    "bloodbat": "§0z229 (card text: Voldaren Bloodcaster's transform)",
    "giada_text": "§0z335 (card text: Giada's counters on every Angel)",
    "mind_stone_draw": "§0z335 (card text: Mind Stone's draw)",
    "norn_shrink": "§0z268 (card text: Elesh Norn's -2/-2 on every body)",
    "norn_text": "§0z151 (card text: Elesh Norn's +2/+2 and -2/-2)",
    "priest_unearth": "§0z335 (card text: Priest of Fell Rites' unearth)",
    "resplendent_pump": "§0z335 (card text: Resplendent Angel's pump)",
    "seer_scry": "§0z335 (card text: Viscera Seer's scry)",
    "shepherd_etb_returns": "§0z75 (card text: Twilight Shepherd's ETB on every entry)",
    "shepherd_text": "§0z75 (card text: Twilight Shepherd's ETB and persist)",
    "speaker_taps": "§0z153 (card text: Speaker of the Heavens' {T})",
    "herald_text": "§0z4 (card text: Herald of War's counter and discount)",
    "malakir_text": "§0z251 (card text: Malakir Rebirth as protection)",
    "finality_exiles": "§0z75 (card text: a finality counter exiles)",
    "despair_etb_returns": "§0z335 (card text: Angel of Despair's ETB on every entry)",
    "ruins_etb_returns": "§0z335 (card text: Angel of the Ruins' ETB on every entry)",
    "serenity_etb_returns": "§0z335 (card text: Angel of Serenity's ETB on every entry)",
    "wurm_route_pieces": "§0z151 (card text: Massacre Wurm's -2/-2 reaches every creature)",
    "wurm_etb_returns": "§0z335 (card text: Massacre Wurm's ETB on every entry)",
    "titan_etb_returns": "§0z335 (card text: Sun Titan's ETB on every entry)",
    "cyberdrive_text": "§0z186 (card text: Cyberdrive Awakener's animation)",
    "havengul_transform": "§0z274 (card text: Havengul Laboratory's transform)",
    "journal_tutor": "§0z207 (card text: Investigator's Journal's tutor)",
    "kambal_batch": "§0z118 (card text: Kambal's drain once per batch)",
    "kambal_copies": "§0z267 (card text: Kambal's copy)",
    "nightblade_life": "§0z207 (card text: Nadier's Nightblade's life)",
    "pile_text": "§0z218 (card text: what a pile of tokens can sacrifice)",
    "soulherder_counters": "§0z269 (card text: Soulherder's counters)",
    "tempting_contract_text": "§0z207 (card text: Tempting Contract's count)",
    "tivit_death_triggers": "§0z207 (card text: tivit's death triggers)",
    "sieve_taps": "§0z335 (card text: Time Sieve's {T})",
    "portal_text": "§0z117 (card text: Coercive Portal's wipe)",
    "tivit_sweepers": "§4 (card text: tivit's wipes)",
    "animated_land_text": "§0z231 (card text: an animated land's indestructible and reach)",
    "animist_reveal": "§0z211 (card text: Animist's Awakening reveals the top X)",
    "journey_text": "§0z253 (card text: Journey of Discovery's drops mode and entwine)",
    "memory_jar": "§0z228 (card text: Memory Jar)",
    "minds_eye_from_pod": "§0z246 (card text: Mind's Eye on the pod's draws)",
    "nylea_any_land": "§0z256 (card text: Nylea's Intervention finds any land)",
    "planeswalker_abilities": "§0z335 (card text: the planeswalkers' loyalty abilities)",
    "storm_cauldron": "§0z135 (card text: Storm Cauldron)",
    "quirion_bounce": "§0z199 (card text: Quirion Ranger)",
    "horn_doubled_legacy": "§0z41 (card text: Horn of Greed draws once a land drop)",
    "land_fetch": "§0z115 (card text: a fetchland searches when played)",
    "terastodon_etb_returns": "§0z257 (card text: Terastodon's ETB on every entry)",
    "apex_from_hand": "§0z178 (card text: Apex of Power's ten only from the hand)",
    "collective_text": "§0z157 (card text: Join the Collective's Borgs)",
    "discard_text": "§0z117 (card text: a discard as cost or after the draw)",
    "draw_lands": "§0z185 (card text: the draw lands' activations)",
    "lorehold_recursion": "§0z54 (card text: lorehold's recursion and self-exile)",
    "rebound": "§0z335 (card text: rebound)",
    "goldspan_targeted": "§0z77 (card text: Goldspan Dragon's Treasure when targeted)",
    "pinnacle_monk_etb": "§0z83 (card text: Pinnacle Monk's ETB)",
    "drc_delirium_pt": "§0z83 (card text: Dragon's Rage Channeler's delirium +2/+2)",
    "furygale_reduction": "§0z124 (card text: Furygale Flocking's cost reduction)",
    "act_pod_count": "§0z153 (card text: Blasphemous Act counts the pod's creatures)",
    "tithe_shared": "§0z151 (card text: Smothering Tithe's shared rule)",
    "angel_of_suffering": "§0z135 (card text: Angel of Suffering's replacement)",
    "biotransference_text": "§0z117 (card text: Biotransference)",
    "cycling": "§0z226 (card text: cycling)",
    "dryad_basic_types": "§0z321 (card text: Dryad of the Ilysian Grove's basic land types)",
    "karoo_bounce": "§0z115 (card text: a karoo returns a land)",
    "land_etb_rules": "§0z115 (card text: a land's enters-tapped conditions)",
    "land_only_if": "§0z115 (card text: a land's activation restrictions)",
    "swarmweaver_deathtouch": "§0z232 (card text: The Swarmweaver's deathtouch)",
    "vault_paid": "§0z115 (card text: Vault of the Archangel's cost)",
    "vigor_counters": "§0z118 (card text: Primal Vigor doubles counters)",
    "elder_fetch": "§0z83 (card text: Sakura-Tribe Elder's fetch)",
    "monologue_from_pod": "§0z246 (card text: Monologue Tax on the pod's casts)",
    "tithe_from_pod": "§0z246 (card text: Smothering Tithe on the pod's draws)",
    "gloomshrieker_text": "§0z83 (card text: Gloomshrieker)",
    "konrad_cleanup": "§0z323 (card text: Syr Konrad sees the cleanup discard)",
    "exemplar_each_turn": "§0z323 (card text: Exemplar of Light once each turn)",
    "sorin_ping_lifelink": "§0z323 (card text: Sorin's ping has lifelink)",
    "lurrus_recast": "§0z84 (card text: Lurrus of the Dream-Den's recast)",
    "exquisite_general": "§0z90 (card text: Exquisite Blood's general clause)",
    "protect_events": "§0z118 (card text: a protection card answers the events its text names)",
    "overseer_taps": "§0z118 (card text: Steel Overseer taps to activate)",
    "woe_strider_escape": "§0z227 (card text: Woe Strider's escape)",
    "hart_fetch": "§0z85 (card text: Burnished Hart's fetch)",
    "shigeki_text": "§0z85 (card text: Shigeki, Jukai Visionary)",
    "snake_types": "§0z153 (card text: Ophiomancer counts any Snake)",
    "beast_static": "§0z188 (card text: Beastmaster Ascension's static +5/+5)",
    "beast_quest": "§0z153 (card text: Beastmaster Ascension's quest counters)",
    "teferi_full": "§0z262 (card text: Teferi's Protection by its text)",
    "ward_text": "§0z224 (card text: ward)",
    "bow_deathtouch": "§0z151 (card text: Bow of Nylea's deathtouch)",
    "vault_deathtouch": "§0z230 (card text: Vault of the Archangel's deathtouch)",
    "rogues_passage": "§0z107 (card text: Rogue's Passage)",
    "dice_replacements": "§0z325 (card text: Barbarian Class and Wyll add a die)",
    "luminarch_per_opponent": "§0z96 (card text: Luminarch Ascension per opponent's turn)",
    # The pod before its real decks (§0z379): creatures from a generated pool,
    # answers at a rate, mana from a rolled row.
    "pod_real_decks": "§0z348 (each opponent plays a real deck from a hand)",
    "pod_bodies": "§0z140 (the pod's creatures are objects)",
    "pod_real_bodies": "§0z342 (each is a card somebody plays)",
    "pod_creature_text": "§0z349 (and does what its text says)",
    "pod_permanent_text": "§0z350 (so do its other permanents)",
    "pod_permanents": "§0z344 (artifacts, enchantments, planeswalkers)",
    "pod_keywords": "§0z341",
    "pod_more_keywords": "§0z343",
    "pod_commanders": "§0z341 (903: each opponent has a commander)",
    "pod_stack": "§0z345 (405: a counterspell can be answered)",
    "pod_mana": "§0z236 (its lands and rocks are cards it drew)",
    "pod_mana_creatures": "§0z247",
    "pod_tax_mana": "§0z238 (601.2h, 508.1d: it pays from that mana)",
    "pod_answer_mana": "§0z239",
    "pod_removal_mana": "§0z240",
    "pod_develop_gated": "§0z247",
    "pod_gate_reserve": "§0z266 (read only by the generated pod)",
    "pod_body_mv_cap": "§0z264 (read only by the generated pod)",
    "pod_growth_rate": "§0z266 (read only by the generated pod)",
    "pod_rate_scale": "§0z242 (read only by the generated pod)",
    "pod_gifts": "§0z241 (your removal's gift goes to its player)",
    "searing_light_bodies": "§0z284 (card text: the exiled creature's own power)",
    "opp_avg_power": "§0z284 (read only by the count of creatures)",
    "gyre_full_x": "§0z132 (damage asks each creature's toughness)",
    "culling_pod_share": "§0z132 (mana value asks each creature)",
    "wurm_kill_share": "§0z151 (-2/-2 asks each creature)",
    "held_answers": "§0z379 (an instant in hand has no other window on your turn)",
    "pod_extra_cards": "§0z379 (a card an opponent draws goes to its hand)",
    "ward_pay_rule": "§0z380 (702.21a: a ward is paid from its mana, on top of the spell)",
    "ward_pay_share": "§0z380 (702.21a: a ward is paid from its mana, on top of the spell)",
    "destroy_share": "§0z348 (each answer of the pod's is a card with a text)",
    "destroy_share_split": "§0z348 (each answer of the pod's is a card with a text)",
    "destroy_share_spot": "§0z348 (each answer of the pod's is a card with a text)",
    "destroy_share_wipe": "§0z348 (each answer of the pod's is a card with a text)",
    "destroy_share_ae": "§0z348 (each answer of the pod's is a card with a text)",
    "pod_threat_from_board": "§0z359 (a rival's board is read, as yours is)",
    "deluge_pod_toughness": "§0z132 (read only without the pod's creatures)",
    "rhystic_rate": "§0z246 (read only without the pod's mana)",
    "monologue_tax_rate": "§0z246 (read only without the pod's mana)",
    "first_wipe_turn": "§0z348 (a wipe is a card of a hand)",
    "held_answer_share": "§0z348 (so is a held answer)",
    "pod_engine_cards": "§0z344 (read only by the generated pod)",
    "pod_black_share": "§0z342 (read only by the generated pod)",
    "pod_utility_share": "§0z342 (read only by the generated pod)",
    "pod_utility_power_max": "§0z342 (read only by the generated pod)",
    "pod_body_power_max": "§0z342 (read only by the generated pod)",
    "pod_body_hand": "§0z342 (read only by the generated pod)",
    "pod_creature_card_share": "§0z342 (read only by the generated pod)",
}


def refuse_removed(cfg) -> None:
    """Raise if `cfg` sets a switch Stage 3.4 removed (`REMOVED_SWITCHES`)."""
    hit = sorted(k for k in cfg if k in REMOVED_SWITCHES)
    if hit:
        raise ValueError(
            "removed switches (the rules' behaviour is the only one; Stage "
            "3.4, §0z335): " + "; ".join(f"{k} -- {REMOVED_SWITCHES[k]}"
                                         for k in hit))


def run_game(make_game, take_turn, cfg, outputs=None, *, play_round=None,
             after_game=None):
    """Play one game to its end and return its output dict.

    `make_game()` builds the game (after `begin_game`, so everything it
    makes is held, §0z100); `take_turn(g)` is one turn of yours and the
    pod's round after it. `outputs(g)` is the output dict (`finish` unless
    the engine adds keys); `play_round(g, played, budget)` replaces
    `take_turn` where one round can be several turns; `after_game(g)` runs
    once the last round is played, before the output is read."""
    refuse_removed(cfg)                    # Stage 3.4, §0z335
    begin_game()                           # §0z100
    g = make_game()
    g.opening_hand()
    # From here the game RNG must never be touched again. §0z17.
    seal_rng(g)
    KW.start(g)                            # §0z393
    listen(g)                        # §0z401
    OPP.before_your_first_turn(g)          # 103.1: who goes first, §0z362
    out_fn = outputs or finish
    snaps = Snapshots(cfg)                 # §0z93
    turns = cfg.get("turns", DEFAULT_TURNS)
    if play_round is None:
        for i in range(turns):
            take_turn(g)
            if g.result is not None:
                break
            snaps.after_round(g, i + 1, out_fn)
    else:
        played = 0
        while played < turns and g.result is None:
            played = play_round(g, played, turns)
            # A round ends after its extra turns. Under the legacy horizon
            # (`horizon_counts="turns"`) `played` can jump past a snapshot
            # round, and `attach` then raises rather than guess.
            snaps.after_round(g, played, out_fn)
    if after_game is not None:
        after_game(g)
    return snaps.attach(g, out_fn(g))


PAINFUL_RANK = 1.5     # tap_reluctance's rank for a land that deals damage


def tap_reluctance(g: BaseGame, p: Permanent) -> tuple:
    """How much we would rather NOT tap this permanent for mana.

    The order `spend` has always used, lifted out so `can_pay` can break ties
    with it: a real pilot taps lands and non-creature rocks before dorks,
    because a creature tapped for mana in the precombat main phase cannot
    attack. Lands first, then rocks, then mana creatures (biggest last), then
    Enduring Vitality fodder.
    """
    c = p.card
    # Ancient Tomb hurts, so it is the land tapped LAST -- after the rocks,
    # before any creature (§0z113). A pilot taps it when the mana is needed;
    # `can_pay` reads PAINFUL_RANK ahead of colour surplus for that reason.
    if c.name == "Ancient Tomb":
        return (PAINFUL_RANK, 0)
    if c.is_land or c.name == "Everywhere token":
        return (0, 0)
    if c.mana_ability and not c.is_creature:
        return (1, 0)
    if c.mana_ability and c.is_creature:
        return (2, g.power_of(p))
    return (3, g.power_of(p))


PIPS = frozenset("WUBRGC")


def hand_colour_demand(g: BaseGame) -> dict:
    """How many coloured pips of each colour the cards in hand still want.

    SCARCITY ALONE CANNOT BREAK A REAL TIE. With one Plains and two Mountains,
    paying {1}{R} spends a Mountain on the pip and then has to choose between
    the Plains and the last Mountain for the generic -- one unit of each, so
    the scarcity rule sees a tie and the choice falls back to board order. The
    tiebreak that exists in the real game is the HAND: if you are holding a
    white card, the Plains is the one to keep.

    Cheap, and available exactly where it is needed -- `available_mana` has
    the game, and the weights it builds are already plumbed through to
    `can_pay`. Lands in hand are skipped (they have no coloured pips) and so
    is the commander, which is not in hand.
    """
    demand: dict = {}
    for c in getattr(g, "hand", ()):
        if c.is_land:
            continue
        for color, n in c.cost.items():
            if n and color in PIPS:
                demand[color] = demand.get(color, 0) + n
    return demand


def treasure_weight(g: BaseGame, src, demand=None) -> tuple:
    """The weight of a Treasure's unit appended to a pool (§0z331, item 60).

    `ManaUnits.FOREIGN`'s rank -- the most reluctant tier -- and the hand's
    demand for the unit's colours, the largest over them, which is what
    `available_mana` gives an any-colour land. FOREIGN's own demand is 0,
    and `can_pay` pays generic from the biggest SURPLUS first (a colour's
    supply minus that demand): so a land whose colour the hand wants was
    kept and the Treasure -- which makes that colour too, and is gone once
    spent -- was spent before it. Tivit's pool weights its Treasures so
    always (§0z331); `treasure_unit_weight` is the other engines' switch.
    """
    if demand is None:
        demand = hand_colour_demand(g)
    return (ManaUnits.FOREIGN[0],
            max((demand.get(c, 0) for c in src), default=0), 0)


def treasure_unit_weight(g: BaseGame, src, demand=None) -> tuple:
    """A Treasure unit's weight in shilgengar's, rendmaw's, lorehold's and
    azusa's pools: `treasure_weight` under `treasure_demand` (ON, FLIPPED
    by the owner 2026-12-18, item 60), else `ManaUnits.FOREIGN` (the old
    weight, demand 0).

    `treasure_demand_weighted` counts the units it weighted with a demand
    above 0 -- the only ones whose weight differs from FOREIGN -- so a game
    where it reads 0 paid every payment as the OFF game did. Written only
    ON: a key the OFF game never writes is not in its output (§0z333).
    Measured on the four decks under §0z334.
    """
    if not g.cfg.get("treasure_demand", True):
        return ManaUnits.FOREIGN
    w = treasure_weight(g, src, demand)
    if w[1]:
        g.m["treasure_demand_weighted"] += 1
    return w


def plus_counters(g, n: int) -> int:
    """How many +1/+1 counters are put when an effect says `n` (§0z118).
    Primal Vigor's second clause: "If one or more +1/+1 counters would be
    put on a creature, twice that many +1/+1 counters are put on that
    creature instead." It was said in trostani (`counter_doubler`) and
    nowhere in rendmaw, which has six cards that put counters. Loyalty
    counters are not +1/+1 counters and do not read this."""
    return n * 2 ** g.count("Primal Vigor")


def backwoods_pool(units, land):
    """Remove the land's own mana from `units` IN PLACE and return it: its
    {T} is part of the cost. In place is right either way -- if the
    activation goes ahead the land is tapped, and it is the last ability in
    the pass, so nothing later reads the pool."""
    owners = getattr(units, "owners", None) or []
    for i in range(len(units) - 1, -1, -1):
        if i < len(owners) and owners[i] is land:
            units.pop(i)
    return units


# ----------------------------------------------------------------------------
# Land rules (§0z115): how a land enters, what it costs, what it is
# ----------------------------------------------------------------------------
#
# Read from `LAND_RULES` and `LAND_TYPES`, which `tools/tag_flying.py`
# generates from each land's Scryfall text -- the subtype rule (§0z4) pointed
# at land text. Every engine that plays a land through `play_land` (rendmaw,
# lorehold, karlov, tivit, shilgengar) gets these; azusa plays its own and
# trostani has its own copy, which `tests/test_land_rules.py` checks agrees.
# The enters-tapped conditions and the shocklands' 2 life, a fetchland's
# search, a karoo's bounce, and Tainted Field's Swamp and Temple of the False
# God's five had switches that restored the pre-§0z115 behaviour; they were
# removed in Stage 3.4 (§0z335).

BASIC_NAMES = frozenset({"Plains", "Island", "Swamp", "Mountain", "Forest",
                         "Wastes"})


def land_types(card) -> tuple:
    """A land's basic land types -- Plains, Island, Swamp, Mountain, Forest
    -- from its type line. A basic is its own; a shock or a battle land has
    two; a Command Tower has none."""
    if card.name == "Everywhere token":        # "that is every basic land type"
        return BASIC_TYPES
    return LAND_TYPES.get(card.name, ())


# DRYAD OF THE ILYSIAN GROVE: "Lands you control are every basic land type in
# addition to their other types." 305.7: "If a land gains one or more land
# types in addition to its own, it keeps its land types and rules text, and it
# gains the new land types and mana abilities" -- each basic type's intrinsic
# "{T}: Add [mana symbol]" (305.6). ONE rule for every engine that plays lands
# through this module (§0z321): the pool read it as rendmaw's colours (B, G,
# C, hard-coded in `available_mana`) and never as land types, and the Saga
# engine had to replace the units itself (§0z319). BLIND TO a land you control that is not on the
# battlefield (none is) and to azusa's and trostani's own land code, which
# play no Dryad.
DRYAD = "Dryad of the Ilysian Grove"
BASIC_TYPES = ("Plains", "Island", "Swamp", "Mountain", "Forest")
BASIC_COLOURS = frozenset("WUBRG")


def dryad_on(g) -> bool:
    return g.has(DRYAD)


def is_swamp_now(g, card) -> bool:
    """Crypt Ghast's "Whenever you tap a Swamp": a land tagged "swamp" in its
    deck module (karlov's), or any land under Dryad (no list holds both)."""
    return "swamp" in card.tags or dryad_on(g)


def land_types_now(g, card) -> tuple:
    """The basic land types of a land you CONTROL, now: its own, or every one
    under Dryad of the Ilysian Grove. A land in a library or a hand has only
    its own (`land_types`)."""
    return BASIC_TYPES if dryad_on(g) else land_types(card)


def controls_type(g, kind: str, exclude=None) -> bool:
    return any(p.card.is_land and kind in land_types_now(g, p.card)
               for p in g.board if p is not exclude)


def land_colours(g, card) -> frozenset:
    """The colours a land can tap for NOW. Tainted Field: "{T}: Add {C}.
    {T}: Add {W} or {B}. Activate only if you control a Swamp." -- without
    a Swamp it makes {C} only."""
    rule = LAND_RULES.get(card.name, {}).get("only_if")
    if (rule and rule[0] == "control"
            and not controls_type(g, rule[1])):
        return frozenset({"C"})
    return card.produces


ANY_COLOUR = frozenset("WUBRG")
COLOURLESS = frozenset("C")
# {name: (what feeds it, out, out, its own mana)}: every card in a list whose
# text is "{1}, {T}: Add {X}{Y}." or "{X/Y}, {T}: Add ..." (§0z403).
# `tests/test_mana_text.py` reads the texts and compares.
CONVERTERS = {
    **{f"{n} Signet": (None, *map(frozenset, p), None) for n, p in (
        ("Azorius", "WU"), ("Boros", "RW"), ("Dimir", "UB"), ("Golgari", "BG"),
        ("Gruul", "RG"), ("Izzet", "UR"), ("Orzhov", "WB"), ("Rakdos", "BR"),
        ("Selesnya", "GW"), ("Simic", "GU"))},
    "Sungrass Prairie": (None, frozenset("G"), frozenset("W"), None),
    **{n: (frozenset(p), frozenset(p), frozenset(p), COLOURLESS)
       for n, p in (("Fetid Heath", "WB"), ("Rugged Prairie", "RW"))},
}
CONVERTERS = {n: Converts(a, (b, c), d) for n, (a, b, c, d) in CONVERTERS.items()}
# "{T}: Add one mana of any color that a land an opponent controls could
# produce."
THEIR_LANDS = frozenset({"Exotic Orchard", "Fellwar Stone"})


def their_colours(g) -> frozenset:
    """The colours the opponents' lands could make, for `THEIR_LANDS`."""
    bits = 0
    for o in OPP.living(g):
        for land in o.deck.fields:
            bits |= land.makes
    return frozenset(c for c, b in PC.LETTERS.items() if bits & b and c != "C")


def cavern_type(g) -> str:
    """"As this land enters, choose a creature type": ONE type, and THE
    OWNER'S POLICY (2027-01-02, §0z405): the commander's, unless there is a
    creature in hand you want to resolve more. Who wants what is read on the
    scale the table counters by (`opponents.counter_threat`): a creature it
    would counter, castable by two lands from now, against the commander while
    it waits in the command zone. Of a card's types, the one most of the deck
    shares. `cavern_names` "commander" never names another."""
    def types(c):
        return CREATURE_SUBTYPES.get(c.name, ())

    ours = [c for c in (*g.hand, *g.library) if c.is_creature]
    mine = types(g.commander)
    want = []
    if g.cfg.get("cavern_names", "wanted") == "wanted":
        reach = sum(p.card.is_land for p in g.board) + 2
        fear = g.cfg.get("counter_threshold", 4.0)
        want = [c for c in g.hand if c.is_creature and types(c)
                and sum(c.cost.values()) <= reach
                and OPP.counter_threat(g, c) >= fear]
    best = max([*([] if g.commander_cast else [g.commander]), *want],
               key=lambda c: (OPP.counter_threat(g, c),
                              not set(mine).isdisjoint(types(c))),
               default=g.commander)
    both = set(mine) & set(types(best)) or set(types(best)) or set(mine)
    return max(sorted(both), key=lambda t: sum(t in types(c) for c in ours),
               default="")


def as_enters(g, perm) -> None:
    """What is chosen as a permanent enters (614.12), on the permanent: every
    way a land of yours enters comes through here."""
    if perm.card.name == "Cavern of Souls":
        perm.named = cavern_type(g)
        g.m["cavern_named"] += 1
        g.m["cavern_named_other"] += perm.named not in CREATURE_SUBTYPES.get(
            g.commander.name, ())


def restricted(g, name, perm=None):
    """CAVERN OF SOULS: "{T}: Add {C}. {T}: Add one mana of any color. Spend
    this mana only to cast a creature spell of the chosen type, and that spell
    can't be countered." PLAZA OF HEROES: "{T}: Add {C}. {T}: Add one mana of
    any color. Spend this mana only to cast a legendary spell. {T}: Add one
    mana of any color among legendary permanents you control." """
    if name == "Cavern of Souls":
        kind = perm.named if perm is not None and perm.named else cavern_type(g)
        return Only(COLOURLESS, ANY_COLOUR, lambda c: c.is_creature
                    and kind in CREATURE_SUBTYPES.get(c.name, ()), True)
    mine = {c for p in g.board if p.card.name in LEGENDARY
            for c in p.card.cost if c in ANY_COLOUR}
    return Only(COLOURLESS | mine, ANY_COLOUR, lambda c: c.name in LEGENDARY)


RESTRICTED = frozenset({"Cavern of Souls", "Plaza of Heroes"})
PALACE = "Opal Palace"
# A land or rock whose mana is not its `produces`.
OWN_MANA = frozenset(CONVERTERS) | THEIR_LANDS | RESTRICTED | {PALACE}


def own_mana(g, name, perm=None):
    if name in CONVERTERS:
        return CONVERTERS[name]
    if name == PALACE:
        # "{T}: Add {C}. {1}, {T}: Add one mana of any color in your
        # commander's color identity." Its counters: `karlov.palace_pay`.
        return Converts(None, (ANY_COLOUR & set(g.commander.cost),
                               frozenset()), COLOURLESS)
    return their_colours(g) if name in THEIR_LANDS else restricted(g, name, perm)


def with_basics(src):
    """`src` of a land that is every basic land type too (Dryad of the Ilysian
    Grove): any colour for anything, and a Cavern of Souls is still one."""
    more = src | BASIC_COLOURS
    return Only(more, src.rich, src.test, src.marks) if type(src) is Only else more


def land_taps_now(g, perm) -> bool:
    """302.6: a land that is also a CREATURE is summoning sick for its own
    {T} mana ability -- Dryad Arbor, a Forest Dryad token -- as any creature
    is; a plain land is not. The rule, with no switch (§0z332): azusa's
    `land_creature_sick` restored the old pool and was removed."""
    return not (perm.card.is_creature and perm.sick)


def fetch_waits(g, card) -> bool:
    """A fetchland on the battlefield is one that found nothing to fetch
    (they are cracked as they are played): it makes no mana."""
    return "fetch" in LAND_RULES.get(card.name, {})


def land_enters_tapped(g, card, preview: bool = False) -> bool:
    """Does `card` enter tapped, by its own text, given the board NOW (the
    land itself not yet on it)? `preview` asks without paying: a shockland
    is assumed paid when the life can be spared. With no rule the module's
    static `tapped` field answers, which was every land's answer before
    §0z115.

      shock    "you may pay 2 life. If you don't, it enters tapped" -- paid
               while it leaves `shock_life_floor` (15), trostani's rule
      fast     "unless you control two or fewer other lands"
      slow     "unless you control two or more other lands"
      battle   "unless you control two or more basic lands"
      bond     "unless you have two or more opponents"
      check    "unless you control a Plains or a Swamp"
      count    "unless you control three or more other Swamps"
      reveal   "you may reveal a Plains or Swamp card from your hand"
    """
    rule = LAND_RULES.get(card.name, {}).get("etb")
    if rule is None:
        return bool(card.tapped)
    kind = rule[0]
    lands = [p for p in g.board if p.card.is_land]
    if kind == "tapped":
        return True
    if kind == "shock":
        if (g.your_life - 2 < g.cfg.get("shock_life_floor", 15)
                or not can_pay_life(g, 2)):
            return True
        # THE POLICY (`shock_pay`): "floor" pays whenever the floor allows --
        # trostani's rule; "needed" pays only when the untapped land lets a
        # card in hand be cast this turn that could not be without it, and
        # otherwise plays it tapped, as a pilot with nothing to cast does.
        if g.cfg.get("shock_pay", "floor") == "needed":
            units = list(available_mana(g))
            with_it = units + [card.produces]
            if not any(not c.is_land and c.cost
                       and can_pay(c.cost, units) is None
                       and can_pay(c.cost, with_it) is not None
                       for c in getattr(g, "hand", ()) if c is not card):
                return True
        if not preview:
            pay_life(g, 2)
            g.m["shock_life"] += 2
            g.m["life_lost_to_own_cards"] += 2
        return False
    if kind == "fast":
        return len(lands) > 2
    if kind == "slow":
        return len(lands) < 2
    if kind == "battle":
        return sum(1 for p in lands if p.card.name in BASIC_NAMES) < 2
    if kind == "bond":
        return len(OPP.living(g)) < 2
    if kind == "check":
        return not any(t in land_types_now(g, p.card) for p in lands
                       for t in rule[1])
    if kind == "count":
        return sum(1 for p in lands
                   if rule[1] in land_types_now(g, p.card)) < rule[2]
    if kind == "reveal":
        return not any(c is not card and c.is_land
                       and set(land_types(c)) & set(rule[1])
                       for c in getattr(g, "hand", ()))
    raise ValueError(f"unknown land rule {rule!r} for {card.name}")


def modal_land_face(g, card) -> Card:
    """A Pathway is a modal double-faced card with a land on each face: "you
    choose a face as you play it" and it taps for THAT face's colour alone
    (§0z151, `modal_land_face`; `_evasion.MODAL_LANDS`, generated). The deck
    modules carry both colours because Scryfall's `produced_mana` lists both.

    THE PILOT'S CHOICE, said out loud: the colour none of your lands makes
    yet, then the one the nonland cards in hand ask for more, then the one
    with fewer sources. The chosen face is a new `Card` with one colour and
    the same name, as `play_land`'s MDFC land face is; bounced to hand, it
    is the whole card again (`turned`, §0z389).
    """
    if (card.name not in MODAL_LANDS or len(card.produces) < 2
            or not g.cfg.get("modal_land_face", True)):
        return card
    sources = {c: sum(1 for p in g.board
                      if p.card.is_land and c in p.card.produces)
               for c in card.produces}
    demand = {c: sum(h.cost.get(c, 0) for h in g.hand if not h.is_land)
              for c in card.produces}
    col = min(sorted(card.produces),
              key=lambda c: (sources[c] > 0, -demand[c], sources[c]))
    g.m["modal_land_faces"] += 1
    return turned(_replace(card, produces=frozenset({col})), card)


def enter_land(g, card, tapped=None) -> "Permanent":
    """Put a land onto the battlefield by its own entry rule (or `tapped`,
    when the effect that puts it there says so). The caller runs its
    engine's hooks, then `after_land_enters`."""
    card = modal_land_face(g, card)
    t = land_enters_tapped(g, card) if tapped is None else tapped
    perm = Permanent(card=card, tapped=t, sick=True,
                     base_p=card.power, base_t=card.toughness)
    g.board.append(perm)
    as_enters(g, perm)
    if t and not card.tapped:
        g.m["lands_entered_tapped_by_rule"] += 1
    # §0z215: an engine that reads landfall per land sets `land_entry_log`
    # (shilgengar); every other engine has no such attribute and nothing
    # here changes for it. A fetch is two entries, the fetch and its basic.
    log = getattr(g, "land_entry_log", None)
    if log is not None:
        log.append(perm)
    return perm


# "When this land enters, ..." (Scryfall), of the lands the lists hold (§0z400:
# four were tapped lands and nothing more).
LAND_ENTERS = {
    "Temple of Silence": lambda g: scry(g, 1),
    "Temple of Triumph": lambda g: scry(g, 1),
    "Elegant Parlor": lambda g: surveil(g, 1),
    "Bojuka Bog": lambda g: OPP.exile_a_graveyard(g),
}


def after_land_enters(g, perm) -> None:
    """A land's own enter trigger and the pilot's immediate crack (§0z115):
    a karoo returns a land to hand; a fetchland searches."""
    rule = LAND_RULES.get(perm.card.name, {})
    if rule.get("karoo"):
        karoo_bounce(g, perm)
    if "fetch" in rule and perm in g.board:
        crack_land_fetch(g, perm, rule["fetch"])
    own = LAND_ENTERS.get(perm.card.name)
    if own is not None:
        own(g)


def karoo_bounce(g, perm) -> None:
    """Golgari Rot Farm: "When this land enters, return a land you control
    to its owner's hand." Trostani's choice (`karoo_bounce` there): another
    land if there is one -- a tapped basic first -- else itself. It comes
    back as next turn's land drop; this turn's mana from it is gone."""
    others = [p for p in g.board if p.card.is_land and p is not perm]
    target = perm if not others else min(others, key=lambda p: (
        p.card.name not in BASIC_NAMES, not p.tapped, len(p.card.produces)))
    g.board.remove(target)
    g.hand.append(target.card)
    g.m["karoo_bounces"] += 1


def crack_land_fetch(g, perm, rule) -> None:
    """A fetchland, cracked as it is played: "{T}, Pay 1 life, Sacrifice
    this land: Search your library for a Mountain or Plains card, put it
    onto the battlefield, then shuffle." `rule` is (life, types, mode):
    types () is "a basic land card"; mode "tapped" (Evolving Wilds) or
    "untap4" (Fabled Passage: tapped, then untapped with four lands).

    The pick fixes the colour the board has least of, then prefers a land
    that enters untapped -- a Marsh Flats can find Godless Shrine, which
    asks for its own 2 life. With nothing to find it is not cracked. The
    last life point is never paid for a land (`would_pay_life`)."""
    life, types, mode = rule
    if types:
        pool = [c for c in g.library if c.is_land
                and set(land_types(c)) & set(types)]
    else:
        pool = [c for c in g.library if c.is_land and c.name in BASIC_NAMES]
    if not pool or (life and not would_pay_life(g, life)):
        return
    have: dict = {}
    for p in g.board:
        if p.card.is_land and p is not perm:
            for col in p.card.produces:
                have[col] = have.get(col, 0) + 1
    want = hand_colour_demand(g)

    def score(c):
        new = sum(1 for col in c.produces if not have.get(col))
        return (new, max((want.get(col, 0) for col in c.produces), default=0),
                not land_enters_tapped(g, c, preview=True), len(c.produces),
                c.name)
    pick = max(pool, key=score)
    g.board.remove(perm)
    g.graveyard.append(perm.card)
    if life:
        pay_life(g, life)
        g.m["life_lost_to_own_cards"] += life
        g.m["fetch_life"] += life
    remove_card(g.library, pick)
    tapped = True if mode in ("tapped", "untap4") else None
    found = enter_land(g, pick, tapped=tapped)
    if mode == "untap4" and sum(1 for p in g.board if p.card.is_land) >= 4:
        found.tapped = False
    crn_shuffle(g, "land_fetch", g.library)
    g.m["fetches_cracked"] += 1


def vault_of_the_archangel(g, attackers, pay) -> bool:
    """VAULT OF THE ARCHANGEL: "{2}{W}{B}, {T}: Creatures you control gain
    deathtouch and lifelink until end of turn." (§0z115.) ONE rule for
    karlov and shilgengar. Karlov read the Vault as permanent, FREE team
    lifelink -- no mana, no tap -- which is why its land row was +0.0276
    against a Swamp; shilgengar did not model it at all.

    Activated before combat damage, on the mana the main phase left, when
    the attack's power reaches `vault_min_power` (3) -- below that the life
    is worth less than the four mana. Sets `vault_turn`, which the engines'
    lifelink tests read, and since §0z230 `opponents.deathtouch_of` too: a
    Vault turn's attackers kill what blocks them whatever its toughness
    (they killed only by power before -- §0z206's floor 1)."""
    vault = next((p for p in g.board if p.card.name == "Vault of the Archangel"
                  and not p.tapped), None)
    if vault is None or not attackers:
        return False
    power = sum(g.power_of(p) for p in attackers)
    if power < g.cfg.get("vault_min_power", 3):
        return False
    vault.tapped = True                    # {T} is in the cost
    if not pay({"gen": 2, "W": 1, "B": 1}):
        vault.tapped = False
        return False
    g.vault_turn = g.turn
    g.m["archangel_vault_activations"] += 1
    return True


def vault_active(g) -> bool:
    return getattr(g, "vault_turn", None) == g.turn \
        and not getattr(g, "in_pod_phase", False)     # it ended, §0z400


def castle_locthwain(g, pay) -> bool:
    """CASTLE LOCTHWAIN: "{1}{B}{B}, {T}: Draw a card, then you lose life
    equal to the number of cards in your hand." (§0z115.) At the end step,
    on spare mana -- the Shigeki policy (§0z85) -- while the life lost
    (the hand after the draw) is at most `locthwain_max_loss` (2) and
    leaves `locthwain_life_floor` (15). The castle taps first: its own {B}
    cannot pay. `pay(cost)` is the engine's payer and returns True if paid."""
    castle = next((p for p in g.board if p.card.name == "Castle Locthwain"
                   and not p.tapped), None)
    if castle is None or not g.cfg.get("locthwain", True):
        return False
    loss = len(g.hand) + 1
    if (loss > g.cfg.get("locthwain_max_loss", 2)
            or g.your_life - loss < g.cfg.get("locthwain_life_floor", 15)
            or not draw_is_safe(g, 1)):
        return False
    castle.tapped = True
    if not pay({"gen": 1, "B": 2}):
        castle.tapped = False
        return False
    g.draw(1)
    loss = len(g.hand)
    g.your_life -= loss
    g.m["life_lost_to_own_cards"] += loss
    g.m["locthwain_draws"] += 1
    return True


def named_land_mana(g, p) -> int | None:
    """How much mana a land with a NAMED mana rule makes, or None for any
    other land (which then makes its usual 1, or 2 for a karoo). Read by
    `available_mana` AND by `spend`'s fallback: a mana amount said in one
    and not the other is §0z4's doubler trap (§0z113).

      Ancient Tomb    "{T}: Add {C}{C}. This land deals 2 damage to you."
                      -- the damage is charged in `on_mana_tap`.
      Gaea's Cradle   "{T}: Add {G} for each creature you control."
    """
    name = p.card.name
    if name == "Ancient Tomb":
        return 2
    # TEMPLE OF THE FALSE GOD (§0z115): "{T}: Add {C}{C}. Activate only if you
    # control five or more lands." Its module lists one {C}, which tapped for
    # one from the first turn: wrong both ways.
    rule = LAND_RULES.get(name, {}).get("only_if")
    if rule and rule[0] == "lands":
        n = sum(1 for q in g.board if q.card.is_land)
        return 2 if n >= rule[1] else 0
    if name == "Gaea's Cradle":
        return sum(1 for q in g.board if is_battlefield_creature(g, q))
    return None


class IllegalPayment(RuntimeError):
    """An engine paid life its player does not have (119.4)."""


def can_pay_life(g, n) -> bool:
    """119.4: "If a cost or effect allows a player to pay an amount of life
    greater than 0, the player may do so only if their life total is greater
    than or equal to the amount of the payment"; 119.4b: 0 can always be
    paid. A RULE, so no knob reads it. Paying ALL of it is legal, and loses
    (704.5a): declining that is the pilot's (`would_pay_life`). DAMAGE
    (Ancient Tomb, a painland, a Talisman) and "you lose N life" (Phyrexian
    Arena, Anguished Unmaking) are not payments and are never refused."""
    return n <= 0 or g.your_life >= n


def would_pay_life(g, n) -> bool:
    """Can you pay `n` life (119.4), and would this pilot: not the last of
    it, under `life_guard`."""
    return can_pay_life(g, n) and (
        n <= 0 or g.your_life > n or not life_guard(g))


def pay_life(g, n) -> None:
    """EVERY LIFE PAYMENT GOES THROUGH HERE (§0z340). The caller asks first
    (`can_pay_life`, `would_pay_life` or a floor above 0); a payment the
    rules forbid raises, so a site that forgot cannot pass as a result."""
    if not can_pay_life(g, n):
        raise IllegalPayment(f"{n} life of {g.your_life} (119.4)")
    g.your_life -= n


def life_guard(g) -> bool:
    """THE PILOT DOES NOT KILL ITSELF (§0z340, `life_guard`; False is the
    naive pilot). Since 0 life loses at once on your own turn, a choice that
    pays your last life is a choice to lose, and the engines' pilots made it:
    Ancient Tomb tapped at 2 life was most of those games. Read by the mana
    pool (`safe_pain`), by the casts (`opponents.hold_answer`) and by
    shilgengar's Black Market Connections. A MANDATORY loss -- Dark
    Confidant, Phyrexian Arena, Davvol -- is never asked."""
    return bool(g.cfg.get("life_guard", True))


def damaging_taps(g) -> float:
    """The most DAMAGE your untapped sources could deal you this payment:
    what the naive pilot's life payments must be affordable after, since a
    Tomb may be tapped before a horizon land (119.4)."""
    n = 0.0
    for p in g.board:
        if not p.tapped:
            if p.card.name in ALWAYS_PAIN and p.card.name not in PAYS_LIFE:
                n += ALWAYS_PAIN[p.card.name]
            elif p.card.name in PAIN_ON_COLOURED_TAP:
                n += PAIN_ON_COLOURED_TAP[p.card.name][0]
    return n


def legal_pain(name, src, budget):
    """`safe_pain` for the pilot who does not guard its life: only a tap
    that PAYS life is ever refused, and only when it cannot be paid (119.4).
    The budget is your life less `damaging_taps`."""
    if name in PAYS_LIFE:
        return safe_pain(name, src, budget)
    return src, budget


def safe_pain(name, src, budget):
    """(the colours this source may offer, the life left to spend): a land
    that always hurts is left untapped, and a painland or Talisman offers
    only what is free, once its pain would not leave you alive. The budget
    counts every painful source ahead of it as used, so no set of them
    kills you: near death the pool can be short of what a careful payment
    could reach, never over it."""
    dmg = ALWAYS_PAIN.get(name)
    if dmg:
        return (frozenset(), budget) if dmg > budget else (src, budget - dmg)
    hurt = PAIN_ON_COLOURED_TAP.get(name)
    if hurt is not None and hurt[1] & src:
        if hurt[0] > budget:
            return src - hurt[1], budget
        return src, budget - hurt[0]
    return src, budget


LIFE_GUARD_AT = 20       # above this no set of painful taps can kill you


def available_mana(g: BaseGame) -> list[frozenset]:
    """Enumerate one entry per point of mana available this turn.

    RETURNS A `ManaUnits`, which also carries WHICH PERMANENT PRODUCED EACH
    UNIT and how reluctant we are to tap it. Before 2026-09-11 that mapping
    was thrown away the moment this returned, so `can_pay` proved a
    colour-correct payment and `spend` then tapped a different set of
    permanents chosen by board order -- the engine made a payment it had not
    proved. See §0z8.

    It is still a `list[frozenset]` to every caller, so all six engines'
    existing `units = available_mana(g)` sites are untouched.
    """
    units: list[frozenset] = []
    owners: list = []
    weights: list = []
    # Dryad of the Ilysian Grove: every land also taps for each basic type's
    # colour (`land_types_now`, §0z321).
    dryad_rule = dryad_on(g)
    any_color = frozenset({"B", "G", "C"})
    demand = hand_colour_demand(g)
    wants: dict = {}            # per colour set: twenty Forests ask once

    def add(src, n, owner):
        # A SOURCE THAT MAKES NO MANA OFFERS NONE (§0z135, §0z332): an empty
        # unit paid GENERIC in `can_pay` -- Eye of Ugin's, a fetch's.
        if not src:
            return
        # (tap order, how badly the hand wants this source's colours, power).
        # Tap order stays PRIMARY -- a land is still spent before a mana
        # creature -- and the hand's demand breaks ties inside a tier, so the
        # last source of a colour something in hand needs is spent last.
        rank, power = tap_reluctance(g, owner)
        want = wants.get(src)
        if want is None:
            want = wants[src] = max((demand.get(c, 0) for c in src),
                                    default=0)
        units.extend([src] * n)
        owners.extend([owner] * n)
        weights.extend([(rank, want, power)] * n)

    # An engine's own gate on a land and its doublers (azusa: a token Storm
    # Cauldron would return; Nissa, Autumn Willow, Ashaya), declared on
    # `BaseGame` (§0z332). A doubler's units carry the SAME owner and follow
    # that permanent's own, so one tap covers both.
    live = getattr(g, "land_mana_live", None)
    extra = getattr(g, "extra_mana", None)
    budget = None                     # the life the painful taps may spend
    pain = safe_pain
    if g.your_life <= LIFE_GUARD_AT:
        if life_guard(g):
            budget = g.your_life - 1
        else:                         # the RULE alone, 119.4
            budget, pain = g.your_life - damaging_taps(g), legal_pain
    for p in g.board:
        if p.tapped:
            continue
        c = p.card
        if c.is_land:
            if fetch_waits(g, c):
                continue              # a fetch is a search, not a mana source
            if not land_taps_now(g, p):
                continue              # 302.6: a summoning-sick land creature
            if live is not None and not live(p):
                continue
            src = (own_mana(g, c.name, p) if c.name in OWN_MANA
                   else land_colours(g, c))
            if dryad_rule:
                src = with_basics(src)
            if budget is not None:
                src, budget = pain(c.name, src, budget)
                if not src:
                    continue          # it would be the last life you have
            amt = named_land_mana(g, p)
            if amt is None and "bounce" in c.tags:
                # A KAROO makes "{B}{G}": one of each, never {B}{B} (§0z400)
                each = sorted(c.produces) if not dryad_rule else ()
                for col in (each if len(each) == 2 and src == c.produces
                            else (src, src)):
                    add(frozenset(col), 1, p)
            else:
                add(src, 1 if amt is None else amt, p)
            # Crypt Ghast: "Whenever you tap a SWAMP for mana, add an
            # additional {B}." Swamp is a land subtype the Card model does not
            # carry, so the lands that actually have it are tagged "swamp" in
            # the deck module — for Karlov that is the basics plus Godless
            # Shrine, and NOT Tainted Field, Caves of Koilos, Fetid Heath or
            # the rest, which only produce black.
            if is_swamp_now(g, c) and g.has("Crypt Ghast"):
                add(frozenset({"B"}), 1, p)
        elif c.mana_ability:
            if c.is_creature and p.sick:
                continue
            amt, colors = c.mana_ability
            if c.name in OWN_MANA:
                colors = own_mana(g, c.name)
            if budget is not None:
                colors, budget = pain(c.name, colors, budget)
            add(colors, amt, p)
        elif c.name == "Everywhere token":
            add(any_color, 1, p)
        if extra is not None:
            for src, n in extra(p):
                add(src, n, p)

    # Enduring Vitality: creatures tap for mana of any colour
    if g.has("Enduring Vitality"):
        for p in g.board:
            if (is_battlefield_creature(g, p) and not p.tapped and not p.sick
                    and not p.card.mana_ability):
                add(any_color, 1, p)

    for f in g.floated:                     # in your pool already: first
        units.append(f.unit)
        owners.append(f)
        weights.append((-1, 0, 0))
    return ManaUnits(units, owners, weights,
                     surplus=g.cfg.get("mana_surplus", True))


# "As this land enters, you may pay 3 life. If you don't, it enters tapped"
# (Scryfall): the land sides of the double-faced cards that say so.
BOLT_LANDS = ("Agadeem's Awakening", "Emeria's Call", "Shatterskull Smashing",
              "Sea Gate Restoration", "Turntimber Symbiosis",
              "Pinnacle Monk")


def bolt_land(g, card, preview=False) -> bool:
    """Is 3 life paid for `card`'s land side to enter untapped (§0z400)? THE
    POLICY is a shockland's: while it leaves `shock_life_floor`, and only
    when the mana lets a card in hand be cast this turn."""
    if not card.name.startswith(BOLT_LANDS) or not can_pay_life(g, 3) \
            or g.your_life - 3 < g.cfg.get("shock_life_floor", 15):
        return False
    units = list(available_mana(g))
    more = units + [frozenset(card.land_face[0])]
    if not any(not c.is_land and c.cost and can_pay(c.cost, units) is None
               and can_pay(c.cost, more) is not None
               for c in g.hand if c is not card):
        return False
    if not preview:
        pay_life(g, 3)
        g.m["shock_life"] += 3
        g.m["life_lost_to_own_cards"] += 3
    return True


def play_land(g: BaseGame):
    """Prefer an untapped land that fixes a colour we are short on."""
    if g.land_drops_used >= g.land_drops:
        return
    lands = [c for c in g.hand if c.is_land]
    mdfc = [c for c in g.hand if c.land_face and not c.is_land]
    if mdfc and len(lands) == 0:
        # No real land in hand: the back face is why you play these.
        lands = mdfc
    elif mdfc and sum(1 for p in g.board if p.card.is_land) < g.cfg.get("mdfc_land_floor", 5):
        lands = lands + mdfc
    if not lands:
        return
    # A KAROO NEEDS A LAND TO RETURN (§0z172). "When this land enters, return
    # a land you control to its owner's hand": with no other land on the
    # battlefield it returns ITSELF, and the drop bought nothing. The score
    # below ranks new colours first, so on an empty board a two-colour karoo
    # beat every basic -- and came back to hand, and won the next turn's drop
    # the same way: in rendmaw, 567 of Golgari Rot Farm's 887 entries in 2,000
    # games returned itself. No pilot plays it there while another land is in
    # hand. Found because the cleanup step (§0z171) discarded the looping Rot
    # Farm and the deck won MORE. `karoo_needs_land=False` restores the loop.
    if (g.cfg.get("karoo_needs_land", True)
            and not any(p.card.is_land for p in g.board)):
        rest = [c for c in lands
                if not LAND_RULES.get(c.name, {}).get("karoo")]
        if rest:
            lands = rest
    have = set()
    for p in g.board:
        if p.card.is_land:
            have |= p.card.produces

    def face(c: Card):
        if c.is_land:
            return c.produces, land_enters_tapped(g, c, preview=True)
        return frozenset(c.land_face[0]), c.land_face[1] \
            and not bolt_land(g, c, preview=True)

    def score(c: Card):
        prod, tapped = face(c)
        return (len(prod - have), not tapped, len(prod), c.multitype)

    best = max(lands, key=score)
    remove_card(g.hand, best)
    prod, tapped = face(best)
    if not best.is_land:                      # played as its land face
        tapped = best.land_face[1] and not bolt_land(g, best)
        best = turned(Card(name=best.name + " (land)",
                           types=frozenset({"Land"}), is_land=True,
                           produces=prod, tapped=tapped), best)
        perm = enter_land(g, best, tapped)    # a landfall like any (§0z400)
    else:
        perm = enter_land(g, best)            # its own rule (§0z115)
    g.land_drops_used += 1
    g.play_card_trigger(best)
    run_etb(g, perm)
    after_land_enters(g, perm)


def late_land_drop(g, step=None) -> bool:
    """A land drop taken LATER in the turn than the land step (§0z182).

    CR 305.1 / 505.6b: you may play a land in EITHER main phase, whenever you
    have priority, the stack is empty and a drop is left. Four engines
    (lorehold, karlov, tivit, shilgengar) took their one drop before main
    phase 1 and never again, so a land DRAWN after it -- a cantrip, a
    rummage, Skullclamp, a combat trigger -- waited a whole turn with the
    drop unused. Rendmaw and azusa already had a second land step after
    combat.

    Called at the end of a main phase, and at the start of main phase 2. It
    plays a land only if a drop is unused and a land (or a land face) is in
    hand, through the engine's own land step (`step`, default `play_land`:
    shilgengar's runs its landfall), and returns whether one was played, so
    the caller re-runs the main phase on the new mana. When it returns False
    nothing has changed, which is the identity `run_knob_ab` checks on
    `late_land_drops`. `late_land_drop=False` is the old engine."""
    if not g.cfg.get("late_land_drop", True):                  # §0z182
        return False
    if g.result is not None or g.land_drops_used >= g.land_drops:
        return False
    if not any(c.is_land or c.land_face for c in g.hand) and not (
            getattr(g, "top_wants_land", lambda: False)()
            and top_finds(g, "land", lambda c: c.is_land)):   # §0z382
        return False
    before = g.land_drops_used
    (step or play_land)(g)
    if g.land_drops_used == before:
        return False
    g.m["late_land_drops"] += 1
    return True


def late_land_main2(g) -> bool:
    """Do rendmaw and azusa take a land drop at the END of main phase 2
    (§0z187)? Their second land step runs as main 2 begins, so a land drawn
    IN main 2 -- a cantrip, Skullclamp, a Clue -- waited a turn, as the
    other four engines' did before §0z182. `late_land_main2=False` is the old
    engine; `late_land_drop=False` turns this off too, as it does every late
    drop."""
    return bool(g.cfg.get("late_land_main2", True))           # §0z187


def pool_after(units, pay_idx) -> "ManaUnits":
    """The pool a LATER cast this turn would see, once `pay_idx` is spent.

    `spend` taps each paid unit's OWNER, so every other unit that permanent
    offered leaves the board's pool with it, and floats until the phase ends
    (`leftovers`, §0z403): a Sol Ring paying one of its two has one left. An
    ownerless unit (a Treasure, Castle Garenbrig's pool, anything a caller
    appended) goes alone. That is the whole of the prediction; it is a read,
    and it taps nothing.
    """
    paid = set(pay_idx) | set(getattr(pay_idx, "also", ()))
    owners = getattr(units, "owners", None)
    if owners is None or len(owners) != len(units):
        owners = [None] * len(units)
    gone = {id(owners[i]) for i in paid
            if i < len(owners) and owners[i] is not None}
    keep = [i for i in range(len(units)) if i not in paid
            and (owners[i] is None or id(owners[i]) not in gone)]
    weights = getattr(units, "weights", None) or [ManaUnits.FOREIGN] * len(units)
    left = leftovers(units, pay_idx)
    return ManaUnits([units[i] for i in keep] + left,
                     [owners[i] for i in keep] + [None] * len(left),
                     [weights[i] for i in keep] + [(-1, 0, 0)] * len(left),
                     getattr(units, "surplus", True))


def cast_rank(g, card) -> tuple:
    """THE CAST RULE every main phase ranks its options by (queue item 42,
    §0z192 finding 3, §0z193): the deck's `priority`, then mana value.

    It was one line written out seven times (§0u, §0z30), and rendmaw's copy
    alone added +3 to a `ramp` card through turn 5 while lorehold's and
    tivit's `ramp` tags went unread (§0z12's shape). Measured, the bonus is a
    null in all three decks that carry the tag (§0z193), and THE OWNER SET
    IT TO 0 FOR EVERY DECK (2026-11-11): one rule. `ramp_rank_bonus` is the
    legacy switch -- 3 restores rendmaw's old ranking (and gives it to any
    engine run with it) -- and `ramp_rank_turns` (5) its turn limit, read
    against `g.turn` as rendmaw's copy read it.

    The option FILTERS stay per engine (wipes, holds, Lurrus, the graveyard
    cast); only the ranking is shared."""
    bonus = g.cfg.get("ramp_rank_bonus", 0.0)
    if (bonus and "ramp" in card.tags
            and g.turn <= g.cfg.get("ramp_rank_turns", 5)):
        return (card.priority + bonus, card.mv)
    return (card.priority, card.mv)


def lookahead_pick(g, options, units, rank, cost_of, pay_of):
    """QUEUED ITEM 18 (§0z43): the greedy pick, unless casting it STRANDS a card that
    casting first would have kept.

    Every engine's `main_phase` casts `max(options, key=rank)` and never asks
    whether that payment makes another affordable card unaffordable. With
    `cast_lookahead` on, before the greedy pick G is cast this asks, for each
    other option O: is O affordable now, unaffordable once G is paid, and is G
    STILL affordable once O is paid? If so, casting O first casts BOTH, and
    greedy casts one. The highest-ranked such O is returned instead of G.

    IT NEVER DROPS THE GREEDY PICK. It only reorders, so G is still cast next
    iteration from the pool the prediction said would pay for it. That is a
    deliberate limit, and it is why this does NOT settle §0z8's own case:
    there, Voice of the Blessed {W}{W} and Lurrus {1}{W}{B} could not both be
    cast from the mana on the table, and `priority` ranks Voice higher -- so
    any policy that trusts `priority` casts Voice. Whether Lurrus is the
    better card is a claim about the PRIORITY NUMBERS (item 18's second half,
    that every deck's priorities were tuned while which land got tapped was
    arbitrary), and no lookahead can answer that by itself.

    One engine-specific thing each caller supplies: `cost_of(item)` is the
    cost dict that item would pay (its chosen MODE, §1b), and `pay_of(item)`
    its payment indices into `units`. Returns the item to cast; with the knob
    off it is exactly `max(options, key=rank)`, so the default path is the
    old path.
    """
    best = max(options, key=rank)
    # §0z43: off by default -- measured, not yet adopted
    if not g.cfg.get("cast_lookahead", False) or len(options) < 2:
        return best
    after_best = pool_after(units, pay_of(best))
    rescues = []
    for it in options:
        if it is best or it[0] is best[0]:
            continue
        if can_pay(cost_of(it), after_best) is not None:
            continue                    # not stranded: greedy casts both
        if can_pay(cost_of(best), pool_after(units, pay_of(it))) is not None:
            rescues.append(it)
    if not rescues:
        return best
    g.m["lookahead_reorders"] += 1
    return max(rescues, key=rank)


def damage_you(g, n: float) -> float:
    """DAMAGE dealt to YOU -- not life loss, not a life payment -- and the
    damage that actually reaches your life total (§0z135).

    ANGEL OF SUFFERING, verified against Scryfall 2026-10-14: "If damage
    would be dealt to you, prevent that damage and mill twice that many
    cards." With it out, nothing reaches you and twice the damage is milled
    from the top of your library. The pod's chip damage is an EXPECTATION, a
    fraction, so the mill carries its remainder between hits
    (`angel_mill_owed`). It cuts both ways, which is why it was blind: since
    §0z42 a library milled empty loses on the next draw.

    The one rule for every site that DEALS damage to you: the pod's combat
    (`opponents.chip_damage_seat` and its attacks), painlands and Talismans
    (`charge_coloured_pain`), Ancient Tomb (`on_mana_tap`), shilgengar's
    Midnight Reaper. Life LOSS (Phyrexian Arena, Dark Prophecy) and life
    PAYMENTS (fetches, the horizon lands) are not damage and do not come
    here."""
    if n <= 0 or not g.has("Angel of Suffering"):
        return n
    owed = getattr(g, "angel_mill_owed", 0.0) + 2.0 * n
    k = int(owed + 1e-9)
    g.angel_mill_owed = owed - k
    k = min(k, len(g.library))
    for _ in range(k):
        g.graveyard.append(g.library.pop())
    g.m["angel_prevented"] += n
    g.m["angel_milled"] += k
    return 0.0


def on_mana_tap(g, p: Permanent):
    """A permanent was just tapped FOR MANA. Called from BOTH of `spend`'s
    tap paths -- a rule said in one of them and not the other is §0z4's
    mana-doubler trap. Twitching Doll: "{T}: Add one mana of any color. Put a
    nest counter on this creature." (§0z58)

    NOT EVERY OWNER IS A PERMANENT: azusa's pool carries `FloatingMana`
    owners, which have no card. The first version read `p.card` and crashed
    every azusa game that spent floating mana -- caught by
    check_unchanged_decks, the gate that runs all six decks."""
    card = getattr(p, "card", None)
    # ANCIENT TOMB (§0z113) AND THE HORIZON LANDS (§0z115): a land that hurts
    # on EVERY tap ("{T}: Add {C}{C}. This land deals 2 damage to you.";
    # "{T}, Pay 1 life: Add {R} or {W}.") pays here, once per TAP, so both
    # of `spend`'s paths charge it.
    dmg = ALWAYS_PAIN.get(card.name) if card is not None else None
    if dmg:
        if card.name == "Ancient Tomb":       # DAMAGE; the rest pay life
            dmg = damage_you(g, dmg)
            g.your_life -= dmg
        else:
            pay_life(g, dmg)
        g.m["life_lost_to_own_cards"] += dmg
        g.m["tomb_damage" if card.name == "Ancient Tomb"
            else "painland_life"] += dmg
    if card is not None and card.name == "Gaea's Cradle":
        g.m["cradle_taps"] += 1
        g.m["cradle_mana"] += named_land_mana(g, p) or 0
    if card is not None and card.name == "Twitching Doll":
        p.nest += 1
        g.m["doll_nest_counters"] += 1
    # AUTUMN WILLOW, HARMONY (§0z74): the counter for its extra {G}, counted
    # at the TAP rather than where the unit is offered, so it records mana a
    # land creature actually made. Only azusa can answer the question.
    ask = getattr(g, "is_land_creature_now", None)
    if ask is not None and g.has("Autumn Willow, Harmony") and ask(p):
        g.m["willow_taps"] += 1
    # STORM CAULDRON (azusa, §0z135): "Whenever a land is tapped for mana,
    # return it to its owner's hand." A TRIGGER: the engine queues the land
    # here and returns it once the activation or spell it paid for is done
    # (azusa's `cauldron_flush`), never mid-payment.
    tapped = getattr(g, "land_tapped_for_mana", None)
    if tapped is not None:
        tapped(p)


def spend(g: BaseGame, pay_idx: list[int], units: list[frozenset]):
    """Tap the sources that `can_pay` actually assigned.

    IT USED TO TAP BY COUNT, and that was the bug §0z8 is about. `pay_idx`
    names the exact units chosen -- colours and all -- and this function read
    only `len(pay_idx)`, then tapped that many permanents cheapest-to-lose
    first. So the engine PROVED one payment and MADE a different one, and
    which land actually got tapped was decided by board order: with a Plains
    listed before two Mountains, paying {2} tapped the Plains and a white card
    in hand stopped being castable. Reversing the board order reversed the
    answer.

    Now the owners recorded by `available_mana` are tapped directly. The
    long-standing tap ORDER is not lost -- it moved into `can_pay`, which
    breaks colour-and-scarcity ties with `tap_reluctance` so that lands are
    still assigned before rocks before mana creatures.

    FALLS BACK to the old behaviour when the owner list does not match the
    units it was handed -- a pool a caller built itself (azusa's Castle
    Garenbrig, shilgengar's Treasures) is only partly ours, and guessing would
    be worse than the rule this replaces.
    """
    n = len(pay_idx)
    g.m["mana_spent"] += n

    owners = getattr(units, "owners", None)
    if owners is not None and len(owners) == len(units):
        tapped = []
        left = leftovers(units, pay_idx) if g.pod_seat is None else ()
        g.covered = getattr(pay_idx, "covers", None)
        for i in [*pay_idx, *getattr(pay_idx, "also", ())]:
            if i < len(owners) and owners[i] is not None:
                owners[i].tapped = True
                if not any(t is owners[i] for t in tapped):
                    tapped.append(owners[i])
        for p in tapped:           # once per PERMANENT, not per unit
            on_mana_tap(g, p)
        named_floats(units, pay_idx)
        charge_coloured_pain(g, pay_idx, units)      # painlands (§0z115)
        if left:                        # until this phase ends (106.4)
            keys = {}                   # a source untapped may tap again
            g.floated = [*g.floated, *(Floated(g, OneOf(
                u, keys.setdefault(id(u.key), object()), u.differ)
                if type(u) is OneOf else u) for u in left)]
            g.m["float_made"] += len(left)
        return

    def tap_cost(p: Permanent) -> tuple:
        return tap_reluctance(g, p)

    sources = []
    for p in g.board:
        if p.tapped:
            continue
        c = p.card
        usable = (c.is_land or c.name == "Everywhere token"
                  or (c.mana_ability and not (c.is_creature and p.sick))
                  or (g.has("Enduring Vitality") and c.is_creature and not p.sick))
        if usable:
            sources.append(p)
    sources.sort(key=tap_cost)

    left = n
    for p in sources:
        if left <= 0:
            break
        c = p.card
        amt = named_land_mana(g, p) if c.is_land else None
        if amt is None:
            amt = 2 if "bounce" in c.tags else (c.mana_ability[0] if c.mana_ability else 1)
        elif amt == 0:
            continue             # a Cradle with no creatures makes nothing
        if c.is_land and is_swamp_now(g, c) and g.has("Crypt Ghast"):
            amt += 1              # the Swamp really did produce two mana
        # NISSA, WHO SHAKES THE WORLD, the Crypt Ghast rule for Forests
        # (2026-09-10, azusa candidate batch 3). A mana DOUBLER has to be said
        # in two places or it is not modelled at all: `azusa.available_mana`
        # offers the extra {G} per untapped Forest, and this says that ONE
        # Forest covers both units. Without it the pool is the right size and
        # the tapping is not -- paying {2} would tap two Forests to produce the
        # two mana one of them made, so the doubler would silently give the
        # deck nothing but a longer list.
        #
        # Guarded on a card that is in no other list -- checked, not assumed,
        # with tools/check_unchanged_decks.py -- so the other five engines
        # cannot reach this branch. FOREST is the generated subtype set, so a
        # Forest by any other name (Dryad Arbor, a shockland in another deck)
        # is covered and a green nonbasic that is not a Forest is not.
        if (c.is_land and c.name in _FOREST
                and g.has("Nissa, Who Shakes the World")):
            amt += 1
        # AUTUMN WILLOW, HARMONY (§0z74), the same rule for a LAND CREATURE,
        # in this count-based fallback as well as in `azusa.available_mana`.
        ask = getattr(g, "is_land_creature_now", None)
        if (ask is not None and g.has("Autumn Willow, Harmony")
                and c.is_land and ask(p)):
            amt += 1
        p.tapped = True
        on_mana_tap(g, p)
        left -= amt


# ----------------------------------------------------------------------------
# Scripted card hooks
# ----------------------------------------------------------------------------

def run_etb(g: BaseGame, perm: Permanent):
    s = perm.card.script
    if perm.card.name == "Pygmy Kavu":           # by name, §0z132
        pygmy_kavu(g)
    if s == "khalni_garden":
        g.make_tokens(1, 0, 1, "Plant")
    elif s == "woe_strider":
        g.make_tokens(1, 0, 1, "Goat")
    elif s == "swarmweaver":
        # "When The Swarmweaver enters, create two 1/1 black and green Insect
        # creature tokens with flying." FLYING by the card, not by subtype:
        # Grist's Insects do not fly (§0z125).
        made = g.make_tokens(2, 1, 1, "Insect", flying=True)
        g.m["swarmweaver_insects"] += len(made)
    elif s == "grave_titan":
        g.make_tokens(2, 2, 2, "Zombie")
    elif s == "overlord":
        make_everywhere(g)
    elif s == "gearhulk":
        # "Distribute four +1/+1 counters among any number of target creatures
        # you control." THE OWNER'S POLICY (2026-10-22, §0z153,
        # `gearhulk_best`): all four on the best attacker -- a flier first,
        # then the biggest. They went on the first creature in board order.
        mine = [p for p in g.board if p.card.is_creature]
        if g.cfg.get("gearhulk_best", True) and mine:
            best = max(mine, key=lambda p: (OPP.flying_of(g, p),
                                            g.power_of(p)))
            best.counters += plus_counters(g, 4)
        for p in ([] if g.cfg.get("gearhulk_best", True) else g.board):
            if p.card.is_creature:
                p.counters += plus_counters(g, 4)
                break
    elif s == "predation":
        # A 4/4 for each creature the target opponent controls, and each token
        # fights one of them. Sized off the pod's own board development.
        # "Target opponent": a LIVING one under §0z133 -- seat 0 even when
        # dead, and the smallest board including the dead, were the old rule.
        foes = OPP.living(g) or g.opponents
        n = int(max(1, min(o.creatures for o in foes)))
        g.make_tokens(n, 4, 4, "Horror")
        for o in foes[:1]:
            OPP.kill_pod_count(g, o, n, destroy=True)
    elif s == "mycoloth":
        # DEVOUR 2: "As this creature enters, you MAY sacrifice any number of
        # creatures. It enters with twice that many +1/+1 counters on it."
        #
        # THE SACRIFICE POLICY IS A JUDGEMENT CALL AND IS SAID OUT LOUD.
        # `mycoloth_devour` caps how many bodies it eats; the default eats
        # only TOKENS, never a real card, because trading a card for two
        # counters is a loss the pilot would not take.
        #
        # THIS IS EXACTLY THE SHAPE THAT COST 0.034 WIN RATE ON SHILGENGAR --
        # "would only ever sacrifice 1/1 tokens" was written as conservatism
        # and amounted to asserting the commander's ability does nothing. So
        # the cap is a KNOB and the default is not claimed to be optimal:
        # sweep `mycoloth_devour` before quoting this card's row, and note
        # that eating tokens in a deck whose payoffs COUNT tokens (Coat of
        # Arms, Overwhelming Stampede, Beastmaster Ascension) is a real cost
        # this policy pays and a wider sweep might refuse to.
        cap = g.cfg.get("mycoloth_devour", 4)
        fodder = [q for q in g.board
                  if q.is_token and q.card.is_creature and q is not perm]
        fodder.sort(key=lambda q: g.power_of(q))
        eaten = fodder[:cap]
        for q in eaten:
            g.board.remove(q)
            g.on_creature_death(1, q)
        perm.counters += plus_counters(g, 2 * len(eaten))
        g.m["mycoloth_devoured"] += len(eaten)
    elif s == "stampede":
        pass
    elif s == "draw1" and perm.card.name != "Solemn Simulacrum":
        g.draw(1)
    elif s == "draw2":
        g.draw(2)
    if perm.card.name == "Gloomshrieker":
        # "When this creature enters, return target permanent card from your
        # graveyard to your hand." (Scryfall, 2026-09-29; §0z83.) The pick is
        # the highest-priority nonland permanent card, a land only if that is
        # all there is -- the card the deck's own casting order values most.
        pool = [c for c in g.graveyard
                if c.types & {"Creature", "Artifact", "Enchantment",
                              "Planeswalker", "Land", "Battle"}]
        if pool:
            best = max(pool, key=lambda c: (not c.is_land, c.priority, c.mv))
            remove_card(g.graveyard, best)
            g.hand.append(best)
            g.m["gloomshrieker_returns"] += 1
    if perm.card.name == "Filigree Familiar":
        # "When this creature enters, you gain 2 life. When this creature
        # dies, draw a card." (Scryfall, 2026-09-29; §0z85.) The draw is in
        # `Game.on_creature_death`. It was a 2/2 with nothing (§0z78's
        # "inert" list: a channel existed and nothing fired it).
        g.your_life += 2
        g.m["familiar_life"] += 2
    if perm.card.name == "Solemn Simulacrum":
        # "When this creature enters, you may search your library for a basic
        # land card, put that card onto the battlefield tapped, then shuffle.
        # When this creature dies, you may draw a card." (Scryfall,
        # 2026-09-29.) It was SCRIPTED as `draw1` -- a draw on ENTERING, and
        # no land at all: neither clause as printed (§0z83, Twitching Doll's
        # §0z58 shape). The death draw is in `Game.on_creature_death`.
        fetch_basics(g, 1)
    if g.has("The Great Henge") and is_battlefield_creature(g, perm) and not perm.is_token:
        g.draw(1)
        perm.counters += plus_counters(g, 1)

# ----------------------------------------------------------------------------
# MYSTERY BOOSTER COMMANDER EDITION (Scryfall `mbc`, text fetched 2026-09-29)
# -- the rules more than one engine needs, written ONCE (§0z30, §0z74).
# ----------------------------------------------------------------------------

# Starting loyalty, for the walkers OUTSIDE azusa (azusa has its own table and
# its own `planeswalker_step`, which predates these). Loyalty lives in
# `Permanent.counters`, azusa's convention, so no field is added to a dataclass
# six engines share. `pending.check_loyalty_coverage()` fails at import if a
# Planeswalker in any list or catalog outside azusa is missing here -- a walker
# that enters with zero loyalty never activates and scores as a blank, which is
# §0q's shape exactly.
PLANESWALKER_LOYALTY = {
    "Thomil, the Destroyer": 4,
    "Venser, Visionary Traveler": 4,
    "Dyfed, the Guiding Hand": 4,
    "Elspeth, Sun's Champion": 4,          # trostani, 2026-10-01
    "Sorin, Vengeful Bloodlord": 4,        # karlov, §0z153
    "Comet, Stellar Pup": 5,               # house, §0z325 (Scryfall)
}

# WHAT A DECK'S ENGINE MUST CONTAIN for a walker above to be ACTIVATED there,
# not merely to enter with loyalty. `pending.check_loyalty_coverage` reads each
# deck engine's source for this string: Thomil is activated by the shared
# `thomil_step`, the tivit walkers by name in `tivit.walker_step`. A walker put
# into a deck whose engine lacks the string would sit on the battlefield with
# loyalty and do nothing -- the failure this pair of tables exists to refuse.
WALKER_READERS = {
    "Thomil, the Destroyer": "thomil_step(",
    "Venser, Visionary Traveler": '"Venser, Visionary Traveler"',
    "Dyfed, the Guiding Hand": '"Dyfed, the Guiding Hand"',
    "Elspeth, Sun's Champion": '"Elspeth, Sun\'s Champion"',
    "Sorin, Vengeful Bloodlord": "sorin_bloodlord_step(",
    "Comet, Stellar Pup": "comet_step(",
}


def enter_loyalty(perm: Permanent) -> None:
    """A walker in the table above enters with its printed loyalty."""
    n = PLANESWALKER_LOYALTY.get(perm.card.name)
    if n is not None and "Planeswalker" in perm.card.types:
        perm.counters = n


def walker_ready(g, perm) -> bool:
    """At most ONE loyalty ability per walker per turn (606.3), and marks it.

    Keyed on the Permanent's id and the turn, so a walker that leaves and comes
    back is a new object with a fresh activation, and no engine needs a
    per-turn reset. An extra turn is a new `g.turn` in every engine."""
    used = g.__dict__.setdefault("pw_activated_turn", {})
    # The walker is HELD in the value (§0z98): a freed Permanent's id can be
    # handed to a new one, and "a new object" is only true while the old one
    # is alive. Keyed on a bare id, a walker returning in the same turn could
    # read as already used -- or not -- depending on allocation history.
    if used.get(id(perm), (None, None))[1] == g.turn:
        return False
    used[id(perm)] = (perm, g.turn)
    g.m["pw_activations"] += 1
    return True


def static_walker_plus(g, perm, printed) -> None:
    """A5 (§0z221, `pod_attacks_walkers`): a walker modelled BY NAME as a
    static (`pending.WALKERS_WITHOUT_LOYALTY` -- Grist, the Hunger Tide;
    Sorin, Solemn Visitor) has loyalty to be attacked. Its +1 is already read
    as though used every turn, so loyalty is the printed number on its first
    +1 and one more each turn after; Grist's extra counter for a milled Insect
    is not counted (a floor). Off, as before: no loyalty at all."""
    if not OPP.pod_knob(g.cfg, "pod_attacks_walkers"):
        return
    if perm.counters <= 0:
        perm.counters = printed
    perm.counters += 1
    g.m["static_walker_loyalty"] += 1     # the reach


def cycle_step(g, pay) -> None:
    """CYCLING AND LANDCYCLING (702.29; §0z226), one rule for every engine:
    an end-of-turn mana sink, called with that engine's own `pay(cost) ->
    bool` on the mana the turn left. The cards and costs are generated
    (`_evasion.CYCLING`, from Scryfall). `cycling` False is the old rule:
    nothing cycles.

    THE POLICY, SAID OUT LOUD -- two judgements:
      cycling (draw)  a LAND in hand is cycled once `cycle_land_floor` (6)
                      lands are on the battlefield -- trostani's Scattered
                      Groves rule, the floor it already used -- and only when
                      the draw cannot deck you (`draw_is_safe`, §0z42).
      landcycling     the card is cycled for its land when the hand holds no
                      land and the card cannot be cast next turn anyway
                      (lands on the battlefield + 1 below its mana value) --
                      the seven-drop in a short hand, which Angel of the
                      Ruins' PARTLY note named. The land comes from the
                      library (`_evasion.LAND_SUBTYPES`, generated), revealed
                      and shuffled; none left, nothing is paid.
    Trostani keeps its own Scattered Groves rule while it is SUSPENDED."""
    from edhmc.decks._evasion import CYCLING, LAND_SUBTYPES
    lands = sum(1 for p in g.board if p.card.is_land)
    for c in [x for x in g.hand if x.name in CYCLING]:
        if c not in g.hand:
            continue
        kind, cost = CYCLING[c.name]
        if kind is None:
            if not c.is_land or lands < g.cfg.get("cycle_land_floor", 6):
                continue
            if not draw_is_safe(g, 1) or not pay(dict(cost)):
                continue
            remove_card(g.hand, c)
            g.graveyard.append(c)
            g.draw(1)
            g.m["cycled"] += 1
            continue
        if any(x.is_land for x in g.hand) or lands + 1 >= c.mv:
            continue
        pool = [x for x in g.library if x.is_land and (
            kind in LAND_SUBTYPES.get(x.name, ())
            or (kind == "basic land" and x.name in BASIC_LAND_NAMES))]
        if not pool or not pay(dict(cost)):
            continue
        remove_card(g.hand, c)
        g.graveyard.append(c)
        # the land with the most types (a dual over a basic): what a pilot
        # fetches, by the type line alone
        pick = max(pool, key=lambda x: len(LAND_SUBTYPES.get(x.name, ())))
        remove_card(g.library, pick)
        g.hand.append(pick)
        crn_shuffle(g, "landcycling", g.library)
        g.m["landcycled"] += 1


BASIC_LAND_NAMES = frozenset({"Plains", "Island", "Swamp", "Mountain",
                              "Forest", "Wastes"})


def walker_dies_at_zero(g, perm) -> None:
    """704.5i: a planeswalker with 0 loyalty goes to the graveyard."""
    if perm.counters <= 0 and perm in g.board:
        g.board.remove(perm)
        g.graveyard.append(perm.card)


def lord_of_the_pit_card() -> Card:
    """"a {4}{B}{B}{B} 7/7 Demon creature with flying, trample, and 'At the
    beginning of your upkeep, sacrifice another creature. If you can't, this
    token deals 7 damage to you.'" A fresh object per token.

    Its TRAMPLE is `opponents.trample_of`, by the token's name (§0z92) -- a
    chump block used to stop all seven. Its flying is carried here (it is a
    token, so `_evasion.FLYING` cannot reach it; set from the reminder
    text)."""
    return Card(name="Lord of the Pit token", types=frozenset({"Creature"}),
                cost={"gen": 4, "B": 3}, power=7, toughness=7, flying=True,
                script="lord_of_the_pit", tags=frozenset({"demon"}))


def lord_of_the_pit_upkeep(g, sacrifice) -> None:
    """Each Lord of the Pit token's upkeep: "sacrifice ANOTHER creature. If
    you can't, this token deals 7 damage to you."

    MANDATORY -- the pilot chooses which, not whether. The victim is the least
    valuable other creature: a token before a card, then the lowest power, and
    never your commander while anything else is available. `sacrifice(perm)` is
    the engine's own routine, so every death payoff that engine models sees
    it. With nothing to sacrifice the 7 damage is real (§0i: life costs are
    charged)."""
    for lord in [p for p in g.board if p.card.script == "lord_of_the_pit"]:
        if lord not in g.board:
            continue
        others = [p for p in g.board if p is not lord
                  and is_battlefield_creature(g, p)]
        if others:
            victim = min(others, key=lambda p: (
                p.card is g.commander, not p.is_token, g.power_of(p)))
            sacrifice(victim)
            g.m["lord_sacrifices"] += 1
        else:
            g.your_life -= 7
            g.m["lord_self_damage"] += 7


def thomil_step(g, make_zombie, make_lord) -> None:
    """THOMIL, THE DESTROYER {3}{B}{B}, loyalty 4 (verified 2026-09-29):

        +2: Create a 2/2 black Zombie creature token.
         0: You may sacrifice a creature. If you do, add {B}{B}{B}.
        -5: Create a Lord of the Pit token.

    THE POLICY, SAID OUT LOUD. The -5 when loyalty allows it AND at least
    `thomil_lord_fodder` (2) other creatures are on the board to feed the
    Lord's upkeep; the +2 otherwise. So a Thomil that lands on 4 goes to 6,
    ultimates next turn to 1, and then makes Zombies -- which are exactly the
    fodder the Lord eats.

    THE 0 IS NOT MODELLED, and that makes the card a FLOOR. It is a sac
    outlet that pays {B}{B}{B}, but taking it gives up the +2 (two loyalty and
    a 2/2 body) for three mana once, and pricing that needs a lookahead on the
    hand -- item 18's open question -- rather than a rule.

    `make_zombie()` and `make_lord()` are the engine's token routines, so a
    token doubler in that engine (Primal Vigor, Parallel Lives) sees them."""
    fodder_needed = g.cfg.get("thomil_lord_fodder", 2)
    for perm in [p for p in g.board if p.card.name == "Thomil, the Destroyer"]:
        if not walker_ready(g, perm):
            continue
        others = sum(1 for p in g.board if is_battlefield_creature(g, p)
                     and p.card is not g.commander)
        if perm.counters >= 5 and others >= fodder_needed:
            perm.counters -= 5
            make_lord()
            g.m["thomil_lords"] += 1
        else:
            perm.counters += 2
            make_zombie()
            g.m["thomil_zombies"] += 1
        walker_dies_at_zero(g, perm)


def mox_pearl_card() -> Card:
    """"Mox Pearl {0} Artifact. {T}: Add {W}." A CONJURED card is a new object,
    so each call makes a fresh one; priority 10 casts it the moment it is in
    hand, which is what anybody does with a free mana rock."""
    return Card(name="Mox Pearl", types=frozenset({"Artifact"}), cost={},
                mana_ability=(1, frozenset({"W"})), priority=10.0)


def pearl_collector_trigger(g, gained_this_turn: float) -> None:
    """PEARL COLLECTOR: "At the beginning of your second main phase, if you
    gained 4 or more life this turn, conjure a card named Mox Pearl into your
    hand. This ability triggers only once."

    ONCE PER OBJECT: a Collector that dies and comes back is a new object
    whose ability has not triggered (the same reading as `walker_ready`).
    Called by each engine at the top of its postcombat main phase with that
    engine's own count of life gained this turn."""
    if gained_this_turn < 4:
        return
    done = g.__dict__.setdefault("pearl_triggered", set())
    for p in g.board:
        if p.card.name == "Pearl Collector" and id(p) not in done:
            done.add(id(p))
            g.hand.append(mox_pearl_card())
            g.m["mox_pearls_conjured"] += 1


def perpetual_lifelink(g, perm) -> bool:
    """Has this permanent's CARD perpetually gained lifelink (Pearl Collector)?

    "Perpetually" follows the card across zones, so it is keyed on the Card
    object's id -- never written onto the Card itself, because the deck list's
    Card objects are shared by every game a worker plays."""
    return id(perm.card) in g.__dict__.get("perpetual_lifelink", ())


def midnight_reaper(g, n, perm) -> None:
    """MIDNIGHT REAPER, verified against Scryfall 2026-10-13: "Whenever a
    nontoken creature you control dies, this creature deals 1 damage to you
    and you draw a card."

    Item 24 found it KNOWN_BLIND in rendmaw while shilgengar modelled it
    inline; this is the one rule, and shilgengar calls it since §0z135. Not "another": LOOK-BACK, so the Reaper sees
    its own death and the rest of a wipe it dies in (CR 603.10a, §0z76). Not
    a "may": the draw is taken from a thin library too (§0z42). Tokens are
    excluded -- in rendmaw most deaths are Birds and Necrons -- and `perm`
    None (a count of deaths with no object) pays nothing, as shilgengar's."""
    if perm is None or perm.is_token:
        return
    for _ in range(int(n) * OPP.watching(g, "Midnight Reaper", perm)):
        lost = damage_you(g, 1)           # it DEALS damage (§0z135)
        g.your_life -= lost
        g.m["reaper_life_lost"] += lost
        g.draw(1)
        g.m["reaper_draws"] += 1


def land_tax(g) -> int:
    """LAND TAX, one rule for karlov and lorehold (§0z151, `land_tax_shared`):
    "At the beginning of your upkeep, if an opponent controls more lands than
    you, you may search your library for up to three basic land cards, reveal
    them, put them into your hand, then shuffle."

    The pod has no lands, so the best opponent's count is one a round on the
    POD'S turn count, plateauing at `opp_land_plateau` (8) -- karlov's
    assumption, which Polluted Bonds reads too. The two copies disagreed:
    lorehold's plateau was 10, it took only Plains in a deck that runs
    Mountains, and
    neither shuffled. ANY basic now, each pick the colour your lands and hand
    make least of; and the shuffle, through its own CRN stream (§0z17), which
    costs a stacked top in the deck built on one. Returns how many it found.

    Under `pod_land_counts` (queue item 56, §0z284) the pod has lands: the
    most any living opponent controls (`opponents.pod_lands`), after the
    t-1 turns it has had on your turn t -- its real drops, misses and land
    ramp, and the lands your Path to Exile gave it. `land_tax_pod_reads`
    counts the upkeeps that read it, only under the switch: the reach of
    the identity.
    """
    if not g.has("Land Tax"):
        return 0
    mine = sum(1 for p in g.board if p.card.is_land)
    if OPP.pod_land_counts_on(g):
        g.m["land_tax_pod_reads"] += 1
        t = OPP.pod_turn(g) - 1
        best = max((OPP.pod_lands(g, o, t) for o in OPP.living(g)),
                   default=0.0)
        if best <= mine + 1e-9:
            return 0
    elif min(OPP.pod_turn(g), g.cfg.get("opp_land_plateau", 8)) <= mine:
        return 0
    have = {}
    for c in [p.card for p in g.board] + list(g.hand):
        if c.is_land:
            for col in c.produces:
                have[col] = have.get(col, 0) + 1
    # `is_land` first: every basic is a land, so the pool is the same, and
    # the scan no longer reads the NAME of every nonland in the library --
    # a read the ablation skip must replay the game for (§0z145).
    pool = [c for c in g.library if c.is_land and c.name in BASIC_NAMES]
    found = []
    while pool and len(found) < 3:
        best = min(pool, key=lambda c: min((have.get(col, 0)
                                            for col in c.produces), default=99))
        pool = [c for c in pool if c is not best]
        found.append(best)
        for col in best.produces:
            have[col] = have.get(col, 0) + 1
    for b in found:
        remove_card(g.library, b)
        g.hand.append(b)
    crn_shuffle(g, "land_tax", g.library)
    g.m["land_tax_fetches"] += len(found)
    return len(found)


def sun_titan_pick(graveyard, exclude=()) -> Optional[Card]:
    """SUN TITAN, verified against Scryfall 2026-10-13: "Whenever this creature
    enters or attacks, you may return target permanent card with mana value 3
    or less from your graveyard to the battlefield."

    The pilot's pick, as a FUNCTION so a third engine does not write a third
    rule (item 24 found the card blind in karlov while shilgengar and trostani
    each had their own). trostani's order: a nonland first, then the deck's
    own `priority`, then mana value. Mana value is `free_mv`: X is 0 in the
    graveyard. `exclude` holds ids a deck's rules forbid (shilgengar's
    finality-countered cards). None when nothing qualifies.

    shilgengar's `_sun_titan_reanimate` ranked by mana value alone and read
    `mv` rather than `free_mv` -- §0u's shape -- until §0z135; karlov,
    shilgengar and trostani all call this now."""
    pool = [c for c in graveyard if c.is_permanent and c.free_mv <= 3
            and id(c) not in exclude]
    if not pool:
        return None
    return max(pool, key=lambda c: (not c.is_land, c.priority, c.mv))


# ----------------------------------------------------------------------------
# WHICH CARD DO I WANT NEXT (item 24's change 4)
# ----------------------------------------------------------------------------
#
# One answer for every selection and tutor effect, so a fourth engine does not
# write a fourth rule (§0u; trostani's `tutor_pick`, lorehold's tutor orders
# and karlov's Ranger picks each said it their own way). It is a PILOT'S
# ordering, a judgement, and it is said out loud here once:
#
#   1. the engine's own TIER (`BaseGame.want_tier`): a card that completes
#      something the deck is built around -- karlov's missing combo half.
#      0 everywhere else, so the rest of the order decides.
#   2. a LAND while the pilot is short of one (`BaseGame.lands_wanted`): no
#      land in hand and fewer than `want_land_target` (7) on the battlefield.
#   3. a spell castable next turn (mana value <= `mana_next_turn`), then
#   4. one that is not, then
#   5. a land the pilot is NOT short of -- the flood draw, last.
#   Within a band: the deck's own `priority`, then mana value -- trostani's
#   `tutor_pick` order, which is the deck's statement of what matters most.
#   Among lands, the engine's `BaseGame.land_rank`.
#
# What it does NOT know: the table (what the pod has out is not read, so a
# tutor for an answer is blind) and colours (a mono-colour list does not
# care; a two-colour one is understated). Lorehold's miracle value and
# trostani's own rules are NOT routed here: the owner, 2026-10-14, "blind
# cards only".

def lands_on_battlefield(g) -> int:
    return sum(1 for p in g.board if p.card.is_land)


def lands_short(g, lands_in_hand: int) -> bool:
    """Is a land the card the pilot wants? The engine's own answer when it has
    one (`lands_wanted`), else: none in hand and fewer than
    `want_land_target` on the battlefield (7, a judgement: no list here
    curves past seven mana from lands)."""
    hook = getattr(g, "lands_wanted", None)
    if hook is not None:
        ans = hook(lands_in_hand)
        if ans is not None:
            return ans
    return (lands_in_hand == 0
            and lands_on_battlefield(g) < g.cfg.get("want_land_target", 7))


def mana_next_turn(g, lands_in_hand: int) -> int:
    """A pilot's estimate of next turn's mana: every mana-producing permanent
    once, plus a land drop if a land is in hand. Not the engine's payment
    model -- a ranking key only, so a fixed-cost estimate is enough."""
    n = 0
    for p in g.board:
        c = p.card
        if c.is_land:
            n += 1 if c.produces else 0
        elif c.mana_ability:
            n += int(c.mana_ability[0])
    return n + (1 if lands_in_hand else 0)


def want_key(g, card, lands_in_hand: int, mana: int) -> tuple:
    """The sort key: larger is wanted more. See the block comment above."""
    return want_band(g, card, lands_in_hand, mana) + want_within(g, card)


def want_band(g, card, lands_in_hand: int, mana: int) -> tuple:
    """`want_key`'s head: the tier, then the band. A land's band (3 or 0)
    never equals a spell's (2 or 1)."""
    hook = getattr(g, "want_tier", None)
    tier = hook(card) if hook is not None else 0
    if card.is_land:
        return (tier, 3 if lands_short(g, lands_in_hand) else 0)
    return (tier, 2 if card.mv <= mana else 1)


def want_within(g, card) -> tuple:
    """`want_key`'s tail, which ranks cards inside one band: the land rank,
    or the deck's `priority` and then mana value."""
    if card.is_land:
        return (g.land_rank(card) if hasattr(g, "land_rank") else 0.0, 0)
    return (card.priority, card.mv)


def want_max(g, cards, lands_in_hand: int, mana: int):
    """`max(cards, key=want_key)`, the same card, reading `want_within` only
    for the cards tied in the best band (§0z148). The key is head + tail and
    tuples compare head first, so a card outside the best band loses
    whatever its tail; inside it, `max` keeps the first of equal keys as it
    did over the whole list. Why it matters: Gamble ranks the whole library,
    and every `priority` it read was a game the ablation could not skip."""
    bands = [want_band(g, c, lands_in_hand, mana) for c in cards]
    top = max(bands)
    tied = [c for c, b in zip(cards, bands) if b == top]
    if len(tied) == 1:
        return tied[0]
    return max(tied, key=lambda c: want_within(g, c))


def want_order(g, cards) -> list:
    """`cards` best first, as a pilot would take them one at a time: after
    each land taken, the next land is wanted less. The hand counts toward
    the land need EXCEPT the cards being ranked, so cards already drawn this
    turn (Sylvan Library) are not counted twice."""
    rest = list(cards)
    lands = sum(1 for c in g.hand if c.is_land
                and not any(c is x for x in rest))
    out = []
    while rest:
        mana = mana_next_turn(g, lands)
        best = want_max(g, rest, lands, mana)
        out.append(best)
        rest = [c for c in rest if c is not best]
        if best.is_land:
            lands += 1
    return out


def want_best(g, pool):
    """The single card a tutor takes from `pool`, or None."""
    if not pool:
        return None
    lands = sum(1 for c in g.hand if c.is_land)
    mana = mana_next_turn(g, lands)
    return want_max(g, pool, lands, mana)


def best_where(cards, pick, ok):
    """`pick` of the `cards` that are `ok`, or None, asking `ok` only of the
    ones `pick` prefers: the best card, then the next best, until one is. The
    same card as `pick([c for c in cards if ok(c)])` when `pick` ranks a card
    without regard to the others, and an ablation plays fewer games for it
    (`tools.replay`): a card nobody would have taken is not asked what it is."""
    rest = list(cards)
    while rest:
        c = pick(rest)
        if ok(c):
            return c
        rest = [x for x in rest if x is not c]
    return None


# THE CLEANUP STEP (§0z171; queue item 30, found in §0z162). CR 514.1: "the
# active player discards down to their maximum hand size", which is seven
# (CR 402.2) unless an effect says otherwise. NO ENGINE DID THIS until
# 2026-11-04: in karlov 7.9% of end steps without Reliquary Tower ended over
# seven, 3.5 cards over on average, and every draw engine and every "draw
# more" policy was flattered by the cards a real pilot would have discarded.
# ONE function, called by every engine at the end of each of its own turns
# (an extra turn has a cleanup step too), never on the pod's turns: only the
# active player discards. `hand_size_rule=False` restores the old games.

def max_hand_size(g):
    """Your maximum hand size now, or None for no maximum: seven (CR 402.2,
    `max_hand_size`), lifted by a permanent whose own text says "You have no
    maximum hand size" (`_evasion.NO_MAX_HAND_SIZE`, generated from Scryfall:
    Reliquary Tower, Library of Leng)."""
    if any(n in NO_MAX_HAND_SIZE for n in g.board.names):
        return None
    return int(g.cfg.get("max_hand_size", 7))         # CR 402.2, §0z171


def put_discarded(g, card) -> None:
    """A discarded card goes to the GRAVEYARD -- where every reanimation,
    regrowth, flashback, delirium and "cards in your graveyard" count already
    looks -- unless Necropotence is out: "Whenever you discard a card, exile
    that card from your graveyard." The trigger resolves before anything can
    use the card, so the card simply never stays."""
    if g.kw is not None and KW.discarded(g, card):
        return                                     # madness, §0z393
    if g.has("Necropotence"):
        g.m["necro_discard_exiled"] += 1
        return
    takes = getattr(g, "leng_takes", None)
    if takes is not None and takes(card):
        return
    g.graveyard.append(card)


# "UNTIL END OF TURN" ENDS IN THE CLEANUP STEP (CR 514.2; §0z184 finding 2,
# §0z187). The engines' whole-board and per-permanent pumps were reset at the
# start of your NEXT turn, so they lasted through the pod's round, where
# `power_of` -- and `board_threat`, the pod's removal aim -- read them. The
# names are a hand-kept set (§0q), so `tests/test_cleanup_and_static.py` case I
# checks each is an attribute its engine sets: a renamed pump leaves no stale
# entry. It is BLIND to a NEW until-end-of-turn pump that is not declared;
# whoever implements one adds its name to that engine's `EOT_STATE`.
# "Until end of turn" state is DECLARED BY EACH ENGINE, `EOT_STATE` on its
# Game class (§0z328): this file named three engines' attributes in a shared
# tuple until the engine refactor, and every game was asked about all of
# them. The declarations reproduce that exactly -- each engine names every
# one of those attributes its games carry (karlov and the Saga engine have a
# `stampede_bonus` too, which the shared tuple ended for them).


def end_turn_effects(g) -> None:
    """CR 514.2: "all 'until end of turn' and 'this turn' effects end" -- in
    YOUR cleanup step, before the pod's turns (§0z187). No switch (Stage
    3.4, §0z335): the old engine ended them at the start of your next turn.
    Counted when one was live (`eot_ended_at_cleanup`)."""
    for name in getattr(g, "EOT_STATE", ()):
        v = getattr(g, name, None)
        if not v:
            continue
        g.m["eot_ended_at_cleanup"] += 1
        setattr(g, name, {} if isinstance(v, dict) else 0)


def cleanup_step(g, pick=None, after=None) -> int:
    total = _discard_to_hand_size(g, pick, after)
    end_turn_effects(g)                     # CR 514.2, after 514.1's discard
    return total


def _discard_to_hand_size(g, pick=None, after=None) -> int:
    """CR 514.1: discard down to `max_hand_size`; returns the cards discarded.

    Which cards go is the pilot's choice. By default the hand is ranked by
    the shared want order (`want_order`, §0z139: the engine's `want_tier`,
    `lands_wanted` and `land_rank` hooks included) and the tail past the
    maximum goes -- keep the best seven. An engine that already has ONE
    discard policy passes it as `pick(g) -> card`, taken one at a time
    (lorehold's rummage pick, §0z166), so a deck does not discard two ways.
    `after(g, n)` fires the engine's "whenever you discard" triggers
    (Monument to Endurance). CR 514.3a: if anything triggered, there is
    another cleanup step -- so a trigger that DRAWS can put the hand over
    again, and the loop asks again, `cleanup_repeat_max` times at most.
    No switch (Stage 3.4, §0z335): the old engine discarded nothing (§0z171)."""
    total = 0
    for _ in range(int(g.cfg.get("cleanup_repeat_max", 8))):   # §0z171
        if g.result is not None:
            break
        cap = max_hand_size(g)
        if cap is None or len(g.hand) <= cap:
            break
        n = len(g.hand) - cap
        gone = ()
        if pick is None:
            order = want_order(g, g.hand)
            gone = order[cap:]
            if len(order) < len(g.hand):
                # ONE OBJECT TWICE IN THE HAND -- a defect upstream, never a
                # game state (`want_order` ranks objects, so it drops the
                # second copy). Discard the extra copies too, and count it,
                # so the defect is seen rather than crashing here: the
                # `remove_card` stand-in in test_ablation_skip's mutations
                # makes exactly this hand.
                seen, extra = set(), []
                for c in g.hand:
                    if id(c) in seen:
                        extra.append(c)
                    seen.add(id(c))
                gone = gone + extra
                g.m["cleanup_aliased"] += 1
        for i in range(n):
            card = gone[i] if pick is None else pick(g)
            remove_card(g.hand, card)
            put_discarded(g, card)
            if card.is_land:
                g.m["cleanup_lands"] += 1
            else:
                g.m["cleanup_mv"] += card.mv
        total += n
        if after is not None:
            after(g, n)
    if total:
        g.m["cleanup_discards"] += total
        g.m["cleanup_turns"] += 1
    return total


def stack_top(g, n: int) -> list:
    """Look at the top `n` cards and put them back in the order a pilot wants
    to draw them, the best on top. Returns that order, best first. The
    library's top is its END (`draw` pops it)."""
    k = min(n, len(g.library))
    if k <= 0:
        return []
    top = g.library[-k:]
    del g.library[-k:]
    order = want_order(g, top)
    g.library.extend(reversed(order))
    return order


# --------------------------------------------------------------------------
# SENSEI'S DIVINING TOP'S SECOND ABILITY (§0z382; Scryfall 2026-12-25): "{T}:
# Draw a card, then put this artifact on top of its owner's library." A card
# now, and Top itself is your NEXT draw, {1} to cast again: it is never a free
# card but the last time. `top_tap` names the uses the pilot has for it:
#   "save"     in response to what would remove it (the pod's removal or
#              wrath, your own sweeper): the one use that costs nothing
#   "land"     a land it knows is on top, with a land drop and no land in hand
#   "cast"     karlov, main phase 2: a spell it knows is on top and can pay for
#   "miracle"  lorehold, with no hand to rummage: the first draw of an
#              opponent's turn, when the card on top is a miracle it can pay
# Known means the last spin put it there (`g.top_known`, ids). The Citadel's
# dig (`karlov.citadel_skip`) uses it on its own terms.
# --------------------------------------------------------------------------
TOP = "Sensei's Divining Top"
TOP_USES = ("save", "land", "cast", "miracle")


def top_for(g, use):
    """An untapped Top the pilot would tap for `use`, or None."""
    if use not in turn_knob(g, "top_tap", TOP_USES) or not draw_is_safe(g, 1):
        return None
    return next((p for p in g.board if p.card.name == TOP and not p.tapped
                 and not p.is_token), None)


def top_card_known(g):
    """The card on top of the library, when a spin put it there."""
    return (g.library[-1] if g.library
            and id(g.library[-1]) in getattr(g, "top_known", ()) else None)


def top_goes_up(g, top) -> None:
    """"Then put this artifact on top of its owner's library": if it is still
    on the battlefield."""
    if any(p is top for p in g.board):
        g.board.remove(top)
        g.library.append(top.card)


def tap_top(g, top, why) -> None:
    """Tap it for a card; the card you draw next is Top."""
    top.tapped = True
    g.draw(1)
    top_goes_up(g, top)
    g.m["top_taps"] += 1
    g.m[f"top_taps_{why}"] += 1


def top_saved(g, doomed) -> bool:
    """Something of `doomed` is a Top about to leave: respond."""
    if not any(p.card.name == TOP for p in doomed):
        return False
    top = top_for(g, "save")
    if top is None or not any(p is top for p in doomed):
        return False
    tap_top(g, top, "save")
    return True


def top_finds(g, use, ok) -> bool:
    """Tap it for the card it knows is on top, if that is `ok`."""
    card = top_card_known(g)
    if card is None or not ok(card):
        return False
    top = top_for(g, use)
    if top is None:
        return False
    tap_top(g, top, use)
    return True


def remove_card(cards: list, card) -> None:
    """THIS card leaves `cards`. A card and a permanent are equal only to
    themselves (`eq=False`, §0z389): `list.remove` took the first of two
    equal Forests, and the one chosen was then in two zones (§0z171)."""
    for i, c in enumerate(cards):
        if c is card:
            del cards[i]
            return
    raise ValueError(f"remove_card(cards, card): {card.name} not in cards")


def fetch_order(g, source) -> tuple:
    """The names the search called `source` looks for first this turn (§0z391):
    the deck's `FETCH`, or `fetch_lists` in its place. `fetch_force`
    (source, name) is `diagnostics.run_fetch_fork`'s question: what if every
    such search took this card?"""
    force = g.cfg.get("fetch_force")
    if force is not None and force[0] == source:
        return (force[1],)
    lists = g.cfg.get("fetch_lists")
    for last, names in (g.FETCH if lists is None else lists).get(source, ()):
        if g.turn <= last:
            return names
    return ()


def fetch_note(g, source, pool) -> None:
    """Tell `fetch_log`, a list `run_fetch_fork` hands in, of a search."""
    log = g.cfg.get("fetch_log")
    if log is not None:
        log.append((g.turn, source, sorted({c.name for c in pool})))


def fetch_pick(g, source, pool, default, ok=None):
    """What the search called `source` takes from `pool`: the first of
    `fetch_order` that is there, else `default(pool)`. A card that completes
    the deck's engine (`want_tier`) is `default`'s and comes before the list.
    `ok`, what the search may find, is asked as `best_where` asks it."""
    if ok is not None:
        if not fetch_order(g, source) and g.cfg.get("fetch_log") is None:
            return best_where(pool, default, ok)
        pool = [c for c in pool if ok(c)]
    if not pool:
        return None
    fetch_note(g, source, pool)
    names, pick = fetch_order(g, source), None
    if names and (g.cfg.get("fetch_force") is not None
                  or not any(g.want_tier(c) > 0 for c in pool)):
        pick = next((c for n in names for c in pool if c.name == n), None)
    return pick if pick is not None else default(pool)


def tutor_take(g, pool, stream: str):
    """Search the library: take the wanted card of `pool` out of it and
    shuffle (its own CRN stream, §0z17). Returns the card for the caller to
    put where its text says -- hand, top, or battlefield -- or None, in
    which case the library is still shuffled (701.19: a search shuffles
    whether or not it finds)."""
    pick = fetch_pick(g, stream, pool, lambda p: want_best(g, p))
    if pick is not None:
        at = next(i for i, c in enumerate(g.library) if c is pick)
        g.library.pop(at)
    crn_shuffle(g, stream, g.library)
    if pick is not None:
        g.m["tutored"] += 1
    return pick


def turn_knob(g, name, default):
    """A policy knob, read through `turn_cfg` -- a DIAGNOSTIC pair (turn,
    {knob: value}) that sets those knobs on that one turn and no other
    (§0z161; `citadel_turn_cfg` until §0z162 made it serve Necropotence,
    and here since §0z163 so it serves every engine). It is how the fork
    diagnostics ask "on THIS turn, which policy was best?": the same seed
    replayed, identical up to the turn the policy differs on. Unset, this
    is `cfg.get`."""
    over = g.cfg.get("turn_cfg")
    if over is not None and g.turn == over[0] and name in over[1]:
        return over[1][name]
    return g.cfg.get(name, default)


def library_floor(g) -> float:
    """The life Sylvan Library's payments keep, by `library_floor_mode`
    (§0z163): "fixed" (the default) is `library_life_floor` (20); "clock"
    reads the pod's next swing, `opponents.clock_floor` -- `library_clock_mult`
    (1)
    x the next `library_clock_rounds` (1) rounds' visible chip +
    `library_clock_pad` (1) -- the same function the Citadel and
    Necropotence read (§0z161, §0z162)."""
    if turn_knob(g, "library_floor_mode", "fixed") == "clock":
        return OPP.clock_floor(
            g, pad=turn_knob(g, "library_clock_pad", 1.0),
            mult=turn_knob(g, "library_clock_mult", 1.0),
            rounds=int(turn_knob(g, "library_clock_rounds", 1)))
    return turn_knob(g, "library_life_floor", 20)


def sylvan_library(g, since: int) -> None:
    """SYLVAN LIBRARY, verified against Scryfall 2026-10-14: "At the
    beginning of your draw step, you may draw two additional cards. If you
    do, choose two cards in your hand drawn this turn. For each of those
    cards, pay 4 life or put the card on top of your library."

    Called right after the draw step's draw; `since` is the length of the
    hand BEFORE that draw, so `hand[since:]` is what was drawn this turn.
    The two chosen are the two least wanted; the better of them is kept for 4
    life first, while life stays at or above `library_life_floor` (20,
    trostani's knob and trostani's rule), and the rest go back on top with
    the better one drawn first. The draw is OPTIONAL, so it is declined when
    it would deck the pilot (§0z42). Trostani keeps its own copy (the owner,
    2026-10-14: blind cards only); this is the same rule with the shared
    want order in place of trostani's land-as-priority-5 key."""
    if not g.has("Sylvan Library") or g.result is not None:
        return
    if not draw_is_safe(g, 2):
        return
    g.draw(2)
    if g.result is not None:
        return
    # "Cards drawn this turn": a card ABUNDANCE put in hand was not drawn
    # (its ruling), so it is never chosen -- with both out, nothing goes
    # back. Fewer than two drawn: choose what there is.
    not_drawn = g.__dict__.get("abundance_ids", ())
    drawn = [c for c in g.hand[since:] if id(c) not in not_drawn]
    if not drawn:
        g.m["library_none_drawn"] += 1
        return
    chosen = want_order(g, drawn)[-2:]          # better first
    floor = library_floor(g)                    # §0z163
    # `library_pay_max` (2): how many of the two the pilot will pay for in
    # one draw step, whatever the floor allows -- the policy's second axis.
    cap = turn_knob(g, "library_pay_max", 2)
    back = []
    for c in chosen:
        if cap > 0 and g.your_life - 4 >= floor and can_pay_life(g, 4):
            cap -= 1
            pay_life(g, 4)
            g.m["library_life_paid"] += 4
            g.m["library_kept"] += 1
        else:
            back.append(c)
    for c in reversed(back):                    # the better one ends on top
        at = next(i for i, x in enumerate(g.hand) if x is c)
        g.library.append(g.hand.pop(at))
    g.m["library_put_back"] += len(back)


def abundance_draw(g) -> None:
    """ABUNDANCE, verified against Scryfall 2026-10-14: "If you would draw a
    card, you may instead choose land or nonland and reveal cards from the
    top of your library until you reveal a card of the chosen kind. Put that
    card into your hand and put all other cards revealed this way on the
    bottom of your library in any order."

    One replaced draw (the rulings: each draw of a multi-card draw is
    replaced separately). The kind is the want order's: land while
    `lands_short`, else nonland -- and the other kind when the library holds
    none of the chosen one. Every draw is replaced: when the top card is
    already the chosen kind the result is the plain draw.

    THE RULING THAT MATTERS: "Abundance can prevent you from losing the game
    for being unable to draw a card." It replaces the draw, so a pilot with
    an empty library reveals nothing, gets nothing and does NOT lose (no
    draw was attempted, 704.5b) -- `abundance_empty_saves` counts it.
    Nothing that triggers on a draw triggers (also a ruling); no card in the
    list triggers on one. The card still counts in `cards_drawn`, which
    measures cards a draw instruction put in hand."""
    lib = g.library
    if not lib:
        g.m["abundance_empty_saves"] += 1
        return
    lands = sum(1 for c in g.hand if c.is_land)
    want_land = lands_short(g, lands)
    if not any(c.is_land == want_land for c in lib):
        want_land = not want_land
    revealed = []
    while lib:
        c = lib.pop()
        if c.is_land == want_land:
            g.hand.append(c)
            # Not DRAWN, for Sylvan Library's "cards drawn this turn". Ids
            # are stable for the game (`begin_game`, §0z98).
            g.__dict__.setdefault("abundance_ids", set()).add(id(c))
            break
        revealed.append(c)
    lib[0:0] = revealed                         # bottom; order immaterial
    g.m["cards_drawn"] += 1
    g.m["abundance_draws"] += 1
    g.m["abundance_lands" if want_land else "abundance_nonlands"] += 1
    g.m["abundance_bottomed"] += len(revealed)


def pearl_collector_lifelink(g, pay, has_lifelink) -> None:
    """PEARL COLLECTOR: "{2}{W}: ANOTHER target creature perpetually gains
    lifelink." A mana sink, run LAST in the engine's activations so it only
    ever spends what nothing else wanted.

    TARGET: the highest-power creature you control without lifelink, a CARD
    before a token (perpetual lasts; a token does not), never the Collector
    itself. `pay(cost)` is the engine's payment (True if paid);
    `has_lifelink(perm)` its own lifelink test. Capped at `pearl_lifelink_cap`
    (2) activations a turn."""
    if not g.has("Pearl Collector"):
        return
    granted = g.__dict__.setdefault("perpetual_lifelink", set())
    for _ in range(g.cfg.get("pearl_lifelink_cap", 2)):
        targets = [p for p in g.board if is_battlefield_creature(g, p)
                   and p.card.name != "Pearl Collector"
                   and not has_lifelink(p)]
        if not targets:
            return
        best = max(targets, key=lambda p: (not p.is_token, g.power_of(p)))
        if not pay({"gen": 2, "W": 1}):
            return
        granted.add(id(best.card))
        g.m["pearl_lifelink_grants"] += 1


BASIC_LANDS = {"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"}


def fetch_basics(g, n: int) -> int:
    """"Search your library for [up to n] basic land card[s], put [them] onto
    the battlefield tapped, then shuffle." Sakura-Tribe Elder and Solemn
    Simulacrum (§0z83); Burnished Hart's two is the same call. Not a land
    PLAY, so no land drop is spent. The pick is the basic whose colour the
    battlefield has FEWEST sources of -- the fixing a pilot fetches for.
    The shuffle is addressed (`crn_shuffle`, §0z17) and happens even when
    nothing was found, as the text says. Returns how many were fetched."""
    got = 0
    for _ in range(n):
        pool = [c for c in g.library if c.is_land and c.name in BASIC_LANDS]
        if not pool:
            break

        def sources(col):
            return sum(1 for p in g.board
                       if p.card.is_land and col in p.card.produces)
        pick = min(pool, key=lambda c: (min((sources(col) for col in
                                             c.produces), default=99),
                                        c.name))
        remove_card(g.library, pick)
        g.board.append(Permanent(card=pick, tapped=True, sick=True))
        got += 1
    crn_shuffle(g, "fetch_basics", g.library)
    g.m["basics_fetched"] += got
    return got


def sakura_tribe_elder(g) -> None:
    """"Sacrifice this creature: Search your library for a basic land card,
    put that card onto the battlefield tapped, then shuffle." (Scryfall,
    2026-09-29.) It was a 1/1 with a cast-order tag and no ability (§0z78).

    THE POLICY, a pilot's: sacrifice it at your end step once a basic is
    left to find. Your blockers are not modelled, so the chump-then-sacrifice
    line has nothing to buy here, and the end step still untaps the land for
    your next turn. The death is real -- Blood Artist, the Plunderer and
    Meathook see it. It was a vanilla 1/1 before §0z83."""
    for p in [p for p in g.board if p.card.name == "Sakura-Tribe Elder"]:
        if not any(c.is_land and c.name in BASIC_LANDS for c in g.library):
            return
        g.board.remove(p)
        if not p.is_token:
            g.graveyard.append(p.card)
        g.on_creature_death(1, p)
        fetch_basics(g, 1)
        g.m["elder_sacrifices"] += 1


# ----------------------------------------------------------------------------
# THE OWNER'S MULTI-TYPE BATCH, 2026-10-10 (§0z125). Oracle text verbatim on
# each Proposal in edhmc/pending.py; every card is two card types, so every
# cast is also a Rendmaw trigger through `play_card_trigger`.
# ----------------------------------------------------------------------------

# Token subtypes that are Insects or Spiders: Grist's and The Swarmweaver's
# Insects, Arasta's and Twitching Doll's Spiders. A token is named by its
# subtype in `make_tokens`; a CARD is read from the generated INSECT_SPIDER.
INSECT_SPIDER_TOKENS = ("Insect token", "Spider token")


def swarmweaver_deathtouch(g, perm) -> bool:
    """The Swarmweaver's delirium deathtouch for an Insect or Spider of
    yours, attacking or blocking (§0z232)."""
    return swarmweaver_bonus(g, perm) > 0


def swarmweaver_bonus(g, perm) -> int:
    """THE SWARMWEAVER: "Delirium -- As long as there are four or more card
    types among cards in your graveyard, Insects and Spiders you control get
    +1/+1 and have deathtouch." The +1/+1, read by `power_of` and
    `toughness_of`. Legendary, so never more than one. The deathtouch is
    `swarmweaver_deathtouch`, read by `opponents.deathtouch_of` and
    `your_blockers` since §0z232 (§0z206 floor 5; it was a floor). Delirium
    is the shared `opponents.delirium`."""
    if not g.has("The Swarmweaver"):
        return 0
    name = perm.card.name
    if name not in INSECT_SPIDER and name not in INSECT_SPIDER_TOKENS:
        return 0
    return 1 if OPP.delirium(g) else 0


def make_everywhere(g: BaseGame):
    """Overlord of the Hauntwoods' land token.

    "Create a TAPPED colorless land token named Everywhere that is every basic
    land type." Two things were wrong before 2026-09-05: it entered UNTAPPED,
    handing you the mana a turn early, and only the ETB half ever made one.

    It is deliberately `is_land=False` with a name the mana code special-cases:
    it taps for any colour this deck needs, but must not count as a land for
    land-drop or mulligan purposes.

    The tapped half is gated separately from the attack half, because they are
    two different errors that happen to live on the same card: one gave you the
    mana a turn early, the other never gave you the second token at all.
    """
    # `is_token=True` because it IS one — "create a tapped colorless LAND
    # TOKEN named Everywhere". It defaulted to False, and the one place that
    # mattered was `opponents.spot_removal`, which targets
    # `not p.card.is_land and not p.is_token`: this permanent is deliberately
    # `is_land=False` (so it cannot be counted for land drops or mulligans),
    # so it read as a nonland nontoken and an opponent could spend a Doom
    # Blade on a land token. `destroy` also put it in the GRAVEYARD as a card,
    # which a token never becomes.
    #
    # `threat_of`'s token discount does not change anything here: the token
    # has no mana cost, so its derived threat was already 0.0.
    g.board.append(Permanent(
        card=Card(name="Everywhere token", types=frozenset({"Land"}),
                  is_land=False),
        tapped=True, sick=False, is_token=True))


def creature_types(g, perm) -> set:
    """A creature's creature types (§0z153): a card's from its type line
    (`_evasion.CREATURE_SUBTYPES`, generated), a token's from its name ("Bird
    token" is a Bird), and Ooze for each of yours while March of the World
    Ooze says "and are Oozes in addition to their other types"."""
    c = perm.card
    if perm.is_token:
        kinds = set(c.name.replace(" token", "").split()) - {"Token"}
    else:
        kinds = set(CREATURE_SUBTYPES.get(c.name, ()))
    if g.has("March of the World Ooze"):
        kinds.add("Ooze")
    return kinds


def pygmy_kavu(g) -> int:
    """PYGMY KAVU, verified against Scryfall 2026-10-13: "When this creature
    enters, draw a card for each black creature your opponents control."
    Under `pod_bodies` the pod's creatures have a colour (the card's own,
    §0z342); off it they do not, and the card is a body, as it always was."""
    n = sum(1 for o in OPP.living(g) for b in OPP.pod_bodies(g, o)
            if b.black)
    if n:
        before = g.m["cards_drawn"]
        g.draw(n)
        g.m["kavu_draws"] += g.m["cards_drawn"] - before
    return n
