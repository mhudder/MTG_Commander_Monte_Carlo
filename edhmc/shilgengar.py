"""
edhmc.shilgengar — a Blood/aristocrats engine for Shilgengar, Sire of Famine.

    Shilgengar, Sire of Famine  {3}{B}{B}  6/6 flying
      Sacrifice another creature: Create a Blood token. If you sacrificed an
      Angel this way, create a number of Blood tokens equal to its toughness
      instead.
      {W/B}{W/B}{W/B}, Sacrifice six Blood tokens: Return each creature card
      from your graveyard to the battlefield with a finality counter on it.
      Those creatures are Vampires in addition to their other types.

Verified against Scryfall 2026-09-07. Note what the card does NOT say: it is
not a combat-damage edict. Its whole engine is "sacrifice for Blood, then
spend Blood on a mass reanimation" — closer to Ashnod's Altar than to any
"whenever this deals combat damage" demon.

THE CENTRAL MODELLING FACT
---------------------------
This is two decks stapled together and Shilgengar is the staple. Half the list
is a white Angels-tribal lifegain-and-tokens shell (Righteous Valkyrie, Giada,
Bishop of Wings, Lyra Dawnbringer, Archangel of Thune); the other half is a
black aristocrats shell (Blood Artist, Zulaport Cutthroat, Midnight Reaper,
Grim Haruspex, Dark Prophecy, Pitiless Plunderer, Vampiric Rites, Viscera
Seer, Cartel Aristocrat). Shilgengar's activated ability is the thing that
makes sacrificing a big-toughness Angel into the black shell's best play,
which is the deck's actual thesis and is why both halves get real engine code
rather than one being window dressing for the other.

SUBTYPES, WHICH `Card.types` DOES NOT CARRY
--------------------------------------------
`Card.types` is CARD TYPES ("Creature", "Enchantment"), not creature types —
nothing in this project has ever needed to ask "is this an Angel" before.
Angels and Clerics are marked with `tags=("angel",)` / `("cleric",)` in the
deck module, the same mechanism `rendmaw_v12.py` uses for "swamp" and "wipe".
Token Angels made by this engine (`make_angel_tokens`) carry the tag too, or
Righteous Valkyrie / Giada / Youthful Valkyrie / Bishop of Wings would silently
never see them enter.

THE SACRIFICE POLICY, SAID OUT LOUD
------------------------------------
This engine used to sacrifice EXPENDABLE TOKENS ONLY (1/1 Spirits, never a
real card), on the grounds that feeding a live Lyra Dawnbringer to Shilgengar
was a pilot judgement call the model should not attempt. That was measured on
2026-09-07 and it starved the deck's own thesis: Spirit tokens only exist once
an Angel has already died, so `blood_made` averaged 0.10 a game and THE
SIX-BLOOD ULTIMATE FIRED ZERO TIMES IN 3,000 GAMES. The commander's defining
ability was untested rather than tested and found wanting.

`cfg["shilgengar_sac_policy"]` now defaults to "ultimate", and the old
behaviour is `"tokens"`. The new policy is NOT a judgement call — it is
arithmetic, which is why it is safe to automate:

  - "Sacrifice ANOTHER creature: create a Blood token. If you sacrificed an
    ANGEL this way, create Blood equal to ITS TOUGHNESS instead." A 5-toughness
    Angel is five sixths of the ultimate on its own.
  - The ultimate returns EACH creature card from your graveyard — INCLUDING
    the Angel you just sacrificed to pay for it. A nontoken sacrifice is a
    LOAN, not a cost.
  - `activations()` runs after `combat()`, so the bodies fed to the ability
    have already attacked this turn, and `take_turn` clears summoning sickness
    at the start of the next one. The reanimated board is sick for the
    remainder of a turn in which it had already acted.

So the line is only ever taken when it COMPLETES THE ULTIMATE THIS TURN
(`ult_plan`). Sacrificing an Angel to bank Blood across turns is a real risk
that this model still does not take, and a pilot holding five Blood and a Lyra
would sometimes take it — the engine is a floor on the ability, not a ceiling.
Two further deliberate conservatisms: the plan must leave you with at least
`shilgengar_ult_min_gain` (1) more creatures on the battlefield than it
sacrificed, so the line is never a pure shuffle, and the death triggers it
sets off (Blood Artist, Grim Haruspex, Pitiless Plunderer) are not counted as
part of the case for taking it even though they are real value.

REAL CARDS SORT AHEAD OF TOKENS AS FODDER, which is the exact reverse of the
old policy, and the reason is the loan: a nontoken creature comes back off the
ultimate and a token ceases to exist.

FINALITY COUNTERS ARE MODELLED, because without them the line loops. The
ultimate returns creatures "with a finality counter on it" — if such a
creature would die again it is EXILED instead of hitting the graveyard, so the
same Angel cannot be fed to a second ultimate. `self.finality` tracks it and
`yard_creatures()` is the filtered graveyard pool every recursion effect in
this deck reads. Without that, sac-Angel/return-Angel/repeat is an engine
that plays a card the game does not print.

WHAT IS MODEL-BLIND AND WHY
-----------------------------------------------------------------------------
Half of this list is removal on a body (Angel of Despair, Angel of Serenity,
Angel of the Ruins) or plain removal (Path to Exile, Swords to Plowshares,
Anguished Unmaking, Generous Gift, Despark, Vindicate, Mortify, Utter End) —
opponents' boards are a blocker count, so none of it has a legal target, same
as every other deck in this project. [SUPERSEDED, §0z252: since item 24 the
plain removal and Angel of Despair's and Angel of the Ruins' ETBs are
answers (`opponents.ANSWERS`), the Angels' on every entry; Angel of
Serenity's exile is a census answer since §0z263 (read by hand,
§0z255, until then).
`tools/ablation.py`'s notes are the current word.] Revel in Riches needs opponents'
creatures to die as discrete events, which nothing here tracks. Angel of
Suffering's damage-prevention-into-mill replacement effect was deliberately
NOT modelled: it is not clear how it should interact with a game-loss check
that is not a damage event, and guessing that
interaction risks silently making the deck unkillable. See `KNOWN_BLIND` in
`ablation.py` for the full, reasoned list.

TREASURES ARE MANA AS OF 2026-09-10 (queued item 13)
-----------------------------------------------------
They used to be a COUNTER THAT ONLY REVEL IN RICHES READ. Pitiless Plunderer,
Smothering Tithe, Black Market Connections and Wayfarer's Bauble all made them
and nothing ever spent one, so three of this deck's mana sources were scored as
though they produced no mana — and the commander's ultimate was held a
three-mana reserve (§0t measured what that reserve COSTS) that a pile of
Treasures could have paid instead. `pay()` now spends them, real mana first,
and `ult_reserve()` returns 0 when the Treasures already cover the ultimate.

READ SMOTHERING TITHE'S NUMBER WITH CARE NOW. Its approximation — one Treasure
per living opponent per round, no roll, because "opponents nearly always have a
better use for two mana early" — was written when a Treasure was inert, and it
is now three mana a turn in a model where the opponents never pay the {2}. That
assumption has gone from harmless to load-bearing and it is the first thing to
suspect if this card's row looks too good. SINCE ITEM 52 (§0z246) THE OPPONENTS DO PAY:
each draw step's {2}, from what they have left over after their turn's
spending.

WIN CONDITIONS
--------------
  1. Combat, drain, and the mass-reanimation swing (the default plan).
  2. Revel in Riches — 10 or more Treasures (its OWN generation is
     model-blind, but Treasures from Smothering Tithe / Black Market
     Connections / Pitiless Plunderer / Wayfarer's Bauble still count).
     NOTE THE TENSION with the change above: a Treasure spent on mana is a
     Treasure not counted toward the ten. Resolving it greedily in favour of
     mana cost Revel in Riches 0.0056 win rate against its own ±0.0021 bar —
     the only row in the regenerated table to move outside its own bar. The
     pilot's fix (hoard while Revel is out) was implemented and MEASURED at
     -0.0013, p=0.16: it does not pay, because the deck makes 1.9 Treasures a
     game and ten is out of reach. Greedy is the default and Revel's lower row
     is its honest value. `treasure_hoard=True` keeps the seam. §0z6.
"""

from __future__ import annotations


from edhmc.engine import (
    cycle_step, late_land_drop, remove_card, charge_coloured_pain,
    vault_of_the_archangel, midnight_reaper, sun_titan_pick, vault_active,
    castle_locthwain, BaseGame, lookahead_pick, cast_rank, Metrics, Board,
    Card, Permanent, available_mana, spend, play_land, engine_cfg,
    choose_mode_cost, tithe_treasures, land_types, lazy_pay_of, draw_is_safe,
    CRNStreams, make_rng, enter_loyalty, thomil_step, lord_of_the_pit_card,
    lord_of_the_pit_upkeep, pearl_collector_trigger, pearl_collector_lifelink,
    perpetual_lifelink, counts_as_land_in_hand, largest_x, x_cost, run_game,
    enter_land, after_land_enters, can_pay)
from edhmc import opponents as OPP
from edhmc import attach as AT                    # §0z400
from edhmc import engine as EN       # §0z271: the one scry rule
from edhmc.decks._evasion import HUMAN   # Herald of War (§0z84)

# Item 45 (§0z248): the MDFC whose front face `agadeem_x` casts.
AGADEEM = "Agadeem's Awakening // Agadeem, the Undercrypt"
# §0z251: the MDFC whose front face is a protection spell (`opponents.
# PROTECTION`), held for the pod's removal.
MALAKIR = "Malakir Rebirth // Malakir Mire"
# §0z252: this list's ETB answer creatures (`OPP.ETB_ANSWERS`), whose ETB
# fires on a NON-cast entry too (603.6a). Each value is the switch that
# restored the old cast-only ETB, removed in Stage 3.4 (§0z335) and refused
# by `run_game`; the keys are checked against the census at import, so a
# card that joins the list as an ETB answer cannot be left out silently.
ETB_RETURN_KNOBS = {"Angel of Despair": "despair_etb_returns",
                    "Angel of the Ruins": "ruins_etb_returns",
                    # §0z263: read by the census since its "other target"
                    # fix; §0z255 read it by hand until then.
                    "Angel of Serenity": "serenity_etb_returns"}
# §0z254: the creatures whose ETB `resolve` fired on a CAST only; their ETB
# fires on every other entry too (603.6a). Each value is the switch that
# restored the cast-only rule, removed in Stage 3.4 (§0z335).
CREATURE_ETB_KNOBS = {"Massacre Wurm": "wurm_etb_returns",
                      "Sun Titan": "titan_etb_returns",
                      "Twilight Shepherd": "shepherd_etb_returns"}


# The card screen's leaders (candidates, §0z388).
DESTINY = "Angel of Destiny"
INVENTION = "Angel of Invention"
CONVICTION = "True Conviction"
LINVALA = "Linvala, the Preserver"


def check_etb_return_knobs(knobs=None, run_by=None) -> None:
    """§0q: ETB_RETURN_KNOBS is a hand-kept name set, so it is checked
    against what the census derives -- every name must be an ETB answer,
    and every ETB answer the census finds in shilgengar's lists must have
    a switch. Raises at import if either drifts."""
    from edhmc.decks import _removal
    knobs = ETB_RETURN_KNOBS if knobs is None else knobs
    run_by = _removal.RUN_BY.get("shilgengar", ()) if run_by is None else run_by
    stray = set(knobs) - OPP.ETB_ANSWERS
    missing = (set(run_by) & OPP.ETB_ANSWERS) - set(knobs)
    if stray or missing:
        raise SystemExit(
            f"\nshilgengar.ETB_RETURN_KNOBS has drifted from the census "
            f"(§0z252): not ETB answers {sorted(stray)}; ETB answers in "
            f"the list with no switch {sorted(missing)}.")


check_etb_return_knobs()


from edhmc.decks._evasion import CREATURE_SUBTYPES   # Requiem Angel, §0z215

ANGEL_TOKEN_STATS = (4, 4)   # every Angel token this deck makes is a 4/4 flier


ULT_COSTS = tuple({c: n for c, n in (("W", w), ("B", 3 - w)) if n}
                  for w in (0, 1, 2, 3))        # {W/B}{W/B}{W/B}
BLOODCASTER = "Voldaren Bloodcaster // Bloodbat Summoner"
BLOODBAT_PT = (1, 2)          # the back face's 3/3 over the front's 2/1


def bat_token():
    """A Blood token animated by Bloodbat Summoner: an artifact and a 2/2
    black Bat creature with flying (haste is `sick=False` as it is made).
    A new Card each time: a token is one object (§0z112)."""
    return Card(name="Bat token", types=frozenset({"Artifact", "Creature"}),
                power=2, toughness=2, flying=True)


NORN = "Elesh Norn, Grand Cenobite"     # §0z268
SERENITY = "Angel of Serenity"
TOWER_B = frozenset("B")                # Phyrexian Tower's {B}{B}


class ShilgengarGame(BaseGame):
    def __init__(self, deck, commander, cfg, seed):
        # A PRIVATE copy: the cfg.setdefault block below stamps this
        # engine's defaults, and doing that to the CALLER'S dict let the
        # first engine constructed decide them for every later one.
        # See engine.engine_cfg.
        self.cfg = cfg = engine_cfg(cfg)
        self.rng = make_rng(seed, cfg)
        # Mid-game randomness lives here, NOT on self.rng. §0z17.
        self.crn = CRNStreams(seed)
        self.library = list(deck)
        self.rng.shuffle(self.library)
        self.hand: list[Card] = []
        self.board: Board = Board()
        self.graveyard: list[Card] = []
        self.commander = commander
        self.commander_cast = False
        self.commander_tax = 0
        self.turn = 0
        self.land_drops = 1
        self.land_drops_used = 0
        self.spells_this_turn = 0
        self.treasures = 0
        self.blood = 0
        self.bloodbat_flipped = {}   # §0z229: id -> the transformed perm, held
        self.blood_bats = {}         # §0z229: id -> the Blood that is a Bat, held
        self.life_gained_this_turn = 0.0     # Resplendent Angel / Speaker
        self.died_this_turn = 0              # diagnostics only
        self.destiny_marks = []              # (Angel of Destiny, whom she attacked)
        self.marble_diamond_played = set()   # ids already handled as tapped
        # Cards carrying a finality counter, by id(). A set of Card objects
        # would be wrong twice over: Card is an unfrozen dataclass and so
        # unhashable, and its __eq__ is field-wise, which would make one
        # marked Swamp mark every Swamp. Every card is referenced by the
        # library, hand, graveyard or board for the whole game, so no id is
        # recycled underneath this.
        self.finality: set[int] = set()
        # §0z215: every land that enters, from `engine.enter_land`; the land
        # step reads its own slice of it. Kept whatever the switch.
        self.land_entry_log = []
        # Twilight Shepherd (§0z84): ids of cards put into the graveyard from
        # the battlefield this turn (cleared by take_turn).
        self.to_yard_this_turn: set[int] = set()
        self.together = None          # the board as a group enters (§0z389)
        self.resplendent_pump = {}      # id -> perm, §0z261: +2/+2, lifelink
        self.resplendent_count = {}     # id -> pumps this turn
        self.was_in_play: set = set()   # Twilight Shepherd: cards, this turn
        self.log_mark = 0
        self.wurm_shrink = None         # ((turn, seat), Wurm ETBs)
        # §0z400, Angel of Serenity: her permanent and what she holds (the
        # pod's cards, by `opponents.piece_exiled`, and your own).
        self.serenity = None
        self.serenity_yard: list = []
        self.serenity_mark = 0
        self.exiled_by = {SERENITY: []}
        self.tower_mana = 0             # Phyrexian Tower's, this main phase
        # Avacyn, Angel of Horror (candidate, 2026-10-23): the cards her
        # trigger returns "at the beginning of the next end step".
        self.avacyn_queue: list = []

        cfg.setdefault("shroud_sources", ())
        # MALAKIR REBIRTH (§0z251): its front face a protection spell, held
        # for the pod's removal instead of cast into nothing in a main phase
        # (it was, in 12% of games). `malakir_text=False` is the old blank.
        cfg.setdefault("protection_cards",
                       ("Flawless Maneuver", "Teferi's Protection", MALAKIR))
        # See "THE SACRIFICE POLICY, SAID OUT LOUD" in the module docstring.
        cfg.setdefault("shilgengar_sac_policy", "ultimate")   # or "tokens"
        cfg.setdefault("shilgengar_ult_min_gain", 1)
        cfg.setdefault("shilgengar_ult_reserve", 3)
        self.opponents, self.opp_rolls, self.counter_rolls = OPP.make_pod(cfg, seed)
        OPP.init_life(self)

        self.m = Metrics({
            "damage": 0.0, "combat_damage": 0.0, "drain_damage": 0.0,
            "cards_drawn": 0, "mana_spent": 0, "mana_floated": 0,
            # item 45 (§0z248): Agadeem's Awakening's front face, at its X
            "x_spells_paid": 0, "agadeem_x_casts": 0, "agadeem_x": 0,
            "agadeem_returned": 0, "agadeem_blank_casts": 0,
            "malakir_seen": 0,                          # §0z251
            "stranded_mv": 0, "turn_lethal": 99, "turn_won": 99,
            "removal_eaten": 0, "ae_removal_eaten": 0, "wipes_suffered": 0,
            "countered": 0, "protected": 0, "loss_route": 0, "win_route": 0,
            "cast_test_card": 0, "test_card_turn": 99,
            "test_card_answered": 0, "test_card_removed": 0,
            "test_card_countered": 0,
            "creatures_sacrificed": 0, "blood_made": 0, "blood_spent": 0,
            "angels_fed": 0, "cards_fed": 0, "finality_marked": 0,
            "shilgengar_ults": 0, "shilgengar_reanimated": 0,
            "single_reanimations": 0, "treasures_made": 0,
            "bloodghast_returns": 0, "bloodghast_hasty": 0,   # item 24
            # Queued item 13: Treasures were made and never spent. Registered
            # here, not created on first use -- `self.m` is a plain dict, so an
            # unregistered key is a KeyError in whichever worker first spends
            # a Treasure.
            "treasures_spent": 0,
            "life_gained": 0, "lifegain_triggers": 0,
            # Reality Fracture, 2026-09-21 (preview text).
            "lyra_counters": 0,
            "angel_tokens_made": 0, "spirit_tokens_made": 0,
            "clamp_kills": 0, "tithe_at_once": 0,     # §0z400
            "serenity_returned": 0, "serenity_yard_taken": 0,
            "tower_mana_sacs": 0, "market_responses": 0, "clearing_draws": 0,
            "wurm_shrinks": 0, "shepherd_noncreature": 0, "titan_lands": 0,
        })
        self.damage_by_turn = []

    # -- helpers ---------------------------------------------------------

    def response_pay(self, cost, dry=False, now=False) -> bool:
        """Pay `cost` with the mana you held up through the pod's turn
        (item 24 change 3, §0z134; `opponents.respond`). `dry` only asks
        whether it could be paid. ONLY called under `pod_responses`."""
        return self.can_afford(cost) if dry else self.pay(cost)

    def is_angel(self, perm):
        return "angel" in perm.card.tags

    def power_of(self, perm):
        base = perm.base_p if perm.is_token else perm.card.power
        p = base + perm.counters + self.pumped(perm)
        if id(perm) in self.bloodbat_flipped:
            p += BLOODBAT_PT[0]           # the back face, 3/3 (§0z229)
        # Elesh Norn: "OTHER creatures you control get +2/+2" -- the
        # commander is one (§0z151, `norn_text`).
        if self.has("Elesh Norn, Grand Cenobite") \
                and perm.card.name != "Elesh Norn, Grand Cenobite" \
                and perm.card is self.commander:
            p += 2
        if perm.card is not self.commander:
            if self.has("Elesh Norn, Grand Cenobite") \
                    and perm.card.name != "Elesh Norn, Grand Cenobite":
                p += 2
            if self.has("Lyra Dawnbringer") and self.is_angel(perm) \
                    and perm.card.name != "Lyra Dawnbringer":
                p += 1
        p += self.invention_anthem(perm) + AT.bonus(self, perm)[0]
        if self.has("Righteous Valkyrie") and self._life_threshold():
            p += 2
        return p

    def pod_static_pt(self):
        """ELESH NORN, GRAND CENOBITE (§0z268; Scryfall 2026-11-27):
        "Creatures your opponents control get -2/-2." A static: every pod
        body reads it while she is on the battlefield (`opponents.
        pod_pt_shift`), so a survivor is a 2-smaller blocker and attacker,
        and dies to 2 less damage. The old rule (only the bodies of
        toughness 2 or less, killed) has no switch since Stage 3.4 (§0z335).

        MASSACRE WURM's "-2/-2 until end of turn" is read here too (§0z400),
        for the turn its ETB resolved in."""
        n = 0
        if self.wurm_shrink and self.wurm_shrink[0] == self.turn_stamp():
            n = self.wurm_shrink[1]
        if self.has(NORN):
            self.m["norn_static_reads"] += 1       # the reach
            n += 1
        return (-2 * n, -2 * n) if n else OPP.NO_SHIFT

    def turn_stamp(self):
        return (self.turn, getattr(self, "pod_seat", None))

    def invention_anthem(self, perm) -> int:
        """ANGEL OF INVENTION (candidate, §0z388): "Other creatures you
        control get +1/+1." The commander too; not itself."""
        return (self.count(INVENTION) - (perm.card.name == INVENTION)
                if self.has(INVENTION) else 0)

    def pumped(self, perm) -> int:
        """§0z261: Resplendent Angel's "+2/+2 and lifelink until end of
        turn", read by power, toughness and lifelink alike."""
        e = self.resplendent_pump.get(id(perm))
        if e is None or e is not perm:
            return 0
        return 2 * self.resplendent_count.get(id(perm), 1)

    def toughness_of(self, perm):
        base = perm.base_t if perm.is_token else perm.card.toughness
        t = base + perm.counters + self.pumped(perm)
        if id(perm) in self.bloodbat_flipped:
            t += BLOODBAT_PT[1]
        # Elesh Norn: "OTHER creatures you control get +2/+2" -- the
        # commander is one (§0z151, `norn_text`).
        if self.has("Elesh Norn, Grand Cenobite") \
                and perm.card.name != "Elesh Norn, Grand Cenobite" \
                and perm.card is self.commander:
            t += 2
        if perm.card is not self.commander:
            if self.has("Elesh Norn, Grand Cenobite") \
                    and perm.card.name != "Elesh Norn, Grand Cenobite":
                t += 2
            if self.has("Lyra Dawnbringer") and self.is_angel(perm) \
                    and perm.card.name != "Lyra Dawnbringer":
                t += 1
        t += self.invention_anthem(perm) + AT.bonus(self, perm)[1]
        if self.has("Righteous Valkyrie") and self._life_threshold():
            t += 2
        return t

    def keyword_granted(self, perm, kw) -> bool:
        """TRUE CONVICTION (candidate, §0z401; Scryfall 2026-12-30):
        "Creatures you control have double strike and lifelink." The first
        half is this hook, for your attackers and your blockers alike; the
        second is `lifelink_of`. Your double-striking BLOCKER deals one hit
        (`opponents._Blk`): a floor."""
        return kw == "double strike" and self.has(CONVICTION)

    def lifelink_of(self, perm):
        if perm.card.lifelink or vault_active(self) or self.pumped(perm) \
                or self.has(CONVICTION):
            return True
        # Pearl Collector's "perpetually gains lifelink" (§0z74).
        if perpetual_lifelink(self, perm):
            return True
        return (self.has("Lyra Dawnbringer") and self.is_angel(perm)
                and perm.card.name != "Lyra Dawnbringer")

    def blood_yield(self, perm):
        """Blood from feeding this permanent to Shilgengar's first ability.

        "...create a number of Blood tokens equal to ITS TOUGHNESS instead" —
        toughness as it stands on the battlefield, so Lyra Dawnbringer's +1/+1
        to other Angels, Elesh Norn's +2/+2 and Righteous Valkyrie's +2/+2 all
        raise the Blood an Angel is worth. That is the rules answer and not a
        modelling choice: the ability reads the creature's toughness as it
        last existed on the battlefield.
        """
        return self.toughness_of(perm) if self.is_angel(perm) else 1

    def yard_creatures(self):
        """Creature cards in the graveyard that recursion can actually return.

        A card returned by the ultimate comes back WITH A FINALITY COUNTER, so
        the next time it would die it is exiled instead. This engine leaves it
        in the graveyard list and filters it here, which is behaviourally the
        same thing for this deck — nothing in the list reads a graveyard COUNT,
        and every effect that returns a creature (the ultimate, Reya
        Dawnbringer, Priest of Fell Rites, Sun Titan, Emeria Shepherd) reads
        this pool.
        """
        return [c for c in self.graveyard
                if c.is_creature and id(c) not in self.finality]

    def _life_threshold(self):
        # "As long as you have at least 7 life more than your starting life
        # total, creatures you control get +2/+2." Righteous Valkyrie's own
        # power_of call reads this too, which is correct: she pumps herself.
        return self.your_life >= self.cfg.get("starting_life", 40) + 7

    def play_card_trigger(self, card):
        """`engine.play_land` calls this unconditionally on every land played
        (it is Rendmaw's "2+ card types -> Bird" hook there). No land in this
        list has an ETB effect worth modelling -- but the land candidates
        have one (§0z113): Scoured Barrens, "When this land enters, you gain
        1 life", through `gain_life` so every lifegain payoff sees it."""
        if card.is_land and card.lifegain:
            self.gain_life(card.lifegain)
            self.m["land_lifegain"] += card.lifegain

    # -- tokens ------------------------------------------------------------

    def make_permanent(self, card, sick=True, tapped=False, is_token=False,
                       counters=0, cast=False):
        counters += self.giada_counters(card)       # §0z335: no switch
        if card.name == SERENITY:
            self.serenity_check()
        perm = Permanent(card=card, sick=sick, tapped=tapped,
                         is_token=is_token, counters=counters,
                         base_p=card.power, base_t=card.toughness)
        enter_loyalty(perm)          # Thomil (§0z74); a no-op for the rest
        self.board.append(perm)
        if not is_token:
            self.was_in_play.add(id(card))
        if card.name == SERENITY:
            self.serenity = perm
        if self.together is None:
            self.entry_etbs(card, cast)
        return perm

    def entry_etbs(self, card, cast=False) -> None:
        """What a card does as it enters by any path."""
        if card.name == "Elesh Norn, Grand Cenobite":
            # "Creatures your opponents control get -2/-2" (§0z151): a STATIC,
            # so what it kills dies as she enters -- cast or reanimated, which
            # is why it is here -- and again at each of your upkeeps for what
            # the pod cast meanwhile (`upkeep`).
            self.m["norn_kills"] += OPP.minus_two_pod(self, card,
                                                      static=True)
        if not cast and card.name in ETB_RETURN_KNOBS:
            # §0z252: an answer creature's ETB on every entry but its cast,
            # whose ETB `OPP.countered` resolves (`answer_pod_threat`). Here,
            # where every return path enters -- the ultimate, Avacyn, Sun
            # Titan, Emeria Shepherd, the upkeep and activated returns.
            self.m["etb_answer_returns"] += 1
            self.serenity_mark = self.m["pod_engines_answered"]
            OPP.answer_on_entry(self, card)
        if card.name == SERENITY:
            self.serenity_takes_yard()
        if not cast and card.name in CREATURE_ETB_KNOBS:
            # §0z254: Massacre Wurm's, Sun Titan's and Twilight Shepherd's
            # ETBs, on every entry but the cast (`resolve` fires those). Each
            # return path takes its card out of the graveyard BEFORE it
            # enters, and the loops recompute their pool per card (§0z19), so
            # an ETB that moves graveyard cards (Titan's, Shepherd's) cannot
            # act on a stale selection.
            self.m["creature_etb_returns"] += 1
            self.returned_etb(card)

    def returned_etb(self, card) -> None:
        """The ETB of `card` (in CREATURE_ETB_KNOBS), entering by a path that
        is not its cast. Each card's own rule, unchanged from the cast's."""
        if card.name == "Massacre Wurm":
            self.m["wurm_etb_returns"] += 1
            self.wurm_etb(card)
        elif card.name == "Sun Titan":
            self.m["titan_etb_returns"] += 1
            self._sun_titan_reanimate()
        elif card.name == "Twilight Shepherd":
            self.m["shepherd_etb_returns"] += 1
            self.shepherd_etb()

    # -- Angel of Serenity (§0z400) -----------------------------------------

    def serenity_takes_yard(self) -> None:
        """"Exile up to three other target creatures from the battlefield
        and/or creature cards from graveyards." THE POLICY: the pod's
        creatures first (the cast's answer); with the slots left, your own
        creature cards -- they come to your hand when she leaves -- unless
        something of yours would use them in the graveyard.
        `serenity_yard=False`: the battlefield only."""
        if not self.cfg.get("serenity_yard", True) or self.commander_cast \
                or any(self.has(n) for n in ("Reya Dawnbringer", "Sun Titan",
                       "Emeria Shepherd", "Priest of Fell Rites")):
            return
        slots = 3 - (self.m["pod_engines_answered"] - self.serenity_mark)
        picks = sorted((c for c in self.yard_creatures()
                        if c.name != SERENITY), key=lambda c: -c.priority)
        for card in picks[:max(0, slots)]:
            remove_card(self.graveyard, card)
            self.serenity_yard.append(card)
            self.m["serenity_yard_taken"] += 1

    def serenity_check(self) -> None:
        """"When this creature leaves the battlefield, return the exiled cards
        to their owners' hands." """
        if self.serenity is None \
                or any(p is self.serenity for p in self.board):
            return
        self.serenity = None
        pod = self.exiled_by[SERENITY]
        for o, body in pod:
            if o.alive:
                OPP.PD.put(self, o, body.card, "hand")
                self.m["serenity_returned"] += 1
        pod.clear()
        mine, self.serenity_yard = self.serenity_yard, []
        self.hand.extend(mine)
        self.m["serenity_returned"] += len(mine)

    def on_creature_exiled(self, n=1) -> None:
        self.serenity_check()

    def enters_with(self, card) -> int:
        return self.giada_counters(card)

    def giada_counters(self, card) -> int:
        """GIADA, FONT OF HOPE: "Each other Angel you control enters with an
        additional +1/+1 counter on it for each Angel you already control."
        Read here, where every permanent enters -- cast, reanimated, returned
        by the ultimate, or a token (§0z118). It was applied in
        `make_angel_tokens` only, so a cast or reanimated Angel got none.
        That old rule has no switch since Stage 3.4 (§0z335). Counted before the newcomer is on
        the battlefield, so the board is what you "already control"."""
        if getattr(self, "dying", None) is not None:
            return 0       # inside a wipe (a persist): she may be dying too
        if (not card.is_creature or "angel" not in card.tags
                or card.name == "Giada, Font of Hope"
                or not self.has("Giada, Font of Hope")):
            return 0
        here = self.board if self.together is None else self.together
        if not any(q.card.name == "Giada, Font of Hope" for q in here):
            return 0                  # she enters with it: not yet there
        n = sum(1 for q in here if self.is_angel(q))
        self.m["giada_counters"] += n
        return n

    def make_creature_token(self, card):
        """A creature token that is not an Angel or a Spirit -- Thomil's
        Zombie and Lord of the Pit (§0z74). It enters like any creature, so
        the enters-payoffs see it."""
        perm = self.make_permanent(card, sick=True, is_token=True)
        self.creature_entered(perm)
        return perm

    def is_spirit(self, perm) -> bool:
        """REQUIEM ANGEL: "another NON-SPIRIT creature" (§0z215, §0z208 item
        1). The name test missed the two Spirits by type line, Bloodghast
        (Vampire Spirit, the deck's recurring fodder) and Kokusho (Dragon
        Spirit). The subtype is data, `_evasion.CREATURE_SUBTYPES` (§0z4);
        `requiem_subtypes=False` is the name test alone."""
        if perm.card.name == "Shapeshifter token":
            return True               # changeling: every creature type
        return (self.cfg.get("requiem_subtypes", True)
                and "Spirit" in CREATURE_SUBTYPES.get(perm.card.name, ()))

    def make_spirit_tokens(self, n=1):
        for _ in range(n):
            tok = Card(name="Spirit token", types=frozenset({"Creature"}),
                       power=1, toughness=1, flying=True)
            self.make_permanent(tok, sick=True, is_token=True)
            self.m["spirit_tokens_made"] += 1

    def make_angel_tokens(self, n=1, vigilance=False):
        """4/4 white Angel(/Warrior) tokens with flying — Resplendent Angel,
        Speaker of the Heavens, and Emeria's Call all make this exact body.
        Tagged "angel" so Righteous Valkyrie / Giada / Youthful Valkyrie /
        Bishop of Wings see it enter, same as a real Angel card would."""
        for _ in range(n):
            p, t = ANGEL_TOKEN_STATS
            tok = Card(name="Angel token", types=frozenset({"Creature"}),
                       power=p, toughness=t, flying=True, vigilance=vigilance,
                       tags=frozenset({"angel"}))
            perm = self.make_permanent(tok, sick=True, is_token=True)
            self.m["angel_tokens_made"] += 1
            self.angel_entered(perm)

    # -- death / sacrifice ---------------------------------------------------

    def on_creature_death(self, n=1, perm=None):
        """Fired for EVERY creature death — combat, removal, wipes (via
        `opponents.destroy` / `resolve_own_wipe`, which both check
        `getattr(g, "on_creature_death")`) and voluntary sacrifice (via
        `sacrifice()` below). `perm` is the permanent that died, when known."""
        # SELENIA, THE CURSED HEART (§0z74): "When Selenia dies, create ...
        # Selenia's Curse attached to target opponent." Once per permanent,
        # so OUTSIDE the `range(n)` loop. A Selenia returned by the ultimate
        # carries a FINALITY counter and is exiled instead of dying, so she
        # makes no curse the second time. Since §0z75 every death trigger
        # honours finality -- `exiled_instead_of_dying` keeps such a creature
        # from reaching this method at all -- and this check stays so that
        # `finality_exiles=False` reproduces the §0z74 engine exactly.
        self.serenity_check()
        if perm is not None and not perm.is_token:
            # "cards in your graveyard that were put there FROM THE
            # BATTLEFIELD THIS TURN" -- Twilight Shepherd's ETB (§0z84).
            self.to_yard_this_turn.add(id(perm.card))
        if (perm is not None and perm.card.name == "Selenia, the Cursed Heart"
                and not perm.is_token and id(perm.card) not in self.finality):
            OPP.curse_opponent(self)
        self.avacyn_died(perm)
        AT.wearer_died(self, perm)               # Skullclamp, §0z400
        # KOKUSHO, THE EVENING STAR (§0z117): "When Kokusho dies, each
        # opponent loses 5 life. You gain life equal to the life lost this
        # way." It was SCRIPTED and nothing read its name (§0z116 item 1).
        # The gain is what the pod actually lost (`damage_each` is bounded),
        # one lifegain event. A finality Kokusho is exiled and never gets here.
        if (perm is not None and perm.card.name == "Kokusho, the Evening Star"
                and self.cfg.get("kokusho_text", True)):
            lost = OPP.damage_each(self, 5)
            self.m["damage"] += lost
            self.m["drain_damage"] += lost
            self.m["kokusho_drain"] += lost
            if lost:
                self.trigger_gain(lost)
        for _ in range(n):
            # LOOK-BACK (CR 603.10a, §0z76); wording verified 2026-09-29.
            if OPP.watching(self, "Blood Artist", perm):
                dealt = OPP.damage_single(self, 1)
                self.m["damage"] += dealt
                self.m["drain_damage"] += dealt
                self.trigger_gain(1)
            if OPP.watching(self, "Zulaport Cutthroat", perm):
                dealt = OPP.damage_each(self, 1)
                self.m["damage"] += dealt
                self.m["drain_damage"] += dealt
                self.trigger_gain(1)
            nontoken = perm is not None and not perm.is_token
            if nontoken:
                # The shared rule since §0z135 (§0u: it was an inline copy).
                midnight_reaper(self, 1, perm)
            # "ANOTHER nontoken creature" -- Grim Haruspex does not see its
            # own death.
            if nontoken and OPP.watching(self, "Grim Haruspex", perm,
                                         another=True):
                self.draw(1)
            if perm is not None and self.has("Dark Prophecy"):
                self.draw(1)
                self.your_life -= 1
            if perm is not None and OPP.watching(
                    self, "Pitiless Plunderer", perm, another=True):
                self.treasures += 1
                self.m["treasures_made"] += 1
            if perm is not None and "Spirit" in CREATURE_SUBTYPES.get(
                    perm.card.name, ()) and OPP.watching(
                    self, "Requiem Angel", perm, another=True):
                self.m["requiem_spirits_seen"] += 1   # either rule: reach
            if perm is not None and OPP.watching(
                    self, "Requiem Angel", perm, another=True) and \
                    perm.card.name != "Spirit token" and \
                    not self.is_spirit(perm):
                self.make_spirit_tokens(1)
            if perm is not None and perm.card.tags and "angel" in perm.card.tags \
                    and OPP.watching(self, "Bishop of Wings", perm):
                self.make_spirit_tokens(1)
            if nontoken and self.bloodcaster_sees(perm):
                self.blood += 1
                self.m["blood_made"] += 1
                self.blood_created()

    def bloodcaster_sees(self, perm) -> bool:
        """"Whenever this creature or another nontoken creature you control
        dies, create a Blood token": the FRONT face only -- Bloodbat Summoner
        has no such ability (§0z400)."""
        name = "Voldaren Bloodcaster // Bloodbat Summoner"
        if not OPP.watching(self, name, perm):
            return False
        there = [*self.board, *(getattr(self, "dying", None) or ()), perm]
        return any(q.card.name == name
                   and self.bloodbat_flipped.get(id(q)) is not q
                   for q in there)

    def on_pod_creature_deaths(self, o, n):
        """`n` of opponent `o`'s creatures died. Blood Artist ("this creature or
        ANOTHER creature dies": any player's), Massacre Wurm ("THAT player
        loses 2 life") and Revel in Riches ("create a Treasure token") --
        texts verified 2026-10-13. Massacre Wurm's own -2/-2 reaches here
        too, so its ETB pays no drain of its own under the knob."""
        for _ in range(int(n) * self.count("Blood Artist")):
            dealt = OPP.damage_single(self, 1)
            self.m["damage"] += dealt
            self.m["drain_damage"] += dealt
            self.trigger_gain(1)
            self.m["artist_pod_drains"] += 1
        wurms = self.count("Massacre Wurm")
        if wurms and o.alive:
            dealt = OPP.damage_single(self, 2.0 * n * wurms, target=o)
            self.m["damage"] += dealt
            self.m["drain_damage"] += dealt
            self.m["wurm_drains"] += n * wurms
        revel = int(n) * self.count("Revel in Riches")
        if revel:
            self.treasures += revel
            self.m["treasures_made"] += revel
            self.m["revel_treasures"] += revel

    def trigger_gain(self, amount):
        """Life gained by a trigger or an ability (Blood Artist, Zulaport
        Cutthroat, Vampiric Rites) goes through `gain_life`, so Archangel of
        Thune, Lyra and Selenia see it (§0z75). `gain_life_routed=False`
        writes `your_life` directly, as every table before §0z75 did."""
        if self.cfg.get("gain_life_routed", True):
            self.gain_life(amount)
        else:
            self.your_life += amount

    def avacyn_died(self, perm):
        """AVACYN, ANGEL OF HORROR (candidate, 2026-10-23): "Whenever Avacyn
        or another nontoken creature you control dies, return that card to
        the battlefield under your control at the beginning of the next end
        step." Look-back (CR 603.10a): she sees her own death and the deaths
        in her wipe. One return per card however many Avacyns watch -- the
        second trigger finds the card gone. The commander goes to the command
        zone, not the graveyard, so it has no card here to return. A finality
        creature is exiled and never reaches this method."""
        if (perm is None or perm.is_token or perm.card is self.commander
                or not OPP.watching(self, "Avacyn, Angel of Horror", perm)):
            return
        if not any(c is perm.card for c in self.avacyn_queue):
            self.avacyn_queue.append(perm.card)
            self.m["avacyn_triggers"] += 1

    def avacyn_returns(self):
        """The beginning of an end step -- yours (`end_step`) or an
        opponent's (`pod_end_step`), whichever comes first: every queued card
        STILL IN THE GRAVEYARD returns (§0z19 -- Shilgengar's ultimate or
        Sun Titan may have taken it meanwhile, and then the trigger does
        nothing). Through `make_permanent` and `creature_entered`, the path
        the ultimate's returns take, so the same ETBs fire (Massacre Wurm's,
        Sun Titan's and Twilight Shepherd's on every entry since §0z254;
        before it, on a CAST only).
        No finality counter: Avacyn's text gives none."""
        queue, self.avacyn_queue = self.avacyn_queue, []
        for card in queue:
            if not any(c is card for c in self.graveyard):
                self.m["avacyn_fizzled"] += 1
                continue
            remove_card(self.graveyard, card)
            perm = self.make_permanent(card, sick=True)
            if perm.card.is_creature:
                self.creature_entered(perm)
            self.m["avacyn_returns"] += 1

    def avacyn_feed(self):
        """THE AVACYN LINE, A POLICY SAID OUT LOUD (`avacyn_feed`, default
        on). After the second main phase -- every attacker has attacked --
        with Avacyn out and a FREE outlet (Shilgengar, Viscera Seer, Cartel
        Aristocrat), sacrifice every nontoken creature her trigger will
        bring back at this end step: Shilgengar makes Blood (toughness for
        an Angel), every death trigger fires, and the bodies are back before
        the pod's turn. Avacyn herself goes last, so she watches the rest.
        Not fed: tokens and finality creatures (they do not return) and the
        commander (it cannot be fed to itself). What a body loses -- its
        +1/+1 counters, Herald of War's included -- is not priced."""
        if (not self.cfg.get("avacyn_feed", True)
                or not self.has("Avacyn, Angel of Horror")):
            return
        free = self.commander_cast or self.has("Viscera Seer") \
            or self.has("Cartel Aristocrat")
        if not free:
            return
        fodder = [p for p in self.board
                  if p.card.is_creature and not p.is_token
                  and p.card is not self.commander
                  and id(p.card) not in self.finality]
        fodder.sort(key=lambda p: p.card.name == "Avacyn, Angel of Horror")
        for p in fodder:
            if p not in self.board:
                continue                     # §0z19: a trigger moved it
            if not any(q.card.name == "Avacyn, Angel of Horror"
                       for q in self.board):
                break                        # nobody is watching any more
            self.sacrifice(p, to_shilgengar=self.commander_cast)
            self.seer_scry()                         # §0z261
            self.m["avacyn_fed"] += 1

    def exiled_instead_of_dying(self, perm) -> bool:
        """"...with a FINALITY counter on it." CR 122.1b / the counter's
        reminder: "If a creature with a finality counter on it would die,
        exile it instead." So it does not die -- no death trigger fires --
        and it never reaches the graveyard. The optional protocol hook
        `opponents.destroy` asks (§0z75); `sacrifice` asks it too.
        No switch since Stage 3.4 (§0z335): the pre-§0z75 engine, where only
        Selenia's trigger honoured the counter, went with it."""
        return not perm.is_token and id(perm.card) in self.finality

    def sacrifice(self, perm, to_shilgengar=False):
        """A voluntary sacrifice — Viscera Seer, Cartel Aristocrat, Vampiric
        Rites, Skullclamp's death, or Shilgengar's own ability. Distinct from
        `opponents.destroy`, which is the pod answering something.

        A FINALITY creature is still SACRIFICED -- the cost is paid, so
        Shilgengar still makes its Blood -- but it is exiled instead of
        dying: no death triggers, no graveyard (§0z75)."""
        amt = self.blood_yield(perm)     # its toughness on the battlefield
        self.board.remove(perm)
        self.serenity_check()
        exiled = self.exiled_instead_of_dying(perm)
        if not perm.is_token and not exiled:
            self.graveyard.append(perm.card)
        self.m["creatures_sacrificed"] += 1
        if to_shilgengar:
            self.blood += amt
            self.m["blood_made"] += amt
            self.blood_created()
        if exiled:
            self.m["finality_exiled"] += 1
            return
        self.on_creature_death(1, perm)
        if not perm.is_token:
            self.after_died(perm)

    # -- §0z261: six clauses of fix 6 --------------------------------------

    def seer_scry(self) -> None:
        """VISCERA SEER: "Sacrifice a creature: Scry 1." Only when Seer is
        the outlet -- Shilgengar is preferred while it is out (its Blood),
        so Seer's sacrifices are the ones made without it. Scry 1 by
        trostani's rule (`scry1`): bottom a land once there are
        `scry_land_bottom` (5) lands out, a spell two over the land count
        while there are few. `seer_scry=False`: an outlet only."""
        if (self.commander_cast or not self.has("Viscera Seer")
                or not self.library):
            return
        self.m["seer_scry_ready"] += 1           # the reach
        self.m["seer_scrys"] += 1
        EN.scry(self, 1)                      # the one rule (§0z271)

    def mind_stone_crack(self) -> None:
        """MIND STONE: "{1}, {T}, Sacrifice this artifact: Draw a card."
        THE POLICY, said: after combat, from spare mana, once the lands are
        `mind_stone_min_lands` (6) -- a rock given up only when the mana is
        no longer short -- and the draw safe. `mind_stone_draw=False`: a rock
        only."""
        stone = next((p for p in self.board if p.card.name == "Mind Stone"
                      and not p.tapped), None)
        if stone is None or not draw_is_safe(self, 1):
            return
        lands = sum(1 for p in self.board if p.card.is_land)
        if lands < self.cfg.get("mind_stone_min_lands", 6):
            return
        self.m["mind_stone_ready"] += 1          # the reach
        stone.tapped = True                  # its {T}; it cannot pay itself
        if not self.pay({"gen": 1}):
            stone.tapped = False
            return
        self.board.remove(stone)
        self.graveyard.append(stone.card)
        self.draw(1)
        self.m["mind_stone_draws"] += 1

    def priest_unearth(self) -> None:
        """PRIEST OF FELL RITES' UNEARTH {3}{W}{B}: "Return this card from
        your graveyard to the battlefield. It gains haste. Exile it at the
        beginning of the next end step or if it would leave the battlefield.
        Unearth only as a sorcery." With haste its own ability -- "{T}, Pay 3
        life, Sacrifice this creature: Return target creature card from your
        graveyard to the battlefield" -- is live at once, and that sacrifice
        EXILES it (no death trigger). Taken on the Priest's own rule (life
        over 10, a creature card to return), after its battlefield copy.
        `priest_unearth=False`: the graveyard Priest is a blank."""
        if self.your_life <= 10:
            return
        priest = next((c for c in self.graveyard
                       if c.name == "Priest of Fell Rites"
                       and id(c) not in self.finality), None)
        if priest is None:
            return
        pool = [c for c in self.yard_creatures() if c is not priest]
        if not pool:
            return
        self.m["priest_unearth_ready"] += 1      # the reach
        if not self.pay({"gen": 3, "W": 1, "B": 1}):
            return
        remove_card(self.graveyard, priest)
        self.m["priest_unearths"] += 1
        best = max(pool, key=lambda c: c.mv)
        remove_card(self.graveyard, best)
        EN.pay_life(self, 3)               # the ability's cost
        self.m["life_lost_to_own_cards"] += 3
        # exiled as it leaves -- it never touches the battlefield's
        # payoffs for a sacrifice or a death
        perm = self.make_permanent(best, sick=True)
        if perm.card.is_creature:
            self.creature_entered(perm)
        self.m["single_reanimations"] += 1

    def bmc_modes(self) -> None:
        """BLACK MARKET CONNECTIONS, "choose one or more": Sell Contraband (a
        Treasure, 1 life), Buy Information (a card, 2 life), Hire a
        Mercenary (a 3/2 changeling -- EVERY creature type, so an Angel to
        this deck's Angel payoffs -- 3 life). THE POLICY, said: each mode in
        that order of cheapness while your life stays above `bmc_life_floor`
        (20) after paying it -- the card first, then the Treasure, then the
        body -- and Buy Information always when nothing else is taken, the
        old rule's one mode. `bmc_modes=False`: Buy Information alone.
        "Choose ONE or more" is not a may: at 2 life the card would be the
        last of it, so the Treasure is taken instead (`life_guard`, §0z340)."""
        floor = self.cfg.get("bmc_life_floor", 20)
        took = 0
        modes = (("draw", 2), ("treasure", 1), ("mercenary", 3))
        if self.your_life <= 2 and EN.life_guard(self):
            modes = (("treasure", 1),)
        for mode, life in modes:
            if took and self.your_life - life <= floor:
                continue
            if not took and mode != modes[0][0]:
                break
            self.your_life -= life
            self.m["life_lost_to_own_cards"] += life
            if mode == "draw":
                self.draw(1)
            elif mode == "treasure":
                self.treasures += 1
                self.m["treasures_made"] += 1
            else:
                tok = Card(name="Shapeshifter token",
                           types=frozenset({"Creature"}), power=3,
                           toughness=2, tags=frozenset({"angel", "cleric"}))
                perm = self.make_permanent(tok, sick=True, is_token=True)
                self.creature_entered(perm)
                self.m["bmc_mercenaries"] += 1
            self.m[f"bmc_{mode}"] += 1
            took += 1

    def sacrifice_response(self, perm, fate) -> bool:
        """`stack.sacrifice_in_response`'s hook (§0z345): the pod's removal is
        about to take `perm`. "Sacrifice another creature: Create a Blood
        token", or an Angel's toughness in them, while Shilgengar is out: free,
        and the creature was lost anyway. Without him or another free outlet,
        HIGH MARKET: "{T}, Sacrifice a creature: You gain 1 life." (§0z400)."""
        if perm.card is self.commander:
            return False
        if any(p.card is self.commander for p in self.board):
            self.sacrifice(perm, to_shilgengar=True)
            self.m["blood_in_response"] += 1
            return True
        if fate not in ("destroy", "dies", "exile") or self.has("Viscera Seer") \
                or self.has("Cartel Aristocrat"):
            return False
        market = next((p for p in self.board if p.card.name == "High Market"
                       and not p.tapped), None)
        if market is None:
            return False
        market.tapped = True
        self.sacrifice(perm, to_shilgengar=False)
        self.m["market_responses"] += 1
        self.trigger_gain(1)
        return True

    def self_protects(self, victim) -> bool:
        """CARTEL ARISTOCRAT: "Sacrifice another creature: This creature
        gains protection from the color of your choice until end of turn."
        `opponents.spot_removal`'s hook (§0z261): the pod's spot removal is
        aimed at the Aristocrat, so sacrifice another creature -- a token
        first, then the lowest threat, never the commander -- and name the
        removal's colour: it loses its target. THE JUDGEMENTS, said: the
        pod's removal is assumed coloured (a colourless one would not be
        stopped -- a small ceiling); a wrath is not targeted and is not
        stopped; the sacrifice is made only when it saves the Aristocrat,
        not for its other uses. `cartel_protects=False`: an outlet only."""
        if victim not in self.board or victim.card.name != "Cartel Aristocrat":
            return False
        fodder = [p for p in self.board if p.card.is_creature
                  and p is not victim and p.card is not self.commander]
        if not fodder:
            return False
        self.m["cartel_ready"] += 1              # either rule: the reach
        if not self.cfg.get("cartel_protects", True):
            return False
        sac = min(fodder, key=lambda p: (not p.is_token,
                                         OPP.threat_of(self, p)))
        self.sacrifice(sac, to_shilgengar=False)
        self.m["cartel_protects"] += 1
        return True

    def resplendent_step(self, attackers) -> None:
        """RESPLENDENT ANGEL: "{3}{W}{W}{W}: Until end of turn, this creature
        gets +2/+2 and gains lifelink." THE POLICY, said: as combat begins,
        on an attacking Resplendent, from what the main phase left -- the
        lifelink also feeds its own end-step Angel (5 life). Once a turn
        each. `resplendent_pump=False`: no code reads the ability."""
        for p in attackers:
            if p.card.name != "Resplendent Angel":
                continue
            self.m["resplendent_ready"] += 1     # the reach
            # once always; again while nothing in hand wants the mana
            while (self.resplendent_pump.get(id(p)) is not p or not any(
                    c.cost and not c.is_land and self.can_afford(c.cost)
                    for c in self.hand)):
                if not self.pay({"gen": 3, "W": 3}):
                    break
                again = self.resplendent_pump.get(id(p)) is p
                self.resplendent_count[id(p)] = (
                    self.resplendent_count.get(id(p), 1) + 1 if again else 1)
                self.resplendent_pump[id(p)] = p
                self.m["resplendent_pumps"] += 1

    def aristocrats_step(self):
        """Once a turn: feed spare TOKENS (never real cards, never the 4/4
        Angel tokens — see the module docstring) to whatever outlet is live,
        preferring Shilgengar so the Blood counts toward the ultimate."""
        payoff = any(self.has(n) for n in (
            "Blood Artist", "Zulaport Cutthroat", "Midnight Reaper",
            "Grim Haruspex", "Dark Prophecy", "Pitiless Plunderer",
            "Requiem Angel", "Voldaren Bloodcaster // Bloodbat Summoner"))
        payoff = payoff or self.commander_cast
        if not payoff:
            return
        fodder = [p for p in self.board if p.is_token and p.card.is_creature
                 and not p.sick and self.power_of(p) <= 1]
        fodder += self.bloodghast_fodder()               # item 24
        free_outlet = self.has("Viscera Seer") or self.has("Cartel Aristocrat") \
            or self.commander_cast
        # THE LAND OUTLETS (§0z115), one sacrifice each a turn ({T}):
        # High Market ("{T}, Sacrifice a creature: You gain 1 life") and
        # Phyrexian Tower ("{T}, Sacrifice a creature: Add {B}{B}" -- the
        # {B}{B} is not modelled: this engine floats no mana). Used only
        # when no free outlet is live; Shilgengar's own makes Blood.
        land_outlets = [] if free_outlet else [
            q for q in self.board if q.card.name in ("High Market",
                                                     "Phyrexian Tower")
            and not q.tapped]
        for p in fodder[:3]:
            if not free_outlet:
                if not land_outlets:
                    break
                outlet = land_outlets.pop(0)
                outlet.tapped = True
                self.sacrifice(p, to_shilgengar=False)
                self.m["land_outlet_sacs"] += 1
                if outlet.card.name == "High Market":
                    self.trigger_gain(1)
                continue
            self.sacrifice(p, to_shilgengar=self.commander_cast)
            self.seer_scry()                         # §0z261
        # Vampiric Rites: paid outlet, worth using on whatever fodder is left
        # even without a payoff on board, since it draws a card on its own.
        if self.has("Vampiric Rites"):
            leftover = [p for p in self.board if p.is_token and p.card.is_creature
                       and not p.sick and self.power_of(p) <= 1]
            for p in leftover[:2]:
                # Treasures pay for this too -- queued item 13. A Treasure is
                # any colour, so it covers the {B} pip as well as the {1}.
                if not self.pay({"gen": 1, "B": 1}):
                    break
                self.trigger_gain(1)
                self.draw(1)
                self.sacrifice(p, to_shilgengar=False)

    def blood_total(self) -> int:
        """Blood tokens you control: the plain ones and Bloodbat Summoner's
        Bats, which stay Blood tokens ("in addition to its other types")."""
        if not self.blood_bats:
            return self.blood
        return self.blood + sum(1 for p in self.board
                                if id(p) in self.blood_bats)

    def blood_created(self) -> None:
        """VOLDAREN BLOODCASTER (Scryfall 2026-11-17): "Whenever you create a
        Blood token, if you control five or more Blood tokens, transform this
        creature." Its back face, Bloodbat Summoner, is a 3/3 flier
        (`BLOODBAT_PT` over the front's 2/1), §0z229; no switch since Stage
        3.4 (§0z335)."""
        if self.blood_total() < 5:
            return
        for p in self.board:
            if p.card.name == BLOODCASTER and id(p) not in self.bloodbat_flipped:
                self.bloodbat_flipped[id(p)] = p
                self.m["bloodbat_transforms"] += 1

    def bloodbat_combat(self) -> None:
        """BLOODBAT SUMMONER: "At the beginning of combat on your turn, up to
        one target Blood token you control becomes a 2/2 black Bat creature
        with flying and haste in addition to its other types." A pilot's rule,
        said out loud: always one, while a plain Blood is left -- the Bat is
        still Blood for Shilgengar's ultimate (`blood_total`), so animating
        costs only the risk to the token. It attacks this combat (haste)."""
        for p in [q for q in self.board if id(q) in self.bloodbat_flipped]:
            if self.blood < 1:
                return
            self.blood -= 1
            bat = self.make_permanent(bat_token(), sick=False, is_token=True)
            self.blood_bats[id(bat)] = bat
            self.m["bloodbat_bats"] += 1

    def ult_fodder(self):
        """Creatures that may legally be fed to Shilgengar, best first.

        "Sacrifice ANOTHER creature" — never the commander itself. Bodies the
        ultimate will bring back sort ahead of bodies it will not -- tokens,
        and since §0z82 creatures carrying a finality counter, which are
        exiled -- and within each group the most Blood per body sorts first so
        the plan spends as few bodies as it can.
        """
        return sorted(
            (p for p in self.board
             if p.card.is_creature and p.card is not self.commander
             # a Bat is Blood already: fed, it nets nothing (§0z229)
             and id(p) not in self.blood_bats),
            key=lambda p: (not self.returns_if_fed(p), -self.blood_yield(p)))

    def giada_ready(self):
        """§0z261: an untapped Giada whose {T} is live (not summoning sick),
        or None -- off with `giada_mana=False`."""
        if not self.cfg.get("giada_mana", True):
            return None
        return self.giada_untapped()

    def giada_untapped(self):
        return next((p for p in self.board
                     if p.card.name == "Giada, Font of Hope"
                     and not p.tapped and not p.sick), None)

    def giada_cost(self, card, cost):
        """GIADA, FONT OF HOPE: "{T}: Add {W}. Spend this mana only to cast
        an Angel spell." (Scryfall, 2026-11-25.) The Angel's cost with one
        {W} paid by her -- a {W} pip if it has one, else {1} -- while she is
        ready; `cost` unchanged otherwise. With `cost=None`, only whether
        she would pay (None if not). Applied in the main phase only, where
        she taps for the one spell cast (§0z261); the Angels a response or a
        free cast puts in never ask."""
        giada = self.giada_ready()
        if giada is None or "angel" not in card.tags:
            return cost if cost is not None else None
        if cost is None:
            return card.cost
        cost = dict(cost)
        if cost.get("W", 0) > 0:
            cost["W"] -= 1
        elif cost.get("gen", 0) > 0:
            cost["gen"] -= 1
        else:
            return cost
        return cost

    def herald_cost(self, card):
        """Herald of War: "Angel spells and Human spells you cast cost {1}
        less to cast for each +1/+1 counter on this creature." (Scryfall,
        2026-09-29; §0z84.) Generic only, never below zero. Angels are the
        `angel` tag this engine already reads; Humans the generated HUMAN
        subtype set (§0z4). No switch since Stage 3.4 (§0z335)."""
        k = sum(max(0, p.counters) for p in self.board
                if p.card.name == "Herald of War")
        if not k or not ("angel" in card.tags or card.name in HUMAN):
            return card.cost
        cost = dict(card.cost)
        cost["gen"] = max(0, cost.get("gen", 0) - k)
        return cost

    def after_died(self, perm):
        """Optional protocol hook (§0z84): the dead creature's card is in the
        graveyard now -- called by `opponents.destroy` after its graveyard
        step, and by `sacrifice` below. `on_creature_death` runs BEFORE that
        on the destroy path, so anything that moves the card back out
        (persist) has to live here."""
        self.shepherd_persists(perm)

    def shepherd_persists(self, perm) -> bool:
        """Twilight Shepherd's PERSIST: "When this creature dies, if it had no
        -1/-1 counters on it, return it to the battlefield under its owner's
        control with a -1/-1 counter on it." (§0z84.) A -1/-1 counter is
        written as -1 on `counters`: +1/+1 and -1/-1 counters cancel in pairs
        (704.5q), so the net below zero is a Shepherd that has one, and one a
        +1/+1 counter has reached since persists again (§0z386; it was
        remembered for good before, which 702.79a does not say).
        A finality Shepherd never gets here: it was exiled (§0z75)."""
        if (perm is None or perm.is_token
                or perm.card.name != "Twilight Shepherd"
                or perm.counters < 0):
            return False
        at = next((i for i, c in enumerate(self.graveyard) if c is perm.card),
                  None)
        if at is None:                    # the card is not there to return
            return False
        self.graveyard.pop(at)
        back = self.make_permanent(perm.card, sick=True, counters=-1)
        self.m["shepherd_persists"] += 1
        self.creature_entered(back)
        return True

    def shepherd_loop_wants(self) -> int:
        """How many passes of `shepherd_loop` are worth making now."""
        cap = self.cfg.get("shepherd_loop_cap", 200)
        if self.has("Blood Artist") or self.has("Zulaport Cutthroat"):
            return cap                        # until the table is dead
        if any(self.has(n) for n in ("Bishop of Wings", "Pitiless Plunderer",
                                     "Requiem Angel")):
            return min(cap, 40)               # a board, or the mana
        if self.commander_cast and self.blood_total() < 12:
            return cap                        # two ultimates' Blood
        return 0

    def shepherd_loop(self) -> int:
        """GIADA + TWILIGHT SHEPHERD + A FREE OUTLET (§0z386). The Shepherd
        dies with no -1/-1 counter, persists back with one, and Giada's +1/+1
        counters cancel it (704.5q): again, for nothing. The outlet is
        Shilgengar, Viscera Seer or Cartel Aristocrat. Every pass is a death,
        an Angel entering and, with Shilgengar, the Blood.

        THE POLICY, said: in either main phase, as many passes as
        `shepherd_loop_wants` says (`shepherd_loop_cap`, 200 with a drain; 0
        never loops). It stops before a mandatory draw would deck you or cost
        the last 10 life (Midnight Reaper, Grim Haruspex, Dark Prophecy). The
        pod may answer the combo before the first pass (A6, §0z221)."""
        n = 0
        while self.result is None and n < self.shepherd_loop_wants():
            shep = next((p for p in self.board
                         if p.card.name == "Twilight Shepherd"
                         and not p.is_token and p.counters >= 0
                         and not self.exiled_instead_of_dying(p)), None)
            outlet = (self.commander_cast or self.has("Viscera Seer")
                      or self.has("Cartel Aristocrat"))
            if shep is None or not outlet or not self.has("Giada, Font of Hope"):
                break
            draws = sum(self.count(c) for c in (
                "Midnight Reaper", "Grim Haruspex", "Dark Prophecy"))
            if draws and (not draw_is_safe(self, draws)
                          or self.your_life - draws < 10):
                break
            if n == 0:
                pieces = [p for p in self.board if p is shep
                          or p.card.name in ("Giada, Font of Hope",
                                             "Shilgengar, Sire of Famine")]
                OPP.held_answer_window(self, "combo", pieces=pieces)
                if any(p not in self.board for p in pieces):
                    break
            self.sacrifice(shep, to_shilgengar=self.commander_cast)
            self.seer_scry()
            n += 1
        self.m["shepherd_loops"] += n
        return n

    def shepherd_etb(self):
        """Twilight Shepherd: "When this creature enters, return to your hand
        all cards in your graveyard that were put there from the battlefield
        this turn." (§0z84)"""
        there = self.was_in_play | self.to_yard_this_turn | {
            id(p.card) for p in self.land_entry_log[self.log_mark:]}
        back = [c for c in self.graveyard if id(c) in there]
        self.m["shepherd_noncreature"] += sum(
            1 for c in back if not c.is_creature)
        for c in back:
            at = next(i for i, x in enumerate(self.graveyard) if x is c)
            self.graveyard.pop(at)
            self.hand.append(c)
        self.m["shepherd_returns"] += len(back)

    def returns_if_fed(self, perm) -> bool:
        """Would the ultimate bring this creature back after it is fed?

        A token never comes back. Since §0z75 a creature with a FINALITY
        counter does not either: fed to Shilgengar it is exiled, not put in
        the graveyard. The plan used to treat every real card as returning --
        true until finality exiled, and the §0z42 shape the day it did: the
        rule changed what a sacrifice buys and the pilot kept its old
        arithmetic.
        """
        if perm.is_token:
            return False
        return not self.exiled_instead_of_dying(perm)

    def feed_order(self, plan) -> tuple:
        """`plan` with its anthem sources fed last, and the Blood it makes in
        that order: an Angel's toughness is read as it dies, after the anthems
        fed before it are gone (§0z400)."""
        gives = {NORN: 2, "Lyra Dawnbringer": 1, INVENTION: 1,
                 "Righteous Valkyrie": 2 if self._life_threshold() else 0}
        order = sorted(plan, key=lambda p: (p.card.name == NORN,
                                            p.card.name in gives))
        total, gone = 0, 0
        for p in order:
            total += self.blood_yield(p) - (gone if self.is_angel(p) else 0)
            gone += gives.get(p.card.name, 0)
        return order, total

    def ult_plan(self):
        """The sacrifices that would fire the ultimate THIS TURN, or None.

        `[]` means the Blood is already banked and nothing needs to die. See
        the module docstring for why this is arithmetic rather than a pilot's
        judgement call, and for the two conservatisms in it.
        """
        if self.cfg.get("shilgengar_sac_policy", "ultimate") != "ultimate":
            return None
        if not self.commander_cast:
            return None
        if not self.yard_creatures() and self.blood_total() >= 6:
            return None          # nothing to return; shilgengar_ultimate agrees
        need = 6 - self.blood_total()
        if need <= 0:
            return []
        chosen, gained = [], 0
        for p in self.ult_fodder():
            if gained >= need:
                break
            chosen, gained = self.feed_order([*chosen, p])
        if gained < need:
            return None
        # The line must be a real gain and not a shuffle: count what the
        # ultimate would put back against what this plan kills to pay for it.
        # Tokens are on the wrong side of that subtraction by construction —
        # they die and do not come back — which is what makes an Angel the
        # right fodder and a Spirit token the wrong one.
        returning = len(self.yard_creatures()) + sum(1 for p in chosen
                                                    if self.returns_if_fed(p))
        if returning - len(chosen) < self.cfg.get("shilgengar_ult_min_gain", 1):
            return None
        return chosen

    # -- Treasures as mana (queued item 13) --------------------------------
    #
    # "SACRIFICE THIS ARTIFACT: ADD ONE MANA OF ANY COLOR." Until 2026-09-10
    # this deck's Treasures were a COUNTER THAT ONLY REVEL IN RICHES READ:
    # they accumulated from Pitiless Plunderer, Smothering Tithe, Black Market
    # Connections and Wayfarer's Bauble, and nothing ever spent one. So the
    # three Treasure-makers were scored as though their Treasures did nothing
    # but count toward a ten-Treasure alternate win, and the commander's
    # ultimate was held a three-mana reserve it could often have paid out of
    # the pile instead.
    #
    # A Treasure is ANY COLOUR and it is a sacrifice, not a tap, so it is
    # available the turn it arrives and cannot be Stone Rained. It is modelled
    # as a unit of any colour appended AFTER the real mana, which is what lets
    # `pay()` below tell the two apart -- the same device
    # `azusa.main_phase` uses for Castle Garenbrig's restricted pool.
    ANY = frozenset({"W", "U", "B", "R", "G", "C"})

    def spendable_treasures(self):
        """How many Treasures the pilot is willing to spend as mana.

        NOT simply `self.treasures`, and the reason was MEASURED rather than
        anticipated. When Treasures first became mana (queued item 13) the
        engine spent them greedily, and the regenerated table moved exactly one
        row beyond its own error bar: **Revel in Riches +0.0081 -> +0.0025**,
        a 0.0056 drop against a +-0.0021 bar. The mechanism is not subtle --
        "at the beginning of your upkeep, if you control ten or more
        Treasures, you win the game", and the engine was cracking them for
        mana before the count could ever reach ten.

        THE OBVIOUS FIX WAS IMPLEMENTED, MEASURED, AND IS NOT SHIPPED. The
        pilot's answer is "with Revel in Riches out, Treasures are a win
        condition and not mana -- hoard them until the tenth". That is
        `treasure_hoard=True`, it is implemented below, and at N=3,000 paired
        it is **-0.0013 [-0.0033, +0.0003], p=0.16** against spending them
        greedily. It does not pay, and the reason is arithmetic: this deck
        makes **1.9 Treasures a game**, so ten is reached almost only when
        Smothering Tithe lands early, while the mana forgone is spent on every
        turn of every game. Revel's alternate win is 0.5% of games either way.

        So the DEFAULT IS GREEDY, and Revel in Riches' row falling from +0.0081
        to +0.0025 is not damage to be repaired -- it is the honest new value
        of a card whose resource now has a better use. The project's rule is to
        follow win rate, and the win rate declined to endorse the pilot's
        instinct. `treasure_hoard=True` is kept, because a future list with
        more Treasure generation would flip this and the seam should already
        exist when it does.
        """
        if (self.cfg.get("treasure_hoard", False)
                and self.has("Revel in Riches") and self.treasures < 10):
            return 0
        return self.treasures

    def available_mana(self):
        """The shared pool, then the Treasures the pilot will spend
        (`spendable_treasures`): any colour, OWNERLESS, appended AFTER the
        real mana.

        REAL MANA FIRST and Treasures only for what is left: a Treasure is a
        one-shot resource and a land is not, so spending the land first is
        strictly better and is what a pilot does. `can_pay` walks the pool in
        order and prefers the least flexible source, so appending the
        any-colour Treasures at the END gets this for free rather than by a
        special case. (`BaseGame.pay`, Stage 2.3, §0z328.)

        THE TREASURE'S WEIGHT: `ManaUnits.FOREIGN` (demand 0), or under
        `treasure_demand` the hand's demand for its colours
        (`engine.treasure_unit_weight`, item 60, §0z334).
        """
        n = self.spendable_treasures()
        units = (available_mana(self) + [TOWER_B] * self.tower_mana
                 + [self.ANY] * n)
        if n:
            w = EN.treasure_unit_weight(self, self.ANY)
            units.weights[-n:] = [w] * n
        return units

    def pay_from(self, cost, units, idx):
        """Tap the real sources `can_pay` chose and crack the Treasures.

        A Treasure's unit has no owner (`available_mana`), so the split is
        read off the owners. `real` is a filtered copy, so `spend` cannot see
        the cost: the painlands are charged here from the whole Payment
        (§0z115). `spend` counts the real half's `mana_spent`; the Treasures
        are counted here (§0z330)."""
        real = [i for i in idx if units.owners[i] is not None]
        floated = sum(1 for i in idx if units[i] is TOWER_B)
        self.tower_mana -= floated
        self.m["mana_spent"] += floated
        used = len(idx) - len(real) - floated
        spend(self, real, units)
        charge_coloured_pain(self, idx, units)
        if used:
            self.treasures -= used
            self.m["treasures_spent"] += used
            self.m["mana_spent"] += used

    def ult_reserve(self):
        """Mana to hold back through the main phase for the ultimate.

        Without this the ability is unaffordable in practice and the measured
        answer is a fact about the casting policy, not about the card:
        `main_phase` is greedy and `activations()` runs after it, so every
        point of mana is already spent by the time the ultimate is checked.
        Nothing is held back on a turn where the line is not live, so this
        costs the deck nothing on the turns it does not apply.
        """
        if self.ult_plan() is None:
            return 0
        # NOTHING NEEDS RESERVING IF THE TREASURES ALREADY COVER IT (queued
        # item 13). This is the half of that item with a real behavioural
        # consequence: §0t measured what holding three mana back COSTS, and
        # the answer was a fact about a policy that a pile of Treasures makes
        # unnecessary. A pilot sitting on three Treasures spends their whole
        # main phase and cracks the Treasures for the ultimate.
        if self.can_afford({"gen": 3}) and self.treasures >= 3:
            return 0
        return self.cfg.get("shilgengar_ult_reserve", 3)

    def ultimate_line(self):
        """Take the whole sac-for-Blood-then-reanimate line, if it is there.

        THE MANA IS CHECKED BEFORE ANYTHING DIES. `shilgengar_ultimate` also
        checks it and returns early, which would otherwise leave the Angels
        sacrificed and the ability uncast — paying the cost for none of the
        effect.
        """
        for _ in range(2):        # a second one needs six more Blood; rare
            plan = self.ult_plan()
            if plan is None:
                break
            if self.ult_payment() is None:
                break
            for p in plan:
                if p not in self.board:
                    continue      # a death trigger got to it first
                if self.is_angel(p):
                    self.m["angels_fed"] += 1
                if not p.is_token:
                    self.m["cards_fed"] += 1
                self.sacrifice(p, to_shilgengar=True)
            before = self.m["shilgengar_ults"]
            self.shilgengar_ultimate()
            if self.m["shilgengar_ults"] == before:
                break

    def ult_payment(self):
        """{W/B}{W/B}{W/B} as this board can pay it, or None. Each pip is
        white or black (107.4e): it was three generic, and Sol Ring paid two
        of them (§0z389)."""
        return next((c for c in ULT_COSTS if self.can_afford(c)), None)

    def enter_together(self, cards, finality=False) -> None:
        """"Return each creature card ..." is one event (§0z389, 603.6a):
        every card is in before any of them is told of the others, so a
        Righteous Valkyrie among them gains for each Angel AND Cleric, and
        Giada counts only the Angels that were there before."""
        for card in cards:
            remove_card(self.graveyard, card)
        self.together = list(self.board)
        perms = []
        for card in cards:
            if finality:
                self.finality.add(id(card))
                self.m["finality_marked"] += 1
            perms.append(self.make_permanent(card, sick=True))
        self.together = None
        for perm in perms:
            self.entry_etbs(perm.card)
        for perm in perms:
            self.creature_entered(perm)

    def shilgengar_ultimate(self):
        """{W/B}{W/B}{W/B}, sac 6 Blood: mass-reanimate the graveyard."""
        if not self.commander_cast or self.blood_total() < 6:
            return
        pool = self.yard_creatures()
        if not pool:
            return
        # Treasures may pay for this -- see pay() and queued item 13.
        cost = self.ult_payment()
        if cost is None or not self.pay(cost):
            return
        plain = min(6, self.blood)
        self.blood -= plain
        # The rest is Bloodbat Summoner's Bats, which are still Blood tokens
        # (§0z229): sacrificed, so each is a creature death too.
        for bat in [q for q in self.board if id(q) in self.blood_bats][:6 - plain]:
            self.sacrifice(bat, to_shilgengar=False)
            self.m["bloodbat_bats_spent"] += 1
        self.m["blood_spent"] += 6
        # Out of the graveyard FIRST, then resolve the ETB triggers. "Return
        # EACH creature card from your graveyard to the battlefield" is one
        # action, so every card has left the graveyard before a trigger goes
        # on the stack. Nothing in `angel_entered` touches the graveyard
        # today, so this is behaviour-neutral -- VERIFIED by regenerating this
        # deck's whole ablation table and diffing it byte for byte, not
        # argued -- but the interleaved form is the shape that crashed the
        # Azusa engine's Genesis Wave on 2026-09-07.
        # "...with a finality counter on it." Marked there, enforced in
        # yard_creatures(): such a card can never be returned again.
        self.enter_together(pool, finality=True)
        self.m["shilgengar_ults"] += 1
        self.m["shilgengar_reanimated"] += len(pool)

    # -- lifegain / Angel triggers -------------------------------------------

    def gain_life(self, amount):
        # Teferi's Protection: "your life total can't change" (§0z400)
        if amount <= 0 or OPP.phased_out(self):
            return
        # SELENIA, THE CURSED HEART (§0z74): "If you would gain life, you gain
        # twice that much life instead." A REPLACEMENT on the amount, so the
        # number of EVENTS is unchanged -- Archangel of Thune and Lyra below
        # still trigger once -- and it doubles what Resplendent Angel and
        # Speaker of the Heavens read. Two would quadruple (616.1); the card is
        # legendary, so that needs a copy, and `count` says it either way.
        #
        # Blood Artist, Zulaport Cutthroat and Vampiric Rites wrote
        # `your_life` directly until §0z75, so those gains were neither
        # doubled nor seen by Thune/Lyra; they call `trigger_gain` now.
        # Midnight Reaper and Dark Prophecy still write it directly -- they
        # LOSE life, which nothing here reads as an event.
        n_selenia = self.count("Selenia, the Cursed Heart")
        if n_selenia:
            doubled = amount * (2 ** n_selenia)
            self.m["selenia_extra_life"] += doubled - amount
            amount = doubled
        self.your_life += amount
        self.life_gained_this_turn += amount
        self.m["life_gained"] += amount
        self.m["lifegain_triggers"] += 1
        if self.has("Archangel of Thune"):
            for p in self.board:
                if p.card.is_creature:
                    p.counters += 1
        # LYRA, ARCHANGEL OF DAWN (Reality Fracture, preview text 2026-09-21):
        # "{2}{W} 3/3 flying. Whenever you gain life, put a +1/+1 counter on
        # each ANGEL you control."
        #
        # Archangel of Thune's trigger narrowed to one tribe, and it sits in
        # ITS OWN `if` rather than as an `elif` -- §0z28 is the finding that
        # says why: two cards on one hook are one indentation apart, and this
        # deck runs both. `is_angel` is the ONE place that question is answered
        # (tags from the deck module, and `make_angel_tokens` carries the tag),
        # so token Angels grow too, which is correct: the card says each Angel
        # you control and says nothing about tokens.
        #
        # ONE COUNTER PER EVENT, NOT PER POINT. `gain_life` is called once per
        # lifegain EVENT and the amount is its argument, so counting here is
        # counting events -- the distinction this project's karlov engine is
        # built around, and the same reading Archangel of Thune gets above.
        for _ in range(self.count("Lyra, Archangel of Dawn")):
            for p in self.board:
                if self.is_angel(p):
                    p.counters += 1
                    self.m["lyra_counters"] += 1

    def angel_entered(self, perm):
        """An Angel (or, for Righteous Valkyrie, a Cleric) entered under your
        control. `perm` is the permanent that just entered."""
        tags = perm.card.tags
        is_payoff_target = "angel" in tags or "cleric" in tags
        if is_payoff_target and self.has("Righteous Valkyrie") \
                and perm.card.name != "Righteous Valkyrie":
            self.gain_life(self.toughness_of(perm))
        if "angel" in tags and self.has("Bishop of Wings"):
            self.gain_life(4)
        if "angel" in tags and self.has("Youthful Valkyrie") \
                and perm.card.name != "Youthful Valkyrie":
            for p in self.board:
                if p.card.name == "Youthful Valkyrie":
                    p.counters += 1

    def agadeem_x(self, card, pool, reserve):
        """AGADEEM'S AWAKENING'S X (item 45, §0z248; the owner, 2026-11-22):
        "Return from your graveyard to the battlefield any number of target
        creature cards that each have a different mana value X or less."
        ({X}{B}{B}{B}.) Cast only when the graveyard holds a creature it can
        return; X the largest the pool affords above the ultimate's
        `reserve` (the rule every option here keeps), from 0 -- the old
        fixed 2 never cast it as anything but a blank -- and no larger than
        the biggest mana value there: past it the mana returns nothing more,
        so it is not spent (A JUDGEMENT, the one place this rule stops short
        of "largest"). A card cast this way is not played as a land; which
        face the land step plays is its own rule, unchanged (§0z151)."""
        targets = self.yard_creatures()
        if not targets:
            return None
        mvs = [int(t.free_mv) for t in targets]
        base = self.herald_cost(card)
        x = largest_x(card, base, pool, floor=0, ok=lambda x: (
            x <= max(mvs)
            and len(pool) - sum(x_cost(card, base, x).values()) >= reserve))
        if x is None or x < min(mvs):
            return None
        return x

    def agadeem_return(self, x):
        """Agadeem's Awakening resolves at X: the highest-priority creature
        card at each mana value X or less (`free_mv`: X is 0 in the
        graveyard), every one of them -- "any number of target" -- out of the
        graveyard first, then each enters (one action, as the ultimate's
        mass return is). No finality counter: that is the ultimate's."""
        best = {}
        for c in self.yard_creatures():
            mv = int(c.free_mv)
            if mv <= x and (mv not in best
                            or c.priority > best[mv].priority):
                best[mv] = c
        picks = [best[mv] for mv in sorted(best)]
        self.enter_together(picks)
        self.m["agadeem_x_casts"] += 1
        self.m["agadeem_x"] += x
        self.m["agadeem_returned"] += len(picks)

    def screen_etb(self, perm) -> None:
        """The candidates' "when this creature enters" (§0z388), here because
        every path a creature enters by calls `creature_entered`: the cast,
        the ultimate, Emeria, Priest, Sun Titan (603.6a).

        ANGEL OF INVENTION, fabricate 2: "put two +1/+1 counters on it or
        create two 1/1 colorless Servo artifact creature tokens." A POLICY,
        `invention_servos` (True): the Servos, 2/2s under her own anthem and
        Shilgengar's fodder; False is the counters.
        LINVALA, THE PRESERVER: "if an opponent has more life than you, you
        gain 5 life" and "if an opponent controls more creatures than you,
        create a 3/3 white Angel creature token with flying." Two triggers,
        each condition read as it resolves."""
        if perm.card.name == INVENTION:
            if not self.cfg.get("invention_servos", True):
                perm.counters += 2
                return
            for _ in range(2):
                self.make_creature_token(Card(
                    name="Servo token", power=1, toughness=1,
                    types=frozenset({"Artifact", "Creature"})))
                self.m["invention_servos"] += 1
        elif perm.card.name == LINVALA:
            foes = OPP.living(self)
            if any(o.life > self.your_life for o in foes):
                self.m["linvala_gains"] += 1
                self.gain_life(5)
            mine = sum(1 for p in self.board if p.card.is_creature)
            if any(o.creatures + o.goaded_birds > mine for o in foes):
                self.m["linvala_angels"] += 1
                self.angel_entered(self.make_permanent(
                    Card(name="Angel token", types=frozenset({"Creature"}),
                         power=3, toughness=3, flying=True,
                         tags=frozenset({"angel"})),
                    sick=True, is_token=True))

    def destiny_live(self, perm) -> bool:
        """Would she end a player this turn? 15 over the starting life, her
        own hit's gain counted (double strike, both ways)."""
        return (self.your_life + 2 * self.power_of(perm)
                >= self.cfg.get("starting_life", 40) + 15)

    def aim_attackers(self, groups, alive):
        """ANGEL OF DESTINY, WHERE THE PILOT SENDS HER (`destiny_aim`, a
        policy): "each player this creature ATTACKED this turn loses the
        game", so once the life is there (`destiny_live`) she attacks the
        player the damage is furthest from killing, the one with the most
        life. She need not connect. Otherwise the damage plan has her."""
        if not self.has(DESTINY) or not self.cfg.get("destiny_aim", True):
            return groups
        far = max(alive, key=lambda o: o.life)
        hers = [p for _o, grp in groups for p in grp
                if p.card.name == DESTINY and self.destiny_live(p)]
        if not hers:
            return groups
        ids = {id(p) for p in hers}
        out = [[o, [p for p in grp if id(p) not in ids]] for o, grp in groups]
        mine = next((grp for grp in out if grp[0] is far), None)
        if mine is None:
            out.append([far, hers])
        else:
            mine[1] = mine[1] + hers
        return out

    def destiny_damage(self) -> None:
        """ANGEL OF DESTINY (candidate, §0z388; Scryfall 2026-12-26):
        "Whenever a creature you control deals combat damage to a player, you
        and that player each gain that much life." One lifegain event a
        creature; a player the damage killed is gone and gains nothing. And
        whom she attacked is remembered for the end step."""
        self.destiny_marks = [(p, o) for o, grp in self.attacked for p in grp
                              if p.card.name == DESTINY]
        if not self.has(DESTINY):
            return
        for o, lost, through in self.combat_losses:
            left = lost
            for p in through:
                n = min(left, self.combat_dealt.get(id(p), (p, 0, False))[1])
                if n <= 0:
                    continue
                left -= n
                self.m["destiny_gains"] += 1
                self.trigger_gain(n)
                if o.alive:
                    o.life += n

    def destiny_end(self) -> None:
        """"At the beginning of your end step, if you have at least 15 life
        more than your starting life total, each player this creature
        attacked this turn loses the game." Hers only while she is here."""
        marks, self.destiny_marks = self.destiny_marks, []
        if self.your_life < self.cfg.get("starting_life", 40) + 15:
            return
        for perm, o in marks:
            if any(p is perm for p in self.board) and OPP.loses_the_game(self, o):
                self.m["destiny_kills"] += 1
        self.stamp_combat_lethal()

    def creature_entered(self, perm):
        self.screen_etb(perm)
        if self.is_angel(perm) or "cleric" in perm.card.tags:
            self.angel_entered(perm)

    # -- casting / ETB scripts ------------------------------------------------

    def resolve(self, card):
        self.m["mana_spent"] += 0  # spent already at the call site
        self.m["cards_drawn"] += 0
        if card.name in self.cfg.get("watch", ()):
            self.m["cast_test_card"] = 1
            self.m["test_card_turn"] = min(self.m["test_card_turn"], self.turn)

        if "wipe" in card.tags:
            OPP.resolve_own_wipe(self, spare_own="onesided" in card.tags,
                                 card=card)

        if card.script == "emeria_call":
            EN.emeria_shield(self)
            self.make_angel_tokens(2)

        if not card.is_permanent:
            self.graveyard.append(card)
            return

        tapped = bool(card.tapped)   # Marble Diamond: "enters tapped"
        perm = self.make_permanent(card, sick=not card.haste, tapped=tapped,
                                   cast=True)

        if card.script == "massacre_wurm":
            self.wurm_etb(card)

        if perm.card.is_creature:
            self.creature_entered(perm)
        if card.name == "Twilight Shepherd":
            self.shepherd_etb()
        if card.name == "Sun Titan":
            # "Whenever this creature enters OR ATTACKS" -- the ETB half; the
            # attack half is in combat().
            self._sun_titan_reanimate()
        return perm

    def wurm_etb(self, card):
        """MASSACRE WURM: "When this creature enters, creatures your opponents
        control get -2/-2 until end of turn." Out of `resolve` (§0z254), so a
        Wurm that enters any other way fires it too (`wurm_etb_returns`)."""
        # The -2/-2 kills each body of toughness 2 or less, and the drain is
        # paid by `on_pod_creature_deaths` -- the same hook a pod wrath
        # reaches, which the card's "whenever" also covers.
        OPP.minus_two_pod(self, card)        # rendmaw's rule, §0z151
        stamp = self.turn_stamp()            # the survivors' -2/-2, §0z400
        more = self.wurm_shrink[1] if self.wurm_shrink \
            and self.wurm_shrink[0] == stamp else 0
        self.wurm_shrink = (stamp, more + 1)
        self.m["wurm_shrinks"] += 1

    # -- casting and turn loop -----------------------------------------------

    def main_phase(self, reserve=0):
        """reserve: mana left unspent for Shilgengar's ultimate in
        `activations()`, which runs after this phase and after combat. Same
        mechanism as `lorehold.main_phase`'s miracle reserve, and for the same
        reason: a greedy main phase spends the mana an after-combat ability
        needs, and the ability then reads as a bad card rather than as one the
        casting policy never let itself use.

        `ult_reserve()` is read once, BEFORE the phase, so a plan that only
        becomes live because of a creature cast during this phase does not get
        its mana held back this turn. That understates the line slightly and
        is the safe direction: it can only ever fail to take the ultimate.
        """
        while True:
            # TREASURES ARE PART OF THE POOL (queued item 13): appended after
            # the real mana, so `can_pay` reaches for a land first and a
            # Treasure only for what the lands cannot cover.
            pool = self.available_mana()
            if not self.commander_cast:
                if self.pay(self.commander_cost()):
                    idx = self.spells_this_turn
                    self.spells_this_turn += 1
                    if OPP.countered(self, self.commander, idx):
                        self.commander_countered()
                        continue
                    self.make_permanent(self.commander, sick=True)
                    self.commander_cast = True
                    continue

            options = []
            mode_cost = {}
            xs = {}              # item 45: the X each option pays
            if any(c.name == MALAKIR for c in self.hand):
                self.m["malakir_seen"] += 1    # §0z251: either rule's reach
            if (self.giada_untapped() is not None
                    and any("angel" in c.tags for c in self.hand)):
                self.m["giada_seen"] += 1    # §0z261, either rule: the reach
            for c in self.hand:
                if c.is_land:
                    continue
                if not OPP.own_wipe_castable(self, c):     # §0z138
                    continue
                if OPP.hold_answer(self, c):      # item 24, change 2
                    continue
                if (c.name == AGADEEM
                        and self.cfg.get("agadeem_x", True)):     # §0z248, ON
                    x = self.agadeem_x(c, pool, reserve)
                    if x is not None:
                        options.append((c, None))
                        mode_cost[id(c)] = x_cost(c, self.herald_cost(c), x)
                        xs[id(c)] = x
                    continue
                # §1b: the best affordable MODE, not just the printed cost.
                # Only the card cast is priced (§0z149).
                _m = choose_mode_cost(c, OPP.wipe_mode_cost(
                    self, c, self.giada_cost(c, self.herald_cost(c)), pool),
                    pool, g=self)
                # THE RESERVE COUNTS THE WHOLE POOL, Treasures included: what
                # it exists to protect is the three mana the ultimate needs
                # after combat, and a Treasure pays that as well as a land
                # does. Reading it off `units` alone would hold lands back
                # while a pile of Treasures sat unspent beside them, which is
                # the policy artefact §0t warned about rather than a cost.
                # A payment spends one unit per mana of its cost.
                if (_m is not None
                        and len(pool) - sum(_m[0].values()) >= reserve):
                    options.append((c, None))
                    mode_cost[id(c)] = _m[0]
            if not options:
                if self.tower_sacrifice(reserve):
                    continue
                break
            pay_of = lazy_pay_of(mode_cost, pool)
            pick = lookahead_pick(           # item 18; greedy unless enabled
                self, options, pool, lambda it: cast_rank(self, it[0]),  # item 42
                cost_of=lambda it: mode_cost[id(it[0])], pay_of=pay_of)
            card, pay = pick[0], pay_of(pick)
            self.pay_from(mode_cost[id(card)], pool, pay)
            if id(card) in xs:
                self.m["x_spells_paid"] += 1     # item 45: paid, countered or not
            elif card.name == AGADEEM:
                # §0z248: the front face cast with no script -- a blank, and
                # the land lost. What `agadeem_x` replaces; either rule's
                # reach, counted as it is paid (countered or not).
                self.m["agadeem_blank_casts"] += 1
            remove_card(self.hand, card)
            giada = self.giada_ready()
            if giada is not None and self.giada_cost(card, None) is not None:
                giada.tapped = True          # §0z261: her {W} paid for it
                self.m["giada_mana"] += 1
            idx = self.spells_this_turn
            self.spells_this_turn += 1
            if card.name == SERENITY:
                self.serenity_check()
                self.serenity_mark = self.m["pod_engines_answered"]
            if OPP.countered(self, card, idx):
                self.spell_countered(card)
                continue
            if id(card) in xs:
                self.agadeem_return(xs[id(card)])
            self.resolve(card)
        self.tower_mana = 0              # unspent mana empties

    def activations(self):
        # SKULLCLAMP, "Equipped creature gets +1/-1": on a 1-toughness token
        # it dies to state-based actions, and `attach.wearer_died` draws the
        # two (§0z400).
        while self.has("Skullclamp") and draw_is_safe(self, 2):
            fodder = next((p for p in self.board if p.is_token
                           and p.card.is_creature
                           and self.toughness_of(p) == 1), None)
            if fodder is None or not AT.equip(self, "Skullclamp", fodder):
                break
            if self.toughness_of(fodder) <= 0:
                self.m["clamp_kills"] += 1
                OPP.destroy(self, fodder, destroys=False)

        # Priest of Fell Rites: {T}, pay 3 life, sac itself, sorcery-speed
        # reanimate. Unearth is `priest_unearth`.
        if self.count("Priest of Fell Rites") and self.your_life > 10:
            pool = self.yard_creatures()
            priest = next((p for p in self.board
                          if p.card.name == "Priest of Fell Rites"
                          and not p.sick and not p.tapped), None)
            if pool and priest is not None:
                best = max(pool, key=lambda c: c.mv)
                remove_card(self.graveyard, best)
                EN.pay_life(self, 3)
                self.sacrifice(priest, to_shilgengar=False)
                perm = self.make_permanent(best, sick=True)
                if perm.card.is_creature:
                    self.creature_entered(perm)
                self.m["single_reanimations"] += 1

        self.priest_unearth()                    # §0z261
        self.mind_stone_crack()                  # §0z261

        # Wayfarer's Bauble: "{2}, {T}, Sacrifice this artifact: search for a
        # basic land, put it onto the battlefield tapped." An activated
        # ability of a permanent already in play, not an ETB -- so it is
        # handled here rather than in resolve(), a turn or more after casting
        # in the model just as it would be at a real table.
        if self.has("Wayfarer's Bauble"):
            basics = [c for c in self.library
                      if c.is_land and c.name in ("Swamp", "Plains")]
            bauble = next((p for p in self.board
                          if p.card.name == "Wayfarer's Bauble"), None)
            if basics and bauble is not None and self.pay({"gen": 2}):
                self.board.remove(bauble)
                self.graveyard.append(bauble.card)         # it vanished, §0z389
                land = basics[0]
                remove_card(self.library, land)
                perm = self.make_permanent(land, sick=False, tapped=True)
                # The basic ENTERS: a landfall (§0z215, §0z208 item 2).
                if self.cfg.get("landfall_each", True):
                    self.m["landfall_lands"] += 1
                    self.landfall([perm])

        self.aristocrats_step()
        self.ultimate_line()
        self.shilgengar_ultimate()

    def pearl_sink(self):
        """Pearl Collector's lifelink sink, run after the postcombat main
        phase so it spends only what nothing else wanted (§0z74)."""
        pearl_collector_lifelink(
            self, self.pay, self.lifelink_of)

    def walker_step(self):
        """Thomil (§0z74). Sorcery speed, once per walker per turn; called
        after each main phase so a walker cast postcombat still activates."""
        thomil_step(
            self,
            make_zombie=lambda: self.make_creature_token(Card(
                name="Zombie token", types=frozenset({"Creature"}),
                power=2, toughness=2)),
            make_lord=lambda: self.make_creature_token(lord_of_the_pit_card()))

    # ---- combat (BaseGame.combat, §0z328 Stage 2.1) --------------------
    def combat_begins(self):
        self.bloodbat_combat()                   # §0z229
        # BLOODGHAST's haste, read as combat begins (item 24).
        if self.bloodghast_hasty():
            for p in self.board:
                if p.card.name == "Bloodghast" and p.sick:
                    p.sick = False
                    self.m["bloodghast_hasty"] += 1

    def choose_attackers(self):
        attackers = super().choose_attackers()   # the hold-back, §0z186
        self.resplendent_step(attackers)         # §0z261
        return attackers

    def declare_attackers(self, attackers):
        # Sun Titan: "whenever this creature enters OR ATTACKS" -- the attack
        # half. The ETB half fires in resolve()/sun_titan below.
        if any(p.card.name == "Sun Titan" for p in attackers):
            self._sun_titan_reanimate()
        # VAULT OF THE ARCHANGEL (§0z115), karlov's rule, now shared: it was
        # not modelled here at all.
        vault_of_the_archangel(self, attackers, self.pay)

        for p in attackers:
            # VIGILANCE (§0z186): every vigilant attacker stays untapped, and
            # an untapped creature blocks on the pod's turns (509.1a). Before
            # it, only Speaker of the Heavens' was read, by name, for its {T}
            # (§0z153); that old engine went with its switch (Stage 3.4).
            if OPP.taps_to_attack(self, p):
                p.tapped = True
            # Herald of War: "Whenever this creature attacks, put a +1/+1
            # counter on it." (§0z84)
            if p.card.name == "Herald of War":
                p.counters += 1
                self.m["herald_counters"] += 1
        return attackers

    def end_of_combat(self, attackers, dmg):
        self.record_combat(dmg)
        self.combat_lifelink(attackers)
        self.destiny_damage()                    # with it, §0z388
        self.stamp_combat_lethal()
        # SELUMA, LIGHT OF AYSEN (§0z74): "Whenever Seluma deals combat damage
        # to a player, return target Angel creature card from your graveyard
        # to the battlefield." Once per Seluma that CONNECTED -- a chump-blocked
        # Seluma triggers nothing, which is why this reads `hits_now` and not
        # `attackers`. The pool is recomputed per trigger (§0z19).
        for p in self.hits_now:
            if p.card.name != "Seluma, Light of Aysen" or self.result is not None:
                continue
            pool = [c for c in self.yard_creatures() if "angel" in c.tags]
            self.m["seluma_hits"] += 1
            if not pool:
                continue
            best = max(pool, key=lambda c: c.mv)
            remove_card(self.graveyard, best)
            back = self.make_permanent(best, sick=True)
            self.creature_entered(back)
            self.m["seluma_returns"] += 1

    def _sun_titan_reanimate(self):
        # The shared pick since §0z135 (§0u): this copy ranked by mana value
        # alone and read `mv`, not `free_mv` (X is 0 in the graveyard).
        best = sun_titan_pick(self.graveyard, exclude=self.finality)
        if best is None:
            return
        remove_card(self.graveyard, best)
        self.m["single_reanimations"] += 1
        if best.is_land:                 # its own entry, and a landfall
            start = len(self.land_entry_log)
            after_land_enters(self, enter_land(self, best))
            self.m["titan_lands"] += 1
            self.landfall(self.land_entry_log[start:])
            return
        perm = self.make_permanent(best, sick=True)
        if perm.card.is_creature:
            self.creature_entered(perm)

    def upkeep(self):
        # REVEL IN RICHES: "At the beginning of your upkeep, if you control
        # ten or more Treasures, you win the game." (§0z153; it was checked
        # at the end of your turn.) The pile has to survive the pod's round.
        if (self.cfg.get("revel_at_upkeep", True) and self.has("Revel in Riches")
                and self.treasures >= 10 and self.result is None):
            self.result = "win"
            self.m["turn_won"] = self.turn
            self.m["win_route"] = 2
            return
        # Lord of the Pit (Thomil's -5, §0z74): mandatory, first.
        lord_of_the_pit_upkeep(self, lambda p: self.sacrifice(p))
        # Elesh Norn's -2/-2 is static: what the pod cast since your last turn
        # died as it entered (§0z151). Read here, the first point you look.
        if self.has("Elesh Norn, Grand Cenobite"):
            norn = next(p.card for p in self.board
                        if p.card.name == "Elesh Norn, Grand Cenobite")
            self.m["norn_kills"] += OPP.minus_two_pod(self, norn,
                                                      static=True)
        if self.has("Phyrexian Arena"):
            self.draw(1)
            self.your_life -= 1
        if self.has("Black Market Connections") \
                and not self.cfg.get("bmc_main1", True):
            # THE OLD TIMING (`bmc_main1=False`): in the upkeep. Its text is
            # "at the beginning of your first main phase" (§0z215, §0z184
            # finding 7): `black_market_step`, after the draw.
            self.m["bmc_turns"] += 1                  # either rule: reach
            # "Choose one or more" -- approximated as always taking Buy
            # Information (draw a card, lose 2 life), the steady-value mode,
            # rather than trying to model the turn-by-turn choice among all
            # three. Said out loud: this undercounts the card's ceiling.
            self.draw(1)
            self.your_life -= 2
        n = tithe_treasures(self)                        # §0z151
        self.treasures += n
        self.m["treasures_made"] += n
        if self.has("Reya Dawnbringer"):
            pool = self.yard_creatures()
            if pool:
                best = max(pool, key=lambda c: c.mv)
                remove_card(self.graveyard, best)
                perm = self.make_permanent(best, sick=True)
                if perm.card.is_creature:
                    self.creature_entered(perm)
                self.m["single_reanimations"] += 1

    def combat_lifelink(self, attackers):
        """Combat damage is simultaneous (§0z215, §0z208 item 3): every
        lifelinker gains the damage it DEALT, read before the first gain puts
        Archangel of Thune's and Lyra's counters on. One event each, as
        Thune's ruling has it: `OPP.combat_lifelink`, the shared rule since
        §0z309 (510.2: combat damage is dealt at once). No switch since
        Stage 3.4 (§0z335): the old reading of each power after the earlier
        gains went with it."""
        if sum(1 for p in attackers if self.lifelink_of(p)) >= 2:
            self.m["lifelink_combats"] += 1           # the reach
        OPP.combat_lifelink(self, attackers)           # §0z309

    def black_market_step(self):
        """BLACK MARKET CONNECTIONS: "At the beginning of your FIRST MAIN
        PHASE, choose one or more" -- after the draw step, before the land
        drop (§0z215, §0z184 finding 7; it was taken in the upkeep). The
        mode is still always Buy Information, said out loud as it was."""
        if self.cfg.get("bmc_main1", True) \
                and self.has("Black Market Connections"):
            self.m["bmc_turns"] += 1                  # either rule: reach
            if self.cfg.get("bmc_modes", True):
                self.bmc_modes()
                return
            self.draw(1)
            self.your_life -= 2

    def end_step(self):
        self.destiny_end()                       # §0z388
        if self.result is not None:
            return
        self.avacyn_returns()
        # Resplendent Angel / Speaker of the Heavens both key off "gained 5+
        # life this turn" / "7+ over starting life", checked once here rather
        # than at every gain_life() call so a turn with several small gains is
        # counted correctly.
        if self.has("Resplendent Angel") and self.life_gained_this_turn >= 5:
            # "a 4/4 white Angel creature token with flying and vigilance"
            self.make_angel_tokens(1, vigilance=True)
        self.gain_mark = self.m["life_gained"]      # Resplendent, §0z153
        # THE LANDS' END-STEP ABILITIES, on the mana the turn left (§0z115).
        castle_locthwain(self, self.pay)
        self.castle_ardenvale()

    def speaker_step(self):
        """SPEAKER OF THE HEAVENS: "{T}: Create a 4/4 white Angel creature
        token with flying. Activate only if you have at least 7 life more than
        your starting life total and only as a sorcery." (§0z153,
        `speaker_taps`.) In the second main phase -- the last sorcery-speed
        moment, after combat's lifelink -- once per untapped Speaker that is
        not summoning sick. It made an Angel at the end step, untapped,
        sick or not, once however many Speakers."""
        if not self._life_threshold():
            return
        for p in self.board:
            if (p.card.name == "Speaker of the Heavens" and not p.tapped
                    and not p.sick):
                p.tapped = True
                self.make_angel_tokens(1)
                self.m["speaker_angels"] += 1

    def collect_tax(self, kind: str) -> None:
        """SMOTHERING TITHE: "If the player doesn't, you create a Treasure
        token" -- there for the rest of the round, not from your upkeep
        (§0z400)."""
        if kind != "tithe":
            return
        n = tithe_treasures(self)
        self.treasures += n
        self.m["treasures_made"] += n
        self.m["tithe_at_once"] += n

    def tower_sacrifice(self, reserve) -> bool:
        """PHYREXIAN TOWER: "{T}, Sacrifice a creature: Add {B}{B}." THE
        POLICY: an idle token, only when the two mana cast something in hand
        (or your commander) that the pool cannot (§0z400)."""
        tower = next((p for p in self.board if p.card.name
                      == "Phyrexian Tower" and not p.tapped), None)
        if tower is None or self.tower_mana:
            return False
        fodder = [p for p in self.board if p.is_token and p.card.is_creature
                  and self.power_of(p) <= 1] + self.bloodghast_fodder()
        if not fodder:
            return False
        pool = self.available_mana()
        tower.tapped, self.tower_mana = True, 2
        more = self.available_mana()
        wants = [] if self.commander_cast else [self.commander_cost()]
        wants += [self.giada_cost(c, self.herald_cost(c)) for c in self.hand
                  if not c.is_land and c.cost and "wipe" not in c.tags
                  and c.name != AGADEEM and not OPP.hold_answer(self, c)]
        if not any(can_pay(w, pool) is None and can_pay(w, more) is not None
                   and len(more) - sum(w.values()) >= reserve for w in wants):
            tower.tapped, self.tower_mana = False, 0
            return False
        self.sacrifice(fodder[0], to_shilgengar=False)
        self.m["tower_mana_sacs"] += 1
        return True

    def silent_clearing(self) -> None:
        """SILENT CLEARING: "{1}, {T}, Sacrifice this land: Draw a card." THE
        POLICY: at the end of your turn, on spare mana, with
        `clearing_min_lands` (7) lands out and the draw safe (§0z400)."""
        lands = [p for p in self.board if p.card.is_land]
        land = next((p for p in lands if p.card.name == "Silent Clearing"
                     and not p.tapped), None)
        if land is None or len(lands) < self.cfg.get("clearing_min_lands", 7) \
                or not draw_is_safe(self, 1):
            return
        land.tapped = True
        if not self.pay({"gen": 1}):
            land.tapped = False
            return
        self.board.remove(land)
        self.graveyard.append(land.card)
        self.draw(1)
        self.m["clearing_draws"] += 1

    def pod_end_step(self, i):
        """An opponent's END STEP (`opponents._pod_seat_round`).
        RESPLENDENT ANGEL: "At the beginning of EACH end step,
        if you gained 5 or more life this turn" -- that opponent's turn
        counts too (§0z153, `resplendent_each_end`): the life gained since the
        previous end step, yours or theirs."""
        if OPP.pod_turn(self) < 3 and (self.avacyn_queue
                                       or self.has("Resplendent Angel")):
            self.m["early_end_step_acts"] += 1       # §0z185's reach
        self.avacyn_returns()
        if not self.cfg.get("resplendent_each_end", True):
            return
        gained = self.m["life_gained"] - getattr(self, "gain_mark", 0.0)
        self.gain_mark = self.m["life_gained"]
        if gained >= 5:
            for _ in range(self.count("Resplendent Angel")):
                self.make_angel_tokens(1, vigilance=True)      # §0z186
                self.m["resplendent_pod_angels"] += 1

    def castle_ardenvale(self):
        """CASTLE ARDENVALE: "{2}{W}{W}, {T}: Create a 1/1 white Human
        creature token." (§0z115.) At the end step on spare mana, the castle
        tapped first so its own {W} cannot pay: a body for Shilgengar to eat
        (one Blood) or to chump with."""
        if not self.cfg.get("castle_ardenvale", True):
            return
        castle = next((p for p in self.board if p.card.name
                       == "Castle Ardenvale" and not p.tapped), None)
        if castle is None:
            return
        castle.tapped = True
        if not self.pay({"gen": 2, "W": 2}):
            castle.tapped = False
            return
        self.make_creature_token(Card(
            name="Human token", types=frozenset({"Creature"}),
            power=1, toughness=1))
        self.m["ardenvale_tokens"] += 1

    def on_land_given(self, perm):
        self.landfall([perm])

    def landfall(self, lands):
        """EVERY LAND THAT ENTERED is a landfall (§0z215, §0z208 item 2):
        Bloodghast's "may return" once if any did (the rest find it on the
        battlefield), and Emeria Shepherd once PER LAND, each checking that
        land for Plains. A cracked fetch is two lands, the fetch and its
        basic; `land_entry_log` (`engine.enter_land`) holds them."""
        if not lands:
            return
        self.bloodghast_landfall()
        if self.has("Emeria Shepherd"):
            for land in lands:
                self.emeria_return("Plains" in land_types(land.card))

    def emeria_return(self, plains):
        """Emeria Shepherd's landfall: "return target nonland permanent card
        from your graveyard to your hand; if that land is a Plains, you may
        return that card to the battlefield instead." """
        pool = [c for c in self.graveyard if c.is_permanent and not c.is_land
               and id(c) not in self.finality]
        if pool and self.cfg.get("shepherd_plains", True) and not plains:
            best = max(pool, key=lambda c: c.mv)
            remove_card(self.graveyard, best)
            self.hand.append(best)
            self.m["shepherd_to_hand"] += 1
        elif pool:
            best = max(pool, key=lambda c: c.mv)
            remove_card(self.graveyard, best)
            perm = self.make_permanent(best, sick=True)
            if perm.card.is_creature:
                self.creature_entered(perm)
            self.m["single_reanimations"] += 1

    def land_step(self):
        if self.cfg.get("landfall_each", True):              # §0z215
            start = len(self.land_entry_log)
            play_land(self)
            entered = self.land_entry_log[start:]
            self.m["landfall_lands"] += len(entered)
            self.landfall(entered)
            return
        # THE OLD RULE (`landfall_each=False`): Bloodghast on any new land,
        # Emeria once on the land COUNT rising -- §0u's shape in one method.
        before = sum(1 for p in self.board if p.card.is_land)
        lands_before = {id(p) for p in self.board if p.card.is_land}
        play_land(self)
        # Landfall for Bloodghast: did ANY land enter? Not the count, which a
        # karoo's bounce or a cracked fetch leaves unchanged (item 24).
        if any(p.card.is_land and id(p) not in lands_before
               for p in self.board):
            self.bloodghast_landfall()
        if sum(1 for p in self.board if p.card.is_land) > before \
                and self.has("Emeria Shepherd"):
            # Landfall: "return target nonland permanent card from your
            # graveyard to your hand; if that land is a Plains, to the
            # battlefield instead." Approximated as always to the battlefield
            # when possible, since this deck always prefers the body.
            pool = [c for c in self.graveyard if c.is_permanent and not c.is_land
                   and id(c) not in self.finality]
            # The battlefield only if THAT land is a Plains (§0z153,
            # `shepherd_plains`): a land that entered this step with the type.
            plains = any(p.card.is_land and id(p) not in lands_before
                         and "Plains" in land_types(p.card)
                         for p in self.board)
            if pool and self.cfg.get("shepherd_plains", True) and not plains:
                best = max(pool, key=lambda c: c.mv)
                remove_card(self.graveyard, best)
                self.hand.append(best)
                self.m["shepherd_to_hand"] += 1
            elif pool:
                best = max(pool, key=lambda c: c.mv)
                remove_card(self.graveyard, best)
                perm = self.make_permanent(best, sick=True)
                if perm.card.is_creature:
                    self.creature_entered(perm)
                self.m["single_reanimations"] += 1

    # -- Bloodghast (item 24) ----------------------------------------------

    def bloodghast_landfall(self):
        """BLOODGHAST, verified against Scryfall 2026-10-13: "This creature
        can't block. / This creature has haste as long as an opponent has 10
        or less life. / Landfall -- Whenever a land you control enters, you
        may return this card from your graveyard to the battlefield."

        Was KNOWN_BLIND for want of code (item 24). "You may" is always
        taken: a recursive body is what this deck sacrifices. A Bloodghast
        returned by the ultimate carries a finality counter and is exiled
        instead of dying (§0z75), so it never reaches `yard_creatures`.
        "Can't block" is read: `opponents.your_blockers` skips CANT_BLOCK
        under A2 (§0z199; item 46 corrected "inert" here)."""
        for card in [c for c in self.yard_creatures()
                     if c.name == "Bloodghast"]:
            remove_card(self.graveyard, card)
            perm = self.make_permanent(card, sick=True)
            self.creature_entered(perm)
            self.m["bloodghast_returns"] += 1

    def bloodghast_hasty(self) -> bool:
        """BLOODGHAST: "Haste as long as an opponent has 10 or less life."
        """
        return any(o.alive and o.life <= 10 for o in self.opponents)

    def bloodghast_fodder(self):
        """THE POLICY, said out loud: a Bloodghast joins the aristocrats
        step's fodder, after the tokens, when a land in hand will bring it
        back next turn -- the reason the card is in an aristocrats list.
        `bloodghast_fodder=False` is the naive pilot, who sacrifices tokens
        only (the old rule for every real card)."""
        if not self.cfg.get("bloodghast_fodder", True):
            return []
        if not any(counts_as_land_in_hand(c) for c in self.hand):
            return []
        return [p for p in self.board if p.card.name == "Bloodghast"
                and not p.is_token and not p.sick]


    # ---- the turn's phases (BaseGame.take_turn, §0z328) ---------------
    EOT_STATE = ("resplendent_pump", "resplendent_count")  # Resplendent Angel (§0z261)
    # A decided game stops after the upkeep and after each main phase.
    TURN_GATES = frozenset({"upkeep", "main1", "main2"})
    TURN_STATE = {"resplendent_pump": dict,          # §0z261, if the cleanup did not
                  "resplendent_count": dict,
                  "life_gained_this_turn": 0.0}

    def new_turn(self) -> None:
        """Twilight Shepherd's "this turn" begins: what is in play now."""
        self.serenity_check()
        self.to_yard_this_turn.clear()
        self.was_in_play = {id(p.card) for p in self.board if not p.is_token}
        self.log_mark = len(self.land_entry_log)

    def pod_upkeep(self, i: int) -> None:
        self.new_turn()                          # their turn is a turn

    shielded: dict = {}                       # Emeria's Call

    def indestructible_granted(self, perm) -> bool:
        return id(perm) in self.shielded

    def before_untap(self):
        self.shielded = {}                    # "until your next turn"
        self.new_turn()

    def turn_main1(self):
        self.black_market_step()                 # first main phase begins, §0z215
        self.land_step()
        self.main_phase(reserve=self.ult_reserve())
        if late_land_drop(self, ShilgengarGame.land_step):   # drawn in main 1, §0z182
            self.main_phase(reserve=self.ult_reserve())
        if self.shepherd_loop() and self.result is None:      # §0z386
            self.main_phase(reserve=self.ult_reserve())

    def turn_combat(self):
        self.walker_step()
        self.combat()

    def turn_main2(self):
        # "At the beginning of your SECOND MAIN PHASE" -- Pearl Collector (§0z74),
        # and THEN the sorcery-speed activations (Priest of Fell Rites, the
        # equips, the aristocrats step), which are main-phase actions: they ran
        # before the trigger, in combat, so their life counted toward Pearl's 4
        # (§0z215, §0z184 finding 7). `main2_order=False` is the old order.
        if self.cfg.get("main2_order", True):
            pearl_collector_trigger(self, self.life_gained_this_turn)
            self.activations()
        else:
            self.activations()
            pearl_collector_trigger(self, self.life_gained_this_turn)
        late_land_drop(self, ShilgengarGame.land_step)       # main 2 begins
        self.main_phase()
        if late_land_drop(self, ShilgengarGame.land_step):   # drawn in main 2
            self.main_phase()
        if self.shepherd_loop() and self.result is None:      # §0z386
            self.main_phase()

    def turn_end(self):
        self.walker_step()
        self.speaker_step()                      # sorcery speed, §0z153
        self.pearl_sink()
        self.silent_clearing()                   # §0z400
        self.serenity_check()
        self.avacyn_feed()                       # a policy, `avacyn_feed`
        self.end_step()
        # Revel in Riches — its OWN Treasure generation is model-blind (needs
        # opponents' creatures to die as discrete events), but Treasures from
        # every other source still count toward the alternate win. "At the
        # beginning of your UPKEEP" since §0z153 (`revel_at_upkeep`, in `upkeep`).
        if (self.has("Revel in Riches") and self.treasures >= 10
                and self.result is None
                and not self.cfg.get("revel_at_upkeep", True)):
            self.result = "win"
            self.m["turn_won"] = self.turn
            self.m["win_route"] = 2
        # CYCLING on the mana the turn left (§0z226): Angel of the Ruins'
        # plainscycling.
        if self.result is None:
            cycle_step(self, self.pay)


def take_turn(g):
    """The module's entry point, kept for its callers: the turn itself is
    `engine.BaseGame.take_turn` (§0z328)."""
    g.take_turn()


def simulate(deck, commander, cfg, seed):
    return run_game(lambda: ShilgengarGame(deck, commander, cfg, seed),   # §0z328
                    take_turn, cfg)
