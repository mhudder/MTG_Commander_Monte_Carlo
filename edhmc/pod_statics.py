"""WHAT THE POD'S CARDS DO JUST BY BEING THERE (queue item 62, §0z360).

The static abilities of an opponent's creatures and permanents, as the census
reads them (`tools.pod_deck_statics.statics_of` lists them all): lords and team
keywords, what an Equipment grants, spells that cost less, extra land drops,
playing off the library or out of the graveyard, twice the tokens, counters or
triggers, "your opponents can't cast spells during your turn", "can't be
countered". `pod_static_text` False is the pod before: cards with no effect.

A LORD changes its creatures' bodies the way your Elesh Norn does (`Shift`,
`opponents._shift_body`): when what is on the battlefield changes, every body
is read again from what it was (611.3a).

THE JUDGEMENTS. "The chosen type" is the creature type its deck has most of.
Haste from an Equipment is for the creature cast this turn, one a turn; what
protects is on the commander, else on the best creature. A price of life for a
card off the library (Bolas's Citadel) is paid in mana.
"""
from collections import Counter, namedtuple

import edhmc.opponents as OPP
import edhmc.pod_events as EV

Shift = namedtuple("Shift", "dp dt rules", defaults=(0, 0, ()))
# The ones that make a card feared as one that keeps doing something is
# (`pod_decks.spell_threat`): the owner's lists score 25 such cards 6.4 on
# average, the line says 6.6. What an Equipment grants is worth less to them.
BUSY = frozenset({"lord", "less", "lands", "play", "top", "tokens", "treasure",
                  "counters", "again", "quiet", "clamp", "dorks",
                  "taplands", "untaps", "double", "many", "quest",
                  "twofold", "moredraw"})
CLAMPS = 3                     # creatures killed for cards, a turn


def of(o) -> list:
    """[(the ability, its card)] of what is on `o`'s battlefield."""
    if not o.deck.statics:
        return []
    return [(s, x.card) for x in (*o.perms, *o.bodies)
            if x.card is not None and x.card.statics for s in x.card.statics]


def has(o, what) -> bool:
    return any(s[0] == what for s, _c in of(o))


def tribe_of(cards) -> str:
    n = Counter(k for c in cards if "C" in c.types for k in c.kin if k != "*")
    return min(n, key=lambda k: (-n[k], k)) if n else ""


# --------------------------------------------------------------------------
# Its creatures
# --------------------------------------------------------------------------
def rules(o, g=None, extra=None) -> tuple:
    """What changes its bodies: (filter, power, toughness, keywords, the card
    that says "other"); what they count, for the ones whose size it is; what
    lasts this turn; and when its Equipment last moved. `extra`: a card that
    is about to be there."""
    here = of(o)
    out = [(s[4], s[1], s[2], s[3], c if s[5] else None)
           for s, c in here if s[0] == "lord"]
    for s, c in here:
        if s[0] == "many":                  # +1/+1 for each: Jodah, Coat of Arms
            n = max(0, count(o, s[2]) - s[3])
            out.append((s[1], n, n, (), None))
        elif s[0] == "quest" and o.deck.burdens.get(id(c), 0) >= s[1]:
            out.append((s[4], s[2], s[3], (), None))       # Beastmaster Ascension
        elif s[0] == "twofold":
            out.append(("twofold",))                       # Unnatural Growth
    if "pod_more_statics" in o.deck.tricks:
        if extra is not None and extra.statics:
            here = here + [(s, extra) for s in extra.statics]
        out += dict.fromkeys(("count", s[1], s[2], c if s[2] else None, count(
            o, s[1], s[2], c, g=g, extra=extra))
            for s, c in here if s[0] == "size")
    if o.deck.pumps:
        out += o.deck.pumps
    if out or (o.deck.worn):
        out.append(("worn", o.deck.worn))
    return tuple(out)


def shifted(o, base, shift, worn=()) -> tuple:
    """(power, toughness, keywords) that `shift` gives the body `base`."""
    dp, dt, kws = shift[0], shift[1], set(worn)
    thing = None
    for r in shift[2] if len(shift) > 2 else ():
        if r[0] == "worn" or r[0] == "twofold":
            continue
        if r[0] == "count":
            for s in base.card.statics if base.card is not None else ():
                if s[0] == "size" and s[1:3] == r[1:3] and (
                        r[3] is None or r[3] is base.card):
                    was = base.card.body if s[7] else None
                    dp += s[3] * (r[4] * s[5] - (was.power if was else 0))
                    dt += s[4] * (r[4] * s[6] - (was.toughness if was else 0))
            continue
        if r[0] == "pump":                          # until end of turn
            _p, p, t, given, whom, target = r
            if whom in ("one", "self"):
                if base.card is not target:
                    continue
            elif whom == "those":                   # your -X/-X, §0z402
                if not any(base is b or b.card is not None
                           and base.card is b.card for b in target):
                    continue
            elif whom not in ("creature", "attackers"):
                thing = thing or EV.of_body(base)
                if not EV.fits(whom, thing, o):
                    continue
            dp, dt = dp + p, dt + t
            kws.update(given)
            continue
        thing = thing or EV.of_body(base)
        if (r[4] is None or base.card is not r[4]) and EV.fits(r[0], thing, o):
            dp, dt = dp + r[1], dt + r[2]
            kws.update(r[3])
    if any(r[0] == "twofold" for r in (shift[2] if len(shift) > 2 else ())):
        dp, dt = 2 * dp + base.power, 2 * dt + base.toughness
    return dp, dt, kws


def count(o, what, other=False, card=None, fight=(), g=None,
          extra=None) -> int:
    """How many of what a card's text counts there are now
    (`tools.pod_deck_tricks.count_of`). `other`: not `card` itself. `fight`:
    the attacking creatures. `extra`: a card about to enter."""
    d = o.deck
    if what == "hand":
        return len(d.hand)
    if what == "lands":
        return d.lands
    if what == "yard":
        return len(d.graveyard)
    if what == "dead":
        return sum(c.body is not None for c in d.graveyard)
    if what == "spells":
        return sum(bool(set("IS") & set(c.types)) for c in d.graveyard)
    if what in ("alldead", "allcards"):
        n = sum(what == "allcards" or c.body is not None for r in (
            g.opponents if g is not None else [o])
                for c in r.deck.graveyard)
        return n + (sum(what == "allcards" or c.is_creature
                        for c in g.graveyard) if g is not None else 0)
    if what == "power":
        return max((b.power for b in o.bodies), default=0)
    if what.startswith("attacking:"):
        return sum(EV.fits(what[10:], EV.of_body(b), o) for b in fight
                   if not other or b.card is None or b.card is not card)
    things = [EV.of_body(b) for b in o.bodies] + [
        EV.of_card(p.card) for p in o.perms if p.card is not None]
    if extra is not None:
        things.append(EV.of_card(extra))
    if what == "colours":
        mask = 0
        for s in things:
            mask |= s.colours
        return (mask & 31).bit_count()
    return sum(EV.fits(what, s, o) for s in things
               if not other or s.card is None or s.card is not card)


def shrunk(g, o) -> bool:
    """704.5f: a creature whose toughness fell to nothing. True: one died."""
    if any(b.toughness <= 0 for b in OPP.pod_bodies(g, o)):
        OPP.kill_pod_bodies(g, o, lambda b: b.toughness <= 0)
        return True
    return False


def worn_by(o) -> dict:
    """{id of a body: the keywords its Equipment and Auras give it}."""
    out = {}
    if o.deck.statics:
        for p in o.perms:
            if p.on is not None and p.card is not None:
                for s in p.card.statics:
                    if s[0] == "wear":
                        out[id(p.on)] = out.get(id(p.on), ()) + s[1]
    return out


def wear(p):
    """(keywords, equip cost) of a permanent that grants some, or None."""
    return next((s[1:] for s in (p.card.statics if p.card is not None else ())
                 if s[0] == "wear"), None)


def put_on(g, o, p, body, cost) -> None:
    o.mana_left -= cost
    p.on = body
    o.deck.worn += 1
    g.m["pod_attached"] += 1
    if "haste" in wear(p)[0]:
        o.sick[:] = [b for b in o.sick if b is not body]
    OPP.pod_bodies(g, o)                       # read again, with it on


def gives_haste(o, card) -> bool:
    """Would a creature card of its enter with haste (702.10)?"""
    return "haste" in card.body.kw or "haste" in shifted(
        o, card.body, Shift(rules=rules(o)))[2]


def boots(o, spare):
    """An Equipment that gives haste, its cost paid out of `spare`."""
    if not o.deck.statics or o.deck.booted:
        return None
    return next((p for p in o.perms if p.role == "equip" and wear(p)
                 and "haste" in wear(p)[0] and wear(p)[1] <= spare), None)


def dress(g, o, keep) -> None:
    """Main phase 2: what grants a keyword goes on its commander, else on its
    best creature."""
    if not o.deck.statics:
        return
    for p in list(o.perms):
        w = wear(p) if p.role in ("equip", "aura") else None
        if w is None or not w[0]:
            continue
        bodies = OPP.pod_bodies(g, o)
        if not bodies or (p.role == "aura" and p.on is not None):
            continue
        best = max(bodies, key=lambda b: (b.cmdr, b.mv, b.power))
        cost = w[1] if p.role == "equip" else 0
        if best is not p.on and cost <= o.mana_left - keep:
            put_on(g, o, p, best, cost)


def clamp(g, o, keep) -> None:
    """Skullclamp: {1} and a 1-toughness token are two cards."""
    from edhmc import pod_decks as PD
    p = next((p for p in o.perms if p.card is not None
              and any(s[0] == "clamp" for s in p.card.statics)), None)
    if p is None or not o.deck.statics:
        return
    for _ in range(CLAMPS):
        food = next((b for b in OPP.pod_bodies(g, o) if b.card is None
                     and b.toughness <= 1 and b.power <= 1), None)
        if food is None or o.mana_left - keep < 1 or OPP.game_over(g):
            return
        o.mana_left -= 1
        p.on = food
        g.m["pod_clamped"] += 1
        PD.kill_body(g, o, food)


# --------------------------------------------------------------------------
# Its spells and lands
# --------------------------------------------------------------------------
def cost(o, card) -> int:
    """601.2f: its mana value less what makes it cheaper, the coloured part
    never. Nothing at all for a spell that is free while it has a commander
    out."""
    if free(o, card):
        return 0
    less = [s for s, _c in of(o) if s[0] == "less"]
    if not less:
        return card.mv
    spell = EV.of_card(card)
    n = sum(s[1] for s in less if EV.fits(s[2], spell, o))
    return max(min(card.mv, len(card.pips)), card.mv - n)


def free(o, card) -> bool:
    """"If you control a commander, you may cast this spell without paying
    its mana cost." """
    return (bool(card.statics)
            and any(s[0] == "free" and s[1] == "commander"
                    for s in card.statics)
            and "pod_free_spells" in o.deck.tricks
            and any(b.cmdr for b in o.bodies))


def land_drops(o) -> int:
    return 1 + sum(s[1] for s, _c in of(o) if s[0] == "lands")


def lands_elsewhere(o) -> list:
    """Lands it may play that are not in its hand."""
    where = {s[1] for s, _c in of(o) if s[0] == "play"}
    out = []
    if "library" in where and o.deck.library:
        out += [c for c in o.deck.library[:1] if c.kind == "land"]
    if "graveyard" in where:
        out += [c for c in o.deck.graveyard if c.kind == "land"]
    return out


def top_spell(o) -> list:
    """The top card of its library, if it may be cast from there."""
    tops = [s[1] for s, _c in of(o) if s[0] == "top"]
    if not tops or not o.deck.library or o.deck.library[0].kind == "land":
        return []
    card = o.deck.library[0]
    spell = EV.of_card(card)
    return [card] if any(EV.fits(f, spell, o) for f in tops) else []


def sure(o, card) -> bool:
    """Can this spell of its not be countered?"""
    if not o.deck.statics:
        return False
    if ("sure", "self") in card.statics:
        return True
    return any(s[0] == "sure" and s[1] != "self"
               and EV.fits(s[1], EV.of_card(card), o) for s, _c in of(o))


def quiet(g, but=None) -> bool:
    """Is it the turn of an opponent, not `but`, who lets no other player cast
    a spell?"""
    seat = getattr(g, "pod_seat", None)
    if seat is None:
        return False
    o = g.opponents[seat]
    return o is not but and o.alive and has(o, "quiet")


# --------------------------------------------------------------------------
# More of the same
# --------------------------------------------------------------------------
def vigor(g) -> int:
    """PRIMAL VIGOR, whoever's: "If one or more tokens would be created, twice
    that many are created instead", and +1/+1 counters likewise (§0z400: only
    your own were doubled)."""
    return 2 ** g.count("Primal Vigor")


def tokens(g, o, n, treasure=False) -> int:
    n *= vigor(g)
    for s, _c in of(o):
        if s[0] == "tokens":
            n = n * s[1] + s[2]
    if treasure and n > 0:
        n += sum(s[1] for s, _c in of(o) if s[0] == "treasure")
    return n


def drawn(o) -> int:
    """How many cards each it draws by an effect is (Teferi's Ageless
    Insight)."""
    return 1 + sum(s[0] == "moredraw" for s, _c in of(o))


def counters(g, o, n) -> int:
    n *= vigor(g)
    got = [s for s, _c in of(o) if s[0] == "counters"]
    for s in sorted(got, key=lambda s: -s[2]):       # it orders them (616.1)
        n = n * s[1] + s[2]
    return n


def times(o, card, when) -> int:
    """How often a trigger of `card` triggers."""
    n = 1
    for s, c in of(o):
        if s[0] == "again" and c is not card and (not s[1] or when in s[1]):
            if when == "etb" and s[1] and not set("CA") & set(card.types):
                continue
            n += EV.fits(s[2], EV.of_card(card), o)
    return n


# --------------------------------------------------------------------------
# Mana, damage and taps (§0z363, `pod_more_statics`; mana `pod_mana_text`)
# --------------------------------------------------------------------------
def tap_mana(o, b) -> int:
    """What this mana creature makes: one, or what its text says or counts."""
    best = 1
    if b.card is not None and "pod_mana_text" in o.deck.tricks:
        for s in b.card.statics:
            if s[0] != "taps":
                continue
            if s[1] == "self":
                n = b.power
            elif isinstance(s[1], int):
                n = s[1] if not s[2] or any(x.power >= s[2]
                                            for x in o.bodies) else 1
            else:
                n = count(o, s[1], s[2], b.card)
            best = max(best, n)
    return best


def tapped_for_mana(g, o) -> int:
    """What its creatures that stay home make when its cards let them tap for
    mana (Cryptolith Rite), beside its own mana creatures."""
    whose = {s[1] for s, _c in of(o) if s[0] == "dorks"}
    if not whose or "pod_mana_text" not in o.deck.tricks:
        return 0
    return sum(1 for b in o.bodies if b.utility and not b.mana and (
        "creature" in whose or "token" in whose and (
            b.card is None or b.card.kind == "token")
        or "legendary" in whose and (b.cmdr or b.card is not None
                                     and b.card.legend)))


def more_mana(o, creatures) -> int:
    """"Whenever you tap a land for mana, add an additional": what its lands,
    rocks and mana creatures (`creatures` of them) make over their own."""
    if "pod_mana_text" not in o.deck.tricks:
        return 0
    d, n = o.deck, 0
    rocks = sum(p.role == "mana" for p in o.perms)
    for s, _c in of(o):
        if s[0] == "taplands":
            n += s[2] * {
                "land": d.lands, "swamp": d.sources.count(4),
                "forest": d.sources.count(16), "creature": creatures,
                "basic land": sum(m in (1, 2, 4, 8, 16) for m in d.sources),
                "nonland permanent": rocks + creatures,
                "permanent": d.lands + rocks + creatures}[s[1]]
    return n


def untaps(g, o) -> None:
    """Seedborn Muse: its permanents untap in each other player's untap step
    too."""
    what = {s[1] for s, _c in of(o) if s[0] == "untaps"}
    if not what or not o.alive or "pod_mana_text" not in o.deck.tricks:
        return
    old = o.mana_left
    if "permanents" in what:
        o.mana_left = max(old, o.deck.made)
    elif "artifacts" in what:
        o.mana_left = max(old, min(o.deck.made, old + sum(
            p.a for p in o.perms if p.role == "mana")))
    if "creatures" in what or "permanents" in what:
        o.body_tapped = [OPP.unstun(t) for t in o.body_tapped]
    g.m["pod_untapped_mana"] += o.mana_left - old


def refreshes(o) -> bool:
    """Is all its mana back for your turn whatever it spends now?"""
    return ("pod_mana_text" in o.deck.tricks
            and any(s[0] == "untaps" and s[1] == "permanents"
                    for s, _c in of(o)))


def doubling(o, combat) -> int:
    """How many times over a source of its deals its damage to a player."""
    n = 1
    if "pod_more_statics" in o.deck.tricks:
        for s, _c in of(o):
            if s[0] == "double" and s[2] in (
                    ("source", "creature", "combat") if combat
                    else ("source", "noncombat")):
                n *= s[1]
    return n


# "[Artifacts and] creatures your opponents control enter tapped." What enters
# tapped: C a creature, A an artifact. `tests/test_card_clauses` holds it to
# the census's reading of the same names.
YOUR_TAPPERS = {"Authority of the Consuls": "C", "Blind Obedience": "CA"}


def enters_tapped(g, who, letters="C") -> bool:
    """Does a card of another opponent's, or one of yours (`YOUR_TAPPERS`,
    §0z372), make this creature of `who`'s (None: yours) enter tapped?"""
    if who is not None and any(
            g.has(name) and set(taps) & set(letters)
            for name, taps in YOUR_TAPPERS.items()):
        return True
    return any(r is not who and r.alive and "pod_more_statics" in r.deck.tricks
               and any(s[0] == "tapped" and set(s[1]) & set(letters)
                       for s, _c in of(r)) for r in g.opponents)


def tap_yours(g) -> None:
    """Your creatures that entered this turn did so tapped: none blocks."""
    if enters_tapped(g, None):
        for p in g.board:
            if p.sick and not p.tapped and OPP.is_creature_now(g, p):
                p.tapped = True
                g.m["entered_tapped"] += 1
