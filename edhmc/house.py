"""
edhmc.house -- a dice engine for Mr. House, President and CEO (§0z325).

    Mr. House, President and CEO     {R}{W}{B}     0/4
      Legendary Artifact Creature -- Human
      Whenever you roll a 4 or higher, create a 3/3 colorless Robot artifact
      creature token. If you rolled 6 or higher, instead create that token
      and a Treasure token.
      {4}, {T}: Roll a six-sided die plus an additional six-sided die for
      each mana from Treasures spent to activate this ability.

Every card's text was read from Scryfall (2026-12-15) before its rule was
written. The list is `decks/house_v1.py`, the owner's draft 1 with 37 lands
(§0z324).

THE ENGINE IS THE SAGA ENGINE'S, SUBCLASSED. `HouseGame(SagaGame)`: the turn
(`saga.take_turn`), the mana and Treasures (real tokens, spent only when lands
and rocks cannot pay), the pilot's casts, combat's hold-back and responses, the
draw guards, are all the Saga engine's, reviewed for the Dathon list (§0z322).
Its Saga and commander rules read Sagas and Narci/Sigurd/Garnet/Dathon by name
and are inert here. What this module adds is the dice and the cards around
them, in the methods the Saga engine already calls: `tokens`, `etb`,
`resolve`, `cost_of`, `has_target`, `cast_draws`, `upkeep`, `land_step` (the
first main phase's own steps), `combat`, `sinks`, `end_step`, `on_pod_cast`,
`pay_from`, `available_mana`. `saga.py` is therefore in this deck's
fingerprint (`registry`): a change there moves this deck.

THE RULES OF A ROLL ARE `edhmc/dice.py` (CR 706). This module holds what a
result DOES: `on_dice_rolled`, the one place every "whenever you roll"
trigger lives -- Mr. House per die (4+: a Robot; 6+: a Robot and a Treasure),
Night Shift's Zombie per 6, Brazen Dwarf and Wyll and Barbarian Class level 2
and Vexing Puzzlebox per roll.

ONE TOKEN PATH (`tokens`), trostani's lesson (§0z4): every token this deck
makes goes through it, so each replacement is said once, in the order the
pilot would choose (616.1): Xorn's extra Treasure first, then Academy
Manufactor (a Clue, Food or Treasure becomes one of each), then the doublers
(Anointed Procession, Mondrak), so every replacement multiplies the most. The
triggers on a token entering are `etb`'s: Reckless Fireweaver (an artifact),
Losheel (an artifact creature, once a turn), Securitron Squadron (a creature
token), Mirkwood Bats (any token, and any token sacrificed -- a spent Treasure,
a cracked Clue, Food eaten), and the five of §0z386: Ingenious Artillerist (an
artifact), Weftstalker Ardent (another creature or artifact), Impact Tremors (a
creature), Nadier's Nightblade (a token leaving, however it leaves) and
Marionette Apprentice (another creature or artifact into the graveyard).

POLICIES, SAID OUT LOUD -- each a knob in docs/KNOBS.md
  * Mr. House's activation spends every Treasure it can, up to four
    (`house_treasure_dice`, on): each is one more die. Main phase 2, after
    the casts and the cheaper rollers.
  * The sinks, in order: Luck Bobblehead {1}, The Deck of Many Things {2}
    (only with `deck_max_hand` (2) or fewer cards in hand), Wand of Wonder
    {4}, Treasure Chest {4}, Jan Jansen (`jan_mode`, before Mr. House so its
    Treasures are dice), Mr. House {4}, Barbarian Class's levels, Idol of
    Oblivion; then the Saga engine's own (Clues, Food).
  * Vexing Puzzlebox and Component Pouch are tapped at your end step if no
    payment tapped them: one roll each a turn.
  * Night Shift adds 1 when that crosses a gate (`dice.nudge`).
  * Reckless Endeavor's two d12: the LOWER is the damage, the higher the
    Treasures; it is cast only while your creatures that die to it are no
    more than the pod's bodies that do (`endeavor_gate`).
  * Black Market Connections: draw, then Treasure, then Shapeshifter, each
    while your life stays at `bmc_floor` (20) or more.
  * X spells (Clown Car, Attempted Murder) are cast for every land and rock
    left, never below `x_min` (2), capped at `x_cap` (8).
  * Securitron Squadron pays squad {3} up to `squad_max` (3) times from lands
    and rocks, never a Treasure.

WHAT IS NOT MODELLED (each card's line in tools/ablation.py says the same):
Wyll's Reversal (it needs a spell or ability with a target: never cast);
Berserker's Frenzy's blocks, Chaos Dragon's restriction; Wand of Wonder's
casts; Comet's walker taking damage; Losheel's prevention; Sword of Hours
(equipment); Clown Car's crew; Underdark Rift and Treasure Vault's abilities; Contraband
Livestock's and Generous Gift's token for the pod.
"""
from __future__ import annotations

import dataclasses

from edhmc import dice as D
from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc import pod_theft as TH
from edhmc.engine import ManaUnits, can_pay, crn_randrange, run_game
from edhmc.saga import SagaGame, tok, TREASURE, CLUE, FOOD, ANY

HOUSE = "Mr. House, President and CEO"
ROBOT_AT, TREASURE_AT = 4, 6      # "a 4 or higher" / "6 or higher"

ROBOT = tok("Robot token", 3, 3, types="Artifact/Creature", tags=("robot",))
CLOWN_ROBOT = tok("Clown Robot token", 1, 1, types="Artifact/Creature",
                  tags=("robot",))
SERVO = tok("Servo token", 1, 1, types="Artifact/Creature")
CONSTRUCT = tok("Construct token", 1, 1, types="Artifact/Creature")
ZOMBIE = tok("Zombie Employee token", 2, 2)
SQUIRREL = tok("Squirrel token", 1, 1)
STORM_CROW = tok("Storm Crow", 1, 2, flying=True)
FAERIE_DRAGON = tok("Faerie Dragon token", 1, 1, flying=True)
SHAPESHIFTER = tok("Shapeshifter token", 3, 2)
HUMAN = tok("Human token", 1, 1)
ADELINE = "Adeline, Resplendent Cathar"

# Talismans that hurt on a coloured tap, beside engine.PAIN_ON_COLOURED_TAP's
# Talisman of Conviction (shared). Charged here, in this engine's payment, so
# no other deck moves: shilgengar plays Talisman of Hierarchy uncharged.
TALISMAN_PAIN = {"Talisman of Indulgence": frozenset("BR"),
                 "Talisman of Hierarchy": frozenset("WB")}

X_MIN = {"Clown Car": 2, "Attempted Murder": 2}
CREATURE = OPP.Reach(frozenset({"Creature"}), 1, 99, 0)
# Never cast: "Choose target spell or ability with one or more targets."
HELD = frozenset({"Wyll's Reversal"})
FORCED_DRAWS = {"Deadly Dispute": 2, "Big Score": 2}
CONNECTS = frozenset({"Ancient Copper Dragon", "Ancient Gold Dragon"})
SINK_ARTIFACTS = ("Food", "Clue", "Treasure")     # what a sacrifice takes first


class HouseGame(SagaGame):

    def __init__(self, deck, commander, cfg, seed):
        # Lightning Greaves is on Mr. House when your turn ends (equip {0}).
        cfg.setdefault("shroud_sources", ("Lightning Greaves",))
        super().__init__(deck, commander, cfg, seed)
        # The documented counters, written up front as every engine's
        # literal is: a horizon snapshot copies `g.m` as it stands, so a
        # counter first written after turn 10 would be missing from it.
        for k in ("dice_rolled", "dice_thrown", "dice_ignored",
                  "roll_events", "house_triggers", "robots_made",
                  "house_treasures", "treasures_made", "house_activations",
                  "house_treasure_dice", "tokens_capped"):
            self.m.setdefault(k, 0)
        self.nudges = {}                 # Night Shift, per turn
        self.level = {}                  # id(Barbarian Class) -> level
        self.charge = {}                 # id(Vexing Puzzlebox) -> counters
        self.pouch = {}                  # id(Component Pouch) -> counters
        self.loyalty = {}                # id(Comet) -> loyalty
        self.hexed = None                # Maddening Hex's player
        self.x_for = {}                  # an X spell's X, by name
        self.losheel_turn = -1
        self.died_this_turn = []
        self.delina_copies = []
        self.made_token_this_turn = False
        self.rolled_this_turn = False
        self.comet_turn = -1
        self.main1_turn = -1

    # -- the dice ------------------------------------------------------------

    def house(self):
        return next((p for p in self.board if p.card.name == HOUSE), None)

    def die_gates(self):
        """Results Night Shift would raise a die to: Mr. House's 4 and 6."""
        return ((ROBOT_AT, TREASURE_AT) if self.house() is not None
                else ())

    def roll(self, sides, n=1, source="", keep=None, modifier=0, gates=()):
        return D.roll(self, sides, n, source, keep, modifier, gates)

    def on_dice_rolled(self, results, source):
        """Every "whenever you roll" trigger (§0z325)."""
        self.rolled_this_turn = True
        self.m["roll_events"] += 1
        for _ in range(self.count(HOUSE)):
            for r in results:
                if r >= ROBOT_AT:
                    self.m["house_triggers"] += 1
                    self.m["robots_made"] += len(self.tokens(ROBOT, 1))
                    if r >= TREASURE_AT:
                        self.m["house_treasures"] += len(
                            self.tokens(TREASURE, 1))
        for _ in range(self.count(D.NIGHT_SHIFT)):
            k = sum(1 for r in results if r == 6)    # "a 6": the result
            if k:
                self.m["night_shift_zombies"] += len(self.tokens(ZOMBIE, k))
        k = self.count("Brazen Dwarf")
        if k:
            # "Whenever you roll one or more dice, this creature deals 1
            # damage to each opponent."
            for _ in range(k):
                self.m["dwarf_damage"] += self.burn_each(1)
        for p in self.board:
            name = p.card.name
            if name == "Wyll, Blade of Frontiers":
                self.add_counters(p, 1)
            elif name == "Vexing Puzzlebox":
                # "a number of charge counters ... equal to the result": the
                # kept results' total when several dice are rolled -- an
                # assumption, no ruling covers it.
                self.charge[id(p)] = self.charge.get(id(p), 0) + sum(results)
            elif name == "Barbarian Class" and self.level.get(id(p), 1) >= 2:
                # "target creature you control gets +2/+0 and gains menace
                # until end of turn" -- the best attacker.
                best = self.best_creature()
                self.pump(best, 2, 0)
                self.grant(best, "menace")

    # -- damage and life -----------------------------------------------------

    def burn_each(self, n):
        dealt = OPP.damage_each(self, n)
        self.m["damage"] += dealt
        return dealt

    def burn_one(self, n, target=None):
        dealt = OPP.damage_single(self, n, target)
        self.m["damage"] += dealt
        return dealt

    # -- tokens --------------------------------------------------------------

    def base_pt(self, perm):
        if perm.card.name == ADELINE:
            # "Adeline's power is equal to the number of creatures you
            # control." (candidate, §0z388) Herself included.
            return len(self.creatures()), perm.card.toughness
        return super().base_pt(perm)

    def doublings(self):
        return self.count("Anointed Procession") + self.count(
            "Mondrak, Glory Dominus")

    def tokens(self, card, n=1, tapped=False, hasty=False):
        """The ONE token path. Xorn, then Academy Manufactor, then the
        doublers (616.1, the pilot's order), then `token_cap`."""
        groups = [(card, int(n))]
        if card is TREASURE or card is CLUE or card is FOOD:
            t = n if card is TREASURE else 0
            c = n if card is CLUE else 0
            f = n if card is FOOD else 0
            x = self.count("Xorn")
            if t:
                t += x                     # "those tokens plus an additional"
            if self.has("Academy Manufactor") and (t or c or f):
                # "instead create one of each". With a Treasure, Xorn has
                # already added its one and every kind gets it; with a Clue
                # or Food, Xorn applies after, to the Treasure made.
                k = t + c + f
                t, c, f = k + (0 if card is TREASURE else x), k, k
            groups = [(TREASURE, t), (CLUE, c), (FOOD, f)]
        # THE CAPS ARE GUARDS ON THE SIMULATOR, NOT CLAIMS ABOUT A CARD
        # (trostani's `token_cap`): Delina copying Mondrak doubles the
        # Mondraks every roll, and a Treasure trigger then asks for 2**70.
        # A board of 200 creature tokens, or 200 Treasures, Clues and Food,
        # has won; what is past the cap is counted in `tokens_capped`.
        mult = 2 ** min(self.doublings(), 16)
        cap = self.cfg.get("token_cap", 200)
        made = []
        for c, k in groups:
            k *= mult
            if k <= 0:
                continue
            room = cap - sum(1 for p in self.board if p.is_token
                             and p.card.is_creature == c.is_creature)
            if k > room:
                self.m["tokens_capped"] += k - max(0, room)
                k = max(0, room)
            if c is TREASURE:
                self.m["treasures_made"] += k
            made += super().tokens(c, k, tapped=tapped,
                                   hasty=hasty or self.haste_all())
        return made

    def etb(self, perm):
        out = super().etb(perm)
        card, name = perm.card, perm.card.name
        if perm.is_token:
            self.made_token_this_turn = True
            for _ in range(self.count("Mirkwood Bats")):
                # "Whenever you create or sacrifice a token, each opponent
                # loses 1 life."
                self.m["bats_drain"] += self.burn_each(1)
            if card.is_creature:
                for s in [p for p in self.board
                          if p.card.name == "Securitron Squadron"]:
                    # "Whenever a creature token you control enters, put a
                    # +1/+1 counter on it." -- the squad's copies say it too.
                    self.add_counters(perm, 1)
                    self.m["securitron_counters"] += 1
        if "Artifact" in card.types:
            for _ in range(self.count("Reckless Fireweaver")):
                self.m["fireweaver_damage"] += self.burn_each(1)
            for _ in range(self.count("Ingenious Artillerist")):
                # "Whenever one or more artifacts you control enter, this
                # creature deals that much damage to each opponent": 1 each.
                self.m["artillerist_damage"] += self.burn_each(1)
        if "Artifact" in card.types or card.is_creature:
            for p in [p for p in self.board
                      if p.card.name == "Weftstalker Ardent"]:
                # "Whenever ANOTHER creature or artifact you control enters,
                # this creature deals 1 damage to each opponent."
                if p is not perm:
                    self.m["ardent_damage"] += self.burn_each(1)
        if card.is_creature:
            for _ in range(self.count("Impact Tremors")):
                # "Whenever a creature you control enters, this enchantment
                # deals 1 damage to each opponent."
                self.m["tremors_damage"] += self.burn_each(1)
        if "Artifact" in card.types:
            if card.is_creature and self.has("Losheel, Clockwork Scholar") \
                    and self.losheel_turn != self.turn:
                # "Whenever one or more artifact creatures you control enter,
                # draw a card. This ability triggers only once each turn."
                self.losheel_turn = self.turn
                self.draw(1)
                self.m["losheel_draws"] += 1
        if name == "Barbarian Class":
            self.level[id(perm)] = 1
        elif name == "Comet, Stellar Pup":
            self.loyalty[id(perm)] = EN.PLANESWALKER_LOYALTY[name]
        elif name == "Maddening Hex":
            self.hexed = self.hex_pick(None)
        elif name == "Marionette Apprentice":
            # "Fabricate 1": the Servo, always, not the counter -- a token
            # here is worth more than +1/+1.
            self.tokens(SERVO, 1)
        elif name == "Clown Car":
            # "roll X six-sided dice. For each odd result, create a 1/1 white
            # Clown Robot artifact creature token. For each even result, put a
            # +1/+1 counter on this Vehicle." Crew is blind.
            rs = self.roll(6, self.x_for.get(name, 0), "clown_car")
            self.m["clown_robots"] += len(self.tokens(
                CLOWN_ROBOT, sum(1 for r in rs if r % 2)))
            perm.counters += sum(1 for r in rs if r % 2 == 0)
        return out

    def sacrifice(self, perm):
        was = any(p is perm for p in self.board)
        super().sacrifice(perm)
        if was and perm.is_token:
            # A creature token's leaving was heard as its death.
            self.token_sacrificed(1, left=not perm.card.is_creature)

    def token_sacrificed(self, n, left=True):
        """`n` tokens sacrificed. `left`: noncreature ones (Treasures, Clues,
        Food), which nothing else reports as leaving."""
        for _ in range(self.count("Mirkwood Bats") * n):
            self.m["bats_drain"] += self.burn_each(1)
        if left:
            for _ in range(n):
                self.token_left()
                self.into_graveyard()

    # -- what leaves the battlefield (§0z386) ----------------------------------

    def token_left(self, perm=None):
        """NADIER'S NIGHTBLADE: "Whenever a token you control leaves the
        battlefield, each opponent loses 1 life and you gain 1 life." It
        looks back (603.10a), so it hears a token that leaves with it."""
        for _ in range(OPP.watching(self, "Nadier's Nightblade", perm)):
            self.m["nightblade_drain"] += self.burn_each(1)
            self.gain_life(1)

    def into_graveyard(self, perm=None):
        """MARIONETTE APPRENTICE: "Whenever another creature or artifact you
        control is put into a graveyard from the battlefield, each opponent
        loses 1 life." A token goes there too, before it ceases to exist."""
        for _ in range(OPP.watching(self, "Marionette Apprentice", perm,
                                    another=True)):
            self.m["apprentice_drain"] += self.burn_each(1)

    def on_token_left(self, perm):
        """Exiled or bounced by the pod, or Delina's copy exiled."""
        self.token_left(perm)

    def on_token_died(self, perm):
        """A Treasure, Clue or Food the pod destroyed."""
        self.token_left(perm)
        if "Artifact" in perm.card.types:
            self.into_graveyard(perm)

    def artifact_died(self, card):
        """A nontoken permanent of yours reached the graveyard; a creature
        was heard in `on_creature_death`."""
        if "Artifact" in card.types and not card.is_creature:
            self.into_graveyard()

    def haste_all(self):
        """Barbarian Class level 3: "Creatures you control have haste.\""""
        return any(v >= 3 for k, v in self.level.items()
                   if any(id(p) == k for p in self.board))

    def on_creature_death(self, n=1, perm=None):
        super().on_creature_death(n, perm)
        if perm is None:
            return
        if perm.is_token:
            self.token_left(perm)
        else:
            self.died_this_turn.append(perm.card)
        self.into_graveyard(perm)

    def on_targeted(self, perm):
        """GOLDSPAN DRAGON: "Whenever this creature attacks or becomes the
        target of a spell, create a Treasure token." The pod's spot removal
        (the protocol's `on_targeted`)."""
        if perm.card.name == "Goldspan Dragon":
            self.tokens(TREASURE, 1)
            self.m["goldspan_treasures"] += 1

    # -- mana ----------------------------------------------------------------

    def available_mana(self, sacrificial=True):
        """The Saga engine's pool, plus COMPONENT POUCH ("{T}, Remove a
        component counter: Add two mana of different colors") while it has a
        counter, and GOLDSPAN DRAGON ("Treasures you control have '{T},
        Sacrifice this artifact: Add two mana of any one color'"): a second
        unit on each Treasure's owner."""
        units = super().available_mana(sacrificial)
        extra, owners, weights = [], [], []
        for p in self.board:
            if p.card.name == "Component Pouch" and not p.tapped \
                    and self.pouch.get(id(p), 0) > 0:
                extra += [ANY, ANY]
                owners += [p, p]
                weights += [(4, 0, 0), (4, 0, 0)]
        if self.has("Goldspan Dragon"):
            for u, o, w in zip(list(units), list(units.owners),
                               list(units.weights)):
                if o is not None and "treasure" in o.card.tags:
                    extra.append(u)
                    owners.append(o)
                    weights.append(w)
        if not extra:
            return units
        return ManaUnits(list(units) + extra, units.owners + owners,
                         units.weights + weights, surplus=units.surplus)

    def pay_from(self, cost, units, idx):
        """The Saga engine's payment, then what tapping did: TALISMAN_PAIN,
        a Vexing Puzzlebox roll ("{T}: Add one mana of any color. Roll a
        d20."), a Component Pouch counter spent, Mirkwood Bats on each
        Treasure sacrificed for its mana."""
        lost = self.talisman_pain(cost, idx, units)
        boxes = [p for p in self.board if not p.tapped
                 and p.card.name in ("Vexing Puzzlebox", "Component Pouch")]
        treasures = sum(1 for p in self.board if "treasure" in p.card.tags)
        super().pay_from(cost, units, idx)
        if lost:
            self.lose_life(lost)
            self.m["talisman_life"] += lost
        spent = treasures - sum(1 for p in self.board
                                if "treasure" in p.card.tags)
        if spent > 0:
            self.token_sacrificed(spent)
        for p in boxes:
            if not p.tapped:
                continue
            if p.card.name == "Component Pouch":
                self.pouch[id(p)] = max(0, self.pouch.get(id(p), 0) - 1)
            else:
                self.puzzlebox_roll()

    def talisman_pain(self, cost, idx, units):
        owners = getattr(units, "owners", None) or []
        lost = 0.0
        for i, pip in EN.pip_assignment(cost, idx):
            o = owners[i] if i < len(owners) else None
            hurt = TALISMAN_PAIN.get(getattr(getattr(o, "card", None),
                                             "name", None))
            if hurt is not None and pip in hurt:
                lost += 1.0
        return lost

    def puzzlebox_roll(self):
        self.roll(20, 1, "puzzlebox")
        self.m["puzzlebox_rolls"] += 1

    # -- casting -------------------------------------------------------------

    def cost_of(self, card):
        cost = super().cost_of(card)
        if card.name in X_MIN:
            # `cost` carries X at `x_pips` (the printed card's modelled X,
            # engine.Card); the X cast is every land and rock left.
            cost = dict(cost)
            cost["gen"] = max(0, cost.get("gen", 0) - card.x_pips)
            pool = len(super().available_mana(sacrificial=False))
            x = min(pool - sum(cost.values()), self.cfg.get("x_cap", 8))
            if x < self.cfg.get("x_min", X_MIN[card.name]):
                return {"gen": 99}               # not this turn
            self.x_for[card.name] = x
            cost["gen"] += x
        return cost

    def cast_draws(self, card):
        return super().cast_draws(card) + FORCED_DRAWS.get(card.name, 0)

    def creature_target(self):
        if OPP.pod_threats_on(self) and \
                OPP.answer_target(self, CREATURE) is not None:
            return True
        return any(OPP.pod_bodies(self, o) for o in OPP.living(self))

    def fodder(self):
        """What a sacrifice cost takes: a Food, Clue or Treasure, then the
        smallest creature token, never Mr. House."""
        for kind in SINK_ARTIFACTS:
            p = next((p for p in self.board if p.is_token
                      and p.card.name == kind), None)
            if p is not None:
                return p
        toks = [p for p in self.creatures() if p.is_token]
        return min(toks, key=self.power_of, default=None)

    def has_target(self, card):
        if not super().has_target(card):
            return False
        n = card.name
        if n in HELD:
            return False
        if n == "Berserker's Frenzy":
            return bool(getattr(self, "precombat", False))  # before combat
        if n in ("Contraband Livestock", "Six-Sided Die", "Attempted Murder"):
            return self.creature_target()
        if n == "Dispatch":
            return self.metalcraft() and self.creature_target()
        if n in ("Myrkul's Edict", "Danse Macabre"):
            return any(o.creatures >= 1 for o in OPP.living(self))
        if n == "Deadly Dispute":
            return self.fodder() is not None
        if n == "Big Score":
            return len(self.hand) >= 2
        if n == "Revivify":
            return bool(self.died_this_turn)
        if n == "Reckless Endeavor":
            return self.cfg.get("endeavor_gate", True) is False or (
                len(self.creatures()) <= sum(o.creatures
                                             for o in OPP.living(self)))
        return True

    def metalcraft(self):
        return sum(1 for p in self.board if "Artifact" in p.card.types) >= 3

    def creature_answer(self, name, max_t=99, destroys=False):
        """A spell that removes one creature: a pod creature
        (`answer_pieces`, under `pod_threats`) or else the pod's biggest
        body it can kill. Only for cards the census does not read; a
        census card is answered by `countered` already (§0z131). `destroys`:
        it destroys or deals damage, so not an indestructible one; it
        targets, so a ward is paid or it aims elsewhere (§0z343)."""
        if name in OPP.ANSWERS:
            return False
        if OPP.pod_threats_on(self):
            reach = CREATURE._replace(max_toughness=max_t,
                                      destroys=destroys)
            pick = OPP.answer_target(self, reach)
            if pick is not None:
                self.answered_from = pick[0]
                return OPP.answer_pieces(self, name, reach) > 0
        cands = [(o, b) for o in OPP.living(self)
                 for b in OPP.pod_bodies(self, o) if b.toughness <= max_t
                 and not (destroys and OPP.hardy_body(b))
                 and OPP.ward_cost_ok(self, b.ward)]
        if cands:
            o, b = max(cands, key=lambda ob: ob[1].power)
            if not OPP.pay_ward(self, b):
                return False
            self.answered_from = o
            OPP.kill_pod_bodies(self, o, lambda x: x is b)
            return True
        return False

    def edict(self, o, biggest=False):
        """"Sacrifices a creature of their choice": its smallest (§0z389; it
        was its toughest). `biggest`: "with the greatest power"."""
        if not biggest:
            return OPP.kill_pod_count(self, o, 1, biggest=False)
        b = max(OPP.pod_bodies(self, o), key=lambda b: b.power, default=None)
        return OPP.kill_pod_bodies(self, o, lambda x: x is b)

    def die(self, perm):
        """`perm` dies to damage (Reckless Endeavor)."""
        if perm.card.indestructible or not any(p is perm for p in self.board):
            return
        self.board.remove(perm)
        if perm.card is self.commander:
            self.commander_cast = False
            self.commander_tax += 2
        elif not perm.is_token:
            self.graveyard.append(perm.card)
        self.on_creature_death(1, perm)

    def resolve(self, card):
        n = card.name
        if n == "Contraband Livestock":
            # "Exile target creature, then roll a d20." Its controller gets
            # the Ox, Boar or Goat of the line rolled (§0z347).
            hit = self.creature_answer(n)
            r = self.roll(20, 1, n)[0]
            if hit:
                OPP.pod_tokens_given(self, self.answered_from, n, rolled=r)
        elif n == "Dispatch":
            if self.metalcraft():
                self.creature_answer(n)
        elif n == "Six-Sided Die":
            # 1 base toughness 1; 2 two -1/-1 counters; 3 3 damage and you
            # gain 3; 4 -4/-4; 5 destroy; 6 exile.
            r = self.roll(6, 1, n)[0]
            kill = {2: 2, 3: 3, 4: 4, 5: 99, 6: 99}.get(r)
            if kill is not None:
                self.creature_answer(n, kill, destroys=r in (3, 5))
            if r == 3:
                self.gain_life(3)
        elif n == "Attempted Murder":
            # "Roll X six-sided dice. For each even result, put two -1/-1
            # counters on that creature. For each odd result, create a 1/2
            # blue Bird creature token with flying named Storm Crow."
            rs = self.roll(6, self.x_for.get(n, 0), "attempted_murder")
            ev = sum(1 for r in rs if r % 2 == 0)
            if ev:
                self.creature_answer(n, 2 * ev)
            self.tokens(STORM_CROW, len(rs) - ev)
        elif n == "Myrkul's Edict":
            r = self.roll(20, 1, n, gates=(10, 20))[0]
            foes = OPP.living(self)
            if r < 10 and foes:
                # The one whose choice costs it most.
                self.edict(max(foes, key=lambda o: min(
                    (b.mv for b in OPP.pod_bodies(self, o)), default=-1)))
            else:
                for o in foes:
                    self.edict(o, biggest=r >= 20)
        elif n == "Danse Macabre":
            self.danse(card)
        elif n == "Revivify":
            # "Roll a d20 and add the number of creature cards in your
            # graveyard that were put there from the battlefield this turn.
            # 1-14 | to your hand. 15+ | to the battlefield."
            back = [c for c in self.died_this_turn if c in self.graveyard]
            r = self.roll(20, 1, n, modifier=len(back), gates=(15,))[0]
            for c in back:
                self.take(self.graveyard, c)
                if r >= 15:
                    self.enter_permanent(c)
                else:
                    self.hand.append(c)
            self.died_this_turn = []
        elif n == "Reckless Endeavor":
            a, b = self.roll(12, 2, n)
            dmg, t = min(a, b), max(a, b)
            for p in [p for p in self.creatures()
                      if self.toughness_of(p) <= dmg]:
                self.die(p)
            for o in OPP.living(self):
                OPP.kill_pod_bodies(self, o, lambda x: x.toughness <= dmg,
                                    destroy=True)
            self.tokens(TREASURE, t)
        elif n == "Berserker's Frenzy":
            self.roll(20, 2, n, keep=1)          # "ignore the lower roll"
        elif n == "Deadly Dispute":
            f = self.fodder()
            if f is not None:
                self.sacrifice_token_or_creature(f)
            self.draw(2)
            self.tokens(TREASURE, 1)
        elif n == "Big Score":
            pick = EN.want_order(self, [c for c in self.hand])
            if pick:
                self.take(self.hand, pick[-1])
                self.graveyard.append(pick[-1])
            self.draw(2)
            self.tokens(TREASURE, 2)
        out = super().resolve(card)
        if n == "Securitron Squadron" and out is not None:
            self.squad(card)
        return out

    def sacrifice_token_or_creature(self, p):
        if p.card.is_creature:
            self.sacrifice(p)
        else:
            self.board.remove(p)
            self.token_sacrificed(1)

    def squad(self, card):
        """Squad {3}: "you may pay {3} any number of times. When this
        creature enters, create that many tokens that are copies of it." --
        paid here, from lands and rocks (`squad_max`)."""
        k = 0
        while k < self.cfg.get("squad_max", 3):
            units = super().available_mana(sacrificial=False)
            idx = can_pay({"gen": 3}, units)
            if idx is None:
                break
            self.pay_from({"gen": 3}, units, idx)
            k += 1
        if k:
            self.m["squad_copies"] += len(self.tokens(EN.token_of(card), k))

    def danse(self, card):
        """DANSE MACABRE: "Each player sacrifices a nontoken creature of their
        choice. Roll a d20 and add the toughness of the creature you
        sacrificed this way. 1-14 | Return a creature card put into a
        graveyard this way to the battlefield under your control. 15+ |
        Return up to two." Yours: the smallest nontoken creature, never Mr.
        House. Theirs: each opponent's of least mana value, not a commander
        (it goes to the command zone). Back come the one or two of most mana
        value, whoever's (§0z389; it was always and only yours): an
        opponent's is its size and its flying, as `pod_theft.to_you`'s."""
        mine = [p for p in self.creatures() if not p.is_token
                and p.card is not self.commander]
        sac = min(mine, key=self.power_of, default=None)
        t = 0
        if sac is not None:
            t = self.toughness_of(sac)
            self.sacrifice(sac)
        dead = []
        if sac is not None and sac.card in self.graveyard:
            dead.append((sac.card.mv, None, sac.card))
        for o in OPP.living(self):
            b = min((b for b in OPP.pod_bodies(self, o)
                     if b.card is not None and not b.cmdr),
                    key=lambda b: (b.mv, b.power), default=None)
            if b is not None:
                OPP.kill_pod_bodies(self, o, lambda x: x is b)
                if any(c is b.card for c in o.deck.graveyard):
                    dead.append((b.mv, o, b))
        r = self.roll(20, 1, card.name, modifier=t, gates=(15,))[0]
        dead.sort(key=lambda d: d[0], reverse=True)
        for _mv, o, thing in dead[:2 if r >= 15 else 1]:
            if o is None:
                self.take(self.graveyard, thing)
                self.enter_permanent(thing)
            else:
                self.take_dead(o, thing)
            self.m["danse_returns"] += 1

    def take_dead(self, o, body):
        """`body`'s card, dead in `o`'s graveyard, enters under your control:
        no token, though it leaves as one (it is not yours to keep)."""
        o.deck.graveyard = [c for c in o.deck.graveyard if c is not body.card]
        perm = self.enter_permanent(TH.your_copy(body))
        perm.is_token = True
        self.m["raised_theirs"] += 1

    # -- your turn -------------------------------------------------------------

    def upkeep(self):
        """Turn-start state, then SMOTHERING TITHE ("Whenever an opponent draws
        a card, that player may pay {2}. If the player doesn't, you create a
        Treasure token.", `engine.tithe_treasures`), then the Saga engine's."""
        self.died_this_turn = []
        self.made_token_this_turn = False
        self.rolled_this_turn = False
        n = EN.tithe_treasures(self)
        if n:
            self.m["tithe_treasures"] += len(self.tokens(TREASURE, n))
        super().upkeep()

    def land_step(self, *args, **kw):
        """The Saga engine's land drop, then this deck's first-main-phase
        steps: BLACK MARKET CONNECTIONS ("At the beginning of your first main
        phase") and COMET's loyalty ability, sorcery speed."""
        super().land_step(*args, **kw)
        if self.main1_turn == self.turn:        # a late land drop, §0z301
            return
        self.main1_turn = self.turn
        self.black_market()
        self.comet_step()
        self.treasure_cards()

    def treasure_cards(self):
        """PROFESSIONAL FACE-BREAKER: "Sacrifice a Treasure: Exile the top
        card of your library. You may play that card this turn." The Treasures
        past `facebreaker_keep` (4, Mr. House's dice), before the first main
        phase's casts, a card at a time while mana is left to play it."""
        if not self.has("Professional Face-Breaker"):
            return
        spare = [p for p in self.board if "treasure" in p.card.tags]
        spare = spare[self.cfg.get("facebreaker_keep", 4):]
        left = len(super().available_mana(sacrificial=False)) // 2
        for p in spare[:left]:
            if self.result is not None or not self.library:
                return
            self.board.remove(p)
            self.token_sacrificed(1)
            self.impulse(1)
            self.m["facebreaker_cards"] += 1

    def black_market(self):
        floor = self.cfg.get("bmc_floor", 20)
        for _ in range(self.count("Black Market Connections")):
            if self.your_life - 2 >= floor and self.draws_ok(1):
                self.lose_life(2)
                self.draw(1)
                self.m["bmc_draws"] += 1
            if self.your_life - 1 >= floor:
                self.lose_life(1)
                self.tokens(TREASURE, 1)
                self.m["bmc_treasures"] += 1
            if self.your_life - 3 >= floor:
                self.lose_life(3)
                self.tokens(SHAPESHIFTER, 1)
                self.m["bmc_shapeshifters"] += 1

    def comet_step(self):
        """COMET, STELLAR PUP: "0: Roll a six-sided die. 1 or 2 -- [+2], then
        create two 1/1 green Squirrel creature tokens. They gain haste until
        end of turn. 3 -- [-1], then return a card with mana value 2 or less
        from your graveyard to your hand. 4 or 5 -- Comet deals damage equal
        to the number of loyalty counters on him to a creature or player,
        then [-2]. 6 -- [+1], and you may activate Comet's loyalty ability two
        more times this turn." The damage goes to a player (`damage_single`).
        The pod never attacks him: a CEILING."""
        self.comet_turn = self.turn
        for p in [p for p in self.board if p.card.name == "Comet, Stellar Pup"]:
            left = 1
            while left > 0 and p in self.board and self.result is None:
                left -= 1
                r = self.roll(6, 1, "comet", gates=(3, 4, 6))[0]
                loy = self.loyalty[id(p)]
                if r <= 2:
                    loy += 2
                    self.tokens(SQUIRREL, 2, hasty=True)
                elif r == 3:
                    loy -= 1
                    c = self.best_card([c for c in self.graveyard
                                        if not c.is_land and c.mv <= 2])
                    if c is not None:
                        self.take(self.graveyard, c)
                        self.hand.append(c)
                elif r <= 5:
                    self.m["comet_damage"] += self.burn_one(loy)
                    loy -= 2
                else:
                    loy += 1
                    left += 2
                self.loyalty[id(p)] = loy
                self.m["comet_activations"] += 1
                if loy <= 0:
                    self.board.remove(p)
                    self.graveyard.append(p.card)
                    break

    def attackers(self):
        out = super().attackers()
        if self.has("Lightning Greaves"):
            # "Equipped creature has haste", equip {0}: your biggest new one.
            new = max((p for p in self.creatures() if p.sick and not p.tapped
                       and p not in out and self.power_of(p) > 0
                       and "defender" not in p.card.tags),
                      key=self.power_of, default=None)
            if new is not None:
                out.append(new)
                self.m["greaves_haste"] += 1
        if self.haste_all():
            out += [p for p in self.creatures() if p.sick and not p.tapped
                    and p not in out and self.power_of(p) > 0
                    and "defender" not in p.card.tags]
        return out

    def begin_combat(self):
        """"At the beginning of combat on your turn": CELEBR-8000 ("roll two
        six-sided dice. For each result of 1, this creature gets +1/+1 until
        end of turn. For each other result, it gains the indicated ability":
        2 menace, 3 vigilance, 4 lifelink, 5 flying, 6 indestructible;
        doubles, double strike) and CHAOS
        DRAGON ("each player rolls a d20": your roll; the restriction blind)."""
        for p in [p for p in self.board if p.card.name == "Celebr-8000"]:
            rs = self.roll(6, 2, "celebr")
            for r in rs:
                if r == 1:
                    self.pump(p, 1, 1)
                elif r == 2:
                    self.grant(p, "menace")
                elif r == 3:
                    self.vigilance_eot.add(id(p))
                elif r == 4:
                    self.lifelink_eot.add(id(p))
                elif r == 5:
                    self.flying_eot.add(id(p))
                elif r == 6:
                    self.indestructible_eot.add(id(p))
            if len(rs) == 2 and rs[0] == rs[1]:
                self.grant(p, "double strike")
        for p in [p for p in self.board if p.card.name == "Chaos Dragon"]:
            self.roll(20, 1, "chaos_dragon")

    def attack_triggers(self, attackers):
        """"Whenever this creature attacks". Returns the tokens that enter
        attacking (Delina's copies)."""
        extra = []
        foes = len(OPP.living(self))
        for _ in range(self.count(ADELINE) if attackers else 0):
            # ADELINE (candidate, §0z388): "Whenever you attack, for each
            # opponent, create a 1/1 white Human creature token that's tapped
            # and attacking that player" -- she need not attack. Which player
            # each hits is the combat split's, not one each: rendmaw's
            # myriad caveat (a slight ceiling).
            made = self.tokens(HUMAN, foes, tapped=True)
            self.m["adeline_humans"] += len(made)
            extra += made
        for p in list(attackers):
            name = p.card.name
            if name == "Hoarding Ogre":
                r = self.roll(20, 1, "ogre", gates=(10, 20))[0]
                self.m["ogre_treasures"] += len(self.tokens(
                    TREASURE, 1 + (r >= 10) + (r >= 20)))
            elif name == "Lightfoot Rogue":
                # "1-9 | deathtouch. 10-19 | +1/+0 and deathtouch. 20 |
                # +3/+0, first strike and deathtouch."
                r = self.roll(20, 1, "rogue", gates=(10, 20))[0]
                self.pump(p, 3 if r >= 20 else int(r >= 10), 0)
                self.grant(p, "deathtouch",
                           *(("first strike",) if r >= 20 else ()))
            elif name == "Chaos Channeler":
                r = self.roll(20, 1, "channeler", gates=(10, 20))[0]
                self.impulse(1 + (r >= 10) + (r >= 20))
            elif name == "Iron Mastiff":
                # "roll a d20 for each player being attacked and ignore all
                # but the highest roll. 1-9 | damage equal to its power to
                # you. 10-19 | to defending player. 20 | to each opponent."
                r = self.roll(20, max(1, foes), "mastiff", keep=1,
                              gates=(10, 20))[0]
                pw = self.power_of(p)
                if r < 10:
                    self.your_life -= EN.damage_you(self, pw)
                elif r < 20:
                    self.burn_one(pw)
                else:
                    self.burn_each(pw)
            elif name == "Goldspan Dragon":
                self.tokens(TREASURE, 1)
                self.m["goldspan_treasures"] += 1
            elif name == "Delina, Wild Mage":
                extra += self.delina(attackers + extra)
        return extra

    def delina(self, attackers):
        """DELINA, WILD MAGE: "choose target creature you control, then roll a
        d20. 1-14 | Create a tapped and attacking token that's a copy of that
        creature, except it's not legendary and it has 'At end of combat,
        exile this token.' 15-20 | Create one of those tokens. You may roll
        again." YOUR CREATURE OF MOST POWER, attacking or not (§0z389: a
        Dragon just cast was never copied), one that pays for connecting
        first; at most `delina_rolls` (5) rolls."""
        target = max([*self.creatures(), *(p for p in attackers
                                           if p.is_token)],
                     key=lambda p: (p.card.name in CONNECTS,
                                    self.power_of(p)), default=None)
        if target is None:
            return []
        copy = dataclasses.replace(target.card,
                                   tags=target.card.tags - {"legendary"})
        out = []
        for _ in range(self.cfg.get("delina_rolls", 5)):
            r = self.roll(20, 1, "delina", gates=(15,))[0]
            made = self.tokens(copy, 1, tapped=True)
            out += made
            self.delina_copies += made
            if r < 15:
                break
        self.m["delina_copies"] += len(out)
        return out

    def impulse(self, k):
        """"Exile the top N cards of your library. You may play them this
        turn." -- the Saga engine's playable zone (Heaven Sent's)."""
        for _ in range(k):
            if not self.library:
                break
            c = self.library.pop()
            self.playable.append(c)
            self.playable_until[id(c)] = self.turn
            self.playable_src[id(c)] = "impulse"
            self.m["channeler_exiled"] += 1

    # ---- combat (BaseGame.combat, §0z328 Stage 2.1) --------------------
    # The Saga engine's combat (§0z186, §0z198) with this deck's triggers;
    # its Saga commanders' steps are left out, inert here.
    def combat_begins(self):
        self.begin_combat()
        return self.result is not None

    def declare_attackers(self, attackers):
        for p in attackers:
            if OPP.taps_to_attack(self, p):
                p.tapped = True
        attackers = attackers + self.attack_triggers(attackers)
        attackers = [p for p in attackers if p in self.board]
        if self.result is not None:
            return None
        return attackers

    def end_of_combat(self, attackers, dmg):
        self.record_combat(dmg)
        OPP.combat_lifelink(self, attackers)
        self.damage_triggers(self.hits_now)
        for p in self.delina_copies:                  # "At end of combat"
            if p in self.board:
                self.board.remove(p)
                self.on_token_left(p)
        self.delina_copies = []
        self.stamp_combat_lethal()

    def damage_triggers(self, hits):
        """"Whenever this creature deals combat damage to a player"."""
        for p in hits:
            if self.result is not None:
                return
            name = p.card.name
            if name == "Ancient Copper Dragon":
                r = self.roll(20, 1, "copper")[0]
                self.m["copper_treasures"] += len(self.tokens(TREASURE, r))
            elif name == "Ancient Gold Dragon":
                r = self.roll(20, 1, "gold")[0]
                self.m["gold_dragons"] += len(self.tokens(FAERIE_DRAGON, r))
        if hits:
            # "Whenever one or more creatures you control deal combat damage
            # to a player, create a Treasure token": once a player (§0z389).
            hit = sum(1 for _o, _n, through in self.combat_losses if through)
            for _ in range(self.count("Professional Face-Breaker") * hit):
                self.tokens(TREASURE, 1)
                self.m["facebreaker_treasures"] += 1

    # -- main phase 2 and the end step -----------------------------------------

    def sinks(self):
        if self.result is None:
            self.dice_sinks()
        if self.result is None and self.comet_turn != self.turn:
            self.comet_step()                   # cast this turn
        if self.result is None:
            # The Saga engine cracks Clues and eats Food off the board; a
            # spent Treasure is counted where it is paid (`pay_from`).
            before = [p for p in self.board if p.card in (CLUE, FOOD)]
            super().sinks()
            self.token_sacrificed(sum(1 for p in before
                                      if not any(q is p for q in self.board)))

    def tapped_ability(self, p, cost):
        """Tap `p` for an ability that costs `cost` plus {T}."""
        if p.tapped or self.result is not None:
            return False
        p.tapped = True
        if cost and not self.pay(cost):
            p.tapped = False
            return False
        return True

    def dice_sinks(self):
        for p in [p for p in self.board if p.card.name == "Luck Bobblehead"]:
            if self.tapped_ability(p, {"gen": 1}):
                # "Roll X six-sided dice, where X is the number of Bobbleheads
                # you control. Create a tapped Treasure token for each even
                # result."
                x = sum(1 for q in self.board if "Bobblehead" in q.card.name)
                rs = self.roll(6, x, "bobblehead")
                self.tokens(TREASURE, sum(1 for r in rs if r % 2 == 0),
                            tapped=True)
        for p in [p for p in self.board
                  if p.card.name == "The Deck of Many Things"]:
            if len(self.hand) <= self.cfg.get("deck_max_hand", 2) \
                    and self.tapped_ability(p, {"gen": 2}):
                self.deck_of_many(p)
        for p in [p for p in self.board if p.card.name == "Wand of Wonder"]:
            if self.tapped_ability(p, {"gen": 4}):
                self.roll(20, 1, "wand")          # its casts: blind
                self.m["wand_rolls"] += 1
        for p in [p for p in self.board if p.card.name == "Treasure Chest"]:
            if self.result is None and self.pay({"gen": 4}):
                self.board.remove(p)
                self.graveyard.append(p.card)
                self.artifact_died(p.card)
                self.treasure_chest()
        for p in [p for p in self.board
                  if p.card.name == "Vexing Puzzlebox"]:
            if self.charge.get(id(p), 0) >= 100 and not p.tapped:
                p.tapped = True
                self.charge[id(p)] -= 100
                self.tutor_artifact()
        self.jan_jansen()                  # its Treasures are dice, §0z327
        self.house_activation()
        self.class_levels()
        for p in [p for p in self.board if p.card.name == "Idol of Oblivion"]:
            if self.made_token_this_turn and not p.tapped and self.draws_ok(1):
                p.tapped = True
                self.draw(1)
                self.m["idol_draws"] += 1

    def deck_of_many(self, p):
        """"Roll a d20 and subtract the number of cards in your hand. If the
        result is 0 or less, discard your hand. 1-9 | Return a card at random
        from your graveyard to your hand. 10-19 | Draw two cards. 20 | Put a
        creature card from any graveyard onto the battlefield under your
        control." (Its loss clause is the pod's creature: blind.)"""
        r = self.roll(20, 1, "deck_of_many", modifier=-len(self.hand),
                      gates=(1, 10, 20))[0]
        self.m["deck_activations"] += 1
        if r <= 0:
            while self.hand:
                self.graveyard.append(self.hand.pop())
        elif r < 10:
            if self.graveyard:
                i = crn_randrange(self, "deck_of_many_card",
                                  len(self.graveyard))
                self.hand.append(self.graveyard.pop(i))
        elif r < 20:
            if self.draws_ok(2):
                self.draw(2)
        else:
            c = self.best_card([c for c in self.graveyard if c.is_creature])
            if c is not None:
                self.take(self.graveyard, c)
                self.enter_permanent(c)

    def treasure_chest(self):
        """"{4}, Sacrifice this artifact: Roll a d20. 1 | You lose 3 life.
        2-9 | Create five Treasure tokens. 10-19 | You gain 3 life and draw
        three cards. 20 | Search your library for a card. If it's an artifact
        card, you may put it onto the battlefield. Otherwise, put that card
        into your hand. Then shuffle.\""""
        r = self.roll(20, 1, "chest", gates=(2, 10, 20))[0]
        self.m["chest_opened"] += 1
        if r <= 1:
            self.lose_life(3)
        elif r < 10:
            self.tokens(TREASURE, 5)
        elif r < 20:
            self.gain_life(3)
            self.draw(3)
        else:
            c = EN.fetch_pick(self, "chest", list(self.library),
                              lambda p: EN.want_best(self, p))
            if c is not None:
                self.take(self.library, c)
                if "Artifact" in c.types and not c.is_land:
                    self.enter_permanent(c)
                else:
                    self.hand.append(c)
            EN.crn_shuffle(self, "chest", self.library)

    def tutor_artifact(self):
        """Vexing Puzzlebox's 100 counters: "Search your library for an
        artifact card, put that card onto the battlefield, then shuffle.\""""
        c = EN.fetch_pick(self, "puzzlebox", [
            c for c in self.library if "Artifact" in c.types],
            lambda p: EN.want_best(self, p))
        if c is not None:
            self.take(self.library, c)
            self.enter_permanent(c)
            self.m["puzzlebox_tutors"] += 1
        EN.crn_shuffle(self, "puzzlebox", self.library)

    def house_activation(self):
        """MR. HOUSE: "{4}, {T}: Roll a six-sided die plus an additional
        six-sided die for each mana from Treasures spent to activate this
        ability." Every Treasure the pilot can spend, up to four
        (`house_treasure_dice`); the rest from lands and rocks."""
        h = self.house()
        if h is None or h.tapped or self.result is not None \
                or (h.sick and not self.haste_all()
                    and not self.has("Lightning Greaves")):   # equip {0}
            return
        units = self.available_mana(sacrificial=True)
        tre = [i for i, o in enumerate(units.owners)
               if o is not None and "treasure" in o.card.tags]
        other = [i for i in range(len(units)) if i not in set(tre)]
        want = min(len(tre), 4) if self.cfg.get("house_treasure_dice",
                                                 True) else 0
        pay = None
        for k in range(want, -1, -1):
            if k == 4:
                pay = tre[:4]
                break
            sub = ManaUnits([units[i] for i in other],
                            [units.owners[i] for i in other],
                            [units.weights[i] for i in other],
                            surplus=units.surplus)
            idx = can_pay({"gen": 4 - k}, sub)
            if idx is not None:
                pay = [other[i] for i in idx] + tre[:k]
                break
        if pay is None:
            return
        k = sum(1 for i in pay if i in set(tre))
        h.tapped = True
        self.pay_from({"gen": 4}, units, pay)
        self.m["house_activations"] += 1
        self.m["house_treasure_dice"] += k
        self.roll(6, 1 + k, "house")

    def jan_jansen(self):
        """JAN JANSEN, CHAOS CRAFTER: "{T}, Sacrifice an artifact creature:
        Create two Treasure tokens. {T}, Sacrifice a noncreature artifact:
        Create two 1/1 colorless Construct artifact creature tokens." One
        {T}, so one of the two a turn, in main phase 2 BEFORE Mr. House's
        activation, so its Treasures are dice the same turn (§0z327).

        THE PILOT'S TRADE, a knob (`jan_mode`): "treasures" (the default)
        sacrifices the smallest artifact creature TOKEN for two Treasures,
        and falls back to a Food or Clue for two Constructs; "constructs"
        prefers the Constructs and falls back to the Treasures; "off" never
        activates. `jan_robots` (on) lets the Treasures cost a Robot of 3
        power or more; off, only a token of power 1 or less is sacrificed
        (a Construct, a Clown Robot). A Treasure is never sacrificed for
        Constructs: it is a die for Mr. House. Xorn, Academy Manufactor and
        the doublers all see the Treasures, through `tokens`."""
        mode = self.cfg.get("jan_mode", "treasures")
        if mode == "off":
            return
        for p in [p for p in self.board
                  if p.card.name == "Jan Jansen, Chaos Crafter"]:
            if p.tapped or self.result is not None:
                continue
            big = self.cfg.get("jan_robots", True)
            creatures = [q for q in self.board if q.is_token
                         and q.card.is_creature
                         and "Artifact" in q.card.types
                         and (big or self.power_of(q) <= 1)]
            junk = [q for q in self.board if q.is_token
                    and q.card in (FOOD, CLUE)]
            order = (("t", "c") if mode == "treasures" else ("c", "t"))
            for kind in order:
                if kind == "t" and creatures:
                    p.tapped = True
                    self.sacrifice(min(creatures, key=lambda q: (
                        self.power_of(q), self.toughness_of(q))))
                    self.m["jan_treasures"] += len(self.tokens(TREASURE, 2))
                    break
                if kind == "c" and junk:
                    p.tapped = True
                    self.board.remove(junk[0])
                    self.token_sacrificed(1)
                    self.m["jan_constructs"] += len(self.tokens(CONSTRUCT, 2))
                    break

    def class_levels(self):
        """Barbarian Class: "{1}{R}: Level 2", "{2}{R}: Level 3", sorcery
        speed, from what is left."""
        for p in [p for p in self.board if p.card.name == "Barbarian Class"]:
            lv = self.level.get(id(p), 1)
            if lv == 1 and self.pay({"gen": 1, "R": 1}):
                lv = 2
            if lv == 2 and self.pay({"gen": 2, "R": 1}):
                lv = 3
            self.level[id(p)] = lv

    def end_step(self):
        """VEXING PUZZLEBOX and COMPONENT POUCH, tapped for their rolls if no
        payment tapped them this turn ("{T}: Roll a d20. 1-9 | Put a
        component counter on this artifact. 10-20 | Put two")."""
        for p in list(self.board):
            if p.tapped or self.result is not None:
                continue
            if p.card.name == "Vexing Puzzlebox":
                p.tapped = True
                self.puzzlebox_roll()
            elif p.card.name == "Component Pouch":
                p.tapped = True
                r = self.roll(20, 1, "pouch", gates=(10,))[0]
                self.pouch[id(p)] = self.pouch.get(id(p), 0) + (
                    2 if r >= 10 else 1)
        super().end_step()

    # -- the pod's turns ---------------------------------------------------------

    def hex_pick(self, avoid):
        foes = [o for o in OPP.living(self) if o is not avoid]
        if not foes:
            return None
        return foes[crn_randrange(self, "maddening_hex", len(foes))]

    def on_pod_cast(self, o, what, piece=None):
        """MADDENING HEX: "Whenever enchanted player casts a noncreature
        spell, roll a d6. This Aura deals damage to that player equal to the
        result. Then attach this Aura to another one of your opponents chosen
        at random." Enchants an opponent at random as it enters."""
        super().on_pod_cast(o, what, piece)
        if not self.has("Maddening Hex") or o is not self.hexed:
            return
        if what == "body" or not o.alive:
            return
        r = self.roll(6, 1, "hex")[0]
        self.m["hex_damage"] += self.burn_one(r, target=o)
        self.hexed = self.hex_pick(o)


def take_turn(g):
    """The module's entry point: the turn is `engine.BaseGame.take_turn`,
    through the Saga engine's phase hooks (§0z328)."""
    g.take_turn()


def simulate(deck, commander, cfg, seed):
    return run_game(lambda: HouseGame(deck, commander, cfg, seed),   # §0z328
                    take_turn, cfg)
