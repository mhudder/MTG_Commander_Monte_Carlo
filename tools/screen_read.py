#!/usr/bin/env python3
"""A card's text, read into something `tools.screen_play` can play (§0z389).

    python -m tools.screen_read "Primeval Bounty" "Beast Whisperer"

THE READING IS THE POD CENSUS'S (`tools.pod_deck_census`: `triggers_of`,
`when_of`, `clause_effects`), a line at a time, so a rule fixed there is fixed
here. What this file adds: +1/+1 counters on your team, "creatures you control
get", Equipment's numbers and a mana rock's {T}.

A LINE NOTHING HERE CAN PLAY IS LISTED, `Proto.unread`, never guessed at: the
screen's number is of the lines that were read. Not played at all:
planeswalkers, lands, keywords a lord grants, cost reduction, extra turns and
combats, doublers, copies and theft.

JUDGEMENTS: X is 3; "a creature or player" is the player; a {T} or paid ability
is used once a turn, after combat, on mana nothing else wanted; a draw that is
not a "may" is taken even when it decks you.
"""
import dataclasses
import functools
import re
import sys

from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc import pod_events as PE
from edhmc.decks._evasion import LEGENDARY
from edhmc.engine import Card
from tools import card_db as DB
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
           "Reach": "REACH", "Flying": "FLYING"}
KEYWORD_LINE = re.compile(
    r"^(?:(?:flying|trample|menace|deathtouch|indestructible|vigilance|"
    r"first strike|double strike|reach|haste|lifelink|flash|hexproof|shroud|"
    r"ward[^,]*|defender|convoke|cycling [^,]*|equip [^,]*|"
    r"enchant creature[^,]*|protection from [^,]*)(?:, |$))+$")
TEAM_COUNTERS = re.compile(r"put (a|one|two|three) \+1/\+1 counters? on each "
                           r"(?:other )?creature you control")
ONE_COUNTERS = re.compile(r"put (a|one|two|three) \+1/\+1 counters? on "
                          r"(?:up to one |another )?target creature")
SIZE = re.compile(r"^~'s power( and toughness are each| is) equal to the number "
                  r"of (creatures|lands|artifacts|enchantments|cards in your "
                  r"hand|cards in your graveyard)(?: you control)?\.$")
WITH_COUNTERS = re.compile(r"^(?:this \w+|~) enters with (a|one|two|three|four|"
                           r"five) \+1/\+1 counters? on it\.$")
# True, and nothing a screen could price: neither read nor unread.
IDLE = re.compile(
    r"^(?:you have no maximum hand size|changeling|devoid|ascend|partner|"
    r"choose a background|storied|(?:this spell|~) can't be countered|"
    r"as (?:this \w+|~) enters, choose |activate only|fuse|"
    r"this creature can't block)")
FABRICATE = re.compile(r"^fabricate (\d)")
TEAM = re.compile(r"^(?:other )?creatures you control (?:get|have) "
                  r"\+(\d)/\+(\d)")
WORN = re.compile(r"^(?:equipped|enchanted) creature gets \+(\d+)/\+(\d+)")
ROCK = re.compile(r"^\{t\}: add ((?:\{[wubrgc]\})+|one mana of any (?:color|"
                  r"one color)|\{[wubrgc]\}(?: or \{[wubrgc]\})+|(?:\{[wubrgc]\}"
                  r", )+or \{[wubrgc]\}|two mana[^.]*)")
NUMBER = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


@dataclasses.dataclass
class Proto:
    name: str
    row: dict
    fields: dict            # Card fields, but for priority
    on: dict                # event -> [handler]
    read: list              # the lines played
    unread: list            # the lines that are not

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
        if "\u2014" in self.row["type"]:
            EV.CREATURE_SUBTYPES.setdefault(self.name, tuple(
                self.row["type"].split(" // ")[0].split("\u2014")[1].split()))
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
        return {ev: (total if ev == "pump" else every)(fs)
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
    out = [e for e in PD.clause_effects(line, when=when, tapped=tapped)]
    m = TEAM_COUNTERS.search(line)
    if m:
        out.append(("team", NUMBER[m[1]]))
    m = ONE_COUNTERS.search(line)
    if m:
        out.append(("best", NUMBER[m[1]]))
    return out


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


def activated(act, cost, tapped):
    def f(g, src):
        if tapped and (src.tapped or src.sick and src.card.is_creature):
            return
        if cost and not (P.spare(g) >= cost and g.pay({"gen": cost})):
            return
        if tapped:
            src.tapped = True
        act(g, src, 1)
    return f


GAINED = re.compile(r"^you(?:'ve)? gained (?:(\d+) or more )?life this turn$")
HAVE = re.compile(r"^you control (three|four|five|six|seven|\d+) or more "
                  r"(creatures|artifacts|lands|enchantments)$")
WHETHER = re.compile(r"^(?:when|whenever|at the beginning)\b[^.]*?, if ([^,]*),")


def condition(words):
    """test(g) of a trigger's "if ..." (603.4), or None: not read, and the
    ability is then not played."""
    m = GAINED.match(words)
    if m:
        return lambda g, n=int(m[1] or 1): P.S(g)["turn"].get("gained", 0) >= n
    if words == "you control a commander":
        return lambda g: bool(g.commander_cast)
    m = HAVE.match(words)
    if m:
        n = int(m[1]) if m[1].isdigit() else dict(
            three=3, four=4, five=5, six=6, seven=7)[m[1]]
        kind = m[2][:-1].title()
        return lambda g: sum(1 for q in g.board if (
            P.is_c(g, q) if kind == "Creature"
            else kind in q.card.types)) >= n
    return None


def wearer(on, p, t, cost):
    """Equipment: on your best creature, moved only when its host is gone."""
    def host(g):
        h = P.S(g)["host"]
        return h if h is not None and any(q is h for q in g.board) else None

    def equip(g, src):
        if host(g) is None and P.creatures(g):
            if not cost or P.spare(g) >= cost and g.pay({"gen": cost}):
                P.S(g)["host"] = P.best(g, [q for q in P.creatures(g)
                                            if not q.sick] or None)
                P.fire()
    on.setdefault("main" if cost else "enter", []).append(equip)
    on.setdefault("pump", []).append(
        lambda g, src, perm: (p, t) if perm is host(g) else (0, 0))


def read_line(line, name, on, fields, x=False) -> bool:
    """Hang what this line does. True if something of it is played."""
    if KEYWORD_LINE.match(line.rstrip(".")):
        return True
    m = WORN.match(line)
    if m:
        cost = fields.pop("_equip", 0)
        wearer(on, int(m[1]), int(m[2]), cost)
        return True
    m = TEAM.match(line)
    lord = next((s for s in ST.statics_of([line], 0) if s[1] == "lord"), None)
    if m or lord:
        p, t = (int(m[1]), int(m[2])) if m else lord[2:4]
        filt = "creature" if m else lord[5]
        other = line.startswith("other") or bool(lord and lord[6])
        got = filter_fn(filt)
        if got is None or not (p or t):
            return False
        on.setdefault("pump", []).append(
            lambda g, src, perm: (p, t) if P.is_c(g, perm) and not (
                other and perm is src) and got[0](g, perm.card, perm)
            else (0, 0))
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
        def grown(g, s, n=NUMBER[m[1]]):
            s.counters += n
        on.setdefault("enter", []).append(grown)
        return True
    m = FABRICATE.match(line)
    if m:
        on.setdefault("enter", []).append(lambda g, s, n=int(m[1]): P.tokens(
            g, n, 1, 1, "Servo", artifact=True))
        return True
    m = ROCK.match(line)
    if m:
        letters = {c.upper() for c in re.findall(r"\{([wubrgc])\}", m[1])}
        either = " or " in m[1]
        n = 1 if either or not letters else len(re.findall(r"\{", m[1]))
        n = 2 if m[1].startswith("two mana") else n
        fields["mana_ability"] = (n, frozenset(letters or "WUBRG"))
        return True
    done, test = False, None
    m = WHETHER.match(line)
    if m:
        test = condition(m[1])
        if test is None:
            return False

    def when_true(act):
        return act if act is None or test is None else (
            lambda g, s, k: act(g, s, k) if test(g) else None)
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
                f = activated(act, cost, tapped)
                if when == "sac":
                    if "mana_ability" in fields:     # a rock is kept
                        continue

                    def f(g, src, f=f):
                        fired = P.Cur.fires
                        f(g, src)
                        if P.Cur.fires > fired:
                            g.board.remove(src)
                            g.graveyard.append(src.card)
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
    text = row["text"].split("\n//\n")[0]
    face = dict(oracle_text=text, type_line=front, keywords=row["kw"])
    m = re.search(r"Equip \{(\d+)\}", text)
    fields["_equip"] = int(m[1]) if m else 0
    on, done, left = {}, [], []
    lines = PD.lines_of(face, name)
    if types & {"Instant", "Sorcery"}:
        whole = " ".join(lines)
        got = [(e, effect_fn(e, whole, name))
               for e in effects(whole, when="cast")]
        for e, act in got:
            if act is not None:
                hang(on, "cast", "", act, whole)
            (left if act is None else done).append(f"{e[0]}: {whole}")
        if not got:
            left.append(whole)
    elif "Planeswalker" in front or "Land" in front or "Battle" in front:
        left = lines
    else:
        for line in lines:
            if IDLE.match(line):
                continue
            (done if read_line(line, name, on, fields) else left).append(line)
    fields.pop("_equip", None)
    sized = fields.pop("_sized", False)
    if not sized and not str(row.get("power", "0")).lstrip("-").isdigit():
        left.append("its power is " + str(row["power"]))
    return Proto(name, row, fields, on, done, left)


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
