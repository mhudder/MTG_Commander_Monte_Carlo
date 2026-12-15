"""
edhmc.dice -- rolling a die, CR 706, once (§0z325).

The rules as functions any engine calls, the way `edhmc/sagas.py` holds CR
714. Only `edhmc/house.py` calls them today; a second dice engine should call
these, not write its own (§0u, §0z30).

    706.1   a roll names its die (dN) and how many.
    706.2   the NATURAL result, then MODIFIERS (added or subtracted); the final
            number is the result. An effect that subtracts ("roll a d20 and
            subtract the number of cards in your hand") is a modifier, so the
            result every trigger reads is after it -- Mr. House reads a Deck of
            Many Things roll of 12 with three cards in hand as a 9.
    706.2a  a modifier may be optional and cost something: NIGHT SHIFT OF THE
            LIVING DEAD, "After you roll a die, you may pay 1 life. If you do,
            increase or decrease the result by 1. Do this only once each
            turn." -- `nudge`, the pilot's rule below.
    706.6   "If a player is instructed to ignore a roll, that roll is
            considered to have never happened. No abilities trigger because of
            the ignored roll." BARBARIAN CLASS and WYLL, BLADE OF FRONTIERS:
            "If you would roll one or more dice, instead roll that many dice
            plus one and ignore the lowest roll." Each is a replacement applied
            once (616.1); with both, two extra dice and the two lowest ignored
            (the Class's own ruling: "if you have multiple Barbarian Class
            cards, you roll that many additional dice and ignore that many of
            the lowest rolls"). So they raise each KEPT die's result and never
            add a trigger -- Mr. House triggers once per die the effect asked
            for, not once per die thrown.
    "ignore all but the highest" (Iron Mastiff) and "ignore the lower roll"
            (Berserker's Frenzy) are the same rule with the card's own count:
            `keep`.

CRN (§0z17). Every die comes from an ADDRESSED stream named for its source
(`die:<source>`), and the extra dice a replacement adds come from a second
stream (`die:<source>:extra`). So a branch with Barbarian Class and one without
throw the SAME base dice; only the extras differ, and the comparison is paired
die for die. `test_house` pins it.

What is NOT here: what a result does. The card's own table is its engine's
business; this module returns the kept results and tells the engine through one
hook, `g.on_dice_rolled(results, source)`, which is where every "whenever you
roll" trigger lives.
"""
from __future__ import annotations

from edhmc.engine import crn_randrange

# "If you would roll one or more dice, instead roll that many dice plus one
# and ignore the lowest roll." -- the same text on both cards.
REPLACERS = ("Barbarian Class", "Wyll, Blade of Frontiers")

NIGHT_SHIFT = "Night Shift of the Living Dead"


def extra_dice(g) -> int:
    """How many dice a roll adds and then ignores (706.6): one per
    Barbarian Class and per Wyll on the battlefield. `dice_replacements`
    False rolls only what the effect asked for."""
    if not g.cfg.get("dice_replacements", True):
        return 0
    return sum(g.count(n) for n in REPLACERS)


def throw(g, sides: int, n: int, source: str, keep: int | None = None):
    """The natural results of the dice that were NOT ignored, in the order
    thrown. `n` dice the effect asks for, plus `extra_dice`, and the lowest
    ignored until `keep` (default `n`) remain."""
    keep = n if keep is None else keep
    stream = f"die:{source}"
    natural = [1 + crn_randrange(g, stream, sides) for _ in range(n)]
    extra = extra_dice(g)
    natural += [1 + crn_randrange(g, stream + ":extra", sides)
                for _ in range(extra)]
    order = sorted(range(len(natural)), key=lambda i: -natural[i])[:keep]
    g.m["dice_thrown"] += len(natural)
    g.m["dice_ignored"] += len(natural) - keep
    return [natural[i] for i in sorted(order)]


def nudge_key(g):
    """"Only once each turn": your turn, or the seat whose turn it is."""
    return (g.turn, getattr(g, "pod_seat", None))


def nudge(g, results: list, gates=()) -> list:
    """NIGHT SHIFT's modifier, the pilot's rule (`night_shift`, on): pay 1
    life to add 1 to a result when that crosses a GATE -- a number at which
    the result does more: the start of a row of the card's own table, or Mr.
    House's 4 and 6 while he is on the battlefield (`gates` from the caller,
    the House gates from `g.die_gates()`). Once each turn per Night Shift,
    never below `night_shift_floor` (10) life. It is never used to SUBTRACT
    (a Treasure Chest 1, a Deck of Many Things 0): blind there."""
    k = g.count(NIGHT_SHIFT) if g.cfg.get("night_shift", True) else 0
    if not k:
        return results
    key = nudge_key(g)
    used = g.nudges.get(key, 0)
    gate = set(gates) | set((getattr(g, "die_gates", None)
                             or (lambda: ()))())
    out = list(results)
    for i, r in enumerate(out):
        if used >= k:
            break
        if r + 1 in gate and g.your_life - 1 >= g.cfg.get(
                "night_shift_floor", 10):
            out[i] = r + 1
            used += 1
            g.lose_life(1)
            g.m["night_shift_nudges"] += 1
    g.nudges[key] = used
    return out


def roll(g, sides: int, n: int = 1, source: str = "", keep: int | None = None,
         modifier: int = 0, gates=()) -> list:
    """Roll `n` dN for `source` and return the RESULTS (706.2) of the kept
    dice, after every trigger they cause has resolved: the replacements
    (706.6), the card's own `modifier`, Night Shift (`nudge`), then
    `g.on_dice_rolled`. `n` 0 rolls nothing and triggers nothing."""
    if n <= 0:
        return []
    results = [r + modifier for r in throw(g, sides, n, source, keep)]
    results = nudge(g, results, gates)
    g.m["dice_rolled"] += len(results)
    hook = getattr(g, "on_dice_rolled", None)
    if hook is not None:
        hook(results, source)
    return results


def band(result: int, table) -> int:
    """The row of a results table (706.3a) a result falls in: `table` is the
    rows' lower bounds, ascending, e.g. (1, 10, 20) for "1-9 | 10-19 | 20".
    A result below the first row (a modifier took it there) is row -1."""
    row = -1
    for i, lo in enumerate(table):
        if result >= lo:
            row = i
    return row
