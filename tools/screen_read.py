#!/usr/bin/env python3
"""A card's text, read into something `tools.screen_play` can play (§0z389).

    python -m tools.screen_read "Primeval Bounty" "Beast Whisperer"

THE READING IS THE POD CENSUS'S (`tools.pod_deck_census`: `triggers_of`,
`when_of`, `clause_effects`), a line at a time, so a rule fixed there is fixed
here. What this file adds: +1/+1 counters on your team, "creatures you control
get", Equipment's numbers and a mana rock's {T}.

A LINE NOTHING HERE CAN PLAY IS LISTED, `Proto.unread`, never guessed at: the
screen's number is of the lines that were read. Not played at all:
planeswalkers, lands, cost reduction, extra turns and combats, doublers, copies
and theft. A keyword is `edhmc.keywords`' and a keyword action `edhmc.actions`'
(§0z393): the same rules a card in a list gets.

JUDGEMENTS: X is 3; "a creature or player" is the player; a {T} or paid ability
is used once a turn, after combat, on mana nothing else wanted; a draw that is
not a "may" is taken even when it decks you.
"""
import dataclasses
import functools
import re
import sys

from edhmc import actions as AC
from edhmc import effects as FX
from edhmc import engine as EN
from edhmc import keywords as KW
from edhmc import opponents as OPP
from edhmc import pod_decks as PDK
from edhmc import pod_events as PE
from edhmc.decks._evasion import LEGENDARY
from edhmc.engine import Card
from tools import card_db as DB
from tools import keyword_census as KC
from tools import pod_deck_census as PD
from tools import pod_deck_statics as ST
from tools import screen_play as P

X = 3
TYPES = ("Artifact", "Creature", "Enchantment", "Instant", "Sorcery")
LETTER = {"C": "Creature", "A": "Artifact", "E": "Enchantment",
          "P": "Planeswalker"}
KEYSETS = {"Trample": "TRAMPLE", "Menace": "MENACE", "Deathtouch": "DEATHTOUCH",
           "Indestructible": "INDESTRUCTIBLE", "Vigilance": "VIGILANCE",
           "First strike": "FIRST_STRIKE", "Double strike": "DOUBLE_STRIKE",
           "Reach": "REACH", "Flying": "FLYING", "Hexproof": "HEXPROOF",
           "Shroud": "HEXPROOF", "Defender": "DEFENDER"}
EVERGREEN = {"flying", "trample", "menace", "deathtouch", "indestructible",
             "vigilance", "first strike", "double strike", "reach", "haste",
             "lifelink", "flash", "hexproof", "shroud", "defender"}
# A piece of a line of keywords that is played, or needs no playing.
PIECE = re.compile(r"^(?:ward\b.*|hexproof from .*|protection from .*|"
                   r"(?:\w+ ?)?\w*cycling\b.*|equip\b.*|enchant [^,.]*)$")
WARD = re.compile(r"^ward ?(?:\u2014)?(?:\{(\d)\}|pay (\d) life)")
CYCLES = re.compile(r"^(?:(plains|island|swamp|mountain|forest|basic land)?)"
                    r"cycling ((?:\{[^}]+\})+)$")
COLOUR = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
TEAM_COUNTERS = re.compile(r"put (a|one|two|three) \+1/\+1 counters? on each "
                           r"(?:other )?creature you control")
ONE_COUNTERS = re.compile(r"put (a|one|two|three) \+1/\+1 counters? on "
                          r"(?:up to one |another )?target creature")
SIZE = re.compile(r"^~'s power( and toughness are each| is) equal to the number "
                  r"of (creatures|lands|artifacts|enchantments|cards in your "
                  r"hand|cards in your graveyard)(?: you control)?\.$")
WITH_COUNTERS = re.compile(r"^(?:this \w+|~) enters with (a|one|two|three|four|"
                           r"five|six|x) \+1/\+1 counters? on it\.$")
# True, and nothing a screen could price: neither read nor unread.
IDLE = re.compile(
    r"^(?:you have no maximum hand size|changeling|devoid|partner|"
    r"choose a background|storied|(?:this spell|~) can't be countered|"
    r"as (?:this \w+|~) enters, choose |activate only|fuse|reconfigure|"
    r"companion|doctor's companion|umbra armor|start your engines!|ascend|"
    r"you may choose new targets|assist)")
# What is said once more, and done by `edhmc.actions`.
NUM = r"(a|an|one|two|three|four|five|x|\d+)"
SAID = tuple((re.compile(pat), what) for pat, what in (
    (r"\binvestigate\b", "investigate"),
    (rf"creates? {NUM} (?:tapped )?clue tokens?", "investigate"),
    (rf"creates? {NUM} (?:tapped )?food tokens?", "food"),
    (rf"creates? {NUM} (?:tapped )?blood tokens?", "blood"),
    (rf"creates? {NUM} (?:tapped )?map tokens?", "maps"),
    (rf"\bincubate {NUM}", "incubate"),
    (rf"\bscry {NUM}", "scry"), (rf"\bsurveil {NUM}", "surveil"),
    (rf"(?:^|, |\. |you |then |: )mill {NUM} cards?", "mill"),
    (r"\bexplores?\b", "explore"),
    (rf"\bconnives?(?: {NUM})?", "connive"), (r"(?<!you've )\blearn\b", "learn"),
    (r"you may discard a card\. if you do, draw a card", "learn"),
    (r"\bproliferate\b", "proliferate"),
    (rf"\bbolster {NUM}", "bolster"), (rf"\bsupport {NUM}", "support"),
    (rf"\bamass (?:\w+ )?{NUM}", "amass"), (r"\bpopulate\b", "populate"),
    (rf"\bendures {NUM}", "endure"), (rf"\bearthbend {NUM}", "earthbend"),
    (r"\bmanifest dread\b", "dread"),
    (r"\b(?:manifest|cloak) the top card", "manifest"),
    (rf"\bdiscover {NUM}", "discover"),
    (r"you become the monarch", "monarch"),
    (r"the ring tempts you", "ring"),
    (r"venture into the dungeon", "venture"),
    (r"create a (?!cursed)[\w ]*role token", "role"),
    (r"^ ?(?:you may )?suspect (?:it|~|this creature)", "suspect")))
MORE = {"six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
        "twelve": "12", "thirteen": "13"}
COUNTED = re.compile(r"\b(?:" + "|".join(MORE) + r")\b(?= [\w /+]*(?:token|card|"
                     r"life|damage|counter))")
COMBAT = re.compile(r"there is an additional combat phase")
AGAIN = re.compile(r"take an extra turn after this one")
LOSES = re.compile(rf"that player lose {NUM} life")
CHAPTER = re.compile(r"^((?:[ivx]+)(?:, [ivx]+)*) \u2014 (.*)$")
ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7}
GAINS = re.compile(r"^if you would gain life, you gain (twice that much|that "
                   r"much(?: life)? plus (\d))(?: life)?(?: instead)?")
CLONE = re.compile(r"^(?:you may have (?:~|this creature) enter|as (?:~|this "
                   r"creature) enters, you may have it become)(?: tapped)?"
                   r"(?: as)? a copy of (?:any|a|another) "
                   r"(?:creature|permanent|nonland permanent)")
TEAM_HAS = re.compile(r"^(?:other )?creatures you control (?:get \+(\d)/\+(\d) "
                      r"and )?have ([^\".]*)")
LIMITS = {"exhaust": "once", "power-up": "once", "boast": "boast"}
WORD = re.compile(r"^(max speed|exhaust|power-up|boast|threshold|metalcraft|"
                  r"delirium|ferocious|formidable|hellbent|domain|coven|"
                  r"descend \d|spell mastery|raid|fateful hour|lieutenant|"
                  r"corrupted|chroma|fathomless descent|undergrowth|vivid|"
                  r"solved|paradox|celebration|revolt|morbid|eminence) \u2014 ")
ASLONG = re.compile(r"^(?:as long as ([^,]*), )?(?:this creature|~|it) "
                    r"(?:gets \+(\d+)/\+(\d+))?(?: and )?(?:has ([^.\"]*?))?"
                    r"(?: as long as ([^.]*))?\.?$")
EXERT = re.compile(r"^you may exert (?:~|this creature) as it attacks\. "
                   r"when you do, ")
KICKED = re.compile(r"\b(?:was|were) (?:kicked|bargained)")
TEAM = re.compile(r"^(?:other )?creatures you control (?:get|have) "
                  r"\+(\d)/\+(\d)")
WORN = re.compile(r"^(?:equipped|enchanted) creature (?:gets \+(\d+)/\+(\d+))?"
                  r"(?:,? ?and )?(?:has ([^.\"]*))?")
ROCK = re.compile(r"^\{t\}: add ((?:\{[wubrgc]\})+|one mana of any (?:color|"
                  r"one color)|\{[wubrgc]\}(?: or \{[wubrgc]\})+|(?:\{[wubrgc]\}"
                  r", )+or \{[wubrgc]\}|two mana[^.]*)")
NUMBER = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


@dataclasses.dataclass
class Proto:
    name: str
    row: dict
    fields: dict            # Card fields, but for priority
    on: dict                # event -> [handler]
    read: list              # the lines played
    unread: list            # the lines that are not
    specs: dict             # {face: keywords}, as `edhmc.keywords` has them

    @property
    def share(self) -> float:
        n = len(self.read) + len(self.unread)
        return len(self.read) / n if n else 1.0

    def card(self, priority) -> Card:
        """The Card, its keywords put in the generated sets of this process."""
        from edhmc.decks import _evasion as EV
        for k, name in KEYSETS.items():
            s = getattr(EV, name, None)
            if k in self.row["kw"] and isinstance(s, set):
                s.add(self.name)
        if "Legendary" in self.row["type"] and isinstance(EV.LEGENDARY, set):
            EV.LEGENDARY.add(self.name)
        front = self.row["type"].split(" // ")[0]
        if "\u2014" in front:
            EV.CREATURE_SUBTYPES.setdefault(
                self.name, tuple(front.split("\u2014")[1].split()))
        for line in self.row["text"].split(" // ")[0].lower().split("\n"):
            line = re.sub(r" ?\([^()]*\)", "", line).rstrip(".")
            m = WARD.match(line)
            if m:
                EV.WARD[self.name] = int(m[1]) if m[1] else ("life", int(m[2]))
            m = CYCLES.match(line)
            if m:
                EV.CYCLING[self.name] = (m[1] and m[1].title(), cost_of(m[2])[0])
            if line == "this creature can't block":
                EV.CANT_BLOCK.add(self.name)
            if line.startswith("protection from "):
                got = {v for k, v in COLOUR.items() if k in line}
                if got:
                    EV.PROTECTION_FROM[self.name] = frozenset(got)
        KW.learn(self.specs)
        return Card(name=self.name, priority=priority, **self.fields)

    def handlers(self) -> dict:
        """One callable an event, as `screen_play.Cur.on` wants them."""
        def every(fs):
            def f(g, *a):
                for h in fs:
                    if g.result is None:
                        h(g, *a)
            return f

        def total(fs):
            def f(g, src, perm):
                got = [h(g, src, perm) for h in fs]
                return sum(a for a, _ in got), sum(b for _, b in got)
            return f

        def either(fs):
            return lambda g, src, perm, k: any(h(g, src, perm, k) for h in fs)
        how = {"pump": total, "grant": either}
        def add(fs):
            return lambda g, *a: sum(h(g, *a) for h in fs)
        how.update(less=add, lands=add, gainmod=lambda fs: fs[0])
        return {ev: how.get(ev, every)(fs)
                for ev, fs in self.on.items()}


@functools.lru_cache(None)
def _learned():
    ST.learn([dict(type_line=r["type"]) for r in DB.load().values()])


# ---- which cards a filter names -------------------------------------------

def _test(word, g, c, perm):
    kinds = {k.lower() for k in (EN.creature_types(g, perm) if perm
                                 else EN.CREATURE_SUBTYPES.get(c.name, ()))}
    low = {t.lower() for t in c.types}
    if word in ("creature", "artifact", "enchantment", "planeswalker",
                "instant", "sorcery", "land"):
        return word in low
    if word.startswith("kin:"):
        return word[4:] in kinds
    if word.startswith(("power", "mv")):
        what, op, n = re.match(r"(power|mv)(>=|<=)(\d+)", word).groups()
        v = (g.power_of(perm) if perm else c.power) if what == "power" \
            else c.free_mv
        return v >= int(n) if op == ">=" else v <= int(n)
    legend = "legendary" in c.tags or c.name in LEGENDARY
    colours = [k for k in c.cost if k in "WUBRG"]
    return {
        "noncreature": "creature" not in low, "nonland": "land" not in low,
        "nontoken": not (perm and perm.is_token),
        "token": bool(perm and perm.is_token),
        "legendary": legend, "nonlegendary": not legend,
        "historic": "artifact" in low or legend,
        "instant_sorcery": bool(low & {"instant", "sorcery"}),
        "flying": bool(perm and OPP.flying_of(g, perm)) or c.flying,
        "multicolored": len(colours) > 1, "colorless": not colours,
        "white": "W" in colours, "blue": "U" in colours,
        "black": "B" in colours, "red": "R" in colours,
        "green": "G" in colours}[word]


WORDS = {"creature", "artifact", "enchantment", "planeswalker", "instant",
         "sorcery", "land", "noncreature", "nonland", "nontoken", "token",
         "legendary", "nonlegendary", "historic", "instant_sorcery", "flying",
         "multicolored", "colorless", "white", "blue", "black", "red", "green"}


def filter_fn(filt):
    """(test(g, card, perm), limit) of a census filter, or None if a word of
    it is not one of these."""
    filt, limit = filt or "", None
    if "$" in filt:
        return None                                   # a price to pay
    if "@" in filt:
        filt, limit = filt.split("@", 1)
        if limit not in ("1", "2", "3", "once", "batch", "extra"):
            return None
    alts = [[w for w in a.split("+") if w] for a in filt.split("|")]
    if any(w not in WORDS and not w.startswith(("kin:", "power", "mv"))
           for a in alts for w in a):
        return None
    return (lambda g, c, perm=None: any(
        all(_test(w, g, c, perm) for w in a) for a in alts)), limit


# ---- what an effect does ---------------------------------------------------

def effect_fn(e, line, name):
    """f(g, src, amount) that does census effect `e` ((what, n, ...)), or None."""
    what, n = e[0], e[1] if len(e) > 1 else 0
    if what == "act":
        return lambda g, s, k: P.action(g, n, s, e[2])
    if isinstance(n, int) and n == -1:
        n = X

    def many(g, src, k):
        return k if n == PD.AMOUNT else n
    if what == "draw":
        may = "you may" in line or "up to" in line
        return lambda g, s, k: P.draw(g, many(g, s, k), may=may)
    if what == "loot":
        def loot(g, s, k):
            if P.draw(g, n, may=True):
                for _ in range(min(n, len(g.hand))):
                    c = min(g.hand, key=P.rank)
                    P.take(g.hand, c)
                    EN.put_discarded(g, c)
        return loot
    if what == "treasure":
        return lambda g, s, k: P.treasures(g, many(g, s, k))
    if what == "token":
        p, t, flies = e[2], e[3], bool(e[4])
        kin = (e[5][0] if len(e) > 5 and e[5] else "creature").title()
        return lambda g, s, k: P.tokens(g, min(many(g, s, k), 20), p, t, kin,
                                        **({"flying": True} if flies else {}))
    if what == "drain":
        return lambda g, s, k: P.each(g, many(g, s, k))
    if what in ("ping", "hurt"):
        return lambda g, s, k: P.one(g, many(g, s, k))
    if what == "life":
        return lambda g, s, k: P.gain(g, many(g, s, k))
    if what == "ramp":
        return lambda g, s, k: P.fire(EN.fetch_basics(g, n))
    if what == "grow":
        def grow(g, s, k):
            if s is not None:
                s.counters += many(g, s, k)
                P.fire()
        return grow
    if what == "recur":
        def recur(g, s, k):
            pool = P.yard(g, lambda c: c.is_creature and c.name != name)
            if pool:
                c = max(pool, key=P.rank)
                P.take(g.graveyard, c)
                if n:
                    P.put(g, c)
                else:
                    g.hand.append(c)
                    P.fire()
        return recur
    if what == "tutor":
        words = re.search(r"search your library for ([^.]*?)cards?\b", line)
        wanted = [t for t in TYPES if words and t.lower() in words[1]]

        def tutor(g, s, k):
            c = EN.tutor_take(g, [c for c in g.library if not c.is_land and (
                not wanted or c.types & set(wanted))], "screen")
            if c is not None:
                g.hand.append(c)
                P.fire()
        return tutor
    if what == "answer":
        scope, fate, types, count, tough, mv = e[1:7]
        if scope == "edict":
            def edict(g, s, k):
                for o in OPP.living(g):
                    P.fire(int(bool(OPP.kill_pod_count(g, o, 1))))
            return edict
        if scope not in ("one", "theirs") or not types:
            return None
        reach = OPP.Reach(frozenset(LETTER[t] for t in types if t in LETTER),
                          99 if scope == "theirs" else count, tough, mv,
                          fate == "destroy", scope == "one", name)
        return lambda g, s, k: P.fire(OPP.answer_pieces(g, name, reach))
    if what == "pump" and len(e) > 4:
        p, _t, _kws, filt = e[1:5]
        if filt == "self":
            return lambda g, s, k: s is not None and P.eot(
                g, s, X if isinstance(p, tuple) else p)
        got = filter_fn(filt)
        if got is None:
            return None

        def pump(g, s, k):
            team = [q for q in P.creatures(g) if got[0](g, q.card, q)]
            by = len(team) if isinstance(p, tuple) else p
            for q in team:
                P.eot(g, q, by)
            P.fire()
        return pump
    if what == "pump1":
        def pump1(g, s, k):
            q = P.best(g)
            if q is not None:
                P.eot(g, q, X if isinstance(e[1], tuple) else e[1])
                P.fire()
        return pump1
    if what == "blink":
        return lambda g, s, k: P.blink(g)
    if what == "twin":
        legend = "isn't legendary" in line
        return lambda g, s, k: P.twin(g, s, legend)
    if what == "again":
        def again(g, s, k):
            v = P.S(g)["var"]
            v["turns"] = v.get("turns", 0) + n
            P.fire()
        return again
    if what == "combat":
        def combat(g, s, k):
            t = P.S(g)["turn"]
            if not t.get("fought"):
                t["combats"] = 1
                P.fire()
        return combat
    if what == "discard":
        def discard(g, s, k):
            if "each opponent" in line or "each player" in line:
                PDK.they_discard(g, n)
            elif OPP.living(g):
                PDK.discard(g, max(OPP.living(g),
                                   key=lambda o: len(o.deck.hand)), n)
            P.fire()
        return discard
    if what == "wheel":
        def wheel(g, s, k):
            for c in list(g.hand):
                P.take(g.hand, c)
                EN.put_discarded(g, c)
            P.draw(g, n, may=False)
            PDK.they_wheel(g, n)
        return wheel
    if what == "untap":
        kind = e[2] if len(e) > 2 else "lands"
        if kind not in ("lands", "rocks", "creatures"):
            return None

        def untap(g, s, k):
            pool = [q for q in g.board if q.tapped and (
                q.card.is_land if kind == "lands" else P.is_c(g, q)
                if kind == "creatures" else not q.card.is_land)]
            for q in pool[:n]:
                q.tapped = False
                P.fire()
        return untap
    if what == "poison":
        def poison(g, s, k):
            for o in (OPP.living(g) if e[2:] != ("one",) else [max(
                    OPP.living(g), key=lambda o: o.poison)]
                    if OPP.living(g) else ()):
                o.poison += n
            P.fire()
        return poison
    if what == "raise" and e[2] in ("mine", "victim", "all", "each"):
        def raised(g, s, k):
            for _ in range(min(n, 12)):
                pool = P.yard(g, lambda c: c.is_creature and c.name != name)
                if not pool or g.result is not None:
                    return
                c = max(pool, key=P.rank)
                P.take(g.graveyard, c)
                P.put(g, c)
        return raised
    if what == "best":
        def best(g, s, k):
            q = P.best(g)
            if q is not None:
                q.counters += n
                P.fire()
        return best
    if what == "team":
        def team(g, s, k):
            for q in P.creatures(g):
                q.counters += n
            P.fire()
        return team
    return None


# ---- when it does it -------------------------------------------------------

def effects(line, when=None, tapped=False) -> list:
    line = COUNTED.sub(lambda m: MORE[m[0]], line)
    out = [e for e in PD.clause_effects(line, when=when, tapped=tapped)]
    m = TEAM_COUNTERS.search(line)
    if m:
        out.append(("team", NUMBER[m[1]]))
    m = ONE_COUNTERS.search(line)
    if m:
        out.append(("best", NUMBER[m[1]]))
    for pat, what in SAID:
        m = pat.search(line)
        if m and not any(e[:2] == ("act", what) for e in out):
            n = number(m[1]) if pat.groups and m[1] else 1
            n *= 1 + line.startswith(" twice", m.end())
            out.append(("act", what, n))
    if any(e[0] == "wheel" for e in out):          # its own draw and discard
        out = [e for e in out if e[0] not in ("draw", "discard")]
    if COMBAT.search(line):
        out.append(("combat", 1))
    if AGAIN.search(line) and not any(e[0] == "again" for e in out):
        out.append(("again", 1))
    m = LOSES.search(line)
    if m and not any(e[0] in ("ping", "hurt", "drain") for e in out):
        out.append(("hurt", number(m[1])))
    out = [("pump1",) + e[1:] if e[0] == "pump" and len(e) > 4
           and e[4] in ("one", "that") and e[1] else e for e in out]
    if ("act", "learn", 1) in out:             # the draw is the action's own
        out = [e for e in out if e[0] not in ("draw", "loot")]
    return out


def number(word) -> int:
    return int(word) if word.isdigit() else NUMBER.get(word, X)


def hang(on, when, filt, act, line):
    """Hang `act(g, src, amount)` on the event `when` names. False if this
    screen has no such event."""
    got = filter_fn(filt)
    if got is None:
        return False
    ok, limit = got

    def told(g, src, card=None, perm=None, amount=1):
        if card is not None and not ok(g, card, perm):
            return
        if limit is not None:
            t = P.S(g)["turn"]
            t[id(on), when] = nth = t.get((id(on), when), 0) + 1
            if nth != (1 if limit in ("once", "batch") else int(limit)):
                return
        act(g, src, amount)
    def add(event, f):
        on.setdefault(event, []).append(f)
    if when in ("etb", "spell"):
        add("enter", lambda g, s: act(g, s, 1))
    elif when == "cast":
        add("spell", lambda g, c: act(g, None, 1))
    elif when == "attack":
        add("attack", lambda g, s, at: act(g, s, 1)
            if any(p is s or p is P.S(g)["host"] for p in at) else None)
    elif when == "hit":
        def hit(g, s, at, lost):
            if lost and ("creature you control" in line
                         or "creatures you control" in line
                         or any(p is s for p in at)
                         or any(p is P.S(g)["host"] for p in at)):
                act(g, s, 1)
        add("dmg", hit)
    elif when == "dies":
        add("gone", lambda g, p, died: act(g, None, 1) if died else None)
    elif when in ("death", "ydies"):
        add("left", lambda g, s, q, died: told(g, s, q.card, q)
            if died and q.card.is_creature
            and (q is not s or when == "death") else None)
        if when == "death" and "you control" not in line:
            add("poddeaths", lambda g, s, o, n: [
                act(g, s, 1) for _ in range(int(n))])
    elif when == "odies":
        add("poddeaths", lambda g, s, o, n: [
            act(g, s, 1) for _ in range(int(n))])
    elif when == "ycast":
        add("cast", lambda g, s, c: told(g, s, c)
            if c.name != s.card.name else None)
    elif when == "enters":
        add("sees", lambda g, s, q: told(g, s, q.card, q))
    elif when == "landfall":
        add("sees", lambda g, s, q: told(g, s, q.card, q)
            if q.card.is_land else None)
    elif when == "gain":
        add("gain", lambda g, s, n: told(g, s, amount=int(n)))
    elif when == "ydraw":
        add("draw", lambda g, s, n: [told(g, s) for _ in range(int(n))])
    elif when in POD:
        event = POD[when]
        m = re.search(r"pay \{(\d)\}", line)
        tax = int(m[1]) if m and "unless" in line or m and "doesn't" in line \
            else 0
        nth = {}

        def heard(g, s, ev, o, what):
            if ev != event or (o is None) != (when == "ydiscard"):
                return
            if filt.split("@")[0] and (what is None or not PE.fits(
                    filt.split("@")[0], what, o)):
                return
            if limit in ("1", "2", "3", "once", "batch"):
                key = id(o), g.turn, getattr(g, "pod_seat", None)
                if len(nth) > 64:
                    nth.clear()
                nth[key] = nth.get(key, 0) + 1
                if nth[key] != (1 if limit in ("once", "batch")
                                else int(limit)):
                    return
            elif limit == "extra" and OPP.on_own_turn(g, o):
                return
            if tax and PE.pays(g, o, tax):
                return
            act(g, s, 1)
        filt = filt or ""
        add("pod", heard)
    elif when == "attacks":
        add("attack", lambda g, s, at: [told(g, s, p.card, p)
                                        for p in list(at)])
    elif when == "swing":
        add("attack", lambda g, s, at: told(g, s))
    else:
        return False
    return True


POD = {"ocast": "cast", "odraw": "draw", "oenters": "enters",
       "odiscard": "discard", "ydiscard": "discard"}
STEPS = (("beginning of combat", "combat"), ("upkeep", "upkeep"),
         ("end step", "end"), ("main phase", "pre"), ("draw step", "upkeep"))


def turn_event(line):
    """The step a "turn" ability fires in, or None: a trigger on something
    this screen does not hear is not made a trigger on the upkeep."""
    if line.startswith("at the beginning of"):
        return next((ev for word, ev in STEPS if word in line), None)
    return "main2" if line.startswith("{t}") else None


def activated(act, cost, tapped, limit=None):
    """`limit`: "once" for good, or "boast": once a turn that it attacked."""
    def f(g, src):
        if tapped and (src.tapped or src.sick and src.card.is_creature):
            return
        done = P.S(g)["var" if limit == "once" else "turn"]
        if limit and done.get((id(src), id(f))) or limit == "boast" \
                and id(src) not in g.kw.attackers:
            return
        if cost and not (P.spare(g) >= cost and g.pay({"gen": cost})):
            return
        done[id(src), id(f)] = limit
        if tapped:
            src.tapped = True
        act(g, src, 1)
    return f


GAINED = re.compile(r"^you(?:'ve)? gained (?:(\d+) or more )?life this turn$")
N_WORDS = r"(two|three|four|five|six|seven|eight|\d+)"
HAVE = re.compile(rf"^you control {N_WORDS} or more (creatures|artifacts|lands|"
                  r"enchantments)$")
WHETHER = re.compile(r"^(?:when|whenever|at the beginning)\b[^.]*?, if ([^,]*),")
MANY = dict(NUMBER, six=6, seven=7, eight=8)


def _yard_types(g) -> int:
    return len({t for c in g.graveyard for t in c.types}
               | ({"Land"} if any(c.is_land for c in g.graveyard) else set()))


def _kicked(g, s) -> int:
    tag = g.kw.tags.get(id(s if s is not None else P.Cur.card))
    return tag is not None and tag[0] in ("kicked", "bargained")


# (words, test(g, src, the words' groups), is it `g.kw` that knows)
CONDITIONS = tuple((re.compile(f"^(?:{pat})$"), test, wake) for pat, test, wake
                   in (
    (r"(?:it|he|she|they|~|this spell|this \w+) (?:was|were) "
     r"(?:kicked|bargained)",
     lambda g, s, m: _kicked(g, s), "kicked"),
    (r"you attacked(?: with a creature)? this turn",
     lambda g, s, m: bool(g.kw.attackers), True),
    (r"a creature died this turn|a creature died under your control this turn",
     lambda g, s, m: g.kw.died > 0, True),
    (r"a permanent you controlled left the battlefield this turn|a permanent "
     r"left the battlefield under your control this turn|a nonland permanent "
     r"left the battlefield this turn[^,]*|you descended this turn",
     lambda g, s, m: g.kw.gone > 0, True),
    (r"an opponent lost life this turn", lambda g, s, m: KW.lost_life(g), True),
    (r"two or more nonland permanents entered the battlefield under your "
     r"control this turn", lambda g, s, m: g.kw.came > 1, True),
    (r"you have the city's blessing", lambda g, s, m: g.kw.blessed, True),
    (r"you have max speed", lambda g, s, m: g.kw.speed > 3, True),
    (r"(?:there are )?(\w+) or more cards (?:are )?in your graveyard",
     lambda g, s, m: len(g.graveyard) >= MANY.get(m[1], 7), False),
    (r"there are (\w+) or more card types among cards in your graveyard",
     lambda g, s, m: _yard_types(g) >= MANY.get(m[1], 4), False),
    (r"there are (\w+) or more (?:instant and/or sorcery) cards in your "
     r"graveyard", lambda g, s, m: sum(1 for c in g.graveyard if c.types & {
         "Instant", "Sorcery"}) >= MANY.get(m[1], 2), False),
    (r"there are (\w+) or more creature cards in your graveyard",
     lambda g, s, m: sum(c.is_creature for c in g.graveyard)
     >= MANY.get(m[1], 2), False),
    (r"you control a creature with power (\d) or greater",
     lambda g, s, m: any(g.power_of(q) >= int(m[1]) for q in P.creatures(g)),
     False),
    (r"creatures you control have total power (\d+) or greater",
     lambda g, s, m: sum(g.power_of(q) for q in P.creatures(g)) >= int(m[1]),
     False),
    (r"you control three or more creatures with different powers",
     lambda g, s, m: len({g.power_of(q) for q in P.creatures(g)}) > 2, False),
    (r"you have no cards in hand", lambda g, s, m: not g.hand, False),
    (r"you've cast another spell this turn|you've cast two or more spells this "
     r"turn", lambda g, s, m: g.spells_this_turn > 1, False),
    (r"it's your turn|it's not your turn",
     lambda g, s, m: ("not" in m[0]) == bool(g.in_pod_phase), False),
    (r"you control (?:your|a) commander|you control your commander",
     lambda g, s, m: any(q.card is g.commander for q in g.board), False),
    (r"you control another creature",
     lambda g, s, m: any(q is not s for q in P.creatures(g)), False),
    (r"you have (\d+) or (more|less) life",
     lambda g, s, m: g.your_life >= int(m[1]) if m[2] == "more"
     else g.your_life <= int(m[1]), False),
    (r"your life total is greater than (?:or equal to )?your starting life "
     r"total", lambda g, s, m: g.your_life >= 40, False),
    (r"an opponent has three or more poison counters",
     lambda g, s, m: any(o.poison > 2 for o in OPP.living(g)), False),
    (r"you control an? (\w+)", lambda g, s, m: any(
        P.is_c(g, q) and m[1].title() in EN.creature_types(g, q)
        for q in g.board if q is not s) or any(
            m[1].title() in q.card.types for q in g.board if q is not s),
     False),
))


def condition(words, specs=None, on=None):
    """test(g, src) of a trigger's "if ..." (603.4), or None: not read, and
    the ability is then not played. `specs`: the card's, told when one of its
    clauses asks if it was kicked."""
    m = GAINED.match(words)
    if m:
        return lambda g, s, n=int(m[1] or 1): \
            P.S(g)["turn"].get("gained", 0) >= n
    if words == "you control a commander":
        return lambda g, s: bool(g.commander_cast)
    m = HAVE.match(words)
    if m:
        n, kind = MANY.get(m[1]) or int(m[1]), m[2][:-1].title()
        return lambda g, s: sum(1 for q in g.board if (
            P.is_c(g, q) if kind == "Creature"
            else kind in q.card.types)) >= n
    for pat, test, wake in CONDITIONS:
        m = pat.match(words)
        if m is None:
            continue
        if wake == "kicked":
            if specs is None or not {"kicker", "multikicker",
                                     "bargain"} & set(specs):
                return None
            specs["kicked"] = 1
        if wake and on is not None:
            on.setdefault("wake", [])
        return lambda g, s, m=m, test=test: test(g, s, m)
    return None


LEVEL = re.compile(r"^((?:\{[^}]+\})+): level (\d)")
SIGNET = re.compile(r"^\{1\}, \{t\}: add \{([wubrg])\}\{([wubrg])\}")
# A cost with a part that is not mana or {T}: life, a creature, a card.
PRICED = re.compile(r"^((?:[^:.\"]*, )?(?:pay \d+ life|sacrifice (?:a|an|another|"
                    r"two|three)[^:.\"]*|discard an? [^:.\"]*|tap (?:an|two|"
                    r"three|four|five) [^:.\"]*)(?:, [^:.\"]*)?): (.*)$")


def priced(text):
    """pay(g, src, dry) of a cost, or None: a part of it is not read."""
    mana, tapped, life, food, kind, toss, idle = 0, False, 0, 0, None, 0, 0
    for part in text.split(", "):
        m = re.match(r"^pay (\d+) life$", part)
        s = re.match(r"^sacrifice (a|an|another|two|three)(?: other)? (creature|"
                     r"artifact|token|permanent|treasure|food|clue)s?"
                     r"(?: token)?s?$", part)
        t = re.match(r"^tap (an|two|three|four|five)(?: other)? untapped "
                     r"creatures? you control$", part)
        if m:
            life += int(m[1])
        elif s:
            food, kind = {"two": 2, "three": 3}.get(s[1], 1), s[2]
        elif t:
            idle = MANY.get(t[1], 1)
        elif re.match(r"^discard an? (?:card|land card)$", part):
            toss = 1
        elif re.match(r"^(?:\{[^}]+\})+$", part):
            tapped = tapped or "{t}" in part
            mana += PD.mana_of(part.replace("{t}", ""))
        else:
            return None

    def pay(g, src):
        if tapped and (src.tapped or src.sick and src.card.is_creature):
            return False
        # What is left when the turn is over: tokens, then the cheap ones.
        pool = [p for p in KW.fodder(g, src) if kind in ("creature",
                                                         "permanent")
                or kind == "token" and p.is_token
                or kind == "artifact" and "Artifact" in p.card.types]
        if kind in ("artifact", "token", "treasure", "food", "clue"):
            pool += [p for p in g.board if p.is_token and p is not src
                     and not p.card.is_creature and (
                         kind in ("artifact", "token")
                         or kind in p.card.name.lower())]
        rest = [p for p in P.creatures(g) if not p.tapped and p is not src]
        if len(pool) < food or len(rest) < idle or toss and len(g.hand) < 2 \
                or life and g.your_life < life + max(
                    10, OPP.clock_floor(g)) or mana and (
                        P.spare(g) < mana or not g.pay({"gen": mana})):
            return False
        if tapped:
            src.tapped = True
        for p in rest[:idle]:
            p.tapped = True
        if life:
            EN.pay_life(g, life)
        for p in pool[:food]:
            if p.card.is_creature:
                KW.die(g, p)
            else:
                g.board.remove(p)
        if toss:
            AC.toss(g, toss)
        return True
    return pay


def bought(pay, acts, given, limit):
    """Such an ability, once a turn ("once" for good) after combat."""
    def f(g, src):
        done = P.S(g)["var" if limit == "once" else "turn"]
        if done.get((id(src), id(f))) or given is not None and not given(
                g, src) or not pay(g, src):
            return
        done[id(src), id(f)] = True
        for act in acts:
            if g.result is None:
                act(g, src, 1)
    return f


def lent(text) -> tuple:
    """The keywords of a grant that `edhmc.keywords` can lend."""
    return tuple(k for k in KW.LENT if re.search(rf"\b{k}\b", text or ""))


def wearer(on, p, t, cost, kws=(), haste=False):
    """Equipment: on your best creature, moved only when its host is gone."""
    def host(g):
        h = P.S(g)["host"]
        return h if h is not None and any(q is h for q in g.board) else None

    def equip(g, src):
        if host(g) is None and P.creatures(g):
            if not cost or P.spare(g) >= cost and g.pay({"gen": cost}):
                h = P.S(g)["host"] = P.best(g, [
                    q for q in P.creatures(g) if haste or not q.sick] or None)
                if haste and h is not None:
                    h.sick = False
                P.fire()
    on.setdefault("main" if cost else "enter", []).append(equip)
    on.setdefault("pump", []).append(
        lambda g, src, perm: (p, t) if perm is host(g) else (0, 0))
    if kws:
        on.setdefault("grant", []).append(
            lambda g, src, perm, k: k in kws and perm is host(g))


def keyword_line(line, specs) -> bool:
    """A line of keywords, all of them played or worth nothing here."""
    line = line.rstrip(".")
    mine = [k for k in specs if k not in ("levels", "kicked", "station flies")]
    pieces = re.split(r"[,;] ", line)
    if all(p in EVERGREEN or PIECE.match(p) or any(
            p.startswith(k) for k in mine) for p in pieces):
        return True
    if "levels" in specs and re.match(r"level \d|\d+/\d+$", line):
        return True
    if "station" in specs and re.match(r"\d+\+ \| (?:flying|$)", line):
        return True
    said = re.match(r"(?:\w+ \u2014 )?(?:\{[^}]+\})+: (monstrosity|adapt|"
                    r"regenerate)\b", line)
    if said and said[1] in specs or "kicked counters" in specs \
            and "kicked, it enters with" in line:
        return True
    return any(line.startswith(k + "\u2014") for k in mine)


def read_line(line, name, on, fields, specs, given=None) -> bool:
    """Hang what this line does. True if something of it is played. `given`:
    test(g, src) an ability word stands for."""
    if keyword_line(line, specs):
        return True
    m, limit = WORD.match(line), None
    if m:
        limit = LIMITS.get(m[1])
        if limit == "boast":
            on.setdefault("wake", [])
        if m[1] == "max speed":
            given = condition("you have max speed", specs, on)
        line = line[m.end():]
    m = EXERT.match(line)
    if m:
        for e in effects(line[m.end():], when="attack"):
            act = effect_fn(e, line, name)
            if act is not None:
                on.setdefault("wake", [])
                on.setdefault("attack", []).append(
                    lambda g, s, at, act=act: (
                        g.kw.asleep.add(id(s)), act(g, s, 1))
                    if any(p is s for p in at) else None)
        return "attack" in on
    if re.match(r"^(?:~|this creature) can't be blocked\.?$", line):
        specs["unblockable"] = 1
        return True
    m = WORN.match(line)
    if m and (m[1] or lent(m[3]) or "haste" in (m[3] or "")):
        cost, kws = fields.pop("_equip", 0), lent(m[3])
        wearer(on, int(m[1] or 0), int(m[2] or 0), cost, kws,
               "haste" in (m[3] or ""))
        return True
    m = ASLONG.match(line)
    if m and (m[2] or lent(m[4])):
        test = given
        if m[1] or m[5]:
            test = condition(m[1] or m[5], specs, on)
            if test is None:
                return False
        if test is None:
            return False
        p, t, kws = int(m[2] or 0), int(m[3] or 0), lent(m[4])
        if p or t:
            on.setdefault("pump", []).append(
                lambda g, src, perm: (p, t) if perm is src and test(g, src)
                else (0, 0))
        if kws:
            on.setdefault("grant", []).append(
                lambda g, src, perm, k: k in kws and perm is src
                and test(g, src))
        return True
    m = GAINS.match(line)
    if m:
        on.setdefault("gainmod", []).append(
            lambda g, n, k=int(m[2] or 0): n + k if k else 2 * n)
        return True
    if CLONE.match(line):
        on.setdefault("enter", []).append(P.clone)
        return True
    for s in ST.statics_of([line], 0):
        if s[1] == "less":
            got = filter_fn(s[3])
            if got is not None:
                on.setdefault("wake", [])
                on.setdefault("less", []).append(
                    lambda g, src, card, n=s[2], ok=got[0]:
                    n if ok(g, card, None) else 0)
                return True
        if s[1] == "tokens" and s[2] != "treasure" and (s[2] > 1 or s[3]):
            on.setdefault("sees", []).append(P.doubled(
                max(1, s[2]), s[3] if isinstance(s[3], int) else 0))
            return True
        if s[1] == "lands":
            on.setdefault("lands", []).append(lambda g, n=s[2]: n)
            on.setdefault("enter", []).append(
                lambda g, src, n=s[2]: setattr(g, "land_drops",
                                               g.land_drops + n))
            return True
    m = TEAM.match(line)
    if m is None and TEAM_HAS.match(line):
        h = TEAM_HAS.match(line)
        if lent(h[3]) or "haste" in h[3]:
            m = [0, h[1] or 0, h[2] or 0]
    lord = next((s for s in ST.statics_of([line], 0) if s[1] == "lord"), None)
    if m or lord:
        p, t = (int(m[1]), int(m[2])) if m else lord[2:4]
        filt = "creature" if m else lord[5]
        other = line.startswith("other") or bool(lord and lord[6])
        got, kws = filter_fn(filt), lent(line.split('"')[0])
        haste = bool(re.search(r"\bhaste\b", line.split('"')[0]))
        if got is None or not (p or t or kws or haste):
            return False

        def mine(g, src, perm):
            return P.is_c(g, perm) and not (other and perm is src) \
                and got[0](g, perm.card, perm) \
                and (given is None or given(g, src))
        if p or t:
            on.setdefault("pump", []).append(
                lambda g, src, perm: (p, t) if mine(g, src, perm) else (0, 0))
        if kws:
            on.setdefault("grant", []).append(
                lambda g, src, perm, k: k in kws and mine(g, src, perm))
        if haste:
            def hurry(g, src, *_perm):
                for q in g.board:
                    if q.sick and mine(g, src, q):
                        q.sick = False
                        P.fire()
            on.setdefault("enter", []).append(hurry)
            on.setdefault("sees", []).append(hurry)
        return True
    m = SIZE.match(line)
    if m:
        def count(g, what=m[2]):
            if "hand" in what:
                return len(g.hand)
            if "graveyard" in what:
                return len(g.graveyard)
            kind = what[:-1].title()
            return sum(1 for q in g.board if (
                P.is_c(g, q) if kind == "Creature" else kind in q.card.types))
        both = "each" in m[1]
        fields["_sized"] = True
        on.setdefault("pump", []).append(
            lambda g, src, perm: (count(g), count(g) if both else 0)
            if perm is src else (0, 0))
        return True
    m = WITH_COUNTERS.match(line)
    if m:
        def grown(g, s, n=number(m[1])):
            s.counters += n
        on.setdefault("enter", []).append(grown)
        return True
    m = SIGNET.match(line)
    if m:                                           # {1} in, two out: one more
        fields["mana_ability"] = (1, frozenset(m[1].upper() + m[2].upper()))
        return True
    got = PRICED.match(line)
    if got and "add " not in line and "level" not in got[2]:
        price = priced(got[1])
        if price is None:
            return False
        es = effects(got[2], when="act")
        if "sacrifice" in got[1] and all(e[1] in ("scry", "surveil", "mill")
                                         for e in es):
            return False                       # not worth a body each turn
        acts = [a for a in (effect_fn(e, got[2], name) for e in es)
                if a is not None]
        if acts:
            on.setdefault("main2", []).append(bought(price, acts, given,
                                                     limit))
        return bool(acts)
    m = ROCK.match(line)
    if m:
        letters = {c.upper() for c in re.findall(r"\{([wubrgc])\}", m[1])}
        either = " or " in m[1]
        n = 1 if either or not letters else len(re.findall(r"\{", m[1]))
        n = 2 if m[1].startswith("two mana") else n
        fields["mana_ability"] = (n, frozenset(letters or "WUBRG"))
        return True
    m = re.match(r"^when (?:~|this creature) (exploits a creature|becomes "
                 r"monstrous|is turned face up), ", line)
    if m:
        ev = {"e": "exploit", "b": "monstrous", "i": "face up"}[m[1][0]]
        acts = [effect_fn(e, line, name) for e in effects(
            line[m.end():], when="etb")]
        for act in acts:
            if act is not None:
                on.setdefault(ev, []).append(
                    lambda g, s, act=act: act(g, s, 1))
        return any(acts)
    done, test = False, given
    m = WHETHER.match(line)
    if m:
        test = condition(m[1], specs, on)
        if test is None:
            return False

    def when_true(act):
        return act if act is None or test is None else (
            lambda g, s, k: act(g, s, k) if test(g, s) else None)
    own = PD.triggers_of(line)
    for when, filt, rest in own or ():
        for e in effects(rest, when=when):
            act = when_true(effect_fn(e, line, name))
            if act is not None:
                done |= hang(on, when, filt, act, line)
    if own:
        return done
    for when, cost in PD.when_of(line):
        tapped = "{t}" in line.split(":")[0]
        for e in effects(line, when=when, tapped=tapped):
            act = when_true(effect_fn(e, line, name))
            if act is None or when == "walker":
                continue
            if when in ("turn", "act", "sac"):
                ev = "main2" if when != "turn" else turn_event(line)
                if ev is None:
                    continue
                f = activated(act, cost, tapped, limit)
                if when == "sac":
                    if "mana_ability" in fields:     # a rock is kept
                        continue

                    def f(g, src, f=f):
                        fired = P.Cur.fires
                        f(g, src)
                        if P.Cur.fires > fired:
                            FX.bury(g, src)
                on.setdefault(ev, []).append(f)
                done = True
            else:
                done |= hang(on, when, "", act, line)
    return done


def cost_of(text) -> tuple:
    """({pips}, x pips): a hybrid is its first colour, X is `X`."""
    cost, x = {}, 0
    for s in re.findall(r"\{([^}]+)\}", text.split(" // ")[0]):
        if s == "X":
            x += X
        elif s.isdigit():
            if int(s):
                cost["gen"] = cost.get("gen", 0) + int(s)
        else:
            c = next((k for k in s if k in "WUBRGC"), None)
            if c:
                cost[c] = cost.get(c, 0) + 1
    if x:
        cost["gen"] = cost.get("gen", 0) + x
    return cost, x


def read(name) -> Proto:
    _learned()
    row = DB.find(name)
    front = row["type"].split(" // ")[0]
    types = frozenset(t for t in TYPES if t in front.split("\u2014")[0])
    cost, x = cost_of(row["cost"])

    def size(s):
        return int(s) if str(s).lstrip("-").isdigit() else 0
    kw = set(row["kw"])
    fields = dict(types=types, cost=cost, x_pips=x,
                  power=size(row.get("power", 0)),
                  toughness=size(row.get("toughness", 0)),
                  flying="Flying" in kw, haste="Haste" in kw,
                  lifelink="Lifelink" in kw,
                  indestructible="Indestructible" in kw,
                  tags=frozenset({"legendary"} if "Legendary" in front else ()))
    if not row["cost"] and "Land" not in front:       # 202.1b: suspend only
        fields["cost"] = {"gen": 99}
    specs = KC.specs(row)
    mine = specs.setdefault(name.split(" // ")[0], {})
    if name != name.split(" // ")[0]:
        specs[name] = mine
    text = row["text"]
    if " // " in name or " // " in row["name"]:            # the front alone
        text = text.split(" // ")[0]
    face = dict(oracle_text=text, type_line=front, keywords=row["kw"])
    m = re.search(r"Equip \{(\d+)\}", text)
    fields["_equip"] = int(m[1]) if m else 0
    on, done, left = {}, [], []
    lines = PD.lines_of(face, name)
    if "Saga" in front:
        acts, last = {}, 0
        for line in lines:
            m = CHAPTER.match(line)
            if m is None:
                (done if keyword_line(line, mine) else left).append(line)
                continue
            fs = [f for f in (effect_fn(e, m[2], name) for e in effects(
                m[2], when="etb")) if f is not None]
            (done if fs else left).append(line)
            for k in m[1].split(", "):
                last = max(last, ROMAN.get(k, 9))
                acts.setdefault(ROMAN.get(k, 9), []).extend(fs)
        if any(acts.values()):
            f = P.chapter(last, acts)
            on["enter"], on["pre"] = [f], [f]
    elif types & {"Instant", "Sorcery"}:
        lines = [l for l in lines if not keyword_line(l, mine)]
        whole = " ".join(lines)
        # "If this spell was kicked, ...": that sentence alone asks.
        parts = re.split(r"(?<=\.) ", whole)
        asks = [p for p in parts if KICKED.search(p)]
        whole = " ".join(p for p in parts if p not in asks)
        for p in asks:
            m = re.match(r"^if ([^,]*), ", p)
            test = condition(m[1], mine, on) if m and "instead" not in p \
                else None
            for e in effects(p[m.end():], when="cast") if test else ():
                act = effect_fn(e, p, name)
                if act is not None:
                    hang(on, "cast", "", lambda g, s, k, act=act, test=test:
                         act(g, s, k) if test(g, s) else None, p)
        got = [(e, effect_fn(e, whole, name))
               for e in effects(whole, when="cast")]
        for e, act in got:
            if act is None and e[:2] == ("answer", "all") and "C" in e[3]:
                # The engine's own sweeper, its gate with it (`wipe` cards).
                fields["tags"] = fields["tags"] | {"wipe"}
                done.append(f"wipe: {whole}")
                continue
            if act is not None:
                hang(on, "cast", "", act, whole)
            (left if act is None else done).append(f"{e[0]}: {whole}")
        if not got:
            left.append(whole)
    elif "Planeswalker" in front or "Land" in front or "Battle" in front:
        left = lines
    else:
        given = None
        for line in lines:
            m = LEVEL.match(line)
            if m and "Class" in front:                   # a Class, 716
                cost, n = PD.mana_of(m[1]), int(m[2])
                on.setdefault("main2", []).append(P.level_up(cost, n))
                given = P.at_level(n)
                done.append(line)
                continue
            if IDLE.match(line):
                continue
            (done if read_line(line, name, on, fields, mine, given)
             else left).append(line)
    fields.pop("_equip", None)
    sized = fields.pop("_sized", False)
    if not sized and not str(row.get("power", "0")).lstrip("-").isdigit():
        left.append("its power is " + str(row["power"]))
    specs = {k: v for k, v in specs.items() if v}
    return Proto(name, row, fields, on, done, left, specs)


def main() -> int:
    for name in sys.argv[1:]:
        p = read(name)
        print(f"{name}: {p.share:.0%} of its lines; events "
              f"{sorted(p.on) or '-'}")
        for mark, lines in (("+", p.read), ("-", p.unread)):
            for line in lines:
                print(f"   {mark} {line[:150]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
