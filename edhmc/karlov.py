"""
edhmc.karlov — a lifegain/drain engine for Karlov of the Ghost Council.

    Karlov of the Ghost Council  {W}{B}  2/2
      Whenever you gain life, put two +1/+1 counters on Karlov.
      {W}{B}, Remove six +1/+1 counters: exile target creature.
                                        [at a pod creature, §0z155]

THE CENTRAL MODELLING FACT
--------------------------
This deck counts TRIGGERS, not life. Gaining 1 life six times is six Karlov
triggers, twelve counters and six Voice of the Blessed counters; gaining 6 life
once is one trigger. Every payoff in the deck keys off the event, so the engine
tracks `gain_life()` calls as first-class and routes every one through a single
`on_lifegain` handler.

WHY THE OPPONENT MODEL MATTERS MORE HERE
----------------------------------------
The true soul sisters — Soul Warden, Soul's Attendant and Auriok Champion —
trigger on EVERY creature entering, including opponents'. Daxos and Elas il-Kor
read "another creature YOU CONTROL", so they see only your side; Suture Priest
sees both but gains life only off yours. Authority of the Consuls, Kambal and
Sunscorch Regent trigger on opponents' actions outright.
So a large share of this deck's engine is driven by the opponents' board and
spell development, which `opponents.py` already models — opponent creature
growth per turn becomes a direct input rather than background detail.

WIN CONDITIONS (five, and they are the deck's identity), by `win_route`
-----------------------------------------------------------------------
  1. Combat and incremental drain (the slow default; stamped at the end of
     the game when nothing else claimed the win, §0z323).
  2. Exquisite Blood + any of Sanguine Bond / Vito / Vizkopa Guildmage /
     Enduring Tenacity / Bloodthirsty Conqueror -- an infinite loop.
     Modelled as an immediate win when both halves are out (`check_combo`).
  3. Felidar Sovereign — win at upkeep with 40 or more life.
  4. Aetherflux Reservoir — pay 50 life, deal 50 to a player.
  5. Exquisite Blood + a "whenever you gain life, each opponent loses"
     card, set off by a lifegain event (`win_by_drain_loop`, §0z90).
"""

from __future__ import annotations


from edhmc.engine import (
    cycle_step, walker_dies_at_zero, cleanup_step, late_land_drop, remove_card,
    BaseGame, drew_from_empty, lookahead_pick, cast_rank, Metrics, Board, Card,
    Permanent, can_pay, spend, play_land, run_etb, engine_cfg,
    choose_mode_cost, lazy_pay_of, largest_x, x_cost, devotion as EN_devotion,
    CRNStreams, crn_random, crn_shuffle, make_rng, pearl_collector_trigger,
    pearl_collector_lifelink, perpetual_lifelink, enter_land,
    after_land_enters, vault_of_the_archangel, vault_active, sun_titan_pick,
    stack_top, tutor_take, land_tax, walker_ready, draw_is_safe, enter_loyalty,
    want_order, turn_knob, run_game)
from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc import attach as AT                    # §0z400
from edhmc import pod_decks as PD
from edhmc import pod_permanents as PP
from edhmc import pod_tricks as TR
from edhmc.decks._evasion import LEGENDARY

# "Whenever an opponent loses life, you gain that much life." TWO cards carry
# this text and they are interchangeable halves of the loop, so the engine must
# read a SET rather than a name -- Bloodthirsty Conqueror is Exquisite Blood on
# a 5/5 flying deathtouch body.
#
# UNTIL §0z90 IT WAS MODELLED AS A COMBO PIECE ONLY -- a FLOOR on both cards,
# held deliberately so the two stayed equal (§0u). Both now carry the general
# clause, in `KarlovGame.on_opponent_lost_life`: every opponent who loses life
# gains you that much, one lifegain EVENT per trigger (its switch removed,
# §0z335).
COMBO_A_CARDS = ("Exquisite Blood", "Bloodthirsty Conqueror")


def has_combo_a(g) -> bool:
    return any(g.has(x) for x in COMBO_A_CARDS)
# Cards that read "whenever you gain life, target opponent loses that much
# life". Each loops with Exquisite Blood on its own, with no mana required.
# Enduring Tenacity is word-for-word Sanguine Bond's trigger on a 4/3 body, so
# it is a fourth combo piece, not merely a drain engine.
COMBO_LOOP = ("Sanguine Bond", "Vito, Thorn of the Dusk Rose",
              "Enduring Tenacity")
COMBO_B = COMBO_LOOP + ("Vizkopa Guildmage",)
# "Whenever you gain life, EACH OPPONENT loses 1 life." With Exquisite Blood
# out this is ALSO an infinite loop, and it was never modelled as one (§0z90):
# you gain life, each opponent loses 1, Blood gains 1 per opponent -- three
# lifegain events -- and each fires every one of these again. It grows, and
# it kills the table. All three are in karlov's list. `exquisite_drain_loop`
# makes them loop partners exactly as COMBO_LOOP's are.
DRAIN_ON_GAIN = ("Cliffhaven Vampire", "Marauding Blight-Priest",
                 "Starscape Cleric",
                 # Candidates, 2026-10-12 (§0z128): the same text, word for
                 # word, so the same loop.
                 "South Wind Avatar", "Epicure of Blood")


def drain_loop_partner(g) -> bool:
    """A DRAIN_ON_GAIN card is on the battlefield, so Exquisite Blood loops
    (§0z90)."""
    return (g.cfg.get("exquisite_drain_loop", True)
            and any(g.has(x) for x in DRAIN_ON_GAIN))


class KarlovGame(BaseGame):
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
        self.karlov_counters = 0
        self.turn = 0
        self.land_drops = 1
        self.land_drops_used = 0
        self.spells_this_turn = 0
        self.made_token_this_turn = False
        self.beast_active = False
        self.stampede_bonus = 0
        self.creature_died_this_turn = False
        self.energy = 0                      # Guide of Souls
        self.life_gained_this_turn = 0.0     # Enlightened Confidant
        self.reservoir_shots = 0             # asked for and not yet fired
        self.exemplar_drew_this_turn = False
        # Default before the first take_turn: the opening hand and every
        # mulligan draw happen before any draw step exists, and the Archive
        # does not double those either.
        self.in_draw_step = False  # Exemplar of Light, once a turn
        self.wind_crystal_used = False       # The Wind Crystal taps to activate
        self.jitte_bound = None              # the Jitte its counters are on (§0z136)
        self.jitte_counters = 0

        cfg.setdefault("shroud_sources",
                       ("Lightning Greaves", "Swiftfoot Boots",
                        "Whispersilk Cloak", "Mother of Runes"))
        # Mother of Runes is a {T} ability on the battlefield, never a card
        # discarded from hand to blank an event (§0z118): she is a shroud
        # source only.
        cfg.setdefault("protection_cards", ())
        self.opponents, self.opp_rolls, self.counter_rolls = OPP.make_pod(cfg, seed)
        OPP.init_life(self)

        self.m = Metrics({
            "damage": 0.0, "drain_damage": 0.0, "combat_damage": 0.0,
            "lifegain_triggers": 0, "life_gained": 0.0,
            # 2026-09-16 proposals (§0z26).
            "archive_life_doubled": 0.0, "archive_extra_draws": 0,
            "karlov_counters": 0, "karlov_exiles": 0,      # §0z155
            "cards_drawn": 0, "spells_cast": 0,
            "mana_spent": 0, "mana_floated": 0, "stranded_mv": 0,
            "turn_lethal": 99, "turn_won": 99, "combo_assembled": 0,
            "removal_eaten": 0, "ae_removal_eaten": 0, "wipes_suffered": 0,
            "countered": 0, "protected": 0, "win_route": 0,
            "cast_test_card": 0, "test_card_turn": 99,
            "test_card_answered": 0, "test_card_removed": 0,
            "test_card_countered": 0,
            "heliod_counters": 0, "heliod_animated": 0,
            "guide_triggers": 0, "guide_pumps": 0,
            "tenacity_returns": 0, "crystal_activations": 0,
            "crystal_doubled": 0.0, "offspring_paid": 0,
            "lifelink_grants": 0,
            "loss_route": 0,
            # Exquisite Blood's general clause and the drain loop (§0z90).
            "exquisite_gains": 0, "drain_loop_wins": 0,
            # Reality Fracture candidates, 2026-09-20 (preview text).
            "liliana_triggers": 0, "edgar_triggers": 0,
            "extort_triggers": 0, "confidant_cards": 0,
            "confidant_life_lost": 0.0,
            # Bolas's Citadel. Initialised here rather than created on first
            # use, because `experiment.analyse` reads the SAME metric off both
            # branches and the A branch never has the card: a counter that
            # only exists when it fires raises KeyError on the paired read.
            "citadel_casts": 0, "citadel_life_spent": 0.0,
            "citadel_lands": 0, "citadel_drains": 0,
            # §0z160: the windows, the ways past the top, and X = 0.
            "citadel_skips_top": 0, "citadel_skips_necro": 0,
            "citadel_skips_konrad": 0, "citadel_spins": 0,
            "citadel_pod_casts": 0, "citadel_wipe_held": 0,
            "citadel_x0_held": 0, "debt_x0": 0,
            "x_spells_paid": 0, "debt_x_casts": 0, "debt_x": 0, "citadel_skips_tutor": 0,
            "citadel_stop_land": 0, "citadel_stop_floor": 0,
            "citadel_stop_library": 0,
            # Candidates, 2026-10-12 (§0z128).
            "southwind_drains": 0, "southwind_death_gains": 0,
            "epicure_drains": 0, "bonds_triggers": 0,
            "orchard_spirits": 0, "orchard_idle_taps": 0,
            "specialist_tokens": 0,
            # Item 24, change 0: blind cards made live.
            "sun_titan_returns": 0, "soulmender_taps": 0,
            "reclamation_returns": 0, "reclamation_life_paid": 0,
            "jitte_equips": 0, "equips": 0, "haste_given": 0, "jitte_counters": 0, "jitte_life_events": 0,
            # Item 24, change 4: selection and tutors.
            "top_spins": 0, "top_spins_upkeep": 0, "tutored": 0,
            # §0z400: the lines the text audit found unplayed.
            "kalitas_zombies": 0, "kalitas_sacs": 0, "sorin_vampires": 0,
            "sorin_emblems": 0, "sorin_emblem_sacs": 0, "fountain_draws": 0,
            "jitte_pumps": 0, "jitte_block_counters": 0, "shizo_fears": 0,
            "palace_counters": 0, "austere_other_modes": 0,
            "farewell_yards": 0, "deluge_shrunk": 0, "well_cards": 0,
            "reservoir_shots": 0,                       # §0z410
        })
        self.top_turn = 0
        self.top_known = ()             # ids a spin put on top, §0z382
        # Bolas's Citadel (§0z160): the life this turn began at (the all-in
        # policy reads it), the spells cast on the pod's turn (Aetherflux and
        # the counter roll's slot), and Necropotence's face-down cards, which
        # reach your hand at the beginning of your next end step.
        self.turn_life = 0.0
        self.pod_spells = 0
        self.necro_exiled = []
        self.damage_by_turn = []
        # §0z400: what lasts past the call that made it.
        self.sorin_buff = None       # (turn, ids): Solemn Visitor's +1
        self.sorin_emblem = False    # ... and his -6
        self.jitte_pump = None       # (turn, id, counters): +2/+2 each
        self.jitte_struck = None     # the holder that attacked this combat
        self.deluge_shrink = None    # (turn, X, ids): Toxic Deluge's -X/-X

    # -- helpers -------------------------------------------------------------

    def want_tier(self, card) -> int:
        """ITEM 24 CHANGE 4: the want order's tier for this deck. 2 for the
        missing half of the loop -- Exquisite Blood (or Conqueror) when a
        partner is on the battlefield or in hand and no Blood is, or a
        partner (COMBO_B, and DRAIN_ON_GAIN while `exquisite_drain_loop`)
        when a Blood is and no partner is. A half with neither present is
        tier 0: its `priority` (9.5 for Blood and Bond) already ranks it."""
        held = [p.card.name for p in self.board] + [c.name for c in self.hand]
        partners = COMBO_B + (DRAIN_ON_GAIN
                              if self.cfg.get("exquisite_drain_loop", True)
                              else ())
        have_a = any(n in COMBO_A_CARDS for n in held)
        have_b = any(n in partners for n in held)
        if card.name in COMBO_A_CARDS:
            return 2 if have_b and not have_a else 0
        if card.name in partners:
            return 2 if have_a and not have_b else 0
        return 0

    # YOUR COMBAT, READ BEFORE IT (§0z189). `combat` starts from this list and
    # sets `combat_declared` before its hold-back, and the untap step clears
    # it, so `opponents.planned_attack` reads main phase 1's crack-back with
    # these attackers tapped -- the board the pod's turns will see.
    combat_declared = True

    def lifelink_of(self, perm):
        """The pilot's lifelink read (`opponents.lifelink_of`, §0z201): the
        same test as `has_lifelink`, which combat applies minus its
        one-turn grants."""
        return has_lifelink(self, perm)

    def planned_attackers(self) -> list:
        """The creatures `combat` would attack with, before the hold-back."""
        return [p for p in self.board if may_attack(self, p)]

    def pod_upkeep(self, i: int) -> None:
        """Opponent `i`'s upkeep (§0z179): Ginger, Queen of Sweets' "at the
        beginning of EACH upkeep, if you're the monarch" -- one token, while
        you still hold the crown, where the old round made three before the
        pod could take it.

        EXEMPLAR OF LIGHT's draw "triggers only once each turn" -- each
        opponent's turn is a turn (§0z323): its flag was reset only on yours,
        so one draw a ROUND."""
        self.exemplar_drew_this_turn = False
        self.pod_spells = 0         # "spells you've cast this turn", §0z400
        if self.sorin_emblem:
            sorin_edict(self, self.opponents[i])
        if seat_pod(self):
            gingerbrute_tokens(self, 1)

    def pod_main(self, i: int) -> None:
        """Opponent `i`'s main phase (§0z179): its land drop, creatures and
        spells, which this deck taxes (`seat_activity`)."""
        if seat_pod(self):
            seat_activity(self, i)

    def on_pod_bodies_entered(self, o, n: int) -> None:
        """`opponents.bodies_entered`: `n` of `o`'s bodies entered -- read
        only under `karlov_pod_events` (queue item 54)."""
        pod_bodies_entered(self, o, n)

    def on_pod_cast(self, o, what: str, piece) -> None:
        """`opponents.pod_cast`: `o` cast a spell of kind `what` -- read only
        under `karlov_pod_events` (queue item 54)."""
        pod_spell_cast(self, o, what, piece)

    def on_pod_lands_entered(self, o, n: int) -> None:
        """`opponents.pod_gift`: your removal gave `o` `n` lands, which
        entered under its control -- Polluted Bonds hears them, only under
        `pod_land_counts` (queue item 56, §0z284)."""
        if OPP.pod_land_counts_on(self) and self.has("Polluted Bonds"):
            self.m["bonds_pod_reads"] += 1
            bonds_drain(self, o, int(n))

    def pod_pieces_window(self) -> None:
        """`pod_wins.stopped`'s optional hook: an answer on top of the
        library, cast through Bolas's Citadel at a piece of the loop an
        opponent is going off with (§0z160, `citadel_pod_window`). No-op
        without the Citadel."""
        citadel_pod_window(self, "pieces")

    def pay_from(self, cost, units, idx):
        """`spend`, through `spend_lg`: a Pristine Talisman tapped for the
        payment gains its life, a Forbidden Orchard gives its Spirit
        (`BaseGame.pay`, Stage 2.3, §0z328)."""
        spend_lg(self, idx, units)

    def response_pay(self, cost, dry=False, now=False) -> bool:
        """Pay `cost` with the mana you held up through the pod's turn
        (item 24 change 3, §0z134; `opponents.respond`). `dry` only asks
        whether it could be paid. ONLY called under `pod_responses`."""
        return self.can_afford(cost) if dry else pay_cost(self, cost)

    def response_cast(self, card) -> None:
        """`opponents._cast_response`'s hook (§0z323): an instant you cast
        as a response -- on the pod's turn, or on yours to an event -- is a
        spell you CAST, so "whenever you cast a spell" fires: Aetherflux
        Reservoir's life (counting the spells of THAT turn, as
        `citadel_pod_window` counts its own) and extort. They never did; no
        switch since Stage 3.4 (§0z335, 601.2)."""
        if self.result is not None:
            return
        if getattr(self, "my_turn", False):
            self.spells_this_turn += 1
            cast_triggers(self, card)
            return
        own = self.spells_this_turn
        self.pod_spells += 1
        self.spells_this_turn = self.pod_spells
        try:
            cast_triggers(self, card)
        finally:
            self.spells_this_turn = own

    def power_of(self, perm):
        base = perm.card.power + perm.counters
        if perm.card is self.commander:
            base += self.karlov_counters
        # "As long as you have 30 or more life, this creature gets +5/+5 and
        # has flying." A 1/1 for {W} is a 6/6 for most of a game this deck wins.
        if perm.card.name == "Serra Ascendant" and self.your_life >= 30:
            base += 5
        # SORIN, SOLEMN VISITOR's +1: "Until your next turn, creatures you
        # control get +1/+0 and gain lifelink." `combat` reads its lifelink as
        # though the +1 is used every turn (WALKERS_WITHOUT_LOYALTY); the
        # +1/+0 is the same activation, read the same way (§0z151).
        if sorin_buffed(self, perm) and self.cfg.get("sorin_power", True):
            base += 1
        return base + self.until_end_of_turn(perm)

    def until_end_of_turn(self, perm) -> int:
        """The Jitte's "+2/+2 until end of turn" and Toxic Deluge's "-X/-X
        until end of turn" (§0z400): over before the pod's turns."""
        if self.in_pod_phase or not getattr(self, "my_turn", True):
            return 0
        n = 0
        pump = self.jitte_pump
        if pump and pump[0] == self.turn and pump[1] == id(perm):
            n += 2 * pump[2]
        shrink = self.deluge_shrink
        if shrink and shrink[0] == self.turn and id(perm) in shrink[2]:
            n -= shrink[1]
        return n

    def toughness_of(self, perm):
        base = perm.card.toughness + perm.counters
        # KARLOV's "+1/+1 counters" are +1/+1 (122.1a), held in
        # `karlov_counters`; power_of added them and this did not, so a
        # Karlov with ten counters fought, blocked and was previewed as a
        # 12/2 (§0z323; no switch since Stage 3.4, §0z335).
        if perm.card is self.commander:
            base += self.karlov_counters
        if perm.card.name == "Serra Ascendant" and self.your_life >= 30:
            base += 5
        if perm.card.name == "Daxos, Blessed by the Sun":
            base += daxos_toughness(self)
        return base + self.until_end_of_turn(perm)

    def blockers_dealt(self, perms):
        """Umezawa's Jitte: "Whenever equipped creature deals combat damage,
        put two charge counters" -- a blocker's too (§0z400). Only counted:
        they are spent once the pod's round is over."""
        holder = jitte_holder(self)
        if holder is not None and any(p is holder for p in perms):
            jitte_charge(self)
            self.m["jitte_block_counters"] += 2

    def card_binned(self, card):
        """Syr Konrad: a creature card "put into a graveyard from anywhere
        other than the battlefield", by the pod's doing (§0z400)."""
        konrad_card(self, card)

    def card_left_yard(self, card):
        """Syr Konrad: "a creature card leaves your graveyard" (§0z400)."""
        konrad_card(self, card)

    def exile_instead(self, o, gone) -> list:
        """Kalitas, Traitor of Ghet: "If a nontoken creature an opponent
        controls would die, instead exile that card and create a 2/2 black
        Zombie creature token." (§0z400: a token body has no card.)"""
        if not self.has("Kalitas, Traitor of Ghet") \
                or not self.cfg.get("kalitas_text", True):
            return []
        taken = [b for b in gone if b.cmdr or b.card is not None
                 and b.card.kind != "token"]
        if taken:
            self.make_tokens(len(taken), 2, 2, "Zombie")
            self.m["kalitas_zombies"] += len(taken)
        return taken

    def play_card_trigger(self, card):
        """Lands with an ETB lifegain clause — Radiant Fountain's 2 life.

        `engine.play_land` routes lands through `run_etb`, which dispatches on
        `card.script` only and never reads `card.lifegain`, so without this
        hook the field is silently dropped and Radiant Fountain gains nothing.
        """
        if card.is_land and card.lifegain:
            gain_life(self, card.lifegain)

    def make_tokens(self, n, p, t, subtype="", tapped=False):
        # Flying from the generated FLYING_TOKENS, as rendmaw's does. This
        # method had no caller until Benevolent Offering (§0z56), so the
        # flag it never set had never mattered.
        from edhmc.decks._evasion import FLYING_TOKENS
        for _ in range(int(n)):
            tok = Card(name=f"{subtype or 'Token'} token",
                       types=frozenset({"Creature"}), power=p, toughness=t,
                       flying=subtype in FLYING_TOKENS)
            perm = Permanent(card=tok, tapped=tapped, sick=True, is_token=True)
            self.board.append(perm)
            creature_entered(self, mine=True, entering=perm)

    def draw(self, n=1):
        # ALHAMMARRET'S ARCHIVE: "If you would draw a card EXCEPT THE FIRST ONE
        # YOU DRAW IN EACH OF YOUR DRAW STEPS, draw two cards instead."
        #
        # THE EXCEPTION IS THE WHOLE DIFFICULTY and it is why this is not a
        # flat doubler. `drew_in_draw_step` is set by take_turn around the one
        # draw that IS the draw step; every other draw all turn -- Phyrexian
        # Arena, Necropotence, Well of Lost Dreams, Dawn of Hope -- is doubled.
        # Modelling it as "double everything" would overstate the card by
        # exactly one card a turn, every turn, which over a 12-turn game is
        # larger than most cards' entire measured value.
        arch = self.has("Alhammarret's Archive")
        for _ in range(n):
            if not self.library:
                drew_from_empty(self)          # 704.5b, queued item 17
                return
            self.hand.append(self.library.pop())
            self.m["cards_drawn"] += 1
            if arch and not self.in_draw_step:
                # "draw two cards instead" is two DRAWS, so the second one
                # off an empty library loses exactly as the first would.
                if not self.library:
                    drew_from_empty(self)
                    return
                self.hand.append(self.library.pop())
                self.m["cards_drawn"] += 1
                self.m["archive_extra_draws"] += 1

    def on_opponent_lost_life(self, o, loss):
        """Exquisite Blood and Bloodthirsty Conqueror: "Whenever an opponent
        loses life, you gain that much life." (Scryfall, both, 2026-09-30.)

        The optional protocol hook `opponents.lost_life` calls once per
        opponent per event (§0z90). Each copy of the text is its own trigger,
        so two of them gain twice, as two EVENTS -- which is what every
        lifegain payoff in this deck counts. A loop partner on the
        battlefield normally wins inside `gain_life` first; until §0z323 the
        COMBO_LOOP branch dealt its damage before declaring the loop, so the
        loop DID get here, recursing (`loop_before_damage`).
        """
        for name in COMBO_A_CARDS:
            for _ in range(self.count(name)):
                if self.result is not None:
                    return
                self.m["exquisite_gains"] += 1
                gain_life(self, loss)

    def on_pod_creature_deaths(self, o, n):
        """`n` of opponent `o`'s creatures died. Texts verified 2026-10-13:

          Blood Artist          "this creature or ANOTHER creature dies":
                                any player's -- a drain, two events.
          Syr Konrad, the Grim  "Whenever ANOTHER creature dies ... deals 1
                                damage to each opponent" -- any player's.
          Slaughter Specialist  "Whenever a creature an opponent controls
                                dies, put a +1/+1 counter on this creature"
                                (catalog; the clause its PARTLY note names).

        Kalitas's replacement is `exile_instead`: what it takes never
        reaches here."""
        for _ in range(int(n)):
            for _ in range(self.count("Blood Artist")):
                drain(self, 1)
                self.m["artist_pod_drains"] += 1
            for _ in range(self.count("Syr Konrad, the Grim")):
                konrad_damage(self)
                self.m["konrad_pod_triggers"] += 1
        for p in self.board:
            if p.card.name == "Slaughter Specialist":
                p.counters += int(n)
                self.m["specialist_counters"] += int(n)

    def on_creature_death(self, n=1, perm=None):
        self.creature_died_this_turn = True
        # SELENIA, THE CURSED HEART (§0z74): "When Selenia dies, create ...
        # Selenia's Curse attached to target opponent." Once per permanent,
        # outside any per-death loop. `opponents.curse_opponent` holds the
        # legend rule and the targeting policy for every engine.
        if perm is not None and perm.card.name == "Selenia, the Cursed Heart" \
                and not perm.is_token:
            OPP.curse_opponent(self)
        # EDGAR, ANCIENT BLOODLORD (Reality Fracture, preview text
        # 2026-09-20): "Whenever ANOTHER creature or planeswalker you control
        # dies, you gain 1 life."
        #
        # ANOTHER, so Edgar dying to the same wrath that kills the rest does
        # not trigger off himself -- `perm` is the permanent that died and is
        # excluded by name. In a deck whose payoffs count lifegain EVENTS
        # rather than life, a wrath becomes a pile of Karlov counters, which
        # is the argument for the card and the reason it is worth the slot
        # only in a pod that actually wraths.
        #
        # NOT MODELLED: "{2}, Sacrifice another creature or planeswalker: put
        # a +1/+1 counter on Edgar, he gains menace." This engine has no sac
        # outlet policy and menace is not blocked-around here, so the
        # activated half is a FLOOR. Named, not hidden.
        if OPP.watching(self, "Edgar, Ancient Bloodlord", perm, another=True):
            for _ in range(int(n)):
                gain_life(self, 1)
                self.m["edgar_triggers"] += 1
        # Enduring Tenacity: "When this dies, IF IT WAS A CREATURE, return it to
        # the battlefield under its owner's control. It's an enchantment." So it
        # survives the first wrath, keeps its lifegain trigger, and can never do
        # it a second time — it is no longer a creature to die as one.
        if perm is not None and perm.card.name == "Enduring Tenacity" \
                and perm.card.is_creature:
            glimmer = EN.turned(Card(name="Enduring Tenacity",
                                     types=frozenset({"Enchantment"}),
                                     cost=dict(perm.card.cost),
                                     priority=perm.card.priority,
                                     threat=perm.card.threat), perm.card)
            self.board.append(Permanent(card=glimmer, sick=False))
            self.m["tenacity_returns"] += 1
            konrad_card(self, perm.card)    # it left your graveyard, §0z400
        # SOUTH WIND AVATAR (candidate, 2026-10-12, §0z128): "Whenever ANOTHER
        # creature you control dies, you gain life equal to its toughness."
        # Look-back for whether it triggers (a wipe that kills the Avatar too
        # still pays for the rest); the amount is the dying permanent's
        # toughness as it last existed, counters included. Every caller
        # passes the one permanent that died, so `perm` None pays nothing.
        if perm is not None:
            for _ in range(OPP.watching(self, "South Wind Avatar", perm,
                                        another=True)):
                gain_life(self, self.toughness_of(perm))
                self.m["southwind_death_gains"] += 1
        for _ in range(n):
            # "target player loses 1 life and you gain 1 life" — a real drain.
            # LOOK-BACK (CR 603.10a, §0z76): each source counts if it is on
            # the battlefield, died earlier in the same wipe, or is the
            # creature dying -- unless its text says ANOTHER. Oracle wording
            # verified 2026-09-29.
            if OPP.watching(self, "Blood Artist", perm):     # this or another
                drain(self, 1)
            # "each opponent loses 1 life" — and you gain NOTHING, so this is
            # not a drain() and must not manufacture a Karlov trigger.
            if OPP.watching(self, "Elas il-Kor, Sadistic Pilgrim", perm,
                            another=True):
                dealt = OPP.damage_each(self, 1)
                self.m["damage"] += dealt
                self.m["drain_damage"] += dealt
            if OPP.watching(self, "Daxos, Blessed by the Sun", perm,
                            another=True):
                gain_life(self, 1)
            if OPP.watching(self, "Syr Konrad, the Grim", perm, another=True):
                konrad_damage(self)

    # ---- the turn's phases (BaseGame.take_turn, §0z328) ---------------
    EOT_STATE = ("stampede_bonus",)    # Overwhelming Stampede
    # A decided game stops after the upkeep, the mains and the float, and
    # where `turn_end` returns True. NOT after the draw or combat (the turn
    # ran on into main 2), nor after the end step's last check: cycling and
    # the Gingerbrute tokens ran on unchecked to the float.
    TURN_GATES = frozenset({"upkeep", "main1", "main2", "float"})
    TURN_STATE = {"my_turn": True,          # read by `konrad_damage` (§0z323)
                  "creature_died_this_turn": False,
                  "exemplar_drew_this_turn": False,
                  "in_draw_step": False,
                  "wind_crystal_used": False,
                  "life_gained_this_turn": 0.0,
                  "combat_declared": False}  # your combat is still to come, §0z189

    def before_untap(self):
        self.turn_life = self.your_life     # the Citadel's all-in policy reads it
        top_spin(self, "left_up")           # the pod's end step: mana left up

    def turn_upkeep(self):
        top_spin(self, "upkeep")            # else this turn's mana, before Confidant
        upkeep(self)

    def turn_draw(self):
        # THE ONE DRAW THAT IS THE DRAW STEP. Alhammarret's Archive explicitly
        # exempts it, so it is marked rather than inferred. NECROPOTENCE: "Skip
        # your draw step." (§0z57)
        if self.has("Necropotence"):
            self.m["draw_steps_skipped"] += 1
        else:
            self.in_draw_step = True
            self.draw(1)
            self.in_draw_step = False

    def turn_main1(self):
        # BEFORE the hand's land drop, so a land on top is played off the top
        # rather than left there blocking the dig. No-ops without the Citadel.
        citadel_land_step(self)
        play_land(self)
        walker_step(self)                   # loyalty, sorcery speed (§0z153)
        if self.result is not None:
            return
        main_phase(self)
        # AFTER the free casts and BEFORE combat: you spend mana first because
        # it costs no life, then dig with the Citadel, then attack with
        # whatever the dig put on the board. `main_phase` runs again only when
        # the dig did something, so a game without the Citadel takes exactly
        # the calls it always did and reproduces to the digit.
        citadel_main(self)
        # A LAND DRAWN IN MAIN 1 (§0z182), after the dig: the Citadel plays a
        # land off the top with the same drop, so the hand's waits for it.
        if late_land_drop(self):
            main_phase(self)
            citadel_main(self)
        if self.cfg.get("walker_after_main", True):
            walker_step(self, late=True)    # a walker cast in main 1 (§0z323)

    def turn_combat(self):
        jitte_equip(self)                   # sorcery speed: the end of main phase 1
        combat(self)

    def turn_main2(self):
        # "At the beginning of your SECOND MAIN PHASE" -- Pearl Collector (§0z74).
        pearl_collector_trigger(self, self.life_gained_this_turn)
        reclamation_step(self, recast=True)
        if not self.has("Bolas's Citadel"):
            late_land_drop(self)            # main 2 begins: combat's draws, §0z182
        main_phase(self)
        if self.result is not None:
            return
        # THE SECOND MAIN PHASE DIGS TOO (§0z160, condition 1): combat's
        # lifelink and Karlov's triggers are life the first dig did not have.
        # No-op without the Citadel; `citadel_main2=False` is one dig a turn.
        if self.cfg.get("citadel_main2", True):
            citadel_main(self)
            if self.result is not None:
                return
        if late_land_drop(self):            # a land drawn in main 2, after the dig
            main_phase(self)
            if self.cfg.get("citadel_main2", True):
                citadel_main(self)
            if self.result is not None:
                return
        if self.cfg.get("walker_after_main", True):
            walker_step(self, late=True)    # a walker cast in main 2 (§0z323)

        if EN.top_finds(self, "cast", lambda c: not c.is_land and can_pay(
                reduce_cost(self, c), self.available_mana()) is not None):
            main_phase(self)                # the card Top drew, §0z382

    def top_wants_land(self) -> bool:
        return True

    def turn_end(self):
        # Pearl Collector's lifelink sink, on mana the second main did not want.
        pearl_collector_lifelink(self, lambda c: pay_cost(self, c),
                                 lambda p: has_lifelink(self, p))
        necropotence_step(self)
        konrad_mill(self)                   # the mana the turn left (§0z153)
        if self.result is not None:
            return True
        end_step(self)
        if self.result is not None:
            return True
        soulmender_step(self)
        if self.result is not None:
            return True
        # Spare mana: a card back (Reclamation) before 3 life (Gingerbrute).
        reclamation_step(self, recast=False)
        # GINGER: spare Gingerbrutes become life with mana nothing else wanted.
        # Before the floated-mana metric, because that metric measures what
        # was LEFT unspent and this is a real use for it.
        gingerbrute_sacrifices(self)
        if self.result is not None:
            return True
        # CYCLING on the mana the turn left (§0z226): Barren Moor, Secluded
        # Steppe.
        cycle_step(self, lambda c: pay_cost(self, c))
        fountain_step(self)
        dawn_soldiers(self)
        kalitas_step(self)                  # last: nothing else wanted it
        if self.result is not None:
            return True
        # GINGER: the pod's three upkeeps. Taken here, where the pod's round
        # is, and BEFORE pod_phase can take the crown -- see gingerbrute_tokens
        # for why that makes the count a ceiling.
        if not seat_pod(self):
            gingerbrute_tokens(self, 3)     # each opponent's own, under §0z179

    def after_float(self):
        # After the metric, so an Orchard tapped for its trigger alone is not
        # counted as mana spent. No-ops without the card.
        orchard_idle_tap(self)

    def turn_cleanup(self):
        karlov_cleanup(self)                # discard to seven, CR 514.1, §0z171

    def after_cleanup(self):
        self.my_turn = False                # the pod's round: Sorin's "your turn" ends

    def turn_pod(self, extra=False):
        if self.cfg.get("opponents", True):
            # One order for every engine (§0z30, `opponents.pod_phase`).
            self.pod_spells = 0
            OPP.pod_phase(self, before_act=None if seat_pod(self)
                          else opponent_activity)
            jitte_spend(self)               # counters a block put there
            karlov_exile_step(self)         # the end of the pod's round (§0z155)
            citadel_pod_window(self, "end")  # instants off the top (§0z160)
    # ---- combat (BaseGame.combat, §0z328 Stage 2.1) --------------------

    def combat_begins(self):
        self.combat_declared = True           # main 1's planned read ends, §0z189
        if self.has("Heliod, Sun-Crowned") and devotion_white(self) >= 5:
            self.m["heliod_animated"] += 1

    def choose_attackers(self):
        return OPP.hold_back(self, self.planned_attackers())   # blockers for the pod, §0z186

    def declare_attackers(self, attackers):
        # SUN TITAN: "whenever this creature enters OR ATTACKS" -- the attack
        # half, resolved before damage; what it returns is not attacking.
        for p in attackers:
            if p.card.name == "Sun Titan":
                sun_titan(self)

        # Guide of Souls: "Whenever you attack, you may pay {E}{E}{E}. When you do,
        # put two +1/+1 counters and a flying counter on target attacking creature."
        # The flying counter is not modelled -- `opponents.flying_of` reads the
        # card's tag and named conditions, not a counter -- so this is the
        # counters only, and a floor. (It used to say "nothing in damage_through
        # reads evasion", which `flying_of` ended 2026-09-04; §0z197 D. Latent:
        # the card is not in the list.)
        if self.has("Guide of Souls") and self.energy >= 3:
            self.energy -= 3
            max(attackers, key=self.power_of).counters += 2
            self.m["guide_pumps"] += 1

        # The Wind Crystal: "{4}{W}{W}, {T}: Creatures you control gain flying and
        # lifelink until end of turn." Six mana at instant speed after the main
        # phase has already deployed, so it fires rarely — but when it does, every
        # attacker becomes a Karlov trigger.
        granted = set()
        if self.has("The Wind Crystal") and not self.wind_crystal_used:
            if self.pay({"gen": 4, "W": 2}):
                self.wind_crystal_used = True
                self.m["crystal_activations"] += 1
                granted = {id(p) for p in attackers}

        # Heliod, Sun-Crowned: "{1}{W}: Another target creature gains lifelink until
        # end of turn." One activation per pass off whatever mana survived the main
        # phase; "another" excludes Heliod himself.
        if self.has("Heliod, Sun-Crowned") and not granted:
            others = [p for p in attackers if p.card.name != "Heliod, Sun-Crowned"
                      and not AT.shrouded(self, p)]
            if others:
                if self.pay({"gen": 1, "W": 1}):
                    granted = {id(max(others, key=self.power_of))}
                    self.m["lifelink_grants"] += 1

        granted = lifelink_abilities(self, attackers, granted)       # §0z372
        # VAULT OF THE ARCHANGEL is an ACTIVATION, {2}{W}{B} and a tap, before
        # damage -- it was read as free, permanent team lifelink (§0z115).
        vault_of_the_archangel(self, attackers, lambda c: pay_cost(self, c))
        for p in attackers:
            if OPP.taps_to_attack(self, p):       # vigilance, §0z186
                p.tapped = True
        OPP.rogues_passage(self, attackers, lambda c: pay_cost(self, c))   # §0z107
        OPP.mother_attack(self, attackers)                              # §0z118
        shizo_fear(self, attackers)
        jitte_pump(self, attackers)
        self.granted_now = granted
        return attackers

    def combat_damage_step(self, attackers):
        # One attack at the whole pod; `dmg` comes back bounded at what could have
        # mattered. Lifelink below reads what each attacker dealt (§0z309).
        self.hits_now = []
        holder = jitte_holder(self)
        self.jitte_struck = holder if holder is not None and any(
            p is holder for p in attackers) and self.power_of(holder) > 0 \
            else None                       # it may die as it deals it, §0z400
        return OPP.combat_damage(self, attackers)

    def end_of_combat(self, attackers, dmg):
        granted = self.granted_now
        self.record_combat(dmg)
        jitte_combat(self, attackers)
        # Lifelink: Karlov triggers scale with the number of lifelinking bodies
        team_lifelink = (self.has("Sorin, Vengeful Bloodlord")
                         or vault_active(self))
        # The shared rule (§0z309), with karlov's own test: the team grants, the
        # card, this combat's Crystal or Heliod grant, Pearl Collector (§0z74).
        OPP.combat_lifelink(
            self, attackers,
            has=lambda p: (team_lifelink or p.card.lifelink or id(p) in granted
                           or sorin_buffed(self, p)
                           or perpetual_lifelink(self, p)),
            gain=lambda n: gain_life(self, n))
        self.stamp_combat_lethal()     # the shared stamp, keyed on the win (§0z329)



# ---------------------------------------------------------------------------
# The lifegain trigger — the heart of the deck
# ---------------------------------------------------------------------------

def spend_lg(g, pay_idx, units):
    """`engine.spend`, plus the lifegain that tapping a mana rock can cause.

    Pristine Talisman is "{T}: Add {C}. You gain 1 life" — the life comes off
    the mana ability, not off resolution, so `Card.lifegain` (applied once in
    resolve()) cannot express it and the field sat at 0. Anything else in this
    deck with lifegain on its mana ability goes here too.
    """
    before = {id(p) for p in g.board
              if p.card.name in TAP_LIFEGAIN and not p.tapped}
    orchards = [p for p in g.board
                if p.card.name == "Forbidden Orchard" and not p.tapped]
    spend(g, pay_idx, units)
    for p in g.board:
        if p.card.name in TAP_LIFEGAIN and p.tapped and id(p) in before:
            gain_life(g, TAP_LIFEGAIN[p.card.name])
    for p in orchards:
        if p.tapped:
            orchard_tapped(g)


TECHNIQUE = "Splinter's Technique"
TAP_LIFEGAIN = {"Pristine Talisman": 1}


def orchard_tapped(g):
    """FORBIDDEN ORCHARD (candidate, 2026-10-12, §0z128): "Whenever you tap
    this land for mana, target opponent creates a 1/1 colorless Spirit
    creature token." Mandatory, so it fires on EVERY tap, payoff or none.

    The Spirit takes Benevolent Offering's path: a 1/1 of the target's own
    (`opponents.pod_tokens_given`, §0z347; it was the next real creature of
    its pool, unpaid), then one opponent creature entering for the soul
    sisters, Authority of the Consuls and Suture Priest. The target is
    Offering's: the least threatening opponent."""
    to = offering_token_target(g)
    if to is None:
        return
    OPP.pod_tokens_given(g, to, "Forbidden Orchard", heard=False)
    g.m["orchard_spirits"] += 1
    creature_entered(g, mine=False, opp=to)


# The cards `creature_entered(g, mine=False)` pays for: what an opponent's
# creature entering is worth to you. A HAND-MAINTAINED SET, so it is checked:
# tests/test_karlov_pod_triggers.py derives it from creature_entered itself
# and fails if a card is added there and not here, or the reverse (§0q).
OPP_ETB_PAYOFFS = ("Soul Warden", "Soul's Attendant", "Auriok Champion",
                   "Suture Priest", "Authority of the Consuls")


def orchard_idle_tap(g):
    """THE ORCHARD POLICY, said out loud (§0z128). Mana empties between steps,
    so a pilot can tap Forbidden Orchard for nothing but its trigger. Done at
    the end of your turn, to an Orchard the turn's payments left untapped,
    only when an OPP_ETB_PAYOFFS card is on the battlefield -- without one the
    Spirit is a gift with nothing in return. `orchard_idle_tap=False` is the
    naive pilot, who taps it only when the mana is wanted."""
    if not g.cfg.get("orchard_idle_tap", True):
        return
    if not any(g.has(n) for n in OPP_ETB_PAYOFFS):
        return
    for p in g.board:
        if p.card.name == "Forbidden Orchard" and not p.tapped:
            p.tapped = True
            g.m["orchard_idle_taps"] += 1
            orchard_tapped(g)
            if g.result is not None:
                return


def polluted_bonds(g, only=None):
    """POLLUTED BONDS (candidate, 2026-10-12, §0z128): "Whenever a land an
    opponent controls enters, that player loses 2 life and you gain 2 life."

    The pod has no land count (§4). Land Tax's approximation is the model's
    one statement about it -- one drop a round until `opp_land_plateau` -- and
    this reads the same knob rather than inventing a second: in each round
    through the plateau, EVERY living opponent makes one drop. A floor on
    ramp, fetchlands and the drops after the plateau; a ceiling on missed
    drops. Called from `opponent_activity`, which is the pod's turns.

    Under `pod_land_counts` (queue item 56, §0z284) the pod has lands: each
    that enters on its own turn (`opponents.pod_lands_dropped`, its drop
    and its land ramp, no plateau), and each your removal gives it
    (`KarlovGame.on_pod_lands_entered`)."""
    if not g.has("Polluted Bonds"):
        return
    pod = OPP.pod_land_counts_on(g)
    if not pod and OPP.pod_turn(g) > g.cfg.get("opp_land_plateau", 8):
        return
    for o in list(OPP.living(g)):
        if only is not None and o is not only:
            continue                   # one opponent's own drop, §0z179
        if pod:
            g.m["bonds_pod_reads"] += 1        # the identity's reach
        bonds_drain(g, o, OPP.pod_lands_dropped(g, o, OPP.pod_turn(g))
                    if pod else 1)


def bonds_drain(g, o, n: int) -> None:
    """`n` lands entered under opponent `o`'s control: Polluted Bonds'
    "that player loses 2 life and you gain 2 life", once a land a copy."""
    if not g.has("Polluted Bonds"):
        return
    for _ in range(n * g.count("Polluted Bonds")):
        if g.result is not None or o not in OPP.living(g):
            break
        dealt = OPP.damage_single(g, 2, target=o)
        g.m["damage"] += dealt
        g.m["drain_damage"] += dealt
        g.m["bonds_triggers"] += 1
        gain_life(g, 2)


def pay_generic(g, want):
    """Pay up to `want` generic mana from whatever is untapped. Returns how
    much was actually paid.

    Several payoffs in this deck ("you may pay {2}", "you may pay {X}") were
    modelled as free. They are activated at instant speed off whatever mana is
    still open, so this spends greedily from the current pool rather than
    reserving anything.
    """
    paid = 0
    for _ in range(int(want)):
        if not g.pay({"gen": 1}):
            break
        paid += 1
    return paid


def pay_extort(g) -> bool:
    """EXTORT's {W/B}: one white OR one black mana (§0z153, `extort_hybrid`).
    It was paid from any source -- Sol Ring, a Treasure's colourless -- as
    generic. A hybrid pip is its colours as alternatives (CR 107.4e). No
    switch since Stage 3.4 (§0z335)."""
    return any(g.pay({col: 1}) for col in ("W", "B"))


def konrad_card(g, card) -> None:
    """SYR KONRAD, THE GRIM's other two clauses (§0z153, `konrad_text`):
    "Whenever another creature dies, OR A CREATURE CARD IS PUT INTO A
    GRAVEYARD FROM ANYWHERE OTHER THAN THE BATTLEFIELD, OR A CREATURE CARD
    LEAVES YOUR GRAVEYARD, Syr Konrad deals 1 damage to each opponent." The
    death clause is read in `on_creature_death` and the pod's hook; this is
    the rest, called where karlov moves such a card: a countered creature
    spell, a creature milled, and one cast or returned out of your graveyard
    (Lurrus, Sun Titan, Phyrexian Reclamation, Sorin's -X)."""
    creature = getattr(card, "is_creature",             # the pod's say `kind`
                       getattr(card, "kind", "") == "creature")
    if not creature or not g.cfg.get("konrad_text", True):
        return
    for _ in range(g.count("Syr Konrad, the Grim")):
        konrad_damage(g)
        g.m["konrad_card_triggers"] += 1


def konrad_damage(g) -> float:
    """One Syr Konrad trigger: "Syr Konrad deals 1 damage to each opponent"
    -- one damage event, so with LIFELINK one lifegain event of what it
    dealt (§0z323, `konrad_lifelink`): Sorin, Vengeful Bloodlord gives it
    during YOUR turn ("During your turn, creatures ... you control have
    lifelink"), Sorin, Solemn Visitor's +1 until your next turn (read as
    used every turn, as `combat` reads it). It gained nothing before."""
    dealt = OPP.damage_each(g, 1)
    g.m["damage"] += dealt
    if (dealt > 0 and g.result is None
            and g.cfg.get("konrad_lifelink", True)
            and ((g.has("Sorin, Vengeful Bloodlord")
                  and getattr(g, "my_turn", True))
                 or any(sorin_buffed(g, p) for p in g.board
                        if p.card.name == "Syr Konrad, the Grim"))):
        gain_life(g, dealt)
        g.m["konrad_lifelink_gains"] += 1
    return dealt


KARLOV_EXILE = OPP.answer_reach("exile target creature")


def karlov_exile_step(g) -> int:
    """KARLOV: "{W}{B}, Remove six +1/+1 counters: Exile target creature."
    THE OWNER'S POLICY (2026-10-23, §0z155): at the end of the pod's round,
    with {W}{B} left untapped from your turn, at a pod creature, aimed by
    `opponents.answer_target` -- the held instants' window and aim, after they
    have had it. As often as counters, mana and targets last.
    `karlov_exile_keep` (0) is a counter reserve kept for combat, a knob so it
    can be swept.

    The cost is charged: six counters are six power and toughness `power_of`
    and `toughness_of` no longer add. What it is blind to: the mana is what the
    turn LEFT -- Syr Konrad's mill and the other end-of-turn sinks spend theirs
    first, and nothing holds {W}{B} back for it. MODEL-BLIND under
    `pod_threats=False`, where there is no
    piece to exile."""
    if (not g.cfg.get("karlov_exile", True) or g.result is not None
            or not OPP.pod_threats_on(g)
            or not g.has("Karlov of the Ghost Council")):
        return 0
    keep = g.cfg.get("karlov_exile_keep", 0)
    # "Remove six +1/+1 counters from Karlov" -- ANY six (§0z323): the ones
    # Archangel of Thune or another card put on his permanent count too.
    # Karlov's own are spent first; `exile_all_counters` False reads his own
    # tally only, as before.
    me = next((p for p in g.board if p.card is g.commander), None)
    def held():
        extra = (me.counters if me is not None
                 and g.cfg.get("exile_all_counters", True) else 0)
        return g.karlov_counters + max(0, extra)
    n = 0
    while held() >= 6 + keep:
        pick = OPP.answer_target(g, KARLOV_EXILE)
        if pick is None or not pay_cost(g, {"W": 1, "B": 1}):
            break
        own = min(6, g.karlov_counters)
        g.karlov_counters -= own
        if own < 6:
            me.counters -= 6 - own
            g.m["exile_other_counters"] += 6 - own
        if not OPP.pay_ward(g, OPP.aimed(*pick)):       # §0z343
            break
        OPP.remove_threat_piece(g, *pick)
        g.m["karlov_exiles"] += 1
        n += 1
    return n


def konrad_reserve(g) -> dict:
    """What Syr Konrad's mill leaves untapped (§0z323, `konrad_keeps_exile`):
    Karlov's exile's {W}{B} when six counters are on him (the exile runs at
    the end of the pod's round, on the mana YOUR turn left -- the mill spent
    it first: 54 exiles refused against 532 made in 2,000 games), and the
    cheapest instant answer in hand that the pod's round could cast
    (`opponents.end_step_answers`' cards). The same lesson as §0z314: a sink
    does not spend a held answer's mana. False: the old mill, all of it."""
    if not g.cfg.get("konrad_keeps_exile", True):
        return {}
    keep: dict = {}
    me = next((p for p in g.board if p.card is g.commander), None)
    if (me is not None and g.cfg.get("karlov_exile", True)
            and OPP.pod_threats_on(g)
            and g.karlov_counters + max(0, me.counters)
            >= 6 + g.cfg.get("karlov_exile_keep", 0)):
        keep = {"W": 1, "B": 1}
    held = [c for c in g.hand if "Instant" in c.types
            and c.name in OPP.ANSWERS and "wipe" not in c.tags]
    if held:
        c = min(held, key=lambda c: (c.mv, c.name))
        for k, v in c.cost.items():
            keep[k] = keep.get(k, 0) + v
    return keep


def konrad_mill(g) -> None:
    """SYR KONRAD: "{1}{B}: Each player mills a card." THE OWNER'S POLICY
    (2026-10-22): on the mana left at the end of your turn, as often as it
    pays, while the library is not run down (`draw_is_safe`, §0z42 -- a mill
    is not a draw, but the pilot who stops drawing stops milling too).

    Your card is real; each opponent's is a creature card with probability
    `pod_creature_card_share` (0.33) -- A JUDGEMENT, NOT A CENSUS: about a
    third of a Commander deck's cards are creatures. Each is a Konrad trigger
    and one CRN draw (`konrad_mill`)."""
    if not g.cfg.get("konrad_text", True) or not g.has("Syr Konrad, the Grim"):
        return
    keep = konrad_reserve(g)
    while draw_is_safe(g, 1):
        if keep:
            need = dict(keep)
            need["gen"] = need.get("gen", 0) + 1
            need["B"] = need.get("B", 0) + 1
            if not g.can_afford(need):
                g.m["konrad_mill_held"] += 1
                break
        if not pay_cost(g, {"gen": 1, "B": 1}):
            break
        konrad_mill_one(g)
        if g.result is not None:
            return


# The pod's milled creature card: what `konrad_card` reads of it.
KONRAD_POD_CREATURE = Card(name="(a pod creature card)",
                           types=frozenset({"Creature"}))


def walker_step(g, late=False) -> None:
    """Each walker's loyalty ability for the turn, at sorcery speed. Run as
    the main phase begins and, since §0z323 (`walker_after_main`), again
    after each main phase: a walker CAST in a main phase may activate that
    turn (606.3). `walker_ready` keeps it to one a turn."""
    sorin_bloodlord_step(g)
    sorin_solemn_step(g, late)


def sorin_solemn_step(g, late=False) -> None:
    """SORIN, SOLEMN VISITOR, loyalty 4: "+1: Until your next turn, creatures
    you control get +1/+0 and gain lifelink. -2: Create a 2/2 black Vampire
    creature token with flying. -6: You get an emblem with 'At the beginning
    of each opponent's upkeep, that player sacrifices a creature of their
    choice.'" (§0z400.)

    THE POLICY is the owner's (§0z153): the +1 every turn, after the main
    phase's creatures are out (it reaches only those there as it resolves),
    the others never. `sorin_minus` True: the emblem as soon as the loyalty
    pays it, a Vampire when no creature of yours can attack."""
    minus = g.cfg.get("sorin_minus", False)
    if not late and g.cfg.get("walker_after_main", True):
        return
    for perm in [p for p in g.board
                 if p.card.name == "Sorin, Solemn Visitor"]:
        if not walker_ready(g, perm):
            continue
        if perm.counters <= 0:
            perm.counters = 4
        if minus and perm.counters >= 6 and not g.sorin_emblem:
            perm.counters -= 6
            g.sorin_emblem = True
            g.m["sorin_emblems"] += 1
        elif minus and perm.counters >= 3 and not any(may_attack(g, p) for p in g.board):
            perm.counters -= 2
            tok = Card(name="Vampire token", types=frozenset({"Creature"}),
                       power=2, toughness=2, flying=True)
            body = Permanent(card=tok, sick=True, is_token=True)
            g.board.append(body)
            g.m["sorin_vampires"] += 1
            creature_entered(g, mine=True, entering=body)
        else:
            perm.counters += 1
            g.m["static_walker_loyalty"] += 1
            g.sorin_buff = (g.turn, frozenset(
                id(p) for p in g.board if is_creature_now(g, p.card)))
        walker_dies_at_zero(g, perm)


def sorin_buffed(g, perm) -> bool:
    """Is `perm` under Solemn Visitor's +1? "Until your next turn": the turn
    number does not move in the pod's round (§0z400)."""
    buff = g.sorin_buff
    return buff is not None and buff[0] == g.turn and id(perm) in buff[1]


def sorin_edict(g, o) -> None:
    """The emblem: "that player sacrifices a creature of their choice" -- its
    cheapest, then weakest."""
    bodies = OPP.pod_bodies(g, o)
    if not bodies:
        return
    k = min(range(len(bodies)),
            key=lambda i: (bodies[i].mv, bodies[i].power))
    OPP.kill_pod_bodies(g, o, OPP.at_places({k}))
    g.m["sorin_emblem_sacs"] += 1


def sorin_bloodlord_step(g) -> None:
    """SORIN, VENGEFUL BLOODLORD, loyalty 4 (Scryfall, 2026-10-22):

        +2: Sorin deals 1 damage to target player or planeswalker.
        -X: Return target creature card with mana value X from your
            graveyard to the battlefield. That creature is a Vampire in
            addition to its other types.

    THE OWNER'S POLICY (2026-10-22): the -X when a creature card in the
    graveyard is worth it -- the pick `engine.sun_titan_pick` makes, among
    mana value BELOW the loyalty so Sorin survives -- else the +2 at an
    opponent. Once a turn (`walker_ready`). The static ("during your turn ...
    lifelink") is read by name in `combat`, as before. `sorin_loyalty`."""
    if not g.cfg.get("sorin_loyalty", True):
        return
    for perm in [p for p in g.board
                 if p.card.name == "Sorin, Vengeful Bloodlord"]:
        if not walker_ready(g, perm):
            continue
        pool = [c for c in g.graveyard
                if c.is_creature and c.mv < perm.counters]
        card = sun_titan_pick(pool) if pool else None
        if card is not None:
            perm.counters -= int(card.mv)
            at = next(i for i, c in enumerate(g.graveyard) if c is card)
            g.graveyard.pop(at)
            konrad_card(g, card)
            enter_permanent(g, card)
            g.m["sorin_reanimations"] += 1
            check_combo(g)
        else:
            perm.counters += 2
            dealt = OPP.damage_single(g, 1)
            g.m["damage"] += dealt
            # "During your turn, creatures and planeswalkers you control have
            # lifelink" -- his own static covers his own +2 (§0z323): the
            # damage is one lifegain event (it gained nothing before).
            if dealt > 0 and g.result is None:
                gain_life(g, dealt)
                g.m["sorin_ping_gains"] += 1
            g.m["sorin_pings"] += 1
        if g.result is not None:
            return


def devotion_white(g):
    """Devotion to white: {W} pips among the mana costs of permanents you
    control. Karlov himself is {W}{B} and counts for one; Lurrus's two
    {W/B} hybrid pips count for two (`engine.hybrid_pips`, §0z52). A thin
    name over `engine.devotion`, the one rule (§0z72)."""
    return EN_devotion(g, "W")


def daxos_toughness(g) -> int:
    """Daxos, Blessed by the Sun: "Daxos's toughness is equal to your
    devotion to white." (Scryfall, verified 2026-09-27; §0z72.) The printed
    toughness is * -- 0 in the Card -- and this supplies it. His own {W}{W}
    counts, so on the battlefield he is never below 2."""
    return devotion_white(g)


def is_creature_now(g, card):
    """Heliod is an Enchantment Creature that is NOT a creature while your
    devotion to white is less than five. Nothing else in this deck has a
    type-changing condition.

    NOT THE SAME FUNCTION as `engine.is_battlefield_creature`, which takes a
    PERMANENT and answers the static version of the question (Grist, and
    Impending). This one takes a CARD and answers the devotion-conditional
    version. They were briefly both called `is_creature_now`, with incompatible
    signatures, which is a trap waiting for the first person to add an import.
    Merging them properly means giving this engine Permanents where it
    currently passes Cards; until then, keep the names distinct."""
    if not card.is_creature:
        return False
    if card.name == "Heliod, Sun-Crowned":
        return devotion_white(g) >= 5
    return True


def gain_life(g, amount, _depth=0):
    """One lifegain EVENT (`_gain_life`), then AETHERFLUX RESERVOIR's "Pay 50
    life: This artifact deals 50 damage to any target" -- an activated
    ability, usable whenever you hold priority, so it is checked as the life
    arrives rather than once at upkeep (§0z153, `reservoir_any_time`).
    `reservoir_ready` is the pilot's rule for it."""
    _gain_life(g, amount, _depth)
    if g.cfg.get("reservoir_any_time", True):
        aetherflux_fire(g)


def reservoir_ready(g) -> bool:
    """Does the pilot pay AETHERFLUX RESERVOIR's 50 now? THE POLICY (§0z410):
    when the shot wins the game, or leaves `reservoir_floor` life (20) after
    what Exquisite Blood's text gives back. It was "at 51 or more": one
    opponent dead, two or three alive, and you on 1. Trostani's Reservoir has
    the same knob, at 15. 1 is the old rule."""
    if not g.has("Aetherflux Reservoir") or g.your_life < 51 \
            or g.result is not None:
        return False
    alive = OPP.living(g)
    if len(alive) == 1 and alive[0].life <= 50:
        return True
    back = 50 * sum(g.count(name) for name in COMBO_A_CARDS)
    return g.your_life - 50 + back >= g.cfg.get("reservoir_floor", 20)


def aetherflux_fire(g):
    """Aetherflux Reservoir's 50, when `reservoir_ready`. With
    Exquisite Blood's text each shot pays for the next: asked for while one is
    resolving, a shot waits its turn (608.2), and is not nested in it (§0z391:
    an opponent on ten thousand life was two hundred shots deep)."""
    g.reservoir_shots += 1
    if g.reservoir_shots > 1:
        return
    while g.reservoir_shots:
        _aetherflux_shot(g)
        g.reservoir_shots -= 1
        if not g.reservoir_shots and reservoir_ready(g):
            g.reservoir_shots = 1       # as often as you like, §0z400


def _aetherflux_shot(g):
    if reservoir_ready(g):
        g.m["reservoir_shots"] += 1
        EN.pay_life(g, 50)
        g.m["damage"] += OPP.damage_single(g, 50)
        # The shot that kills the last opponent has already set the result
        # (`damage_single`), so `g.result is None` here was never true and
        # route 4 was never recorded (§0z323).
        if len(OPP.living(g)) == 0 and g.m["win_route"] == 0:
            g.m["win_route"] = 4
            g.m["turn_won"] = g.turn


def _gain_life(g, amount, _depth=0):
    """One lifegain EVENT. Amount matters for some payoffs, the event itself
    matters for more of them."""
    if amount <= 0 or _depth > 3:
        return
    # The Wind Crystal: "If you would gain life, you gain twice that much life
    # instead." A replacement effect, so it doubles the AMOUNT and leaves the
    # number of EVENTS alone — which is the distinction this whole engine is
    # built around. Karlov still gets two counters, not four.
    if g.has("The Wind Crystal"):
        g.m["crystal_doubled"] += amount
        amount *= 2
    # ALHAMMARRET'S ARCHIVE: "If you would gain life, you gain twice that much
    # life instead." The Wind Crystal's replacement exactly, so it sits here
    # and stacks with it multiplicatively -- two replacement effects, and the
    # order of application does not change the product.
    #
    # LIKE THE CRYSTAL, IT DOUBLES THE AMOUNT AND NOT THE EVENT COUNT. Karlov
    # still gets two counters, not four, and `lifegain_triggers` still counts
    # one. That distinction is what this whole engine is built around, and it
    # is why this card is NOT simply "a second Wind Crystal" for the commander.
    if g.has("Alhammarret's Archive"):
        g.m["archive_life_doubled"] += amount
        amount *= 2
    # SELENIA, THE CURSED HEART (§0z74): "If you would gain life, you gain
    # twice that much life instead." The same replacement a third time, so the
    # same line: the AMOUNT doubles, the event count does not, and it stacks
    # multiplicatively with the two above (616.1 -- order does not matter to
    # a product). `count`, so a copy would quadruple as the rules say.
    for _ in range(g.count("Selenia, the Cursed Heart")):
        g.m["selenia_extra_life"] += amount
        amount *= 2
    g.your_life += amount
    g.life_gained_this_turn += amount
    g.m["life_gained"] += amount
    g.m["lifegain_triggers"] += 1

    # Vizkopa Guildmage's drain, for this turn (§0z372): her ability has
    # resolved, so it is not a permanent's trigger for Crusher to double.
    for _ in range(vizkopa_drains(g)):
        if g.result is not None:
            return
        if has_combo_a(g):
            win_by_drain_loop(g)
            return
        g.m["damage"] += OPP.damage_each(g, amount)

    # DR. BEVERLY CRUSHER (candidate, 2026-10-23): "If you gaining life causes
    # a triggered ability of a permanent you control to trigger, that ability
    # triggers an additional time." Everything below is such a trigger --
    # Karlov's, each board payoff's, Well of Lost Dreams' and Dawn of Hope's
    # -- so the whole block runs once more per Crusher. The REPLACEMENTS above
    # (Wind Crystal, Archive, Selenia) are not triggers and apply once, and
    # `lifegain_triggers` still counts one EVENT. `crusher_text=False` is the
    # 2/2 blank.
    reps = 1
    if g.cfg.get("crusher_text", True):
        reps += g.count("Dr. Beverly Crusher")
    if reps > 1:
        g.m["crusher_doubled_events"] += 1
    for _ in range(reps):
        if _lifegain_triggers(g, amount):
            return


def _lifegain_triggers(g, amount) -> bool:
    """The "whenever you gain life" triggers of one lifegain event, once.
    True when one of them ended the game (a drain loop)."""
    if g.commander_cast:
        g.karlov_counters += 2
        g.m["karlov_counters"] = max(g.m["karlov_counters"], g.karlov_counters)

    for p in g.board:
        n = p.card.name
        if n == "Voice of the Blessed":
            p.counters += 1
        elif n == "Archangel of Thune":
            for q in g.board:
                if q.card.is_creature:
                    q.counters += 1
        elif n == "Cliffhaven Vampire":
            # "each opponent loses 1 life" — a flat 1 to EACH, not `amount` to
            # one. The old form understated small triggers 3x and overstated
            # large ones.
            if has_combo_a(g) and drain_loop_partner(g) and g.result is None:
                win_by_drain_loop(g)
                return True
            g.m["damage"] += OPP.damage_each(g, 1)
        elif n in ("Marauding Blight-Priest", "Starscape Cleric"):
            # Starscape Cleric: "whenever you gain life, each opponent loses 1
            # life" — identical wording to Blight-Priest, and its Offspring
            # token has the same trigger, which is why the token is named the
            # same and this loop counts both.
            if has_combo_a(g) and drain_loop_partner(g) and g.result is None:
                win_by_drain_loop(g)
                return True
            g.m["damage"] += OPP.damage_each(g, 1)
        elif n in ("South Wind Avatar", "Epicure of Blood"):
            # Candidates, 2026-10-12 (§0z128): "Whenever you gain life, each
            # opponent loses 1 life" -- the branch above, word for word. Its
            # own branch only so each card's counter says it fired.
            if has_combo_a(g) and drain_loop_partner(g) and g.result is None:
                win_by_drain_loop(g)
                return True
            g.m["damage"] += OPP.damage_each(g, 1)
            g.m["southwind_drains" if n == "South Wind Avatar"
                else "epicure_drains"] += 1
        elif n == "Heliod, Sun-Crowned":
            # "put a +1/+1 counter on target creature or enchantment you
            # control." Put it where it converts to damage: the biggest body.
            bodies = [q for q in g.board if is_creature_now(g, q.card)]
            if bodies:
                max(bodies, key=g.power_of).counters += 1
                g.m["heliod_counters"] += 1
        elif n == "Exemplar of Light":
            p.counters += 1
            # "Whenever you put one or more +1/+1 counters on this creature,
            # draw a card. This ability triggers only once each turn."
            if not g.exemplar_drew_this_turn:
                g.exemplar_drew_this_turn = True
                g.draw(1)
        elif n in COMBO_LOOP:
            # Exquisite Blood sees the loss and gains it back: a loop, so it
            # is declared BEFORE the damage (§0z323). Damage first recursed
            # through `on_opponent_lost_life` -> `gain_life` -> here, and the
            # `_depth` guard never saw it (each re-entry starts at 0): a
            # RecursionError with opponents at 200 life, a win with no route
            # at 40. `loop_before_damage` False is the old order.
            if (has_combo_a(g) and g.result is None
                    and g.cfg.get("loop_before_damage", True)):
                g.result = "win"
                g.m["turn_won"] = g.turn
                g.m["win_route"] = 2
                return True
            g.m["damage"] += OPP.damage_single(g, amount)
            if has_combo_a(g) and g.result is None:
                g.result = "win"
                g.m["turn_won"] = g.turn
                g.m["win_route"] = 2
                return True
        elif n == "Dr. Beverly Crusher":
            # "Whenever you gain life, put a +1/+1 counter on Dr. Crusher" --
            # itself one of the triggers her first sentence doubles.
            p.counters += 1
            g.m["crusher_counters"] += 1
    # Both of these are "you MAY PAY" effects. They were free before, which is
    # why they rank so highly on the ablation table.
    if g.has("Well of Lost Dreams"):
        # "you may pay {X} ... draw X cards", X <= life gained.
        k = well_x(g, amount)
        n = pay_generic(g, k)
        g.draw(n)
        g.m["well_cards"] += n
    if g.has("Dawn of Hope"):
        # "you may pay {2}. If you do, draw a card." All {2} or nothing.
        if (not g.cfg.get("may_draw_guard", True) or draw_is_safe(g, 1)) \
                and pay_cost(g, {"gen": 2}):
            g.draw(1)
    return False


def well_x(g, amount) -> int:
    """WELL OF LOST DREAMS' X (§0z400). THE POLICY: all the life gained, up to
    what the hand holds before the cleanup discards it (§0z300), never an
    unsafe draw (§0z42), and on your turn never the mana of the best spell
    that could still be cast."""
    k = min(int(amount), max(0, 7 - len(g.hand)), g.cfg.get("well_x_max", 99))
    if g.cfg.get("may_draw_guard", True):
        while k > 0 and not draw_is_safe(g, k):
            k -= 1
    if k <= 0 or g.in_pod_phase or not getattr(g, "my_turn", True):
        return k
    units = g.available_mana()
    spells = [(c.priority, reduce_cost(g, c)) for c in g.hand
              if not c.is_land]
    if not g.commander_cast:
        spells.append((99, g.commander_cost()))
    live = [s for s in spells if can_pay(s[1], units) is not None]
    if live:
        keep = max(live, key=lambda s: s[0])[1]
        while k > 0:
            need = dict(keep)
            need["gen"] = need.get("gen", 0) + k
            if can_pay(need, units) is not None:
                break
            k -= 1
    return k


def dawn_soldiers(g) -> None:
    """DAWN OF HOPE's "{3}{W}: Create a 1/1 white Soldier creature token with
    lifelink" (§0z389), on the mana the turn left."""
    if not g.has("Dawn of Hope"):
        return
    while g.result is None and pay_cost(g, {"gen": 3, "W": 1}):
        perm = Permanent(card=Card(
            name="Soldier token", types=frozenset({"Creature"}), power=1,
            toughness=1, lifelink=True), sick=True, is_token=True)
        g.board.append(perm)
        g.m["dawn_soldiers"] += 1
        creature_entered(g, mine=True, entering=perm)


def win_by_drain_loop(g) -> None:
    """Exquisite Blood + a DRAIN_ON_GAIN card, set off by a lifegain event
    (§0z90). `win_route` 5, so the loop is counted apart from COMBO_LOOP's 2."""
    g.m["drain_loop_wins"] += 1
    g.result = "win"
    g.m["turn_won"] = g.turn
    g.m["win_route"] = 5


def drain(g, amount, target=None):
    """Lose-life-and-gain-life: two events in one, and both matter.
    `target` is a text's "that player" (`damage_single`'s); None is the
    closest to dying."""
    dealt = OPP.damage_single(g, amount, target=target)
    g.m["damage"] += dealt
    g.m["drain_damage"] += dealt
    gain_life(g, amount)


def creature_entered(g, mine=True, entering=None, opp=None):
    """Soul sisters see EVERY creature enter, including the opponents'.

    `opp` is the opponent who controls the creature, where the caller knows
    it (`mine=False`). Under `karlov_pod_events` (queue item 54) it is
    Suture Priest's "THAT player"; off, the lose-1 goes where it always
    went, to the opponent closest to dying.

    Daxos does NOT: his trigger reads "whenever another creature YOU CONTROL
    enters or dies", so he belongs with Elas il-Kor below, not with the sisters.

    `entering` is the permanent that just entered, where the caller knows it.
    It is used for the "ANOTHER creature you control" clauses, so that a card
    does not trigger off its own arrival.

    WHICH CARDS SAY "ANOTHER" MATTERS, and four of the six here differ:

      Soul Warden        "whenever ANOTHER creature enters"        — any player
      Soul's Attendant   "whenever ANOTHER creature enters"        — any player
      Auriok Champion    "whenever ANOTHER creature enters"        — any player
      Guide of Souls     "whenever ANOTHER creature YOU CONTROL"   — yours only
      Daxos              "whenever ANOTHER creature YOU CONTROL"   — yours only
      Elas il-Kor        "whenever ANOTHER creature YOU CONTROL"   — yours only
      Suture Priest      "whenever ANOTHER creature YOU CONTROL enters, you may
                          gain 1 life" AND "whenever a creature AN OPPONENT
                          controls enters, you may have that player lose 1" —
                          the second clause has no "another" because it can
                          never be Suture Priest itself.

    Every one of them is "another", so none may trigger off its own arrival.
    Until 2026-09-05 only Guide of Souls checked, and the other five each
    gained a phantom life once per game. Gated on
    cfg["another_creature_clause"] so earlier tables reproduce.
    """
    strict = g.cfg.get("another_creature_clause", True)
    if not mine:
        payoff_heard(g, OPP_ETB_PAYOFFS)

    def others(name):
        """How many permanents named `name` see this ETB as ANOTHER creature.

        Identity, not name equality: Starscape Cleric's Offspring makes a token
        COPY, so two permanents can share a name and only the one that just
        entered is excluded.
        """
        return sum(1 for q in g.board
                   if q.card.name == name
                   and not (strict and q is entering))

    # Guide of Souls: "Whenever another creature you control enters, you gain 1
    # life and get {E}." The energy is what pays for the attack trigger.
    if mine:
        for _ in range(others("Guide of Souls")):
            gain_life(g, 1)
            g.energy += 1
            g.m["guide_triggers"] += 1
    for _ in range(others("Soul Warden") + others("Soul's Attendant")
                   + others("Auriok Champion")):
        gain_life(g, 1)
    if mine:
        for _ in range(others("Daxos, Blessed by the Sun")):
            gain_life(g, 1)
    # LILIANA THE FAULTLESS (Reality Fracture, preview text 2026-09-20):
    # "Whenever another creature or planeswalker you control enters, you gain
    # 1 life." Same shape as Daxos above -- YOUR side only, and ANOTHER, so
    # `others()` is what reads the clause rather than `count()`.
    #
    # THE PLANESWALKER HALF: karlov's two Sorins have loyalty now (Vengeful
    # Bloodlord's abilities, §0z153; Solemn Visitor's as a static, §0z221),
    # but they enter through `enter_permanent`, not this creature hook, so a
    # walker entering does not reach this line -- a floor for the card, which
    # is not in the list (§0z323: this note said the engine had no loyalty).
    #
    # Its second ability -- "{1}, {T}, Discard a card: another target creature
    # or planeswalker you control gains hexproof until end of turn" -- is NOT
    # modelled: single-target hexproof against an abstract pod answer is
    # `protection_cards` shaped, and wiring it there would make this card a
    # second Mother of Runes on a judgement rather than a measurement. It is a
    # FLOOR by that clause, which is the whole of what is missing.
    if mine:
        for _ in range(others("Liliana the Faultless")):
            gain_life(g, 1)
            g.m["liliana_triggers"] += 1
    if g.has("Suture Priest"):
        if mine:
            for _ in range(others("Suture Priest")):
                gain_life(g, 1)
        else:
            # "you may have that player lose 1 life" — no life gained, so this
            # is not a drain() and must not create a Karlov trigger. No
            # "another" clause here: it can never be Suture Priest itself.
            dealt = OPP.damage_single(
                g, 1, target=opp if pod_events_on(g) else None)
            g.m["damage"] += dealt
            g.m["drain_damage"] += dealt
    if mine:
        for _ in range(others("Elas il-Kor, Sadistic Pilgrim")):
            gain_life(g, 1)
    if not mine and g.has("Authority of the Consuls"):
        gain_life(g, 1)


# The cards `_opponent_spell` pays for: what an opponent's spell is worth to
# you. Hand-maintained like OPP_ETB_PAYOFFS, and checked the same way:
# tests/test_karlov_pod_events.py derives it from `_opponent_spell` (§0q).
OPP_SPELL_PAYOFFS = ("Kambal, Consul of Allocation", "Sunscorch Regent")


def pod_events_on(g) -> bool:
    """QUEUE ITEM 54 (§0z281, `karlov_pod_events`, ON -- FLIPPED BY THE
    OWNER 2026-11-29, "go ahead and flip but don't rebuild"; False is the
    flat model every karlov table before the flip was built on): the pod's
    OWN events drive this deck's pod payoffs, in place of the flat rates
    `opp_creatures_per_turn` (0.7) and `opp_spells_per_turn` (1.2), which
    are kept for the OFF leg. Each body as it enters
    (`opponents.bodies_entered`) and each creature permanent as it is
    cast are an opponent's creature entering; each spell the pod casts
    (`opponents.pod_cast`, on any player's turn, yours included) is an
    opponent's spell, with its kind -- so Kambal's "noncreature" is the
    spell's type, not a 0.55 roll; and "that player" is the opponent who
    did it.

    JUDGEMENTS, said out loud. A pod token is a creature entering -- it is
    at a table, and a body carries no token flag in any case. A creature
    permanent enters as it is cast (KEPT BY THE OWNER 2026-11-29, "yes"), so
    one that is countered is counted anyway, an overstatement."""
    return g.cfg.get("karlov_pod_events", True)


def payoff_heard(g, names) -> None:
    """THE IDENTITY CHECK'S REACH (`diagnostics.run_knob_ab ... 
    pod_payoff_events`): count an opponent event, flat or the pod's own,
    that met a payoff on the battlefield -- ONLY under `karlov_pod_events`,
    so the OFF leg's output is the old one, key for key. A game in which
    this is 0 never had a payoff out when the two models disagreed, so it
    must be identical in both legs."""
    if pod_events_on(g) and any(g.has(n) for n in names):
        g.m["pod_payoff_events"] += 1


def opponent_activity(g):
    """Opponents' creatures entering and spells cast, which this deck taxes."""
    polluted_bonds(g)
    if g.result is not None:
        return
    per_opp = g.cfg.get("opp_creatures_per_turn", 0.7)
    n_creatures = int(round(per_opp * len(OPP.living(g))))
    flat_activity(g, n_creatures, 0)
    # Counted AFTER the creatures, as it always was: Suture Priest's lose-1
    # can eliminate an opponent in between.
    spells = int(round(g.cfg.get("opp_spells_per_turn", 1.2) * len(OPP.living(g))))
    flat_activity(g, 0, spells)


def flat_activity(g, creatures, spells) -> None:
    """The flat stand-ins: `creatures` opponent creatures entering and
    `spells` opponent spells. Under `karlov_pod_events` the pod's own events
    replace them -- the creatures always, the spells while the pod's mana
    model is on -- and a slot they would have filled with a payoff out is
    counted as reach."""
    real_spells = pod_events_on(g)
    if pod_events_on(g):
        if creatures:
            payoff_heard(g, OPP_ETB_PAYOFFS)
        creatures = 0
    if real_spells:
        if spells:
            payoff_heard(g, OPP_SPELL_PAYOFFS)
        spells = 0
    for _ in range(creatures):
        creature_entered(g, mine=False)
    for _ in range(spells):
        _opponent_spell(g)


def pod_bodies_entered(g, o, n) -> None:
    """`opponents.bodies_entered`'s hook: `n` of `o`'s bodies entered.

    The counters here (`pod_bodies_heard`, `pod_spells_heard`) count only what a payoff of their kind was out to
    hear -- so a game in which no payoff heard anything has the OFF leg's
    output, key for key, and the identity check (`payoff_heard`) holds on
    every key. Every body and every spell is 16.8 and 25.6 a game
    (`results/knob_ab_karlov_pod_events_20261129.txt`, §0z281)."""
    if not pod_events_on(g):
        return
    if any(g.has(name) for name in OPP_ETB_PAYOFFS):
        g.m["pod_bodies_heard"] += n         # heard BY A PAYOFF: see below
    for _ in range(n):
        creature_entered(g, mine=False, opp=o)
        if g.result is not None:
            return


def pod_spell_cast(g, o, what, piece) -> None:
    """`opponents.pod_cast`'s hook: `o` cast a spell of kind `what`
    (`pod_events_on`)."""
    if not pod_events_on(g):
        return
    if any(g.has(name) for name in OPP_SPELL_PAYOFFS):
        g.m["pod_spells_heard"] += 1
    _opponent_spell(g, opp=o, noncreature=what != "body")


def _opponent_spell(g, opp=None, noncreature=None) -> None:
    """One spell an opponent casts, and what this deck taxes on it.

    `noncreature` is the spell's type where the caller knows it (the pod's
    own casts, `pod_spell_cast`); None is the flat stand-in, where Kambal's
    "noncreature spell" is a 0.55 roll. `opp` is the caster: Kambal's "THAT
    player loses 2 life" (None: the closest to dying, as before)."""
    payoff_heard(g, OPP_SPELL_PAYOFFS)
    if g.has("Kambal, Consul of Allocation") and (
            crn_random(g, "kambal") < 0.55 if noncreature is None
            else noncreature):
        drain(g, 2, target=opp)
    if g.has("Sunscorch Regent"):
        # "put a +1/+1 counter on this creature AND you gain 1 life" — the
        # counter was missing, so a 4/3 that should grow all game did not.
        for p in g.board:
            if p.card.name == "Sunscorch Regent":
                p.counters += 1
        gain_life(g, 1)


def seat_pod(g) -> bool:
    """Do karlov's stand-ins for the pod's turns run PER OPPONENT, inside its
    own turn (§0z179, `karlov_seat_pod`)? Only under the seat order."""
    return (g.cfg.get("opponents", True)
            and g.cfg.get("karlov_seat_pod", True))


def seat_activity(g, i) -> None:
    """`opponent_activity` for ONE opponent, in its own main phase (§0z179):
    its land drop (Polluted Bonds) and its share of the round's creatures and
    spells. THE ROUND'S TOTALS ARE THE OLD ONES -- rounded once at the first
    seat over the opponents living then, and spread across the seats in
    order (seat k takes floor((k+1)T/n) - floor(kT/n)) -- because rounding
    per seat turns 0.7 creatures an opponent into one each, three a round
    where the old round made two."""
    polluted_bonds(g, only=g.opponents[i])
    if g.result is not None:
        return
    plan = getattr(g, "activity_plan", None)
    if plan is None or plan[0] != g.turn:
        n = len(OPP.living(g))
        plan = [g.turn, n, 0,
                int(round(g.cfg.get("opp_creatures_per_turn", 0.7) * n)),
                int(round(g.cfg.get("opp_spells_per_turn", 1.2) * n))]
        g.activity_plan = plan
    _turn, n, k, creatures, spells = plan
    if k >= n:
        return
    plan[2] = k + 1
    flat_activity(g, (k + 1) * creatures // n - k * creatures // n,
                  (k + 1) * spells // n - k * spells // n)


def felidar_win(g) -> None:
    g.result = "win"
    g.m["turn_won"] = g.turn
    g.m["win_route"] = 3


def upkeep(g):
    # FELIDAR SOVEREIGN, "At the beginning of your upkeep, IF you have 40 or
    # more life, you win the game" -- an intervening-if (603.4): it triggers
    # only on the life as the upkeep BEGINS, and you order your upkeep
    # triggers so it resolves first (before Phyrexian Arena's 1). It was
    # checked after the other upkeep gains and losses (§0z323): a 38 that
    # Ajani's Mantra and Fountain made 40 won, a 40 that Arena made 39 did
    # not. No switch since Stage 3.4 (§0z335): the old check, at the end of
    # the upkeep, went with it.
    if (g.has("Felidar Sovereign")
            and g.your_life >= 40 and g.result is None):
        felidar_win(g)
        return
    # Dark Confidant: "reveal the top card of your library and put that card
    # into your hand. You lose life equal to its mana value." The life is a
    # real cost here — this engine loses games on `your_life` — and it is NOT
    # a lifegain event, so it must not touch gain_life().
    for _ in range(g.count("Dark Confidant")):
        if not g.library:
            break
        top = g.library[-1]
        g.draw(1)
        g.your_life -= float(top.mv)
        g.m["confidant_life_lost"] += float(top.mv)
        if g.result is not None:          # 0 life: `your_life` checked it
            return
    # GINGER: your own upkeep is one of the four "each upkeep" triggers.
    gingerbrute_tokens(g, 1)
    if g.has("Ajani's Mantra"):
        gain_life(g, 1)
    if g.has("Fountain of Renewal"):
        gain_life(g, 1)
    if g.has("Drana's Emissary"):
        # "EACH opponent loses 1 life and you gain 1 life" — drain() hit only
        # one, understating its pod damage 3x.
        dealt = OPP.damage_each(g, 1)
        g.m["damage"] += dealt
        g.m["drain_damage"] += dealt
        gain_life(g, 1)
    if g.has("Phyrexian Arena"):
        # "At the beginning of your upkeep, you draw a card AND YOU LOSE 1
        # LIFE." The life was free here and CHARGED in edhmc/shilgengar.py,
        # which runs the identical card -- the same drift §0u found in three
        # copies of the miracle discount, in a different place. §0i, §0z7.
        g.draw(1)
        g.your_life -= 1
        g.m["life_lost_to_own_cards"] += 1
    if g.cfg.get("land_tax_shared", True):
        land_tax(g)                                  # §0z151
    elif g.has("Land Tax"):
        # "if an opponent controls more lands than you" — the condition was
        # missing entirely, so this fetched three basics every upkeep.
        #
        # The opponent model tracks creatures and life but NOT lands, so the
        # best opponent's land count is approximated as one drop per turn,
        # plateauing once they stop hitting them. That is deliberately
        # generous to the condition (three opponents, only one needs to be
        # ahead), which keeps this a modelling assumption rather than a
        # silent buff. Tune with cfg["opp_land_plateau"].
        my_lands = sum(1 for p in g.board if p.card.is_land)
        opp_lands = min(g.turn, g.cfg.get("opp_land_plateau", 8))
        if opp_lands > my_lands:
            basics = [x for x in g.library
                      if x.is_land and x.name in ("Plains", "Swamp")][:3]
            for b in basics:
                remove_card(g.library, b)
                g.hand.append(b)
    # Aetherflux Reservoir: 50 life, deal 50 (and at every lifegain since
    # §0z153; this upkeep check is the old timing and a backstop).
    aetherflux_fire(g)


def necro_floor(g) -> float:
    """The life Necropotence's buy keeps, by `necro_floor_mode` (§0z162):
    "fixed" (the default) is `necro_life_floor` (10); "clock" reads the
    pod's next swing, `opponents.clock_floor` with `necro_clock_pad` (1), the
    same function and the same reading as Bolas's Citadel's floor (§0z161)."""
    if turn_knob(g, "necro_floor_mode", "fixed") == "clock":
        return OPP.clock_floor(g, pad=turn_knob(g, "necro_clock_pad", 1.0))
    return turn_knob(g, "necro_life_floor", 10)


def necro_target(g) -> int:
    """The hand Necropotence's buy fills to. `necro_hand_target` (7) IS THE
    MAXIMUM HAND SIZE: the cards arrive at the beginning of the end step,
    before cleanup, and a card bought past seven is discarded there (CR
    514.1, `engine.cleanup_step` since §0z171) -- and exiled, by
    Necropotence's own clause. RELIQUARY TOWER, in this list, says "You have
    no maximum hand size", and then the target is a choice:
    `necro_tower_target` while it is on the battlefield. ADOPTED 2026-11-04
    (the owner: "if the necropotence ... changes are valid, please adopt";
    §0z162, re-measured out of sample on the cleanup step in §0z173): 99, no
    target -- the buy stops at the floor and the decking reserve. None
    restores the old cap of 7."""
    if g.has("Reliquary Tower"):
        t = turn_knob(g, "necro_tower_target", 99)
        if t is not None:
            return int(t)
    return int(turn_knob(g, "necro_hand_target", 7))


def necropotence_cards(g) -> int:
    """How many cards the pilot buys with Necropotence this turn: enough to
    fill the hand to `necro_target` (7), never paying below `necro_floor`
    (10) life, and never more than the library holds.
    THE POLICY, CONFIRMED BY THE OWNER 2026-09-26 (§0z57): "like Bolas's
    Citadel, the card is at its best played to the extremes". The first
    default was a 20-life floor; 10 measured +0.0023 +-0.0011 better at T20,
    and 30 and a 5-card target both measured worse."""
    target = necro_target(g)
    floor = necro_floor(g)
    # THE BUY EMPTIES THE LIBRARY AS DRAWS DO, and the next mandatory draw
    # from an empty one loses (§0z42). With Reliquary Tower and a high
    # target it got there: 7 decked games in 12,000 at no target (§0z162).
    # It stops `decking_reserve` cards from the bottom, as every optional
    # draw does; `necro_decking_guard=False` is the buy that never asked.
    stock = len(g.library)
    if g.cfg.get("necro_decking_guard", True):
        stock -= g.cfg.get("decking_reserve", 5)
    return max(0, min(target - len(g.hand), int(g.your_life - max(0.0, floor)), stock))


def necropotence_step(g):
    """NECROPOTENCE {B}{B}{B}, verified against Scryfall 2026-09-25:

      Skip your draw step.
      Whenever you discard a card, exile that card from your graveyard.
      Pay 1 life: Exile the top card of your library face down. Put that
      card into your hand at the beginning of your next end step.

    It was `script="draw2"` -- two cards once, on resolution, and the draw
    step kept. Now (§0z57): the draw step is skipped (`take_turn`), and after
    your last main phase you pay life for cards that reach your hand at the
    beginning of THIS turn's end step -- too late to cast this turn, which
    is why the pilot pays here rather than earlier. The amount is
    `necropotence_cards`. Paying life is a COST. The cards are not
    DRAWN, so Alhammarret's Archive does not double them and `cards_drawn`
    does not count them. The discard clause is live since §0z171: the
    cleanup step discards to seven, and `engine.put_discarded` exiles each
    card (§0z323 corrected this docstring, which said INERT).
    """
    if not g.has("Necropotence"):
        return
    n = necropotence_cards(g)
    if n <= 0:
        return
    for _ in range(n):
        g.hand.append(g.library.pop())
    EN.pay_life(g, n)
    g.m["necro_cards"] += n
    g.m["necro_life_paid"] += n


def offering_token_target(g):
    """THE FIRST OPPONENT CHOICE, a policy said out loud (§0z56): the Spirits
    go to the LEAST threatening opponent -- three fliers are a gift, and a
    pilot gives it where it does least harm. None with no one alive."""
    alive = OPP.living(g)
    return min(alive, key=lambda o: OPP.rival_threat(g, o),
               default=None)


def offering_life_target(g):
    """THE SECOND CHOICE: the opponent with the FEWEST creatures, who gains
    least. Made when the second sentence resolves -- AFTER the Spirits exist,
    so the first choice's three can move it. The first version chose both up
    front; the test written for this card caught it (§0z56)."""
    alive = OPP.living(g)
    return min(alive, key=lambda o: (o.creatures,
                                     OPP.rival_threat(g, o)),
               default=None)


def benevolent_offering(g):
    """BENEVOLENT OFFERING {3}{W} Instant, BOTH sentences (it is not modal):

      Choose an opponent. You and that player each create three 1/1 white
      Spirit creature tokens with flying.
      Choose an opponent. You gain 2 life for each creature you control and
      that player gains 2 life for each creature they control.

    It was `lifegain=4` -- a flat 4 life, no tokens, no scaling. The tokens
    come first, so the lifegain counts them: with nothing else out it is
    already 6 life, and every Spirit entering is a creature entering for the
    soul sisters on BOTH sides. The opponent's three are three 1/1 fliers
    of its own (§0z347). Cast at sorcery speed, like every instant in this engine.
    """
    tokens_to = offering_token_target(g)
    g.make_tokens(3, 1, 1, "Spirit")
    g.m["offering_spirits"] += 3
    if tokens_to is not None:
        OPP.pod_tokens_given(g, tokens_to, "Benevolent Offering",
                             heard=False)
        for _ in range(3):
            creature_entered(g, mine=False, opp=tokens_to)
    mine = sum(1 for p in g.board if is_creature_now(g, p.card))
    gain_life(g, 2 * mine)
    g.m["offering_life"] += 2 * mine
    life_to = offering_life_target(g)
    if life_to is not None:
        life_to.life += 2 * life_to.creatures


def ranger_of_eos_pick(g) -> list:
    """The pilot's two picks: the highest-`priority` creature cards with mana
    value 1 or less in the library, recomputed at the moment of the search
    (§0z19). Up to two, so it finds one, or none, when the one-drops are
    already drawn or dead."""
    pool = [c for c in g.library if c.is_creature and c.mv <= 1]
    if not pool:
        return []
    first = EN.fetch_pick(g, "ranger_of_eos", pool, lambda p: min(
        p, key=lambda c: (-c.priority, c.name)))
    names = EN.fetch_order(g, "ranger_of_eos")
    return [first] + sorted(
        (c for c in pool if c is not first),
        key=lambda c: (names.index(c.name) if c.name in names else len(names),
                       -c.priority, c.name))[:1]


def ranger_of_eos_etb(g):
    """RANGER OF EOS: "When this creature enters, you may search your library
    for up to two creature cards with mana value 1 or less, reveal them, put
    them into your hand, then shuffle." (§0z51)

    It was `script="draw2"` -- two RANDOM cards where the text gives two
    SPECIFIC ones, and gives nothing at all once the one-drops are gone. The
    search is always taken: tutoring draws nothing, so the decking rule does
    not reach it. The shuffle is CRN-addressed like every mid-game shuffle,
    and it matters here: Bolas's Citadel plays off the top.
    """
    picks = ranger_of_eos_pick(g)
    for c in picks:
        remove_card(g.library, c)
        g.hand.append(c)
    g.m["ranger_tutored"] += len(picks)
    crn_shuffle(g, "ranger_of_eos", g.library)


def slaughter_specialist_etb(g):
    """SLAUGHTER SPECIALIST (candidate, 2026-10-12, §0z128): "When this
    creature enters, each opponent creates a 1/1 white Human creature token."
    Benevolent Offering's path once per living opponent: a 1/1 of that
    opponent's own, then an opponent creature entering.

    NOT MODELLED: "Whenever a creature an opponent controls dies, put a +1/+1
    counter on this creature." The pod's creatures are a count that a wipe
    zeroes; nothing kills one at a time (§4). A floor by that clause."""
    for o in list(OPP.living(g)):
        OPP.pod_tokens_given(g, o, "Slaughter Specialist", heard=False)
        g.m["specialist_tokens"] += 1
        creature_entered(g, mine=False, opp=o)


def ginger_etb(g):
    """Ginger, Queen of Sweets: "When Ginger enters, you become the monarch."

    A one-line function rather than the call inline in `resolve`, for §0z38's
    reason: a mutation has to be able to switch off THIS rule alone. Patching
    `opponents.become_monarch` instead disables the crown for the whole test
    file -- which is what the first version of `tests/test_ginger.py` did,
    breaking eight cases where it meant to break one.

    The crown itself stays in `opponents.py`: one implementation for all six
    engines (§0z39), never a karlov copy of it.
    """
    OPP.become_monarch(g)


def gingerbrute_tokens(g, upkeeps: int):
    """Ginger, Queen of Sweets: "At the beginning of EACH upkeep, if you're the
    monarch, create a Gingerbrute token."  Preview text, Scryfall, 2026-09-22.

    EACH UPKEEP IS THE CARD. One a round is a 1/1; four is an engine, and in
    THIS deck the body is not even the point -- every Gingerbrute entering is a
    creature entering, which `creature_entered` turns into a soul-sister
    lifegain EVENT, and events are what this deck's payoffs count. `upkeeps` is
    how many this call stands for: 1 for yours in `upkeep()`, 3 for the pod's,
    taken where the pod's round is modelled. That is `azusa.verdant_kraken_
    tokens`' shape deliberately, rather than a second spelling of it (§0u).

    HASTE IS A REAL CLAUSE, not flavour: the token enters `sick=False` and can
    attack the turn it arrives, which is why this is built here instead of
    through `Game.make_tokens` -- that helper forces `sick=True` and types the
    token as a bare Creature, and widening its signature would put two cards on
    one hook (§0z28).

    WHAT IS OVERSTATED, named rather than hidden: an opponent's upkeep is not a
    real step in this engine -- the pod is one block at the end of your turn
    (§0z30) -- so the pod's three tokens are taken while you still hold the
    crown, before `pod_phase` can take it off you. At a table the crown passes
    partway through the round and the opponents who act after that point make
    no token. The count is therefore a CEILING by however many opponents act
    after the one who takes it, which is at most two tokens in the one round
    the crown changes hands.
    """
    if not g.monarch or g.result is not None:
        return
    for _ in range(int(upkeeps) * g.count("Ginger, Queen of Sweets")):
        tok = Card(name="Gingerbrute token",
                   types=frozenset({"Creature", "Artifact"}),
                   power=1, toughness=1)
        perm = Permanent(card=tok, sick=False, is_token=True)   # haste
        g.board.append(perm)
        g.m["gingerbrutes_made"] += 1
        creature_entered(g, mine=True, entering=perm)


def gingerbrute_sacrifices(g):
    """Gingerbrute: "{2}, {T}, Sacrifice this token: You gain 3 life."

    Taken at end of turn with mana the main phases did not want, and only down
    to `gingerbrute_keep` bodies -- a Gingerbrute is a 1/1 HASTE attacker and
    §0v made width worth something, so converting every one of them to life
    would be the policy error this project keeps paying for (the table in
    CLAUDE.md: four separate conservatisms that each asserted a card does
    nothing). The knob is said out loud and has NOT been swept.

    Three life is small; the EVENT is not, in a deck whose payoffs count
    lifegain triggers rather than life, so this routes through `gain_life`
    like every other event. The sacrifice is a DEATH and calls
    `on_creature_death`, which is where Edgar's trigger reads it.

    The pool is recomputed every iteration (§0z19): `gain_life` can cascade
    into effects that move the board, so a list taken once and indexed into
    would be a snapshot of a live zone.
    """
    keep = int(g.cfg.get("gingerbrute_keep", 2))
    while g.result is None:
        brutes = [p for p in g.board
                  if p.card.name == "Gingerbrute token" and not p.tapped]
        if len(brutes) <= keep:
            return
        if not g.pay({"gen": 2}):
            return
        victim = brutes[0]
        if victim in g.board:
            g.board.remove(victim)
            g.m["gingerbrute_sacs"] += 1
            g.on_creature_death(1, victim)
            gain_life(g, 3)


def end_step(g):
    """Beginning of your end step."""
    # NECROPOTENCE: "Put that card into your hand at the beginning of your
    # next end step" -- the cards Bolas's Citadel's dig exiled to get past
    # the top (`citadel_skip`). Empty without the Citadel.
    if g.necro_exiled:
        g.hand.extend(g.necro_exiled)
        g.necro_exiled.clear()
    # Cosmos Elixir: "draw a card if your life total is greater than your
    # starting life total. OTHERWISE, you gain 2 life." Previously this fired
    # in upkeep, keyed off lifegain_triggers > 0 rather than the life total,
    # and dropped the gain-2 branch — which is itself a Karlov trigger.
    if g.has("Cosmos Elixir"):
        if g.your_life > g.cfg.get("starting_life", 40):
            g.draw(1)
        else:
            gain_life(g, 2)

    # Enlightened Confidant: "at the beginning of your end step, IF YOU GAINED
    # LIFE THIS TURN, surveil 1. If you put a card with mana value less than or
    # equal to the amount of life you gained this turn into your graveyard this
    # way, put that card into your hand."
    #
    # Note what the threshold reads: the TOTAL life gained this turn, not one
    # trigger's worth. This deck gains in ones but gains often, so the gate is
    # usually 4-6 and covers most of the curve. Surveilling a card you cannot
    # pick up is left on top rather than binned — this engine has no top-deck
    # payoff to bin for, so throwing the card away would be a strictly worse
    # play than declining.
    for _ in range(g.count("Enlightened Confidant")):
        if g.life_gained_this_turn <= 0 or not g.library:
            break
        top = g.library[-1]
        if top.mv <= g.life_gained_this_turn:
            g.draw(1)
            g.m["confidant_cards"] += 1


def check_combo(g):
    if g.result is not None:
        return
    if not has_combo_a(g):
        return
    # Sanguine Bond and Vito loop with Exquisite Blood on their own. Vizkopa
    # Guildmage does NOT: its drain is an activated ability costing {1}{W}{B},
    # so it only assembles the loop if that mana is actually available.
    partner = any(g.has(x) for x in COMBO_LOOP)
    if not partner and g.has("Vizkopa Guildmage"):
        if g.can_afford({"gen": 1, "W": 1, "B": 1}):
            partner = True
    if partner:
        # A6 (§0z221): the loop needs its first trigger, and a held answer
        # goes in response at a threat. Re-check what is left after it.
        OPP.held_answer_window(g, "combo", pieces=[
            p for p in g.board if p.card.name in COMBO_A_CARDS
            or p.card.name in COMBO_LOOP or p.card.name == "Vizkopa Guildmage"])
        if not has_combo_a(g) or not (
                any(g.has(x) for x in COMBO_LOOP)
                or g.has("Vizkopa Guildmage")):
            partner = False
    if partner:
        g.m["combo_assembled"] = 1
        g.result = "win"
        g.m["turn_won"] = g.turn
        g.m["win_route"] = 2


# ---------------------------------------------------------------------------
# Casting and turn loop
# ---------------------------------------------------------------------------

def reduce_cost(g, card):
    cost = dict(card.cost)
    # The Wind Crystal: "White spells you cast cost {1} less to cast." Generic
    # only — a cost reduction can never pay a coloured pip, so {W}{W} stays
    # {W}{W} and this deck's one-drops get nothing.
    if g.has("The Wind Crystal") and card.cost.get("W", 0) > 0:
        cost["gen"] = max(0, cost.get("gen", 0) - 1)
    return cost


def lurrus_pool(g):
    """Lurrus of the Dream-Den: "Once during each of your turns, you may cast
    a permanent spell with mana value 2 or less from your graveyard."
    (Scryfall, 2026-09-29; §0z84.) The cards that permission can cast right
    now: none if Lurrus is not out, or it was used this turn. The main phase
    picks among these and the hand by the same priority -- no special
    preference."""
    if (getattr(g, "lurrus_turn", -1) == g.turn
            or not g.has("Lurrus of the Dream-Den")):
        return []
    return [c for c in g.graveyard
            if c.is_permanent and not c.is_land and c.mv <= 2]


def palace_pay(g, ccost) -> int:
    """OPAL PALACE: "{1}, {T}: Add one mana of any color in your commander's
    color identity. If you spend this mana to cast your commander, it enters
    with a number of additional +1/+1 counters on it equal to the number of
    times it's been cast from the command zone this game." Pays the commander
    that way when the rest of the mana covers the {1} (§0z400); returns the
    counters, 0 if it did not."""
    palace = next((p for p in g.board
                   if p.card.name == "Opal Palace" and not p.tapped), None)
    if palace is None:
        return 0
    pip = "W" if ccost.get("W") else "B"
    rest = dict(ccost)
    rest[pip] -= 1
    rest["gen"] = rest.get("gen", 0) + 1
    palace.tapped = True
    if not pay_cost(g, rest):
        palace.tapped = False
        return 0
    n = g.commander_tax // 2 + 1
    g.m["palace_counters"] += n
    return n


def main_phase(g):
    while True:
        g.wear_step()                        # ahead of the turn's spells
        units = g.available_mana()
        if not g.commander_cast:
            ccost = g.commander_cost()
            if can_pay(ccost, units) is not None:
                idx = g.spells_this_turn
                g.spells_this_turn += 1
                counters = palace_pay(g, ccost)
                if not counters:
                    g.pay_from(ccost, units, can_pay(ccost, units))
                cmd_triggers = g.cfg.get("commander_cast_triggers", True)
                if OPP.countered(g, g.commander, idx):
                    g.commander_countered()
                    if cmd_triggers:
                        countered_cast_triggers(g, g.commander)
                    continue
                if cmd_triggers:
                    cast_triggers(g, g.commander)
                g.board.append(Permanent(card=g.commander, sick=True,
                                         counters=counters))
                g.commander_cast = True
                g.karlov_counters = 0
                creature_entered(g, mine=True)
                continue

        options = []
        mode_cost = {}
        xs = {}                  # item 45: the X each option pays
        for c in g.hand:
            if c.is_land:
                continue
            if not OPP.own_wipe_castable(g, c):     # §0z138
                continue
            if OPP.hold_answer(g, c):      # item 24, change 2
                continue
            # §1b: every way the card can be cast, not just the printed
            # cost. No card in this list declares one today; the point is
            # that one CAN, and check_alt_cost_coverage enforces it.
            # Only the card cast is priced (§0z149).
            if c.script == "debt" and g.cfg.get("debt_x", True):  # §0z248, ON
                # ITEM 45 (§0z248): Debt to the Deathless at the LARGEST X
                # the mana affords, never below the old fixed 3
                # (`engine.largest_x`). THE JUDGEMENT: every mana -- each X
                # is two life from each opponent and their total back as ONE
                # lifegain event, so nothing else in hand is weighed against
                # it; the priority order decides what is cast first.
                x = largest_x(c, reduce_cost(g, c), units)
                if x is not None:
                    options.append((c, None))
                    mode_cost[id(c)] = x_cost(c, reduce_cost(g, c), x)
                    xs[id(c)] = x
                continue
            mode = choose_mode_cost(c, OPP.wipe_mode_cost(
                g, c, reduce_cost(g, c), units), units, g=g)
            if mode is not None:
                options.append((c, None))
                mode_cost[id(c)] = mode[0]
        for c in lurrus_pool(g):
            mode = choose_mode_cost(c, reduce_cost(g, c), units, g=g)
            if mode is not None:
                options.append((c, None))
                mode_cost[id(c)] = mode[0]
        if not options:
            break
        pay_of = lazy_pay_of(mode_cost, units)
        pick = lookahead_pick(               # item 18; greedy unless enabled
            g, options, units, lambda it: cast_rank(g, it[0]),   # item 42
            cost_of=lambda it: mode_cost[id(it[0])], pay_of=pay_of)
        card, pay = pick[0], pay_of(pick)
        g.pay_from(mode_cost[id(card)], units, pay)
        if id(card) in xs:
            g.m["x_spells_paid"] += 1        # item 45: paid, countered or not
        if any(c is card for c in g.hand):
            remove_card(g.hand, card)
        else:                        # Lurrus's permission, spent (§0z84)
            at = next(i for i, c in enumerate(g.graveyard) if c is card)
            g.graveyard.pop(at)
            konrad_card(g, card)     # it left your graveyard (§0z153)
            g.lurrus_turn = g.turn
            g.m["lurrus_casts"] += 1
        idx = g.spells_this_turn
        g.spells_this_turn += 1
        if OPP.countered(g, card, idx):
            g.spell_countered(card)
            countered_cast_triggers(g, card)
            konrad_card(g, card)     # from the stack, §0z153
            continue
        resolve(g, card, x=xs.get(id(card)))
        if g.result is not None:
            return


def citadel_land_step(g):
    """If the TOP of the library is a land, play THAT one — before the hand.

    "You may look at the top card of your library any time", so a pilot with
    the Citadel out knows what is on top when they choose which land to play,
    and playing the top one is the line: it spends a land drop you were going
    to spend anyway on a card you would otherwise never see, it keeps the land
    in hand for next turn, AND — the part that matters most — **it unblocks
    the dig.** A land on top that you cannot play stops `citadel_step` dead,
    because you may not skip past it.

    THIS IS A POLICY AND IT IS WORTH MEASURING SEPARATELY. Playing the hand
    land first and only then digging is the naive order, and it asserts that
    the Citadel simply stops whenever a land is on top — which in a 35-land
    list is roughly every third card. That is the shape of the four POLICY
    corrections in CLAUDE.md: a piloting decision, written down as the obvious
    order, that quietly asserts the card does much less than it does.

    The one case where it is worse: the top land enters TAPPED and the hand
    land would not, and you needed that mana this turn. Real but small against
    a free card, and said out loud rather than modelled.
    """
    if not g.has("Bolas's Citadel"):
        return
    while (g.land_drops_used < g.land_drops and g.library
           and g.library[-1].is_land):
        top = g.library.pop()
        perm = enter_land(g, top)          # its own entry rule (§0z115)
        g.land_drops_used += 1
        g.m["citadel_lands"] += 1
        g.play_card_trigger(top)
        run_etb(g, perm)
        after_land_enters(g, perm)


CITADEL = "Bolas's Citadel"
TOP = EN.TOP


def citadel_allin_now(g) -> bool:
    """Is this YOUR turn's dig the all-in one (§0z160, condition 4)?

    THE POLICY IS THE CARD, so every knob here is said out loud whenever the
    Citadel's number is quoted:

      citadel_allin       "never" (default) | "always" | "life" | "outs"
      citadel_allin_life  "life"/"outs": only when this turn BEGAN at this
                          much life or more (0)
      citadel_allin_outs  "outs": only when the library holds at least this
                          many one-card wins, `citadel_outs` (1)
      citadel_allin_turn  DIAGNOSTIC: all-in on this one turn and no other,
                          whatever `citadel_allin` says. It is how
                          `diagnostics/run_citadel_allin.py` asks "at THIS life,
                          on THIS board, is going to 1 worth it?" -- the same
                          seed replayed, so the games are identical up to the
                          turn the policy differs on.

    All-in means the dig runs to `citadel_allin_floor` (1) instead of
    `citadel_life_floor` (10), and that it will cast a card it would
    otherwise stop at -- Debt to the Deathless for nothing, an answer with no
    target, and with `citadel_allin_wipes` your own sweeper -- to see the
    card under it. The life read is the turn's START (`g.turn_life`), so the
    decision does not flip half way down the dig."""
    t = g.cfg.get("citadel_allin_turn")
    if t is not None:
        return g.turn == t
    pol = turn_knob(g, "citadel_allin", "never")
    if pol == "never":
        return False
    if pol == "always":
        return True
    life_ok = g.turn_life >= turn_knob(g, "citadel_allin_life", 0)
    if pol == "life":
        return life_ok
    if pol == "outs":
        return life_ok and citadel_outs(g) >= turn_knob(
            g, "citadel_allin_outs", 1)
    raise ValueError(f"citadel_allin: unknown policy {pol!r}")


def citadel_value_floor(g) -> float:
    """The VALUE dig's floor, by `citadel_floor_mode` (§0z161):

      "clock"  THE DEFAULT, ADOPTED BY THE OWNER 2026-11-01 (§0z161).
               THE POD'S CLOCK: `citadel_clock_mult` (1) x the chip damage
               the next `citadel_clock_rounds` (1) rounds would deal you
               (`opponents.predicted_chip`, every input on the table), plus
               `citadel_clock_pad` (1), and never below `citadel_clock_min`
               (1). Pad 1 is "survive the swing I can see, by one".
      "fixed"  `citadel_life_floor` (10), whatever the table holds: the
               floor before §0z161, and what every Citadel number published
               before 2026-11-01 was measured with.

    Recomputed for every card the dig takes, because the share of the pod's
    swing aimed at you grows with your board, and the dig grows it."""
    mode = turn_knob(g, "citadel_floor_mode", "clock")
    if mode == "fixed":
        return turn_knob(g, "citadel_life_floor", 10.0)
    if mode == "clock":
        return OPP.clock_floor(
            g, pad=turn_knob(g, "citadel_clock_pad", 1.0),
            mult=turn_knob(g, "citadel_clock_mult", 1.0),
            rounds=int(turn_knob(g, "citadel_clock_rounds", 1)),
            minimum=turn_knob(g, "citadel_clock_min", 1.0))
    raise ValueError(f"citadel_floor_mode: unknown mode {mode!r}")


def citadel_floor(g, allin=None) -> float:
    """The life YOUR turn's dig keeps: what it is LEFT with, not what it pays.
    `allin` is the dig's decision, taken once at its start; None asks."""
    if citadel_allin_now(g) if allin is None else allin:
        floor = turn_knob(g, "citadel_allin_floor", 1.0)
    else:
        floor = citadel_value_floor(g)
    return max(0.0, floor)            # no floor is below the rule's, 119.4


def citadel_outs(g) -> int:
    """How many cards in the library win THIS TURN on their own: the missing
    half of a loop whose other half is on the battlefield (COMBO_A_CARDS with
    COMBO_B or DRAIN_ON_GAIN), plus Enlightened Tutor when the missing half
    is an enchantment or artifact it can put on top for the dig.

    FAIR KNOWLEDGE, and only that: the pilot knows the library's CONTENTS --
    the list minus every card they have seen -- but not its order. Counting
    is fair; asking where the cards sit would not be. A DRAIN_ON_GAIN half
    needs a lifegain event after it lands, which this deck makes constantly
    (Soul Warden sees it enter); Vizkopa needs {1}{W}{B}. Both are counted,
    so this is a pilot's count, not a proof of a win."""
    drain = g.cfg.get("exquisite_drain_loop", True)
    partners = COMBO_B + (DRAIN_ON_GAIN if drain else ())
    have_a = has_combo_a(g)
    have_b = any(g.has(x) for x in partners)
    if have_a == have_b:
        return 0                     # neither half, or the loop is already out
    want = set(partners) if have_a else set(COMBO_A_CARDS)
    hits = [c for c in g.library if c.name in want]
    n = len(hits)
    if any(c.types & {"Artifact", "Enchantment"} for c in hits) and any(
            c.name == "Enlightened Tutor" for c in g.library):
        n += 1
    return n


def citadel_cost(g, card) -> float:
    """The life the Citadel charges: the card's mana value WITH X = 0.

    CR 107.3b: a spell with {X} in its mana cost, cast "while paying neither
    its mana cost nor an alternative cost that includes X" has X = 0, and
    the Citadel's own Scryfall ruling says so in as many words (2019-05-03:
    "you must choose 0 as the value of X"). Life equal to mana value is an
    alternative cost that does not include X. So `free_mv`, and Debt to the
    Deathless costs 4 life and drains 0. Until §0z160 this charged `mv` -- 7
    -- and resolved Debt at X = 3: an 18-point drain for 7 life that the card
    cannot make. `citadel_x0=False` restores that."""
    if g.cfg.get("citadel_x0", True):
        return card.free_mv
    return float(card.mv)


def citadel_dead(g, card):
    """Why the dig would rather NOT cast `card` off the top, or None:

      "wipe"  your own sweeper the wipe gate refuses (§0z104), or an overload
              card whose single-target mode has nothing to hit (§0z118) --
              off the top it cannot be overloaded, the life is the
              alternative cost (the Citadel's ruling: no second one)
      "x0"    a card whose whole effect is its X, which is 0 here
      "held"  an answer the main phase would hold: nothing it hits is out
              (`OPP.hold_answer`). Asked only with `citadel_skip` on, since
              without a way past it the dig casts it, as it always did.

    A Damn whose single-target mode IS ready is not dead: it is cast for 2
    life as "destroy target creature" (`citadel_damn_single`), the mode the
    main phase has cast since §0z138 and the dig could not reach."""
    if "wipe" in card.tags:
        if (g.cfg.get("citadel_damn_single", True) and OPP.overload_only(g, card)
                and OPP.single_target_ready(g, card)):
            g.single_mode = card
            return None
        if (g.cfg.get("wipe_gate_all_casts", True)
                and not OPP.should_cast_own_wipe(g, card)):
            return "wipe"
        if OPP.overload_only(g, card):
            return "wipe"
        return None
    if card.x_pips and g.cfg.get("citadel_x0", True):
        return "x0"
    if g.cfg.get("citadel_skip", True) and OPP.hold_answer(g, card):
        return "held"
    return None


def konrad_mill_one(g) -> None:
    """One activation of Syr Konrad's "{1}{B}: Each player mills a card.",
    already paid for: your top card, then each opponent's (`konrad_mill`)."""
    g.m["konrad_mills"] += 1
    top = g.library.pop()
    g.graveyard.append(top)
    konrad_card(g, top)
    for cards in PD.they_mill(g, 1).values():
        for _ in [c for c in cards if "C" in c.types]:
            konrad_card(g, KONRAD_POD_CREATURE)
    return


def top_perm(g):
    """An untapped Sensei's Divining Top, or None."""
    return next((p for p in g.board
                 if p.card.name == TOP and not p.tapped), None)


def citadel_skip(g, floor: float) -> bool:
    """GET PAST THE TOP CARD without casting it (§0z160, condition 5). A land
    with no land drop, a card the floor cannot pay for, or a dead one
    (`citadel_dead`) stopped the dig; with these it does not have to.
    Cheapest way first, and each is one card's text:

      SENSEI'S DIVINING TOP  "{T}: Draw a card, then put this artifact on top
          of its owner's library." The blocker goes to HAND; Top is now on top
          and the dig casts it again for 1 life (MV 1) -- untapped, an
          artifact, so it can do it again. The Citadel's oldest line: your
          library for one life a card, and every recast is a spell cast
          (Aetherflux Reservoir). Main phase only, because recasting an
          artifact is sorcery speed, and only when the floor has the 1 life
          for that recast.
      NECROPOTENCE  "Pay 1 life: Exile the top card of your library face
          down. Put that card into your hand at the beginning of your next
          end step." To hand at the end step (`g.necro_exiled`).
      SYR KONRAD  "{1}{B}: Each player mills a card." Mana, not life, but the
          card is gone.
      ENLIGHTENED TUTOR, from hand for {W}: its search SHUFFLES, so the
          blocker leaves the top, and it puts the wanted artifact or
          enchantment there for the dig.

    Optional, so `draw_is_safe` (§0z42) guards each, as it guards every
    optional draw and Konrad's own mill. `citadel_skip=False` is the old dig,
    which stopped."""
    if not g.cfg.get("citadel_skip", True) or len(g.library) < 2:
        return False
    if not draw_is_safe(g, 1):
        return False
    top = top_perm(g)
    if top is not None and g.your_life - 1 >= floor:
        EN.tap_top(g, top, "citadel")
        g.m["citadel_skips_top"] += 1
        return True
    if g.has("Necropotence") and g.your_life - 1 >= floor:
        g.necro_exiled.append(g.library.pop())
        EN.pay_life(g, 1)
        g.m["necro_life_paid"] += 1
        g.m["citadel_skips_necro"] += 1
        return True
    if (g.cfg.get("konrad_text", True) and g.has("Syr Konrad, the Grim")
            and pay_cost(g, {"gen": 1, "B": 1})):
        konrad_mill_one(g)
        g.m["citadel_skips_konrad"] += 1
        return True
    tutor = next((c for c in g.hand if c.name == "Enlightened Tutor"), None)
    if tutor is not None and pay_cost(g, reduce_cost(g, tutor)):
        # "Search your library for an artifact or enchantment card, reveal
        # it, then shuffle and put that card on top." The shuffle takes the
        # blocker off the top and the card it puts there is the one the
        # want order asks for -- the missing half of a loop first
        # (`KarlovGame.want_tier`). Cast from hand, so it is a spell like any
        # other: counterable, and a cast trigger.
        remove_card(g.hand, tutor)
        idx = g.spells_this_turn
        g.spells_this_turn += 1
        g.m["citadel_skips_tutor"] += 1
        if OPP.countered(g, tutor, idx):
            g.spell_countered(tutor)     # §0z328: the watch counters it lacked
            countered_cast_triggers(g, tutor)
            konrad_card(g, tutor)
            return True
        resolve(g, tutor)
        return True
    return False


def citadel_spin(g, floor: float) -> bool:
    """SENSEI'S DIVINING TOP for the dig: "{1}: Look at the top three cards
    of your library, then put them back in any order." Once per dig, on
    mana the main phase left, BEFORE the first card is taken.

    The order is the dig's, not the draw step's (`engine.stack_top` orders
    for the draw): the shared want order, then stably by what the dig can
    use -- one land first while a land drop is left, then the spells the
    floor can pay for, then those it cannot, then the dead and the second
    land. A card on top the dig cannot take ends it or costs a skip, so the
    order is worth life. `citadel_spin=False` is the old dig."""
    if (not g.cfg.get("citadel_spin", True) or top_perm(g) is None
            or len(g.library) < 2 or not pay_cost(g, {"gen": 1})):
        return False
    k = min(3, len(g.library))
    cards = g.library[-k:]
    del g.library[-k:]
    land_ok = g.land_drops_used < g.land_drops
    land_first = []

    def bucket(c):
        if c.is_land:
            if land_ok and not land_first:
                land_first.append(c)
                return 0
            return 3
        if g.your_life - citadel_cost(g, c) < floor:
            return 2
        return 1
    order = sorted(want_order(g, cards), key=bucket)
    g.library.extend(reversed(order))
    g.m["citadel_spins"] += 1
    return True


def citadel_cast(g, top, cost: float, idx=None) -> None:
    """Cast the top card for `cost` life: the ONE cast path off the top, for
    your main phases and the pod's turn. `idx` is the counter roll's slot
    (the pod's turn passes its own); None takes the next of your turn's.
    THE SPELL IS STILL COUNTERABLE: it is cast, so it goes through
    `OPP.countered` like any other."""
    g.library.pop()
    EN.pay_life(g, cost)
    g.m["citadel_life_spent"] += cost
    g.m["citadel_casts"] += 1
    if idx is None:
        idx = g.spells_this_turn
        g.spells_this_turn += 1
    if OPP.countered(g, top, idx):
        g.spell_countered(top)
        countered_cast_triggers(g, top)
        konrad_card(g, top)      # from the stack, §0z153
        return
    resolve(g, top, x0=bool(top.x_pips) and g.cfg.get("citadel_x0", True))


def citadel_step(g):
    """Bolas's Citadel: play off the TOP of the library, paying LIFE. One
    pass of YOUR main phase's dig; `citadel_main` repeats it.

    "You may play lands and cast spells from the top of your library. If you
    cast a spell this way, pay life equal to its mana value rather than pay
    its mana cost."

    THE POLICY IS THE CARD, and it is a judgement call rather than a
    measurement -- say the floor out loud whenever this card's number is
    quoted (`citadel_floor`: 10 by default, `citadel_allin` for the dig that
    goes to 1). The way the Citadel is actually piloted is to spend LARGE
    amounts of life digging toward a combo or a board the table cannot beat,
    not to cast one cheap spell and stop. A conservative floor would assert
    the card is a value engine, which is the class of error of every POLICY
    correction in CLAUDE.md.

    This is the deck that can afford it: karlov gains 55.9 life a game and its
    life-share of losses is the lowest of the three measured (0.20). Life here
    is a RESOURCE, and since §0z7/§0i it is a real one -- life costs are
    charged, so the dig is priced rather than free.

    Faithful, and worth stating:

      LIBRARY ORDER IS FORCED. You cannot reorder the top except with a card
      that says so (Sensei's Divining Top, `citadel_spin`), so this casts in
      the order the shuffle produced. What stops it -- a land with no land
      drop, a card the floor cannot pay, a dead card -- it gets past only
      with a card that says it can (`citadel_skip`), else it STOPS. It never
      scans ahead for the combo piece.
      IT PAYS MANA VALUE WITH X = 0 (`citadel_cost`, CR 107.3b).
      THE SPELL IS STILL COUNTERABLE (`citadel_cast`).

    **IT WAS CALLED A CEILING FOR QUEUED ITEM 17, AND THAT WAS MEASURED AND
    FALSE** (§0z42, 2026-09-22): decking loses, and the dig stopped at a land
    or the floor long before the library ran out. Every way past the top this
    adds is an OPTIONAL draw or mill, so `draw_is_safe` guards it.

    Returns True if it did anything, so the caller can run `main_phase` again
    for what the dig unlocked. Returns False instantly when the card is not on
    the battlefield, which is what keeps every Citadel-less game -- and so
    every other deck and every Citadel-less karlov number -- bit-identical.
    """
    if not g.has(CITADEL):
        return False
    allin = citadel_allin_now(g)
    floor = citadel_floor(g, allin)
    did = False
    citadel_spin(g, floor)
    while g.library and g.result is None:
        floor = citadel_floor(g, allin)    # the clock floor moves (§0z161)
        # A CARD TAKEN OFF THE TOP LEAVES THE LIBRARY AS A DRAW DOES, and
        # the next draw step from an empty one loses (§0z42). With Top
        # looping, the dig can now get there; the pilot stops where every
        # optional draw stops, `decking_reserve` cards from the bottom.
        # `citadel_decking_guard=False` is the dig that never asked.
        if (g.cfg.get("citadel_decking_guard", True)
                and not draw_is_safe(g, 1)):
            g.m["citadel_stop_library"] += 1
            break
        top = g.library[-1]
        if top.is_land:
            # "You may play LANDS ... from the top" — it uses the land drop,
            # so it competes with the land already played from hand.
            if g.land_drops_used >= g.land_drops:
                if citadel_skip(g, floor):
                    did = True
                    continue
                g.m["citadel_stop_land"] += 1
                break
            g.library.pop()
            perm = enter_land(g, top)      # its own entry rule (§0z115)
            g.land_drops_used += 1
            g.m["citadel_lands"] += 1
            # THE SAME TWO HOOKS `engine.play_land` RUNS, and leaving them out
            # was a real bug rather than a simplification: Radiant Fountain
            # gains 2 life on arrival and this is the deck where a lifegain
            # EVENT is the engine, so a land played off the top would have
            # skipped a Karlov trigger.
            g.play_card_trigger(top)
            run_etb(g, perm)
            after_land_enters(g, perm)
            did = True
            continue
        cost = citadel_cost(g, top)
        # The floor is a floor on what you are LEFT with, not on what you pay.
        if g.your_life - cost < floor:
            if citadel_skip(g, floor):
                did = True
                continue
            g.m["citadel_stop_floor"] += 1
            break
        # YOUR OWN SWEEPER IS A CHOICE (§0z104): "you MAY cast spells from
        # the top". A Damn on top once wiped a board the pilot was winning
        # with -- 38 of this deck's 439 own wipes. A wipe the gate refuses
        # STOPS the dig unless something gets past it. Off the top Damn is
        # "destroy target creature" (the life is its alternative cost, so no
        # overload, §0z118), cast as that when it has a target.
        why = citadel_dead(g, top)
        if why is not None:
            if citadel_skip(g, floor):
                g.single_mode = None
                did = True
                continue
            if why == "wipe" and not (allin and g.cfg.get("citadel_allin_wipes",
                                                          False)):
                g.m["citadel_wipe_held"] += 1
                break
            if why == "x0" and not allin:
                g.m["citadel_x0_held"] += 1
                break
            # "held", or all-in: cast it anyway to see the card under it.
            g.m[f"citadel_dead_cast_{why}"] += 1
        citadel_cast(g, top, cost)
        did = True
        if g.result is not None:
            return did
    # "{T}, Sacrifice ten nonland permanents: Each opponent loses 10 life."
    # ONLY WHEN IT IS LETHAL, which is a DELIBERATELY CONSERVATIVE reading and
    # therefore a floor on this half. Sacrificing ten permanents is otherwise
    # catastrophic — it is the whole board — and the model has no way to value
    # "I am about to lose anyway". The 10 is per opponent, so the pod total is
    # 10 * pod_size and `deal_pod_damage` divides it back out (§0z9).
    citadel = next((p for p in g.board
                    if p.card.name == CITADEL and not p.tapped), None)
    if citadel is not None and g.result is None:
        fodder = [p for p in g.board if not p.card.is_land]
        alive = OPP.living(g)
        if len(fodder) >= 10 and alive and all(o.life <= 10 for o in alive):
            citadel.tapped = True
            with OPP.simultaneous(g):
                for p in fodder[:10]:
                    OPP.destroy(g, p, destroys=False)      # a sacrifice
            g.deal_pod_damage(10.0 * OPP.pod_size(g), each=True)
            g.m["citadel_drains"] += 1
    return did


def citadel_main(g) -> None:
    """The dig and the main phase, AS OFTEN AS EITHER UNLOCKS THE OTHER
    (§0z160, condition 1). The dig can put a land on the battlefield (mana),
    a card in hand (Top), a tutor's target on top; the main phase can put a
    card on top (Enlightened Tutor) or spend the mana a spin wanted. One
    pass each, as before §0z160, left the second half on the table.
    `citadel_main_loop=False` is the one pass. No-ops without the Citadel."""
    while citadel_step(g):
        main_phase(g)
        if g.result is not None or not g.cfg.get("citadel_main_loop", True):
            return


def citadel_pod_window(g, when: str) -> int:
    """INSTANTS OFF THE TOP ON THE POD'S TURN (§0z160, condition 2). The
    Citadel's permission has no timing of its own -- "You must follow the
    normal timing permissions and restrictions of the cards you play from
    your library" (Scryfall ruling, 2019-05-03) -- so an instant on top can
    be cast whenever an instant can. Until §0z160 the dig ran in your main
    phase only, which made every instant on top wait for your turn.

    `when` is the window, and each matches the hand's (`opponents.py`):

      "pieces"  an opponent's combo is GOING OFF (`pod_wins.stopped`): an
                answer on top that hits a piece of it is cast at it.
      "end"     the end of the pod's round (`end_step_answers`'s): an answer
                on top is cast at what `answer_target` aims at; any other
                instant on top -- Enlightened Tutor, Benevolent
                Offering -- is cast for its own sake.

    An answer with nothing to hit is LEFT ON TOP: you draw it and hold it,
    which is what the hand does. No lands (not your turn) and no skips (a
    land drawn next turn is not a loss). The floor is the value dig's,
    `citadel_value_floor`: going to 1 is a decision about winning on YOUR
    turn, and an instant on theirs does not win. A response is cast, so its
    cast triggers fire (Aetherflux counts the spells of THIS turn, the
    pod's); the pod does not counter a response. `citadel_pod_instants=False` is the old
    main-phase-only dig."""
    if (not g.cfg.get("citadel_pod_instants", True) or g.result is not None
            or not g.has(CITADEL)):
        return 0
    n = 0
    while g.library and g.result is None and draw_is_safe(g, 1):
        floor = citadel_value_floor(g)
        top = g.library[-1]
        if "Instant" not in top.types or "wipe" in top.tags:
            break
        cost = citadel_cost(g, top)
        if g.your_life - cost < floor:
            break
        reach = OPP.ANSWERS.get(top.name)
        if reach is None:
            if when != "end":
                break
            own = g.spells_this_turn
            g.pod_spells += 1
            g.spells_this_turn = g.pod_spells   # Aetherflux: THIS turn
            try:
                citadel_cast(g, top, cost, idx=own + g.pod_spells - 1)
            finally:
                g.spells_this_turn = own
            g.m["citadel_pod_casts"] += 1
            n += 1
            continue
        if not (OPP.responses_on(g) and OPP.pod_threats_on(g)):
            break
        if when == "pieces":
            def aim():
                return OPP.W.target_now(g, reach)
        else:
            def aim():
                return OPP.answer_target(g, reach)
        if aim() is None:
            break
        g.library.pop()
        EN.pay_life(g, cost)
        g.m["citadel_life_spent"] += cost
        g.m["citadel_casts"] += 1
        g.m["citadel_pod_casts"] += 1
        g.m[f"citadel_pod_answers_{when}"] += 1
        own = g.spells_this_turn
        g.pod_spells += 1
        g.spells_this_turn = g.pod_spells
        try:
            cast_triggers(g, top)
        finally:
            g.spells_this_turn = own
        OPP.spell_life_loss(g, top)
        g.graveyard.append(top)
        for _ in range(reach.n):
            pick = aim()
            if pick is None or not OPP.pay_ward(
                    g, OPP.aimed(*pick)):               # §0z343
                break
            OPP.remove_threat_piece(
                g, *pick, OPP.PP.answer_fate(top.name, reach))
            OPP.pod_gift(g, pick[0], top.name, thing=pick[1])  # §0z241
        n += 1
    return n


def cast_triggers(g, card):
    """Everything in this deck that says "whenever you cast a spell".

    A CAST trigger, so it fires whether or not the spell is then countered
    (§0z151, `cast_triggers_countered`), and for the commander too, which is a
    spell (`commander_cast_triggers`). Until §0z151 both lived in `resolve`,
    so a countered spell and the commander set off neither.
    """
    # Aetherflux Reservoir: "whenever you cast a spell, you gain 1 life for
    # each spell you've cast this turn." This is the card's actual engine and
    # was missing entirely — only the pay-50 kill was modelled.
    if g.has("Aetherflux Reservoir"):
        gain_life(g, g.spells_this_turn)

    # Extort: "whenever you cast a spell, you may pay {W/B}; if you do, each
    # opponent loses 1 life and you gain that much." Once per SOURCE per spell,
    # so two extorters on the battlefield is two triggers and two payments.
    for _ in range(g.count("Blind Obedience") + g.count("Crypt Ghast")):
        if not pay_extort(g):
            break
        n = len(OPP.living(g))
        dealt = OPP.damage_each(g, 1)
        g.m["damage"] += dealt
        g.m["drain_damage"] += dealt
        g.m["extort_triggers"] += 1
        gain_life(g, n)


def countered_cast_triggers(g, card):
    """A countered spell was still cast (§0z151)."""
    if g.cfg.get("cast_triggers_countered", True):
        cast_triggers(g, card)


def resolve(g, card, x0=False, x=None):
    """`x0`: the spell was cast with X = 0 (CR 107.3b) -- Bolas's Citadel's
    life is an alternative cost that does not include X (`citadel_cost`).
    `x`: the X the main phase paid (item 45, §0z248); None is the old fixed
    X, `x_pips`."""
    g.m["spells_cast"] += 1
    if card.name in g.cfg.get("watch", ()):
        g.m["cast_test_card"] = 1
        g.m["test_card_turn"] = min(g.m["test_card_turn"], g.turn)

    cast_triggers(g, card)

    if card.name == "Austere Command":
        austere_command(g, card)
    elif "wipe" in card.tags:
        paid = g.m["deluge_life_paid"]
        there = list(g.board)
        OPP.resolve_own_wipe(g, spare_own="onesided" in card.tags, card=card)
        if card.name == "Toxic Deluge":
            deluge_minus(g, g.m["deluge_life_paid"] - paid, there)
        if card.name == "Farewell":
            farewell_graveyards(g)
    if card.lifegain:
        gain_life(g, card.lifegain)
    if card.drain:
        drain(g, card.drain)
    if card.script == "benevolent_offering":
        benevolent_offering(g)
    if card.script == "debt" and x0:
        # X = 0: each opponent loses 0 and you gain 0, which is NO lifegain
        # event (CR 119.9) -- nothing for Karlov or a drain to see.
        g.m["debt_x0"] += 1
    elif card.script == "debt":
        # "Each opponent loses two times X life. You gain life equal to the
        # life lost this way." With X=3 that is 6 per opponent, and the life
        # gain is ONE event for the total — not one event per opponent. The
        # old loop created three Karlov triggers where the card makes one.
        if x is None:
            x = card.x_pips
        else:
            g.m["debt_x_casts"] += 1          # item 45, §0z248
            g.m["debt_x"] += x
        n = len(OPP.living(g))
        total = 2 * x * n
        dealt = OPP.damage_each(g, 2 * x)
        g.m["damage"] += dealt
        g.m["drain_damage"] += dealt
        gain_life(g, total)
    if card.script == "draw2":
        g.draw(2)
    if card.name == "Enlightened Tutor":
        enlightened_tutor(g)
    elif card.name == TECHNIQUE:
        # "Search your library for a card, put that card into your hand, then
        # shuffle." (Candidate, §0z401; its sneak is `keywords`'.) The pick is
        # the shared want order: the loop's missing half, else the best.
        pick = tutor_take(g, [c for c in g.library if not c.is_land],
                          "splinters_technique")
        if pick is not None:
            g.hand.append(pick)
            g.m["technique_found"] += 1

    if card.is_permanent:
        enter_permanent(g, card)
        # Offspring {2}{B}: an additional cost paid as you cast, which creates a
        # 1/1 token copy on ETB. The copy has the same lifegain trigger, so it
        # carries the same name here and gain_life() counts both.
        if card.name == "Starscape Cleric":
            if g.pay({"gen": 2, "B": 1}):
                tok = Card(name="Starscape Cleric",
                           types=frozenset({"Creature"}), power=1, toughness=1,
                           flying=True)   # a token COPY, so it flies
                tperm = Permanent(card=tok, sick=True, is_token=True)
                g.board.append(tperm)
                creature_entered(g, mine=True, entering=tperm)
                g.m["offspring_paid"] += 1
        check_combo(g)
    else:
        g.graveyard.append(card)


def deluge_minus(g, x, there) -> None:
    """TOXIC DELUGE: "All creatures get -X/-X until end of turn" -- your
    survivors too (§0z400), of what was `there` as it resolved: not a Zombie
    Kalitas makes of one it killed (611.2c)."""
    ids = frozenset(id(p) for p in g.board if is_creature_now(g, p.card)
                    and any(p is q for q in there))
    if x > 0 and ids:
        g.deluge_shrink = (g.turn, int(x), ids)
        g.shrunk_on = g.turn
        g.m["deluge_shrunk"] += len(ids)


def farewell_graveyards(g) -> None:
    """FAREWELL: "Exile all graveyards", a fourth mode, chosen when the pod's
    hold more mana value of creatures than yours (§0z400)."""
    theirs = sum(c.mv for o in OPP.living(g) if o.deck is not None
                 for c in o.deck.graveyard if c.kind == "creature")
    if theirs <= sum(c.mv for c in g.graveyard if c.is_creature):
        return
    while OPP.exile_a_graveyard(g):
        pass
    gone, g.graveyard[:] = list(g.graveyard), []
    for c in gone:
        konrad_card(g, c)               # it left your graveyard
    g.m["farewell_yards"] += 1


def austere_modes(g) -> tuple:
    """AUSTERE COMMAND: "Choose two -- destroy all artifacts; all
    enchantments; all creatures with mana value 3 or less; 4 or greater."
    THE POLICY (§0z400): the two that take the most from the pod over what
    they take from you, in the wipe gate's unit; ties keep the creatures."""
    def perms(letter, kind):
        theirs = sum(PP.worth(p.mv) for o in OPP.living(g) for p in o.perms
                     if letter in p.types)
        return theirs - sum(PP.worth(p.card.mv) for p in g.board
                            if kind in p.card.types and not p.card.is_land
                            and not p.is_token
                            and not is_creature_now(g, p.card))

    def bodies(fits):
        theirs = sum(b.power for o in OPP.living(g)
                     for b in OPP.pod_bodies(g, o) if fits(b.mv))
        return theirs - sum(g.power_of(p) for p in g.board
                            if is_creature_now(g, p.card) and fits(p.card.mv))
    worth = {"low": bodies(lambda mv: mv <= 3),
             "high": bodies(lambda mv: mv >= 4),
             "A": perms("A", "Artifact"), "E": perms("E", "Enchantment")}
    order = sorted(("low", "high", "A", "E"), key=lambda k: -worth[k])
    return tuple(order[:2])


def austere_command(g, card) -> None:
    """Both creature modes are the shared sweeper's; any other pair is played
    here, in the order printed (§0z400)."""
    modes = austere_modes(g)
    if set(modes) == {"low", "high"}:
        OPP.resolve_own_wipe(g, card=card)
        return
    g.m["austere_other_modes"] += 1
    TR.brace(g, card)
    with OPP.simultaneous(g):
        for letter, kind in (("A", "Artifact"), ("E", "Enchantment")):
            if letter not in modes:
                continue
            for o in OPP.living(g):
                if not TR.braced(o, card, creature=False):
                    for p in [p for p in o.perms if letter in p.types]:
                        PP.leave(g, o, p, "destroy")
                    if letter == "A":
                        OPP.rival_treasures_lost(g, o)
            for p in [p for p in g.board
                      if kind in p.card.types and not p.card.is_land]:
                OPP.destroy(g, p, destroys=True)
            if letter == "A":
                OPP.sweep_counted_tokens(g, "destroy")
        for key, fits in (("low", lambda mv: mv <= 3),
                          ("high", lambda mv: mv >= 4)):
            if key not in modes:
                continue
            for o in OPP.living(g):
                if TR.braced(o, card):
                    continue
                OPP.kill_pod_bodies(g, o, lambda b: fits(b.mv), destroy=True)
                if key == "low":
                    OPP.kill_birds(g, o)
            for p in [p for p in g.board if is_creature_now(g, p.card)
                      and not p.card.is_land and fits(p.card.mv)]:
                OPP.destroy(g, p, destroys=True)
    g.m["own_wipes_cast"] += 1


def enlightened_tutor(g):
    """ENLIGHTENED TUTOR (item 24 change 4; was KNOWN_BLIND here), verified
    against Scryfall 2026-10-14: "Search your library for an artifact or
    enchantment card, reveal it, then shuffle and put that card on top."

    The pick is the shared want order (`engine.want_best`), whose karlov tier
    is the missing half of the loop (`KarlovGame.want_tier`); otherwise the
    deck's priority, which puts Exquisite Blood and Sanguine Bond first. It
    costs the next draw, which is the card's real price. NOT modelled: the
    answer a pilot would fetch for the TABLE (§4), so a floor."""
    pool = [c for c in g.library
            if c.is_permanent and c.types & {"Artifact", "Enchantment"}
            and not c.is_land]
    pick = tutor_take(g, pool, "enlightened_tutor")
    if pick is not None:
        g.library.append(pick)


def top_spin(g, where: str) -> None:
    """SENSEI'S DIVINING TOP (item 24 change 4; was KNOWN_BLIND here),
    verified against Scryfall 2026-10-14: "{1}: Look at the top three cards
    of your library, then put them back in any order."

    THE POLICY, the owner's (2026-10-14): ONCE A TURN, for {1}, before the
    draw step. `where="left_up"` is the pod's end step, paid from mana left
    untapped through the pod's turn (called before the untap); `"upkeep"` is
    the fallback when nothing was left up, paid from this turn's mana and
    before Dark Confidant reveals. The order is the shared want order
    (`engine.stack_top`). "{T}: Draw a card, then put this artifact on top"
    is `engine.top_for`'s (§0z382).
    """
    if not g.has("Sensei's Divining Top") or g.top_turn == g.turn:
        return
    if len(g.library) < 2 or g.result is not None:
        return
    if not pay_cost(g, {"gen": 1}):
        return
    g.top_turn = g.turn
    g.top_known = tuple(id(c) for c in stack_top(g, 3))
    g.m["top_spins"] += 1
    if where == "upkeep":
        g.m["top_spins_upkeep"] += 1


def enter_permanent(g, card):
    """A nonland permanent card enters under your control: resolving (from
    `resolve`) or put there by an effect (Sun Titan). Its own enter
    triggers fire either way; offspring is a CAST cost and stays in
    `resolve`. Extracted from `resolve` for Sun Titan (item 24) -- the cast
    path runs exactly the calls it ran before."""
    perm = Permanent(card=card, sick=not card.haste)
    if g.cfg.get("sorin_loyalty", True):
        enter_loyalty(perm)          # Vengeful Bloodlord, §0z153
    if card.name == "Sorin, Solemn Visitor":
        perm.counters = 4
    g.board.append(perm)
    if is_creature_now(g, card):
        creature_entered(g, mine=True, entering=perm)
    if card.script == "ginger":
        ginger_etb(g)
    if card.script == "ranger_of_eos":
        ranger_of_eos_etb(g)
    if card.script == "slaughter_specialist":
        slaughter_specialist_etb(g)
    if card.name == "Sun Titan":
        sun_titan(g)          # "whenever this creature ENTERS or attacks"
    return perm


def sun_titan(g):
    """SUN TITAN (item 24; was KNOWN_BLIND here while shilgengar and trostani
    modelled it): "Whenever this creature enters or attacks, you may return
    target permanent card with mana value 3 or less from your graveyard to
    the battlefield." The pick is `engine.sun_titan_pick`, shared. "You may"
    is always taken: nothing this deck returns is a drawback. A land comes
    back by its own entry rule (a fetchland is cracked again)."""
    card = sun_titan_pick(g.graveyard)
    if card is None:
        return
    at = next(i for i, c in enumerate(g.graveyard) if c is card)
    g.graveyard.pop(at)
    konrad_card(g, card)                   # §0z153
    g.m["sun_titan_returns"] += 1
    if card.is_land:
        perm = enter_land(g, card)
        g.play_card_trigger(card)          # Radiant Fountain, as play_land
        after_land_enters(g, perm)
    else:
        enter_permanent(g, card)
        check_combo(g)


def combat(g):
    """The module's entry point, kept for its callers: combat is
    `engine.BaseGame.combat` through this engine's hooks (§0z328)."""
    g.combat()


def may_attack(g, p) -> bool:
    """Does the pilot attack with this permanent? Untapped, unsick, a
    creature now, and not one whose {T} ability is the card: Mother of Runes
    (`OPP.holds_back`) and, since item 24, Soulmender (`soulmender_tap`)."""
    return (is_creature_now(g, p.card) and not p.tapped and not p.sick
            and not OPP.holds_back(g, p)
            and not (p.card.name == "Soulmender"
                     and g.cfg.get("soulmender_tap", True)))


def soulmender_step(g):
    """SOULMENDER (item 24; was KNOWN_BLIND): "{T}: You gain 1 life." Each
    activation is a lifegain EVENT, which is the whole of this deck (Karlov's
    counters, the soul sisters' payoffs, Exquisite Blood's partners).

    THE POLICY, said out loud: Soulmender never attacks (`may_attack`) and is
    tapped at your end step, once per untap, when it is not summoning sick
    (CR 302.6: a {T} ability needs it). A 1/1 attacker is chump-blocked or
    deals 1; the tap is a trigger. `soulmender_tap=False` is the naive pilot,
    who attacks with it and never taps it -- the old blank."""
    if not g.cfg.get("soulmender_tap", True):
        return
    for p in list(g.board):
        if (p.card.name == "Soulmender" and not p.tapped and not p.sick
                and g.result is None):
            p.tapped = True
            g.m["soulmender_taps"] += 1
            gain_life(g, 1)


def reclamation_step(g, recast: bool):
    """PHYREXIAN RECLAMATION (item 24; was KNOWN_BLIND): "{1}{B}, Pay 2 life:
    Return target creature card from your graveyard to your hand."

    THE POLICY, said out loud. Two windows:
      recast=True   before the postcombat main phase, only when the mana
                    left also pays the card's own cost, so it is cast THIS
                    turn by `main_phase` (which may still prefer something
                    else in hand -- the return is not wasted, only slower).
      recast=False  at the end step, on mana nothing else wanted, as many
                    times as it pays: the card waits in hand for next turn.
    The pick is the highest-`priority` creature card, then the larger. Life
    is paid only while it leaves you above `reclamation_life_floor` (10):
    life decides games since pod v3 (CLAUDE.md), and this deck's life is a
    resource it gains in ones."""
    if not g.has("Phyrexian Reclamation"):
        return
    floor = g.cfg.get("reclamation_life_floor", 10)
    while (g.result is None and g.your_life - 2 > floor
           and EN.can_pay_life(g, 2)):
        pool = [c for c in g.graveyard if c.is_creature]
        if not pool:
            return
        card = max(pool, key=lambda c: (c.priority, c.mv))
        need = {"gen": 1, "B": 1}
        if recast:
            need = dict(reduce_cost(g, card))
            need["gen"] = need.get("gen", 0) + 1
            need["B"] = need.get("B", 0) + 1
        if not g.can_afford(need):
            return
        if not g.can_afford({"gen": 1, "B": 1}):
            return
        # The whole cost before any trigger resolves (601.2h, 603.3b): a
        # Pristine Talisman tapped for it gains 1 life, which at 50 fired
        # Aetherflux Reservoir and left 1 life to pay 2 with (§0z370).
        EN.pay_life(g, 2)
        g.m["reclamation_life_paid"] += 2
        pay_cost(g, {"gen": 1, "B": 1})
        if g.result is not None:
            return
        at = next(i for i, c in enumerate(g.graveyard) if c is card)
        g.hand.append(g.graveyard.pop(at))
        konrad_card(g, card)               # §0z153
        g.m["reclamation_returns"] += 1
        if recast:
            return                 # one, to be cast now


def jitte_perm(g):
    return next((p for p in g.board if p.card.name == "Umezawa's Jitte"),
                None)


def jitte_holder(g):
    """The creature the Jitte is equipped to, or None (`attach.bearer`). AN
    ATTACHMENT IS TO ONE JITTE OBJECT (§0z136): one that left and came back --
    the pod's removal, then Sun Titan -- is unattached, with no counters
    (400.7)."""
    jp = jitte_perm(g)
    if g.jitte_bound is not jp:
        g.jitte_bound, g.jitte_counters = jp, 0
    return AT.bearer(g, "Umezawa's Jitte")


def jitte_equip(g):
    """UMEZAWA'S JITTE (item 24; was KNOWN_BLIND), verified 2026-10-13:
    "Whenever equipped creature deals combat damage, put two charge counters
    on Umezawa's Jitte. Remove a charge counter: Choose one -- Equipped
    creature gets +2/+2 until end of turn; Target creature gets -1/-1 until
    end of turn; You gain 2 life. Equip {2}"

    EQUIP, at the end of the precombat main phase (sorcery speed), on mana
    the main phase left, when the Jitte is unattached or on a creature that
    will not attack. The holder is the commander if it attacks, else the
    attacker with the most power: every attacker deals combat damage here --
    to a player or to the chump blocker the pod assigns -- so the choice
    only matters for which body the pod's removal must find."""
    jp = jitte_perm(g)
    if jp is None:
        return
    holder = jitte_holder(g)
    if holder is not None and may_attack(g, holder):
        return
    cands = [p for p in g.board
             if may_attack(g, p) and not AT.shrouded(g, p)]
    if not cands:
        return
    cmd = next((p for p in cands if p.card is g.commander), None)
    target = cmd or max(cands, key=g.power_of)
    if AT.equip(g, "Umezawa's Jitte", target):
        g.m["jitte_equips"] += 1


def lifelink_abilities(g, attackers, granted) -> set:
    """VITO, "{3}{B}{B}: Creatures you control gain lifelink until end of
    turn", and VIZKOPA GUILDMAGE, "{1}{W}{B}: Target creature gains lifelink
    until end of turn" and "{1}{W}{B}: Whenever you gain life this turn, each
    opponent loses that much life" (§0z372). THE POLICY: as attacks are
    declared, on mana the main phase left. Vito with two attackers that lack
    lifelink; then the Guildmage, lifelink on the strongest if no attacker
    has it, and the drain with whatever pays for it. `lifelink_abilities`
    False: neither is used."""
    if not g.cfg.get("lifelink_abilities", True):
        return granted
    without = [p for p in attackers
               if id(p) not in granted and not has_lifelink(g, p)]
    if (g.has("Vito, Thorn of the Dusk Rose") and len(without) >= 2
            and pay_cost(g, {"gen": 3, "B": 2})):
        granted, without = granted | {id(p) for p in attackers}, []
        g.m["vito_grants"] += 1
    if not g.has("Vizkopa Guildmage") or not attackers:
        return granted
    cost = {"gen": 1, "W": 1, "B": 1}
    if len(without) == len(attackers):
        if not pay_cost(g, cost):
            return granted
        granted = granted | {id(max(attackers, key=g.power_of))}
        g.m["vizkopa_lifelinks"] += 1
    while pay_cost(g, cost):
        g.vizkopa_drains = (g.turn, vizkopa_drains(g) + 1)
        g.m["vizkopa_drains"] += 1
    return granted


def vizkopa_drains(g) -> int:
    """How many of the Guildmage's drains wait for lifegain this turn."""
    turn, n = getattr(g, "vizkopa_drains", (0, 0))
    if g.in_pod_phase or not getattr(g, "my_turn", True):
        return 0                        # "this turn" was yours, §0z400
    return n if turn == g.turn else 0


def jitte_shrink(g) -> None:
    """The Jitte's "-1/-1 until end of turn" (§0z372). THE POLICY: only what
    a removal spell would be spent on, a creature of a combo or an
    engine, that the counters kill, the dearest first; every other counter
    is life (`jitte_minus` False: every counter). One with a ward is left
    alone: each counter would owe it again."""
    name = "Umezawa's Jitte"
    while g.cfg.get("jitte_minus", True) and g.jitte_counters > 0:
        reach = OPP.Reach(frozenset({"Creature"}), 1, g.jitte_counters, 0,
                          False, True, name)
        pick = OPP.answer_target(g, reach)
        if pick is not None and OPP.aimed(*pick).ward is None:
            need = OPP.aimed(*pick).toughness
            OPP.remove_threat_piece(g, *pick, "dies")
        else:
            found = [(b.mv, -i, k, o) for i, o in enumerate(g.opponents)
                     if o.alive
                     for k, b in enumerate(OPP.pod_bodies(g, o))
                     if b.ward is None and PD.engine_body(g, b)
                     and b.toughness - OPP.marked_on(g, b) <= g.jitte_counters
                     and OPP.aimable(g, b, name)]
            if not found:
                return
            _mv, _i, k, o = max(found, key=lambda f: f[:3])
            body = OPP.pod_bodies(g, o)[k]
            need = body.toughness - OPP.marked_on(g, body)
            OPP.kill_pod_bodies(g, o, OPP.at_places({k}))
        g.jitte_counters -= max(1, int(need))
        g.m["jitte_kills"] += 1


def jitte_charge(g) -> None:
    """"Whenever equipped creature deals combat damage, put two charge
    counters on Umezawa's Jitte.\""""
    g.jitte_counters += 2
    g.m["jitte_counters"] += 2


def jitte_combat(g, attackers):
    """The trigger of the equipped attacker, dead or alive after the damage
    step (§0z400), and then the counters' use."""
    struck, g.jitte_struck = g.jitte_struck, None
    holder = jitte_holder(g)            # a new Jitte has no counters
    if struck is None and holder is not None and g.power_of(holder) > 0 \
            and any(p is holder for p in attackers):
        struck = holder
    if struck is not None and jitte_perm(g) is not None and OPP.living(g):
        jitte_charge(g)
    jitte_spend(g)


def jitte_spend(g) -> None:
    """THE POLICY: a creature worth it dies (`jitte_shrink`); the counters
    that would make the holder's next attack lethal are kept (`jitte_pump`);
    every other one is "you gain 2 life" at once, one lifegain EVENT each --
    in this deck an event is worth more than +2/+2."""
    if jitte_perm(g) is None or g.result is not None:
        return
    jitte_holder(g)
    jitte_shrink(g)
    keep = jitte_reserve(g)
    while g.jitte_counters > keep and g.result is None:
        g.jitte_counters -= 1
        g.m["jitte_life_events"] += 1
        gain_life(g, 2)


def jitte_reserve(g) -> int:
    """Counters kept: the fewest whose +2/+2 lets the holder alone finish an
    opponent, while you are above 10 life."""
    holder = jitte_holder(g)
    if holder is None or g.your_life <= 10:
        return 0
    needs = [(int(o.life - g.power_of(holder)) + 1) // 2
             for o in OPP.living(g)]
    needs = [n for n in needs if 0 < n <= g.jitte_counters]
    return min(needs, default=0)


def jitte_pump(g, attackers) -> None:
    """"Equipped creature gets +2/+2 until end of turn." THE POLICY: only when
    it is what kills an opponent: the attack gets through for less than their
    life without it, and not with it (§0z400)."""
    holder = jitte_holder(g)
    if holder is None or g.jitte_counters <= 0 \
            or not any(p is holder for p in attackers):
        return
    needs = []
    for o in OPP.living(g):
        through = OPP.damage_through(g, attackers, defender=o)
        n = (int(o.life - through) + 1) // 2
        if through < o.life and 0 < n <= g.jitte_counters:
            needs.append(n)
    if not needs:
        return
    n = min(needs)
    g.jitte_counters -= n
    g.jitte_pump = (g.turn, id(holder), n)
    g.m["jitte_pumps"] += n


def shizo_fear(g, attackers) -> None:
    """SHIZO, DEATH'S STOREHOUSE: "{B}, {T}: Target legendary creature gains
    fear until end of turn." THE POLICY (§0z400): on a legendary attacker that
    would be blocked, the commander first, when no opponent has a black
    creature -- then nothing blocks it. With one it is not used (a floor)."""
    shizo = next((p for p in g.board
                  if p.card.name == "Shizo, Death's Storehouse"
                  and not p.tapped), None)
    if shizo is None or any(b.black for o in OPP.living(g)
                            for b in OPP.pod_bodies(g, o)):
        return
    through: list = []
    OPP.damage_through(g, attackers, unblocked=through)
    got = {id(p) for p in through} | OPP.unblockable_ids(g)
    blocked = [p for p in attackers
               if id(p) not in got and p.card.name in LEGENDARY]
    if not blocked:
        return
    target = next((p for p in blocked if p.card is g.commander), None) \
        or max(blocked, key=g.power_of)
    shizo.tapped = True
    if not pay_cost(g, {"B": 1}):
        shizo.tapped = False
        return
    g.unblockable = (g.turn, OPP.unblockable_ids(g) | {id(target)})
    g.m["shizo_fears"] += 1


def fountain_step(g) -> None:
    """FOUNTAIN OF RENEWAL: "{3}, Sacrifice this artifact: Draw a card." THE
    POLICY (§0z400): at your end step, on spare mana, once the hand holds no
    spell."""
    perm = next((p for p in g.board
                 if p.card.name == "Fountain of Renewal"), None)
    if perm is None or not g.cfg.get("fountain_sac", True) \
            or any(not c.is_land for c in g.hand) \
            or not draw_is_safe(g, 1) or not pay_cost(g, {"gen": 3}):
        return
    OPP.destroy(g, perm)
    g.draw(1)
    g.m["fountain_draws"] += 1


# What hears a creature of yours die, for Kalitas's sacrifice.
DEATH_PAYOFFS = ("Blood Artist", "Syr Konrad, the Grim",
                 "Elas il-Kor, Sadistic Pilgrim", "Daxos, Blessed by the Sun",
                 "South Wind Avatar", "Edgar, Ancient Bloodlord")


def kalitas_step(g) -> None:
    """KALITAS: "{2}{B}, Sacrifice another Vampire or Zombie: Put two +1/+1
    counters on Kalitas." THE POLICY (§0z400): a Vampire or Zombie TOKEN, on
    mana the turn left, when something hears the death."""
    while g.result is None and g.cfg.get("kalitas_sac", True):
        me = next((p for p in g.board
                   if p.card.name == "Kalitas, Traitor of Ghet"), None)
        food = next((p for p in g.board if p.is_token and p.card.name in
                     ("Zombie token", "Vampire token")), None)
        if me is None or food is None \
                or not any(g.has(n) for n in DEATH_PAYOFFS) \
                or not pay_cost(g, {"gen": 2, "B": 1}):
            return
        OPP.destroy(g, food)
        me.counters += 2
        g.m["kalitas_sacs"] += 1


def pay_cost(g, cost) -> bool:
    """Pay a fixed cost: `g.pay`, whose `pay_from` is `spend_lg`, so a
    Pristine Talisman tapped for it still gains its life. True if paid."""
    return g.pay(cost)


def has_lifelink(g, p) -> bool:
    """Does this permanent have lifelink outside combat's one-turn grants?
    The same test `combat` applies, minus the Wind Crystal / Heliod grants
    that last only until end of turn -- used to pick Pearl Collector's target."""
    return bool(p.card.lifelink or perpetual_lifelink(g, p)
                or (g.has("Sorin, Vengeful Bloodlord")      # "your turn"
                    and not getattr(g, "in_pod_phase", False))
                or vault_active(g)
                or sorin_buffed(g, p))


def take_turn(g):
    """The module's entry point, kept for its callers: the turn itself is
    `engine.BaseGame.take_turn` (§0z328)."""
    g.take_turn()


def karlov_cleanup(g) -> None:
    """The cleanup step's discard to seven (CR 514.1, §0z171). SYR KONRAD: a
    creature card discarded is "put into a graveyard from anywhere other
    than the battlefield" (§0z323) -- under Necropotence
    too, which exiles it only after it arrives. It never triggered."""
    hand = list(g.hand)
    cleanup_step(g)
    if g.has("Syr Konrad, the Grim"):
        kept = {id(c) for c in g.hand}
        for c in hand:
            if id(c) not in kept and g.result is None:
                konrad_card(g, c)


def simulate(deck, commander, cfg, seed):
    return run_game(lambda: KarlovGame(deck, commander, cfg, seed),  # §0z328
                    take_turn, cfg, after_game=stamp_win)


def stamp_win(g):
    """After the last round, before the output is read (`run_game`)."""
    if g.result == "win":
        # Combat and the incremental drains never stamped their win (§0z323):
        # `turn_won` read 99 and `win_route` 0 in every such game, and
        # diagnostics/run_citadel_allin.py and run_priority_sweep.py read both.
        if g.m["turn_won"] == 99:
            g.m["turn_won"] = g.turn
        if g.m["win_route"] == 0:
            g.m["win_route"] = 1
