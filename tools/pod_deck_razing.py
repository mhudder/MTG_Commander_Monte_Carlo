"""Which cards of the pod's decks DESTROY LANDS or make a player SACRIFICE
PERMANENTS (§0z366): read off the oracle text for `tools.pod_deck_census`,
played by `edhmc.pod_razing`.

  ("attack", "toll", N, "defender")     annihilator N (702.86)
  (when, "toll", N, "opponents")        "each opponent sacrifices a permanent";
                                        "players": each player does
  (when, "raze", N, "players")          "each player sacrifices a land";
                                        N = THIRD is a third of them
  ("strip", mana, nonbasic, back)       a land that sacrifices itself for one;
                                        `back`: its controller finds a basic
What a spell or an ability destroys or exiles is the census's "answer", with
"L" among the types where a land may be chosen.
"""
import re

N = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4}
THIRD = -3
# Named with their reason: at most three decks of 855 each.
LEFT_OUT = {
    "Ulamog, the Defiler": "annihilator X, counters nothing here counts",
    "Death Cloud": "X of three things",
    "Pox Plague": "half of everything",
    "Silverclad Ferocidons": "enrage",
    "Earth-Cult Elemental": "a d20 table",
    "The Motherlode, Excavator": "asks for four energy",
}
WHO = {"player": "players", "opponent": "opponents", "other player": "opponents"}
TOLL = re.compile(r"each (player|opponent|other player) sacrifices (a|an|one|"
                  r"two|three)(?: nonland| other)? permanents?\b")
RAZE = re.compile(r"(?:each player|then) sacrifices (a|an|one|two|three|four) "
                  r"lands?\b")
RAZE_THIRD = re.compile(r"then sacrifices a third of the lands")
UPKEEP = re.compile(r"^at the beginning of each player's (?:upkeep|end step), "
                    r"that player sacrifices (?P<what>an artifact, creature, or "
                    r"land|an untapped land|a permanent)")
STRIP = re.compile(r"^(?P<cost>(?:\{[^}]+\}(?:, )?)*), sacrifice (?:this land|~)"
                   r": destroy target (?P<non>nonbasic )?land")
BASIC = re.compile(r"(?:its|that land's) controller may search|that player may "
                   r"search|each player searches")


def effects(text) -> list:
    """The effects these words have, whatever sets them off."""
    out = []
    m = TOLL.search(text)
    if m:
        out.append(("toll", N[m[2]], WHO[m[1]]))
    if RAZE_THIRD.search(text):
        out.append(("raze", THIRD, "players"))
    else:
        m = RAZE.search(text)
        if m:
            out.append(("raze", N[m[1]], "players"))
    return out


def read(line) -> list:
    """The effects of a whole line of a permanent, [] if it is none of these."""
    m = re.search(r"\bannihilator (\d)", line)
    if m and not re.search(r"gains?\b|have\b|has\b|creatures? ", line):
        return [("attack", "toll", int(m[1]), "defender")]
    m = UPKEEP.match(line)
    if m:
        return [("turn", "raze" if m["what"] == "an untapped land" else "toll",
                 1, "players")]
    m = STRIP.match(line)
    if m:
        mana = sum(int(x) if x.isdigit() else 1 for x in re.findall(
            r"\{([^}]+)\}", m["cost"]) if x != "t")
        return [("strip", mana, bool(m["non"]), bool(BASIC.search(line)))]
    return []


def lands_too(seg) -> bool:
    """May this target, or this wipe, be a land? `seg`: its words."""
    if re.search(r"colou?r|\b(?:white|blue|black|red|green)\b|nonland|except|"
                 r"chosen|you own|\bmana value\b", seg):
        return False
    return bool(re.search(r"\bpermanents?\b|(?<!non)\blands?\b", seg))
