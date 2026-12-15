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
             with kill clocks built from route pieces (§0z140), life, bodies
             that attack you and each other (§0z200), removal and board
             wipes in each seat's main phase, and counterspells as you cast.
             docs/ARCHITECTURE.md has the protocol.
  NOT MODELLED  the pod's permanents beyond bodies and route pieces, any
             interaction outside its own main phase but a counterspell
             (§0z197 A6), politics, the stack, and your own decision skill
             beyond the written policies. Absolute numbers are a fact about
             the model's fit (§0z195). Use the *paired difference* between
             two configurations, never the absolute value.

The engine is deliberately card-agnostic: a card is a bag of attributes plus
an optional scripted hook. ~30 cards in a 100-card deck actually need scripts;
the rest are correctly handled as "a body with a mana cost and a type line".
"""

from __future__ import annotations

import hashlib
import copy
import random
from dataclasses import dataclass, field, replace as _replace
from typing import Callable, Optional

from edhmc import opponents as OPP
from edhmc.decks._evasion import FLYING_TOKENS, FOREST as _FOREST
from edhmc.decks._evasion import LAND_RULES, LAND_TYPES, MODAL_LANDS
from edhmc.decks._evasion import DEFENDER, INSECT_SPIDER, CREATURE_SUBTYPES
from edhmc.decks._evasion import NO_MAX_HAND_SIZE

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


@dataclass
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
    x_pips: int = 0           # generic pips that are actually {X}
    # ((cost, "tag") | (cost, "tag", preference), ...) -- the OTHER ways this
    # card can be cast. See engine.choose_mode; KNOWN_ISSUES §1b.
    alt_costs: tuple = ()
    tokens: tuple = ()        # (count, power, toughness) made on resolution
    priority: float = 0.0     # higher = cast sooner when both are affordable
    threat: float = 0.0       # how badly opponents want it gone (0 = derive it)
    tags: frozenset = frozenset()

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


@dataclass
class Permanent:
    card: Card
    tapped: bool = False
    sick: bool = True
    counters: int = 0
    is_token: bool = False
    impending: int = 0        # turn on which it becomes a creature
    base_p: int = 0
    base_t: int = 1
    # A Class's level (CR 716.2a). "If a rule or effect refers to a
    # permanent's level and that permanent doesn't have a level, it is treated
    # as though its level is 1" (716.2d), so 1 is the default for everything.
    # A fresh Permanent is a fresh object: a Class that leaves and comes back
    # is level 1 again. Only Artist's Talent reads it (lorehold, §0z48).
    level: int = 1
    # NEST counters (Twitching Doll, §0z58). Not `counters`, which are +1/+1
    # counters and which `power_of` adds -- a nest counter is not a pump.
    nest: int = 0

    def __post_init__(self):
        _HELD.append(self)                 # §0z100: an id key stays unique


def biotransference_on(g) -> bool:
    """BIOTRANSFERENCE (§0z117): "Creatures you control are artifacts in
    addition to their other types. The same is true for creature spells you
    control and creature cards you own that aren't on the battlefield." It
    was KNOWN_BLIND and unimplemented (§0z116 item 2). Every zone is yours in
    this model, so the rule is: while it is on your battlefield, every
    creature card is also an artifact. `biotransference_text` restores the
    blank."""
    return (g.cfg.get("biotransference_text", True)
            and g.has("Biotransference"))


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

    `remove` keeps list semantics exactly: it removes the FIRST permanent equal
    to the argument, which for Permanent (an unhashable-but-eq dataclass) is
    identity-like in practice but not guaranteed, so the index is updated from
    the entry actually removed rather than from the argument.

    `names` is the index: {card name: how many are on the battlefield}. It is
    READ-ONLY to everyone but this class, and the four `Game.has` methods read
    it directly rather than through an accessor — `has` is called often enough
    that a second Python-level call is a measurable share of the saving.
    """

    __slots__ = ("names",)

    def __init__(self, iterable=()):
        super().__init__(iterable)
        self.names: dict[str, int] = {}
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

    def remove(self, perm):
        i = self._find(perm)
        if i < 0:
            raise ValueError("Board.remove(x): x not in board")
        self._drop(super().__getitem__(i))
        super().__delitem__(i)

    def __contains__(self, perm):
        """IDENTITY FIRST (queue item 55, §0z285): an entry that IS `perm`
        answers at once; only when none is does `_find`'s equality scan
        run. The same answer by construction -- `_find` also accepts an
        entry that is `perm` -- so no game can move; it skips comparing
        every same-named entry field by field (an azusa board of Scute
        Swarm tokens), which was most of azusa's time (§0z279).
        `remove` keeps `_find` alone: WHICH equal entry it removes is
        `list.remove`'s rule, and changing it could move a game."""
        for q in list.__iter__(self):
            if q is perm:
                return True
        return self._find(perm) >= 0

    def _find(self, perm) -> int:
        """`list.index`'s answer (-1 for absent), reading less (§0z149). It
        takes the first entry that IS `perm` or EQUALS it, and a Permanent's
        dataclass `==` compares every field, its Card's included, of every
        entry ahead of the one found -- on an azusa board of Scute Swarm
        tokens, most of `crack_fetch`'s time. Equal permanents hold equal
        cards, and equal cards have equal names, so a different name rules an
        entry out before `==` is asked; the entry found is the one `index`
        found. Anything that is not a Permanent gets the list's own scan."""
        if not isinstance(perm, Permanent):
            try:
                return super().index(perm)
            except ValueError:
                return -1
        name = perm.card.name
        for i, q in enumerate(list.__iter__(self)):
            if q is perm or (q.card.name == name and q == perm):
                return i
        return -1

    def extend(self, it):
        for p in it:
            self.append(p)

    def insert(self, i, perm):
        super().insert(i, perm)
        self._add(perm)

    def pop(self, i=-1):
        p = super().pop(i)
        self._drop(p)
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


NEVER = 10 ** 9   # an `impending` that never arrives: see is_battlefield_creature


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

    The NEVER stamp is applied at ETB and gated on
    cfg["battlefield_creature_types"], so every table measured before
    2026-09-05 reproduces with the flag off. The devotion clause is gated
    separately on cfg["devotion_creature_types"] -- two different errors that
    happen to be the same question, and a table measured before one of them
    must be able to turn just that one off. See KNOWN_ISSUES.
    """
    if not p.card.is_creature:
        return False
    if p.impending and g.turn < p.impending:
        return False
    cond = DEVOTION_CONDITIONAL_CREATURES.get(p.card.name)
    if cond is not None and g.cfg.get("devotion_creature_types", True):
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


def london_mulligan(g) -> None:
    """The opening hand, ONCE, for all six engines (§0z30).

    Draw seven; keep on 2-5 lands (MDFC backs count); otherwise shuffle the
    hand back and try again, up to three mulligans. THE FOURTH HAND IS KEPT
    WHATEVER IT HOLDS -- a pilot on their third mulligan keeps the next seven
    -- and then `mulls` cards go to the bottom, worst first (highest-MV
    nonland, crudely), which is the London rule.

    Six copies of this existed and they disagreed on exactly that last case:
    engine.py drew a FIFTH hand; lorehold.py cleared the hand and never
    redrew (0.11% of its games started with no cards); karlov, tivit,
    shilgengar and azusa neither cleared nor redrew, so the seven cards were
    in hand AND back in the library -- a 106-card deck, in 0.1-0.4% of games.
    CRN paired those games so the defect mostly cancelled in every A/B
    difference, which is how it survived; it is still a defect.

    `g.rng` is the ONLY randomness here and this is the last place it is
    allowed: `seal_rng` follows this call in every `simulate`. §0z17.
    """
    mulls = 0
    for mulls in range(4):
        g.hand = [g.library.pop() for _ in range(7)]
        lands = sum(1 for c in g.hand if counts_as_land_in_hand(c))
        if 2 <= lands <= 5 or mulls == 3:
            break
        g.library.extend(g.hand)
        g.rng.shuffle(g.library)
        g.hand = []
    for _ in range(mulls):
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


def colours_of(card: Card) -> frozenset:
    """A card's colours: a token's from its `col_` tags, a card's from its
    mana cost, hybrid spellings included (107.4e)."""
    marked = {t[4:] for t in card.tags if t.startswith("col_")}
    if marked or "token" in card.tags or "col_none" in card.tags:
        return frozenset(c for c in marked if c != "none")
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
                     units.legacy, units.surplus)


def x_plan(g, card, units):
    """Chord of Calling and Green Sun's Zenith: the best creature whose
    mana value X this pool affords. Returns (target, cost, pay) or None.
    A target below `tutor_floor` (6) priority is not worth the card.

    SHARED SINCE §0z213 (moved from trostani unchanged): azusa's Chord
    calls it, with `convoke_pool`'s units. The ranking is the cards' CAST
    priority, the order the pilot casts them from hand -- a judgement made
    for trostani's list and read here as it stands."""
    if card.name == "Chord of Calling":
        base, pred = {"G": 3}, (lambda c: c.is_creature)
    else:
        base, pred = {"G": 1}, (lambda c: c.is_creature
                                and "G" in colours_of(c))
    pool = sorted((c for c in g.library if pred(c)),
                  key=lambda c: (c.priority, c.mv), reverse=True)
    floor = g.cfg.get("tutor_floor", 6)
    for c in pool:
        if c.priority < floor:
            break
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
               if "Instant" in c.types or "Sorcery" in c.types) >= 2


def crn_shuffle(g, name: str, seq: list) -> None:
    if not g.cfg.get("crn_streams", True):
        g.rng.shuffle(seq)
        return
    g.crn.shuffle(name, seq)


# ----------------------------------------------------------------------------
# Mana
# ----------------------------------------------------------------------------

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
    __slots__ = ("owners", "weights", "legacy", "surplus")

    def __init__(self, units=(), owners=None, weights=None, legacy=False,
                 surplus=True):
        super().__init__(units)
        self.owners = list(owners) if owners is not None else [None] * len(self)
        self.weights = (list(weights) if weights is not None
                        else [(9, 0, 0)] * len(self))
        # `mana_colour_legacy` has to switch BOTH halves or it is not the old
        # behaviour: the scarcity rule in can_pay and the owner tapping in
        # spend. can_pay has no game to read a cfg from, so the flag rides on
        # the pool.
        self.legacy = legacy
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
                         self.legacy, self.surplus)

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
    __slots__ = ("cost", "charged")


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
    return _can_pay(cost, units, afford_only=True) is not None


def can_pay(cost: dict, units: list[frozenset],
            weights: Optional[list] = None) -> Optional[list[int]]:
    """`_can_pay`, with its answer wrapped as a `Payment` (§0z115)."""
    used = _can_pay(cost, units, weights)
    if used is None:
        return None
    pay = Payment(used)
    pay.cost = cost
    pay.charged = False
    return pay


def _can_pay(cost: dict, units: list[frozenset],
             weights: Optional[list] = None,
             afford_only: bool = False) -> Optional[list[int]]:
    """Greedy-with-fallback payment solver.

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
    legacy = getattr(units, "legacy", False)
    if weights is None and not legacy:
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
            cands = [i for i in remaining if color in units[i]]
            if not cands:
                return None
            # free mana first, then the least flexible source that works,
            # then the cheapest one to lose among those
            take(min(cands, key=lambda i: (owner_free(i), lw[i])))

    gen = cost.get("gen", 0)
    if gen > len(remaining):
        return None
    # Every path below pays `gen` from `remaining` and cannot fail, so the
    # answer to "can it be paid" is settled here (`can_afford`, §0z147).
    if afford_only:
        return used

    if legacy:
        # The pre-2026-09-11 generic rule: least flexible leftovers.
        remaining.sort(key=lambda i: len(units[i]))
        used.extend(remaining[:gen])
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

    Ties break toward the CHEAPEST, which is what makes a hybrid pip work
    without any preference at all: {B} and {G} are both preference 0 and both
    cost one, so whichever the pool can actually pay wins.
    """
    modes = [(base_cost, None, 0.0)]
    for entry in card.alt_costs:
        cost, tag = entry[0], entry[1]
        pref = entry[2] if len(entry) > 2 else -1.0
        modes.append((cost, tag, pref))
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


def choose_mode(card: Card, base_cost: dict, units):
    """The best affordable mode. Returns (cost, tag, pay_idx) or None.

    THE ONE PLACE THIS DECISION IS MADE, for all six engines. Before §0z20 it
    was made in `engine.main_phase` and nowhere else, so the other five
    engines silently ignored `alt_costs` -- a card with a second cost put into
    the Karlov or Tivit list would have been cast at its printed cost with no
    error and no way to notice. `check_alt_cost_coverage` now raises on that.
    """
    best = None
    for cost, tag, pref in castable_modes(card, base_cost):
        pay = can_pay(cost, units)
        if pay is None:
            continue
        key = mode_key(cost, pref)
        if best is None or key > best[0]:
            best = (key, cost, tag, pay)
    return None if best is None else (best[1], best[2], best[3])


def mode_key(cost: dict, pref: float) -> tuple:
    """How affordable modes rank: preference, then the cheapest. ONE key for
    `choose_mode` and `choose_mode_cost`, so the two cannot rank apart."""
    return (pref, -sum(cost.values()))


def choose_mode_cost(card: Card, base_cost: dict, units):
    """`choose_mode` without the payment: (cost, tag) of the mode it would
    choose, or None (§0z147). For a caller that prices only the card it
    casts; `choose_mode` keeps pricing every mode in one pass, which is the
    cheaper shape when the payment is wanted."""
    best = None
    for cost, tag, pref in castable_modes(card, base_cost):
        if not can_afford(cost, units):
            continue
        key = mode_key(cost, pref)
        if best is None or key > best[0]:
            best = (key, cost, tag)
    return None if best is None else (best[1], best[2])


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
            pays[k] = can_pay(mode_cost[k],
                              pools[k] if pools and k in pools else pool)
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
    # trostani, 2026-10-01 (Scryfall). Charged where trostani pays
    # (`TrostaniGame.pay_from`), the karlov pattern.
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


def pip_assignment(cost: dict, pay_idx: list[int]) -> list[tuple]:
    """Which COLOURED PIP each of `can_pay`'s chosen indices was spent on.

    `can_pay` takes the coloured pips first, in COLORS order, and appends the
    generic picks afterwards — true of all three of its branches (the default
    surplus rule, `legacy`, and `surplus=False`). So the pip an index covered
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

    Gated on `charge_life_costs` — the knob §0z7 put Bitterblossom and
    Phyrexian Arena behind, because it is the same question about the same
    pod model.
    """
    # TWO SWITCHES, ON PURPOSE. `charge_life_costs` is the family flag §0z7
    # put Bitterblossom and Phyrexian Arena behind and PREDATES this fix, so
    # reverting this one through it would revert those too and no measurement
    # of this change alone would be possible. `talisman_coloured_tap` is this
    # change's own switch; the family flag still overrides it.
    if isinstance(pay_idx, Payment):
        pay_idx.charged = True         # whoever asked charges it; spend won't
    if not g.cfg.get("charge_life_costs", True):
        return 0.0
    owners = getattr(units, "owners", None)
    if owners is None:
        return 0.0                     # a pool the caller built; no permanents
    # A THIRD SWITCH since §0z115: the painlands are generated from oracle
    # text and measured on their own (`painland_life`), the Talismans keep
    # theirs, and `charge_life_costs` above overrides both.
    talismans = g.cfg.get("talisman_coloured_tap", True)
    lands = g.cfg.get("painland_life", True)
    lost = 0.0
    for i, pip in pip_assignment(cost, pay_idx):
        if i >= len(owners) or owners[i] is None:
            continue
        card = getattr(owners[i], "card", None)
        if card is None:
            continue
        hurt = PAIN_ON_COLOURED_TAP.get(card.name)
        if hurt is None or pip not in hurt[1]:
            continue
        if not (lands if card.is_land else talismans):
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
    """What every engine's Game has in common, written ONCE (§0z32).

    Six engines, no base class, was structural fact 1 in ARCHITECTURE.md and
    the reason §0u, §0z7, §0z8 and §0z30 happened: a rule that lives in a
    method has six copies and the copies drift. This class holds the methods
    whose six copies were byte-identical or differed only by omission --
    `has`, `count`, `draw`, `deal_pod_damage` -- and `finish()` below holds
    the tail of `simulate()` that assembled the output dict six times.

    An engine's Game inherits this and keeps everything that is genuinely
    its own: `__init__` (each builds its own state), `power_of` (Angels,
    Urza's Construct, dynamic lands), `on_creature_death`, `make_permanent`,
    and karlov's `draw`, which overrides to model Alhammarret's Archive.

    Where the copies DIFFERED the union was taken and the difference was
    MEASURED, not argued (§0z32): over 400 staged-list games per deck, every
    numeric output key is identical except karlov's `turn_lethal`, which a
    drain win now stamps at the drain (as engine.py and tivit did) instead
    of at the next `not living` check. azusa's copy did not record
    `drain_damage`, and azusa has no pod-drain source, so nothing moved
    there. No table reads either key.
    """

    # THE MONARCH (2026-09-22). A designation, not a permanent, so it lives on
    # the game rather than the board. It is a CLASS attribute so all six
    # engines have it without six `__init__` edits -- the §0z30 lesson, which
    # is that a rule copied into six methods is a rule that drifts.
    #
    # The whole lifecycle is in `opponents.py` beside the damage path it is
    # tied to (`monarch_end_step`, and the pass check inside
    # `incidental_damage`), because who holds the crown is decided by the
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

    def has(self, name: str) -> bool:
        return name in self.board.names

    def count(self, name: str) -> int:
        return self.board.names.get(name, 0)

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

    `decking_loss=False` restores the old behaviour -- the draw stops, nothing
    is lost -- so what the rule is worth can be measured on the same seeds.
    `drew_from_empty` counts every attempt either way; `loss_route` 3 is a
    game this rule ended.
    """
    g.m["drew_from_empty"] += 1
    if g.cfg.get("decking_loss", True) and g.result is None:     # §0z42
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
    plateau in both decks; with `decking_loss=False` there is no rule and so
    no reason to hold back, and this returns True unconditionally -- which
    is what makes that knob restore the old behaviour exactly. with `decking_loss=False` there is no rule and so no
    `decking_pilot=False` keeps the rule and removes the caution: the naive
    pilot, so what the guard is worth can be measured apart from the rule.
    """
    # §0z42: both knobs off-switch the caution; the reserve is a judgement.
    if not (g.cfg.get("decking_loss", True)
            and g.cfg.get("decking_pilot", True)):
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


class Game(BaseGame):
    def __init__(self, deck: list[Card], commander: Card, cfg: dict,
                 rng: random.Random, seed_for_pod: int = 0):
        self.rng = rng
        # Mid-game randomness lives here, NOT on self.rng. See CRNStreams.
        self.crn = CRNStreams(seed_for_pod)
        self.cfg = cfg
        self.library = list(deck)
        self.rng.shuffle(self.library)
        self.hand: list[Card] = []
        self.board: Board = Board()
        self.graveyard: list[Card] = []
        self.commander = commander
        self.commander_cast = False
        self.commander_tax = 0

        self.opponents, self.opp_rolls, self.counter_rolls = OPP.make_pod(cfg, seed_for_pod)
        OPP.init_life(self)
        self.spells_this_turn = 0

        self.turn = 0
        self.land_drops = 1
        self.land_drops_used = 0

        # metrics
        self.m = Metrics({
            "damage": 0.0,
            "cards_drawn": 0,
            # item 45 (§0z248): The Meathook Massacre at its chosen X
            "x_spells_paid": 0, "meathook_x_casts": 0, "meathook_x": 0,
            "meathook_pod_killed": 0, "meathook_own_killed": 0,
            "mana_floated": 0,
            "mana_spent": 0,
            "rendmaw_triggers": 0,
            "attack_triggers": 0,      # Grave Titan / Overlord "or attacks"
            "tokens_made": 0,
            "march_elephants": 0,     # March of the World Ooze, §0z47
            # 2026-09-16 proposals (§0z26). Counted so each card's
            # MECHANISM is readable directly -- a counter at zero is an
            # unimplemented or uncastable card, which win rate cannot
            # distinguish from a weak one.
            "mycoloth_devoured": 0, "mycoloth_saprolings": 0,
            "spells_cast": 0,
            # Reality Fracture, 2026-09-21 (preview text).
            "proft_gated": 0,
            "turn_lethal": 99,
            "stranded_mv": 0,      # mana value sitting uncastable in hand
            "clamp_activations": 0,
            "fodder_turns": 0,
            "cast_test_card": 0,
            "test_card_turn": 99,
            "removal_eaten": 0,
            "ae_removal_eaten": 0,
            "wipes_suffered": 0,
            "drain_damage": 0.0,
            "baba_activations": 0,
            "impending_casts": 0,
            "own_wipes_cast": 0,
            "countered": 0,
            "protected": 0,
            "test_card_answered": 0,
            "test_card_removed": 0,
            "test_card_countered": 0,
            "cauldron_reanimations": 0,
            "loss_route": 0,
            "wurmcoil_deaths": 0,
            "lifelinked": 0.0,
            "erebos_draws": 0,        # "another creature you control dies"
            "reaper_draws": 0, "reaper_life_lost": 0,   # item 24
            "erebos_life_paid": 0,
            "erebos_creature_turns": 0,   # turns Erebos was devotion-live
            # Treasures as mana (§0z64). No card in the committed list makes
            # one; Pitiless Plunderer is the candidate that does.
            "treasures_made": 0, "treasures_spent": 0, "vault_activations": 0,
        })
        self.damage_by_turn: list[float] = []
        # Treasure tokens on the battlefield. A count, not permanents: nothing
        # in this list reads a Treasure except as mana, the same shape as
        # lorehold's and shilgengar's piles. Spent through `rendmaw_mana`.
        self.treasures = 0
        # Davvol's {B} (§0z74): mana in the pool, spendable until the step or
        # phase it was added in ends. Zero in every game without Davvol.
        self.davvol_float = 0
        self.ritual_float = 0         # Culling Ritual's mana, §0z118
        self.made_token_this_turn = False
        self.beast_active = False
        self.stampede_bonus = 0
        self.creature_died_this_turn = False
        # Every creature death at the table, yours and (under `pod_bodies`)
        # the pod's, and where the last end step left the count (§0z132).
        self.table_deaths = 0
        self.deaths_mark = 0
        # The owner's multi-type batch (§0z125). H.E.R.B.I.E.'s surveil reads
        # the first; Fire Navy Trebuchet's Ballistic Boulders and Dalek
        # Squadron's myriad copies are held until they leave.
        self.noncreature_cast_this_turn = False
        self.boulders: list = []
        self.myriad_copies: list = []

    # -- library ops ---------------------------------------------------------

    # -- tokens --------------------------------------------------------------

    def response_pay(self, cost, dry=False, now=False) -> bool:
        """Pay `cost` with the mana you held up through the pod's turn
        (item 24 change 3, §0z134; `opponents.respond`). `dry` only asks
        whether it could be paid. ONLY called under `pod_responses`."""
        units = rendmaw_mana(self)
        idx = can_pay(cost, units)
        if idx is None or dry:
            return idx is not None
        spend(self, idx, units)
        return True

    def add_ritual_mana(self, n: int) -> None:
        """Culling Ritual's "{B} or {G} for each permanent destroyed this
        way", into the pool until the phase ends (§0z118). The optional
        protocol hook `opponents.resolve_own_wipe` calls."""
        self.ritual_float += n

    def make_tokens(self, n: int, p: int, t: int, subtype: str = "", tapped=False,
                    flying=None, artifact=False, name=None):
        """Returns the permanents made. `flying` overrides the subtype's
        FLYING_TOKENS default for a maker whose tokens differ from another's
        of the same subtype -- The Swarmweaver's Insects fly and Grist's do
        not (§0z125). `artifact` and `name` are for a token the text names
        and types: Ballistic Boulder, and a myriad copy of Dalek Squadron."""
        n *= token_doublings(self)
        # PARALLEL LIVES: "If an effect would create one or more tokens under
        # your control, it creates twice that many of those tokens instead."
        # The same replacement as Primal Vigor without the symmetry -- Vigor
        # doubles for EVERY player, this one only for you. Stacking them is
        # x4, which is correct: two replacement effects each double, and the
        # order the player applies them in does not change the product.
        #
        # ONE OF TWO TOKEN PATHS since §0z64 -- `make_treasures` is the other
        # -- and that is the §0z4 "a doubler must be said in BOTH places or it
        # does nothing" trap, which is why the doubling now lives in ONE
        # function, `token_doublings`, that both call.
        made = []
        for _ in range(n):
            card = Card(name=name or f"{subtype or 'Token'} token",
                        types=frozenset({"Artifact", "Creature"} if artifact
                                        else {"Creature"}),
                        power=p, toughness=t,
                        flying=(subtype in FLYING_TOKENS if flying is None
                                else flying))
            perm = Permanent(card=card, tapped=tapped, sick=True,
                             is_token=True, base_p=p, base_t=t)
            # Metallic Mimic: named Bird
            if subtype == "Bird" and self.has("Metallic Mimic"):
                perm.counters += plus_counters(self, 1)
            self.board.append(perm)
            self.m["tokens_made"] += 1
            davvol_trigger(self, perm)       # §0z74
            made.append(perm)
        self.made_token_this_turn = True
        return made

    def make_treasures(self, n: int):
        """Create `n` Treasure tokens (§0z64). A Treasure IS a token, so the
        same two replacement effects as `make_tokens` apply -- Primal Vigor
        and Parallel Lives each double it -- and it counts for Idol of
        Oblivion's "if you created a token this turn". It is not a creature,
        so `tokens_made` (which the tables read as creature tokens) does not
        move. Said here rather than folded into make_tokens because a
        Treasure is not a board permanent in this model; the doubling is the
        rule the two must share, and `treasure_doublings` is where it lives."""
        n *= token_doublings(self)
        self.treasures += n
        self.m["treasures_made"] += n
        if n:
            self.made_token_this_turn = True

    def exiled_instead_of_dying(self, perm) -> bool:
        """Gloomshrieker: "If this creature would die, exile it instead."
        (Scryfall, 2026-09-29.) The optional protocol hook shilgengar
        introduced for finality counters (§0z75), asked by the shared
        `opponents.destroy`: exiled, so no death trigger and no graveyard.
        A token copy has the ability too. Counted under `finality_exiled`,
        the key `destroy` already writes. `gloomshrieker_text=False`
        restores a Gloomshrieker that dies (§0z83).

        Only `destroy` asks, and in rendmaw's current list that is every way
        Gloomshrieker can leave: the outlets that sacrifice NONTOKEN
        creatures (Baba Lysaga, Cauldron of Essence, Lord of the Pit) are not
        in it. Should one come back, its path must ask this too."""
        if id(perm) in self.__dict__.get("whip_returned", ()):
            return True           # Whip of Erebos's clause (§0z85)
        return (perm.card.name == "Gloomshrieker"
                and self.cfg.get("gloomshrieker_text", True))

    def on_creature_death(self, n: int = 1, perm: Optional[Permanent] = None):
        """Aristocrats drain. Each Blood Artist effect costs the pod 3 life per
        creature that dies (1 from each of three opponents).

        This is the Rendmaw analogue of the Guttersnipe hole in the Lorehold
        engine: in a deck that makes and loses a dozen tokens, a board wipe with
        Blood Artist out is thirty-plus damage that was going entirely
        uncounted.

        `perm` is the permanent that died, when the caller knows it — needed for
        leaves-the-battlefield triggers like Wurmcoil Engine's.
        """
        self.creature_died_this_turn = True
        self.table_deaths += n                 # Deathreap's end steps, §0z132

        # CORRECTED 2026-09-04 against oracle text. These three are not the
        # same effect and were all being paid 3 pod life per death:
        #
        #   Blood Artist          "TARGET PLAYER loses 1 life and you gain 1"
        #                         -> 1 damage to ONE opponent, +1 life. It was
        #                            being paid 3x its actual drain.
        #   The Meathook Massacre "each opponent loses 1 life"  (and the life
        #                         gain clause is for OPPONENTS' creatures
        #                         dying, not yours) -> 3 damage, NO life.
        #   Cauldron of Essence   "each opponent loses 1 life and you gain 1"
        #                         -> 3 damage AND +1 life.
        each_opp = sum(1 for p in self.board
                       if p.card.name in ("The Meathook Massacre",
                                          "Cauldron of Essence"))
        # "Whenever THIS creature or another creature dies" -- look-back, so
        # a Blood Artist dying in the same wipe, or dying itself, still
        # triggers (CR 603.10a, §0z76).
        single = OPP.watching(self, "Blood Artist", perm)
        if each_opp:
            self.deal_pod_damage(3.0 * n * each_opp)
        if single:
            self.deal_pod_damage(1.0 * n * single, each=False)
        gainers = single + sum(1 for p in self.board
                               if p.card.name == "Cauldron of Essence")
        self.your_life += 1.0 * n * gainers

        # Filigree Familiar: "When this creature dies, draw a card." NOT a
        # "may" -- it draws even from a thin library (§0z85).
        if (perm is not None and perm.card.name == "Filigree Familiar"
                and self.cfg.get("familiar_text", True)):
            self.draw(1)
            self.m["familiar_draws"] += 1

        # Solemn Simulacrum: "When this creature dies, you may draw a card"
        # (§0z83). A "may", so declined when it would draw the last card --
        # the §0z42 rule for optional draws.
        if (perm is not None and perm.card.name == "Solemn Simulacrum"
                and self.cfg.get("solemn_text", True) and len(self.library) > 1):
            self.draw(1)
            self.m["solemn_death_draws"] += 1

        # "When this creature dies, create a 3/3 deathtouch Wurm and a 3/3
        # lifelink Wurm." Only the real card, not its own tokens.
        if perm is not None and perm.card.name == "Wurmcoil Engine" \
                and not perm.is_token:
            self.make_tokens(2, 3, 3, "Wurm")
            self.m["wurmcoil_deaths"] += 1

        # Pitiless Plunderer: "Whenever ANOTHER creature you control dies,
        # create a Treasure token." (§0z64; Scryfall 2026-09-16.) Its own
        # death is excluded for free: it has left the board by the time this
        # runs, so the count does not include it -- the Scrap Trawler shape.
        # LOOK-BACK since §0z76: a Plunderer that dies earlier in the same
        # wipe still sees every death after it (`opponents.watching`).
        plunderers = plunderer_count(self, perm)
        if plunderers:
            self.make_treasures(int(n) * plunderers)

        # Erebos, Bleak-Hearted: "Whenever ANOTHER creature you control dies,
        # you may pay 2 life. If you do, draw a card."
        #
        # No sacrifice and no mana -- it reads deaths that were going to happen
        # anyway, which in a deck that loses a dozen tokens a game is a real
        # draw engine. The engine used to give Erebos Dockside Chef's ability
        # instead (sacrifice a body to draw, once a turn), which is both a
        # different cost and a far worse card. See `activations`.
        #
        # "ANOTHER" is the same clause that cost Karlov three cards in §0h, so
        # a death Erebos was part of does not pay. It is indestructible and, at
        # devotion < 5, not a creature at all, so in practice it is never the
        # one that died -- the check is here so that stays true if either
        # changes.
        #
        # THE 2 LIFE IS A REAL COST AND THIS MODEL UNDERPRICES IT (§0i): life
        # loss is nearly free here, so declining is modelled only as a floor.
        # `erebos_life_floor` is a judgement call, said out loud. The number
        # this card scores is a CEILING for that reason.
        if self.cfg.get("erebos_death_draw", True) \
                and OPP.watching(self, "Erebos, Bleak-Hearted", perm,
                                 another=True):
            floor = self.cfg.get("erebos_life_floor", 10)
            for _ in range(int(n)):
                if self.your_life - 2 < floor:
                    break
                self.your_life -= 2
                self.draw(1)
                self.m["erebos_draws"] += 1
                self.m["erebos_life_paid"] += 2

        midnight_reaper(self, n, perm)       # item 24

    def pod_end_step(self, i: int) -> None:
        """Opponent `i`'s end step, called by `opponents_act` under
        `pod_bodies` only (§0z132)."""
        deathreap_end_step(self, i)

    def pod_upkeep(self, i: int) -> None:
        """Opponent `i`'s upkeep (`opponents._pod_seat_round`, §0z179):
        rendmaw's two "at the beginning of EACH upkeep" cards, each copy in
        board order as `upkeep` takes them (§0z185, `rendmaw_seat_upkeeps`).
        A token made here is summoning-sick until your untap step."""
        if not rendmaw_seat_upkeeps(self):
            return
        for p in list(self.board):
            s = p.card.script
            if s == "tendershoot":
                tendershoot_saprolings(self, 1)
                self.m["seat_saprolings"] += 1
            elif s == "ophiomancer" and ophiomancer_snake(self):
                self.m["seat_snakes"] += 1

    def on_pod_creature_deaths(self, o, n: int) -> None:
        """`n` of opponent `o`'s creatures died -- an event only under
        `pod_bodies` (item 24, change 1; `opponents.kill_pod_bodies`). Three
        cards in this list read it, every text verified 2026-10-13:

          Blood Artist          "Whenever this creature or ANOTHER creature
                                dies, target player loses 1 life and you
                                gain 1 life" -- any player's creature.
          Massacre Wurm         "Whenever a creature an opponent controls
                                dies, THAT player loses 2 life."
          The Meathook Massacre "Whenever a creature an opponent controls
                                dies, you gain 1 life."
        """
        self.table_deaths += n                 # Deathreap's end steps, §0z132
        artists = self.count("Blood Artist")
        if artists:
            self.deal_pod_damage(1.0 * n * artists, each=False)
            self.your_life += 1.0 * n * artists
            self.m["artist_pod_drains"] += n * artists
        src = getattr(self, "etb_source", None)
        wurms = self.count("Massacre Wurm") + (
            src is not None and src.name == "Massacre Wurm")
        if wurms and o.alive:
            dealt = OPP.damage_single(self, 2.0 * n * wurms, target=o)
            self.m["damage"] += dealt
            self.m["drain_damage"] += dealt
            self.m["wurm_drains"] += n * wurms
        meathook = self.count("The Meathook Massacre")
        if meathook:
            self.your_life += 1.0 * n * meathook
            self.m["meathook_pod_gains"] += n * meathook

    # -- P/T resolution ------------------------------------------------------

    def artifact_died(self, dead: Card):
        """A nontoken artifact you controlled reached the graveyard. §7/§0z19.

        Three cards in this list care, all verified against Scryfall
        2026-09-13, and they are NOT the same trigger:

            Myr Retriever  {2}  "When this creature dies, return ANOTHER
                                 target artifact card from your graveyard to
                                 your hand."
            Junk Diver     {3}  identical, plus flying
            Scrap Trawler  {3}  "Whenever this creature dies OR ANOTHER
                                 ARTIFACT YOU CONTROL is put into a graveyard
                                 from the battlefield, return to your hand
                                 target artifact card in your graveyard with
                                 LESSER mana value."

        The first two fire only on their OWN death. The Trawler also fires on
        every other artifact's, which is why it is checked separately and why
        its own death is checked by NAME -- it has already left the
        battlefield by the time this runs, so `has()` is False for it.

        LESSER, NOT LESSER-OR-EQUAL. Scrap Trawler returning another Scrap
        Trawler is the loop this clause exists to prevent, and `<` is the whole
        of the prevention.

        WHAT REACHES HERE. The pod's `ae_removal` destroys NONCREATURE
        artifacts -- Sol Ring, the signets, Idol of Oblivion -- through
        `destroy()`, so the Trawler's "another artifact" clause is live for
        them too. This docstring said the opposite until 2026-09-30, and a
        test disproved it in one call (§0z89); the card was labelled PARTLY
        on that claim. Tokens are not CARDS and never reach the graveyard, so
        a sacrificed Treasure correctly triggers nothing. Three sacrifice
        paths do not reach here or the graveyard at all -- Cauldron of
        Essence, Skullclamp and Baba Lysaga eating a NONTOKEN creature -- and
        none of those cards is in any list.
        """
        if not self.cfg.get("artifact_recursion", True):
            return
        if not is_artifact(self, dead):
            return

        # THE POOL IS RECOMPUTED PER TRIGGER, NOT SNAPSHOTTED ONCE. Both
        # triggers can fire on the same death -- a Myr Retriever dying while
        # Scrap Trawler is on the battlefield is two separate abilities -- and
        # the first one MOVES A CARD OUT OF THE GRAVEYARD. Built once, the
        # second trigger then selects a card that is already in hand and
        # `remove` raises. This is the identical defect the Invoke Calamity
        # implementation hit the same day (§0z19): a selection is a snapshot
        # and the zone is live.
        #
        # "ANOTHER target artifact card" excludes the card that just died,
        # which is already in the graveyard by the time this is called.
        def take(pred, tag):
            pool = [c for c in self.graveyard
                    if is_artifact(self, c) and c is not dead and pred(c)]
            if not pool:
                return
            best = max(pool, key=lambda c: c.mv)
            remove_card(self.graveyard, best)
            self.hand.append(best)
            self.m["artifacts_returned"] += 1
            self.m[tag] = self.m.get(tag, 0) + 1

        if dead.name in ("Myr Retriever", "Junk Diver"):
            take(lambda c: True, "retriever_returns")

        if dead.name == "Scrap Trawler" or self.has("Scrap Trawler"):
            take(lambda c: c.mv < dead.mv, "trawler_returns")

    def power_of(self, perm: Permanent) -> int:
        if self.has("March of the World Ooze"):
            base = 6
        else:
            base = perm.base_p if perm.is_token else perm.card.power
        p = base + perm.counters + self.stampede_bonus + swarmweaver_bonus(self, perm)
        if self.beast_on():
            p += 5
        return p

    def beast_on(self) -> bool:
        """Is Beastmaster Ascension's +5/+5 on RIGHT NOW? "As long as this
        enchantment has seven or more quest counters on it, creatures you
        control get +5/+5" is a STATIC ability (CR 611.3a): it applies
        whenever the counters are there, which since §0z153 is every moment
        after the seventh. `beast_active`, the old flag, was cleared in every
        untap step and set again only once attackers were declared, so main
        phase 1, the hold-back's lethal check (§0z186) and a pod round after a
        turn with no attack all read the board 5/5 short (§0z188).
        `beast_static=False` restores the flag."""
        if not self.has("Beastmaster Ascension"):
            return False
        if (self.cfg.get("beast_quest", True)
                and self.cfg.get("beast_static", True)):          # §0z188
            return any(getattr(p, "quest", 0) >= 7 for p in self.board
                       if p.card.name == "Beastmaster Ascension")
        return self.beast_active

    def toughness_of(self, perm: Permanent) -> int:
        if self.has("March of the World Ooze"):
            base = 6
        else:
            base = perm.base_t if perm.is_token else perm.card.toughness
        t = base + perm.counters + swarmweaver_bonus(self, perm)
        # Beastmaster Ascension: "+5/+5" -- the toughness half was missing
        # (§0z153, with the quest counters).
        if self.beast_on() and self.cfg.get("beast_quest", True):
            t += 5
        return t

    # -- Rendmaw -------------------------------------------------------------

    def play_card_trigger(self, card: Card):
        """`Play` = cast a spell or play a land. 2+ card types -> Bird.

        "EACH PLAYER creates a tapped 2/2 black Bird with flying. The tokens
        are goaded for the rest of the game." Both halves matter: the
        opponents' Birds are extra blockers against you, and because you are
        the goader they are forced to swing at each other rather than at you
        (see opponents.goaded_combat).

        Your own Birds are goaded too, but `combat()` already attacks with
        everything that can, so that half needs no separate handling.
        """
        if len(card_types(self, card)) < 2:      # Biotransference, §0z117
            return
        n = 1 + sum(1 for p in self.board if p.card.name == "Roaming Throne")
        if not self.commander_cast:
            return                     # no Rendmaw on the battlefield, no trigger
        self.m["rendmaw_triggers"] += n
        self.make_tokens(n, 2, 2, "Bird", tapped=True)
        self.give_opponents_birds(n)

    def opponent_cast_on_your_turn(self, opp_index: int):
        """`opponents.countered` calls this when an opponent casts a spell
        during your turn (the protocol in docs/ARCHITECTURE.md). That spell
        is a counterspell, so it is an INSTANT, and Arasta reads it too.
        Under `rendmaw_pod_casts` (item 56) the same counterspell has
        already reached both through `on_pod_cast` (its kind "counter"), so
        it is not heard a second time here."""
        if rendmaw_pod_casts_on(self):
            return
        march_elephant(self)
        arasta_spider(self)

    def on_pod_cast(self, o, what: str, piece) -> None:
        """`opponents.pod_cast`: opponent `o` cast a spell of kind `what` --
        read only under `rendmaw_pod_casts` (queue item 56, §0z284)."""
        pod_cast_heard(self, o, what)

    def give_opponents_birds(self, n: int):
        # Primal Vigor is symmetric — "if one or more tokens WOULD BE CREATED,
        # twice that many of those tokens are created instead" applies to
        # every player, not just you. make_tokens() already doubles yours.
        if self.has("Primal Vigor"):
            n *= 2
        for o in OPP.living(self):
            o.goaded_birds += n


# ----------------------------------------------------------------------------
# Turn loop
# ----------------------------------------------------------------------------

def march_elephant(g: Game):
    """MARCH OF THE WORLD OOZE, second clause: "Whenever an opponent casts a
    spell, if it's not their turn, you create a 3/3 green Elephant creature
    token." (§0z47)

    The token is born 3/3 and March's first clause makes it 6/6 at once,
    which `power_of` already does for every creature you control. It goes
    through `make_tokens`, so Primal Vigor and Parallel Lives double it and
    Idol of Oblivion sees it -- the §0z4 rule that a replacement applies on
    every path, satisfied by there being one path.

    A FLOOR, and the gap is named rather than priced: the only opponent spell
    this model places on your turn is a counterspell. Instant-speed removal,
    flash creatures, cantrips in response and every spell cast on ANOTHER
    opponent's turn (which also triggers March -- "if it's not THEIR turn")
    are not events here, so this fires far less than it would at a table.
    Under `rendmaw_pod_casts` (item 56, §0z284) every spell the pod casts
    off its caster's turn is the event instead (`pod_cast_heard`), and the
    floor is lifted as far as the pod's casts reach.
    """
    if not g.has("March of the World Ooze"):
        return
    g.make_tokens(1, 3, 3, "Elephant")
    g.m["march_elephants"] += 1


def arasta_spider(g: Game):
    """ARASTA OF THE ENDLESS WEB: "Whenever an opponent casts an instant or
    sorcery spell, create a 1/2 green Spider creature token with reach."

    Two callers, one per kind of event the model has: `upkeep`'s per-round
    `opp_instant_rate` roll, which stands in for the pod's instants and
    sorceries in general, and the counterspell hook. Until §0z47 only the
    roll existed, so a counterspell -- an instant, cast at you -- made no
    Spider: the same rule as March's, written a second way in the same deck.
    Under `rendmaw_pod_casts` (item 56, §0z284) both are replaced by one: the
    pod's own instants and sorceries, as it casts them (`pod_cast_heard`).
    """
    if g.has("Arasta of the Endless Web"):
        g.make_tokens(1, 1, 2, "Spider")


def rendmaw_pod_casts_on(g) -> bool:
    """QUEUE ITEM 56 (§0z284, `rendmaw_pod_casts`, OFF until measured): do
    Arasta of the Endless Web and March of the World Ooze hear the pod's OWN
    casts (`opponents.pod_cast`) in place of the flat stand-ins -- Arasta's
    per-round `opp_instant_rate` roll and both cards' counterspell hook?

    Needs the pod's mana model, which is the only path to `pod_cast`, and
    the seat order, which is how a cast knows whose turn it is
    (`opponents.on_own_turn`). Without either, the flat stand-ins run."""
    return (bool(g.cfg.get("rendmaw_pod_casts", False))
            and g.cfg.get("opponents", True)
            and g.cfg.get("pod_seat_turns", True)
            and OPP.pod_mana_on(g))


def pod_cast_heard(g, o, what: str) -> None:
    """`Game.on_pod_cast` under `rendmaw_pod_casts` (item 56): one spell
    the pod cast, kind `what` (`opponents.POD_SPELL_KINDS`).

    MARCH OF THE WORLD OOZE: "Whenever an opponent casts a spell, if it's
    not their turn" -- every kind, when `o` is not the seat whose turn it is
    (`opponents.on_own_turn`): your turn's counterspells and held answers,
    and a rival's removal on another seat's turn. JUDGEMENT: the held
    answers cast at the round's close (`end_step_answers`) are off every
    caster's turn, though one of them is the last seat's own; the model
    has no seat there.

    ARASTA OF THE ENDLESS WEB: "an instant or sorcery spell" -- a body is a
    creature spell and a route piece a permanent (`ROUTE_PIECES` has no
    instant), so neither. Of the answers, the census's share that are
    instants or sorceries (`_pod_mana.POD_SPELL_SHARE`, GENERATED; every
    counterspell is one), rolled on Arasta's own stream: the pod's answer
    is a count, not a card, so which it was is not known.

    `pod_casts_heard` counts the casts that met either card on the
    battlefield, only under the switch: the reach of §0z284's identity."""
    if not rendmaw_pod_casts_on(g) or g.result is not None:
        return
    march = g.has("March of the World Ooze")
    arasta = g.has("Arasta of the Endless Web")
    if not (march or arasta):
        return
    g.m["pod_casts_heard"] += 1
    if march and not OPP.on_own_turn(g, o):
        march_elephant(g)
    if arasta:
        from edhmc.decks._pod_mana import POD_SPELL_SHARE
        share = POD_SPELL_SHARE.get(what, 0.0)
        if share > 0 and crn_random(g, "arasta_pod") < share:
            g.m["arasta_pod_spiders"] += 1
            arasta_spider(g)


PAINFUL_RANK = 1.5     # tap_reluctance's rank for a land that deals damage


def tap_reluctance(g: Game, p: Permanent) -> tuple:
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


def hand_colour_demand(g: Game) -> dict:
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
        for color in ("W", "U", "B", "R", "G", "C"):
            n = c.cost.get(color, 0)
            if n:
                demand[color] = demand.get(color, 0) + n
    return demand


def token_doublings(g) -> int:
    """How many times a token creation is multiplied (§0z64). Primal Vigor:
    "If one or more tokens would be created, twice that many of those tokens
    are created instead." Parallel Lives: the same, for tokens under your
    control. Both are replacement effects and each doubles, so both is x4.
    `make_tokens` and `make_treasures` both read it -- one rule, one place."""
    return (2 if g.has("Primal Vigor") else 1) * \
        (2 if g.has("Parallel Lives") else 1)


def plus_counters(g, n: int) -> int:
    """How many +1/+1 counters are put when an effect says `n` (§0z118).
    Primal Vigor's second clause: "If one or more +1/+1 counters would be
    put on a creature, twice that many +1/+1 counters are put on that
    creature instead." It was said in trostani (`counter_doubler`) and
    nowhere in rendmaw, which has six cards that put counters. Loyalty
    counters are not +1/+1 counters and do not read this.
    `vigor_counters=False` is the old rule."""
    if not g.cfg.get("vigor_counters", True):
        return n
    return n * 2 ** g.count("Primal Vigor")


def plunderer_count(g, perm=None) -> int:
    """Pitiless Plunderers that see this death -- Treasures per ANOTHER
    creature dying. Look-back (§0z76): a Plunderer that died earlier in the
    same wipe still sees the rest. A seam of its own so the test can remove
    the trigger alone."""
    return OPP.watching(g, "Pitiless Plunderer", perm, another=True)


# One Treasure's mana. "Add one mana of any color": colourless is NOT a
# colour, so no "C" -- shilgengar's ANY includes it, which is harmless there
# and here because no card in either list has a {C} pip.
TREASURE_UNIT = frozenset({"W", "U", "B", "R", "G"})


class TreasureMana:
    """The OWNER of one Treasure's unit in a rendmaw pool (§0z64).

    `spend` taps whatever owner `can_pay` assigned by setting `.tapped`, and
    for a Treasure tapping it IS sacrificing it: the setter takes the token
    off the pile. So a Treasure is spent exactly when -- and only when -- the
    payment the engine proved uses it, through the same path that taps a
    land. It has no `.card`, which `on_mana_tap` already allows for (azusa's
    FloatingMana is the same shape)."""
    __slots__ = ("g", "used")

    def __init__(self, g):
        self.g, self.used = g, False

    @property
    def tapped(self):
        return self.used

    @tapped.setter
    def tapped(self, v):
        if v and not self.used:
            self.used = True
            self.g.treasures -= 1
            self.g.m["treasures_spent"] += 1


class DavvolMana:
    """The OWNER of one point of Davvol's floating {B} (§0z74) -- the
    `TreasureMana` shape: `spend` taps it, and tapping it takes the point out
    of the pool, so it is spent exactly when the proved payment uses it."""
    __slots__ = ("g", "used")

    def __init__(self, g):
        self.g, self.used = g, False

    @property
    def tapped(self):
        return self.used

    @tapped.setter
    def tapped(self, v):
        if v and not self.used:
            self.used = True
            self.g.davvol_float -= 1
            self.g.m["davvol_mana_spent"] += 1


class RitualMana(DavvolMana):
    """One point of Culling Ritual's floating {B}-or-{G} (§0z118), owned the
    way Davvol's {B} is and emptied with it by `empty_mana_pool`."""
    __slots__ = ()

    @property
    def tapped(self):
        return self.used

    @tapped.setter
    def tapped(self, v):
        if v and not self.used:
            self.used = True
            self.g.ritual_float -= 1
            self.g.m["culling_mana_spent"] += 1


def davvol_trigger(g, perm) -> None:
    """DAVVOL, EVINCAR OF RATH (verified 2026-09-29): "Whenever ANOTHER
    creature you control enters, you lose 1 life and add {B}."

    MANDATORY -- no "may" -- so the life is lost whether or not the {B} can be
    spent, and in a token deck that is the card's real price (§0i: life costs
    are charged; pod v3 made life decide games). The {B} goes to
    `davvol_float`, which `empty_mana_pool` clears at every step boundary
    rather than letting it last the turn: mana made by an upkeep token or a
    combat trigger is gone before anything can be cast with it. Called at
    every rendmaw site where a creature enters -- `make_tokens`, a cast, the
    commander, a reanimation. `perm` is the entering permanent; one per
    Davvol, so a copy would double it."""
    n = g.count("Davvol, Evincar of Rath")
    if not n or perm.card.name == "Davvol, Evincar of Rath":
        return
    if not is_battlefield_creature(g, perm):
        return
    g.your_life -= n
    g.davvol_float += n
    g.m["davvol_triggers"] += n


def empty_mana_pool(g) -> None:
    """Mana empties between steps and phases (CR 106.4, 500.5; cited as 500.4
    until §0z178). Only Davvol's {B} ever
    sits in rendmaw's pool, so this is a no-op in every other game."""
    lost = getattr(g, "davvol_float", 0)
    if lost:
        g.m["davvol_mana_lost"] += lost
        g.davvol_float = 0
    if getattr(g, "ritual_float", 0):
        g.ritual_float = 0                # Culling Ritual's, §0z118


def rendmaw_token(g, factory) -> None:
    """A creature token that is not `make_tokens`' vanilla shape (Thomil's
    Lord of the Pit, §0z74), under the same doublers: Primal Vigor and
    Parallel Lives double it, and Davvol sees it enter."""
    for _ in range(token_doublings(g)):
        card = factory()
        perm = Permanent(card=card, sick=True, is_token=True,
                         base_p=card.power, base_t=card.toughness)
        g.board.append(perm)
        g.m["tokens_made"] += 1
        davvol_trigger(g, perm)
    g.made_token_this_turn = True


def rendmaw_sacrifice(g, perm) -> None:
    """A sacrifice routed the way `twitching_doll_sacrifice` routes one: the
    aristocrats see it, a card reaches the graveyard, artifact recursion is
    told."""
    g.board.remove(perm)
    g.on_creature_death(1, perm)
    if not perm.is_token:
        g.graveyard.append(perm.card)
        g.artifact_died(perm.card)


def rendmaw_mana(g) -> "ManaUnits":
    """`available_mana` plus one unit per Treasure (§0z64).

    Lands, rocks and dorks are spent first -- a Treasure is one-shot and a
    land is not, the rule shilgengar's `pay` states for the same reason. WHAT
    ENFORCES IT is `can_pay`'s least-flexible-source-first rule: a
    five-colour unit loses every tie to a land. The appended units' FOREIGN
    weight is only a second line behind it, and tests/test_treasures.py
    records that a mutation removing the weight changed nothing. With no Treasures
    this IS `available_mana`, unit for unit, which is why the committed list
    (which makes none) is unchanged by it.

    NOT USED for the `mana_floated` metric: a Treasure you did not crack is
    not mana you wasted, it is still there next turn."""
    units = available_mana(g)
    held = vault_held(g)
    if held is not None:
        for i in range(len(units) - 1, -1, -1):
            if units.owners[i] is held:
                units.pop(i)
    for _ in range(getattr(g, "treasures", 0)):
        units.append(TREASURE_UNIT)
        units.owners[-1] = TreasureMana(g)
    # Davvol's floating {B} (§0z74), after the Treasures. Zero without him.
    for _ in range(getattr(g, "davvol_float", 0)):
        units.append(frozenset({"B"}))
        units.owners[-1] = DavvolMana(g)
    # Culling Ritual's {B} or {G} for each permanent it destroyed (§0z118).
    for _ in range(getattr(g, "ritual_float", 0)):
        units.append(frozenset({"B", "G"}))
        units.owners[-1] = RitualMana(g)
    return units


def vault_held(g):
    """The untapped Treasure Vault the pilot keeps OUT of main-phase payments,
    or None (§0z77). Tapping it for {C} in the main phase is what made it
    "only a land" on most turns (§0z68's floor): `can_pay` spends a
    colourless land first. `vault_hold`:
      "never"    §0z68: its {C} is ordinary mana. THE DEFAULT.
      "doubler"  held while a token doubler is out -- when an end-of-turn
                 crack is worth a land.
      "always"   held every turn.
    `treasure_vault` taps it itself at the end step, so holding costs the
    main phase one colourless mana and nothing else -- and that one mana is
    worth more than the cracks it buys: at N=15,000, T20, "doubler" is
    -0.0011 +-0.0007 against "never" and "always" -0.0102 +-0.0028, while
    cracks go 0.061 -> 0.063 a game (§0z77). The floor §0z68 named was
    real and closing it is worth less than the mana. Kept as a knob."""
    mode = g.cfg.get("vault_hold", "never")
    if mode == "never":
        return None
    if mode == "doubler" and token_doublings(g) < 2:
        return None
    return next((p for p in g.board if p.card.name == "Treasure Vault"
                 and not p.tapped), None)


def treasure_vault(g) -> None:
    """Treasure Vault (Scryfall, verified 2026-09-26, §0z68):

        Artifact Land.  {T}: Add {C}.
        {X}{X}, {T}, Sacrifice this land: Create X Treasure tokens.

    THE POLICY, a pilot's and a knob: at the end of your turn, with the mana
    you did not use, crack it for the largest X the untapped sources pay --
    but only if that makes at least `vault_min_treasures` (4) Treasures
    AFTER the token doublers. Without a doubler it trades 2X mana and a land
    for X one-shot mana, which is a bad trade except to bank a big next
    turn; with Primal Vigor it breaks even and fixes colours; with Parallel
    Lives as well it is profit. The Vault's own {C} is not available: the
    {T} is part of the cost. Treasures do not pay for it -- turning Treasures
    into Treasures is nothing.

    Held out of the main phase's payments by `vault_held` (§0z77) -- before
    that, `can_pay` spent it early as a colourless land (least flexible
    first), so on most turns it was only a land.
    """
    vault = next((p for p in g.board if p.card.name == "Treasure Vault"
                  and not p.tapped), None)
    if vault is None:
        return
    vault.tapped = True                 # the {T} in the cost
    units = available_mana(g)
    x = len(units) // 2
    if x <= 0 or x * token_doublings(g) < g.cfg.get("vault_min_treasures", 4):
        vault.tapped = False
        return
    pay = can_pay({"gen": 2 * x}, units)
    if pay is None:
        vault.tapped = False
        return
    spend(g, pay, units)
    g.board.remove(vault)
    g.graveyard.append(vault.card)
    g.artifact_died(vault.card)
    g.make_treasures(x)
    g.m["vault_activations"] += 1


def pay_from(g, units, cost) -> bool:
    """Pay `cost` out of an activation-step pool and remove what was used, so
    the next ability in the same pass cannot spend it again (§0z70).

    THE ONE RULE for rendmaw's sacrifice outlets, which used to take `units`
    being non-empty as their mana. `spend` taps the owners `can_pay` chose --
    lands, and a Treasure sacrificed by its `TreasureMana` -- and the pop
    keeps the pool honest. `sac_outlets_pay=False` restores the free version
    every table before §0z70 was measured with.
    """
    if not g.cfg.get("sac_outlets_pay", True):
        return bool(units)
    pay = can_pay(cost, units)
    if pay is None:
        return False
    spend(g, pay, units)
    for i in sorted(pay, reverse=True):
        units.pop(i)
    return True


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


def tap_treasures(units, pay) -> None:
    """Spend the Treasures among `pay` in a pool that is about to be POPPED
    rather than passed to `spend` -- Skullclamp's loop, which taps its land
    through `spend`'s count fallback and would otherwise leave a Treasure it
    had used on the pile."""
    owners = getattr(units, "owners", None) or []
    for i in pay:
        if i < len(owners) and isinstance(owners[i], TreasureMana):
            owners[i].tapped = True


# ----------------------------------------------------------------------------
# Land rules (§0z115): how a land enters, what it costs, what it is
# ----------------------------------------------------------------------------
#
# Read from `LAND_RULES` and `LAND_TYPES`, which `tools/tag_flying.py`
# generates from each land's Scryfall text -- the subtype rule (§0z4) pointed
# at land text. Every engine that plays a land through `play_land` (rendmaw,
# lorehold, karlov, tivit, shilgengar) gets these; azusa plays its own and
# trostani has its own copy, which `tests/test_land_rules.py` checks agrees.
# Each rule has a switch that restores the pre-§0z115 behaviour:
#   land_etb_rules   the enters-tapped conditions and the shocklands' 2 life
#   land_fetch       a fetchland searches (and pays its life) when played
#   karoo_bounce     a karoo returns a land to hand
#   land_only_if     Tainted Field's Swamp, Temple of the False God's five
#   painland_life    (above) the painlands' and horizon lands' life

BASIC_NAMES = frozenset({"Plains", "Island", "Swamp", "Mountain", "Forest",
                         "Wastes"})


def land_types(card) -> tuple:
    """A land's basic land types -- Plains, Island, Swamp, Mountain, Forest
    -- from its type line. A basic is its own; a shock or a battle land has
    two; a Command Tower has none."""
    return LAND_TYPES.get(card.name, ())


# DRYAD OF THE ILYSIAN GROVE: "Lands you control are every basic land type in
# addition to their other types." 305.7: "If a land gains one or more land
# types in addition to its own, it keeps its land types and rules text, and it
# gains the new land types and mana abilities" -- each basic type's intrinsic
# "{T}: Add [mana symbol]" (305.6). ONE rule for every engine that plays lands
# through this module (§0z321): the pool read it as rendmaw's colours (B, G,
# C, hard-coded in `available_mana`) and never as land types, and the Saga
# engine had to replace the units itself (§0z319). `dryad_basic_types` False
# restores the old reading. BLIND TO a land you control that is not on the
# battlefield (none is) and to azusa's and trostani's own land code, which
# play no Dryad.
DRYAD = "Dryad of the Ilysian Grove"
BASIC_TYPES = ("Plains", "Island", "Swamp", "Mountain", "Forest")
BASIC_COLOURS = frozenset("WUBRG")


def dryad_on(g) -> bool:
    return g.has(DRYAD) and g.cfg.get("dryad_basic_types", True)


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
    a Swamp it makes {C} only (`land_only_if`)."""
    rule = LAND_RULES.get(card.name, {}).get("only_if")
    if (rule and rule[0] == "control" and g.cfg.get("land_only_if", True)
            and not controls_type(g, rule[1])):
        return frozenset({"C"})
    return card.produces


def fetch_waits(g, card) -> bool:
    """A fetchland on the battlefield is one that found nothing to fetch
    (they are cracked as they are played): it makes no mana."""
    return ("fetch" in LAND_RULES.get(card.name, {})
            and g.cfg.get("land_fetch", True))


def land_enters_tapped(g, card, preview: bool = False) -> bool:
    """Does `card` enter tapped, by its own text, given the board NOW (the
    land itself not yet on it)? `preview` asks without paying: a shockland
    is assumed paid when the life can be spared. With `land_etb_rules` off
    -- or no rule -- the module's static `tapped` field answers, which is
    every engine's behaviour before §0z115.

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
    if rule is None or not g.cfg.get("land_etb_rules", True):
        return bool(card.tapped)
    kind = rule[0]
    lands = [p for p in g.board if p.card.is_land]
    if kind == "tapped":
        return True
    if kind == "shock":
        if not g.cfg.get("charge_life_costs", True):
            return False
        if g.your_life - 2 < g.cfg.get("shock_life_floor", 15):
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
            g.your_life -= 2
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
    comes back as that face.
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
    return _replace(card, produces=frozenset({col}))


def enter_land(g, card, tapped=None) -> "Permanent":
    """Put a land onto the battlefield by its own entry rule (or `tapped`,
    when the effect that puts it there says so). The caller runs its
    engine's hooks, then `after_land_enters`."""
    card = modal_land_face(g, card)
    t = land_enters_tapped(g, card) if tapped is None else tapped
    perm = Permanent(card=card, tapped=t, sick=True,
                     base_p=card.power, base_t=card.toughness)
    g.board.append(perm)
    if t and not card.tapped:
        g.m["lands_entered_tapped_by_rule"] += 1
    # §0z215: an engine that reads landfall per land sets `land_entry_log`
    # (shilgengar); every other engine has no such attribute and nothing
    # here changes for it. A fetch is two entries, the fetch and its basic.
    log = getattr(g, "land_entry_log", None)
    if log is not None:
        log.append(perm)
    return perm


def after_land_enters(g, perm) -> None:
    """A land's own enter trigger and the pilot's immediate crack (§0z115):
    a karoo returns a land to hand; a fetchland searches."""
    rule = LAND_RULES.get(perm.card.name, {})
    if rule.get("karoo") and g.cfg.get("karoo_bounce", True):
        karoo_bounce(g, perm)
    if "fetch" in rule and g.cfg.get("land_fetch", True) and perm in g.board:
        crack_land_fetch(g, perm, rule["fetch"])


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
    last life point is never paid for a land (trostani's guard)."""
    life, types, mode = rule
    if types:
        pool = [c for c in g.library if c.is_land
                and set(land_types(c)) & set(types)]
    else:
        pool = [c for c in g.library if c.is_land and c.name in BASIC_NAMES]
    charge = g.cfg.get("charge_life_costs", True) and life
    if not pool or (charge and g.your_life <= life):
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
    if charge:
        g.your_life -= life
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
    (`vault_deathtouch=False` is the old rule, where they killed only by
    power -- §0z206's floor 1).
    `vault_paid=False` restores karlov's free lifelink."""
    if not g.cfg.get("vault_paid", True):
        if any(p.card.name == "Vault of the Archangel" for p in g.board):
            g.vault_turn = g.turn
            return True
        return False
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
    return getattr(g, "vault_turn", None) == g.turn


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
    # one from the first turn: wrong both ways. `land_only_if` restores that.
    rule = LAND_RULES.get(name, {}).get("only_if")
    if rule and rule[0] == "lands" and g.cfg.get("land_only_if", True):
        n = sum(1 for q in g.board if q.card.is_land)
        return 2 if n >= rule[1] else 0
    if name == "Gaea's Cradle":
        return sum(1 for q in g.board if is_battlefield_creature(g, q))
    return None


def available_mana(g: Game) -> list[frozenset]:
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
    # colour (`land_types_now`, §0z321); off, rendmaw's old B/G/C.
    all_lands_any = g.has(DRYAD)
    dryad_rule = all_lands_any and g.cfg.get("dryad_basic_types", True)
    any_color = frozenset({"B", "G", "C"})
    demand = hand_colour_demand(g)
    wants: dict = {}            # per colour set: twenty Forests ask once

    def add(src, n, owner):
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

    for p in g.board:
        if p.tapped:
            continue
        c = p.card
        if c.is_land:
            if fetch_waits(g, c):
                continue              # a fetch is a search, not a mana source
            if dryad_rule:
                src = land_colours(g, c) | BASIC_COLOURS
            else:
                src = any_color if all_lands_any else land_colours(g, c)
            amt = named_land_mana(g, p)
            if amt is None:
                amt = 2 if "bounce" in c.tags else 1
            add(src, amt, p)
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
            add(colors, amt, p)
        elif c.name == "Everywhere token":
            add(any_color, 1, p)

    # Enduring Vitality: creatures tap for mana of any colour
    if g.has("Enduring Vitality"):
        for p in g.board:
            if (is_battlefield_creature(g, p) and not p.tapped and not p.sick
                    and not p.card.mana_ability):
                add(any_color, 1, p)

    return ManaUnits(units, owners, weights,
                     legacy=g.cfg.get("mana_colour_legacy", False),
                     surplus=g.cfg.get("mana_surplus", True))


def cost_after_reduction(g: Game, card: Card) -> dict:
    cost = dict(card.cost)
    if is_artifact(g, card) and g.has("Foundry Inspector"):
        cost["gen"] = max(0, cost.get("gen", 0) - 1)
    if card.name == "The Great Henge":
        best = max([g.power_of(p) for p in g.board
                    if is_battlefield_creature(g, p)] or [0])
        cost["gen"] = max(0, cost.get("gen", 0) - best)
    return cost


def play_land(g: Game):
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
        return frozenset(c.land_face[0]), c.land_face[1]

    def score(c: Card):
        prod, tapped = face(c)
        return (len(prod - have), not tapped, len(prod), c.multitype)

    best = max(lands, key=score)
    remove_card(g.hand, best)
    prod, tapped = face(best)
    if not best.is_land:                      # played as its land face
        best = Card(name=best.name + " (land)", types=frozenset({"Land"}),
                    is_land=True, produces=prod, tapped=tapped)
        perm = Permanent(card=best, tapped=tapped, sick=True,
                         base_p=best.power, base_t=best.toughness)
        g.board.append(perm)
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
    if not any(c.is_land or c.land_face for c in g.hand):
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


def altar_fodder(g: Game, units=None) -> list:
    """Creatures Ashnod's Altar is allowed to eat, in board order.

    ONE DEFINITION, TWO CALLERS, and that is deliberate. The Altar is now used
    for two different purposes -- manufacturing DEATHS for Blood Artist and
    The Meathook Massacre in `activations`, and manufacturing MANA in
    `main_phase` (§0z20) -- and "which creatures are expendable" is the same
    question in both. Written twice it would be answered two different ways
    within a month; §0u has six instances of exactly that on record.

    `altar_keep` (6) is the existing conservatism, unchanged: only genuine
    excess is fodder, because a token is a blocker and a Rendmaw trigger.

    NEVER EATS A SOURCE THE CURRENT PAYMENT IS COUNTING ON. When `units` is
    supplied, any creature that owns a unit in the pool is excluded -- with
    Enduring Vitality on the battlefield EVERY untapped creature taps for
    mana, so sacrificing one to pay for a spell could remove more mana than
    the Altar adds. Tapped creatures own no unit and stay eligible.
    """
    keep = g.cfg.get("altar_keep", 6)
    spare = [p for p in g.board if p.is_token and p.card.is_creature]
    if units is not None:
        busy = {id(o) for o in getattr(units, "owners", []) if o is not None}
        spare = [p for p in spare if id(p) not in busy]
    return spare[:max(0, len(spare) - keep)]


def _death_drains(g, k: int, o, lowest) -> float:
    """What `k` deaths of your creatures cost opponent `o`, by
    `on_creature_death`'s reading of the drains on the board now: 1 each
    from The Meathook Massacre and Cauldron of Essence, and 1 from Blood
    Artist at the opponent closest to dying (`lowest`), through
    `life_loss`."""
    each = sum(1 for p in g.board if p.card.name in
               ("The Meathook Massacre", "Cauldron of Essence"))
    single = sum(1 for p in g.board if p.card.name == "Blood Artist")
    return OPP.life_loss(o, k * (each + (single if o is lowest else 0)))


def death_step_lethal(g, pool) -> list:
    """The fewest of `pool` whose deaths finish an opponent by the drains
    alone (`_death_drains`), or [] when no number of them does."""
    alive = OPP.living(g)
    if not alive or not pool:
        return []
    lowest = min(alive, key=lambda o: o.life)
    for k in range(1, len(pool) + 1):
        if any(_death_drains(g, k, o, lowest) >= o.life for o in alive):
            return pool[:k]
    return []


def death_step_tokens(g) -> list:
    """Your creature tokens in the order the death step eats them: tapped
    first (a tapped token does not block on the pod's turns, §0z184), then
    the smallest. Its own function so a test can mutate the order."""
    return sorted((p for p in g.board if p.is_token and p.card.is_creature),
                  key=lambda p: (not p.tapped, g.power_of(p)))


def altar_death_victims(g) -> list:
    """THE DEATH STEP'S TOKENS (queue item 51, §0z233): which creatures
    `activations` sacrifices to Ashnod's Altar (or Woe Strider) for Blood
    Artist's and The Meathook Massacre's drains. `altar_death_step`:

      "two"     the old rule: two of `altar_fodder` a turn, whatever they
                are -- written when your creatures never blocked (§0z219)
                and measured to cost there.
      "none"    no death step; the Altar's mana step (§0z20) is unchanged.
      "lethal"  THE DEFAULT, ADOPTED BY THE OWNER 2026-11-20 (§0z233): only
                when the drains finish an opponent: the fewest
                creature tokens that do (`death_step_lethal`), from ALL your
                tokens, not only `altar_fodder`'s excess -- a player removed
                is a third of the pod's attacks gone.
      "safe"    "lethal" first; else as many as "two" would take (two,
                at most `altar_fodder`'s excess over `altar_keep`), but
                chosen tapped first (a tapped token does not block on
                the pod's turns, §0z184), each only while the pod's next
                round read without it (`predicted_chip`) leaves you above
                `hold_back_pad` (10) -- the hold-back's own test (§0z186).

    MEASURED (§0z233, N=60,000 on fresh seeds): "lethal" beats "two" by
    +0.0003 / +0.0006 (T10/T20) and beats "none" and "safe" -- the old
    rule's non-lethal sacrifices cost a blocker each, its lethal ones pay,
    and the hold-back's guard does not make a non-lethal one worth it.

    Every count the prediction writes is put back, and the board is restored,
    so asking changes nothing."""
    mode = g.cfg.get("altar_death_step", "lethal")
    if mode == "two":
        return altar_fodder(g)[:2]
    if mode == "none":
        return []
    tokens = death_step_tokens(g)
    lethal = death_step_lethal(g, tokens)
    if lethal or mode == "lethal":
        return lethal
    if mode != "safe":
        raise ValueError(f"altar_death_step={mode!r}")
    pad = g.cfg.get("hold_back_pad", 10.0)
    chosen = []
    for p in tokens[:min(2, len(altar_fodder(g)))]:
        snap, board = dict(g.m), g.board
        g.board = Board(q for q in board
                        if q is not p and not any(q is c for c in chosen))
        try:
            ok = g.your_life - OPP.predicted_chip(g) > pad
        finally:
            g.board = board
            g.m.clear()
            g.m.update(snap)
        if not ok:
            break
        chosen.append(p)
    return chosen


def altar_enable(g: Game, units, precombat: bool):
    """Ashnod's Altar: "Sacrifice a creature: Add {C}{C}." §3, closed §0z20.

    THE MANA USED TO ARRIVE AFTER THE MAIN PHASE AND SO COULD NOT BE SPENT.
    The Altar was activated in `activations()`, which runs after every casting
    decision has been taken, so the engine modelled the COST of sacrificing
    and none of the benefit -- and the card ablated slightly negative, which
    KNOWN_ISSUES §3 correctly refused to read as a finding about the card.

    THE POLICY IS "ONLY WHEN IT BUYS SOMETHING", which is both the right
    piloting decision and the conservative one: this is called only when
    NOTHING in hand is otherwise castable, and it sacrifices the FEWEST
    bodies that make the highest-priority stranded card castable. It will not
    eat a token speculatively, and it will not eat one to cast something it
    could already afford.

    Returns (card, pay_indices, alt_tag) with `units` EXTENDED IN PLACE, or
    None. Extending in place matters: `spend` is handed the same object, and
    the appended units are ownerless, which is exactly right -- nothing on the
    battlefield taps for them, the sacrifice already paid for them.
    """
    if not g.cfg.get("altar_mana", True) or not g.has("Ashnod's Altar"):
        return None
    fodder = altar_fodder(g, units)
    if not fodder:
        return None

    best = None
    for c in g.hand:
        if c.is_land:
            continue
        if precombat and "pump" not in c.tags:
            continue
        if "wipe" in c.tags and not OPP.should_cast_own_wipe(g, c):
            continue
        cost = cost_after_reduction(g, c)
        for k in range(1, len(fodder) + 1):
            if can_pay(cost, units + [frozenset({"C"})] * (2 * k)) is None:
                continue
            # Highest priority wins; among equals, the FEWEST sacrifices.
            key = (c.priority, -k)
            if best is None or key > best[0]:
                best = (key, c, k)
            break

    if best is None:
        return None
    _, card, k = best
    for perm in fodder[:k]:
        g.board.remove(perm)
        g.on_creature_death(1, perm)
        g.m["altar_sacrifices"] += 1
    for _ in range(2 * k):
        units.append(frozenset({"C"}))
    g.m["altar_mana_made"] += 2 * k

    # RE-DERIVED AGAINST THE REAL POOL, because the sacrifices just changed
    # the board and `cost_after_reduction` can read it. If it somehow no
    # longer pays, the mana stays in the pool for the next iteration rather
    # than being spent on a payment that was never proved.
    pay = can_pay(cost_after_reduction(g, card), units)
    if pay is None:
        g.m["altar_wasted"] += 1
        return None
    return (card, pay, None)


# Proft, Sinister Mastermind's Threshold count. A NAMED CONSTANT rather than
# a literal in the gate, so a mutation check can turn the rule off and prove
# the gate is what stops the card -- a check that cannot fail is worse than
# none, and the first version of that mutation set a flag nothing read.
PROFT_THRESHOLD = 7


def pool_after(units, pay_idx) -> "ManaUnits":
    """The pool a LATER cast this turn would see, once `pay_idx` is spent.

    `spend` taps each paid unit's OWNER, so every other unit that permanent
    offered goes with it -- a Sol Ring paying one of its two is tapped for
    both, as far as the next `available_mana` is concerned. An ownerless unit
    (a Treasure, Castle Garenbrig's pool, anything a caller appended) goes
    alone. That is the whole of the prediction; it is a read, and it taps
    nothing.
    """
    paid = set(pay_idx)
    owners = getattr(units, "owners", None)
    if owners is None or len(owners) != len(units):
        owners = [None] * len(units)
    gone = {id(owners[i]) for i in paid
            if i < len(owners) and owners[i] is not None}
    keep = [i for i in range(len(units)) if i not in paid
            and (owners[i] is None or id(owners[i]) not in gone)]
    weights = getattr(units, "weights", None) or [ManaUnits.FOREIGN] * len(units)
    return ManaUnits([units[i] for i in keep], [owners[i] for i in keep],
                     [weights[i] for i in keep],
                     getattr(units, "legacy", False),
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


def main_phase(g: Game, precombat: bool = False):
    """Greedy: repeatedly cast the highest-priority affordable spell.

    In the precombat main we only deploy effects that raise *this turn's*
    damage (anthems, pump, P/T setters). Everything else waits for the
    postcombat main so it does not tap creatures out of the attack. Rendmaw
    Birds enter tapped and summoning sick, so there is almost never a reason
    to deploy a body before combat.
    """
    while True:
        units = rendmaw_mana(g)
        # commander first once affordable
        if not g.commander_cast and not precombat:
            ccost = dict(g.commander.cost)
            ccost["gen"] = ccost.get("gen", 0) + g.commander_tax
            pay = can_pay(ccost, units)
            if pay is not None:
                spend(g, pay, units)
                idx = g.spells_this_turn
                g.spells_this_turn += 1
                if OPP.countered(g, g.commander, idx):
                    g.m["countered"] += 1
                    g.commander_tax += 2
                    continue
                perm = Permanent(card=g.commander, sick=True)
                g.board.append(perm)
                davvol_trigger(g, perm)                      # §0z74
                g.commander_cast = True
                g.m["spells_cast"] += 1
                # ROAMING THRONE doubles this trigger as it does the play
                # trigger (§0z153, `throne_etb`): "a triggered ability of
                # another creature you control of the chosen type".
                n = 1 + (sum(1 for p in g.board
                             if p.card.name == "Roaming Throne")
                         if g.cfg.get("throne_etb", True) else 0)
                g.make_tokens(n, 2, 2, "Bird", tapped=True)   # ETB
                g.give_opponents_birds(n)                     # each player
                continue

        options = []
        mode_cost = {}          # what each option pays, for the lookahead
        xs = {}                 # item 45: the X each option pays
        for c in g.hand:
            if c.is_land:
                continue
            if precombat and "pump" not in c.tags:
                continue
            # do not wrath your own winning board
            if "wipe" in c.tags and not OPP.should_cast_own_wipe(g, c):
                continue
            if OPP.hold_answer(g, c):      # item 24, change 2
                continue
            # PROFT, SINISTER MASTERMIND (Reality Fracture, preview text
            # 2026-09-21): "Threshold -- You can't cast this spell unless there
            # are seven or more cards in your graveyard."
            #
            # A CASTABILITY RESTRICTION, NOT A COST. Rule 601.3 is why this is
            # a `continue` in the option filter rather than an adjustment in
            # `cost_after_reduction`: you may not begin to cast the spell at
            # all, so it is never an option and can never be the greedy
            # policy's pick. Modelled as a gate on `len(g.graveyard)`, which is
            # exactly what the card counts.
            #
            # Attached BY NAME, like Heliod and Traveling Chocobo before it
            # (§0z25), and deliberately NOT as a new name SET: one name in one
            # `if` is not the hand-maintained list §0q warns about.
            if (c.name == "Proft, Sinister Mastermind"
                    and len(g.graveyard) < PROFT_THRESHOLD):
                g.m["proft_gated"] += 1
                continue
            # VILLAGE RITES is cast only by `village_rites`, which pays its
            # additional cost (a creature) and draws its two cards. Cast from
            # here it resolved as a blank: an instant with no script. That was
            # always possible -- on a turn with no token when `activations`
            # ran -- and §0z73's end-step timing made it the usual case, which
            # the counter caught at exactly zero casts. Gated on the paid path
            # so the free one stays bit-identical to every table before §0z70.
            if not main_phase_may_cast(g, c):
                continue
            if (c.name == "The Meathook Massacre"
                    and g.cfg.get("meathook_x", True)):            # §0z248, ON
                # ITEM 45: its X chosen, and its ETB modelled on both sides
                # (`meathook_etb`). From X = 0, not the old fixed 2: the
                # rule may want less (`meathook_x_ok`).
                base = cost_after_reduction(g, c)
                x = largest_x(c, base, units, ok=lambda x: meathook_x_ok(g, x),
                              floor=0)
                if x is not None:
                    options.append((c, None, None))
                    mode_cost[id(c)] = x_cost(c, base, x)
                    xs[id(c)] = x
                continue
            # ALTERNATIVE COSTS, through the shared chooser (§1b / §0z20).
            # A card is not one cost: Impending deploys Overlord of the
            # Hauntwoods for {1}{G}{G} instead of {3}{G}{G}, at the price of
            # it being a noncreature enchantment for four turns.
            # Only the card cast is priced (§0z149): the option carries None
            # and `pay_of` builds the payment of the one picked.
            mode = choose_mode_cost(c, cost_after_reduction(g, c), units)
            if mode is not None:
                _cost, tag = mode
                options.append((c, None, tag))
                mode_cost[id(c)] = _cost
        if not precombat:
            wicker = wickerfolk_option(g, units)        # §0z125
            if wicker is not None:
                (c, pay, tag), _cost = wicker
                options.append((c, pay, tag))
                mode_cost[id(c)] = _cost
            woe = woe_strider_escape_option(g, units)   # §0z227
            if woe is not None:
                (c, pay, tag), _cost = woe
                options.append((c, pay, tag))
                mode_cost[id(c)] = _cost
        if not options:
            # Nothing is castable on lands and rocks alone. THIS is where the
            # Altar belongs -- see altar_enable and KNOWN_ISSUES §3.
            picked = altar_enable(g, units, precombat)
            if picked is None:
                break
            options.append(picked)

        def rank(item):                 # item 42 / §0z193: one cast rule
            return cast_rank(g, item[0])

        # An Altar-enabled pick has no mode cost to price, so the lookahead
        # sits that iteration out.
        pay_of = lazy_pay_of(mode_cost, units)
        if all(id(it[0]) in mode_cost for it in options):
            pick = lookahead_pick(
                g, options, units, rank,
                cost_of=lambda it: mode_cost[id(it[0])], pay_of=pay_of)
        else:
            pick = max(options, key=rank)
        card, alt_tag, pay = pick[0], pick[2], pay_of(pick)
        spend(g, pay, units)
        if id(card) in xs:
            g.m["x_spells_paid"] += 1       # item 45: paid, countered or not
        if alt_tag == "graveyard":
            wickerfolk_additional_costs(g, card)     # §0z125
        elif alt_tag == "escape":
            woe_strider_escape_costs(g, card)        # §0z227
        else:
            remove_card(g.hand, card)

        idx = g.spells_this_turn
        g.spells_this_turn += 1
        if not card.is_creature:
            g.noncreature_cast_this_turn = True     # H.E.R.B.I.E., §0z125
        biotransference_cast(g, card)        # a CAST trigger, §0z117
        if OPP.countered(g, card, idx):
            g.m["countered"] += 1
            g.graveyard.append(card)
            if card.name in g.cfg.get("watch", ()):
                g.m["test_card_answered"] += 1
                g.m["test_card_countered"] += 1
            # "Whenever you PLAY a card": casting it is playing it, so the
            # Bird comes whether or not the spell resolves (§0z151).
            if g.cfg.get("cast_triggers_countered", True):
                g.play_card_trigger(card)
            continue

        g.m["spells_cast"] += 1
        if card.name in g.cfg.get("watch", ()):
            g.m["cast_test_card"] = 1
            g.m["test_card_turn"] = min(g.m["test_card_turn"], g.turn)
        g.play_card_trigger(card)

        if "wipe" in card.tags:
            resolve_wipe_spell(g, card)
        if alt_tag == "impending":
            # enters as a noncreature enchantment; the body arrives later
            g.m["impending_casts"] += 1
        if card.script == "repast":
            # Revitalizing Repast: "put a +1/+1 counter on target creature. It
            # gains indestructible until end of turn." The counter is permanent
            # and is modelled; the indestructible half is not, because this
            # engine cannot hold an instant up for a removal spell it does not
            # see coming. Its number is therefore a floor.
            targets = [p for p in g.board if p.card.is_creature]
            if targets:
                max(targets, key=g.power_of).counters += plus_counters(g, 1)
        if card.script == "stampede":
            # +X/+X and trample until end of turn, X = greatest power you
            # control. The trample is `opponents.trample_of` reading
            # `stampede_bonus` (§0z92). In a deck that goes this wide it is a finisher, and the
            # engine was previously casting it for literally no effect.
            g.stampede_bonus += max([g.power_of(p) for p in g.board
                                     if is_battlefield_creature(g, p)] or [0])
        if "Creature" in card.types or "Artifact" in card.types or \
           "Enchantment" in card.types or "Planeswalker" in card.types:
            perm = Permanent(card=card, sick=True,
                             base_p=card.power, base_t=card.toughness)
            if alt_tag == "impending":
                perm.impending = g.turn + 4
            elif (card.name in STACK_ONLY_CREATURES
                  and g.cfg.get("battlefield_creature_types", True)):
                perm.impending = NEVER
            enter_loyalty(perm)          # Thomil (§0z74); no-op otherwise
            if alt_tag == "escape":
                # "This creature escapes with two +1/+1 counters on it."
                perm.counters += plus_counters(g, 2)
            g.board.append(perm)
            davvol_trigger(g, perm)      # §0z74
            run_etb(g, perm)
            if id(card) in xs:
                meathook_etb(g, card, xs[id(card)])
        else:
            g.graveyard.append(card)


def meathook_x_ok(g, x) -> bool:
    """THE MEATHOOK MASSACRE'S X (item 45, §0z248; the owner, 2026-11-22):
    the largest X the mana affords that kills NO non-token creature of yours
    -- the commander included -- since "each creature gets -X/-X" is your
    board too. A token of toughness X or less dies to it, and is counted as
    the drain it is (Meathook sees it die). THE JUDGEMENT, said out loud:
    every token is spent for X, and the mana past the pod's toughest body
    buys nothing but more of them."""
    return not any(is_battlefield_creature(g, p) and not p.is_token
                   and g.toughness_of(p) <= x for p in g.board)


def meathook_etb(g, card, x) -> None:
    """"When The Meathook Massacre enters, each creature gets -X/-X until
    end of turn." (Scryfall, 2026-11-22.) Item 45, §0z248, `meathook_x`.

    The pod's side the way Massacre Wurm's -2/-2 is (`minus_two_pod`):
    under `pod_bodies` every body of toughness X or less dies, each a death
    event (Meathook's "you gain 1", Blood Artist), and the creature route
    pieces X reaches go (`wipe_threat_pieces`, scope "minus_x"). Off
    `pod_bodies` the pod's side is nothing, as for the Wurm. Your side: each
    creature of toughness X or less dies in ONE event (`simultaneous`, CR
    603.10a) -- -X/-X is not destruction, so indestructible never saves
    (`destroy(..., destroys=False)`) -- and Meathook, on the battlefield,
    drains for each. The survivors' smaller toughness until end of turn is
    not modelled, as for the Wurm."""
    g.m["meathook_x_casts"] += 1
    g.m["meathook_x"] += x
    if x <= 0:
        return
    if OPP.pod_bodies_on(g):
        OPP.wipe_threat_pieces(g, card, scope="minus_x", x=x)
        for o in OPP.living(g):
            g.m["meathook_pod_killed"] += OPP.kill_pod_bodies(
                g, o, lambda b: b.toughness <= x)
    victims = [p for p in g.board if is_battlefield_creature(g, p)
               and g.toughness_of(p) <= x]
    with OPP.simultaneous(g):
        for p in victims:
            if OPP.destroy(g, p, destroys=False):
                g.m["meathook_own_killed"] += 1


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
    (`opponents.incidental_damage`, and under `pod_threats` a combat
    route's kill), painlands and Talismans (`charge_coloured_pain`), Ancient
    Tomb (`on_mana_tap`), shilgengar's Midnight Reaper. Life LOSS (Phyrexian
    Arena, Dark Prophecy) and life PAYMENTS (fetches, the horizon lands) are
    not damage and do not come here. `angel_of_suffering=False` is the old
    flier with no text."""
    if (n <= 0 or not g.cfg.get("angel_of_suffering", True)
            or not g.has("Angel of Suffering")):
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
    # of `spend`'s paths charge it. Behind `charge_life_costs`, the family
    # switch; the horizon lands also behind `painland_life`, their own.
    dmg = ALWAYS_PAIN.get(card.name) if card is not None else None
    if (dmg and g.cfg.get("charge_life_costs", True)
            and (card.name == "Ancient Tomb"
                 or g.cfg.get("painland_life", True))):
        if card.name == "Ancient Tomb":       # DAMAGE; the rest pay life
            dmg = damage_you(g, dmg)
        g.your_life -= dmg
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


def doll_stays_home(g, p: Permanent) -> bool:
    """`doll_policy` "nest" (the default): the Doll is a nest, not an
    attacker. Under "attack" it swings like any creature and grows only when
    something taps it for mana -- which, measured, was 0.03 counters a game,
    because mana creatures are tapped last. (§0z58)"""
    return (p.card.name == "Twitching Doll"
            and g.cfg.get("doll_policy", "nest") == "nest")


def shigeki_stays_home(g, p: Permanent) -> bool:
    """Shigeki's ability needs {T} at your end step, so it does not attack
    while `shigeki_text` is on -- a 1/3 into the pod is worth less than a
    land a turn. Its first smoke run fired the ability ZERO times, because
    the attack-with-everything policy had always tapped it first: §0z58's
    Twitching Doll, again (§0z85)."""
    return (p.card.name == "Shigeki, Jukai Visionary"
            and g.cfg.get("shigeki_text", True))


def twitching_doll_nest(g):
    """End of your turn: an untapped, non-sick Doll taps for mana nobody
    spends, for the counter. It untaps in your untap step, so this costs
    nothing but the mana it would not have made anyway. (§0z58)"""
    if g.cfg.get("doll_policy", "nest") != "nest":
        return
    for p in g.board:
        if p.card.name == "Twitching Doll" and not p.tapped and not p.sick:
            p.tapped = True
            on_mana_tap(g, p)


def twitching_doll_sacrifice(g):
    """TWITCHING DOLL: "{T}, Sacrifice this creature: Create a 2/2 green
    Spider creature token with reach for each counter on this creature.
    Activate only as a sorcery." (§0z58, verified against Scryfall 2026-09-25)

    THE POLICY, said out loud: at the start of your precombat main phase --
    sorcery speed, and before anything has tapped it for mana -- an untapped,
    non-sick Doll with at least `doll_sac_at` (3) nest counters is sacrificed.
    The Spiders go through `make_tokens`, so Primal Vigor and Parallel Lives
    double them and March of the World Ooze makes each a 6/6. The death is a
    death, routed the way `opponents.destroy` routes one: the aristocrats see
    it, the card reaches the graveyard, and artifact recursion is told.
    """
    at = g.cfg.get("doll_sac_at", 3)
    for p in [q for q in g.board if q.card.name == "Twitching Doll"]:
        if p.tapped or p.sick or p.nest < at or p not in g.board:
            continue
        n = p.nest
        g.board.remove(p)
        g.on_creature_death(1, p)
        g.graveyard.append(p.card)
        g.artifact_died(p.card)
        g.make_tokens(n, 2, 2, "Spider")
        g.m["doll_sacrifices"] += 1
        g.m["doll_spiders"] += n


def spend(g: Game, pay_idx: list[int], units: list[frozenset]):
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
    if g.cfg.get("mana_colour_legacy", False):
        owners = None           # the pre-2026-09-11 rule, for §0z8's harness
    if owners is not None and len(owners) == len(units):
        tapped = []
        for i in pay_idx:
            if i < len(owners) and owners[i] is not None:
                owners[i].tapped = True
                if not any(t is owners[i] for t in tapped):
                    tapped.append(owners[i])
        for p in tapped:           # once per PERMANENT, not per unit
            on_mana_tap(g, p)
        charge_coloured_pain(g, pay_idx, units)      # painlands (§0z115)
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

def run_etb(g: Game, perm: Permanent):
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
        foes = OPP.acting(g) or g.opponents
        n = int(max(1, min(o.creatures for o in foes)))
        g.make_tokens(n, 4, 4, "Horror")
        for o in foes[:1]:
            if OPP.pod_bodies_on(g):             # item 24: fights are deaths
                OPP.kill_pod_count(g, o, n)
            else:
                o.creatures = max(0.0, o.creatures - n)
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
    elif s == "draw1" and not (perm.card.name == "Solemn Simulacrum"
                               and g.cfg.get("solemn_text", True)):
        g.draw(1)
    elif s == "draw2":
        g.draw(2)
    if perm.card.name == "Gloomshrieker" and g.cfg.get("gloomshrieker_text", True):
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
    if perm.card.name == "Filigree Familiar" and g.cfg.get("familiar_text", True):
        # "When this creature enters, you gain 2 life. When this creature
        # dies, draw a card." (Scryfall, 2026-09-29; §0z85.) The draw is in
        # `Game.on_creature_death`. It was a 2/2 with nothing (§0z78's
        # "inert" list: a channel existed and nothing fired it).
        g.your_life += 2
        g.m["familiar_life"] += 2
    if perm.card.name == "Solemn Simulacrum" and g.cfg.get("solemn_text", True):
        # "When this creature enters, you may search your library for a basic
        # land card, put that card onto the battlefield tapped, then shuffle.
        # When this creature dies, you may draw a card." (Scryfall,
        # 2026-09-29.) It was SCRIPTED as `draw1` -- a draw on ENTERING, and
        # no land at all: neither clause as printed (§0z83, Twitching Doll's
        # §0z58 shape). The death draw is in `Game.on_creature_death`.
        # `solemn_text=False` restores the draw on entering.
        fetch_basics(g, 1)
    if g.has("The Great Henge") and is_battlefield_creature(g, perm) and not perm.is_token:
        g.draw(1)
        perm.counters += plus_counters(g, 1)


def steel_overseer(g) -> None:
    """STEEL OVERSEER: "{T}: Put a +1/+1 counter on each artifact creature
    you control." A TAP ability (§0z118): it needs an untapped Overseer that
    has been yours since your turn began, and an Overseer that activates does
    not attack. It ran free after combat, so it did both every turn. Now it
    activates BEFORE combat -- the counters swing this turn, and a 1/1 attack
    is worth less than a counter on every artifact creature -- and the tap is
    what keeps it home."""
    if not g.cfg.get("overseer_taps", True):
        return
    for o in [p for p in g.board if p.card.name == "Steel Overseer"]:
        if o.tapped or o.sick or o not in g.board:
            continue
        o.tapped = True
        g.m["overseer_activations"] += 1
        for p in g.board:
            if is_artifact(g, p.card) and p.card.is_creature:
                p.counters += plus_counters(g, 1)


def rendmaw_seat_upkeeps(g) -> bool:
    """Do rendmaw's "at the beginning of EACH upkeep" cards (Tendershoot
    Dryad, Ophiomancer) trigger AT each opponent's upkeep, inside the pod's
    seat round (§0z184 finding 4, §0z185; `rendmaw_seat_upkeeps`)? Only under
    the seat order; the old round has no opponent upkeeps to hang them on."""
    return (g.cfg.get("opponents", True) and g.cfg.get("pod_seat_turns", True)
            and g.cfg.get("rendmaw_seat_upkeeps", True))


def ophiomancer_snake(g) -> bool:
    """Ophiomancer: "At the beginning of each upkeep, if you control no
    Snakes, create a 1/1 black Snake creature token with deathtouch."
    "Snakes" is ANY Snake -- Sakura-Tribe Elder and Shigeki are Snakes by
    their type line (§0z153, `snake_types`). True when one was made."""
    if g.cfg.get("snake_types", True):
        snakes = any("Snake" in creature_types(g, x) for x in g.board
                     if is_battlefield_creature(g, x))
    else:
        snakes = any(x.is_token and x.card.name.startswith("Snake")
                     for x in g.board)
    if not snakes:
        g.make_tokens(1, 1, 1, "Snake")
    return not snakes


def tendershoot_saprolings(g, n) -> None:
    """Tendershoot Dryad's upkeep trigger, `n` times at once: `n` 1/1
    Saprolings. Ascend then gives Saprolings +2/+2 (city's blessing at ten
    permanents); it does NOT double the count, which is what an old
    `2 if >=10 else 1` was doing."""
    g.make_tokens(n, 1, 1, "Saproling")
    if len(g.board) >= 10:            # city's blessing
        for q in g.board:
            if q.is_token and q.card.name.startswith("Saproling"):
                q.counters = max(q.counters, 2)


def upkeep(g: Game):
    # Lord of the Pit (Thomil's -5, §0z74): mandatory, first.
    lord_of_the_pit_upkeep(g, lambda p: rendmaw_sacrifice(g, p))
    for p in list(g.board):
        s = p.card.script
        if s == "mycoloth":
            # "At the beginning of your upkeep, create a 1/1 green Saproling
            # creature token FOR EACH +1/+1 COUNTER on this creature." It
            # compounds only if it is fed again; a lone Mycoloth with zero
            # counters makes nothing, which is why the devour policy above is
            # the whole card rather than a detail.
            n = p.counters
            if n:
                g.make_tokens(n, 1, 1, "Saproling")
                g.m["mycoloth_saprolings"] += n
        elif s == "bitterblossom":
            # "At the beginning of your upkeep, create a 1/1 black Faerie
            # Rogue creature token with flying, AND YOU LOSE 1 LIFE."
            #
            # THE LIFE WAS FREE UNTIL 2026-09-10 (§0i, §0z7). Under pod v1 that
            # was defensible -- your life total was inert and 100% of losses
            # were an opponent's clock -- but pod v3 made life decide roughly a
            # third of them, and this card pays every upkeep from the turn it
            # lands, so it was the largest uncosted drawback in any list and
            # its +0.0205 (Rendmaw's #5 card) was a ceiling.
            #
            # Charged here rather than tracked as a counter, because
            # `opponents.incidental_damage` reads `your_life` at the end of
            # every turn and is where the loss check lives.
            g.make_tokens(1, 1, 1, "Faerie")
            if g.cfg.get("charge_life_costs", True):
                g.your_life -= 1
                g.m["life_lost_to_own_cards"] += 1
        elif s == "ophiomancer":
            ophiomancer_snake(g)
        elif s == "tendershoot":
            # "At the beginning of EACH upkeep, create a 1/1 Saproling." That
            # is one per player per round. Under the seat order each
            # opponent's is taken AT its upkeep (`Game.pod_upkeep`, §0z185);
            # the old round took the whole round's here, on your turn.
            if rendmaw_seat_upkeeps(g):
                n_upkeeps = 1
                g.m["tendershoot_own_upkeeps"] += 1      # §0z185's reach
            else:
                n_upkeeps = 1 + len(OPP.living(g))
            tendershoot_saprolings(g, n_upkeeps)
        elif s == "grist":
            g.make_tokens(1, 1, 1, "Insect")
            static_walker_plus(g, p, 3)          # A5, §0z221
    # Arasta: opponents cast instants/sorceries at some rate. Counterspells
    # are NOT in this roll: they are real events, and reach Arasta through
    # `Game.opponent_cast_on_your_turn` (§0z47). Under `rendmaw_pod_casts`
    # (item 56) the pod's own casts replace the roll (`pod_cast_heard`).
    if g.has("Arasta of the Endless Web"):
        if rendmaw_pod_casts_on(g):
            g.m["arasta_rolls_replaced"] += 1      # the identity's reach
        elif crn_random(g, "arasta") < g.cfg.get("opp_instant_rate", 0.8):
            arasta_spider(g)


def activations(g: Game):
    """Post-main engine activations that consume leftover mana."""
    units = rendmaw_mana(g)

    # Skullclamp: {1} equip a 1-toughness creature -> it dies -> draw 2.
    if g.has("Skullclamp"):
        if any(p.card.is_creature and g.toughness_of(p) == 1 for p in g.board):
            g.m["fodder_turns"] += 1
        for _ in range(g.cfg.get("clamp_cap", 4)):
            fodder = [p for p in g.board
                      if p.card.is_creature and g.toughness_of(p) == 1]
            if not fodder or not units:
                break
            pay = can_pay({"gen": 1}, units)
            if pay is None:
                break
            tap_treasures(units, pay)
            for i in sorted(pay, reverse=True):
                units.pop(i)
            g.m["clamp_activations"] += 1
            victim = min(fodder, key=lambda p: g.power_of(p))
            g.board.remove(victim)
            g.on_creature_death(1)
            g.draw(2)
            spend(g, [0], [frozenset({"C"})])

    # Idol of Oblivion: tap to draw if you made a token
    if g.has("Idol of Oblivion") and g.made_token_this_turn:
        g.draw(1)

    # Steel Overseer: +1/+1 counter on each artifact creature. The OLD rule
    # -- free, untapped, after combat -- lives here only for
    # `overseer_taps=False`; the activation is `steel_overseer` (§0z118).
    if g.has("Steel Overseer") and not g.cfg.get("overseer_taps", True):
        for p in g.board:
            if is_artifact(g, p.card) and p.card.is_creature:
                p.counters += plus_counters(g, 1)

    # Baba Lysaga: {T}, sac up to three permanents. Needs 3+ CARD TYPES among
    # them -- which is exactly what this deck is made of, so the check is
    # whether three distinct type-sets are available, not just three bodies.
    if g.has("Baba Lysaga, Night Witch"):
        fodder = [p for p in g.board
                  if not p.card.is_land and p.card is not g.commander
                  and p.card.name != "Baba Lysaga, Night Witch"]
        chosen, seen = [], set()
        for p in sorted(fodder, key=lambda p: (p.is_token is False,
                                               g.power_of(p))):
            new = card_types(g, p.card) - seen
            if new or len(chosen) < 3:
                chosen.append(p)
                seen |= card_types(g, p.card)
            if len(chosen) == 3:
                break
        if len(seen) >= 3 and len(chosen) == 3:
            for p in chosen:
                g.board.remove(p)
                if p.card.is_creature:
                    g.on_creature_death(1)
            g.deal_pod_damage(9.0)      # each of 3 opponents loses 3
            g.draw(3)
            g.m["baba_activations"] += 1

    # Cauldron of Essence: "{1}{B}{G}, {T}, Sacrifice a creature: return target
    # creature card from your graveyard to the battlefield. Sorcery speed."
    # A repeatable sac outlet *and* recursion, so it feeds its own drain half.
    # The graveyard here is stocked by opponents' removal and wipes (see
    # opponents.destroy), which is exactly when you want the ability.
    if g.has("Cauldron of Essence"):
        pool = [c for c in g.graveyard if c.is_creature]
        fodder = [p for p in g.board if p.card.is_creature
                  and p.card is not g.commander]
        if pool and fodder:
            pay = can_pay({"gen": 1, "B": 1, "G": 1}, units)
            if pay is not None:
                spend(g, pay, units)
                for i in sorted(pay, reverse=True):
                    units.pop(i)
                victim = min(fodder, key=lambda p: g.power_of(p))
                g.board.remove(victim)
                g.on_creature_death(1, victim)
                best = max(pool, key=lambda c: c.power)
                remove_card(g.graveyard, best)
                perm = Permanent(card=best, sick=True,
                                 base_p=best.power, base_t=best.toughness)
                g.board.append(perm)
                davvol_trigger(g, perm)                      # §0z74
                run_etb(g, perm)
                g.m["cauldron_reanimations"] += 1

    # Ashnod's Altar: sacrifice spare tokens for mana. Modelled conservatively
    # (only genuine excess) because the real value here is not the mana but the
    # deaths it manufactures for Blood Artist and The Meathook Massacre.
    # Only sacrifice when the deaths are actually worth something. The mana the
    # Altar produces arrives after the main phase in this engine and so cannot
    # be spent; modelling the cost without the benefit made it look like a bad
    # card, which was a bug in the model, not a finding about the card.
    if (g.has("Ashnod's Altar") or woe_strider_outlet(g)) and (
            g.has("Blood Artist") or g.has("The Meathook Massacre")):
        # `altar_fodder` is the shared definition of "which creatures are
        # expendable", also used by main_phase's mana step (§0z20). Called
        # with no `units` here because this path is post-main and taps
        # nothing: the selection is identical to what this block did inline.
        # WHICH tokens is `altar_death_victims` (item 51, §0z233): "lethal"
        # by default; "two" is the old rule exactly.
        woe_only = not g.has("Ashnod's Altar")
        for p in altar_death_victims(g):
            g.board.remove(p)
            g.on_creature_death(1)
            g.m["death_step_sacs"] += 1
            if woe_only:
                g.m["woe_strider_sacs"] += 1

    # Rendmaw's sacrifice outlets (§0z70/§0z73). With `sac_outlets_pay` on
    # they spend real mana, and WHEN is then a policy: "end" (the default)
    # runs them after the postcombat main phase on leftover mana, which is
    # when a pilot activates an instant-speed draw outlet; "main" runs them
    # here, before the main phase, where they compete with it for mana.
    # Free (`sac_outlets_pay=False`) they stay here, as every table before
    # §0z70 had them.
    early = outlets_early(g)
    if early:
        village_rites(g, units)

    # Deathreap Ritual: a card at EACH end step where a creature died. Four
    # end steps a round in a four-player game, and creatures die constantly.
    # Under `pod_bodies` it is read at the real end steps instead
    # (`deathreap_end_step`, §0z132); this is the old reading, kept as it
    # was so every table that measured it reproduces.
    if (g.has("Deathreap Ritual") and g.creature_died_this_turn
            and not OPP.pod_bodies_on(g)):
        g.draw(1 + sum(1 for i in range(3)
                       if crn_random(g, f"deathreap{i}")
                       < g.cfg.get("opp_death_rate", 0.55)))

    if early:
        chef_and_backwoods(g, units)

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
    if not g.cfg.get("cycling", True):
        return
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


def resolve_wipe_spell(g, card) -> None:
    """A `wipe`-tagged spell resolves in rendmaw's main phase. A PERMANENT
    one is an enters trigger (Massacre Wurm's -2/-2), and its source is on
    the battlefield when the trigger resolves -- so its own "whenever a
    creature an opponent controls dies" sees the deaths it causes. This
    engine resolves the sweep before the permanent joins `g.board`, so the
    source is named in `g.etb_source` for the length of the sweep, and
    `on_pod_creature_deaths` counts it (item 24, change 1; the deaths are
    events only under `pod_bodies`)."""
    g.etb_source = card if card.is_permanent else None
    try:
        OPP.resolve_own_wipe(g, spare_own="onesided" in card.tags, card=card)
    finally:
        g.etb_source = None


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
    POD'S clock, plateauing at `opp_land_plateau` (8) -- karlov's assumption,
    which Polluted Bonds reads too. The two copies disagreed: lorehold's
    plateau was 10, it took only Plains in a deck that runs Mountains, and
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


def tithe_treasures(g) -> int:
    """SMOTHERING TITHE, one rule for lorehold and shilgengar (§0z151,
    `tithe_shared`): "Whenever an opponent draws a card, that player may pay
    {2}. If the player doesn't, you create a Treasure token." Since item 52
    (§0z246, `tithe_from_pod`, with `pod_mana`): each opponent's draw step,
    unpaid from what it had left over, since your last upkeep. Off, the old
    rule: one Treasure per LIVING opponent per round, each declining to pay
    (shilgengar's reading); lorehold's older copy made a flat 2 whoever was
    alive. Returns how many to make; the caller adds them its own way."""
    if OPP.pod_tax_on(g, g.cfg.get("tithe_from_pod", True)):
        # §0z246: each opponent's draw, unpaid from what it had left over
        # (`opponents.settle_pod_taxes`), since your last upkeep.
        return OPP.take_owed(g, "tithe")
    if not g.has("Smothering Tithe"):
        return 0
    return len(OPP.living(g))


def monologue_treasures(g) -> int:
    """MONOLOGUE TAX, one rule for tivit and lorehold (§0z246): "Whenever an
    opponent casts their second spell each turn, you create a Treasure
    token." With `monologue_from_pod` (and `pod_mana`), the opponents who
    cast a second spell in a turn since your last upkeep
    (`opponents.pod_cast`); otherwise the flat `monologue_tax_rate` (2) a
    round. Returns how many to make; the caller makes them its own way."""
    if OPP.pod_tax_on(g, g.cfg.get("monologue_from_pod", True)):
        return OPP.take_owed(g, "monologue")
    if not g.has("Monologue Tax"):
        return 0
    return g.cfg.get("monologue_tax_rate", 2)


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
# What it does NOT know: the table (§4: the pod's permanents are a count, so
# a tutor for an answer is blind) and colours (a mono-colour list does not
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
    if g.has("Necropotence"):
        g.m["necro_discard_exiled"] += 1
        return
    g.graveyard.append(card)


# "UNTIL END OF TURN" ENDS IN THE CLEANUP STEP (CR 514.2; §0z184 finding 2,
# §0z187). The engines' whole-board and per-permanent pumps were reset at the
# start of your NEXT turn, so they lasted through the pod's round, where
# `power_of` -- and `board_threat`, the pod's removal aim -- read them. The
# names are a hand-kept set (§0q), so `tests/test_cleanup_and_static.py` case I
# checks each is an attribute some engine sets: a renamed pump leaves no stale
# entry. It is BLIND to a NEW until-end-of-turn pump that is not entered here;
# whoever implements one adds its name, and the azusa/rendmaw cases show how.
EOT_EFFECTS = (
    "stampede_bonus",       # rendmaw: Overwhelming Stampede
    "craterhoof_bonus",     # azusa: Craterhoof Behemoth
    "wildspeaker_bonus",    # azusa: Return of the Wildspeaker
    "eot_pt",               # azusa: Glacier Godmaw, Racetrack Bird
    "eot_haste",            # azusa: Glacier Godmaw
    "eot_vigilance",        # azusa: Glacier Godmaw (§0z186)
    "resplendent_pump",     # shilgengar: Resplendent Angel (§0z261)
)


def end_turn_effects(g) -> None:
    """CR 514.2: "all 'until end of turn' and 'this turn' effects end" -- in
    YOUR cleanup step, before the pod's turns. `eot_at_cleanup=False` is the
    old engine, which ended them at the start of your next turn. Counted when
    one was live (`eot_ended_at_cleanup`): a game that never has one at
    cleanup is played identically by the old engine."""
    if not g.cfg.get("eot_at_cleanup", True):                    # §0z187
        return
    for name in EOT_EFFECTS:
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
    again, and the loop asks again, `cleanup_repeat_max` times at most."""
    if not g.cfg.get("hand_size_rule", True):         # §0z171
        return 0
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
            remove_exact(g.hand, card)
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


def remove_card(cards: list, card) -> None:
    """`cards.remove(card)`, EXACTLY, reading less of the cards it passes
    (§0z146).

    `list.remove` takes the first element that IS `card` or EQUALS it, and a
    Card's dataclass `==` compares every field, `name` first, of every card
    ahead of the one removed -- so removing a land from the library read the
    name of every card above it, which is what makes an ablation unable to
    skip the game (§0z145). Two equal cards have the same `is_land` and the
    same `cost`, so testing those first rules out a card that is not equal
    without reading any field a blank differs on, and the element removed is
    the element `list.remove` removed: the first that is `card` or equals it.
    """
    land, cost = card.is_land, card.cost
    for i, c in enumerate(cards):
        if c is card or (c.is_land == land and c.cost == cost and c == card):
            del cards[i]
            return
    raise ValueError("remove_card(cards, card): card not in cards")


def remove_exact(cards: list, card) -> None:
    """Remove THIS object from `cards`, by identity -- for code that moves a
    card it CHOSE to another zone. `remove_card` is `list.remove`, which takes
    the FIRST EQUAL card: with two Forests in hand it took the other one, and
    the chosen Forest was then in the hand AND the graveyard (azusa, seed
    6244, the cleanup step's first run, §0z171). `remove_card` keeps
    `list.remove`'s choice because old games depend on it (§0z146)."""
    for i, c in enumerate(cards):
        if c is card:
            del cards[i]
            return
    raise ValueError("remove_exact(cards, card): card not in cards")


def tutor_take(g, pool, stream: str):
    """Search the library: take the wanted card of `pool` out of it and
    shuffle (its own CRN stream, §0z17). Returns the card for the caller to
    put where its text says -- hand, top, or battlefield -- or None, in
    which case the library is still shuffled (701.19: a search shuffles
    whether or not it finds)."""
    pick = want_best(g, pool)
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
    is the pod's clock, `opponents.clock_floor` -- `library_clock_mult` (1)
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
        if cap > 0 and g.your_life - 4 >= floor:
            cap -= 1
            g.your_life -= 4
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


def main_phase_may_cast(g, card) -> bool:
    """False for a card only its own outlet may cast (§0z73)."""
    return not (card.name == "Village Rites"
                and g.cfg.get("sac_outlets_pay", True))


def outlets_early(g) -> bool:
    """Do the sacrifice outlets run inside `activations` (before the
    postcombat main phase) this game? See `activations`. (§0z73)"""
    return (not g.cfg.get("sac_outlets_pay", True)
            or g.cfg.get("sac_outlets_timing", "end") == "main")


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
    Meathook see it. `elder_fetch=False` restores the vanilla 1/1 (§0z83)."""
    if not g.cfg.get("elder_fetch", True):
        return
    for p in [p for p in g.board if p.card.name == "Sakura-Tribe Elder"]:
        if not any(c.is_land and c.name in BASIC_LANDS for c in g.library):
            return
        g.board.remove(p)
        if not p.is_token:
            g.graveyard.append(p.card)
        g.on_creature_death(1, p)
        fetch_basics(g, 1)
        g.m["elder_sacrifices"] += 1


def burnished_hart(g) -> None:
    """Burnished Hart: "{3}, Sacrifice this creature: Search your library for
    up to two basic land cards, put them onto the battlefield tapped, then
    shuffle." (Scryfall, 2026-09-29; §0z85.) It was a 2/2 with a cast-order
    tag. POLICY: at your end step, on mana the turn left, while a basic is
    left to find -- the Elder's policy, and the Vault's mana (§0z68).
    `hart_fetch=False` restores the 2/2."""
    if not g.cfg.get("hart_fetch", True):
        return
    for p in [p for p in g.board if p.card.name == "Burnished Hart"]:
        if not any(c.is_land and c.name in BASIC_LANDS for c in g.library):
            return
        units = rendmaw_mana(g)
        if not pay_from(g, units, {"gen": 3}):
            return
        rendmaw_sacrifice(g, p)      # aristocrats, graveyard, recursion
        fetch_basics(g, 2)
        g.m["hart_sacrifices"] += 1


def shigeki(g) -> None:
    """Shigeki, Jukai Visionary: "{1}{G}, {T}, Return Shigeki to its owner's
    hand: Reveal the top four cards of your library. You may put a land card
    from among them onto the battlefield tapped. Put the rest into your
    graveyard." (Scryfall, 2026-09-29; §0z85.) A 1/3 with nothing until now.

    POLICY: at your end step, once it can tap, on the turn's leftover mana,
    while the library holds more than `shigeki_min_library` (15) cards --
    four cards a use is a decking clock (§0z42). The main phase recasts it
    from hand like any other card. NOT MODELLED: Channel, {X}{X}{G}{G},
    discard it to return X nonlegendary cards -- a floor.
    `shigeki_text=False` restores the 1/3."""
    if not g.cfg.get("shigeki_text", True):
        return
    for p in [p for p in g.board if p.card.name == "Shigeki, Jukai Visionary"]:
        if p.tapped or p.sick or id(p) in g.__dict__.get("whip_returned", ()):
            continue                 # a Whip creature would be exiled instead
        if len(g.library) <= g.cfg.get("shigeki_min_library", 15):
            return
        units = rendmaw_mana(g)
        if not pay_from(g, units, {"gen": 1, "G": 1}):
            return
        g.board.remove(p)
        if not p.is_token:
            g.hand.append(p.card)
        top = [g.library.pop() for _ in range(4)]
        land = next((c for c in top if c.is_land), None)
        for c in top:
            if c is land:
                g.board.append(Permanent(card=c, tapped=True, sick=True))
            else:
                g.graveyard.append(c)
        g.m["shigeki_digs"] += 1
        g.m["shigeki_lands"] += land is not None


def whip_of_erebos(g) -> None:
    """Whip of Erebos: "{2}{B}{B}, {T}: Return target creature card from your
    graveyard to the battlefield. It gains haste. Exile it at the beginning
    of the next end step. If it would leave the battlefield, exile it instead
    of putting it anywhere else. Activate only as a sorcery." (Scryfall,
    2026-09-29; §0z85.)

    POLICY: before combat, the highest-power creature card, so the haste
    swing is the payoff; its ETB fires too (a Grave Titan's Zombies stay).
    The mana comes out of the turn BEFORE the postcombat main phase, which is
    §0z73's cost and why the default is measured. `whip_reanimate=False`
    keeps the lifelink and drops this. The returned creature is exiled at
    your end step, and `Game.exiled_instead_of_dying` exiles it if it would
    die first -- no death trigger, no graveyard."""
    if not (g.cfg.get("whip_text", True) and g.cfg.get("whip_reanimate", True)):
        return
    whip = next((p for p in g.board if p.card.name == "Whip of Erebos"
                 and not p.tapped), None)
    pool = [c for c in g.graveyard if c.is_creature]
    if whip is None or not pool:
        return
    units = rendmaw_mana(g)
    if not pay_from(g, units, {"gen": 2, "B": 2}):
        return
    whip.tapped = True
    best = max(pool, key=lambda c: (c.power, c.priority))
    at = next(i for i, c in enumerate(g.graveyard) if c is best)
    g.graveyard.pop(at)
    perm = Permanent(card=best, sick=False, base_p=best.power,
                     base_t=best.toughness)
    g.board.append(perm)
    # The PERMANENT is kept, not just its id(): an id is reused once its
    # object is freed, and tivit's first saga code crashed on exactly that
    # (§0z83). Holding the object keeps its id reserved.
    g.__dict__.setdefault("whip_returned", {})[id(perm)] = perm
    run_etb(g, perm)
    g.m["whip_returns"] += 1


def whip_end_step(g) -> None:
    """"Exile it at the beginning of the next end step." (§0z85)"""
    ids = g.__dict__.get("whip_returned")
    if not ids:
        return
    for p in [p for p in g.board if id(p) in ids]:
        g.board.remove(p)
        g.m["whip_exiled"] += 1
    ids.clear()


def biotransference_cast(g, card) -> None:
    """Biotransference's second clause: "Whenever you cast an artifact
    spell, you lose 1 life and create a 2/2 black Necron Warrior artifact
    creature token." With its first clause every creature spell is an
    artifact spell, so this fires on nearly every cast. On the CAST, before
    the counterspell check. One per Biotransference."""
    if not biotransference_on(g) or not is_artifact(g, card):
        return
    for _ in range(g.count("Biotransference")):
        g.your_life -= 1
        g.m["life_lost_to_own_cards"] += 1
        g.make_tokens(1, 2, 2, "Necron")
        g.m["biotransference_necrons"] += 1


def high_market(g) -> None:
    """HIGH MARKET: "{T}: Add {C}. {T}, Sacrifice a creature: You gain 1
    life." (§0z115.) Rendmaw's free outlet, once a turn at the end step
    with the mana it would have made already unspent: a spare token, only
    while a death is worth something -- Ashnod's Altar's condition (Blood
    Artist, The Meathook Massacre)."""
    if not g.cfg.get("high_market", True):
        return
    market = next((p for p in g.board if p.card.name == "High Market"
                   and not p.tapped), None)
    if market is None or not (g.has("Blood Artist")
                              or g.has("The Meathook Massacre")):
        return
    chaff = [p for p in g.board if p.is_token and p.card.is_creature]
    if not chaff:
        return
    market.tapped = True
    g.board.remove(chaff[0])
    g.on_creature_death(1, chaff[0])
    g.your_life += 1
    g.m["high_market_sacs"] += 1


def end_step_outlets(g) -> None:
    """The sacrifice outlets on the mana the main phase left (§0z73)."""
    if outlets_early(g):
        return
    units = rendmaw_mana(g)
    village_rites(g, units)
    chef_and_backwoods(g, units)


def village_rites(g, units) -> None:
    # Village Rites {B} Instant: "As an additional cost to cast this spell,
    # sacrifice a creature. Draw two cards." (Scryfall, verified 2026-09-27.)
    # PAID since §0z70 -- it used to check that `units` was non-empty and
    # spend nothing, and it never reached the graveyard.
    if any(c.name == "Village Rites" for c in g.hand):
        chaff = [p for p in g.board if p.is_token and p.card.is_creature]
        if chaff and pay_from(g, units, {"B": 1}):
            rites = next(c for c in g.hand if c.name == "Village Rites")
            remove_card(g.hand, rites)
            g.board.remove(chaff[0])
            g.on_creature_death(1)
            g.graveyard.append(rites)
            g.draw(2)
            g.m["village_rites_cast"] += 1



def chef_and_backwoods(g, units) -> None:
    # Dockside Chef: "{1}{B}, Sacrifice an artifact or creature: Draw a card."
    # Once a turn off the cheapest token. PAID since §0z70: this used to take
    # `units` being non-empty as the mana, and spend none of it.
    #
    # EREBOS USED TO BE IN THIS CONDITION AND DOES NOT HAVE THIS ABILITY. Its
    # activated ability is "{1}{B}, Sacrifice another creature: TARGET CREATURE
    # GETS -2/-1 until end of turn" -- no card, and against an opponent board
    # that is a blocker count there is nothing to shrink, so that half is
    # model-blind. Its card draw is a TRIGGER, not an activation, and is handled
    # in `Game.on_creature_death`: it needs no sacrifice at all, which is a
    # different and much better card in a deck that loses a dozen tokens a game.
    # `erebos_death_draw=False` puts Erebos back in this condition, which is
    # what every table before 2026-09-06 was measured with.
    sackers = g.has("Dockside Chef") or (
        not g.cfg.get("erebos_death_draw", True)
        and g.has("Erebos, Bleak-Hearted"))
    if sackers:
        chaff = [p for p in g.board if p.is_token and not p.sick
                 and g.power_of(p) <= 2]
        if chaff and pay_from(g, units, {"gen": 1, "B": 1}):
            g.board.remove(chaff[0])
            g.on_creature_death(1)
            g.draw(1)
            g.m["chef_activations"] += 1

    # Grim Backwoods: "{T}: Add {C}. {2}{B}{G}, {T}, Sacrifice a creature:
    # Draw a card." The comment above claimed it for years ("the same shape")
    # and nothing implemented it (§0z70). Its own {C} cannot pay: the {T} is
    # part of the cost (`backwoods_pool`).
    backwoods = ([p for p in g.board if p.card.name == "Grim Backwoods"]
                 if g.cfg.get("sac_outlets_pay", True) else [])
    for land in backwoods:
        chaff = [p for p in g.board if p.is_token and not p.sick
                 and g.power_of(p) <= 2]
        if land.tapped or not chaff:
            continue
        pool = backwoods_pool(units, land)
        if pay_from(g, pool, {"gen": 2, "B": 1, "G": 1}):
            land.tapped = True
            g.board.remove(chaff[0])
            g.on_creature_death(1)
            g.draw(1)
            g.m["backwoods_activations"] += 1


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
    yours, attacking or blocking (§0z232). `swarmweaver_deathtouch=False` is
    the old rule."""
    return (g.cfg.get("swarmweaver_deathtouch", True)
            and swarmweaver_bonus(g, perm) > 0)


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


def herbie_surveil(g) -> None:
    """H.E.R.B.I.E., LOVABLE ROBOT: "At the beginning of combat on your
    turn, if you've cast a noncreature spell this turn, surveil 1." The
    surveil is lorehold's Dragon's Rage Channeler rule: bin a land off the
    top once `surveil_land_floor` (6) lands are out, else leave it. Rare
    here -- the precombat main casts only pump -- and counted, so the
    rarity is a number."""
    if not g.noncreature_cast_this_turn or not g.library:
        return
    for _ in range(g.count("H.E.R.B.I.E., Lovable Robot")):
        g.m["herbie_surveils"] += 1
        top = g.library[-1]
        n_lands = sum(1 for p in g.board if p.card.is_land)
        if top.is_land and n_lands >= g.cfg.get("surveil_land_floor", 6):
            g.graveyard.append(g.library.pop())
            g.m["herbie_binned"] += 1
        if not g.library:
            return


WICKERFOLK = "Wickerfolk Indomitable"


def wickerfolk_fodder(g):
    """The sacrifice Wickerfolk's graveyard cast pays: the smallest creature
    token, recomputed per cast (§0z19). A POLICY, said out loud: a Treasure
    (an artifact) or a nontoken body would also be legal, and the pilot
    never offers either -- a floor."""
    tokens = [p for p in g.board
              if p.is_token and is_battlefield_creature(g, p)]
    return min(tokens, key=g.power_of) if tokens else None


def wickerfolk_option(g, units):
    """WICKERFOLK INDOMITABLE: "You may cast this card from your graveyard by
    paying 2 life and sacrificing an artifact or creature in addition to
    paying its other costs." The cast from the graveyard as a main-phase
    option, ((card, pay, "graveyard"), cost), or None. Its mana cost is the
    card's own, reduced as any artifact spell is (Foundry Inspector). The
    life is paid above `wickerfolk_life_floor` (10, erebos_life_floor's
    judgement). `wickerfolk_gy=False` turns the clause off."""
    if not g.cfg.get("wickerfolk_gy", True):
        return None
    card = next((c for c in g.graveyard if c.name == WICKERFOLK), None)
    if card is None or wickerfolk_fodder(g) is None:
        return None
    if g.your_life - 2 < g.cfg.get("wickerfolk_life_floor", 10):
        return None
    mode = choose_mode(card, cost_after_reduction(g, card), units)
    if mode is None:
        return None
    cost, _tag, pay = mode
    return (card, pay, "graveyard"), cost


WOE_STRIDER = "Woe Strider"
WOE_ESCAPE_COST = {"gen": 3, "B": 2}       # Escape--{3}{B}{B}
WOE_ESCAPE_EXILE = 4                        # "Exile four other cards"


def woe_strider_outlet(g) -> bool:
    """WOE STRIDER: "Sacrifice another creature: Scry 1." (Scryfall
    2026-11-17.) A FREE outlet, so the deaths Ashnod's Altar manufactures for
    Blood Artist and The Meathook Massacre in `activations` need either card,
    under the Altar's own rule (`altar_death_victims`, §0z233): the outlet is
    what lets the death happen, and the Altar's mana is not what that step
    was for. The scry is not modelled (item 4), a floor. With the Altar out
    nothing changes.

    ON BY DEFAULT SINCE §0z233 (the owner, 2026-11-20). Under the death
    step's old rule ("two") it cost -0.0003 +-0.0003 at T20 (§0z227): the
    two tokens a turn it ate were blockers. Under "lethal", the rule adopted
    in §0z233, it sacrifices only when the drains finish an opponent, and
    on fresh seeds (N=60,000) it reads +0.0002 +-0.0001 / +0.0002 +-0.0002
    (T10/T20). `woe_strider_outlet=False` is the pilot who declines it."""
    return (g.cfg.get("woe_strider_outlet", True)
            and any(p.card.name == WOE_STRIDER for p in g.board))


def woe_escape_exiles(g, card) -> list:
    """The four other graveyard cards escape exiles: the ones the graveyard
    is least for -- noncreatures first (the cauldron and Priest return
    creatures), then the smallest creature; never Wickerfolk Indomitable,
    which casts itself from there. None if four cannot be found."""
    pool = [c for c in g.graveyard if c is not card and c.name != WICKERFOLK]
    if len(pool) < WOE_ESCAPE_EXILE:
        return None
    pool.sort(key=lambda c: (c.is_creature, c.power or 0))
    return pool[:WOE_ESCAPE_EXILE]


def woe_strider_escape_option(g, units):
    """WOE STRIDER's escape: "You may cast this card from your graveyard for
    its escape cost" -- {3}{B}{B} and four other cards exiled -- "This
    creature escapes with two +1/+1 counters on it." A main-phase option at
    the card's own rank, ((card, pay, "escape"), cost), or None, as
    `wickerfolk_option` is. Its Goat comes again through `run_etb`. Never
    while Proft, Sinister Mastermind in hand still needs its threshold (the
    exile would take the graveyard further from seven).
    `woe_strider_escape=False` is the old rule (§0z227)."""
    if not g.cfg.get("woe_strider_escape", True):
        return None
    card = next((c for c in g.graveyard if c.name == WOE_STRIDER), None)
    if card is None or woe_escape_exiles(g, card) is None:
        return None
    if woe_spares_proft(g):
        return None
    pay = can_pay(dict(WOE_ESCAPE_COST), units)
    if pay is None:
        return None
    return (card, pay, "escape"), dict(WOE_ESCAPE_COST)


def woe_spares_proft(g) -> bool:
    """True when escaping would take the graveyard below the seven Proft,
    Sinister Mastermind in hand needs (the escape removes five cards)."""
    return (any(c.name == "Proft, Sinister Mastermind" for c in g.hand)
            and len(g.graveyard) < PROFT_THRESHOLD + 1 + WOE_ESCAPE_EXILE)


def woe_strider_escape_costs(g, card) -> None:
    """The cast from the graveyard: the card leaves it, four others are
    exiled."""
    gone = woe_escape_exiles(g, card)
    remove_card(g.graveyard, card)
    for c in gone:                 # exiled: rendmaw keeps no exile zone
        remove_card(g.graveyard, c)
    g.m["woe_strider_escapes"] += 1


def wickerfolk_additional_costs(g, card) -> None:
    """The cast from the graveyard: the card leaves the graveyard, 2 life is
    paid (§0i: a life cost is charged) and a creature token is sacrificed --
    a death, so Blood Artist and the Meathook see it."""
    remove_card(g.graveyard, card)
    g.your_life -= 2
    g.m["wickerfolk_life_paid"] += 2
    victim = wickerfolk_fodder(g)
    g.board.remove(victim)
    g.on_creature_death(1, victim)
    g.m["wickerfolk_gy_casts"] += 1


def enters_attacking(g, attackers: list) -> None:
    """Tokens that enter TAPPED AND ATTACKING, appended to `attackers` so
    they are in this combat's damage and its split (§0z125). They were never
    declared, so they trigger no "whenever ... attacks" of their own.

    FIRE NAVY TREBUCHET: "Whenever you attack, create a 2/1 colorless
    Construct artifact creature token with flying named Ballistic Boulder
    that's tapped and attacking. Sacrifice that token at the beginning of the
    next end step." One per Trebuchet; the Trebuchet itself has defender and
    stays home. The sacrifice is `boulder_end_step`.

    DALEK SQUADRON, myriad: "for each opponent other than defending player,
    you may create a token copy that's tapped and attacking that player ...
    Exile the tokens at end of combat." One 3/3 menace copy per living
    opponent but one, for each Squadron that attacked. NOT MODELLED: 'that
    player' -- the copies join the attack `combat_damage` splits, so where
    they go is the pilot's plan, not one each (a slight ceiling, Furygale
    Flocking's caveat in §0z124). The exile is `myriad_exile`."""
    for _ in range(g.count("Fire Navy Trebuchet")):
        made = g.make_tokens(1, 2, 1, "Construct", tapped=True, flying=True,
                             artifact=True, name="Ballistic Boulder")
        attackers.extend(made)
        g.boulders.extend(made)
        g.m["boulders_made"] += len(made)
    others = len(OPP.living(g)) - 1
    if others <= 0:
        return
    for p in [a for a in attackers
              if a.card.name == "Dalek Squadron" and not a.is_token]:
        made = g.make_tokens(others, 3, 3, "Dalek", tapped=True, flying=False,
                             artifact=True, name="Dalek Squadron")
        attackers.extend(made)
        g.myriad_copies.extend(made)
        g.m["myriad_copies"] += len(made)


def myriad_exile(g) -> None:
    """Dalek Squadron's copies are EXILED at end of combat: no death, no
    graveyard, no trigger."""
    for p in g.myriad_copies:
        if any(q is p for q in g.board):
            g.board.remove(p)
    g.myriad_copies = []


def boulder_end_step(g) -> None:
    """"Sacrifice that token at the beginning of the next end step." A death,
    so Blood Artist, the Meathook and Erebos see it. A Boulder that already
    left -- an outlet ate it, a wipe -- is skipped (§0z19)."""
    for p in g.boulders:
        if any(q is p for q in g.board):
            g.board.remove(p)
            g.on_creature_death(1, p)
            g.m["boulders_sacrificed"] += 1
    g.boulders = []


def attack_triggers(g: Game, attackers: list[Permanent]):
    """"Whenever this ... ENTERS OR ATTACKS" — the half that was missing.

    Two cards in the Rendmaw list read "enters or attacks" and only the ETB
    was modelled, so both were understated by everything after the turn they
    landed. Found in the 2026-09-05 oracle re-verification.

    The tokens are created AFTER attackers are chosen and are not themselves
    attacking, which is correct: an attack trigger resolves in the declare
    attackers step, long after the game has locked in who is swinging.

    Gated on cfg["attack_triggers"] so the tables measured before 2026-09-05
    stay reproducible.
    """
    if not g.cfg.get("attack_triggers", True):
        return
    for p in attackers:
        n = p.card.script
        if n == "grave_titan":
            # "Whenever this creature enters or attacks, create two 2/2 black
            # Zombie creature tokens."
            g.make_tokens(2, 2, 2, "Zombie")
            g.m["attack_triggers"] += 1
        elif n == "overlord":
            # "Whenever this permanent enters or attacks, create a tapped
            # colorless land token named Everywhere that is every basic land
            # type." An Overlord deployed for its IMPENDING cost is not a
            # creature yet, so it cannot attack and cannot reach this — which
            # is_battlefield_creature already enforces in the attacker filter.
            make_everywhere(g)
            g.m["attack_triggers"] += 1


def make_everywhere(g: Game):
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
        tapped=g.cfg.get("everywhere_enters_tapped", True), sick=False,
        is_token=g.cfg.get("everywhere_is_token", True)))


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


def coat_bonus(g, perm) -> int:
    """COAT OF ARMS: "Each creature gets +1/+1 for each other creature on the
    battlefield that shares at least one creature type with it" (§0z153,
    `coat_types`). Every creature of yours that shares a type, attacking or
    not -- it counted attacking Birds only -- and the Birds Rendmaw gave the
    pod, which are Birds. THE POD'S OWN CREATURES SHARE NO TYPE (the owner,
    2026-10-22): they have none in this model."""
    mine = creature_types(g, perm)
    if not mine:
        return 0
    n = sum(1 for q in g.board if q is not perm
            and is_battlefield_creature(g, q)
            and mine & creature_types(g, q))
    if "Bird" in mine:
        n += sum(o.goaded_birds for o in OPP.living(g))
    return n


def combat(g: Game):
    OPP.held_answer_window(g, "combat")   # A6, §0z221: beginning of combat
    herbie_surveil(g)        # "at the beginning of combat on your turn", §0z125
    # DEFENDER (702.3b) is the generated `_evasion.DEFENDER` (§0z125). No card
    # in the committed list has it, so the filter is the identity there.
    attackers = [p for p in g.board
                 if is_battlefield_creature(g, p) and not p.tapped and not p.sick
                 and p.card.name not in DEFENDER
                 and not doll_stays_home(g, p) and not shigeki_stays_home(g, p)]
    attackers = OPP.hold_back(g, attackers)   # blockers for the pod, §0z186
    if not attackers:
        g.damage_by_turn.append(0.0)
        return
    if g.cfg.get("beast_quest", True):
        # "Whenever a creature you control attacks, you may put a quest
        # counter" -- the counters STAY (§0z153); the old rule wanted seven
        # attackers in one combat.
        for p in g.board:
            if p.card.name == "Beastmaster Ascension":
                p.quest = getattr(p, "quest", 0) + len(attackers)
        g.beast_active = any(getattr(p, "quest", 0) >= 7 for p in g.board
                             if p.card.name == "Beastmaster Ascension")
        # The reach of §0z188's static reading: before an Ascension's seventh
        # counter the flag and the counters agree, so a game that never gets
        # here plays identically with `beast_static` on or off.
        if g.beast_active:
            g.m["beast_armed_combats"] += 1
    else:
        g.beast_active = (g.has("Beastmaster Ascension")
                          and len(attackers) >= 7)

    attack_triggers(g, attackers)
    enters_attacking(g, attackers)          # Boulder, myriad: §0z125
    if g.has("The Swarmweaver"):
        g.m["swarmweaver_pumped"] += sum(swarmweaver_bonus(g, p)
                                         for p in attackers)

    dmg = sum(g.power_of(p) for p in attackers)

    # Coat of Arms: "+1/+1 for each other creature ON THE BATTLEFIELD that
    # shares a type" — the opponents' Rendmaw Birds count too, so each of your
    # Birds is pumped by (your other Birds + every Bird they were handed).
    # Note this is symmetric: their Birds get the same bonus, which
    # goaded_combat does not currently price in.
    if g.has("Coat of Arms") and g.cfg.get("coat_types", True):
        dmg += sum(coat_bonus(g, p) for p in attackers) * g.count("Coat of Arms")
    elif g.has("Coat of Arms"):
        birds = sum(1 for p in attackers if "Bird" in p.card.name)
        opp_birds = sum(o.goaded_birds for o in OPP.living(g))
        dmg += birds * max(0, birds - 1 + opp_birds)

    # Ohran Frostfang: draw on connect. Since §0z153 (`frostfang_connect`)
    # one card per attacker that DEALT combat damage to a player, read off
    # `combat_hits` below; it drew per attacker, capped at five, before blocks.
    frostfang_hits = (g.has("Ohran Frostfang")
                      and g.cfg.get("frostfang_connect", True))
    if g.has("Ohran Frostfang") and not frostfang_hits:
        g.draw(min(len(attackers), 5))

    # opponents block: chump the biggest attackers first. `scale` carries the
    # Coat of Arms term above into opponents.combat_damage, which applies it
    # per attacker so its assignment plan and its resolution agree.
    combat_scale = None
    if g.cfg.get("derived_blocking", True):
        combat_scale = dmg / max(1e-9, sum(g.power_of(p) for p in attackers))
    else:
        dmg *= (1.0 - g.cfg.get("block_rate", 0.30))

    # Lifelink: `OPP.combat_lifelink` after the damage below (§0z309), the
    # damage each attacker DEALT -- to a player or to a blocker alike.
    #
    # The life DEFENDS. This comment used to say "100% of losses are opponent
    # CLOCKS" and "a lifelinking body's defensive value here is nil" -- true
    # of the pod measured 2026-09-04, superseded by pod v3, under which the
    # pod's combat takes life and 12-36% of losses are by life (§0z192;
    # §0z197 D). A lifelink BLOCKER gains its damage too, under A2
    # (`opponents._your_lifelink`, §0z199). What still caps every life row
    # is §0z197 A3: a rolled kill that picks you ignores your life total.
    # Whip of Erebos: "Creatures you control have lifelink." (§0z85) --
    # `OPP.lifelink_of`, which `combat_lifelink` reads by default.

    for p in attackers:
        if OPP.taps_to_attack(g, p):       # vigilance, §0z186
            p.tapped = True
    # One attack at the whole pod; `dmg` comes back BOUNDED at what could have
    # mattered. When derived_blocking is off there is no blocking model to
    # divide, so the flat haircut above is passed through as a lump.
    if combat_scale is not None:
        if frostfang_hits:
            g.combat_hits = []
        dmg = OPP.combat_damage(g, attackers, scale=combat_scale)
        if frostfang_hits:
            g.draw(len(g.combat_hits) * g.count("Ohran Frostfang"))
            g.m["frostfang_draws"] += len(g.combat_hits)
            g.combat_hits = None
    else:
        # derived_blocking=False is the legacy flat-haircut pod. It models no
        # blockers per defender, so there is nothing for the split to plan
        # against; it keeps the single swing, bounded by damage_single.
        OPP.record_dealt(g, attackers)
        dmg = OPP.damage_single(g, dmg)
    OPP.combat_lifelink(g, attackers)       # §0z309
    myriad_exile(g)                         # "at end of combat", §0z125
    g.m["damage"] += dmg
    g.damage_by_turn.append(dmg)
    if g.result == "win" and g.m["turn_lethal"] == 99:
        g.m["turn_lethal"] = g.turn


def take_turn(g: Game):
    g.turn += 1
    g.spells_this_turn = 0
    g.made_token_this_turn = False
    g.beast_active = False
    g.stampede_bonus = 0
    g.creature_died_this_turn = False
    g.noncreature_cast_this_turn = False
    for p in g.board:
        p.tapped = False
        p.sick = False
    g.land_drops = 1 + (1 if g.has("Dryad of the Ilysian Grove") else 0)
    g.land_drops_used = 0

    # Diagnostic only: how many of Erebos's turns on the battlefield it is
    # actually a creature for. The whole point of the devotion clause is that
    # this is well below the number of turns it is out.
    for p in g.board:
        if p.card.name in DEVOTION_CONDITIONAL_CREATURES \
                and is_battlefield_creature(g, p):
            g.m["erebos_creature_turns"] += 1

    upkeep(g)
    empty_mana_pool(g)              # Davvol's {B} does not survive a step
    if g.turn > 1 or g.cfg.get("on_the_draw", True):
        g.draw(1)

    play_land(g)
    twitching_doll_sacrifice(g)     # sorcery speed, before anything taps it
    main_phase(g, precombat=True)   # anthems / pump only
    whip_of_erebos(g)               # sorcery speed, before the swing, §0z85
    steel_overseer(g)               # its tap, before the swing, §0z118
    empty_mana_pool(g)
    combat(g)
    empty_mana_pool(g)
    activations(g)                  # Skullclamp, Idol, sac outlets
    play_land(g)                    # second drop (Dryad) once we know our needs
    main_phase(g)                   # deploy the rest postcombat
    thomil_step(                    # Thomil, sorcery speed (§0z74)
        g, make_zombie=lambda: g.make_tokens(1, 2, 2, "Zombie"),
        make_lord=lambda: rendmaw_token(g, lord_of_the_pit_card))
    if late_land_main2(g) and late_land_drop(g):   # drawn in main 2, §0z187
        main_phase(g)
    empty_mana_pool(g)
    end_step_outlets(g)             # draw outlets on leftover mana, §0z73
    boulder_end_step(g)             # Ballistic Boulder is sacrificed, §0z125
    castle_locthwain(g, lambda c: pay_from(g, rendmaw_mana(g), c))  # §0z115
    high_market(g)                  # a free outlet, once a turn, §0z115
    sakura_tribe_elder(g)           # its sacrifice, at the end step, §0z83
    burnished_hart(g)               # {3}, sacrifice: two basics, §0z85
    shigeki(g)                      # {1}{G}, tap, bounce: dig four, §0z85
    whip_end_step(g)                # the Whip's creature is exiled, §0z85
    treasure_vault(g)               # spare mana into Treasures, §0z68

    g.m["mana_floated"] += len(available_mana(g))
    g.m["stranded_mv"] += sum(c.mv for c in g.hand if not c.is_land)
    twitching_doll_nest(g)          # after the float metric: it is not spent

    deathreap_end_step(g)           # your end step, under pod_bodies
    cleanup_step(g)                 # discard to seven, CR 514.1, §0z171

    if g.cfg.get("opponents", True):
        OPP.pod_phase(g)           # one order for six engines, §0z30


def deathreap_end_step(g, opp_index=None) -> None:
    """DEATHREAP RITUAL under `pod_bodies` (§0z132), text verified against
    Scryfall 2026-10-13: "Morbid -- At the beginning of each end step, if a
    creature died this turn, you may draw a card."

    Four end steps a round. Yours is read at the end of `take_turn`, after
    the end-step outlets that do most of your killing -- §0z121's first
    defect was a check that ran before them. Each opponent's is read after
    that opponent acts in `opponents_act` (the `pod_end_step` hook), not
    nested under your turn's flag (§0z121's second). "This turn" is every
    death at the table since the last end step: yours, and the pod's bodies
    -- chump blockers, sweepers, edicts, the pod's wraths.

    WHAT IS STILL A KNOB. The pod killing its OWN creatures -- their combat
    and their removal on each other -- is not modelled (§4), so on an
    opponent's turn with no modelled death the old `opp_death_rate` roll
    stands in for it. That overstates a little (it is the TOTAL rate, now
    added to events), and it is why the card is PARTLY MODELLED, not
    evaluated. Off `pod_bodies` this does nothing: `activations` keeps the
    old reading."""
    if (opp_index is not None and OPP.pod_turn(g) < 3
            and (g.has("Deathreap Ritual") or g.table_deaths != g.deaths_mark)):
        g.m["early_end_step_acts"] += 1         # §0z185's reach
    if not OPP.pod_bodies_on(g) or not g.has("Deathreap Ritual"):
        g.deaths_mark = g.table_deaths
        return
    died = g.table_deaths > g.deaths_mark
    g.deaths_mark = g.table_deaths
    if not died and opp_index is not None:
        died = (crn_random(g, f"deathreap{opp_index}")
                < g.cfg.get("opp_death_rate", 0.55))
    if died and draw_is_safe(g, 1):
        before = g.m["cards_drawn"]
        g.draw(1)
        g.m["deathreap_draws"] += g.m["cards_drawn"] - before


def pygmy_kavu(g) -> int:
    """PYGMY KAVU, verified against Scryfall 2026-10-13: "When this creature
    enters, draw a card for each black creature your opponents control."
    Under `pod_bodies` the pod's creatures have a colour (`pod_black_share`,
    §0z132); off it they do not, and the card is a body, as it always was."""
    if not OPP.pod_bodies_on(g):
        return 0
    n = sum(1 for o in OPP.living(g) for b in OPP.pod_bodies(g, o)
            if b.black)
    if n:
        before = g.m["cards_drawn"]
        g.draw(n)
        g.m["kavu_draws"] += g.m["cards_drawn"] - before
    return n


def simulate(deck: list[Card], commander: Card, cfg: dict, seed: int) -> dict:
    begin_game()                           # §0z100
    rng = make_rng(seed, cfg)
    g = Game(deck, commander, cfg, rng, seed_for_pod=seed)
    g.opening_hand()
    # From here the game RNG must never be touched again. §0z17.
    seal_rng(g)
    snaps = Snapshots(cfg)
    for i in range(cfg.get("turns", 10)):
        take_turn(g)
        if g.result is not None:
            break
        snaps.after_round(g, i + 1, finish)
    return snaps.attach(g, finish(g))
