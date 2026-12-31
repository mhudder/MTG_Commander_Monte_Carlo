"""edhmc.rendmaw -- Rendmaw, Creeping Informant's engine.

Until 2026-12-15 this was the second half of `edhmc/engine.py`, which was
Rendmaw's engine AND the shared primitives every other engine imports. It
moved out as Stage 0.1 of the engine refactor (`docs/ENGINE_REFACTOR.md`,
§0z328) for one reason above the others: `engine.py` is in EVERY deck's
cache fingerprint, so a Rendmaw-only edit made every deck's cache SUSPECT.
This file is in Rendmaw's fingerprint alone. The move changed no behaviour:
`tools/check_refactor.py` against `73a674d`, every output key of every game
of every registered deck, ALL IDENTICAL.

The shared primitives stay in `engine.py`. Its FUNCTIONS are called here
through the module, `EN.spend(...)`, not imported by name: while this code
lived in engine.py, a test that patched `edhmc.engine.spend` reached every
Rendmaw call, and dozens of mutation tests rely on exactly that. Calling
through the module keeps it true. Its classes and constants are imported by
name. A new shared function Rendmaw calls follows the same rule.
"""
from __future__ import annotations

from edhmc.decks._evasion import DEFENDER
from edhmc.decks._evasion import FLYING_TOKENS
from edhmc.decks._evasion import LEGENDARY
from edhmc.decks._evasion import CREATURE_SUBTYPES
from edhmc.decks._keywords import KEYWORDS
from edhmc import opponents as OPP
from edhmc import attach as AT                    # §0z400
from edhmc import pod_permanents as PP
from edhmc import pod_yokes as YO
from typing import Optional
import random

import edhmc.engine as EN     # shared FUNCTIONS: called as EN.f, see the docstring
from edhmc.engine import (BASIC_LANDS, BaseGame, Board, CRNStreams, Card,
                          DEVOTION_CONDITIONAL_CREATURES, ManaUnits, Metrics,
                          Permanent, STACK_ONLY_CREATURES)


NEVER = 10 ** 9   # an `impending` that never arrives: see is_battlefield_creature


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
            "henge_life": 0, "kavu_bird_draws": 0, "goaded_forced": 0,
            "vitality_returns": 0, "everywhere_lands": 0,
            "cottage_returns": 0, "shigeki_channels": 0, "idol_eldrazi": 0,
            "bow_refills": 0, "bow_kills": 0, "bow_life": 0,
            "bow_counters": 0, "grist_ults": 0, "grist_kills": 0,
            "grist_insects": 0, "grist_milled": 0,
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
        self.city_blessing = False    # Tendershoot's ascend, §0z400
        # Davvol's {B} (§0z74): mana in the pool, spendable until the step or
        # phase it was added in ends. Zero in every game without Davvol.
        self.davvol_float = 0
        self.ritual_float = 0         # Culling Ritual's mana, §0z118
        self.made_token_this_turn = False
        self.beast_active = False
        self.stampede_bonus = 0
        self.creature_died_this_turn = False
        # Every creature death at the table, yours and
        # the pod's, and where the last end step left the count (§0z132).
        self.table_deaths = 0
        self.deaths_mark = 0
        # The owner's multi-type batch (§0z125). H.E.R.B.I.E.'s surveil reads
        # the first; Fire Navy Trebuchet's Ballistic Boulders and Dalek
        # Squadron's myriad copies are held until they leave.
        self.noncreature_cast_this_turn = False
        self.boulders: list = []
        self.myriad_copies: list = []
        self.lignified: list = []           # the Auras on something, §0z382

    # -- library ops ---------------------------------------------------------

    # -- tokens --------------------------------------------------------------

    def available_mana(self):
        """`rendmaw_mana`: the shared pool, less a held Treasure Vault, plus
        the Treasures and the floating mana (`BaseGame.pay`, Stage 2.3,
        §0z328). Looked up in this module, so a test that patches
        `rendmaw.rendmaw_mana` reaches every payment."""
        return rendmaw_mana(self)

    def response_pay(self, cost, dry=False, now=False) -> bool:
        """Pay `cost` with the mana you held up through the pod's turn
        (item 24 change 3, §0z134; `opponents.respond`). `dry` only asks
        whether it could be paid. ONLY called under `pod_responses`."""
        return self.can_afford(cost) if dry else self.pay(cost)

    def add_ritual_mana(self, n: int) -> None:
        """Culling Ritual's "{B} or {G} for each permanent destroyed this
        way", into the pool until the phase ends (§0z118). The optional
        protocol hook `opponents.resolve_own_wipe` calls."""
        self.ritual_float += n

    def land_tapped_for_mana(self, p) -> None:
        """The Great Henge: "{T}: Add {G}{G}. You gain 2 life." (§0z400.)"""
        card = getattr(p, "card", None)
        if card is not None and card.name == "The Great Henge":
            self.your_life += 2
            self.m["henge_life"] += 2

    def commander_cost(self) -> dict:
        """Foundry Inspector: "Artifact spells you cast cost {1} less to
        cast." Rendmaw is an artifact spell (§0z400)."""
        cost = super().commander_cost()
        if EN.is_artifact(self, self.commander) and self.has("Foundry Inspector"):
            cost["gen"] = max(0, cost.get("gen", 0) - 1)
        return cost

    def choose_attackers(self) -> list:
        """Rendmaw: "The tokens are goaded for the rest of the game." Yours
        attack each combat if able, whatever the pilot would hold (§0z400)."""
        chosen = super().choose_attackers()
        sent = {id(p) for p in chosen}
        forced = [p for p in self.attack_candidates()
                  if getattr(p, "goaded", False) and id(p) not in sent]
        if forced:
            self.m["goaded_forced"] += len(forced)
            chosen = PP.affordable(self, chosen + forced)
        return chosen

    def goaded_birds(self, n: int) -> None:
        """Your share of one Rendmaw trigger: `n` tapped Birds, goaded."""
        for p in self.make_tokens(n, 2, 2, "Bird", tapped=True):
            p.goaded = True

    def response_cast(self, card) -> None:
        """"Whenever you play a card with two or more card types": an instant
        cast on the pod's turn is played too (§0z400)."""
        self.play_card_trigger(card)

    def blessed(self) -> bool:
        """Ascend (Tendershoot Dryad): ten permanents, and the city's blessing
        is yours for the rest of the game."""
        if not self.city_blessing and self.has("Tendershoot Dryad") \
                and len(self.board) + self.treasures >= 10:
            self.city_blessing = True
        return self.city_blessing

    def static_bonus(self, perm) -> int:
        """What statics add to a creature's power AND toughness (§0z400):
        Coat of Arms (§0z153, `coat_types`), and Tendershoot's "Saprolings you
        control get +2/+2 as long as you have the city's blessing"."""
        n = 0
        if self.has("Coat of Arms") and self.cfg.get("coat_types", True) \
                and EN.is_battlefield_creature(self, perm):
            n += coat_bonus(self, perm) * self.count("Coat of Arms")
        if perm.is_token and perm.card.name == "Saproling token" \
                and self.blessed():
            n += 2 * self.count("Tendershoot Dryad")
        return int(n)

    def make_tokens(self, n: int, p: int, t: int, subtype: str = "", tapped=False,
                    flying=None, artifact=False, name=None, tags=()):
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
                                else flying), tags=frozenset(tags))
            perm = Permanent(card=card, tapped=tapped, sick=True,
                             is_token=True, base_p=p, base_t=t)
            # Metallic Mimic: named Bird
            if subtype == "Bird" and self.has("Metallic Mimic"):
                perm.counters += EN.plus_counters(self, 1)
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
        the key `destroy` already writes. It was a Gloomshrieker that dies
        before §0z83.

        Only `destroy` asks, and in rendmaw's current list that is every way
        Gloomshrieker can leave: the outlets that sacrifice NONTOKEN
        creatures (Baba Lysaga, Cauldron of Essence, Lord of the Pit) are not
        in it. Should one come back, its path must ask this too."""
        if id(perm) in self.__dict__.get("whip_returned", ()):
            return True           # Whip of Erebos's clause (§0z85)
        return perm.card.name == "Gloomshrieker"

    def exiled_if_it_leaves(self, perm) -> bool:
        """Whip of Erebos: "If it would leave the battlefield, exile it
        instead of putting it anywhere else" -- a bounce too (§0z340)."""
        return id(perm) in self.__dict__.get("whip_returned", ())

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
        AT.wearer_died(self, perm)
        vitality_returns(self, perm)
        if perm is not None and perm.card is self.commander:
            # To the graveyard before the command zone (903.9a): Scrap Trawler
            # hears an artifact go there (§0z400).
            self.artifact_died(perm.card)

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
        # POISON-TIP ARCHER (candidate, §0z388): "Whenever ANOTHER creature
        # dies, each opponent loses 1 life." No life for you.
        archers = OPP.watching(self, ARCHER, perm, another=True)
        if archers:
            self.deal_pod_damage(3.0 * n * archers)
            self.m["archer_drains"] += int(n) * archers
        if single:
            self.deal_pod_damage(1.0 * n * single, each=False)
        gainers = single + sum(1 for p in self.board
                               if p.card.name == "Cauldron of Essence")
        self.your_life += 1.0 * n * gainers

        # Filigree Familiar: "When this creature dies, draw a card." NOT a
        # "may" -- it draws even from a thin library (§0z85).
        if perm is not None and perm.card.name == "Filigree Familiar":
            self.draw(1)
            self.m["familiar_draws"] += 1

        # Haywire Mite: "When this creature dies, you gain 2 life." §0z347
        if perm is not None and perm.card.name == "Haywire Mite":
            self.your_life += 2
            self.m["mite_life"] += 2

        # Solemn Simulacrum: "When this creature dies, you may draw a card"
        # (§0z83). A "may", so declined when it would draw the last card --
        # the §0z42 rule for optional draws.
        if (perm is not None and perm.card.name == "Solemn Simulacrum"
                and len(self.library) > 1):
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
        if OPP.watching(self, "Erebos, Bleak-Hearted", perm, another=True):
            floor = self.cfg.get("erebos_life_floor", 10)
            for _ in range(int(n)):
                if self.your_life - 2 < floor or not EN.can_pay_life(self, 2):
                    break
                EN.pay_life(self, 2)
                self.draw(1)
                self.m["erebos_draws"] += 1
                self.m["erebos_life_paid"] += 2

        EN.midnight_reaper(self, n, perm)       # item 24

    def pod_end_step(self, i: int) -> None:
        """Opponent `i`'s end step, called by
        `opponents._pod_seat_round` (§0z132)."""
        deathreap_end_step(self, i)
        idol_step(self)                  # a token made on this turn, §0z399
        if i == max((k for k, o in enumerate(self.opponents) if o.alive),
                    default=-1):
            henge_life_tap(self)         # the last moment before you untap

    def pod_upkeep(self, i: int) -> None:
        """Opponent `i`'s upkeep (`opponents._pod_seat_round`, §0z179):
        rendmaw's two "at the beginning of EACH upkeep" cards, each copy in
        board order as `upkeep` takes them (§0z185, `rendmaw_seat_upkeeps`).
        A token made here is summoning-sick until your untap step."""
        YO.lignify_check(self)
        self.made_token_this_turn = False        # a new turn, for the Idol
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
        """`n` of opponent `o`'s creatures died
        (`opponents.kill_pod_bodies`). Three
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
        archers = self.count(ARCHER)
        if archers:
            # "another creature": any player's (§0z388).
            self.deal_pod_damage(3.0 * n * archers)
            self.m["archer_pod_drains"] += int(n) * archers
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
        if not EN.is_artifact(self, dead):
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
                    if EN.is_artifact(self, c) and c is not dead and pred(c)]
            if not pool:
                return
            best = max(pool, key=lambda c: c.mv)
            EN.remove_card(self.graveyard, best)
            self.hand.append(best)
            self.m["artifacts_returned"] += 1
            self.m[tag] = self.m.get(tag, 0) + 1

        if dead.name in ("Myr Retriever", "Junk Diver"):
            take(lambda c: True, "retriever_returns")

        # Look-back (603.10a): a Trawler dying with it still sees it, §0z400.
        if dead.name == "Scrap Trawler" or OPP.watching(self, "Scrap Trawler"):
            take(lambda c: c.mv < dead.mv, "trawler_returns")

    def power_of(self, perm: Permanent) -> int:
        if self.has("March of the World Ooze"):
            base = 6
        else:
            base = perm.base_p if perm.is_token else perm.card.power
        p = base + perm.counters + self.stampede_bonus + EN.swarmweaver_bonus(self, perm)
        p += liege_bonus(self, perm) + self.static_bonus(perm)
        p += AT.bonus(self, perm)[0]              # Skullclamp's +1/-1, §0z399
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
        turn with no attack all read the board 5/5 short (§0z188)."""
        if not self.has("Beastmaster Ascension"):
            return False
        return any(getattr(p, "quest", 0) >= 7 for p in self.board
                   if p.card.name == "Beastmaster Ascension")

    def toughness_of(self, perm: Permanent) -> int:
        if self.has("March of the World Ooze"):
            base = 6
        else:
            base = perm.base_t if perm.is_token else perm.card.toughness
        t = base + perm.counters + EN.swarmweaver_bonus(self, perm)
        t += self.stampede_bonus              # +X/+X, both halves (§0z400)
        t += liege_bonus(self, perm) + self.static_bonus(perm)
        t += AT.bonus(self, perm)[1]
        # Beastmaster Ascension: "+5/+5" -- the toughness half was missing
        # (§0z153, with the quest counters).
        if self.beast_on():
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
        if len(EN.card_types(self, card)) < 2:      # Biotransference, §0z117
            return
        n = 1 + sum(1 for p in self.board if p.card.name == "Roaming Throne")
        if not self.commander_cast:
            return                     # no Rendmaw on the battlefield, no trigger
        self.m["rendmaw_triggers"] += n
        self.goaded_birds(n)
        self.give_opponents_birds(n)

    def opponent_cast_on_your_turn(self, opp_index: int):
        """`opponents.countered` calls this when an opponent casts a spell
        during your turn (the hook `engine.BaseGame` declares). That spell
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
            EN.warden_hears(self, n=n)              # §0z401

    # ---- the turn's phases (BaseGame.take_turn, §0z328) ---------------
    EOT_STATE = ("stampede_bonus",)    # Overwhelming Stampede
    # No gates: a decided game plays its turn out, as this engine always did.
    TURN_GATES = frozenset()
    TURN_STATE = {"made_token_this_turn": False, "beast_active": False,
                  "stampede_bonus": 0, "creature_died_this_turn": False,
                  "noncreature_cast_this_turn": False}

    def turn_land_drops(self) -> int:
        return 1 + (1 if self.has("Dryad of the Ilysian Grove") else 0)

    def after_untap(self):
        # Diagnostic only: how many of Erebos's turns on the battlefield it is
        # actually a creature for. The whole point of the devotion clause is
        # that this is well below the number of turns it is out.
        for p in self.board:
            if p.card.name in DEVOTION_CONDITIONAL_CREATURES \
                    and EN.is_battlefield_creature(self, p):
                self.m["erebos_creature_turns"] += 1

    def turn_upkeep(self):
        YO.lignify_check(self)
        upkeep(self)
        empty_mana_pool(self)           # Davvol's {B} does not survive a step

    def turn_draw(self):
        if self.turn > 1 or self.cfg.get("on_the_draw", True):
            self.draw(1)

    def pod_pieces_window(self) -> None:
        """Haywire Mite at a piece of the loop an opponent is going off
        with, on the mana you held up (§0z347)."""
        haywire_mite(self, "pod")

    def turn_main1(self):
        idol_step(self)                 # an upkeep token: the card first, §0z399
        play_land(self)
        haywire_mite(self, "main")      # a target out: exiled, §0z347
        twitching_doll_sacrifice(self)  # sorcery speed, before anything taps it
        main_phase(self, precombat=True)  # anthems / pump only
        whip_of_erebos(self)            # sorcery speed, before the swing, §0z85
        steel_overseer(self)            # its tap, before the swing, §0z118
        grist_step(self)                # loyalty, §0z400

    def turn_combat(self):
        empty_mana_pool(self)
        combat(self)
        empty_mana_pool(self)

    def turn_main2(self):
        YO.lignify_check(self)
        activations(self)               # Skullclamp, Idol, sac outlets
        play_land(self)                 # second drop (Dryad) once we know our needs
        main_phase(self)                # deploy the rest postcombat
        grist_step(self)                # a Grist cast just now, §0z400
        idol_step(self)                 # the commander's Bird is a token too
        self.land_drops = self.turn_land_drops()    # a Dryad cast this turn
        EN.thomil_step(                 # Thomil, sorcery speed (§0z74)
            self, make_zombie=lambda: self.make_tokens(1, 2, 2, "Zombie"),
            make_lord=lambda: rendmaw_token(self, EN.lord_of_the_pit_card))
        if EN.late_land_main2(self) and late_land(self):  # drawn in main 2, §0z187
            main_phase(self)

    def turn_end(self):
        empty_mana_pool(self)
        end_step_outlets(self)          # draw outlets on leftover mana, §0z73
        boulder_end_step(self)          # Ballistic Boulder is sacrificed, §0z125
        EN.castle_locthwain(self, lambda c: pay_from(self, self.available_mana(), c))  # §0z115
        high_market(self)               # a free outlet, once a turn, §0z115
        elder_step(self)                # its sacrifice, at the end step, §0z83
        haywire_mite(self, "end")       # {G}, sacrifice, §0z347
        burnished_hart(self)            # {3}, sacrifice: two basics, §0z85
        shigeki(self)                   # {1}{G}, tap, bounce: dig four, §0z85
        whip_end_step(self)             # the Whip's creature is exiled, §0z85
        treasure_vault(self)            # spare mana into Treasures, §0z68
        erebos_shrink(self)             # {1}{B}, a token: -2/-1, §0z399
        idol_eldrazi(self)              # {8}, §0z400
        bow_of_nylea(self)              # {1}{G}, {T}, §0z400
        shigeki_channel(self)           # {X}{X}{G}{G}, §0z400
        idol_step(self)                 # last chance on your own turn

    def after_float(self):
        twitching_doll_nest(self)       # after the float metric: it is not spent
        deathreap_end_step(self)        # your end step, under pod_bodies
    # ---- combat (BaseGame.combat, §0z328 Stage 2.1) --------------------

    def combat_begins(self):
        herbie_surveil(self)        # "at the beginning of combat on your turn", §0z125

    def attack_candidates(self):
        # DEFENDER (702.3b) is the generated `_evasion.DEFENDER` (§0z125). No card
        # in the committed list has it, so the filter is the identity there.
        attackers = [p for p in self.board
                     if EN.is_battlefield_creature(self, p) and not p.tapped and not p.sick
                     and p.card.name not in DEFENDER
                     and not doll_stays_home(self, p) and not shigeki_stays_home(self, p)]
        return attackers

    def beast_quest_counters(self, attackers) -> None:
        """Beastmaster Ascension: "Whenever a creature you control attacks,
        you may put a quest counter" -- the counters STAY (§0z153); the old
        rule wanted seven attackers in one combat."""
        for p in self.board:
            if p.card.name == "Beastmaster Ascension":
                p.quest = getattr(p, "quest", 0) + len(attackers)
        self.beast_active = any(getattr(p, "quest", 0) >= 7 for p in self.board
                                if p.card.name == "Beastmaster Ascension")
        if self.beast_active:                   # §0z188's reach, counted
            self.m["beast_armed_combats"] += 1

    def declare_attackers(self, attackers):
        self.beast_quest_counters(attackers)

        attack_triggers(self, attackers)
        enters_attacking(self, attackers)          # Boulder, myriad: §0z125
        if self.has("The Swarmweaver"):
            self.m["swarmweaver_pumped"] += sum(EN.swarmweaver_bonus(self, p)
                                             for p in attackers)

        dmg = sum(self.power_of(p) for p in attackers)

        # Coat of Arms: "+1/+1 for each other creature ON THE BATTLEFIELD that
        # shares a type" — the opponents' Rendmaw Birds count too, so each of your
        # Birds is pumped by (your other Birds + every Bird they were handed).
        # Note this is symmetric: their Birds get the same bonus, which
        # goaded_combat does not currently price in.
        if self.has("Coat of Arms") and not self.cfg.get("coat_types", True):
            birds = sum(1 for p in attackers if "Bird" in p.card.name)
            opp_birds = sum(o.goaded_birds for o in OPP.living(self))
            dmg += birds * max(0, birds - 1 + opp_birds)

        # Ohran Frostfang: draw on connect. Since §0z153 (`frostfang_connect`)
        # one card per attacker that DEALT combat damage to a player, read off
        # `combat_hits` below; it drew per attacker, capped at five, before blocks.
        frostfang_hits = (self.has("Ohran Frostfang")
                          and self.cfg.get("frostfang_connect", True))
        if self.has("Ohran Frostfang") and not frostfang_hits:
            self.draw(min(len(attackers), 5))

        # opponents block: chump the biggest attackers first. `scale` carries the
        # Coat of Arms term above into opponents.combat_damage, which applies it
        # per attacker so its assignment plan and its resolution agree.
        combat_scale = None
        if self.cfg.get("derived_blocking", True):
            combat_scale = dmg / max(1e-9, sum(self.power_of(p) for p in attackers))
        else:
            dmg *= (1.0 - self.cfg.get("block_rate", 0.30))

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
            if OPP.taps_to_attack(self, p):       # vigilance, §0z186
                p.tapped = True
        self.dmg_now, self.scale_now, self.frostfang_now = dmg, combat_scale, frostfang_hits
        return attackers

    def combat_damage_step(self, attackers):
        dmg, combat_scale, frostfang_hits = self.dmg_now, self.scale_now, self.frostfang_now
        # One attack at the whole pod; `dmg` comes back BOUNDED at what could have
        # mattered. When derived_blocking is off there is no blocking model to
        # divide, so the flat haircut above is passed through as a lump.
        if combat_scale is not None:
            if frostfang_hits:
                self.combat_hits = []
            dmg = OPP.combat_damage(self, attackers, scale=combat_scale)
            if frostfang_hits:
                self.draw(len(self.combat_hits) * self.count("Ohran Frostfang"))
                self.m["frostfang_draws"] += len(self.combat_hits)
                self.combat_hits = None
        else:
            # derived_blocking=False is the legacy flat-haircut pod. It models no
            # blockers per defender, so there is nothing for the split to plan
            # against; it keeps the single swing, bounded by damage_single.
            OPP.record_dealt(self, attackers)
            dmg = OPP.damage_single(self, dmg)
        self.hits_now = []
        return dmg

    def end_of_combat(self, attackers, dmg):
        OPP.combat_lifelink(self, attackers)       # §0z309
        myriad_exile(self)                         # "at end of combat", §0z125
        self.record_combat(dmg)        # with `combat_damage`, which it lacked (§0z329)
        self.stamp_combat_lethal()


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
        g.make_tokens(1, 1, 2, "Spider", tags=("reach",))


def rendmaw_pod_casts_on(g) -> bool:
    """QUEUE ITEM 56 (§0z284, `rendmaw_pod_casts`, ON since §0z359): do
    Arasta of the Endless Web and March of the World Ooze hear the pod's OWN
    casts (`opponents.pod_cast`) in place of the flat stand-ins -- Arasta's
    per-round `opp_instant_rate` roll and both cards' counterspell hook?

    Off, the flat stand-ins run."""
    return (bool(g.cfg.get("rendmaw_pod_casts", True))
            and g.cfg.get("opponents", True))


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
    creature spell, so not one; any other
    card says it itself (§0z359).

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
        card = getattr(o, "cast_card", None)
        if card is not None and {"I", "S"} & set(card.types):
            g.m["arasta_pod_spiders"] += 1
            arasta_spider(g)


def token_doublings(g) -> int:
    """How many times a token creation is multiplied (§0z64). Primal Vigor:
    "If one or more tokens would be created, twice that many of those tokens
    are created instead." Parallel Lives: the same, for tokens under your
    control. Both are replacement effects and each doubles, so both is x4.
    `make_tokens` and `make_treasures` both read it -- one rule, one place."""
    return (2 if g.has("Primal Vigor") else 1) * \
        (2 if g.has("Parallel Lives") else 1)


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
    if not EN.is_battlefield_creature(g, perm):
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
    if g.exiled_instead_of_dying(perm) and g.exiled_if_it_leaves(perm):
        g.m["whip_exiled"] += 1        # "exile it instead" (§0z400)
        return
    back = g.m["vitality_returns"]
    if perm.card.is_creature:
        g.on_creature_death(1, perm)
    if not perm.is_token and g.m["vitality_returns"] == back:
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
    units = EN.available_mana(g)
    arbor_taps_once(units)
    held = vault_held(g)
    if held is not None:
        for i in range(len(units) - 1, -1, -1):
            if units.owners[i] is held:
                units.pop(i)
    # The Treasure's weight: FOREIGN, or the hand's demand for its colours
    # under `treasure_demand` (item 60, §0z334).
    n_t = getattr(g, "treasures", 0)
    w = EN.treasure_unit_weight(g, TREASURE_UNIT) if n_t else None
    for _ in range(n_t):
        units.append(TREASURE_UNIT)
        units.owners[-1] = TreasureMana(g)
        units.weights[-1] = w
    # Davvol's floating {B} (§0z74), after the Treasures. Zero without him.
    for _ in range(getattr(g, "davvol_float", 0)):
        units.append(frozenset({"B"}))
        units.owners[-1] = DavvolMana(g)
    # Culling Ritual's {B} or {G} for each permanent it destroyed (§0z118).
    for _ in range(getattr(g, "ritual_float", 0)):
        units.append(frozenset({"B", "G"}))
        units.owners[-1] = RitualMana(g)
    return units


def arbor_taps_once(units) -> None:
    """Dryad Arbor under Enduring Vitality is one permanent with two mana
    abilities and one {T}: one mana, of any colour (§0z400)."""
    at = [i for i, o in enumerate(units.owners)
          if getattr(getattr(o, "card", None), "name", None) == "Dryad Arbor"]
    if len(at) > 1:
        units.pop(min(at, key=lambda i: len(units[i])))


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
    units = EN.available_mana(g)
    x = len(units) // 2
    if x <= 0 or x * token_doublings(g) < g.cfg.get("vault_min_treasures", 4):
        vault.tapped = False
        return
    pay = EN.can_pay({"gen": 2 * x}, units)
    if pay is None:
        vault.tapped = False
        return
    g.pay_from({"gen": 2 * x}, units, pay)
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
    pay = EN.can_pay(cost, units)
    if pay is None:
        return False
    g.pay_from(cost, units, pay)
    for i in sorted(pay, reverse=True):
        units.pop(i)
    return True


def tap_treasures(units, pay) -> None:
    """Spend the Treasures among `pay` in a pool that is about to be POPPED
    rather than passed to `spend` -- Skullclamp's loop, which taps its land
    through `spend`'s count fallback and would otherwise leave a Treasure it
    had used on the pile."""
    owners = getattr(units, "owners", None) or []
    for i in pay:
        if i < len(owners) and isinstance(owners[i], TreasureMana):
            owners[i].tapped = True


def cost_after_reduction(g: Game, card: Card) -> dict:
    cost = dict(card.cost)
    if EN.is_artifact(g, card) and g.has("Foundry Inspector"):
        cost["gen"] = max(0, cost.get("gen", 0) - 1)
    if card.name == "The Great Henge":
        best = max([g.power_of(p) for p in g.board
                    if EN.is_battlefield_creature(g, p)] or [0])
        cost["gen"] = max(0, cost.get("gen", 0) - best)
    return cost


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
               ("The Meathook Massacre", "Cauldron of Essence", ARCHER))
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
    if not g.has("Ashnod's Altar"):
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
        if not OPP.own_wipe_castable(g, c):
            continue
        cost = cost_after_reduction(g, c)
        for k in range(1, len(fodder) + 1):
            if EN.can_pay(cost, units + [frozenset({"C"})] * (2 * k)) is None:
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
    pay = EN.can_pay(cost_after_reduction(g, card), units)
    if pay is None:
        g.m["altar_wasted"] += 1
        return None
    return (card, pay, None)


# Proft, Sinister Mastermind's Threshold count. A NAMED CONSTANT rather than
# a literal in the gate, so a mutation check can turn the rule off and prove
# the gate is what stops the card -- a check that cannot fail is worse than
# none, and the first version of that mutation set a flag nothing read.
PROFT_THRESHOLD = 7


def vitality_returns(g, perm) -> None:
    """ENDURING VITALITY: "When Enduring Vitality dies, if it was a creature,
    return it to the battlefield under its owner's control. It's an
    enchantment." (§0z400.) The mana ability stays."""
    if perm is None or perm.is_token or perm.card.name != "Enduring Vitality" \
            or "Creature" not in perm.card.types:
        return
    card = EN.turned(EN._replace(perm.card, types=frozenset({"Enchantment"})),
                     perm.card)
    g.board.append(Permanent(card=card, sick=True))
    g.m["vitality_returns"] += 1


def everywhere_is_land(g) -> None:
    """"a tapped colorless LAND token named Everywhere that is every basic
    land type" (§0z400): `engine.make_everywhere`'s token, made a land."""
    for p in g.board:
        if p.is_token and p.card.name == "Everywhere token" \
                and not p.card.is_land:
            g.board.recard(p, EN._replace(p.card, is_land=True,
                                          produces=frozenset("BGRUW")))
            g.m["everywhere_lands"] += 1


def play_land(g, drop=EN.play_land) -> None:
    """The land drop. A token a karoo returned to hand ceases to exist
    (704.5d)."""
    before = {id(p) for p in g.board}
    drop(g)
    g.hand[:] = [c for c in g.hand if c.name != "Everywhere token"]
    witchs_cottage(g, before)


def late_land(g) -> bool:
    """`engine.late_land_drop`, with `play_land`'s clean-up."""
    before = {id(p) for p in g.board}
    done = EN.late_land_drop(g)
    g.hand[:] = [c for c in g.hand if c.name != "Everywhere token"]
    witchs_cottage(g, before)
    return done


def witchs_cottage(g, before) -> None:
    """WITCH'S COTTAGE: "When this land enters untapped, you may put target
    creature card from your graveyard on top of your library." (§0z400.)"""
    for p in g.board:
        if p.card.name == "Witch's Cottage" and id(p) not in before \
                and not p.tapped:
            pool = [c for c in g.graveyard if c.is_creature]
            if not pool:
                return
            best = max(pool, key=lambda c: (c.priority, c.mv))
            EN.remove_card(g.graveyard, best)
            g.library.append(best)
            g.m["cottage_returns"] += 1


GRIST = "Grist, the Hunger Tide"
GRIST_KILLS = OPP.Reach(frozenset({"Creature", "Planeswalker"}), 1, 99, 0,
                        True, True, GRIST)


def grist_step(g) -> None:
    """GRIST, THE HUNGER TIDE, one loyalty ability a turn, as a sorcery
    (§0z400).

        +1  "Create a 1/1 black and green Insect creature token, then mill a
            card. If an Insect card was milled this way, put a loyalty counter
            on Grist and repeat this process."
        -2  "You may sacrifice a creature. When you do, destroy target
            creature or planeswalker."
        -5  "Each opponent loses life equal to the number of creature cards in
            your graveyard."

    THE POLICY: -5 when it kills somebody or loses each at least
    `grist_ult_min` (6); else -2 when a token can be spared for a piece worth
    a card; else +1, unless the library is down to the reserve."""
    for p in [p for p in g.board if p.card.name == GRIST]:
        if g.result is not None or p not in g.board or p.counters < 1:
            continue
        foes = OPP.living(g)
        n = sum(1 for c in g.graveyard if c.is_creature)
        ult = p.counters >= 5 and n > 0 and foes and (
            n >= g.cfg.get("grist_ult_min", 6) or any(o.life <= n for o in foes))
        spare = [q for q in g.board if q.is_token
                 and EN.is_battlefield_creature(g, q)]
        kill = (not ult and p.counters >= 2 and spare
                and OPP.pod_threats_on(g)
                and OPP.answer_target(g, GRIST_KILLS) is not None)
        if not (ult or kill) and len(g.library) <= \
                g.cfg.get("decking_reserve", 5):
            continue
        if not EN.walker_ready(g, p):
            continue
        if ult:
            p.counters -= 5
            g.deal_pod_damage(float(n * OPP.pod_size(g)))
            g.m["grist_ults"] += 1
        elif kill:
            p.counters -= 2
            rendmaw_sacrifice(g, min(spare, key=lambda q: (
                getattr(q, "goaded", False), g.power_of(q))))
            g.m["grist_kills"] += OPP.answer_pieces(g, GRIST, GRIST_KILLS)
        else:
            p.counters += 1
            while True:
                g.make_tokens(1, 1, 1, "Insect")
                g.m["grist_insects"] += 1
                if not g.library:
                    break
                card = g.library.pop()
                g.graveyard.append(card)
                g.m["grist_milled"] += 1
                if "Insect" not in CREATURE_SUBTYPES.get(card.name, ()):
                    break
                p.counters += 1
        EN.walker_dies_at_zero(g, p)


def gearhulk_moves(g, had) -> None:
    """VERDUROUS GEARHULK: its counters go on creatures. `engine.run_etb` asks
    the type line, so an impending Overlord or a Grist could take them: they
    move to your best creature on the battlefield (§0z400)."""
    wrong = [p for p in g.board if p.counters > had.get(id(p), 0)
             and not EN.is_battlefield_creature(g, p)]
    mine = [p for p in g.board if EN.is_battlefield_creature(g, p)]
    for p in wrong:
        n = p.counters - had.get(id(p), 0)
        p.counters -= n
        if mine:
            max(mine, key=lambda q: (OPP.flying_of(g, q),
                                     g.power_of(q))).counters += n


def etb(g, perm) -> None:
    """A creature or other permanent of yours enters: `engine.run_etb`, plus
    PYGMY KAVU's Birds -- "draw a card for each black creature your opponents
    control", and the Birds Rendmaw gave them are black (§0z400)."""
    if perm.card.name == GRIST:
        # A planeswalker here, whatever brought it (§0z400): loyalty 3.
        perm.impending, perm.counters = NEVER, 3
    had = {id(p): p.counters for p in g.board}
    EN.run_etb(g, perm)
    if perm.card.script == "gearhulk":
        gearhulk_moves(g, had)
    everywhere_is_land(g)
    if perm.card.name == "Pygmy Kavu":
        n = int(sum(o.goaded_birds for o in OPP.living(g)) + 1e-9)
        if n:
            g.draw(n)
            g.m["kavu_bird_draws"] += n


def main_phase(g: Game, precombat: bool = False):
    """Greedy: repeatedly cast the highest-priority affordable spell.

    In the precombat main we only deploy effects that raise *this turn's*
    damage (anthems, pump, P/T setters). Everything else waits for the
    postcombat main so it does not tap creatures out of the attack. Rendmaw
    Birds enter tapped and summoning sick, so there is almost never a reason
    to deploy a body before combat.
    """
    while True:
        units = g.available_mana()
        # commander first once affordable
        if not g.commander_cast and not precombat:
            ccost = g.commander_cost()
            pay = EN.can_pay(ccost, units)
            if pay is not None:
                g.pay_from(ccost, units, pay)
                idx = g.spells_this_turn
                g.spells_this_turn += 1
                biotransference_cast(g, g.commander)     # a cast, §0z400
                if OPP.countered(g, g.commander, idx):
                    g.commander_countered()
                    continue
                perm = Permanent(card=g.commander, sick=True)
                g.board.append(perm)
                davvol_trigger(g, perm)                      # §0z74
                g.commander_cast = True
                g.m["spells_cast"] += 1
                etb(g, perm)             # The Great Henge sees it, §0z400
                # ROAMING THRONE doubles this trigger as it does the play
                # trigger (§0z153, `throne_etb`): "a triggered ability of
                # another creature you control of the chosen type".
                n = 1 + (sum(1 for p in g.board
                             if p.card.name == "Roaming Throne")
                         if g.cfg.get("throne_etb", True) else 0)
                g.goaded_birds(n)                             # ETB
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
            if not OPP.own_wipe_castable(g, c):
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
            # NO TARGET, NO CAST (601.2c, §0z382): both resolved as blanks.
            if c.name == "Reap" and len(reap_picks(g)) < g.cfg.get(
                    "reap_min", 1):
                continue
            if c.name == "Lignify" and YO.lignify_target(g) is None:
                continue
            if (c.name == "The Meathook Massacre"
                    and g.cfg.get("meathook_x", True)):            # §0z248, ON
                # ITEM 45: its X chosen, and its ETB modelled on both sides
                # (`meathook_etb`). From X = 0, not the old fixed 2: the
                # rule may want less (`meathook_x_ok`).
                base = cost_after_reduction(g, c)
                x = EN.largest_x(c, base, units, ok=lambda x: meathook_x_ok(g, x),
                              floor=0)
                if x is not None:
                    options.append((c, None, None))
                    mode_cost[id(c)] = EN.x_cost(c, base, x)
                    xs[id(c)] = x
                continue
            # ALTERNATIVE COSTS, through the shared chooser (§1b / §0z20).
            # A card is not one cost: Impending deploys Overlord of the
            # Hauntwoods for {1}{G}{G} instead of {3}{G}{G}, at the price of
            # it being a noncreature enchantment for four turns.
            # Only the card cast is priced (§0z149): the option carries None
            # and `pay_of` builds the payment of the one picked.
            mode = EN.choose_mode_cost(c, cost_after_reduction(g, c), units,
                                       g=g)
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
            return EN.cast_rank(g, item[0])

        # An Altar-enabled pick has no mode cost to price, so the lookahead
        # sits that iteration out.
        pay_of = EN.lazy_pay_of(mode_cost, units)
        if all(id(it[0]) in mode_cost for it in options):
            pick = EN.lookahead_pick(
                g, options, units, rank,
                cost_of=lambda it: mode_cost[id(it[0])], pay_of=pay_of)
        else:
            pick = max(options, key=rank)
        card, alt_tag, pay = pick[0], pick[2], pay_of(pick)
        g.pay_from(pay.cost, units, pay)
        if id(card) in xs:
            g.m["x_spells_paid"] += 1       # item 45: paid, countered or not
        if alt_tag == "graveyard":
            wickerfolk_additional_costs(g, card)     # §0z125
        elif alt_tag == "escape":
            woe_strider_escape_costs(g, card)        # §0z227
        else:
            EN.remove_card(g.hand, card)

        idx = g.spells_this_turn
        g.spells_this_turn += 1
        if not card.is_creature:
            g.noncreature_cast_this_turn = True     # H.E.R.B.I.E., §0z125
        biotransference_cast(g, card)        # a CAST trigger, §0z117
        if OPP.countered(g, card, idx):
            g.spell_countered(card)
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
        if card.name == "Reap":
            for c in reap_picks(g):
                EN.remove_card(g.graveyard, c)
                g.hand.append(c)
                g.m["reaped"] += 1
        if card.script == "repast":
            # Revitalizing Repast: "put a +1/+1 counter on target creature. It
            # gains indestructible until end of turn." The counter is permanent
            # and is modelled; the indestructible half is not, because this
            # engine cannot hold an instant up for a removal spell it does not
            # see coming. Its number is therefore a floor.
            targets = [p for p in g.board if p.card.is_creature]
            if targets:
                max(targets, key=g.power_of).counters += EN.plus_counters(g, 1)
        if card.script == "stampede":
            # +X/+X and trample until end of turn, X = greatest power you
            # control. The trample is `opponents.trample_of` reading
            # `stampede_bonus` (§0z92). In a deck that goes this wide it is a finisher, and the
            # engine was previously casting it for literally no effect.
            g.stampede_bonus += max([g.power_of(p) for p in g.board
                                     if EN.is_battlefield_creature(g, p)] or [0])
        if "Creature" in card.types or "Artifact" in card.types or \
           "Enchantment" in card.types or "Planeswalker" in card.types:
            perm = Permanent(card=card, sick=True,
                             base_p=card.power, base_t=card.toughness)
            if alt_tag == "impending":
                perm.impending = g.turn + 4
            elif (card.name in STACK_ONLY_CREATURES
                  and g.cfg.get("battlefield_creature_types", True)):
                perm.impending = NEVER
            EN.enter_loyalty(perm)          # Thomil (§0z74); no-op otherwise
            if card.name == "Lignify" and not YO.lignify(g, perm):
                g.graveyard.append(card)    # no target left, or its ward
                continue
            if alt_tag == "escape":
                # "This creature escapes with two +1/+1 counters on it."
                perm.counters += EN.plus_counters(g, 2)
            g.board.append(perm)
            davvol_trigger(g, perm)      # §0z74
            etb(g, perm)
            if id(card) in xs:
                meathook_etb(g, card, xs[id(card)])
        else:
            g.graveyard.append(card)


def black_permanents(g, o) -> int:
    """Opponent `o`'s black permanents: its creatures, its other permanents,
    and the black Birds Rendmaw gave it."""
    return (sum(b.black for b in OPP.pod_bodies(g, o))
            + sum(p.card is not None and "B" in p.card.quality
                  for p in o.perms) + int(o.goaded_birds + 1e-9))


def reap_picks(g) -> list:
    """REAP (§0z382; Scryfall 2026-12-25): "Return up to X target cards from
    your graveyard to your hand, where X is the number of black permanents
    target opponent controls as you cast this spell." The opponent with the
    most, and the cards a tutor would take, best first. Reap itself is on the
    stack, not in the graveyard. `reap_min`: how many make it worth casting."""
    x = max((black_permanents(g, o) for o in OPP.living(g)), default=0)
    pool = [c for c in g.graveyard if not c.is_land]
    out = []
    while pool and len(out) < x:
        best = EN.want_best(g, pool)
        if best is None:
            break
        EN.remove_card(pool, best)
        out.append(best)
    return out


def meathook_x_ok(g, x) -> bool:
    """THE MEATHOOK MASSACRE'S X (item 45, §0z248; the owner, 2026-11-22):
    the largest X the mana affords that kills NO non-token creature of yours
    -- the commander included -- since "each creature gets -X/-X" is your
    board too. A token of toughness X or less dies to it, and is counted as
    the drain it is (Meathook sees it die). THE JUDGEMENT, said out loud:
    every token is spent for X, and the mana past the pod's toughest body
    buys nothing but more of them."""
    return not any(EN.is_battlefield_creature(g, p) and not p.is_token
                   and g.toughness_of(p) <= x for p in g.board)


def meathook_etb(g, card, x) -> None:
    """"When The Meathook Massacre enters, each creature gets -X/-X until
    end of turn." (Scryfall, 2026-11-22.) Item 45, §0z248, `meathook_x`.

    The pod's side the way Massacre Wurm's -2/-2 is (`minus_two_pod`):
    every body of toughness X or less dies, each a death
    event (Meathook's "you gain 1", Blood Artist), (`wipe_permanents`,
    scope "minus_x"). Your side: each
    creature of toughness X or less dies in ONE event (`simultaneous`, CR
    603.10a) -- -X/-X is not destruction, so indestructible never saves
    (`destroy(..., destroys=False)`) -- and Meathook, on the battlefield,
    drains for each. The survivors' smaller toughness until end of turn is
    not modelled, as for the Wurm."""
    g.m["meathook_x_casts"] += 1
    g.m["meathook_x"] += x
    if x <= 0:
        return
    OPP.wipe_permanents(g, card, scope="minus_x", x=x)
    for o in OPP.living(g):
        g.m["meathook_pod_killed"] += OPP.kill_pod_bodies(
            g, o, lambda b: b.toughness <= x)
        if x >= 2:                                # the Birds are 2/2, §0z400
            g.m["meathook_pod_killed"] += OPP.kill_birds(g, o)
    victims = [p for p in g.board if EN.is_battlefield_creature(g, p)
               and g.toughness_of(p) <= x]
    with OPP.simultaneous(g):
        for p in victims:
            if OPP.destroy(g, p, destroys=False):
                g.m["meathook_own_killed"] += 1


def doll_stays_home(g, p: Permanent) -> bool:
    """`doll_policy` "nest" (the default): the Doll is a nest, not an
    attacker. Under "attack" it swings like any creature and grows only when
    something taps it for mana -- which, measured, was 0.03 counters a game,
    because mana creatures are tapped last. (§0z58)"""
    return (p.card.name == "Twitching Doll"
            and g.cfg.get("doll_policy", "nest") == "nest")


def shigeki_stays_home(g, p: Permanent) -> bool:
    """Shigeki's ability needs {T} at your end step, so it does not attack
    -- a 1/3 into the pod is worth less than a
    land a turn. Its first smoke run fired the ability ZERO times, because
    the attack-with-everything policy had always tapped it first: §0z58's
    Twitching Doll, again (§0z85)."""
    return p.card.name == "Shigeki, Jukai Visionary"


def henge_life_tap(g) -> None:
    """The Great Henge untapped as your untap step nears: tapped for its 2
    life (§0z400), the mana unused."""
    for p in g.board:
        if p.card.name == "The Great Henge" and not p.tapped:
            p.tapped = True
            EN.on_mana_tap(g, p)


def twitching_doll_nest(g):
    """End of your turn: an untapped, non-sick Doll taps for mana nobody
    spends, for the counter. It untaps in your untap step, so this costs
    nothing but the mana it would not have made anyway. (§0z58)"""
    if g.cfg.get("doll_policy", "nest") != "nest":
        return
    for p in g.board:
        if p.card.name == "Twitching Doll" and not p.tapped and not p.sick:
            p.tapped = True
            EN.on_mana_tap(g, p)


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
        n = p.nest + max(0, p.counters)        # "for each counter", §0z400
        g.board.remove(p)
        g.on_creature_death(1, p)
        g.graveyard.append(p.card)
        g.artifact_died(p.card)
        g.make_tokens(n, 2, 2, "Spider", tags=("reach",))
        g.m["doll_sacrifices"] += 1
        g.m["doll_spiders"] += n


def steel_overseer(g) -> None:
    """STEEL OVERSEER: "{T}: Put a +1/+1 counter on each artifact creature
    you control." A TAP ability (§0z118): it needs an untapped Overseer that
    has been yours since your turn began, and an Overseer that activates does
    not attack. It ran free after combat, so it did both every turn. Now it
    activates BEFORE combat -- the counters swing this turn, and a 1/1 attack
    is worth less than a counter on every artifact creature -- and the tap is
    what keeps it home."""
    for o in [p for p in g.board if p.card.name == "Steel Overseer"]:
        if o.tapped or o.sick or o not in g.board:
            continue
        o.tapped = True
        g.m["overseer_activations"] += 1
        for p in g.board:
            if EN.is_artifact(g, p.card) and p.card.is_creature:
                p.counters += EN.plus_counters(g, 1)


def rendmaw_seat_upkeeps(g) -> bool:
    """Do rendmaw's "at the beginning of EACH upkeep" cards (Tendershoot
    Dryad, Ophiomancer) trigger AT each opponent's upkeep, inside the pod's
    seat round (§0z184 finding 4, §0z185; `rendmaw_seat_upkeeps`)? Only under
    the seat order; the old round has no opponent upkeeps to hang them on."""
    return (g.cfg.get("opponents", True)
            and g.cfg.get("rendmaw_seat_upkeeps", True))


def ophiomancer_snake(g) -> bool:
    """Ophiomancer: "At the beginning of each upkeep, if you control no
    Snakes, create a 1/1 black Snake creature token with deathtouch."
    "Snakes" is ANY Snake -- Sakura-Tribe Elder and Shigeki are Snakes by
    their type line (§0z153). True when one was made."""
    snakes = any("Snake" in EN.creature_types(g, x) for x in g.board
                 if EN.is_battlefield_creature(g, x))
    if not snakes:
        g.make_tokens(1, 1, 1, "Snake", tags=("deathtouch",))
    return not snakes


def tendershoot_saprolings(g, n) -> None:
    """Tendershoot Dryad's upkeep trigger, `n` times at once: `n` 1/1
    Saprolings. Ascend's +2/+2 is a static (`Game.static_bonus`, §0z400)."""
    g.make_tokens(n, 1, 1, "Saproling")
    g.blessed()


ARCHER = "Poison-Tip Archer"
LIEGE = "Creakwood Liege"

# The colours of every creature token this engine makes, from each maker's
# text, and of every kind the pod's removal gives you (`pod_gifts`: Beast
# Within's Beast); the empty string is colourless. `creature_colours` raises on
# a token that is not here, and `tests/test_screen_leaders.py` reads every
# maker and every gift for one. A "Bird" is Rendmaw's black one: Swan Song's
# and Ravenform's blue ones share its name, a ceiling of one body.
TOKEN_COLOURS = {
    "Bird": "B", "Zombie": "B", "Snake": "B", "Faerie": "B", "Necron": "B",
    "Dalek Squadron": "B", "Insect": "BG", "Worm": "BG", "Horror": "BG",
    "Saproling": "G", "Spider": "G", "Elephant": "G", "Plant": "G",
    "Goat": "W", "Wurm": "", "Ballistic Boulder": "",
    "Beast": "G", "Ape": "G", "Frog": "G", "Ox": "G", "Human": "W",
    "Elemental": "UR", "Salamander": "U", "Shapeshifter": "", "Golem": "",
    # A keyword's (§0z393). The Spirit is endure's; afterlife's is black too.
    "Eldrazi": "", "Army": "B", "Spirit": "W", "Servo": "", "Warrior": "R", "Phyrexian Germ": "B",
    "Rebel": "R", "Hero": "",
}


def creature_colours(perm):
    """A creature's colours: a card's (or a copy's) by its mana cost, Dryad
    Arbor's by its colour indicator ("green"), a token's by its maker."""
    card = perm.card
    if not card.is_creature:
        return ""                 # a land or Treasure somebody asked about
    if card.name == "Dryad Arbor":
        return "G"
    if card.name.startswith("Stolen "):
        return ""                 # what you stole (`pod_theft`): not kept
    if perm.is_token and not card.cost:
        if not {"white", "black"}.isdisjoint(card.tags):      # embalmed, §0z393
            return "B" if "black" in card.tags else "W"
        if card.name in KEYWORDS:
            return ""                                         # a copy, no cost
        return TOKEN_COLOURS[card.name.removesuffix(" token")]
    return EN.colours_of(card)


def liege_bonus(g, perm) -> int:
    """CREAKWOOD LIEGE (candidate, §0z388): "Other black creatures you control
    get +1/+1. Other green creatures you control get +1/+1." A black and
    green creature gets both."""
    n = g.count(LIEGE)
    if not n:
        return 0
    n -= perm.card.name == LIEGE
    if not n:
        return 0
    cols = creature_colours(perm)
    return n * (("B" in cols) + ("G" in cols))


def drains_out(g) -> bool:
    """Is a card out that makes a death worth manufacturing? Blood Artist and
    The Meathook Massacre as before, and Poison-Tip Archer (§0z388)."""
    return (g.has("Blood Artist") or g.has("The Meathook Massacre")
            or g.has(ARCHER))


def upkeep(g: Game):
    # Lord of the Pit (Thomil's -5, §0z74): mandatory, first.
    EN.lord_of_the_pit_upkeep(g, lambda p: rendmaw_sacrifice(g, p))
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
            # was defensible -- your life total was inert -- but pod v3 made
            # life decide roughly a third of them, and this card pays every
            # upkeep from the turn it lands, so it was the largest uncosted
            # drawback in any list and
            # its +0.0205 (Rendmaw's #5 card) was a ceiling.
            #
            # Charged here rather than tracked as a counter, because
            # `opponents.life_check` reads `your_life` and is where the loss
            # check lives.
            g.make_tokens(1, 1, 1, "Faerie")
            g.your_life -= 1
            g.m["life_lost_to_own_cards"] += 1
        elif p.card.name == LIEGE:
            # "At the beginning of your upkeep, you may create a 1/1 black and
            # green Worm creature token." (§0z388)
            g.m["liege_worms"] += len(g.make_tokens(1, 1, 1, "Worm"))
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
    # Arasta: opponents cast instants/sorceries at some rate. Counterspells
    # are NOT in this roll: they are real events, and reach Arasta through
    # `Game.opponent_cast_on_your_turn` (§0z47). Under `rendmaw_pod_casts`
    # (item 56) the pod's own casts replace the roll (`pod_cast_heard`).
    if g.has("Arasta of the Endless Web"):
        if rendmaw_pod_casts_on(g):
            g.m["arasta_rolls_replaced"] += 1      # the identity's reach
        elif EN.crn_random(g, "arasta") < g.cfg.get("opp_instant_rate", 0.8):
            arasta_spider(g)


def idol_step(g) -> None:
    """IDOL OF OBLIVION: "{T}: Draw a card. Activate only if you created a
    token this turn." (§0z399.) It TAPS, so once per untap step, on whichever
    turn makes the first token -- the pod's too (Tendershoot, Ophiomancer,
    March's Elephants). It was asked once, before the postcombat main phase:
    the commander's own Bird, the usual token, was made after it. Asked at
    the points where nothing is mid-loop over the hand. Its {8}
    ability is `idol_eldrazi`."""
    if not g.made_token_this_turn or g.result is not None:
        return
    for p in g.board:
        if p.card.name == "Idol of Oblivion" and not p.tapped \
                and len(g.library) > 1:
            p.tapped = True
            g.draw(1)
            g.m["idol_draws"] += 1


def erebos_shrink(g) -> None:
    """EREBOS: "{1}{B}, Sacrifice another creature: Target creature gets -2/-1
    until end of turn." (§0z399; said to be model-blind when the pod's board
    was a count.) With his own trigger it is a card for {1}{B}, 2 life and a
    token, so THE POLICY is Dockside Chef's: once a turn, at the end step, a
    token of power 2 or less that has stood a turn, on spare mana. The target
    is the dearest toughness-1 creature of the pod's; any creature will do."""
    if not g.has("Erebos, Bleak-Hearted") or g.result is not None \
            or g.your_life - 2 < g.cfg.get("erebos_life_floor", 10) \
            or not g.cfg.get("erebos_shrink", True):
        return
    chaff = AT.carrier_first(g, [p for p in g.board if p.is_token
                              and p.card.is_creature and not p.sick
                              and g.power_of(p) <= 2])
    if len(g.library) <= 3 or not chaff \
            or not pay_from(g, g.available_mana(), {"gen": 1, "B": 1}):
        return
    rendmaw_sacrifice(g, chaff[0])
    g.m["erebos_shrinks"] += 1
    found = [(b.mv, -i, k, o) for i, o in enumerate(g.opponents) if o.alive
             for k, b in enumerate(OPP.pod_bodies(g, o))
             if b.ward is None and b.toughness - OPP.marked_on(g, b) <= 1
             and OPP.aimable(g, b, "Erebos, Bleak-Hearted")]
    if found:
        _mv, _i, k, o = max(found, key=lambda f: f[:3])
        OPP.kill_pod_bodies(g, o, OPP.at_places({k}))
        g.m["erebos_kills"] += 1


def activations(g: Game):
    """Post-main engine activations that consume leftover mana."""
    units = g.available_mana()

    # Skullclamp: {1} equip a 1-toughness creature -> it dies -> draw 2.
    if g.has("Skullclamp"):
        if any(p.card.is_creature and g.toughness_of(p) == 1 for p in g.board):
            g.m["fodder_turns"] += 1
        for _ in range(g.cfg.get("clamp_cap", 4)):
            fodder = [p for p in g.board
                      if p.card.is_creature and g.toughness_of(p) == 1]
            if not fodder or not units:
                break
            pay = EN.can_pay({"gen": 1}, units)
            if pay is None:
                break
            tap_treasures(units, pay)
            for i in sorted(pay, reverse=True):
                units.pop(i)
            g.m["clamp_activations"] += 1
            victim = min(fodder, key=lambda p: g.power_of(p))
            rendmaw_sacrifice(g, victim)
            g.draw(2)
            g.pay_from({"gen": 1}, [frozenset({"C"})], [0])

    idol_step(g)

    # Steel Overseer's activation is `steel_overseer` (§0z118); the old free
    # one after combat went with its switch (§0z335).

    # Baba Lysaga: {T}, sac up to three permanents. Needs 3+ CARD TYPES among
    # them -- which is exactly what this deck is made of, so the check is
    # whether three distinct type-sets are available, not just three bodies.
    baba = next((p for p in g.board if p.card.name == "Baba Lysaga, Night Witch"
                 and not p.tapped and not p.sick), None)
    if baba is not None:                         # "{T}, Sacrifice ..."
        fodder = [p for p in g.board
                  if not p.card.is_land and p.card is not g.commander
                  and p.card.name != "Baba Lysaga, Night Witch"]
        chosen, seen = [], set()
        for p in sorted(fodder, key=lambda p: (p.is_token is False,
                                               g.power_of(p))):
            new = EN.card_types(g, p.card) - seen
            if new or len(chosen) < 3:
                chosen.append(p)
                seen |= EN.card_types(g, p.card)
            if len(chosen) == 3:
                break
        if len(seen) >= 3 and len(chosen) == 3:
            baba.tapped = True
            for p in chosen:
                rendmaw_sacrifice(g, p)
            g.deal_pod_damage(9.0)      # each of 3 opponents loses 3
            g.your_life += 3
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
            pay = EN.can_pay({"gen": 1, "B": 1, "G": 1}, units)
            if pay is not None:
                g.pay_from({"gen": 1, "B": 1, "G": 1}, units, pay)
                for i in sorted(pay, reverse=True):
                    units.pop(i)
                victim = min(fodder, key=lambda p: g.power_of(p))
                rendmaw_sacrifice(g, victim)   # a card goes to the graveyard
                best = max(pool, key=lambda c: c.power)
                EN.remove_card(g.graveyard, best)
                perm = Permanent(card=best, sick=True,
                                 base_p=best.power, base_t=best.toughness)
                g.board.append(perm)
                davvol_trigger(g, perm)                      # §0z74
                etb(g, perm)
                g.m["cauldron_reanimations"] += 1

    # Ashnod's Altar: sacrifice spare tokens for mana. Modelled conservatively
    # (only genuine excess) because the real value here is not the mana but the
    # deaths it manufactures for Blood Artist and The Meathook Massacre.
    # Only sacrifice when the deaths are actually worth something. The mana the
    # Altar produces arrives after the main phase in this engine and so cannot
    # be spent; modelling the cost without the benefit made it look like a bad
    # card, which was a bug in the model, not a finding about the card.
    if (g.has("Ashnod's Altar") or woe_strider_outlet(g)) and drains_out(g):
        # `altar_fodder` is the shared definition of "which creatures are
        # expendable", also used by main_phase's mana step (§0z20). Called
        # with no `units` here because this path is post-main and taps
        # nothing: the selection is identical to what this block did inline.
        # WHICH tokens is `altar_death_victims` (item 51, §0z233): "lethal"
        # by default; "two" is the old rule exactly.
        woe_only = not g.has("Ashnod's Altar")
        for p in altar_death_victims(g):
            g.board.remove(p)
            g.on_creature_death(1, p)
            g.m["death_step_sacs"] += 1
            if woe_only:
                g.m["woe_strider_sacs"] += 1
                EN.scry(g, 1)          # "Sacrifice another creature: Scry 1."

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

    if early:
        chef_and_backwoods(g, units)


BOW = "Bow of Nylea"


def bow_target(g):
    """(opponent, body) a Bow's 2 damage kills: its dearest flier of toughness
    2 or less left, else a goaded Bird (body None). None if no flier dies."""
    found = [(b.mv, -i, k, o) for i, o in enumerate(g.opponents) if o.alive
             for k, b in enumerate(OPP.pod_bodies(g, o))
             if "flying" in b.kw and b.toughness - OPP.marked_on(g, b) <= 2
             and not OPP.hardy_body(b) and OPP.aimable(g, b, BOW)]
    if found:
        _mv, _i, k, o = max(found, key=lambda f: f[:3])
        return o, k
    o = max((o for o in OPP.living(g) if o.goaded_birds >= 1),
            key=lambda o: o.goaded_birds, default=None)
    return None if o is None else (o, None)


def bow_of_nylea(g) -> None:
    """BOW OF NYLEA: "{1}{G}, {T}: Choose one -- Put a +1/+1 counter on target
    creature. / 2 damage to target creature with flying. / You gain 3 life. /
    Put up to four target cards from your graveyard on the bottom of your
    library." (§0z400.) THE POLICY, at your end step on mana left: the library
    nearly out, refill it; else kill a flier; else 3 life at `bow_life` (12)
    or less; else the counter on your biggest creature."""
    bow = next((p for p in g.board if p.card.name == BOW and not p.tapped),
               None)
    if bow is None or g.result is not None:
        return
    refill = len(g.library) <= g.cfg.get("decking_reserve", 5) and g.graveyard
    target = None if refill else bow_target(g)
    low = g.your_life <= g.cfg.get("bow_life", 12)
    mine = [p for p in g.board if EN.is_battlefield_creature(g, p)]
    if not (refill or target or low or mine):
        return
    if not pay_from(g, g.available_mana(), {"gen": 1, "G": 1}):
        return
    bow.tapped = True
    if refill:
        back = sorted(g.graveyard, key=lambda c: (c.priority, c.mv),
                      reverse=True)[:4]
        for c in back:
            EN.remove_card(g.graveyard, c)
        g.library[:0] = back
        g.m["bow_refills"] += 1
    elif target:
        o, k = target
        if k is None:
            OPP.kill_birds(g, o, 1)
        else:
            OPP.kill_pod_bodies(g, o, OPP.at_places({k}))
        g.m["bow_kills"] += 1
    elif low:
        g.your_life += 3
        g.m["bow_life"] += 3
    else:
        max(mine, key=g.power_of).counters += EN.plus_counters(g, 1)
        g.m["bow_counters"] += 1


def idol_eldrazi(g) -> None:
    """IDOL OF OBLIVION: "{8}, {T}, Sacrifice this artifact: Create a 10/10
    colorless Eldrazi creature token." (§0z400.) At your end step, on eight
    mana nothing else used."""
    idol = next((p for p in g.board if p.card.name == "Idol of Oblivion"
                 and not p.tapped), None)
    if idol is None or g.result is not None \
            or not pay_from(g, g.available_mana(), {"gen": 8}):
        return
    g.board.remove(idol)
    g.graveyard.append(idol.card)
    g.artifact_died(idol.card)
    g.make_tokens(1, 10, 10, "Eldrazi")
    g.m["idol_eldrazi"] += 1


def resolve_wipe_spell(g, card) -> None:
    """A `wipe`-tagged spell resolves in rendmaw's main phase. A PERMANENT
    one is an enters trigger (Massacre Wurm's -2/-2), and its source is on
    the battlefield when the trigger resolves -- so its own "whenever a
    creature an opponent controls dies" sees the deaths it causes. This
    engine resolves the sweep before the permanent joins `g.board`, so the
    source is named in `g.etb_source` for the length of the sweep, and
    `on_pod_creature_deaths` counts it (item 24, change 1)."""
    g.etb_source = card if card.is_permanent else None
    try:
        OPP.resolve_own_wipe(g, spare_own="onesided" in card.tags, card=card)
    finally:
        g.etb_source = None


def main_phase_may_cast(g, card) -> bool:
    """False for a card only its own outlet may cast (§0z73)."""
    return not (card.name == "Village Rites"
                and g.cfg.get("sac_outlets_pay", True))


def outlets_early(g) -> bool:
    """Do the sacrifice outlets run inside `activations` (before the
    postcombat main phase) this game? See `activations`. (§0z73)"""
    return (not g.cfg.get("sac_outlets_pay", True)
            or g.cfg.get("sac_outlets_timing", "end") == "main")


def haywire_mite(g, when) -> None:
    """HAYWIRE MITE (§0z347): "When this creature dies, you gain 2 life"
    (`Game.on_creature_death`) and "{G}, Sacrifice this creature: Exile
    target noncreature artifact or noncreature enchantment."

    THE PILOT'S RULE: it exiles what is worth a card (`answer_target`) when it
    sees one -- in main phase 1, before the turn's mana goes ("main"), or at
    your end step -- and a piece of a combo going off ("pod"). `mite_policy`
    "off" keeps the body."""
    if (g.cfg.get("mite_policy", "pieces") == "off"
            or not OPP.pod_threats_on(g)):
        return
    reach, cost = OPP.ABILITY_ANSWERS["Haywire Mite"], {"G": 1}
    for p in [p for p in g.board if p.card.name == "Haywire Mite"]:
        pick = (OPP.W.target_now(g, reach, cost) if when == "pod"
                else OPP.answer_target(g, reach))
        if pick is None:
            return
        if not g.pay(cost):
            return
        rendmaw_sacrifice(g, p)              # a cost, paid first (602.2b)
        g.m["mite_exiles"] += 1
        g.m[f"mite_exiles_{when}"] += 1
        if when == "pod":
            o, k = pick
            if OPP.pay_ward(g, OPP.aimed(o, k)):
                OPP.remove_threat_piece(g, o, k)
        else:
            OPP.ability_answers(g, "Haywire Mite")


def burnished_hart(g) -> None:
    """Burnished Hart: "{3}, Sacrifice this creature: Search your library for
    up to two basic land cards, put them onto the battlefield tapped, then
    shuffle." (Scryfall, 2026-09-29; §0z85.) It was a 2/2 with a cast-order
    tag. POLICY: at your end step, on mana the turn left, while a basic is
    left to find -- the Elder's policy, and the Vault's mana (§0z68)."""
    for p in [p for p in g.board if p.card.name == "Burnished Hart"]:
        if not any(c.is_land and c.name in BASIC_LANDS for c in g.library):
            return
        units = g.available_mana()
        if not pay_from(g, units, {"gen": 3}):
            return
        rendmaw_sacrifice(g, p)      # aristocrats, graveyard, recursion
        EN.fetch_basics(g, 2)
        g.m["hart_sacrifices"] += 1


def shigeki(g) -> None:
    """Shigeki, Jukai Visionary: "{1}{G}, {T}, Return Shigeki to its owner's
    hand: Reveal the top four cards of your library. You may put a land card
    from among them onto the battlefield tapped. Put the rest into your
    graveyard." (Scryfall, 2026-09-29; §0z85.) A 1/3 with nothing until now.

    POLICY: at your end step, once it can tap, on the turn's leftover mana,
    while the library holds more than `shigeki_min_library` (15) cards --
    four cards a use is a decking clock (§0z42). The main phase recasts it
    from hand like any other card. Channel is
    `shigeki_channel`."""
    for p in [p for p in g.board if p.card.name == "Shigeki, Jukai Visionary"]:
        if p.tapped or p.sick or id(p) in g.__dict__.get("whip_returned", ()):
            continue                 # a Whip creature would be exiled instead
        if len(g.library) <= g.cfg.get("shigeki_min_library", 15):
            return
        units = g.available_mana()
        if not pay_from(g, units, {"gen": 1, "G": 1}):
            return
        g.board.remove(p)
        if not p.is_token:
            g.hand.append(p.card)
        top = [g.library.pop() for _ in range(4)]
        land = next((c for c in top if c.is_land), None)
        for c in top:
            if c is land:
                perm = EN.enter_land(g, c, tapped=True)     # §0z400
                etb(g, perm)
                EN.after_land_enters(g, perm)
            else:
                g.graveyard.append(c)
        g.m["shigeki_digs"] += 1
        g.m["shigeki_lands"] += land is not None


def shigeki_channel(g) -> None:
    """"Channel -- {X}{X}{G}{G}, Discard this card: Return X target
    nonlegendary cards from your graveyard to your hand." (§0z400.) THE
    POLICY: at your end step, on mana left, when X is at least 2 and the hand
    stays at seven or under."""
    card = next((c for c in g.hand
                 if c.name == "Shigeki, Jukai Visionary"), None)
    if card is None:
        return
    pool = [c for c in g.graveyard
            if not c.is_land and c.name not in LEGENDARY]
    units = g.available_mana()
    x = min(len(pool), (len(units) - 2) // 2, 8 - len(g.hand))
    if x < 2 or not pay_from(g, units, {"gen": 2 * x, "G": 2}):
        return
    EN.remove_card(g.hand, card)
    g.graveyard.append(card)
    for c in sorted(pool, key=lambda c: (c.priority, c.mv), reverse=True)[:x]:
        EN.remove_card(g.graveyard, c)
        g.hand.append(c)
    g.m["shigeki_channels"] += 1


def whip_of_erebos(g) -> None:
    """Whip of Erebos: "{2}{B}{B}, {T}: Return target creature card from your
    graveyard to the battlefield. It gains haste. Exile it at the beginning
    of the next end step. If it would leave the battlefield, exile it instead
    of putting it anywhere else. Activate only as a sorcery." (Scryfall,
    2026-09-29; §0z85.)

    POLICY: before combat, the highest-power creature card, so the haste
    swing is the payoff; its ETB fires too (a Grave Titan's Zombies stay).
    The mana comes out of the turn BEFORE the postcombat main phase, which is
    §0z73's cost and why the default is measured. The returned creature is exiled at
    your end step, and `Game.exiled_instead_of_dying` exiles it if it would
    die first -- no death trigger, no graveyard."""
    whip = next((p for p in g.board if p.card.name == "Whip of Erebos"
                 and not p.tapped), None)
    pool = [c for c in g.graveyard if c.is_creature]
    if whip is None or not pool:
        return
    units = g.available_mana()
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
    etb(g, perm)
    if best.name == "Massacre Wurm":     # "When this creature enters", §0z400
        OPP.resolve_own_wipe(g, spare_own=True, card=best)
    g.m["whip_returns"] += 1


def elder_step(g) -> None:
    """`engine.sakura_tribe_elder`. A Whip-returned Elder sacrificed is exiled
    instead: the basic still comes, no death (§0z400)."""
    for p in [p for p in g.board if p.card.name == "Sakura-Tribe Elder"
              and g.exiled_if_it_leaves(p)]:
        if not any(c.is_land and c.name in BASIC_LANDS for c in g.library):
            break
        g.board.remove(p)
        g.m["whip_exiled"] += 1
        EN.fetch_basics(g, 1)
    elders = [p for p in g.board
              if p.card.name == "Sakura-Tribe Elder" and not p.is_token]
    EN.sakura_tribe_elder(g)
    for p in elders:                    # an artifact under Biotransference
        if p not in g.board:
            g.artifact_died(p.card)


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
    if not EN.biotransference_on(g) or not EN.is_artifact(g, card):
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
    if market is None or not drains_out(g):
        return
    chaff = AT.carrier_first(g, [p for p in g.board
                              if p.is_token and p.card.is_creature])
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
    units = g.available_mana()
    village_rites(g, units)
    chef_and_backwoods(g, units)


def village_rites(g, units) -> None:
    # Village Rites {B} Instant: "As an additional cost to cast this spell,
    # sacrifice a creature. Draw two cards." (Scryfall, verified 2026-09-27.)
    # PAID since §0z70 -- it used to check that `units` was non-empty and
    # spend nothing, and it never reached the graveyard.
    if any(c.name == "Village Rites" for c in g.hand):
        chaff = AT.carrier_first(g, [p for p in g.board
                                  if p.is_token and p.card.is_creature])
        if chaff and pay_from(g, units, {"B": 1}):
            rites = next(c for c in g.hand if c.name == "Village Rites")
            EN.remove_card(g.hand, rites)
            g.board.remove(chaff[0])
            g.on_creature_death(1, chaff[0])
            g.graveyard.append(rites)
            g.draw(2)
            g.m["village_rites_cast"] += 1


def chef_and_backwoods(g, units) -> None:
    # Dockside Chef: "{1}{B}, Sacrifice an artifact or creature: Draw a card."
    # PAID since §0z70. Erebos's own ability is `erebos_shrink`. §0z400: any
    # number of times, and only an artifact or creature (the Everywhere land
    # token is neither). THE POLICY: once a turn off the cheapest token; again
    # while more than `chef_keep` (3) such tokens stay, the hand holds under
    # seven cards and the draw is safe.
    used = 0
    while g.has("Dockside Chef"):
        tokens = [p for p in g.board if p.is_token
                  and (p.card.is_creature or EN.is_artifact(g, p.card))]
        chaff = AT.carrier_first(g, [p for p in tokens if not p.sick
                                     and (g.power_of(p) <= 2
                                          or p is AT.bearer(g, AT.CLAMP))])
        if used and (len(tokens) <= g.cfg.get("chef_keep", 3)
                     or len(g.hand) >= 7 or not EN.draw_is_safe(g, 1)):
            break
        if not chaff or not pay_from(g, units, {"gen": 1, "B": 1}):
            break
        g.board.remove(chaff[0])
        if chaff[0].card.is_creature:
            g.on_creature_death(1, chaff[0])
        g.draw(1)
        g.m["chef_activations"] += 1
        used += 1

    # Grim Backwoods: "{T}: Add {C}. {2}{B}{G}, {T}, Sacrifice a creature:
    # Draw a card." The comment above claimed it for years ("the same shape")
    # and nothing implemented it (§0z70). Its own {C} cannot pay: the {T} is
    # part of the cost (`backwoods_pool`).
    backwoods = ([p for p in g.board if p.card.name == "Grim Backwoods"]
                 if g.cfg.get("sac_outlets_pay", True) else [])
    for land in backwoods:
        chaff = [p for p in g.board if p.is_token and p.card.is_creature
                 and not p.sick and g.power_of(p) <= 2]
        if land.tapped or not chaff:
            continue
        pool = EN.backwoods_pool(units, land)
        if pay_from(g, pool, {"gen": 2, "B": 1, "G": 1}):
            land.tapped = True
            g.board.remove(chaff[0])
            g.on_creature_death(1, chaff[0])
            g.draw(1)
            g.m["backwoods_activations"] += 1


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
              if p.is_token and EN.is_battlefield_creature(g, p)]
    return min(tokens, key=g.power_of) if tokens else None


def wickerfolk_option(g, units):
    """WICKERFOLK INDOMITABLE: "You may cast this card from your graveyard by
    paying 2 life and sacrificing an artifact or creature in addition to
    paying its other costs." The cast from the graveyard as a main-phase
    option, ((card, pay, "graveyard"), cost), or None. Its mana cost is the
    card's own, reduced as any artifact spell is (Foundry Inspector). The
    life is paid above `wickerfolk_life_floor` (10, erebos_life_floor's
    judgement)."""
    card = next((c for c in g.graveyard if c.name == WICKERFOLK), None)
    if card is None or wickerfolk_fodder(g) is None:
        return None
    if (g.your_life - 2 < g.cfg.get("wickerfolk_life_floor", 10)
            or not EN.can_pay_life(g, 2)):
        return None
    mode = EN.choose_mode(card, cost_after_reduction(g, card), units)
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
    exile would take the graveyard further from seven). Its escape did not
    exist before §0z227."""
    card = next((c for c in g.graveyard if c.name == WOE_STRIDER), None)
    if card is None or woe_escape_exiles(g, card) is None:
        return None
    if woe_spares_proft(g):
        return None
    pay = EN.can_pay(dict(WOE_ESCAPE_COST), units)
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
    EN.remove_card(g.graveyard, card)
    for c in gone:                 # exiled: rendmaw keeps no exile zone
        EN.remove_card(g.graveyard, c)
    g.m["woe_strider_escapes"] += 1


def wickerfolk_additional_costs(g, card) -> None:
    """The cast from the graveyard: the card leaves the graveyard, 2 life is
    paid (§0i: a life cost is charged) and a creature token is sacrificed --
    a death, so Blood Artist and the Meathook see it."""
    EN.remove_card(g.graveyard, card)
    EN.pay_life(g, 2)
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
    """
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
            EN.make_everywhere(g)
            everywhere_is_land(g)
            g.m["attack_triggers"] += 1


# "This creature is the chosen type in addition to its other types": Metallic
# Mimic's pilot names Bird, Roaming Throne's Rendmaw's Scarecrow (§0z400).
CHOSEN_TYPE = {"Metallic Mimic": "Bird", "Roaming Throne": "Scarecrow"}


def kinds_of(g, perm) -> set:
    """`engine.creature_types`, with the chosen type."""
    kinds = EN.creature_types(g, perm)
    chosen = CHOSEN_TYPE.get(perm.card.name)
    if chosen:
        kinds.add(chosen)
    return kinds


def coat_bonus(g, perm) -> int:
    """COAT OF ARMS: "Each creature gets +1/+1 for each other creature on the
    battlefield that shares at least one creature type with it" (§0z153,
    `coat_types`). Every creature of yours that shares a type, attacking or
    not -- it counted attacking Birds only -- and the Birds Rendmaw gave the
    pod, which are Birds. THE POD'S OWN CREATURES SHARE NO TYPE (the owner,
    2026-10-22): they have none in this model."""
    mine = kinds_of(g, perm)
    if not mine:
        return 0
    n = sum(1 for q in g.board if q is not perm
            and EN.is_battlefield_creature(g, q)
            and mine & kinds_of(g, q))
    if "Bird" in mine:
        n += sum(o.goaded_birds for o in OPP.living(g))
    return n


def combat(g):
    """The module's entry point, kept for its callers: combat is
    `engine.BaseGame.combat` through this engine's hooks (§0z328)."""
    g.combat()


def take_turn(g):
    """The module's entry point, kept for its callers: the turn itself is
    `engine.BaseGame.take_turn` (§0z328)."""
    g.take_turn()


def deathreap_end_step(g, opp_index=None) -> None:
    """DEATHREAP RITUAL (§0z132), text verified against
    Scryfall 2026-10-13: "Morbid -- At the beginning of each end step, if a
    creature died this turn, you may draw a card."

    Four end steps a round. Yours is read at the end of `take_turn`, after
    the end-step outlets that do most of your killing -- §0z121's first
    defect was a check that ran before them. Each opponent's is read after
    that opponent acts in `_pod_seat_round` (the `pod_end_step` hook), not
    nested under your turn's flag (§0z121's second). "This turn" is every
    death at the table since the last end step: yours, and the pod's bodies
    -- chump blockers, sweepers, edicts, the pod's wraths.

    Each a death the game made (§0z382): the pod killing its own creatures
    -- their combat, their removal and wraths on each other -- is heard like
    any other since they are cards (§0z200, §0z348). A roll at 0.55 stood in
    for those on a quiet turn until then and drew a third of the card's
    draws."""
    if (opp_index is not None and OPP.pod_turn(g) < 3
            and (g.has("Deathreap Ritual") or g.table_deaths != g.deaths_mark)):
        g.m["early_end_step_acts"] += 1         # §0z185's reach
    if not g.has("Deathreap Ritual"):
        g.deaths_mark = g.table_deaths
        return
    died = g.table_deaths > g.deaths_mark
    g.deaths_mark = g.table_deaths
    if died and EN.draw_is_safe(g, 1):
        before = g.m["cards_drawn"]
        g.draw(1)
        g.m["deathreap_draws"] += g.m["cards_drawn"] - before


def simulate(deck: list[Card], commander: Card, cfg: dict, seed: int) -> dict:
    return EN.run_game(                    # the one game loop, §0z328
        lambda: Game(deck, commander, cfg, EN.make_rng(seed, cfg),
                     seed_for_pod=seed),
        take_turn, cfg)
