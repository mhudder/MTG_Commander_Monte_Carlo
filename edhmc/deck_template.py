"""
edhmc.deck_template -- the template for a new deck's engine (the engine
refactor's Stage 3.3, §0z328).

COPY THIS FILE to `edhmc/<name>.py`, rename `TemplateGame`, DELETE every
method your deck does not need, and fill the rest. As it stands it plays
exactly as the Saga engine does, key for key (`tests/test_engine_template.py`
proves that of this file), so every change you make is yours and measurable.

WHY THE SAGA ENGINE. `HouseGame(SagaGame)` is the precedent (§0z325): a deck
written as overrides on another engine's turn. The Saga engine's land step,
casting pilot, mana (Treasures spent only when lands and rocks cannot pay),
held responses, draw guards and combat hold-back were reviewed for the Dathon
list (§0z322) and play any list; its Saga and commander rules read those
cards by NAME and are inert in a list without them. What a card of YOUR deck
does is what this file adds. A deck with no rules of its own needs no engine
file at all: register it with `engine="saga"`, as the Dathon lists are. An
engine that must not inherit the Saga pilot subclasses `engine.BaseGame`
directly and writes `__init__` as `SagaGame.__init__` does; the contract it
fills is `BaseGame`'s docstring (`python -m tools.where --show BaseGame --in
engine`).

THE STEPS FOR A NEW DECK, in order
  1. The list: `edhmc/decks/<name>_v1.py` (`C()` / `L()`; copy a deck module).
     Every card's text from Scryfall first (the add-card skill), then
     `python -m tools.tag_flying --write` and `python -m tools.audit_cards
     --write-legality`.
  2. `edhmc/registry.py`: a `DeckSpec(name, engine, identity, metrics,
     extra_files)`. Subclassing the Saga engine puts `edhmc/saga.py` in
     `extra_files`, so a change there moves your deck's fingerprint. The
     registry refuses to import until the deck module and the spec agree.
  3. The ledger: `edhmc/ledger/<name>.py`, its lists and its `CATALOG`; and
     the deck's `.xlsx` in `spreadsheets/` if it has one. A deck change is
     committed with all its legs agreeing, in one commit (CLAUDE.md).
  4. `tools/ablation.py`: each card `SCRIPTED`, `PARTLY_MODELLED` or
     `KNOWN_BLIND` (`check_scripted_coverage` refuses one in none).
  5. `tools/validate.py`: an `AA_CASES` row and a `CRN_CASES` entry (it
     refuses to run without the second).
  6. This file, as `edhmc/<name>.py`, its rules each pinned by a test (the
     add-card skill, step 5); `tests/test_shared_turn.py` and
     `tests/test_hook_protocol.py` hold the engine to the base.
  7. `python -m tools.validate` prints +0.00, then `python -m tests`,
     `--mutate` and `python -m tools.check_docs` pass, before any number.

WHERE A CARD'S RULE GOES: `docs/ARCHITECTURE.md`, "Where a card's behaviour
can live". Never a turn, a combat or a game loop of your own
(`test_shared_turn`); never a mid-game roll on `g.rng` (`crn_random`,
§0z17); every damage to you through `engine.damage_you`, every opponent's
life through `opponents.life_loss`, every cast through
`opponents.countered`.
"""
from __future__ import annotations

from edhmc.engine import run_game
from edhmc.saga import SagaGame, outputs


class TemplateGame(SagaGame):
    """One deck's engine: the Saga engine's turn, with this deck's rules.

    Each method below is a place the Saga engine already calls. Fill the
    ones your cards need, keep the `super()` call where the Saga engine's
    own rule should still run, and delete the rest.
    """

    def __init__(self, deck, commander, cfg, seed):
        super().__init__(deck, commander, cfg, seed)
        # Your state, and every counter your rules write, seeded here: a
        # horizon snapshot copies `self.m` as it stands, so a counter first
        # written after turn 10 is missing from the T10 output.
        # e.g.  self.m.setdefault("my_trigger_fired", 0)

    # -- your permanents ---------------------------------------------------

    def etb(self, perm):
        """A permanent of yours entered: its "when this enters" and every
        "whenever a ... enters" it triggers."""
        return super().etb(perm)

    def tokens(self, card, n=1, tapped=False, hasty=False):
        """THE ONE TOKEN PATH (trostani's lesson, §0z4): every token you make
        comes through here, so a doubler or replacement is said once."""
        return super().tokens(card, n, tapped, hasty)

    def on_creature_death(self, n=1, perm=None):
        """n creatures of yours died (the pod's removal calls it too):
        death triggers. Read the look-back with `opponents.watching`."""
        return super().on_creature_death(n, perm)

    # -- your spells -------------------------------------------------------

    def cost_of(self, card):
        """A spell's cost NOW: reductions, taxes, alternative costs."""
        return super().cost_of(card)

    def on_cast(self, card):
        """You cast a spell: "whenever you cast" triggers. A countered spell
        was still cast (§0z151)."""
        return super().on_cast(card)

    def resolve(self, card):
        """An instant or sorcery resolved, or a permanent spell's effect:
        what the card does, by `card.script` or by name."""
        return super().resolve(card)

    def cast_draws(self, card) -> int:
        """The draws casting `card` forces, for the decking guard (§0z42)."""
        return super().cast_draws(card)

    # -- your turn's steps ---------------------------------------------------

    def upkeep(self):
        """Your upkeep (503): "at the beginning of your upkeep"."""
        return super().upkeep()

    def land_step(self, every_drop=True):
        """Your land drops in main phase 1, and what a land does as it lands."""
        return super().land_step(every_drop)

    def sinks(self):
        """Mana left after the casts: activated abilities worth paying for."""
        return super().sinks()

    def end_step(self):
        """Your end step (513): "at the beginning of your end step"."""
        return super().end_step()

    # -- combat (the steps of `BaseGame.combat`) ----------------------------

    def declare_attackers(self, attackers):
        """508: the attackers are tapped (vigilance aside) and their
        "whenever ... attacks" triggers fire. Returns the attackers, or None
        to stop combat."""
        return super().declare_attackers(attackers)

    def end_of_combat(self, attackers, dmg):
        """After damage: "deals combat damage to a player" (`hits_now`),
        lifelink, 511's triggers."""
        return super().end_of_combat(attackers, dmg)

    # -- mana (`BaseGame.pay` pays through these) ----------------------------

    def available_mana(self, sacrificial=True):
        """The pool: the shared sources, then your own (a Treasure, a
        doubler -- or `extra_mana` for a source on a permanent)."""
        return super().available_mana(sacrificial)

    def pay_from(self, cost, units, idx):
        """What spending the chosen units does: a Treasure sacrificed, a
        painful source's life."""
        return super().pay_from(cost, units, idx)

    # -- the pod's turn (an optional hook `BaseGame` declares) --------------

    def on_pod_cast(self, o, what, piece):
        """Opponent o cast a spell (`opponents.pod_cast`, §0z281)."""
        return super().on_pod_cast(o, what, piece)


def take_turn(g):
    """The module's entry point: the turn is `engine.BaseGame.take_turn`,
    through the Saga engine's phase hooks (§0z328)."""
    g.take_turn()


def simulate(deck, commander, cfg, seed):
    return run_game(lambda: TemplateGame(deck, commander, cfg, seed),
                    take_turn, cfg, outputs)
