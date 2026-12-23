"""Which cards give an ADDITIONAL COMBAT PHASE, and how (§0z365): read off the
oracle text for `tools.pod_deck_census`, played by `edhmc.pod_combats`.

One line of text gives (when, "combat", n, untap, limit, price):
  n       how many combat phases
  untap   whose creatures untap for each: "all", "attackers", "others" (all
          but the card itself, which is exerted), "self", "one", "" none
  limit   "" none; "turn" once a turn; "player" once for each player it can
          hit; and what else the text asks for: "most", "blocked", "energy",
          "delirium", "power7", "power12"
  price   the mana to pay for it
A line it cannot read raises, unless its card is in LEFT_OUT with a reason.
"""
import re

LEFT_OUT = {
    "Illusionist's Gambit": "an answer to an attack on its caster",
    "Take the Bait": "an answer to an attack on its caster",
    "Raiyuu, Storm's Edge": "asks for one Samurai or Warrior attacking alone",
    "Breath of Fury": "an Aura that moves as its creature is sacrificed",
    "Bumi, Unleashed": "only land creatures attack; its untap is read",
    "Bruce Banner": "its other face, by being dealt damage",
}
SELF = r"(?:~|this creature|equipped creature)"
WHEN = (
    ("landfall", rf"^whenever a land you control enters"),
    ("etb", r"^when this enchantment enters"),
    ("swing", r"^whenever you attack\b"),
    ("attack", rf"^(?:when(?:ever)? {SELF} (?:attacks|becomes blocked)|if this "
               rf"creature hasn't been exerted)"),
    ("hit", rf"^whenever (?:{SELF}|one or more creatures you control with "
            rf"power 7 or greater) deals? combat damage to a player"),
)
WORDS = {"one": 1, "two": 2, "three": 3}


def mana_of(cost) -> int:
    return sum(int(x) if x.isdigit() else 0 if x == "x" else 1
               for x in re.findall(r"\{([^}]+)\}", cost))


def untaps(line) -> str:
    if re.search(r"untap all other creatures", line):
        return "others"
    if re.search(r"untap (?:all|each) (?:of the )?(?:attacking creatures|"
                 r"creatures? (?:you control )?that attacked)", line):
        return "attackers"
    if re.search(r"untap (?:all|each) creatures?", line):
        return "all"
    if re.search(r"untap target creature", line):
        return "one"
    return "self" if re.search(rf"untap (?:it|{SELF})\b", line) else ""


def limit_of(line) -> str:
    if "becomes blocked" in line:
        return "blocked"
    if "most life" in line:
        return "most"
    if "{e}" in line:
        return "energy"
    if "four or more card types" in line:
        return "delirium"
    if "power 7 or greater" in line:
        return "power7"
    if "total power 12" in line:
        return "power12"
    if re.search(r"for the first time each turn|first combat phase of|"
                 r"exert it as it attacks", line):
        return "turn"
    return ""


def read(card, name, spell) -> list:
    """The card's lines that give a combat phase, read."""
    text = re.sub(r"\([^)]*\)", "", card.get("oracle_text") or "")
    for n in {name, name.split(",")[0], name.split(" // ")[0]}:
        text = text.replace(n, "~")
    out, whole = [], text.lower()
    if "additional combat phase" not in whole or name in LEFT_OUT:
        return out
    player = "can't attack a player it has already attacked" in whole
    for line in whole.split("\n"):
        line = re.sub(r"^[\w' ]+ \u2014 (?=when|at )", "", line.strip())
        m = re.search(r"(two )?additional combat phases?", line)
        if not m:
            continue
        n = 2 if m[1] else 1
        how = next((w for w, pat in WHEN if re.search(pat, line)), None)
        price = 0
        act = re.match(r"((?:\{[^}]+\})+):", line)
        pay = re.search(r"you may pay ((?:\{[^}]+\})+)\. if you do", line)
        extra = re.match(r"\+ ((?:\{[^}]+\})+) \u2014", line)
        if act:
            how, price = "fight", mana_of(act[1])
        elif spell:
            how, price = "cast", mana_of(extra[1]) if extra else 0
        elif pay and "{e}" not in pay[1]:
            price = mana_of(pay[1])
        if how is None:
            raise ValueError(f"{name}: no reading of {line!r}")
        if how == "swing" and "you attack with creatures" in line:
            how = "swing"
        untap = untaps(line) or untaps(whole)
        limit = "player" if player else limit_of(line)
        filt = ("",) if how in ("swing", "landfall") else ()
        out.append((how, "combat") + filt + (n, untap, limit, price))
    if not out:
        raise ValueError(f"{name}: an additional combat phase nothing reads")
    return out
