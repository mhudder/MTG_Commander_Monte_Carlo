"""Which cards of the pod's decks POISON (§0z367): read off the oracle text for
`tools.pod_deck_census`, played by `edhmc.pod_poison`.

  "infect", "toxic N"            a creature's keywords (702.90, 702.164);
                                 poisonous N (702.70) is read as toxic N, which
                                 differs only in using the stack
  (when, "poison", N, who)       "opponents", "players", "one" (a target
                                 opponent), "self", or "nine": a target player
                                 is brought to nine (Vraska, Betrayal's Sting)

LEFT OUT, each in at most a few decks of 855: Etali's back face (it must
transform for {9}), Fynn, Necrogen Rotpriest, Norn's Decree, Noxious Assault
and Venerated Rotpriest (their triggers are heard nowhere here), Inkmoth Nexus
(no land of the pod's animates), Phyrexian Unlife, "corrupted" costs.
"""
import re

N = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3}
WHO = {"each opponent": "opponents", "each player": "players",
       "target opponent": "one", "you": "self"}
GETS = re.compile(r"\b(each opponent|each player|target opponent|you)"
                  r"(?: sacrifices [^.]*? and)? gets? (an?|one|two|three) "
                  r"poison counters?")
NINE = re.compile(r"target player has fewer than nine poison counters")
SLIVER = re.compile(r"^all sliver creatures have poisonous (\d)")


def keywords(lines) -> tuple:
    """Its own: a line that is a list of keywords."""
    out = []
    for line in lines:
        for item in line.split(","):
            item = item.strip().rstrip(".")
            m = re.fullmatch(r"(?:toxic|poisonous) (\d)", item)
            if m:
                out.append(f"toxic {m[1]}")
            elif item == "infect":
                out.append(item)
    return tuple(out)


def effects(text) -> list:
    if "emblem" in text or "becomes the target" in text:
        return []
    if NINE.search(text):
        return [("poison", 9, "nine")]
    return [("poison", N[m[2]], WHO[m[1]]) for m in GETS.finditer(text)]


def lords(lines) -> list:
    """Virulent Sliver names every Sliver, not "you control"."""
    return [("static", "lord", 0, 0, (f"toxic {m[1]}",), "kin:sliver", False)
            for m in map(SLIVER.match, lines) if m]
