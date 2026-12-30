"""The pod census's grammar (§0z360, §0z361): WHICH things a card's text names,
what its triggers hear, and what its static abilities do. Imported by
`tools.pod_deck_census`, whose docstring describes a row.

A FILTER says which spells, creatures or cards an ability means: tests joined
by "+", alternatives by "|", "" for anything. The tests are `pod_events.TESTS`,
"kin:elf" (a subtype), "power>=4", "power<=2", "mv>=3", and "chosen" (the
creature type the deck has most of). After it, "@1", "@2" or "@3" for a
trigger that hears only that player's first, second or third of a turn,
"@extra" for a draw that is not the draw step's,
"@once" for one that works once each turn, "@batch" for "one or more", and
"$2" for a price of {2} its controller may pay.

A WORD NOT KNOWN MAKES THE WHOLE FILTER UNREAD: a floor, never a guess.
"""
import re

KINS = set()                # every subtype printed in the lists, `learn`
PLAIN = {"creature", "artifact", "enchantment", "historic", "multicolored",
         "colorless", "noncreature", "nontoken", "token", "legendary",
         "nonlegendary", "nonland", "land", "instant", "sorcery", "flying",
         "planeswalker"}
COLOURS = {"white", "blue", "black", "red", "green"}
SKIP = {"a", "an", "another", "other", "permanent", "permanents", "card",
        "cards", "the", "spell", "spells"}
GRANTS = ("haste", "hexproof", "shroud", "indestructible", "flying",
          "trample", "deathtouch", "lifelink", "vigilance", "menace",
          "first strike", "double strike", "reach", "infect", "toxic 1",
          "toxic 2")
NTH = {"first": 1, "second": 2, "third": 3}
SELF = r"(?:this [\w-]+|~)"


def learn(cards) -> None:
    for c in cards:
        for line in (c.get("type_line") or "").split(" // "):
            if "\u2014" in line:
                KINS.update(line.split("\u2014")[1].lower().split())


def kin_of(card, face) -> tuple:
    line = face.get("type_line") or card.get("type_line") or ""
    kin = line.split("\u2014")[1].lower().split() if "\u2014" in line else []
    if "Changeling" in card.get("keywords", ()):
        kin.append("*")
    return tuple(kin)


def singular(word):
    for w in (word, word[:-1] if word.endswith("s") else word,
              word[:-3] + "f" if word.endswith("ves") else word,
              word[:-3] + "fe" if word.endswith("ves") else word,
              word[:-2] if word.endswith("es") else word,
              word[:-3] + "y" if word.endswith("ies") else word):
        if w in KINS or w in PLAIN:
            return w
    return None


def filter_of(words):
    """The filter these words name, or None."""
    words = " ".join(words.split()).replace("noncreature, nonland",
                                            "noncreature nonland")
    tests = []
    for pat, make in (
            (r"\bof the chosen type\b", lambda m: "chosen"),
            (r"\bwith power (\d) or (greater|less)",
             lambda m: f"power{'>=' if m[2] == 'greater' else '<='}{m[1]}"),
            (r"\bwith mana value (\d) or greater", lambda m: f"mv>={m[1]}"),
            (r"\bwith flying\b", lambda m: "flying")):
        m = re.search(pat, words)
        if m:
            tests.append(make(m))
            words = (words[:m.start()] + words[m.end():]).strip()
    words = re.sub(r"\binstants? (?:or|and) sorcery\b", "instant_sorcery",
                   words)
    alts = re.split(r",? (?:and/or|or|and) |, ", words)
    # "a zombie or skeleton creature": the noun belongs to each alternative.
    out = []
    for alt in alts:
        got = []
        for w in alt.split():
            if w in SKIP:
                continue
            if w == "instant_sorcery":
                got.append(w)
            elif w in COLOURS:
                got.append(w)
            elif w.startswith("non-") and singular(w[4:]) in KINS:
                got.append("!kin:" + singular(w[4:]))
            else:
                one = singular(w)
                if one is None:
                    return None
                got.append(one if one in PLAIN else "kin:" + one)
        out.append("+".join(got + tests))
    if len(out) > 1 and "" in out:
        return None
    return "|".join(out)


CAST = re.compile(
    r"^whenever (you|an opponent|a player) casts? (?:or copy )?"
    r"(?:(?:their|your) (first|second|third) )?(.*?)spell( (?!each turn)[^,]*?)?"
    r"( each turn)?,")
THINGS = (rf"^when(?:ever)? (?:(?P<self>{SELF}) or )?(?P<many>a|an|another|"
          rf"one or more(?: other)?) (?P<what>[^,]*?)"
          rf"(?P<who> you control| an opponent controls| your opponents "
          rf"control)?(?P<post> with (?:power|flying|mana value)[^,]*?)?"
          rf"(?P<post2> of the chosen type)?")
ENTER = re.compile(THINGS + r" enters?(?: the battlefield)?(?P<under> under "
                   r"your control| under an opponent's control)?"
                   r"(?P<attacks> or attacks?)?,")
DIE = re.compile(THINGS + r" (?:dies?|(?P<gone>(?:is|are) put into (?:a|your) "
                 r"graveyard from the battlefield)),")
LEFT = re.compile(r"^whenever (?:one or more|a) ([\w ]*?)cards? (?:leaves?|is "
                  r"put into your hand from) your graveyard(?: during your "
                  r"turn)?,")
MADE = re.compile(r"^whenever you create (?:or sacrifice )?a token,")
ATTACK = re.compile(THINGS + r" attacks?,")
SWING = re.compile(r"^whenever (?:you attack(?: with (?:one|two|three) or more "
                   r"creatures)?|one or more creatures you control attack),")
DRAW = re.compile(r"^whenever (you|an opponent|a player) draws? (?:a card|"
                  r"(?:their|your) (first|second|third) card each turn|"
                  r"a card (except the first one) (?:they|you) draw in each of "
                  r"(?:their|your) draw steps),")
BOTH = re.compile(rf"^when {SELF} enters and (?=whenever)")
DISCARD = re.compile(r"^whenever (you|an opponent|a player) discards? (?:a|an|"
                     r"one or more) (.*?)cards?,")
ATTACK_WITH = re.compile(r"^whenever you attack with (one|two|three|\d+) or more "
                         r"([^,]*?creatures),")
COUNTED = re.compile(rf"^whenever (?:you put )?one or more \+1/\+1 counters "
                     rf"(?:are put )?on (?:(?P<self>{SELF})|(?:a|another) "
                     rf"(?P<what>[^,]*?)you control),")
HIT = re.compile(THINGS + r" deals? (?:combat )?damage to (?:a player|an opponent|"
                 r"one or more (?:players|opponents)|one of your opponents)"
                 r"(?: or (?:planeswalker|battle))?,")
SACS = re.compile(r"^whenever (you|a player) sacrifices? (?:a|an|another|one or "
                  r"more)(?: other)? ([^,]*),")
LOSE = re.compile(r"^whenever an opponent loses life,")
GAIN = re.compile(r"^whenever you gain life,")
SIDES = {"you": ("y",), "an opponent": ("o",), "a player": ("a",)}


def heard_by(line) -> list:
    """[(when, filter)] of a triggered ability, and what follows its
    condition: ([...], rest). [] when it is none of these."""
    m = BOTH.match(line)
    if m:                                        # Orcish Bowmasters
        whens, rest = heard_by(line[m.end():])
        return ([("etb", None)] + whens if whens else []), rest
    m = CAST.match(line)
    if m:
        who, nth, what, post, _each = m.groups()
        filt = filter_of((what or "") + (post or ""))
        if filt is None or (_each and not nth):
            return [], ""
        return [(SIDES[who][0] + "cast",
                 filt + (f"@{NTH[nth]}" if nth else ""))], line[m.end():]
    m = ENTER.match(line)
    if m:
        filt = filter_of(m["what"] + (m["post"] or "") + (m["post2"] or ""))
        if filt is None:
            return [], ""
        batch = "@batch" if m["many"].startswith("one or") else ""
        who = (m["who"] or m["under"] or "").strip()
        if filt == "land" and not m["attacks"] and who in (
                "you control", "under your control"):
            return [("landfall", "")], line[m.end():]
        mine = who in ("you control", "under your control")
        whens = (["enters"] if mine else ["oenters"] if who
                 else ["enters", "oenters"])
        out = [(w, filt + batch) for w in whens]
        if m["attacks"]:
            if not mine:
                return [], ""
            out.append(("attacks", filt + batch))
        if m["self"]:
            out.append(("etb", None))
        return out, line[m.end():]
    m = MADE.match(line)
    if m:
        return [("enters", "token")] + (
            [("ysac", "token")] if "sacrifice" in m[0] else []), line[m.end():]
    m = DIE.match(line)
    if m:
        filt = filter_of(m["what"] + (m["post"] or "") + (m["post2"] or ""))
        if filt is None:
            return [], ""
        who = (m["who"] or "").strip()
        if who == "you control" or not who:
            # The plain kind is `pod_decks.death_triggers`' own.
            mine = ("death", None) if filt in ("creature",) else ("ydies",
                                                                 filt)
            if m["self"] and mine[0] == "ydies":     # §0z389: "~ or another
                return [mine, ("dies", None)], line[m.end():]     # nontoken"
            more = [] if who else [("odies", filt)]
            if m["gone"] and "artifact" in filt:         # a Treasure used
                more.append(("ysac", "kin:treasure"))
            return [mine] + more, line[m.end():]
        return [("odies", filt)], line[m.end():]
    m = ATTACK_WITH.match(line)
    if m and m[1] == "one":
        filt = filter_of(m[2])
        return ([("attacks", filt + "@batch")], line[m.end():]) \
            if filt is not None else ([], "")
    if m and filter_of(m[2]) == "creature":
        n = {"two": 2, "three": 3}.get(m[1]) or int(m[1])
        return [("swing", "")], f" if you attacked with {n}," + line[m.end():]
    m = re.match(r"^whenever an opponent plays a land,", line)      # Burgeoning
    if m:
        return [("oenters", "land")], line[m.end():]
    if SWING.match(line):
        return [("swing", "")], line[SWING.match(line).end():]
    m = ATTACK.match(line)
    if m and (m["who"] or "").strip() == "you control":
        filt = filter_of(m["what"] + (m["post"] or "") + (m["post2"] or ""))
        if filt is None or m["self"]:
            return [], ""
        return [("attacks", filt + ("@batch" if m["many"].startswith("one or")
                                    else ""))], line[m.end():]
    m = HIT.match(line)
    if m and (m["who"] or "").strip() == "you control":     # §0z396
        filt = filter_of(m["what"] + (m["post"] or "") + (m["post2"] or ""))
        if filt is None:
            return [], ""
        return [("hits", filt + ("@batch" if m["many"].startswith("one or")
                                 else ""))], line[m.end():]
    m = SACS.match(line)
    if m:
        filt = filter_of(m[2])
        when = "ysac" if m[1] == "you" else "asac"
        return ([(when, filt)], line[m.end():]) if filt is not None \
            else ([], "")
    m = LEFT.match(line)
    if m:
        filt = filter_of(m[1])
        return ([("yleave", filt)], line[m.end():]) if filt is not None \
            else ([], "")
    m = COUNTED.match(line)
    if m:
        filt = "self" if m["self"] else filter_of(m["what"])
        return ([("ycount", filt)], line[m.end():]) if filt is not None \
            else ([], "")
    m = DRAW.match(line)
    if m:
        nth = f"@{NTH[m[2]]}" if m[2] else "@extra" if m[3] else ""
        sides = {"you": ("ydraw",), "an opponent": ("odraw",)}.get(
            m[1], ("ydraw", "odraw"))
        return [(w, nth) for w in sides], line[m.end():]
    m = DISCARD.match(line)
    if m:
        filt = filter_of(m[2])
        if filt is None:
            return [], ""
        sides = {"you": ("ydiscard",), "an opponent": ("odiscard",)}.get(
            m[1], ("ydiscard", "odiscard"))
        return [(w, filt) for w in sides], line[m.end():]
    for pat, when in ((LOSE, "olose"), (GAIN, "gain")):
        m = pat.match(line)
        if m:
            return [(when, "")], line[m.end():]
    return [], ""


# --------------------------------------------------------------------------
# Static abilities
# --------------------------------------------------------------------------
KW = "(?:" + "|".join(GRANTS) + "|riot)"
TEAM = re.compile(
    rf"^(?P<other>other )?(?P<what>[\w ,/-]*?)you control(?P<post> with flying|"
    rf" of the chosen type)?(?: get \+(?P<p>\d)/\+(?P<t>\d))?(?: and)?"
    rf"(?: (?:have|gain) (?P<kws>{KW}(?:(?:, and |, | and ){KW})*))?\.?$")
LESS = re.compile(r"^(?P<what>[\w ,-]*?)spells?(?: and (?P<also>[\w ]*?)spells?)?"
                  r" you cast(?P<post> of the chosen type)? cost \{(\d)\} less "
                  r"to cast\.?$")
LESS2 = re.compile(r"^(?P<what>[\w ,-]*?)spells of the chosen type cost \{(\d)\} "
                   r"less to cast\.?$")
WEAR = re.compile(rf"^(?:equipped|enchanted) creature (?:gets \+\d/[+\u2212-]\d,?"
                  rf"(?: and)? )?(?:has|gains) (?P<kws>{KW}"
                  rf"(?:(?:, and |, | and ){KW})*)")
LANDS = re.compile(r"^you may play (an|two|three|four) additional lands? on each "
                   r"of your turns\.?$")
PLAY = re.compile(r"^you may play lands (?:and cast (?P<what>[\w -]*?)spells )?"
                  r"from (?P<where>your graveyard|the top of your library)")
CASTTOP = re.compile(r"^you may cast (?P<what>[\w -]*?)spells(?P<post> of the "
                     r"chosen type)? from the top of your library")
COUNT = {"an": 1, "two": 2, "three": 3, "four": 4}


def words_of(kws) -> tuple:
    found = re.findall(KW, kws)
    return tuple(dict.fromkeys(
        {"shroud": "hexproof", "riot": "haste"}.get(k, k) for k in found))


def again(line):
    """Whose triggers trigger once more: (whens, filter), or None."""
    if not re.search(r"triggers? an additional time", line):
        return None
    if re.search(r"(?:artifact or )?creature entering|permanent entering", line):
        return ("etb", "enters"), ""
    if "creature attacking" in line:
        return ("attack", "attacks", "swing"), ""
    if "creature dying" in line:
        return ("dies", "death", "ydies", "odies"), ""
    if "land entering" in line:
        return ("landfall",), ""
    if re.search(r"(?:casting|copying) an? instant or sorcery", line):
        return ("ycast",), ""
    m = re.search(r"triggered ability of (?:an?|another) ([\w ]*?)you control"
                  r"( of the chosen type)? triggers", line)
    if m:
        filt = filter_of(m[1].replace("shaman or another wizard",
                                      "shaman or wizard") + (m[2] or ""))
        return None if filt is None else ((), filt)
    return None


def statics_of(lines, equip) -> list:
    """The static abilities these lines have, each ("static", what, ...).

      lord p t (keywords) filter other   its creatures the filter names
      less n filter       its spells cost {n} less
      lands n             additional land drops
      play where          "graveyard" or "library": lands from there
      top filter          spells from the top of its library
      tokens times plus   how many of the tokens it would make; "treasure" plus
      counters times plus
      again (whens) filter    a trigger triggers once more: at these moments
                              (any if none), of the cards the filter names
      quiet               its opponents cast nothing on its turn
      sure filter         spells of its that cannot be countered; "self"
      wear (keywords) cost    what an Equipment or Aura grants, and to equip
      clamp               it kills the 1-toughness creature it goes on
    """
    out = []

    def add(*what):
        out.append(("static",) + what)
    for line in lines:
        # A list of sentences: each may be a static of its own.
        for s in re.split(r"(?<=\.) ", re.sub(r'"[^"]*"', "", line)):
            m = TEAM.match(s)
            if m and (m["p"] or m["kws"]):
                filt = filter_of(m["what"] + (m["post"] or ""))
                kws = words_of(m["kws"] or "")
                p, t = int(m["p"] or 0), int(m["t"] or 0)
                # A plain "creatures you control get" is the census's
                # `anthem`; what it grants besides is not.
                if filt == "creature":
                    p = t = 0
                if filt is not None and (p or t or kws):
                    add("lord", p, t, kws, filt, bool(m["other"]))
                continue
            for pat in (LESS, LESS2):
                m = pat.match(s)
                if m is None:
                    continue
                what = m["what"] + ("" if pat is LESS2 or not m["also"]
                                    else " or " + m["also"])
                post = " of the chosen type" if pat is LESS2 or m["post"] else ""
                filt = filter_of(what + post)
                if filt is not None:
                    add("less", int(m[4] if pat is LESS else m[2]), filt)
                break
            m = LANDS.match(s)
            if m:
                add("lands", COUNT[m[1]])
            m = PLAY.match(s)
            if m:
                where = "graveyard" if "grave" in m["where"] else "library"
                add("play", where)
                if m["what"] is not None and where == "library":
                    filt = filter_of(m["what"])
                    if filt is not None:
                        add("top", filt)
            m = CASTTOP.match(s)
            if m:
                filt = filter_of(m["what"] + (m["post"] or ""))
                if filt is not None:
                    add("top", filt)
            if re.search(r"would (?:create|be created)|tokens would be", s) \
                    and "token" in s:
                if "twice that many" in s:
                    add("tokens", 2, 0)
                elif "additional treasure" in s:
                    add("treasure", 1)
            if "+1/+1 counters would be put" in s or (
                    "put one or more counters on a permanent" in s):
                if "twice that many" in s:
                    add("counters", 2, 0)
                elif "that many plus one" in s:
                    add("counters", 1, 1)
            got = again(s)
            if got is not None:
                add("again", *got)
            if re.search(r"opponents can't cast spells", s) \
                    and "during your turn" in s:
                add("quiet")
            if re.match(r"(?:this spell|~) can't be countered", s):
                add("sure", "self")
            m = re.match(r"([\w ]*?)spells you (?:control|cast) can't be "
                         r"countered", s)
            if m and filter_of(m[1]) is not None:
                add("sure", filter_of(m[1]))
            m = WEAR.match(s)
            if m:
                add("wear", words_of(m["kws"]), equip)
        if re.match(r"equipped creature gets \+\d/[\u2212-]1", line):
            add("clamp")
    if equip and not any(s[1] == "wear" for s in out):      # §0z396: its cost
        add("wear", (), equip)
    return out
