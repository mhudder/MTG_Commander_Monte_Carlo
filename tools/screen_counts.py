"""What a card's text COUNTS, and whose kind it speaks of, for `screen_read`.

    counted(line, what)  f(g, src) of "draw a card for each Elf you control",
                         "X, where X is the number of ...", "life equal to the
                         greatest power among creatures you control"; None if
                         nothing is counted for that effect, or it is not read
    kin_of(line)         ("elf", the line said of any creature): the engine's
                         and the census's words know card types, not creature
                         types, so the line is read without its type and the
                         type is asked of what the filter lets by
                         (`screen_read.KIN`). "*" is THE CHOSEN TYPE: your
                         library's commonest one (`chosen`)

Not read: devotion, what an opponent has, "this turn", a sacrificed creature.
A count stops at 20 of anything: a game that far ahead is won.
"""
import functools
import re
from collections import Counter

from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc.decks import _evasion as EV
from tools import card_db as DB
from tools import screen_play as P

MOST = 20
# Counters that are a number on a card and nothing else (122.1).
MARK = (r"(?!lore|time|stun|shield|loyalty|poison|finality|level|fade|age|"
        r"flying|indestructible|lifelink|trample|first|double|menace|vigilance|"
        r"hexproof|reach|deathtouch|defense|bribery)[a-z]+")
TYPES = {"creature", "artifact", "enchantment", "land", "planeswalker"}
COLOURS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
NOUN = re.compile(
    r"^(?P<other>other )?(?P<adj>(?:tapped |untapped |attacking |nontoken |"
    r"token |legendary |nonland |noncreature |basic |multicolored |colorless )*)"
    r"(?P<noun>[\w' -]+?)(?: tokens?)?(?: with power (?P<pw>\d) or greater)? "
    r"(?:you control|on the battlefield)\b(?: with power (?P<p2>\d) or "
    r"greater)?")
YARD = re.compile(r"^(?P<noun>[\w, /]*?) ?cards? in your graveyard\b")
UNIT = r"(a|an|one|two|three|four|\d+) "
# effect -> how a line says that ITS size is the count: "N ... for each",
# "X ...", or "equal to".
SAYS = {k: re.compile(v) for k, v in {
    "draw": rf"draws? (?:{UNIT}(?:additional )?cards? for each|x cards|(?:a "
            r"number of )?cards equal to|that many cards)",
    "life": rf"gains? (?:{UNIT}life for each|x life|life equal to)",
    "loss": rf"(?:loses?|lose) (?:{UNIT}life for each|x life|life equal to)|"
            rf"deals? (?:{UNIT}damage(?: to [^.]*?)? for each|x damage|damage"
            r"(?: to [^.]*?)? equal to)",
    "token": rf"creates? (?:{UNIT}[^.]*?tokens?(?: with [^.]*?)? for each|x |a "
             r"number of|that many)",
    "size": r"creates? (?:an?|two|three|x) x/x ",
    "counter": rf"puts? (?:{UNIT}\+1/\+1 counters? on [^.]*? for each|x \+1/\+1|"
               r"a number of \+1/\+1 counters)",
    "pump": rf"gets? \+x/\+(?:x|0)|gets? \+1/\+1(?: until end of turn)? for each",
    "mana": rf"add (?:x mana|(?:{UNIT}mana|\{{\w\}}) [^.]*?for each|an amount of "
            r"[^.]*?equal to|\{\w\} for each)",
}.items()}
WHAT = {"drain": "loss", "ping": "loss", "hurt": "loss", "treasure": "token",
        "boost": "pump", "bleed": "loss", "grow": "counter", "best": "counter", "team": "counter"}
AFTER = (re.compile(r"where x is ([^.]*)"), re.compile(r"for each ([^.]*)"),
         re.compile(r"equal to ([^.]*)"))


@functools.lru_cache(None)
def kinds() -> dict:
    """{a creature type or its plural, lower case: the type}."""
    out = {}
    for r in DB.load().values():
        for face in r["type"].split(" // "):
            if "\u2014" in face and ("Creature" in face or "Kindred" in face):
                for w in face.split("\u2014")[1].split():
                    out[w.lower()] = w.lower()
    odd = {"elf": "elves", "dwarf": "dwarves", "wolf": "wolves",
           "mouse": "mice", "fungus": "fungi", "octopus": "octopuses",
           "werewolf": "werewolves", "ox": "oxen", "thief": "thieves"}
    for k in list(out):
        out[odd.get(k) or (k[:-1] + "ies" if k.endswith("y") and k[-2:-1]
                           not in "aeou" else k + "es" if k.endswith(
                               ("s", "x", "ch")) else k + "s")] = k
    for w in ("creature", "creatures", "card", "cards", "spell", "spells",
              "artifact", "the", "time", "hero", "equipment", "vehicle"):
        out.pop(w, None)
    return out


def chosen(g) -> str:
    """The creature type an "as it enters, choose a creature type" names."""
    v = P.S(g)["var"]
    if "chosen" not in v:
        n = Counter(k for zone in (g.library, g.hand, g.graveyard, [
            p.card for p in g.board]) for c in zone if c.is_creature
            for k in EV.CREATURE_SUBTYPES.get(c.name, ()))
        v["chosen"] = max(sorted(n), key=n.get).lower() if n else "none"
    return v["chosen"]


def is_kin(g, kin, c, perm=None) -> bool:
    if kin == "*":
        if c.name == P.Cur.name:
            return True             # "is the chosen type in addition to ..."
        kin = chosen(g)
    return kin in {k.lower() for k in (
        EN.creature_types(g, perm) if perm is not None
        else EV.CREATURE_SUBTYPES.get(c.name, ()))}


CHOSEN = re.compile(r"\b(creatures?|spells?)( you control| you cast)? of the "
                    r"chosen type( you control)?")
KIN_WAYS = (                       # (pattern with {K}, the line without it)
    (r"^(other |each other |each )?{K}s? (?:creatures )?you control (get|have|"
     r"gain)s?\b", r"\1creatures you control \2"),
    (r"^other {K}s? (get|have)\b", r"other creatures you control \1"),
    (r"^{K} (?:creature |permanent )?spells you cast cost",
     r"creature spells you cast cost"),
    (r"\bwhenever (a|an|another|one or more)(?: other)?(?: nontoken)? {K}s?"
     r"(?: you control| under your control)? (enters?|dies?|die|attacks?|deals?|"
     r"deal)\b", r"whenever \1 creature you control \2"),
    (r"\bwhenever you cast an? {K} (?:creature |permanent )?spell",
     "whenever you cast a creature spell"),
    (r"(~|this creature) or another {K} you control (enters|dies|attacks)",
     r"\1 or another creature you control \2"),
)


@functools.lru_cache(None)
def _ways():
    k = "|".join(sorted(map(re.escape, kinds()), key=len, reverse=True))
    return [(re.compile(p.replace("{K}s?", rf"(?P<k>{k})").replace(
        "{K}", rf"(?P<k>{k})")), into) for p, into in KIN_WAYS]


def kin_of(line):
    """(the type a line is about, the line about creatures), or None."""
    if "of the chosen type" in line:
        return "*", CHOSEN.sub(lambda m: (
            "creature" + ("s" if m[1].endswith("s") else "") + " you control"
            if m[1].startswith("creature") and "cost" not in line else
            "creature spells" + (m[2] or "") if m[1] == "spells" else
            "creature spell" if m[1] == "spell" else m[1]), line).replace(
                "creature creature", "creature").replace(
                "creatures you cast", "creature spells you cast")
    if not re.search(r"^(?:other |each )|whenever |spells you cast|you control "
                     r"(?:get|have|gain)", line):
        return None
    for pat, into in _ways():
        m = pat.search(line)
        if m:
            # The groups before and after the type keep their order.
            groups = [x for i, x in enumerate(m.groups(), 1)
                      if i != pat.groupindex["k"]]
            new = re.sub(r"\\(\d)", lambda d: groups[int(d[1]) - 1] or "", into)
            return kinds()[m["k"]], line[:m.start()] + new + line[m.end():]
    return None


@functools.lru_cache(None)
def printed(name) -> frozenset:
    """The words of a card's type line."""
    row = DB.find(name)
    return frozenset(row["type"].split()) if row else frozenset()


def cards_of(text):
    """ok(g, card) of "... card(s)" as a search or a look names it ("an Elf or
    artifact card with mana value 3 or less"), or None: a word is not read."""
    text = text.strip().lower()
    m = re.search(r" with mana value (\d+|x) or (less|greater)", text)
    if m:
        text = text.replace(m[0], "")
    elif " with " in text or " named " in text:
        return None
    said = text
    text = re.sub(r"\b(?:a|an|up to|one|two|three|x|any number of|different|"
                  r"cards?|and/or|and|or|,|all|that|of them|target|you own|"
                  r"revealed this way)\b",
                  " ", text.replace(",", " "))
    alts, must = [], []
    # "a Dragon creature card" is one, not any creature; "an artifact creature
    # card" is both.
    words = text.split()
    for i in range(len(words) - 1, 0, -1):
        if words[i] in ("creature", "permanent") and words[i - 1] in kinds():
            del words[i]
        elif words[i] == "creature" and re.search(
                rf"\b{words[i - 1]} creature\b", said) and words[i - 1] in (
                    "artifact", "enchantment"):
            w = words.pop(i - 1).title()
            must.append(lambda g, c, w=w: w in c.types)
    for w in words:
        w = w if w not in ("instants", "creatures", "artifacts", "lands") \
            else w[:-1]
        if w in TYPES | {"instant", "sorcery"}:
            alts.append(lambda g, c, w=w.title(): w in c.types)
        elif w == "permanent":
            alts.append(lambda g, c: c.is_permanent)
        elif w in ("nonland", "noncreature", "nonartifact", "nonenchantment"):
            must.append(lambda g, c, w=w[3:].title(): w not in c.types)
        elif w == "legendary":
            must.append(lambda g, c: "legendary" in c.tags
                        or c.name in EV.LEGENDARY)
        elif w in ("plains", "island", "swamp", "mountain", "forest"):
            alts.append(lambda g, c, w=w.title(): c.name == w or w in
                        EV.LAND_SUBTYPES.get(c.name, ()))
        elif w == "basic":
            must.append(lambda g, c: c.name in EN.BASIC_LAND_NAMES)
        elif w == "nonlegendary":
            must.append(lambda g, c: "legendary" not in c.tags
                        and c.name not in EV.LEGENDARY)
        elif w in COLOURS:
            must.append(lambda g, c, w=COLOURS[w]: w in EN.colours_of(c))
        elif w in ("aura", "equipment", "vehicle", "spacecraft", "saga",
                   "shrine", "food", "class"):
            alts.append(lambda g, c, w=w.title(): w in printed(c.name))
        elif w in kinds():
            alts.append(lambda g, c, w=kinds()[w]: is_kin(g, w, c))
        elif w == "chosen" or w == "type":
            alts.append(lambda g, c: is_kin(g, "*", c))
        elif w == "colorless":
            must.append(lambda g, c: not c.is_land and not EN.colours_of(c))
        else:
            return None
    if m:
        n = 3 if m[1] == "x" else int(m[1])
        must.append((lambda g, c: c.free_mv <= n) if m[2] == "less"
                    else lambda g, c: c.free_mv >= n)
    return lambda g, c: all(f(g, c) for f in must) and (
        not alts or any(f(g, c) for f in alts))


def _noun(text):
    """f(g, src) of the noun phrase a count is of, or None."""
    text = text.strip()
    m = re.match(r"^(twice |half )?(?:the )?(?:total )?(?:number of )?(.*)$",
                 text)
    by, text = {"twice ": 2, "half ": 0.5}.get(m[1], 1), m[2]
    f = _count(text)
    return f if f is None or by == 1 else lambda g, s: int(by * f(g, s))


def _count(text):
    if re.match(r"^(?:cards? in your hand)\b", text):
        return lambda g, s: len(g.hand)
    if re.match(r"^(?:opponents?(?: you have)?|(?:other )?players?)\b(?! who| "
                r"that|'s?)", text):
        return lambda g, s: len(OPP.living(g)) + text.startswith("player")
    if re.match(r"^(?:~|this (?:creature|artifact|enchantment)|its)(?:'s)? "
                r"power\b", text) or text.startswith("its power"):
        return lambda g, s: g.power_of(s) if s is not None \
            and s.card.is_creature else P.S(g).get("it", (0, 0))[0] \
            if text.startswith("its") else 0
    if re.match(r"^\+1/\+1 counters? on (?:~|it|this)", text):
        return lambda g, s: s.counters if s is not None else 0
    m = re.match(rf"^(?!\+)({MARK}) counters? on (?:~|it|this)", text)
    if m:
        return lambda g, s, kind=m[1]: P.marked(g, s, kind)
    m = re.match(r"^(?:the )?(greatest|total) (power|mana value) (?:among|of) "
                 r"(other )?(\w+?)s you control", text)
    if m and m[4] in TYPES | {"permanent"}:
        take = max if m[1] == "greatest" else sum

        def most(g, s):
            pool = [p for p in g.board if (
                P.is_c(g, p) if m[4] == "creature" else m[4] == "permanent"
                or m[4].title() in p.card.types) and not (m[3] and p is s)]
            return take([0, *(g.power_of(p) if m[2] == "power"
                              else p.card.free_mv for p in pool)])
        return most
    m = re.match(r"^your devotion to (white|blue|black|red|green)\b(?! and)",
                 text)
    if m:
        return lambda g, s, c="U" if m[1] == "blue" else m[1][0].upper(): \
            EN.devotion(g, c)
    m = re.match(r"^(?:the )?(?:that|sacrificed) creature(?:'s)? (?:'s )?"
                 r"(power|mana value)\b", text)
    if m:                     # the one that entered, or that paid for this
        return lambda g, s, i=m[1] != "power": P.S(g).get("it", (0, 0))[i]
    if re.match(r"^the power of target creature you control|^target creature's "
                r"power", text):
        return lambda g, s: max([0, *(g.power_of(p) for p in P.creatures(g))])
    if re.match(r"^~'s power\b", text):
        return lambda g, s: g.power_of(s) if s is not None else 0
    if re.match(r"^creatures? that died this turn", text):
        return lambda g, s: P.S(g)["turn"].get("dead", 0) \
            + P.S(g)["turn"].get("poddead", 0)
    if re.match(r"^basic land types? among lands you control", text):
        def domain(g, s):
            return len({k for p in g.board if p.card.is_land for k in
                        EV.LAND_SUBTYPES.get(p.card.name, (p.card.name,))
                        if k in ("Plains", "Island", "Swamp", "Mountain",
                                 "Forest")})
        return domain
    m = YARD.match(text)
    if m:
        words = [w for w in re.split(r"[^a-z]+", m["noun"])
                 if w not in ("and", "or", "")]
        if not all(w in TYPES | {"instant", "sorcery", "noncreature",
                                 "nonland", "permanent"} for w in words):
            return None

        def yard(g, s):
            n = 0
            for c in g.graveyard:
                low = {t.lower() for t in c.types}
                on = [w for w in words if w in TYPES | {"instant", "sorcery"}]
                n += (not on or bool(low & set(on))) and not (
                    "noncreature" in words and c.is_creature
                    or "nonland" in words and c.is_land
                    or "permanent" in words and low & {"instant", "sorcery"})
            return n
        return yard
    m = NOUN.match(text)
    if m is None:
        return None
    small = re.match(r" with power (\d) or less", text[m.end():])
    if not small and re.match(r",? (?:with|without|that|whose|of|named|other than"
                              r"|and each)\b", text[m.end():]):
        return None                                # a limit not read
    adj, noun = m["adj"].split(), m["noun"]
    words = [w.rstrip("s") for w in re.split(r" and/or | and | or |, ", noun)]
    kin = [kinds().get(w) for w in re.split(r" and/or | and | or |, ", noun)]
    if not all(w in TYPES | {"permanent", "token"} or k
               for w, k in zip(words, kin)):
        return None
    if set(adj) & {"multicolored", "basic"}:
        return None
    pw = int(m["pw"] or m["p2"] or -99)

    def there(g, s):
        n = 0
        for p in g.board:
            c = p.card
            if m["other"] and p is s:
                continue
            if not any(w == "permanent" or w == "token" and p.is_token
                       or w == "creature" and P.is_c(g, p)
                       or w in TYPES and w != "creature"
                       and w.title() in c.types
                       or k is not None and is_kin(g, k, c, p)
                       for w, k in zip(words, kin)):
                continue
            if "tapped" in adj and not p.tapped \
                    or "untapped" in adj and p.tapped \
                    or "nontoken" in adj and p.is_token \
                    or "token" in adj and not p.is_token \
                    or "attacking" in adj and not p.tapped \
                    or "nonland" in adj and c.is_land \
                    or "noncreature" in adj and P.is_c(g, p) \
                    or "colorless" in adj and EN.colours_of(c) \
                    or "legendary" in adj and "legendary" not in c.tags \
                    and c.name not in EV.LEGENDARY:
                continue
            if pw > 0 and g.power_of(p) < pw or small \
                    and g.power_of(p) > int(small[1]):
                continue
            n += 1
        piles = getattr(g, "tokens", None)         # Treasures kept as a count
        if isinstance(piles, dict) and ("artifact" in words
                                        or "token" in words):
            n += sum(piles.values())
        return n
    return there


@functools.lru_cache(None)
def counted(line, what):
    """f(g, src) -> how much effect `what` of this line is, or None: it is not
    a count, or not one read here."""
    says = SAYS.get(WHAT.get(what, what))
    for s in re.split(r"(?<=\.) ", line) if says else ():
        m = says.search(s)
        if m is None:
            continue
        n = next((x for x in m.groups() if x), None)
        # "for each" and "equal to" follow the verb; "where X is" may not.
        rest = s[m.end():]
        if " x " in m[0] + " " or m[0].rstrip().endswith("x"):
            got = AFTER[0].search(s)
            text = got and got[1]
        else:
            text = rest
        f = _noun(text) if text else None
        if f is None and re.search(r"number of$|that many$", m[0]):
            got = AFTER[2].search(rest)
            f = _noun(got[1]) if got else None
        if f is None:
            return None
        unit = WORDS.get(n) or int(n) if n else 1
        return lambda g, src: min(MOST, int(unit * f(g, src)))
    return None
