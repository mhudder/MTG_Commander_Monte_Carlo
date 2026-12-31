"""
edhmc.lorehold — a miracle/top-deck engine for Lorehold, the Historian.

The Rendmaw engine models a deck that wins by putting power on the board. This
deck does something structurally different, so it gets its own turn loop.

    Lorehold, the Historian  {3}{R}{W}  5/5 flying haste
      Each instant and sorcery card in your hand has miracle {2}.
      At the beginning of each OPPONENT'S upkeep, you may discard a card.
      If you do, draw a card.

The second ability is the engine, and it is the reason this deck needs a
different simulation. It creates three extra miracle windows per round, because
the card you draw on each opponent's upkeep is the first card you drew that
turn. With Library of Leng the discarded card goes on top of your library
instead of the graveyard, so you discard your ten-drop, draw it, and miracle it
for {2}. That loop is the deck.

PRIMARY METRIC: `mv_cheated` — total mana value cast minus mana actually paid.
Board presence and damage are not what this deck is for; converting a {2}
payment into a ten-mana sorcery is. Damage is still tracked as a secondary.

MIRACLE WINDOWS PER ROUND
    1  your draw step
    3  one per opponent's upkeep (requires Lorehold on the battlefield)
"""

from __future__ import annotations


from edhmc.engine import (
    cleanup_step, late_land_drop, BaseGame, finish, drew_from_empty,
    draw_is_safe, lookahead_pick, cast_rank, Metrics, Board, Card, Permanent,
    can_pay, available_mana, spend, play_land, coloured_tap_life, enter_land,
    after_land_enters, engine_cfg, choose_mode_cost, lazy_pay_of, CRNStreams,
    crn_random, crn_randrange, crn_shuffle, make_rng, tutor_take, remove_card,
    land_tax, tithe_treasures, monologue_treasures, turn_knob, spell_mastery,
    run_game)
from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc import pod_decks as PD
from edhmc import timesifter as SIFT
from edhmc.opponents import INSTANT_SORCERY
from edhmc.decks._evasion import FLASHBACK, LEGENDARY, REBOUND

# Cards that can put a chosen card from hand onto the top of your library.
# (cost in generic mana to do it, roughly)
# Mana cost to put a card from hand on top. CORRECTED against oracle text:
# Penance and Hidden Retreat both take NO mana - putting the card on top IS the
# cost. Hidden Retreat is gated instead: it needs a legal target, an instant or
# sorcery on the stack, so it is only usable in response to one.
TOP_SETTERS = {
    "Scroll Rack": 1,           # {1}, T - real mana and a tap
    "Hidden Retreat": 0,        # free, but requires a target I/S on the stack
    "Penance": 0,               # free, does not target, unlimited
    "Library of Leng": 0,       # only via a discard, handled separately
}
GATED_SETTERS = {"Hidden Retreat"}


# ---------------------------------------------------------------------------
# Game state
# ---------------------------------------------------------------------------

class LoreholdGame(BaseGame):
    def on_targeted(self, perm):
        """Goldspan Dragon: "Whenever Goldspan Dragon attacks OR BECOMES THE
        TARGET OF A SPELL, create a Treasure token." (Scryfall, verified
        2026-09-26.) The pod's spot removal targets it (§0z77); every table
        before §0z77 was measured with the attack-only Goldspan."""
        if perm.card.name == "Goldspan Dragon":
            self.treasures += 1
            self.m["treasures_made"] += 1
            self.m["goldspan_target_treasures"] += 1

    def pod_upkeep(self, i: int) -> None:
        """`opponents._pod_seat_round`'s hook: the beginning of opponent `i`'s
        upkeep (§0z179). Lorehold's "At the beginning of each opponent's
        upkeep, you may discard a card. If you do, draw a card" -- or, with
        Lorehold not out, a draw land's draw (`draw_land_window`) -- opens a
        miracle window HERE, before that opponent's kill and removal. They
        opened after the whole round, so a wrath miracled on an opponent's
        upkeep could not stop that opponent's kill. `lorehold_seat_upkeeps`
        False keeps them after the round."""
        SIFT.upkeep(self)                       # §0z364
        expire_cross_mana(self)
        self.truce_cast = False
        new_turn_flags(self)                    # their turn is a turn: §0z389
        if OPP.phased_out(self):                # Perch Protection's gift
            return
        if not seat_upkeeps(self):
            return
        if self.commander_cast:
            rummage_window(self, cross_turn_count(self))
            return
        if cross_turn_untaps(self):
            # Their untap step comes before this upkeep: one mana each, with
            # Lorehold not out too (§0z185). `rummage_window` adds it above.
            n = cross_turn_count(self)
            if n:
                add_cross_mana(self, n)
                self.m["cross_turn_mana_no_lorehold"] += n
        ready = _draw_lands_ready(self)
        land = ready[0] if ready else None
        if draw_land_window(self, ready):       # it taps `land`, once a round
            self.draw_lands_ready = [p for p in self.draw_lands_ready
                                     if p is not land]

    def available_mana(self):
        """`mana_units`: the shared pool, then Apex of Power's mana, then the
        Treasures (`BaseGame.pay`, Stage 2.3, §0z328)."""
        return mana_units(self)

    def pay_from(self, cost, units, idx):
        pay_units(self, cost, units, idx)

    def response_pay(self, cost, dry=False, now=False) -> bool:
        """Pay `cost` with the mana you held up through the pod's turn
        (item 24 change 3, §0z134; `opponents.respond`). `dry` only asks
        whether it could be paid. ONLY called under `pod_responses`."""
        # Lorehold's off-turn mana is the FLOAT its own windows spend from,
        # and this pays the way they do (`miracle_window`'s off-turn branch):
        # float first, then Treasures, each unit any of R, W or C.
        if now:                    # in YOUR main phase: the live pool
            return self.can_afford(cost) if dry else self.pay(cost)
        units = [frozenset({"R", "W", "C"})] * (self.float_mana + self.treasures)
        if can_pay(cost, units) is None:
            return False
        if dry:
            return True
        need = sum(cost.values())
        from_float = min(need, self.float_mana)
        self.float_mana -= from_float
        self.treasures -= (need - from_float)
        self.m["mana_spent"] += need
        return True

    def leng_takes(self, card) -> bool:
        """Library of Leng on a discard the pod forces (`put_discarded`): one
        miracle a draw, so only while the top card is not one itself."""
        if (not self.has("Library of Leng") or miracle_value(self, card) <= 0
                or self.library and miracle_value(self, self.library[-1]) > 0):
            return False
        self.library.append(card)
        self.m["leng_effect_to_top"] += 1
        return True

    def before_wipe(self):
        """Dawn's Truce, "Gift a card": promised against a wrath, for the
        indestructible; the opponent draws (§0z400)."""
        promised, self.truce_cast = self.truce_cast, False
        foes = OPP.living(self)
        if promised and foes:
            o = min(foes, key=lambda o: OPP.rival_threat(self, o))
            if o.deck is not None:
                PD.draw(self, o, 1)
            self.m["truce_gifts"] += 1

    def bolt_bend(self, victim) -> bool:
        """"This spell costs {3} less to cast if you control a creature with
        power 4 or greater. Change the target of target spell or ability with
        a single target." Cast at the pod's spot removal on the commander or
        a creature of mana value 4 or more, when there is another creature
        to take it (§0z400: it was a blank main-phase spell)."""
        card = next((c for c in self.hand if c.name == "Bolt Bend"), None)
        if (card is None or not OPP.responses_on(self)
                or not OPP.is_creature_now(self, victim)
                or not (victim.card is self.commander or victim.card.mv >= 4)
                or not (OPP.pod_creatures(self) or any(
                    p is not victim and p.card.is_creature
                    for p in self.board))):
            return False
        if not OPP.pay_response(self, card, "protect"):
            return False
        self.m["bolt_bends"] += 1
        return True

    def response_cost(self, card):
        """"Noncreature spells you cast cost {1} less to cast." A spell cast
        on the pod's turn is reduced like any other (§0z400)."""
        return reduce_cost(self, card)

    def collect_tax(self, kind):
        """Smothering Tithe, Monologue Tax: the Treasure is there as soon as
        it is owed (§0z400)."""
        take = {"tithe": tithe_treasures,
                "monologue": monologue_treasures}.get(kind)
        if take is None:
            return
        n = take(self)
        self.treasures += n
        self.m["treasures_made"] += n
        self.m[f"{kind}_taken_early"] += n

    def self_protects(self, victim) -> bool:
        """Plaza of Heroes: "{3}, {T}, Exile this land: Target legendary
        creature gains hexproof and indestructible until end of turn."
        (§0z400). `opponents`' spot removal asks."""
        now = (self.turn, getattr(self, "pod_seat", None), id(victim))
        self.truce_cast = False
        if self.plaza_shield == now or self.bolt_bend(victim):
            return True
        plaza = next((p for p in self.board if not p.tapped
                      and p.card.name == "Plaza of Heroes"), None)
        if (plaza is None or victim.card.name not in LEGENDARY
                or not OPP.is_creature_now(self, victim)
                or not self.response_pay({"gen": 3})):
            return False
        if self.float_mana:                  # its own unit leaves with it
            self.float_mana -= 1
        self.board.remove(plaza)
        self.plaza_shield = now
        self.m["plaza_protects"] += 1
        return True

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
        self.treasures = 0
        self.turn_ended = False       # Ultima ended this turn, §0z118
        self.precombat = False
        self.turn = 0
        self.land_drops = 1
        self.land_drops_used = 0
        self.spells_this_turn = 0
        self.float_mana = 0
        # Apex of Power's "add ten mana of any one color", held until end of
        # turn. A separate pile from `treasures` because it is ONE colour and
        # is not a permanent — see mana_units/pay, which now carry three
        # sources rather than two.
        self.apex_mana = 0
        self.apex_color = "R"
        # Treasures that entered TAPPED (Hit the Mother Lode). A Treasure's
        # ability is "{T}, Sacrifice: add one mana", so a tapped one is not
        # mana until it untaps. Merged into `treasures` by take_turn.
        self.tapped_treasures = 0
        self.noncreature_this_turn = 0
        self.bombardment_fired_this_turn = False
        self.bombardment_exiled = []
        # Goliath Daydreamer's exile zone: instants/sorceries cast from
        # hand land here with a dream counter INSTEAD of the graveyard.
        # §0z19.
        self.dream_exile = []
        # Soulfire Eruption (§0z389): (card, last turn it may be played)
        self.impulse: list = []
        self.dv_fired_this_turn = False
        self.monument_used = set()
        self.last_paid = 0
        # The mana values of the spells cast this turn (Call Forth the
        # Tempest, §0z382) and which turn that is.
        self.mv_cast, self.mv_cast_turn = 0.0, None
        self.tutor_log = []
        # Sensei's Divining Top (item 24 change 4): the ids of the top three
        # as the pilot last ordered them, so a spin is not paid again for
        # cards already in the pilot's order.
        self.top_known = ()
        self.made_token_this_turn = False
        self.beast_active = False
        # Rebound (702.88a): cards cast from hand and exiled, each cast free
        # at your next upkeep (`rebound_upkeep`). Profound Journey, 2026-10-09.
        self.rebound_exile = []
        # PARADIGM (item 24): name -> the card, once a spell with that name
        # has resolved and exiled itself. `paradigm_step` copies each.
        self.paradigm = {}
        self.answered = None         # `countered` resolved its answer half, §0z399
        self.plaza_shield = None     # (turn, seat, id) Plaza protects, §0z400
        self.cross_mark = None       # float before the cross-turn mana, §0z400
        self.inst_cast = False       # an instant or sorcery cast this turn
        self.truce_cast = False      # Dawn's Truce, its gift not yet given
        self.cost_paid = None        # the spell whose discard cost is paid
        self.pumped = set()          # +2/+0 and vigilance, until end of turn
        self.striking = set()        # double strike, until end of turn
        self.must_attack = (0, ())   # Furygale's Elementals, this turn
        self.from_yard = None        # the card being cast from the graveyard (§0z388)
        # True while `main_phase` runs: mana added by a resolving spell
        # (Explosive Welcome) survives only inside the step that made it
        # (CR 106.4, 500.5; cited as 500.4 until §0z178), and the main phase
        # is the only step this engine casts in with mana it did not hold
        # over.
        self.in_main = False

        cfg.setdefault("shroud_sources",
                       ("Lightning Greaves", "Mother of Runes"))
        cfg.setdefault("protection_cards",
                       ("Dawn's Truce", "Boros Charm", "Perch Protection",
                        "Sejiri Shelter"))
        self.opponents, self.opp_rolls, self.counter_rolls = OPP.make_pod(cfg, seed)
        OPP.init_life(self)

        self.m = Metrics({
            "mv_cheated": 0.0,
            "miracles_cast": 0,
            "miracle_windows": 0,
            "miracle_hits": 0,
            # Reserve accounting: how much mana the main phase declined to
            # spend, and how much of that the miracle cost did not actually
            # need. See reserve_for() below.
            "reserve_turns": 0,
            "reserve_held": 0,
            "reserve_overheld": 0,
            "reserve_unused_turns": 0,
            "reserve_wasted": 0,
            "reserve_lost_commander": 0,
            "total_mv_cast": 0.0,
            "cards_drawn": 0,
            "spells_cast": 0,
            "mana_spent": 0,
            "mana_floated": 0,
            "damage": 0.0,
            "spell_damage": 0.0,
            "combat_damage": 0.0,
            "approach_casts": 0,
            "approach_returned": 0, "approach_wins": 0,   # §0z55
            "storm_herd_pegasi": 0,          # §0z49: X is your life now
            "extra_turns": 0,
            "turn_won": 99,
            "free_casts": 0,
            "escape_casts": 0,
            "loss_route": 0,
            "settop_placed": 0, "settop_drawn": 0, "settop_miracled": 0,
            "settop_free_cast": 0,
            "settop_mv": 0.0,
            "leng_to_top": 0, "leng_buried": 0, "leng_drawn": 0,
            "leng_miracled": 0, "leng_mv_to_top": 0.0,
            "leng_mv_miracled": 0.0, "miracle_no_mana": 0,
            "sunbird_casts": 0,
            "sunbird_triggers": 0,
            "pyremaw_damage": 0.0,
            "hymn_life_delta": 0.0,
            "sands_life_delta": 0.0,
            "sunbird_mv": 0.0,
            "lifelink_gained": 0.0,          # Radiant Scrollwielder, §0z50
            "brass_treasures": 0,
            # Reality Fracture, 2026-09-21 (preview text).
            "stingcaster_casts": 0, "flashback_casts": 0,
            # Artist's Talent's three levels (§0z48).
            "artist_rummages": 0, "artist_levels": 0,
            "flashback_exiled": 0,
            # A card's OWN flashback (2026-10-09), and Prisoner's Dilemma.
            "native_flashback_casts": 0, "test_card_flashbacks": 0,
            "dilemma_resolved": 0,
            "bombardment_copies": 0,
            "monument_triggers": 0,
            "mastery_copies": 0,
            "land_tax_fetches": 0,
            "upkeep_free_casts": 0,
            # §7 / §0z19 -- the three recursion cards, each counted so the
            # mechanism is readable without inferring it from win rate.
            "invoke_free_casts": 0, "invoke_mv": 0.0,
            "vision_returns": 0, "vision_mv": 0.0,
            "dream_exiled": 0, "dream_free_casts": 0,
            "dream_starved": 0,
            # Radiant Scrollwielder exiles from the graveyard whether or not
            # it can pay, so these two are NOT the same number and the gap
            # between them is the card's real cost.
            "scrollwielder_exiles": 0,
            "scrollwielder_casts": 0,
            "double_vision_copies": 0,
            "own_wipes_cast": 0,
            "treasures_made": 0,
            "removal_eaten": 0,
            "ae_removal_eaten": 0,
            "wipes_suffered": 0,
            "countered": 0,
            "protected": 0,
            "stranded_mv": 0,
            "turn_lethal": 99,
            "cast_test_card": 0,
            "test_card_turn": 99,
            "test_card_drawn_turn": 99,
            "test_card_answered": 0,
            "test_card_removed": 0,
            "test_card_countered": 0,
            "clamp_activations": 0,
            "fodder_turns": 0,
            # §0z400, card text that was not played.
            "plaza_protects": 0, "tithe_taken_early": 0,
            "monologue_taken_early": 0, "cross_mana_expired": 0,
            "cost_discards": 0, "leng_effect_to_top": 0, "truce_gifts": 0,
            "bolt_bends": 0,
            "stronghold_pumps": 0, "sunhome_strikes": 0, "canyon_draws": 0,
            "furygale_forced": 0,
        })
        self.damage_by_turn = []
        self.before_draw_step = False    # artist_rummage reads it (§0z48)
        self.known_win = None             # a win the pod has seen (§0z62)

    # -- helpers ------------------------------------------------------------

    def play_card_trigger(self, card):
        """Lorehold has no play trigger; the hook exists for engine reuse."""
        return

    def make_tokens(self, *a, **k):
        return

    def power_of(self, perm):
        base = perm.card.power + perm.counters
        if id(perm) in self.pumped:
            base += 2
        # Storm-Kiln Artist: "gets +1/+0 for each artifact you control." It
        # makes Treasures, so it scales off its own output.
        if perm.card.name == "Storm-Kiln Artist":
            base += (sum(1 for p in self.board if "Artifact" in p.card.types)
                     + self.treasures)
        return base + self.delirium_bonus(perm)

    def toughness_of(self, perm):
        return perm.card.toughness + perm.counters + self.delirium_bonus(perm)

    def delirium_bonus(self, perm):
        """Dragon's Rage Channeler: "Delirium -- as long as there are four or
        more card types among cards in your graveyard, this creature gets
        +2/+2, has flying, and attacks each combat if able." (Scryfall,
        2026-09-29.) The flying was modelled; the +2/+2 was not (§0z83).
        "Attacks each combat if able"
        is still not modelled -- a drawback the engine's attack policy mostly
        agrees with anyway."""
        if (perm.card.name == "Dragon's Rage Channeler"
                and OPP.delirium(self)):
            return 2
        return 0

    def draw_card(self):
        if not self.library:
            drew_from_empty(self)              # 704.5b, queued item 17
            return None
        c = self.library.pop()
        self.m["cards_drawn"] += 1
        return c

    # ---- the turn's phases (BaseGame.take_turn, §0z328) ---------------
    # No result gates: an Ultima ends the turn (`turn_ended`, §0z118) and
    # each phase asks it, as `your_turn` did. `reserve_now` is the mana held
    # for the miracle windows, which `your_turn` returned.
    TURN_GATES = frozenset()
    OWN_TURNS_MID_ROUND = True       # `timesifter.after_turn`, §0z364
    TURN_STATE = {"turn_ended": False,            # Ultima, §0z118
                  "precombat": True,
                  "before_draw_step": True,       # read by artist_rummage
                  "noncreature_this_turn": 0,
                  "bombardment_fired_this_turn": False,
                  "dv_fired_this_turn": False,
                  "inst_cast": False,           # §0z400: the turn's first
                  "monument_used": set,
                  # Apex's mana is "until end of turn".
                  "apex_mana": 0,
                  "reserve_now": 0}

    def turn_begin(self, extra=False):
        self.extra_turn_now = extra
        super().turn_begin(extra)

    def after_untap(self):
        # The Treasures Hit the Mother Lode made entered TAPPED and become
        # real mana on this untap step.
        if self.tapped_treasures:
            self.treasures += self.tapped_treasures
            self.tapped_treasures = 0

    def turn_upkeep(self):
        g, extra = self, self.extra_turn_now
        # Land Tax: if an opponent controls more lands, fetch up to three basic
        # Plains to hand. Two effects, both of which matter here: it fixes land
        # drops, and it fills the hand -- and an empty hand is what starves
        # Lorehold's rummage, which supplies three of the four miracle windows.
        if g.cfg.get("land_tax_shared", True):
            land_tax(g)                                  # §0z151
        elif g.has("Land Tax"):
            my_lands = sum(1 for p in g.board if p.card.is_land)
            if my_lands < min(g.turn, 10):
                basics = [x for x in g.library
                          if x.is_land and x.name == "Plains"][:3]
                for b in basics:
                    remove_card(g.library, b)
                    g.hand.append(b)
                g.m["land_tax_fetches"] += len(basics)
        # Smothering Tithe / Monologue Tax upkeep value -- the POD's draws and
        # spells since your last upkeep. On an extra turn too since §0z364:
        # one can follow a turn of the pod's.
        n = tithe_treasures(g)                           # §0z151
        g.treasures += n
        g.m["treasures_made"] += n
        n = monologue_treasures(g)                       # §0z246, one rule
        if n:
            g.treasures += n
            g.m["treasures_made"] += n
        # Chief Magistrate of Mercadia's upkeep trigger (§0z74).
        magistrate_upkeep(g)
        # Rebound (702.88a): each card exiled by it is cast free now.
        if g.rebound_exile:
            rebound_upkeep(g)
        # TIMESIFTER first of your triggers, so that what is set up below is
        # not what it exiles (§0z364).
        SIFT.upkeep(g)
        # INSTANT-SPEED SETUP, RESOLVED BEFORE THE UPKEEP TRIGGERS. Penance,
        # Hidden Retreat, Scroll Rack and Sensei's Divining Top are activated
        # abilities usable at instant speed, so a pilot uses them in the
        # opponent's end step -- before their own upkeep -- and the card set
        # up is the card Galvanoth sees. Only GALVANOTH interacts with this
        # (Radiant Scrollwielder reads the graveyard), so `st_card not in
        # g.library` in the draw step still means Galvanoth took it.
        g.st_card = set_top(g, upkeep_free=g.has("Galvanoth"))
        sort_top_three(g)
        # GALVANOTH reads the LIBRARY: "you may look at the top card of your
        # library. You may cast it without paying its mana cost if it's an
        # instant or sorcery." So it competes with the top-setters for the
        # same card, which is why set_top above knows about it.
        if g.has("Galvanoth") and g.library:
            top = g.library[-1]
            if ((top.types & INSTANT_SORCERY)
                    and (not g.cfg.get("wipe_gate_all_casts", True)
                         or pilot_may_cast(g, top))):      # "you MAY cast it"
                g.library.pop()
                g.m["upkeep_free_casts"] += 1
                # `mv_cheated` was added here AND again inside resolve_spell --
                # a double count in this deck's primary proxy until §0z54.
                cast_free(g, top)
        radiant_scrollwielder(g)
        empty_pool(g, "upkeep")            # §0z178: a free Apex's ten end here

    def turn_draw(self):
        g, st_card = self, self.st_card
        g.before_draw_step = False
        if g.turn_ended:
            pass                                 # an upkeep Ultima, §0z118
        elif st_card is not None and st_card not in g.library:
            _drawn, _cast = miracle_window(g)    # the draw step still happens
            # Galvanoth cast it off the top -- the best outcome, and better
            # than the miracle it was otherwise set up for.
            g.m["settop_drawn"] += 1
            g.m["settop_miracled"] += 1
            g.m["settop_free_cast"] += 1
        else:
            drawn, cast = miracle_window(g)      # your draw step
            if st_card is not None:
                g.m["settop_drawn"] += (drawn is st_card)
                g.m["settop_miracled"] += (drawn is st_card and cast)
        empty_pool(g, "draw")              # the end of the draw step

    def turn_main1(self):
        g = self
        if not g.turn_ended:
            paradigm_step(g)               # "each of your first main phases"
        if not g.turn_ended:
            exiled_land(g)
            verge_rangers_filter(g)
            play_land(g)
            held = g.reserve_now = reserve_for(g)
            if held:
                g.m["reserve_turns"] += 1
                g.m["reserve_held"] += held
                g.m["reserve_overheld"] += max(0, held - miracle_need(g))
            main_phase(g, reserve=held)
            if late_land_drop(g):          # a land drawn in main 1, §0z182
                main_phase(g, reserve=reserve_for(g))
        empty_pool(g, "main1")             # the end of main phase 1

    def draw(self, n=1):
        _draw_into_hand(self, n)

    def top_wants_land(self) -> bool:
        """With Lorehold out the next draw is a miracle window, and Top would
        be the card in it."""
        return not self.commander_cast

    def turn_combat(self):
        g = self
        if not g.turn_ended:
            combat(g)
        empty_pool(g, "combat")            # the end of combat
        g.precombat = False

    def turn_main2(self):
        g = self
        if not g.turn_ended:
            verge_rangers_filter(g)
            late_land_drop(g)              # main 2 begins: combat's draws
        # Re-read rather than cached: the precombat phase can deploy the very
        # cards that change the miracle cost (Artist's Talent, Molecule Man).
        main_phase(g, reserve=reserve_for(g))
        # Spare mana into Artist's Talent's levels, then look again: level 2
        # can make a spell affordable that was not a moment ago.
        if not g.turn_ended and artist_level_up(g, reserve=reserve_for(g)):
            main_phase(g, reserve=reserve_for(g))
        if not g.turn_ended and late_land_drop(g):    # a land drawn in main 2
            main_phase(g, reserve=reserve_for(g))
        underworld_breach(g)
        if not g.turn_ended:
            sunbaked_canyon(g)
            late_land_drop(g)              # the Breach's draws: mana held up
        empty_pool(g, "main2")             # the end of main phase 2

    def turn_end(self):
        g = self
        # "At the beginning of the end step, sacrifice this enchantment." Note
        # this is EACH end step, so a Breach that resolves on your turn is gone
        # before the opponents' miracle windows ever open.
        for p in [p for p in g.board if p.card.name == "Underworld Breach"]:
            g.board.remove(p)
            g.graveyard.append(p.card)
        # purely diagnostic: when did the watched card first reach hand?
        _w = g.cfg.get("watch", ())
        if _w and g.m["test_card_drawn_turn"] == 99 and \
                any(c.name in _w for c in g.hand):
            g.m["test_card_drawn_turn"] = g.turn

    def floated_mana(self) -> int:
        self.float_mana = end_of_turn_float(self)
        # The draw lands left untapped are counted in that float; they untap
        # on your untap step, so each is one activation a round (§0z115).
        self.draw_lands_ready = [p for p in self.board if not p.tapped
                                 and p.card.name in DRAW_LANDS]
        return self.float_mana

    def turn_cleanup(self):
        # Discard to seven (CR 514.1, §0z171), every turn of yours, extra
        # turns included: the rummage's pick (ONE discard policy, §0z166),
        # Monument to Endurance firing on each card. Library of Leng lifts
        # the maximum.
        cleanup_step(self, pick=rummage_discard_choice, after=discard_triggers)
        self.pumped, self.striking = set(), set()     # 514.2
        self.impulse = [e for e in self.impulse if e[1] > self.turn]

    shielded: dict = {}                       # Emeria's Call

    def keyword_granted(self, perm, kw) -> bool:
        return kw == "double strike" and id(perm) in self.striking

    def grants_vigilance(self, perm) -> bool:
        return id(perm) in self.pumped

    def land_ability(self, name, cost) -> bool:
        """`name`'s "{cost}, {T}": pay with other permanents' mana, from what
        the main phase left above the miracle reserve. The land is tapped."""
        land = next((p for p in self.board if not p.tapped
                     and p.card.name == name), None)
        if land is None:
            return False
        land.tapped = True
        units = self.available_mana()
        idx = can_pay(cost, units)
        if idx is None or len(units) - len(idx) < reserve_for(self):
            land.tapped = False
            return False
        pay(self, dict(cost), units)
        return True

    def combat_begins(self):
        """Sunhome: "{2}{R}{W}, {T}: Target creature gains double strike until
        end of turn." Slayers' Stronghold: "{R}{W}, {T}: Target creature gets
        +2/+0 and gains vigilance and haste until end of turn." (§0z400; both
        were colourless lands.) THE PILOT: the strongest creature that can
        attack takes double strike; the Stronghold goes to a summoning-sick
        creature first, for the haste, else the strongest attacker."""
        mine = [p for p in self.board if not p.tapped
                and OPP.is_creature_now(self, p) and self.power_of(p) > 0
                and not OPP.holds_back(self, p)]
        if not mine:
            return
        ready = [p for p in mine if not p.sick]
        sick = [p for p in mine if p.sick]
        if (sick or ready) and self.land_ability("Slayers' Stronghold",
                                                 {"R": 1, "W": 1}):
            p = max(sick or ready, key=self.power_of)
            p.sick = False
            self.pumped.add(id(p))
            ready = [q for q in mine if not q.sick]
            self.m["stronghold_pumps"] += 1
        if ready and self.land_ability("Sunhome, Fortress of the Legion",
                                       {"gen": 2, "R": 1, "W": 1}):
            self.striking.add(id(max(ready, key=self.power_of)))
            self.m["sunhome_strikes"] += 1

    def indestructible_granted(self, perm) -> bool:
        return id(perm) in self.shielded or self.plaza_shield == (
            self.turn, getattr(self, "pod_seat", None), id(perm))

    def before_untap(self):
        self.shielded = {}                    # "until your next turn"

    def response_cast(self, card) -> None:
        """An instant cast in a response window is a spell cast from hand
        (§0z323): Guttersnipe, Longshot, Caldera Pyremaw, Mentor, magecraft
        and Sunbird's Invocation hear it (§0z389; none did)."""
        if self.result is not None:
            return
        note_cast(self, card.mv)
        if card.name == "Dawn's Truce":
            self.truce_cast = True
        if card.name == PERCH:
            make_tokens(self, 4, 2, 2, "Bird")
        on_cast_triggers(self, card)
        storm_kiln(self, card)
        if self.has("Sunbird's Invocation"):
            sunbird(self, card)

    def turn_pod(self, extra=False):
        """The rest of the ROUND after your turn: the extra turns it bought,
        the pod's round, the miracle windows on the pod's turns, and whether
        the reserve held for them was worth holding. An extra turn's own
        `turn_pod` does nothing: the chain is run from here."""
        if extra:
            return
        g = self
        held = g.reserve_now
        # CR 500.7: an extra turn is added DIRECTLY AFTER the turn that made
        # it -- before the pod's round -- and it is a whole turn. It used to
        # come after the pod acted, with no upkeep, draw step or land drop
        # (`extra_turn_full=False`, §0z153; removed with no switch in Stage
        # 3.4, §0z335). `g.turn` advances, so `extra_turns_taken` keeps the
        # pod's turn count in rounds (`pod_turn`, §0z86).
        while g.m["extra_turns"] > 0 and g.result is None:
            g.m["extra_turns"] -= 1
            g.m["extra_turns_taken"] += 1
            g.play_your_turn(extra=True)
            held = g.reserve_now
        # THE WINDOWS OPEN ON EACH OPPONENT'S UPKEEP (§0z179): under the seat
        # order they run inside the pod's round (`LoreholdGame.pod_upkeep`),
        # before that opponent's kill and removal, and the reserve check below
        # counts from here.
        seat_up = seat_upkeeps(g)
        if seat_up:
            _before = g.m["miracles_cast"]
        if g.cfg.get("opponents", True):
            OPP.pod_phase(g)           # one order for six engines, §0z30
            if g.result is not None:
                return
        # AN EXTRA TURN MADE DURING THE POD'S ROUND -- a miracle cast in an
        # opponent's upkeep window (Temporal Mastery) -- is a whole turn too
        # (500.7), taken directly after that opponent's: inside `pod_phase`,
        # by `timesifter.after_turn`, since §0z364 (it waited for the end of
        # the round before). What is left for here is one made with the pod's
        # seat order off, or no pod.
        while g.m["extra_turns"] > 0 and g.result is None:
            g.m["extra_turns"] -= 1
            g.m["extra_turns_taken"] += 1
            g.play_your_turn(extra=True)

        # WAS THE RESERVE WORTH HOLDING? The windows it is held for open AFTER
        # the pod's removal, so a Lorehold answered in between takes them with
        # it and the mana was declined for nothing. Counted rather than argued.
        if not seat_up:
            _before = g.m["miracles_cast"]
            opponent_upkeep_windows(g)
            draw_land_windows(g)
        elif g.commander_cast:
            draw_land_windows(g)          # its plain draws, after the round
        if held:
            if g.m["miracles_cast"] == _before:
                g.m["reserve_unused_turns"] += 1
                g.m["reserve_wasted"] += held
            if not g.commander_cast:
                g.m["reserve_lost_commander"] += 1
    # ---- combat (BaseGame.combat, §0z328 Stage 2.1) --------------------

    def attack_candidates(self):
        return [p for p in self.board
                if p.card.is_creature and not p.tapped and not p.sick
                and not OPP.holds_back(self, p)]

    def choose_attackers(self):
        able = self.attack_candidates()
        attackers = OPP.hold_back(self, able)  # blockers for the pod, §0z186
        if self.must_attack[0] == self.turn:
            forced = [p for p in able
                      if any(p is q for q in self.must_attack[1])
                      and not any(p is q for q in attackers)]
            attackers = attackers + forced
            self.m["furygale_forced"] += len(forced)
        # The Dawning Archaic: on attack, cast a free instant/sorcery from the yard
        if any(p.card.name == "The Dawning Archaic" for p in attackers):
            dawning_archaic_attack(self)

        if any(p.card.name == "Goliath Daydreamer" for p in attackers):
            goliath_attack(self)

        return attackers

    def declare_attackers(self, attackers):
        if any(p.card.name == "Goldspan Dragon" for p in attackers):
            self.treasures += 1
            self.m["treasures_made"] += 1
        prowess = sum(1 for p in attackers
                      if p.card.name in ("Monastery Mentor", "Monk token"))
        for p in attackers:
            if OPP.taps_to_attack(self, p):         # vigilance, §0z186
                p.tapped = True
        OPP.mother_attack(self, attackers)          # `mother_use="attack"`, §0z118
        self.prowess_now = prowess
        return attackers

    def combat_damage_step(self, attackers):
        # One attack at the whole pod; `dmg` comes back bounded at what could have
        # mattered. Prowess is a flat lump on the swing rather than per-attacker
        # power, so it is passed as `bonus` and credited to the first defender --
        # where the old undivided swing put all of it.
        self.hits_now = []
        return OPP.combat_damage(self, attackers,
                                 bonus=self.prowess_now * self.noncreature_this_turn)

    def end_of_combat(self, attackers, dmg):
        OPP.combat_lifelink(self, attackers)       # §0z309: the shared rule
        self.record_combat(dmg)
        self.stamp_combat_lethal()


# ---------------------------------------------------------------------------
# Mana (treasures count as sources)
# ---------------------------------------------------------------------------

def mana_units(g):
    """THE POOL, IN THREE BLOCKS AND IN THIS ORDER: board, Apex, Treasures.

    `pay` splits the chosen indices by that layout, so the order is load
    bearing — Apex's mana has to sit between the two, because the Treasure
    boundary is measured from the END of the list.
    """
    units = available_mana(g)
    per = 2 if g.has("Goldspan Dragon") else 1     # Treasures tap for two
    if g.apex_mana:
        units.extend([frozenset({g.apex_color})] * g.apex_mana)
    # The Treasure's weight: FOREIGN, or the hand's demand for its colours
    # under `treasure_demand` (item 60, §0z334). Apex's ten are FLOATING
    # mana, spent before it empties, so FOREIGN's demand 0 is right for them.
    n_t = g.treasures * per
    if n_t:
        src = frozenset({"R", "W"})   # "one mana of any color", §0z400
        units.extend([src] * n_t)
        units.weights[-n_t:] = [EN.treasure_unit_weight(g, src)] * n_t
    return units


def pay(g, cost, units):
    """Pay `cost` from `units` -- a `mana_units` pool, or one a caller built
    from it -- through `g.pay_from`. The mana paid, or None if it cannot be
    paid (and then nothing is spent)."""
    idx = can_pay(cost, units)
    if idx is None:
        return None
    g.pay_from(cost, units, idx)
    return len(idx)


def pay_units(g, cost, units, idx):
    """`LoreholdGame.pay_from`: make the payment `can_pay` proved from a
    three-block pool (`mana_units`)."""
    n = len(idx)
    per = 2 if g.has("Goldspan Dragon") else 1
    # WHICH units were chosen, not how many. This used to hand `spend` the
    # range 0..from_board, which was harmless while `spend` read only the
    # COUNT and is wrong now that it taps the permanents behind the indices it
    # is given (§0z8): the first N units in board order are not the ones
    # can_pay assigned, so the colour-correct payment would have been proved
    # and then not made -- here, uniquely, by this function rather than by
    # spend. Treasures are appended after the real mana by `mana_units`, so a
    # chosen index at or beyond `first_treasure` is a Treasure and has no
    # permanent to tap.
    #
    # THREE BLOCKS SINCE APEX OF POWER: [board][apex][treasures]. Both
    # boundaries are measured from the END, because only the board block has
    # permanents behind it and only it may reach `spend`.
    first_treasure = len(units) - g.treasures * per
    first_apex = first_treasure - g.apex_mana
    real = [i for i in idx if i < first_apex]
    if real:
        spend(g, real, units)
    apex_used = sum(1 for i in idx if first_apex <= i < first_treasure)
    treasure_used = sum(1 for i in idx if i >= first_treasure)
    g.apex_mana -= apex_used
    g.treasures -= -(-treasure_used // per)  # ceil: each Treasure gives `per`
    g.m["apex_mana_spent"] += apex_used
    g.m["mana_spent"] += n - len(real)   # the board half: `spend` (§0z330)

    # TALISMAN OF CONVICTION, and §0i's last live free drawback. "{T}: Add
    # {C}. {T}: Add {R} or {W}. This artifact deals 1 damage to you." -- so it
    # is charged only when `can_pay` actually assigned it to an {R} or {W}
    # pip, and a Talisman spent on generic was tapped for {C} and costs
    # nothing. That distinction is what `pip_assignment` recovers, and it only
    # became recoverable at §0z8.
    #
    # HERE rather than in `spend`, because this engine's Treasures never reach
    # `spend` and the whole payment is only visible at this level.
    pain = coloured_tap_life(g, cost, idx, units)
    if pain:
        g.your_life -= pain
        g.m["life_lost_to_own_cards"] += pain
        g.m["coloured_taps_paid"] += 1


# ---------------------------------------------------------------------------
# Artist's Talent (§0z48)
# ---------------------------------------------------------------------------
#
#   {1}{R} Enchantment -- Class
#   Whenever you cast a noncreature spell, you may discard a card. If you do,
#   draw a card.
#   {2}{R}: Level 2 -- Noncreature spells you cast cost {1} less to cast.
#   {2}{R}: Level 3 -- If a source you control would deal noncombat damage to
#   an opponent or a permanent an opponent controls, it deals that much damage
#   plus 2 instead.
#
# Until §0z48 the card was ONE line in `reduce_cost`: level 2 granted free on
# resolution, applied to creature spells too, and levels 1 and 3 absent.

ARTIST_LEVEL_COST = {"gen": 2, "R": 1}


def artist_level(g) -> int:
    """The highest level among Artist's Talents you control; 0 if none."""
    return max((p.level for p in g.board if p.card.name == "Artist's Talent"),
               default=0)


def artist_discount(g, card) -> int:
    """LEVEL 2: "Noncreature spells you cast cost {1} less to cast." Read by
    BOTH `reduce_cost` and `miracle_reduction`, which is why it is a function:
    the same discount written in two places is §0u's shape."""
    return 1 if artist_level(g) >= 2 and "Creature" not in card.types else 0


def artist_bonus(g, hits) -> float:
    """LEVEL 3: +2 for each time a source you control deals damage to an
    opponent. Read at the one noncombat chokepoint, `deal_pod_damage`. The
    "permanent an opponent controls" half has no target here: opponents'
    boards are a number, and no card in this deck pings their creatures."""
    return 2.0 * hits if artist_level(g) >= 3 else 0.0


def artist_level_up(g, reserve=0) -> bool:
    """THE POLICY, said out loud: level up with mana the main phase left over.

    "Gain the next level as a sorcery", so it happens in a main phase, and
    here it happens after the post-combat main phase has cast everything it
    wanted -- a level is bought only with mana nothing else in hand could
    use, and never out of the miracle `reserve`, the same rule every spell in
    `main_phase` obeys. Greedy and late: a pilot with {2}{R} spare on the
    turn Artist's Talent lands would sometimes level BEFORE casting, to buy
    the discount on the spells after it. `artist_max_level` caps it (3; 1
    leaves the card at its printed level, which is how each level is
    measured apart). Returns whether anything was bought.
    """
    perm = next((p for p in g.board if p.card.name == "Artist's Talent"), None)
    if perm is None:
        return False
    cap = g.cfg.get("artist_max_level", 3)
    bought = False
    while perm.level < cap:
        units = g.available_mana()
        idx = can_pay(ARTIST_LEVEL_COST, units)
        if idx is None or len(units) - len(idx) < reserve:
            break
        pay(g, dict(ARTIST_LEVEL_COST), units)
        perm.level += 1
        g.m["artist_levels"] += 1
        bought = True
    return bought


def sunbaked_canyon(g) -> None:
    """"{1}, {T}, Sacrifice this land: Draw a card." (§0z400: a dual land and
    no more.) THE PILOT: with `canyon_land_floor` (7) lands out, from mana the
    turn did not use."""
    lands = sum(1 for p in g.board if p.card.is_land)
    if lands < g.cfg.get("canyon_land_floor", 7) or not draw_is_safe(g, 1):
        return
    if not g.land_ability("Sunbaked Canyon", {"gen": 1}):
        return
    land = next(p for p in g.board if p.card.name == "Sunbaked Canyon")
    g.board.remove(land)
    g.graveyard.append(land.card)
    _draw_into_hand(g, 1)
    g.m["canyon_draws"] += 1


def rummage_discard_choice(g):
    """The card a "discard a card, then draw a card" gives up. ONE policy for
    Lorehold's rummage and Artist's Talent's (§0z30: the same choice written
    twice is written two ways).

    The worst card on miracle value -- but pitching a land you still need to
    hit your drops is a real mistake, so lands are only chaff once the mana
    base is developed.
    """
    my_lands = sum(1 for p in g.board if p.card.is_land)
    pool = g.hand
    if my_lands < g.cfg.get("land_floor", 8):
        nonlands = [c for c in g.hand if not c.is_land]
        if nonlands:
            pool = nonlands
    # §0z166-§0z167: THE KEY IS A POLICY, read through `turn_knob` so a fork
    # can set it on one round. "miracle" (the default) is the lowest miracle
    # value -- every permanent without a miracle cost is -1, so an engine
    # (Arcane Bombardment, Sunbird's Invocation) goes before a cheap spell
    # and a tie among -1 cards falls to hand order. "priority": the lowest
    # cast priority, the pilot's own ranking. "mv": the lowest mana value.
    # "guard": the default, but never a permanent of `rummage_guard` (8.5)
    # priority or more while another card can go. The land rule above is
    # every rule's.
    rule = turn_knob(g, "rummage_pick", "miracle")
    if rule == "priority":
        return min(pool, key=lambda c: (c.priority, miracle_value(g, c)))
    if rule == "mv":
        return min(pool, key=lambda c: (c.mv, miracle_value(g, c)))
    if rule == "guard":
        bar = g.cfg.get("rummage_guard", 8.5)
        keep = [c for c in pool if c.is_land or c.priority < bar
                or miracle_value(g, c) >= 0]
        pool = keep or pool
    elif rule != "miracle":
        raise ValueError(f"rummage_pick {rule!r}: miracle, priority, mv, "
                         "guard")
    return min(pool, key=lambda c: miracle_value(g, c))


def artist_rummage(g):
    """LEVEL 1: "Whenever you cast a noncreature spell, you may discard a
    card. If you do, draw a card." Called from `on_cast_triggers`, so
    Bombardment and Mastery copies (genuinely cast) trigger it and Double
    Vision's copy (put on the stack) does not.

    Taken whenever there is a card to give up and the draw is safe, with the
    rummage's pick -- except BEFORE YOUR DRAW STEP. A Galvanoth or
    Scrollwielder cast in upkeep would make this draw the turn's FIRST, a
    miracle-eligible draw this function does not open a window for, and
    would leave the draw step's card -- the one `set_top` arranged -- as the
    second. The pilot declines rather than get either wrong.

    The discard goes to the graveyard even with Library of Leng out: putting
    it on top only to draw it straight back, as a second draw, is nothing.
    It is still a discard, so Monument to Endurance triggers.
    """
    if not g.has("Artist's Talent") or g.before_draw_step:
        return
    for _ in range(sum(1 for p in g.board if p.card.name == "Artist's Talent")):
        if not g.hand or not draw_is_safe(g, 1):
            return
        card = rummage_discard_choice(g)
        remove_card(g.hand, card)
        g.graveyard.append(card)
        _draw_into_hand(g, 1)
        g.m["artist_rummages"] += 1
        discard_triggers(g, 1)


def self_reduction(g, card) -> int:
    """A card's OWN "this spell costs {1} less" -- read by BOTH `reduce_cost`
    (a hardcast) and `miracle_reduction` (the miracle {2}, and with it every
    miracle decision), because a cost reduction applies to an alternative cost
    as well (601.2f) and one rule written in two places drifts (§0u).

    FURYGALE FLOCKING (Scryfall, 2026-10-09): "This spell costs {1} less to
    cast for each instant and sorcery card in your graveyard." Generic only,
    so with two in the yard the miracle is free."""
    if card.name == "Bolt Bend":
        return 3 if any(p.card.is_creature and g.power_of(p) >= 4
                        for p in g.board) else 0
    if card.script == "furygale":
        return sum(1 for c in g.graveyard
                   if c.types & INSTANT_SORCERY)
    # BLASPHEMOUS ACT: "{1} less to cast for each creature on the
    # battlefield", the pod's too; a miracle's {2} as well (§0z400).
    if card.name == "Blasphemous Act":
        return (sum(1 for p in g.board if p.card.is_creature)
                + OPP.pod_creatures(g))
    return 0


def reduce_cost(g, card, miracle=False, flashback=False):
    """Apply cost reduction. Returns a cost dict.

    `flashback`: start from the card's OWN flashback cost (`_evasion.
    FLASHBACK`, from Scryfall). Every reduction below still applies -- they
    read the spell, not the zone it was cast from (Ruby Medallion's "red
    spells", Longshot's "noncreature spells").
    """
    if flashback:
        cost = dict(FLASHBACK[card.name])
    elif miracle:
        cost = dict(card.miracle_cost)
    else:
        cost = dict(card.cost)
    red = 0
    if g.has("Ruby Medallion") and card.cost.get("R", 0) > 0:
        red += 1
    # Artist's Talent, LEVEL 2. Until §0z48 this was `g.has(...)` -- level 2
    # granted free the moment the Class resolved, and applied to CREATURE
    # spells as well.
    red += artist_discount(g, card)
    # Longshot, Rebel Bowman: "Noncreature spells you cast cost {1} less."
    if g.has("Longshot, Rebel Bowman") and "Creature" not in card.types:
        red += 1
    if card.name == "The Dawning Archaic":
        red += sum(1 for c in g.graveyard
                   if c.types & INSTANT_SORCERY)
    red += self_reduction(g, card)
    cost["gen"] = max(0, cost.get("gen", 0) - red)
    return cost


# ---------------------------------------------------------------------------
# Top-of-library manipulation
# ---------------------------------------------------------------------------

def miracle_reduction(g, card) -> int:
    """Generic-mana reduction on MIRACLING this specific card.

    THE ONE PLACE this is computed. Before 2026-09-08 there were THREE
    separate copies of "how much does the miracle discount come to" —
    `miracle_value` (Molecule Man only), `miracle_need` (Molecule Man +
    Artist's Talent), and an inline block in `miracle_window` (those two plus
    Ruby Medallion) — and they had drifted apart exactly the way
    KNOWN_ISSUES.md 0q says a hand-maintained fact always eventually does.
    `miracle_window`'s version was the most complete of the three and still
    missed one: Longshot, Rebel Bowman's "noncreature spells you cast cost
    {1} less" was applied to a HARDCAST (`reduce_cost`) but never to a
    miracle, even though every card this deck ever miracles is an instant or
    sorcery — i.e. always noncreature, so Longshot's discount is not
    conditional here, it is unconditional whenever he is on the battlefield.

    Molecule Man is NOT folded in here — he does not discount the cost, he
    overrides it to {0} outright, and all three callers already special-case
    him before this function would run.
    """
    red = artist_discount(g, card)
    if g.has("Ruby Medallion") and card.cost.get("R", 0) > 0:
        red += 1
    if g.has("Longshot, Rebel Bowman") and "Creature" not in card.types:
        red += 1
    red += self_reduction(g, card)
    return red


def miracle_value(g, card):
    """What is this card worth if we miracle it? = mana we would cheat."""
    if card.is_land:
        return -1.0
    if g.has("Molecule Man"):
        return float(card.mv)                     # everything is castable for {0}
    if card.types & INSTANT_SORCERY:
        cost = max(0, 2 - miracle_reduction(g, card))    # Lorehold's miracle {2}
        return float(card.mv) - cost
    if card.miracle_cost:
        cost = max(0, sum(card.miracle_cost.values()) - miracle_reduction(g, card))
        return float(card.mv) - cost
    return -1.0                                    # no miracle available


def miracle_need(g, card=None) -> int:
    """Mana required to miracle a card off Lorehold, after cost reduction.

    One number, used by the decision to put a card on top, the decision to
    hold mana back for the windows, AND the payment when it is drawn — they
    used to be computed separately from different mana pools (and, until
    2026-09-08, from different SUBSETS of the reducers below), which is how
    the engine talked itself into placements it could not pay for.

    Pass the specific CARD when one is already chosen (`set_top` and Library
    of Leng's redirect both have `best` in scope) for the exact figure — Ruby
    Medallion and Longshot both depend on the card's own text (red,
    noncreature) and only apply then. Without a card this returns the
    WORST-CASE figure: only Artist's Talent at level 2+ is assumed -- its gate
    is "noncreature", and everything Lorehold miracles for {2} is an instant
    or sorcery. That keeps every card-blind pre-check (chiefly
    `reserve_for` in KNOWN_ISSUES.md 0t) from advertising more affordability
    than is actually guaranteed — it can only ever hold slightly MORE than a
    specific card would need, never less.
    """
    if g.has("Molecule Man"):
        return 0
    if (card is not None and card.miracle_cost
            and "Instant" not in card.types and "Sorcery" not in card.types):
        # ITS OWN MIRACLE COST, which is what `miracle_window` pays for a
        # card that is not an instant or sorcery -- and `miracle_value`
        # prices. This returned Lorehold's {2} for it until §0z164, so every
        # affordability check before the window under-read such a card. No
        # card in the list is one today (Reforge the Soul is a sorcery), so
        # nothing moved; a miracle creature would have.
        return max(0, sum(card.miracle_cost.values())
                   - miracle_reduction(g, card))
    need = 2
    need -= miracle_reduction(g, card) if card is not None else \
        (1 if artist_level(g) >= 2 else 0)
    return max(0, need)


def set_top(g, pool=None, upkeep_free=False):
    """Put the best miracle target from hand on top of the library.

    `pool` is the mana that will ACTUALLY be available when the card is drawn.
    It must be passed in the opponent-upkeep windows, where the miracle is paid
    out of `float_mana` — a pool that the earlier windows have already spent
    down. Reading the board instead (`mana_units`) does not decrease as float
    is consumed, so the second and third window of every round were placing
    cards against mana that was already gone.

    Sensei's Divining Top only reorders the top three, so it is modelled
    separately from the hand-to-top effects.
    """
    units = g.available_mana()
    if pool is None:
        pool = len(units) + g.treasures
    # `upkeep_free`: Galvanoth casts the top card WITHOUT PAYING ITS MANA COST
    # at your upkeep, if it is an instant or sorcery. That changes both halves
    # of the decision — the card costs nothing to deploy rather than {2}, and
    # the mana cheated is its FULL mana value rather than value minus two. It
    # is the best thing a top-setter can be pointed at in this deck.
    # NOTHING IS SET FOR A MIRACLE NOBODY GIVES IT (§0z399): Lorehold not out,
    # only a card with its own miracle, or Galvanoth's, is worth the draw.
    # Half of all placements were with Lorehold away: the next draw was a card
    # already in hand.
    gives = g.commander_cast or g.has("Molecule Man")

    def value_of(c):
        if upkeep_free and (c.types & INSTANT_SORCERY):
            return float(c.mv)
        if not gives and not c.miracle_cost:
            return -1.0
        return miracle_value(g, c)
    for name, cost in TOP_SETTERS.items():
        if name == "Library of Leng" or not g.has(name):
            continue
        rack = None
        if name == "Scroll Rack":            # {1}, {T}: once an untap, §0z399
            rack = next((p for p in g.board if p.card.name == name
                         and not p.tapped), None)
            if rack is None or not g.library:
                continue
        if name in GATED_SETTERS:
            # only live while an opponent's instant or sorcery is on the stack
            if crn_random(g, f"gated_setter:{name}") > g.cfg.get("opp_instant_rate", 0.8):
                continue
        best = max(g.hand, key=value_of, default=None)
        if best is None or value_of(best) <= 0:
            return None
        # Only set the top if we can actually pay for the miracle when we draw
        # it. Without this the engine recycles the same uncastable card onto
        # the library every turn, consuming every draw step and starving itself
        # of new cards -- which is why a FREE top-setter was somehow reducing
        # the number of miracles cast.
        free_cast = upkeep_free and ("Instant" in best.types
                                     or "Sorcery" in best.types)
        need = 0 if free_cast else miracle_need(g, best)
        if pool < need + cost:
            return None
        # Only worth doing if the mana saved beats the cost of doing it AND
        # we can still afford the miracle afterwards. Firing these every turn
        # regardless of value is a large hidden tax on a deck that already
        # floats four mana a turn.
        # THE VALUE GATE APPLIES TO FREE SETTERS TOO. It used to be `if cost >
        # 0`, so Penance and Hidden Retreat — whose cost is a card, not mana —
        # fired for any target at all. On YOUR OWN turn nothing is forcing a
        # discard, so putting a card on top just spends the draw step
        # re-drawing something already in hand: you trade a fresh card for
        # (mana value - miracle cost) mana. Doing that to cheat one mana is a
        # bad trade, and it is the reason a FREE top-setter could reduce the
        # number of miracles cast.
        gate = g.cfg.get("set_top_gate", 0.0)
        if gate and value_of(best) - cost < gate:
            return None
        if gate and cost > 0 and pool < cost + 2:
            return None
        if cost:
            # An activated cost comes out of the same pool the miracle will be
            # paid from, so spend it there rather than double-counting the
            # board.
            if g.float_mana >= cost:
                g.float_mana -= cost
            elif can_pay({"gen": cost}, units) is not None:
                pay(g, {"gen": cost}, units)
            else:
                continue
        remove_card(g.hand, best)
        if rack is not None:
            # An EXCHANGE: "put that many cards from the top of your library
            # into your hand", then yours go on top (§0z399; the card it gives
            # was never taken). One card a use: more is not modelled.
            rack.tapped = True
            g.hand.append(g.library.pop())
            g.m["rack_exchanges"] += 1
        g.library.append(best)
        g.m["settop_placed"] += 1
        g.m[f"settop_by_{name.split()[0].lower()}"] =             g.m.get(f"settop_by_{name.split()[0].lower()}", 0) + 1
        g.m["settop_mv"] += best.mv
        return best
    return None


def sort_top_three(g, off_turn=False):
    """Sensei's Divining Top: "{1}: Look at the top three cards of your
    library, then put them back in any order." Best miracle on top.

    IT COSTS {1} SINCE ITEM 24's CHANGE 4 (the owner, 2026-10-14: "also
    change lorehold so it costs 1 as well"). It was free, every window.
    Now a spin is paid -- from `float_mana` off your turn (never a Treasure:
    those pay the miracle), from `float_mana` or the board on your turn, as
    `set_top` pays its activations -- and only when the window could still
    pay a miracle after it (`1 + miracle_need`), since the order is a
    miracle order. A spin is SKIPPED, unpaid, when the top three are the
    cards the pilot already ordered (`top_known`): you know them. The {T}
    draw ability is `engine.top_for`'s (§0z382). `lorehold_top_cost=0` restores
    the free sort exactly.

    THE PILOT'S TWO TOP DECISIONS, switches since §0z164 (the defaults are
    the policy above, exactly):
      `lorehold_top_spin`  WHEN: "every" window (default), "own" (your draw
                           step only), "pod" (the pod's windows only), "never".
      `lorehold_top_order` WHAT GOES ON TOP: "value" (default) -- the best
                           miracle, whether or not this window can pay for
                           it; "afford" -- the best miracle THIS window can
                           pay for, and when it can pay for none, the least
                           wanted card on top and the best miracle second,
                           saved for a window that can."""
    if not g.has("Sensei's Divining Top") or len(g.library) < 3:
        return
    when = turn_knob(g, "lorehold_top_spin", "every")
    if when == "never" or (when == "own" and off_turn) or (
            when == "pod" and not off_turn):
        return
    cost = g.cfg.get("lorehold_top_cost", 1)
    if cost:
        known = tuple(id(c) for c in g.library[-3:])
        if known == g.top_known:
            return
        need = cost + miracle_need(g)
        if off_turn:
            if g.float_mana < cost or g.float_mana + g.treasures < need:
                g.m["top_unpaid"] += 1
                return
            g.float_mana -= cost
        else:
            units = g.available_mana()
            if g.float_mana + len(units) < need:
                g.m["top_unpaid"] += 1
                return
            if g.float_mana >= cost:
                g.float_mana -= cost
            elif pay(g, {"gen": cost}, units) is None:
                g.m["top_unpaid"] += 1
                return
        g.m["top_spins"] += 1
    top3 = [g.library.pop() for _ in range(3)]
    if turn_knob(g, "lorehold_top_order", "value") == "afford":
        # The pool THIS window pays from, after the spin: the pod's windows
        # pay from float and Treasures, yours from the board as well.
        pool = (g.float_mana + g.treasures if off_turn
                else g.float_mana + len(g.available_mana()) + g.treasures)
        ok = [c for c in top3 if miracle_value(g, c) > 0
              and miracle_need(g, c) <= pool]
        first = (max(ok, key=lambda c: miracle_value(g, c)) if ok
                 else min(top3, key=lambda c: miracle_value(g, c)))
        rest = sorted((c for c in top3 if c is not first),
                      key=lambda c: miracle_value(g, c))
        g.library.extend(rest)
        g.library.append(first)                    # on top
        g.m["top_afford_saved"] += not ok
    else:
        top3.sort(key=lambda c: miracle_value(g, c))  # best ends up last = on top
        g.library.extend(top3)
    if cost:
        g.top_known = tuple(id(c) for c in g.library[-3:])


def verge_rangers_filter(g):
    """Play a land off the top when behind on lands.

    "As long as an opponent controls more lands than you, you may play lands
    from the top of your library." A land drop, so in your main phase, ahead
    of a land from hand (§0z399: it was asked before every draw instead, the
    pod's upkeeps included, and never in a main phase)."""
    if not g.has("Verge Rangers") or g.land_drops_used >= g.land_drops:
        return
    my_lands = sum(1 for p in g.board if p.card.is_land)
    theirs = max((o.deck.lands if o.deck is not None else min(g.turn, 10)
                  for o in OPP.living(g)), default=0)
    if theirs <= my_lands or not g.library:
        return
    top = g.library[-1]
    if not top.is_land:
        return
    g.library.pop()
    perm = enter_land(g, top)              # its own entry rule (§0z115)
    g.land_drops_used += 1
    g.m["verge_lands"] += 1
    after_land_enters(g, perm)


# ---------------------------------------------------------------------------
# Miracle window
# ---------------------------------------------------------------------------

def top_miracle(g) -> bool:
    """AN OPPONENT'S UPKEEP WITH NO HAND TO RUMMAGE (§0z382): Sensei's
    Divining Top's own draw is that turn's first, so a miracle window. Only
    when the card on top is known to be a miracle this window can pay for:
    Top goes on the library after it and is the next draw."""
    if g.hand or EN.top_for(g, "miracle") is None:
        return False
    sort_top_three(g, off_turn=True)
    card = EN.top_card_known(g)
    if (card is None or miracle_value(g, card) <= 0
            or not pilot_may_cast(g, card)
            or miracle_need(g, card) > g.float_mana + g.treasures):
        return False
    top = EN.top_for(g, "miracle")
    top.tapped = True
    new_turn_flags(g)
    g.m["top_taps"] += 1
    g.m["top_taps_miracle"] += 1
    miracle_window(g, off_turn=True, top=top)
    return True


def new_turn_flags(g) -> None:
    """An opponent's turn is a new turn: the once-a-turn triggers reset."""
    g.monument_used = set()          # a new turn = the modes reset
    g.spells_this_turn = 0
    g.noncreature_this_turn = 0
    g.bombardment_fired_this_turn = False   # a new turn = a new trigger
    g.dv_fired_this_turn = False
    g.inst_cast = False


def miracle_window(g, off_turn=False, top=None):
    """Draw the first card of a turn and try to miracle it. `top`: the
    Divining Top whose ability is the draw, on top of the library next.

    Returns (card_drawn, was_miracled) so callers can trace whether the card
    they deliberately put on top is the one that got cast.
    """
    sort_top_three(g, off_turn=off_turn)
    card = g.draw_card()
    if top is not None:
        EN.top_goes_up(g, top)
    if card is None:
        return None, False
    g.m["miracle_windows"] += 1

    val = miracle_value(g, card)
    if val <= 0 or not pilot_may_cast(g, card) or not (
            g.commander_cast or g.has("Molecule Man") or card.miracle_cost):
        g.hand.append(card)
        return card, False

    if g.has("Molecule Man"):
        mcost = {}
    elif card.miracle_cost and ("Instant" not in card.types
                                and "Sorcery" not in card.types):
        mcost = dict(card.miracle_cost)
    elif g.commander_cast:
        mcost = {"gen": 2}
    else:
        # Reforge the Soul's own miracle, {1}{R}, with no Lorehold out
        # (§0z389: it went to hand).
        mcost = dict(card.miracle_cost)

    mcost = dict(mcost)
    mcost["gen"] = max(0, mcost.get("gen", 0) - miracle_reduction(g, card))

    need = sum(mcost.values())
    if off_turn:
        if need > g.float_mana + g.treasures:
            g.hand.append(card)
            g.m["miracle_no_mana"] += 1
            return card, False
        units = [frozenset({"R", "W", "C"})] * (g.float_mana + g.treasures)
    else:
        units = g.available_mana()
        if can_pay(mcost, units) is None:
            g.hand.append(card)
            g.m["miracle_no_mana"] += 1
            return card, False

    idx = g.spells_this_turn
    g.spells_this_turn += 1
    if off_turn:
        paid = need
        from_float = min(need, g.float_mana)
        g.float_mana -= from_float
        g.treasures -= (need - from_float)
        g.m["mana_spent"] += need
    else:
        paid = pay(g, mcost, units)
    if OPP.countered(g, card, idx):
        g.spell_countered(card)
        countered_cast_triggers(g, card)
        return card, False
    g.answered = card

    g.m["miracles_cast"] += 1
    g.m["miracle_hits"] += 1
    resolve_spell(g, card, paid)
    return card, True


# ---------------------------------------------------------------------------
# Casting
# ---------------------------------------------------------------------------

# Scripts whose resolution draws a fixed number of cards, read by the pilot
# BEFORE casting (queued item 17). THE SAME NUMBERS apply_spell_effects draws
# -- if one changes there it must change here, and tests/test_decking.py pins
# that every `_draw_into_hand` count in apply_spell_effects is named here.
SPELL_DRAWS = {"draw2": 2, "draw2_treasure": 2, "draw4": 4,
               "extra_turn": 4, "wheel": 7}


def borrowed_draws(g, n) -> int:
    """What Borrowed Knowledge draws with `n` cards discarded: the better of
    its modes, an opponent's hand (§0z348) only while the library has it."""
    theirs = PD.biggest_hand(g)
    return theirs if theirs > n and draw_is_safe(g, theirs) else n


def spell_draws(g, card) -> int:
    """How many cards resolving `card` would draw. Borrowed Knowledge's is
    `borrowed_draws` of the pre-cast hand, less the card itself."""
    if card.script == "borrowed_knowledge":
        if g.cfg.get("borrowed_knowledge_discard", True):
            return borrowed_draws(g, max(0, len(g.hand) - (card in g.hand)))
        return 2
    if card.script == "apex" and not g.cfg.get("apex_ten_mana", True):
        return 4
    return SPELL_DRAWS.get(card.script, 0)


def pilot_may_cast(g, card) -> bool:
    """False when casting `card` -- a choice -- would draw the library empty.

    ONE predicate for every OPTIONAL cast site in this engine (the main
    phase, a miracle, an Arcane Bombardment copy), because the same rule
    written at three sites is §0u's shape. A MANDATORY copy (Double Vision
    puts its copy on the stack; nobody chooses) does not ask.
    """
    # YOUR OWN SWEEPER IS A CHOICE TOO (§0z104). The wipe gate
    # (`opponents.should_cast_own_wipe`: sweep only when the table's creatures
    # meaningfully outnumber yours) was asked in the main phase alone, so a
    # Farewell that arrived by miracle, Arcane Bombardment, discover, Apex,
    # Jeska's Will, Goliath or Galvanoth wiped a board the pilot was WINNING
    # with -- 34% of this deck's own wipes resolved with the gate closed. One
    # predicate, every optional site. `wipe_gate_all_casts=False` restores
    # the old rule.
    if ("wipe" in card.tags and g.cfg.get("wipe_gate_all_casts", True)
            and not OPP.should_cast_own_wipe(g, card)):
        return False
    # NO LEGAL TARGET, NO CAST (601.2c): Profound Journey targets a permanent
    # card in your graveyard.
    if card.script == "profound_journey" and reanimation_target(g) is None:
        return False
    if card.script == "seminar" and seminar_target(g) is None:
        return False
    # `realms_min`: the mana value in the graveyard worth the card (§0z401).
    if card.name == REALMS and sum(c.mv for c in realms_pool(g)) \
            < g.cfg.get("realms_min", 1):
        return False
    # A discard it cannot pay, or no legal target: it cannot be cast (601.2,
    # §0z400). Bolt Bend is only ever a response (`self_protects`).
    if (card.discards and card.name not in DISCARD_AFTER_DRAW
            and not any(c is not card for c in g.hand)):
        return False
    if ((card.script in ("mastery", "volcanic_vision")
         and not any(c is not card and c.types & INSTANT_SORCERY
                     for c in g.graveyard))
            or card.name == "Bolt Bend"):
        return False
    # DANCE WITH CALAMITY exiles from the library, which the decking check
    # below does not see: the Capstone copy's floor.
    if (card.script == "calamity" and len(g.library)
            <= g.cfg.get("capstone_min_library", 15)):
        return False
    # GAMBLE's discard is at random among the hand, the card it finds
    # included: with no other card it discards the card it found. The pilot
    # casts it holding `gamble_min_hand` (2) others -- a judgement; the found
    # card is then lost at most one time in three (item 24 change 4).
    if card.name == "Gamble" and sum(
            1 for c in g.hand if c is not card) < g.cfg.get("gamble_min_hand", 2):
        return False
    n = spell_draws(g, card)
    if (n and card.types & INSTANT_SORCERY and not g.inst_cast
            and g.has("Double Vision")):
        n *= 2                              # the copy draws too
    return n == 0 or draw_is_safe(g, n)


def _draw_into_hand(g, n):
    for _ in range(n):
        c = g.draw_card()
        if c:
            g.hand.append(c)


def magistrate_upkeep(g) -> None:
    """CHIEF MAGISTRATE OF MERCADIA (verified 2026-09-29): "At the beginning
    of your upkeep, create a 2/1 red Goblin creature token with haste. Then if
    you're the monarch, for each creature token you control, create a token
    that's a copy of it."

    The Goblin first, THEN the copies -- so the fresh Goblin is copied too.
    A copy copies the token's copiable values (707.2): name, power, toughness,
    flying, haste; NOT its counters or its summoning sickness. So a copy of a
    Goblin has haste and can attack this turn, and a copy of a Pegasus or a
    Monk is sick -- and is a "Monk token" that Monastery Mentor's prowess
    count reads. The pool is snapshotted BEFORE the copies are made, which is
    what "for each creature token you control" reads as the ability resolves.

    `magistrate_token_cap` (512) bounds the doubling: held for ten upkeeps the
    crown makes a thousand tokens, a board no pod survives and a runtime no
    sweep can afford. The cap is a guard on the simulator, not a claim about
    the card, and a game that reaches it has long been decided."""
    n = g.count("Chief Magistrate of Mercadia")
    cap = g.cfg.get("magistrate_token_cap", 512)
    for _ in range(n):
        goblin = Card(name="Goblin token", types=frozenset({"Creature"}),
                      power=2, toughness=1, haste=True)
        g.board.append(Permanent(card=goblin, sick=False, is_token=True))
        g.m["magistrate_goblins"] += 1
        if not g.monarch:
            continue
        pool = [p for p in g.board if p.is_token and p.card.is_creature]
        room = max(0, cap - len(pool))
        for p in pool[:room]:
            g.board.append(Permanent(card=p.card, sick=not p.card.haste,
                                     is_token=True))
            g.m["magistrate_copies"] += 1


def collective_before(g):
    """JOIN THE COLLECTIVE (candidate, 2026-10-23), read BEFORE its wipe:
    your nonartifact creatures, and the pod's creature count. A snapshot is
    right here and only here -- X is "destroyed THIS WAY", the wipe's own
    victims, and the wipe is one event (§0z19's live-zone rule is about
    effects that cause more effects, and nothing resolves in between)."""
    mine = [p for p in g.board if OPP.is_creature_now(g, p)
            and "Artifact" not in p.card.types]
    return mine, sum(o.creatures for o in OPP.living(g))


def join_the_collective(g, before):
    """"Create X 1/1 colorless Borg artifact creature tokens, where X is the
    number of nonartifact creatures destroyed this way." Yours: the snapshot's
    creatures no longer on the battlefield (an indestructible one survived,
    and is not counted). The pod's: what its count lost, rounded down -- the
    rule Culling Ritual's mana uses. A CEILING on the pod's half: their
    creatures are a count with no types (§4), so every one is taken as
    nonartifact. The Borgs are 1/1 creature tokens; their artifact type is
    read by nothing in this engine."""
    mine, pod_before = before
    on_board = {id(p) for p in g.board}
    x = sum(1 for p in mine if id(p) not in on_board)
    x += int(max(0.0, pod_before - sum(o.creatures for o in OPP.living(g)))
             + 1e-9)
    if x > 0:
        make_tokens(g, x, 1, 1, "Borg")
    g.m["collective_borgs"] += x


def make_tokens(g, n, power, toughness, name="token", vigilance=False):
    from edhmc.decks._evasion import FLYING_TOKENS
    for _ in range(int(n)):
        tok = Card(name=f"{name} token", types=frozenset({"Creature"}),
                   power=power, toughness=toughness,
                   flying=name in FLYING_TOKENS, vigilance=vigilance)
        g.board.append(Permanent(card=tok, sick=True, is_token=True))


def scrollwielder_lifelink(g, dealt):
    """RADIANT SCROLLWIELDER: "Instant and sorcery spells you control have
    lifelink." Lifelink gains what the source DEALT (CR 702.15b), which is not
    the bounded "could have mattered" figure the damage metric records: 6
    into a player on 2 life still gains 6. Called only for spell sources."""
    if dealt > 0 and g.has("Radiant Scrollwielder"):
        g.your_life += dealt
        g.m["lifelink_gained"] += dealt


def deal_pod_damage(g, amount, each=True, *, hits, spell, target=None):
    """`each=True`: an 'each opponent loses N' effect; amount is the pod total.

    `hits` is REQUIRED, and it is the number of times a source you control
    DEALS DAMAGE to an opponent in this call -- Guttersnipe is one hit per
    opponent, Boros Charm one, and "each opponent LOSES 3 life" is zero,
    because life loss is not damage. Artist's Talent's level 3 adds 2 per
    hit (`artist_bonus`, §0z48), so a call site that miscounts it misprices
    that card and nothing else. It has no default so that a new call site
    cannot be written without deciding.

    `spell` is REQUIRED for the same reason: is the SOURCE an instant or
    sorcery spell (Boros Charm, Soulfire Eruption, Olórin's Searing Light)
    rather than a permanent (Guttersnipe, Longshot, Pyremaw, Urabrask)?
    Radiant Scrollwielder gives the first kind lifelink (`scrollwielder_
    lifelink`, §0z50) -- the change its own docstring once called too big,
    until `hits` had made every call site answer half of it.
    """
    if amount <= 0:
        return
    amount += artist_bonus(g, hits)
    # BOUNDED: record what could have mattered, not what was asked for.
    # The divisor is the FULL POD, not the living count -- see OPP.pod_size.
    n = OPP.pod_size(g)
    alive = len(OPP.living(g))
    if spell:
        scrollwielder_lifelink(g, amount / n * alive if each
                               else (amount if alive else 0.0))
    # `target` (each=False only): an opponent the caller chose -- a spell
    # whose two targets must differ (Explosive Welcome). None is
    # `damage_single`'s closest-to-dying pick.
    amount = (OPP.damage_each(g, amount / n) if each
              else OPP.damage_single(g, amount, target=target))
    g.m["damage"] += amount
    g.m["spell_damage"] += amount
    if g.damage_by_turn:
        g.damage_by_turn[-1] += amount
    if g.result == "win" and g.m["turn_lethal"] == 99:
        g.m["turn_lethal"] = g.turn


# Monument to Endurance modes, in the order a pilot would take them. Each may
# be chosen only once per TURN — and Lorehold's rummage discards on each of the
# three opponents' turns, so the choice resets three extra times a round.
MONUMENT_MODES = ("draw", "drain", "treasure")


def discard_triggers(g, n=1):
    """Fire Monument to Endurance for n discards."""
    if not g.has("Monument to Endurance"):
        return
    order = g.cfg.get("monument_order", MONUMENT_MODES)
    for _ in range(n):
        # THE MODE IS A CHOICE, so a draw that would deck is not taken while
        # another mode is left (queued item 17).
        mode = next((m for m in order if m not in g.monument_used
                     and (m != "draw" or draw_is_safe(g, 1))), None)
        if mode is None:
            return                      # all three taken this turn
        g.monument_used.add(mode)
        g.m["monument_triggers"] += 1
        if mode == "draw":
            _draw_into_hand(g, 1)
        elif mode == "treasure":
            g.treasures += 1
            g.m["treasures_made"] += 1
        elif mode == "drain":
            deal_pod_damage(g, 9.0, hits=0, spell=False)   # each of 3 LOSES 3: not damage


def on_cast_triggers(g, card, is_copy=False):
    """Everything that watches you cast a spell.

    Copies made by Arcane Bombardment are genuinely cast, so they set these off
    too — which is most of why the card snowballs in a deck like this.
    """
    inst_sorc = bool(card.types & INSTANT_SORCERY)
    # "your FIRST instant or sorcery spell each turn": the cast, whether or
    # not the enchantment that reads it was out (§0z400).
    first = inst_sorc and not g.inst_cast

    if inst_sorc:
        g.inst_cast = True
        # Guttersnipe: 2 damage to EACH opponent, so 6 a pop.
        n_snipe = sum(1 for p in g.board if p.card.name == "Guttersnipe")
        deal_pod_damage(g, 6.0 * n_snipe, hits=OPP.pod_size(g) * n_snipe,
                        spell=False)
        # Urabrask: 1 damage to ONE target opponent per instant/sorcery.
        n_ura = sum(1 for p in g.board if p.card.name.startswith("Urabrask"))
        deal_pod_damage(g, 1.0 * n_ura, hits=n_ura, spell=False)
        # "... Add {R}" (§0z399): a pool that lasts the phase, so only a main
        # phase's casts can spend it. The Great Work is not modelled.
        if n_ura and g.in_main and (g.apex_mana == 0 or g.apex_color == "R"):
            g.apex_color = "R"
            g.apex_mana += n_ura
            g.m["urabrask_mana"] += n_ura
        # Caldera Pyremaw: "put a +1/+1 counter on this creature. THEN this
        # creature deals damage equal to its power to target opponent." The
        # counter lands first, so the first trigger already hits for 4, and it
        # is single-target, not each-opponent. It keys off CAST, so Bombardment
        # and Mastery copies (genuinely cast) set it off and Double Vision
        # copies (put on the stack) do not.
        for q in g.board:
            if q.card.name == "Caldera Pyremaw":
                q.counters += 1
                deal_pod_damage(g, float(g.power_of(q)), each=False, hits=1,
                                spell=False)
                g.m["pyremaw_damage"] += g.power_of(q)

    if "Creature" not in card.types:
        g.noncreature_this_turn += 1
        # Longshot, Rebel Bowman: 2 damage to EACH opponent per noncreature
        # spell, so 6 a pop — a Guttersnipe on a wider trigger.
        n_long = sum(1 for p in g.board
                     if p.card.name == "Longshot, Rebel Bowman")
        deal_pod_damage(g, 6.0 * n_long, hits=OPP.pod_size(g) * n_long,
                        spell=False)
        # Dragon's Rage Channeler: surveil 1. In a miracle deck the value is
        # binning a land off the top so the next draw is a live target.
        if g.has("Dragon's Rage Channeler") and g.library:
            top = g.library[-1]
            n_lands = sum(1 for p in g.board if p.card.is_land)
            if top.is_land and n_lands >= g.cfg.get("surveil_land_floor", 6):
                g.graveyard.append(g.library.pop())
        # Monastery Mentor: a 1/1 prowess Monk per noncreature spell.
        for _ in range(sum(1 for p in g.board
                           if p.card.name == "Monastery Mentor")):
            make_tokens(g, 1, 1, 1, "Monk")
        # Artist's Talent, level 1 (§0z48).
        artist_rummage(g)

    if first:                      # a copy that is cast is a cast (707.12)
        arcane_bombardment(g)
        double_vision(g, card)


def double_vision(g, card):
    """Whenever you cast your FIRST instant or sorcery each turn, copy it.

    Same "each turn" wording as Arcane Bombardment, so with Lorehold's rummage
    opening a window on all three opponents' turns a round can produce four
    triggers rather than one.

    Crucially the copy is PUT ON THE STACK, not cast (ruling 2020-06-23). So
    unlike Bombardment's and Mastery's copies -- which you genuinely cast -- it
    does NOT trigger Guttersnipe, Urabrask, Monastery Mentor or Bombardment.
    """
    if not g.has("Double Vision") or g.dv_fired_this_turn:
        return
    g.dv_fired_this_turn = True
    g.m["double_vision_copies"] += 1
    g.m["mv_cheated"] += card.mv
    g.m["total_mv_cast"] += card.mv
    apply_spell_effects(g, card, is_copy=True, was_cast=False)


def arcane_bombardment(g):
    """Whenever you cast your FIRST instant or sorcery each turn: exile one at
    random from the graveyard, then copy EVERY card exiled with it so far and
    cast the copies free.

    Two things make this strong here rather than merely good. It accumulates,
    so the Nth trigger yields N free spells. And it reads "each turn", not
    "each of your turns" — Lorehold's rummage gives a miracle window on all
    three opponents' turns, so a round can produce four triggers rather than
    one.
    """
    if not g.has("Arcane Bombardment") or g.bombardment_fired_this_turn:
        return
    g.bombardment_fired_this_turn = True

    pool = [c for c in g.graveyard
            if c.types & INSTANT_SORCERY]
    if pool:
        picked = pool[crn_randrange(g, "bombardment", len(pool))]
        remove_card(g.graveyard, picked)
        g.bombardment_exiled.append(picked)

    for card in list(g.bombardment_exiled):
        if not pilot_may_cast(g, card):
            continue                # "you MAY cast any number of the copies"
        g.m["bombardment_copies"] += 1
        g.m["mv_cheated"] += card.free_mv
        g.m["total_mv_cast"] += card.free_mv
        g.m["spells_cast"] += 1
        apply_spell_effects(g, card, is_copy=True)


def radiant_scrollwielder(g):
    """"At the beginning of your upkeep, exile an instant or sorcery card AT
    RANDOM FROM YOUR GRAVEYARD. You may cast it this turn. If a spell cast this
    way would be put into your graveyard, exile it instead."

    THE ZONE IS THE GRAVEYARD, NOT THE LIBRARY. Until 2026-09-05 this shared
    Galvanoth's code path and read `library[-1]`, which is a different card in
    almost every respect:

      from the LIBRARY   fires only when the top card happens to be an instant
                         or sorcery (~a third of upkeeps), and competes with
                         Galvanoth and the whole top-setter package for that
                         one card.
      from the GRAVEYARD fires EVERY upkeep from the moment one instant or
                         sorcery is in the yard -- which in a 36-spell list is
                         from about turn 4 -- and does not touch the top of the
                         library at all.

    Three details that are easy to get wrong and all matter here:

    1. THE EXILE IS NOT OPTIONAL. "Exile ... You MAY cast it" -- the card
       leaves the graveyard whether or not you can pay. That is a real COST in
       this deck: Arcane Bombardment draws from the same pool, The Dawning
       Archaic's cost reduction counts it, and Mizzix's Mastery targets it.
    2. YOU STILL PAY. Unlike Galvanoth this is not a free cast, so it does not
       add to `mv_cheated`.
    3. "Instant and sorcery spells you control have lifelink." MODELLED since
       §0z50 by `scrollwielder_lifelink`, at `deal_pod_damage`, whose `spell`
       argument every call site now states. This note used to say separating
       spell damage from creature damage at every call site was "a bigger
       change than this fix" -- true then, and made half-true by §0z48's
       required `hits`, which is how it came to be fifteen lines.
    """
    if not g.has("Radiant Scrollwielder"):
        return
    pool = [c for c in g.graveyard
            if c.types & INSTANT_SORCERY]
    if not pool:
        return
    picked = pool[crn_randrange(g, "scrollwielder", len(pool))]
    remove_card(g.graveyard, picked)               # exiled, cast or not
    g.m["scrollwielder_exiles"] += 1

    units = g.available_mana()
    cost = reduce_cost(g, picked)
    if can_pay(cost, units) is None:
        return
    paid = pay(g, cost, units)
    g.m["upkeep_free_casts"] += 1
    g.m["scrollwielder_casts"] += 1
    # "If a spell cast this way would be put into your graveyard, exile it
    # instead." It went BACK to the graveyard until §0z54, where the next
    # upkeep could pick it again.
    resolve_spell(g, picked, paid, from_hand=False, exile=True)


def storm_herd_x(g) -> int:
    """STORM HERD: "Create X 1/1 white Pegasus creature tokens with flying,
    where X is your life total." (§0z49)

    X was `cfg["storm_herd_x"]`, 40, written when this engine tracked no life
    at all. It has tracked life since pod v3, so X is read at RESOLUTION --
    a copy resolving later reads the life total then. Setting `storm_herd_x`
    still forces a constant, which is how the old number is reproduced.
    """
    forced = g.cfg.get("storm_herd_x")
    if forced is not None:
        return int(forced)
    return max(0, int(g.your_life))


def approach_resolves(g, card, is_copy, was_cast, from_hand):
    """APPROACH OF THE SECOND SUN: "If this spell was cast from your hand and
    you've cast another spell named Approach of the Second Sun this game, you
    win the game. Otherwise, put Approach of the Second Sun into its owner's
    library seventh from the top and you gain 7 life." (§0z55)

    Until §0z55 the "otherwise" half did not exist, so the card went to the
    graveyard and could never be cast twice -- the win was unreachable except
    through a copy. Now the first resolution puts it SEVENTH FROM THE TOP
    (with fewer than seven cards, at the bottom) and gains 7 life, and a
    later cast FROM HAND wins. A miracle is cast from hand, so Lorehold can
    miracle it back. A cast COPY (Bombardment, Mastery) counts as a spell
    named Approach that was cast, but is never "cast from your hand"; a copy
    put on the stack (Double Vision) is not cast at all. Either copy's
    "otherwise" gains the life and moves nothing -- a copy is not a card.
    """
    prior = g.m["approach_casts"]
    if was_cast:
        g.m["approach_casts"] += 1
    if not is_copy and from_hand and prior >= 1:
        if g.m["turn_won"] == 99:
            g.m["turn_won"] = g.turn
            g.m["approach_wins"] += 1
        g.result = "win"
        return
    g.your_life += 7
    if not is_copy:
        g.library.insert(max(0, len(g.library) - 6), card)
        g.m["approach_returned"] += 1
        # THE TABLE HAS SEEN IT (§0z62): Approach resolved and went seventh
        # from the top, and everyone knows what the next one does. The pod
        # reads this in `opponents.known_win_share` and `countered`.
        g.known_win = card.name


# "End the turn." (Ultima, 2026-10-07): the rest of YOUR turn is skipped
# when it resolves (§0z118). Read by `apply_spell_effects` and `main_phase`.
TURN_ENDERS = {"Ultima"}

# "Draw ..., THEN discard": the discard follows the draw. Every other
# `discards` card in this list discards as an additional cost, first.
DISCARD_AFTER_DRAW = frozenset({"Faithless Looting"})


def effect_discard(g, cards) -> None:
    """LIBRARY OF LENG: "If an effect causes you to discard a card, discard
    it, but you may put it on top of your library instead of into your
    graveyard." The pilot puts the best miracle target of the event there
    (§0z400; only the rummage offered it). A cost is not an effect."""
    best = None
    if g.has("Library of Leng") and cards:
        best = max(cards, key=lambda c: miracle_value(g, c))
        if miracle_value(g, best) <= 0:
            best = None
    g.graveyard.extend(c for c in cards if c is not best)
    if best is not None:
        g.library.append(best)
        g.m["leng_effect_to_top"] += 1


def discard_cost(g, card) -> None:
    """"As an additional cost to cast this spell, discard a card." Paid as it
    is cast, countered or not (601.2h, §0z400)."""
    if not card.discards or card.name in DISCARD_AFTER_DRAW:
        return
    g.cost_paid = card
    for _ in range(card.discards):
        if not g.hand:
            return
        worst = rummage_discard_choice(g)
        remove_card(g.hand, worst)
        g.graveyard.append(worst)
        discard_triggers(g, 1)
        g.m["spell_discards"] += 1
        g.m["cost_discards"] += 1


def discard_cards(g, n) -> int:
    """A spell's effect discards n cards, the rummage's pick each time, to
    the graveyard or Library of Leng's top, firing Monument to Endurance."""
    done, gone = 0, []
    for _ in range(n):
        if not g.hand:
            break
        worst = rummage_discard_choice(g)
        remove_card(g.hand, worst)
        gone.append(worst)
        done += 1
    effect_discard(g, gone)
    if done:
        discard_triggers(g, done)
        g.m["spell_discards"] += done
    return done


def gamble(g) -> None:
    """GAMBLE (item 24 change 4; was KNOWN_BLIND), verified against Scryfall
    2026-10-14: "Search your library for a card, put that card into your
    hand, discard a card at random, then shuffle."

    The card is the shared want order's (`engine.tutor_take`) -- NOT
    lorehold's miracle value, which orders the TOP of the library; this one
    goes to hand. The discard is random among the whole hand, the card just
    found included, on its own CRN stream, and it fires the discard
    triggers (Monument to Endurance) like any other. The shuffle is taken
    with the search: nothing here reads the order between the two. Copies
    search too. The pilot casts it only with `gamble_min_hand` other cards
    in hand (`pilot_may_cast`)."""
    pick = tutor_take(g, list(g.library), "gamble")
    if pick is not None:
        g.hand.append(pick)
    if not g.hand:
        return
    lost = g.hand.pop(crn_randrange(g, "gamble_discard", len(g.hand)))
    # "..., then shuffle" (§0z400). With Library of Leng a permanent goes back
    # into the library; an instant or sorcery is worth more in the graveyard.
    if g.has("Library of Leng") and not lost.types & INSTANT_SORCERY:
        g.library.append(lost)
        g.m["leng_effect_to_top"] += 1
    else:
        g.graveyard.append(lost)
    crn_shuffle(g, "gamble_shuffle", g.library)
    discard_triggers(g, 1)
    g.m["spell_discards"] += 1
    if lost is pick:
        g.m["gamble_lost_pick"] += 1


def searing_light_bodies(g) -> None:
    """OLÓRIN'S SEARING LIGHT (item 56, §0z284):
    "Each opponent exiles a creature with the greatest power among
    creatures that player controls. Spell mastery -- ... deals damage to
    each opponent equal to the power of the creature they exiled."

    Every opponent exiles first, then the damage, one hit a player who
    exiled a body (`deal_pod_damage(..., each=False, target=o)`: Artist's
    Talent adds to each hit, Radiant Scrollwielder's lifelink reads each).
    A player with no whole creature exiles nothing and takes nothing --
    the flat leg dealt it 2.5 -- and a 0-power utility body deals 0.
    `searing_light_pod_reads` counts the resolutions, only under the
    switch: the reach of the identity."""
    g.m["searing_light_pod_reads"] += 1
    exiled = [(o, OPP.exile_greatest_power(g, o)) for o in list(OPP.living(g))]
    if not spell_mastery(g):
        return
    for o, body in exiled:
        if body is not None and body.power > 0:
            g.m["searing_light_body_power"] += body.power
            deal_pod_damage(g, float(body.power), each=False, hits=1,
                            spell=True, target=o)


def apply_spell_effects(g, card, is_copy=False, was_cast=True,
                        from_hand=False):
    """The on-resolution half of a spell: damage, tokens, treasures, draw."""
    if is_copy:                            # "cast or copy": before it resolves
        if was_cast:
            on_cast_triggers(g, card, is_copy=True)
        storm_kiln(g, card)
    # The answer half of a removal spell resolves in `opponents.countered`,
    # which a hardcast and a miracle ask. A copy and a spell cast free, from
    # exile or from the graveyard never do, so it resolves here (§0z399: a
    # copied or free Swords to Plowshares did nothing).
    if g.answered is card:
        g.answered = None
    elif card.types & INSTANT_SORCERY:
        OPP.answer_pod_threat(g, card)
        OPP.spell_life_loss(g, card)
    sc = card.script
    if was_cast:
        note_cast(g, card.free_mv if is_copy or not g.last_paid else card.mv)
        cascades(g, card)
    if card.name == "Call Forth the Tempest":
        tempest(g, card.free_mv if was_cast else 0)
    if card.name == "Gamble":
        gamble(g)
    if sc in ("treasures", "draw2_treasure"):
        g.treasures += card.treasures
        g.m["treasures_made"] += card.treasures
    if sc == "brass_bounty":
        # "For each LAND you control, create a Treasure token." Lands only —
        # not permanents, and not the Treasures you already have.
        n = sum(1 for p in g.board if p.card.is_land)
        g.treasures += n
        g.m["treasures_made"] += n
        g.m["brass_treasures"] += n
    # A DISCARD AS AN ADDITIONAL COST -- Thrill of Possibility, Big Score,
    # Unexpected Windfall -- is paid before the draw; Faithless Looting's
    # "draw two cards, then discard two cards" after it (§0z117; §0z116
    # item 3). Both used to fire Monument to Endurance and remove no card,
    # so the hand grew by two where the text grows it by one (or none). A
    # copy pays no additional cost, but it does resolve Looting's discard.
    n_disc = card.discards
    after = card.name in DISCARD_AFTER_DRAW
    # Paid by `resolve_spell` as it is cast; a cast copy pays it here.
    if (is_copy and was_cast) or (not is_copy and g.cost_paid is not card):
        discard_cost(g, card)
    if not is_copy:
        g.cost_paid = None
    if sc in ("draw2", "draw2_treasure"):
        _draw_into_hand(g, 2)
    if n_disc and after:
        discard_cards(g, n_disc)
    if sc in ("draw2", "draw2_treasure"):
        pass
    elif sc == "draw4":
        _draw_into_hand(g, 4)
    elif sc == "apex":
        if g.cfg.get("apex_ten_mana", True):
            apex_of_power(g, is_copy=is_copy, from_hand=from_hand)
        else:
            _draw_into_hand(g, 4)       # the pre-2026-09-12 `draw4` stand-in
    elif sc == "mother_lode" and not g.cfg.get("mother_lode_discover", True):
        g.treasures += 5                # the pre-2026-09-12 flat 5 Treasures
        g.m["treasures_made"] += 5
    elif sc == "mother_lode":
        # "Discover 10. If the discovered card's mana value is less than 10,
        # create a number of TAPPED Treasure tokens equal to the difference."
        hit = discover(g, 10)
        n = 10 - int(hit.free_mv) if hit is not None else 0
        if n > 0:
            g.tapped_treasures += n
            g.m["treasures_made"] += n
            g.m["mother_lode_treasures"] += n
    elif sc == "invoke_calamity":
        invoke_calamity(g, self_card=card)
    elif sc == "jeskas_will":
        jeskas_will(g)
    elif sc == "past_in_flames":
        past_in_flames(g, self_card=card)
    elif sc == "volcanic_vision":
        volcanic_vision(g)
    elif sc == "soulfire":
        soulfire_eruption(g)
    elif sc == "prisoners_dilemma":
        prisoners_dilemma(g)
    elif sc == "furygale":
        furygale_flocking(g)
    elif sc == "searing_wind":
        # "Searing Wind deals 10 damage to any target." One opponent, the
        # closest to dying (`damage_single`), one hit (2026-10-09).
        g.m["searing_wind_resolved"] += 1
        deal_pod_damage(g, 10.0, each=False, hits=1, spell=True)
    elif sc == "explosive_welcome":
        explosive_welcome(g)
    elif sc == "phalanx":
        gideons_phalanx(g)
    elif sc == "light_realms":
        light_realms(g)
    elif sc == "profound_journey":
        profound_journey(g)
    elif sc == "seminar":
        restoration_seminar(g)
        g.paradigm[card.name] = card
    elif sc == "calamity":
        dance_with_calamity(g)
    elif sc == "devotion":
        # INCREASING DEVOTION (candidate, §0z388): "Create five 1/1 white Human
        # creature tokens. If this spell was cast from a graveyard, create ten
        # of those tokens instead." A copy was not cast from anywhere.
        n = 10 if g.from_yard is card and not is_copy else 5
        make_tokens(g, n, 1, 1, "Human")
        g.m["devotion_humans"] += n
    elif sc == "capstone":
        improvisation_capstone(g)
        g.paradigm[card.name] = card
    elif sc == "gyre":
        # IMMOLATING GYRE: its counters only -- the damage is the `wipe` tag
        # below (`resolve_own_wipe`, one-sided).
        # Read BEFORE the wipe, so `gyre_pod_killed` is what X took.
        g.m["gyre_resolved"] += 1
        g.m["gyre_x"] += sum(1 for c in g.graveyard
                             if c.types & INSTANT_SORCERY)
        x = OPP.gyre_x(g)
        g.m["gyre_pod_killed"] += sum(
            b.toughness <= x for o in OPP.living(g)
            for b in OPP.pod_bodies(g, o))
    elif sc == "searing_light":
        # "Each opponent exiles a creature with the greatest power among
        # creatures that player controls." An edict, NOT a board wipe — it was
        # tagged ("wipe", "onesided") and routed through resolve_own_wipe,
        # which is a different effect entirely.
        searing_light_bodies(g)
    elif sc == "invincible_hymn":
        # "Count the number of cards in your library. Your life total BECOMES
        # that number." Not lifegain — a set, and it can go down.
        g.m["hymn_life_delta"] += len(g.library) - g.your_life
        g.your_life = float(len(g.library))
    elif sc == "reverse_sands":
        # "Redistribute any number of players' life totals." The multiset of
        # totals is preserved; you just reassign it. A pilot takes the biggest
        # for themselves and hands the smallest to whoever is most dangerous,
        # which is what the opponent model's `opponent_threat` ranks.
        alive = OPP.living(g)
        if alive:
            pool = sorted([g.your_life] + [o.life for o in alive], reverse=True)
            g.m["sands_life_delta"] += pool[0] - g.your_life
            g.your_life = pool[0]
            rest = pool[1:]
            ranked = sorted(alive, key=lambda o: OPP.rival_threat(g, o),
                            reverse=True)
            # biggest threat gets the smallest remaining total
            for o, life in zip(ranked, reversed(rest)):
                o.life = life
            OPP._check_eliminations(g)
    elif sc == "storm_herd":
        n = storm_herd_x(g)
        make_tokens(g, n, 1, 1, "Pegasus")
        g.m["storm_herd_pegasi"] += n
    elif sc == "extra_turn":
        _draw_into_hand(g, 4)
        g.m["extra_turns"] += 1
    elif sc == "approach":
        approach_resolves(g, card, is_copy=is_copy, was_cast=was_cast,
                          from_hand=from_hand)
    elif sc == "tutor" and not is_copy:
        # A COPY FINDS NOTHING, by choice (a search for a kind of card may
        # fail to find, 701.23b): its card would take the place of a spell
        # the miracle windows want on top, -0.0017 +-0.0015 (§0z398).
        # Enlightened Tutor: find an artifact or enchantment and put it ON TOP
        # of the library, not into hand. In this deck that also consumes the
        # next draw, which is why the choice is state-dependent rather than
        # just "take the best card".
        pool = [x for x in g.library
                if x.is_permanent
                and ("Artifact" in x.types or "Enchantment" in x.types)
                and not x.is_land]
        shortlist = g.cfg.get("tutor_targets", ())
        cands = [x for x in pool if x.name in shortlist] or pool
        if cands:
            if g.cfg.get("tutor_policy") == "random":
                pick = cands[crn_randrange(g, "tutor", len(cands))]
            elif g.cfg.get("tutor_policy") == "adaptive":
                # Learned from 14,028 randomised tutor resolutions. The
                # commander's presence flips which target is correct: without
                # Lorehold you want the cards that work on their own; with it
                # you want the ones that scale off the extra miracle windows.
                if not g.commander_cast or g.turn <= 6:
                    order = ("Land Tax", "Monument to Endurance", "Sol Ring",
                             "Smothering Tithe", "Sensei's Divining Top",
                             "Library of Leng", "Arcane Bombardment")
                else:
                    order = ("Arcane Bombardment", "Sensei's Divining Top",
                             "Smothering Tithe", "Land Tax", "Sol Ring",
                             "Library of Leng", "Monument to Endurance")
                pick = min(cands, key=lambda x: (order.index(x.name)
                                                 if x.name in order else 99,
                                                 -x.mv))
            else:
                order = g.cfg.get("tutor_order", ()) or tutor_stage(g)
                pick = EN.fetch_pick(
                    g, "enlightened_tutor", cands, lambda p: min(
                        p, key=lambda x: (order.index(x.name)
                                          if x.name in order else 99, -x.mv)))
            remove_card(g.library, pick)
            crn_shuffle(g, "tutor_shuffle", g.library)        # §0z400
            g.library.append(pick)          # on top
            g.tutor_log.append((g.turn, pick.name,
                                sum(1 for p in g.board if p.card.is_land),
                                len(g.hand), int(g.commander_cast)))
    elif sc == "mastery":
        # Mizzix's Mastery. Base {3}{R} exiles and copies ONE instant/sorcery
        # from the graveyard; overload {5}{R}{R}{R} does it to every one.
        #
        # Overload is an alternative cost, and so is miracle, so the two cannot
        # be combined -- a Mastery miracled for {2} off Lorehold gets the
        # single-target mode only. Modelling it as always-overloaded (and at
        # the wrong overload cost) massively overstated the card.
        pool = [x for x in g.graveyard
                if x.types & INSTANT_SORCERY]
        # Overload was asked as 9 mana or more; it costs 8, less with a
        # discount, so it never happened (§0z389). The base cost is 4.
        # A cast copy is free, so it cannot be overloaded (601.2b); a copy
        # put on the stack keeps the original's choice (707.10).
        if (g.last_paid <= 4 or (is_copy and was_cast)) and pool:
            pool = [max(pool, key=lambda x: x.mv)]   # single target
        for x in pool:                   # every target is exiled first
            remove_card(g.graveyard, x)
        for x in pool:
            if g.result is not None:
                return
            if not pilot_may_cast(g, x):
                continue                   # "you MAY cast the copy" (item 17)
            g.m["mastery_copies"] += 1
            g.m["mv_cheated"] += x.free_mv
            g.m["total_mv_cast"] += x.free_mv
            g.m["spells_cast"] += 1
            apply_spell_effects(g, x, is_copy=True)
    elif sc == "wheel":
        g.m["wheel_casts"] += 1
        hand, g.hand = g.hand, []
        effect_discard(g, hand)
        discard_triggers(g, len(hand))
        PD.they_wheel(g, 7)                                  # §0z348
        _draw_into_hand(g, 7)
        tithe_forced_draws(g, 7)             # "EACH player ... draws seven"
    elif sc == "borrowed_knowledge":
        # "Choose one — • Discard your hand, then draw cards equal to the
        #  number of cards in TARGET OPPONENT'S HAND. • Discard your hand,
        #  then draw cards equal to the NUMBER OF CARDS DISCARDED THIS WAY."
        #
        # The better of the two since §0z348 (the pod has hands to count).
        #
        # IT WAS `draw2`, AND KNOWN_ISSUES §0f PRESCRIBES THE WRONG FIX. That
        # section says to reuse the `wheel` script above; a wheel draws a flat
        # 7 and this draws only what it discarded, so `wheel` would OVERSTATE
        # the card — the opposite of §0f's own claim that all three of its
        # cards understate.
        #
        # The draw is not the half that was missing. Net cards are ZERO here;
        # what `draw2` never did is put the hand in the GRAVEYARD, which in
        # this deck is the resource Arcane Bombardment, Mizzix's Mastery, The
        # Dawning Archaic and Radiant Scrollwielder all feed on.
        #
        # No `is_copy` guard, unlike `wheel`: that guard exists to stop a copy
        # handing you a second free seven. This card is self-limiting — a copy
        # resolving after the original finds an empty hand and draws nothing —
        # so suppressing it would be a modelling choice where none is needed.
        if g.cfg.get("borrowed_knowledge_discard", True):
            n = len(g.hand)
            hand, g.hand = g.hand, []
            effect_discard(g, hand)
            discard_triggers(g, n)
            draws = borrowed_draws(g, n)
            if draws > n:
                g.m["borrowed_from_pod"] += draws - n
            _draw_into_hand(g, draws)
            g.m["borrowed_discards"] += n
        else:
            _draw_into_hand(g, 2)      # the pre-2026-09-11 `draw2` stand-in
    if "wipe" in card.tags:
        borg = collective_before(g) if sc == "join_collective" else None
        OPP.resolve_own_wipe(g, spare_own="onesided" in card.tags, card=card)
        if borg is not None:
            join_the_collective(g, borg)
        # ULTIMA: "... End the turn." Every remaining step of the turn is
        # skipped -- combat, the second main phase, the end step's casts --
        # so the pilot casts it after combat (`main_phase`). §0z118;
        # `own_wipe_scope=False` is the old wipe that let the turn go on.
        if card.name in TURN_ENDERS and g.cfg.get("own_wipe_scope", True):
            if g.pod_seat is None:
                g.turn_ended = True
            else:                            # miracled on theirs, §0z400
                g.pod_turn_over = True
            g.m["turns_ended"] += 1
    if card.tokens:
        make_tokens(g, *card.tokens)
    if card.name == "Emeria's Call":
        EN.emeria_shield(g)
    if card.name == PERCH:               # not a field: it is held as a
        make_tokens(g, 4, 2, 2, "Bird")  # response (`OPP.pure_response`)
    # `pod_damage` is a single-target DAMAGE spell's number (Boros Charm is
    # the only card carrying one; tests/test_artists_talent.py pins that).
    deal_pod_damage(g, card.pod_damage, hits=1, spell=True)


def note_cast(g, mv) -> None:
    """You cast a spell of this mana value, this turn: yours or an
    opponent's, an extra turn being another."""
    now = (g.turn, getattr(g, "pod_seat", None), g.m["extra_turns_taken"])
    if g.mv_cast_turn != now:
        g.mv_cast_turn, g.mv_cast = now, 0.0
    g.mv_cast += mv


def cascades(g, card) -> None:
    """CALL FORTH THE TEMPEST (§0z382; Scryfall 2026-12-25): "Cascade,
    cascade". Each triggers on the CAST and resolves before the spell, so a
    countered one still cascades and what it finds counts for the damage."""
    if card.name != "Call Forth the Tempest":
        return
    paid = g.last_paid
    for _ in range(2):
        if g.result is None:
            cascade(g, card.free_mv)
    g.last_paid = paid


def cascade(g, mv) -> None:
    """702.85a: exile from the top until a nonland card of LESSER mana value;
    you may cast it free if the spell is lesser too; the rest go to the
    bottom (in order, as `discover`'s do)."""
    exiled, hit = [], None
    while g.library:
        c = g.library.pop()
        if not c.is_land and c.free_mv < mv:
            hit = c
            break
        exiled.append(c)
    if hit is not None and not pilot_may_cast(g, hit):
        exiled.append(hit)
        hit = None
        g.m["cascade_declined"] += 1
    g.library[0:0] = exiled
    if hit is None:
        return
    g.m["free_casts"] += 1
    g.m["cascade_casts"] += 1
    g.m["cascade_mv"] += hit.free_mv
    cast_free(g, hit)


def tempest(g, own) -> None:
    """"Call Forth the Tempest deals damage to each creature your opponents
    control equal to the total mana value of other spells you've cast this
    turn." `own`: its own mana value, when it is one of them."""
    note_cast(g, 0.0)
    n = g.mv_cast - own
    g.m["tempest_damage"] += n
    g.m["tempest_pod_killed"] += burn_the_pod(g, n)


def burn_the_pod(g, n) -> int:
    """An instant or sorcery of yours deals `n` to each creature the pod
    controls (Volcanic Vision, Call Forth the Tempest); returns how many die.
    Radiant Scrollwielder's lifelink is on all of it."""
    if n <= 0:
        return 0
    scrollwielder_lifelink(g, n * sum(len(OPP.pod_bodies(g, o))
                                      for o in OPP.living(g)))
    return sum(OPP.kill_pod_bodies(g, o, lambda b: b.toughness <= n,
                                   destroy=True) for o in OPP.living(g))


def discover(g, x: int):
    """DISCOVER X — the half of Hit the Mother Lode that was a flat 5 Treasures.

    "To discover N, exile cards from the top of your library until you exile a
    NONLAND card with mana value N or less. Cast it without paying its mana
    cost or put it into your hand. Put the rest on the bottom in a random
    order."

    Structurally this is `sunbird` with two differences, and both matter. It
    digs UNTIL it hits rather than looking at a fixed window, so it cannot
    whiff while a legal card sits one deeper; and at N=10 in this list the hit
    is effectively guaranteed, where Sunbird's is conditional on the window.
    That is why §0f called this "a free Rise of the Eldrazi off the top".

    Mana value, so `free_mv`: an {X} spell in the library has X=0, which is
    exactly the quantity `free_mv` carries (§1).

    THE REST GO TO THE BOTTOM IN ORDER, NOT SHUFFLED, and that is a deliberate
    departure from the reminder text. It used to be justified by a second
    wrong thing -- `sunbird` shuffled its leftovers on the GAME rng, so adding
    a shuffle here "would buy nothing" against a leak that was already there.
    **That leak is closed (§0z17): `sunbird` now uses an addressed stream, and
    so would this.** The departure stands on its own merits instead: the order
    of cards on the bottom of a library can only matter to a game that reaches
    them, and these games end around turn 12.

    This docstring is itself the §0z13 shape -- a note whose stated reason
    stopped being true when an engine gap closed, and which nothing re-read.
    """
    exiled, hit = [], None
    while g.library:
        c = g.library.pop()
        if not c.is_land and c.free_mv <= x:
            hit = c
            break
        exiled.append(c)
    g.library[0:0] = exiled              # index 0 is the bottom
    g.m["discover_exiled"] += len(exiled)
    if hit is None:
        return None
    # "Cast it without paying its mana cost OR PUT IT INTO YOUR HAND" -- the
    # cast is a choice, so it asks `pilot_may_cast` like every other optional
    # site (§0z104). It did not, so a discovered Farewell always resolved.
    if g.cfg.get("wipe_gate_all_casts", True) and not pilot_may_cast(g, hit):
        g.hand.append(hit)
        g.m["discover_to_hand"] += 1
        return hit                  # the Treasures count it either way, §0z400
    g.m["free_casts"] += 1
    g.m["discover_casts"] += 1
    g.m["discover_mv"] += hit.free_mv
    resolve_spell(g, hit, 0, from_hand=False)
    return hit


def apex_of_power(g, is_copy=False, from_hand=True):
    """Apex of Power — modelled as `draw4`, which is not what it does.

    "Exile the top seven cards of your library. Until end of turn, you may
    cast spells from among them. If this spell was cast FROM YOUR HAND, add
    ten mana of any one color."

    THE TEN MANA IS THE CARD, and §0f said so: in a list holding Rise of the
    Eldrazi and Storm Herd, a ten-drop off the top of the exiled seven is the
    whole point. `draw4` gave four cards to hand and no mana, which is a
    different and much safer card.

    TWO REAL COSTS COME WITH IT, and `draw4` charged neither. Cards exiled and
    not cast are GONE -- not drawn, not bottomed -- so this mills you seven and
    keeps what it can pay for. And the mana is one COLOUR, chosen here for
    what the exiled cards actually want rather than being a wildcard.

    "If this spell was cast from your hand" is why `is_copy` is read: an
    Arcane Bombardment or Mizzix's Mastery copy exiles the seven and gets NO
    mana, which is most of why copying this card is worse than casting it.
    AND WHY `from_hand` IS (§0z178; Scryfall 2026-11-07):
    a cast from anywhere else -- Galvanoth's upkeep cast off the top, an
    attack trigger's (The Dawning Archaic, Goliath Daydreamer), discover,
    Sunbird's Invocation, Paradigm, rebound, Past in Flames, Underworld
    Breach -- is a cast, so it exiles the seven, and is not from the hand, so
    it adds nothing. Only `is_copy` was read until then, and every one of
    those casts made ten. A miracle is cast from the hand, and keeps them.

    THE MANA EMPTIES WITH ITS STEP OR PHASE (CR 106.4, 500.5; §0z178,
    `empty_pool`). It lasted the turn until then -- "generous, and said out
    loud": the ten made in main phase 1 paid for main phase 2, and the ten
    made by a free cast in the upkeep (Galvanoth, rebound) paid for the main
    phase. `lorehold_pool_empties=False` is that pool.
    """
    exiled = [g.library.pop() for _ in range(min(7, len(g.library)))]
    g.m["apex_exiled"] += len(exiled)

    if not is_copy and from_hand:                              # §0z178
        want = {c: sum(x.cost.get(c, 0) for x in exiled) for c in ("R", "W")}
        g.apex_color = max(("R", "W"), key=lambda c: want[c])
        g.apex_mana += 10
        g.m["apex_mana_made"] += 10
    elif not is_copy:
        g.m["apex_not_from_hand"] += 1     # cast, not from hand: no ten

    # Cast what the pool can afford, best first. Whatever is left stays exiled.
    pool = [c for c in exiled if not c.is_land]
    while pool:
        # "you MAY cast": a choice (§0z104), so a gated card is not cast.
        if g.cfg.get("wipe_gate_all_casts", True):
            pool = [c for c in pool if pilot_may_cast(g, c)]
            if not pool:
                break
        units = g.available_mana()
        best = next((c for c in sorted(pool, key=lambda c: (-c.priority, -c.mv))
                     if can_pay(reduce_cost(g, c), units) is not None), None)
        if best is None:
            break
        pool.remove(best)
        paid = pay(g, reduce_cost(g, best), units) or 0
        g.m["apex_casts"] += 1
        resolve_spell(g, best, paid, from_hand=False)
    g.m["apex_stranded"] += len(pool)


def jeskas_will(g):
    """Jeska's Will {2}{R}, verified against Scryfall 2026-09-16.

        Choose one. If you control a commander as you cast this spell, you may
        choose both instead.
        - Add {R} for each card in target opponent's hand.
        - Exile the top three cards of your library. You may play them this
          turn.

    BOTH MODES WITH LOREHOLD OUT SINCE §0z348: the pod has hands to count,
    and the mana is floating {R} (`apex_mana`), spent on
    the three cards first and lost with the turn. Without her, the second
    mode: this pilot never takes the mana alone, a floor.

    The "you MAY play them this turn" half is modelled as apex_of_power models
    its own exile: cast what the mana can afford, best first, and whatever is
    left is GONE rather than drawn. Lands among the three are lost, because
    this engine's land drop comes from hand.
    """
    n = PD.biggest_hand(g) if g.commander_cast else 0
    if n and g.in_main and (g.apex_mana == 0 or g.apex_color == "R"):
        g.apex_color = "R"
        g.apex_mana += n
        g.m["jeska_mana"] += n
    exiled = [g.library.pop() for _ in range(min(3, len(g.library)))]
    g.m["jeska_exiled"] += len(exiled)
    pool = [c for c in exiled if not c.is_land]
    while pool:
        # "you MAY cast": a choice (§0z104), so a gated card is not cast.
        if g.cfg.get("wipe_gate_all_casts", True):
            pool = [c for c in pool if pilot_may_cast(g, c)]
            if not pool:
                break
        units = g.available_mana()
        best = next((c for c in sorted(pool, key=lambda c: (-c.priority, -c.mv))
                     if can_pay(reduce_cost(g, c), units) is not None), None)
        if best is None:
            break
        pool.remove(best)
        paid = pay(g, reduce_cost(g, best), units) or 0
        g.m["jeska_casts"] += 1
        resolve_spell(g, best, paid, from_hand=False)
    g.m["jeska_stranded"] += len(pool)


# PRISONER'S DILEMMA, the payoff table, per opponent, by what the OTHERS chose:
#                       others all silent   others all snitch   others mixed
#   I choose silence           4                  12                 12
#   I choose snitch            0                   8                  0
# Snitch is STRICTLY better for every opponent whatever the others do, so it
# is the only equilibrium and the default; 'silence' is the table colluding
# against you, the floor. A mixed reveal is not a setting.
DILEMMA_DAMAGE = {"snitch": 8.0, "silence": 4.0}


def prisoners_dilemma(g):
    """PRISONER'S DILEMMA {3}{R}{R} (Scryfall, 2026-10-09):

        Each opponent secretly chooses silence or snitch, then the choices
        are revealed. If each opponent chose silence, Prisoner's Dilemma
        deals 4 damage to each of them. If each opponent chose snitch,
        Prisoner's Dilemma deals 8 damage to each of them. Otherwise,
        Prisoner's Dilemma deals 12 damage to each opponent who chose
        silence.

    THE CHOICE IS THE OPPONENTS', AND IT IS A KNOB, `dilemma_choice` -- the
    second opponent decision in the project after the vote (`voting.py`),
    and deliberately NOT `opp_vote_policy`: there, "adversarial" is a bloc
    that costs its members nothing, while here every silent opponent pays 4
    to 12 to hold the bloc, and each is better off defecting whatever the
    others do (DILEMMA_DAMAGE). Say the knob out loud with the number.

    DAMAGE, not life loss, so Artist's Talent's level 3 adds 2 to each
    opponent and Radiant Scrollwielder's lifelink reads it. "Each opponent"
    is the living ones, and both arguments are FULL-POD figures, as
    Guttersnipe's and Olórin's Searing Light's are: `deal_pod_damage`
    divides the total, Talent's bonus included, by `OPP.pod_size` and
    `damage_each` deals the quotient to the living. `hits=alive` would give
    each survivor 2 x alive / pod of the Talent's 2.
    """
    choice = g.cfg.get("dilemma_choice", "snitch")
    each = DILEMMA_DAMAGE[choice]
    if not OPP.living(g):
        return
    g.m["dilemma_resolved"] += 1
    n = OPP.pod_size(g)
    deal_pod_damage(g, each * n, hits=n, spell=True)


# ---------------------------------------------------------------------------
# The owner's second batch, 2026-10-09: big instants and sorceries that
# Lorehold's miracle {2} makes cheap. Oracle text from api.scryfall.com the
# same day, verbatim on each Proposal in edhmc/pending.py.
# ---------------------------------------------------------------------------

def furygale_flocking(g):
    """FURYGALE FLOCKING {8}{R}{R}: "For each opponent, create two 3/3 blue
    and red Elemental creature tokens with flying that attack that opponent
    this turn if able. They gain haste until end of turn." (Its cost
    reduction is `self_reduction`.)

    "Each opponent" is the LIVING ones. FLYING FROM THIS CARD'S TEXT, not
    `FLYING_TOKENS`: that set is keyed by subtype, and azusa's Elementals
    (Zendikar's Roil, Avenger) do not fly -- adding the subtype there would
    hand them wings. Haste until end of turn is an UNSICK token on the turn
    it is made (the untap step unsicks everything after), never `haste` on
    the Card -- a copy of the token would inherit that.

    NOT MODELLED, and named: "attack THAT opponent" -- the six join the one
    attack `combat_damage` splits across the pod, so a pair is not pinned to
    its own defender. Made on an opponent's upkeep they cannot attack that
    turn (it is not your combat) and attack on yours, as the rules say."""
    n = 2 * len(OPP.living(g))
    for _ in range(n):
        tok = Card(name="Elemental token", types=frozenset({"Creature"}),
                   power=3, toughness=3, flying=True)
        g.board.append(Permanent(card=tok, sick=False, is_token=True))
    # "attack ... this turn if able": the pilot may not hold them back.
    g.must_attack = (g.turn, tuple(g.board[-n:]) if n else ())
    g.m["furygale_tokens"] += n


def explosive_welcome(g):
    """EXPLOSIVE WELCOME {7}{R}: "Explosive Welcome deals 5 damage to any
    target and 3 damage to any other target. Add {R}{R}{R}."

    TWO DIFFERENT TARGETS. The pilot's pick: the two opponents closest to
    dying, the 5 on the lower -- unless the 3 alone kills the lower (Artist's
    Talent's +2 counted), when the 3 goes there and the 5 to the next. With
    one opponent left the second target is a creature (§4) and does nothing
    here. One hit each, so Talent and Scrollwielder read both.

    THE MANA EMPTIES BETWEEN STEPS (CR 106.4, 500.5; cited as 500.4 until
    §0z178), so {R}{R}{R} is added only when the spell resolves in a MAIN
    PHASE (`g.in_main`) -- a hardcast, or a free cast there -- into the
    one-colour pool Apex of Power uses, which empties with the phase
    (`empty_pool`, §0z178). From a miracle in the draw step or an opponent's
    upkeep it is lost, and counted (`welcome_mana_lost`)."""
    g.m["welcome_resolved"] += 1
    alive = sorted(OPP.living(g), key=lambda o: o.life)
    if alive:
        first = alive[0]
        second = alive[1] if len(alive) > 1 else None
        if second is not None and first.life <= 3 + artist_bonus(g, 1):
            plan = ((3.0, first), (5.0, second))
        else:
            plan = ((5.0, first), (3.0, second))
        for amount, o in plan:
            if o is not None:
                deal_pod_damage(g, amount, each=False, hits=1, spell=True,
                                target=o)
    if g.in_main and (g.apex_mana == 0 or g.apex_color == "R"):
        g.apex_color = "R"
        g.apex_mana += 3
        g.m["welcome_mana_added"] += 3
    else:
        g.m["welcome_mana_lost"] += 3


def gideons_phalanx(g):
    """GIDEON'S PHALANX {5}{W}{W}: "Create four 2/2 white Knight creature
    tokens with vigilance. Spell mastery -- If there are two or more instant
    and/or sorcery cards in your graveyard, creatures you control gain
    indestructible until end of turn."

    The Knights are modelled, with vigilance: an untapped Knight still
    blocks on the pod's turns (§0z186; it was inert until then).
    SPELL MASTERY IS NOT MODELLED: its indestructible matters only cast in
    response to a wrath, and the pod's removal is one round at the end of
    your turn that no miracle window overlaps -- as a protection spell it
    would need a `PROTECTION` entry that pays seven mana, which
    `try_protect` cannot express. Counted when it WOULD have applied
    (`phalanx_mastery`), so the floor has a size."""
    make_tokens(g, 4, 2, 2, "Knight", vigilance=True)     # §0z186
    g.m["phalanx_knights"] += 4
    if spell_mastery(g):
        g.m["phalanx_mastery"] += 1


def reanimation_target(g):
    """"Target permanent card from your graveyard": the pilot's pick, or None
    when there is no legal target. A nonland card by (threat, mana value), and a land only when nothing else is
    there. Recomputed per call: the zone is live (§0z19)."""
    perms = [c for c in g.graveyard if c.is_permanent or c.is_land]
    if not perms:
        return None
    nonland = [c for c in perms if not c.is_land]
    if nonland:
        # By what it is worth on the battlefield, not by the casting order:
        # that took a Sol Ring over a ten-drop (§0z399).
        return max(nonland, key=lambda c: (c.threat, c.mv))
    return perms[0]


def profound_journey(g):
    """PROFOUND JOURNEY {5}{W}{W}: "Return target permanent card from your
    graveyard to the battlefield. Rebound." The return; rebound is
    `resolve_spell` (cast from hand -> exiled) and `rebound_upkeep`.

    A permanent enters through `enters_battlefield`, the path a resolved
    permanent spell takes, so its ETBs fire; it is not CAST, so no cast
    trigger does. A land enters through `enter_land`, its own rule
    (§0z115). The target is re-read on resolution: an earlier effect in the
    same turn can have moved it (§0z19), and no target means nothing
    returns."""
    pick = reanimation_target(g)
    if pick is None:
        g.m["journey_fizzled"] += 1
        return
    remove_card(g.graveyard, pick)
    g.m["journey_returns"] += 1
    g.m["journey_mv"] += pick.mv
    if pick.is_land:
        after_land_enters(g, enter_land(g, pick))
    else:
        enters_battlefield(g, pick)


REALMS = "Return to the Light Realms"


def realms_pool(g) -> list:
    """The nonland permanent cards in your graveyard."""
    return [c for c in g.graveyard if c.is_permanent and not c.is_land]


def light_realms(g):
    """RETURN TO THE LIGHT REALMS {7}{W}{W} (candidate, §0z401; Scryfall
    2026-12-30): "Return all nonland permanent cards from your graveyard to the
    battlefield." No target. They are read once, leave together and enter one
    after another through `enters_battlefield`, as a resolved permanent does;
    nothing in the list counts how many entered at once. Not cast, so no cast
    trigger."""
    back = realms_pool(g)
    for c in back:
        remove_card(g.graveyard, c)
    for c in back:
        g.m["realms_returns"] += 1
        g.m["realms_mv"] += c.mv
        enters_battlefield(g, c)


def rebound_upkeep(g):
    """REBOUND's second half: "At the beginning of your next upkeep, you may
    cast this card from exile without paying its mana cost." A choice, so it
    asks `pilot_may_cast` (a target, the decking rule, the wipe gate); a card
    not cast stays in exile for good. Cast from EXILE, so it goes to the
    graveyard after this resolution -- no second rebound."""
    pending, g.rebound_exile = g.rebound_exile, []
    for card in pending:
        if g.result is not None:
            return
        if not pilot_may_cast(g, card):
            g.m["rebound_declined"] += 1
            continue
        g.m["rebound_casts"] += 1
        cast_free(g, card)


def flashback_options(g, units, reserve):
    """The graveyard cards castable for their OWN flashback cost right now:
    [(card, cost, pay_idx)], in `main_phase`'s option shape. 702.34a:
    "You may cast this card from your graveyard for its flashback cost.
    Then exile it." Cast as a sorcery or an instant would be; every card in
    `_evasion.FLASHBACK` today is a sorcery, so the main phase is the window.

    The same gates as a card in hand -- the wipe gate and the decking
    predicate (`pilot_may_cast`), and the miracle reserve -- because a
    flashback is a cast and a choice. `native_flashback=False` is the engine
    before 2026-10-09, when no card's own flashback was ever cast (Faithless
    Looting's included).
    """
    if not g.cfg.get("native_flashback", True):
        return []
    out = []
    for c in g.graveyard:
        if c.name not in FLASHBACK or not pilot_may_cast(g, c):
            continue
        cost = reduce_cost(g, c, flashback=True)
        idx = can_pay(cost, units)
        if idx is not None and len(units) - len(idx) >= reserve:
            out.append((c, cost, idx))
    return out


def cast_from_yard(g, card) -> None:
    """`card` leaves the graveyard to be cast FROM it: off the zone, and
    remembered until it resolves, for "if this spell was cast from a
    graveyard" (Increasing Devotion, §0z388). A cast from exile (Mizzix's
    Mastery, Radiant Scrollwielder, a dream) is not one, and does not call
    this."""
    remove_card(g.graveyard, card)
    g.from_yard = card


def exile_flashback(g, card):
    """702.34a: a card cast for its flashback cost is EXILED, not re-filed.

    Its own function for two reasons. `resolve_spell` files every
    non-permanent it resolves into the graveyard, so the removal before
    resolution is undone and this second removal is the one that implements
    the rule; and a mutation check needs to be able to switch the rule off to
    prove the check can fail, which a bare `if` inside the loop did not allow.
    """
    if card in g.graveyard:
        remove_card(g.graveyard, card)
        g.m["flashback_exiled"] += 1


def past_in_flames(g, self_card=None, cap=None):
    """Past in Flames {3}{R}, verified against Scryfall 2026-09-16.

        Each instant and sorcery card in your graveyard gains flashback until
        end of turn. The flashback cost is equal to its mana cost.

    NOT A FREE-CAST CARD, which is the whole difference between it and Invoke
    Calamity and the thing a from-memory implementation gets wrong. Flashback
    costs FULL PRICE, so this is bounded by mana and not by a card cap -- it
    converts leftover mana into a second use of the graveyard, and with an
    empty pool it does nothing at all.

    `mv_cheated` is therefore NOT credited: nothing is cheated. What it buys
    is card ADVANTAGE, which is why `flashback_casts` is the counter to read.

    THE POOL IS RECOMPUTED PER CAST (§0z19). Resolving a flashed-back spell
    runs the full resolution path, which can trigger Arcane Bombardment and
    exile another instant or sorcery out of the graveyard -- possibly the next
    pick. The selection is a snapshot and the zone is live.

    Exiled after resolution, as flashback demands, so each card is used once.
    """
    # `cap` lets ONE card reuse this function for ONE target rather than a
    # second copy of the rule (§0u): Stingcaster Mage grants flashback to a
    # single instant or sorcery in the yard, which is this loop with cap=1.
    cap = g.cfg.get("flashback_cap", 6) if cap is None else cap
    for _ in range(cap):
        units = g.available_mana()
        pool = [c for c in g.graveyard
                if c is not self_card
                and (c.types & INSTANT_SORCERY)]
        best = next((c for c in sorted(pool, key=lambda c: (-c.priority, -c.mv))
                     if can_pay(reduce_cost(g, c), units) is not None), None)
        if best is None:
            break
        cast_from_yard(g, best)
        paid = pay(g, reduce_cost(g, best), units) or 0
        g.m["flashback_casts"] += 1
        g.m["flashback_mv"] += best.free_mv
        resolve_spell(g, best, paid, from_hand=False)
        # AND IT STAYS EXILED. 702.34a: "If the flashback cost was paid, EXILE
        # this card instead of putting it anywhere else any time it would leave
        # the stack." The removal above is not enough on its own, because
        # `resolve_spell` files every non-permanent it resolves into the
        # graveyard (its closing `else`), so the card came straight back --
        # this line was missing from 2026-09-16 to 2026-09-21 and the docstring
        # above claimed the opposite of what the code did.
        #
        # THE COST OF THE GAP WAS NOT ONE CARD, IT WAS THE CAP. The pool is
        # recomputed per iteration (§0z19), so a card that returned to the yard
        # was affordable and highest-priority AGAIN: one Past in Flames could
        # cast the SAME spell up to `flashback_cap` times. Its measured
        # +0.0102 ±0.0038 (2026-09-16) is inflated by that and is restated in
        # KNOWN_ISSUES §0z38.
        exile_flashback(g, best)


def sunbird(g, card):
    """Sunbird's Invocation: "Whenever you cast a spell FROM YOUR HAND, reveal
    the top X cards of your library, where X is that spell's mana value. You may
    cast a spell with mana value X or less from among cards revealed this way
    without paying its mana cost. Put the rest on the bottom in a random order."

    Two clauses do the work in this deck and both are modelled literally. X is
    the spell's mana value, so a ten-drop digs ten deep; and the free spell must
    itself be MV <= X, which is why the trigger is worth so much more off the
    top end of the curve than off a Signet.

    The free cast is NOT from hand, so it cannot re-trigger this.

    `sunbird_triggers` counts how often the ability FIRES; `sunbird_casts` counts
    how often it actually finds something castable. The two are very different
    numbers and the staged justification in pending.py conflated them, so both
    are counted separately now. A trigger finds nothing whenever X is small --
    off a Signet it reveals two cards and needs an MV<=2 nonland among them --
    which is the same "worth far more off the top of the curve" point the
    docstring above makes, in the metric rather than in prose.
    """
    x = int(card.mv)
    if x <= 0 or not g.library:
        return
    g.m["sunbird_triggers"] += 1
    revealed = [g.library.pop() for _ in range(min(x, len(g.library)))]
    # "you MAY cast" -- a pick whose draw would deck is left (item 17).
    castable = [c for c in revealed if not c.is_land and c.mv <= x
                and pilot_may_cast(g, c)]
    pick = max(castable, key=lambda c: (c.free_mv, c.priority), default=None)
    if pick is not None:
        revealed.remove(pick)
    crn_shuffle(g, "sunbird", revealed)
    g.library[0:0] = revealed          # index 0 is the bottom of the library
    if pick is None:
        return
    g.m["free_casts"] += 1
    g.m["sunbird_casts"] += 1
    g.m["sunbird_mv"] += pick.free_mv
    resolve_spell(g, pick, 0, from_hand=False)


# PARADIGM (Strixhaven's Lessons, 702.x): "Then exile this spell. After you
# first resolve a spell with this name, you may cast a copy of it from exile
# without paying its mana cost at the beginning of each of your first main
# phases." Both cards were KNOWN_BLIND -- a vanilla seven-mana sorcery each --
# for want of code (item 24).
PARADIGM = {"seminar", "capstone"}


def seminar_target(g):
    """RESTORATION SEMINAR's "target NONLAND permanent card from your
    graveyard": `reanimation_target`'s pick (priority, then mana value)
    without its land fallback. None when there is no legal target."""
    pool = [c for c in g.graveyard if c.is_permanent and not c.is_land]
    if not pool:
        return None
    return max(pool, key=lambda c: (c.priority, c.mv))


def restoration_seminar(g):
    """RESTORATION SEMINAR {5}{W}{W} Sorcery -- Lesson, verified against
    Scryfall 2026-10-13: "Return target nonland permanent card from your
    graveyard to the battlefield. Paradigm." Profound Journey's return,
    nonland only; the card enters through `enters_battlefield` so its ETBs
    fire. The target is re-read on resolution (§0z19)."""
    pick = seminar_target(g)
    if pick is None:
        g.m["seminar_fizzled"] += 1
        return
    remove_card(g.graveyard, pick)
    g.m["seminar_returns"] += 1
    g.m["seminar_mv"] += pick.mv
    enters_battlefield(g, pick)


def improvisation_capstone(g):
    """IMPROVISATION CAPSTONE {5}{R}{R} Sorcery -- Lesson, verified against
    Scryfall 2026-10-13: "Exile cards from the top of your library until you
    exile cards with total mana value 4 or greater. You may cast any number
    of spells from among them without paying their mana costs. Paradigm."

    Mana value in the library is `free_mv` (X is 0); a land adds 0, so the
    dig runs past lands, which are lost -- they cannot be cast. Every spell
    the pilot MAY cast (`pilot_may_cast`: a target, the wipe gate, the
    decking rule) is cast, best first, through `cast_free`; the rest stay
    exiled, as Jeska's Will's leftovers do."""
    exiled, total = [], 0.0
    while g.library and total < 4:
        c = g.library.pop()
        exiled.append(c)
        total += c.free_mv
    g.m["capstone_exiled"] += len(exiled)
    for c in sorted((c for c in exiled if not c.is_land),
                    key=lambda c: (-c.priority, -c.mv)):
        if g.result is not None:
            return
        if not pilot_may_cast(g, c):
            continue
        g.m["capstone_casts"] += 1
        cast_free(g, c)


CALAMITY = "Dance with Calamity"
IMPULSIVITY = "Impulsivity"


def dance_with_calamity(g):
    """DANCE WITH CALAMITY {7}{R} (candidate, §0z388; Scryfall 2026-12-26):
    "Shuffle your library. As many times as you choose, you may exile the top
    card of your library. If the total mana value of the cards exiled this way
    is 13 or less, you may cast any number of spells from among those cards
    without paying their mana costs."

    A PUSH-YOUR-LUCK POLICY, said out loud: exile while the total is
    `calamity_stop` or less. A total past 13 casts nothing, and every card
    exiled is gone either way. Lands count 0 and are lost. The rest is
    `improvisation_capstone`'s: best first, through `cast_free`, each asking
    `pilot_may_cast`."""
    crn_shuffle(g, "calamity", g.library)
    exiled, total = [], 0.0
    while g.library and total <= g.cfg.get("calamity_stop", 7):
        c = g.library.pop()
        exiled.append(c)
        total += c.free_mv
    g.m["calamity_exiled"] += len(exiled)
    if total > 13:
        g.m["calamity_busts"] += 1
        return
    for c in sorted((c for c in exiled if not c.is_land),
                    key=lambda c: (-c.priority, -c.mv)):
        if g.result is not None:
            return
        if not pilot_may_cast(g, c):
            continue
        g.m["calamity_casts"] += 1
        g.m["free_casts"] += 1
        cast_free(g, c)


def impulsivity_enters(g):
    """IMPULSIVITY {6}{R} 7/5 (candidate, §0z388; Scryfall 2026-12-26): "When
    this creature enters, you may cast target instant or sorcery card from a
    graveyard without paying its mana cost. If that spell would be put into a
    graveyard, exile it instead." The Archaic's pick, for its reason: a wipe
    would take Impulsivity with it. An opponent's graveyard is not looked at,
    a floor; ENCORE {7}{R}{R} is `keywords`' (§0z393)."""
    best = dawning_archaic_pick(g)
    if best is None:
        return
    cast_from_yard(g, best)
    g.m["free_casts"] += 1
    g.m["impulsivity_casts"] += 1
    cast_free(g, best, exile=True)


def paradigm_step(g):
    """PARADIGM's copies, "at the beginning of each of your first main
    phases": once per exiled Lesson, free, CAST (so every cast trigger
    sees it), a copy that goes nowhere after resolving. "You may", so it
    asks `pilot_may_cast` -- Restoration Seminar with no target is not
    cast.

    THE CAPSTONE'S DECKING RULE, said out loud: its copy EXILES from the
    library rather than drawing, which `pilot_may_cast`'s decking check
    does not see, so it is declined while the library holds
    `capstone_min_library` (15, Shigeki's floor) cards or fewer (§0z42)."""
    floor = g.cfg.get("capstone_min_library", 15)
    for card in list(g.paradigm.values()):
        if g.result is not None:
            return
        if (not pilot_may_cast(g, card)
                or (card.script == "capstone" and len(g.library) <= floor)):
            g.m["paradigm_declined"] += 1
            continue
        g.m["paradigm_copies"] += 1
        cast_free(g, card)


def cast_free(g, card, exile=False, from_hand=False):
    """Cast `card` WITHOUT PAYING ITS MANA COST, through the whole pipeline.

    ONE path for every "you may cast ... without paying its mana cost" in this
    engine (§0z54): The Dawning Archaic, Invoke Calamity, Goliath Daydreamer's
    dream casts, Galvanoth. Each of them used to write out its own subset of
    `resolve_spell` -- the Archaic handled treasures, soulfire, tokens, pod
    damage and Guttersnipe and dropped everything else, so a spell it cast
    triggered no Longshot, Pyremaw, Mentor, Artist's Talent or Bombardment;
    Invoke's casts from HAND triggered nothing at all -- §0u's shape, four
    times in one file. A genuinely cast spell is a spell cast, however it was
    paid for.

    `exile`: "If that spell would be put into your graveyard, exile it
    instead" (the Archaic, Invoke, Radiant Scrollwielder). `mv_cheated` is the
    card's `free_mv` -- X is 0 when a cost is not paid. `from_hand`: Invoke
    Calamity can cast from HAND, and a free cast from hand is still cast from
    hand -- Approach of the Second Sun and Sunbird's Invocation both read it.
    """
    resolve_spell(g, card, 0, from_hand=from_hand, exile=exile,
                  cheated=card.free_mv)


def enters_battlefield(g, card):
    """A nonland permanent CARD you control enters the battlefield, and its
    "when this enters" abilities fire -- cast or not. ONE path for a resolved
    permanent spell and a reanimated card (Profound Journey, 2026-10-09):
    the ETBs below used to live inline in `resolve_spell`, where a second
    way onto the battlefield would have had to copy them (§0u)."""
    g.board.append(Permanent(card=card, sick=not card.haste))
    # CHIEF MAGISTRATE OF MERCADIA (§0z74): "When Chief Magistrate of
    # Mercadia enters, you become the monarch." One implementation for
    # six engines (§0z39); idempotent if you already hold the crown.
    if card.name == "Chief Magistrate of Mercadia":
        OPP.become_monarch(g)
    # PINNACLE MONK (§0z83): "When this creature enters, return target
    # instant or sorcery card from your graveyard to your hand." (Scryfall,
    # 2026-09-29.) Its prowess is `keywords`' (§0z393).
    if (card.name == "Pinnacle Monk"
            and regrow_best_spell(g) is not None):
        g.m["monk_returns"] += 1
    # STINGCASTER MAGE (Reality Fracture, preview text 2026-09-21):
    # "{1}{R} 2/1 Haste. When this creature enters, TARGET instant or
    # sorcery card in your graveyard gains flashback until end of turn.
    # The flashback cost is equal to its mana cost."
    #
    # ONE target, so it is `past_in_flames` with cap=1 -- the same function,
    # not a second copy of the rule (§0u). Everything that makes Past in
    # Flames honest applies unchanged: flashback costs FULL PRICE, so
    # nothing is cheated and `mv_cheated` is not credited; the pool is
    # recomputed per cast (§0z19); and the card is exiled on resolution.
    #
    # A FLOOR, and the clause is named: the real card grants flashback
    # UNTIL END OF TURN, so a pilot who cannot pay right now may still cast
    # it later in the same turn. This fires immediately or not at all,
    # exactly as Past in Flames does, so a Stingcaster resolved with the
    # mana already spent does nothing where the card would have done
    # something. Conservative in the same direction for both cards.
    if card.name == IMPULSIVITY:
        impulsivity_enters(g)
    if card.name == "Stingcaster Mage":
        # Its OWN casts, as a difference. Assigning `flashback_casts`
        # here would have copied Past in Flames' running total into this
        # counter and read as one Stingcaster cast per Past in Flames
        # cast -- §0z28's lesson about a draw credited to the wrong
        # counter, pointed at a cast.
        before = g.m["flashback_casts"]
        past_in_flames(g, self_card=card, cap=1)
        g.m["stingcaster_casts"] += g.m["flashback_casts"] - before


def resolve_spell(g, card, paid, from_hand=True, exile=False, cheated=None):
    g.last_paid = paid
    g.m["spells_cast"] += 1
    g.m["total_mv_cast"] += card.mv if cheated is None else card.free_mv
    g.m["mv_cheated"] += (max(0.0, card.mv - paid) if cheated is None
                          else cheated)
    if card.name in g.cfg.get("watch", ()):
        g.m["cast_test_card"] = 1
        g.m["test_card_turn"] = min(g.m["test_card_turn"], g.turn)

    # CAST TRIGGERS GO ON THE STACK ABOVE THE SPELL and resolve first (603.3,
    # §0z400): they ran after it, so a wrath ate its own triggers' sources.
    answered, from_yard = g.answered is card, g.from_yard
    g.answered = None
    discard_cost(g, card)
    cost_paid = g.cost_paid
    cast_triggers(g, card, from_hand)
    g.cost_paid = cost_paid
    g.last_paid, g.from_yard = paid, from_yard     # a nested cast set them
    if answered:
        g.answered = card
    if g.result is None:
        apply_spell_effects(g, card, from_hand=from_hand)
    g.from_yard = None

    if card.is_permanent:
        enters_battlefield(g, card)
    elif card.script in PARADIGM:
        pass                 # "Then exile this spell" (a copy: nothing)
    elif card.name in SELF_EXILING:
        pass                       # "Exile <self>." Not in the graveyard.
    elif card.name in TURN_ENDERS and (g.turn_ended or g.pod_turn_over):
        pass                       # ending the turn exiles it, 724.1b
    elif card.script == "approach":
        pass        # it placed itself in the library, or the game is over
    elif from_hand and card.name in REBOUND:
        # REBOUND (702.88a): "If you cast this spell from your hand, exile it
        # as it resolves. At the beginning of your next upkeep, you may cast
        # this card from exile without paying its mana cost." A miracle is
        # cast from hand. Ahead of Invoke Calamity's and Goliath's "exile it
        # instead": every one is a replacement the CONTROLLER orders, and a
        # pilot takes the one that gives the card back (616.1).
        g.rebound_exile.append(card)
        g.m["rebound_exiled"] += 1
    elif exile and (card.types & INSTANT_SORCERY):
        g.m["free_cast_exiled"] += 1   # "... exile it instead" (cast_free)
    elif (from_hand and g.has("Goliath Daydreamer")
          and (card.types & INSTANT_SORCERY)):
        # GOLIATH DAYDREAMER, FIRST ABILITY -- AND IT IS A DRAWBACK HERE.
        #
        #   "Whenever you cast an instant or sorcery spell FROM YOUR HAND,
        #    exile that card with a dream counter on it instead of putting it
        #    into your graveyard as it resolves."
        #
        # KNOWN_ISSUES §7 flagged this years before it was implemented and was
        # right to: this deck's engine is its own graveyard. Arcane
        # Bombardment, Mizzix's Mastery, The Dawning Archaic and Radiant
        # Scrollwielder all feed on instants and sorceries in the yard, and
        # this ability takes every one of them out of reach. It is not an
        # "unmodelled upside" -- the unmodelled part cuts BOTH ways, which is
        # exactly what §7's re-check warned a future measurement must not
        # assume. `dream_starved` counts the cards it denied the graveyard so
        # the cost is visible next to the benefit.
        g.dream_exile.append(card)
        g.m["dream_exiled"] += 1
        g.m["dream_starved"] += 1
    else:
        g.graveyard.append(card)


def cast_triggers(g, card, from_hand) -> None:
    """Everything that watches this cast: the permanents, magecraft, and
    Sunbird's Invocation's "from your hand"."""
    on_cast_triggers(g, card)
    storm_kiln(g, card)
    if from_hand and g.has("Sunbird's Invocation") \
            and card.name != "Sunbird's Invocation":
        sunbird(g, card)          # it is not on the battlefield for its own cast


def exiled_land(g) -> None:
    """A land Soulfire Eruption exiled is played before one from hand: it is
    gone when its window closes."""
    lands = [e for e in g.impulse if e[0].is_land]
    if not lands or g.land_drops_used >= g.land_drops:
        return
    hand, g.hand = g.hand, [e[0] for e in lands]
    play_land(g)
    left = {id(c) for c in g.hand}
    g.hand = hand
    g.impulse = [e for e in g.impulse
                 if not e[0].is_land or id(e[0]) in left]
    g.m["soulfire_lands"] += 1


def soulfire_eruption(g) -> None:
    """SOULFIRE ERUPTION (§0z389; Scryfall 2026-12-26): "Choose any number of
    target creatures, planeswalkers, and/or players. For each of them, exile
    the top card of your library, then Soulfire Eruption deals damage equal to
    that card's mana value to that permanent or player. You may play the
    exiled cards until the end of your next turn." Each opponent, then the
    creatures of theirs you can aim at, biggest first, while the library
    allows it (`draw_is_safe`). The exiled cards were lost, and only the
    players were targets."""
    name = "Soulfire Eruption"
    aims = [(o, None) for o in OPP.living(g)]
    aims += sorted(((o, b) for o in OPP.living(g) for b in OPP.pod_bodies(g, o)
                    if b.ward is None and OPP.aimable(g, b, name)),
                   key=lambda ob: -ob[1].mv)
    while aims and not draw_is_safe(g, len(aims)):
        aims.pop()
    for o, body in aims:
        card = g.library.pop()
        g.impulse.append((card, g.turn + 1))
        g.m["soulfire_exiled"] += 1
        n = float(card.free_mv)
        if body is None:
            deal_pod_damage(g, n, each=False, hits=1, spell=True, target=o)
        elif n >= body.toughness:
            g.m["soulfire_pod_killed"] += OPP.kill_pod_bodies(
                g, o, lambda b, me=body: b is me, destroy=True)
        if g.result is not None:
            return


def storm_kiln(g, card):
    """Storm-Kiln Artist: a Treasure per instant/sorcery cast (magecraft)."""
    if (card.types & INSTANT_SORCERY) and \
            g.has("Storm-Kiln Artist"):
        g.treasures += 1
        g.m["treasures_made"] += 1


def countered_cast_triggers(g, card, from_hand=True):
    """A countered spell was still CAST (§0z151, `cast_triggers_countered`).

    Every "whenever you cast" in this deck lives in `resolve_spell`'s path --
    `on_cast_triggers`, Storm-Kiln Artist's magecraft, Sunbird's Invocation's
    "from your hand" -- so until §0z151 a countered spell set off none of
    them. A copy is never countered here, so `is_copy` is always False.
    """
    if not g.cfg.get("cast_triggers_countered", True):
        return
    discard_cost(g, card)
    note_cast(g, card.mv)
    cascades(g, card)
    if card.script == "approach":      # cast, though it never resolved
        g.m["approach_casts"] += 1
    cast_triggers(g, card, from_hand)


# "Exile <self>." Both cards say it, and it matters here: a card that exiles
# itself is NOT in the graveyard afterwards, so it cannot be re-bought by
# Arcane Bombardment, The Dawning Archaic, Radiant Scrollwielder or Mizzix's
# Mastery. In a deck built on re-buying its own graveyard that is a real cost
# and it is the half a naive implementation drops. The set was two scripts
# typed by hand, and Rise of the Eldrazi, Mizzix's Mastery and Perch
# Protection were bought back (§0z389); `test_card_audit` S checks the names
# against the card texts.
PERCH = "Perch Protection"
SELF_EXILING = {"Invoke Calamity", "Volcanic Vision", "Rise of the Eldrazi",
                "Mizzix's Mastery", PERCH}


def invoke_calamity(g, self_card=None):
    """Invoke Calamity {1}{R}{R}{R}{R}, verified against Scryfall 2026-09-13.

        You may cast up to two instant and/or sorcery spells with total mana
        value 6 or less from your graveyard and/or hand without paying their
        mana costs. If those spells would be put into your graveyard, exile
        them instead. Exile Invoke Calamity.

    TOTAL mana value 6 or less ACROSS BOTH, not 6 each -- the constraint that
    makes this a two-threes card rather than a two-sixes card, and the one a
    from-memory implementation gets wrong.

    THE POOL IS GRAVEYARD **AND HAND**, which is why this is not just another
    recursion spell: with nothing in the yard it still casts two off the top of
    your hand. Both zones are searched together and the best legal pair wins.

    `is_copy` is passed TRUE for a graveyard cast and FALSE for a hand cast,
    and that is not cosmetic: `apex_of_power` reads it to decide whether its
    "add ten mana of any one color" fires, because Apex's clause is worded
    "if you cast it from your hand". Invoke can do either.

    A FLOOR, said out loud: Invoke Calamity is an INSTANT and this engine casts
    at sorcery speed, so the "hold it up and respond" line does not exist here.
    """
    cap = g.cfg.get("invoke_mv_cap", 6)

    # INVOKE CALAMITY IS NOT A LEGAL TARGET FOR ITSELF. It is on the stack
    # while it resolves, not in the graveyard and not in the hand, so the pool
    # must exclude it -- and in the miracle path it is still sitting in `hand`
    # when this runs, so nothing else excludes it. Left in, it selected itself,
    # cast itself, and recursed; the crash that surfaced was `.remove()`
    # failing on the second pick, which is a much later symptom than the bug.
    def eligible(c):
        return (c is not self_card
                and (c.types & INSTANT_SORCERY))

    pool = [("graveyard", c) for c in g.graveyard if eligible(c)]
    pool += [("hand", c) for c in g.hand if eligible(c)]
    if not pool:
        return

    # Best legal set of at most two by total free_mv, which is the quantity
    # this deck's primary metric is denominated in (`mv_cheated`).
    best, best_val = [], -1.0
    for i, (zi, ci) in enumerate(pool):
        if ci.free_mv <= cap and ci.free_mv > best_val:
            best, best_val = [(zi, ci)], ci.free_mv
        for j in range(i + 1, len(pool)):
            zj, cj = pool[j]
            tot = ci.free_mv + cj.free_mv
            if tot <= cap and tot > best_val:
                best, best_val = [(zi, ci), (zj, cj)], tot
    for zone, card in best:
        # RE-CHECKED PER PICK, because casting the first one can move the
        # second. `apply_spell_effects` runs the full resolution path -- it can
        # trigger Arcane Bombardment, which exiles a random instant or sorcery
        # from the graveyard, and that card may be the one selected here. The
        # selection is a snapshot; the zone is live. If it has gone, it has
        # genuinely gone, and casting it anyway would be conjuring a card.
        src = g.graveyard if zone == "graveyard" else g.hand
        if card not in src:
            g.m["invoke_lost_target"] += 1
            continue
        if not pilot_may_cast(g, card):
            continue                # "you MAY cast", checked per pick (§0z19)
        if zone == "graveyard":
            cast_from_yard(g, card)
        else:
            src.remove(card)
        g.m["invoke_free_casts"] += 1
        g.m["invoke_mv"] += card.free_mv
        g.m["free_casts"] += 1
        # "If those spells would be put into your graveyard, exile them
        # instead" -- so they are gone, not recycled. Through `cast_free`
        # since §0z54: a spell cast from HAND this way used to trigger
        # nothing (it went through `apply_spell_effects` as a non-copy).
        cast_free(g, card, exile=True, from_hand=(zone == "hand"))


# ENLIGHTENED TUTOR'S PILOT (§0z371, the owner's yes 2026-12-23). The card
# goes on top, so it IS the next draw: early, a six-drop is a draw thrown
# away, and what casts the six-drops sooner is worth the card.
TUTOR_EARLY = ("Land Tax", "Sol Ring", "Smothering Tithe",
               "Monument to Endurance", "Arcane Bombardment")
TUTOR_LATE = ("Arcane Bombardment",)


def tutor_stage(g) -> tuple:
    """What Enlightened Tutor looks for first, through `tutor_early_turns`
    (4) and after it; what neither names, by mana value. `tutor_policy`
    "mv" is the rule before: the highest mana value, whatever the turn."""
    if g.cfg.get("tutor_policy", "staged") != "staged":
        return ()
    return (TUTOR_EARLY if g.turn <= g.cfg.get("tutor_early_turns", 4)
            else TUTOR_LATE)


def volcanic_vision(g):
    """Volcanic Vision {5}{R}{R}, verified against Scryfall 2026-09-13.

        Return target instant or sorcery card from your graveyard to your
        hand. Volcanic Vision deals damage equal to that card's mana value to
        each creature your opponents control. Exile Volcanic Vision.

    Both sentences are modelled; the damage reads the bodies' toughness. It
    returns the LARGEST instant or sorcery, which makes the damage biggest,
    whatever the board.
    """
    best = regrow_best_spell(g)
    if best is None:
        return
    g.m["vision_returns"] += 1
    g.m["vision_mv"] += best.free_mv
    # THE DAMAGE HALF (item 24, change 1).
    g.m["vision_pod_killed"] += burn_the_pod(g, best.free_mv)


def regrow_best_spell(g):
    """"Return target instant or sorcery card from your graveyard to your
    hand": the largest, by `free_mv`. Volcanic Vision's rule and Pinnacle
    Monk's (§0z83) -- one function, so the two cannot pick differently.
    Returns the card, or None when the graveyard holds none."""
    pool = [c for c in g.graveyard
            if c.types & INSTANT_SORCERY]
    if not pool:
        return None
    best = max(pool, key=lambda c: c.free_mv)
    remove_card(g.graveyard, best)
    g.hand.append(best)
    return best


def dawning_archaic_pick(g):
    """The Archaic's target: the biggest instant or sorcery in the graveyard
    by `free_mv` -- with two policy exclusions, said out loud. NOT A WIPE:
    casting Blasphemous Act or Farewell off an attack trigger destroys your
    own attackers, the Archaic among them, before they deal damage; the old
    inlined subset could not cast a wipe at all, so this keeps a choice it
    never had to make. And not a spell whose draws would deck you
    (`pilot_may_cast`), because the cast is a "may"."""
    pool = [c for c in g.graveyard
            if (c.types & INSTANT_SORCERY)
            and ("wipe" not in c.tags or "onesided" in c.tags)
            and pilot_may_cast(g, c)]
    return max(pool, key=lambda c: c.free_mv, default=None)


def dawning_archaic_attack(g):
    """THE DAWNING ARCHAIC: "Whenever The Dawning Archaic attacks, you may cast
    target instant or sorcery card from your graveyard without paying its mana
    cost. If that spell would be put into your graveyard, exile it instead."
    Through `cast_free` since §0z54, so the spell does everything it does
    when cast from hand, and is exiled afterwards."""
    best = dawning_archaic_pick(g)
    if best is None:
        return
    cast_from_yard(g, best)
    g.m["free_casts"] += 1
    g.m["archaic_casts"] += 1
    cast_free(g, best, exile=True)


def goliath_attack(g):
    """Goliath Daydreamer's second ability, on attack.

        Whenever this creature attacks, you may cast a spell from among cards
        you own in exile with dream counters on them without paying its mana
        cost.

    Cast through `cast_free` since §0z54 -- the whole pipeline. It used
    `apply_spell_effects(is_copy=True)`, which fired the cast triggers but
    treated a real card as a copy: its discards were skipped and it went
    nowhere afterwards. Cast from exile, not from hand, so Goliath's own
    first ability does not re-exile it; it goes to the graveyard.
    """
    if not g.dream_exile:
        return
    # "You may cast a spell from among cards you own in exile with dream
    # counters": a choice (§0z104), so a gated card stays in exile.
    pool = (g.dream_exile if not g.cfg.get("wipe_gate_all_casts", True)
            else [c for c in g.dream_exile if pilot_may_cast(g, c)])
    if not pool:
        return
    best = max(pool, key=lambda c: c.free_mv)
    g.dream_exile.remove(best)
    g.m["dream_free_casts"] += 1
    g.m["free_casts"] += 1
    cast_free(g, best)


def underworld_breach(g):
    """Underworld Breach: "Each nonland card in your graveyard has escape. The
    escape cost is equal to the card's mana cost plus exile three OTHER cards
    from your graveyard. At the beginning of the end step, sacrifice this."

    Two clauses decide what this card is worth in a fair deck, and both are
    modelled. You pay the FULL mana cost — escape cheats cards, not mana, so
    nothing here lands in `mv_cheated`. And the enchantment is sacrificed at the
    next end step, so a hardcast Breach is a one-turn effect: whatever leftover
    mana you have on the turn it resolves, converted into graveyard spells at a
    rate of three exiled cards each.

    Called after the postcombat main phase, which is where the leftover mana is.
    """
    if not g.has("Underworld Breach"):
        return
    for _ in range(g.cfg.get("breach_cap", 4)):
        pool = [c for c in g.graveyard if not c.is_land]
        if len(pool) < 4:                 # the card itself plus three to exile
            return
        units = g.available_mana()
        options = []
        for c in pool:
            cost = reduce_cost(g, c)
            if can_pay(cost, units) is not None:
                options.append((c, cost))
        if not options:
            return
        card, cost = max(options, key=lambda it: cast_rank(g, it[0]))  # item 42
        paid = pay(g, cost, units)
        remove_card(g.graveyard, card)
        g.m["escape_casts"] += 1
        # exile three OTHER cards from the graveyard
        for c in [x for x in g.graveyard if not x.is_land][:3]:
            remove_card(g.graveyard, c)
        resolve_spell(g, card, paid, from_hand=False)


def hold_for_miracle(g, card):
    """Should we decline to hardcast this and set it up for a miracle instead?

    Paying seven mana for a seven-drop when you could pay {2} for it is the
    single biggest mistake a naive policy makes in this deck. But holding only
    works if you can get the card back on top of your library - otherwise it
    rots in hand forever. So the rule is conditional on actually controlling a
    way to put it there.
    """
    if not (g.commander_cast or g.has("Molecule Man")):
        return False
    if len(g.hand) > turn_knob(g, "hand_cap", 7):
        return False                       # hand is clogged, just cast it
    can_set_top = g.has("Library of Leng") or any(
        g.has(n) for n in TOP_SETTERS if n != "Library of Leng")
    if not can_set_top:
        return False
    # ADOPTED 2026-11-03 (§0z164, §0z168): never hold. A threshold of 3
    # kept the deck's top end in hand for a miracle that, of every card it
    # held, about half never cast (§0z165); every threshold lost to none.
    # `hold_min_value=3.0` restores the old pilot.
    if miracle_value(g, card) < turn_knob(g, "hold_min_value", 99.0):
        return False
    return True


def reserve_for(g) -> int:
    """How much mana to leave untapped for the off-turn miracle windows.

    ADOPTED 2026-11-03 (§0z164, §0z168): `miracle_reserve` is 0 by default --
    every reserve above 0 lost, monotonically, and the main phase now spends
    what it can and floats only what it could not. `miracle_reserve=2`
    restores the old constant, which was the miracle cost off a bare
    Lorehold. But the cost is not always 2: `miracle_need`
    reads the board, and it is 1 with Artist's Talent at level 2 and 0 with
    Molecule Man. So the constant OVER-HOLDS whenever either is on the battlefield --
    the main phase declines to cast a spell to protect mana the miracle will
    not spend.

    `miracle_reserve="need"` holds exactly `miracle_need(g)` instead. Kept as
    an option rather than made the default until it is measured, because
    CLAUDE.md's standing claim that "the default is right" rests only on
    RAISING the constant having been tried, never on lowering it or on making
    it exact -- which is the gap this option exists to close.

    `reserve_overheld` counts the mana held beyond what the miracle would
    cost, so the size of the mistake is visible even in a run that does not
    change the policy.
    """
    if not g.commander_cast:
        return 0
    want = turn_knob(g, "miracle_reserve", 0)
    if want == "need":
        want = miracle_need(g)
    elif want == "known":
        # §0z164: HOLD ONLY FOR A MIRACLE YOU CAN SEE COMING. Sensei's
        # Divining Top's last sort is known order, so a top card from it is
        # known; Library of Leng puts the best miracle from hand on top in
        # the pod's first window. Either way hold exactly what that card's
        # miracle costs; with neither, hold nothing (reserve 0 measured best
        # of the constants).
        top = g.library[-1] if g.library else None
        if (top is not None and g.has("Sensei's Divining Top")
                and g.top_known and id(top) in g.top_known
                and miracle_value(g, top) > 0):
            return miracle_need(g, top)
        if g.has("Library of Leng"):
            best = max(g.hand, key=lambda c: miracle_value(g, c), default=None)
            if best is not None and miracle_value(g, best) > 0:
                return miracle_need(g, best)
        return 0
    return want


def command_beacon(g) -> bool:
    """COMMAND BEACON (§0z113): "{T}: Add {C}. {T}, Sacrifice this land: Put
    your commander into your hand from the command zone."

    A cast from HAND pays no commander tax (903.8 taxes casts from the
    command zone only), so the Beacon saves the tax for the price of a land.
    The policy, said out loud: sacrifice it only when the tax has reached
    `beacon_min_tax` (default 4 -- two deaths) AND the commander can be cast
    from hand THIS TURN from the rest of the pool, and then cast it at once.
    The commander therefore never sits in hand, where a rummage could take
    it -- a pilot holding it would face that, and this one does not.

    The engine charges the tax at DEATH (`opponents.destroy` adds 2), not at
    the cast. A cast from hand adds nothing, so the tax comes down by 2 here
    and the next death -- or a counter -- puts it back: net, the Beacon cast
    leaves the tax where it was. Returns True when it cast the commander.
    """
    if g.commander_tax < g.cfg.get("beacon_min_tax", 4):
        return False
    beacon = next((p for p in g.board if p.card.name == "Command Beacon"
                   and not p.tapped), None)
    if beacon is None:
        return False
    beacon.tapped = True              # its mana is not available: it is the cost
    units = g.available_mana()
    cost = dict(g.commander.cost)
    if can_pay(cost, units) is None:
        beacon.tapped = False
        return False
    g.board.remove(beacon)
    g.graveyard.append(beacon.card)
    g.m["beacon_used"] += 1
    g.m["beacon_tax_saved"] += g.commander_tax
    idx = g.spells_this_turn
    g.spells_this_turn += 1
    pay(g, cost, units)
    g.commander_tax -= 2
    note_cast(g, g.commander.mv)
    if OPP.countered(g, g.commander, idx):
        g.commander_countered()
        return True
    g.board.append(Permanent(card=g.commander, sick=False))
    g.commander_cast = True
    g.m["spells_cast"] += 1
    return True


def main_phase(g, reserve=0):
    g.in_main = True
    try:
        _main_phase(g, reserve)
    finally:
        g.in_main = False


def _main_phase(g, reserve=0):
    """reserve: mana left untapped for miracle windows on opponents' turns.

    This is not a detail. Lorehold's rummage creates three miracle windows per
    round on other players' turns, and your lands do not untap until your own
    untap step, so hitting them means deliberately not spending mana on your
    turn. It is a real cost, and it is exactly why the deck runs Victory Chimes
    and Bender's Waterskin, which untap on EVERY untap step.
    """
    while True:
        if g.turn_ended:
            break                     # Ultima ended the turn (§0z118)
        units = g.available_mana()

        if not g.commander_cast and command_beacon(g):
            continue
        if not g.commander_cast:
            ccost = dict(g.commander.cost)
            ccost["gen"] = ccost.get("gen", 0) + g.commander_tax
            if can_pay(ccost, units) is not None:
                idx = g.spells_this_turn
                g.spells_this_turn += 1
                pay(g, ccost, units)
                note_cast(g, g.commander.mv)
                if OPP.countered(g, g.commander, idx):
                    g.commander_countered()
                    continue
                g.board.append(Permanent(card=g.commander, sick=False))
                g.commander_cast = True
                g.m["spells_cast"] += 1
                continue

        n_lands = sum(1 for p in g.board if p.card.is_land)
        options = []
        mode_cost = {}
        for c in g.hand + [e[0] for e in g.impulse]:
            if c.is_land or hold_for_miracle(g, c):
                continue
            # Hold an MDFC for its land face while the mana base is short.
            if c.land_face and n_lands < g.cfg.get("mdfc_land_floor", 5):
                continue
            if not OPP.own_wipe_castable(g, c):
                continue
            # item 24, change 2. Not an extra turn (§0z400: Rise waited for
            # something to destroy).
            if c.script != "extra_turn" and OPP.hold_answer(g, c):
                continue
            # A spell that ends the turn waits for the main phase after
            # combat, or it costs the attack (§0z118).
            if (c.name in TURN_ENDERS and g.precombat
                    and g.cfg.get("own_wipe_scope", True)):
                continue
            if not pilot_may_cast(g, c):
                continue
            # THE MODE IS CHOSEN HERE, NOT AFTER THE CARD IS PICKED, and
            # that is the one behavioural change §0z20 makes to this engine:
            # Mizzix's Mastery's overload now respects the mana RESERVE like
            # every other cost, where the old special case was applied after
            # the reserve check and could spend straight through it.
            # Only the card cast is priced (§0z149). A payment spends one
            # unit per mana of its cost, so the reserve reads the cost.
            mode = choose_mode_cost(c, reduce_cost(g, c), units, g=g)
            if mode is None:
                continue
            cost, _tag = mode
            if len(units) - sum(cost.values()) >= reserve:
                options.append((c, cost, None))
                mode_cost[id(c)] = cost
        # A card's own flashback, from the graveyard (2026-10-09). The pool
        # is recomputed every pass, as Past in Flames' is (§0z19).
        flashed = flashback_options(g, units, reserve)
        options.extend(flashed)
        if not options:
            break

        # item 18: greedy unless `cast_lookahead`. The third element is the
        # payment, built only when the lookahead reads it (§0z149).
        card, cost, _ = lookahead_pick(
            g, options, units, lambda it: cast_rank(g, it[0]),   # item 42
            cost_of=lambda it: it[1],
            pay_of=lazy_pay_of(mode_cost, units, slot=2))
        idx = g.spells_this_turn
        g.spells_this_turn += 1
        paid = pay(g, cost, units)
        if any(card is f[0] for f in flashed):
            # FLASHBACK: off the graveyard, and EXILED whenever it leaves the
            # stack -- countered or resolved (702.34a). Not from hand, so no
            # Sunbird's Invocation and no Goliath dream.
            cast_from_yard(g, card)
            g.m["native_flashback_casts"] += 1
            if card.name in g.cfg.get("watch", ()):
                g.m["test_card_flashbacks"] += 1
            if OPP.countered(g, card, idx):
                g.m["countered"] += 1
                g.m["flashback_exiled"] += 1
                countered_cast_triggers(g, card, from_hand=False)
                continue
            g.answered = card
            resolve_spell(g, card, paid, from_hand=False)
            exile_flashback(g, card)
            continue
        from_hand = card in g.hand
        if from_hand:
            remove_card(g.hand, card)
        else:
            g.impulse = [e for e in g.impulse if e[0] is not card]
            g.m["soulfire_casts"] += 1
        if OPP.countered(g, card, idx):
            g.spell_countered(card)
            countered_cast_triggers(g, card, from_hand=from_hand)
            continue
        g.answered = card
        resolve_spell(g, card, paid, from_hand=from_hand)


# ---------------------------------------------------------------------------
# Combat
# ---------------------------------------------------------------------------

def combat(g):
    """The module's entry point, kept for its callers: combat is
    `engine.BaseGame.combat` through this engine's hooks (§0z328)."""
    g.combat()


# ---------------------------------------------------------------------------
# Turn loop
# ---------------------------------------------------------------------------

DRAW_LANDS = ("Mikokoro, Center of the Sea", "Geier Reach Sanitarium")


def tithe_forced_draws(g, n) -> None:
    """SMOTHERING TITHE on draws YOU make the pod take -- Reforge the Soul's
    seven, Mikokoro's and Geier Reach Sanitarium's one (§0z153,
    `tithe_forced_draws`). Each is a trigger, and the pod pays for none of
    them -- the owner's call (2026-10-22), made when the round's own
    Treasures assumed the same. Those are paid from the pod's leftover mana
    since §0z246 (`engine.tithe_treasures`); these still are not, a small
    ceiling, said there."""
    if g.has("Smothering Tithe") and g.cfg.get("tithe_forced_draws", True):
        k = int(n) * len(OPP.living(g))
        g.treasures += k
        g.m["treasures_made"] += k
        g.m["tithe_forced_treasures"] += k


def draw_land_windows(g):
    """MIKOKORO, CENTER OF THE SEA: "{2}, {T}: Each player draws a card."
    GEIER REACH SANITARIUM: "{2}, {T}: Each player draws a card, then
    discards a card." (Scryfall, 2026-10-06; §0z115.) Instant speed, so
    a draw on an OPPONENT'S turn -- and the first card drawn on a turn is a
    miracle. Neither was modelled: both were colourless lands.

    THE POLICY, said out loud, paid from the mana
    held over your turn (`float_mana`, which counts the land's own {C} --
    so each activation costs 3 of it):
      Lorehold NOT on the battlefield: her rummage opens no windows, so the
        land's draw IS one -- used on the opponents' upkeeps, one land each,
        as the commander's rummage would be.
      Lorehold on the battlefield: her rummage already took each turn's
        first draw, so the land's is a plain draw (Mikokoro) or a rummage
        (the Sanitarium) on what the windows left, after the round.
    The opponents draw too (§0z348), and discard. The Sanitarium's discard is the
    rummage's pick, to the graveyard (Artist's Talent's rule)."""
    ready = _draw_lands_ready(g)
    if not ready or g.result is not None:
        return
    if not g.commander_cast:
        for _ in OPP.living(g):          # each opponent's TURN, §0z133
            if not draw_land_window(g, ready):
                break
        return
    for land in ready:
        if g.float_mana < 3 or not draw_is_safe(g, 1) or g.result is not None:
            break
        _draw_land_activate(g)
        _draw_into_hand(g, 1)
        _sanitarium_discard(g, land)


def _draw_lands_ready(g) -> list:
    return [p for p in getattr(g, "draw_lands_ready", ())
            if p in g.board and p.card.name in DRAW_LANDS]


def _draw_land_activate(g) -> None:
    g.float_mana -= 3
    g.m["draw_land_activations"] += 1
    PD.they_draw(g, 1)                                       # §0z348
    tithe_forced_draws(g, 1)             # "EACH player draws a card"


def _sanitarium_discard(g, land) -> None:
    if land.card.name == "Geier Reach Sanitarium":
        PD.they_discard(g, 1)
    if land.card.name == "Geier Reach Sanitarium" and g.hand:
        worst = rummage_discard_choice(g)
        remove_card(g.hand, worst)
        effect_discard(g, [worst])
        discard_triggers(g, 1)


def draw_land_window(g, ready) -> bool:
    """ONE opponent's upkeep, Lorehold not out: a draw land's draw is that
    turn's first, so a miracle window (`draw_land_windows`' loop body, and
    since §0z179 that opponent's upkeep under `lorehold_seat_upkeeps`).
    `ready` is consumed. False when no window could open."""
    if (not ready or g.float_mana < 3 or not draw_is_safe(g, 1)
            or g.result is not None):
        return False
    land = ready.pop(0)
    _draw_land_activate(g)
    g.spells_this_turn = 0
    g.noncreature_this_turn = 0
    _drawn, cast = miracle_window(g, off_turn=True)
    g.m["draw_land_windows"] += 1
    g.m["draw_land_miracles"] += cast
    _sanitarium_discard(g, land)
    return True


def opponent_upkeep_windows(g):
    """Lorehold's rummage: three extra miracle windows per round."""
    if not g.commander_cast:
        return
    cross_turn = sum(1 for p in g.board if "cross_turn" in p.card.tags)
    for _ in OPP.living(g):          # each opponent's TURN, §0z133
        rummage_window(g, cross_turn)


def rummage_window(g, cross_turn) -> None:
    """ONE opponent's upkeep with Lorehold out: the rummage and its miracle
    window (`opponent_upkeep_windows`' loop body, and since §0z179 that
    opponent's upkeep itself under `lorehold_seat_upkeeps`)."""
    if not seat_upkeeps(g):                  # else `pod_upkeep` did it
        expire_cross_mana(g)
    add_cross_mana(g, cross_turn)   # these untap on every untap step
    # "you MAY discard a card. If you do, draw a card" -- declined when
    # the draw would deck you (queued item 17). Conservative in one case:
    # with Library of Leng the discarded card can go on top and be drawn
    # straight back, which is library-neutral; the pilot here passes on
    # that too.
    if not g.hand and top_miracle(g):
        return
    if not g.hand or not draw_is_safe(g, 1):
        return
    # Discard the worst card (the pick lives in one function, which
    # Artist's Talent's rummage shares).
    worst = rummage_discard_choice(g)
    leng_card = None
    if g.has("Library of Leng"):
        # Discard the BEST miracle target instead: it goes on top and we
        # immediately draw it. This is the deck's core loop.
        #
        # BUT ONLY IF THE MIRACLE IS AFFORDABLE. The rummage discards a
        # card either way, so the choice is between two real plays:
        #   affordable  -> bin the best card, draw it back, miracle it for
        #                  {2}. Card-neutral and cheats its full cost.
        #   not         -> bin the WORST card to the graveyard and draw a
        #                  fresh one. That is a genuine upgrade.
        # Redirecting to the top when you cannot pay gets the worst of
        # both: you keep a card you already had and draw nothing new.
        # There was no gate here at all, which is most of why placements
        # were being made that could not be cast.
        best = max(g.hand, key=lambda c: miracle_value(g, c))
        afford = (g.float_mana + g.treasures) >= miracle_need(g, best)
        if afford and miracle_value(g, best) > 0:
            worst = best
            remove_card(g.hand, worst)
            g.library.append(worst)
            leng_card = worst
            g.m["leng_to_top"] += 1
            g.m["leng_mv_to_top"] += worst.mv
        else:
            remove_card(g.hand, worst)
            g.graveyard.append(worst)
    else:
        remove_card(g.hand, worst)
        g.graveyard.append(worst)
    # Library of Leng redirects where the card goes, but it is still a
    # discard, so Monument to Endurance still triggers either way.
    new_turn_flags(g)
    # A free top-setter can be used before EACH draw event, and Lorehold's
    # rummage supplies three extra ones per round on opponents' turns.
    # BUG FIXED 2026-09-05. `set_top` was called unconditionally, and it
    # appends ANOTHER card from hand on top of the library — burying the
    # card Library of Leng had just put there and consuming the draw on
    # the second-best target instead of the best. Measured at 26% of all
    # Leng placements. Two effects were competing for one slot and the
    # engine ran both blindly; no pilot would ever bury their own setup.
    # A top-setter is only wanted when Leng did NOT place something.
    st_card = (set_top(g, pool=g.float_mana + g.treasures)
               if leng_card is None else None)
    if leng_card is not None and (not g.library or g.library[-1] is not leng_card):
        g.m["leng_buried"] += 1
    drawn, cast = miracle_window(g, off_turn=True)
    if st_card is not None:
        g.m["settop_drawn"] += (drawn is st_card)
        g.m["settop_miracled"] += (drawn is st_card and cast)
    # TRIGGER ORDER, FIXED 2026-09-05. Monument to Endurance's discard
    # trigger used to resolve BEFORE the miracle window, and its "draw"
    # mode pops the top of the library — which is exactly where Library of
    # Leng had just put the card you intended to miracle. Measured: with
    # Monument on the battlefield, 78% of Leng placements were buried and
    # Leng miracles fell from 1.98 a game to 0.57. The deck was
    # cannibalising its own core loop.
    #
    # Both triggers are yours (Lorehold's "draw a card" and Monument's
    # "whenever you discard"), so YOU choose the order. A pilot resolves
    # Lorehold's draw first, takes the miracle, and lets Monument draw the
    # next card afterwards. That is what this now does.
    discard_triggers(g, 1)
    if leng_card is not None and drawn is leng_card:
        g.m["leng_drawn"] += 1
        if cast:
            g.m["leng_miracled"] += 1
            g.m["leng_mv_miracled"] += leng_card.mv


def add_cross_mana(g, n) -> None:
    """Victory Chimes, Bender's Waterskin: the mana of one opponent's turn."""
    if n:
        g.cross_mark = g.float_mana
        g.float_mana += n


def expire_cross_mana(g) -> None:
    """What that turn did not spend of it is gone (CR 500.5, §0z400: it added
    up over the round). It is spent before the lands' float."""
    if g.cross_mark is not None:
        lost = g.float_mana - g.cross_mark
        if lost > 0:
            g.float_mana = g.cross_mark
            g.m["cross_mana_expired"] += lost
        g.cross_mark = None


def empty_pool(g, where: str) -> None:
    """CR 106.4: "Each player's mana pool empties at the end of each step and
    phase" (500.5 says when). Lorehold's one pool that is not a permanent is
    Apex of Power's ten and Explosive Welcome's {R}{R}{R} (`g.apex_mana`), and
    it lasted the turn: reset only at the next untap (§0z178). Emptied now at
    the end of the upkeep, the draw step, main phase 1, combat, and main
    phase 2 (after Underworld Breach, which spends main 2's leftover).
    Treasures are permanents and keep; the board's untapped lands are the
    pod-turn float (`end_of_turn_float`, §0z168), not a pool. What empties is
    counted, `apex_mana_lost` and by boundary. `lorehold_pool_empties=False`
    is the old pool."""
    if not g.cfg.get("lorehold_pool_empties", True):       # §0z178
        return
    if g.apex_mana:
        g.m["apex_mana_lost"] += g.apex_mana
        g.m[f"apex_lost_{where}"] += g.apex_mana
        g.apex_mana = 0


def your_turn(g, extra=False):
    """Your turn, untap to cleanup -- `engine.BaseGame.play_your_turn`
    through this engine's phase hooks (§0z328). Returns the mana held for the
    miracle windows (`reserve_now`), as it always did."""
    g.play_your_turn(extra)
    return g.reserve_now


def end_of_turn_float(g) -> int:
    """The mana your turn leaves for the pod's turns: the BOARD'S untapped
    units (§0z166, §0z168). It was `len(mana_units(g))`, which is board +
    Apex + Treasures: every Treasure was then in the float AND in
    `g.treasures`, which each pod-turn payment adds again (and, the float
    spent first, a Treasure that paid survived), and Apex of Power's or
    Explosive Welcome's unspent mana outlived its step (CR 106.4: a mana pool
    empties at the end of each step). Treasures stay in `g.treasures`, where
    the pod's windows already read them. `float_board_only=False` restores
    the old float."""
    if g.cfg.get("float_board_only", True):
        units = available_mana(g)
        if cross_turn_untaps(g):
            # A `cross_turn` artifact's mana is the pod's turns' own (§0z185):
            # one in EACH opponent's turn, added at its upkeep, so it is not
            # in the float as well, untapped or not.
            kept = sum(1 for o in units.owners
                       if "cross_turn" not in getattr(getattr(o, "card", None),
                                                      "tags", ()))
            if kept < len(units):
                g.m["cross_turn_float_excluded"] += len(units) - kept
            return kept
        return len(units)
    return len(g.available_mana())


def cross_turn_count(g) -> int:
    """Victory Chimes and Bender's Waterskin on the battlefield: "Untap this
    artifact during each other player's untap step." (the `cross_turn` tag)."""
    return sum(1 for p in g.board if "cross_turn" in p.card.tags)


def cross_turn_untaps(g) -> bool:
    """Does a `cross_turn` artifact give exactly ONE mana in each opponent's
    turn, whether or not Lorehold is out (§0z184 finding 5, §0z185;
    `cross_turn_untaps`)? Before, only Lorehold's rummage windows added it
    (`rummage_window`), and the float at the end of your turn counted it too
    when it was left untapped -- one mana too many there, none at all with
    Lorehold not out. Only under the seat order, where each opponent's upkeep
    is a step to add it in."""
    return seat_upkeeps(g) and g.cfg.get("cross_turn_untaps", True)


def seat_upkeeps(g) -> bool:
    """Do lorehold's opponent-upkeep windows open INSIDE the pod's round, one
    at each opponent's upkeep (§0z179, `lorehold_seat_upkeeps`)? Only under
    the seat order: the old round has no opponent's upkeep to open them in,
    and they ran after it."""
    return (g.cfg.get("opponents", True)
            and g.cfg.get("lorehold_seat_upkeeps", True))


def take_turn(g):
    """The module's entry point, kept for its callers: the turn itself is
    `engine.BaseGame.take_turn` (§0z328); the round after it is
    `LoreholdGame.turn_pod`."""
    g.take_turn()


def simulate(deck, commander, cfg, seed):
    return run_game(lambda: LoreholdGame(deck, commander, cfg, seed),   # §0z328
                    take_turn, cfg, outputs)


def outputs(g):
    """The game's output dict: `finish` plus lorehold's own keys. One
    function, so a snapshot (§0z93) and the end of the game build it alike."""
    out = finish(g)
    out["miracle_rate"] = (out["miracle_hits"] / out["miracle_windows"]
                           if out["miracle_windows"] else 0.0)
    out["tutor_log"] = g.tutor_log
    return out
