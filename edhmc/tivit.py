"""
edhmc.tivit — the Tivit, Seller of Secrets engine.

    Tivit, Seller of Secrets  {3}{W}{U}{B}  6/6 flying, ward {3}
      Council's dilemma — Whenever Tivit ENTERS OR DEALS COMBAT DAMAGE TO A
      PLAYER, each player votes for evidence or bribery. Evidence: investigate
      (a Clue). Bribery: a Treasure.
      While voting, you may vote an additional time.

WHAT THIS DECK ACTUALLY DOES, and therefore what the engine has to model:

  1. TIVIT MAKES ARTIFACTS ON A TRIGGER YOU CAN REPEAT. Every vote makes one,
     and there is no mode that makes none, so the pod cannot vote you out of
     it. In a four-player game that is five artifacts a trigger (your two
     votes plus three opponents').
  2. ACADEMY MANUFACTOR TRIPLES IT. "If you would create a Clue, Food, or
     Treasure token, instead create one of each" -- five votes become FIFTEEN
     artifacts, five of them Treasures.
  3. TREASURES PAY FOR THE BLINK THAT MAKES MORE TREASURES. Deadeye Navigator
     soulbound to Tivit is "{1}{U}: dilemma" -- two mana in, one dilemma out.
     The loop gains when (your votes) x (token kinds) > 2, and Tivit alone
     is exactly 2 x 1 = 2: break even in Treasures, with the pod's votes as
     Clues and an ETB each time -- a combo, run to the cap (§0z217; it
     stopped there before). Academy Manufactor (x3 kinds) or one extra-vote
     creature (3 votes) makes it gain mana as well. See
     deadeye_loop() for the measured numbers -- the two-route finding came out
     of the ablation and corrected what this file originally claimed.
  4. THE PILE CONVERTS. Time Sieve turns five artifacts into an extra turn;
     Marionette Master and Disciple of the Vault turn them into damage;
     Revel in Riches and Mechanized Production are outright alternate wins.

WHAT IS DELIBERATELY NOT MODELLED, so no one reads a zero as a verdict:

  * Opponents' permanents, as everywhere else in this project. Every targeted
    removal spell in the list ablates to ~0 for that reason and is in
    KNOWN_BLIND, not because the cards are bad.
  * The choice of WHICH permanent a vote exiles (Council's Judgment), and
    Vault 11's votes -- except under `pod_threats`, where both vote on a
    pod permanent (§0z138).
  * (Ward {3} IS modelled since §0z224: `opponents.ward_choice` -- the pod
    pays it on top of its spell, else aims elsewhere.) Ghostly Prison and
    Propaganda as attack taxes -- the
    opponent model's combat is a share, not a set of declared attackers.
    Under `pod_threats` the Prisons tax the pod's attacks at you
    (`opponents.attack_tax_through`, §0z138). Both Prisons are `fog`-tagged, a
    tag nothing reads.
  * Illusion of Choice's card draw is modelled; its vote control is the point
    and IS modelled (see voting.vote_control).

The vote model, and why its default is deliberately pessimistic, is in
edhmc/voting.py. Read that before trusting any number about a vote card.
"""

from __future__ import annotations


from edhmc.engine import (
    monologue_treasures, cycle_step, late_land_drop, remove_card, BaseGame,
    finish, lookahead_pick, cast_rank, Metrics, Board, Card, Permanent,
    can_pay, play_land, engine_cfg, choose_mode_cost, lazy_pay_of, can_afford,
    largest_x, x_cost, CRNStreams, crn_randrange, crn_shuffle, make_rng,
    enter_loyalty, walker_ready, walker_dies_at_zero, draw_is_safe,
    is_artifact, run_game, spend, charge_coloured_pain)
from edhmc import engine as EN
from edhmc.decks._evasion import LEGENDARY
from edhmc import opponents as OPP
from edhmc import attach as AT                    # §0z400
from edhmc import pod_copies as CP
from edhmc import pod_decks as PD
from edhmc import pod_yokes as YO
from edhmc import pod_permanents as PP
from edhmc import pod_theft as TH
from edhmc import voting as V
from edhmc import sagas as S

TOKEN_KINDS = ("Treasure", "Clue", "Food")


class TivitGame(BaseGame):
    # Idyllic Tutor (§0z391): Mechanized Production, which copies an artifact
    # token each upkeep and wins at eight; the priority order took another
    # enchantment. +0.0045 at T20, +0.0098 at T10.
    FETCH = {"idyllic_tutor": ((99, ("Mechanized Production",
                                     "Rhystic Study")),)}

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
        self.extra_turns = 0
        self.illusion_active = False
        self.exiled_by = {TRIAL: []}    # §0z382, `opponents.piece_exiled`
        self.ephemerate_rebound = 0     # turn on which the rebound copy casts
        self.pile_digging = False       # §0z218: no dig inside a dig
        self.rebound_card = None        # Ephemerate, exiled until then
        self.cyberdrive_turn = -1       # turn Cyberdrive Awakener entered
        self.tokens_at_start = {}       # §0z273: the piles as the turn began
        self.animated = {}              # id -> (Permanent, pile) (§0z273)
        self.lost_life_now = {}         # id -> the opponents that lost life this turn (§0z388)
        self.teysa_turn = None          # the turn Teysa's Clue trigger was used
        self.drawn_turn = (None, 0)     # (turn, your cards drawn in it)
        self.tataru_turn = None         # the turn Tataru last triggered (§0z381)
        # §0z274: Havengul Laboratory's transform.
        self.clues_sacrificed_turn = 0  # since your untap
        self.havengul_mystery = None    # the land, while it is the Mystery
        self.havengul_creature = None   # the creature the Mystery returned
        self.result = None
        # Token piles. Ints rather than Permanents: none of them is a creature
        # and nothing in this deck reads an individual one.
        self.tokens = {k: 0 for k in TOKEN_KINDS}
        # POWERSTONES (Dyfed, §0z74) are a pile like the three above but NOT
        # one of TOKEN_KINDS: that tuple is Academy Manufactor's "one of each"
        # replacement, which a Powerstone is not part of. In `tokens` so that
        # `artifact_count`, Cyberdrive and Time Sieve's fuel all see them.
        self.tokens["Powerstone"] = 0
        self.powerstones_tapped = 0     # of the pile; they untap each turn
        # §0z267: Treasures that entered TAPPED (Kambal's copies) -- in the
        # pile, artifacts for every payoff, but no mana until your untap.
        self.treasures_tapped = 0
        self.kambal_copy_turn = None    # the turn Kambal last copied
        self.mech_target = None         # §0z270: what Mechanized enchants
        self.venser_return = False      # Tivit is in exile until end step
        self.soldier_tokens = 0         # Lieutenants / Vault 11, real bodies
        # A Saga's lore counters, by id (`edhmc.sagas`' protocol, §0z321):
        # every Permanent is held for the game (`begin_game`, §0z100), so an
        # id is identity while it is in here, and `sagas.prune` drops one
        # that left (§0z83's bug, a freed id handed to a token, cannot recur).
        self.lore = {}
        self.cast_x = None              # item 45: (card, X) resolving

        cfg.setdefault("shroud_sources", ("Lightning Greaves",))
        cfg.setdefault("protection_cards", ())
        self.opponents, self.opp_rolls, self.counter_rolls = OPP.make_pod(cfg, seed)
        OPP.init_life(self)

        self.m = Metrics({
            "damage": 0.0, "drain_damage": 0.0, "combat_damage": 0.0,
            "cards_drawn": 0, "spells_cast": 0,
            "x_spells_paid": 0, "torment_x_casts": 0, "torment_x": 0,
            "mana_spent": 0, "mana_floated": 0, "stranded_mv": 0,
            "turn_lethal": 99, "turn_won": 99,
            "removal_eaten": 0, "ae_removal_eaten": 0, "wipes_suffered": 0,
            "countered": 0, "protected": 0,
            "cast_test_card": 0, "test_card_turn": 99,
            "test_card_answered": 0, "test_card_removed": 0,
            "test_card_countered": 0,
            # --- the vote ---
            "votes_cast": 0, "dilemmas": 0, "councils": 0, "councils_won": 0,
            "votes_with_you": 0,        # an opponent's vote that joined yours
            "judgment_exiled": 0,       # Council's Judgment, everybody's picks
            "trial_guilty": 0, "trial_returned": 0,      # §0z382
            "trespassers_stunned": 0,   # Trap the Trespassers' counters
            "offers_taken": 0, "grudge_damage": 0.0, "unity_scrys": 0,
            "illusion_turns": 0,
            # --- the artifact engine ---
            "treasures_made": 0, "clues_made": 0, "food_made": 0,
            "artifacts_made": 0, "manufactor_extra": 0,
            # Reality Fracture, 2026-09-21 (preview text).
            "memnarch_draws": 0,
            "treasures_spent": 0, "clues_cracked": 0,
            "blinks": 0, "deadeye_activations": 0, "combo_iterations": 0,
            # §0z216, the owner's Greaves policy -- its reach counters
            "greaves_moved_off": 0, "greaves_shroud_withheld": 0,
            "greaves_haste_withheld": 0, "greaves_blinks_refused": 0,
            "greaves_ephemerate_held": 0,
            "deadeye_breakeven_continues": 0,     # §0z217
            "deadeye_saves": 0, "ephemerate_saves": 0, "sieve_blinks": 0,
            "deadeye_other": 0, "rebounds_cast": 0,      # §0z400
            "bats_sacrificed": 0, "rhystic_draws": 0,
            "farewell_lands": 0, "farewell_graveyards": 0,
            "pile_digs": 0, "pile_dig_draws": 0,  # §0z218
            "capped_drain_wins": 0,               # §0z218
            "tivit_triggers": 0, "extra_turns": 0,
            "sieve_activations": 0, "sieve_chain_max": 0, "sieve_real_fuel": 0,
            # `extra_turns` is turns GRANTED; these two are what was actually
            # taken and how many rounds the pod got. The gap between granted and
            # taken is what the discarded-chain bug used to throw away.
            "extra_turns_taken": 0, "pod_rounds": 0,
            "tivit_combat_triggers": 0,        # §0z91
            # --- routes out ---
            "win_route": 0, "loss_route": 0,
            "token_drain": 0.0, "artifact_drain": 0.0,
        })
        self.damage_by_turn = []

    # -- helpers ------------------------------------------------------------

    # URZA'S CONSTRUCT: "This token gets +1/+1 for each artifact you control."
    # Its P/T is DYNAMIC and must be read live, never frozen at creation --
    # §0z3 is the record of what freezing one costs: Ka-Zar was measured as a
    # 16/16 instead of a 3/2 because a dynamic body went into the wrong set,
    # and every number in that batch had to be restated.
    URZA_CONSTRUCT = "Construct token"

    # -- the Saga protocol (`edhmc/sagas.py`, §0z321) -------------------------

    def resolve_chapter(self, perm, n):
        TIVIT_CHAPTERS[perm.card.name][n](self, perm)

    def sacrifice(self, perm):
        """714.4's sacrifice of a Saga: to the graveyard, as tivit's own
        Saga code always did (§0z83). No sacrifice payoff in tivit's lists
        reads an enchantment."""
        if perm in self.board:
            self.board.remove(perm)
            self.graveyard.append(perm.card)

    def response_pay(self, cost, dry=False, now=False) -> bool:
        """Pay `cost` with the mana you held up through the pod's turn
        (item 24 change 3, §0z134; `opponents.respond`). `dry` only asks
        whether it could be paid. ONLY called under `pod_responses`."""
        return affordable(self, cost) if dry else pay(self, cost)

    # -- mana (BaseGame.pay, Stage 2.3, §0z328) ----------------------------

    def available_mana(self, powerstones: bool = False):
        """`tivit_shared_mana` (ON, the owner, §0z331): the shared pool
        (`shared_pool`); OFF, tivit's own `mana_units` as it always was."""
        if self.cfg.get("tivit_shared_mana", True):
            return shared_pool(self, powerstones)
        return mana_units(self, powerstones)

    def pay_from(self, cost, units, idx):
        """The shared pool's payment (`shared_pay_from`). Under the old pool
        a payment is made by `pay` itself and never reaches here."""
        shared_pay_from(self, cost, units, idx)

    def flying_granted(self, perm) -> bool:
        """CYBERDRIVE AWAKENER (§0z273): "Other artifact creatures you
        control have flying." The `opponents.flying_of` hook: Academy
        Manufactor, and the artifacts its ETB animates (`cyberdrive_
        animate`). `cyberdrive_text=False`: not read, the old rule."""
        if not self.has(CYBERDRIVE):
            return False
        c = perm.card
        if (c.name == CYBERDRIVE or "Artifact" not in c.types
                or not OPP.is_creature_now(self, perm)):
            return False
        self.m["cyberdrive_seen"] += 1          # the reach
        return True

    def on_creature_exiled(self, n):
        """A creature exiled from the battlefield, from shared code
        (`opponents.piece_exiled`: your exile answers on a pod creature):
        §0z269."""
        soulherder_counters(self, n)

    def on_token_left(self, perm):
        """Exiled or bounced by the pod: Nadier's Nightblade (§0z340)."""
        creature_token_left(self, 1)

    def sweep_artifact_tokens(self, to_graveyard):
        """Every pile goes (`opponents.sweep_counted_tokens`, §0z380). They
        LEAVE, so Nadier's Nightblade pays for each; Disciple of the Vault
        and Marionette Master pay if they reach the graveyard. Not a
        sacrifice: no Mirkwood Bats, no Havengul count."""
        n = sum(self.tokens.values())
        if n <= 0:
            return 0
        clues = self.tokens["Clue"]
        for k in self.tokens:
            self.tokens[k] = 0
        self.treasures_tapped = self.powerstones_tapped = 0
        token_left_drain(self, n)
        if to_graveyard:
            _artifacts_left(self, n)
            if clues:
                teysa_clue_died(self)
        return n

    def on_pod_permanent_died(self, o, p):
        """`pod_permanents.leave`: an opponent's permanent went to its
        graveyard."""
        pod_artifact_died(self, o, p)

    def you_sacrificed(self, perm):
        """An edict of theirs took a token: Mirkwood Bats."""
        if perm.is_token and self.has("Mirkwood Bats"):
            bats_sacrificed(self, 1)

    def pod_tokens_enter(self, kind, n, p=1, t=1, fly=False):
        """Tokens an opponent creates, from shared code (`opponents.
        pod_gift`'s Treasures, An Offer You Can't Refuse's): §0z267."""
        pod_tokens_enter(self, kind, n, p, t, fly)

    def draw(self, n=1):
        """MR. SPOCK, SCIENCE OFFICER (candidate, 2026-10-23): "If you would
        draw a card, draw two cards instead." A replacement on EVERY draw --
        the draw step, a Clue, Rhystic Study, Memnarch -- so it lives here,
        on the one path all of them take. Legendary, so one Spock. The
        doubled draws can deck you, and `drew_from_empty` charges it (§0z42);
        the OPTIONAL draws ask `spock_draw_safe` first. `spock_text=False`
        is the 2/4 blank."""
        before = self.m["cards_drawn"]
        if self.cfg.get("spock_text", True) and self.has(SPOCK):
            super().draw(2 * int(n))
            self.m["spock_extra_draws"] += max(
                0, self.m["cards_drawn"] - before - int(n))
        else:
            super().draw(n)
        investigator_drawn(self, self.m["cards_drawn"] - before)

    def on_opponent_lost_life(self, o, loss):
        """Who lost life this turn, for Teysa (§0z388)."""
        self.lost_life_now[id(o)] = o

    def power_of(self, perm):
        if perm.card.name == self.URZA_CONSTRUCT:
            return perm.card.power + perm.counters + self.artifact_count()
        if perm.card.name == THOPTER and self.has(STRIDEHANGAR):
            return perm.card.power + perm.counters + 1
        # ALELA (candidate, §0z388): "Other creatures you control with flying
        # get +1/+0." Read now, so Cyberdrive's grant counts.
        if (self.has(ALELA) and perm.card.name != ALELA
                and OPP.flying_of(self, perm)):
            return perm.card.power + perm.counters + 1
        return perm.card.power + perm.counters

    def toughness_of(self, perm):
        if perm.card.name == self.URZA_CONSTRUCT:
            return perm.card.toughness + perm.counters + self.artifact_count()
        if perm.card.name == THOPTER and self.has(STRIDEHANGAR):
            return perm.card.toughness + perm.counters + 1
        return perm.card.toughness + perm.counters

    def artifact_count(self) -> int:
        """Everything Time Sieve, Marionette Master and Disciple of the Vault
        can actually see: token artifacts, artifact permanents, and the three
        ARTIFACT LANDS, which are artifacts as well as lands."""
        n = sum(self.tokens.values())
        for p in self.board:
            if "Artifact" in p.card.types:
                n += 1
        return n

    @property
    def greaves_on_tivit(self) -> bool:
        """§0z216: Lightning Greaves is on Tivit (`attach.bearer`)."""
        on = AT.bearer(self, GREAVES)
        return on is not None and on.card is self.commander

    def wear_step(self, before_combat=False) -> None:
        greaves_step(self)              # the owner's policy, §0z216

    def self_protects(self, perm) -> bool:
        """The pod's spot removal is aimed at `perm`: blink it in response
        (`save_by_blink`, §0z400)."""
        return save_by_blink(self, perm)

    def collect_tax(self, kind) -> None:
        """Rhystic Study's card ("you may draw") and Monologue Tax's
        Treasure, the moment they are owed (§0z400)."""
        if kind == "monologue":
            make_token(self, "Treasure", monologue_treasures(self))
        elif kind == "rhystic":
            for _ in range(OPP.take_owed(self, "rhystic")):
                if self.result is not None or not spock_draw_safe(self, 1):
                    break
                self.draw(1)
                self.m["rhystic_draws"] += 1

    def on_pod_draw(self, o):
        """An opponent drew a card (`pod_decks.draw`): Tataru Taru hears it."""
        tataru_hears(self, o)

    def on_pod_creature_deaths(self, o, n):
        """The `opponents.kill_pod_bodies` hook (item 24, change 1)."""
        on_pod_creature_deaths(self, o, n)

    def make_tokens(self, n, p, t, subtype="", tapped=False, artifact=False,
                    flying=False):
        """Real creature tokens (Soldiers, Rabbits). NOT the artifact piles.

        `artifact` types the token as an Artifact Creature, which is what Sai's
        Thopters and Urza's Construct are. It matters beyond flavour:
        `artifact_count()` counts board permanents carrying the type, and Time
        Sieve, Marionette Master and Disciple of the Vault all read it.
        """
        n = int(n)
        # ANOINTED PROCESSION -- HALF OF IT. This engine has TWO token paths,
        # this one and the module-level make_token() for the Clue/Food/Treasure
        # piles, and the doubler has to be said in BOTH or it silently covers
        # only half the card. That is §0z4's exact finding about mana doublers
        # ("said in available_mana AND spend or it does nothing"), and tivit is
        # the one deck where the token version of the trap is live.
        if self.has("Anointed Procession"):
            n *= 2
        types = {"Creature", "Artifact"} if artifact else {"Creature"}
        for _ in range(n):
            tok = Card(name=f"{subtype or 'Token'} token",
                       types=frozenset(types), power=p, toughness=t,
                       flying=flying)
            self.board.append(Permanent(card=tok, tapped=tapped, sick=True,
                                        is_token=True))
        self.soldier_tokens += n
        on_tokens_created(self, n + (extra_thopter(self, tapped)
                                     if artifact and n > 0 else 0))

    # §0z214: Coercive Portal's carnage counts its own deaths with a look-back
    # (CR 603.10a), so the two hooks below stay quiet while it runs.
    death_lookback = False

    def on_creature_death(self, n=1, perm=None):
        """A creature of yours died (`opponents.destroy`: combat, a wipe, a
        removal). §0z214, closing §0z207 item 8: it was a no-op, so Nadier's
        Nightblade never heard a creature TOKEN leave. Read per death, so in
        a wipe a Nightblade destroyed earlier in the same event misses the
        tokens after it -- a floor (603.10a looks back), except in Portal's
        carnage, which counts the event whole. No switch since Stage 3.4
        (§0z335). A death reported with no permanent (a count) has no
        identity to read, and is not heard."""
        if self.death_lookback:
            return
        if perm is not None and perm.is_token:
            creature_token_left(self, n)
            # An artifact creature TOKEN (a Thopter) goes to the graveyard
            # too, so Disciple and Marionette hear it (§0z381). Cyberdrive's
            # animated pile tokens are charged in `cyberdrive_revert`.
            if (is_artifact(self, perm.card)
                    and id(perm) not in self.animated):
                _artifacts_left(self, n)

    def artifact_died(self, dead):
        """A NONTOKEN permanent of yours reached the graveyard
        (`opponents.destroy`). Disciple of the Vault and Marionette Master
        read an artifact put into a graveyard from the battlefield -- an
        artifact creature dying, or a rock the pod's removal destroys --
        and heard only tivit's own sacrifices until §0z214 (§0z207 item 8).
        The token piles are `sacrifice_tokens`'; an artifact creature is
        heard here once, not again in `on_creature_death`. `destroy` finds
        this by `hasattr`, as rendmaw's recursion; tivit had none, so with
        the switch off it does nothing, as before."""
        if not self.death_lookback and is_artifact(self, dead):
            self.m["artifact_deaths_heard"] += 1
            _artifacts_left(self, 1)

    def response_cast(self, card) -> None:
        """A spell cast in a response window is a cast (§0z389): Displacer
        Kitten blinks Tivit on a counterspell too."""
        if self.result is not None:
            return
        on_cast(self, card)
        if card.name in OPP.VOTE_COUNTERS:
            V.council_votes(self, "split", [
                getattr(self, "event_caster", None) or OPP.living(self)[0]])
            V._vote_payoffs(self, self.voted_against)
        kitten(self)

    def play_card_trigger(self, card):
        pass

    def win(self, route: int):
        if self.result is None:
            self.result = "win"
            self.m["turn_won"] = self.turn
            self.m["win_route"] = route

    # ---- the turn's phases (BaseGame.take_turn, §0z328) ---------------
    # A decided game stops after the upkeep, the draw step's Sagas, each main
    # phase and the end step -- not after combat, which ran on into main 2.
    TURN_GATES = frozenset({"upkeep", "draw", "main1", "main2"})
    TURN_STATE = {"illusion_active": False,
                  "powerstones_tapped": 0,       # the Powerstone pile untaps (§0z74)
                  "treasures_tapped": 0,         # and Kambal's copies (§0z267)
                  "clues_sacrificed_turn": 0}    # Havengul's "this turn" (§0z274)

    def turn_begin(self, extra=False):
        if extra:
            self.m["extra_turns_taken"] += 1
        self.lost_life_now = {}
        super().turn_begin(extra)

    def after_untap(self):
        self.tokens_at_start = dict(self.tokens)  # under your control since (§0z273)

    def turn_upkeep(self):
        trial_ends(self)
        upkeep(self)

    def turn_draw(self):
        self.draw(1)
        saga_step(self)
        trial_ends(self)

    before_combat = False                     # main phase 1, `attack_ready`

    def turn_main1(self):
        self.before_combat = True
        play_land(self)
        transmute_step(self, first=True)
        main_phase(self)
        if late_land_drop(self):              # a land drawn in main 1, §0z182
            main_phase(self)
        if self.result is None and transmute_step(self):
            main_phase(self)

    def turn_combat(self):
        self.before_combat = False
        combat(self)

    def turn_main2(self):
        late_land_drop(self)                  # main 2 begins: combat's draws
        transmute_step(self, first=True)
        main_phase(self)
        if late_land_drop(self):              # a land drawn in main 2
            main_phase(self)
        if self.result is not None:
            return
        activations(self)
        if late_land_drop(self):              # a Clue's land, still main 2
            main_phase(self)

    def turn_end(self):
        end_step(self)
        if self.result is not None:
            return True           # decided in the end step: the turn stops here
        # CYCLING on the mana the turn left (§0z226): Raffine's Tower. A cycle
        # paid with a Treasure can win (its drain); the turn still runs on.
        cycle_step(self, lambda c: pay(self, c, powerstones=True))

    def floated_mana(self) -> int:
        return len(self.available_mana())

    def turn_pod(self, extra=False):
        """Nothing: the pod's round is `play_round`'s, after the whole chain
        of extra turns (CR 500.7, §0z176). AN EXTRA TURN IS YOUR TURN, NOT A
        ROUND: every pod timer reads `opponents.pod_turn(g)`, your turns
        minus the extra ones (§0z86). The two old orders -- a pod round for
        every extra turn, and the pod before your extra turns -- went with
        their switches in Stage 3.4 (§0z335)."""
        return None
    # ---- combat (BaseGame.combat, §0z328 Stage 2.1) --------------------

    def choose_attackers(self):
        attackers = OPP.hold_back(self, self.attack_candidates())    # blockers for the pod, §0z186
        animated = []
        if cyberdrive_now(self):
            self.m["cyberdrive_seen"] += 1             # the reach
            animated = cyberdrive_animate(self)        # §0z273
            attackers = attackers + animated
        self.animated_now = animated
        return attackers

    def declare_attackers(self, attackers):
        # DECLARED ATTACKERS TAP (508.1f). This engine never tapped them, which
        # nothing read until a tapped creature stopped blocking (§0z186).
        for p in attackers:
            if OPP.taps_to_attack(self, p):
                p.tapped = True
        # MEMNARCH'S ATTACK TRIGGER: "Whenever Memnarch attacks, draw a card for
        # each artifact you control." It triggers on DECLARATION, not on damage, so
        # it fires here -- before `combat_damage` and regardless of what gets
        # through, which is the difference between this and the commander's own
        # "deals combat damage to a player" trigger at the bottom of this function.
        #
        # `artifact_count()` is the one place that question is answered, so the
        # draw counts token piles, artifact permanents and the three artifact lands
        # exactly as Time Sieve does. In a deck that makes 51-67 artifacts a game
        # this is a large number of cards. Until 2026-09-22 the draw was A CEILING
        # because `draw()` stopped at an empty library and recorded no loss;
        # it is a loss now (queued item 17, §0z42), and this draw is unguarded --
        # the trigger is not modelled as a choice, so a Memnarch that draws more
        # than the library holds decks you here exactly as it would at a table.
        for p in attackers:
            if p.card.name == "Memnarch, the Warden":
                n = self.artifact_count()
                self.draw(n)
                self.m["memnarch_draws"] += n
        raw = sum(self.power_of(p) for p in attackers)
        # Cyberdrive Awakener: "WHEN THIS CREATURE ENTERS, each noncreature
        # artifact you control becomes a 4/4 artifact creature until end of turn."
        #
        # THAT IS AN ETB TRIGGER, NOT A STATIC ABILITY, and it fires ONCE. This
        # read `self.has("Cyberdrive Awakener")` and applied the whole pile's worth
        # of power on EVERY combat for the rest of the game, which made it the
        # highest-scoring card in the first Tivit table (+0.0335 win) on an
        # effect the card does not have. `cyberdrive_turn` is the turn it entered.
        #
        # Still approximated, and in the generous direction: tokens created THIS
        # TURN have not been under your control since the turn began, so they are
        # summoning sick and cannot attack. Counting the whole pile overstates the
        # burst by however much of it Tivit made this turn -- which, on the turn
        # you would want to do this, is most of it. Treat the number as a ceiling.
        # §0z273: that was the old rule; under `cyberdrive_text` the burst is the
        # attackers `cyberdrive_animate` adds, and this lump is not used.
        # §0z273: the burst is real attackers (`cyberdrive_animate`); the old
        # flat bonus went with its switch in Stage 3.4 (§0z335).
        bonus = 0
        dmg = raw + bonus
        self.raw_now, self.bonus_now, self.dmg_now = raw, bonus, dmg
        return attackers

    def combat_damage_step(self, attackers):
        raw, bonus, dmg = self.raw_now, self.bonus_now, self.dmg_now
        if self.cfg.get("derived_blocking", True):
            # One attack at the whole pod. This REPLACES an even `damage_each`
            # spread: dividing the swing equally is a split, but a naive one --
            # it cannot finish anybody, because the player on 3 life and the
            # player on 40 each got a third. `dmg` comes back bounded at what
            # could have mattered.
            # WHICH ATTACKERS CONNECTED: opt in to the pod's report, the same
            # hook shilgengar's Seluma reads (§0z74) -- Tivit's own trigger
            # needs Tivit to connect (§0z91).
            if self.cfg.get("tivit_trigger_connects", True):
                self.combat_hits = []
            OPP.rogues_passage(self, attackers, lambda c: pay(self, c))     # §0z107
            dmg = OPP.combat_damage(self, attackers,
                                    scale=(raw + bonus) / max(1e-9, raw))
            hits, self.combat_hits = getattr(self, "combat_hits", None), None
        else:
            hits = None
            # Legacy flat-haircut pod: no per-defender blockers to plan against.
            dmg *= (1.0 - self.cfg.get("block_rate", 0.30))
            OPP.record_dealt(self, attackers)
            dmg = OPP.damage_each(self, dmg / max(1, len(OPP.living(self))))
        self.tivit_hits = hits
        self.hits_now = hits or []
        return dmg

    def end_of_combat(self, attackers, dmg):
        hits, animated = self.tivit_hits, self.animated_now
        OPP.combat_lifelink(self, attackers)       # §0z309: the shared rule
        if animated:
            cyberdrive_revert(self, animated)
        self.damage_by_turn.append(dmg)
        self.m["damage"] += dmg
        self.m["combat_damage"] += dmg
        if self.result == "win":
            if self.m["win_route"] == 0:
                self.m["win_route"] = ROUTE_COMBAT
                self.m["turn_lethal"] = self.turn
            return

        # "...OR DEALS COMBAT DAMAGE TO A PLAYER." The second half of the
        # commander's trigger, and the reason Lightning Greaves is in this deck:
        # haste is a whole extra dilemma on the turn Tivit lands.
        #
        # TIVIT ITSELF HAS TO CONNECT (§0z91). This read `dmg > 0 and Tivit
        # attacked`, which fired the trigger when Tivit was chump-blocked and
        # something else got through. `hits` is the pod's list of attackers that
        # dealt combat damage to a player; the legacy flat-haircut pod has no
        # blocks to ask, so it keeps the old reading, as does
        # `tivit_trigger_connects=False`.
        if hits is not None:
            connected = any(p.card is self.commander for p in hits)
        else:
            connected = dmg > 0 and any(p.card is self.commander for p in attackers)
        if connected:
            self.m["tivit_combat_triggers"] += 1
            tivit_dilemma(self)


# WIN_ROUTE codes, so a table can say HOW the deck won and not just that it did.
ROUTE_COMBAT = 1
ROUTE_REVEL = 2          # Revel in Riches, ten Treasures
ROUTE_MECHANIZED = 3     # Mechanized Production, eight of a name
ROUTE_DRAIN = 4          # Marionette / Disciple / Mirkwood / Kambal
ROUTE_TORMENT = 5        # Torment of Hailfire


# ---------------------------------------------------------------------------
# Tokens — the artifact engine
# ---------------------------------------------------------------------------

def make_token(g, kind, n=1, tapped=False):
    """Create n tokens of `kind`, honouring Academy Manufactor.

    `tapped` (§0z267, Kambal's copies "create a TAPPED token"): every
    Treasure it makes is counted in `treasures_tapped`, no mana until your
    untap. A tapped Clue cracks as an untapped one ({2}, no {T}); a tapped
    Food is not tracked -- nothing in tivit taps a Food.

    "If you would create a Clue, Food, or Treasure token, instead create one of
    each." It is a REPLACEMENT effect on the creation, so it applies once per
    token created, and it turns one token into three -- not three of the same
    kind. Every one of them is an artifact.
    """
    if n <= 0:
        return 0
    # ANOINTED PROCESSION -- THE OTHER HALF. See make_tokens above. It doubles
    # the tokens CREATED, and Academy Manufactor's replacement then applies to
    # each of them, so the two stack the way the rules stack two replacements.
    if g.has("Anointed Procession"):
        n *= 2
    kinds = TOKEN_KINDS if g.has("Academy Manufactor") else (kind,)
    if len(kinds) > 1:
        g.m["manufactor_extra"] += n * (len(kinds) - 1)
    made = 0
    for k in kinds:
        g.tokens[k] += n
        g.m[f"{k.lower()}s_made" if k != "Food" else "food_made"] += n
        made += n
    if tapped and "Treasure" in kinds:
        g.treasures_tapped += n
    g.m["artifacts_made"] += made
    on_tokens_created(g, made + extra_thopter(g, tapped))
    return made


THOPTER = "Thopter token"
STRIDEHANGAR = "Stridehangar Automaton"


def extra_thopter(g, tapped=False) -> int:
    """STRIDEHANGAR AUTOMATON (candidate, §0z381; Scryfall 2026-12-25): "If
    one or more artifact tokens would be created under your control, those
    tokens plus an additional 1/1 colorless Thopter artifact creature token
    with flying are created instead." ONE Thopter per creation, however many
    tokens it made, so every artifact-token path calls this once a batch and
    reports the Thopter in the SAME event (Kambal once, Mirkwood Bats one
    more). Its rulings: the Thopter shares "tapped", and with Anointed
    Procession you choose the order -- the Thopter first, then the doubling,
    so two. "Thopters you control get +1/+1" is `power_of` / `toughness_of`.
    Returns how many entered."""
    if not g.has(STRIDEHANGAR):
        return 0
    n = 2 if g.has("Anointed Procession") else 1
    for _ in range(n):
        g.board.append(Permanent(
            card=Card(name=THOPTER, types=frozenset({"Artifact", "Creature"}),
                      power=1, toughness=1, flying=True),
            tapped=tapped, sick=True, is_token=True))
    g.m["stridehangar_thopters"] += n
    g.m["artifacts_made"] += n
    return n


TATARU = "Tataru Taru"


def tataru_hears(g, o) -> None:
    """TATARU TARU (candidate, §0z381; Scryfall 2026-12-25), Scions'
    Secretary: "Whenever an opponent draws a card, if it isn't that player's
    turn, create a tapped Treasure token. This ability triggers only once
    each turn." The turn is `pod_seat`'s, or yours (None)."""
    if not g.has(TATARU) or g.result is not None:
        return
    seat = getattr(g, "pod_seat", None)
    if seat is not None and g.opponents[seat] is o:
        return
    key = kambal_turn_key(g)
    if g.tataru_turn == key:
        g.m["tataru_once"] += 1               # held by "once each turn"
        return
    g.tataru_turn = key
    g.m["tataru_treasures"] += 1
    make_token(g, "Treasure", 1, tapped=True)


def tataru_enters(g) -> None:
    """"When Tataru Taru enters, you draw a card and target opponent may draw
    a card." On your turn their draw is her own trigger. The target is the
    opponent nearest dying, whom a card helps least. THEIR "MAY" IS A POLICY:
    `tataru_offer_taken` (True) -- they take the card, though it makes you a
    Treasure -- unless it is the draw that would deck them."""
    g.m["tataru_enters"] += 1
    g.draw(1)
    if g.result is not None or not g.cfg.get("tataru_offer_taken", True):
        return
    them = min(OPP.living(g), key=lambda o: o.life, default=None)
    if them is not None and them.deck.library:
        PD.they_draw(g, 1, [them])


FANTASTIC = "Mister Fantastic, Reed Richards"

# The card screen's leaders (candidates, §0z388; Scryfall 2026-12-26).
ALELA = "Alela, Artful Provocateur"
TEYSA = "Teysa, Opulent Oligarch"
INVESTIGATOR = "Ethereal Investigator"


def on_cast(g, card) -> None:
    """Your cast triggers that make a creature, before the counterspell check:
    a countered spell was still cast.

    SAI, MASTER THOPTERIST: "Whenever you cast an ARTIFACT SPELL, create a 1/1
    colorless Thopter artifact creature token with flying." (It sat after the
    check until §0z388, under a comment saying it did not.)
    ALELA, ARTFUL PROVOCATEUR (candidate): "Whenever you cast an artifact or
    enchantment spell, create a 1/1 blue Faerie creature token with flying." """
    if "Artifact" in card.types and g.has("Sai, Master Thopterist"):
        g.make_tokens(1, 1, 1, "Thopter", artifact=True, flying=True)
        g.m["sai_thopters"] += 1
    if card.types & {"Artifact", "Enchantment"} and g.has(ALELA):
        g.make_tokens(1, 1, 1, "Faerie", flying=True)
        g.m["alela_faeries"] += 1


def teysa_end(g) -> None:
    """TEYSA, OPULENT OLIGARCH (candidate): "At the beginning of your end
    step, investigate for each opponent who lost life this turn." One
    investigation each, so one creation each; a player who has left the game
    is no opponent."""
    if g.has(TEYSA):
        for o in OPP.living(g):
            if id(o) in g.lost_life_now and g.result is None:
                g.m["teysa_clues"] += 1
                make_token(g, "Clue", 1)


def teysa_clue_died(g) -> None:
    """"Whenever a Clue you control is put into a graveyard from the
    battlefield, create a 1/1 white and black Spirit creature token with
    flying. This ability triggers only once each turn." """
    if not g.has(TEYSA) or g.result is not None:
        return
    key = kambal_turn_key(g)
    if g.teysa_turn == key:
        g.m["teysa_once"] += 1
        return
    g.teysa_turn = key
    g.m["teysa_spirits"] += 1
    g.make_tokens(1, 1, 1, "Spirit", flying=True)


def investigator_enters(g) -> None:
    """ETHEREAL INVESTIGATOR (candidate): "When this creature enters,
    investigate X times, where X is the number of opponents you have." """
    for _ in OPP.living(g):
        g.m["investigator_clues"] += 1
        make_token(g, "Clue", 1)


def investigator_drawn(g, n) -> None:
    """"Whenever you draw your second card each turn, create a 1/1 white
    Spirit creature token with flying." EACH turn, the pod's too, and the
    first card counts though it came before she did -- so the count is kept
    whether or not she is here."""
    key = kambal_turn_key(g)
    was = g.drawn_turn[1] if g.drawn_turn[0] == key else 0
    g.drawn_turn = (key, was + n)
    if was < 2 <= was + n and g.has(INVESTIGATOR) and g.result is None:
        g.m["investigator_spirits"] += 1
        g.make_tokens(1, 1, 1, "Spirit", flying=True)


def on_pod_creature_deaths(g, o, n):
    """REVEL IN RICHES (verified 2026-10-13): "Whenever a creature an
    opponent controls dies, create a Treasure token." Through `make_token`, so Anointed
    Procession doubles it and Academy Manufactor sees it."""
    k = int(n) * g.count("Revel in Riches")
    if k:
        g.m["revel_treasures"] += make_token(g, "Treasure", k)


KAMBAL = "Kambal, Profiteering Mayor"


def kambal_turn_key(g):
    """Which turn it is, for "this ability triggers only once each turn":
    your turn, or the pod seat whose turn it is (`pod_seat`)."""
    return (g.turn, getattr(g, "pod_seat", None))


def pod_tokens_enter(g, kind, n, p=1, t=1, fly=False) -> None:
    """KAMBAL, PROFITEERING MAYOR's first ability (§0z267; Scryfall
    2026-11-27): "Whenever one or more tokens your opponents control enter,
    for each of them, create a tapped token that's a copy of it. This
    ability triggers only once each turn."

    ONE CALL IS ONE EVENT: `n` tokens of `kind` an opponent created at
    once -- Tempting Contract's takers' Treasures, Master of Ceremonies'
    money (else friends) choosers', Tempt with Bunnies' takers' Rabbits,
    An Offer You Can't Refuse's two (`opponents.pod_gift`). Only the turn's
    FIRST batch is copied: Contract's upkeep trigger resolves before
    Master of Ceremonies' (the order `upkeep` resolves them, a pilot's
    choice), and of Ceremonies' two creations the Treasures come first.
    A copy is a token YOU create, so Anointed Procession doubles it,
    Academy Manufactor replaces a Treasure's (its replacement applies to
    a token copy of a Treasure; the Clue and Food enter tapped too), and
    Kambal's second ability and Mirkwood Bats see the batch. The pod's own
    token makers call it too (`pod_permanents._token`, §0z347), a creature
    `p`/`t` of the size they print, flying as it does (§0z400).
    `kambal_copies=False` is the old rule (nothing)."""
    if n <= 0 or not g.has(KAMBAL):
        return
    g.m["kambal_copy_seen"] += 1          # the reach
    key = kambal_turn_key(g)
    if g.kambal_copy_turn == key:
        g.m["kambal_copy_once"] += 1      # held by "once each turn"
        return
    g.kambal_copy_turn = key
    g.m["kambal_copy_triggers"] += 1
    g.m["kambal_copies"] += n
    if kind == "Treasure":
        make_token(g, "Treasure", n, tapped=True)
    else:
        g.make_tokens(n, p, t, kind, tapped=True, flying=fly)


def on_tokens_created(g, n):
    """Payoffs that read "whenever you create a token". ONE CALL IS ONE
    EVENT: every token it reports entered at once."""
    if n <= 0:
        return
    per = 0.0
    if g.has("Mirkwood Bats"):
        per += n                       # "each opponent loses 1", per token
    if g.has("Kambal, Profiteering Mayor"):
        # "Whenever ONE OR MORE tokens you control enter, each opponent loses
        # 1 life and you gain 1 life" -- once per batch, not per token: five
        # Treasures at once took 15 from the pod where the text takes 3
        # (§0z118; no switch since Stage 3.4, §0z335). The life gained is
        # new with the fix; nothing else in tivit gains life.
        per += 1.0
        g.your_life += 1
        g.m["kambal_triggers"] += 1
    if per:
        # `pod_size`, not `living`: this builds a POD TOTAL that
        # `deal_pod_damage` divides straight back down, so the two have to
        # agree or the knob restores a behaviour that never shipped.
        dmg = per * OPP.pod_size(g)
        g.deal_pod_damage(dmg)
        g.m["token_drain"] += dmg
        if g.result == "win":
            g.m["win_route"] = ROUTE_DRAIN
    # MISTER FANTASTIC (candidate, §0z381; Scryfall 2026-12-25): "Whenever one
    # or more tokens you control enter, you MAY draw a card" -- once a batch.
    if g.has(FANTASTIC) and g.result is None and draw_is_safe(
            g, 2 if g.cfg.get("spock_text", True) and g.has(SPOCK) else 1):
        g.draw(1)
        g.m["fantastic_draws"] += 1


def sacrifice_tokens(g, kind, n, tapped_first=True) -> int:
    """Remove n tokens of `kind` and fire everything that reads a token or an
    artifact LEAVING the battlefield. Returns how many actually went.
    A Treasure sacrificed for anything but its mana is a tapped one first
    (§0z267); `pay` passes `tapped_first=False` -- its Treasures were
    untapped."""
    n = min(n, g.tokens[kind])
    if n <= 0:
        return 0
    g.tokens[kind] -= n
    if kind == "Treasure":
        g.treasures_tapped = (max(0, g.treasures_tapped - n) if tapped_first
                              else min(g.treasures_tapped, g.tokens[kind]))
    elif kind == "Clue":
        g.clues_sacrificed_turn += n         # Havengul's count (§0z274)
    per = 0.0
    if g.has("Nadier's Nightblade"):
        per += 1.0                     # "whenever a token you control leaves"
        nightblade_life(g, n)
    if g.has("Mirkwood Bats"):
        per += 1.0                     # "create OR sacrifice a token"
    one = disciple_share(g) * n
    if one:
        g.deal_pod_damage(one, each=False)
        g.m["token_drain"] += one
    if per:
        dmg = per * n * OPP.pod_size(g)          # see the Mirkwood site above
        g.deal_pod_damage(dmg)
        g.m["token_drain"] += dmg
    artifact_left_drain(g, n)
    if g.result == "win":
        g.m["win_route"] = ROUTE_DRAIN
    if kind == "Clue":
        teysa_clue_died(g)
    return n


def disciple_share(g) -> float:
    """Disciple of the Vault: "Whenever an artifact is put into a graveyard
    from the battlefield, you may have TARGET opponent lose 1 life": what one
    chosen opponent loses for an artifact (`each=False`; it was spread evenly
    until §0z399). One function for every path (§0z71)."""
    return float(bool(OPP.watching(g, "Disciple of the Vault")))


def pod_artifact_died(g, o, p) -> None:
    """Disciple of the Vault hears an opponent's artifact die too: "Whenever
    AN artifact is put into a graveyard" (§0z344)."""
    if "A" in p.types and g.has("Disciple of the Vault"):
        g.m["disciple_pod_artifacts"] += 1
        g.deal_pod_damage(1.0, each=False)
        if g.result == "win":
            g.m["win_route"] = ROUTE_DRAIN


def nightblade_life(g, n) -> None:
    """Nadier's Nightblade: "... each opponent loses 1 life AND YOU GAIN 1
    LIFE." The gain was modelled nowhere (§0z214; found reading the oracle
    text for §0z207's fixes): life decides games since pod v3, so it is
    credited, 1 a token, on every path Nightblade hears.
    No switch since Stage 3.4 (§0z335)."""
    if n > 0:
        g.your_life += n
        g.m["nightblade_life"] += n


def creature_token_left(g, n) -> None:
    """A creature TOKEN of yours left the battlefield by dying (§0z214):
    Nadier's Nightblade, each opponent 1 and you 1. Mirkwood Bats reads a
    SACRIFICE, not a death, and is not here."""
    if OPP.watching(g, "Nadier's Nightblade"):
        g.m["nightblade_creature_tokens"] += n
        token_left_drain(g, n)


def token_left_drain(g, n) -> None:
    """Nadier's Nightblade, for n tokens that left without a sacrifice."""
    if not OPP.watching(g, "Nadier's Nightblade"):
        return
    dmg = 1.0 * n * OPP.pod_size(g)
    g.deal_pod_damage(dmg)
    g.m["token_drain"] += dmg
    nightblade_life(g, n)
    if g.result == "win":
        g.m["win_route"] = ROUTE_DRAIN


def artifact_left_drain(g, n) -> None:
    """Marionette Master: "Whenever an artifact you control is put into a
    graveyard from the battlefield, target opponent loses life equal to this
    creature's power" -- a single target, and the Master is a 1/3 with
    fabricate 3 taken as counters, so power 4.

    ONE FUNCTION for tokens AND real artifacts (§0z71): Time Sieve can now
    feed on a signet, and the Master reads that exactly as it reads a
    Treasure. Disciple of the Vault reads real artifacts too, but its share is
    folded into `sacrifice_tokens`' per-token sum with two token-only cards,
    so both paths read its share from `disciple_share`.
    """
    if OPP.watching(g, "Marionette Master"):
        power = 4.0
        dmg = power * n
        g.deal_pod_damage(dmg, each=False)
        g.m["artifact_drain"] += dmg


def sieve_real_fuel(g) -> list:
    """The REAL artifacts Time Sieve may eat, in the order it eats them (§0z71).

    `sieve_real_fuel` (the owner's two conditions, 2026-09-27):
      "never"  tokens only -- every table before §0z71.
      "cap"    also real artifacts of mana value <= `sieve_real_mv_cap` (2):
               Sol Ring, the signets, Lightning Greaves, the artifact lands.
      "combo"  the same, but ONLY while Tivit is on the battlefield -- the
               loop that rebuilds the pile next turn is live, so the pilot
               knows the next extra turn is coming.
    Never Time Sieve itself, never a creature. THE ORDER IS A JUDGEMENT:
    what taps for no mana first (Greaves), then rocks from least mana to
    most, then the artifact lands last -- a land is a land drop as well.
    """
    mode = g.cfg.get("sieve_real_fuel", "combo")
    if mode == "never":
        return []
    if mode == "combo" and not any(p.card is g.commander for p in g.board):
        return []
    cap = g.cfg.get("sieve_real_mv_cap", 2)
    pool = [p for p in g.board
            if "Artifact" in p.card.types and p.card.name != "Time Sieve"
            and not p.card.is_creature and not p.is_token
            and p.card.mv <= cap]
    return sorted(pool, key=lambda p: (p.card.is_land,
                                       (p.card.mana_ability or (0,))[0],
                                       p.card.mv))


def sacrifice_real_artifacts(g, perms) -> None:
    """Sacrifice real artifact permanents: to the graveyard, with every
    trigger that reads an artifact leaving (§0z71)."""
    for p in perms:
        g.board.remove(p)
        g.graveyard.append(p.card)
    n = len(perms)
    share = disciple_share(g)
    if n and share:
        dmg = share * n
        g.deal_pod_damage(dmg, each=False)
        g.m["token_drain"] += dmg
    artifact_left_drain(g, n)
    g.m["sieve_real_fuel"] += n
    if g.result == "win":
        g.m["win_route"] = ROUTE_DRAIN


# ---------------------------------------------------------------------------
# Mana
# ---------------------------------------------------------------------------

def untapped_powerstones(g) -> int:
    return max(0, g.tokens["Powerstone"] - g.powerstones_tapped)


def untapped_treasures(g) -> int:
    return max(0, g.tokens["Treasure"] - g.treasures_tapped)


def mana_units(g, powerstones: bool = False) -> list[frozenset]:
    """One entry per point of mana available, Treasures included.

    A Treasure is "{T}, Sacrifice: add one mana of any color", so it is a
    one-shot any-colour source. It is listed LAST so `can_pay`'s
    most-constrained-first rule spends real lands before burning Treasures --
    which matters, because a spent Treasure is an artifact that has left the
    battlefield and that is a payoff, not just a cost.
    """
    any_col = frozenset({"W", "U", "B", "C"})
    units = []
    mystery = havengul_sync(g)
    for p in g.board:
        if p.tapped:
            continue
        c = p.card
        if c.is_land:
            # §0z274: Havengul Mystery taps for {B}, paying 1 life (`pay`).
            if p is mystery and not EN.would_pay_life(g, 1):
                continue                      # 119.4; `pay` skips it too
            units.append(MYSTERY_MANA if p is mystery
                         else frozenset(c.produces))
        elif c.mana_ability:
            # CR 302.6: a CREATURE's {T} ability waits until you have
            # controlled it since your most recent turn began (§0z184 finding
            # 10, §0z187). Latent: no creature in tivit's list has a mana
            # ability. No switch since Stage 3.4 (§0z335).
            if p.sick and c.is_creature:
                g.m["sick_mana_skipped"] += 1
                continue
            amt, colors = c.mana_ability
            units.extend([colors] * amt)
    # POWERSTONES (Dyfed, §0z74): "{T}: Add {C}. This mana can't be spent to
    # cast a NONARTIFACT spell." So they are offered only to a payment that
    # says it may take them -- an artifact spell, or an activated ability --
    # and they sit BETWEEN the real mana and the Treasures, so `pay` can tell
    # the three apart. With no Powerstones this is the pool it always was.
    if powerstones:
        units.extend([frozenset({"C"})] * untapped_powerstones(g))
    units.extend([any_col] * untapped_treasures(g))     # §0z267
    return units


def pay(g, cost, powerstones: bool = False) -> bool:
    """Spend `cost` if affordable. Treasures are consumed last and their
    sacrifice fires the artifact-leaves payoffs. `powerstones` lets Dyfed's
    restricted mana pay too (an artifact spell or an ability, §0z74).
    Under `tivit_shared_mana`, `g.available_mana` and `g.pay_from`."""
    if g.cfg.get("tivit_shared_mana", True):
        units = g.available_mana(powerstones)
        idx = can_pay(cost, units)
        if idx is None:
            return False
        g.pay_from(cost, units, idx)
        return True
    units = mana_units(g, powerstones)
    idx = can_pay(cost, units)
    if idx is None:
        return False
    n_units = len(units)
    n_treasure = untapped_treasures(g)
    first_treasure = n_units - n_treasure
    used_treasures = sum(1 for i in idx if i >= first_treasure)
    n_stone = untapped_powerstones(g) if powerstones else 0
    first_stone = first_treasure - n_stone
    used_stones = sum(1 for i in idx if first_stone <= i < first_treasure)
    if used_stones:
        g.powerstones_tapped += used_stones
        g.m["powerstone_mana"] += used_stones

    # tap the real sources
    mystery = havengul_sync(g)
    mystery_was = mystery.tapped if mystery is not None else True
    mystery_out = mystery is not None and not EN.would_pay_life(g, 1)
    real = sorted(i for i in idx if i < first_stone)
    pos = 0
    for p in g.board:
        if p.tapped or (p is mystery and mystery_out):
            continue
        c = p.card
        width = 1 if c.is_land else (c.mana_ability[0] if c.mana_ability else 0)
        if width == 0:
            continue
        if any(pos <= i < pos + width for i in real):
            p.tapped = True
        pos += width

    if mystery is not None and not mystery_was and mystery.tapped:
        EN.pay_life(g, 1)                    # "{T}, Pay 1 life: Add {B}."
        g.m["mystery_life_paid"] += 1
    g.m["mana_spent"] += len(idx)
    if used_treasures:
        sacrifice_tokens(g, "Treasure", used_treasures, tapped_first=False)
        g.m["treasures_spent"] += used_treasures
    return True


def affordable(g, cost, powerstones: bool = False) -> bool:
    return can_afford(cost, g.available_mana(powerstones))


# THE SHARED POOL, `tivit_shared_mana` (ON, flipped by the owner; the
# engine refactor's Stage 2.3, §0z331). `mana_units` above is tivit's own pool, written before
# the shared one carried owners (§0z8): a plain list in board order, so
# `can_pay` has no tap order (lands before rocks), no hand-demand tie-break,
# and the payment is tapped by board POSITION; no `on_mana_tap`, no
# painland charge, no `land_colours`. The shared pool has all of it; tivit
# adds its own sources AFTER it, ownerless, in `mana_units`' order:
# Powerstones (only when the payment may take them), then Treasures.

def shared_pool(g, powerstones: bool = False):
    """`engine.available_mana`, with Havengul Mystery's {B} (§0z274) on
    its land, then the Powerstones (if `powerstones`), then the Treasures."""
    units = EN.available_mana(g)
    mystery = havengul_sync(g)
    if mystery is not None:
        want_b = EN.hand_colour_demand(g).get("B", 0)
        if not EN.would_pay_life(g, 1):       # 119.4, and not the last of it
            keep = [i for i, o in enumerate(units.owners) if o is not mystery]
            units = EN.ManaUnits([units[i] for i in keep],
                                 [units.owners[i] for i in keep],
                                 [units.weights[i] for i in keep],
                                 surplus=units.surplus)
        for i, o in enumerate(units.owners):
            if o is mystery:
                units[i] = MYSTERY_MANA
                rank, _want, power = units.weights[i]
                units.weights[i] = (rank, want_b, power)   # the hand's {B}
    # The shared pool skips a summoning-sick creature's {T} (302.6), as
    # `mana_units` does; counted the same way.
    for p in g.board:
        if (not p.tapped and not p.card.is_land and p.card.mana_ability
                and p.sick and p.card.is_creature):
            g.m["sick_mana_skipped"] += 1
    if powerstones:
        units.extend([frozenset({"C"})] * untapped_powerstones(g))
    # A TREASURE IS WEIGHTED AS THE ANY-COLOUR SOURCE IT IS (§0z331). An
    # appended unit gets `ManaUnits.FOREIGN`, whose hand demand is 0, and
    # `can_pay`'s surplus rule subtracts demand from supply: every land whose
    # colour the hand wants was protected and the Treasure, which makes every
    # one of those colours, was spent first -- -0.0083 +-0.0035 at T20, +1.16
    # Treasures spent a game. With the demand an any-colour source gets in
    # `engine.available_mana`, the shared pool is -0.0007 +-0.0020.
    # `engine.treasure_weight` is that rule, shared with the other engines'
    # switch (`treasure_demand`, item 60).
    n_t = untapped_treasures(g)
    if n_t:
        src = frozenset({"W", "U", "B", "C"})
        w = EN.treasure_weight(g, src)
        units.extend([src] * n_t)
        for i in range(len(units) - n_t, len(units)):
            units.weights[i] = w
    return units


def shared_pay_from(g, cost, units, idx) -> None:
    """Make the payment `can_pay` proved from `shared_pool`: the real units
    through `spend` (tap their owners, `on_mana_tap`), the painlands from
    the whole Payment, Havengul Mystery's 1 life, then the Powerstones and
    Treasures off the end -- what `pay` does for `mana_units`."""
    first_treasure = len(units) - untapped_treasures(g)
    real = [i for i in idx if units.owners[i] is not None]
    stones = sum(1 for i in idx
                 if units.owners[i] is None and i < first_treasure)
    used_treasures = sum(1 for i in idx if i >= first_treasure)
    if stones:
        g.powerstones_tapped += stones
        g.m["powerstone_mana"] += stones
    mystery = havengul_sync(g)
    mystery_was = mystery.tapped if mystery is not None else True
    spend(g, real, units)
    charge_coloured_pain(g, idx, units)
    if mystery is not None and not mystery_was and mystery.tapped:
        EN.pay_life(g, 1)                    # "{T}, Pay 1 life: Add {B}."
        g.m["mystery_life_paid"] += 1
    g.m["mana_spent"] += stones + used_treasures   # `spend` counted the rest
    if used_treasures:
        sacrifice_tokens(g, "Treasure", used_treasures, tapped_first=False)
        g.m["treasures_spent"] += used_treasures


# ---------------------------------------------------------------------------
# The commander's dilemma
# ---------------------------------------------------------------------------

def tivit_dilemma(g):
    """"For each evidence vote, investigate. For each bribery vote, create a
    Treasure token."

    YOUR votes go to bribery: this deck wants mana far more than it wants
    Clues, because mana is what re-triggers the dilemma. An ADVERSARIAL pod
    votes evidence for the same reason -- denying Treasures is the only lever
    they have, and it is a weak one, because a Clue is still an artifact and
    every artifact payoff in the deck counts it.
    """
    if not g.has("Tivit, Seller of Secrets"):
        return
    mine, theirs = V.dilemma(g, "tivit")
    g.m["tivit_triggers"] += 1
    make_token(g, "Treasure", mine)
    for _ in range(theirs):              # each investigate is its own
        make_token(g, "Clue", 1)         # event (701.16a), §0z400


# §0z216. The six blinks whose text TARGETS (Scryfall, 2026-11-15): Lightning
# Greaves' shroud stops each from choosing Tivit. Deadeye Navigator's granted
# "{1}{U}: Exile this creature" does not target, and is not here.
GREAVES = "Lightning Greaves"
TARGETED_BLINKS = ("Ephemerate", "Soulherder", "Teleportation Circle",
                   "Conjurer's Closet", "Displacer Kitten",
                   "Venser, Visionary Traveler")


def greaves_blocks(g, source) -> bool:
    """Greaves' shroud stops this blink from choosing Tivit (§0z216)."""
    return source in TARGETED_BLINKS and g.greaves_on_tivit


def blink_pending(g) -> bool:
    """A targeted blink in play, in hand, or armed on Ephemerate's rebound
    -- "a blink ability in play or in hand", the owner's words. Rebound is
    counted: the exiled card casts at the next upkeep, when Greaves cannot
    be moved (equip is sorcery speed)."""
    if g.ephemerate_rebound:
        return True
    if any(g.has(n) for n in TARGETED_BLINKS):
        return True
    return any(c.name in TARGETED_BLINKS for c in g.hand)


def greaves_step(g) -> None:
    """THE OWNER'S POLICY (§0z216): "greaves should be equipped to tivit
    only when the deck has no blink abilities in play or in hand."

    Called at the sorcery-speed points of your turn (each pick of
    `main_phase`, `activations`): equip {0} is sorcery speed, so Greaves
    does not move in the upkeep, the end step or the pod's turns. Moving it
    OFF Tivit needs another creature you control to equip ("Attach to
    target creature you control") -- with none, Greaves stays on Tivit and
    the targeted blinks lose their target. It goes to the strongest that can
    use the haste, else the strongest."""
    if not g.has(GREAVES):
        return
    tivit = next((p for p in g.board if p.card is g.commander), None)
    if tivit is not None and not blink_pending(g):
        AT.equip(g, GREAVES, tivit)                          # equip {0}
        return
    others = [p for p in g.board if p.card is not g.commander
              and OPP.is_creature_now(g, p)]
    if tivit is None or g.greaves_on_tivit:
        off = g.greaves_on_tivit
        if others and (off or AT.bearer(g, GREAVES) is None) and AT.equip(
                g, GREAVES, max(others, key=lambda p: (
                    p.sick and not p.tapped, g.power_of(p)))):
            g.m["greaves_moved_off"] += off


MUDDLE = "Muddle the Mixture"


def transmute_step(g, first=False) -> bool:
    """MUDDLE THE MIXTURE (§0z389; Scryfall 2026-12-26): "Transmute {1}{U}{U}
    ({1}{U}{U}, Discard this card: Search your library for a card with the
    same mana value as this card, reveal it, put it into your hand, then
    shuffle. Transmute only as a sorcery.)" For Time Sieve, the two-drop this
    deck wins with; while the Sieve is out, held or gone it stays a
    counterspell. `first`: ahead of the turn's spells, with Tivit already out.
    `transmute_when` "tivit" waits for Tivit; "any" spends idle mana on it."""
    when = g.cfg.get("transmute_when", "any")
    if when == "off" or (first or when == "tivit") \
            and not g.has("Tivit, Seller of Secrets"):
        return False
    held = next((c for c in g.hand if c.name == MUDDLE), None)
    if (held is None or g.has("Time Sieve")
            or any(c.name == "Time Sieve" for c in g.hand)):
        return False
    sieve = next((c for c in g.library if c.name == "Time Sieve"), None)
    if sieve is None or not pay(g, {"gen": 1, "U": 2}):
        return False
    remove_card(g.hand, held)
    EN.put_discarded(g, held)
    remove_card(g.library, sieve)
    g.hand.append(sieve)
    crn_shuffle(g, "transmute", g.library)
    g.m["transmutes"] += 1
    return True


def attack_ready(g) -> bool:
    """Before combat, with a Tivit that can attack: a blink now would cost the
    attack, its damage and its dilemma (§0z399). `blink_waits` False is the
    pilot who does not wait."""
    return (g.before_combat and g.cfg.get("blink_waits", True)
            and any(p.card.name == "Tivit, Seller of Secrets"
                    and not p.sick and not p.tapped for p in g.board))


def flicker(g, perm):
    """"Exile it, then return it": a new object (400.7) that enters again
    (603.6a, §0z400). The Permanent it now is, None for a token."""
    creature = OPP.is_creature_now(g, perm)
    new = AT.blink(g, perm)
    if creature:
        soulherder_counters(g, 1)
    if new is None:
        return None
    if creature and g.has("Venser, Visionary Traveler"):
        new.counters += 2                    # it was not cast from hand
    run_etb(g, new)
    return new


def blink_target(g, source):
    """The creature other than Tivit whose enter ability a blink wants most
    (`ENTERS`), or None."""
    best, key = None, 0
    for p in g.board:
        if (p.is_token or p.card is g.commander or p.card.name == source
                or not OPP.is_creature_now(g, p)
                or source in TARGETED_BLINKS and AT.shrouded(g, p)):
            continue
        worth = enter_worth(g, p.card)
        if worth > key:
            best, key = p, worth
    return best


def blink_sieve(g, source) -> bool:
    """Displacer Kitten ("target nonland permanent") and Teleportation
    Circle ("artifact or creature") return a tapped Time Sieve untapped:
    another activation (§0z400)."""
    if source not in ("Displacer Kitten", "Teleportation Circle"):
        return False
    sieve = next((p for p in g.board if p.card.name == "Time Sieve"
                  and p.tapped), None)
    if sieve is None or sum(g.tokens.values()) < 5:
        return False
    flicker(g, sieve)
    g.m["sieve_blinks"] += 1
    time_sieve(g)
    return True


def blink_other(g, source) -> bool:
    """A blink with no Tivit to take: a creature with an enter ability;
    Displacer Kitten and Teleportation Circle also a tapped mana rock."""
    if g.result is not None:
        return False
    perm = blink_target(g, source)
    if perm is not None:
        flicker(g, perm)
        g.m["other_blinks"] += 1
        return True
    if source in ("Displacer Kitten", "Teleportation Circle"):
        rock = max((p for p in g.board if p.tapped and not p.is_token
                    and p.card.mana_ability and not p.card.is_land
                    and not p.card.is_creature),
                   key=lambda p: p.card.mana_ability[0], default=None)
        if rock is not None:
            flicker(g, rock)
            g.m["kitten_untaps"] += 1
            return True
    return False


def kitten(g) -> None:
    """DISPLACER KITTEN: "Whenever you cast a noncreature spell, exile up to
    one target nonland permanent you control, then return that card to the
    battlefield under its owner's control." A tapped Sieve first, then
    Tivit (after his attack), then anything else worth it."""
    if not g.has("Displacer Kitten") or g.result is not None:
        return
    if blink_sieve(g, "Displacer Kitten"):
        return
    not attack_ready(g) and blink_tivit(g, "Displacer Kitten") \
        or blink_other(g, "Displacer Kitten")


def soulbond(g):
    """DEADEYE NAVIGATOR: "Soulbond (You may pair this creature with another
    unpaired creature when either enters.)". (Deadeye, partner) or None:
    Tivit, else the best enter ability, else your best card. The pilot's
    "may" is read when the pair is used."""
    dead = next((p for p in g.board if p.card.name == DEADEYE), None)
    if dead is None:
        return None
    mine = [p for p in g.board if p is not dead and not p.is_token
            and OPP.is_creature_now(g, p)]
    if not mine:
        return None
    return dead, max(mine, key=lambda p: (
        p.card is g.commander, enter_worth(g, p.card), p.card.priority))


def save_by_blink(g, perm) -> bool:
    """Blink `perm` out from under a spot removal: Deadeye's "{1}{U}: Exile
    this creature, then return it", else Ephemerate from hand. For Tivit, a
    creature with an enter ability, or one of the deck's better ones."""
    if (perm.is_token or perm.card.is_land or g.result is not None
            or not OPP.is_creature_now(g, perm)
            or not (perm.card is g.commander or perm.card.priority >= 7
                    or enter_worth(g, perm.card) > 0)):
        return False
    pair = soulbond(g)
    if (pair is not None and any(perm is p for p in pair)
            and g.response_pay({"gen": 1, "U": 1})):
        g.m["deadeye_saves"] += 1
    else:
        card = next((c for c in g.hand if c.script == "ephemerate"), None)
        if (card is None or AT.shrouded(g, perm)
                or not OPP.pay_response(g, card, "protect")):
            return False
        g.m["ephemerate_saves"] += 1
        if not any(p is perm for p in g.board):     # Kitten moved it first
            return True
        if any(c is card for c in g.graveyard):     # rebound: exiled instead
            remove_card(g.graveyard, card)
        g.rebound_card, g.ephemerate_rebound = card, g.turn + 1
    g.m["protected"] += 1
    if perm.card is g.commander:
        blink_tivit(g, "save")
    else:
        flicker(g, perm)
    return True


def blink_tivit(g, source):
    """Exile and return Tivit: a fresh ETB, so a fresh dilemma.

    §0z216: under `greaves_blink_policy` a TARGETED blink cannot choose a
    Tivit that Lightning Greaves is attached to (shroud), and any blink
    returns a new object, so Greaves falls off (CR 301.5c, 400.7)."""
    if not g.has("Tivit, Seller of Secrets"):
        return False
    # Venser TARGETS at its +1 in `walker_step`; the end-step return
    # does not target, so it is gated there, not here.
    if source != "Venser, Visionary Traveler" and greaves_blocks(g, source):
        g.m["greaves_blinks_refused"] += 1
        return False
    # A NEW OBJECT (400.7), untapped and summoning sick (§0z399: it attacked
    # the turn it came back, and stayed tapped after an attack).
    AT.blink(g, next(p for p in g.board
                     if p.card.name == "Tivit, Seller of Secrets"))
    g.m["blinks"] += 1
    soulherder_counters(g, 1)        # §0z269: every blink exiles Tivit
    venser_counters(g)
    tivit_dilemma(g)
    return True


def soulherder_counters(g, n=1) -> None:
    """SOULHERDER (§0z269; Scryfall 2026-11-27): "Whenever a creature is
    exiled from the battlefield, put a +1/+1 counter on this creature."
    Any creature, anyone's. Read where the model exiles one: every blink
    (`blink_tivit` -- Ephemerate and its rebound, Soulherder's own end
    step, Teleportation Circle, Conjurer's Closet, Displacer Kitten,
    Deadeye Navigator, Venser's +1), and your exile answers on a pod
    creature (`opponents.piece_exiled`: Path to Exile, Swords to
    Plowshares, Trial of a Time Lord, Council's Judgment). Blind: the pod's
    removal exiling your creatures (it rolls destroy or not, never exile
    as such), and Farewell, which exiles Soulherder with the rest.
    `soulherder_counters=False` is the old rule (no counter)."""
    if not g.has("Soulherder"):
        return
    g.m["soulherder_exiles_seen"] += n     # the reach
    for p in g.board:
        if p.card.name == "Soulherder":
            p.counters += n
    g.m["soulherder_counters"] += n


def venser_counters(g) -> None:
    """VENSER, VISIONARY TRAVELER (§0z74): "Each nontoken creature you
    control that wasn't cast from your hand enters with two additional +1/+1
    counters on it."

    Tivit re-entering from a blink was not cast at all, and Tivit cast from
    the COMMAND ZONE was not cast from the hand, so both get the counters.
    A blink here keeps the same Permanent (`blink_tivit` models the fresh ETB
    as a fresh dilemma, not a new object), so the counters are SET to two --
    a new object has only these -- rather than added. Only when Venser is out,
    so a game without him cannot move. NOT modelled: the other ways a creature
    enters uncast here (Magister of Worth's grace returns), which makes the
    static a floor."""
    if not g.has("Venser, Visionary Traveler"):
        return
    for p in g.board:
        if p.card is g.commander:
            p.counters = 2
            g.m["venser_counters"] += 2


SPOCK = "Mr. Spock, Science Officer"


def spock_draw_safe(g, n=1) -> bool:
    """An OPTIONAL draw of `n` with Mr. Spock out is a draw of 2n, and the
    pilot does not take it into the last `decking_reserve` cards
    (`engine.draw_is_safe`, §0z42). tivit's optional draws -- a Clue, Rhystic
    Study -- did not ask before Spock and still do not without him: that
    policy is the deck's, unchanged, so every game without Spock plays as it
    did. With him the doubling makes the question real."""
    if not (g.cfg.get("spock_text", True) and g.has(SPOCK)):
        return True
    return draw_is_safe(g, 2 * n)


def crack_clues(g, want=1) -> int:
    """"{2}, Sacrifice this artifact: Draw a card." Cracked only with spare
    mana, and the sacrifice is itself a payoff via Nadier's / Mirkwood /
    Marionette."""
    drawn = 0
    for _ in range(int(want)):
        if g.tokens["Clue"] <= 0 or not affordable(g, {"gen": 2}, True):
            break
        if not spock_draw_safe(g, 1):
            break
        if not pay(g, {"gen": 2}, powerstones=True):   # an ability, §0z74
            break
        sacrifice_tokens(g, "Clue", 1)
        g.draw(1)
        g.m["clues_cracked"] += 1
        drawn += 1
    return drawn


# ---------------------------------------------------------------------------
# The combo: Deadeye Navigator + Tivit, priced honestly
# ---------------------------------------------------------------------------

def deadeye_loop(g):
    """"{1}{U}: Exile this creature, then return it." Soulbound to Tivit.

    Each activation costs TWO MANA and yields one dilemma. Your own votes buy
    Treasures; an adversarial pod's votes buy Clues. So the loop pays for
    itself exactly when

        (your votes) x (token kinds per vote) > 2

    and THERE ARE TWO INDEPENDENT ROUTES TO THAT, which is not what this
    docstring claimed when it was written. Measured directly, starting from a
    ten-Treasure pool with no lands (diag_tivit_combo.py, and the unit check
    in test_tivit_combo.py):

        Tivit + Deadeye alone        2 votes x 1 kind  = 2   EXACTLY break
                                     even, plus the pod's votes as Clues: a
                                     combo (§0z217), run to the cap. Before
                                     §0z217 it stopped after 1 iteration.
        + Academy Manufactor         2 votes x 3 kinds = 6   runs to the cap,
                                     10 -> 130.
        + Ballot Broker              3 votes x 1 kind  = 3   runs to the cap,
                                     10 -> 50.
        + Ballot Broker + Brago's    4 votes x 1 kind  = 4   10 -> 90.
        + Manufactor + Ballot        3 x 3             = 9   10 -> 170.

    SO THE EXTRA-VOTE CREATURES ARE COMBO PIECES, not merely vote-count cards.
    One of them alone turns the treadmill into an engine without Manufactor,
    which is worth knowing before cutting either as "just a body". The
    original framing here -- Manufactor or nothing -- was wrong, and the
    ablation is what found it.

    The cap is a modelling necessity, not a rules one. `combo_cap` iterations
    per activation window is treated as "arbitrarily large"; the deck then
    needs a payoff on the battlefield to convert it, and if it has none the
    pile just sits there -- which is the honest outcome and is worth being
    able to measure. Note `combo_iterations` ACCUMULATES ACROSS TURNS, so a
    value above the cap is several capped windows, not one.
    """
    pair = soulbond(g)
    if pair is None:
        return
    if pair[1].card is not g.commander:
        deadeye_other(g)
        return
    cap = g.cfg.get("combo_cap", 40)
    n = 0
    last_drop, last_kept = 0.0, False
    while n < cap and affordable(g, {"gen": 1, "U": 1}, True):
        before = g.tokens["Treasure"]
        life0 = sum(o.life for o in OPP.living(g))
        if not pay(g, {"gen": 1, "U": 1}, powerstones=True):   # §0z74
            break
        blink_tivit(g, "Deadeye Navigator")
        g.m["deadeye_activations"] += 1
        n += 1
        if n == 1:
            # A6 (§0z221): a held answer in response to the FIRST
            # activation, which resolves; the loop stops if a piece dies.
            OPP.held_answer_window(g, "combo", pieces=[
                p for p in g.board if p.card.name in
                ("Deadeye Navigator", "Tivit, Seller of Secrets")])
            if not (g.has("Deadeye Navigator")
                    and g.has("Tivit, Seller of Secrets")):
                break
        last_drop = life0 - sum(o.life for o in OPP.living(g))
        last_kept = g.tokens["Treasure"] >= before
        # Stop when it stops paying for itself: a treadmill drains the pool
        # and there is no reason to keep going once we are not gaining.
        #
        # BREAK-EVEN IS A COMBO, NOT A STOP (the owner, 2026-11-15, §0z217:
        # "deadeye navigator is a 'combo' win with tivit out and should be
        # seen as such"). Tivit alone is two votes for two Treasures against
        # {1}{U}: mana-neutral, and each activation still adds the pod's votes
        # as Clues and a fresh Tivit ETB, so a pilot loops it as far as it
        # goes. Only a loop that LOSES Treasures stops.
        # `deadeye_breakeven_loops=False` is the old rule (stop at <=).
        if g.cfg.get("deadeye_breakeven_loops", True):
            if g.tokens["Treasure"] < before:
                break
            if (g.tokens["Treasure"] == before
                    and not g.has("Academy Manufactor")):
                g.m["deadeye_breakeven_continues"] += 1   # the reach
        elif g.tokens["Treasure"] <= before \
                and not g.has("Academy Manufactor"):
            break
    g.m["combo_iterations"] += n
    # A CAPPED LOOP THAT DRAINS EVERY ITERATION IS AN INFINITE DRAIN (§0z218,
    # `capped_drain_wins`; False is the old rule). The cap stands for "as
    # many as it takes"; a loop whose last activation cost no Treasures and
    # took life from the pod -- Disciple of the Vault on the two Treasures
    # it spends, Mirkwood Bats or Kambal on its tokens, Grudge Keeper on its
    # votes -- would take all of it. Without this, 40 iterations of
    # Disciple were 80 life against a pod of 120, and the combo lost.
    if (n >= cap and g.result is None and last_kept and last_drop > 0
            and g.cfg.get("capped_drain_wins", True)):
        g.m["capped_drain_wins"] += 1
        g.win(ROUTE_DRAIN)
        return
    if n >= cap:
        convert_the_pile(g)


def deadeye_other(g) -> None:
    """No Tivit: idle mana blinks the partner's enter ability. Not while a
    counterspell or protection spell is held."""
    if any(OPP.pure_response(g, c) for c in g.hand):
        return
    for _ in range(g.cfg.get("combo_cap", 40)):
        pair = soulbond(g)
        if (g.result is not None or pair is None
                or enter_worth(g, pair[1].card) <= 0
                or not pay(g, {"gen": 1, "U": 1}, powerstones=True)):
            return
        g.m["deadeye_other"] += 1
        flicker(g, pair[1])


def convert_the_pile(g):
    """An arbitrarily large pile of artifacts only wins if something converts.

    Checked in the order a pilot would take: the two alternate wins first
    because they need no combat, then the drains, then extra turns.
    """
    # Both alternate wins say "At the beginning of YOUR UPKEEP" (§0z153,
    # `alt_win_at_upkeep`): a pile made mid-turn wins at your next upkeep, if
    # it survives the pod's round, which `upkeep` checks. They won here, at once.
    if not g.cfg.get("alt_win_at_upkeep", True):
        if g.has("Revel in Riches") and g.tokens["Treasure"] >= 10:
            g.win(ROUTE_REVEL)
            return
        if g.has("Mechanized Production") and mech_wins_now(g):
            g.win(ROUTE_MECHANIZED)
            return
    # BY THE TEXT (§0z214, §0z207 items 4-5; `pile_text=False` is the old
    # rule): Kambal is not a drain -- its triggers are on tokens ENTERING --
    # so a pile with Kambal alone falls through to Time Sieve; and only a
    # TREASURE sacrifices for free. A Clue is "{2}, Sacrifice", a Food "{2},
    # {T}, Sacrifice", and a Powerstone has no sacrifice ability at all.
    # Cracking Clues with the Treasures' mana to FIND a payoff is
    # `dig_the_pile` (§0z218), when nothing below converts; cracking them
    # for the drain itself is not modelled (Treasures sacrifice for free).
    g.m["pile_converts"] += 1          # the reach
    drains = ("Marionette Master", "Disciple of the Vault", "Mirkwood Bats",
              "Nadier's Nightblade")
    if any(g.has(x) for x in drains):
        # Sacrifice the pile. Each token leaving is a trigger.
        sacrifice_tokens(g, "Treasure", g.tokens["Treasure"])
        if g.result != "win":
            return
        g.m["win_route"] = ROUTE_DRAIN
        return
    if g.has("Time Sieve"):
        g.extra_turns += 5
        g.m["extra_turns"] += 5
        return
    dig_the_pile(g)


# §0z218: the cards that turn a capped Deadeye loop into a win -- the drains
# (each token or artifact leaving), Kambal (each token entering), Grudge
# Keeper (each vote), Time Sieve (five artifacts a turn), the two
# alternate wins, and Torment of Hailfire. What the dig looks for.
PILE_PAYOFFS = ("Marionette Master", "Disciple of the Vault", "Mirkwood Bats",
                "Nadier's Nightblade", "Kambal, Profiteering Mayor",
                "Grudge Keeper", "Time Sieve", "Revel in Riches",
                "Mechanized Production", "Torment of Hailfire")
LOOP_RESERVE = {"gen": 1, "U": 1}       # one Deadeye activation, {1}{U}


def _payoff_castable(g) -> bool:
    """A payoff in hand that can be cast with {1}{U} still kept back for
    the loop that it needs."""
    for c in g.hand:
        if c.name not in PILE_PAYOFFS:
            continue
        cost = dict(reduce_cost(g, c))
        for k, v in LOOP_RESERVE.items():
            cost[k] = cost.get(k, 0) + v
        if affordable(g, cost, "Artifact" in c.types):
            return True
    return False


def dig_before_casting(g) -> bool:
    """§0z218: with the combo on the battlefield and a Clue pile, the
    turn's mana digs for a payoff BEFORE anything else is cast. True if
    the dig ran."""
    if (g.cfg.get("pile_dig", True) and not g.pile_digging
            and g.tokens["Clue"] > 0 and g.has("Deadeye Navigator")
            and g.has("Tivit, Seller of Secrets")):
        before = g.m["pile_digs"]
        dig_the_pile(g)
        return g.m["pile_digs"] > before
    return False


def dig_the_pile(g) -> None:
    """THE CLUE DIG (the owner, 2026-11-15, §0z218): a capped Deadeye loop
    that converted nothing cracks the pile's Clues with its own mana, to
    find a payoff, casts it, and loops again.

    THE POLICY, SAID OUT LOUD. Crack one Clue at a time ({2}, `crack_clues`,
    and only while `engine.draw_is_safe` -- a dig cracks far more Clues
    than a turn's spare mana, so it asks where tivit's other Clue cracks
    do not), keeping {1}{U} back for the
    loop, until a payoff (`PILE_PAYOFFS`) is in hand and castable with that
    reserve, or the mana or the Clues run out. Then the main phase casts
    what it casts (greedy, as everywhere -- it may spend on other cards
    first, a judgement), and with Tivit and Deadeye still out the loop runs
    again: it reaches the cap and the payoff converts. A loop that GAINS
    Treasures (a vote for bribery) is infinite mana, so the dig repeats --
    at most `pile_dig_rounds` (3) times, the cap's stand-in for "as many as
    it takes"; a mana-neutral loop (every pod vote evidence) has only the
    mana it had, and one round is all it gets.

    It runs twice a turn's worth: where a capped loop converted nothing
    (`convert_the_pile`), and at the top of each main phase while Tivit,
    Deadeye and a Clue pile are on the battlefield -- a pilot with the combo
    out and no payoff spends the turn's mana digging before casting
    anything else.

    Not when the pile already wins: Revel in Riches with ten Treasures or
    Mechanized Production with eight of a name win at the next upkeep, and
    spending the Treasures would throw that away. `pile_dig=False` is the
    old rule (§0z217's floor), exactly."""
    if not g.cfg.get("pile_dig", True) or g.pile_digging:
        return
    if g.has("Revel in Riches") and g.tokens["Treasure"] >= 10:
        return
    if g.has("Mechanized Production") and (
            mech_wins_now(g) if mech_text(g) else max(g.tokens.values()) >= 8):
        return
    g.pile_digging = True
    try:
        for _ in range(g.cfg.get("pile_dig_rounds", 3)):
            g.m["pile_digs"] += 1
            while not _payoff_castable(g):
                reserve = dict(LOOP_RESERVE)
                reserve["gen"] += 2              # the crack, then the loop
                if not affordable(g, reserve, True):
                    break
                if not draw_is_safe(g, 1):       # §0z42: never deck out
                    break
                if crack_clues(g, 1) == 0:
                    break
                g.m["pile_dig_draws"] += 1
            main_phase(g)
            if g.result is not None:
                return
            if not (g.has("Deadeye Navigator")
                    and g.has("Tivit, Seller of Secrets")):
                return
            before = g.tokens["Treasure"]
            iters = g.m["combo_iterations"]
            deadeye_loop(g)                  # converts at the cap, no dig
            if g.result is not None:
                return
            gained = g.tokens["Treasure"] > before
            if not gained or g.m["combo_iterations"] == iters:
                return
    finally:
        g.pile_digging = False


# ---------------------------------------------------------------------------
# Casting
# ---------------------------------------------------------------------------

def torment_x_rule(g, card) -> bool:
    """Item 45 (§0z248): Torment of Hailfire pays the largest X the mana
    affords (`torment_x`, ON: the owner, 2026-11-22). THE JUDGEMENT: every mana,
    Treasures too -- it is the deck's finisher, and a Treasure spent is an
    artifact leaving, which the drains read. What a Treasure would have done
    later (Revel in Riches' ten) is not weighed. No cap at lethal: past it
    the game is over, so the mana is not missed."""
    return (card.script == "torment"
            and g.cfg.get("torment_x", True))


def reduce_cost(g, card) -> dict:
    return dict(card.cost)


def main_phase(g):
    """Greedy: repeatedly cast the highest-priority affordable spell.

    Same policy as the other three engines. The one Tivit-specific rule is
    that the commander goes first once affordable -- every other card in the
    list is either a payoff for its trigger or a way to re-trigger it.
    """
    # §0z218. Only a dig that RAN may end the phase: the old main phase
    # kept casting after a win, and its counters say so.
    if dig_before_casting(g) and g.result is not None:
        return
    while True:
        greaves_step(g)                  # sorcery speed, §0z216
        if not g.commander_cast:
            ccost = dict(g.commander.cost)
            ccost["gen"] = ccost.get("gen", 0) + g.commander_tax
            if affordable(g, ccost):
                pay(g, ccost)
                idx = g.spells_this_turn
                g.spells_this_turn += 1
                if OPP.countered(g, g.commander, idx):
                    g.commander_countered()
                    continue
                # §0z216: Greaves is equipped as Tivit lands only if the
                # policy allows it -- else no haste either.
                g.board.append(Permanent(card=g.commander, sick=True))
                greaves_step(g)
                if g.has(GREAVES) and not g.greaves_on_tivit:
                    g.m["greaves_haste_withheld"] += 1
                venser_counters(g)       # cast from the command zone, §0z74
                g.commander_cast = True
                g.m["spells_cast"] += 1
                tivit_dilemma(g)               # the ETB half
                if g.result is not None:
                    return
                continue

        options = []
        pools = {}
        mode_cost = {}
        xs = {}                  # item 45: the X each option pays
        units = g.available_mana()
        for c in g.hand:
            if c.is_land:
                continue
            if not OPP.own_wipe_castable(g, c):     # §0z138
                continue
            if OPP.hold_answer(g, c):      # item 24, change 2
                continue
            if c.name == "Trap the Trespassers" and YO.trap_pick(g) is None:
                continue
            # A ONE-SHOT blink with nothing to blink is a wasted card. The
            # permanent blinkers (Soulherder, Teleportation Circle, ...) are
            # engines worth deploying before the commander lands; an instant is
            # not. `blink_tivit` already refuses to do anything without Tivit on
            # the battlefield, so without this gate the greedy policy simply
            # threw the card away on turn one.
            if ("blink" in c.tags and not c.is_permanent
                    and not g.has("Tivit, Seller of Secrets")
                    and blink_target(g, c.name) is None):
                continue
            if (c.name == MECH and mech_text(g) and not g.artifact_count()):
                continue                 # an Aura needs its artifact, 303.4
            if "blink" in c.tags and not c.is_permanent and attack_ready(g):
                continue                 # after the attack, §0z399
            # DISPLACER KITTEN: each noncreature spell is a blink, so they too
            # wait for the attack (`kitten_waits`).
            if ("Creature" not in c.types and g.has("Displacer Kitten")
                    and g.cfg.get("kitten_waits", True) and attack_ready(g)):
                continue
            # §0z216: Greaves stuck on Tivit (no other creature to move it
            # to) leaves a targeted one-shot blink no target worth a card.
            if ("blink" in c.tags and not c.is_permanent
                    and c.name in TARGETED_BLINKS and g.greaves_on_tivit
                    and blink_target(g, c.name) is None):
                g.m["greaves_ephemerate_held"] += 1
                continue
            # §1b: every way the card can be cast, not just the printed
            # cost. No card in this list declares one today; the point is
            # that one CAN, and check_alt_cost_coverage enforces it.
            # An ARTIFACT spell may also spend Powerstone mana (§0z74); the
            # pool is only different when a Powerstone is untapped.
            pool = (g.available_mana(True) if "Artifact" in c.types
                    and untapped_powerstones(g) else units)
            # Only the lookahead reads an option's payment (§0z149).
            if torment_x_rule(g, c):
                # ITEM 45 (§0z248): Torment of Hailfire at the LARGEST X the
                # mana affords, Treasures included, never below the old
                # fixed 6 (`engine.largest_x`).
                x = largest_x(c, reduce_cost(g, c), pool)
                if x is not None:
                    xcost = x_cost(c, reduce_cost(g, c), x)
                    options.append((c, None, xcost))
                    mode_cost[id(c)] = xcost
                    pools[id(c)] = pool
                    xs[id(c)] = x
                continue
            _m = choose_mode_cost(c, OPP.wipe_mode_cost(
                g, c, reduce_cost(g, c), pool), pool, g=g)
            if _m is not None:
                options.append((c, None, _m[0]))
                mode_cost[id(c)] = _m[0]
                pools[id(c)] = pool
        if not options:
            return
        # item 18: greedy unless `cast_lookahead`. Tivit's own `pay` makes
        # the payment below; the one the lookahead reads is built on demand
        # from the pool each option was found affordable in (§0z149).
        card = lookahead_pick(
            g, options, units, lambda it: cast_rank(g, it[0]),   # item 42
            cost_of=lambda it: it[2],
            pay_of=lazy_pay_of(mode_cost, units, pools))[0]
        if id(card) in xs:
            if not pay(g, mode_cost[id(card)]):
                return
            g.m["x_spells_paid"] += 1        # item 45: paid, countered or not
        elif not pay(g, OPP.wipe_mode_cost(g, card, reduce_cost(g, card),
                                           units),
                     powerstones="Artifact" in card.types):
            return
        remove_card(g.hand, card)
        idx = g.spells_this_turn
        g.spells_this_turn += 1
        on_cast(g, card)
        if OPP.countered(g, card, idx):
            g.spell_countered(card)      # §0z328: the watch counters it lacked
            # Displacer Kitten's trigger is on CAST (§0z151): a countered
            # noncreature spell still blinks Tivit.
            if (g.cfg.get("cast_triggers_countered", True)
                    and "Creature" not in card.types):
                kitten(g)
                if g.result is not None:
                    return
            continue
        g.m["spells_cast"] += 1
        if card.name in g.cfg.get("watch", ()):
            g.m["cast_test_card"] = 1
            g.m["test_card_turn"] = min(g.m["test_card_turn"], g.turn)
        g.cast_x = (card, xs[id(card)]) if id(card) in xs else None
        resolve(g, card)
        g.cast_x = None
        if g.result is not None:
            return
        # Displacer Kitten: "whenever you cast a NONCREATURE spell, exile up to
        # one target nonland permanent you control, then return it." Pointed at
        # Tivit, that is a dilemma per noncreature spell.
        if "Creature" not in card.types:
            kitten(g)
            if g.result is not None:
                return


def shell_game(g) -> None:
    """"Starting with the next opponent in turn order, each player chooses a
    creature you don't control. Destroy the chosen creatures." You take the
    biggest board's; so does an opponent, never its own while a rival has
    one (§0z400)."""
    taken = {id(o): 0 for o in OPP.living(g)}
    for chooser in [*OPP.living(g), g]:
        left = [o for o in OPP.living(g) if o.creatures - taken[id(o)] >= 1.0]
        fed = [o for o in left if o is not chooser] or left
        if fed:
            taken[id(max(fed, key=lambda o: o.creatures - taken[id(o)]))] += 1
    for o in OPP.living(g):
        if taken[id(o)]:
            OPP.kill_pod_count(g, o, taken[id(o)], destroy=True)
            g.m["shell_game_kills"] += taken[id(o)]


def farewell_rest(g, modes) -> None:
    """Farewell's "Exile all artifacts" takes your artifact lands too, and
    "Exile all graveyards" is chosen when the opponents' hold more creature
    mana than yours (§0z400)."""
    if "A" in modes:
        for p in [p for p in g.board
                  if p.card.is_land and "Artifact" in p.card.types]:
            OPP.leave_undying(g, p, "exile")
            g.m["farewell_lands"] += 1
    theirs = sum(c.mv for o in OPP.living(g) if o.deck is not None
                 for c in o.deck.graveyard if c.kind == "creature")
    if theirs <= sum(c.mv for c in g.graveyard if c.is_creature):
        return
    for _ in OPP.living(g):
        OPP.exile_a_graveyard(g)
    g.graveyard.clear()
    g.m["farewell_graveyards"] += 1


def take_from(g, o) -> None:
    """A money vote's permanent: the best of that voter's that does something
    in your hands, a creature or a mana rock, else `to_you`'s own pick."""
    gain = [*OPP.pod_bodies(g, o), *(p for p in o.perms if p.role == "mana")]
    gain = [x for x in gain if x.card is None or not x.card.taken]
    TH.to_you(g, o, max(gain, key=V.thing_worth, default=None))


def resolve(g, card):
    """Put a spell's effect on the board, or its permanent."""
    s = card.script

    if s == "illusion":
        # "You choose how each player votes this turn. Draw a card."
        g.illusion_active = True
        g.m["illusion_turns"] += 1
        g.draw(1)
    elif s == "tutor":
        _tutor(g, lambda c: True, "demonic_tutor")
    elif s == "tutor_ench":
        _tutor(g, lambda c: c.is_permanent and "Enchantment" in c.types,
               "idyllic_tutor")
    elif s == "scour":
        # SCOUR FOR SCRAP (candidate, §0z401; Scryfall 2026-12-30): "Choose
        # one or both -- Search your library for an artifact card, reveal it,
        # put it into your hand, then shuffle. / Return target artifact card
        # from your graveyard to your hand." Both, when there is a target.
        back = max((c for c in g.graveyard if is_artifact(g, c)
                    and not c.is_land), key=lambda c: c.priority, default=None)
        n = len(g.hand)
        _tutor(g, lambda c: is_artifact(g, c), "scour_for_scrap")
        crn_shuffle(g, "scour_for_scrap", g.library)
        g.m["scour_found"] += len(g.hand) - n
        if back is not None:
            remove_card(g.graveyard, back)
            g.hand.append(back)
            g.m["scour_returned"] += 1
    elif s == "plea":
        # Will of the council: an extra turn, or draw three.
        if V.council(g, label="plea"):
            g.extra_turns += 1
            g.m["extra_turns"] += 1
        else:
            g.draw(3)
    elif s == "expropriate":
        # Council's dilemma: an extra turn per time vote, and per money vote
        # "a permanent owned by the voter" (§0z372): each opponent votes once,
        # so the votes against are that many different opponents, the most
        # threatening first where not all of them do.
        mine, _money = V.dilemma(g, "expropriate")
        for o in g.voted_against:            # "owned by the voter", §0z400
            take_from(g, o)
        g.extra_turns += mine
        g.m["extra_turns"] += mine
    elif s == "tyrants_choice" and g.cfg.get("tyrant_death", True):
        tyrants_choice(g)
    elif s == "tyrants_choice":
        if not V.council(g):
            # A POD TOTAL, like every other deal_pod_damage caller: 4 life from
            # each of the pod's opponents. This used to scale by the LIVING
            # count, which cancelled the divisor `pod_size` has now fixed -- so
            # tivit was right and the other five engines were wrong.
            g.deal_pod_damage(4.0 * OPP.pod_size(g))
    elif s == "capital_punishment":
        # "Each opponent sacrifices a creature for each death vote and discards
        # a card for each taxes vote." You vote death; a vote against you is
        # taxes. With real decks (§0z348); before, only the vote payoffs.
        death, taxes = V.dilemma(g, "capital")
        for o in OPP.living(g):
            for _ in range(death):
                PP.sacrifice_body(g, o)
        PD.they_discard(g, taxes)
    elif s == "trial" and g.cfg.get("saga_chapters", True):
        pass              # its vote is chapter IV, three draw steps away (§0z83)
    elif s == "councils_judgment" and OPP.vote_answers_on(g):
        V.judgment(g)                       # §0z138: the vote exiles a card
    elif s == "bite":                       # §0z348
        # "If sickness gets more votes, creatures your opponents control get
        # -2/-2 until end of turn. If psychosis gets more votes or the vote is
        # tied, each opponent discards two cards." You vote psychosis.
        if V.council(g, tie_goes_to_you=True, label="bite"):
            PD.they_discard(g, 2)
        else:
            for o in OPP.living(g):
                OPP.kill_pod_bodies(g, o, lambda b: b.toughness <= 2)
    elif card.name == "Trap the Trespassers":
        YO.trap(g)
    elif s in ("bite", "split_decision", "trial", "councils_judgment"):
        V.council(g)
    elif s == "shell_game":
        shell_game(g)
    elif s == "tempt_bunnies":
        takers = V.tempting_takers(g)
        n = 1 + len(takers)
        g.draw(n)
        PD.they_draw(g, 1, takers)                           # §0z348
        g.make_tokens(n, 1, 1, "Rabbit")
        for o in takers:                        # each taker's own, §0z347
            OPP.pod_tokens_given(g, o, "Tempt with Bunnies", announce=False)
        pod_tokens_enter(g, "Rabbit", n - 1)    # the takers' (§0z267)
    elif s == "vault11":
        # Chapter I only: "for each opponent, create a 1/1 Human Soldier".
        # Its two votes are chapters II and III, on later draw steps
        # (`saga_step`, §0z83). `saga_chapters=False` votes once, now -- the
        # engine before §0z83, which cast one vote the card does not have
        # at this point and dropped the second.
        if not g.cfg.get("saga_chapters", True):
            V.council(g)
        g.make_tokens(len(OPP.living(g)), 1, 1, "Soldier")
    elif s == "ephemerate":
        # "Exile target creature you control, then return it. REBOUND." One {W}
        # is two dilemmas, a turn apart.
        #
        # THIS BRANCH DID NOT EXIST until 2026-09-06, and its absence made the
        # card an exact blank: `main_phase` is greedy on priority, Ephemerate is
        # priority 8 for {W}, so it was always cast HERE -- fell through to the
        # graveyard having done nothing -- and left hand before `activations()`
        # could find it, which also meant the rebound was never armed. Both
        # hand-written Ephemerate paths were unreachable. Measured against a
        # blank of the same cost and priority it produced bit-identical games in
        # all 15,000 pairs. See KNOWN_ISSUES.md 0k.
        if blink_tivit(g, "Ephemerate") or blink_other(g, "Ephemerate"):
            g.rebound_card, g.ephemerate_rebound = card, g.turn + 1
    elif s == "torment":
        # "Repeat X times: each opponent loses 3 unless they sacrifice a
        # nonland permanent or discard." They sacrifice what they can spare
        # (`pod_permanents.torment`, §0z344); their cards in hand are not
        # modelled, so this is a CEILING.
        x = card.mv - 2
        cast = g.cast_x
        if cast is not None and cast[0] is card:      # item 45, §0z248
            x = cast[1]
            g.m["torment_x_casts"] += 1
            g.m["torment_x"] += x
        # A POD TOTAL -- 3X from each of the pod's opponents. See the
        # Tyrant's Choice site above for why this reads `pod_size` and not
        # `living` or a bare `len(g.opponents)`.
        PP.torment(g, x)
        if g.result == "win":
            g.m["win_route"] = ROUTE_TORMENT

    # THIS BRANCH DID NOT EXIST, AND FIVE CARDS WERE INERT BECAUSE OF IT.
    # `main_phase` has always gated casting a sweeper on
    # `OPP.should_cast_own_wipe`, so the tag was half-wired: the engine held
    # Damn, Farewell and Promise of Loyalty back until it was BEHIND on board
    # and then cast them for no effect at all. That is worse than a blank --
    # a blank does not wait for the worst moment to do nothing. The other four
    # engines have carried this one line since wipes were added (§5).
    #
    # It runs BEFORE the permanent enters, which is what lets Magister of
    # Worth's "destroy all creatures OTHER THAN THIS CREATURE" spare itself
    # without a special case: it is not on the battlefield yet.
    #
    # (`tivit_sweepers=False` restored the pre-fix state; removed with no
    # switch in Stage 3.4, §0z335.)
    if "wipe" in card.tags:
        bats = g.has("Mirkwood Bats")
        tokens = sum(1 for p in g.board if p.is_token)
        modes = PP.modes(g, card)            # Farewell's, before it sweeps
        OPP.resolve_own_wipe(g, spare_own="onesided" in card.tags, card=card)
        if card.name == "Promise of Loyalty" and bats:     # sacrificed
            bats_sacrificed(g, tokens - sum(1 for p in g.board if p.is_token))
        if card.name == "Farewell":
            farewell_rest(g, modes)

    if card.is_permanent:
        perm = Permanent(card=card, sick=not card.haste)
        enter_loyalty(perm)          # Venser / Dyfed (§0z74)
        g.board.append(perm)
        if S.is_saga(card) and g.cfg.get("saga_chapters", True):
            # "As this Saga enters ... add a lore counter": chapter I, by the
            # shared rule (714.3a, `sagas.enter`). Chapter I of both of
            # tivit's Sagas does nothing here: Vault 11's is its script at
            # the cast, Trial of a Time Lord's is blind (`TIVIT_CHAPTERS`).
            S.enter(g, perm)
        run_etb(g, perm)
    elif (not card.is_land and s != "expropriate"     # "Exile Expropriate."
            and card is not g.rebound_card):
        g.graveyard.append(card)


def discard_worst(g, n) -> None:
    """Discard `n`: surplus lands once six are out, else the lowest-priority
    spell -- trostani's `discard` rule, the one pilot's pick in this repo."""
    lands = sum(1 for p in g.board if p.card.is_land)
    for _ in range(min(int(n), len(g.hand))):
        worst = min(g.hand, key=lambda c: (
            (c.priority if not c.is_land else (9 if lands < 6 else -1)),
            c.mv))
        remove_card(g.hand, worst)
        g.graveyard.append(worst)
        g.m["discarded"] += 1


def tyrants_choice(g) -> None:
    """TYRANT'S CHOICE: "Will of the council -- Starting with you, each player
    votes for death or torture. If death gets more votes, each opponent
    sacrifices a creature of their choice. If torture gets more votes or the
    vote is tied, each opponent loses 4 life." (§0z153, `tyrant_death`.)

    You vote torture with every vote you have. THE POD, the owner's call
    (2026-10-22): an opponent with a creature votes death -- a sacrifice
    costs it less than 4 life -- and one without votes torture; Illusion of
    Choice gives you their votes. Death SACRIFICES each opponent's smallest
    creature (`kill_pod_count`); it used to do nothing, and the pod always
    took the 4 life."""
    mine, theirs = V.my_votes(g), OPP.living(g)
    if V.vote_control(g):
        deaths = []
    else:
        deaths = [o for o in theirs if o.creatures >= 1]
    death = len(deaths)
    torture = mine + len(theirs) - death
    g.m["votes_cast"] += torture + death
    g.m["councils"] += 1
    won = torture >= death                   # a tie is torture
    g.m["councils_won"] += int(won)
    g.m["votes_with_you"] += len(theirs) - death
    V._vote_payoffs(g, deaths)
    if won:
        g.deal_pod_damage(4.0 * OPP.pod_size(g))
        return
    g.m["tyrant_sacrifices"] += 1
    for o in OPP.living(g):
        OPP.kill_pod_count(g, o, 1, biggest=False)


# SAGAS WITH A VOTE (§0z83), on the shared Saga rules since §0z321
# (`edhmc/sagas.py`: 714.3a, 714.3c, 714.2b, 714.4, written once). What each
# chapter DOES, keyed by name; the chapter numbers are the generated ones
# (`_evasion.SAGA`), and `check_tivit_chapters` raises at import if this
# table and a Saga in tivit's lists disagree (§0q) -- the hand-kept
# (votes, final) pairs it replaces were one more name set to drift.


def _chapter_by_script(g, perm):
    """Chapter I of Vault 11 ("for each opponent, create a 1/1 Human
    Soldier"): done by the card's script as it resolves (`vault11`)."""


def _chapter_by_cast(g, perm):
    """Trial of a Time Lord I: its card's answer as it resolves
    (`opponents.answer_pod_threat`)."""


def _chapter_exile(g, perm):
    """Trial of a Time Lord II and III (§0z372): "Exile target nontoken
    creature an opponent controls until this Saga leaves the battlefield".
    It costs no card, so any creature will do. What it holds is on
    `g.exiled_by` (`trial_ends`)."""
    if OPP.pod_threats_on(g):
        OPP.answer_pieces(g, perm.card.name, OPP.ANSWERS[perm.card.name],
                          anything=True)


def _chapter_vote(g, perm):
    """A voting chapter: Vault 11 II and III, Trial of a Time Lord IV."""
    if perm.card.name in OPP.VOTE_ANSWERS and OPP.vote_answers_on(g):
        V.dilemma_vault(g, perm.card.name)       # §0z138
    elif V.council(g, label="trial"):
        # "If guilty gets more votes, the owner of each card exiled with this
        # Saga puts that card on the bottom of their library."
        held, g.exiled_by[TRIAL] = g.exiled_by[TRIAL], []
        for o, body in held:
            if o.alive:
                PD.put(g, o, body.card, "library")
                g.m["trial_guilty"] += 1
    g.m["saga_votes"] += 1


TRIAL = "Trial of a Time Lord"


def trial_ends(g) -> None:
    """TRIAL OF A TIME LORD left the battlefield, by its own end or an answer:
    what it still holds comes back under its owner's control (§0z382; "until
    this Saga leaves the battlefield", 610.3). Asked whenever a turn reaches
    its upkeep and after the chapters: the return is that much late when an
    opponent destroyed it. A commander went to the command zone (903.9a) and
    is not held."""
    if g.exiled_by[TRIAL] and not g.has(TRIAL):
        held, g.exiled_by[TRIAL] = g.exiled_by[TRIAL], []
        for o, body in held:
            if o.alive and g.result is None:
                g.m["trial_returned"] += 1
                PD.enter(g, o, body.card)


TIVIT_CHAPTERS = {
    "Vault 11: Voter's Dilemma": {1: _chapter_by_script, 2: _chapter_vote,
                                  3: _chapter_vote},
    "Trial of a Time Lord": {1: _chapter_by_cast, 2: _chapter_exile,
                             3: _chapter_exile, 4: _chapter_vote},
}


def saga_step(g):
    """After the draw step, as the precombat main phase begins (714.3c): a
    lore counter on each Saga, its chapter, and the sacrifice after its last
    (714.4) -- `sagas.precombat_main`."""
    S.precombat_main(g)


def check_tivit_chapters():
    """Every Saga in tivit's lists (and its module's candidates) has exactly
    its card's chapters in `TIVIT_CHAPTERS`, and the table names no card the
    lists do not hold (§0q)."""
    from edhmc.registry import DECKS
    names, known = set(), set()
    for spec in DECKS.values():
        if spec.engine != "tivit":
            continue
        deck, cmd = spec.build()
        names |= {c.name for c in deck} | {cmd.name}
        for v in vars(spec.module).values():
            for c in (v if isinstance(v, (list, tuple)) else (v,)):
                if isinstance(c, Card):
                    known.add(c.name)
    S.check_chapters(TIVIT_CHAPTERS, names | (known & set(TIVIT_CHAPTERS)))
    stale = set(TIVIT_CHAPTERS) - names - known
    if stale:
        raise ImportError(f"edhmc/tivit.py chapters for cards no tivit list "
                          f"holds: {sorted(stale)} (§0q)")


def _tutor(g, pred, source):
    best = EN.fetch_pick(
        g, source, [c for c in g.library if not c.is_land],
        lambda pool: max(pool, key=lambda c: c.priority), pred)
    if best is None:
        return
    remove_card(g.library, best)
    g.hand.append(best)


MECH = "Mechanized Production"
# §0z270: the piles Mechanized Production can enchant, in the tie order --
# the kind tivit spends least first (nothing taps a Food; a Clue costs {2};
# a Powerstone is mana; a Treasure is the deck's mana).
MECH_KINDS = ("Food", "Clue", "Powerstone", "Treasure")


def mech_text(g) -> bool:
    return bool(g.cfg.get("mech_text", True))


def mech_enchant(g) -> None:
    """MECHANIZED PRODUCTION's "Enchant artifact you control" (§0z270): the
    pilot's choice as it enters, A POLICY -- the token pile with the most
    copies (eight of a name is the win), ties to the kind spent least
    (`MECH_KINDS`); with no token, a real artifact, by name."""
    piles = [k for k in MECH_KINDS if g.tokens.get(k, 0) > 0]
    if piles:
        g.mech_target = max(piles, key=lambda k: (g.tokens[k],
                                                  -MECH_KINDS.index(k)))
        return
    real = next((p.card.name for p in sorted(
        g.board, key=lambda p: (p.card.is_land,
                                not p.card.mana_ability))
        if "Artifact" in p.card.types), None)
    g.mech_target = ("real", real) if real else None


def mech_count(g) -> int:
    """How many artifacts of the enchanted one's name you control."""
    t = g.mech_target
    if t is None:
        return 0
    if isinstance(t, tuple):
        return g.board.names.get(t[1], 0)
    return g.tokens.get(t, 0)


def mech_wins_now(g) -> bool:
    """"...if you control eight or more artifacts with the same name as one
    another, you win the game." By the text (§0z270): any pile of eight --
    Treasure, Clue, Food or Powerstone -- or eight of the enchanted real
    artifact. `mech_text=False`: eight Treasures, the old rule."""
    if not mech_text(g):
        return g.tokens["Treasure"] >= 8
    if any(g.tokens.get(k, 0) >= 8 for k in MECH_KINDS):
        return True
    t = g.mech_target
    return isinstance(t, tuple) and mech_count(g) >= 8


def copy_artifact(g, name) -> None:
    """A token copy of the enchanted nontoken artifact: a permanent with its
    text, that enters (§0z400). A legendary one's copy goes to the legend
    rule (704.5j)."""
    of = next(p.card for p in g.board if p.card.name == name)
    n = 2 if g.has("Anointed Procession") else 1
    g.m["mech_copies"] += 1
    if of.name in LEGENDARY:
        return
    for _ in range(n):
        perm = Permanent(card=EN.token_of(of), sick=True, is_token=True)
        g.board.append(perm)
        g.m["artifacts_made"] += 1
        run_etb(g, perm)
    on_tokens_created(g, n + extra_thopter(g))


def mech_upkeep(g) -> bool:
    """"At the beginning of your upkeep, create a token that's a copy of
    enchanted artifact. Then if you control eight or more artifacts with
    the same name as one another, you win the game." True if it won.

    By the text (§0z270, `mech_text`): the copy is of what it enchants
    (`mech_enchant`) -- a token copy of a Treasure, Clue or Food is that
    token created, so Academy Manufactor and Anointed Procession apply; a
    Powerstone copy enters untapped (the tapped is Dyfed's effect, not
    copiable); a real artifact's copy is counted toward the eight, its
    abilities not modelled (a floor). The enchanted token is the last of
    its pile spent, so the Aura falls off when the pile is empty -- read
    here, at the upkeep (a floor: a pile emptied and refilled since keeps
    it). Off: a Treasure each upkeep, eight Treasures win (the old
    rule, which assumed an enchanted Treasure never spent)."""
    g.m["mech_upkeeps"] += 1                 # the reach, either rule
    if not mech_text(g):
        make_token(g, "Treasure")
        if g.tokens["Treasure"] >= 8:
            g.win(ROUTE_MECHANIZED)
            return True
        return False
    if g.mech_target is None:
        mech_enchant(g)
    t = g.mech_target
    if t is None:
        return False
    if isinstance(t, tuple):
        if not g.has(t[1]):
            t = None
        else:
            copy_artifact(g, t[1])
    elif g.tokens.get(t, 0) <= 0:
        t = None
    elif t == "Powerstone":
        n = 2 if g.has("Anointed Procession") else 1
        g.tokens["Powerstone"] += n
        g.m["powerstones_made"] += n
        g.m["artifacts_made"] += n
        on_tokens_created(g, n + extra_thopter(g))
        g.m["mech_copies"] += 1
    else:
        make_token(g, t)
        g.m["mech_copies"] += 1
    if t is None:                           # the Aura fell off
        perm = next(p for p in g.board if p.card.name == MECH)
        g.board.remove(perm)
        g.graveyard.append(perm.card)
        g.mech_target = None
        g.m["mech_fell_off"] += 1
        return False
    if mech_wins_now(g):
        g.win(ROUTE_MECHANIZED)
        return True
    return False


def enter_urza(g, perm):
    """"When Urza enters, create a 0/0 colorless Construct artifact creature
    token with 'This token gets +1/+1 for each artifact you control.'" His
    other two abilities are not modelled."""
    g.make_tokens(1, 0, 0, "Construct", artifact=True)
    g.m["urza_constructs"] += 1


def custodi_pool(g) -> list:
    return [c for c in g.graveyard
            if c.types & {"Artifact", "Creature", "Enchantment"}]


def enter_custodi(g, perm):
    """"Will of the council -- When this creature enters ... each player
    votes for an artifact, creature, or enchantment card in your graveyard.
    Return each card with the most votes or tied for most votes to your
    hand." With no such card nobody votes. You vote your best; a vote
    against goes on your worst (§0z214)."""
    pool = custodi_pool(g)
    if not pool:
        return
    best = max(pool, key=lambda c: c.priority)
    worst = min(pool, key=lambda c: c.priority)
    if g.cfg.get("custodi_vote", True):
        mine, against = V.council_votes(g)
        g.m["councils_won"] += int(mine > against)
        V._vote_payoffs(g, g.voted_against)
        back = ([best] if mine > against else
                [worst] if against > mine else
                [best] + ([worst] if worst is not best else []))
    else:
        V.council(g)
        back = [best]
    for c in back:
        remove_card(g.graveyard, c)
        g.hand.append(c)
    g.m["custodi_returned"] += len(back)


def enter_lieutenants(g, perm):
    """"Council's dilemma -- When this creature enters ... For each strength
    vote, put a +1/+1 counter on this creature. For each numbers vote,
    create a 1/1 white Soldier creature token." """
    mine, theirs = V.dilemma(g, "lieutenants")
    if g.cfg.get("dilemma_counters", True):
        perm.counters += mine
    g.make_tokens(theirs, 1, 1, "Soldier")


def enter_jays(g, perm):
    """"For each feather vote, put a +1/+1 counter on this creature. For each
    quill vote, draw a card. For each card drawn this way, discard a card."
    """
    mine, theirs = V.dilemma(g, "jays")
    if g.cfg.get("dilemma_counters", True):
        perm.counters += mine
    g.draw(theirs)
    if g.cfg.get("jays_discard", True):
        discard_worst(g, theirs)


def enter_magister(g, perm):
    """"Will of the council -- When this creature enters ... grace or
    condemnation. If grace gets more votes, each player returns each creature
    card from their graveyard to the battlefield. If condemnation gets more
    votes or the vote is tied, destroy all creatures other than this
    creature." You vote condemnation."""
    if V.council(g, tie_goes_to_you=True, label="magister"):
        here = any(p is perm for p in g.board)
        if here:
            g.board.remove(perm)             # "other than this creature"
        OPP.resolve_own_wipe(g, card=perm.card)
        if here:
            g.board.append(perm)
        g.m["magister_wipes"] += 1
    else:
        g.m["magister_returns"] += len(CP.dead_yours(g))
        CP.grace(g)


def enter_marionette(g, perm):
    perm.counters += 3                  # fabricate 3, taken as counters


def enter_memnarch(g, perm):
    """"When Memnarch enters, create two 1/1 colorless Myr artifact creature
    tokens." """
    g.make_tokens(2, 1, 1, "Myr", artifact=True)


def enter_cyberdrive(g, perm):
    g.cyberdrive_turn = g.turn          # animated at this turn's combat


def enter_mech(g, perm):
    if mech_text(g):
        mech_enchant(g)                 # §0z270


DEADEYE = "Deadeye Navigator"
URZA = "Urza, Lord High Artificer"


def _idle_artifacts(g) -> int:
    return sum(min(g.tokens[k], g.tokens_at_start.get(k, 0))
               for k in ANIMATED_KINDS)


# WHAT EACH PERMANENT DOES AS IT ENTERS, however it got there (603.6a):
# (the ability, what a blink of it is worth now; 0 is never by choice).
ENTERS = {
    "Ethereal Investigator": (lambda g, p: investigator_enters(g),
                              lambda g: 6),
    "Custodi Squire": (enter_custodi, lambda g: 5 if custodi_pool(g) else 0),
    TATARU: (lambda g, p: tataru_enters(g),
             lambda g: 4 if spock_draw_safe(g, 1) else 0),
    "Lieutenants of the Guard": (enter_lieutenants, lambda g: 3),
    "Messenger Jays": (enter_jays,
                       lambda g: 2 if len(g.library) > 6 else 0),
    "Memnarch, the Warden": (enter_memnarch, lambda g: 2),
    URZA: (enter_urza, lambda g: 1),
    "Cyberdrive Awakener": (
        enter_cyberdrive,
        lambda g: 7 if g.before_combat and _idle_artifacts(g) >= 3 else 0),
    "Magister of Worth": (enter_magister, lambda g: 0),
    "Marionette Master": (enter_marionette, lambda g: 0),
    MECH: (enter_mech, lambda g: 0),
}


def enter_worth(g, card) -> int:
    enters = ENTERS.get(card.name)
    return enters[1](g) if enters else 0


def run_etb(g, perm):
    enters = ENTERS.get(perm.card.name)
    if enters:
        enters[0](g, perm)


# ---------------------------------------------------------------------------
# Turn structure
# ---------------------------------------------------------------------------

def rebound(g) -> None:
    """Rebound: cast from exile without paying, if there is a creature to
    target -- a noncreature spell, so Displacer Kitten sees it (§0z400)."""
    card, g.rebound_card = g.rebound_card, None
    g.ephemerate_rebound = 0
    if not (g.has("Tivit, Seller of Secrets")
            and not greaves_blocks(g, "Ephemerate")
            or blink_target(g, "Ephemerate") is not None):
        return                                  # it stays in exile
    g.m["rebounds_cast"] += 1
    g.m["spells_cast"] += 1
    kitten(g)
    if g.result is None:
        blink_tivit(g, "Ephemerate") or blink_other(g, "Ephemerate")
    if card is not None:
        g.graveyard.append(card)


def upkeep(g):
    # Ephemerate's rebound: "at the beginning of your NEXT upkeep, you may cast
    # this card from exile without paying its mana cost." One {W} is two
    # dilemmas, a turn apart.
    # "At the beginning of your upkeep, if you control ten or more Treasures,
    # you win": a Treasure this upkeep makes is too late (603.4), §0z400.
    if g.has("Revel in Riches") and g.tokens["Treasure"] >= 10:
        g.win(ROUTE_REVEL)
        return

    if g.ephemerate_rebound and g.turn >= g.ephemerate_rebound:
        rebound(g)
        if g.result is not None:
            return

    if g.has("Tamiyo's Journal"):
        make_token(g, "Clue")
    if (g.cfg.get("havengul_at", "end") == "upkeep"
            and g.has("Havengul Laboratory // Havengul Mystery")):
        # THE OLD TIMING, kept so every table before §0z112 reproduces: four
        # of the turn's mana spent before the main phase, and no {T}.
        if affordable(g, {"gen": 4}) and pay(g, {"gen": 4}):
            make_token(g, "Clue")
    if g.has("Tempting Contract"):
        # "For each opponent who does, you create a Treasure token" -- the
        # takers, not a tempting offer's `1 + takers` (§0z214, §0z207 item
        # 2). `tempting_contract_text=False` is the old count.
        g.m["contract_upkeeps"] += 1   # the reach
        takers = V.tempting_takers(g)
        n = len(takers)
        make_token(g, "Treasure", n)
        # "...each opponent MAY create a Treasure token": each taker's own
        # Treasure, mana for the pod since item 50 (§0z245).
        for o in takers:
            OPP.pod_gift(g, o, "Tempting Contract", announce=False)
        pod_tokens_enter(g, "Treasure", len(takers))      # §0z267, one batch
    if g.has("Master of Ceremonies"):
        # "Each opponent chooses money, friends, or secrets. For each player
        # who chose X, you AND that player each get X." You MATCH them, so it
        # is profit whichever way they go -- the same shape as the commander,
        # and the reason the card is worth a slot in a pod that hates you.
        living = OPP.living(g)
        pick = [crn_randrange(g, f"ceremonies{i}", 3)
                for i in range(len(living))]
        make_token(g, "Treasure", sum(1 for x in pick if x == 0))
        # "...you AND THAT PLAYER each create a Treasure token": the money
        # chooser's own Treasure, mana for the pod since item 50 (§0z245).
        # Its Citizen ("friends") since §0z347; its card ("secrets") since
        # §0z348, with real decks.
        for o, x in zip(living, pick):
            if x == 0:
                OPP.pod_gift(g, o, "Master of Ceremonies",
                             announce=False)
        for o, x in zip(living, pick):
            if x == 1:
                OPP.pod_tokens_given(g, o, "Master of Ceremonies",
                                     announce=False)
        # §0z267: the choosers' tokens -- the Treasures enter first, so
        # Kambal copies them; with no money chooser, the Citizens.
        money = sum(1 for x in pick if x == 0)
        pod_tokens_enter(g, "Treasure" if money else "Citizen",
                         money or sum(1 for x in pick if x == 1))
        g.make_tokens(sum(1 for x in pick if x == 1), 1, 1, "Citizen")
        g.draw(sum(1 for x in pick if x == 2))
        PD.they_draw(g, 1, [o for o, x in zip(living, pick) if x == 2])
    # "Whenever an opponent casts their SECOND spell each turn, create a
    # Treasure." From the pod's own casting (§0z246).
    make_token(g, "Treasure", monologue_treasures(g))
    # "Whenever an opponent casts a spell, you may draw a card unless
    # that player pays {1}" (§0z246): each spell the pod cast since your
    # last upkeep that it did not pay for from what it had left over.
    for _ in range(OPP.take_owed(g, "rhystic")):
        if not spock_draw_safe(g, 1):    # "you MAY draw a card"
            break
        g.draw(1)
        g.m["rhystic_draws"] += 1
    if g.has("Coercive Portal"):
        # Will of the council: draw, or sacrifice it and destroy all nonland
        # permanents. Ties go to HOMAGE, the draw -- which is the mode you
        # want, so this is one of the few councils where a tie is a win.
        if V.council(g, tie_goes_to_you=True, label="portal"):
            g.draw(1)
        else:
            coercive_carnage(g)
    if g.has("Mechanized Production"):
        if mech_upkeep(g):                   # §0z270
            return


def coercive_carnage(g) -> None:
    """COERCIVE PORTAL's carnage: "sacrifice this artifact and destroy all
    NONLAND PERMANENTS." (§0z117; §0z116 item 5.) It was a creature-only wipe
    that never sacrificed the Portal, so under adversarial voting it wiped
    every upkeep and left Sol Ring and every Treasure standing.

    In order: the Portal is sacrificed (an artifact to the graveyard:
    Disciple of the Vault and Marionette Master see it); every creature dies
    as one event (`resolve_own_wipe`, indestructible honoured); every other
    nonland permanent is destroyed; every token pile is destroyed --
    Treasures, Clues, Food and Powerstones are artifacts, and Nadier's
    Nightblade sees them leave. Mirkwood Bats does not: they are destroyed,
    not sacrificed. Artifact LANDS stay -- they are lands. The pod's side is
    its creature count, which the wipe zeroes (§4). The pre-§0z117
    creature-only wipe went with its switch in Stage 3.4 (§0z335)."""
    portal = next((p for p in g.board if p.card.name == "Coercive Portal"),
                  None)
    if portal is not None:
        g.board.remove(portal)
        g.graveyard.append(portal.card)
        g.m["portal_sacrificed"] += 1
        _artifacts_left(g, 1)
    # ONE EVENT (CR 603.10a): the payoffs that die in it still see every
    # artifact and token that left with them, so they are read BEFORE it.
    share = disciple_share(g)
    marionette = g.has("Marionette Master")
    nightblade = g.count("Nadier's Nightblade")
    gone = sum(1 for p in g.board if not p.card.is_land
               and "Artifact" in p.card.types)
    # §0z214: the event is counted here, whole, so the per-death hooks stay
    # quiet through it; and the creature TOKENS that die in it are tokens
    # leaving, which Nightblade hears (a no-op with the hooks off).
    tokens_before = sum(1 for p in g.board if p.is_token
                        and OPP.is_creature_now(g, p))
    g.death_lookback = True
    try:
        OPP.resolve_own_wipe(g)
        # The pod's noncreature pieces are nonland permanents too (item 24,
        # change 2; a no-op unless `pod_threats`).
        OPP.wipe_permanents(g, None, scope="nonland")
        for p in [p for p in g.board if not p.card.is_land
                  and not p.card.is_creature]:
            OPP.destroy(g, p, destroys=True)
    finally:
        g.death_lookback = False
    creature_tokens = tokens_before - sum(1 for p in g.board if p.is_token
                                          and OPP.is_creature_now(g, p))
    g.m["portal_creature_tokens"] += creature_tokens     # the A/B's reach
    # Artifacts before minus artifacts after: an indestructible one stays.
    gone -= sum(1 for p in g.board if not p.card.is_land
                and "Artifact" in p.card.types)
    piles = sum(g.tokens.values())
    for k in g.tokens:
        g.tokens[k] = 0
    n = gone + piles
    if n and share:
        dmg = share * n
        g.deal_pod_damage(dmg, each=False)
        g.m["token_drain"] += dmg
    if n and marionette:
        dmg = 4.0 * n
        g.deal_pod_damage(dmg, each=False)
        g.m["artifact_drain"] += dmg
    if (piles + creature_tokens) and nightblade:
        dmg = 1.0 * nightblade * (piles + creature_tokens) * OPP.pod_size(g)
        g.deal_pod_damage(dmg)
        g.m["token_drain"] += dmg
        nightblade_life(g, nightblade * (piles + creature_tokens))
    g.m["portal_tokens_destroyed"] += piles
    g.m["portal_carnage"] += 1
    if g.result == "win":
        g.m["win_route"] = ROUTE_DRAIN


def _artifacts_left(g, n) -> None:
    """n artifacts put into the graveyard from the battlefield: Disciple of
    the Vault's share and Marionette Master, as `sacrifice_real_artifacts`
    charges them (§0z71)."""
    share = disciple_share(g)
    if n and share:
        dmg = share * n
        g.deal_pod_damage(dmg, each=False)
        g.m["token_drain"] += dmg
    artifact_left_drain(g, n)


def end_step(g):
    """End-step blinks. Each is a fresh Tivit ETB, so a fresh dilemma."""
    teysa_end(g)                             # §0z388
    # §0z274: Havengul Laboratory's "at the beginning of your end step, if
    # you sacrificed three or more Clues this turn" -- read as the step
    # begins, before anything in it sacrifices more (the Journal).
    havengul_due = g.clues_sacrificed_turn >= 3
    # VENSER's +1: "At the beginning of the next end step, return that card to
    # the battlefield" (§0z74). Tivit went to exile in `walker_step`, AFTER
    # combat, so it attacked this turn and comes back now.
    if g.venser_return:
        g.venser_return = False
        blink_tivit(g, "Venser, Visionary Traveler")
        g.m["venser_blinks"] += 1
        if g.result is not None:
            return
    for name in ("Soulherder", "Teleportation Circle", "Conjurer's Closet"):
        if g.has(name):
            (blink_sieve(g, name) or blink_tivit(g, name)
             or blink_other(g, name))
            if g.result is not None:
                return
    journal_tutor(g)                         # §0z272
    havengul_end_step(g, havengul_due)
    treasure_vault(g)


def treasure_vault(g) -> None:
    """Treasure Vault (Scryfall, 2026-10-06; §0z113):

        Artifact Land.  {T}: Add {C}.
        {X}{X}, {T}, Sacrifice this land: Create X Treasure tokens.

    rendmaw's policy (`engine.treasure_vault`, §0z68), restated for this
    engine's mana and token code -- the knob is the SAME knob: at the end
    step, after Havengul, crack it for the largest X the mana the turn left
    pays, if that makes at least `vault_min_treasures` (4) Treasures after
    Anointed Procession. Treasures do not pay for it (Treasures into
    Treasures is nothing), Powerstones may (it is an activated ability). The
    Vault taps first: its own {C} is part of the cost. Leaving the
    battlefield, it is an artifact going to the graveyard, so Disciple and
    Marionette Master see it (`sacrifice_real_artifacts`'s triggers)."""
    vault = next((p for p in g.board if p.card.name == "Treasure Vault"
                  and not p.tapped), None)
    if vault is None:
        return
    vault.tapped = True
    held = g.tokens["Treasure"]
    g.tokens["Treasure"] = 0                # Treasures may not pay
    try:
        x = len(g.available_mana(True)) // 2
        per = 2 if g.has("Anointed Procession") else 1
        if x <= 0 or x * per < g.cfg.get("vault_min_treasures", 4):
            vault.tapped = False
            return
        paid = pay(g, {"gen": 2 * x}, powerstones=True)
    finally:
        g.tokens["Treasure"] += held
    if not paid:
        vault.tapped = False
        return
    g.board.remove(vault)
    g.graveyard.append(vault.card)
    share = disciple_share(g)
    if share:
        dmg = share
        g.deal_pod_damage(dmg, each=False)
        g.m["token_drain"] += dmg
    artifact_left_drain(g, 1)
    if g.result == "win":
        g.m["win_route"] = ROUTE_DRAIN
        return
    make_token(g, "Treasure", x)
    g.m["vault_activations"] += 1
    g.m["vault_x"] += x


JOURNAL = "Tamiyo's Journal"


def journal_tutor(g) -> bool:
    """TAMIYO'S JOURNAL's second ability (§0z272; Scryfall 2026-11-27):
    "{T}, Sacrifice three Clues: Search your library for a card, put that
    card into your hand, then shuffle." Only the upkeep investigate was
    modelled (§0z207 item 10).

    THE POLICY, said: at your end step, the Journal untapped, with three
    Clues the turn's mana did not crack -- idle Clues become a tutor --
    for the card Demonic Tutor would take (`_tutor`, the highest
    priority), not while Mechanized Production enchants a Clue (its eight
    is a win). The three are sacrificed, so the leave payoffs fire.
    `journal_tutor=False` is the old rule (Clues cracked only)."""
    j = next((p for p in g.board if p.card.name == JOURNAL
              and not p.tapped), None)
    if j is None or g.tokens["Clue"] < 3 or not g.library:
        return False
    if g.has(MECH) and g.mech_target == "Clue" and mech_text(g):
        return False
    g.m["journal_tutor_ready"] += 1          # the reach
    j.tapped = True
    sacrifice_tokens(g, "Clue", 3)
    _tutor(g, lambda c: True, "journal")
    crn_shuffle(g, "journal_tutor", g.library)
    g.m["journal_tutors"] += 1
    return True


HAVENGUL = "Havengul Laboratory // Havengul Mystery"
MYSTERY_MANA = frozenset({"B"})


def havengul_sync(g):
    """The land while it is Havengul Mystery, or None. "When the creature
    put onto the battlefield with Havengul Mystery leaves the battlefield,
    transform Havengul Mystery" -- read lazily here, whatever path took it
    (§0z274); the land itself gone, the state goes with it."""
    m = g.havengul_mystery
    if m is None:
        return None
    if not on_board(g, m):
        g.havengul_mystery = g.havengul_creature = None
        return None
    c = g.havengul_creature
    if c is not None and not on_board(g, c):
        g.havengul_mystery = g.havengul_creature = None
        g.m["mystery_reverted"] += 1
        return None
    return m


def havengul_transform(g, lab) -> None:
    """HAVENGUL LABORATORY // HAVENGUL MYSTERY (§0z274; Scryfall
    2026-11-27): "At the beginning of your end step, if you sacrificed three
    or more Clues this turn, transform Havengul Laboratory." -- "When this
    land transforms into Havengul Mystery, return target creature card from
    your graveyard to the battlefield. When the creature put onto the
    battlefield with Havengul Mystery leaves the battlefield, transform
    Havengul Mystery. {T}, Pay 1 life: Add {B}."

    The target, A POLICY: the creature card of highest priority (the
    deck's own ranking, Demonic Tutor's). It enters as a cast creature
    does -- its ETB runs (`run_etb`). The Mystery taps for {B} and charges
    the life in `pay`; it has no investigate. With no creature card, it
    transforms and returns nothing, and stays the Mystery."""
    g.havengul_mystery = lab
    g.havengul_creature = None
    g.m["havengul_transforms"] += 1
    pool = [c for c in g.graveyard if c.is_creature]
    if not pool:
        return
    pick = max(pool, key=lambda c: c.priority)
    remove_card(g.graveyard, pick)
    perm = Permanent(card=pick, sick=True)
    enter_loyalty(perm)
    g.board.append(perm)
    g.havengul_creature = perm
    g.m["havengul_returns"] += 1
    run_etb(g, perm)


def havengul_end_step(g, due=False):
    """Havengul Laboratory: "{T}: Add {C}. {4}, {T}: Investigate." (Scryfall,
    2026-10-06; §0z112.) AT THE END STEP, ON MANA THE TURN LEFT -- the
    Shigeki and Burnished Hart policy (§0z85). It ran in the UPKEEP, before
    the main phase, so it spent four of every turn's mana on a Clue ahead of
    the deck's spells, and never tapped the land its {T} names: the land
    ablation measured the card at -0.058 against a Swamp at T20.

    The land taps FIRST, so its own {C} cannot pay for it. The transform to
    Havengul Mystery is modelled since §0z274 (`havengul_transform`, read
    at the top of this step; the Mystery has no investigate). Before it,
    the transform was NOT MODELLED, so neither was the Mystery's "{T}, Pay
    1 life: Add {B}"; the deck module lists the Laboratory as {C}, and
    `mana_units` reads the Mystery's {B}. `havengul_at="upkeep"` restores the old
    timing."""
    if g.cfg.get("havengul_at", "end") != "end":
        return
    if due:
        face = next((p for p in g.board if p.card.name == HAVENGUL), None)
        if face is not None and havengul_sync(g) is not face:
            g.m["havengul_transform_due"] += 1    # the reach
            havengul_transform(g, face)           # §0z274
    lab = next((p for p in g.board if not p.tapped and p.card.name
                == HAVENGUL and p is not havengul_sync(g)), None)
    if lab is None:
        return
    lab.tapped = True
    if affordable(g, {"gen": 4}) and pay(g, {"gen": 4}):
        make_token(g, "Clue")
        g.m["havengul_clues"] += 1
    else:
        lab.tapped = False


def on_board(g, perm) -> bool:
    """Is THIS permanent on the battlefield -- by identity. `Board`'s `in`
    also takes an EQUAL one, and two animated Clue tokens are equal
    (§0z273, §0z274)."""
    return any(q is perm for q in g.board)


CYBERDRIVE = "Cyberdrive Awakener"
ANIMATED_KINDS = ("Treasure", "Clue", "Food", "Powerstone")


def cyberdrive_now(g) -> bool:
    """The turn Cyberdrive Awakener entered, with it on the battlefield."""
    return g.has(CYBERDRIVE) and g.turn == getattr(g, "cyberdrive_turn", -1)


def cyberdrive_animate(g) -> list:
    """CYBERDRIVE AWAKENER's ETB (§0z273; Scryfall 2026-11-27): "When this
    creature enters, each noncreature artifact you control becomes a 4/4
    artifact creature until end of turn." The TOKENS that can attack, as
    real 4/4 artifact creature attackers for this combat: those under your
    control since the turn began (`tokens_at_start`; one made this turn is
    summoning sick) and untapped. Taken out of their piles while they are
    creatures, so `artifact_count` is unchanged. A POLICY, said: they
    attack, all of them, past the hold-back -- they stop being creatures at
    end of turn, so they guard nothing on the pod's turns, and a token that
    dies is a payoff (Disciple, Marionette, Nightblade). The REAL
    noncreature artifacts are animated too and stay home -- a mana base is
    not sent into blockers (a floor). Returns the attackers."""
    out = []
    for kind in ANIMATED_KINDS:
        tapped = (g.treasures_tapped if kind == "Treasure" else
                  g.powerstones_tapped if kind == "Powerstone" else 0)
        k = max(0, min(g.tokens[kind], g.tokens_at_start.get(kind, 0))
                - tapped)
        if k <= 0:
            continue
        g.tokens[kind] -= k
        for _ in range(k):
            perm = Permanent(card=Card(name=f"{kind} token",
                                       types=frozenset({"Artifact",
                                                        "Creature"}),
                                       power=4, toughness=4),
                             sick=False, is_token=True)
            g.board.append(perm)
            g.animated[id(perm)] = (perm, kind)
            out.append(perm)
    g.m["cyberdrive_animated"] += len(out)
    return out


def cyberdrive_revert(g, animated) -> None:
    """End of the animation: a survivor is a token of its pile again (a
    Treasure or Powerstone that attacked is TAPPED -- no mana until your
    untap); one that died left as an artifact going to the graveyard
    (`_artifacts_left`: Disciple, Marionette; Nightblade heard its death in
    `on_creature_death`)."""
    for perm in animated:
        _, kind = g.animated.pop(id(perm))
        if on_board(g, perm):
            g.board.remove(perm)
            g.tokens[kind] += 1
            if perm.tapped and kind == "Treasure":
                g.treasures_tapped += 1
            elif perm.tapped and kind == "Powerstone":
                g.powerstones_tapped += 1
        else:
            g.m["cyberdrive_animated_died"] += 1
            _artifacts_left(g, 1)
            if kind == "Clue":
                teysa_clue_died(g)


def combat(g):
    """The module's entry point, kept for its callers: combat is
    `engine.BaseGame.combat` through this engine's hooks (§0z328)."""
    g.combat()


def activations(g):
    """Post-main sinks: the blink loop, Time Sieve, and Clues.

    EPHEMERATE USED TO BE CAST HERE and never was: `main_phase` runs twice
    before this and is greedy on priority, so it always took the card first.
    The cast now lives in `main_phase` like every other spell, gated on Tivit
    actually being on the battlefield, and the effect in `resolve()`. This
    block additionally gated on `commander_cast` rather than on Tivit being
    present, which would have thrown the card away after a wipe.
    """
    greaves_step(g)                  # sorcery speed, §0z216
    deadeye_loop(g)
    if g.result is not None:
        return
    greaves_step(g)                  # re-equip after Deadeye's blinks

    time_sieve(g)
    if g.result is not None:
        return

    greaves_step(g)
    walker_step(g)                   # Dyfed / Venser, §0z74
    if g.result is not None:
        return

    crack_clues(g, 3)
    greaves_step(g)                  # the last sorcery-speed point


def make_powerstones(g, n) -> int:
    """Dyfed's +1: "Create two TAPPED Powerstone tokens." Anointed
    Procession doubles them (the third token path, and it is said here as it
    is in the other two -- §0z4); Academy Manufactor does NOT, because a
    Powerstone is not a Clue, Food or Treasure. Every creation fires
    `on_tokens_created`, so Mirkwood Bats and Kambal see them."""
    if g.has("Anointed Procession"):
        n *= 2
    g.tokens["Powerstone"] += n
    g.powerstones_tapped += n            # they enter tapped
    g.m["powerstones_made"] += n
    g.m["artifacts_made"] += n
    on_tokens_created(g, n + extra_thopter(g, tapped=True))
    return n


def walker_step(g) -> None:
    """Tivit's two walkers (§0z74), once each per turn, at sorcery speed
    in the postcombat main phase -- after Time Sieve has had its tap.

    DYFED, THE GUIDING HAND (loyalty 4). THE POLICY, SAID OUT LOUD:
      -1  untap a Time Sieve that was tapped this turn, when five more
          artifacts can pay for it: a SECOND extra turn. Taken first.
      -6  when loyalty allows and Time Sieve is neither in play nor in hand:
          it goes onto the battlefield (else the best artifact by priority).
      +1  otherwise: two tapped Powerstones.
    Untapping anything but the Sieve (a signet, the artifact lands) is not
    modelled -- a mana ability's worth -- which is a floor.

    VENSER, VISIONARY TRAVELER (loyalty 4): +1 on Tivit whenever Tivit is on
    the battlefield (it returns at end step, a fresh dilemma); +1 with no
    target otherwise. The -2 ("for each opponent, return up to one target
    nonland permanent that player controls to its owner's hand", §0z347)
    when `venser_minus` says (`venser_bounces`). Blinking another ETB
    creature when Tivit is absent is not modelled -- a floor."""
    for perm in [p for p in g.board if p.card.name == "Dyfed, the Guiding Hand"]:
        if not walker_ready(g, perm):
            continue
        sieve = next((p for p in g.board if p.card.name == "Time Sieve"), None)
        fuel = sum(g.tokens.values()) + len(sieve_real_fuel(g))
        in_hand = any(c.name == "Time Sieve" for c in g.hand)
        if sieve is not None and sieve.tapped and fuel >= 5 \
                and perm.counters >= 1:
            perm.counters -= 1
            sieve.tapped = False
            g.m["dyfed_untaps"] += 1
            walker_dies_at_zero(g, perm)
            time_sieve(g)
            if g.result is not None:
                return
            continue
        if perm.counters >= 6 and sieve is None and not in_hand:
            pool = [c for c in g.library if "Artifact" in c.types
                    and not c.is_land]
            if pool:
                pick = next((c for c in pool if c.name == "Time Sieve"),
                            max(pool, key=lambda c: c.priority))
                remove_card(g.library, pick)
                crn_shuffle(g, "dyfed_search", g.library)
                perm.counters -= 6
                g.m["dyfed_tutors"] += 1
                q = Permanent(card=pick, sick=not pick.haste)
                enter_loyalty(q)
                g.board.append(q)
                run_etb(g, q)
                walker_dies_at_zero(g, perm)
                continue
        perm.counters += 1
        make_powerstones(g, 2)
        if g.result is not None:
            return
    for perm in [p for p in g.board
                 if p.card.name == "Venser, Visionary Traveler"]:
        if not walker_ready(g, perm):
            continue
        if perm.counters >= 2 and venser_bounces(g):
            perm.counters -= 2
            g.m["venser_minus"] += 1
            for o in OPP.living(g):
                g.m["venser_bounced"] += OPP.bounce_one(g, o)
            walker_dies_at_zero(g, perm)
            continue
        perm.counters += 1
        if g.has("Tivit, Seller of Secrets") and not g.venser_return:
            if greaves_blocks(g, "Venser, Visionary Traveler"):
                g.m["greaves_blinks_refused"] += 1   # shroud: not a target
                continue
            for p in g.board:                    # exiled: Greaves falls off
                if p.card is g.commander:
                    AT.lost(g, p)
            g.venser_return = True
            g.m["venser_exiles"] += 1


def venser_bounces(g) -> bool:
    """THE PILOT'S RULE for Venser's -2 instead of the +1 (`venser_minus`,
    §0z347): "complete" (the default), when an opponent has out a card
    its combo needs (`pod_wins.hot`), or when Tivit is not there to
    blink and there is something to return; "idle", only without Tivit;
    "off", never."""
    policy = g.cfg.get("venser_minus", "complete")
    if policy == "off":
        return False
    foes = OPP.living(g)
    if not g.has("Tivit, Seller of Secrets"):
        return any(OPP.bounce_target(g, o) for o in foes)
    if policy == "idle":
        return False
    return any(OPP.bounce_target(g, o, combo_only=True) is not None
               for o in foes)


def bats_sacrificed(g, n) -> None:
    """Mirkwood Bats: "Whenever you create or sacrifice a token, each
    opponent loses 1 life." """
    if n > 0:
        dmg = 1.0 * n * OPP.pod_size(g)
        g.deal_pod_damage(dmg)
        g.m["token_drain"] += dmg
        g.m["bats_sacrificed"] += 1
        if g.result == "win":
            g.m["win_route"] = ROUTE_DRAIN


def sacrifice_thopters(g, perms) -> int:
    """Thopter tokens to Time Sieve (§0z381): each is a creature token dying
    (Nightblade), an artifact going to the graveyard (Disciple, Marionette)
    and a token SACRIFICED, which Mirkwood Bats hears."""
    for p in perms:
        g.board.remove(p)
        g.on_creature_death(1, p)
    n = len(perms)
    if n and g.has("Mirkwood Bats"):
        dmg = 1.0 * n * OPP.pod_size(g)
        g.deal_pod_damage(dmg)
        g.m["token_drain"] += dmg
        if g.result == "win":
            g.m["win_route"] = ROUTE_DRAIN
    g.m["sieve_thopters"] += n
    return n


def _sacrifice_five(g) -> bool:
    """Pay Time Sieve's "Sacrifice five artifacts" out of the token piles.

    Clues and Food go before Treasures: a Treasure is mana and the other two
    are not, so spending them first is what a pilot does. REAL artifacts
    make up a shortfall only, and only as `sieve_real_fuel` allows (§0z71):
    until then Sol Ring, the signets and the artifact lands were never fuel,
    the conservative direction item 8c named.
    """
    real = sieve_real_fuel(g)
    # Thopters are artifact tokens (§0z381): after the piles, a shortfall
    # only, a 2/2 flier being worth more than a Clue; before real artifacts.
    thopters = [p for p in g.board if p.card.name == THOPTER]
    if sum(g.tokens.values()) + len(thopters) + len(real) < 5:
        return False
    need = 5
    # Powerstones (§0z74) go after Clues and before Treasures: restricted
    # mana is worth less than any-colour mana, more than a Clue's {2} draw.
    # Tapped ones first -- a tapped Powerstone has already made its mana.
    for kind in ("Food", "Clue", "Powerstone", "Treasure"):
        gone = sacrifice_tokens(g, kind, min(need, g.tokens[kind]))
        if kind == "Powerstone":
            g.powerstones_tapped = max(0, g.powerstones_tapped - gone)
        need -= gone
        if need <= 0:
            return True
    if thopters:
        need -= sacrifice_thopters(g, thopters[:need])
        if need <= 0:
            return True
    # Short of five tokens: real artifacts, only as many as needed (§0z71).
    sacrifice_real_artifacts(g, real[:need])
    return True


def time_sieve(g):
    """Time Sieve: "{T}, Sacrifice five artifacts: Take an extra turn after
    this one."

    THE COST IS A TAP OF TIME SIEVE ITSELF, so the ability is ONCE PER TURN --
    and that is the whole card. This used to run up to `sieve_cap` (10) times in
    a single turn and, on reaching the cap, declare the game won. Neither half
    was right: ten activations a turn is nine more than the card allows, and the
    cap was almost never reachable anyway (it needs fifty tokens in one window),
    so what the card actually did in nearly every game was grant one or two
    extra turns that the engine then threw away or actively punished. See
    `simulate` for the other two halves of the bug.

    Once per turn is not a limitation on the loop -- it IS the loop. Time Sieve
    untaps every turn, including on the extra turn it just bought, so one
    activation per turn chained is unbounded:

        Tivit attacks -> dilemma -> 5 votes -> 5 artifact tokens
        -> sacrifice them to Time Sieve -> extra turn
        -> untap, Tivit attacks again -> repeat

    In a four-player game that is exactly five tokens for exactly five
    artifacts, with nothing to spare, which is why the pair is a two-card
    engine and neither half is anything without the other.

    Artifacts have no summoning sickness, so the {T} is live the turn Time Sieve
    lands; only `tapped` gates it.
    """
    if not g.has("Time Sieve"):
        return
    sieve = next((p for p in g.board
                  if p.card.name == "Time Sieve" and not p.tapped), None)
    if sieve is None:
        return
    if not _sacrifice_five(g):
        return
    sieve.tapped = True
    g.extra_turns += 1
    g.m["extra_turns"] += 1
    g.m["sieve_activations"] += 1
    # A6 (§0z221): a held answer in response -- the extra turn is already
    # paid for and comes; the Sieve is what it can stop next time.
    OPP.held_answer_window(g, "combo", pieces=(sieve,))


def take_turn(g, extra=False):
    """The module's entry point, kept for its callers: the turn itself is
    `engine.BaseGame.take_turn` (§0z328)."""
    g.take_turn(extra)


def pod_round(g):
    """The three opponents' turns, as the one block every engine runs (§0z30):
    `opponents.pod_phase`."""
    if g.cfg.get("opponents", True):
        g.m["pod_rounds"] += 1
        OPP.pod_phase(g)


def play_round(g, played, budget):
    """One round: your turn, the extra turns it bought, then the pod's round.
    Returns the new horizon count. `simulate`, `test_time_sieve` and
    `diag_time_sieve` all drive the game through this, so the order lives in
    one place (§0z30's lesson).

    CR 500.7: an extra turn is added DIRECTLY AFTER the turn that made it, so
    the opponents act after the whole chain, on the board the LAST extra turn
    left (§0z176). The pod's round used to come between your turn and its
    extra turns -- its removal and its kills got a look at your board
    before the turns you had just bought. Lorehold was fixed for the same
    thing in §0z153; §0z116's table said this engine already took them this
    way, and it did not. No switch since Stage 3.4 (§0z335)."""
    take_turn(g)
    played += 1
    if g.result is not None:
        return played
    played = take_extra_turns(g, played, budget)
    if g.result is None:
        pod_round(g)
    return played


def take_extra_turns(g, played, budget):
    """Spend `g.extra_turns`. Returns the new turn count against the horizon.

    Extra turns are REAL turns. Until §0z86 they also counted against the
    horizon, "so a deck cannot buy turns the other engines do not get" -- but
    lorehold's never did, so the horizon meant rounds in one engine and your
    turns in the other. It counts rounds now (`horizon_counts`), and the
    chain is bounded by `extra_turns_round_cap` instead.

    THE CHAIN USED TO BE CUT. `g.extra_turns` was zeroed before the loop and
    never re-read, so an extra turn generated DURING an extra turn was silently
    discarded -- and one extra turn per real turn is exactly what Time Sieve
    grants, so the card's whole loop was truncated to a single step every time.
    Combined with the pod round each extra turn used to hand out (see
    `take_turn`), Time Sieve bought one turn and paid a full round of opponents
    for it.

    Chained, Tivit + Time Sieve is unbounded: Tivit's attack trigger is five
    votes in a four-player pod, which is exactly the five artifacts the Sieve
    eats, and the Sieve untaps on the turn it bought (502.3): the chain is the
    rule, with no switch since Stage 3.4 (§0z335). The bound is
    `extra_turns_round_cap` a round (or the horizon, under
    `horizon_counts="turns"`).

    THIS LIVES IN A FUNCTION so `simulate`, `test_time_sieve.py` and
    `diag_time_sieve.py` cannot disagree about it. They each had their own copy
    of the loop for about an hour, and the test's copy silently failed to record
    `sieve_chain_max` -- which is a small version of exactly the bug this
    function exists to fix.
    """
    cfg = g.cfg
    # THE HORIZON COUNTS ROUNDS (§0z86), as lorehold's always has: an extra
    # turn is not a round and does not spend one. `horizon_counts="turns"`
    # is the old rule, where it did -- which made T10 and T20 mean different
    # things in the two engines that take extra turns. With rounds, the chain
    # needs its own bound: `extra_turns_round_cap` (40) a round, far past the
    # point where a real chain has won.
    rounds = cfg.get("horizon_counts", "rounds") == "rounds"
    cap = cfg.get("extra_turns_round_cap", 40)
    chain = 0
    while (g.extra_turns > 0 and g.result is None
           and (chain < cap if rounds else played < budget)):
        g.extra_turns -= 1
        take_turn(g, extra=True)
        if not rounds:
            played += 1
        chain += 1
    g.extra_turns = 0
    g.m["sieve_chain_max"] = max(g.m["sieve_chain_max"], chain)
    return played


def simulate(deck, commander, cfg, seed):
    return run_game(lambda: TivitGame(deck, commander, cfg, seed),   # §0z328
                    None, cfg, outputs, play_round=play_round)


def outputs(g):
    """`finish` plus tivit's own keys -- one builder for a snapshot (§0z93)
    and for the end of the game."""
    out = finish(g)
    out["final_treasures"] = g.tokens["Treasure"]
    out["final_artifacts"] = g.artifact_count()
    return out


check_tivit_chapters()
