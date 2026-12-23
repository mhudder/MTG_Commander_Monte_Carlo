"""What the pod's cards do for a moment, or copy, or count (§0z363):
`tools.pod_deck_census`'s second grammar, beside `pod_deck_statics`. Every
word here is read by `edhmc/pod_tricks.py` or `edhmc/pod_copies.py`.

Effects, each after its `when` as every other:

  mana n              that much mana, this turn
  untap n what        "lands", "rocks" (artifacts) or "all": n of them make
                      their mana again
  pump p t kws whom   +p/+t and keywords until end of turn; an X is ("x",
                      what it counts, only the others, times)
  copy types whose how    a creature that enters as a copy
  twin types whose n  tokens that are copies of one
  copythat            tokens that are copies of what entered (the event's)
  doubletokens        for each token it controls, another
  blink n             n of its creatures leave and come back
  raise whose n       creature cards from "mine" or "all" graveyards, n of them
  exchange            Living Death
  landsback           every land card of its graveyard onto the battlefield
  proliferate n
  shield              protection from everything until its next turn
  again               an extra turn after this one

`outlet` lines are ("food", effect, mana, taps, *args); an outlet that only
scries has the effect "none".

Statics: free, size, taps, dorks, taplands, untaps, double, tapped.
"""
import re

from tools import pod_deck_statics as G

COLOUR_BIT = {"white": 1, "blue": 2, "black": 4, "red": 8, "green": 16}
WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
FOR_EACH = 3
ALL = 99
SELF = r"(?:this [\w-]+|~)"

# --------------------------------------------------------------------------
# What a number counts
# --------------------------------------------------------------------------
COUNTS = (
    (r"cards? in your hand", "hand"),
    (r"creature cards? in your graveyard", "dead"),
    (r"creature cards? in all graveyards", "alldead"),
    (r"cards? in all graveyards", "allcards"),
    (r"instant (?:and|or) sorcery cards? in your graveyard|instant and/or "
     r"sorcery cards? in your graveyard", "spells"),
    (r"colors? among permanents you control", "colours"),
    (r"greatest power among creatures you control", "power"),
    (r"lands? you control", "lands"),
    (r"artifacts? and/or enchantments? you control", "artifact|enchantment"),
    (r"(?:other )?([\w ]+?) (?:you control|on the battlefield)", None),
)


def count_of(words):
    """("hand", "lands", ... or a filter of `pod_events`, whether it counts
    "other" ones), or None."""
    if re.search(r"counters? on|(?:you control|battlefield) with|types among",
                 words):
        return None
    words = re.sub(r"^.*?(?:number of|for each) ", "", words)
    for pat, what in COUNTS:
        m = re.search(pat, words)
        if not m:
            continue
        other = bool(re.search(r"\bother\b", words[:m.end()]))
        if what is None:
            filt = G.filter_of(re.sub(r"\b(?:the number of|each|for|of)\b", "",
                                      m[1]).strip())
            return None if not filt else (filt, other)
        return what, other
    return None


# --------------------------------------------------------------------------
# Effects
# --------------------------------------------------------------------------
KWS = "|".join(G.GRANTS)
PUMP = re.compile(
    rf"(?P<what>(?:other )?[\w ,-]*?creatures you control|[\w -]+? you control|"
    rf"(?:each other |all )?attacking creatures?(?: you control)?|"
    rf"it|~|this creature)"
    rf"(?P<first> gain [^.\n]*? and)? (?:each )?(?P<verb>gets?|gains?) "
    rf"(?:\+(?P<p>\d|x)/\+(?P<t>\d|x))?(?P<rest>[^.\n]*?)until end of turn"
    rf"(?P<tail>[^\n.]*)")
LEAD = re.compile(r"until end of turn, (?P<body>[^.\n]*)")
MANA = re.compile(r"\badd ((?:\{[wubrgc]\})+)")
MANA_WORDS = re.compile(r"\badd (one|two|three|x) mana")
UNTAP = re.compile(r"untap (?P<n>up to (?:one|two|three|four|five)|all|each|"
                   r"target|two target)(?: target)? (?P<what>[\w ,]*?)"
                   r"(?:\.|$| you control| during)")
TWIN = re.compile(r"create (?P<n>an?|one|two|three|x|\w+) (?:tapped )?(?:and "
                  r"attacking )?tokens? that(?:'s| are| is) (?:a )?cop(?:y|ies) "
                  r"of (?P<seg>[^.\n]*)")
AS_COPY = re.compile(rf"(?:you may have )?{SELF} enters? (?:the battlefield )?"
                     r"(?:tapped )?as a copy of (?:an?|any) (?P<seg>[^.\n]*)")
BLINK = re.compile(r"exile (?P<n>up to one|up to two|two|any number of|x|"
                   r"another)? ?(?:other )?target[^.\n]*you control[^.\n]*"
                   r"(?:\.|,)?(?: then)? return")


def types_named(seg) -> str:
    if "permanent" in seg:
        return "CAEP"
    return "".join(k for k, w in (("C", "creature"), ("A", "artifact"),
                                  ("E", "enchantment")) if w in seg)


HEARS = ("enters", "attacks")            # "it" is what the trigger heard


def pump_of(text, when=None):
    """(power, toughness, keywords, whom) or None: `whom` a filter, "self",
    "that" (what the trigger heard), "one" (a target) or "attackers". Power
    "x" is ("x", what it counts, "other")."""
    m = PUMP.search(text)
    lead = LEAD.search(text)
    if lead and (m is None or lead.start() < m.start()):
        m = PUMP.search(lead["body"] + " until end of turn")
        if m is None:
            return None
        text = lead["body"]
    if m is None:
        return None
    rest = " ".join(m[k] or "" for k in ("first", "rest", "tail"))
    kws = tuple(dict.fromkeys(
        {"shroud": "hexproof"}.get(k, k)
        for k in re.findall(KWS, rest)))
    p, t = m["p"], m["t"]
    if p is None:                       # "gain trample and get +X/+X"
        more = re.search(r"gets? \+(\d|x)/\+(\d|x)", rest)
        p, t = more.groups() if more else (None, None)
    if p is None and not kws:
        return None

    def size(x):
        if x is None:
            return 0
        if x != "x":
            each = re.match(r" for each (.*)", m["tail"] or "")
            if not each or x == "0":
                return int(x)
            fight = re.match(r"other attacking ([\w]+)( that shares)?", each[1])
            if fight:
                filt = "chosen" if fight[2] else G.filter_of(fight[1])
                return ("x", "attacking:" + filt, True, int(x)) if filt else 0
            got = count_of(each[0])
            return ("x",) + got + (int(x),) if got else int(x)
        got = count_of(text[text.find("where x is"):]) \
            if "where x is" in text else None
        return ("x",) + got + (1,) if got else \
            0 if "where x is" in text else -1
    what = m["what"].strip()
    if what in ("it", "~", "this creature"):
        filt = ("that" if what == "it" and when in HEARS else
                "one" if when in (None, "cast") else "self")
    elif "target" in text[max(0, m.start() - 12):m.start()] + what:
        filt = "one"
    elif "attacking" in what:
        filt = "attackers"
    else:
        who = re.sub(r"^.*?(?:,| then| turn) ", "", what)
        who = re.sub(r"\b(?:other|and|you control|each)\b", "", who).strip()
        who = who.replace("non-human", "nonhuman")
        filt = "creature" if who in ("creatures", "nonhuman creatures") \
            else G.filter_of(who)
        if filt is None or filt in ("artifact", "enchantment", "land", ""):
            return None
    return size(p), size(t), kws, filt


def number(word) -> int:
    word = (word or "one").replace("up to ", "").replace(" target", "")
    return {"all": ALL, "each": ALL, "target": 1, "any number of": ALL,
            "another": 1, "x": -1}.get(word) or WORDS.get(word, 1)


def effects(text, when, tapped=False) -> list:
    """The effects of this grammar in these words. `tapped`: they are an
    ability with {T} in its cost, whose mana is the census's `makes`."""
    out = []
    bare = re.sub(r'"[^"]*"', "", text)
    m = None if tapped else MANA.search(bare)
    if m and "for each" in bare[m.start():]:
        got = count_of(bare[bare.find("for each"):])
        out.append(("mana", ("x",) + got + (1,)
                    if got and got[0] == "creature"
                    else FOR_EACH))
    elif m and " or " not in bare[m.end():m.end() + 4]:
        out.append(("mana", m[1].count("{")))
    elif m:
        out.append(("mana", 1))
    elif not tapped and MANA_WORDS.search(bare):
        n = MANA_WORDS.search(bare)[1]
        out.append(("mana", FOR_EACH if n == "x" else WORDS[n]))
    m = UNTAP.search(bare)
    if m and ("additional combat" not in bare or "land" in m["what"]):
        what = m["what"].strip()
        if "land" in what and "nonland" not in what:
            out.append(("untap", number(m["n"]), "lands"))
        elif "nonland permanents" in what:
            out.append(("untap", ALL, "rocks"))
        elif "artifact" in what:
            out.append(("untap", number(m["n"]), "rocks"))
    p = pump_of(bare, when)
    if p:
        out.append(("pump",) + p)
    m = AS_COPY.search(bare)
    if m:
        whose = "mine" if "you control" in m["seg"] else "any"
        types = types_named(m["seg"])
        if "C" in types:
            out.append(("copy", types, whose, bool(re.search(
                r"additional \+1/\+1 counter", bare))))
    m = TWIN.search(bare)
    if m:
        seg = m["seg"].split(", except")[0]
        n = number(m["n"])
        if when in ("enters", "etb", "ydies") and re.search(
                r"\bit\b|that creature|that permanent|that token", seg):
            out.append(("copythat", 1))
        elif re.search(r"\btarget\b|equipped creature", seg):
            types = "C" if "equipped" in seg or "token" in seg \
                else types_named(seg)
            if "C" in types and "graveyard" not in bare:
                out.append(("twin", max(1, n), "C", "token" if "token" in seg
                            else "mine" if "you control" in seg
                            or "equipped" in seg else "any",
                            "haste" in bare))
        elif re.search(r"\bthis creature\b|~", seg) and when == "landfall":
            out.append(("copythis", 1))
        elif "that permanent" in seg and "for each token you control" in bare:
            out.append(("doubletokens", 1))
    m = BLINK.search(bare)
    if m and "graveyard" not in bare:
        out.append(("blink", number(m["n"])))
    if re.search(r"\bproliferate", bare) and "would proliferate" not in bare \
            and "whenever you proliferate" not in bare:
        out.append(("proliferate", 2 if "proliferate twice" in bare else 1))
    if re.search(r"exiles all creature cards from their graveyard, then "
                 r"sacrifices all creatures", bare):
        out.append(("exchange", 1))
    elif re.search(r"all creature cards from all graveyards onto the "
                   r"battlefield", bare):
        out.append(("raise", ALL, "all", 0))
    elif re.search(r"returns? (?:all|each) creature cards?[^.\n]* (?:chosen "
                   r"(?:this way|type) )?from (?:your|their) graveyard to the "
                   r"battlefield", bare):
        m = re.search(r"mana value (\d+) or less|power (\d+) or less", bare)
        out.append(("raise", ALL, "each" if "each player" in bare else "mine",
                    int(m[1] or m[2]) if m else 0))
    elif re.search(r"two target creature cards in your graveyard\. sacrifice a "
                   r"creature", bare):
        out.append(("raise", 2, "victim", 0))
    if re.search(r"return all land cards from your graveyard to the "
                 r"battlefield", bare):
        out.append(("landsback", ALL))
    if "you gain protection from everything until your next turn" in bare:
        out.append(("shield", 1))
    if re.search(r"(?:(?<!they )take|target player takes) an extra turn "
                 r"after this one", bare) \
            and when in (None, "cast", "etb", "hit"):
        out.append(("again", 1))
    if tapped:
        out = [e for e in out if e[0] not in ("untap",)]
    return out


# --------------------------------------------------------------------------
# A free sacrifice outlet
# --------------------------------------------------------------------------
FOOD = re.compile(r"^(?:[\w' ]+ \u2014 )?(?P<pre>(?:\{[^}]+\}|pay \d life|,| )*)"
                  r"sacrifice (?P<other>a|another) (?:nontoken )?"
                  r"(?P<what>creature|artifact or creature|creature or "
                  r"artifact|goblin|elf|zombie|token)(?: token)?: (?P<text>.*)$")


def food_of(line):
    """(mana, taps, itself, the words of its effect) or None."""
    m = FOOD.match(line)
    if m is None:
        return None
    pre = m["pre"]
    if "{x}" in pre:
        return None
    cost = sum(int(x) if x.isdigit() else 0 if x == "t" else 1
               for x in re.findall(r"\{([^}]+)\}", pre))
    return cost, "{t}" in pre, m["other"] == "a", m["text"]


# --------------------------------------------------------------------------
# Statics
# --------------------------------------------------------------------------
OWN_SIZE = re.compile(
    rf"^{SELF}(?:'s)? (?P<which>power and toughness are each|power is|"
    r"toughness is) equal to (?P<words>[^.\n]*)")
OWN_BONUS = re.compile(rf"^{SELF} gets \+(\d)/\+(\d) for each (?P<words>[^.\n]*)")
TAPS = re.compile(r"\{t\}: (?P<words>[^\n]*)")
TEAM_TAPS = re.compile(r"(?P<who>[\w ]*?)creatures? (?:tokens? )?you control "
                       r"ha(?:ve|s) [^\"\n]*\"\{t\}: add (?:one mana|\{)")


def statics(lines, creature=False) -> list:
    """See the module's docstring; `pod_deck_statics.statics_of` calls this."""
    out = []

    def add(*what):
        out.append(("static",) + what)
    for line in lines:
        if re.search(r"if you control a commander, you may cast this spell "
                     r"without paying its mana cost", line):
            add("free", "commander", 0, 0, 0)
        m = re.search(r"(?:pay (\d) life and )?exile (a|two) (\w+) cards? from "
                      r"your hand rather than pay this spell's mana cost", line)
        if m and m[3] in COLOUR_BIT:
            add("free", "notmine" if "if it's not your turn" in line
                else "pitch", COLOUR_BIT[m[3]], int(m[1] or 0), WORDS[m[2]])
        m = OWN_SIZE.match(line)
        if m and creature:
            got = count_of(m["words"])
            if got:
                add("size", *got, "power" in m["which"],
                    "toughness" in m["which"], 1, 1, True)
        m = OWN_BONUS.match(line)
        if m and creature and "counter" not in line:
            got = count_of(m["words"])
            if got:
                add("size", *got, m[1] != "0", m[2] != "0", int(m[1]),
                    int(m[2]), False)
        m = TEAM_TAPS.search(line)
        if m:
            add("dorks", "token" if "token" in m[0].split("you control")[0]
                else "legendary" if "legendary" in m["who"] else "creature")
        m = TAPS.search(re.sub(r'"[^"]*"', "", line))
        if m and creature and line.index("{t}") == 0 or (
                m and creature and re.match(r"^[\w' ]+\u2014 \{t\}", line)):
            words = m["words"]
            sym = re.search(r"^add ((?:\{[wubrgc]\})+)(?! or|,)", words)
            each = re.search(r"for each|equal to|where x is", words)
            if each and "add" in words:
                got = ("self", False) if re.search(
                    r"(?:~'s|this creature's) power", words) else \
                    count_of(words[each.start():])
                if got:
                    add("taps", *got)
            elif sym and sym[1].count("{") > 1:
                need = 4 if "power 4 or greater" in line else 0
                add("taps", sym[1].count("{"), need)
        m = re.match(r"^whenever you tap a (land|swamp|forest|creature|nonland "
                     r"permanent) for mana, add (?:an additional )?", line)
        if m and "monarch" not in line:
            add("taplands", m[1], 1)
        m = re.match(r"^if you tap a (permanent|basic land) for mana, it "
                     r"produces (twice|three times)", line)
        if m:
            add("taplands", m[1], 1 if m[2] == "twice" else 2)
        m = re.match(r"^untap all (permanents|artifacts|creatures|lands) you "
                     r"control during each other player's untap step", line)
        if m:
            add("untaps", m[1])
        m = re.search(r"if a (source|creature)(?: you control)? would deal "
                      r"(noncombat |combat )?damage to (?:an opponent or a |a |"
                      r"an opponent)[^.]*(double|triple) that damage", line)
        if m and ("you control would" in line or "an opponent or a permanent"
                  in line):
            add("double", 2 if m[3] == "double" else 3,
                (m[2] or "").strip() or m[1])
        m = re.match(r"^(?:[\w ]+ \u2014 )?(permanents|creatures|artifacts and "
                     r"creatures|artifacts|creatures and nonbasic lands) your "
                     r"opponents control enter tapped", line)
        if m:
            add("tapped", "CA" if m[1] in ("permanents", "artifacts and "
                                           "creatures") else
                "A" if m[1] == "artifacts" else "C")
    return out


# --------------------------------------------------------------------------
# A protection spell, and an overrun
# --------------------------------------------------------------------------
def saves(low):
    """(what it saves, the ways) of a protection spell, or None. "you": your
    life can't change."""
    ways = set()
    if "phase out" in low or "phases out" in low:
        ways.add("phase")
    if re.search(r"(?:gain|gains|have)[^.\n]*indestructible", low):
        ways.add("indestructible")
    if re.search(r"(?:gain|gains|have)[^.\n]*(?:hexproof|shroud|protection "
                 r"from)", low):
        ways.add("hexproof")
    if "choose new targets for target spell" in low:
        return "one", ("redirect",)
    if not ways:
        return None
    if "your life total can't change" in low:
        ways.add("life")
    if re.search(r"(?:all )?permanents you control[^.\n]*(?:gain|phase)|"
                 r"any number of (?:other )?(?:target )?(?:nonland )?permanents",
                 low):
        scope = "all"
    elif re.search(r"(?<!target )creatures you control (?:also )?gain|"
                   r"target creatures phase out|creatures you control "
                   r"(?:phase|get)", low):
        scope = "creatures"
    else:
        scope = "one"
    return scope, tuple(sorted(ways))
