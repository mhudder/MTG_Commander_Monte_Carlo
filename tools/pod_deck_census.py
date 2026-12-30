#!/usr/bin/env python3
"""The decks the pod plays: whole lists, one commander each, by bracket.

    python -m tools.pod_deck_census            # print the census
    python -m tools.pod_deck_census --write    # regenerate edhmc/decks/_pod_decks.py
    python -m tools.pod_deck_census --fetch    # refresh the lists (EDHREC, minutes)

QUEUE ITEM 62, THE POD PLAYS REAL DECKS (§0z348). Each opponent is one of the
`TOP` commanders that led most decks in the past two years, at the pod's own
bracket (2 Core, 3 Upgraded, 4 Optimized), and its 99 are EDHREC's AVERAGE
DECK for that commander at that bracket: a real singleton list in the
commander's colours, with its lands, its curve and its own removal. The lists
are a committed SNAPSHOT (`results/edhrec_pod_decks.json`); only `--fetch`
contacts the site. Every card's text and numbers are Scryfall's.

A CARD IS ONE ROW: (name, types, mana value, kind, data, effects, pips,
makes, colours, subtypes, legendary). `types` is letters: L land, C creature, A artifact, E
enchantment, P planeswalker, B battle, I instant, S sorcery. THE KIND, and its
data:

  land      whether it enters tapped (a condition or a payment is read as met)
  creature  its body: (mana value, power, toughness, flies, reach, black,
            keywords, taps for mana, stays home, ward), `pod_body_census`'s
  perm      the role row of `pod_permanent_census` (a rock is role "mana")
  ramp      how many lands it puts onto the battlefield
  answer    (scope "one", "all", "theirs" or "edict", what it does to what it hits, the
            types it hits, how many, toughness at most, mana value at least,
            the mana its overload costs or 0)
  counter   what it counters
  protect   saves its own creatures or permanents, at instant speed: ("all",
            "creatures" or "one", the ways it does)
  finisher  a team pump or extra combat with no use before the last turn
  spell     anything else: its effects are all it does

THE EFFECTS are (when, what, n...), read a line at a time by `effects_of`.
`when`: "etb" as it enters, "attack", "hit" (combat damage to a player),
"dies" (itself), "turn" (its upkeep, or a {T} ability: once on each of its
controller's turns, §0z344's judgement), "end" (its end step), "act" (an ability that costs mana) and "walker" (one that
costs loyalty): their cost is the first number after `what`; "sac" (it
sacrifices itself, the mana first), "cast" (a spell resolving). `what`: draw,
treasure, token (n, power, toughness, flies), drain (each opponent),
ping (one player), life,
tutor, ramp, grow (+1/+1 counters on itself), recur (a creature card to hand 0
or battlefield 1), discard (each opponent), wheel (each player's hand for
seven new cards), answer (as above), anthem. THE NUMBERS NO TEXT GIVES are
judgements: X is -1 on a spell with X in its cost (what the mana left over
makes it) and `X_ELSE` (2) otherwise; "for each" is `FOR_EACH` (3); a cost that shrinks with
the board or the graveyard is `CHEAPER_BY` (5) less. Of a
"choose one" only one mode is taken, by the order of `MODES`.
What works for a moment, copies or counts is `tools.pod_deck_tricks`'s.
A line no rule reads does nothing: a FLOOR, counted in the printed census.

A TRIGGER THAT WAITS FOR AN EVENT has its own `when` in place of "turn", and a
FILTER right after `what`: (when, what, filter, n...). The filter says which
spells, creatures or cards it hears and how often (`tools.pod_deck_statics`
has the grammar, "" is all of them). You, an opponent, any player casts:
"ycast", "ocast", "acast"; draws "ydraw", "odraw"; discards "ydiscard",
"odiscard"; a creature entering "enters", "oenters"; one dying "death" (its
controller's, itself with them), "ydies" (another of its), "odies"; "olose" (an
opponent loses life); "gain" (it gains life), "landfall", "play" (a land it
plays), "attacks" (each of its attackers), "hits" (each that deals combat
damage to a player), "swing" (once an attack), "asac" and "ysac" (a sacrifice,
anyone's or its), "ycount" (counters put on its creature), "yleave" (a creature
leaves its graveyard), "worn" (what it is attached to hits
a player). Those an opponent sets off end with the generic mana that player
may pay to stop it, or 0. `what` can then be "hurt" too: that player loses
life; and a number can be -3, "that much". One whose event or filter names a
word the grammar does not know does nothing (until §0z396, once a turn).

PRICES AND CONDITIONS (§0z396) are `tools.pod_deck_prices`'s: ("cost", ...)
to cast it, and (when, "if", conditions, effects). A few cards no rule fits
are rows of `tools.pod_deck_fixes`, read last.

STATIC ABILITIES (§0z360) are ("static", what, ...), listed by
`pod_deck_statics.statics_of`. A {T} ability with a cost besides mana (a
sacrifice, a discard) is not read: Bolas's Citadel once drained 10 a turn free.

STEALING is (when, "steal", types, forever, "one" or "all"): the letters of
CAEP it can take, and False if it is given back (until end of turn, or with a
Saga). A steal limited by power, mana value or the like, or aimed at a thing
not targeted, is not read.

PROTECTION: a creature's keywords also hold "pro:X" and "hex:X" for what its
own keyword lines give it protection or hexproof from (X: W, U, B, R, G,
multicolored, monocolored, creatures, artifacts, enchantments, planeswalkers,
instants, sorceries, everything).

COLOUR MASKS are W 1, U 2, B 4, R 8, G 16, C (colourless) 32. `pips` is one
mask per coloured symbol of the front face's cost, sorted; a hybrid is both
its colours, and Phyrexian and {2/W} symbols are left out. `makes` is what one
tap of a land, a mana rock or a mana creature can make; a fetch land makes
what it can find. `colours` is the front face's colours.
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error

from tools import pod_body_census as BODY
from tools import pod_permanent_census as PERM
from tools import pod_deck_statics as G
from tools import pod_deck_combats as CB
from tools import pod_deck_razing as RZ
from tools import pod_deck_poison as PO
from tools import pod_deck_fixes as FX
from tools import pod_deck_gifts as GF
from tools import pod_deck_prices as P
from tools import pod_deck_tricks as T
from tools.pod_body_census import EDHREC, REMINDER, _get, by_name
from tools.pod_body_census import SNAPSHOT as COMMANDERS
from tools.tag_flying import own_keyword
from tools.removal_census import (LAND_FETCH, classify, classify_counter,
                                  fate_of)

SNAPSHOT = "results/edhrec_pod_decks.json"
TOP = 300
BRACKETS = {2: "core", 3: "upgraded", 4: "optimized"}
MIN_DECKS = 20          # fewer lists of that bracket is no average


def slug(name: str) -> str:
    """EDHREC's page name for a commander."""
    s = unicodedata.normalize("NFKD", name.split(" // ")[0])
    s = s.encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[',.!?\"():]", "", s)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def fetch() -> None:
    ranked = json.load(open(COMMANDERS))["commanders"]
    names = sorted(ranked, key=ranked.get, reverse=True)[:TOP]
    cards, at, decks, missed = [], {}, [], []
    for n, name in enumerate(names):
        for b, word in BRACKETS.items():
            page = f"average-decks/{slug(name)}/{word}.json"
            try:
                d = _get(EDHREC + page)
            except urllib.error.HTTPError as e:
                missed.append([name, b, e.code])
                time.sleep(0.25)
                continue
            built = int((d.get("bracket_counts") or {}).get(str(b), 0))
            lst = {}
            for group in d["deck"]["cards"].values():
                for card, k in group:
                    lst[card] = lst.get(card, 0) + int(k)
            for card in lst:
                if card not in at:
                    at[card] = len(cards)
                    cards.append(card)
            decks.append([d["deck"]["commander"], b, ranked[name], built,
                          sorted([at[c], k] for c, k in lst.items())])
            time.sleep(0.25)
        if n % 25 == 0:
            print(n, name, len(decks), len(cards), flush=True)
    snap = {"fetched": time.strftime("%Y-%m-%d"), "cards": cards,
            "decks": decks, "missed": missed}
    with open(SNAPSHOT, "w") as f:
        json.dump(snap, f, separators=(",", ":"))
    print(f"wrote {SNAPSHOT}: {len(decks)} decks, {len(cards)} cards, "
          f"{len(missed)} missed")


OUT = "edhmc/decks/_pod_decks.py"
X_ELSE, FOR_EACH = 2, 3
CHEAPER_BY = 5          # "costs {1} less for each", delve, affinity
BIT = {"W": 1, "U": 2, "B": 4, "R": 8, "G": 16, "C": 32}
ANY = 31
BASIC_BIT = {"plains": 1, "island": 2, "swamp": 4, "mountain": 8,
             "forest": 16}
MODES = ("answer", "steal", "draw", "tutor", "token", "treasure", "ramp",
         "raise", "exchange", "twin", "doubletokens", "recur", "drain", "ping",
         "wheel", "discard", "blink", "pump", "mana", "untap", "proliferate",
         "grow", "life")
N = {"a": 1, "an": 1, "one": 1, "another": 1, "two": 2, "three": 3, "four": 4,
     "five": 5, "six": 6, "seven": 7, "x": -1, "that many": -1, "a number of": -1}
NUM = r"(\d+|an?|one|another|two|three|four|five|six|seven|x|that many|a number of)"
LETTERS = (("L", "Land"), ("C", "Creature"), ("A", "Artifact"),
           ("E", "Enchantment"), ("P", "Planeswalker"), ("B", "Battle"),
           ("I", "Instant"), ("S", "Sorcery"))


def num(word) -> int:
    return int(word) if word.isdigit() else N[word]


def types_of(line) -> str:
    return "".join(k for k, w in LETTERS if w in line)


WHOLE = {"creature": "C", "artifact": "A", "enchantment": "E",
         "planeswalker": "P"}


def scope_types(seg) -> str:
    """The letters a wipe's or a target's words name."""
    if re.search(r"noncreature (?:, nonland )?permanent|noncreature, nonland",
                 seg):
        return "AEP"
    if "permanent" in seg:
        return "CAEP"
    out = "".join(k for w, k in WHOLE.items()
                  if re.search(rf"(?<!non)\b{w}s?\b", seg))
    return out


# Flickerwisp: what it exiles returns at once or by the end of the turn.
FLICKER = re.compile(r"exile [^.\n]*target[^\n]*\breturn (?:it|that card|those "
                     r"cards|them|the exiled card)[^.\n]* to the battlefield "
                     r"under (?:its|their) owner")


def answer_of(text):
    """The "answer" data of this text, or None: `removal_census.classify`'s
    reading, then what the clause can hit."""
    if re.search(r"each (?:other )?(?:player|opponent) sacrifices (?:a|two) "
                 r"(?:nontoken )?creature", text.lower()):
        return ("edict", "dies", "C", 1, 99, 0, 0)
    m = re.search(r"deals? (\d+|x) damage (?:divided[^.\n]*|to any target)",
                  text.lower())
    if m:                                    # Lightning Bolt, Inferno Titan
        return ("one", "destroy", "C", 1,
                -1 if m.group(1) == "x" else int(m.group(1)), 0, 0)
    hit = classify(text)
    if hit is None or re.search(r"destroy all lands", text.lower()):
        m = re.search(r"(destroy|exile) (all lands|target (?:nonbasic )?land\b(?! card)"
                      r"|target artifact, enchantment, or (?:nonbasic )?land)",
                      text.lower())             # §0z366
        if m is None and "return target artifact, creature, enchantment, or " \
                "planeswalker to its owner's hand" in text.lower():
            return ("one", "hand", "CAEP", 1, 99, 0, 0)          # Otawara
        if m is None:
            return None
        if m[2] == "all lands":
            return ("all", m[1], "L", 99, 99, 0, 0)
        return ("one", m[1], ("AEL" if "artifact" in m[2] else "L")
                + "*" * ("nonbasic" in m[2]), 1, 99, 0, 0)
    kind, cls, clause = hit
    low = text.lower()
    short = clause
    if len(clause) == 120 and clause in low:       # `classify` cuts it there
        at = low.index(clause)
        clause = low[at:(low.find(".", at + 119) + 1 or len(low))].strip()
    m = re.search(r"overload ((?:\{[^}]+\})+)", text.lower())
    over = mana_of(m.group(1)) if m else 0
    if "you control" in clause and "don't control" not in clause \
            and kind == "spot":
        return None
    m = re.search(r"deals (\d+|x) damage", clause)
    try:
        fate = "destroy" if cls == "destroy" else fate_of("", clause)
    except ValueError:
        return None
    most = 99
    if m:
        most = -1 if m.group(1) == "x" else int(m.group(1))
    m = re.search(r"-(\d+|x)/-(\d+|x)", clause)
    if m:
        most = -1 if m.group(2) == "x" else int(m.group(2))
    if kind == "wipe":
        segs = re.findall(r"\b(?:destroy|exile|return|sacrifices?) (?:all|each)"
                          r"([^.\n]*)", text.lower()) or [clause]
        named = "".join(scope_types(s.split(" that ")[0]) for s in segs)
        types = "".join(k for k in ("CP" if most < 99 else "CAEP")
                        if k in named) or "C"
        if most == 99 and any(re.search(r"permanents?", s)
                              and RZ.lands_too(s) for s in segs):
            types += "L"
        theirs = "your opponents control" in clause or "don't control" in clause
        limit = P.limit_of(segs[0]) if len(segs) == 1 else ""
        return ("theirs" if theirs else "all", fate, types, 99, most, 0,
                over) + ((limit,) if limit else ())
    if "target" not in clause:
        return ("edict", "dies", "C", 1, 99, 0, 0) if "sacrifices" in clause \
            else None
    seg = clause.split("target ", 1)[1] if "target " in clause else clause
    if re.match(r"(?:[\w-]+ ){0,4}cards?\b", seg) or (
            fate == "exile" and FLICKER.search(text.lower())):
        return None                    # a card elsewhere; it comes back
    types = scope_types(short.split("target ", 1)[-1])
    if not types:                                  # an edict: the smallest
        return ("edict", "dies", "C", 1, 99, 0, 0) if "sacrifices" in clause \
            else None
    if RZ.lands_too(seg.split(". ")[0]):
        types += "L"
    pre = clause[:clause.find("target ")]
    n = 3 if "three" in pre else 2 if "two" in pre else 1
    m = re.search(r"mana value (\d+) or greater", seg)
    limit = P.limit_of(re.split(r"\. |, (?!non)", seg)[0])
    return ("one", fate, types, n, most, int(m.group(1)) if m else 0,
            over) + ((limit,) if limit else ())


# (what, pattern, reader of the match) -- every one that a clause matches.
def _token(m):
    return (num(m.group(1)), int(m.group(2)), int(m.group(3)),
            "flying" in m.group(0)) + _kin(m.group(0))


def _most(m) -> tuple:
    """The mana value the card may have, one more field (Sun Titan)."""
    k = re.search(r"mana value (\d+) or less", m.group(0))
    return (int(k[1]),) if k else ()


def _kin(text) -> tuple:
    """The subtypes of the tokens, one more field if they have any."""
    m = re.search(r"\d+/\d+ (.*?)creature token", text)
    kin = tuple(w for w in (m[1].split() if m else ()) if w in G.KINS)
    return (kin,) if kin else ()


EFFECTS = (
    ("treasure", rf"creates? (?:a \w+ token or )?{NUM} (?:tapped )?treasure "
                 r"token",
     lambda m: (num(m.group(1)),)),
    ("token", rf"creates? {NUM} (?:tapped )?(?:and attacking )?(?:legendary )?"
              r"(\d+)/(\d+)[^.\n]*creature tokens?(?:[^.\n]*flying)?", _token),
    ("draw", rf"(?<!opponent )(?<!opponents )draws? {NUM} (?:additional )?cards?",
     lambda m: (num(m.group(1)),)),
    ("draw", rf"top [^.\n]*cards? of your library[\s\S]*?put {NUM} "
             rf"(?:of (?:them|those cards|that)|[^.\n]*card[^.\n]*?) into your "
             rf"hand", lambda m: (num(m.group(1)),)),
    ("draw", r"draws? cards equal to", lambda m: (FOR_EACH,)),
    ("draw", r"one pile into your hand", lambda m: (3,)),
    ("wheel", r"each player (?:discards their hand|shuffles their hand|"
              r"discards all the cards in their hand)[^.\n]*"
              r"draws?", lambda m: (7,)),
    ("draw", r"(?:exile|look at) the top (?:card|two cards|three cards)[^.\n]*"
             r"[\s\S]{0,80}you may (?:play|cast)", lambda m: (1,)),
    ("drain", rf"each (?:opponent|player) loses {NUM} life",
     lambda m: (num(m.group(1)),)),
    ("drain", rf"deals? {NUM} damage to each (?:opponent|player)",
     lambda m: (num(m.group(1)),)),
    ("drain", r"deals damage equal to [^.\n]* to each opponent",
     lambda m: (FOR_EACH,)),
    ("ping", rf"(?:target opponent|target player|that player|defending "
             rf"player) loses {NUM} life", lambda m: (num(m.group(1)),)),
    ("ping", rf"deals? {NUM} damage (?:divided|to (?:any target|target player|"
             rf"target opponent|that player))", lambda m: (num(m.group(1)),)),
    ("ping", r"deals damage equal to [^.\n]* to (?:any target|target player|"
             r"target opponent|that player)", lambda m: (FOR_EACH,)),
    ("life", rf"you gain {NUM} life", lambda m: (num(m.group(1)),)),
    ("life", r"you gain that much life", lambda m: (AMOUNT,)),
    ("ping", r"(?:target opponent|target player) loses that much life",
     lambda m: (AMOUNT,)),
    ("grow", rf"put {NUM} \+1/\+1 counters? on (?:this|it\b|~)",
     lambda m: (num(m.group(1)),)),
    ("discard", rf"(?:each opponent|target player|target opponent|that player)"
                rf" discards {NUM} card", lambda m: (num(m.group(1)),)),
    ("recur", r"(?:return|put)[^.\n]*(?:creature|permanent) card[^.\n]*from "
              r"(?:your|a) graveyard (?:to|onto) the battlefield",
     lambda m: (1,) + _most(m)),
    ("recur", r"return enchanted creature card to the battlefield under your",
     lambda m: (1,)),                            # Animate Dead
    ("recur", r"return[^.\n]*card[^.\n]*from your graveyard to your hand",
     lambda m: (0,)),
)
SELF = r"(?:this [\w-]+|~)"
ENTERS = re.compile(rf"^when(?:ever)? {SELF}(?: or [^,]*?)? enters|"
                    r"^when you cast this spell(?!, if)")
ATTACKS = re.compile(rf"^when(?:ever)? (?:{SELF}(?: enters or)?|equipped "
                     rf"creature) attacks")
HITS = re.compile(rf"^when(?:ever)? (?:{SELF}|equipped creature|enchanted "
                  rf"creature)[^,]*deals? (?:combat )?damage to (?:a player|an "
                  rf"opponent|one or)")
DIES = re.compile(rf"^when(?:ever)? {SELF}(?: (?:enters )?or [^,]*?)? dies|"
                  rf"^when(?:ever)? {SELF} is put into a graveyard")
DEATHS = re.compile(rf"^whenever (?:{SELF} or )?(?:another|a|one or more other|"
                    rf"one or more)(?: nontoken)? creatures?(?: you control)? "
                    rf"dies?")
WORN = re.compile(r"^when(?:ever)? (?:equipped|enchanted) creature dies")
TRIGGER = re.compile(r"^(?:when|whenever|at)\b[^,]*,")
REPEATS = re.compile(r"^at the beginning of (?!combat on each opponent)")
TAPS = re.compile(r"^(?:\{[^}]+\},? ?)*\{t\}[^:]*:")
MANA = re.compile(r"^((?:\{(?:\d+|[wubrgcx/p2]+)\})+)[^:\n]*:")
LOYALTY = re.compile(r"^(?:\+\d+|0|[\u2212-]\d+|\u2212x): ")


BASIC_FETCH = re.compile(r"search your library for (a|up to two)[^.\n]*"
                         r"(?:plains|island|swamp|mountain|forest)[^.\n]*card"
                         r"[^.\n]*onto the battlefield")


# The triggers with a `when` of their own (`pod_deck_statics.heard_by`), and the
# ones of them that carry no filter, the opponent's own death trigger.
UNFILTERED = ("etb", "death", "dies")
AMOUNT = -3                 # as much as was gained or lost
THAT = ("ocast", "acast", "odraw", "oenters", "odies", "odiscard")
TAXED = ("ocast", "acast", "odraw")
ONCE = re.compile(r"triggers only once each turn|only once each turn|"
                  r"been chosen this turn")
RESOLVED = re.compile(r" if this is the (?:first|second|third) time.*$")
PAY = re.compile(r"^ (?:if [^,]*, )?you may pay \{(\d+|[wubrgc])\}\. if you do,")
LOOT = re.compile(r"draw (an?|one|two|three|four) cards?(?:, then|\. if you do,"
                  r") discard (an?|one|two|three) cards?")


def triggers_of(line):
    """[(when, filter or None, the words after the condition)], None: no
    event of `heard_by`'s; []: one that is not read."""
    whens, rest = G.heard_by(line)
    if not whens:
        return None
    rest = RESOLVED.sub("", rest)
    limit = "@once" if ONCE.search(rest) else ""
    m = PAY.match(rest)
    if m:
        limit += "$" + (m[1] if m[1].isdigit() else "1")
        rest = " " + rest[m.end():]
    if "that player's opponents" in rest:
        return []
    out = []
    for when, filt in whens:
        if when == "death" and limit.startswith("@"):
            when, filt = "ydies", "creature"             # Morbid Opportunist
        if when in TAXED and "unless" in rest and not tax_of(line):
            return []                    # a way out that is not mana
        if filt is not None and "@" in filt and limit.startswith("@"):
            filt = filt.split("@")[0]            # once a turn covers "one or
        out.append((when, None if filt is None else filt + limit, rest))  # more"
    return out


def tax_of(line) -> int:
    if re.search(r"pays \{x\}, where x is this creature's power", line):
        return 1                                 # Esper Sentinel is a 1/1
    m = re.search(r"unless (?:that player pays|they pay) \{(\d+)\}|"
                  r"that player may pay \{(\d+)\}\. if the player doesn't",
                  line)
    return int(m.group(1) or m.group(2)) if m else 0


STEAL = re.compile(r"(?P<verb>gain control of|exchange control of"
                   r"(?: [^.\n]*? and)?) "
                   r"(?P<q>(?:up to (?:one|two|three) )?(?:(?:one|two|three|x|"
                   r"any number of) )?(?:other |another )?target|all|each) "
                   r"(?P<seg>[^.\n]*)")
# Limits the tuple cannot carry: left unread, a floor.
LIMITED = re.compile(r"\bwith\b|\bif\b|controlled by a player|less than|"
                     r"\bspells?\b|\byou own\b")
WORN_STEAL = re.compile(r"^you control enchanted (creature|permanent|artifact|"
                        r"planeswalker|enchantment)\b")


def steal_of(text):
    """((types, forever, "one" or "all"), the text without that sentence), or
    (None, text). Control given to another player is no steal."""
    bare = re.sub(r'"[^"]*"', "", text)
    m = re.search(r"all creatures[^.\n]*? and gain control of them[^.\n]*", bare)
    if m:
        return (("C", "until end of turn" not in m.group(0), "all"),
                bare.replace(m.group(0), ""))
    for m in STEAL.finditer(bare):
        start = max(bare.rfind(".", 0, m.start()),
                    bare.rfind("\n", 0, m.start())) + 1
        end = m.end()
        before, seg = bare[start:m.start()], m.group("seg")
        if re.search(r"(?:opponent|player)s? (?:may |each )?$", before):
            continue
        if re.search(r"sacrifice that creature unless", bare):
            continue                             # kept only if paid for
        hit = re.split(r"\buntil\b|\bfor as long\b|\bas long\b|\bduring\b|"
                       r"\bcontrolled by different\b", seg)[0]
        if LIMITED.search(hit) or "spell" in m.group("verb"):
            continue
        types = scope_types(re.split(r"\bthat (?:player|opponent) controls|"
                                     r"\b(?:and|then) ", hit)[0])
        if "exchange" in m.group("verb") and "share a permanent type" in hit:
            types = "CAEP"
        if not types:
            continue
        sentence = bare[start:end]
        kept = ("until end of turn" not in sentence
                and "this saga" not in seg
                and "sacrifice it at the beginning" not in bare)
        many = "all" if m.group("q") in ("all", "each") else "one"
        return (types, kept, many), bare[:start] + bare[end:]
    return None, text


def clause_effects(text, x=False, when=None, tapped=False) -> list:
    """The effects these words have. `x`: X is in the card's cost; `tapped`:
    {T} is in the ability's."""
    out = []
    steal, rest = steal_of(text)
    for what, pat, take in EFFECTS:
        m = re.search(pat, text)
        if not m or any(e[0] == what for e in out):
            continue
        e = (what,) + take(m)
        n = e[1]
        if what in ("treasure", "token", "draw", "drain", "ping", "life",
                    "grow") \
                and re.match(r"[^.\n]*(?:for each|equal to the number)",
                             text[m.start():]):
            n = FOR_EACH
        elif n == -1 and not x:
            n = X_ELSE
        if what == "draw" and n > 1 and "on top of your library" in text:
            n = 1                            # Brainstorm, Sylvan Library
        if what == "treasure" and "whenever an opponent draws" in text \
                and when != "odraw":
            n = 2                            # §0z344's reading of the Tithe
        out.append((what, n) + e[2:])
    if re.search(r"search your library (?:and/or graveyard )?for", text):
        m = LAND_FETCH.search(text)
        if m:
            many = m.group(2) in ("them", "those cards") and m.group(1)
            out.append(("ramp", N[m.group(1)] if many else 1))
        elif BASIC_FETCH.search(text):
            two = BASIC_FETCH.search(text)[1] != "a" \
                and not P.ONE_EACH.search(text)
            out.append(("ramp", 2 if two else 1))        # Skyshroud Claim
        elif "battlefield" not in text or re.search(
                r"for (?:a|an|up to one|x)\b[^.\n]*(?:creature|permanent|"
                r"artifact|enchantment)", text):
            # Put into play or into hand, it is a card found; one put into
            # play still costs its mana here, which is what X pays for.
            out.append(("tutor", 1))
    loot = LOOT.search(text)
    if loot:
        out = [e for e in out if e[0] not in ("draw", "discard")]
        drawn, tossed = num(loot[1]), num(loot[2])
        out.append(("loot", min(drawn, tossed)))
        if drawn > tossed:
            out.append(("draw", drawn - tossed))
    out += P.effects(text, out)
    out += RZ.effects(text)
    out += PO.effects(text)
    out += [e for e in T.effects(text, when, tapped)
            if e[0] != "raise" or not any(o[0] == "recur" for o in out)]
    if when == "enters" and "otherwise, put a +1/+1 counter on a" in text:
        out = [("grow", 1) if e[0] == "token" else e for e in out]    # Wick
    if any(e[0] == "copythis" for e in out):     # Scute Swarm: one or other
        out = [e for e in out if e[0] != "token"]
    m = when in THAT and re.search(r"(?:they lose|deals) (\d+) (?:life|damage "
                                   r"to them)", text)
    if m:                                        # Sheoldred, the Apocalypse
        out.append(("hurt", int(m[1])))
    if when in THAT:                             # "that player", not a target
        out = [("hurt",) + e[1:] if e[0] == "ping" and re.search(
            r"that player loses|damage to that player", text) else e
            for e in out]
    a = answer_of(rest)
    if steal is not None:
        out.append(("steal",) + steal)
    if a is not None:
        if a[4] == -1 and when not in (None, "cast"):
            a = a[:4] + (FOR_EACH,) + a[5:]           # Scourge of Valkas
        if a[0] == "one" and re.search(r"any target|divided", text):
            out = [e for e in out if e[0] != "ping"]      # one or the other
        out.append(("answer",) + a)
    if re.search(r"choose one \u2014|choose one\.", text) and len(out) > 1 \
            and "choose both" not in text:
        out = [min(out, key=lambda e: MODES.index(e[0])
                   if e[0] in MODES else 99)]
    return out


def modes_of(text, x=False, when=None, tapped=False) -> list:
    """`clause_effects`, and what they take of its own player's life; of a
    "choose one" the whole mode its best effect is in."""
    if "hasn't been chosen this turn" in text and "\u2022" in text:
        read = [clause_effects(m.strip(), x, when, tapped)
                for m in text.split("\u2022")[1:]]
        return [("oneof", 1, tuple(r[0] for r in read if r))]
    if not re.search(r"choose one \u2014|choose one\.", text) \
            or "\u2022" not in text or "choose both" in text:
        got = clause_effects(text, x, when, tapped)
        # A Talisman's 1 damage is left out: it has a colourless ability too.
        return got + (P.losses(text, x) if when is not None and (
            got or not tapped and when != "cast") else [])
    lead, *modes = text.split("\u2022")
    read = [clause_effects(m.strip(), x, when, tapped)
            + (P.losses(m, x) if when is not None else []) for m in modes]
    read = [r for r in read if r]
    if not read:
        return []

    hits = [e for es in read for e in es if e[:2] == ("answer", "one")]
    if len(hits) > 1:                            # Abrade: whichever it needs
        first = next((e for e in hits if "C" in e[3]), hits[0])
        same = [e for e in hits if len(e) == 8 and e[6:] == (0, 0)]
        if first in same:
            types = "".join(k for k in "CAEPL"
                            if any(k in e[3] for e in same))
            return [first[:3] + (types,) + first[4:]]

    def rank(es):
        return min(MODES.index(e[0]) if e[0] in MODES else 99 for e in es)
    return min(read, key=rank)


def when_of(line):
    """[(when, cost)] of one line of a permanent's text, [] for a static."""
    m = LOYALTY.match(line)
    if m:
        cost = m.group(0)[:-2].replace("\u2212", "-")
        return [] if "x" in cost else [("walker", int(cost))]
    if WORN.match(line):
        return []
    if re.search(r"sacrifice (?:this|~)[^:\n]*:", line):
        return [("sac", mana_of(line.split(":")[0].replace("{t}", "")))]
    out = []
    if ENTERS.match(line):
        out.append(("etb", 0))
    if ATTACKS.match(line):
        out.append(("attack", 0))
    if HITS.match(line):
        out.append(("hit", 0))
    if DEATHS.match(line):
        # Every creature's death: one that names nontokens, unread above, is
        # not that; once a turn is what is left it (Taborax, §0z389).
        if "nontoken" not in line.split(",")[0]:
            out.append(("death", 0))
    elif DIES.match(line):
        out.append(("dies", 0))
    if out:
        return out
    if TAPS.match(line):
        cost, more = line.split(":")[0].split("{t}", 1)
        if more.strip(", ."):                    # "{T}, sacrifice ten ...":
            return []                            # a price nothing here charges
        return [("turn", 0)] if not cost else [("act", mana_of(cost))]
    m = MANA.match(line)
    if m:
        # A cost that is more than mana (a sacrifice, a discard) is not paid.
        rest = line[m.end(1):line.index(":")].strip(", ")
        return [("act", mana_of(m.group(1)))] if not rest else []
    if REPEATS.match(line):                    # any other event is not read:
        return [("end" if "end step" in line.split(",")[0] else "turn", 0)]
    return []                                  # until §0z396 once a turn


def mana_of(cost) -> int:
    return sum(int(x) if x.isdigit() else 0 if x == "x" else 1
               for x in re.findall(r"\{([^}]+)\}", cost))


def lines_of(face, name) -> list:
    text = REMINDER.sub("", face.get("oracle_text") or "")
    # The longest first: "Wernog, Rider's Chaplain" is not "~, Rider's ...".
    names = {name, name.split(",")[0], name.split(" // ")[0]}
    if "Legendary" in (face.get("type_line") or ""):    # "When Loran enters"
        names.add(re.split(r" of | the |,| // ", name)[0])
    for n in sorted(names, key=len, reverse=True):
        text = text.replace(n, "~")
    out = []
    for l in text.lower().split("\n"):
        l = l.strip()
        if l.startswith("\u2022") and out:
            out[-1] += " " + l                    # a mode of the line above
        elif l:
            # An ability word before a trigger: "Landfall \u2014 Whenever ..."
            out.append(re.sub(r"^[\w'~ ]+ \u2014 (?=when|at )", "", l))
    return out


# A trigger that uses its own card up: it happens once.
ONE_SHOT = re.compile(r"^when(?:ever)? [^,]*, sacrifice this \w+"
                      r"(?:\. if you do,| and )")


def effects_of(face, name) -> tuple:
    types = face.get("type_line") or ""
    out = CB.read(face, name, "Instant" in types or "Sorcery" in types)
    for line in lines_of(face, name):
        if "in the command zone" in line:        # Oloro, off the battlefield
            continue
        if name in RZ.LEFT_OUT and re.search(r"permanents?\b|\blands?\b|"
                                             r"annihilator", line):
            continue
        razes = RZ.read(line)
        if razes:                                # annihilator, Strip Mine
            out += razes
            continue
        aged = P.ages_of(line)
        if aged:                                 # Mystic Remora
            out += aged
            continue
        worn = WORN_STEAL.match(line)
        if worn:                                 # Control Magic
            types = scope_types(worn.group(1))
            out.append(("etb", "steal", types, True, "one"))
            continue
        if re.match(r"^\{t\}: put a burden counter on", line):
            out.append(("turn", "burden", 1))    # The One Ring
            continue
        if WORN.match(line):
            out += [("worn",) + e for e in modes_of(line, when="worn")]
            continue
        if T.AS_COPY.search(line):               # Phyrexian Metamorph
            out += [("etb",) + e for e in T.effects(line, "etb")
                    if e[0] == "copy"]
            continue
        food = T.food_of(line)
        if food:                                 # Ashnod's Altar
            cost, taps, itself, rest = food
            es = clause_effects(rest) or [("none", 0)]
            out += [("food", e[0], cost, taps, itself) + e[1:] for e in es[:1]]
            continue
        own = triggers_of(line)
        if own and ONE_SHOT.search(line):        # Promise of Bunrei (§0z364)
            out.append(("static", "once"))
        for when, filt, rest in own or ():
            for conds, words in P.gate(rest):
                got = []
                for e in modes_of(words, when=when):
                    if e[0] == "draw" and re.search(
                            r"(?:that player|they) (?:may )?draws?", words):
                        continue             # the caster's cards, not ours
                    if when == "gain" and e[0] == "draw" \
                            and "that many" in words:
                        e = ("draw", 1)      # the least a gain can be
                    got.append(e)
                for e in P.guard(conds, got):
                    if when not in UNFILTERED:
                        e = (e[0], filt) + e[1:]
                    if when in TAXED:
                        e += (tax_of(line),)
                    out.append((when,) + e)
        if own is not None:
            continue
        head = TRIGGER.match(line)
        for when, cost in when_of(line):
            for conds, words in P.gate(line[head.end():]) if head \
                    else P.gate(line):
                got = modes_of(words, when=when,
                               tapped=bool(TAPS.match(line)))
                if len(got) > 1 and (when == "act" and all(
                        e[0] != "mana" for e in got) or when == "walker"
                        and any(e[0] == "lose" for e in got)):
                    got = [("if", (), tuple(got))]     # one cost for them all
                for e in P.guard(conds, got):
                    if when == "sac" and e[0] != "ramp":
                        continue             # one use, then gone: a floor
                    out.append((when,) + ((e[0], cost) + e[1:] if when in (
                        "act", "walker", "sac") else e))
        if not head and re.search(r"(?:^|, )cascade(?:, cascade)*$", line):
            out += [("etb",) + e for e in P.effects(line, [])]
    text = (face.get("oracle_text") or "")
    m = re.search(r"Equip \{(\d)\}", text)
    out += G.statics_of(lines_of(face, name), int(m[1]) if m else 0)
    out += PO.lords(lines_of(face, name))
    if any("answer" in e[:2] for e in out):              # Solitude
        out += [e for line in lines_of(face, name)
                if re.search(r"destroy|exile", line) for e in GF.read(line)]
    out += T.statics(lines_of(face, name),
                     "Creature" in (face.get("type_line") or ""))
    out += P.cost_of(lines_of(face, name)) or ()
    return tuple(out)


OVERRUN = re.compile(r"creatures you control (?:get|gain)[^.\n]* until end of "
                     r"turn|until end of turn, creatures you control|"
                     r"additional combat phase|take an extra turn")
CHEAPER = re.compile(r"costs \{1\} less to cast for each|"
                     r"this spell costs \{x\} less to cast, where x is|"
                     r"^(?:[\w ,]*, )?delve\b|(?<!have )affinity for", re.M)
SAVES = re.compile(r"(?:you control|target creature|permanents)[^.\n]*"
                   r"(?:gain|have)s?[^.\n]*(?:hexproof|indestructible|"
                   r"protection)|phases? out")


GUARDS = {"white": ("W",), "blue": ("U",), "black": ("B",), "red": ("R",),
          "green": ("G",), "each color": tuple("WUBRG"),
          "all colors": tuple("WUBRG")}
GUARDS.update({w: (w,) for w in (
    "multicolored", "monocolored", "creatures", "artifacts", "enchantments",
    "planeswalkers", "instants", "sorceries", "everything")})


def guards(card) -> tuple:
    """"pro:X" and "hex:X" off the card's OWN keyword lines. Tribes and other
    qualities are left out."""
    known = [k.lower() for k in card.get("keywords", [])]
    out = []
    text = REMINDER.sub("", PERM.front(card).get("oracle_text") or "")
    for line in text.lower().split("\n"):
        items = [i.strip().rstrip(".") for i in line.split(",")]
        runs, mark = [], None
        for i in items:
            m = re.match(r"(?:and )?(protection|hexproof) from ", i)
            if m:
                mark = m.group(1)[:3]
                runs.append([mark, i[m.end():]])
            elif any(i == k or i.startswith((k + " ", k + "\u2014"))
                     for k in known):
                mark = None
            elif mark:                    # "..., creatures, and enchantments"
                runs[-1][1] += ", " + i
            else:
                runs = []                  # a sentence, not a keyword line
                break
        for mark, words in runs:
            for part in re.split(r", (?:and )?(?:from )?| and (?:from )?",
                                 words):
                out += [f"{mark}:{g}" for g in GUARDS.get(part, ())]
    return tuple(dict.fromkeys(out))


def pips_of(card) -> tuple:
    """A mask for each coloured symbol of the front face's cost."""
    f = PERM.front(card)
    if "Land" in (f.get("type_line") or ""):
        return ()
    cost = (f.get("mana_cost") or "").split(" // ")[0]
    out = []
    for sym in re.findall(r"\{([^}]+)\}", cost):
        parts = sym.split("/")
        if "P" in parts or "2" in parts[:-1]:
            continue
        mask = sum(BIT.get(p, 0) for p in parts)
        if mask:
            out.append(mask)
    return tuple(sorted(out))


def mask_of(letters) -> int:
    out = 0
    for c in letters:
        out |= BIT.get(c, 0)
    return out


def makes_of(card, types, kind, data) -> int:
    """What one tap of it can make."""
    if not ("L" in types or kind == "perm" and data[2] == "mana"
            or kind == "creature" and data[7]):
        return 0
    made = mask_of(card.get("produced_mana") or ())
    if made or "L" not in types:
        return made
    text = REMINDER.sub("", PERM.front(card).get("oracle_text") or "").lower()
    m = re.search(r"search your library for ([^.\n]*)", text)
    if m is None:                       # Vesuva is what it copies; Maze of
        return (ANY if re.search(r"copy of any land|basic land type", text)
                else 0)                  # Ith makes nothing
    for word, bit in BASIC_BIT.items():
        if word in m.group(1):
            made |= bit
    return made or (ANY if "basic land" in m.group(1) else 0)


GROWS = re.compile(r"^(?:this creature|~) enters with (\w+) \+1/\+1 counters? "
                   r"on it(?P<each> for each)?")


def entering(body, face, low, name) -> tuple:
    """(the body with the counters it enters with (614.12), what an X creature
    adds to its effects)."""
    for line in lines_of(face, name):
        m = GROWS.match(line)
        if m is None:
            continue
        if m[1] == "x":
            each = (face.get("mana_cost") or "").count("{X}")
            return body, (("static", "xbody", each, 1),) if each else ()
        if m[1] not in P.NUMS:
            continue
        n = FOR_EACH if m["each"] else P.NUMS[m[1]]
        return (body[0], body[1] + n, body[2] + n) + body[3:], ()
    return body, ()


def spell_effects(whole, x) -> list:
    """The effects of an instant or sorcery, its conditions with them."""
    if "\u2022" in whole:
        return modes_of(whole, x, "cast")
    out = []
    for line in whole.split("\n"):
        if not STATED.search(line):
            continue
        for conds, words in P.gate(line):
            if conds:
                whole = whole.replace(line, "\n".join(
                    w for c, w in P.gate(line) if not c))
                out += P.guard(conds, modes_of(words, x, "cast"))
    return modes_of(whole, x, "cast") + out


STATED = re.compile(r"\bif you (?:control|have|gained|attacked)|\byou may "
                    r"(?:pay|sacrifice|discard)\b[^.]*\. (?:if|when) you do")


def row_of(card) -> tuple:
    f = PERM.front(card)
    line = f.get("type_line") or card.get("type_line") or ""
    name, mv = card["name"], int(card.get("cmc", 0))
    if CHEAPER.search((f.get("oracle_text") or "").lower()):
        mv = max(1, mv - CHEAPER_BY)
    types = types_of(line)
    text = REMINDER.sub("", f.get("oracle_text") or "")
    low = text.lower()

    def row(kind, data=None, effects=()):
        return (name.split(" // ")[0], types, mv, kind, data, effects,
                pips_of(card), makes_of(card, types, kind, data),
                mask_of(f.get("colors") or card.get("colors") or ()),
                G.kin_of(card, f), "Legendary" in line)
    if "L" in types:
        tapped = bool(re.search(r"enters tapped(?! unless)", low)
                      and "if you don't" not in low
                      and "you may pay" not in low)
        effects = []
        m = re.search(r"you may pay (\d) life\. if you don't", low)
        if m:                                    # a shock land; a fetch land
            effects.append(("play", "lose", int(m[1]), False))
        elif re.search(r"\{t\}, pay 1 life, sacrifice this land", low):
            effects.append(("play", "lose", 1, True))
        for one in lines_of(f, name):
            effects += RZ.read(one)
            got = GF.channel(one)
            if got:                              # Boseiju, from hand
                effects += [("channel", e[0], got[0]) + (
                    (1,) if e == ("recur", 0) else e[1:])
                    for e in clause_effects(got[1])] + GF.read(got[1])
        return row("land", tapped, tuple(effects))
    if "C" in types:
        body = BODY.read(card)
        if body is None:                     # a * or X in the corner
            g = BODY.front(card)
            stat = [re.sub(r"[^0-9]", "", g.get(k) or "") or "2"
                    for k in ("power", "toughness")]
            g = dict(g, power=stat[0], toughness=str(max(1, int(stat[1]))))
            body = BODY.read(dict(card, card_faces=None, **{
                k: g.get(k) for k in ("power", "toughness", "type_line",
                                      "oracle_text", "colors", "keywords")}))
        body, grows = entering(body, f, low, name)
        kws, ward = BODY.more(card)
        one = dict(BODY.front(card), card_faces=None)
        if own_keyword(one, "hexproof") or own_keyword(one, "shroud"):
            kws += ("hexproof",)
        kws += guards(card) + PO.keywords(lines_of(one, name))
        home = body[8] or bool(re.search(             # Purphoros, Swordtooth
            r"isn't a creature|(?m:^)(?:this creature|~) can't attack (?:or block "
            r")?unless", "\n".join(lines_of(one, name))))
        body = body[:6] + (body[6] + kws, body[7], home, ward)
        effects = effects_of(BODY.front(card), name) + grows
        pump = re.search(r"(?m)^[^\n]*creatures you control get \+(\d)/\+(\d)"
                         r"(?![^.\n]*until)", low)
        if pump and not re.match(r"when|at ", pump.group(0)) and not any(
                e[:2] == ("static", "lord") and e[2] for e in effects):
            effects += (("static", "anthem", int(pump.group(1)),
                         int(pump.group(2))),)
        return row("creature", body, effects)
    if set(types) & set("AEP"):
        perm = PERM.read(card)
        effects = effects_of(f, name)
        lords = [e for e in effects if e[1] == "lord" and (e[2] or e[3])]
        if perm[2] == "anthem" and lords:        # its size is its lords'
            perm = perm[:3] + (0, 0) + perm[5:]          # Flowering, §0z396
        elif perm[2] == "anthem":                # its size is its role's
            effects = tuple(e[:2] + (0, 0) + e[4:] if e[1] == "lord" else e
                            for e in effects
                            if e[1] != "lord" or e[4])
        if perm[2] == "spent":
            one = modes_of(" ".join(lines_of(f, name)), when="cast")
            effects = tuple(("cast",) + e for e in one)
            if any(e[1] == "ramp" for e in effects):
                mv += 2                      # Wayfarer's Bauble: and used
        if perm[2] in ("draw", "treasure", "tokens", "drain") \
                and not effects:
            perm = perm[:2] + ("other", 0, 0) + perm[5:]
        return row("perm", perm, effects)
    lines = lines_of(f, name)
    asked = P.cost_of(lines) or ()
    whole = "\n".join(P.EAT_LAND.sub("", l) for l in lines
                      if not P.COST.match(l))
    theirs = "its controller" in low or "their controller" in low \
        or re.search(r"that (?:creature|permanent)'s controller", low)
    free = tuple(T.statics(lines)) + tuple(asked)
    if any(p[0] == "life" and p[1] == "x" for e in asked for p in e[1]):
        free += (("static", "x", "life"),)                 # Toxic Deluge
    elif re.search(r"x is the number of creatures on the battlefield", low):
        free += (("static", "x", "creatures"),)            # Chain Reaction
    ctr = classify_counter(text)
    if ctr:
        mine = () if theirs else tuple(
            ("cast",) + e for e in modes_of(whole, when="cast")
            if e[0] in ("draw", "untap", "proliferate", "loot", "treasure"))
        if "at the beginning of your next main phase, add" in low:
            mine += (("cast", "later", T.FOR_EACH),)       # Mana Drain
        return row("counter", ctr[0], mine + free + tuple(GF.read(whole)))
    x = "{X}" in (f.get("mana_cost") or "")
    effects = tuple(("cast",) + e for e in spell_effects(whole, x))
    effects += tuple(CB.read(f, name, True))
    lands = next((e[2] for e in effects if e[1] == "ramp"), 0)
    if lands:
        return row("ramp", lands,
                   tuple(e for e in effects if e[1] != "ramp") + free)
    answer = next((e[2:] for e in effects if e[1] == "answer"), None)
    if answer:
        if answer[0] == "all" and answer[6]:       # Damn: cast overloaded
            mv = answer[6]
        # What it makes for the player it hits is not its caster's (Beast
        # Within): only a wipe's own tokens and draws stay.
        return row("answer", answer, tuple(
            e for e in effects if e[1] != "answer" and not theirs) + free
            + tuple(GF.read(whole)))
    if any(e[1] == "steal" for e in effects):
        return row("spell", None, effects + free)
    saves = T.saves(low) if "I" in types else None
    if saves and (SAVES.search(low) or saves[1] == ("redirect",)):
        pump = T.pump_of(whole)
        if re.search(r"choose one \u2014", whole):      # Boros Charm: it saves,
            effects, pump = (), None                    # and does nothing else
        return row("protect", saves, (tuple(
            e for e in effects if e[1] not in ("pump", "blink"))
            + ((("cast", "pump") + pump,) if pump else ()) + free))
    if OVERRUN.search(low) and not any(e[1] in ("tutor", "draw")
                                       for e in effects):
        return row("finisher", None, effects + free)
    return row("spell", None, effects + free)


def scryfall(names) -> list:
    """Scryfall's cards; `--cards=FILE` keeps them there, so that reading them
    another way does not ask for all of them again."""
    path = next((a[8:] for a in sys.argv if a.startswith("--cards=")), None)
    if path and os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    found = by_name(names)
    if path:
        with open(path, "w") as f:
            json.dump(found, f)
    return found


def cards_of(names) -> dict:
    """{name: row}, every card read or the census raises."""
    out = {}
    found = scryfall(names)
    G.learn(found)
    for card in found:
        r = FX.apply(row_of(card), card)
        out[card["name"]] = out[r[0]] = r
    missing = [n for n in names if n not in out and n.split(" // ")[0]
               not in out]
    if missing:
        raise SystemExit(f"not on Scryfall: {missing[:20]}")
    return {n: out.get(n) or out[n.split(" // ")[0]] for n in names}


def census() -> tuple:
    """(rows, {bracket: [(weight, commander row, [row of each of its 99])]})"""
    with open(SNAPSHOT) as f:
        snap = json.load(f)
    legal = {}
    names = list(snap["cards"])
    leaders = sorted({n for d in snap["decks"] for n in d[0]})
    table = cards_of(names + [n for n in leaders if n not in names])
    rows, at = [], {}

    def index(name):
        r = table[name]
        if r[0] not in at:
            at[r[0]] = len(rows)
            rows.append(r)
        return at[r[0]]
    decks = {b: [] for b in BRACKETS}
    for leader, b, weight, built, lst in snap["decks"]:
        if built < MIN_DECKS or len(leader) != 1:
            continue
        head = index(leader[0])
        if "C" not in rows[head][1]:
            continue
        cards = [index(names[k]) for k, n in lst for _ in range(n)
                 if names[k] != leader[0]]
        if not 97 <= len(cards) <= 100:
            legal[leader[0], b] = len(cards)
            continue
        # An average is rounded: 98 or 100 cards. A land more or fewer.
        lands = [c for c in cards if rows[c][1] == "L"]
        while len(cards) > 99:
            cards.remove(lands.pop())
        while len(cards) < 99:
            cards.append(lands[0])
        decks[b].append((weight, head, sorted(cards)))
    if legal:
        print("not 99 cards, left out:", legal, file=sys.stderr)
    return rows, decks, snap["fetched"]


def render(rows, decks, fetched) -> str:
    lines = [
        '"""GENERATED by `python -m tools.pod_deck_census --write`. '
        "Do not hand-edit.", "",
        "The decks the pod plays (queue item 62, §0z348): EDHREC's average",
        f"deck of {len(decks[2])} commanders at each bracket, {fetched}. The "
        "tool's",
        'docstring says what a row is. Read by `edhmc.pod_decks`."""', "",
        "# (name, types, mana value, kind, data, effects, pips, makes, "
        "colours)", "CARDS = ["]
    lines += [f"    {r!r}," for r in rows]
    lines += ["]", "", "# bracket: [(decks its commander leads, its row, the "
              "rows of its 99)]", "DECKS = {"]
    for b, ds in decks.items():
        lines += [f"    {b}: ["] + [f"        {d!r}," for d in ds] + ["    ],"]
    return "\n".join(lines + ["}", ""])


def report(rows, decks) -> None:
    from collections import Counter
    kinds, total, blank = Counter(), Counter(), Counter()
    share = Counter()
    for ds in decks.values():
        w = sum(d[0] for d in ds)
        for weight, _head, cards in ds:
            for c in cards:
                r, p = rows[c], weight / w / len(decks)
                kinds[r[3]] += p
                share["CAEP".find(r[1][-1]) >= 0] += p
                silent = not r[5] and (
                    r[3] in ("spell", "creature")
                    or r[3] == "perm" and r[4][2] == "other")
                if silent:
                    total[r[3]] += p
                    blank[r[0], r[3]] += p
    print({b: len(d) for b, d in decks.items()}, len(rows), "cards")
    print("a deck:", {k: round(v, 1) for k, v in kinds.most_common()})
    print("no effect read:", {k: round(v, 1) for k, v in total.items()})
    for kind in ("creature", "perm", "spell"):
        print(kind, [n for (n, k), _ in blank.most_common() if k == kind][:45])


def main() -> int:
    if "--fetch" in sys.argv:
        fetch()
    rows, decks, fetched = census()
    if "--write" in sys.argv:
        with open(OUT, "w") as f:
            f.write(render(rows, decks, fetched))
        print(f"wrote {OUT}")
    report(rows, decks)
    return 0


if __name__ == "__main__":
    sys.exit(main())
