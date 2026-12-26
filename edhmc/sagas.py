"""
edhmc.sagas -- the Saga rules (CR 714), written ONCE as functions (§0z286).

A rule that lives in a method drifts; a rule that lives in a function does
not (§0u, §0z30). Tivit had the first Saga code (`tivit.saga_step`, §0z83),
written for its two voting Sagas only; this module is the general rule, for
any engine; tivit's moved here in §0z321 (queue item 57).

WHAT A SAGA IS HERE. The chapter numbers and their text are generated from
Scryfall (`_evasion.SAGA`, by `tools.tag_flying`), never typed: a Saga is a
subtype, and §0z4's rule is that subtypes are data. An engine supplies only
what each chapter DOES, keyed by name, and `check_chapters` raises at import
if the engine's table and the generated chapters disagree (§0q).

THE RULES, each cited:

  714.3a  A Saga enters with one lore counter -- "enters with" is a counter
          PUT on it (122.6), so chapter I triggers (714.2b) and so does
          anything that says "whenever you put a lore counter" (Sigurd).
  714.3b / 702.155a  Read ahead: it enters with the chosen number, and on
          the turn it entered only the chapter equal to that number
          triggers. The choice is the engine's (`read_ahead_choice`).
  714.3c  As your precombat main phase begins, one lore counter on each Saga
          you control. A turn-based action: no stack.
  714.2b  A chapter triggers when the count goes from below N to at least N.
          Two counters at once trigger both chapters they cross, lowest
          first (the controller orders them; a pilot plays them in order).
  714.4   With lore >= its final chapter and no chapter ability of it still
          to resolve, its controller SACRIFICES it -- a state-based action.
          It is a sacrifice, so "whenever you sacrifice an enchantment"
          (Narci) triggers, and a Saga a chapter exiled (a flip Saga's last
          chapter) is not sacrificed at all.
  714.2e  The final chapter ability is the one with the final chapter
          number; "whenever the final chapter ability ... resolves" (Narci)
          fires after it resolves, whatever it did -- a flip Saga's final
          chapter exiles the Saga and still resolves.
  603.2c  "Whenever you put a lore counter" triggers once per counter when
          several are put at once: one event, several occurrences.

THE PROTOCOL an engine implements (methods on its game object):

  g.lore                      {id(perm): int} -- every Permanent is held for
                              the game (§0z100), so an id is identity; a
                              Saga that leaves is pruned by `prune`
  g.resolve_chapter(perm, n)  what chapter n of this Saga does
  g.sacrifice(perm)           the engine's own sacrifice, which fires its
                              sacrifice triggers
  g.on_lore_put(perm, k)      optional: k lore counters were put on perm
  g.on_final_chapter(perm)    optional: its final chapter ability resolved

WHAT IS NOT HERE. Proliferate, Dathon's counter, Sigurd's boast, Garnet's
removal and Satsuki's tap are each one call to `put_lore` or `remove_lore`
in the engine that has the card. A Saga's chapters on an opponent's
permanents reach the pod through `opponents.answer_reach`, the census's own
reading of the same clause, in the engine.
"""
from __future__ import annotations

from edhmc.decks._evasion import SAGA


def is_saga(card) -> bool:
    """A Saga card, from the generated type line (`_evasion.SAGA`)."""
    return card.name in SAGA


def chapters(card) -> dict:
    """{chapter number: chapter text}, generated from Scryfall."""
    return dict(SAGA[card.name][1])


def final_chapter(card) -> int:
    """714.2d: the greatest chapter number among its chapter abilities."""
    return max(chapters(card))


def read_ahead(card) -> bool:
    return SAGA[card.name][0]


def lore_of(g, perm) -> int:
    return g.lore.get(id(perm), 0)


def on_battlefield(g, perm) -> bool:
    return any(p is perm for p in g.board)


def prune(g) -> None:
    """Forget the lore of every Saga no longer on the battlefield. A Saga
    that returns is a new object with no counters (400.7). An entry on a
    permanent that is no Saga is dropped too: §0z83's shape, a freed id
    handed to a token, which `begin_game`'s hold (§0z100) rules out and
    tivit's pin forces by hand (§0z321)."""
    live = {id(p) for p in g.board if is_saga(p.card)}
    for key in [k for k in g.lore if k not in live]:
        del g.lore[key]


def sagas(g) -> list:
    """The Sagas you control, in board order."""
    return [p for p in g.board if id(p) in g.lore and is_saga(p.card)]


def effect_counters(g, k: int) -> int:
    """`k` counters an EFFECT would put on a permanent of yours, after any
    replacement (Doubling Season, §0z388): the engine's `effect_counters`.
    Entering with a lore counter is one (714.3a: an intrinsic ability, a
    replacement effect); the precombat main phase's counter is a turn-based
    action (714.3c), and is not."""
    hook = getattr(g, "effect_counters", None)
    return k if hook is None else hook(k)


def enter(g, perm, chosen: int | None = None) -> None:
    """714.3a / 714.3b: the Saga enters with its lore counters, and the
    chapters they cross trigger. `chosen` is read ahead's number; without
    read ahead it is ignored and the Saga enters with one."""
    n = 1
    only = None
    ahead = read_ahead(perm.card) and chosen is not None
    if ahead:
        n = max(1, min(int(chosen), final_chapter(perm.card)))
    n = effect_counters(g, n)
    if ahead:
        only = n                      # 702.155a: skipped chapters don't trigger
    g.lore[id(perm)] = 0
    g.m["sagas_entered"] += 1
    put_lore(g, perm, n, only=only, replaced=True)


def put_lore(g, perm, k: int = 1, only: int | None = None,
             replaced: bool = False) -> None:
    """Put `k` lore counters on a Saga you control (714.2b): each chapter
    crossed triggers, lowest first, then 714.4 is checked once they have
    all resolved. `only` restricts the triggers to one chapter (read ahead).
    `replaced`: the number is final -- a turn-based action's, or `enter`'s,
    which has asked `effect_counters` already.
    """
    if k <= 0 or id(perm) not in g.lore or not on_battlefield(g, perm):
        return
    if not replaced:
        k = effect_counters(g, k)
    before = g.lore[id(perm)]
    after = before + k
    g.lore[id(perm)] = after
    g.m["lore_counters"] += k
    hook = getattr(g, "on_lore_put", None)
    if hook is not None:
        hook(perm, k)
    final = final_chapter(perm.card)
    for n in sorted(chapters(perm.card)):
        if not (before < n <= after) or (only is not None and n != only):
            continue
        if g.result is not None:
            return
        g.m["chapters_resolved"] += 1
        g.resolve_chapter(perm, n)
        if n == final:
            g.m["final_chapters"] += 1
            done = getattr(g, "on_final_chapter", None)
            if done is not None:
                done(perm)
    state_based(g, perm)


def remove_lore(g, perm, k: int = 1) -> int:
    """Remove up to `k` lore counters (Garnet, Sigurd's boast). Nothing
    triggers: a chapter triggers only on counters being PUT. Returns how
    many were removed."""
    have = g.lore.get(id(perm), 0)
    took = min(have, max(0, k))
    if took:
        g.lore[id(perm)] = have - took
        g.m["lore_removed"] += took
    return took


def state_based(g, perm) -> None:
    """714.4: a Saga at or past its final chapter is sacrificed. Asked once
    every chapter the last counter crossed has resolved -- the "no chapter
    ability still to resolve" half of the rule."""
    if id(perm) not in g.lore or not on_battlefield(g, perm):
        return
    if g.lore[id(perm)] >= final_chapter(perm.card):
        g.m["sagas_sacrificed"] += 1
        g.sacrifice(perm)


def precombat_main(g) -> None:
    """714.3c: as your precombat main phase begins, one lore counter on each
    Saga you control, in board order. A Saga a chapter removes or adds
    meanwhile is read live (§0z19: the selection is a snapshot, the zone is
    live)."""
    prune(g)
    for perm in sagas(g):
        if g.result is not None:
            return
        if on_battlefield(g, perm) and id(perm) in g.lore:
            put_lore(g, perm, 1, replaced=True)     # turn-based (714.3c)


def check_chapters(table: dict, names) -> None:
    """Raise if an engine's chapter table and the generated chapters
    disagree, for every Saga named in `names` (the deck's cards): a chapter
    the engine does not implement, or one the card does not have (§0q)."""
    bad = []
    for name in sorted(set(names)):
        if name not in SAGA:
            if name in table:
                bad.append(f"{name}: in the chapter table, not a Saga")
            continue
        want = {n for n, _ in SAGA[name][1]}
        have = set(table.get(name, {}))
        if want != have:
            bad.append(f"{name}: the card has chapters {sorted(want)}, "
                       f"the table {sorted(have)}")
    if bad:
        raise ImportError("edhmc.sagas: chapter tables disagree with the "
                          "generated Sagas (§0q): " + "; ".join(bad))
