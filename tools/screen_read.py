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
from edhmc import pod_prices as PRC
from edhmc import pod_statics as PX
from edhmc.decks import _evasion as EV
from edhmc.decks._evasion import LEGENDARY
from edhmc.engine import Card
from tools import card_db as DB
from tools import keyword_census as KC
from tools import pod_deck_census as PD
from tools import pod_deck_statics as ST
from tools import screen_counts as SC
from tools import screen_mana as MA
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
ONE_COUNTERS = re.compile(r"put (a|one|two|three) \+1/\+1 counters?(?: and "
                          r"an? [\w ]+ counter)? on (?:up to one |another )?"
                          r"target (?:attacking )?creature")
SIZE = re.compile(r"^~'s power( and toughness are each| is) equal to the number "
                  r"of (creatures|lands|artifacts|enchantments|cards in your "
                  r"hand|cards in your graveyard)(?: you control)?\.$")
WITH_COUNTERS = re.compile(r"^(?:this \w+|~) enters with (a|one|two|three|four|"
                           r"five|six|x) \+1/\+1 counters? on it\.$")
# True, and nothing a screen could price: neither read nor unread.
IDLE = re.compile(
    r"^(?:you may look at the top card of your library any time\.?$|play with "
    r"the top card of your library revealed|(?:this creature|~) is the chosen "
    r"type in addition|you have no maximum hand size|changeling|devoid|partner|"
    r"choose a background|storied|(?:this spell|~) can't be countered|"
    r"as (?:this \w+|~) enters, choose |activate only|fuse|reconfigure|"
    r"companion|doctor's companion|umbra armor|soulbond|when this "
    r"equipment enters, (?:you may )?attach (?:it|this equipment) to target "
    r"creature you control\.?$|start your engines!|ascend|"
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
    (r"you take the initiative", "initiative"),
    (r"create a (?!cursed)[\w ]*role token", "role"),
    (r"^ ?(?:you may )?suspect (?:it|~|this creature)", "suspect")))
RETURNS = re.compile(r"return (?:up to )?(?:(a|an|one|two|three|x) )?(?:other )?"
                     r"(?:target )?([\w, ]*?) ?cards?\b[^.]*? from your "
                     r"graveyard")
# What a rival's creature does not do for a while, and the other patterns
# `effects` adds to the census's (§0z393).
HELD = re.compile(
    r"(?:\bgoad |\bdetain |\btap )(?P<n>up to (?:one|two|three)|each|all|any "
    r"number of|target|two|three|x)[^.]*?(?:creature|permanent)s?(?P<who>[^.]*)")
CANT = re.compile(r"(?:up to )?(?P<n>one |two |three |x )?target creatures? "
                  r"(?:[^.]*)can't block (?:this turn|~)")
DIG = re.compile(
    rf"(?:look at|reveal) the top {NUM} cards of your library(?:\.|, then|,)[^.]*?"
    rf"(?:put|reveal|exile) (?:up to )?(?P<k>a|an|one|two|three|any number of|"
    r"all|that) ?(?P<what>[^.]*?)(?:cards?|of them|of those cards)\b.*?"
    r"(?:into|in) your hand")
ENERGY = re.compile(r"\bget ((?:\{e\} ?)+)")
NOWPAY = re.compile(r"(?:^|(?<=\. ))(sacrifice (?:a|an|another) [^.]*)\. if you "
                    r"do, ")
GIVES = re.compile(r"(?:each player(?: may)? draws?|each opponent(?: may)? "
                   rf"draws?|you and (?:target opponent|that player) each "
                   rf"draw|have target opponent draw) {NUM} cards?")
MAYPAY = re.compile(r"(?:^|(?<=, )|(?<=\. ))you may (?!discard a card\. if you "
                    r"do, draw a card)((?:pay|sacrifice|discard|exile|tap|"
                    r"return|remove) [^.]*)\. (?:if|when) you do, ")
THENPAY = re.compile(r"(?<=\. )then you may ((?:pay|sacrifice|discard|exile|tap|"
                     r"return|remove) [^.]*)\. (?:if|when) you do, ")
MODAL = re.compile(r"choose (one or both|one or more|one or two|up to one|"
                   r"up to two|up to three|any number|one|two|three)"
                   r"[^\u2022]*?(?:\u2014|\.) ?(\u2022 .*)$")
SPREE = re.compile(r"^spree (\+ .*)$")
EXTRA = re.compile(r"\b(entwine|escalate|overload)(?: |\u2014)?"
                   r"((?:\{[^}]+\})+)")
CHANNEL = re.compile(r"^channel \u2014 ((?:\{[^}]+\})+), discard (?:this "
                     r"card|~): (.*)$")
FORECAST = re.compile(r"^forecast \u2014 ((?:\{[^}]+\})+), reveal (?:this "
                      r"card|~) from your hand: (.*)$")
PAIRED = re.compile(r"^as long as (?:~|this creature) is paired with another "
                    r"creature, (?:both|each of those) creatures? (?:gets? "
                    r"\+(\d+)/\+(\d+))?(?: and )?(?:ha(?:s|ve) ([^.\"]*))?")
MINE = re.compile(r"^at the beginning of each player's draw step,(?: if this "
                  rf"artifact is untapped,)? that player draws {NUM} additional "
                  r"cards?")
GIFT = re.compile(r"^gift (an? (?:tapped )?[\w ]+)$")
SIZED = re.compile(r"creates? (an?|two|three|x) x/x ([\w -]*?) ?(?:artifact |"
                   r"enchantment )?(?:creature )?tokens?")
THEIRS = re.compile(r"(?:^|(?<=\. ))(?:for each [^.]*?this way, )?(?:its|their|"
                    r"that [\w ]+'s|each of their) (?:controller|owner)s? (?:"
                    r"creates?|draws?|gains?|may|searches|puts?|investigates?)"
                    r"[^.]*(?:\.|$)")
BESIDES = re.compile(r"as an additional cost to cast (?:this spell|~), ([^.]*)\. ?")
BOOST = re.compile(
    r"(?P<pre>until end of turn, )?(?P<who>(?:up to one |another )?target (?:"
    r"attacking )?creature(?: you control)?|(?:other |attacking )?creatures(?: "
    r"you control)?|this creature|~|equipped creature|it)(?: each)? (?=gets? "
    r"\+|gains? )(?:gains? (?P<k1>[\w ,]*?) and )?(?:gets? \+(?P<p>\d+|x)/\+(?:"
    r"\d+|x))?(?:,? ?and )?(?:gains? (?P<k>[^.\"]*?))?(?P<post> until end of "
    r"turn|\.|$|, where)")
THEN = re.compile(r"^(.*?\.) then,? if ([^,]*), (.*)$")
WHEN_MANY = re.compile(rf"^when there are (\w+) or more ({SC.MARK}) counters on "
                       r"(?:~|this \w+), (.*)$")
SPENT = re.compile(
    r"^whenever (?:you sacrifice (?:a|an|another|one or more) (?P<spent>clue|"
    r"treasure|food|blood|artifact|token|permanent)s?(?: tokens?)?|(?P<yard>one "
    r"or more (?P<dead>creature )?cards leave your graveyard)|you create one or "
    r"more (?P<body>creature )?tokens), ")
ONLY_IF = re.compile(r"^(.*\.) activate only (?:as a sorcery and only )?if "
                     r"([^.]*?)(?: and only (?:once each turn|as a sorcery))?\.$")
TAIL = re.compile(r"^([^.:\"]*?),? as long as ([^,.\"]*)\.$")
HEAD = re.compile(r"^(as long as [^,.]*, )((?:this creature|~) gets? \+\d/\+\d)"
                  r" and ((?:other )?creatures you control .*)$")
# "Put one onto the battlefield tapped and the other into your hand."
SPLIT_FETCH = re.compile(r"\bput one onto the battlefield tapped and the other "
                         r"into your hand")
MANY_SOUGHT = re.compile(r"search your library for up to (?:two|three|four) "
                         r"[^.]*?cards?,? [^.]*\bonto the battlefield")
FIGHTS = re.compile(r"\b(?P<who>it|~|this creature|he|she|that creature|target "
                    r"creature you control|target creature)(?: you control)? "
                    r"fights (?:up to one )?(?:other |another )?target creature")
DOUBLES = re.compile(
    r"\bdouble the number of (?:each kind of counters? on|\+1/\+1 counters on) "
    r"(?P<on>~|it|this creature|each|target|any number of)")
GROWS = re.compile(
    r"\bdouble (?:(?:the power(?: and toughness)?|the power) of )?(?P<who>target "
    r"creature|each creature you control|this creature|equipped creature|~|its|"
    r"that creature)(?:'s)?(?: power)?(?: and toughness)?(?: until end of turn|"
    r"\.|$)")
NEEDS = re.compile(r"^whenever you cast a spell, if the amount of mana spent to "
                   r"cast (?:that spell|it) is greater than ~'s power, put a "
                   r"\+1/\+1 counter on ~\.$")
THOSE = re.compile(r"\bremove (?:those counters|all of them|all \w+ counters)")
GOES = re.compile(r"\b(sacrifice|exile) (?:~|it|this (?:artifact|creature|"
                  r"enchantment|permanent|saga))\b(?! until| at)|an opponent "
                  r"gains control of (?:~|it|this)")
TURNS = re.compile(r"\b(?:transform|convert) (?:~|it|him|her|this \w+)(?! into)"
                   r"|(return) (?:~|it|him|her|this \w+|this card) to the "
                   r"battlefield (?:tapped and )?(?:transformed|converted)")
ON_IT = r"(?:~|it|this (?:artifact|enchantment|creature|permanent))"
MARKS = re.compile(rf"put (a|an|one|two|three|four|five) ({SC.MARK}) counters? on "
                   rf"{ON_IT}")
CONFIDE = re.compile(r"reveal the top card of your library and put that card "
                     r"into your hand\. you lose life equal to its mana value")
LEAVES = re.compile(
    r"^when(?:ever)? (~|this \w+|(?:another |a |an |one or more )?(?:other )?"
    r"(?:nontoken )?(creature|permanent|artifact|enchantment|token)s? you "
    r"control) leaves? the battlefield, ")
WHILE = re.compile(r"^as long as ([^,]*), ((?:other |all )?(?:[\w-]+ )?(?:"
                   r"creatures|artifacts|tokens|equipped creature|spells)\b.*)$")
COPIED = re.compile(r"(?:^ ?|, |you may )copy (?:that spell|it)\b")
FROM_HAND = re.compile(r"you may cast (?:an?|one|up to one) ([\w ]*?)spells?"
                       r"( with mana value \d or less)? from your hand without "
                       r"paying its mana cost")
RECAST = re.compile(r"(?:target )?(?:instant|sorcery|instant or sorcery) card "
                    r"in your graveyard gains flashback|you may cast (?:target |"
                    r"an? |up to one target )?(?:instant|sorcery|instant or "
                    r"sorcery|instant and/or sorcery) (?:card|spell)s?[^.]* from "
                    r"your graveyard")
# A spell that answers something (§0z118's table, from the text) or has an
# alternative cost.
COUNTERS = re.compile(r"^counter target (noncreature |instant or sorcery |"
                      r"enchantment, instant, or sorcery )?spell(?=\.|$)")
COUNTER_KIND = {None: "spell", "noncreature ": "noncreature",
                "instant or sorcery ": "instant_sorcery",
                "enchantment, instant, or sorcery ":
                    "enchantment_instant_sorcery"}
SAFE = re.compile(r"(?<!loses )(?:hexproof|shroud|protection from|indestructible)"
                  r"|phases? out|when this creature dies, return it")
MOTHER = re.compile(r"^\{t\}: (?:another )?target creature you control gains "
                    r"(?:protection from|hexproof|shroud|indestructible)")
ALT = (
    (re.compile(r"^if you control a commander, you may cast this spell without "
                r"paying its mana cost"), lambda m: ("commander", None)),
    (re.compile(r"^(?:if you control an? \w+, )?you may pay (\d+) life (?:and "
                r"exile a \w+ card from your hand )?rather than pay this spell's mana "
                r"cost"), lambda m: ("life", int(m[1]))),
    (re.compile(r"^you may sacrifice a (?:nontoken )?(white |blue |black |red |"
                r"green )?creature rather than pay this spell's mana cost"),
     lambda m: ("sacrifice", COLOUR[m[1].strip()] if m[1] else None)),
    (re.compile(r"^(?:if it's not your turn, )?you may exile a (white|blue|black|red|"
                r"green) card from your hand rather than pay this spell's mana "
                r"cost"), lambda m: ("exile", COLOUR[m[1]])),
)
TOP = re.compile(r"^(once each turn, )?(?:you may look at the top card of your "
                 r"library any time, and )?you may (play lands|cast ([\w ]*?)"
                 r"spells|play lands and cast ([\w ]*?)spells|cast an? ([\w ]*?)"
                 r"spell)( with power 2 or less)? from the top of your library$")
MINE_LESS = re.compile(r"^this spell costs \{(x|\d)\} less to cast(?:,? (?:where "
                       r"x is|for each) ([^.]*))")
MANA_X = re.compile(r"^\{t\}: add (?:\{([wubrgc])\}|x mana|an amount of "
                    r"\{([wubrgc])\})")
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
ASKS = re.compile(r"^if (?!you do\b|you don't\b|you can't\b|"
                  r"[\w ]*\b(?:does|do)(?:n't)?,)")
TEAM = re.compile(r"^(?:other )?creatures you control (?:get|have) "
                  r"\+(\d)/\+(\d)")
WORN = re.compile(r"^(?:equipped|enchanted) creature (?:gets \+(\d+)/\+(\d+))?"
                  r"(?:,? ?and )?(?:has ([^.\"]*))?")
ROCK = re.compile(r"^\{t\}: add (\{[wubrgc]\}(?: or \{[wubrgc]\})+|"
                  r"(?:\{[wubrgc]\}, )+or \{[wubrgc]\}|(?:\{[wubrgc]\})+|"
                  r"one mana of any (?:color|one color)|two mana[^.]*)")
NUMBER = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
          "six": 6, "seven": 7, "eight": 8}


@dataclasses.dataclass
class Proto:
    name: str
    row: dict
    fields: dict            # Card fields, but for priority
    on: dict                # event -> [handler]
    read: list              # the lines played
    unread: list            # the lines that are not
    specs: dict             # {face: keywords}, as `edhmc.keywords` has them
    extra: dict = dataclasses.field(default_factory=dict)
    #                         what the pod's code asks by name: "shield"
    #                         (`opponents.PROTECTION`), "counter", "mother"
    back: object = None     # the face it turns into, a Proto, or None

    @property
    def share(self) -> float:
        """How much of it is played: less than half, whatever is, when what is
        left out is its price."""
        n = len(self.read) + len(self.unread)
        got = len(self.read) / n if n else 1.0
        return min(got, 0.49) if any(OWES.search(l) for l in self.unread) \
            else got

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
        x = self.extra
        if "shield" in x:
            OPP.PROTECTION.setdefault(self.name, x["shield"])
        if "counter" in x:
            OPP._removal.COUNTERS.setdefault(self.name, (x["counter"], ""))
        P.ALTS[self.name] = x.get("alt")
        if "mother" in x:
            OPP.TAP_PROTECT.add(self.name)
        if any(s.get("alt cost") == ("commander", None)
               for s in self.specs.values()):
            OPP.FREE_WITH_COMMANDER |= {self.name}
        P.FACES[self.name] = None if self.back is None \
            else self.back.card(0.0)
        return Card(name=self.name, **{"priority": priority, **self.fields})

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
        how.update(less=add, mine=add, lands=add, gainmod=lambda fs: fs[0],
                   taps=lambda fs: fs[0], plus=lambda fs: fs[0],
                   sure=lambda fs: lambda g, c: any(h(g, c) for h in fs))
        on = {ev: how.get(ev, every)(fs) for ev, fs in self.on.items()}
        if self.back is None:
            return on
        back, name = self.back.handlers(), self.back.name
        none = dict(pump=(0, 0), grant=False, less=0)

        def either_face(ev):
            def f(g, src, *a):
                h = (back if src is not None and src.card.name == name
                     else on).get(ev)
                return h(g, src, *a) if h is not None else none.get(ev)
            return f
        return {ev: either_face(ev) if ev in back else on[ev]
                if ev in ONE_FACE else either_face(ev)
                for ev in {**on, **back}}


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


TURNED = [False]       # does something turn it?
PART = [False]         # is part of the line being read not played?
ON = [{}]              # what the card being read hears
BACK = [None]          # its other face, read, if it is one it turns into
ONE_FACE = ("spell", "hand", "yard", "reply", "mine", "gainmod", "lands", "wake")
KIN = [None]           # the creature type the line being read is about


def filter_fn(filt):
    """(test(g, card, perm), limit) of a census filter, or None if a word of
    it is not one of these. `KIN`'s type is asked for as well."""
    kin, KIN[0] = KIN[0], None
    try:
        got = filter_fn(filt) if kin else None
    finally:
        KIN[0] = kin
    if kin:
        return got and (lambda g, c, perm=None: got[0](g, c, perm)
                        and SC.is_kin(g, kin, c, perm), got[1])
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

def _effect_fn(e, line, name):
    """f(g, src, amount) that does census effect `e` ((what, n, ...)), or None."""
    what, n = e[0], e[1] if len(e) > 1 else 0
    if what == "act":
        return lambda g, s, k: P.action(g, n, s, e[2])
    if isinstance(n, int) and n == -1:
        n = X

    count = SC.counted(line, what)

    def many(g, src, k):
        return k if n == PD.AMOUNT else n if count is None else count(g, src)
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
        size = SC.counted(line, "size") if p == "x" else None

        said = re.search(r"creates? ([^.]*?)creature tokens?", line)
        tint = "".join(c for w, c in (
            ("white", "W"), ("blue", "U"), ("black", "B"), ("red", "R"),
            ("green", "G")) if said and re.search(rf"\b{w}\b", said[1]))

        def token(g, s, k):
            a, b = (p, t) if size is None else (size(g, s),) * 2
            how = min(n if size else many(g, s, k), 20)
            if b > 0 and how > 0:
                P.tokens(g, how, a, b, kin, tint,
                         **({"flying": True} if flies else {}))
        return token
    if what == "drain":
        if PAIDBACK.search(line):
            return lambda g, s, k: P.gain(g, (len(OPP.living(g)), P.each(
                g, many(g, s, k)))[0] * many(g, s, k))
        return lambda g, s, k: P.each(g, many(g, s, k))
    if what in ("ping", "hurt"):
        return lambda g, s, k: P.one(g, many(g, s, k))
    if what == "drop":
        return lambda g, s, k: (setattr(g, "land_drops", g.land_drops + 1),
                                P.fire())
    if what == "toss":
        return lambda g, s, k: AC.toss(g, min(n, len(g.hand)))
    if what == "back":
        return lambda g, s, k: None              # the drain's own
    if what == "bleed":
        return lambda g, s, k: P.bleed(g, n if n == "half" else many(g, s, k))
    if what == "life":
        return lambda g, s, k: P.gain(g, many(g, s, k))
    if what == "ramp":
        return lambda g, s, k: P.fire(EN.fetch_basics(g, n))
    it = re.match(r"^when(?:ever)? (?!~|this |equipped |enchanted )", line) \
        and re.search(r" on it\b| it gets| it gains|, it ", line)
    if it and (what == "grow" or what == "boost" and e[1] == "self"):
        if not re.match(r"^when[^,]* enters", line):
            return None                       # which one it is, is not known
        inner = _effect_fn(e, "when ~ enters, " + line.split(", ", 1)[1], name)
        return lambda g, s, k: inner(g, P.S(g).get("itp"), k)
    if what == "grow":
        def grow(g, s, k):
            if s is not None:
                s.counters += many(g, s, k)
                P.fire()
        return grow
    if what == "recur":
        m = RETURNS.search(line)
        words = [t for t in TYPES if m and t.lower() in m[2]]
        many_ = number(m[1]) if m and m[1] else 1
        if m and re.search(r"\bpermanent", m[2]):
            words = ["Creature", "Artifact", "Enchantment", "Land"]
        elif m and not words and not m[2].strip():
            words = list(TYPES)                        # any card at all

        if re.search(r"return (?:all|each) ", line):
            many_ = 99
        cap, weak = most_mv(line), re.search(r"with power (\d+) or less", line)
        if cap is None:
            return None
        weak = int(weak[1]) if weak else 99
        plain = "nonlegendary" in line
        owed = bool(ITS_COST.search(line))

        if "multicolored" in line:
            return None
        if "artifact creature card" in line:
            words = ["Artifact"]

        def fits(c):
            return c.name != name and c.free_mv <= cap \
                and (not c.is_creature or c.power <= weak) \
                and not (plain and c.name in EV.LEGENDARY) and (
                bool(c.types & set(words)) or "Land" in words and c.is_land
                if words else c.is_creature)

        def recur(g, s, k):
            room = cap if "total mana value" in line else 999
            for _ in range(many_):
                pool = P.yard(g, lambda c: fits(c) and c.free_mv <= room)
                if not pool or g.result is not None:
                    return
                c = max(pool, key=P.rank)
                P.take(g.graveyard, c)
                room -= c.free_mv if room < 999 else 0
                if n:
                    P.put(g, c)
                else:
                    g.hand.append(c)
                    P.fire()
                if owed:
                    P.bleed(g, c.free_mv)
        return recur
    if what == "tutor":
        words = re.search(r"search your library for ([^.]*?cards?\b(?: with mana "
                          r"value \d+ or (?:less|greater))?)", line)
        wanted = SC.cards_of(words[1]) if words else None
        if wanted is None:
            return None
        if "mana value" not in words[1] and "mana value" in line[words.end():]:
            ok = wanted
            m = re.match(r" with mana value (\d+)(?: or (\d+))?(?! or)\b",
                         line[words.end():])
            cap = None if m else most_mv(line)
            if not m and cap is None:
                return None
            just = {int(x) for x in m.groups() if x} if m else ()

            def wanted(g, c):
                return (c.free_mv in just if just else c.free_mv <= cap) \
                    and ok(g, c)
        frail = re.match(r"[^.]*? with (power|toughness) (\d+) or less",
                         line[words.start():])
        if frail:
            also = wanted

            def wanted(g, c, k=frail[1], n=int(frail[2])):
                return getattr(c, k) <= n and also(g, c)
        elif re.match(r"[^.,]*? (?:with|that) (?!mana value|a different|different)",
                      line[words.start():]):
            PART[0] = True
        many_ = re.match(r"(?:up to )?(two|three|four|five)\b", words[1])
        to = "play" if "onto the battlefield" in line else "yard" \
            if "into your graveyard" in line else "top" \
            if re.search(r"\bon top\b", line) else "hand"
        lands = re.search(r"\b(?:land|plains|island|swamp|mountain|forest)\b",
                          words[1])
        return lambda g, s, k: P.search(
            g, wanted, number(many_[1]) if many_ else 1, to, bool(lands))
    if what == "answer":
        scope, fate, types, count, tough, mv = e[1:7]
        if scope == "edict":
            m = re.search(r"sacrifices? (two|three) ", line)
            many_, mine = number(m[1]) if m else 1, "each player" in line

            def edict(g, s, k):
                for o in OPP.living(g):
                    P.fire(int(bool(OPP.kill_pod_count(g, o, many_))))
                for _ in range(many_ if mine else 0):
                    pool = P.creatures(g)
                    if pool:
                        KW.die(g, min(pool, key=lambda p: (
                            not p.is_token, p.card.free_mv, g.power_of(p))))
            return edict
        if scope not in ("one", "theirs") or not types:
            return None
        if tough == 99 and not mv and re.search(
                r"(?:target|each|all) [^.]*?with (?:power|toughness|mana value)"
                r" [^.]*?(?:less|greater)", line):
            PART[0] = True                         # a limit it cannot carry
        reach = OPP.Reach(frozenset(LETTER[t] for t in types if t in LETTER),
                          99 if scope == "theirs" else count, tough, mv,
                          fate == "destroy", scope == "one", name)
        m = re.search(r"deals? (\d+|x) damage to any (?:one )?target", line)
        if m:                         # nothing it kills: somebody's face
            size = SC.counted(line, "ping")

            def burn(g, s, k):
                if OPP.answer_pieces(g, name, reach):
                    P.fire()
                else:
                    P.one(g, int(m[1]) if m[1] != "x" else X if size is None
                          else size(g, s))
            return burn
        return lambda g, s, k: P.fire(OPP.answer_pieces(g, name, reach))
    if what == "then":
        fs = [f for f in (effect_fn(x, e[3], name) for x in e[2])
              if f is not None]
        return lambda g, s, k: [f(g, s, k) for f in fs if g.result is None] \
            if e[1](g, s) else None
    if what == "unmark":
        return lambda g, s, k: P.unmark(g, s)
    if what == "away":
        return lambda g, s, k: P.away(g, s, e[2])
    if what == "turns":
        TURNED[0] = True
        if e[2] == "back":
            return lambda g, s, k: P.come_back(g, s, "tapped and" in line)
        return P.transform
    if what == "mark":
        return lambda g, s, k: P.mark(g, s, e[2], n)
    if what == "lands":
        return lambda g, s, k: P.search(
            g, lambda g, c: c.name in EN.BASIC_LAND_NAMES, n, "hand", True)
    if what == "afloat":
        return lambda g, s, k: (MA.add(g, e[1], e[2]), P.fire())
    if what == "fight":
        return lambda g, s, k: P.fight(g, s, e[1] == "self")
    if what == "twice":
        return lambda g, s, k: P.twice(g, s, e[1])
    if what == "bigger":
        return lambda g, s, k: P.bigger(g, s, e[1])
    if what == "win":
        return lambda g, s, k: P.win(g)
    if what == "confide":
        return lambda g, s, k: P.confide(g, "you may" in line)
    if what == "boost":
        who, p, kws, haste = e[1:]
        got = filter_fn("creature")

        def boosted(g, s, k):
            if who == "self":
                team = [s] if s is not None and P.is_c(g, s) else []
            elif who == "worn":
                team = [q for q in [P.S(g)["host"]] if q is not None]
            else:
                team = [q for q in P.creatures(g) if got[0](g, q.card, q)
                        and not ((who == "other" or "another" in line)
                                 and q is s)]
                if who == "one":
                    team = [P.best(g, team)] if team else []
            P.boost(g, team, 0 if p is None else p if p != "x" else
                    count(g, team[0] if who == "one" and team else s)
                    if count is not None else X, kws, haste)
        return boosted
    if what == "pump" and len(e) > 4:
        p, _t, _kws, filt = e[1:5]
        if filt == "self":
            return lambda g, s, k: s is not None and P.eot(
                g, s, X if isinstance(p, tuple) else p)
        got = filter_fn(filt)
        if got is None:
            return None

        if not p:
            return None                     # keywords alone until end of turn

        def pump(g, s, k):
            team = [q for q in P.creatures(g) if got[0](g, q.card, q)]
            by = count(g, s) if count is not None else len(team) \
                if isinstance(p, tuple) else p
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
    if what == "energy":
        return lambda g, s, k: P.energy(g, n) and P.fire()
    if what == "prepared":
        return P.prepare
    if what == "held":
        return lambda g, s, k: P.hold_down(g, n, e[2])
    if what == "gives":
        def gives(g, s, k):
            some = OPP.living(g)
            PDK.they_draw(g, n, some[:1] if e[2] else some)
        return gives
    if what == "dig":
        ok = SC.cards_of(e[3])
        if ok is None:
            return None
        return lambda g, s, k: P.dig(g, n, e[2], lambda c: ok(g, c), e[4])
    if what == "blink":
        return lambda g, s, k: P.blink(g)
    if what == "twin":
        legend = "isn't legendary" in line
        worn = "copy of equipped creature" in line
        return lambda g, s, k: P.twin(g, s, legend, worn)
    if what == "again":
        def again(g, s, k):
            v = P.S(g)["var"]
            v["turns"] = v.get("turns", 0) + n
            P.fire()
        return again
    if what == "combat":
        def combat(g, s, k):
            P.fire(P.combat_more(g))
        return combat
    if what == "discard":
        def discard(g, s, k):
            had = sum(len(o.deck.hand) for o in OPP.living(g))
            if "each player" in line:
                AC.toss(g, min(n, len(g.hand)))
            if "each opponent" in line or "each player" in line:
                PDK.they_discard(g, n)
            elif OPP.living(g):
                PDK.discard(g, max(OPP.living(g),
                                   key=lambda o: len(o.deck.hand)), n)
            P.fire(had - sum(len(o.deck.hand) for o in OPP.living(g)))
        return discard
    if what == "wheel":
        most = "greatest number" in line
        may = "may discard" in line
        back = re.search(r"shuffles? (?:the cards from )?(?:their|your) hand"
                         r"( and graveyard)?", line)
        same = "draws that many cards" in line or "draw that many cards" in line

        def wheel(g, s, k):
            if back:                      # into the library, not discarded
                had = len(g.hand)
                if same and had < 2:
                    return
                g.library += g.hand + (g.graveyard if back[1] else [])
                g.hand.clear()
                if back[1]:
                    g.graveyard.clear()
                EN.crn_shuffle(g, "screen", g.library)
                P.draw(g, had if same else e[1], may=False)
                if not same:
                    PDK.they_wheel(g, e[1])
                return
            n = e[1] if count is None else count(g, s)
            if most:
                n = max([len(g.hand), *(len(o.deck.hand)
                                        for o in OPP.living(g))])
            if may and len(g.hand) >= n:
                return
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
                q.counters += many(g, s, k)
                P.fire()
        return best
    if what == "team":
        def team(g, s, k):
            for q in P.creatures(g):
                q.counters += many(g, s, k)
            P.fire()
        return team
    if what == "copied":
        return P.copy_it
    if what == "from hand":
        return P.from_hand(e[2])
    if what == "recast":
        low = [w for w in ("instant", "sorcery") if w in line]
        return P.recast(lambda c: any(w.title() in c.types for w in low)
                        and c.free_mv <= e[2], bool(n))
    return None


# ---- when it does it -------------------------------------------------------

def most_mv(line):
    """The mana value a "with mana value N or less" allows, 99 without one,
    None for one that is not a number here."""
    if "mana value" not in line or ITS_COST.search(line) and not re.search(
            r"with (?:total )?mana value", line):
        return 99
    m = re.search(r"with mana value (\d+)\b(?! or)", line)
    if m:
        return int(m[1])
    m = re.search(r"mana value (\d+|x) or less", line)
    if m is None or m[1] == "x" and "where x" in line:
        return 99 if re.search(r"mana value \d+ or greater", line) else None
    return X if m[1] == "x" else int(m[1])


def state_acts(rest) -> list:
    """The effects of "remove those counters, transform it and ...": what is
    done to the card itself first and last (§0z393)."""
    out = [("unmark",)] if THOSE.search(rest) else []
    out += [e for e in effects(rest, when="then") if e[0] != "turns"]
    m = GOES.search(rest)
    if m:
        out.append(("away", 1, m[1] == "sacrifice"))
    m = TURNS.search(rest)
    if m:
        if BACK[0] is None:
            PART[0] = True
        else:
            out.append(("turns", 1, m[1] and "back"))
    return out


COSTX = [False]             # is there an {X} in the card's cost?
# Said, and not played: what a line leaves out of what it is claimed to do.
UNSAID = re.compile(
    r"\bexchange\b|repeat (?:the following|this) process|each player loses life|"
    r"its controller (?:gains|creates|draws|may search)|"
    r"equal to its toughness|of the chosen type|of a (?:creature )?type|"
    r"enters? with [^.]*counter|that shares? |up to x target|"
    r"base power and toughness|\bdistribute\b|(?:that many|x) times|"
    r"and the other into your graveyard|\bfrom the top\b|"
    r"target opponent chooses one|"
    r"\bcloaks|\bincubates|the (?:second|third) time|"
    r"\bthat has the same|\bdouble its power|"
    r"any number of target creatures|tokens instead|pay an amount of|"
    r"from among them to your hand|this token gets \+|"
    r"\botherwise,|each player creates|you lose the game|\binfect\b|"
    r"discard a card at random|put any number of land cards|"
    r"put that many \+1/\+1")
# A price in the middle of an effect which nothing here takes.
UNPAID = re.compile(
    r"(?:^|\. |, |: |then )(?:you may )?(?:sacrifices? (?:a|an|two|three|any number of|"
    r"all|x)(?: \w+)? lands?\b|put (?:your hand|any number of cards from your "
    r"hand|all the cards in your hand)|exile a (?:blue|red|black|white|green) "
    r"card)|\bbottom of [^.]* that many cards(?! plus)|"
    r"return (?:this card|~) from your graveyard|sacrifice any number of|"
    r"spell an opponent controls\b[^.]*\.(?!$)|\bflips? a coin|"
    r"\bmove (?:one|a|any)[^.]*\. if you do|discard any number of cards|"
    r"counters on target creature an opponent|"
    r"\broll (?:a|two|three|four|five|six|x) d\d|villainous choice|"
    r"discards any number|each opponent may (?:sacrifice|pay|discard)|"
    r"\bput (?:~|this \w+) on top of its owner|can't attack this turn|"
    r"until your next turn, whenever|second time this ability|"
    r"target creature an opponent controls deals damage equal|"
    r"equal to its power to (?:another target|each other) creature(?! and each opp)|"
    r"is prevented this way|that player gains control of ~|"
    r"(?:^|\. |\u2022 )sacrifice an? [^.,]*, then|"
    r"exile (?:up to one )?target [^.]*cards? from (?:your|a) graveyard|"
    r"may have you draw|pay \d+ life or|\bif that player (?:has|controls)")
UNESCAPED = re.compile(r"^when (?:~|this creature) enters, sacrifice it unless "
                       r"it escaped\.?$")
# A line that is a drawback: a card without it is another, better card.
OWES = re.compile(
    r"at the beginning of your (?:next )?upkeep, (?:sacrifice|you lose|pay|"
    r"unless)|(?:^|, )you can't\b|\bisn't a creature\b|enters tapped|"
    r"^(?:when(?:ever)?|at) [^,]*, sacrifice (?:~|this|it unless|an? (?!opponent))|"
    r"can't attack or block|would enter\b|(?:^|you control )get -\d/-\d|"
    r"can't cast more than|"
    r"\byou lose (?:\d|x|half|life|the game)|skip your|"
    r"each opponent (?:draws|gains|creates|may)|"
    r"as an additional cost|cumulative upkeep|\becho\b|"
    r"\bloses \"enchant", re.I)
MY_HAND = re.compile(r"discards? (?:your|their) hand(?:,| and| then)|"
                     r"shuffles? the cards from (?:your|their) hand")
# A wipe that spares some of them, by what the engine's own does not ask.
SPARES = re.compile(
    r"\bwith(?:out)?\b|\bthat\b|\bexcept|\bother than|\bnon-?(?!land)\w+|"
    r"\bpower\b|\baren't|you control|\bcolou?rs?\b|\bchosen|\bunless|"
    r"\b(?:tapped|untapped|attacking|token|white|blue|black|red|green|"
    r"multicolou?red|legendary)\b")
SWEEPS = re.compile(r"(?:destroy|exile|return|sacrifices?) (?:all|each)[^.]*|"
                    r"(?:all|each) creatures?[^.]*? gets? -[^.]*|"
                    r"damage to each [^.]*")


def sweeps(text) -> bool:
    """Is this the engine's own sweeper: every creature, of both sides?"""
    said = [s for s in SWEEPS.findall(text) if re.search(
        r"creature|permanent", s)]
    if re.search(r"deals x damage", text) and not COSTX[0]:
        return False
    if any(re.search(r"gets? -(?:x|[1-4])/|artifact|\blands?\b", s)
           for s in said):
        return False
    return bool(said) and not any(SPARES.search(s) for s in said) \
        and not re.search(r"\breturn (?:those|them|the exiled|each)", text)


# Your own loss of life (Phyrexian Arena, Read the Bones, a pinger that hits
# "each player"): not a payment, so never refused.
BLEEDS = re.compile(
    r"(?:\byou|\band(?: you)?|, (?:then )?you|^|,) ?lose (\d+|x) life|"
    r"deals (\d+|x) damage to (?:you\b|each player\b|each creature and each "
    r"player\b)|each player loses (\d+|x) life|"
    r"target player [^.]*\bdraws [^.]* and loses (\d+) life")
HALVES = re.compile(r"you lose half your life")
ITS_COST = re.compile(r"lose life equal to (?:its|that (?:card|creature|"
                      r"permanent|spell)'s) mana value")
SOONEND = re.compile(
    r"at the beginning of the next end step[^.]*?(sacrifice|exile)|"
    r"(sacrifice|exile) [^.]*?at the beginning of (?:the|your) next end step")
MORE_TOKENS = re.compile(r"(?:, and |, | and )(an?|one|two|three) (?:tapped )?"
                         r"(\d+)/(\d+)([^.,]*?)creature tokens?([^.,]*)")
LANDS_IN = re.compile(r"search your library for up to (\w+) [^.]*?(?:land|"
                      r"forest|plains|island|swamp|mountain)[^.]*?cards?[^.]*?"
                      r"put (?:them|those cards)[^.]*? onto the battlefield")
PAIDBACK = re.compile(r"you gain life equal to the life lost this way")
UNCOUNTED = re.compile(r"\bfor each\b|\bequal to\b|\bwhere x\b")


# What another player is given: none of it is yours.
THEIR_GAIN = re.compile(r"\b(?:target|an|each) opponent (?:creates|draws) [^.]*|"
                        r"(?<=that player exiles that card), then draws a card")


def effects(line, when=None, tapped=False) -> list:
    """`_effects`, with what it costs you in life, and the parts of a list."""
    if THEIR_GAIN.search(line):
        PART[0] = True
        return effects(THEIR_GAIN.sub("", line), when, tapped)
    if GIFTED in line:
        return effects(line.replace(GIFTED, "").replace(" .", ""), when,
                       tapped) + [("gives", 1, True)]
    if re.search(r"shuffle (?:~|this artifact|it)\b[^.]*\binto\b", line):
        return []                                  # gone with it: Elixir
    if UNPAID.search(line) or when == "cast" and re.search(
            r"\bwhenever [^.]*this turn", line):
        return []
    if when != "cast" and re.search(
            r"\w(?<!\bas)(?<!\beven)(?<!\bonly)(?<!\bthen) if (?:you (?!do\b|don't|can't)|you've|"
            r"an opponent|there|your life|that creature|a creature you)", re.sub(r"^ ?if [^,]*, ", "", line)):
        return []
    if re.search(r"opponent gains control of (?:~|this \w+)", line) \
            and when not in ("act", "sac"):
        return _effects(line, when, tapped) + [("away", 1, False)]
    line = re.sub(r'"[^"]*"', "", line)            # what it gives another
    out = _effects(line, when, tapped)
    if when == "cast" and re.search(r"play an additional land this turn", line):
        out.append(("drop", 1))
    if not out or "\u2022" in line:
        return out
    PART[0] |= bool(UNSAID.search(line) or THENPAY.search(line))
    if re.search(r"sacrifices? (?:a|an|two|three) (?!(?:nontoken )?creatures?\b"
                 r"(?! with))", line):
        out = [e for e in out if e[:2] != ("answer", "edict")]
    if MY_HAND.search(line) and any(e[0] == "draw" for e in out):
        out = [("wheel",) + e[1:2] if e[0] == "draw" else e for e in out
               if e[0] != "discard"]
    if any(e[0] == "answer" and "exile" in e for e in out) and re.search(
            r"exile (?:up to one |another |other |target |two |three )*creatures? "
            r"you (?:own|control)", line):
        out = [e for e in out if e[0] not in ("answer", "blink")]
        out.append(("blink", 1))
    if when not in ("act", "sac") and any(True for _ in re.finditer(
            r"(?:^|\. |, |then )sacrifice (?:~|this \w+)(?! unless)\b", line)) \
            and not any(e[0] == "away" for e in out):
        out.append(("away", 1, True))
    if any(e[0] == "answer" for e in out) and re.search(
            r"lose life equal to (?:its|that \w+'s) mana value", line):
        out.append(("bleed", X))
    if any(e[0] == "token" for e in out):
        for s in re.findall(r"creates? [^.]*", re.sub(r'"[^"]*"', "", line)):
            for m in list(MORE_TOKENS.finditer(s)):
                out.append(("token", number(m[1]), int(m[2]), int(m[3]),
                            "flying" in m[4] + m[5],
                            ((m[4].split() or ["creature"])[-1],), True))
    m = LANDS_IN.search(line)
    if m and not SPLIT_FETCH.search(line):
        out = [("ramp", number(m[1])) if e[0] == "ramp" else e for e in out]
    if PAIDBACK.search(line) and any(e[0] == "drain" for e in out):
        out = [e for e in out if e[0] != "life"] + [("back", 1)]
    m = re.search(r"\b(?:then|and) discards? (a|one|two|three) cards?", line)
    if m and any(e[0] in ("draw", "tutor") for e in out) \
            and not any(e[0] == "loot" for e in out):
        out.append(("toss", number(m[1])))
    m = re.search(r"\bdiscard (a|one|two|three) cards?, then draw", line)
    if m and not any(e[0] in ("toss", "loot") for e in out):
        out.insert(0, ("toss", number(m[1])))
    out.sort(key=lambda e: e[0] != "mark" or line.find(e[2] + " counter")
             > line.find("then "))
    m = BLEEDS.search(re.sub(r"(?:^|(?<=\. ))(?:then,? )?if [^.]*\.", "", line))
    if m and not any(e[0] == "confide" for e in out):
        out.append(("bleed", number(next(x for x in m.groups() if x))))
    elif HALVES.search(line):
        out.append(("bleed", "half"))
    return out


def effect_fn(e, line, name):
    """`_effect_fn`, and what goes again at the end of the turn."""
    f = _effect_fn(e, line, name)
    if f is None:
        return None
    m = re.search(r"(?:^|\. |, |then )for each ([^,.]*), (?:you )?(?:create|draw|"
                  r"put|gain|~ deals|deal|return)", line)
    if m:
        times = SC._noun(m[1].replace("land you control", "lands you control"))
        if times is None:
            PART[0] = True
        else:
            def f(g, s, k, one=f):
                for _ in range(min(20, int(times(g, s)))):
                    if g.result is None:
                        one(g, s, k)
    said = SC.SAYS.get(SC.WHAT.get(e[0], e[0]))
    if said is not None and e[1:2] != (PD.AMOUNT,) \
            and SC.counted(line, e[0]) is None \
            and m is None and not (e[0] == "life" and PAIDBACK.search(line)):
        for s in re.split(r"(?<=\.) ", re.sub(r'"[^"]*"', "", line)):
            m = said.search(s)
            if m and (UNCOUNTED.search(s[m.start():]) or not COSTX[0]
                      and re.search(r"\bx\b", m[0]) and "{x}" not in line):
                return None                        # how many is not known
    m = SOONEND.search(line)
    if m is None or e[0] not in ("twin", "recur", "raise", "from hand",
                                 "token", "tutor"):
        return f

    def brief(g, s, k):
        had = {id(p) for p in g.board}
        f(g, s, k)
        P.S(g)["turn"].setdefault("doomed", []).extend(
            (p, m[1] or m[2]) for p in g.board if id(p) not in had)
    return brief


# The census says more of a pod's card than this screen plays (§0z396): what a
# card on top of the library or in the graveyard is to it, and what it leaves.
AS_WAS = {"topdeck": "tutor", "bury": "tutor", "reclaim": "recur"}
POD_ONLY = frozenset(PRC.WORDS) - {*AS_WAS, "oneof", "construct"}


def clauses(*a) -> list:
    """`pod_deck_census.clause_effects` in this screen's words."""
    out = []
    for e in PD.clause_effects(*a):
        if e[0] == "oneof":
            out += e[2]
        elif e[0] == "construct":
            out.append(("token", e[1], 0, 0, False, ("construct",)))
        elif e[0] == "wheel" and isinstance(e[1], str):
            out += [("wheel", 7)]
        elif e[0] in AS_WAS:
            out.append((AS_WAS[e[0]],) + e[1:])
        elif e[0] == "answer":
            out.append(e[:8])
        elif e[0] == "recur":
            out.append(e[:2])
        elif e[0] not in POD_ONLY:
            out.append(e)
    return out


def whens(line) -> list:
    return [("turn" if w == "end" else w, c) for w, c in PD.when_of(line)]


def named_trigger(line):
    own = PD.triggers_of(line)
    return [("hit", "", rest) if when == "hits" else (when, filt, rest)
            for when, filt, rest in own] if own else own


def _effects(line, when=None, tapped=False) -> list:
    m = THEN.match(line) if "\u2022" not in line else None
    if m:
        out, test = effects(m[1], when, tapped), condition(m[2], None, ON[0])
        acts = state_acts(m[3]) if test is not None else []
        PART[0] |= not acts
        return out + ([("then", test, acts, m[3])] if acts else [])
    line = COUNTED.sub(lambda m: MORE[m[0]], THEIRS.sub("", line))
    mana = MA.added(line) if when not in (None, "act", "sac", "walker", "spell") \
        and ":" not in line and not tapped else None
    if mana and (when != "turn" or "main phase" in line):
        return [("afloat", *mana)] + effects(MA.ADDS.sub("", line), None,
                                             tapped)
    out = [e for e in clauses(line, COSTX[0] and "where x" not in
                                        line, when, tapped)]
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
            n *= 1 + line.startswith(" twice", m.end()) \
                + 2 * line.startswith(" three times", m.end())
            out.append(("act", what, n))
    if re.search(r"target (?:white|blue|black|red|green|multicolou?red|"
                 r"monocolou?red|colorless) ", line):    # a rival's colours
        out = [e for e in out if e[0] != "answer"]
    m = re.search(r"target player gains (\d+) life", line)
    if m and not any(e[0] == "life" for e in out):
        out.append(("life", int(m[1])))
    # What is counted, where the census reads no such effect (§0z393).
    had = {e[0] for e in out}
    if "life" not in had and SC.counted(line, "life"):
        out.append(("life", 1))
    if not had & {"drain", "ping", "hurt", "answer"} \
            and SC.counted(line, "ping") and not re.search(
                r"damage[^.]* to target creature|\byou lose", line):
        out.append(("drain" if "each opponent" in line else "ping", 1))
    if "token" not in had and SC.counted(line, "size"):
        m = SIZED.search(line)
        out.append(("token", number(m[1]), "x", "x", "flying" in line,
                    ((m[2].split() or ["creature"])[-1],)))
    if not had & {"grow", "best", "team"} and SC.counted(line, "best") \
            and re.search(r"counters on target creature", line):
        out.append(("best", 1))
    if COPIED.search(line) and when == "ycast":
        out.append(("copied",))
    m = FROM_HAND.search(line)
    if m:
        ok = SC.cards_of(m[1] + (m[2] or ""))
        if ok is not None:
            out.append(("from hand", 1, ok))
    m = RECAST.search(line)
    if m:
        cap = re.search(r"mana value (\d) or less", line)
        out.append(("recast", int("without paying" in line),
                    int(cap[1]) if cap else 99))
    m = ENERGY.search(line)
    if m:
        out.append(("energy", m[1].count("{e}")))
    if re.search(r"\bbecomes? prepared\b|\benters prepared\b", line):
        out.append(("prepared",))
    for m in (HELD.search(line), CANT.search(line)):
        if m is None or m.re is HELD and m[0].startswith("tap") and not \
                re.search(r"opponent|defending player|you don't control",
                          m["who"]):
            continue
        n = (m["n"] or "one").replace("up to ", "").strip()
        if "goad each creature that had" in line:  # the ones it was put on;
            n = "one"                              # a rival may decline
            PART[0] |= "each player may" in line
            if PART[0]:
                out.append(("best", 2))
                break
        if re.search(r"(?:target|that) (?:player|opponent) controls", m[0]):
            n = "three"                            # one rival's, not the pod's
        stay = not m[0].startswith("tap") and m.re is HELD \
            or "doesn't untap" in line or "don't untap" in line \
            or "stun counter" in line
        out.append(("held", 20 if n in ("each", "all", "any number of")
                    else 1 if n == "target" else number(n), stay))
        break
    m = DIG.search(line)
    if m:
        k = {"any number of": 9, "all": 9, "that": 1}.get(m["k"])
        out = [e for e in out if e[0] not in ("draw", "tutor")]
        out.append(("dig", number(m[1]), k or number(m["k"]), m["what"],
                    bool(re.search(r"(?:rest|others?) into your graveyard",
                                   line))))
    m = GIVES.search(line)
    if m:
        out.append(("gives", number(m[1]), "target" in m[0]))
    m = TURNS.search(line)
    if m and BACK[0] is not None:
        out = [e for e in out if e[0] not in ("recur", "blink")]
        out.append(("turns", 1, m[1] and "back"))
    if SPLIT_FETCH.search(line) and any(e[0] == "ramp" for e in out):
        out = [e for e in out if e[0] != "ramp"] + [("ramp", 1), ("lands", 1)]
    m = MANY_SOUGHT.search(line)
    if m and not any(e[0] in ("tutor", "ramp") for e in out):
        out.append(("tutor", 1))
    m = FIGHTS.search(line)
    if m:
        out = [e for e in out if e[0] != "fight"]
        out.append(("fight", "one" if "target" in m["who"] else "self"))
    m = DOUBLES.search(line)
    if m:
        out = [e for e in out if e[0] != "twice"]
        out.append(("twice", {"each": "all", "any number of": "all",
                              "target": "one"}.get(m["on"], "self")))
    m = GROWS.search(line)
    if m and "until end of turn" in line:
        out.append(("bigger", "all" if m["who"].startswith("each") else
                    "worn" if m["who"].startswith("equipped") else "one"
                    if "target" in m["who"] or m["who"] == "that creature"
                    else "self"))
    m = MARKS.search(line)
    if m:
        out.append(("mark", number(m[1]), m[2]))
    if CONFIDE.search(line):
        out.append(("confide",))
    if re.search(r"(?:^|, |\. |: )you win the game\.?$", line):
        out.append(("win",))
    if any(e[0] == "wheel" for e in out):          # its own draw and discard
        out = [e for e in out if e[0] not in ("draw", "discard")]
    if COMBAT.search(line):
        out.append(("combat", 1))
    if AGAIN.search(line) and not any(e[0] == "again" for e in out):
        out.append(("again", 1))
    m = LOSES.search(line)
    if m and not any(e[0] in ("ping", "hurt", "drain") for e in out):
        out.append(("hurt", number(m[1])))
    m = BOOST.search(line)
    if m and (m["pre"] or "until end of turn" in line[m.start():]) \
            and "~ and" not in line[:m.start()]:
        said = f"{m['k1'] or ''} {m['k'] or ''}"
        kws, who = lent(said), m["who"]
        out = [e for e in out if e[0] not in ("pump", "pump1")]
        if m["p"] or kws or "haste" in said:
            out.append(("boost", "one" if "target" in who else
                        "self" if who in ("~", "this creature", "it") else
                        "worn" if who.startswith("equipped") else
                        "other" if who.startswith("other") else "all",
                        m["p"] if m["p"] in ("x", None) else int(m["p"]),
                        kws, "haste" in said))
    out = [("pump1",) + e[1:] if e[0] == "pump" and len(e) > 4
           and e[4] in ("one", "that") and e[1] else e for e in out]
    if ("act", "learn", 1) in out:             # the draw is the action's own
        out = [e for e in out if e[0] not in ("draw", "loot")]
    return out


def number(word) -> int:
    return int(word) if word.isdigit() else NUMBER.get(word, X)


def strongest(g, *_):
    """The creature whose power the line asks: your best."""
    q = P.best(g)
    P.S(g)["it"] = (0, 0) if q is None else (g.power_of(q), q.card.free_mv)


def escaped(g, perm) -> bool:
    """It was cast from the graveyard: only escape does that to a permanent
    that asks. Asked once: put back by another card, it did not escape."""
    return g.kw is not None \
        and g.kw.tags.pop(id(perm.card), None) == ("yard", None)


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
            t[id(on), line] = nth = t.get((id(on), line), 0) + 1
            if nth != (1 if limit in ("once", "batch") else int(limit)):
                return
        if perm is not None and perm.card.is_creature:
            P.S(g)["it"] = g.power_of(perm), perm.card.free_mv
            P.S(g)["itp"] = perm
        act(g, src, amount)
    def add(event, f):
        on.setdefault(event, []).append(f)
    if when in ("etb", "spell"):
        add("enter", lambda g, s: act(g, s, 1))
    elif when == "cast":
        mighty = re.search(r"equal to its power", line)

        def resolved(g, c):
            if mighty:
                strongest(g)
            act(g, None, 1)
        add("spell", resolved)
    elif when == "attack":
        add("attack", lambda g, s, at: act(g, s, 1)
            if any(p is s or p is P.S(g)["host"] for p in at) else None)
    elif when == "hit":
        def hit(g, s, at, lost):
            if lost and ("creature you control" in line
                         or "creatures you control" in line
                         or any(p is s for p in at)
                         or any(p is P.S(g)["host"] for p in at)):
                act(g, s, sum(n for _o, n in lost))
        add("dmg", hit)
    elif when == "dies":
        add("gone", lambda g, p, died: act(g, p, 1) if died else None)
    elif when in ("death", "ydies"):
        add("left", lambda g, s, q, died: told(g, s, q.card, q)
            if died and q.card.is_creature
            and (q is not s or when == "death") else None)
    elif when == "odies" and re.search(r"(?<!non)token", str(filt)):
        return False                                   # which one is not known
    elif when == "odies" and re.search(
            r"(?:that creature|its)(?:'s)? controller (?:may )?(?:draw|gain|"
            r"create)", line):
        return False                                   # theirs, not yours
    elif when == "odies":
        add("poddeaths", lambda g, s, o, n: [
            told(g, s) for _ in range(int(n))])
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
STEPS = (("beginning of combat", "combat"), ("beginning of each combat", "combat"),
         ("upkeep", "upkeep"),
         ("end step", "end"), ("main phase", "pre"), ("draw step", "upkeep"))


EVERYONES = re.compile(r"^at the beginning of each (?:player's )?(?:upkeep|"
                       r"end step),(?!.*\b(?:that player|this turn)\b)")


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
MANY = dict(NUMBER, six=6, seven=7, eight=8, nine=9, ten=10, twelve=12,
            fifteen=15, twenty=20, thirty=30)


def _yard_types(g) -> int:
    return len({t for c in g.graveyard for t in c.types}
               | ({"Land"} if any(c.is_land for c in g.graveyard) else set()))


def _many(word) -> int:
    return MANY.get(word) or (int(word) if word.isdigit() else 99)


def _kicked(g, s) -> int:
    tag = g.kw.tags.get(id(s if s is not None else P.Cur.card))
    return tag is not None and tag[0] in ("kicked", "bargained")


def _is_a(card, kind) -> bool:
    """Is `card` "a noncreature spell", "an instant or sorcery"?"""
    if kind == "noncreature":
        return not card.is_creature
    return bool(card.types & {w.title() for w in kind.split(" or ")})


# (words, test(g, src, the words' groups), is it `g.kw` that knows)
CONDITIONS = tuple((re.compile(f"^(?:{pat})$"), test, wake) for pat, test, wake
                   in (
    (r"this spell's (prowl|surge|spectacle|freerunning|awaken) cost was paid",
     lambda g, s, m: (g.kw.tags.get(id(P.Cur.card)) or (None,))[0] == m[1],
     True),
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
    (r"there are (\w+) or more permanent types among cards in your graveyard",
     lambda g, s, m: len({t for c in g.graveyard for t in c.types} & {
         "Creature", "Artifact", "Enchantment", "Land", "Planeswalker",
         "Battle"}) >= MANY.get(m[1], 4), False),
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
    (r"(?:~|it|this \w+) has (\w+) or more (\w+) counters on it|there are "
     r"(\w+) or more (\w+) counters on (?:~|it|this \w+)",
     lambda g, s, m: P.marked(g, s, m[2] or m[4]) >= _many(m[1] or m[3]),
     False),
    (r"you(?:'ve)? (?:drew|drawn) (more than one|two or more|three or more) "
     r"cards? this turn", lambda g, s, m: g.m["cards_drawn"] - P.S(g)["var"].get(
         "drew", 0) >= 2 + m[1].startswith("three"), False),
    (r"an opponent lost (\d) or more life this turn",
     lambda g, s, m: any(g.kw.lives.get(id(o), o.life) - o.life >= int(m[1])
                         for o in g.opponents), True),
    (r"an opponent controls (\w+) or more creatures",
     lambda g, s, m: any(o.creatures >= _many(m[1]) for o in OPP.living(g)),
     False),
    (r"you created a token this turn",
     lambda g, s, m: bool(P.S(g)["turn"].get("made")), False),
    (r"you have fewer than (\w+) cards in hand",
     lambda g, s, m: len(g.hand) < _many(m[1]), False),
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
    (r"(?:~|it|this \w+)(?: is|'s) (tapped|untapped)",
     lambda g, s, m: s is not None and s.tapped == (m[1] == "tapped"), False),
    (r"(?:~|it|this \w+)(?: is|'s) attacking|(?:~|this \w+) attacked this "
     r"turn", lambda g, s, m: id(s) in g.kw.attackers, True),
    (r"(?:~|it|this \w+) (?:is monstrous|has a \+1/\+1 counter on it)",
     lambda g, s, m: s is not None and s.counters > 0, False),
    (r"you control (\w+) or more lands with the same name",
     lambda g, s, m: max((sum(q.card.name == p.card.name for q in g.board)
                          for p in g.board if p.card.is_land), default=0)
     >= _many(m[1]), False),
    (r"you're the monarch", lambda g, s, m: bool(g.monarch), False),
    (r"an opponent controls more lands than you",
     lambda g, s, m: any(o.deck.lands > sum(p.card.is_land for p in g.board)
                         for o in OPP.living(g)), False),
    (r"you have more cards in hand than each opponent",
     lambda g, s, m: all(len(o.deck.hand) < len(g.hand)
                         for o in OPP.living(g)), False),
    (r"you have (\w+) or more cards in hand",
     lambda g, s, m: len(g.hand) >= _many(m[1]), False),
    (r"you have one or fewer cards in hand",
     lambda g, s, m: len(g.hand) < 2, False),
    (r"you have at least (\d+) life more than your starting life total",
     lambda g, s, m: g.your_life >= 40 + int(m[1]), False),
    (r"(?:there are )?(\w+) or more permanent cards (?:are )?in your graveyard",
     lambda g, s, m: sum(1 for c in g.graveyard if not c.types & {
         "Instant", "Sorcery"}) >= _many(m[1]), False),
    (r"you've cast an? (noncreature|instant or sorcery|creature|artifact|"
     r"enchantment)(?: spell)? this turn",
     lambda g, s, m: any(_is_a(c, m[1]) for c in P.S(g)["turn"].get(
         "spells", ())), False),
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
    m = re.match(r"^you control (\w+) or more (.*)$", words)
    many = m and SC._noun(m[2] + " you control")
    if many and _many(m[1]) < 99:
        return lambda g, s, n=_many(m[1]): many(g, s) >= n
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


BAND = re.compile(r"^level (\d+)(?:-\d+|\+)$")
LEVEL = re.compile(r"^((?:\{[^}]+\})+): level (\d)")
SIGNET = re.compile(r"^\{1\}, \{t\}: add \{([wubrg])\}\{([wubrg])\}")
# A cost with a part that is not mana or {T}: life, a creature, a card.
PRICED = re.compile(r"^((?:[^:.\"]*, )?(?:pay \d+ life|pay (?:\{e\} ?)+|sacrifice (?:a|an|another|"
                    r"two|three)[^:.\"]*|discard an? [^:.\"]*|tap (?:an|two|"
                    r"three|four|five) [^:.\"]*|remove (?:a|an|one|two|three|"
                    r"four|five|six|seven|eight) \w+ counters? from (?:~|this)"
                    r"[^:.\"]*|waterbend \{\d+\}|collect evidence \d+|blight \d|"
                    r"put an? \w+ counter on (?:~|this)[^:.\"]*)(?:, [^:.\"]*)?): (.*)$")
SPEND = re.compile(rf"^(remove|put) (a|an|one|two|three|four|five|six|seven|"
                   rf"eight) ({SC.MARK}) counters? (?:from|on) {ON_IT}"
                   r"( and sacrifice it)?$")


def priced(text):
    """pay(g, src, dry) of a cost, or None: a part of it is not read."""
    mana, tapped, life, food, kind, toss, idle = 0, False, 0, 0, None, 0, 0
    volts, spend, itself = 0, None, False
    water, proof, blight = 0, 0, 0
    for part in text.split(", "):
        if "{x}" in part:
            return None
        m = re.match(r"^pay (\d+) life$", part)
        s = re.match(r"^sacrifice (a|an|another|two|three)(?: other)?(?: white|"
                     r" blue| black| red| green)? (creature|"
                     r"artifact|token|permanent|treasure|food|clue)s?"
                     r"(?: token)?s?$", part)
        t = re.match(r"^tap (an|two|three|four|five)(?: other)? untapped "
                     r"creatures? you control$", part)
        c = SPEND.match(part)
        if c:
            spend = (c[3], number(c[2]) * (-1 if c[1] == "remove" else 1))
            itself = itself or bool(c[4])
        elif re.match(rf"^sacrifice {ON_IT}$", part):
            itself = True
        elif m:
            life += int(m[1])
        elif re.match(r"^(?:pay )?(?:\{e\} ?)+$", part):
            volts += part.count("{e}")
        elif s:
            food, kind = {"two": 2, "three": 3}.get(s[1], 1), s[2]
        elif t:
            idle = MANY.get(t[1], 1)
        elif re.match(r"^waterbend \{\d+\}$", part):
            water = int(re.search(r"\d+", part)[0])
        elif re.match(r"^collect evidence \d+$", part):
            proof = int(part.split()[-1])
        elif re.match(r"^blight \d$", part):
            blight = int(part[-1])
        elif re.match(r"^discard (?:an?|two|three) (?:card|land card)s?$", part):
            toss = number(part.split()[1])
        elif re.match(r"^(?:\{[^}]+\})+$", part):
            tapped = tapped or "{t}" in part
            mana += PD.mana_of(part.replace("{t}", ""))
        else:
            return None

    def pay(g, src):
        if volts and P.S(g)["var"].get("energy", 0) < volts \
                or spend and P.marked(g, src, spend[0]) + spend[1] < 0:
            return False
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
                         or kind in p.card.name.lower())
                     and not any(q is p for q in pool)]
        rest = [p for p in P.creatures(g) if not p.tapped and p is not src]
        due, dead, sick = mana, [], None
        if water:                    # a creature or artifact taps for {1}
            help_ = [p for p in g.board if not p.tapped and p is not src
                     and not p.card.is_land and not p.card.mana_ability
                     and (p.card.is_creature or "Artifact" in p.card.types)]
            help_ = help_[:water]
            due += water - len(help_)
        if proof:
            for c in sorted(g.graveyard, key=P.rank):
                if sum(x.free_mv for x in dead) >= proof:
                    break
                dead.append(c)
            if sum(x.free_mv for x in dead) < proof:
                return False
        if blight:
            sick = min((p for p in P.creatures(g)), key=lambda p: (
                g.toughness_of(p) <= blight, g.power_of(p)), default=None)
            if sick is None or g.toughness_of(sick) <= blight \
                    and not sick.is_token:
                return False
        if len(pool) < food or len(rest) < idle or toss and len(g.hand) <= toss \
                or life and g.your_life < life + max(
                    10, OPP.clock_floor(g)) or due and (
                        P.spare(g) < due or not g.pay({"gen": due})):
            return False
        if due:                      # a Treasure of them may have paid that
            pool = [p for p in pool if any(q is p for q in g.board)]
            if len(pool) < food:
                return False
        for p in help_ if water else ():
            p.tapped = True
        for c in dead:
            P.take(g.graveyard, c)
        if sick is not None:
            sick.counters -= blight
            if g.toughness_of(sick) <= 0:
                KW.die(g, sick)
        if volts:
            P.energy(g, -volts)
        if spend:
            P.mark(g, src, *spend)
        if itself:
            FX.bury(g, src)
        if tapped:
            src.tapped = True
        for p in rest[:idle]:
            p.tapped = True
        if life:
            EN.pay_life(g, life)
        for p in pool[:food]:
            if p.card.is_creature:
                P.S(g)["it"] = g.power_of(p), p.card.free_mv
                KW.die(g, p)
            elif any(q is p for q in g.board):       # one's death took it
                g.board.remove(p)
        if toss:
            AC.toss(g, toss)
        return True
    return pay


def bought(pay, acts, given, limit, aimed=False):
    """Such an ability, once a turn ("once" for good) after combat."""
    def f(g, src):
        done = P.S(g)["var" if limit == "once" else "turn"]
        if limit == "boast" and id(src) not in g.kw.attackers \
                or aimed and not any(o.creatures > 0 for o in OPP.living(g)):
            return
        if done.get((id(src), id(f))) or given is not None and not given(
                g, src) or not pay(g, src):
            return
        done[id(src), id(f)] = True
        for act in acts:
            if g.result is None:
                act(g, src, 1)
    return f


def extra_costs(lines) -> tuple:
    """(the lines less them, {"entwine": cost, "escalate": ..., "overload"})"""
    got, out = {}, []
    for l in lines:
        for m in EXTRA.finditer(l):
            got[m[1]] = KC.cost(m[2])
        l = EXTRA.sub("", l).strip()
        if l:
            out.append(l)
    return out, got


def modal(line, name, when, extra=None):
    """(act, the modes read, how many there are) of "choose one \u2014 ...", or
    None. The modes are tried in the census's order (an answer before a card
    before a body), and one that finds nothing to do leaves its choice to the
    next. A mode past the first of an entwined or escalated spell is paid for,
    and each of a spree's."""
    extra, m = extra or {}, SPREE.match(line)
    prices = []
    if m:
        count, parts = 9, re.split(r" ?\+ (?=\{)", " " + m[1])[1:]
        prices = [KC.cost(p.split(" \u2014 ")[0]) for p in parts]
        parts = [p.split(" \u2014 ", 1)[-1] for p in parts]
    else:
        m = MODAL.search(line)
        if m is None:
            return None
        parts = re.split(r" ?\u2022 ?", m[2])[1:]
        count = {"one or both": 2, "one or two": 2, "up to two": 2, "two": 2,
                 "three": 3, "up to three": 3, "one or more": 9,
                 "any number": 9}.get(m[1], 1)
        if "entwine" in extra:
            count = len(parts)
        if "each mode must target a different player" in line \
                and "target player" in m[2]:
            count, PART[0] = 1, True      # one is yours, the rest are a gift
    more = extra.get("entwine") or extra.get("escalate")
    both = "control a commander" in line
    ways = []
    for i, part in enumerate(parts):
        es = effects(part, when=when)
        if any(e[:2] == ("answer", "all") and "C" in e[3] for e in es):
            if not prices and sweeps(part):
                return None                   # a sweeper's gate is the engine's
            continue
        fs = [f for f in (effect_fn(e, part, name) for e in es) if f]
        if fs:
            rank = min(PD.MODES.index(e[0]) if e[0] in PD.MODES else 50
                       for e in es)
            ways.append((rank, i, fs, prices[i] if prices else None))
    if not ways:
        return None
    ways.sort(key=lambda w: w[:2])
    chance = "at random" in line
    fresh = "hasn't been chosen" in line

    def act(g, src, k):
        left = max(count, 2 if both and g.commander_cast else 0)
        done = 0
        used = P.S(g)["turn" if "this turn" in line else "var"].setdefault(
            (id(ways), id(src)), set()) if fresh else set()
        pick = EN.crn_randrange(g, f"screen mode {name}", len(parts)) \
            if chance else None
        for _rank, _i, fs, price in ways:
            if not left or g.result is not None:
                return
            if _i in used or pick is not None and _i != pick:
                continue
            if price is None and done and more:
                price = more if "escalate" in extra or done == 1 else None
            if price and not P.pays(g, price):
                continue
            before = P.Cur.fires
            for f in fs:
                if g.result is None:
                    f(g, src, k)
            if P.Cur.fires > before:
                left, done = left - 1, done + 1
                used.add(_i)
    return act, len(ways), len(parts)


def overloaded(e, line, name, act, cost, base):
    """OVERLOAD (702.96): "each" in place of "target", for the rest of its
    cost, when that is there."""
    if e[0] != "answer" or e[1] != "one":
        return act
    wide = effect_fn((e[0], "theirs") + tuple(e[2:]), line, name)
    more = KW.reduce(cost, sum(base.values()))
    more = {"gen": max(0, sum(cost.values()) - sum(base.values()))}
    return lambda g, s, k: (wide if P.pays(g, more) else act)(g, s, k)


def special(line, name, on, fields, specs, given=None) -> bool:
    """The lines that are one rule each: off the top of the library, a mana
    ability that counts, "costs {1} less for each", a Mother of Runes, an
    alternative cost."""
    line = line.rstrip(".")
    m = TOP.match(line)
    if m:
        what = next((x for x in m.groups()[2:5] if x is not None), None)
        ok = None
        if what is not None:
            words = [w for w in re.split(r" and | or | |, ", what.strip())
                     if w and w != "spells"]
            got = filter_fn("|".join(words).replace("instant|sorcery",
                                                    "instant_sorcery"))
            if words and got is None:
                return False
            ok = got[0]
            if m[6]:
                ok = (lambda g, c, ok=ok: ok(g, c) and c.power <= 2)
        land, cast = P.off_the_top("lands" in m[2], ok, 1 if m[1] else 20)
        if "lands" in m[2]:
            on.setdefault("pre", []).append(land)
        if ok is not None:
            for ev in ("main", "main2"):
                on.setdefault(ev, []).append(cast)
        return True
    if MANA_X.match(line):
        f = SC.counted(line, "mana")
        if f is None:
            return False
        m = MANA_X.match(line)
        f = P.tapped_for(f, frozenset((m[1] or m[2] or "wubrg").upper()))
        for ev in ("enter", "upkeep", "pre", "main"):
            on.setdefault(ev, []).append(f)
        on.setdefault("sees", []).append(lambda g, s, q: f(g, s))
        return True
    m = MINE_LESS.match(line)
    if m:
        f = SC._noun(m[2])
        if f is None:
            return False
        by = 1 if m[1] == "x" else int(m[1])
        on.setdefault("wake", [])
        on.setdefault("mine", []).append(lambda g: by * f(g, None))
        return True
    m = re.match(r"^when (?:~|this creature) enters, copy target instant or "
                 r"sorcery spell", line)
    if m:
        on.setdefault("reply", []).append(P.reply(fields["cost"]))
        return True
    if MOTHER.match(line):
        fields["_mother"] = True
        return True
    for pat, how in ALT:
        m = pat.match(line)
        if m:
            on.setdefault("wake", [])
            if re.search(r"\band (?:exile|discard|return|sacrifice) [^.]*rather "
                         r"than", line):
                return False                       # Force of Will's blue card
            PART[0] |= bool(re.match(r"if you control a (?!commander)", line))
            fields["extra"]["alt"] = how(m)
            if not line.startswith("if it's not"):
                specs["alt cost"] = how(m)
            return True
    m = re.match(r"^evoke ?\u2014 ?exile a (\w+) card from your hand", line)
    if m and m[1] in COLOUR:
        on.setdefault("wake", [])
        specs["evoke alt"] = ("exile", COLOUR[m[1]])
        return True
    return False


def shield(text) -> tuple:
    """(`opponents.PROTECTION`'s entry, the sentences that are not it) of an
    instant that saves what you have, or (None, all of it)."""
    parts = re.split(r"(?<=\.) ", text)
    mine = [p for p in parts if SAFE.search(p.split(" of an opponent")[0])]
    said = " ".join(mine)
    if re.search(r"\+ \{|power \d or greater|\bif (?!it|the gift)|additional cost",
                 text):
        return None, parts
    if not mine or "opponent controls" in said or "equipped" in said:
        return None, parts
    ways = SAFE.findall(said)
    out = any("phase" in w for w in ways)
    blank = out or any(w in ("hexproof", "shroud", "protection from")
                       for w in ways)
    tough = any(w == "indestructible" or "dies" in w for w in ways)
    team = re.search(r"(?:all |other )?(permanents|creatures)(?: you control)?"
                     r"\b[^.]*?(?:gain|phase|have)", said)
    if team:
        rule = {"spot": "blank" if blank else "indestructible"}
        if team[1] == "permanents":
            rule["ae"] = rule["spot"]
        else:
            rule["creature"] = True
        if out or tough:
            rule["wipe"] = "blank" if out else "indestructible"
    elif re.search(r"\btarget|\b(?:it|that creature) gains|choose a creature", said):
        rule = {"spot": "blank" if blank else "indestructible"}
        if "permanent" not in said:
            rule["creature"] = True
    else:
        return None, parts                         # you alone, or a rival's
    m = re.search(r"you lose (\d+) life", text)
    if m:
        rule["life"] = float(m[1])
    if re.search(r"exile ~", text):
        rule["exile"] = True
    return rule, [p for p in parts if p not in mine and not re.match(
        r"^(?:until end of turn|exile ~|choose target creature|you lose \d+ "
        r"life|untap (?:it|that creature|them)|it gains)", p)]


def spell_text(lines, name, mine, on, fields) -> tuple:
    """(what is played, what is not) of an instant's or sorcery's text, hung
    on `on["spell"]`."""
    done, left, answers = [], [], False
    lines = [l for l in lines if not keyword_line(l, mine)]
    lines = [p for l in lines for p in (
        re.split(r"(?<=mana cost\.) ", l, maxsplit=1))]
    for l in lines:
        if FORECAST.match(l) and read_line(l, name, on, fields, mine):
            done.append(l)
        elif special(l, name, on, fields, mine):
            done.append(l)
    lines = [l for l in lines if not FORECAST.match(l) and l not in done]
    lines, extra = extra_costs(lines)
    whole = " ".join(lines)
    if UNPAID.search(whole.split("\u2022")[0]):     # each mode asks its own
        return done, left + [whole]
    m = BESIDES.search(whole) or MAYPAY.search(whole) or NOWPAY.search(whole) \
        or THENPAY.search(whole)
    if m:                             # 601.2f: paid as it resolves, here
        verb = re.match(r"(sacrifice|discard) an? ", m[1])
        ways = [w if verb is None or re.match(r"sacr|disc|pay|exil|retu|remo|tap",
                                              w) else verb[0] + re.sub(
            r"^an? ", "", w) for w in re.split(r",? or ", m[1])]
        prices = [p for p in map(priced, ways) if p is not None]
        if not prices:
            return done, left + [whole]

        def price(g, src):
            return any(p(g, src) for p in prices)
        got = spell_text([(whole[:m.start()] + whole[m.end():]).strip()],
                         name, mine, on, fields)
        fs = on.pop("spell", [])
        if fs:
            on["spell"] = [lambda g, c: [f(g, c) for f in fs
                                         if g.result is None]
                           if price(g, None) else None]
        return done + got[0], left + got[1]
    if "Instant" in fields.get("types", ()) and "\u2022" not in whole \
            and "extra" in fields:
        m = COUNTERS.match(whole)
        rule, rest = (None, None) if m else shield(whole)
        if m:
            fields["extra"]["counter"] = COUNTER_KIND[m[1]]
            rest = [r for r in re.split(r"(?<=\.) ", whole)[1:]
                    if not THEIRS.match(r)]
        elif re.search(r"copy target instant or sorcery spell", whole):
            on.setdefault("reply", []).append(P.reply(
                fields["cost"], 1 + (" twice" in whole)))
            rest = []
        if m or rule or "reply" in on:
            if rule:
                fields["extra"]["shield"] = rule
            done.append("a response: " + whole)
            answers = True
            rest = [r for r in rest if not IDLE.match(r)]
            if not rest:
                return done, left
            lines = [whole := " ".join(rest)]
    got = modal(whole, name, "cast", extra)
    if got is not None:
        act, n, of = got
        hang(on, "cast", "", act, whole)
        return (done + [f"mode {i + 1}: {whole}" for i in range(n)],
                ["a mode of: " + whole] * (of - n))
    # "If this spell was kicked, ...": that sentence alone asks, and one whose
    # question is not read is not played.
    if "\u2022" in whole or SPREE.match(whole):
        if any(sweeps(p) for p in whole.split("\u2022")[1:]):
            fields["tags"] = fields["tags"] | {"wipe"}
            return done + [f"wipe: {whole}"], left + [f"the other modes: {whole}"]
        return done, left + [whole]
    # "Draw a card if ...": the question first, as the other way round.
    parts = [re.sub(r"^(?!if )([^.]*?)(?<!as)(?<!even)(?<!only) if (?!able)"
                    r"([^.]*)\.$", r"if \2, \1.", p)
             for p in re.split(r"(?<=\.) ", whole)]
    asks = [p for p in parts if ASKS.match(p)]
    whole = " ".join(p for p in parts if p not in asks)
    unless = []                      # an "instead" that is true: not the rest
    for p in asks:
        m = re.match(r"^if ([^,]*), (?:instead )?", p)
        test = condition(m[1], mine, on) if m else None
        acts = [a for a in (effect_fn(e, p, name) for e in effects(
            p[m.end():], when="cast")) if a is not None] if test else []
        if not acts:
            left.append(p)
        elif "instead" in p:
            unless.append(test)
        for act in acts:
            hang(on, "cast", "", lambda g, s, k, act=act, test=test:
                 act(g, s, k) if test(g, s) else None, p)
    got = [(e, effect_fn(e, whole, name))
           for e in effects(whole, when="cast")]
    for e, act in got:
        if act is None and e[:2] == ("answer", "all") and "C" in e[3]:
            # The engine's own sweeper, its gate with it (`wipe` cards).
            if not sweeps(whole):
                left.append(f"a wipe that spares some: {whole}")
                continue
            fields["tags"] = fields["tags"] | {"wipe"}
            done.append(f"wipe: {whole}")
            continue
        if e[0] == "gives" and len(got) == 1 and not answers:
            act = None                       # what it is cast for is not read
        if act is not None:
            if "overload" in extra:
                act = overloaded(e, whole, name, act, extra["overload"],
                                 fields["cost"])
            if unless:
                act = (lambda g, s, k, act=act: None if any(
                    t(g, s) for t in unless) else act(g, s, k))
            hang(on, "cast", "", act, whole)
        (left if act is None else done).append(f"{e[0]}: {whole}")
    if not got:
        left.append(whole)
    return done, left


LAND_SAYS = re.compile(r"\{t\}: add (?:\{([wubrgc])\}|one mana of any)", re.I)


TURNABLE = re.compile(r"\bdaybound|more than meets the eye|\btransform|\bdisturb |\bcraft with |\bconvert (?:~|it|"
                      r"this)|\bconverted", re.I)


def only(row, k) -> dict:
    """The row of face `k` of a card of two: its own text and keywords, the
    front's mana value (202.3b)."""
    names, kinds = row["name"].split(" // "), row["type"].split(" // ")
    text = row["text"].split(" // ")[k]
    said = re.sub(r"\([^()]*\)", "", text).lower()
    r = {key: v for key, v in row.items() if key not in (
        "power", "toughness", "back")}
    r.update(name=names[k], type=kinds[k], text=text,
             cost=row["cost"].split(" // ")[0],
             kw=[w for w in row["kw"] if w.lower() in said])
    size = row.get("back") if k else (row.get("power"), row.get("toughness"))
    if size and size[0] is not None:
        r["power"], r["toughness"] = size
    return r


def other_face(row):
    """The face a card turns into, read as a card of its own (712), or None:
    it doesn't, or into one this screen does not play."""
    kinds, texts = row["type"].split(" // "), row["text"].split(" // ")
    if not len(row["name"].split(" // ")) == len(kinds) == len(texts) == 2 \
            or not TURNABLE.search(texts[0]) \
            or re.search("Planeswalker|Battle|Instant|Sorcery", kinds[1]) \
            or "Creature" in kinds[1] and "back" not in row:
        return None
    back = read_row(only(row, 1), row["name"].split(" // ")[1])
    for ev in ("spell", "hand", "yard", "reply", "mine", "gainmod", "lands"):
        back.on.pop(ev, None)
    back.fields["priority"] = 0.0
    if "Land" in kinds[1]:
        m = LAND_SAYS.search(texts[1])
        if not m:
            return None
        back.fields.update(types=frozenset({"Land"}), is_land=True, cost={},
                           produces=frozenset(m[1].upper() if m[1]
                                              else "WUBRG"))
        back.unread.clear()
    return back


def other_half(row, name, on, fields) -> tuple:
    """(what is played, what is not) of the back of a card with two: a land
    face, an adventure, an omen, a prepared creature's spell, a split card's
    other side. A face it turns into is left out: nothing here turns it."""
    names, kinds = row["name"].split(" // "), row["type"].split(" // ")
    texts, costs = row["text"].split(" // "), row["cost"].split(" // ")
    kw = {k.lower() for k in row["kw"]}
    if not len(names) == len(kinds) == len(texts) == 2:
        return [], []
    back, kind, text = names[1], kinds[1], texts[1]
    if "Land" in kind:
        m = LAND_SAYS.search(text)
        if "transform" in kw or "transform" in texts[0].lower() or not m:
            return [], []
        fields["land_face"] = (frozenset(m[1].upper() if m[1] else "WUBRG"),
                               "enters tapped" in text)
        return ["the land on its back"], []
    if not {"Instant", "Sorcery"} & set(re.split(r"\W+", kind)) \
            or len(costs) < 2 or not costs[1]:
        return [], []
    cost = cost_of(costs[1])[0]
    how = ("adventure" if "Adventure" in kind else "omen" if "Omen" in kind
           else "prepared" if "prepared" in kw
           else "aftermath" if "aftermath" in kw else "split")
    mine, hung, part = {}, {}, dict(tags=frozenset(), cost=cost)
    face = dict(oracle_text=re.sub(r"(?m)^(Aftermath|Fuse)\b.*\n?", "", text),
                type_line=kind, keywords=())
    done, left = spell_text(PD.lines_of(face, back), back, mine, hung, part)
    fs = hung.get("spell", [])
    if not fs or part["tags"]:                    # a sweeper: not gated here
        return [], done + left

    def act(g, src, k):
        for f in fs:
            if g.result is None:
                f(g, P.Cur.card)
    if how == "prepared":
        for ev in ("main", "main2"):
            on.setdefault(ev, []).append(P.prepared(cost, act))
    else:
        on.setdefault("yard" if how == "aftermath" else "hand", []).append(
            P.half(how, cost, act, back))
    return done, left


def lent(text) -> tuple:
    """The keywords of a grant that `edhmc.keywords` can lend."""
    return tuple(k for k in KW.LENT if re.search(rf"\b{k}\b", text or ""))


def wearer(on, p, t, cost, kws=(), haste=False, turns=False, free=False,
           given=None):
    """Equipment: on your best creature, moved only when its host is gone.
    `turns`: RECONFIGURE, no creature itself while it is attached. `free`:
    "when this Equipment enters, attach it", the first time only. `given`:
    test(g, src), "as long as ...", of what it gives and not of its place."""
    def host(g):
        h = P.S(g)["host"]
        return h if h is not None and any(q is h for q in g.board) else None

    def equip(g, src):
        if turns and not src.card.is_creature and host(g) is None:
            g.board.recard(src, src.card.front)       # a creature again
        pool = [q for q in P.creatures(g) if q is not src]
        if host(g) is None and pool:
            if not cost or free and P.once_ever(g, ("free", id(src))) \
                    or P.spare(g) >= cost and g.pay({"gen": cost}):
                h = P.S(g)["host"] = P.best(g, [
                    q for q in pool if haste or not q.sick] or pool)
                KW.wears(g, src, h)
                if turns:                             # 702.151b
                    c = src.card
                    g.board.recard(src, EN.turned(EN._replace(
                        c, types=c.types - {"Creature"}, front=None), c))
                if haste and h is not None:
                    h.sick = False
                P.fire()
    on.setdefault("main" if cost else "enter", []).append(equip)
    if free and cost:
        on.setdefault("enter", []).append(equip)
    on.setdefault("pump", []).append(
        lambda g, src, perm: (p, t) if perm is host(g)
        and (given is None or given(g, src)) else (0, 0))
    if kws:
        on.setdefault("grant", []).append(
            lambda g, src, perm, k: k in kws and perm is host(g)
            and (given is None or given(g, src)))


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
    return any(line.startswith((k + "\u2014", k + " \u2014")) for k in mine)


# What a permanent says of the whole table, played by the engine's own rule for
# the card of a list that says it.
MORE_COUNTERS = re.compile(
    r"^if one or more \+1/\+1 counters would be put on (?:a|another) (?:creature|"
    r"permanent|artifact or creature|creature or \w+) you control, (?:(that "
    r"many plus one)|twice that many) (?:of each of those kinds of counters |"
    r"\+1/\+1 counters )(?:are|is) put on (?:it|that \w+) instead\.$|^if an effect "
    r"would put one or more counters on a permanent you control, it puts twice "
    r"that many of those counters on that permanent instead\.$")
SURE = re.compile(r"^(creature |red |green |noncreature |instant and sorcery )?"
                  r"spells you control can't be countered(?: by [^.]*)?\.$")
QUIET = re.compile(r"^(?:during your turn, your opponents can't cast spells|your "
                   r"opponents can't cast spells during your turn)")
ALL_TAP = re.compile(r"^(?:each creature you control has|creatures you control "
                     r"have) \"\{t\}: add one mana of any colou?r\.\"$")
LANDS_ALL = re.compile(r"^lands you control (?:have \"\{t\}: add one mana of any "
                       r"colou?r\.\"|are every basic land type in addition to their "
                       r"other types\.)$")
TAX = re.compile(r"^creatures can't attack you(?: or planeswalkers you control)? "
                 r"unless their controller pays \{(\d)\} for each (?:creature they "
                 r"control that's attacking you|of those creatures)")
SLOWED = re.compile(r"^(artifacts and )?creatures (?:and nonbasic lands )?your "
                    r"opponents control enter tapped\.$")
YARD_LANDS = re.compile(r"^(?:you may play lands from your graveyard|during each "
                        r"of your turns, you may play a land from your "
                        r"graveyard)\.$")
GROWTH = re.compile(r"^whenever enchanted (?:land|forest) is tapped for mana, its "
                    r"controller adds (?:an additional )?(?:((?:\{[wubrg]\})+)|"
                    r"(?:an additional )?(one|two) mana of (?:any|the chosen) )")


def standing(line, name, on, fields) -> bool:
    """A static ability the shared engine already has a rule for."""
    m = MORE_COUNTERS.match(line)
    if m:
        on.setdefault("plus", []).append(
            MA.counters_more(1, 1) if m[1] else MA.counters_more(2, 0))
        return True
    m = SURE.match(line)
    if m or QUIET.match(line):
        word = (m and m[1] or "").strip()

        def sure(g, c):
            return not word or (word == "creature") == c.is_creature \
                if word in ("", "creature", "noncreature") else \
                bool(c.types & {"Instant", "Sorcery"}) if " " in word else \
                COLOUR[word] in EN.colours_of(c)
        on.setdefault("sure", []).append(sure)
        return True
    if ALL_TAP.match(line) or LANDS_ALL.match(line):
        on["taps"] = ["Enduring Vitality" if ALL_TAP.match(line)
                      else EN.DRYAD]
        return True
    m = TAX.match(line)
    if m:
        EV.ATTACK_TAX.setdefault(name, int(m[1]))
        return True
    m = SLOWED.match(line)
    if m:
        PX.YOUR_TAPPERS.setdefault(name, "CA" if m[1] else "C")
        return True
    m = re.match(r"^exile (?:~|this card) from your hand: (add [^.]*\.)$", line)
    if m and MA.added(m[1]):
        on.setdefault("hand", []).append(MA.ritual(
            {}, *MA.added(m[1]), name, P.fire, cast=False))
        return True
    if YARD_LANDS.match(line):
        on.setdefault("pre", []).append(
            lambda g, s: P.fire(MA.from_yard(g)))
        return True
    m = GROWTH.match(line)
    if m and "mana_ability" not in fields:
        letters = {c.upper() for c in re.findall(r"\{(\w)\}", m[1] or "")}
        fields["mana_ability"] = (WORDS_OF.get(m[2], 1) if m[2] else
                                  m[1].count("{"),
                                  frozenset(letters) or MA.FULL)
        return True
    return False


WORDS_OF = {"one": 1, "two": 2}


LAST_IF = re.compile(r"^((?:when|whenever|at the beginning)\b[^,.\"]*, )(?!if )"
                     r"([^.\"\u2022]*?)(?<!as)(?<!even)(?<!only) if (?!you do\b|"
                     r"able|they do\b)([^,.\"]*)\.$")


def asked_first(line) -> str:
    """"At ..., draw a card if you've gained 3 or more life" with its question
    where the readers look for one: "at ..., if you've gained ..., draw"."""
    line = re.sub(r" if this is the first time this ability has resolved this "
                  r"turn\.", ". this ability triggers only once each turn.", line)
    m = LAST_IF.match(line)
    return f"{m[1]}if {m[3]}, {m[2]}." if m else line


def read_line(line, name, on, fields, specs, given=None) -> bool:
    """Hang what this line does. True if something of it is played. `given`:
    test(g, src) an ability word stands for."""
    line = asked_first(line)
    if keyword_line(line, specs):
        return True
    about = SC.kin_of(line) if KIN[0] is None else None
    if about is not None and (about[0] == "*" or (
            about[0].title() not in TYPES)):
        KIN[0] = about[0]
        try:
            return read_line(about[1], name, on, fields, specs, given)
        finally:
            KIN[0] = None
    if special(line, name, on, fields, specs, given):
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
    if standing(line, name, on, fields):
        return True
    old = False
    m = ONLY_IF.match(line)
    if m:
        test = condition(m[2], specs, on)
        if test is None:
            return False
        before = {ev: len(fs) for ev, fs in on.items()}
        if not read_line(m[1], name, on, fields, specs, given):
            return False
        if "mana_ability" in fields and "add" in m[1]:   # Mox Opal: a source
            del fields["mana_ability"]                   # is there or it isn't
            return False
        for ev, fs in on.items():                      # asked before it pays
            for i in range(before.get(ev, 0), len(fs)):
                fs[i] = lambda g, *a, f=fs[i]: f(g, *a) \
                    if not a or test(g, a[0]) else None
        return True
    m = TAIL.match(line)
    if m and condition(m[2], None, None) is not None:
        return read_line(f"as long as {m[2]}, {m[1]}.", name, on, fields,
                         specs, given)
    m = HEAD.match(line)
    if m:
        return read_line(m[1] + m[2] + ".", name, on, fields, specs, given) \
            and read_line(m[1] + m[3], name, on, fields, specs, given)
    if re.match(r"^(?:this creature|~) enters prepared\.?$", line):
        on.setdefault("enter", []).append(P.prepare)
        return True
    if re.match(r"^at the beginning of each upkeep, if (?:no spells were cast|"
                r"a player cast two or more spells) last turn, transform "
                r"(?:~|this creature)\.$", line):
        line = "nightbound" if "two or more" in line else "daybound"
        old = True
    if line in ("daybound", "nightbound"):
        # (Heard on either face: the back's own line is what turns it again.)
        front = line == "daybound"
        if not front or BACK[0] is not None:
            TURNED[0] = TURNED[0] or front
            if front:
                on.setdefault("enter", []).append(
                    P.old_wolf if old else P.day_and_night)
            on.setdefault("upkeep", []).append(P.day_and_night)
            on.setdefault("cast", []).append(
                lambda g, s, c: P.spell_said(g, "you"))
            on.setdefault("pod", []).append(
                lambda g, s, ev, o, what: P.spell_said(g, id(o))
                if ev == "cast" and o is not None else None)
        return not front or BACK[0] is not None
    if line == "increment" or NEEDS.match(line):
        size = line == "increment"

        def more(g, s, c):
            if c.free_mv > g.power_of(s) or size \
                    and c.free_mv > g.toughness_of(s):
                KW.counters(g, s, 1)
                P.fire()
        on.setdefault("cast", []).append(more)
        return True
    m = re.match(r"^more than meets the eye ((?:\{[^}]+\})+)$", line)
    if m and BACK[0] is not None:
        TURNED[0] = True
        on.setdefault("hand", []).append(P.converted(KC.cost(m[1])))
        return True
    m = re.match(r"^disturb ((?:\{[^}]+\})+)$", line)
    if m and BACK[0] is not None:
        TURNED[0] = True
        on.setdefault("yard", []).append(P.disturb(KC.cost(m[1])))
        return True
    m = re.match(r"^craft with (?:an? |one or more )?([\w ]+?) "
                 r"((?:\{[^}]+\})+)$", line)
    if m and BACK[0] is not None:
        ok = SC.cards_of(m[1])
        if ok is None:
            return False
        TURNED[0] = True
        on.setdefault("main2", []).append(P.craft(KC.cost(m[2]), ok))
        return True
    m = SPENT.match(line)
    if m:
        if "\u2022" in line:
            got = modal(line[m.end():], name, "ydies")
            acts = [got[0]] if got is not None else []
        else:
            acts = [a for a in (effect_fn(e, line, name) for e in effects(
                line[m.end():], when="ydies")) if a is not None]
        spent = m["spent"]
        kind = "sacked" if spent else "out" if m["yard"] else "made"

        def heard(g, s, what, given=given):
            if given is not None and not given(g, s) or spent and spent not in ("artifact", "token", "permanent") \
                    and spent not in what or kind == "made" and m["body"] \
                    and not what or kind == "out" and m["dead"] \
                    and not any(c.is_creature for c in what) \
                    or "each turn" in line and not P.once(g, (id(s), line)):
                return
            for act in acts:
                if g.result is None:
                    act(g, s, 1)
        if acts:
            on.setdefault(kind, []).append(heard)
        return bool(acts)
    m = WHEN_MANY.match(line)
    if m:                                   # a state trigger (603.8)
        acts = [f for f in (effect_fn(e, m[3], name) for e in
                            state_acts(m[3])) if f is not None]
        for ev in ("main", "main2", "end") if acts else ():
            on.setdefault(ev, []).append(
                lambda g, s, n=_many(m[1]), kind=m[2]: [
                    f(g, s, 1) for f in acts if g.result is None]
                if P.marked(g, s, kind) >= n else None)
        return bool(acts)
    m = WHILE.match(line)
    if m and given is None:
        test = condition(m[1], specs, on)
        return test is not None and read_line(m[2], name, on, fields, specs,
                                              test)
    m = LEAVES.match(line)
    if m:
        acts = [a for a in (effect_fn(e, line, name) for e in effects(
            line[m.end():], when="dies")) if a is not None]
        asks = re.match(r"^if ([^,]*), ", line[m.end():])
        test = condition(asks[1], specs, on) if asks else True
        kind = m[2]
        if test is None or kind and "other" in m[1] and not acts:
            return False

        def went(g, s, q, _died):
            c = q.card
            if (kind == "token" and not q.is_token
                    or kind == "creature" and not c.is_creature
                    or kind in ("artifact", "enchantment")
                    and kind.title() not in c.types
                    or "nontoken" in m[1] and q.is_token
                    or "other" in m[1] and q is s
                    or test is not True and not test(g, s)
                    or PD.ONCE.search(line) and not P.once(g, (id(s), line))):
                return
            for act in acts:
                if g.result is None:
                    act(g, s, 1)
        if acts and kind:
            on.setdefault("left", []).append(went)
        elif acts:
            on.setdefault("gone", []).append(lambda g, q, _died: [
                act(g, q, 1) for act in acts
                if test is True or test(g, q)])
        return bool(acts)
    m = CHANNEL.match(line)
    if m:
        acts = [a for a in (effect_fn(e, m[2], name) for e in effects(
            m[2], when="act")) if a is not None]
        for act in acts:
            on.setdefault("hand", []).append(P.channel(KC.cost(m[1]), act))
        return bool(acts)
    m = FORECAST.match(line)
    if m:
        acts = [a for a in (effect_fn(e, m[2], name) for e in effects(
            m[2], when="act")) if a is not None]
        for act in acts:
            on.setdefault("hand", []).append(P.forecast(KC.cost(m[1]), act))
        return bool(acts)
    m = PAIRED.match(line)
    if m:
        p, t, kws = int(m[1] or 0), int(m[2] or 0), lent(m[3])
        if not (p or t or kws):
            return False

        def two(g, src, perm):
            q = P.pair(g, src)
            return q is not None and (perm is src or perm is q)
        on.setdefault("pump", []).append(
            lambda g, src, perm: (p, t) if two(g, src, perm) else (0, 0))
        if kws:
            on.setdefault("grant", []).append(
                lambda g, src, perm, k: k in kws and two(g, src, perm))
        return True
    m = MINE.match(line)
    if m:
        n = number(m[1])
        on.setdefault("upkeep", []).append(lambda g, s: (
            P.draw(g, n, may=False), PDK.they_draw(g, n)))
        return True
    if line.startswith("when"):              # what must be paid, is
        line = re.sub(r", sacrifice (a|another) creature\. (?!if|when)",
                      r", you may sacrifice \1 creature. if you do, ", line)
    m = MAYPAY.search(line)
    if m and line.startswith(("when", "at the beginning")):
        paid = re.sub(r"^pay (?=\{)", "", m[1])
        price = priced(paid)
        if price is None:
            return False
        mana = sum(KC.cost(paid.replace("{e}", "")).values())

        def may(g, s, given=given):
            return (given is None or given(g, s)) \
                and P.idle_mana(g, mana) and price(g, s)
        return read_line(line[:m.start()] + line[m.end():], name, on, fields,
                         specs, may)
    if re.match(r"^(?:~|this \w+) enters tapped\.?$", line):
        on.setdefault("enter", []).append(
            lambda g, s: setattr(s, "tapped", True))
        return True
    if re.match(r"^(?:~|this creature) can't be blocked\.?$", line):
        specs["unblockable"] = 1
        return True
    if UNESCAPED.match(line):
        on.setdefault("enter", []).append(
            lambda g, s: None if escaped(g, s) else P.away(g, s))
        return True
    m = WORN.match(line)
    if m and (m[1] or lent(m[3]) or "haste" in (m[3] or "")):
        PART[0] |= '"' in line                    # what it says in quotes
        # (Every such line asks the one price: the first of them pays it.)
        fields["_worn"] = True
        wearer(on, int(m[1] or 0), int(m[2] or 0), fields.get("_equip", 0),
               lent(m[3]), "haste" in (m[3] or ""), fields.get("_turns", False),
               fields.get("_free", False), given)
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
        cap = re.search(r"mana value (?:less than|x or less|\d+ or less)", line)
        cap = 99 if cap is None else sum(fields.get("cost", {}).values())
        on.setdefault("enter", []).append(
            lambda g, s: P.clone(g, s, cap))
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
        # "Creatures with flying have ...": what is after the verb is lent
        got, kws = filter_fn(filt), lent(re.split(
            r"\b(?:have|has|gains?)\b", line.split('"')[0], maxsplit=1)[-1])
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
    m = re.match(rf"^{ON_IT} enters with (a|an|one|two|three|four|five|six) "
                 rf"({SC.MARK}) counters? on it\.?$", line)
    if m:
        on.setdefault("enter", []).append(
            lambda g, s, n=_many(m[1]), kind=m[2]: P.mark(g, s, kind, n))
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
    got = PRICED.match(line) or re.match(
        r"^([^:.\"]*sacrifice (?:~|this \w+)): (add .*)$", line)
    if got and MA.added(got[2]) and "level" not in got[2]:
        price, mana = priced(got[1]), MA.added(got[2])
        if price is None:
            return False
        on.setdefault("pre", []).append(MA.burst(
            price, *mana, name, P.fire,
            1 if re.search(r"\{t\}|sacrifice (?:~|this )", got[1]) else 6))
        return True
    if got and "add " not in line and "level" not in got[2]:
        price = priced(got[1])
        if price is None:
            return False
        es = effects(got[2], when="act")
        if "\u2022" in got[2]:
            way = modal(got[2], name, "act")
            if way is None:
                return False
            PART[0] |= way[1] < way[2]
            on.setdefault("main2", []).append(bought(price, [way[0]], given,
                                                     limit))
            return True
        if "sacrifice" in got[1] and all(e[1] in ("scry", "surveil", "mill")
                                         for e in es):
            return False                       # not worth a body each turn
        if re.search(r"opponent gains control of (?:~|it|this)", got[2]):
            es.append(("away", 1, False))
        acts = [a for a in (effect_fn(e, got[2], name) for e in es)
                if a is not None]
        if acts:
            ev = "combat" if all(e[0] == "boost" for e in es) else "main2"
            if re.search(r"sacrifice (?:~|this )", got[1]) and all(
                    e[0] in ("boost", "pump", "pump1")
                    or e[:2] == ("act", "ring") for e in es):
                return False                     # not worth it unasked
            on.setdefault(ev, []).append(bought(
                price, acts, given, limit,
                all(e[0] == "answer" for e in es)))
        return bool(acts)
    m = ROCK.match(line)
    if m:
        if re.search(r"only if|among|unless", line):
            return False                      # Mox Opal: not always there
        PART[0] |= bool(re.search(r"spend this mana only|can't be spent", line))
        if re.search(r"deals 1 damage to you", line):          # a Talisman
            EN.PAIN_ON_COLOURED_TAP.setdefault(name, (1, frozenset(
                c.upper() for c in re.findall(r"\{([wubrg])\}", m[1]))))
        letters = {c.upper() for c in re.findall(r"\{([wubrgc])\}", m[1])}
        either = " or " in m[1]
        n = 1 if either or not letters else len(re.findall(r"\{", m[1]))
        n = 2 if m[1].startswith("two mana") else n
        rest = line[m.end():].strip(" .")
        PART[0] |= bool(rest) and not re.match(
            r"(?:~|this \w+) deals 1 damage to you$|spend this|in your "
            r"commander's color|that a land|and you gain|you gain", rest)
        fields["mana_ability"] = (n, frozenset(letters or "WUBRG"))
        return True
    m = re.match(r"^when(?:ever)? (?:~|this creature) (exploits a creature|"
                 r"becomes monstrous|is turned face up|mutates), ", line)
    if m:
        ev = {"e": "exploit", "b": "monstrous", "i": "face up",
              "m": "mutated"}[m[1][0]]
        acts = [effect_fn(e, line, name) for e in effects(
            line[m.end():], when="etb")]
        for act in acts:
            if act is not None:
                on.setdefault(ev, []).append(
                    lambda g, s, act=act: act(g, s, 1))
        return any(acts)
    # A later sentence that asks its own "if" is not played (a floor).
    parts = re.split(r"(?<=\.) ", line)
    if len(parts) > 1 and '"' not in line:
        line = " ".join(parts[:1] + [p for p in parts[1:]
                                     if not ASKS.match(p)
                                     and not p.startswith("when you do, if ")])
    done, test = False, given
    m = WHETHER.match(line)
    if m:
        test = condition(m[1], specs, on)
        if test is None:
            return False

    def when_true(act):
        return act if act is None or test is None else (
            lambda g, s, k: act(g, s, k) if test(g, s) else None)
    own = named_trigger(line)
    if "\u2022" in line:
        if re.match(r"^as (?:~|this \w+) enters, choose", line):
            return False
        for when, filt, rest in own or [
                (w, "", line) for w, c in whens(line) if not c]:
            got = modal(rest, name, when)
            if got is not None and when != "walker":
                act = when_true(got[0])
                if when in ("turn", "act"):
                    ev = "main2" if when == "act" else turn_event(line)
                    if ev is not None:
                        on.setdefault(ev, []).append(
                            lambda g, s, act=act: act(g, s, 1))
                        done = True
                else:
                    done |= hang(on, when, filt, act, line)
        if done:
            return True
        if own or not PRICED.match(line):
            return False
    for when, filt, rest in own or ():
        for e in effects(rest, when=when):
            act = when_true(effect_fn(e, line, name))
            if act is not None:
                done |= hang(on, when, filt, act, line)
    if own:
        return done
    for when, cost in whens(re.sub(r'"[^"]*"', "", line)):
        tapped = "{t}" in line.split(":")[0]
        got = [(e[0], f) for e in effects(line, when=when, tapped=tapped)
               for f in [when_true(effect_fn(e, line, name))]
               if f is not None and when != "walker"]
        if when in ("turn", "act", "sac") and len(got) > 1:   # one activation
            def every(g, s, k, fs=tuple(f for _e, f in got)):
                for f in fs:
                    if g.result is None:
                        f(g, s, k)
            got = [("boost" if all(e == "boost" for e, _f in got) else "all",
                    every)]
        for what, act in got:
            if when in ("turn", "act", "sac"):
                ev = turn_event(line) if when == "turn" else \
                    "combat" if what == "boost" else "main2"
                if ev is None:
                    continue
                if EVERYONES.match(line):          # the pod's turns' too

                    def act(g, s, k, act=act):
                        for _ in range(1 + len(OPP.living(g))):
                            if g.result is None:
                                act(g, s, k)
                f = activated(act, cost, tapped, limit)
                if when == "sac":
                    if "mana_ability" in fields or what == "act" \
                            and "ring tempts" in line:     # kept
                        continue

                    def f(g, src, f=f):
                        fired = P.Cur.fires
                        f(g, src)
                        if P.Cur.fires > fired and any(
                                p is src for p in g.board):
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


GIFTED = "target opponent alone draws a card"


def promised(lines, on) -> list:
    """A GIFT is always promised (702.174): "if the gift was promised" is true,
    an "instead" takes its sentence's place, and an opponent gets it: a card is
    drawn; a Food, a Fish or a Treasure of theirs is left out."""
    if not any(GIFT.match(l.rstrip(".")) for l in lines):
        return lines
    card = any("gift a card" in l for l in lines)
    out = []
    for l in lines:
        if GIFT.match(l.rstrip(".")):
            continue
        l = re.sub(r"[^.]*if the gift wasn't promised[^.]*\.?", "", l)
        l = re.sub(r"[^.]*\. (?=if the gift was promised, instead )", "", l)
        l = re.sub(r"if the gift was promised, (?:instead )?", "", l)
        if l.strip():
            out.append(l.strip())
    if card and out:
        out[-1] += " you and target opponent each draw a card."
        out[-1] = out[-1].replace("you and target opponent each draw a card",
                                  GIFTED)
    return out


def read(name) -> Proto:
    _learned()
    return read_row(DB.find(name), name)


RITUAL = re.compile(r"^add [^.]*\.$")


def ritual(lines, fields):
    """(mana, its additional cost's payment or None, the lines left, what was
    read) of an instant or sorcery that adds mana, or None. It is cast only
    when it casts something more, so never by the engine's casting order."""
    said = [p for l in lines for p in re.split(r"(?<=\.) ", l)]
    mine = next((p for p in said if RITUAL.match(p) and MA.added(p)), None)
    if mine is None or fields["x_pips"]:
        return None
    also = next((m for m in (re.match(
        r"^as an additional cost to cast this spell, ([^.]*)\.", p)
        for p in said) if m), None)
    pay = priced(also[1]) if also else None
    if also and pay is None:
        return None
    rest = [p for p in said if p != mine and (also is None or p != also[0])]
    return MA.added(mine), pay, rest, mine


def by_short_name(lines, name) -> list:
    """"When Loran enters" on Loran of the Third Path: a legend's text calls it
    by the first words of its name."""
    words = name.split(" // ")[0].split(",")[0].lower().split()
    for k in range(len(words) - 1, 0, -1):
        short = re.escape(" ".join(words[:k]))
        if any(re.search(rf"\b(?:when|whenever|as) {short} (?:enters|attacks|"
                         rf"dies|deals|or|becomes|leaves|is)\b|(?:^|\. |, ){short} "
                         rf"(?:gets|has|can't|deals|enters|costs)\b", l)
               for l in lines):
            return [re.sub(rf"\b{short}\b", "~", l) for l in lines]
    return lines


def read_row(row, name) -> Proto:
    back = other_face(row)
    front = row["type"].split(" // ")[0]
    types = frozenset(t for t in TYPES if t in front.split("\u2014")[0])
    cost, x = cost_of(row["cost"])

    def size(s):
        return int(s) if str(s).lstrip("-").isdigit() else 0
    kw = set(only(row, 0)["kw"] if back is not None else row["kw"])
    fields = dict(types=types, cost=cost, x_pips=x,
                  power=size(row.get("power", 0)),
                  toughness=size(row.get("toughness", 0)),
                  flying="Flying" in kw, haste="Haste" in kw,
                  lifelink="Lifelink" in kw,
                  indestructible="Indestructible" in kw,
                  tags=frozenset({"legendary"} if "Legendary" in front else ()),
                  extra={})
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
    m = re.search(r"^Equip ?((?:\{[^}]+\})+)", text, re.M)
    fields["_equip"] = sum(KC.cost(m[1]).values()) if m else 99 \
        if re.search(r"^Equip", text, re.M) else 0
    if re.search(r"When this Equipment enters, (?:you may )?attach ", text):
        fields["_free"] = True
    m = re.search(r"^Reconfigure ((?:\{[^}]+\})+)", text, re.M)
    if m:
        fields.update(_equip=sum(KC.cost(m[1]).values()), _turns=True)
    on, done, left = {}, [], []
    COSTX[0] = bool(fields["x_pips"])
    KIN[0], ON[0], BACK[0], TURNED[0] = None, on, back, False
    lines = promised(PD.lines_of(face, name), on)
    if "Legendary" in front:
        lines = by_short_name(lines, name)
    if "Saga" in front:
        acts, last = {}, 0
        for line in lines:
            m = CHAPTER.match(line)
            if m is None:
                (done if keyword_line(line, mine) else left).append(line)
                continue
            PART[0] = False
            text, price = m[2], None
            pay = MAYPAY.search(text)
            if pay:
                price = priced(pay[1])
                text = text[:pay.start()] + text[pay.end():]
            if pay and price is None or re.match(r"when(?:ever)? ", text):
                left.append(line)
                continue
            m = [line, m[1], text]
            got = modal(m[2], name, "etb")
            PART[0] |= got is not None and got[1] < got[2]
            fs = [got[0]] if got is not None else [] if "\u2022" in m[2] \
                else [f for f in (effect_fn(e, m[2], name) for e in effects(
                    m[2], when="etb")) if f is not None]
            if re.search(r"target creature you control deals[^.]* equal to "
                         r"its power", text):
                fs = [strongest] * bool(fs) + fs
            if price is not None and fs:
                fs = [lambda g, s, k, fs=tuple(fs), price=price: [
                    f(g, s, k) for f in fs if g.result is None]
                    if price(g, s) else None]
            (done if fs else left).append(line)
            for k in m[1].split(", "):
                last = max(last, ROMAN.get(k, 9))
                acts.setdefault(ROMAN.get(k, 9), []).extend(fs)
            if fs and PART[0]:
                left.append("in part: " + line)
        if any(acts.values()):
            f = P.chapter(last, acts)
            on["enter"], on["pre"] = [f], [f]
            on["lore"] = [lambda g, s, n: [
                a(g, s, 1) for a in acts.get(n, ()) if g.result is None]]
    elif types & {"Instant", "Sorcery"}:
        got = ritual(lines, fields)
        PART[0] = False
        done, left = spell_text(got[2] if got else lines, name, mine, on,
                                fields) if not got or got[2] else ([], [])
        if got:
            on.setdefault("hand", []).append(MA.ritual(
                fields["cost"], *got[0], name, P.fire, on.pop("spell", ()),
                got[1]))
            fields["cost"] = {"gen": 99}
            done = done + [got[3]]
        if PART[0] and done:
            left = left + ["in part: " + done[-1]]
    elif "Planeswalker" in front or "Land" in front or "Battle" in front:
        left = lines
    else:
        given = banded = None
        for line in lines:
            m = LEVEL.match(line)
            if m and "Class" in front:                   # a Class, 716
                cost, n = PD.mana_of(m[1]), int(m[2])
                on.setdefault("main2", []).append(P.level_up(cost, n))
                given = P.at_level(n)
                done.append(line)
                continue
            if banded and not re.match(r"\d+\+ \|", line):
                left.append(line)                # what the last band gives
                continue
            banded = banded or re.match(r"\d+\+ \|", line)
            m = BAND.match(line)
            if m and "levels" in mine:                   # a leveler, 711
                given = P.risen(int(m[1]))
            if IDLE.match(line) and "\u2022" not in line or line.startswith(
                    "if ~ would be put into a graveyard from anywhere, exile"):
                continue
            PART[0], rock = False, fields.get("mana_ability")
            (done if read_line(line, name, on, fields, mine, given)
             and not PART[0] else left).append(line)
            if "levels" in mine and given and fields.get(
                    "mana_ability") != rock:             # not before its level
                n, letters = fields.pop("mana_ability")
                tap = P.tapped_for(lambda g, s, n=n, up=given:
                                   n if up(g, s) else 0, letters)
                on.setdefault("pre", []).append(P.level_first)
                for ev in ("enter", "upkeep", "pre", "main"):
                    on.setdefault(ev, []).append(tap)
    if " // " in row["name"]:
        got = other_half(row, name, on, fields)
        done, left = done + got[0], left + got[1]
    # Nothing it gives its wearer is a number or a keyword: it is still worn,
    # and paid for, before "equipped creature" is anybody (301.5).
    if "Equipment" in front and not fields.pop("_worn", False):
        wearer(on, 0, 0, fields["_equip"], free=fields.get("_free", False))
    fields.pop("_worn", None)
    fields.pop("_equip", None)
    fields.pop("_turns", None)
    fields.pop("_free", None)
    COSTX[0] = False
    sized = fields.pop("_sized", False)
    if not sized and not str(row.get("power", "0")).lstrip("-").isdigit():
        left.append("its power is " + str(row["power"]))
    if any("kick" in l for l in left):          # it is paid for nothing
        for mine_ in specs.values():
            for k in ("kicker", "multikicker", "kicked"):
                isinstance(mine_, dict) and mine_.pop(k, None)
    specs = {k: v for k, v in specs.items() if v}
    extra = fields.pop("extra")
    if fields.pop("_mother", False):
        extra["mother"] = True
    if not TURNED[0]:
        back = None
    if back is not None:
        done, left = done + back.read, left + back.unread
    return Proto(name, row, fields, on, done, left, specs, extra, back)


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
