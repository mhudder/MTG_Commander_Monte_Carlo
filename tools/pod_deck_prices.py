"""What the pod's cards cost their own player, and what they ask first
(§0z396): `tools.pod_deck_census`'s third grammar. Every word here is played
by `edhmc/pod_prices.py`.

A PRICE is a list of alternatives, the first that can be paid is:

  ("sac", types, n, other)  n of its permanents of these letters ("L" a land)
  ("discard", n)   ("life", n), n "x" for as much as it chooses   ("mana", n)

  ("cost", alternatives)              to cast it at all (601.2f)
  (when, "if", (conditions), effects) asked as it resolves; "paid" among the
                                      conditions is a price it may pay
CONDITIONS, `cond_of`: ("true",), ("gained", n), ("attacked", n), ("toked",),
("commander",), ("city",), ("have", filter, n), ("lack", filter, n), ("lands",
n), ("behind",), ("hand", n), ("graveyard", what, n), ("notturn",).

A CONDITION OR PRICE NOBODY CAN READ LEAVES THE LINE UNREAD: a floor. Until
§0z396 such a trigger happened every turn, free.

EFFECTS: lose n (its own life; "mv" what the card just hit or raised is
worth), sacs n filter (its half of "each player sacrifices"), topdeck, bury n
(library to graveyard), landhand n, putland n, reclaim n (lands from its
graveyard to hand), everydraw n, amass n, construct, cascade n, discover n,
oneof how effects.
"""
import re

from tools import pod_deck_statics as G

X_LIFE = 2              # "you lose X life"
NUMS = {"a": 1, "an": 1, "one": 1, "another": 1, "two": 2, "three": 3,
        "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
        "ten": 10}
W = r"(\d+|an?|one|another|two|three|four|five|six|seven|eight|nine|ten)"
LETTER = {"creature": "C", "artifact": "A", "enchantment": "E", "land": "L",
          "planeswalker": "P", "permanent": "CAEPL",
          "nonland permanent": "CAEP", "token": "T"}


def num(word) -> int:
    return int(word) if word.isdigit() else NUMS[word]


# --------------------------------------------------------------------------
# Prices
# --------------------------------------------------------------------------
def one_price(words):
    """One alternative, or None."""
    words = re.sub(r"\byou control\b", "", words).strip(" .,")
    m = re.fullmatch(r"(?:pay )?\{(\d+|[wubrgc]|[wubrg]/[wubrg])\}", words)
    if m:
        return ("mana", int(m[1]) if m[1].isdigit() else 1)
    m = re.fullmatch(r"pay (\d+|x) life", words)
    if m:
        return ("life", "x" if m[1] == "x" else int(m[1]))
    m = re.fullmatch(rf"discard {W} cards?", words)
    if m:
        return ("discard", num(m[1]))
    if words in ("discard your hand", "discard all the cards in your hand"):
        return ("discard", 99)
    m = re.fullmatch(rf"sacrifice {W} (?:other )?(?:nontoken |green )?"
                     r"([a-z, ]+?)", words)
    if m:
        kinds = [k.strip() for k in re.split(r",? or |, ", m[2])]
        kinds = [LETTER.get(k) or LETTER.get(k[:-1]) for k in kinds]
        if None not in kinds:
            return ("sac", "".join(dict.fromkeys("".join(kinds))), num(m[1]),
                    m[1] == "another")
    return None


def price_of(words):
    """The alternatives of "sacrifice an artifact or discard a card"."""
    whole = one_price(words)
    if whole:
        return (whole,)
    parts = re.split(r" or (?=discard|pay|sacrifice)", words)
    out = tuple(one_price(p) for p in parts)
    return out if len(out) > 1 and None not in out else None


COST = re.compile(r"^as an additional cost to cast this spell, "
                  r"(?!you may)([^.]*)\.")
EAT_LAND = re.compile(r"^sacrifice a land\. ")


def cost_of(lines):
    """("cost", alternatives), (): none, or None: one nobody reads."""
    for line in lines:
        m = COST.match(line)
        if m:
            got = price_of(m[1])
            return (("cost", got),) if got else None
        if EAT_LAND.match(line):                        # Entish Restoration
            return (("cost", (("sac", "L", 1, False),)),)
    return ()


# --------------------------------------------------------------------------
# Conditions
# --------------------------------------------------------------------------
ALWAYS = re.compile(
    r"you cast (?:it|~|this spell)(?: from your hand)?|it's on the battlefield|"
    r"(?:this \w+|~) is (?:untapped|on the battlefield)|"
    r"(?:it doesn't have|you don't control another creature with) the same "
    r"name.*|.*(?:in the command zone or on the battlefield)")


def cond_of(words):
    """A condition as `pod_prices.holds` asks it, or None."""
    words = words.strip().replace("you've ", "you ")
    if ALWAYS.fullmatch(words):
        return ("true",)
    m = re.fullmatch(r"you gained (?:(\d+) or more )?life this turn", words)
    if m:
        return ("gained", int(m[1] or 1))
    if words == "you attacked this turn":
        return ("attacked", 1)
    m = re.fullmatch(r"you attacked with (\d+)", words)       # `heard_by`'s
    if m:
        return ("attacked", int(m[1]))
    if words == "you created a token this turn":
        return ("toked",)
    m = re.fullmatch(rf"there are {W} or more (creature )?cards in your "
                     r"graveyard", words) or re.fullmatch(
        rf"you have {W} or more (creature )?cards in your graveyard", words)
    if m:
        return ("graveyard", "dead" if m[2] else "yard", num(m[1]))
    if words == "you control your commander":
        return ("commander",)
    if words == "you have the city's blessing":
        return ("city",)
    if words in ("an opponent controls more lands than you",
                 "that player controls more lands than you"):
        return ("behind",)
    if words == "it isn't that player's turn":
        return ("notturn",)
    m = re.fullmatch(rf"you have fewer than {W} cards in hand", words)
    if m:
        return ("hand", num(m[1]))
    m = re.fullmatch(rf"you control {W} or more ([\w ]+?)(?: with [\w /+]+)?",
                     words)
    if m and " with " not in words:
        if m[2] == "lands":
            return ("lands", num(m[1]))
        filt = G.filter_of(m[2])
        return ("have", filt, num(m[1])) if filt else None
    m = re.fullmatch(r"you control an? (.+)", words)
    if m:
        filt = G.filter_of(m[1])
        return ("have", filt, 1) if filt else None
    m = re.fullmatch(r"you (?:control no|don't control an?) ([\w ]+)", words)
    if m and " with " not in words:
        filt = G.filter_of(m[1].replace("creature token", "creature"))
        return ("lack", filt, 1) if filt else None
    return None


MAY = re.compile(r"(?:^|\b)you may ((pay|sacrifice|discard|exile|tap|remove|"
                 r"return|reveal|put)\b[^.]*)\.$")
DO = re.compile(r"^(?:if|when|whenever) you do, ")
LEAD = re.compile(r"^,? ?if ([^,]*), ")
TAIL = re.compile(r"^(.*?) if ([^,.]*)\.$")
ONLY = re.compile(r"^activate only (?:.*?\band only )?if ([^.]*)\.$")
# A condition on the game. One on the card just seen ("if it's a land card")
# is not: its words are read as if it held.
STATE = re.compile(r"\b(?:you control|you have|you've|you gained|you attacked|"
                   r"you cast|you created|this turn|opponents?|life|graveyard|"
                   r"kicked|monarch|counters?|your hand|spent)\b")
QUOTED = re.compile(r'"[^"]*"')


def sentences(text) -> list:
    kept = []

    def hide(m):
        kept.append(m[0])
        return f"\x00{len(kept) - 1}\x00"
    parts = re.split(r"(?<=\.) (?!\u2022)", QUOTED.sub(hide, text.strip()))
    return [re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m[1])], p)
            for p in parts if p]


def gate(rest) -> list:
    """[((conditions), the words they guard)], in order: the words nobody
    asks anything of have none. What asks something nobody reads is left
    out."""
    base, rest = (), rest.strip()
    m = LEAD.match(rest)
    if m:
        got = cond_of(m[1])
        if got is None:
            return []
        base = () if got == ("true",) else (got,)
        rest = rest[m.end():]
    todo = sentences(rest)
    for s in todo:                                   # it guards all of it
        m = ONLY.match(s)
        if m:
            got = cond_of(m[1])
            if got is None:
                return []
            base += (got,)
    out, conds, words = [], base, []

    def shut():
        if words:
            out.append((conds, " ".join(words)))
            words.clear()
    price = None                       # of the "you may" just before
    for k, s in enumerate(todo):
        if s.startswith("activate only"):
            continue
        if DO.match(s) and price is not None:
            if price:
                shut()
                conds = conds + (("paid", price),)
                words.append(DO.sub("", s))
            price = None
            continue
        price = None
        m = MAY.search(s)
        if m and k + 1 < len(todo) and DO.match(todo[k + 1]):
            price = price_of(m[1]) or ()
            before = s[:m.start()].rstrip(" ,")
            if m[2] not in ("pay", "sacrifice", "discard"):
                before = s                    # what it may do is read itself
            if before and not re.fullmatch(r"[\w ]*then", before):
                words.append(before)
            continue
        m = LEAD.match(s)
        if m and STATE.search(m[1]):
            got = cond_of(m[1])
            if got is None or "instead" in s:
                if "a copy of this creature" in s:         # Scute Swarm asks
                    words.append(s)                        # as it resolves
                continue
            shut()
            out.append((conds + (() if got == ("true",) else (got,)),
                        s[m.end():]))
            continue
        m = TAIL.match(s)
        if m and STATE.search(m[2]) and "unless" not in s:
            got = cond_of(m[2])
            if got is not None:
                shut()
                out.append((conds + (() if got == ("true",) else (got,)),
                            m[1] + "."))
            continue
        words.append(s)
    shut()
    return out


def guard(conds, effects) -> list:
    """These effects behind their conditions, as the row has them."""
    if not effects or not conds:
        return list(effects)
    return [("if", conds, tuple(effects))]


# --------------------------------------------------------------------------
# Effects
# --------------------------------------------------------------------------
LOSE = re.compile(r"\byou (?:(?!opponent|player|unless|if )[^.\n])*?\blose "
                  r"(\d+|x) life|target player draws [^.\n]* and loses "
                  r"(\d+|x) life|deals (\d+) damage to you\b(?! and| or)")
BY_WORTH = re.compile(r"you lose life equal to (?:that|its|the) [^.\n]*mana "
                      r"value")
EACH_SACS = re.compile(rf"each player sacrifices {W} (nontoken )?creatures?")
ON_TOP = re.compile(r"search your library for[^\n]*(?:shuffle and put (?:that|"
                    r"the) card on top|put (?:that|the) card on top)")
TO_YARD = re.compile(rf"search your library for (?:up to )?{W} [^.\n]*?cards?, "
                     r"put (?:that card|them) into your graveyard")
ONE_EACH = re.compile(r"put one onto the battlefield tapped and the (?:other|"
                      r"rest) into your hand")
PUT_LAND = re.compile(r"you may put a land card from your hand onto the "
                      r"battlefield")
RECLAIM = re.compile(rf"return (?:up to )?{W} target land cards from your "
                     r"graveyard to your hand")
EVERY = re.compile(r"^that player draws (an additional|two additional) card")
CLUES = re.compile(r"\binvestigate(?: (twice))?(?! (?:that|x))\b|creates? an? "
                   r"clue token")
MILL = re.compile(rf"(?:^|\byou (?:may )?|\bthen |, )mill {W} cards?")
AGES = re.compile(r"^cumulative upkeep \{(\d+)\}$|^(?:vanishing|fading) (\d+)$")
AMASS = re.compile(r"\bamass (?:\w+ )?(\d+)")
DISCOVER = re.compile(r"\bdiscover (\d+)")


def effects(text, found) -> list:
    """What these words do that the first grammar has no word for, or read
    wrong. `found`: what it read, corrected in place."""
    out = []

    def drop(*what):
        found[:] = [e for e in found if e[0] not in what]
    if ON_TOP.search(text):
        drop("tutor")
        out.append(("topdeck", 1))
    m = TO_YARD.search(text)
    if m:
        drop("tutor")
        out.append(("bury", num(m[1])))
    if ONE_EACH.search(text):
        out.append(("landhand", 1))
    if PUT_LAND.search(text) and "from among" not in text:
        out.append(("putland", 1))
    m = RECLAIM.search(text)
    if m:
        drop("recur")
        out.append(("reclaim", num(m[1])))
    m = EVERY.search(text)
    if m:
        drop("draw")
        out.append(("everydraw", 2 if "two" in m[1] else 1))
    m = CLUES.search(text)
    if m:
        out.append(("clue", 2 if m[1] else 1))
    m = MILL.search(text)
    if m:
        out.append(("mill", num(m[1])))
    m = AMASS.search(text)
    if m:
        out.append(("amass", int(m[1])))
    m = DISCOVER.search(text)
    if m:
        out.append(("discover", int(m[1])))
    m = re.search(r"(?:^|, )(cascade(?:, cascade)*)$", text.strip())
    if m and "." not in text:
        out.append(("cascade", m[1].count("cascade")))
    if re.search(r"construct artifact creature tokens? with \"this token gets "
                 r"\+1/\+1 for each artifact you control", text):
        drop("token")
        out.append(("construct", 1))
    if any(e[0] == "wheel" for e in found):          # and each player's draw is
        drop("draw", "discard")                      # the caster's too
        if "greatest number of cards" in text:                    # Windfall
            found[:] = [("wheel", "most") if e[0] == "wheel" else e
                        for e in found]
        elif re.search(r"draws? that many cards", text):
            found[:] = [("wheel", "own" if "minus one" not in text
                         else "less") if e[0] == "wheel" else e
                        for e in found]
    m = EACH_SACS.search(text)
    if m:
        out.append(("sacs", num(m[1]), "nontoken" if m[2] else ""))
    return out


def ages_of(line) -> list:
    """What makes it leave in time: ("ages", 1, mana), ("vanish", turns)."""
    m = AGES.match(line)
    if m is None:
        return []
    return [("turn", "ages", int(m[1])) if m[1] else
            ("turn", "vanish", int(m[2]))]


def losses(text, x) -> list:
    """What its own player loses for it."""
    if "burden counter" in text:                 # The One Ring's own effect
        return []
    if BY_WORTH.search(text):
        return [("lose", "mv")]
    m = LOSE.search(text)
    if not m:
        return []
    n = next(k for k in m.groups() if k)
    return [("lose", X_LIFE if n == "x" else int(n))]


# --------------------------------------------------------------------------
# What a sweeper or a removal spell may not touch
# --------------------------------------------------------------------------
KINDS = r"(artifact|enchantment|creature|land|black|white|blue|red|green|token)"


def limit_of(seg) -> str:
    """The filter (`pod_events.fits`) of these words, "" for none read."""
    out = []
    m = re.search(r"with power (\d+) or (greater|less)", seg)
    if m:
        out.append(f"power{'>=' if m[2] == 'greater' else '<='}{m[1]}")
    m = re.search(r"with mana value (\d+) or less", seg)
    if m:
        out.append(f"mv<={m[1]}")
    m = re.search(rf"\bnon-?{KINDS}(?:, non-?{KINDS})?\b", seg)
    for w in (m.groups() if m else ()):
        if w and w not in ("land", "creature"):
            out.append("nontoken" if w == "token" else "!" + w)
    if re.search(r"aren't of the chosen type|other than the chosen type", seg):
        out.append("!chosen")
    if re.search(r"aren't legendary|\bnonlegendary\b", seg):
        out.append("nonlegendary")
    if "one or more colors" in seg:
        out.append("!colorless")
    if re.search(r"creatures? with flying", seg):
        out.append("flying")
    m = re.search(r"\bnon-(\w+) creatures?", seg)
    if m and m[1] in G.KINS:
        out.append("!kin:" + m[1])
    m = re.search(r"\b(?:all|target) (\w+?)s?(?: creatures?)?$", seg.strip())
    if m and m[1] in G.KINS:
        out.append("kin:" + m[1])
    return "+".join(dict.fromkeys(out))
