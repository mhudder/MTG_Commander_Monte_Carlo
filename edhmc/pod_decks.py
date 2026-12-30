"""THE POD PLAYS REAL DECKS (queue item 62, §0z348).

Each opponent is a commander and the 99 cards EDHREC's average deck for it
runs at the pod's own bracket (`decks/_pod_decks.py`, GENERATED). It has a
library, a hand, a graveyard and a mana base made of those cards, and does
only what they let it: a creature, a removal spell or a wrath is a card it
drew and paid for (402, 601), a card an engine draws is a card in its hand
(121), it discards to seven (514.1), and one that must draw from an empty
library loses (104.3c).

ITS TURN, in `opponents._pod_seat_round`'s order: `untap`, `upkeep`,
`draw_step`, `main1` (land, ramp, planeswalkers), `removal`,
`haste`; combat; `main2` (its commander, then whatever is dearest), `cleanup`.

THE JUDGEMENTS, said out loud. The dearest thing it can pay for comes first,
ramp before all of it until `RAMP_UNTIL` mana. A removal spell is cast at what
is worth `pod_answer_bar`, and an instant waits for something better when that
costs no play. A wrath is cast when the strongest board against it outweighs
its own by `pod_wipe_margin` power. From `KEEP_UP_FROM` mana a player with a
counterspell keeps its mana up. A tutor finds the dearest card it can cast
next turn. The land it plays or searches for is the one that lets it cast
the most of its hand (`pod_colours`).

CRN: the deck, its shuffle and its mulligans are the opponent's own stream,
before the game; a mid-game roll is addressed (§0z17).
"""
import random

import edhmc.opponents as OPP
import edhmc.pod_colours as CO
import edhmc.pod_events as EV
import edhmc.pod_permanents as PP
import edhmc.pod_prices as PR
import edhmc.pod_combats as CB
import edhmc.pod_razing as RZ
import edhmc.pod_statics as SX
import edhmc.pod_theft as TH
from edhmc import pod_copies as CP
from edhmc import pod_tricks as TR
from edhmc import pod_wins as W

RAMP_UNTIL = 7
KEEP_UP_FROM = 6
HAND_SIZE = 7
_CARDS, _CLASSES = [], {}
# When a card that stays does something again and again: what makes it worth an
# answer.
EVENTS = ("turn", "end", "attack", "hit", "death") + tuple(sorted(EV.WHENS))


class Card:
    """One card of the census. Shared by every game, and never changed."""
    __slots__ = ("name", "types", "mv", "kind", "data", "effects", "body",
                 "leader", "pips", "makes", "colours", "needs", "heard",
                 "busy", "quality", "guard", "hexed", "tricky", "taken", "base",
                 "cast", "owner", "mine", "cmdr", "back", "kin", "legend", "statics",
                 "asks", "toll", "xbody")

    def __init__(self, row):
        self.name, self.types, self.mv, self.kind, self.data, effects = \
            row[:6]
        self.pips, self.makes, self.colours, self.kin, self.legend = (
            tuple(row[6:]) + ((), 0, 0, (), False)[len(row) - 6:])
        self.needs = CO.needs_of(self.pips)
        self.effects = {}
        for e in effects:
            self.effects.setdefault(e[0], []).append(e[1:])
        self.heard = {w: [EV.read(w, e) for e in self.effects[w]]
                      for w in self.effects if w in EV.WHENS}
        # A plain anthem is `pod_permanents.body_shift`'s, §0z349.
        self.statics = tuple(e for e in self.effects.get("static", ())
                             if e[0] != "anthem")
        self.busy = (any(e[0] != "lose" for w in EVENTS
                         for e in self.effects.get(w, ()))
                     or any(e[0] in SX.BUSY for e in self.statics))
        self.quality = CO.quality(self.colours, self.types)
        self.tricky = any(e[0] in TR.WORDS for w in ("cast", "etb")
                          for e in self.effects.get(w, ()))
        # Its own life the spell and what it does as it enters take, whether it
        # asks anything of its caster, and an X creature's counters per mana.
        self.toll = sum(4 if e[1] == "mv" else e[1] for w in ("cast", "etb")
                        for e in self.effects.get(w, ()) if e[0] == "lose")
        self.asks = bool(self.toll or "cost" in self.effects)
        self.xbody = next((e[1:] for e in self.statics if e[0] == "xbody"),
                          None)
        self.taken = self.cast = False  # `pod_theft` fills in the rest
        self.body = self.leader = None
        kws = self.data[6] if self.kind == "creature" else ()
        self.guard, self.hexed = (frozenset(
            k[4:] for k in kws if k.startswith(p)) for p in ("pro:", "hex:"))
        if self.kind == "creature":
            self.body = OPP.real_body(self.data)._replace(card=self)
            self.leader = OPP.real_body(self.data, cmdr=True)._replace(
                card=self)

    @property
    def instant(self) -> bool:
        return "I" in self.types

    def __repr__(self):
        return f"<{self.name}>"


class Deck:
    """An opponent's library, hand, graveyard and lands."""
    __slots__ = ("library", "hand", "graveyard", "lands", "held", "pieces",
                 "drew", "before", "head", "struck", "coloured", "sources",
                 "pool", "listens", "fired", "owed", "statics", "tribe",
                 "worn", "booted", "dropped", "onces", "burdens", "tricks",
                 "copies", "temps", "pumps", "extra", "fought", "later",
                 "made", "mark", "fights", "fight_no", "fight_by", "swung",
                 "landed", "stopped", "at_most", "energy", "fields",
                 "against", "wins", "combos", "in_hand", "went", "endless",
                 "all_in", "approached", "did", "did_ever",
                 "clues")

    def __init__(self, head, hand, library):
        self.head, self.hand, self.library = head, hand, library
        self.graveyard, self.lands = [], 0
        self.held = []          # flash creatures its mana is up for
        self.drew = 0           # cards drawn since its last untap step,
        self.before = 0         # and between the two before that
        self.struck = ([], [])  # bodies that attacked, and that hit a player
        self.coloured = False   # `pod_colours`: what each land makes, and
        self.sources = []       # each mana of this turn
        self.pool = []
        self.listens = frozenset()      # `pod_events`: what its cards hear,
        self.fired = {}                 # how often this round, and what is
        self.owed = []                  # settled at the end of your turn
        self.onces = {}                 # which abilities worked this turn
        self.statics = False            # `pod_statics`: are they on, the
        self.tribe = ""                 # creature type it has most of, how
        self.worn = 0                   # often its Equipment moved, whether
        self.booted = False             # it gave haste this turn, lands
        self.dropped = 0                # played, and The One Ring's counters
        self.burdens = {}
        self.tricks = frozenset()       # `pod_tricks`: what is on, copies of
        self.copies = []                # cards (held), those that last a
        self.temps = []                 # turn, what lasts one, turns it has
        self.pumps = []                 # coming, whether it has attacked,
        self.extra = 0                  # mana of its next turn, and what its
        self.fought = False             # lands and rocks made in this one
        self.later = 0
        self.made = 0.0
        self.mark = ()          # whom its pings are for (`pod_tricks.feast`)
        self.fields = []        # the land cards on its battlefield, and
        self.against = {}       # whom each creature attacked (`pod_razing`)
        self.did = {}           # `pod_prices`: life gained, tokens made and
        self.did_ever = False   # attackers since its untap step, and the
        #                         city's blessing
        self.clues = 0          # Clue tokens it has not cracked
        self.energy = 0         # `pod_combats`: the phases it is owed, how
        CB.new_turn(self)       # many it had, who gave them; and of the last
        self.swung, self.landed, self.stopped = [], [], []   # one, who
        self.at_most = False    # attacked, dealt damage, was blocked, and
        #                         whether at the player with the most life
        # `pod_wins`: its deck's combos, the cards they want in hand; which
        self.combos, self.in_hand = (), ()
        W.new_turn(self)        # it tried this turn, has it a mana loop, is
        self.approached = False  # it going off, and Approach once cast


def on(cfg) -> bool:
    return True


def cards() -> list:
    if not _CARDS:
        from edhmc.decks._pod_decks import CARDS
        _CARDS.extend(Card(r) for r in CARDS)
    return _CARDS


# --------------------------------------------------------------------------
# Which deck
# --------------------------------------------------------------------------
def classes(bracket) -> dict:
    """The bracket's decks by ARCHETYPE, each a running table by how many
    decks the commander leads. `make_pod` rolls an archetype (it scales its
    rates); the deck must be one of that kind, so the lists
    are ranked and cut at `ARCHETYPE_WEIGHTS`: control has the most wraths,
    counterspells and removal; of the rest aggro has the most power of
    creatures that attack; of the rest combo the most tutors and drawn
    cards; the rest are midrange."""
    if bracket not in _CLASSES:
        from edhmc.decks._pod_decks import DECKS
        table, left = cards(), list(DECKS[bracket])
        total = sum(d[0] for d in left)

        def answers(d):
            return sum(table[c].kind in ("answer", "counter") for c in d[2])

        def power(d):
            return sum(table[c].body.power for c in d[2]
                       if table[c].body is not None
                       and not table[c].body.utility)

        def digs(d):
            return sum(e[0] in ("tutor", "topdeck", "draw", "loot")
                       for c in d[2]
                       if table[c].kind == "spell"
                       for e in table[c].effects.get("cast", ()))
        out = {None: OPP._running([(d[0], d) for d in left])}
        for arch, rank in (("control", answers), ("aggro", power),
                           ("combo", digs)):
            left.sort(key=lambda d: (-rank(d), d[1]))
            took, w = [], 0
            while left and w < OPP.ARCHETYPE_WEIGHTS[arch] * total:
                took.append(left.pop(0))
                w += took[-1][0]
            out[arch] = OPP._running([(d[0], d) for d in took])
        out["midrange"] = OPP._running([(d[0], d) for d in left])
        _CLASSES[bracket] = out
    return _CLASSES[bracket]


KIND = {"land": "land", "ramp": "ramp"}


def deal(cfg, seed, opps) -> None:
    """Before the game: each opponent's deck, shuffled, its mulligans taken
    (`opponents.opening_hand`), its commander, and its combos."""
    table = cards()
    for i, o in enumerate(opps):
        r = random.Random((seed * 1000003) ^ (0xDEC45 + 7919 * i))
        by = classes(o.bracket)
        _w, head, lst = OPP._weighted(by.get(o.archetype) or by[None], r)
        head = table[head]
        lib = [PP.LibCard(
            KIND.get(c.kind) or ("rock" if c.kind == "perm"
                                 and c.data[2] == "mana" else "other"), c)
               for c in (table[k] for k in lst)]
        tricks = TR.knobs(cfg)
        coloured = bool(OPP.pod_knob(cfg, "pod_coloured_mana"))
        hand, rest = OPP.opening_hand(r, lib, playable if coloured and (
            OPP.pod_knob(cfg, "pod_colour_mulligans")) else None)
        o.deck = Deck(head, [c.row for c in hand], [c.row for c in rest])
        o.deck.coloured, o.deck.tricks = coloured, tricks
        if OPP.pod_knob(cfg, "pod_event_triggers"):
            o.deck.listens = frozenset(w for k in lst for w in
                                       table[k].heard) | set(head.heard)
        o.deck.statics = bool(OPP.pod_knob(cfg, "pod_static_text"))
        o.deck.tribe = SX.tribe_of([table[k] for k in lst])
        o.commander = head.leader
        o.mana_rows = [OPP.PodMana(0.0, 0, 0.0, 0.0)]
        W.deal(o, [table[k] for k in lst])


def playable(hand) -> bool:
    """Do the lands of this opening hand cast one of its cheap cards? A hand
    with none cheap is judged by its lands' number alone."""
    pool = [c.row.makes or CO.COLOURLESS for c in hand if c == "land"]
    cheap = [c.row for c in hand if c != "land" and 0 < c.row.mv <= 3]
    return not cheap or any(CO.fits(pool, c.needs) for c in cheap)


# --------------------------------------------------------------------------
# Its zones
# --------------------------------------------------------------------------
def drop(where, card) -> bool:
    for k, c in enumerate(where):
        if c is card:
            del where[k]
            return True
    return False


def draw(g, o, n=1) -> None:
    """`o` draws `n` cards (121.2). From an empty library it loses
    (104.3c, 704.5b)."""
    d = o.deck
    for _ in range(int(n)):
        if not o.alive:
            return
        if not d.library:
            if W.empties(g, o):
                return
            g.m["pod_decked"] += 1
            o.life = 0.0
            OPP._check_eliminations(g)
            return
        d.hand.append(d.library.pop(0))
        d.drew += 1
        g.m["pod_cards_drawn"] += 1
        EV.tell(g, "draw", o)
        hook = getattr(g, "on_pod_draw", None)
        if hook is not None:
            hook(o)


def discard(g, o, n=1) -> int:
    """`o` discards `n` cards of its choice (701.8)."""
    d, done = o.deck, 0
    for _ in range(int(n)):
        if not d.hand:
            break
        card = worst(g, o)
        drop(d.hand, card)
        d.graveyard.append(card)
        done += 1
        EV.tell(g, "discard", o, EV.of_card(card))
        OPP.yard_hears(g, "card_binned", [card])
    g.m["pod_discards"] += done
    return done


def worst(g, o):
    """The card it needs least: a land past `RAMP_UNTIL`, then what costs
    more than it will have for turns, then the cheapest blank, its
    answers last."""
    d = o.deck
    have = d.lands + 2

    def key(c):
        if c.kind == "land":
            return (0 if d.lands >= RAMP_UNTIL else 5), 0
        if c.mv > have + 2:
            return 1, -c.mv
        if c.kind in ("finisher", "protect") or c.kind == "spell" \
                and not c.effects:
            return 2, c.mv
        if c.kind in ("answer", "counter"):
            return 6, c.mv
        return 4, c.mv
    return min(d.hand, key=key)


def put(g, o, card, zone) -> None:
    """A card on `o`'s side of the battlefield leaves it for the "hand",
    "graveyard" or "library" of its owner (108.3), or for "exile"."""
    if card.taken:
        TH.home(g, card, zone)
        return
    where = {"hand": o.deck.hand, "graveyard": o.deck.graveyard,
             "library": o.deck.library}.get(zone)
    if where is not None:
        where.append(card)


def to_hand(g, o, body) -> None:
    """A creature of `o`'s is returned to its hand; a token is gone (111.7), a
    commander in the command zone (903.9b)."""
    if body.card is not None and not body.cmdr:
        put(g, o, body.card, "hand")


def perm_left(g, o, p, fate) -> None:
    put(g, o, p.card, "graveyard" if fate == "dies" else fate)
    o.deck.burdens.pop(id(p.card), None)                 # its counters go
    if fate in ("dies", "graveyard") and p.card is not None:
        EV.tell(g, "dies", o, EV.of_card(p.card))        # Marionette Apprentice


def exiled(g, o, bodies) -> None:
    for b in bodies:
        if b.card is not None and b.card.taken:
            TH.home(g, b.card, "exile")


def take_lands(g, o, n) -> int:
    """Up to `n` lands leave its library, for the battlefield: with coloured
    mana, the first of those that help it most."""
    d, done = o.deck, 0
    while done < n:
        lands = [k for k, c in enumerate(d.library) if c.kind == "land"]
        if not lands:
            break
        at = lands[0]
        if d.coloured and len(lands) > 1:
            base, good = CO.standing(o), {}
            for k in lands:
                m = d.library[k].makes
                if m not in good:
                    good[m] = CO.worth_of_land(g, o, m, base)
            at = max(lands, key=lambda k: good[d.library[k].makes])
        d.fields.append(d.library.pop(at))
        d.sources.append(d.fields[-1].makes)
        done += 1
    return done


def forecast(g, o) -> float:
    """The creatures a pilot expects it to add in a later round: its mana's
    worth, and no more than the hand and draw of a deck with its share of
    them give."""
    d = o.deck
    share = sum(c.kind == "creature" for c in d.library) / max(
        1, len(d.library))
    return min(share * (1 + len(d.hand) / 3.0),
               (d.lands + rock_mana(o)) / OPP.REAL_BODY_MV)


# --------------------------------------------------------------------------
# What YOUR cards do to the pod's
# --------------------------------------------------------------------------
def they_draw(g, n, who=None) -> None:
    """"Each player draws", "you and that player each draw": the opponents'
    half. `who` names them, or every living one."""
    for o in OPP.living(g) if who is None else who:
        g.m["pod_cards_given"] += n
        draw(g, o, n)


def they_discard(g, n) -> None:
    for o in OPP.living(g):
        discard(g, o, n)


def they_wheel(g, n) -> None:
    """"Each player discards their hand, then draws `n`"."""
    for o in OPP.living(g):
        discard(g, o, len(o.deck.hand))
        draw(g, o, n)


def they_mill(g, n) -> dict:
    """The top `n` of each library into its graveyard: {seat: the cards}."""
    out = {}
    for i, o in enumerate(g.opponents):
        if o.alive:
            out[i], o.deck.library[:n] = o.deck.library[:n], []
            o.deck.graveyard += out[i]
    return out


def biggest_hand(g) -> int:
    """The cards in the fullest hand of the pod."""
    return max((len(o.deck.hand) for o in OPP.living(g)), default=0)


# --------------------------------------------------------------------------
# Its turn
# --------------------------------------------------------------------------
def untap(g, o) -> None:
    """502.3: every land and rock makes its mana again."""
    d = o.deck
    TR.phase_in(g, o)
    d.before, d.drew, d.struck = d.drew, 0, ([], [])
    d.fired, d.pumps, d.fought, d.did = {}, [], False, {}
    CB.new_turn(d)
    W.new_turn(d)
    d.booted, d.dropped = False, 0
    held, o.treasures = o.treasures, (min(o.treasures, max(0.0, o.mana_left))
                                      if OPP.TREASURE_KEPT else 0.0)
    EV.tell(g, "ysac", o, EV.Spell("A", token=True, kin=("treasure",)),
            int(held - o.treasures))
    rocks = rock_mana(o) - o.rocks_tapped
    o.rocks_tapped = 0.0
    lands = max(0.0, d.lands + o.gift_lands)
    o.mana_left = (max(0.0, lands + rocks) + o.treasures
                   + OPP.mana_creature_mana(g, o))
    d.made = o.mana_left - o.treasures
    o.mana_left, d.later = o.mana_left + d.later, 0          # Mana Drain
    if d.coloured:
        CO.untap(g, o, [b for b in OPP.pod_bodies(g, o) if b.mana])


def rock_mana(o) -> float:
    return float(sum(p.a for p in o.perms if p.role == "mana"))


def note_row(o, spare=None) -> None:
    """Its mana as `opponents.pod_mana_row`'s readers have it: this turn's
    row is the last one."""
    have = o.deck.lands + rock_mana(o)
    o.mana_rows.append(OPP.PodMana(
        float(o.deck.lands), sum(p.role == "mana" for p in o.perms), have,
        o.mana_left if spare is None else spare))


def draw_step(g, i) -> None:
    o = g.opponents[i]
    if o.alive and not SX.has(o, "nodraw"):              # Necropotence
        draw(g, o)


def main1(g, i) -> None:
    """Its land, its ramp, its planeswalkers."""
    o = g.opponents[i]
    if not o.alive:
        return
    OPP.GF.channel(g, i)                               # §0z368
    if not o.alive or OPP.game_over(g):
        return
    W.go(g, o)                          # with its land drop still to make
    if not o.alive or OPP.game_over(g):
        return
    play_lands(g, o)
    RZ.strip(g, i)                                     # §0z366
    if not o.alive or OPP.game_over(g):
        return
    ramp(g, o)
    W.go(g, o)                                         # §0z374
    if not o.alive or OPP.game_over(g):
        return
    note_row(o)
    walkers(g, o)
    TR.mana_abilities(g, o)


def play_lands(g, o) -> None:
    """As many as it has drops for (305.2, §0z360)."""
    d = o.deck
    while d.dropped < SX.land_drops(o) and o.alive and not OPP.game_over(g):
        land = land_to_play(g, o)
        if land is None:
            return
        if not drop(d.hand, land):
            g.m["pod_lands_not_from_hand"] += 1
            if drop(d.graveyard, land):
                EV.tell(g, "yleave", o, EV.of_card(land))
            else:
                drop(d.library, land)
        g.m["pod_extra_lands"] += d.dropped > 0
        d.dropped += 1
        land_enters(g, o, land)
        hook = getattr(g, "on_pod_land_played", None)    # §0z400
        if hook is not None and o.alive and not OPP.game_over(g):
            hook(o)


def land_enters(g, o, land, tapped=False) -> None:
    """A land card, taken from wherever it was, enters under its control.
    Untapped it may cost life, and a fetch land always does."""
    d = o.deck
    d.lands += 1
    d.sources.append(land.makes)
    d.fields.append(land)
    for _what, n, always in land.effects.get("play", ()):
        if always or not tapped and o.life - n >= PR.LIFE_KEPT:
            PR.lose(g, o, n)
        elif not always:
            tapped = True
    if not land.data and not tapped:
        o.mana_left += 1
        CO.add(o, land.makes)
    if o.alive and not OPP.game_over(g):
        EV.tell(g, "landfall", o)


def land_to_play(g, o):
    """The one that gives it the colours for most of its hand; of those, one
    that enters tapped on a turn an untapped one buys nothing."""
    lands = SX.lands_elsewhere(o) + [c for c in o.deck.hand
                                     if c.kind == "land"]
    if not lands:
        return None
    buys = any(c.mv == int(o.mana_left) + 1 for c in o.deck.hand
               if c.kind != "land")
    if o.deck.coloured:
        base = CO.standing(o)
        return min(lands, key=lambda c: (
            -CO.worth_of_land(g, o, c.makes, base), bool(c.data) == buys))
    return min(lands, key=lambda c: bool(c.data) == buys)


def ramp(g, o) -> None:
    """Rocks and land ramp first, the cheapest first, until it has
    `RAMP_UNTIL` mana; past that they are cast with what is left over
    (`main2`)."""
    d = o.deck
    while d.lands + rock_mana(o) < RAMP_UNTIL and o.alive:
        opts = [c for c in d.hand if is_ramp(c)
                and CO.can_pay(o, c)]
        if not opts:
            break
        cast(g, o, min(opts, key=lambda c: (c.mv, c.kind == "ramp")))
    if d.lands + rock_mana(o) < RAMP_UNTIL:
        for b in list(OPP.pod_bodies(g, o)):
            for _what, cost, n in (b.card.effects.get("sac", ())
                                   if b.card is not None else ()):
                if cost <= o.mana_left:             # Sakura-Tribe Elder
                    o.mana_left -= cost
                    fetch_lands(g, o, n)
                    kill_body(g, o, b)


def is_ramp(c) -> bool:
    return c.kind == "ramp" or c.kind == "perm" and (
        c.data[2] == "mana" or c.data[2] == "spent"
        and any(e[0] == "ramp" for e in c.effects.get("cast", ())))


def fetch_lands(g, o, n) -> None:
    """Lands from the library onto the battlefield, tapped."""
    n = take_lands(g, o, n)
    o.deck.lands += n
    g.m["pod_lands_fetched"] += n
    EV.tell(g, "landfall", o, n=n)


# What a card that does something again and again scores in the lists whose
# scores the owner's decks carry (`Card.threat`): 89 such cards of theirs are in
# the census, and the line through them is this (§0z353).
BUSY_THREAT, BUSY_THREAT_PER_MV, TOP_THREAT = 5.3, 0.38, 9.0
WORN_THREAT = 4.2               # Swiftfoot Boots and Lightning Greaves, theirs


def spell_threat(card) -> float:
    """How much another player wants this spell countered, on the scale the
    table reads yours by (`opponents.counter_threat`, 9 at most): its stand-in
    for a card with no score, and for one that keeps doing something what
    yours of that kind score."""
    out = card.mv * 0.5
    if card.body is not None:
        out = max(out, card.body.power * 0.8)
    if card.busy:
        out = max(out, BUSY_THREAT + BUSY_THREAT_PER_MV * card.mv)
    elif any(e[0] == "wear" and e[1] for e in card.statics):
        out = max(out, WORN_THREAT)
    return min(TOP_THREAT, out + 2.0 * (card.kind == "finisher"))


def rivals_counter(g, o, card) -> bool:
    """`o`'s spell is countered by another opponent (§0z353). A player with a
    counterspell answers whoever casts what it fears, by the rule it answers
    you by: `counter_threshold`, then how much it fears it."""
    threat = spell_threat(card)
    if not OPP.pod_knob(g.cfg, "pod_rivals_counter") or SX.sure(o, card):
        return False
    if threat < g.cfg.get("counter_threshold", 4.0):
        return False
    if not OPP.ST.rivals_stop(g, o, card.name, lambda r: threat, card.types):
        return False
    g.m["pod_countered_rival"] += 1
    return True


def cast(g, o, card, free=False) -> None:
    """`o` casts `card` from its hand and it resolves (601, 608). `free`: for
    nothing, its additional costs besides (118.9d)."""
    d = o.deck
    cost = 0 if free else SX.cost(o, card)
    g.m["pod_mana_saved"] += card.mv - cost
    if not drop(d.hand, card):
        g.m["pod_cast_off_library"] += drop(d.library, card)
    g.m["pod_hand_casts"] += 1
    what = {"creature": "body", "perm": "perm"}.get(card.kind, "spell")
    perm = None
    if card.kind == "perm":
        perm = PP.PodPerm(card.data)
        perm.card = card
        what = "rock" if perm.role == "mana" else "perm"
        g.m["pod_rocks_cast" if what == "rock" else "pod_perms_cast"] += 1
    if not free:
        CO.pay(o, card)
    if cost > 0:
        OPP.pod_spend(g, o, float(cost), what, piece=perm, card=card)
    else:
        OPP.pod_cast(g, o, what, perm, card)
    if card.asks:
        PR.pay_costs(g, o, card)
    x = 0
    if card.xbody and not free:
        x, o.mana_left = int(o.mana_left), 0.0
    EV.tell(g, "cast", o, EV.of_card(card))
    if OPP.game_over(g) or not o.alive:
        return
    if rivals_counter(g, o, card) or W.seen_coming(g, o, card):
        put(g, o, card, "graveyard")
        return
    if card.kind == "creature":
        n = x // card.xbody[0] * card.xbody[1] if card.xbody else 0
        enter(g, o, card, card.body._replace(
            power=card.body.power + n, toughness=card.body.toughness + n)
            if n else None)
    elif perm is not None and perm.role == "spent":           # one use
        put(g, o, card, "graveyard")
        trigger(g, o, card, "cast")
    elif perm is not None:
        perm_enters(g, o, card, perm)
    else:
        if not free and any(-1 in e[1:2]
                            for e in card.effects.get("cast", ())):
            x, o.mana_left = int(o.mana_left), 0.0
        if card.kind == "ramp":
            fetch_lands(g, o, card.data)
        put(g, o, card, "graveyard")
        trigger(g, o, card, "cast", x)
        W.resolved(g, o, card)


def perm_enters(g, o, card, perm) -> None:
    o.perms.append(perm)
    if perm.role == "mana":                    # 302.6 is a creature's rule
        o.mana_left += perm.a
        CO.add(o, card.makes or CO.ANY, perm.a)
    trigger(g, o, card, "etb")
    EV.tell(g, "enters", o, EV.of_card(card))


def warped(g, o, card) -> None:
    """Your CHAOS WARP took `card` (None: a token or a commander): "shuffles it
    into their library, then reveals the top card of their library. If it's a
    permanent card, they put it onto the battlefield" (§0z400: it went to the
    bottom, and nothing came back)."""
    from edhmc.engine import crn_randrange
    lib = o.deck.library
    if card is not None and drop(lib, card):
        lib.insert(crn_randrange(g, "warp", len(lib) + 1), card)
    if not lib:
        return
    top = lib[0]
    if top.kind == "land":
        lib.pop(0)
        land_enters(g, o, top)
    elif top.kind == "creature" or top.kind == "perm" and not top.asks:
        lib.pop(0)
        if top.kind == "creature":
            enter(g, o, top)
        else:
            perm = PP.PodPerm(top.data)
            perm.card = top
            if perm.role == "spent":
                put(g, o, top, "graveyard")
                return
            perm_enters(g, o, top, perm)
    else:
        return
    g.m["warp_gifts"] += 1


def cast_free(g, o, card) -> bool:
    """What a cascade found: cast for nothing if it would be of use (702.85a:
    it may). Was it?"""
    if card.kind in ("creature", "perm", "spell", "ramp"):
        if (card.kind != "creature" or lives(g, o, card)) and (
                not card.asks or PR.payable(o, card)):
            cast(g, o, card, free=True)
            return True
    elif card.kind == "answer":
        put(g, o, card, "graveyard")
        EV.tell(g, "cast", o, EV.of_card(card))
        free_answer(g, o, card.data, card)
        if not OPP.game_over(g) and o.alive:
            trigger(g, o, card, "cast")
        return True
    return False


def enter(g, o, card, body=None) -> None:
    """A creature card of `o`'s enters."""
    as_a = next((e for e in card.effects.get("etb", ()) if e[0] == "copy"),
                None) if card.tricky and body is None else None
    if as_a is not None and TR.has(o, "pod_copies"):
        card, body = CP.arrives_as(g, o, card, as_a) or (card, None)
    before = o.creatures
    bodies = OPP.pod_bodies(g, o)
    body = body or card.body._replace()             # an object of its own
    if card.taken:                            # another's, cast by `o` (108.3)
        body = body._replace(card=card)
    shift = PP.body_shift(g, o, card)
    if shift != OPP.NO_SHIFT:
        body = OPP._shift_body(o, body, shift)
    if body.toughness <= 0:                                # 704.5f
        put(g, o, card, "graveyard")
        return
    bodies.append(body)
    o.creatures += 1.0
    if SX.enters_tapped(g, o):
        TR.tap(o, len(bodies) - 1)
    if OPP.on_own_turn(g, o) and "haste" not in body.kw:
        o.sick.append(body)                                # 302.6
    OPP.bodies_entered(g, o, before)
    trigger(g, o, card, "etb")
    EV.tell(g, "enters", o, EV.of_card(card, power=body.power))


def lives(g, o, card) -> bool:
    return card.body.toughness + SX.shifted(
        o, card.body, PP.body_shift(g, o, card))[1] > 0


def options(g, o, mana) -> list:
    """The cards it would cast now for their own sake."""
    return [c for c in o.deck.hand + SX.top_spell(o)
            if (c.kind in ("creature", "perm", "spell", "ramp")
                 or c.kind == "finisher" and TR.another_turn(o, c))
            and CO.can_pay(o, c, mana)
            and not any(c is h for h in o.deck.held)
            and (c.kind != "creature" or lives(g, o, c) or c.xbody
                 and mana - SX.cost(o, c) >= 2 * c.xbody[0])
            and (c.kind != "spell" or TH.wanted(g, o, c))
            and (not c.tricky or TR.worth_casting(g, o, c))
            and not W.saved(g, o, c)]


def keep_up(g, o) -> float:
    """What it leaves untapped for your turn."""
    row = OPP.pod_mana_row(g, o)
    costs = [c.mv for c in o.deck.hand if c.kind == "counter"
             and not SX.free(o, c)] + TR.held_for(g, o)
    if not costs or row.sources < KEEP_UP_FROM \
            or SX.refreshes(o):
        return 0.0
    return float(min(costs))


def haste(g, o) -> None:
    """702.10b: what would attack this turn is cast before combat, what it
    borrows for the turn with it."""
    cost = OPP.commander_cost(g, o) or 0.0
    boots = SX.boots(o, o.mana_left - cost) if cost else None
    if cost and (boots is not None or SX.gives_haste(o, o.commander.card)) \
            and OPP.cast_pod_commander(g, o):
        g.m["pod_haste_casts"] += 1
        in_boots(g, o, boots, o.commander.card)
        if OPP.game_over(g) or not o.alive:
            return
    cost = OPP.commander_cost(g, o) or 0.0
    while True:
        fast = [c for c in options(g, o, o.mana_left - cost)
                if c.kind == "creature" and SX.gives_haste(o, c)
                or c.kind == "spell" and TH.borrows(c)]
        boots = SX.boots(o, o.mana_left - cost) if not fast else None
        if boots is not None:
            fast = [c for c in options(g, o, o.mana_left - cost
                                       - SX.wear(boots)[1])
                    if c.kind == "creature" and c.body.power > 1]
        if not fast:
            return
        card = max(fast, key=lambda c: c.mv)
        cast(g, o, card)
        in_boots(g, o, boots, card)
        g.m["pod_haste_casts"] += 1
        if OPP.game_over(g) or not o.alive:
            return


def in_boots(g, o, boots, card) -> None:
    """The creature `card` just became puts on Equipment that gives haste."""
    if boots is None or OPP.game_over(g):
        return
    o.deck.booted = True
    body = next((b for b in OPP.pod_bodies(g, o) if b.card is card), None)
    if (body is not None and any(p is boots for p in o.perms)
            and o.mana_left >= SX.wear(boots)[1]):      # a trigger spent it
        g.m["pod_booted"] += 1
        SX.put_on(g, o, boots, body, SX.wear(boots)[1])


def main2(g, o) -> None:
    """Its commander if it can, then the dearest card it can pay for, until it
    can pay for none. A flash creature is not cast but held, its mana with it
    (`flash_in`). What is left goes into abilities."""
    d = o.deck
    d.held = []
    keep = keep_up(g, o)
    if o.mana_left - keep >= (OPP.commander_cost(g, o) or 99):
        if "flash" in o.commander.kw:
            o.flash_commander = True
            keep += OPP.commander_cost(g, o)
        else:
            OPP.cast_pod_commander(g, o)
    while o.alive and not OPP.game_over(g):
        opts = [c for c in options(g, o, o.mana_left - keep)
                if not TH.borrows(c)]
        if not opts and TR.boost(g, o, keep):      # a ritual, and what for
            if OPP.commander_cost(g, o) and not o.flash_commander:
                OPP.cast_pod_commander(g, o)
            continue
        if not opts:
            break
        card = max(opts, key=lambda c: (bool(c.effects) or c.kind != "spell",
                                        c.mv))
        if card.kind == "creature" and "flash" in card.body.kw:
            d.held.append(card)
            keep += card.mv
            continue
        cast(g, o, card)
    if o.alive and not OPP.game_over(g):
        W.go(g, o)                                     # §0z374
    if o.alive and not OPP.game_over(g):
        play_lands(g, o)               # a drop that came with a card of now
        SX.dress(g, o, keep)
        SX.clamp(g, o, keep)
        TR.graze(g, o, keep)
    spend_abilities(g, o, keep)
    if o.alive and not OPP.game_over(g):
        TR.feast(g, o)


def flash_in(g, o, ambush=False) -> None:
    """`opponents.flash_in` with a hand: the creatures it held its mana for."""
    if o.alive and o.flash_commander and not (
            ambush and o.commander.utility) and OPP.cast_pod_commander(g, o):
        o.flash_commander = False
        g.m["pod_flash_casts"] += 1
        g.m["pod_flash_ambushes"] += int(ambush)
    for card in list(o.deck.held):
        if not o.alive or OPP.game_over(g):
            break
        if (not CO.can_pay(o, card) or (ambush and card.body.utility)
                or not any(card is c for c in o.deck.hand)):
            continue
        drop(o.deck.held, card)
        cast(g, o, card)
        g.m["pod_flash_casts"] += 1
        g.m["pod_flash_ambushes"] += int(ambush)
    if not ambush:
        o.deck.held, o.flash_commander = [], False


def cleanup(g, o) -> None:
    """The end step's triggers (513.1a), then 514."""
    end_step(g, o)
    if not OPP.game_over(g):
        cleanup_step(g, o)


def cleanup_step(g, o) -> None:
    """514, and all that is left of a turn that was ended (724.1d)."""
    over = len(o.deck.hand) - HAND_SIZE
    if o.alive and over > 0:
        discard(g, o, over)
    TH.end_of_turn(g, o)
    TR.end_of_turn(g, o)


# --------------------------------------------------------------------------
# Its answers. `a` is a card's "answer" data: (scope, fate, types, how many,
# toughness at most, mana value at least, overload cost)
# --------------------------------------------------------------------------
def rolls(g, i) -> tuple:
    from edhmc.engine import crn_random
    return tuple(crn_random(g, f"pod_hand{i}_{k}") for k in range(8))


def end_step(g, o) -> None:
    for x in list(OPP.pod_bodies(g, o)) + list(o.perms):
        if o.alive and x.card is not None and "end" in x.card.effects \
                and any(x is y for y in (*o.bodies, *o.perms)):
            trigger(g, o, x.card, "end")


def letters_of(g, p) -> str:
    """Your permanent's types, as it is now."""
    c = p.card
    return "".join(k for k, yes in (
        ("C", OPP.is_creature_now(g, p)), ("A", "Artifact" in c.types),
        ("E", "Enchantment" in c.types), ("P", "Planeswalker" in c.types))
        if yes)


def hits_yours(g, p, a) -> bool:
    if p.card.is_land and not OPP.is_creature_now(g, p) \
            and not any(p is q for q in OPP.animated_lands(g)):
        if "*" in a[2] and RZ.basic(p):
            return False                           # "nonbasic land"
        return RZ.chosen(g, p, a)                  # §0z366
    letters = letters_of(g, p) or ("C" if p.card.is_land else "")
    if len(a) > 7:
        thing = EV.yours(p)
        thing.types = letters
        if "C" in letters:
            thing.power = g.power_of(p)
        if not EV.fits(a[7], thing, None):
            return False
    return (bool(set(letters) & set(a[2])) and p.card.mv >= a[5]
            and ("C" not in letters or a[4] >= 99 or g.toughness_of(p)
                 - OPP.marked_on(g, p) <= a[4]))


def hits_body(g, b, a) -> bool:
    left = b.toughness - (OPP.marked_on(g, b) if a[4] < 99 else 0)
    return ("C" in a[2] and left <= a[4] and b.mv >= a[5]
            and (len(a) < 8 or EV.fits(a[7], EV.of_body(b), None))
            and not (a[1] == "destroy" and OPP.hardy_body(b)))


def hits_perm(p, a) -> bool:
    return (bool(set(p.types) & set(a[2])) and p.mv >= a[5]
            and (len(a) < 8 or EV.fits(a[7], EV.of_card(p.card), None))
            and not (a[1] == "destroy" and p.hardy))


def worth_of(x) -> float:
    """What a rival's body or permanent is worth an answer, in
    `opponents.threat_of`'s unit."""
    if isinstance(x, OPP.PodBody):
        busy = x.card is not None and x.card.busy
        return x.power * 0.8 + 2.0 * busy + 2.0 * x.cmdr
    return x.mv * 0.5 + 2.0 * (x.role in PP.ENGINES)


def ward_open(o, b, cost) -> bool:
    """Can and would `o` pay a rival creature's ward, (mana, life, another
    cost), on top of a spell that costs it `cost` (702.21a)? As
    `opponents.ward_payable` reads yours; no other cost is modelled."""
    return b.ward is None or (
        not b.ward[2] and b.ward[1] < o.life
        and b.ward[0] + cost <= o.mana_left + 1e-9)


def settle_ward(g, o, thing) -> None:
    """The spell is cast, the ward triggers, and `o` pays."""
    if not isinstance(thing, OPP.PodBody) or thing.ward is None:
        return
    mana, life, _other = thing.ward
    if mana:
        OPP.charge_ward(g, o, float(mana))
    if life:
        o.life -= life
        g.m["ward_life_paid"] += life
        OPP.lost_life(g, [(o, float(life))])


def best_of_rivals(g, o, a, source=None, cost=0):
    """(rival, its body or permanent, worth), the best this answer hits.
    `source`: the card it is, or whose ability; `cost`: what it still has to
    pay to cast it, before any ward."""
    out = (None, None, 0.0)
    source = CO.NOTHING if source is None else source.quality
    for r in OPP.living(g):
        if r is o:
            continue
        for x in [b for b in OPP.pod_bodies(g, r) if hits_body(g, b, a)
                  and "hexproof" not in b.kw and not CO.body_guarded(b, source)
                  and ward_open(o, b, cost)] + [
                p for p in r.perms if hits_perm(p, a)]:
            w = worth_of(x) + 6.0 * W.hot(g, r, x)     # §0z374
            if w > out[2]:
                out = (r, x, w)
        if "L" in a[2] and not a[5] and RZ.on(g) \
                and RZ.rival_land_worth(r) > out[2]:
            out = (r, RZ.LAND, RZ.rival_land_worth(r))
    return out


def best_of_yours(g, a, source=None) -> float:
    return max((OPP.threat_of(g, p) for p in OPP._spot_targets(g, a[2])
                if hits_yours(g, p, a) and aims(p, source)), default=0.0)


def aims(p, source) -> bool:
    """Your permanent has no protection from this card of theirs (702.16b)."""
    return source is None or not CO.guard_of_yours(p) & source.quality


def removal(g, i) -> None:
    """Main phase 1: its wraths, then its spot removal, each a card."""
    o = g.opponents[i]
    if not o.alive or o.yoke == "attack":           # Angelic Arbiter, §0z382
        return
    for card in [c for c in o.deck.hand if c.kind == "answer"]:
        a, x = PR.bound(o, card.data), 0
        if a[0] == "one" and a[6] and a[6] <= o.mana_left:
            a, cost = ("theirs",) + a[1:], a[6]        # overloaded
        elif a[0] in ("all", "theirs"):
            cost = SX.cost(o, card)
            a, x = PR.sized(g, o, card, a, o.mana_left - cost)
        else:
            continue
        if cost > o.mana_left + 1e-9 or not wrath_wanted(g, o, a) or (
                a[0] == card.data[0] and not CO.can_pay(o, card)):
            continue
        spend_answer(g, o, card, cost, "wipe")
        if x:
            PR.pay_x(g, o, card, x)
            if not o.alive or OPP.game_over(g):
                return
        sweep(g, o, a, rolls(g, i), card.name)
        trigger(g, o, card, "cast", max(0, a[4]) % 99)
        break
    for card in sorted((c for c in o.deck.hand if c.kind == "answer"
                        and c.data[0] in ("one", "edict")), key=lambda c: c.mv):
        if OPP.game_over(g) or not o.alive:
            return
        if not any(c is card for c in o.deck.hand):     # discarded since
            continue
        if CO.can_pay(o, card):
            answer(g, i, card)


def spend_answer(g, o, card, cost, what) -> None:
    gone = TR.pitch(g, o, card) if cost > 0 and not CO.can_pay(o, card) \
        else None
    drop(o.deck.hand, card)
    o.deck.graveyard.append(card)
    g.m[f"pod_answers_{what}"] += 1
    if gone is not None:
        TR.pay_pitch(g, o, card, gone)
        cost = 0
    elif cost <= card.mv:
        CO.pay(o, card)
    if cost > 0:
        OPP.pod_spend(g, o, float(cost), what, card=card)
    else:
        OPP.pod_cast(g, o, what, card=card)
    if card.asks:
        PR.pay_costs(g, o, card)
    EV.tell(g, "cast", o, EV.of_card(card))


def answer(g, i, card) -> None:
    """Its spot removal: at you or a rival, whoever `your_share` says, if
    something there is worth it (`pod_answer_bar`), else at the other. An
    instant with no good target waits when waiting costs no play."""
    o = g.opponents[i]
    a, x = PR.sized(g, o, card, PR.bound(o, card.data),
                    o.mana_left - SX.cost(o, card))
    kind = "spot" if "C" in a[2] else "ae"
    if a[0] == "edict":
        edict(g, o, card)
        return
    r = rolls(g, i)
    bar = float(g.cfg.get("pod_answer_bar", 3.0)) if a[2] != "L" else 1.0
    others = [x for j, x in enumerate(g.opponents) if j != i and x.alive]
    mine = best_of_yours(g, a, card)
    cost = SX.cost(o, card)
    rival, thing, theirs = best_of_rivals(g, o, a, card, cost)
    at_you = r[3] < OPP.your_share(g, o, others)
    if mine < bar and theirs < bar:
        return
    if (mine if at_you else theirs) < bar:
        at_you = not at_you
    if at_you:
        if card.instant and mine < g.cfg.get("held_answer_bar", 6.0) \
                and waits_free(g, o, card):
            g.m["answers_held"] += 1
            return
        if x:
            PR.pay_x(g, o, card, x)
        OPP._spot_at_you(g, r, opp=o, answer=(card, kind), text=a)
        return
    if x:
        PR.pay_x(g, o, card, x)
    spend_answer(g, o, card, cost, kind)
    settle_ward(g, o, thing)
    g.m["pod_answers_at_rival"] += 1
    if OPP.ST.rivals_stop(g, o, card.name,
                          lambda x: theirs if x is rival else 0.0):
        return
    if thing is not RZ.LAND and TR.spared(
            g, rival, thing, a[1], by=o):                       # 608.2b
        return
    power = OPP.GF.power_of(g, thing)
    take(g, rival, thing, a[1])
    OPP.GF.give(g, rival, card, power)                          # §0z368
    trigger(g, o, card, "cast")


def waits_free(g, o, card) -> bool:
    """With this card's mana kept up, does it still cast what it would?"""
    plan = max((c.mv for c in options(g, o, o.mana_left)), default=0)
    return plan <= o.mana_left - SX.cost(o, card)


def held_instants(g, o) -> list:
    """What it could answer you with now, off its own turn."""
    if SX.quiet(g, but=o):
        return []
    return [c for c in o.deck.hand if c.kind == "answer" and c.instant
            and c.data[0] == "one"
            and CO.can_pay(o, c)]


def held_window(g, i, when, pieces, seen) -> None:
    """`opponents.held_answer_window` for one opponent with a hand."""
    o = g.opponents[i]
    for card in sorted(held_instants(g, o), key=lambda c: c.mv):
        targets = [p for p in OPP._spot_targets(g, card.data[2])
                   if hits_yours(g, p, card.data) and aims(p, card)]
        bar = float(g.cfg.get("pod_answer_bar", 3.0))
        if when == "combo":
            targets = [p for p in targets if any(p is q for q in pieces)]
            bar = 0.0
        elif when == "combat":
            bar = g.cfg.get("held_answer_bar", 6.0)
            targets = [p for p in targets
                       if seen is not None and id(p) not in seen]
        targets = [p for p in targets if OPP.threat_of(g, p) >= bar]
        if not targets:
            continue
        g.m[f"answers_spent_{when}"] += 1
        OPP._spot_at_you(g, rolls(g, i), opp=o,
                         victim=max(targets, key=lambda p: OPP.threat_of(g, p)),
                         answer=(card, "spot" if "C" in card.data[2]
                                 else "ae"))
        return


def engine_body(g, b) -> bool:
    """Is this creature worth a card of yours for what its text does
    (§0z349)? One that does something every turn, attack or death."""
    return (b.card is not None and b.card.busy)


def take(g, r, thing, fate, by_you=False, thief=None) -> None:
    """A rival's body or permanent leaves by `fate`."""
    if thing is RZ.LAND:
        RZ.lose(g, r)
        return
    g.pod_worth_hit = thing.mv                        # "its mana value"
    if fate in TH.FATES:
        TH.from_rival(g, thief, r, thing, fate)
        return
    if not isinstance(thing, OPP.PodBody):
        if any(p is thing for p in r.perms):
            PP.leave(g, r, thing, fate)
            g.m["pod_perms_lost_to_pod"] += 1
        return
    g.m["pod_bodies_lost_to_pod"] += not by_you
    if fate in ("destroy", "dies"):
        kill_body(g, r, thing, destroy=fate == "destroy")
        return
    at = next((k for k, b in enumerate(OPP.pod_bodies(g, r)) if b is thing),
              None)
    if at is None:
        return
    OPP._body_leaves(r, at)
    if thing.card is not None and not thing.cmdr:
        put(g, r, thing.card, fate)


def kill_body(g, o, body, destroy=False) -> None:
    OPP.kill_pod_bodies(g, o, lambda b: b is body, destroy=destroy)


def edict(g, o, card=None) -> None:
    """"Each opponent sacrifices a creature": each its least."""
    mine = [p for p in g.board if OPP.is_creature_now(g, p)
            and not p.card.is_land]
    rivals = [r for r in OPP.living(g) if r is not o
              and OPP.pod_bodies(g, r)]
    if card is not None:
        if not mine and not rivals:
            return
        spend_answer(g, o, card, SX.cost(o, card), "spot")
    if mine and not OPP.phased_out(g):
        victim = min(mine, key=lambda p: OPP.threat_of(g, p))
        if OPP.sacrifice_yours(g, victim):
            g.m["edicts_suffered"] += 1
    for r in rivals:
        PP.sacrifice_body(g, r)
    if card is not None:
        trigger(g, o, card, "cast")


def board_weight(g, o, a) -> float:
    """What this wrath takes from opponent `o`, in power."""
    n = sum(b.power + 1 for b in OPP.pod_bodies(g, o) if hits_body(g, b, a))
    return n + sum(PP.worth(p.mv) for p in o.perms if hits_perm(p, a))


def your_weight(g, a) -> float:
    n = 0.0
    for p in g.board:
        if hits_yours(g, p, a):
            n += (g.power_of(p) + 1 if OPP.is_creature_now(g, p)
                  else 0.0 if p.is_token else PP.worth(p.card.mv))
    return n


def wrath_wanted(g, o, a) -> bool:
    if "L" in a[2] and "C" not in a[2]:
        return RZ.on(g) and RZ.ahead(g, o)             # Armageddon
    return wrath_margin(g, o, a) >= float(g.cfg.get("pod_wipe_margin", 8.0))


def wrath_margin(g, o, a) -> float:
    """What it takes from the strongest board against it, less its own."""
    against = max([your_weight(g, a)] + [
        board_weight(g, r, a) for r in OPP.living(g) if r is not o])
    own = 0.0 if a[0] == "theirs" else board_weight(g, o, a)
    return against - own


def sweep(g, o, a, r, name, spell=True) -> None:
    """A wrath of `o`'s resolves (`opponents.resolve_wrath`), or an ability
    that reads like one."""
    a = PR.sized(g, o, None, PR.bound(o, a), 5)[0]

    def boards():
        for x in g.opponents:
            if not x.alive or (a[0] == "theirs" and x is o):
                continue
            saved = None if x is o else TR.save(
                g, x, OPP.ST.board_stake(g, x), a[1], targeted=False,
                many=True, by=o)
            if x is not o and saved is None and "C" in a[2]:
                TR.cash_in(g, x, [b for b in OPP.pod_bodies(g, x)
                                  if hits_body(g, b, a)], a[1])
            if saved == "all":
                continue
            if "C" in a[2] and saved is None:
                OPP.kill_pod_bodies(g, x, lambda b: hits_body(g, b, a),
                                    exiled=a[1] in ("exile", "hand",
                                                    "library"),
                                    destroy=a[1] == "destroy")
                x.goaded_birds = 0.0
            for p in [p for p in x.perms if hits_perm(p, a)]:
                PP.leave(g, x, p, a[1])
            if tokens:
                OPP.rival_treasures_lost(g, x)
            if "L" in a[2] and RZ.on(g):
                RZ.lose(g, x, 99)
    tokens = "A" in a[2] and a[5] <= 0                       # §0z380
    OPP.resolve_wrath(g, o, r, a[1], boards=boards, spell=spell, name=name,
                      yours=lambda p: hits_yours(g, p, a), tokens=tokens)


# --------------------------------------------------------------------------
# Counterspells
# --------------------------------------------------------------------------
def counter_for(o, creature=False, instant=False, enchantment=False,
                g=None, stake=0.0):
    """The cheapest counterspell in its hand that hits this spell and that it
    can pay for, in cards when the spell is worth it (`stake`)."""
    fits = [c for c in o.deck.hand if c.kind == "counter"
            and (CO.can_pay(o, c) or stake >= TR.PITCH_FOR
                 and TR.pitch(g, o, c) is not None)
            and (c.data == "spell"
                 or c.data == "noncreature" and not creature
                 or c.data == "instant_sorcery" and instant
                 or c.data == "enchantment_instant_sorcery"
                 and (instant or enchantment))]
    return min(fits, key=lambda c: (SX.cost(o, c), c.mv)) if fits else None


# --------------------------------------------------------------------------
# What a card's text does
# --------------------------------------------------------------------------
def trigger(g, o, card, when, x=0) -> None:
    """The effects `card` has at `when`, in the order it prints them."""
    todo = card.effects.get(when)
    if not todo or EV.used_up(g, o, card):
        return
    n = SX.times(o, card, when) if when != "cast" else 1
    g.m["pod_triggers_again"] += n - 1
    heard, g.pod_heard = getattr(g, "pod_heard", None), None
    try:
        for e in todo * n:
            if OPP.game_over(g) or not o.alive:
                return
            g.m[f"pod_text_{when}"] += 1
            resolve(g, o, e, x, card)
    finally:
        g.pod_heard = heard


def resolve(g, o, e, x=0, card=None) -> None:
    what, n = e[0], e[1]
    if n == -1 or n == EV.AMOUNT:
        n = x
    if what in PR.WORDS:
        PR.resolve(g, o, (what, n) + tuple(e[2:]), x, card)
        return
    if what in TR.WORDS:
        if TR.has(o, TR.WORDS[what]):
            TR.resolve(g, o, (what, n) + tuple(e[2:]), x, card)
        return
    if what == "draw":
        draw(g, o, n * SX.drawn(o))
    elif what == "loot":
        draw(g, o, n)
        discard(g, o, n)
    elif what == "burden":
        burden(g, o, card)
    elif what == "treasure":
        treasure(g, o, n)
    elif what == "token":
        if e[3] > 0 and n > 0:
            OPP.pod_token(g, o, "Token", e[2], e[3], e[4], SX.tokens(g, o, n),
                          kin=e[5] if len(e) > 5 else ())
    elif what == "drain":
        PP._drain(g, o, n)
    elif what in ("ping", "hurt"):
        burn = what == "ping"                      # "hurt" is life lost
        ping(g, o, n * (SX.doubling(o, combat=False) if burn else 1),
             card if burn else None)
    elif what == "life":
        OPP.pod_gain_life(g, o, n, "text_life")
    elif what == "tutor":
        tutor(g, o, card)
    elif what == "ramp":
        fetch_lands(g, o, n)
    elif what == "grow":
        grow(g, o, card, n)
    elif what == "recur":
        recur(g, o, n, e[2] if len(e) > 2 else 99)
    elif what == "discard":
        for r in OPP.living(g):
            if r is not o:
                discard(g, r, n)
        you_discard(g, n)
    elif what == "wheel":
        wheel(g, n)
    elif what == "answer":
        free_answer(g, o, e[1:], card)
    elif what == "steal":
        types, forever, how_many = e[1:]
        fate = "steal" if forever else "borrow"
        if how_many == "all":
            TH.many(g, o, types, fate)
        else:
            free_answer(g, o, ("one", fate, types, 1, 99, 0, 0), card)


def burden(g, o, card) -> None:
    """The One Ring: its counters' life at upkeep, then one more counter and a
    card for each. Left untapped when the life runs low."""
    n = o.deck.burdens.get(id(card), 0)
    if n:
        ping_player(g, o, o, n)
        if not o.alive or OPP.game_over(g):
            return
    if o.life > 3 * (n + 1):
        n = o.deck.burdens[id(card)] = n + 1
        draw(g, o, n)


def treasure(g, o, n) -> None:
    n = SX.tokens(g, o, n, treasure=True)
    o.treasures += n
    o.mana_left += n
    g.m["pod_perm_treasures"] += n
    PR.did(o, "toked", n)
    hook = getattr(g, "pod_tokens_enter", None)
    if hook is not None:
        hook("Treasure", n)
    EV.tell(g, "enters", o, EV.Spell("A", token=True, kin=("treasure",)), n)


def ping(g, o, n, card=None) -> None:
    """One player loses `n`: you or a rival, by your share of its attention.
    `card`: what deals it, when it is damage."""
    if o.deck.mark:
        ping_player(g, o, o.deck.mark[0], n, card)
        return
    i = next(k for k, x in enumerate(g.opponents) if x is o)
    others = [x for x in g.opponents if x is not o and x.alive]
    if rolls(g, i)[3] < OPP.your_share(g, o, others) or not others:
        ping_player(g, o, None, n, card)
        return
    ping_player(g, o, min(others, key=lambda x: x.life), n, card)


def ping_player(g, o, r, n, card=None) -> None:
    """Rival `r`, or you (None), loses `n` to a permanent of `o`'s. `card`
    deals it, when it is DAMAGE (§0z400): Angel of Suffering mills it instead,
    and Serra's Emissary stops a creature's."""
    if r is None:
        if OPP.phased_out(g):
            g.m["teferi_spared"] += 1
            return
        if card is not None:
            from edhmc.engine import damage_you
            if card.kind == "creature" and OPP.protected_from_creatures(g):
                return
            n = damage_you(g, n)
        g.your_life -= n
        g.m["pod_perm_drained_you"] += n
        return
    loss = OPP.life_loss(r, n)
    r.life -= loss
    OPP._check_eliminations(g)
    OPP.lost_life(g, [(r, loss)])


def tutor(g, o, by=None) -> None:
    """The card found goes to its hand."""
    card = sought(g, o, by)
    if card is not None:
        drop(o.deck.library, card)
        o.deck.hand.append(card)
        g.m["pod_tutored"] += 1


def sought(g, o, by=None):
    """`by`, the card that searches: it finds what its text lets it, first the
    card a winning combo lacks (§0z374)."""
    d = o.deck
    most = d.lands + rock_mana(o) + 1
    reach = W.reach_of(by)
    card = W.missing_one(g, o, reach)
    if card is None:
        fits = [c for c in d.library if W.finds(reach, c)
                and (c.kind == "land") == (reach[0] == "?")]
        card = max((c for c in fits if c.kind == "land" or c.mv <= most
                    and (c.effects or c.kind in ("creature", "answer",
                                                 "counter"))),
                   key=lambda c: c.mv, default=None)
    return card


def grow(g, o, card, n) -> None:
    """+1/+1 counters on the creature that has this text."""
    n = SX.counters(g, o, n)
    for k, b in enumerate(OPP.pod_bodies(g, o)):
        if card is not None and b.card is card:
            bigger(g, o, k, n)
            return


def bigger(g, o, k, n) -> None:
    """`n` +1/+1 counters on its body `k`."""
    b = o.bodies[k]
    old = getattr(o, "pt_base", {}).pop(id(b), None)
    new = b._replace(power=b.power + n, toughness=b.toughness + n)
    if old is not None:
        base = old[1]
        o.pt_base[id(new)] = (new, base._replace(
            power=base.power + n, toughness=base.toughness + n))
    OPP.same_body(o, k, new)
    if n > 0:
        EV.tell(g, "ycount", o, EV.of_body(new), amount=n)


def recur(g, o, to_play, most=99) -> None:
    """`most`: the mana value it is limited to."""
    fits = [c for c in o.deck.graveyard if c.body is not None and c.mv <= most
            and (not to_play or lives(g, o, c))]
    if not fits:
        return
    card = max(fits, key=lambda c: c.mv)
    drop(o.deck.graveyard, card)
    g.m["pod_recurred"] += 1
    g.pod_worth_hit = card.mv
    EV.tell(g, "yleave", o, EV.of_card(card))
    if to_play:
        enter(g, o, card)
    else:
        o.deck.hand.append(card)


def you_discard(g, n) -> None:
    from edhmc.engine import put_discarded, want_order
    for _ in range(n):
        if not g.hand:
            return
        card = want_order(g, list(g.hand))[-1]
        g.hand.remove(card)
        put_discarded(g, card)                        # Necropotence, §0z400
        g.m["you_discarded_to_pod"] += 1
        EV.tell(g, "discard", None, EV.of_yours(card))
        OPP.yard_hears(g, "card_binned", [card])


def wheel(g, n) -> None:
    """Each player discards their hand and draws `n`: seven, as "most" as
    anybody discarded, their "own" number, or one "less"."""
    from edhmc.engine import put_discarded
    had = {id(r): len(r.deck.hand) for r in OPP.living(g)}
    had[None] = len(g.hand)

    def count(who):
        return (max(had.values()) if n == "most" else had[who]
                if n == "own" else max(0, had[who] - 1) if n == "less" else n)
    for r in OPP.living(g):
        discard(g, r, len(r.deck.hand))
        draw(g, r, count(id(r)))
    hand, n_you = list(g.hand), count(None)
    g.hand.clear()
    for c in hand:
        put_discarded(g, c)
    OPP.yard_hears(g, "card_binned", hand)
    g.draw(n_you)
    g.m["pod_wheels"] += 1


def free_answer(g, o, a, card=None) -> None:
    """An answer that is an ability: it costs nothing more, so anything it
    hits will do, the best first. Damage with no creature to kill goes at a
    player."""
    i = next(k for k, x in enumerate(g.opponents) if x is o)
    if a[0] == "edict":
        edict(g, o)
        return
    r = rolls(g, i)
    a = PR.bound(o, a)
    if a[0] != "one":
        if wrath_wanted(g, o, a) or a[0] == "theirs":
            sweep(g, o, a, r, "an ability", spell=False)
        return
    others = [x for x in g.opponents if x is not o and x.alive]
    mine = best_of_yours(g, a, card)
    rival, thing, theirs = best_of_rivals(g, o, a, card)
    at_you = r[3] < OPP.your_share(g, o, others)
    if (mine if at_you else theirs) <= 0:
        at_you = not at_you
    if at_you and mine > 0:
        OPP._spot_at_you(g, r, opp=o, answer=(a, "ability"), source=card)
    elif not at_you and theirs > 0:
        settle_ward(g, o, thing)
        if thing is not RZ.LAND and TR.spared(g, rival, thing, a[1], by=o):
            return
        power = OPP.GF.power_of(g, thing)
        take(g, rival, thing, a[1], thief=o)
        OPP.GF.give(g, rival, card, power)                      # §0z368
    elif a[1] == "destroy" and a[4] < 99:
        ping(g, o, max(1, a[4]), card)


def has_text(g, p) -> bool:
    """Does what this permanent does come from its text, not its role?"""
    return bool(p.card.effects)


def upkeep(g, i) -> None:
    """What its creatures and permanents do once a turn of its."""
    o = g.opponents[i]
    W.upkeep(g, o)                                     # §0z374
    for b in list(OPP.pod_bodies(g, o)):
        if b.card is not None:
            trigger(g, o, b.card, "turn")
            once_a_turn(g, o, b.card)
    for p in list(o.perms):
        if any(p is q for q in o.perms):
            trigger(g, o, p.card, "turn")
            once_a_turn(g, o, p.card)


def once_a_turn(g, o, card) -> None:
    """The pod before §0z357: what an ability hears happened once, unpaid."""
    if card.heard and not OPP.pod_knob(
            g.cfg, "pod_event_triggers"):
        for told in card.heard.values():
            for e, *_what in told:
                if OPP.game_over(g) or not o.alive:
                    return
                g.m["pod_text_turn"] += 1
                resolve(g, o, e, 0, card)


def walkers(g, o) -> None:
    """One loyalty ability each (606.3): the dearest it can pay with something
    to hit, else what adds most."""
    for p in [p for p in o.perms if p.role == "walker"]:
        best, key = None, None
        for e in p.card.effects.get("walker", ()):
            what, cost = e[0], e[1]
            if cost < 0 and p.a + cost < 0:
                continue
            if what in ("answer", "steal"):
                a = PR.bound(o, e[2:]) if what == "answer" else (
                    "one", "steal", e[2], 1, 99, 0, 0)
                if a[0] == "one" and max(best_of_yours(g, a),
                                         best_of_rivals(g, o, a)[2]) < 4.0:
                    continue
                if a[0] == "all" and not wrath_wanted(g, o, a):
                    continue
            elif cost < 0 and what in ("life", "draw") and p.a + cost < 1:
                continue
            k = (what in ("answer", "steal"), cost)
            if key is None or k > key:
                best, key = e, k
        if best is None:
            p.a += 1
            continue
        p.a += best[1]
        g.m["pod_walker_uses"] += 1
        resolve(g, o, (best[0],) + tuple(best[2:]), 0, p.card)
        if p.a <= 0 and any(p is q for q in o.perms):
            PP.leave(g, o, p, "dies")
        if OPP.game_over(g) or not o.alive:
            return


def spend_abilities(g, o, keep) -> None:
    """Main phase 2's last mana: each ability that costs mana once, the
    dearest first."""
    have = [(e, b.card) for b in list(OPP.pod_bodies(g, o))
            if b.card is not None
            for e in b.card.effects.get("act", ())]
    have += [(e, p.card) for p in o.perms
             for e in p.card.effects.get("act", ())]
    for e, card in sorted(have, key=lambda t: -t[0][1]):
        if OPP.game_over(g) or not o.alive:
            return
        for _ in range(W.PLENTY if o.deck.endless else 1):
            if e[0] == "if" and not PR.might(g, o, e[2], card):
                break
            if e[0] == "if" and any(x[0] == "lose" and o.life - x[1]
                                    < PR.LIFE_KEPT for x in e[3]):
                break
            if e[1] > o.mana_left - keep or OPP.game_over(g) or (
                    e[0] == "draw" and len(o.deck.library) < 3):
                break
            o.mana_left -= e[1]
            g.m["pod_text_act"] += 1
            resolve(g, o, (e[0],) + tuple(e[2:]), 0, card)
    PR.crack(g, o, keep)


def fought(o, bodies, ks, hit, most=False, who=None) -> None:
    """Combat: bodies `ks` attacked and `hit` of them dealt a player damage:
    `who`, a rival or the game itself for you; `most`, one with the most
    life."""
    d = o.deck
    if d is not None:
        d.struck[0].extend(bodies[k] for k in ks)
        d.struck[1].extend(bodies[k] for k in hit)
        d.stopped.extend(bodies[k] for k in ks if k not in hit)
        d.at_most = d.at_most or most
        for k in ks:
            if bodies[k].card is not None:
                d.against.setdefault(id(bodies[k].card), []).append(who)


def after_combat(g, o) -> None:
    """Their "whenever this attacks" and "deals combat damage" abilities. Read
    once the damage is dealt, so what one kills has blocked: a floor."""
    o.deck.fought = True
    attacked, hit = o.deck.struck
    o.deck.struck = ([], [])
    o.deck.swung, o.deck.landed = attacked, hit
    if attacked:
        PR.did(o, "attacked", len(attacked))
        EV.tell(g, "swing", o)
        went = {id(b.card) for b in attacked if b.card is not None}
        for p in list(o.perms):                      # Genji Glove
            if p.role == "equip" and p.on is not None and id(
                    p.on.card) in went and "attack" in p.card.effects:
                trigger(g, o, p.card, "attack")
    for b in attacked:
        EV.tell(g, "attacks", o, EV.of_body(b))
    for b in attacked:
        if b.card is not None:
            trigger(g, o, b.card, "attack")
    for b in hit:
        if b.card is not None:
            trigger(g, o, b.card, "hit")
    for b in hit:                          # Toski, Professional Face-Breaker
        EV.tell(g, "hits", o, EV.of_body(b))
    if hit:
        went = {id(b.card) for b in hit if b.card is not None}
        for p in list(o.perms):
            if p.role not in ("equip", "aura") or p.on is not None and (
                    id(p.on.card) in went if p.on.card is not None else
                    any(b.card is None for b in hit)):
                trigger(g, o, p.card, "hit")
    o.deck.against = {}


def died(g, o, dead) -> None:
    """Creatures of `o`'s died: into the graveyard, then the triggers."""
    for b in dead:
        if b.card is not None and not b.cmdr:                  # 903.9a
            put(g, o, b.card, "graveyard")
    if getattr(g, "deaths_waiting", None) is not None:
        g.deaths_waiting.append((death_triggers, (g, o, list(dead))))
    else:
        death_triggers(g, o, dead)


def death_triggers(g, o, dead) -> None:
    """Each one's own, then what the ones left have to say about it (603.10a:
    those that died with it say it too)."""
    for b in dead:
        if b.card is not None:
            trigger(g, o, b.card, "dies")
        for p in [p for p in o.perms if p.on is b]:        # Skullclamp
            trigger(g, o, p.card, "worn")
        EV.tell(g, "dies", o, EV.of_body(b))
        for w in list(OPP.pod_bodies(g, o)) + [b]:
            if w.card is not None and "death" in w.card.effects:
                trigger(g, o, w.card, "death")
        for p in list(o.perms):
            trigger(g, o, p.card, "death")
        if OPP.game_over(g):
            return
