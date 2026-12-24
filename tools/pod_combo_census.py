"""How the pod's decks win by their cards: GENERATES `edhmc/decks/_pod_combos.py`
(queue item 65, §0z374).

  COMBOS   every combo EDHREC publishes for the census's 300 commanders whose
           cards are ALL in one of the decks the pod plays
           (`_pod_decks.DECKS`), with what EDHREC says it requires -- where
           each card must be, the mana, the rest -- and what it gives. One
           that needs something this file cannot read is left out and counted:
           the opponents are weaker by it, never stronger.
  TUTORS   what each tutor may look for, by its text.
  WINS     the cards that end games by themselves: the X spells aimed at
           players, and "if you control ten or more Treasures, you win".

    python -m tools.pod_combo_census              report
    python -m tools.pod_combo_census --write      write the module (Scryfall)
    python -m tools.pod_combo_census --fetch      ask EDHREC again (minutes)
    --cards=FILE   keep Scryfall's answer there, as `pod_deck_census` does

A requirement about the board that is nearly always true, or that only says
the loop has somewhere to begin ("you have a way to draw a card"), is read as
met: `MET`, each with its reason. A stated judgement, and a small ceiling.
"""
import collections
import json
import re
import sys
import time
import urllib.error

from tools import pod_deck_census as D

SNAPSHOT = "results/edhrec_pod_combos.json"
OUT = "edhmc/decks/_pod_combos.py"
SYMBOL = re.compile(r"\{([^}]*)\}")
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
         "seven": 7, "eight": 8, "nine": 9, "ten": 10}
NUM = r"(\d+|" + "|".join(WORDS) + ")"


def front(name) -> str:
    return name.split(" // ")[0]


def num(word) -> int:
    return WORDS.get(word) or int(word)


def fetch() -> None:
    """The combo list of each commander, then the page of each combo one of
    the decks can assemble."""
    with open(D.COMMANDERS) as f:
        ranked = json.load(f)["commanders"]
    found = {}
    for n, name in enumerate(sorted(ranked, key=ranked.get,
                                    reverse=True)[:D.TOP]):
        try:
            page = D._get(f"{D.EDHREC}combos/{D.slug(name)}.json")
        except urllib.error.HTTPError as e:
            print("no combos:", name, e.code)
            continue
        for x in page["container"]["json_dict"]["cardlists"]:
            found[x["combo"]["comboId"]] = (
                x["href"], [y["name"] for y in x["cardviews"]],
                x["combo"]["results"])
        time.sleep(0.25)
        if n % 50 == 0:
            print(n, name, len(found), flush=True)
    with open(D.SNAPSHOT) as f:
        snap = json.load(f)
    held = set()
    for head, _b, _r, _n, lst in snap["decks"]:
        have = {front(snap["cards"][i]) for i, _k in lst} | set(
            map(front, head))
        held |= {k for k, (_h, names, _g) in found.items()
                 if all(front(x) in have for x in names)}
    rows = []
    for k in sorted(held):
        href, names, gives = found[k]
        page = D._get(D.EDHREC.rstrip("/") + href + ".json")["combo"]
        rows.append([k, names, gives, [[p["zones"], p["description"]]
                                       for p in page["prerequisites"]]])
        time.sleep(0.25)
    with open(SNAPSHOT, "w") as f:
        json.dump({"fetched": time.strftime("%Y-%m-%d"), "combos": rows}, f,
                  separators=(",", ":"))
    print(f"wrote {SNAPSHOT}: {len(rows)} combos")


# --------------------------------------------------------------------------
# What it gives. The first of these that a combo has decides how it is played
# --------------------------------------------------------------------------
GIVES = (
    ("win", r"^win the game|^each opponent loses the game|infinite turns"),
    ("kill", r"infinite (?:lifeloss|damage)$|infinite damage to each"),
    ("mill", r"infinite mill$"),
    ("one", r"target (?:opponent|player) loses the game|infinite (?:lifeloss|damage|mill)"
            r" (?:for|to) (?:target|an|one) opponent"),
    ("fights", r"infinite combat phases"),
    ("hasty", r"infinite creature tokens with haste"),
    ("colourless", r"infinite colorless mana"),
    ("mana", r"infinite (?!colorless)(?:\w+ )?mana\b|infinite (?:tapped )?treasure"),
    ("draw", r"infinite card draw(?! for target)"),
    ("grow", r"infinitely large creature|infinite \+1/\+1 counters on"),
    ("swarm", r"infinite (?:tapped )?creature tokens"),
    ("life", r"infinite lifegain$"),
)


def gives(results) -> tuple:
    low = [r.lower() for r in results]
    out = [w for w, rx in GIVES if any(re.search(rx, r) for r in low)]
    if "mana" in out and "colourless" in out:
        out.remove("colourless")
    return tuple(out)


# --------------------------------------------------------------------------
# What it needs besides its cards
# --------------------------------------------------------------------------
MET = (
    # it begins on the next draw, attack or trigger
    r"way to (?:draw a card|gain life|make an opponent lose life|deal damage "
    r"to an opponent)", r"opponent has lost life this turn",
    r"cast at least one instant or sorcery",
    # a tapped pod does not pay, and a target is there
    r"cannot pay for|unable to pay for", r"legal target",
    r"an opponent controls a", r"have at least three opponents",
    r"library is greater than opponent|library size that is at least half",
    # the pilot arranges it as it plays the cards
    r"attached to|paired with|have not activated|without a [-+]1/[-+]1 "
    r"counter|does(?:n't| not) have a [-+]1/[-+]1 counter|chosen",
    r"fetchable by|in your library", r"commander tax|command tax",
    r"^optionally|deck size is even|half of the basic lands",
)
NEEDS = (
    (r"play a land this turn", lambda m: ("drop",)),
    (r"have a land card in hand", lambda m: ("drop",)),
    (r"land to enter under your control|island that enters",
     lambda m: ("drop",)),
    (r"life total is at least (\d+)|life total is (\d+) or higher|"
     r"have at least (\d+) life",
     lambda m: ("life", int(next(x for x in m.groups() if x)))),
    (r"four card types among cards in your graveyard",
     lambda m: ("types", 4)),
    (rf"control at least {NUM} (?:additional |other )?(?:mana-producing )?"
     rf"(?:lands|islands|forests|swamps|mountains|plains)",
     lambda m: ("lands", num(m[1]))),
    (rf"control {NUM} or more lands", lambda m: ("lands", num(m[1]))),
    (rf"at least {NUM} (?:lands|islands) between", lambda m: ("lands",
                                                              num(m[1]))),
    (r"lands? (?:you control )?.*tap to produce (?:at least )?((?:\{\w+\})+)",
     lambda m: ("lands", mana_of(m[1]))),
    (r"control (?:a|another)(?: mana-producing)? land(?: that can produce|$)",
     lambda m: ("lands", 1)),
    (r"creature card (?:with mana value \d or less )?in your graveyard",
     lambda m: ("grave",)),
    (rf"control at least {NUM} (?:creatures|in any combination)",
     lambda m: ("bodies", num(m[1]))),
    (r"control (?:at least one additional|an additional|another|a|at least "
     r"one) creature(?: that can tap| with power| that can attack this turn$|"
     r"$)", lambda m: ("bodies", 1)),
    (rf"control (?:at least )?{NUM} (?:or more )?(?:additional )?(\w+?)s?"
     rf"(?: artifact)?(?: creatures?)?$", lambda m: ("kin", num(m[1]), m[2])),
    (rf"at least {NUM} (\w+?)(?:s|ves) on the battlefield",
     lambda m: ("kin", num(m[1]), {"el": "elf"}.get(m[2], m[2]))),
    (r"control (?:a|an)(?: additional)? (food|zombie|squirrel|elf|goblin)",
     lambda m: ("kin", 1, m[1])),
    (rf"number of goblins that is equal to or greater than {NUM}",
     lambda m: ("kin", num(m[1]), "goblin")),
    (r"cannot (?:block|be blocked)|unable to block|cannot be blocked|can't "
     r"block", lambda m: ("open",)),
    (r"that can attack this turn", lambda m: ("bodies", 1)),
    (rf"at least {NUM} energy", lambda m: ("energy", num(m[1]))),
    (r"at least ((?:\{e\})+)", lambda m: ("energy", m[1].count("e"))),
)


def mana_of(text) -> int:
    return sum(int(s) if s.isdigit() else s not in ("X", "Y", "T", "E")
               for s in SYMBOL.findall(text))


def read(names, prerequisites):
    """(((card, zones), ...), mana, needs), or the requirement it cannot
    read. Zones: B battlefield, H hand, G graveyard, C commander."""
    at, awake, heads, mana, needs = {}, [], [], 0, []
    lines = [(z, line.strip().rstrip(".")) for z, text in prerequisites
             for line in text.split("\n") if line.strip()]
    rest = None
    short = {}
    for n in names:
        word = n.split(" ")[0]
        for s in {n, front(n), n.split(",")[0]} | (
                {word} if "," in n and len(word) > 3 else set()):
            short[s] = n                               # "Atla"

    def named(text):
        out = []
        for s in sorted(short, key=len, reverse=True):
            if s in text:
                text = text.replace(s, "@")
                out.append(short[s])
        return list(dict.fromkeys(out)), text
    for zones, line in lines:
        z = "".join(zones)
        if z and set(z) <= set("BHGC"):
            main = line.split(" (")[0]
            inside = line[len(main):]
            if re.match(r"All (?:other )?permanents on the battlefield", main):
                rest = "B"
                cards = []
            else:
                cards, left = named(main)
                left = re.sub(r"@|and|on the battlefield|in hand|or|in the "
                              r"command zone|in your graveyard|must be your "
                              r"commander|,|in|//", " ", left)
                if left.strip():
                    return main
            if "must be your commander" in main:
                heads += cards
                cards = []
            for n in cards:
                at[n] = at.get(n, "") + z
            for part in re.findall(r"([^()]*) without summoning sickness",
                                   inside):
                awake += named(part)[0]
            odd = named(re.sub(r"without (?:summoning sickness|a [-+]1/[-+]1 "
                               r"counter on it)|attached to|on the "
                               r"battlefield", " ", inside))[1]
            if re.sub(r"[@() ,]|and|an?\b|creature|you control|enchanted|"
                      r"with \"?\w+\"? chosen", "", odd).strip():
                return inside.strip(" ()")
        elif z == "M":
            if "{" not in line or "animate" in line:
                return line
            mana += mana_of(line.split(" or ")[0])
        elif z:
            return line
        elif "summoning sickness" in line:
            cards, left = named(line)
            if not cards or "power" in left or "counter" in left:
                return line
            awake += cards
            if "block" in left:
                needs.append(("open",))
        else:
            low = named(line)[1].lower()
            got = next((f(m) for rx, f in NEEDS
                        for m in [re.search(rx, low)] if m), None)
            if got is not None:
                needs.append(got)
            elif not any(re.search(rx, low) for rx in MET):
                return low
    where = []
    for n in names:
        z = at.get(n) or rest or ("BC" if n in heads else None)
        if z is None:
            return f"nothing says where {n} is"
        where.append((n, "".join(sorted(set(z)))))
    needs += [("awake", n) for n in dict.fromkeys(awake)]
    needs += [("head", n) for n in dict.fromkeys(heads)]
    return tuple(where), mana, tuple(dict.fromkeys(needs))


# --------------------------------------------------------------------------
# Tutors, and the cards that win
# --------------------------------------------------------------------------
KINDS = {"creature": "C", "artifact": "A", "enchantment": "E", "instant": "I",
         "sorcery": "S", "planeswalker": "P"}


def tutor_of(low):
    """(letters it finds, "" for any card; mana value at most) or None."""
    m = re.search(r"search your library(?: and/or graveyard)? for (?:up to "
                  r"\w+ |an? |x )?([^.]*?)cards?\b([^.]*)", low)
    if not m or re.search(r"\bland\b|basic|forest|plains|island|swamp|"
                          r"mountain", m[1]):
        return None
    got = "".join(k for w, k in KINDS.items() if re.search(rf"\b{w}\b", m[1]))
    odd = re.sub(r"\b(?:" + "|".join(KINDS) + r"|or|and|and/or|an?|legendary|"
                 r"nonlegendary|permanent)\b|,", " ", m[1]).strip()
    if odd:                                         # "Dragon", "Equipment"
        return ("?" + odd, 99)
    if "permanent" in m[1]:
        got = "CAEP"
    most = re.search(r"mana value (?:is )?(?:less than or equal to )?(\d+)"
                     r"(?: or less)?", m[2])
    return (got, int(most[1]) if most else 99)


def x_spell(card, low):
    """("each" or "one" or "some", life per X, more, {X}s in its cost)."""
    n = (card.get("mana_cost") or "").count("{X}")
    if not n or "Instant" not in card["type_line"] and \
            "Sorcery" not in card["type_line"]:
        return None
    each = re.search(r"each (?:opponent|other player|player) loses (twice )?x "
                     r"life|deals x damage to each (?:\w+ and each )?"
                     r"(?:opponent|other player|player)|x damage to each "
                     r"creature and each (?:opponent|player)", low)
    if each:
        return ("each", 2 if each[1] else 1, 0, n)
    if "each opponent loses two times x life" in low:
        return ("each", 2, 0, n)
    if "deals five times x damage to each of up to x targets" in low:
        return ("some", 5, 0, n)
    if re.search(r"repeat the following process x times. each opponent loses "
                 r"3 life unless", low):
        return ("hail", 3, 0, n)
    if re.search(r"deals x damage (?:divided[^.]*|to (?:any target|target "
                 r"(?:creature or )?player[^.]*|each of[^.]*))|target "
                 r"(?:player|opponent) loses x life", low):
        return ("one", 1, 0, n)
    return None


UPKEEP = re.compile(
    r"at the beginning of your upkeep, if you (?:control|have) (\w+) or more "
    r"(\w+)[^.]*, you win the game")


def win_of(card):
    low = "\n".join([card.get("oracle_text") or ""] + [
        f.get("oracle_text") or "" for f in card.get("card_faces") or ()
    ]).lower()
    got = x_spell(card, low)
    if got:
        return ("x",) + got
    m = UPKEEP.search(low)
    if m:
        n = {"twenty": 20, "thirty": 30, "fifteen": 15}.get(m[1]) or num(m[1])
        return ("upkeep", n, m[2].rstrip("s"))
    if "if you would draw a card while your library has no cards in it, you " \
            "win the game instead" in low:
        return ("empty",)
    if "greater than or equal to the number of cards in your library, you " \
            "win the game" in low:
        return ("oracle",)
    if "another spell named approach of the second sun this game" in low:
        return ("approach",)
    if re.search(r"target creature you control deals damage equal to its power "
                 r"to each other creature and each opponent", low):
        return ("ignite",)
    return None


# A card that turns over: EDHREC does not say which side its combo is of. The
# side is read off the card: () its front, None one no opponent here is seen to
# turn, else the mana and the needs of turning it (left out of a combo whose own
# mana has them already). `build` raises on a card this does not name.
TURNED = {
    "Aang, Swift Savior": (),                    # its airbend, on the front
    "Sephiroth, Fabled SOLDIER": (),             # its drain, on the front
    "Avatar Aang": None,                         # all four bends in one turn
    "Kefka, Court Mage": ("{8}", ()),            # "an opponent loses life"
    "Terra, Magical Adept": ("{4}{R}{G}", ("awake",)),       # the Saga
    "Poppet Stitcher": ("", ("bodies", 3)),      # upkeep, three tokens
}


def turned(cards, turns, pre, mana, needs):
    """(mana, needs) with the turning over paid, or None."""
    text = " ".join(line for _z, line in pre)
    for c in cards:
        if c not in turns or TURNED[c] == ():
            continue
        if TURNED[c] is None:
            return None
        cost, need = TURNED[c]
        if cost and cost in text:
            continue
        mana += mana_of(cost)
        if need:
            needs += ((need[0], c) if need[0] == "awake" else need,)
    return mana, tuple(dict.fromkeys(needs))


def build():
    """(combos, tutors, wins, report)"""
    from edhmc.decks._pod_decks import CARDS, DECKS
    names = [c[0] for c in CARDS]
    real = {front(n): n for n in names}
    decks = [{front(names[i]) for i in d[2]} | {front(names[d[1]])}
             for b in DECKS for d in DECKS[b]]
    with open(SNAPSHOT) as f:
        rows = json.load(f)["combos"]
    texts = list(D.scryfall(names))
    turns = {front(c["name"]) for c in texts if c.get("layout") == "transform"}
    combos, why = [], collections.Counter()
    for _id, cards, results, pre in rows:
        cards = [front(c) for c in cards]
        used = sum(all(c in d for c in cards) for d in decks)
        what = gives(results)
        if not used or not what:
            why["no deck" if not used else "wins nothing by itself"] += 1
            continue
        got = read(cards, pre)
        if isinstance(got, str):
            why["unread"] += 1
            why["unread, by decks"] += used
            why["? " + re.sub(r"\W+", " ", got)[:60]] += used
            continue
        where, mana, needs = got
        unnamed = (turns & set(cards)) - set(TURNED)
        if unnamed:
            raise SystemExit(f"name the side its combo is of in TURNED: "
                             f"{sorted(unnamed)}")
        got = turned(cards, turns, pre, mana, needs)
        if got is None:
            why["a side nobody turns"] += 1
            continue
        mana, needs = got
        why["read"] += 1
        why["read, by decks"] += used
        combos.append((tuple((real[n], z) for n, z in where), mana,
                       tuple((w, real[a[0]]) if w in ("awake", "head") else (w, *a)
                             for w, *a in needs), what))
    tutors, wins = {}, {}
    tutoring = {c[0] for c in CARDS if any(
        "tutor" in e for e in c[5])}
    for card in texts:
        n = real.get(front(card["name"]))
        if n is None:
            continue
        low = "\n".join([card.get("oracle_text") or ""] + [
            f.get("oracle_text") or "" for f in card.get("card_faces") or ()
        ]).lower()
        if n in tutoring:
            tutors[n] = tutor_of(low) or ("?", 99)
        w = win_of(card)
        if w:
            wins[n] = w
    return sorted(set(combos)), tutors, wins, why


def main() -> None:
    if "--fetch" in sys.argv:
        fetch()
        return
    combos, tutors, wins, why = build()
    for k, n in why.most_common(45):
        print(f"{n:6d}  {k}")
    print(collections.Counter(c[3][0] for c in combos))
    print(collections.Counter(t[0] for t in tutors.values()).most_common(25))
    for n, w in sorted(wins.items()):
        print("  ", n, w)
    if "--write" in sys.argv:
        with open(OUT, "w") as f:
            f.write('"""GENERATED by `python -m tools.pod_combo_census '
                    '--write` (§0z374). Do not edit."""\n')
            for name, rows in (("COMBOS", combos),
                               ("TUTORS", sorted(tutors.items())),
                               ("WINS", sorted(wins.items()))):
                f.write(f"{name} = (\n")
                for r in rows:
                    f.write(f"    {r!r},\n")
                f.write(")\n")
        print(f"wrote {OUT}: {len(combos)} combos, {len(tutors)} tutors, "
              f"{len(wins)} cards that win")


if __name__ == "__main__":
    main()
