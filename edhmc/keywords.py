"""KEYWORDS OF YOUR CARDS, ONE RULE EACH, FOR EVERY ENGINE (§0z393).

    python -m tools.keyword_census "Clown Car"     what a card's text gives it

A card's keywords are DATA (`decks/_keywords.py`, generated from its text) and
what a keyword does is here, once. An engine writes nothing for a new card with
one: the turn (`engine.BaseGame`), the battlefield (`engine.Board`), the cast
(`opponents.countered`, `engine.castable_modes`) and combat ask this module.

    WHEN                                   WHO ASKS
    start(g)          the game begins      engine.run_game
    begin / upkeep    502, 503             BaseGame.play_your_turn
    modes / chose     601.2b-f             engine.choose_mode(_cost)
    on_cast           601.2i               opponents.countered
    entered / left    603.6, as it moves   engine.Board, then `settle`
    precombat         crew, unearth ...    before 507
    choose, attacked  508                  BaseGame.combat
    swap              ninjutsu, 509        before 510
    hits              what connected       after 510
    sinks             leftover mana        after main phase 2
    end_step          513                  before the engine's end step
    cleanup           514.2                BaseGame.play_your_turn

A TRIGGER WAITS FOR `settle`: a permanent that enters or leaves is noted by the
Board and read at the next pause (a cast, a mana count, a phase's end), never
inside the engine's own loop. "Enters with" counters are put on at once.

`g.kw` is None in a game whose deck prints none of these, and then every hook
is one test: such a deck plays the game it always played.

NOT DONE TWICE (§0u): a keyword an engine already plays for a card is in
`BY_ENGINE`, and `tests/test_keywords.py` holds that each entry is real.

THE PILOT'S CHOICES, each a knob or said at its rule: an optional extra cost
is paid when the mana is there (kicker, squad, offspring, replicate); a
cheaper, worse way of casting is used only when the full one cannot be paid
(evoke, dash, blitz, warp, morph, prototype); creatures help cast (convoke)
only when the mana alone does not reach; graveyard keywords and counters
(embalm, scavenge, monstrosity, level up) take the mana main phase 2 leaves.
"""
from collections import deque
from functools import partial

from edhmc import effects as FX
from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc.decks._keywords import BACKS, KEYWORDS

# Every keyword played here, and what is left out of it.
PLAYED = {
    # as it enters
    "modular": "+1/+1 counters; to an artifact creature when it dies",
    "graft": "enters with the counters; it never moves one",
    "riot": "haste before combat, else a counter",
    "unleash": "always unleashed: a counter, and it can't block",
    "bloodthirst": "", "sunburst": "as many colours as the deck has",
    "ravenous": "", "tribute": "always paid by the opponent",
    "devour": "your small tokens", "vanishing": "", "fading": "",
    "echo": "paid when the mana is there, else sacrificed",
    "kicked counters": "enters with N more when kicked",
    "kicked": "the screen: a clause that asks if it was",
    "unblockable": "the screen: an engine names its own",
    "impending": "", "prototype": "",
    # when it enters
    "fabricate": "Servos", "exploit": "a token, or a creature worth less",
    "living weapon": "", "for mirrodin!": "", "job select": "",
    "backup": "the counters; not the abilities it lends",
    "evolve": "", "offspring": "", "squad": "",
    # how it is cast
    "kicker": "", "multikicker": "", "evoke": "", "dash": "", "blitz": "",
    "warp": "", "morph": "", "megamorph": "", "disguise": "its ward aside",
    "spectacle": "", "surge": "", "freerunning": "", "web-slinging": "",
    "emerge": "", "convoke": "", "improvise": "", "delve": "",
    "affinity": "", "undaunted": "", "bargain": "", "casualty": "",
    "conspire": "", "replicate": "", "buyback": "", "storm": "",
    "cascade": "", "demonstrate": "the opponent's copy aside",
    "rebound": "", "split second": "", "flash": "`flash_hold`",
    "foretell": "", "plot": "", "suspend": "", "madness": "",
    # attacking and blocking
    "exalted": "", "prowess": "", "battle cry": "", "melee": "",
    "myriad": "", "mentor": "", "training": "", "dethrone": "",
    "enlist": "", "mobilize": "", "annihilator": "", "afflict": "",
    "renown": "", "toxic": "", "poisonous": "", "infect": "",
    "wither": "lethal damage as any other", "bushido": "toughness only",
    "flanking": "as a point of toughness", "decayed": "",
    "absorb": "in combat, as toughness",
    "living metal": "", "gravestorm": "your permanents",
    "bestow": "its evasion and lifelink with it; no other ability",
    "miracle": "in your draw step",
    "firebending": "the engine's `combat_mana`", "ninjutsu": "",
    "commander ninjutsu": "from the hand only", "sneak": "",
    "fear": "", "intimidate": "", "shadow": "", "horsemanship": "",
    "skulk": "", "forestwalk": "", "islandwalk": "", "swampwalk": "",
    "mountainwalk": "", "plainswalk": "",
    "crew": "", "saddle": "", "station": "", "station flies": "",
    # leaving, and after
    "persist": "", "undying": "", "afterlife": "", "soulshift": "",
    "regenerate": "", "extort": "paid from the mana the turn leaves",
    "unearth": "", "encore": "", "embalm": "", "eternalize": "",
    "escape": "", "flashback": "", "harmonize": "no creature tapped",
    "mayhem": "", "retrace": "", "jump-start": "", "scavenge": "",
    "renew": "+1/+1 counters only",
    # the mana the turn leaves
    "monstrosity": "", "adapt": "", "outlast": "", "level up": "",
    "levels": "", "reinforce": "", "transmute": "",
    "cumulative upkeep": "paid twice at most",
    "start your engines!": "", "ascend": "",
    # the rarer ones
    "awaken": "the land is a body beside itself", "prowl": "",
    "amplify": "", "champion": "", "bloodrush": "",
    "cipher": "on your best attacker", "dredge": "the draw step's card only",
    "mutate": "always under a bigger body: size, evasion and its trigger",
    "umbra armor": "where the Aura's host is known (`wears`)",
}

# {engine: {card, or "*" for every card: the keywords the ENGINE plays}}.
BY_ENGINE = {
    "karlov": {"*": ("extort",), "Starscape Cleric": ("offspring",)},
    "lorehold": {"*": ("flashback", "rebound", "cascade", "miracle"),
                 "Monastery Mentor": ("prowess",),
                 "Prisoner's Dilemma": ("flashback",)},
    "tivit": {"Marionette Master": ("fabricate",),
              "Ephemerate": ("rebound",),
              "Muddle the Mixture": ("transmute",)},
    "shilgengar": {"Angel of Invention": ("fabricate",),
                   "Twilight Shepherd": ("persist",),
                   "Priest of Fell Rites": ("unearth",)},
    "house": {"Marionette Apprentice": ("fabricate",),
              "Securitron Squadron": ("squad",)},
    "azusa": {"Chord of Calling": ("convoke",),
              "Springheart Nantuko": ("bestow",),
              "Kozilek, Butcher of Truth": ("annihilator",),
              "Ulamog, the Infinite Gyre": ("annihilator",)},
    "rendmaw": {"Overlord of the Hauntwoods": ("impending",),
                "Woe Strider": ("escape",),
                "Tendershoot Dryad": ("ascend",)},
    "trostani": {"Chord of Calling": ("convoke",),
                 "Karmic Guide": ("echo",),
                 "Timeless Witness": ("eternalize",),
                 "Angel of Sanctions": ("embalm",),
                 "Soul of Eternity": ("encore",)},
}

# Tokens that print one, by the name their engine gives them.
TOKENS = {"Dragon token (Roku)": {"firebending": 4}}

HEAR = []            # f(g, event, perm): who else wants to know (the screen)
CHEAPER = []         # f(g, card) -> generic mana less, likewise

WALKS = {"forestwalk": 16, "islandwalk": 2, "swampwalk": 4,
         "mountainwalk": 8, "plainswalk": 1}       # `pod_colours.LETTERS`
COLOURS = "WUBRG"
FACE_DOWN = "Face-down creature"
COPIES = 20                                         # of one spell, at most


def learn(specs, backs=()) -> None:
    """More cards' keywords, for this process: the screen's candidate."""
    KEYWORDS.update(specs)
    BACKS.update(backs)


def of(eng, name):
    """What this module plays of `name` in that engine: a dict, or None."""
    s = KEYWORDS.get(name) or TOKENS.get(name)
    if s is None:
        return None
    by = BY_ENGINE.get(eng, {})
    drop = by.get(name, by.get("*", ())) if name in by else by.get("*", ())
    s = {k: v for k, v in s.items() if k not in drop}
    return s or None


class State:
    """One game's keyword state, `g.kw`."""

    def __init__(self, g, specs):
        self.g, self.specs = g, specs
        self.queue = deque()
        self.busy = False                # settling, or a payment is open
        self.casting = None              # (card, tag): on the stack
        self.mode = {}                   # id(card): the way it would be cast
        self.pump = {}                   # id(perm): [power, toughness], EOT
        self.size = {}                   # id(perm): the same, for good
        self.grants = set()              # (id(perm), keyword), EOT
        self.tags = {}                   # id(perm): how it was cast
        self.main = 0                    # which main phase, 0 outside
        self.attackers, self.cmd_hit = set(), False
        self.lives, self.lost = {}, set()
        self.died = 0
        self.ends, self.eoc = [], []     # [(perm, "exile"/"sac"/"hand"/"warp")]
        self.crewed, self.saddled = [], set()
        self.time, self.age, self.level, self.charge = {}, {}, {}, {}
        self.echo, self.once, self.no_block = set(), set(), set()
        self.gone_for_good = set()       # exiled if it leaves (unearth)
        self.blitzed, self.connect = set(), (0, set())
        self.ready = {}                  # id(card in hand): (tag, turn it was)
        self.suspended, self.rebound, self.warped = [], [], []
        self.discarded = set()
        self.extort_due = 0
        self.speed, self.speed_up, self.blessed = 0, False, False
        self.colours = {}
        self.flags = {k for s in specs.values() for k in s}
        self.lasting = set()             # (id(perm), keyword), for good
        self.ring, self.bearer, self.room = 0, None, 0     # `edhmc.actions`
        self.initiative, self.cellar = False, 0            # likewise
        self.worn_by = {}                # id(perm): the creature it bestows
        self.hosts = {}                  # id(aura): what it is attached to
        self.struck = set()              # creature types that connected
        self.cipher = []                 # [(card, the creature it is on)]
        self.champions = {}              # id(perm): the card it exiled
        self.merged = {}                 # id(perm): cards mutated into it
        self.held = 0                    # the hand as the draw step began
        self.asleep = set()              # exerted: it doesn't untap
        self.came = self.gone = 0        # nonland permanents, this turn

    # -- what the Board tells --------------------------------------------------
    def entered(self, perm):
        self.came += not perm.card.is_land
        s = self.specs.get(perm.card.name)
        tag = None
        cast = self.casting is not None and self.casting[0] is perm.card
        if cast:
            tag, self.casting = self.casting[1], None
        if s is not None:
            as_enters(self, perm, s, tag, cast)
        if s is not None or "evolve" in self.flags or "graft" in self.flags:
            self.queue.append(("in", perm, tag))

    def left(self, perm):
        self.gone += 1
        self.queue.append(("out", perm, None))


def start(g) -> None:
    """The game begins: does this deck print a keyword played here?"""
    eng = FX.engine_of(g)
    names = {c.name for zone in (g.library, g.hand) for c in zone}
    if g.commander is not None:
        names.add(g.commander.name)
    names |= {BACKS[n] for n in names if n in BACKS}
    specs = {n: s for n in names for s in (of(eng, n),) if s}
    if not specs:
        g.kw = None
        return
    specs.update({n: s for n in TOKENS for s in (of(eng, n),) if s})
    wake(g, specs)


def wake(g, specs=None) -> None:
    """The game has a keyword state from here on: its deck prints a keyword,
    or an action (`edhmc.actions`) leaves something this module plays."""
    if g.kw is not None:
        return
    g.kw = st = State(g, specs or {})
    g.board.watch = st
    for c in list(g.library) + list(g.hand):
        for k in c.cost:
            if k in COLOURS:
                st.colours[k] = True
    st.lives = {id(o): o.life for o in g.opponents}
    # Only a game that can need it reads its powers through this module.
    cls = type(g)
    g.power_of = partial(_read, cls.power_of, st, 0, g)
    g.toughness_of = partial(_read, cls.toughness_of, st, 1, g)


def _read(base, st, k, g, perm):
    r = base(g, perm)
    if st.pump:
        e = st.pump.get(id(perm))
        if e is not None:
            r += e[k]
    if st.size:
        e = st.size.get(id(perm))
        if e is not None:
            r += e[k]
    return r


# --------------------------------------------------------------------------
# Small things
# --------------------------------------------------------------------------
def spec(g, perm) -> dict:
    return g.kw.specs.get(perm.card.name) or {}


def own(g, k) -> list:
    """[(permanent, its value of keyword k)] on your battlefield."""
    specs = g.kw.specs
    return [(p, s[k]) for p in g.board for s in (specs.get(p.card.name),)
            if s is not None and k in s]


def on_board(g, perm) -> bool:
    return any(p is perm for p in g.board)


def is_c(g, perm) -> bool:
    return OPP.is_creature_now(g, perm)


def creatures(g) -> list:
    return [p for p in g.board if is_c(g, p)]


def best(g, pool=None):
    pool = creatures(g) if pool is None else pool
    return max(pool, key=lambda p: (g.power_of(p) + 2 * OPP.flying_of(g, p)
                                    - 3 * bool(p.sick), g.power_of(p)),
               default=None)


def pump(g, perm, p, t) -> None:
    e = g.kw.pump.setdefault(id(perm), [0, 0])
    e[0] += p
    e[1] += t


def grow(g, perm, p, t) -> None:
    """+p/+t for as long as it is on the battlefield."""
    was = g.kw.size.get(id(perm), (0, 0))
    g.kw.size[id(perm)] = (was[0] + p, was[1] + t)


def face_down(card):
    """`card` as a 2/2 with no name, turned up by `_board_sinks`."""
    return EN.turned(EN.Card(
        name=FACE_DOWN, types=frozenset({"Creature"}), power=2, toughness=2,
        cost={}, priority=card.priority), card)


def counters(g, perm, n) -> None:
    if n:
        perm.counters += EN.plus_counters(g, n)


def tell(g, event, perm) -> None:
    for f in HEAR:
        f(g, event, perm)


def note(g, k, n=1) -> None:
    g.m[f"kw_{k}"] += n


def take(zone, card) -> bool:
    for i, c in enumerate(zone):
        if c is card:
            del zone[i]
            return True
    return False


def in_zone(zone, card) -> bool:
    return any(c is card for c in zone)


def pay(g, cost) -> bool:
    """From the turn's own mana."""
    return bool(g.pay(dict(cost)))


def total(cost) -> int:
    return sum(cost.values())


def fodder(g, not_this=None, worth=2.0, power=0) -> list:
    """Creatures a pilot gives up for an effect, the least first: tokens, then
    the cheap ones that have nothing left to do. Never the commander."""
    out = [p for p in creatures(g)
           if p is not not_this and p.card is not g.commander
           and g.power_of(p) >= power
           and (p.is_token or p.card.free_mv <= worth)]
    return sorted(out, key=lambda p: (not p.is_token, OPP.threat_of(g, p),
                                      g.power_of(p)))


def idle(g, units, others=False) -> list:
    """Untapped creatures whose tapping costs no mana and, in main phase 1,
    no attack: the sick, the powerless. `others`: any of them."""
    paying = {id(o) for o in getattr(units, "owners", ()) if o is not None}
    late = others or g.kw.main == 2
    return [p for p in creatures(g) if not p.tapped and id(p) not in paying
            and (late or p.sick or g.power_of(p) <= 0)]


def leave(g, perm, to="exile") -> None:
    if on_board(g, perm):
        OPP.leave_undying(g, perm, to)


def die(g, perm) -> bool:
    return on_board(g, perm) and OPP.destroy(g, perm)


def yard_specs(g, k) -> list:
    """[(card, value)] of your graveyard's cards with keyword k."""
    specs = g.kw.specs
    return [(c, s[k]) for c in list(g.graveyard)
            for s in (specs.get(c.name),) if s is not None and k in s]


def hand_specs(g, k) -> list:
    specs = g.kw.specs
    return [(c, s[k]) for c in list(g.hand)
            for s in (specs.get(c.name),) if s is not None and k in s]


# --------------------------------------------------------------------------
# Casting (601)
# --------------------------------------------------------------------------
def reduce(cost, n) -> dict:
    """`n` less generic mana."""
    out = dict(cost)
    if n > 0 and out.get("gen"):
        out["gen"] = max(0, out["gen"] - n)
        if not out["gen"]:
            del out["gen"]
    return out


def plus(a, b, n=1) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = out.get(k, 0) + v * n
    return out


def matches(g, card, word, perm=None) -> bool:
    """Does an affinity's word name this permanent?"""
    if word == "token":
        return bool(perm is not None and perm.is_token)
    if word.startswith("kin:"):
        kin = word[4:]
        if card.is_land:
            from edhmc.decks._evasion import LAND_SUBTYPES
            return kin in LAND_SUBTYPES.get(card.name, ())
        return kin in (EN.creature_types(g, perm) if perm is not None
                       else EN.CREATURE_SUBTYPES.get(card.name, ()))
    return word in card.types


def modes(g, card, base, out, units) -> list:
    """`engine.castable_modes`' list with the ways this card's keywords add.
    A tag is (keyword, what paying it takes)."""
    st = g.kw
    s = st.specs.get(card.name)
    for f in CHEAPER:
        n = f(g, card)
        if n:
            base = reduce(base, n)
            out = [(reduce(c, n), t, pref) for c, t, pref in out]
    if s is None:
        return out
    if "affinity" in s:
        base = reduce(base, sum(matches(g, p.card, s["affinity"], p)
                                for p in g.board))
    if "undaunted" in s:
        base = reduce(base, len(OPP.living(g)))
    out[0] = (base, out[0][1], out[0][2])
    ways = [(base, None, 0.0)]
    ways += [w for w in _instead(g, st, card, s)]
    # An additional cost is offered on top of each way with the full effect.
    extra = []
    for cost, tag, pref in ways:
        if tag is not None and tag[0] not in ("spectacle", "surge",
                                              "freerunning", "foretold",
                                              "prowl"):
            continue
        extra += _besides(g, st, card, s, cost)
    ways += extra
    # What helps to pay is offered on every way.
    for cost, tag, pref in list(ways):
        for less, how, cheaper in _helped(g, st, s, cost, units):
            ways.append((less, (tag or (None, None)) + how, pref + cheaper))
    return out + [w for w in ways if w[1] is not None]


def _instead(g, st, card, s):
    """ALTERNATIVE costs (118.9)."""
    for k in ("evoke", "dash", "blitz", "warp"):
        if k in s:
            yield s[k], (k, None), -1.0
    if "impending" in s:
        yield s["impending"][1], ("impending", s["impending"][0]), -1.0
    if "prototype" in s:
        yield s["prototype"][0], ("prototype", s["prototype"][1:]), -1.0
    for k in ("morph", "megamorph", "disguise"):
        if k in s:
            yield {"gen": 3}, ("face down", k), -1.5
    if "spectacle" in s and lost_life(g):
        yield s["spectacle"], ("spectacle", None), 0.0
    if "surge" in s and g.spells_this_turn > 0:
        yield s["surge"], ("surge", None), 0.0
    if "freerunning" in s and st.cmd_hit:
        yield s["freerunning"], ("freerunning", None), 0.0
    if "prowl" in s and st.struck & set(
            EN.CREATURE_SUBTYPES.get(card.name, ())):
        yield s["prowl"], ("prowl", None), 0.0
    if "awaken" in s:
        yield s["awaken"][1], ("awaken", s["awaken"][0]), 0.5
    if "mutate" in s:
        host = best(g, [p for p in creatures(g) if "Human" not in
                        EN.creature_types(g, p)])
        if host is not None:
            yield s["mutate"], ("mutate", host), -0.5
    if "web-slinging" in s:
        back = [p for p in creatures(g) if p.tapped and not p.is_token
                and p.card is not g.commander and p.card.free_mv <= 3]
        if back:
            yield (s["web-slinging"], ("web-slinging",
                   min(back, key=lambda p: p.card.free_mv)), -1.0)
    if "bestow" in s:
        host = best(g, [p for p in creatures(g) if not p.sick])
        if host is not None:
            yield s["bestow"], ("bestow", host), 0.2
    if "emerge" in s:
        food = [p for p in fodder(g, worth=4.0) if p.card.free_mv > 0]
        if food:
            p = max(food, key=lambda p: p.card.free_mv)
            yield (reduce(s["emerge"], int(p.card.free_mv)),
                   ("emerge", p), -0.5)
    made = st.ready.get(id(card))
    if made is not None and made[1] < g.turn:
        if made[0] == "plotted":
            yield {}, ("plotted", None), 2.0
        else:
            yield s["foretell"], ("foretold", None), 1.0


    if "evoke alt" in s:
        what = _alternative(g, card, *s["evoke alt"])
        if what is not None:
            yield {}, ("evoke", None, "alt", what), -1.0
    if "alt cost" in s:
        what = _alternative(g, card, *s["alt cost"])
        if what is not None:
            yield {}, ("alt", what), -0.4


def _alternative(g, card, how, n):
    """118.9: an ALTERNATIVE COST with no mana in it, "rather than pay this
    spell's mana cost": what it takes, as `_paid` takes it, or None."""
    if how == "commander":              # "if you control a commander, you may"
        return (how, None) if any(p.card is g.commander for p in g.board) \
            else None
    if how == "life":
        return (how, n) if g.your_life >= n + max(10, OPP.clock_floor(g)) \
            else None
    if how == "sacrifice":              # n: its colour, or None
        food = [p for p in fodder(g, worth=2.0) if not p.is_token
                and (n is None or n in EN.colours_of(p.card))]
        return (how, food[0]) if food else None
    if how == "exile":                  # another card of that colour, in hand
        pool = [c for c in g.hand if c is not card
                and n in EN.colours_of(c)]
        return (how, min(pool, key=lambda c: (c.priority, c.free_mv))) \
            if pool else None
    return None


def pay_alternative(g, how, x) -> None:
    if how == "life":
        EN.pay_life(g, x)
    elif how == "sacrifice":
        die(g, x)
    elif how == "exile":
        take(g.hand, x)


def _besides(g, st, card, s, base):
    """ADDITIONAL costs (601.2b, 601.2f), preferred when they can be paid."""
    # Paid only for what is played of it: the counters, or a clause the
    # screen reads ("if it was kicked", "if it was bargained").
    if "kicker" in s and ("kicked counters" in s or "kicked" in s):
        yield plus(base, s["kicker"]), ("kicked", 1), 0.5
    if "multikicker" in s:
        for n in range(1, 7):
            yield plus(base, s["multikicker"], n), ("kicked", n), 0.1 * n
    if "squad" in s:
        for n in range(1, 7):
            yield plus(base, s["squad"], n), ("squad", n), 0.1 * n
    if "replicate" in s:
        for n in range(1, 7):
            yield plus(base, s["replicate"], n), ("copied", n), 0.1 * n
    if "offspring" in s:
        yield plus(base, s["offspring"]), ("offspring", None), 0.5
    if "buyback" in s:
        yield plus(base, s["buyback"]), ("buyback", None), 0.5
    if "bargain" in s and "kicked" in s:
        food = [p for p in g.board if p.is_token] + [
            p for p in g.board if not p.is_token and not p.card.is_land
            and p.card.types & {"Artifact", "Enchantment"}
            and p.card.free_mv <= 1 and not p.card.mana_ability]
        if food:
            yield (base, ("bargained", min(
                food, key=lambda p: (OPP.threat_of(g, p), g.power_of(p)))),
                0.3)
    if "casualty" in s:
        food = fodder(g, power=s["casualty"])
        if food:
            yield base, ("casualty", food[0]), 0.3
    if "conspire" in s:
        mine = EN.colours_of(card)
        two = [p for p in idle(g, None) if EN.colours_of(p.card) & mine]
        if len(two) > 1:
            yield base, ("conspire", tuple(two[:2])), 0.3


def _helped(g, st, s, cost, units):
    """(the cost left, what else pays, how much a pilot likes it)."""
    if "convoke" in s:
        left, used = dict(cost), []
        for p in idle(g, units):
            c = next((c for c in COLOURS if left.get(c)
                      and c in EN.colours_of(p.card)), None)
            c = c if c is not None and not left.get("gen") else "gen"
            if left.get(c):
                left[c] -= 1
                used.append(p)
        if used:
            yield {k: v for k, v in left.items() if v}, (
                "tap", tuple(used)), -0.1
    if "improvise" in s:
        paying = {id(o) for o in getattr(units, "owners", ())}
        idles = [p for p in g.board if "Artifact" in p.card.types
                 and not p.tapped and id(p) not in paying
                 and not is_c(g, p)][:cost.get("gen", 0)]
        if idles:
            yield reduce(cost, len(idles)), ("tap", tuple(idles)), 0.0
    if "delve" in s:
        n = min(len(g.graveyard), cost.get("gen", 0))
        if n:
            yield reduce(cost, n), ("delve", n), -0.1


def chose(g, card, tag) -> None:
    """`choose_mode`'s answer for this card, the last one before it is cast."""
    if card.name in g.kw.specs:
        g.kw.mode[id(card)] = tag if type(tag) is tuple else None


def tag_of(g, perm_or_card):
    """How it was cast: ("kicked", 2), ("evoke", None) ... or None."""
    return g.kw.tags.get(id(perm_or_card)) if g.kw is not None else None


def on_cast(g, card, idx) -> None:
    """`card` is on the stack: what else its way of casting takes is paid,
    then every "when you cast" of a keyword."""
    st = g.kw
    settle(g)
    tag = st.mode.pop(id(card), None)
    st.ready.pop(id(card), None)
    st.casting = (card, tag)
    if tag is not None:
        st.tags[id(card)] = tag
        note(g, tag[0] or tag[2])
        _paid(g, st, tag)
    else:
        st.tags.pop(id(card), None)
    copies = 0
    for p, n in own(g, "prowess"):
        if not card.is_creature:
            pump(g, p, n, n)
            note(g, "prowess")
    st.extort_due += sum(n for _p, n in own(g, "extort"))
    s = st.specs.get(card.name)
    if s is None:
        return
    if "buyback" in s and tag is not None and tag[0] == "buyback":
        st.queue.append(("buyback", card, None))
    if "cipher" in s:
        st.queue.append(("cipher", card, None))
    if tag is not None and tag[0] == "awaken":
        st.queue.append(("awaken", card, tag[1]))
    if "rebound" in s and in_hand_cast(tag):
        st.queue.append(("rebound", card, None))
    if tag is not None:
        copies += tag[1] if tag[0] == "copied" else tag[0] in ("casualty",
                                                               "conspire")
    copies += s.get("demonstrate", 0)
    if "storm" in s:
        copies += idx
    if "gravestorm" in s:
        copies += st.gone
    if copies and not card.is_permanent:
        saved = st.casting
        for _ in range(min(copies, COPIES)):
            if g.result is None:
                FX.copy_spell(g, card)
                note(g, "copies")
        st.casting = saved
    for _ in range(s.get("cascade", 0)):
        saved = st.casting
        cascade(g, card.mv)
        st.casting = saved


def in_hand_cast(tag) -> bool:
    return tag is None or tag[0] != "yard"


def _paid(g, st, tag) -> None:
    what, n = tag[:2]
    if what in ("emerge", "casualty", "bargained"):
        die(g, n)
    elif what == "alt":
        pay_alternative(g, *n)
    elif what == "conspire":
        for p in n:
            p.tapped = True
    elif what == "web-slinging":
        leave(g, n, "hand")
    for how, k in zip(tag[2::2], tag[3::2]):
        if how == "tap":
            for p in k:
                p.tapped = True
            note(g, "helped", len(k))
        elif how == "alt":
            pay_alternative(g, *k)
        elif how == "delve":
            for c in EN.want_order(g, list(g.graveyard))[::-1][:k]:
                take(g.graveyard, c)
            note(g, "delved", k)


def cast_countered(g, card) -> None:
    """It never resolves: no permanent, and no buyback or rebound."""
    st = g.kw
    st.casting = None
    st.queue = deque(e for e in st.queue if e[1] is not card)


def cascade(g, mv, hand=False) -> None:
    """702.85: exile from the top until a nonland card of lesser mana value;
    cast it free; the rest to the bottom at random. `hand` is discover's:
    "or put it into your hand", taken when the card is no use now."""
    gone, hit = [], None
    while g.library:
        c = g.library.pop()
        if not c.is_land and (c.free_mv <= mv if hand else c.free_mv < mv):
            hit = c
            break
        gone.append(c)
    EN.crn_shuffle(g, "cascade", gone)
    if hit is not None:
        note(g, "discover" if hand else "cascade")
        if OPP.hold_answer(g, hit) or not OPP.own_wipe_castable(g, hit):
            (g.hand if hand else gone).append(hit)
        else:
            FX.cast_free(g, hit)
    g.library[:0] = gone


def split_second(g, card) -> bool:
    return g.kw is not None and "split second" in (
        g.kw.specs.get(card.name) or ())


def lost_life(g) -> bool:
    """Has an opponent lost life this turn?"""
    lives = g.kw.lives
    return any(o.life < lives.get(id(o), o.life) - 1e-9 or not o.alive
               and lives.get(id(o), 0) > 0 for o in g.opponents)


# --------------------------------------------------------------------------
# Entering and leaving
# --------------------------------------------------------------------------
def as_enters(st, perm, s, tag, cast) -> None:
    """Replacement effects (614.1c): what it enters with, and as what."""
    g = st.g
    what = tag[0] if tag else None
    if tag is not None:
        st.tags[id(perm)] = tag
    if what == "face down":
        g.board.recard(perm, face_down(perm.card))
        perm.base_p = perm.base_t = 2
        st.time[id(perm)] = tag[1]
        note(g, "face_down")
        return
    n = s.get("modular", 0) + s.get("graft", 0) + s.get("tribute", 0)
    n += s.get("unleash", 0)
    if "unleash" in s:
        st.no_block.add(id(perm))
    if "sunburst" in s and cast:
        n += min(len(st.colours), total(perm.card.cost)) \
            if perm.card.is_creature else 0
    if "ravenous" in s and cast:
        n += perm.card.x_pips
    if "amplify" in s:
        kin = set(EN.creature_types(g, perm))
        n += s["amplify"] * sum(1 for c in g.hand if c.is_creature
                                and kin & set(EN.CREATURE_SUBTYPES.get(
                                    c.name, ())))
    if "bloodthirst" in s and lost_life(g):
        n += s["bloodthirst"]
    if what == "kicked":
        n += s.get("kicked counters", 0) * tag[1]
    if "riot" in s:
        if st.main == 1 and perm.sick:
            perm.sick = False
        else:
            n += 1
        note(g, "riot")
    counters(g, perm, n)
    for k in ("vanishing", "fading"):
        if k in s:
            st.time[id(perm)] = s[k]
    if "echo" in s:
        st.echo.add(id(perm))
    if what == "prototype":
        c = perm.card
        st.size[id(perm)] = (tag[1][0] - c.power, tag[1][1] - c.toughness)
    elif what == "impending" and not perm.impending:
        perm.impending = g.turn + tag[1]
    elif what in ("dash", "blitz"):
        perm.sick = False
        st.ends.append((perm, "hand" if what == "dash" else "sac"))
        if what == "blitz":
            st.blitzed.add(id(perm))
    elif what == "warp":
        st.ends.append((perm, "warp"))
    elif what == "mutate":                   # no creature enters (702.140)
        g.board.recard(perm, EN.turned(EN._replace(
            perm.card, types=frozenset({"Enchantment"}), front=None),
            perm.card))
    elif what == "bestow" and on_board(g, tag[1]):
        # 702.103: an Aura while it is attached, a creature after.
        c, host = perm.card, tag[1]
        g.board.recard(perm, EN.turned(EN._replace(
            c, types=c.types - {"Creature"}, front=None), c))
        st.worn_by[id(perm)] = (perm, host)
        grow(g, host, c.power, c.toughness)
        for k in LENT:
            if _prints(c, k):
                st.lasting.add((id(host), k))


LENT = {"flying": "FLYING", "trample": "TRAMPLE", "menace": "MENACE",
        "deathtouch": "DEATHTOUCH", "first strike": "FIRST_STRIKE",
        "double strike": "DOUBLE_STRIKE", "vigilance": "VIGILANCE",
        "lifelink": None}


def _prints(card, k) -> bool:
    """Has this card evergreen keyword `k`: its field, or the generated set."""
    from edhmc.decks import _evasion as EV
    return bool(getattr(card, k, False)
                or card.name in getattr(EV, LENT[k] or "", ()))


def settle(g) -> None:
    """Every keyword trigger waiting for a pause."""
    st = g.kw
    if st is None or st.busy or not st.queue or g.result is not None:
        return
    st.busy = True
    try:
        for _ in range(400):
            if not st.queue or g.result is not None:
                break
            ev, x, tag = st.queue.popleft()
            if ev == "in":
                if on_board(g, x):
                    _came(g, st, x, tag)
            elif ev == "out":
                _went(g, st, x)
            elif ev == "awaken":
                if in_zone(g.graveyard, x):
                    from edhmc import actions as AC
                    AC.earthbend(g, None, tag)
            elif take(g.graveyard, x):               # it resolved
                if ev == "buyback":
                    g.hand.append(x)
                elif ev == "cipher":
                    st.cipher.append((x, best(g)))
                else:
                    st.rebound.append((x, g.turn))
                note(g, ev)
    finally:
        st.busy = False


def _came(g, st, perm, tag) -> None:
    if is_c(g, perm):
        for p, _n in own(g, "evolve"):
            if p is not perm and (g.power_of(perm) > g.power_of(p)
                                  or g.toughness_of(perm)
                                  > g.toughness_of(p)):
                counters(g, p, 1)
                note(g, "evolve")
    s = spec(g, perm)
    if not s:
        return
    what = tag[0] if tag else None
    if "fabricate" in s:
        FX.tokens(g, s["fabricate"], 1, 1, "Servo", artifact=True)
        note(g, "fabricate")
    for k, name, p, t in (("living weapon", "Phyrexian Germ", 0, 0),
                          ("for mirrodin!", "Rebel", 2, 2),
                          ("job select", "Hero", 1, 1)):
        if k in s:
            # The germ is worn before state-based actions look (603.3b): it is
            # made as big as what it carries, by the engine or the screen that
            # knows the Equipment, told here.
            made = FX.tokens(g, 1, p, t, name)
            note(g, "wearers")
            if made:
                st.worn = (perm, made[0])
                tell(g, "worn", perm)
    if "backup" in s:
        others = [p for p in creatures(g) if p is not perm and not p.sick
                  and not p.tapped]
        counters(g, best(g, others) or perm, s["backup"])
        note(g, "backup")
    if "devour" in s:
        for p in [p for p in fodder(g, perm) if p.is_token
                  and g.power_of(p) <= s["devour"]][:5]:
            if die(g, p):
                counters(g, perm, s["devour"])
                note(g, "devour")
    if "champion" in s:
        pool = [p for p in creatures(g) if p is not perm
                and p.card is not g.commander
                and matches(g, p.card, s["champion"], p)]
        if not pool:
            die(g, perm)
        else:
            p = min(pool, key=lambda p: (not p.is_token, p.card.free_mv))
            leave(g, p)
            if not p.is_token:
                pile = getattr(g, "exile", None)
                if isinstance(pile, list):
                    take(pile, p.card)
                st.champions[id(perm)] = p.card
            note(g, "champion")
    if what == "mutate":
        _mutated(g, st, perm, tag[1])
        return
    if "exploit" in s:
        food = fodder(g, perm)
        if food and die(g, food[0]):
            note(g, "exploit")
            tell(g, "exploit", perm)
    if what == "offspring":
        FX.copy_token(g, perm.card, power=1, toughness=1)
    elif what == "squad":
        for _ in range(tag[1]):
            if g.result is None:
                FX.copy_token(g, perm.card)
    if what == "evoke":
        die(g, perm)


def _mutated(g, st, perm, host) -> None:
    """702.140: one creature of the two, on the battlefield as `host` was."""
    c = perm.card.front or perm.card
    g.board.remove(perm)
    if not on_board(g, host):               # 702.140b: it enters by itself
        FX.put(g, c)
        return
    grow(g, host, max(0, c.power - host.card.power),
         max(0, c.toughness - host.card.toughness))
    for k in LENT:
        if _prints(c, k):
            st.lasting.add((id(host), k))
    st.merged.setdefault(id(host), []).append(c)
    tell(g, "mutated", perm)


def _went(g, st, perm) -> None:
    if st.worn_by:
        for aura, host in list(st.worn_by.values()):
            if host is perm or aura is perm:
                del st.worn_by[id(aura)]
                if host is perm and on_board(g, aura):
                    g.board.recard(aura, aura.card.front)
                else:
                    c = aura.card.front or aura.card
                    grow(g, host, -c.power, -c.toughness)
    card = perm.card.front or perm.card
    was = perm.is_token or in_zone(g.graveyard, card)
    creature = perm.card.is_creature
    if was and creature:
        st.died += 1
    if id(perm) in st.champions:
        FX.put(g, st.champions.pop(id(perm)))
    if id(perm) in st.merged and was:
        g.graveyard.extend(st.merged.pop(id(perm)))
    if id(perm) in st.gone_for_good and take(g.graveyard, card):
        return                                        # exiled instead
    s = spec(g, perm)
    if not was:
        return
    if id(perm) in st.blitzed:
        st.blitzed.discard(id(perm))
        FX.draw(g, 1, may=False)
    if "afterlife" in s:
        FX.tokens(g, s["afterlife"], 1, 1, "Spirit", flying=True)
        note(g, "afterlife")
    if "modular" in s and perm.counters > 0:
        to = best(g, [p for p in creatures(g)
                      if "Artifact" in p.card.types])
        if to is not None:
            to.counters += perm.counters
            note(g, "modular")
    if "soulshift" in s:
        pool = [c for c in g.graveyard if c is not card
                and c.free_mv <= s["soulshift"]
                and "Spirit" in EN.CREATURE_SUBTYPES.get(c.name, ())]
        pick = EN.want_best(g, pool) if pool else None
        if pick is not None and take(g.graveyard, pick):
            g.hand.append(pick)
            note(g, "soulshift")
    if perm.is_token or card is g.commander:
        return
    # 702.79a, 702.93a: "if it had no -1/-1 (+1/+1) counters on it".
    back = -1 if "persist" in s and perm.counters >= 0 else \
        1 if "undying" in s and perm.counters <= 0 else 0
    if back and take(g.graveyard, card):
        note(g, "persist" if back < 0 else "undying")
        new = FX.put(g, card)
        if new is not None:
            new.counters += back if back < 0 else EN.plus_counters(g, 1)


# --------------------------------------------------------------------------
# The turn
# --------------------------------------------------------------------------
def phase_begins(g, phase) -> None:
    st = g.kw
    if phase == "draw":
        st.held = len(g.hand)
    if phase in ("main1", "main2"):
        st.main = 1 if phase == "main1" else 2
    elif phase == "end":
        end_step(g)


def phase_ends(g, phase) -> None:
    if phase == "upkeep":
        upkeep(g)
    elif phase == "draw":
        miracle(g)
        dredge(g)
    elif phase == "main1":
        precombat(g)
    elif phase == "combat":
        after_combat(g)
    elif phase == "main2":
        sinks(g)
    settle(g)


def begin(g) -> None:
    """Your turn begins."""
    st = g.kw
    st.lives = {id(o): o.life for o in g.opponents if o.alive}
    st.attackers, st.cmd_hit, st.speed_up = set(), False, False
    st.discarded.clear()
    st.struck.clear()
    st.pump.clear()                      # (`wake` in the middle of a turn)
    st.main, st.died, st.came, st.gone = 0, 0, 0, 0
    if st.asleep:
        for p in g.board:
            if id(p) in st.asleep:
                p.tapped = True
        st.asleep.clear()
    for c in st.warped:
        g.hand.append(c)                 # castable from exile, 702.185b
    st.warped = []


def upkeep(g) -> None:
    st = g.kw
    settle(g)
    for p in [p for p in g.board if id(p) in st.time]:
        s = spec(g, p)
        k = "vanishing" if "vanishing" in s else \
            "fading" if "fading" in s else None
        if k is None:
            continue
        st.time[id(p)] -= 1
        if st.time[id(p)] < (k == "vanishing"):
            die(g, p)
            note(g, k)
    for p, cost in own(g, "echo"):
        if id(p) in st.echo:
            st.echo.discard(id(p))
            if not pay(g, cost):
                die(g, p)
            else:
                note(g, "echo")
    for p, cost in own(g, "cumulative upkeep"):
        n = st.age[id(p)] = st.age.get(id(p), 0) + 1
        if n > g.cfg.get("cumulative_upkeep_turns", 2) or not pay(
                g, {k: v * n for k, v in cost.items()}):
            die(g, p)
        else:
            note(g, "cumulative")
    if st.initiative and g.result is None:
        from edhmc import actions as AC
        AC.undercity(g)
    waiting, st.suspended = st.suspended, []
    for c, n in waiting:
        if n > 1:
            st.suspended.append((c, n - 1))
        elif g.result is None:
            note(g, "unsuspended")
            before = {id(p) for p in g.board}
            FX.cast_free(g, c)
            for p in g.board:
                if id(p) not in before and p.card is c:
                    p.sick = False                    # 702.62a: haste
    back, st.rebound = st.rebound, []
    for c, _t in back:
        if g.result is None:
            st.mode[id(c)] = ("yard", None)        # not from your hand
            FX.cast_free(g, c, exile=True)
            note(g, "rebounded")
    settle(g)


def miracle(g) -> None:
    """702.94: the first card you drew this turn, cast for its miracle cost."""
    st = g.kw
    if len(g.hand) <= st.held:
        return
    c = g.hand[st.held]
    cost = (st.specs.get(c.name) or {}).get("miracle")
    if cost is not None and _castable(g, c) and pay(g, cost):
        take(g.hand, c)
        note(g, "miracle")
        FX.cast_free(g, c)


def dredge(g) -> None:
    """702.52: instead of the draw step's card, mill N and take this one back:
    when it is wanted more, and the library is deep enough. (The draw has been
    heard; the card drawn is the first of those milled.)"""
    st = g.kw
    if len(g.hand) != st.held + 1:
        return
    drawn = g.hand[-1]
    for c, n in yard_specs(g, "dredge"):
        if len(g.library) > 3 * n + 10 and EN.want_order(
                g, [drawn, c])[0] is c and take(g.graveyard, c):
            take(g.hand, drawn)
            g.graveyard.append(drawn)
            for _ in range(n - 1):
                g.graveyard.append(g.library.pop())
            g.hand.append(c)
            note(g, "dredge")
            return


def precombat(g) -> None:
    """After main phase 1, on the mana it left: what attacks this turn."""
    st = g.kw
    settle(g)
    for k in ("encore", "unearth"):
        for c, cost in yard_specs(g, k):
            if g.result is not None or not pay(g, cost):
                continue
            if not take(g.graveyard, c):
                continue
            note(g, k)
            if k == "unearth":
                p = FX.put(g, c)
                if p is not None:
                    p.sick = False
                    st.gone_for_good.add(id(p))
                    st.ends.append((p, "exile"))
                continue
            for _ in OPP.living(g):
                p = FX.copy_token(g, c)
                if p is not None:
                    p.sick = False
                    st.ends.append((p, "sac"))
    settle(g)
    for p, _n in own(g, "living metal"):
        if not is_c(g, p):
            crewed(g, p)
    for p, n in own(g, "crew"):
        if not p.tapped and not p.sick and not is_c(g, p) and _tapped_for(
                g, n, g.power_of(p), p):
            crewed(g, p)
    for p, n in own(g, "saddle"):
        if not p.tapped and not p.sick and _tapped_for(g, n, 1, p):
            st.saddled.add(id(p))
            note(g, "saddle")


def crewed(g, perm) -> None:
    """702.122: an artifact creature until end of turn."""
    old = perm.card
    g.board.recard(perm, EN.turned(EN._replace(
        old, types=old.types | {"Creature"}, front=None), old))
    g.kw.crewed.append((perm, old))
    note(g, "crew")


def _tapped_for(g, need, worth, mount) -> bool:
    """Tap creatures with total power `need` or more (702.122a, 702.171a): the
    sick and the powerless first, then attackers while what stays home is less
    than what `mount` brings (`worth`)."""
    pool = [p for p in creatures(g) if p is not mount and not p.tapped]
    pool.sort(key=lambda p: (not p.sick, g.power_of(p)))
    got, given, used = 0, 0, []
    for p in pool:
        if got >= need:
            break
        w = max(0, g.power_of(p))
        if not w:
            continue
        if not p.sick:
            given += w
        got += w
        used.append(p)
    # Drop whoever is not needed, the best attacker first.
    for p in sorted(used, key=lambda p: (p.sick, -g.power_of(p))):
        w = g.power_of(p)
        if got - w >= need:
            got -= w
            given -= 0 if p.sick else w
            used.remove(p)
    if got < need or given >= worth:
        return False
    for p in used:
        p.tapped = True
    return True


def choose(g, attackers) -> list:
    """EXALTED: one attacker alone when that hits harder than all of them."""
    n = sum(k for _p, k in own(g, "exalted"))
    if n and len(attackers) > 1:
        top = max(attackers, key=g.power_of)
        rest = sum(max(0, g.power_of(p)) for p in attackers) - g.power_of(top)
        if n >= rest:
            return [top]
    return attackers


def attacked(g, attackers) -> list:
    """508.3: the attack triggers. Returns the attackers, with whatever
    entered attacking."""
    st = g.kw
    st.attackers |= {id(p) for p in attackers}
    if not attackers:
        return attackers
    n = sum(k for _p, k in own(g, "exalted"))
    if n and len(attackers) == 1:
        pump(g, attackers[0], n, n)
        note(g, "exalted", n)
    if st.ring > 1 and any(p is st.bearer for p in attackers):
        from edhmc import actions as AC
        AC.connive(g, None, 1)                            # draw, discard
    if "bloodrush" in st.flags:
        mana = len(g.available_mana())
        for c, (cost, p, t) in hand_specs(g, "bloodrush"):
            if total(c.cost) > mana and pay(g, cost):
                take(g.hand, c)
                EN.put_discarded(g, c)
                pump(g, best(g, attackers), p, t)
                note(g, "bloodrush")
    more, fire = [], 0
    groups = None
    for p in list(attackers):
        s = spec(g, p)
        if not s or g.result is not None:
            continue
        if groups is None:
            groups = OPP._attack_groups(g, attackers)[0] or []
        foe = next((o for o, group in groups
                    if any(q is p for q in group)), None)
        others = [q for q in attackers if q is not p] \
            if s.keys() & {"battle cry", "mentor", "training"} else ()
        if "battle cry" in s:
            for q in others:
                pump(g, q, s["battle cry"], 0)
            note(g, "battle_cry")
        if "melee" in s:
            pump(g, p, len(groups) * s["melee"], len(groups) * s["melee"])
            note(g, "melee")
        if "mentor" in s:
            small = [q for q in others if g.power_of(q) < g.power_of(p)]
            if small:
                counters(g, best(g, small), 1)
                note(g, "mentor")
        if "training" in s and any(g.power_of(q) > g.power_of(p)
                                   for q in others):
            counters(g, p, 1)
            note(g, "training")
        if "dethrone" in s and foe is not None and foe.life >= max(
                [g.your_life] + [o.life for o in OPP.living(g)]):
            counters(g, p, 1)
            note(g, "dethrone")
        if "enlist" in s:
            home = [q for q in creatures(g) if not q.tapped and not q.sick
                    and all(q is not a for a in attackers)]
            if home:
                q = max(home, key=g.power_of)
                q.tapped = True
                pump(g, p, max(0, g.power_of(q)), 0)
                note(g, "enlist")
        if "annihilator" in s and foe is not None and OPP.RZ.on(g):
            OPP.RZ.rival_gives(g, foe, s["annihilator"])
            note(g, "annihilator")
        if "mobilize" in s:
            for q in FX.tokens(g, s["mobilize"], 1, 1, "Warrior"):
                more.append(q)
                st.ends.append((q, "sac"))
            note(g, "mobilize")
        if "myriad" in s:
            for o in OPP.living(g):
                if o is not foe:
                    q = FX.copy_token(g, p.card)
                    if q is not None:
                        more.append(q)
                        st.eoc.append((q, "exile"))
            note(g, "myriad")
        if "decayed" in s:
            st.eoc.append((p, "sac"))
        fire += s.get("firebending", 0)
    spend = getattr(g, "combat_mana", None)
    if fire and spend is not None and g.result is None:
        note(g, "firebending", fire)
        spend(fire)
    for q in more:
        q.tapped, q.sick = True, False
    settle(g)
    here = {id(p) for p in g.board}        # once: thousands attack (§0z396)
    return [p for p in (*attackers, *more) if id(p) in here]


def unblocked(g, attackers) -> list:
    free = []
    for o, group in OPP._attack_groups(g, attackers)[0] or ():
        OPP.damage_through(g, group, defender=o, unblocked=free)
    return free


def sneak_gifts(g, perms) -> list:
    """Who a pilot sends home to sneak a spell, the least first: a token (it
    is gone), or a card that costs `sneak_give` or less to cast again."""
    most = g.cfg.get("sneak_give", 2)
    return sorted((p for p in perms if p.card is not g.commander
                   and not p.counters and id(p) not in g.kw.connect[1]
                   and (p.is_token or p.card.mv <= most)),
                  key=lambda p: (0 if p.is_token else p.card.mv, g.power_of(p)))


def sneak_spells(g, attackers) -> list:
    """SNEAK on an instant or a sorcery (§0z401): "You may cast this spell for
    [its sneak cost] if you also return an unblocked attacker you control to
    hand during the declare blockers step." The attacker is a COST, so it is
    gone if the spell is countered."""
    for c, cost in hand_specs(g, "sneak"):
        if c.is_creature or not g.cfg.get("sneak_spells", True):
            continue
        pool = sneak_gifts(g, unblocked(g, attackers))
        if not pool or not pay(g, cost):
            continue
        out = pool[0]
        attackers = [p for p in attackers if p is not out]
        leave(g, out, "hand")
        take(g.hand, c)
        idx = g.spells_this_turn
        g.spells_this_turn += 1
        note(g, "sneak")
        if OPP.countered(g, c, idx):
            g.spell_countered(c)
        else:
            FX.resolve(g, c)
    return attackers


def sneak_held(g, card) -> bool:
    """`sneak_hold`, off: in main phase 1 the spell waits for blocks when a
    creature that would attack could pay for its sneak. The wait cost karlov
    0.0028 +-0.0022 at T20 (§0z401); without it a spell is sneaked on a turn
    its printed cost could not be paid."""
    s = g.kw.specs.get(card.name)
    if (s is None or "sneak" not in s or card.is_creature
            or g.kw.main != 1 or not g.cfg.get("sneak_hold", False)
            or not g.cfg.get("sneak_spells", True)):
        return False
    planned = g.planned_attackers
    return bool(planned is not None and sneak_gifts(g, planned()))


def swap(g, attackers) -> list:
    """NINJUTSU (702.49) and a creature's SNEAK, once blocks are known: the
    least of your unblocked attackers goes back to your hand and the card
    comes in attacking, unblocked."""
    st = g.kw
    attackers = sneak_spells(g, attackers)
    cards = [(c, v) for k in ("ninjutsu", "commander ninjutsu", "sneak")
             for c, v in hand_specs(g, k) if c.is_creature]
    if not cards:
        return attackers
    for c, cost in sorted(cards, key=lambda cv: -cv[0].power):
        free = []
        for o, group in OPP._attack_groups(g, attackers)[0] or ():
            OPP.damage_through(g, group, defender=o, unblocked=free)
        pool = [p for p in free if not p.is_token and g.power_of(p) <= c.power
                and p.card is not g.commander and id(p) not in st.connect[1]]
        if not pool or not pay(g, cost):
            continue
        out = min(pool, key=lambda p: (g.power_of(p), -p.card.free_mv))
        take(g.hand, c)
        attackers = [p for p in attackers if p is not out]
        leave(g, out, "hand")
        new = FX.put(g, c, tapped=True)
        note(g, "ninjutsu")
        if new is not None:
            new.sick = False
            st.connect = (g.turn, st.connect[1] | {id(new)}
                          if st.connect[0] == g.turn else {id(new)})
            attackers.append(new)
    return attackers


def unblockable(g) -> set:
    st = g.kw
    return st.connect[1] if st.connect[0] == g.turn else set()


def poison(g, opp, through, dealt, scale=1.0) -> float:
    """INFECT and TOXIC of the attackers that got through to `opp`: the damage
    that is still life. A counter kills at ten (704.5c)."""
    st = g.kw
    if not st.flags & {"infect", "toxic", "poisonous"}:
        return dealt
    n = 0
    for p in through:
        s = spec(g, p)
        n += s.get("toxic", 0) + s.get("poisonous", 0)
        if "infect" in s:
            hit = max(0, g.power_of(p)) * (
                2 if OPP.double_strike_of(g, p) else 1)
            hit = min(hit * scale, dealt)
            dealt -= hit
            n += int(hit)
    if n:
        opp.poison += n
        note(g, "poison", n)
    return dealt


def hits(g, attackers) -> None:
    """After combat damage: who connected (`g.combat_losses`)."""
    st = g.kw
    through = {id(p) for _o, _n, ps in g.combat_losses for p in ps}
    for p in attackers:
        s = spec(g, p)
        if id(p) in through:
            if p.card is g.commander:
                st.cmd_hit = True
            if "prowl" in st.flags:
                st.struck |= set(EN.creature_types(g, p))
            for c, on in st.cipher:
                if on is p and g.result is None:
                    FX.copy_spell(g, c)
                    note(g, "cipher")
            if p is st.bearer and st.ring > 3:
                FX.each(g, 3)
            if "renown" in s and ("renown", id(p)) not in st.once \
                    and on_board(g, p):
                st.once.add(("renown", id(p)))
                counters(g, p, s["renown"])
                note(g, "renown")
        elif "afflict" in s:
            foe = next((o for o, ps in getattr(g, "attacked", ())
                        if any(q is p for q in ps)), None)
            if foe is not None and foe.alive:
                FX.one(g, s["afflict"], target=foe)
                note(g, "afflict")


def after_combat(g) -> None:
    st = g.kw
    leaving, st.eoc = st.eoc, []
    for p, how in leaving:
        die(g, p) if how == "sac" else leave(g, p)
    settle(g)


def end_step(g) -> None:
    st = g.kw
    settle(g)
    leaving, st.ends = st.ends, []
    for p, how in leaving:
        if not on_board(g, p):
            continue
        if how == "sac":
            die(g, p)
        elif how == "hand":
            leave(g, p, "hand")
        else:
            leave(g, p)
            if how == "warp":
                pile = getattr(g, "exile", None)
                if isinstance(pile, list):
                    take(pile, p.card)
                st.warped.append(p.card)
    if "start your engines!" in st.flags:
        if own(g, "start your engines!") and not st.speed:
            st.speed = 1
        if st.speed and lost_life(g) and not st.speed_up:
            st.speed_up = True
            st.speed = min(4, st.speed + 1)
    if not st.blessed and len(g.board) >= 10 and own(g, "ascend"):
        st.blessed = True                                  # 702.131b
    settle(g)


def cleanup(g) -> None:
    st = g.kw
    st.pump.clear()
    st.grants.clear()
    st.saddled.clear()
    st.main = 0
    for p, old in st.crewed:
        if on_board(g, p):
            g.board.recard(p, old)
    st.crewed = []


# --------------------------------------------------------------------------
# The mana main phase 2 leaves
# --------------------------------------------------------------------------
def sinks(g) -> None:
    st = g.kw
    settle(g)
    while st.extort_due and g.result is None:
        # 702.101a: {W/B} each time; paid here, from what no spell wanted.
        if not (pay(g, {"W": 1}) or pay(g, {"B": 1})):
            break
        st.extort_due -= 1
        n = len(OPP.living(g))
        FX.each(g, 1)
        FX.gain(g, n)
        note(g, "extort")
    st.extort_due = 0
    for step in (_board_sinks, _yard_sinks, _hand_sinks):
        for _ in range(12):
            if g.result is not None or not step(g, st):
                break
            settle(g)
    _station(g, st)
    from edhmc import actions as AC
    AC.crack(g)
    settle(g)


def _board_sinks(g, st) -> bool:
    for p in list(g.board):
        if p.card.name == FACE_DOWN:
            real, k = p.card.front, st.time.get(id(p), "manifest")
            cost = real.cost if k == "manifest" else st.specs[real.name][k]
            if (k != "manifest" or real.is_creature) and pay(g, cost):
                g.board.recard(p, real)
                p.base_p, p.base_t = real.power, real.toughness
                st.time.pop(id(p), None)
                if k == "megamorph":
                    counters(g, p, 1)
                note(g, "face_up")
                tell(g, "face up", p)
                return True
            continue
        s = spec(g, p)
        if not s:
            continue
        if "monstrosity" in s and ("monstrous", id(p)) not in st.once:
            n, cost = s["monstrosity"]
            if pay(g, cost):
                st.once.add(("monstrous", id(p)))
                counters(g, p, n)
                note(g, "monstrosity")
                tell(g, "monstrous", p)
                return True
        if "adapt" in s and p.counters <= 0 and pay(g, s["adapt"][1]):
            counters(g, p, s["adapt"][0])
            note(g, "adapt")
            return True
        if "level up" in s and _levels(g, st, p, s):
            return True
        if "outlast" in s and not p.tapped and not p.sick \
                and pay(g, s["outlast"]):
            p.tapped = True
            counters(g, p, 1)
            note(g, "outlast")
            return True
    return False


def _levels(g, st, p, s) -> bool:
    top = s["levels"][-1][0] if s.get("levels") else 0
    at = st.level.get(id(p), 0)
    if at >= top or not pay(g, s["level up"]):
        return False
    st.level[id(p)] = at = at + 1
    note(g, "level_up")
    for n, power, tough in s["levels"]:
        if at >= n:
            st.size[id(p)] = (power - p.card.power,
                              tough - p.card.toughness)
    return True


def _from_yard(g, card, back=False) -> None:
    """Cast from the graveyard, its cost paid: it is exiled after, unless
    `back` (retrace, mayhem)."""
    idx = g.spells_this_turn
    g.spells_this_turn += 1
    g.kw.mode[id(card)] = ("yard", None)
    if OPP.countered(g, card, idx):
        g.spell_countered(card)
    else:
        FX.resolve(g, card)
    if not back:
        take(g.graveyard, card)


def _castable(g, card) -> bool:
    return not (OPP.hold_answer(g, card) or not OPP.own_wipe_castable(g, card))


def _yard_sinks(g, st) -> bool:
    for k in ("eternalize", "embalm"):
        for c, cost in yard_specs(g, k):
            if pay(g, cost) and take(g.graveyard, c):
                size = dict(tags=c.tags | {"white"})
                if k == "eternalize":
                    size = dict(power=4, toughness=4, tags=c.tags | {"black"})
                FX.copy_token(g, c, cost={}, **size)
                note(g, k)
                return True
    for c, (cost, n) in yard_specs(g, "escape"):
        rest = [x for x in g.graveyard if x is not c]
        if len(rest) < n or not _castable(g, c) or not pay(g, cost):
            continue
        for x in EN.want_order(g, rest)[::-1][:n]:
            take(g.graveyard, x)
        take(g.graveyard, c)
        _from_yard(g, c, back=True)
        note(g, "escape")
        return True
    for k in ("flashback", "harmonize", "mayhem", "jump-start", "retrace"):
        for c, cost in yard_specs(g, k):
            if k == "mayhem" and id(c) not in st.discarded:
                continue
            if not _castable(g, c):
                continue
            other = None
            if k in ("jump-start", "retrace"):
                cost = c.cost
                spare = [x for x in g.hand if x.is_land or k == "jump-start"]
                if not spare or k == "retrace" and EN.lands_short(
                        g, sum(x.is_land for x in g.hand)):
                    continue
                other = EN.want_order(g, spare)[-1]
            if not pay(g, cost):
                continue
            if other is not None:
                take(g.hand, other)
                EN.put_discarded(g, other)
            take(g.graveyard, c)
            _from_yard(g, c, back=k in ("mayhem", "retrace"))
            note(g, k.replace("-", "_"))
            return True
    for k in ("scavenge", "renew"):
        for c, v in yard_specs(g, k):
            n, cost = v if k == "renew" else (c.power, v)
            to = best(g)
            if to is not None and n and pay(g, cost):
                take(g.graveyard, c)
                counters(g, to, n)
                note(g, k)
                return True
    return False


def _hand_sinks(g, st) -> bool:
    mana = len(g.available_mana())
    for c, (n, cost) in hand_specs(g, "suspend"):
        if total(c.cost) > mana + 1 and pay(g, cost):
            take(g.hand, c)
            st.suspended.append((c, n))
            note(g, "suspend")
            return True
    for k, how in (("plot", "plotted"), ("foretell", "foretold")):
        for c, cost in hand_specs(g, k):
            if id(c) in st.ready:
                continue
            # Its card stays in the hand, marked: the cleanup still counts it.
            if pay(g, cost if k == "plot" else {"gen": 2}):
                st.ready[id(c)] = (how, g.turn)
                note(g, k)
                return True
    for c, cost in hand_specs(g, "transmute"):
        pool = [x for x in g.library if x.mv == c.mv and not x.is_land
                and x.name != c.name and x.priority > c.priority]
        if pool and pay(g, cost):
            take(g.hand, c)
            EN.put_discarded(g, c)
            got = EN.tutor_take(g, pool, "transmute")
            if got is not None:
                g.hand.append(got)
            note(g, "transmute")
            return True
    for c, (n, cost) in hand_specs(g, "reinforce"):
        to = best(g)
        if to is not None and total(c.cost) > mana + 2 and pay(g, cost):
            take(g.hand, c)
            EN.put_discarded(g, c)
            counters(g, to, n)
            note(g, "reinforce")
            return True
    return False


def _station(g, st) -> None:
    """702.184: tap another creature: charge counters equal to its power, and
    at its last number it is an artifact creature (a card of its own then)."""
    for p, need in own(g, "station"):
        while st.charge.get(id(p), 0) < need:
            pool = [q for q in creatures(g) if not q.tapped and q is not p
                    and g.power_of(q) > 0]
            if not pool:
                return
            q = min(pool, key=lambda q: (not q.sick, -g.power_of(q)))
            q.tapped = True
            st.charge[id(p)] = st.charge.get(id(p), 0) + g.power_of(q)
            note(g, "station")
        if not p.card.is_creature:
            old = p.card
            g.board.recard(p, EN.turned(EN._replace(
                old, types=old.types | {"Creature"}, front=None,
                flying="station flies" in spec(g, p)), old))
            note(g, "stationed")


# --------------------------------------------------------------------------
# What others ask
# --------------------------------------------------------------------------
def granted(g, perm, k) -> bool:
    st = getattr(g, "kw", None)
    return st is not None and ((id(perm), k) in st.grants
                               or (id(perm), k) in st.lasting)


def evades(g, perm, defender) -> frozenset:
    """The blockers this creature's evasion turns away, as qualities
    `pod_colours.quality` gives them."""
    s = spec(g, perm)
    if not s:
        return frozenset()
    if "shadow" in s or "horsemanship" in s or "unblockable" in s:
        return frozenset({"everything"})
    out = set()
    if "fear" in s:
        out.add("unlike B")
    if "intimidate" in s:
        out.add("unlike " + "".join(c for c in COLOURS
                                    if c in EN.colours_of(perm.card)))
    for k, bit in WALKS.items():
        if k in s and defender is not None and getattr(
                defender, "deck", None):
            if any(m & bit for m in defender.deck.sources):
                return frozenset({"everything"})
    return frozenset(out)


def in_combat(g, facts, defender):
    """What this attacker's keywords add to `opponents.attack_facts`."""
    s = spec(g, facts.perm)
    if g.kw.bearer is facts.perm:                         # 701.54c
        facts = facts._replace(skulk=True)
    if not s:
        return facts
    return facts._replace(
        tough=facts.tough + sum(s.get(k, 0) for k in (
            "bushido", "flanking", "absorb")),
        guard=facts.guard | evades(g, facts.perm, defender),
        skulk="skulk" in s or facts.skulk)


def cant_block(g, perm) -> bool:
    return id(perm) in g.kw.no_block or "decayed" in spec(g, perm)


def wears(g, aura, host) -> None:
    """Told by whoever attaches one: `aura` is on `host`."""
    if g.kw is not None:
        g.kw.hosts[id(aura)] = host


def regenerates(g, perm) -> bool:
    """701.15, 614.8: the shield is paid for as the removal is on the stack.
    UMBRA ARMOR (702.89): the Aura is destroyed instead."""
    for aura, _n in own(g, "umbra armor"):
        if g.kw.hosts.get(id(aura)) is perm:
            FX.bury(g, aura)
            note(g, "umbra")
            return True
    cost = spec(g, perm).get("regenerate")
    pay_now = getattr(g, "response_pay", None)
    if cost is None or pay_now is None or not is_c(g, perm):
        return False
    if not pay_now(dict(cost), now=getattr(g, "pod_seat", None) is None
                   and not g.in_pod_phase):
        return False
    perm.tapped = True
    note(g, "regenerate")
    return True


def discarded(g, card) -> bool:
    """`engine.put_discarded` asks: MADNESS (702.35) casts it instead."""
    st = g.kw
    s = st.specs.get(card.name)
    if s is None:
        return False
    st.discarded.add(id(card))
    if "madness" not in s or st.busy or g.in_pod_phase \
            or not _castable(g, card) or not pay(g, s["madness"]):
        return False
    note(g, "madness")
    FX.cast_free(g, card)
    return True


def flash_held(g, card) -> bool:
    """FLASH (702.8), `flash_hold`: a creature with flash waits for the end of
    the pod's round when nothing else in hand wants its mana -- no sorcery and
    no wrath sees it, and it attacks on the same turn. False: it is cast in
    the main phase like any other."""
    st = g.kw
    if sneak_held(g, card):
        return True
    s = st.specs.get(card.name)
    if s is None or "flash" not in s or "haste" in s or not card.is_creature:
        return False
    if not g.cfg.get("flash_hold", True) or not g.commander_cast \
            or getattr(g, "response_pay", None) is None:
        return False
    return not any(c is not card and not c.is_land
                   and "flash" not in (st.specs.get(c.name) or ())
                   and g.can_afford(c.cost) for c in g.hand)


def flash_in(g) -> None:
    """The end of the pod's round: what waited is cast from the mana held."""
    st = g.kw
    for c, _n in sorted(hand_specs(g, "flash"), key=lambda cn: -cn[0].priority):
        if g.result is not None or not c.is_creature:
            continue
        if not g.response_pay(dict(c.cost)):
            continue
        take(g.hand, c)
        note(g, "flash")
        FX.cast_free(g, c)
    settle(g)
