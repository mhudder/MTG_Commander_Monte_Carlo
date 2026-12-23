"""What the pod's removal and counterspells GIVE THEIR VICTIM (§0z368): read
off the oracle text for `tools.pod_deck_census`, played by `edhmc.pod_gifts`.

  ("gift", "token", N, p, t, flying, kin)   Beast Within, Pongify, Swan Song
  ("gift", "treasure", N)                   An Offer You Can't Refuse
  ("gift", "land", N)                       Path to Exile, Assassin's Trophy
  ("gift", "life", N)                       Nature's Claim; POWER: Swords
  ("gift", "draw", N)                       Arcane Denial
and a land's channel ability, from hand:
  ("channel", what, mana, ...)              Boseiju, Otawara, Takenuma, Sokenzan

LEFT OUT: Saw in Half (two copies half the size), a Clue, a Powerstone, Wild
Magic Surge's permanent, Curse of the Swine (X targets are not read).
"""
import re

POWER = -7
N = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "up to two": 2}
NUM = r"(an?|one|up to two|two|three|\d)"
WHOSE = (r"(?:its|their|that (?:creature|permanent|land|spell|artifact)'s) "
         r"(?:controller|owner)|that player")
TOKEN = re.compile(rf"(?:{WHOSE}) creates {NUM} (?:tapped )?(\d)/(\d) "
                   rf"(?P<kin>[\w ]*?)creature tokens?(?P<fly> with flying)?")
TREASURE = re.compile(rf"(?:{WHOSE}) creates {NUM} treasure tokens?")
LAND = re.compile(rf"(?:{WHOSE}) (?:may )?search(?:es)? their library for an? "
                  rf"(?:basic )?land card")
LIFE = re.compile(rf"(?:{WHOSE}) gains (?:(\d+) life|life equal to its power)")
DRAW = re.compile(rf"(?:{WHOSE}) (?:may )?draws? {NUM} cards?")
CHANNEL = re.compile(r"^channel [\u2014-] (?P<cost>(?:\{[^}]+\})+), discard "
                     r"this card: (?P<rest>.*)")
COLOURS = {"white", "blue", "black", "red", "green", "colorless", "and",
           "artifact", "multicolored"}


def number(word) -> int:
    return int(word) if word.isdigit() else N[word]


def read(text) -> list:
    """The gifts of one card, whose text removes or counters something."""
    text = text.lower()
    out = []
    m = TOKEN.search(text)
    if m:
        kin = tuple(w for w in m["kin"].split() if w not in COLOURS)
        out.append(("gift", "token", number(m[1]), int(m[2]), int(m[3]),
                    bool(m["fly"]), kin))
    m = TREASURE.search(text)
    if m:
        out.append(("gift", "treasure", number(m[1])))
    if LAND.search(text):
        out.append(("gift", "land", 1))
    m = LIFE.search(text)
    if m:
        out.append(("gift", "life", int(m[1]) if m[1] else POWER))
    m = DRAW.search(text)
    if m:
        out.append(("gift", "draw", number(m[1])))
    return out


def channel(line):
    """(mana, what it does) of a channel line, or None."""
    m = CHANNEL.match(line)
    if m is None:
        return None
    return sum(int(x) if x.isdigit() else 1 for x in re.findall(
        r"\{([^}]+)\}", m["cost"]) if x != "x"), m["rest"]
