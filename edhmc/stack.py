"""THE STACK (queue item 62, §0z345; CR 405, 601, 608, 117).

A spell that is cast waits on the stack while the other players may answer it,
and an answer is a spell too: it waits on top of the first, may be answered in
its turn, and the last one cast resolves first (405.5, 608.1). Every
counterspell in the game goes through `resolves`, yours and the pod's:

  - the pod counters YOUR SPELL (`opponents._countered`), and you may counter
    the counterspell with one from your hand (`you_answer`);
  - you answer the pod's removal, wrath or winning spell
    (`opponents._cast_response`), and the opponent whose spell it was may
    counter your answer;
  - A RIVAL counters the piece of an opponent about to win (`rivals_stop`), or
    the wrath that would take its own board, and that opponent may fight back;
  - and so on, until everybody passes.

THE JUDGEMENTS, said out loud. An opponent answers a spell, as it answers yours in
your main phase, by what hangs on the spell (`stake`, out of 9), with a counterspell it still holds and
the mana it has untapped; it is asked once about each spell. A player only
answers an answer to its OWN spell, and an opponent's spell only when that
opponent is about to win or is about to destroy its board: the table's other
quarrels are in the rates. You fight for a spell worth `counter_war_bar`.

NOT MODELLED: countering an ability (no list runs a card that does); removal
aimed at a creature in answer to a trick on it, beyond A6's windows
(`opponents.held_answer_window`).

CRN: whether an opponent answers is an addressed draw on its own stream
(§0z17), asked only when it could.
"""
import edhmc.opponents as OPP
import edhmc.pod_statics as SX
from edhmc import pod_decks as PD

TOP = 9.0                       # the threat scale's top (`counter_threat`)


class Spell:
    """One spell on the stack. `by` is the opponent who cast it, None for
    you; `stake` is what hangs on it; `fixed` that it can't be countered."""
    __slots__ = ("by", "name", "kind", "stake", "fixed", "passed", "types",
                 "card")

    def __init__(self, by, name, kind, stake, fixed=False, types="I"):
        self.by, self.name, self.kind = by, name, kind
        self.stake, self.fixed, self.passed = stake, fixed, []
        self.types = types          # its card types, as `pod_decks` letters
        self.card = None            # an opponent's own card

    def __repr__(self):
        return f"<{'you' if self.by is None else 'pod'}: {self.name}>"


def on(g) -> bool:
    return bool(OPP.responses_on(g))


def pile(g) -> list:
    """The stack, bottom first."""
    if getattr(g, "the_stack", None) is None:
        g.the_stack = []
    return g.the_stack


def resolves(g, spell) -> bool:
    """`spell` has been cast (601.2i) and goes on top of the stack. Players
    get priority until all pass (117.4); then it resolves, True. An answer to
    it is a spell on top of it, so it is settled first, and if it resolves
    this spell is countered (701.6a), False."""
    stack = pile(g)
    below = stack[-1] if stack else None
    stack.append(spell)
    g.m["stack_deepest"] = max(g.m["stack_deepest"], len(stack))
    try:
        while not spell.fixed:
            answer = next_answer(g, spell, below)
            if answer is None:
                return True
            if resolves(g, answer):
                g.m["stack_countered"] += 1
                if answer.by is None:          # Swan Song's Bird, §0z400
                    OPP.pod_gift(g, spell.by, answer.name)
                OPP.GF.give(g, g if spell.by is None else spell.by,
                            answer.card)                         # §0z368
                return False
        return True
    finally:
        assert stack.pop() is spell         # last in, first out


def next_answer(g, spell, below):
    """The next answer to `spell`, or None when every player passes: the one
    whose own spell, `below`, this one would stop."""
    if below is None or below.by is spell.by:
        return None
    if below.by is None:
        return you_answer(g, spell, below)
    return opponent_answers(g, below.by, spell)


def you_answer(g, spell, below):
    """You cast a counterspell at `spell`, the cheapest that hits it, when
    what it would stop is worth `counter_war_bar` (6.0 of 9)."""
    if below.stake < g.cfg.get("counter_war_bar", 6.0):
        return None
    g.m["counter_war_wanted"] += 1
    for c in OPP._by_cost([c for c in g.hand if OPP.counter_hits(
            c.name, "instant_sorcery")]):
        if OPP.pay_response(g, c, "counter_war",
                            now=not getattr(g, "in_pod_phase", False)):
            return Spell(None, c.name, "counter", below.stake, fixed_of(g, c))
    return None


def fixed_of(g, card) -> bool:
    return OPP.uncounterable(g, card)


def opponent_answers(g, o, spell):
    """`o` counters `spell`, or None: with a counterspell left, its mana
    untapped, at its rate and by what hangs on it. Asked once a spell."""
    from edhmc.engine import crn_random
    held = PD.counter_for(o, creature="C" in spell.types,
                          instant=bool(set("IS") & set(spell.types)),
                          enchantment="E" in spell.types, g=g,
                          stake=spell.stake)
    if held is None or not o.alive or any(o is x for x in spell.passed):
        return None
    spell.passed.append(o)
    i = next(k for k, x in enumerate(g.opponents) if x is o)
    g.m["stack_answers_offered"] += 1
    if crn_random(g, f"stack{i}") >= min(1.0, spell.stake / TOP):
        return None
    g.m["stack_answers_pod"] += 1
    PD.spend_answer(g, o, held, SX.cost(o, held), "counter")
    PD.trigger(g, o, held, "cast")
    out = Spell(o, "a counterspell", "counter", spell.stake)
    out.card = held
    return out


def your_spell(g, card, stake, against) -> bool:
    """Your answer `card`, cast at a spell of `against`'s, resolves?"""
    if not on(g) or against is None:
        return True
    stack, base = pile(g), Spell(against, "its spell", "spell", stake)
    stack.append(base)
    try:
        return resolves(g, Spell(None, card.name, "answer", stake,
                                 fixed_of(g, card)))
    finally:
        assert stack.pop() is base


def counter_stands(g, o, card, stake) -> bool:
    """`o`'s counterspell at your `card` resolves? You may answer it."""
    if not on(g):
        return True
    stack, base = pile(g), Spell(None, card.name, "spell", stake)
    stack.append(base)
    try:
        stands = resolves(g, Spell(o, "a counterspell", "counter", stake))
    finally:
        assert stack.pop() is base
    g.m["counter_wars_won"] += not stands
    return stands


def rivals_stop(g, o, name, stakes, types="I") -> bool:
    """`o` cast `name`, of these types; each rival, in turn order after it,
    may counter it by its own stake in it (`stakes(rival)`). `o` may answer
    back."""
    if not on(g) or SX.quiet(g):
        return False
    n = len(g.opponents)
    at = next(k for k, x in enumerate(g.opponents) if x is o)
    stack = pile(g)
    for k in range(1, n):
        r = g.opponents[(at + k) % n]
        stake = stakes(r) if r.alive else 0.0
        if stake <= 0:
            continue
        base = Spell(o, name, "spell", stake, types=types)
        stack.append(base)
        try:
            answer = opponent_answers(g, r, base)
            stopped = answer is not None and resolves(g, answer)
            if stopped:
                OPP.GF.give(g, o, answer.card)                   # §0z368
        finally:
            assert stack.pop() is base
        if stopped:
            g.m["rivals_stopped"] += 1
            return True
    return False


def board_stake(g, r) -> float:
    """What a wrath costs `r`: half the power of its creatures, to the top
    of the scale -- its best creatures' worth on the scale `counter_threat`
    reads yours by."""
    return min(TOP, sum(b.power for b in OPP.pod_bodies(g, r)) / 2.0)


# --------------------------------------------------------------------------
# A sacrifice in answer to removal
# --------------------------------------------------------------------------
# Free outlets by their text: whether the outlet can sacrifice itself
# ("a creature" against "another creature").
FREE_OUTLETS = {"Viscera Seer": True, "Ashnod's Altar": True,
                "Greater Good": True, "Cartel Aristocrat": False,
                "Woe Strider": False}


def seer_scries(g) -> None:
    """Viscera Seer was the outlet: scry 1 (§0z398)."""
    from edhmc.engine import scry
    if g.library and g.cfg.get("seer_in_response", True):
        g.m["seer_scrys"] += 1
        scry(g, 1)


def goes(g, p, fate) -> bool:
    """Would removal of this fate take `p`?"""
    return not (fate == "destroy" and OPP.is_hardy(g, p))


def sacrifice_in_response(g, victims, fate) -> int:
    """The pod's removal or wrath is on the stack and nothing of yours stopped
    it: each creature it would take may be sacrificed first, as a cost, so the
    spell finds it gone (608.2b). Only where that is worth something:

      the engine's own (`sacrifice_response(perm, fate)`): Shilgengar's Blood
      GREATER GOOD: "Sacrifice a creature: Draw cards equal to the sacrificed
        creature's power, then discard three cards", at power
        `greater_good_response_min` (4) or more and a library that affords it
      any free outlet, when the spell would exile it or put it into the
        library: it dies instead, its death triggers and all
      VISCERA SEER: one creature about to die anyway, for the scry

    Returns how many were sacrificed."""
    if not on(g) or not g.cfg.get("sac_in_response", True):
        return 0
    from edhmc.engine import draw_is_safe, put_discarded, remove_card, \
        want_order
    own = getattr(g, "sacrifice_response", None)
    n = 0
    for p in sorted(victims, key=g.power_of, reverse=True):
        if g.result is not None:
            break
        if not any(p is q for q in g.board) or not goes(g, p, fate):
            continue
        cards = int(g.power_of(p))
        if own is not None and own(p, fate):
            n += 1
        elif (g.has("Greater Good")
              and cards >= g.cfg.get("greater_good_response_min", 4)
              and draw_is_safe(g, cards * 2 ** g.count(
                  "Alhammarret's Archive"))):
            OPP.destroy(g, p, destroys=False)
            g.draw(cards)
            for c in want_order(g, g.hand)[::-1][:3]:
                remove_card(g.hand, c)
                put_discarded(g, c)
            g.m["greater_good_responses"] += 1
            n += 1
        elif fate in ("exile", "library") and any(
                g.has(name) and (itself or p.card.name != name)
                for name, itself in FREE_OUTLETS.items()):
            seer = g.has("Viscera Seer")
            OPP.destroy(g, p, destroys=False)
            if seer:
                seer_scries(g)
            n += 1
        elif (g.has("Viscera Seer") and g.cfg.get("seer_in_response", True)
              and fate == "destroy" and len(victims) == 1):
            # It is lost either way: "Sacrifice a creature: Scry 1." §0z398.
            # Not one by one under a wrath, where they would die together.
            OPP.destroy(g, p, destroys=False)
            seer_scries(g)
            n += 1
    g.m["sacrificed_in_response"] += n
    return n
