#!/usr/bin/env python3
"""Fetch FLYING and INDESTRUCTIBLE for every card in every current deck, from Scryfall.

(The name is historical: it collected only flying until 2026-09-06. The two
keywords are collected by one script because they are one problem -- see below.)

WHY THIS IS A SCRIPT AND NOT A HAND-EDIT
----------------------------------------
CLAUDE.md: "Do not hand-tag a keyword from memory: ablation compares each card
against a blank in the same list, so a partial tag list biases the whole table
toward whatever got tagged. It is worse than no tags at all."

That is exactly right for evasion, because the bias is not random — you
remember the fliers you think of as fliers and forget the rest.

READ THE KEYWORDS ARRAY, NOT THE ORACLE TEXT. A first pass here matched
"flying" in the text and produced false positives in both directions:

  * REACH'S REMINDER TEXT contains the word flying ("Reach (This creature can
    block creatures with flying.)"), so Longshot, Arasta, The Dawning Archaic
    and Rendmaw itself were all tagged as fliers. None of them fly.
  * TOKEN-MAKING TEXT contains it too — Rendmaw makes Birds with flying and
    Bitterblossom makes Faeries with flying, but neither card flies.
  * CONDITIONAL grants are in the text and NOT in the keywords array, so they
    must be modelled per-card rather than tagged. See CONDITIONAL below.

Scryfall's `keywords` array carries only what the card unconditionally has,
which is precisely the question this script is asking.

REACH IS DELIBERATELY NOT COLLECTED. Reach is a blocking ability, and this
engine never blocks with your creatures — the opponents' capacity to block
fliers is the abstract `flier_block_share`. Your creatures' reach is inert.

INDESTRUCTIBLE, added 2026-09-06, for exactly the reason above
--------------------------------------------------------------
`Card.indestructible` has existed since 2026-09-04, priced by `destroy_share`,
and was INERT: no card in any committed list carried it, only the Heliod
candidate, by hand. Fixing Erebos, Bleak-Hearted made it live for the first
time — and hand-setting one card is precisely the partial-tag bias this script
exists to prevent. Checked against Scryfall, the four lists hold THREE
statically indestructible cards, and two of them are ones nobody would think of:

    Erebos, Bleak-Hearted   rendmaw
    Darksteel Citadel       tivit    (a LAND, so `L()` needs the tag too)
    Darkmoss Bridge         tivit    (a LAND)

The two lands are provably inert today — `spot_removal` and `ae_removal` both
exclude `is_land`, so a land is never a removal target — but "inert today" is
what `Card.indestructible` itself was, and the point of generating the set is
that the next card added cannot be missed. `audit_cards.py` verifies it.

NOT COLLECTED, because they are not static and a tag would be a lie:

  * GRANTED until end of turn — Boros Charm, Heroic Intervention, Dawn's Truce,
    Plaza of Heroes. Heroic Intervention is already modelled as `hold_up_rate`.
  * CONDITIONAL — Voice of the Blessed has indestructible only with TEN or more
    +1/+1 counters (its flying needs four, which is why it is in CONDITIONAL
    below). Ten is reachable in the Karlov list and is NOT modelled.

SUBTYPES, added 2026-09-10, for the third time the same reason
--------------------------------------------------------------
`Card.types` holds CARD types (Creature, Land), never creature or land
SUBTYPES — a limitation `edhmc.shilgengar` and `edhmc.azusa` both document. Two
cards in the 2026-09-10 Azusa batch read a subtype and cannot be evaluated
without one:

    Return of the Wildspeaker   "draw cards equal to the greatest power among
                                NON-HUMAN creatures you control"
    Sapling Nursery             "Affinity for FORESTS"

and a third, Nissa, Who Shakes the World, doubles "whenever you tap a FOREST
for mana". Writing those two sets by hand is the failure mode CLAUDE.md names
and KNOWN_ISSUES §0q records four instances of, so they are GENERATED here from
Scryfall's type line with everything else.

READ THE TYPE LINE'S SUBTYPE HALF, NOT THE WHOLE LINE. "Forest" appears in the
name of cards that are not Forests (Forest Bear) and in oracle text constantly;
only the segment after the em dash is the subtype list. Dryad Arbor ("Land
Creature — Forest Dryad") IS a Forest and IS a nontoken creature, which is
exactly the kind of card a hand-written set forgets.

    python -m tools.tag_flying            # print the classification
    python -m tools.tag_flying --write    # regenerate edhmc/decks/_evasion.py
"""
import json
import re
import sys
import urllib.parse
import urllib.request

from edhmc.decks import discover_current_decks

HEADERS = {"User-Agent": "EDHMC/1.0", "Accept": "application/json",
           "Content-Type": "application/json"}
OUT = "edhmc/decks/_evasion.py"

# Creatures whose flying is CONDITIONAL. These cannot be a static tag and are
# implemented in opponents.flying_of() instead. Listed here so the two places
# can be diffed by eye, and so a new conditional flier is not silently missed.
CONDITIONAL = {
    "Serra Ascendant": "flies only at 30+ life",
    "Voice of the Blessed": "flies only with 4+ counters",
    "Dragon's Rage Channeler": "flies only with delirium (4+ card types in yard)",
}

# Creatures whose every keyword is GAINED ON A DIE ROLL, until end of turn
# (§0z325). Scryfall's `keywords` lists each keyword the text names, so the
# sets below would tag them as the card's own; they are stripped from these
# cards before any set is built, and `audit_cards` reads the same names. Each
# is modelled where it is rolled. A name here no list holds raises (§0q).
ROLLED_KEYWORDS = {
    "Celebr-8000": "flying, menace, vigilance, lifelink, indestructible and "
                   "double strike, each until end of turn on a d6 at combat "
                   "(`house.HouseGame.begin_combat`)",
}

# Token subtypes made by the Tivit list that do NOT fly, listed so the absence
# is deliberate rather than forgotten: Soldier (Lieutenants, Vault 11), Rabbit
# (Tempt with Bunnies), Citizen (Master of Ceremonies), Servo (Marionette
# Master). Its Clue, Food and Treasure tokens are not creatures at all.

# Tokens that fly, verified against the text of the card that makes them.
# Kept here rather than at the make_tokens call sites so every evasion claim
# in the project has one home.
FLYING_TOKENS = {
    "Bird",     # Rendmaw: "2/2 black Bird creature token with flying"
    "Faerie",   # Bitterblossom: "1/1 black Faerie Rogue ... with flying"
    "Pegasus",  # Storm Herd: "X 1/1 white Pegasus creature tokens with flying"
    "Angel",    # Emeria's Call: "two 4/4 white Angel Warrior ... with flying"
    "Spirit",   # Benevolent Offering: "three 1/1 white Spirit ... with flying"
                # (shilgengar's Spirits fly too, set on its own constructor)
}


def scryfall_collection(names):
    found = {}
    for i in range(0, len(names), 75):
        body = json.dumps({"identifiers": [{"name": n} for n in names[i:i + 75]]})
        req = urllib.request.Request("https://api.scryfall.com/cards/collection",
                                     data=body.encode(), headers=HEADERS,
                                     method="POST")
        data = json.load(urllib.request.urlopen(req))
        for card in data.get("data", []):
            found[card["name"]] = card
        for miss in data.get("not_found", []):
            # A double-faced card's COMBINED name ("Witch Enchanter //
            # Witch-Blessed Meadow") is not a valid `name` identifier. Falling
            # through silently would leave it untagged, which is the exact
            # partial-tag bias this script exists to avoid.
            card = named(miss.get("name"))
            if card is None:
                print(f"  NOT FOUND: {miss}", file=sys.stderr)
            else:
                found[miss["name"]] = card
    # The other half of the same trap (§0z151): a double-faced card asked for
    # by its FRONT name ("Darkbore Pathway") comes back under the combined
    # one, so every `n in everything` test missed it and it was in no
    # generated set at all. Key each card by the name it was asked for too.
    for card in list(found.values()):
        front = card["name"].split(" // ")[0]
        if front in names and front not in found:
            found[front] = card
    return found


def subtypes(card):
    """The SUBTYPE half of a type line, as a set.

    "Legendary Creature — Human Monk" -> {"Human", "Monk"}. Scryfall uses an em
    dash; a double-faced card has no top-level type line, so its faces are
    walked and merged. Anything before the dash is a card type or a supertype
    and is deliberately dropped -- matching on the whole line is how "Forest"
    matches Forest Bear and how "Human" matches "Human Soldier tokens" in
    oracle text.
    """
    # The FACES when there are any: the combined line ("Creature — Djinn Monk
    # // Land") puts "//" and the back face's card type in the subtype half.
    faces = card.get("card_faces", []) or []
    lines = ([face.get("type_line") or "" for face in faces] if faces
             else [card.get("type_line") or ""])
    out = set()
    for line in lines:
        if "—" in line:
            out |= set(line.split("—", 1)[1].split())
    return out


def own_keyword(card, *kws) -> bool:
    """True if one of `kws` is on one of the card's OWN keyword lines (§0z322).

    A keyword line is a line of a face's oracle text, reminder text stripped,
    that is nothing but comma-separated keywords from the card's `keywords`
    array: "Flying, trample", "Reach, trample", "Trample", "Ward {2}". It is
    ANY line, not only the first -- a Saga creature prints its reminder and
    chapters first and its keywords last (Summon: Titan ends "Reach,
    trample"). The keyword must be a whole item, so "Hexproof from black" is
    not "Hexproof". A grant ("another target creature you control gains
    trample") is a sentence, never a keyword line, so it is not read here.
    """
    known = [k.lower() for k in card.get("keywords", [])]
    want = {k.lower() for k in kws}
    faces = card.get("card_faces") or [card]
    for face in faces:
        text = re.sub(r"\([^)]*\)", "", face.get("oracle_text") or "")
        for line in text.split("\n"):
            items = [i.strip().rstrip(".").lower() for i in line.split(",")]
            if not items or not all(
                    any(i == k or i.startswith(k + " ") or i.startswith(k + "—")
                        for k in known) for i in items):
                continue
            if want & set(items):
                return True
    return False


ROMAN = {"I": 1, "V": 5, "X": 10}


def roman(numeral: str) -> int:
    """A chapter symbol's numeral (714.2a) as an int: I..X, subtractive."""
    vals = [ROMAN[ch] for ch in numeral]
    return sum(-v if i + 1 < len(vals) and v < vals[i + 1] else v
               for i, v in enumerate(vals))


def named(name):
    url = ("https://api.scryfall.com/cards/named?fuzzy="
           + urllib.parse.quote(name))
    try:
        return json.load(urllib.request.urlopen(
            urllib.request.Request(url, headers=HEADERS)))
    except Exception:
        return None


BASIC_TYPES = ("Plains", "Island", "Swamp", "Mountain", "Forest")
_TYPE = r"(Plains|Island|Swamp|Mountain|Forest)"
_COLOURS = {"W", "U", "B", "R", "G"}


def land_oracle(card) -> str:
    """The FRONT face's text: a modal or transforming land enters as its
    front face, and the back's text is not a rule about how it enters."""
    if card.get("oracle_text") is not None:
        return card["oracle_text"]
    faces = card.get("card_faces") or [{}]
    return faces[0].get("oracle_text") or ""


def classify_land(text: str) -> dict:
    """What a land's ORACLE TEXT says about entering, tapping and life, as
    data (§0z115). Each key is one rule the engines read from
    `edhmc.lands`; a land with none of them returns {}.

      etb       how it enters: ("tapped",), ("shock",), ("fast",), ("slow",),
                ("battle",), ("bond",), ("check", types), ("reveal", types),
                ("count", type, n)
      pain      (life, colours, always): a mana ability that hurts -- the
                painlands only for a colour, the horizon lands on every tap
      fetch     (life, types, mode): "{T}, [Pay 1 life,] Sacrifice: search
                ... put it onto the battlefield[ tapped]"; types () = any
                basic; mode "untapped" / "tapped" / "untap4" (Fabled Passage)
      karoo     True: "return a land you control to its owner's hand"
      only_if   ("control", type) or ("lands", n): a mana ability that works
                only under a condition (Tainted Field, Temple of the False God)

    RAISES on enters-tapped text it cannot read. A rule guessed from a near
    miss is the partial-tag bias this generator exists to prevent (§0z29);
    an unread rule stops the generator instead."""
    out: dict = {}
    t = " ".join(text.split())
    low = t.lower()
    m = re.search(r"enters tapped unless you control an? " + _TYPE
                  + r"(?: or an? " + _TYPE + r")?\.", t)
    if m:
        out["etb"] = ("check", tuple(x for x in m.groups() if x))
    elif "unless you control two or fewer other lands" in low:
        out["etb"] = ("fast",)
    elif "unless you control two or more other lands" in low:
        out["etb"] = ("slow",)
    elif "unless you control two or more basic lands" in low:
        out["etb"] = ("battle",)
    elif "unless you have two or more opponents" in low:
        out["etb"] = ("bond",)
    elif (m := re.search(r"unless you control (\w+) or more other "
                         + _TYPE + r"s\.", t)):
        n = {"two": 2, "three": 3, "four": 4}[m.group(1)]
        out["etb"] = ("count", m.group(2), n)
    elif (m := re.search(r"you may reveal an? " + _TYPE + r" or " + _TYPE
                         + r" card from your hand\. If you don't, this land "
                         r"enters tapped", t)):
        out["etb"] = ("reveal", m.groups())
    elif "you may pay 2 life. if you don't, it enters tapped" in low:
        out["etb"] = ("shock",)
    elif re.search(r"(?:^|[.)] )this land enters tapped\.", low):
        out["etb"] = ("tapped",)
    elif "enters tapped" in low and "onto the battlefield tapped" not in low:
        raise ValueError(f"unread enters-tapped rule: {t!r}")
    m = re.search(r"\{T\}: Add ([^.]*)\. This land deals (\d) damage to you",
                  t)
    if m:
        # A painless "{T}: Add {C}." beside it makes the pain a price of the
        # COLOURS (a painland); with no such mode every tap hurts (Ancient
        # Tomb, whose only ability is the painful one).
        painless = re.search(r"(?:^|\. )\{T\}: Add \{C\}\.", t) is not None
        out["pain"] = (int(m.group(2)),
                       tuple(sorted(set(re.findall(r"\{([WUBRG])\}",
                                                   m.group(1))))),
                       not painless)
    m = re.search(r"\{T\}, Pay (\d) life: Add ([^.]*)\.", t)
    if m:
        out["pain"] = (int(m.group(1)),
                       tuple(sorted(set(re.findall(r"\{([WUBRG])\}",
                                                   m.group(2))))), True)
    m = re.search(r"\{T\}, (?:Pay (\d) life, )?Sacrifice this land: Search "
                  r"your library for (a basic land card|an? " + _TYPE
                  + r" or " + _TYPE + r" card), put it onto the battlefield"
                  r"( tapped)?", t)
    if m:
        types = () if m.group(2).startswith("a basic") else \
            (m.group(3), m.group(4))
        mode = "tapped" if m.group(5) else "untapped"
        if "if you control four or more lands, untap that land" in low:
            mode = "untap4"
        out["fetch"] = (int(m.group(1) or 0), types, mode)
    if "return a land you control to its owner's hand" in low:
        out["karoo"] = True
    # A condition on a MANA ability only -- Cryptic Caves' "Activate only if
    # you control five or more lands" is on its sacrifice ability and is not
    # a rule about its mana. The gated colours are carried: Tainted Field
    # loses {W}/{B} without a Swamp and keeps its {C}.
    m = re.search(r"\{T\}: Add ([^.]*)\. Activate only if you control an? "
                  + _TYPE + r"\.", t)
    if m:
        out["only_if"] = ("control", m.group(2),
                          tuple(sorted(set(re.findall(r"\{([WUBRGC])\}",
                                                      m.group(1))))))
    m = re.search(r"\{T\}: Add ([^.]*)\. Activate only if you control "
                  r"(\w+) or more lands\.", t)
    if m:
        out["only_if"] = ("lands", {"five": 5, "four": 4, "three": 3,
                                    "seven": 7}[m.group(2)],
                          tuple(sorted(set(re.findall(r"\{([WUBRGC])\}",
                                                      m.group(1))))))
    return out


_PIP = re.compile(r"\{([^}]+)\}")


def no_max_hand_size(name: str, oracle: str) -> bool:
    """True if `oracle` says "You have no maximum hand size." (CR 402.2),
    False if it says nothing about the maximum, and RAISES on any other text
    about it -- "increased by", "reduced by", "is N" -- so a hand size this
    repo cannot read is a flagged gap, never a silent seven (§0z171).
    Reminder text is stripped first: Ultima's "discards down to their maximum
    hand size" explains End the turn and is not a static."""
    text = re.sub(r"\([^)]*\)", "", oracle).lower()
    if "maximum hand size" not in text:
        return False
    if re.search(r"^you have no maximum hand size\.$", text, re.M):
        return True
    raise ValueError(f"{name}: maximum hand size text this generator "
                     f"cannot read: {text!r} (§0z171)")


def flashback_cost(text: str):
    """The cost on a card's own "Flashback {..}" line, as a C() cost dict, or
    None when the card has no such line (it only GRANTS flashback). Raises on
    a flashback cost this cannot read -- hybrid, X, Phyrexian, or a non-mana
    cost -- because a misread cost would be a cast at the wrong price, and an
    unread one a card that silently has no flashback (classify_land's rule).
    """
    m = re.search(r"^Flashback(?:\s|—)(.*)$", text, re.M)
    if m is None:
        return None
    rest = m.group(1).split("(")[0].strip()
    if not re.fullmatch(r"(\{[^}]+\})+", rest):
        raise ValueError(f"tag_flying: unreadable flashback cost {rest!r}")
    cost = {}
    for pip in _PIP.findall(rest):
        if pip.isdigit():
            cost["gen"] = cost.get("gen", 0) + int(pip)
        elif pip in ("W", "U", "B", "R", "G", "C"):
            cost[pip] = cost.get(pip, 0) + 1
        else:
            raise ValueError(f"tag_flying: unreadable flashback pip {{{pip}}}")
    return cost


def current_cards(decks=None):
    """(creatures, everything) -- every Card the current deck modules
    construct, deck members and module-level candidates alike.

    Factored out of main() on 2026-09-17 so `check_docs` can ask the same
    question WITHOUT Scryfall: is every card here in `_evasion.SCANNED`? If
    not, a card was added and this generator was not re-run -- which is how
    Bloodthirsty Conqueror was measured as a ground creature (§0z29).
    """
    decks = decks if decks is not None else discover_current_decks()
    creatures = {}
    everything = {}          # indestructible is not a creature-only keyword
    for mod in decks.values():
        deck, cmd = mod.build()
        for c in list(deck) + [cmd]:
            everything[c.name] = c
            if c.is_creature and not c.is_land:
                creatures[c.name] = c
        # CANDIDATES TOO. `flying=name in FLYING` is evaluated at import, so a
        # candidate that is not in this set is constructed as a GROUND
        # creature and candidates.py measures it as one. Found 2026-09-05:
        # Goldspan Dragon (4/4 flying haste) and Caldera Pyremaw (3/3 flying)
        # were both scored with no evasion. Walking only build() is the same
        # class of bug as the SCRIPTED_* sets — the deck moved and the
        # generated data did not.
        for attr in dir(mod):
            if not attr.isupper():
                continue
            v = getattr(mod, attr)
            if type(v).__name__ != "Card":
                continue
            everything.setdefault(v.name, v)
            if v.is_creature and not v.is_land:
                creatures.setdefault(v.name, v)
    return creatures, everything


# Who gets the token: a player who is not you. "You and that player each
# create" and a tempting offer's "each opponent may draw a card and create"
# count; "for each opponent who does, you ... create" is yours.
POD_TOKEN = re.compile(
    r"\b(?:its controller|that (?:player|creature's controller)|target "
    r"opponent|each opponent)\b(?: may| each)?(?: draw a card and)? creates? "
    r"(a|an|two|three|four) (?:legendary )?(?:(\d+)/(\d+)|token that's a copy)"
    r"([^.]*)")
POD_TOKEN_COPY = "token that's a copy"
NUMBER = {"a": 1, "an": 1, "two": 2, "three": 3, "four": 4}


def pod_token_row(name, card):
    """(how many, power, toughness, flying, creature type) of the token
    `card` creates under an opponent's control, or None (§0z347). On a die
    table ("1—9 | Its controller creates ...", Contraband Livestock) it is
    one row per line, each behind the highest result of its line. A token
    with no printed size (a copy: Bramble Sovereign, whose "that creature" is
    yours when you are the one who pays) is None. Raises on another creature
    token an opponent gets that this cannot read."""
    text = " ".join(f.get("oracle_text") or "" for f in
                    (card.get("card_faces") or [card])).replace("\n", " ")
    low = re.sub(r"\([^)]*\)", "", text).lower()
    rows = []
    for m in POD_TOKEN.finditer(low):
        if POD_TOKEN_COPY in m.group(0):
            continue
        kind = re.search(r"((?:[a-z]+ )+?)(?:artifact )?creature tokens?",
                         m.group(4))
        if kind is None:
            raise SystemExit(f"tag_flying: cannot read {name!r}'s pod token: "
                             f"{m.group(0)!r}")
        row = (NUMBER[m.group(1)], int(m.group(2)), int(m.group(3)),
               "with flying" in m.group(4),
               kind.group(1).split()[-1].capitalize())
        line = re.search(r"(?:\d+—)?(\d+) \| $", low[:m.start()])
        rows.append((int(line.group(1)), row) if line else row)
    if rows and all(len(r) == 2 for r in rows):
        return tuple(rows)
    if len(rows) > 1:
        raise SystemExit(f"tag_flying: {name!r} gives the pod two kinds of "
                         f"token: {rows}")
    if not rows:
        # "Each player creates": Rendmaw's goaded Birds, which are theirs
        # already (`Opponent.goaded_birds`).
        loose = re.search(r"(?:controller|opponents?|(?<!each )player)s?\b[^.,]{0,40}? "
                          r"creates? [^.]*\d+/\d+[^.]*creature token", low)
        if loose is not None and "you create" not in loose.group(0):
            raise SystemExit(f"tag_flying: cannot read {name!r}'s pod token: "
                             f"{loose.group(0)!r}")
        return None
    return rows[0]


def main():
    # DISCOVERED, not named by hand: see edhmc.decks.discover_current_decks.
    # A newly added "<name>_v1.py" with a build() is tagged the first time
    # this runs, with no edit here — the same fix `audit_cards.py` got, for
    # the same reason: this file's own history is the SCRIPTED_* class of bug.
    decks = discover_current_decks()
    creatures, everything = current_cards(decks)

    cards = scryfall_collection(sorted(everything))
    stale = set(ROLLED_KEYWORDS) - set(everything)
    if stale:
        raise SystemExit(f"tools/tag_flying.py: ROLLED_KEYWORDS names "
                         f"{sorted(stale)}, in no list (§0q).")
    for n in ROLLED_KEYWORDS:
        if n in cards:
            cards[n] = dict(cards[n], keywords=[])
    flying = {n for n, c in cards.items()
              if n in creatures and "Flying" in c.get("keywords", [])}
    # Restricted to PERMANENTS, for the same reason `flying` is restricted to
    # creatures: Scryfall's `keywords` array does not distinguish "this card
    # has indestructible" from "this card GRANTS indestructible to something
    # else". Found 2026-09-07 adding the Azusa deck: Sylvan Awakening ("lands
    # you control become ... indestructible ...") is a Sorcery -- it can never
    # be a Permanent on a battlefield for `opponents.destroy()` to check, so
    # tagging it was harmless in practice, but it was still a false claim
    # about the card and exactly the "a tag would be a lie" trap this
    # generator exists to avoid.
    # MENACE, 2026-09-26 (§0z61): "can't be blocked except by two or more
    # creatures". Creatures only, for flying's reason: a card that GRANTS
    # menace (Edgar's "he gains menace") carries the keyword too, and that is
    # conditional, so it is not a tag.
    menace = {n for n, c in cards.items()
              if n in creatures and "Menace" in c.get("keywords", [])
              and (own_keyword(c, "Menace")
                   or "gains menace" not in (c.get("oracle_text") or "").lower())}
    # TRAMPLE, 2026-09-30 (§0z92): a blocked trampler assigns the damage its
    # blockers cannot absorb to the player. Creatures only and unconditional
    # only, for menace's reason: the keywords array also carries GRANTS
    # ("creatures you control gain trample") and conditions ("has trample as
    # long as"), and neither is a fact about the permanent.
    # §0z322: the grant regex alone dropped every card that has the keyword
    # printed on ITSELF and ALSO grants it -- Summon: Titan's own "Reach,
    # trample" line was lost to chapter III's "another target creature you
    # control gains trample", so `trample_of` read the 7/7 as no trampler.
    # A keyword on the card's own keyword line (`own_keyword`) is now kept
    # whatever else the text grants; the grant regex still drops a card
    # whose only mention is a grant. The same override is on every set
    # below that excludes grants this way (deathtouch, vigilance, hexproof/
    # shroud, first strike, reach, double strike) and on menace above.
    # Not on defender: "loses defender" is a condition on the card's own
    # keyword, which is what that exclusion exists to catch.
    trample = {n for n, c in cards.items()
               if n in creatures and "Trample" in c.get("keywords", [])
               and (own_keyword(c, "Trample")
                    or not re.search(r"(gains?|have|has) trample",
                                     (c.get("oracle_text") or "").lower()))}
    # DEATHTOUCH, 2026-10-13 (item 24, §0z132): under `pod_bodies` a blocker
    # an attacker with deathtouch damages dies, whatever its toughness.
    # Trample's rule exactly: creatures, unconditional, grants excluded
    # (Ohran Frostfang's "attacking creatures you control have deathtouch" is
    # read by name in `opponents.deathtouch_of`, not tagged).
    deathtouch = {n for n, c in cards.items()
                  if n in creatures and "Deathtouch" in c.get("keywords", [])
                  and (own_keyword(c, "Deathtouch")
                       or not re.search(r"(gains?|have|has) deathtouch",
                                        (c.get("oracle_text") or "").lower()))}
    indestructible = {n for n, c in cards.items()
                      if "Indestructible" in c.get("keywords", [])
                      and n in everything and everything[n].is_permanent}
    # SUBTYPES. Restricted to the card types that can carry them here: a Human
    # is a creature and a Forest is a land, and nothing else in these lists
    # reads either. Dryad Arbor satisfies both halves of "land" and "creature"
    # and lands in FOREST only, which is correct -- it is a Forest Dryad, not a
    # Human.
    humans = {n for n, c in cards.items()
              if n in creatures and "Human" in subtypes(c)}
    forests = {n for n, c in cards.items()
               if n in everything and everything[n].is_land
               and "Forest" in subtypes(c)}
    # PLAINS, 2026-10-01, with the trostani deck: its fetchlands say "search
    # your library for a Forest or Plains CARD" and Fortified Village reveals
    # "a Forest or Plains card" -- a dual whose type line says Plains is one
    # (Temple Garden, Canopy Vista), a Command Tower is not. FOREST's rule.
    plains = {n for n, c in cards.items()
              if n in everything and everything[n].is_land
              and "Plains" in subtypes(c)}
    # LEGENDARY, 2026-10-01, with the trostani deck: a token COPY of a
    # legendary permanent puts two of one name on the battlefield and the
    # legend rule (704.5j) takes one. Bramble Sovereign, populate and Mimic
    # Vat can all make such a copy, so the engine has to know which names are
    # legendary. The SUPERTYPE half of the type line -- the half `subtypes`
    # drops -- and every card type, since a legendary land or artifact
    # (Yavimaya Hollow, Alhammarret's Archive) obeys the same rule.
    legendary = {n for n, c in cards.items()
                 if n in everything and any(
                     "Legendary" in (line.split("—", 1)[0])
                     for line in [c.get("type_line") or ""] + [
                         f.get("type_line") or ""
                         for f in c.get("card_faces", []) or []])}
    # ELF_ELEMENTAL is NOT restricted to creatures, unlike HUMAN. Nissa,
    # Resurgent Animist reveals until it reveals "an Elf or Elemental CARD",
    # and a card carries its subtypes in every zone -- a tribal or enchantment
    # card with the subtype would count. Nothing in these lists is one today;
    # restricting the set to creatures would make that a silent assumption
    # instead of a fact about the lists.
    elf_elemental = {n for n, c in cards.items()
                     if n in everything and ({"Elf", "Elemental"} & subtypes(c))}
    # PLANT, 2026-10-03 (§0z101): Avenger of Zendikar pumps "each PLANT
    # creature you control", and Bristly Bill, Spine Sower is a Plant Druid --
    # so a card, not only Avenger's own tokens, can be one. Creatures only:
    # the clause says "Plant creature".
    plants = {n for n, c in cards.items()
              if n in creatures and "Plant" in subtypes(c)}
    # ANGEL and CLERIC, 2026-10-07 (§0z117): shilgengar's tribal payoffs read
    # them, and its hand-typed tags had Avacyn, Angel of Hope and Angel of
    # Suffering as non-Angels and Bishop of Wings as no Cleric (§0z116 item 4).
    # Creatures only: every payoff says "Angel creature" or reads a creature.
    angels = {n for n, c in cards.items()
              if n in creatures and "Angel" in subtypes(c)}
    clerics = {n for n, c in cards.items()
               if n in creatures and "Cleric" in subtypes(c)}

    # LANDS, 2026-10-06 (§0z115): each land's basic land types and the rules
    # its own text states about entering, tapping and life -- read from
    # Scryfall like every set above, never tagged by hand. `edhmc.lands`
    # reads both, for every engine that plays lands through it.
    land_types = {n: tuple(t for t in BASIC_TYPES if t in subtypes(c))
                  for n, c in cards.items()
                  if n in everything and everything[n].is_land
                  and set(BASIC_TYPES) & subtypes(c)}
    # FLASHBACK, 2026-10-09: "You may cast this card from your graveyard for
    # its flashback cost. Then exile it." (702.34a.) The keyword says the card
    # HAS it -- a GRANT (Past in Flames' "gains flashback") carries the
    # keyword too, so the cost is read from the card's own "Flashback {..}"
    # line and a card whose line is not a mana cost raises rather than
    # becoming a free cast. Lorehold is the only reader (`lorehold.
    # flashback_options`); every other engine ignores the table.
    flashback = {}
    for n, c in cards.items():
        if n in everything and "Flashback" in c.get("keywords", []):
            cost = flashback_cost(c.get("oracle_text") or "")
            if cost is not None:
                flashback[n] = cost

    # REBOUND, 2026-10-09 (702.88a): "If you cast this spell from your hand,
    # exile it as it resolves. At the beginning of your next upkeep, you may
    # cast this card from exile without paying its mana cost." The keyword is
    # the whole rule -- there is no cost to read -- so the set is the keyword.
    # Lorehold is the only reader (`lorehold.resolve_spell`).
    rebound = {n for n, c in cards.items()
               if n in everything and "Rebound" in c.get("keywords", [])}

    # INSECT_SPIDER, 2026-10-10 (§0z125): The Swarmweaver's delirium pumps
    # "Insects and Spiders you control". Creatures only -- the clause reads
    # creatures on the battlefield -- and from the type line, never by hand.
    # Tokens are named by their subtype ("Insect token") and read by name.
    insect_spider = {n for n, c in cards.items()
                     if n in creatures and ({"Insect", "Spider"} & subtypes(c))}
    # DEFENDER, 2026-10-10 (§0z125): "can't attack" (702.3b). Fire Navy
    # Trebuchet is a Wall with defender; rendmaw's `combat` reads this, and an
    # engine that does not is blind to the keyword. Unconditional only, for
    # menace's reason: "loses defender" (Manor Gargoyle) is a condition.
    defender = {n for n, c in cards.items()
                if n in creatures and "Defender" in c.get("keywords", [])
                and "loses defender" not in (c.get("oracle_text") or "").lower()}
    # VIGILANCE, 2026-11-08 (§0z186): "Attacking doesn't cause this creature
    # to tap" (702.20b), read by `opponents.vigilant` now that a tapped
    # creature cannot block on the pod's turns. Trample's rule exactly:
    # creatures, unconditional, grants excluded -- Glacier Godmaw's "gain
    # vigilance and haste until end of turn" and Voice of the Blessed's "as
    # long as ... it has flying and vigilance" are read by their engines.
    vigilance = {n for n, c in cards.items()
                 if n in creatures and "Vigilance" in c.get("keywords", [])
                 and (own_keyword(c, "Vigilance")
                      or not re.search(r"(gains?|have|has)[^.]*vigilance",
                                       (c.get("oracle_text") or "").lower()))}
    # HEXPROOF AND SHROUD, 2026-12-02 (§0z291): "can't be the target of
    # spells or abilities your opponents control" (702.11b) / "of spells or
    # abilities" (702.18a). Read by the pod's spot and artifact-enchantment
    # removal (`opponents.untargetable`). Any permanent's OWN keyword, by
    # vigilance's rule: grants excluded (Lightning Greaves' "Equipped
    # creature has haste and shroud" is `shroud_sources`'; Heroic
    # Intervention's is `PROTECTION`'s), and "hexproof from" is a different
    # keyword (a colour the pod's answers do not have).
    hexproof = {n for n, c in cards.items()
                if n in everything
                and {"Hexproof", "Shroud"} & set(c.get("keywords", []))
                and (own_keyword(c, "Hexproof", "Shroud")
                     or not re.search(r"(gains?|have|has)[^.]*(hexproof|shroud)",
                                      (c.get("oracle_text") or "").lower()))}
    # PROTECTION (§0z355): what the card's own keyword lines name, as the
    # pod's cards are read (`tools.pod_deck_census.guards`). A tribe or
    # another quality is left out: Greensleeves's planeswalkers stay, her
    # Wizards go.
    from tools.pod_deck_census import guards       # it imports this module
    protection = {}
    for n, c in cards.items():
        if n in everything:
            has = sorted(g[4:] for g in guards(c) if g.startswith("pro:"))
            if has:
                protection[n] = has
    # FIRST STRIKE AND DOUBLE STRIKE, 2026-11-13 (§0z198, queue item 44
    # A1): once your attacker can die to a blocker (`attacker_deaths`), a
    # first striker that kills its blocker takes no damage back (510.4).
    # Vigilance's rule exactly: creatures, unconditional, grants excluded
    # (Sunhome's "{2}{R}{W}, {T}: Target creature gains double strike" is an
    # ability of a land, not a fact about a creature).
    first_strike = {n for n, c in cards.items()
                    if n in creatures
                    and "First strike" in c.get("keywords", [])
                    and (own_keyword(c, "First strike")
                         or not re.search(r"(gains?|have|has)[^.]*first strike",
                                          (c.get("oracle_text") or "").lower()))}
    # REACH AND "CAN'T BLOCK", 2026-11-13 (§0z199, queue item 44 A2): once
    # you block the pod's attacks (`you_block`), a creature with reach blocks
    # a flier (702.17b) and one that "can't block" does not (Bloodghast).
    # Reach by vigilance's rule (creatures, unconditional, grants excluded);
    # "can't block" from the oracle text, unconditional -- "this creature
    # can't block" or the card's own name, never "this turn" or "as long as".
    reach = {n for n, c in cards.items()
             if n in creatures and "Reach" in c.get("keywords", [])
             and (own_keyword(c, "Reach")
                  or not re.search(r"(gains?|have|has)[^.]*reach",
                                   (c.get("oracle_text") or "").lower()))}
    cant_block = set()
    for n, c in cards.items():
        if n not in creatures:
            continue
        text = (c.get("oracle_text") or "").lower()
        own = n.split(" // ")[0].split(",")[0].lower()
        for m in re.finditer(r"(this creature|" + re.escape(own)
                             + r") can't block([^.]*)\.", text):
            if "this turn" not in m.group(2) and "as long as" not in m.group(2):
                cant_block.add(n)
    double_strike = {n for n, c in cards.items()
                     if n in creatures
                     and "Double strike" in c.get("keywords", [])
                     and (own_keyword(c, "Double strike")
                          or not re.search(r"(gains?|have|has)[^.]*double strike",
                                           (c.get("oracle_text") or "").lower()))}

    # ATTACK TAXES, 2026-10-14 (§0z138): "Creatures can't attack you unless
    # their controller pays {N} for each creature they control that's
    # attacking you" (Ghostly Prison, Propaganda). name -> N. Read by
    # `opponents.attack_tax_through` under `pod_threats`.
    attack_tax = {}
    for n, c in cards.items():
        m = re.search(r"can't attack you unless their controller pays "
                      r"\{(\d+)\} for each creature",
                      (c.get("oracle_text") or "").lower())
        if m:
            attack_tax[n] = int(m.group(1))

    # WARD, 2026-11-16 (§0z224): a permanent's OWN ward, from the keywords
    # array, its cost from the text: "Ward {N}" -> N (generic mana), "Ward--Pay
    # N life" -> ("life", N). A GRANT ("creatures you control have ward") is
    # not here, as for the evasion keywords. A ward cost this repo cannot read
    # RAISES: a flagged gap, never a silent zero. Read by `opponents.ward_of`.
    ward = {}
    for n, c in cards.items():
        if n not in everything or "Ward" not in c.get("keywords", []):
            continue
        text = land_oracle(c)
        m = re.search(r"(?:^|, )ward \{(\d+)\}", text, re.M | re.I)
        if m:
            ward[n] = int(m.group(1))
            continue
        m = re.search(r"(?:^|, )ward\u2014pay (\d+) life", text, re.M | re.I)
        if m:
            ward[n] = ("life", int(m.group(1)))
            continue
        if re.search(r"(have|has|gains?) ward", text.lower()):
            continue                          # a grant, not its own ward
        raise SystemExit(f"tag_flying: cannot read {n!r}'s ward: {text!r}")

    # UNCOUNTERABLE, 2026-10-22 (§0z151): the card's OWN "This spell can't be
    # countered.", or split second, under which nobody may cast an answer
    # (702.61a, §0z345). Read by `opponents.uncounterable`. A GRANT is not here --
    # Hexing Squelcher's "Spells you control can't be countered" and Cavern
    # of Souls' mana are a permanent's statics, read by name there.
    uncounterable = {n for n, c in cards.items() if n in everything
                     and re.search(r"^this spell can't be countered\.|^split second",
                                   land_oracle(c).lower(), re.M)}

    # NO MAXIMUM HAND SIZE, 2026-11-04 (§0z171): "You have no maximum hand
    # size." (CR 402.2) -- Reliquary Tower, Library of Leng. Read by
    # `engine.max_hand_size`, which the cleanup step asks (CR 514.1). Reminder
    # text is stripped first (Ultima's "discards down to their maximum hand
    # size" explains End the turn, it is not a static), and ANY other text
    # about the maximum -- "increased by", "reduced by", "is N" -- RAISES:
    # a hand size this repo cannot read is a flagged gap, never a silent 7.
    no_max_hand = {n for n, c in cards.items()
                   if n in everything and no_max_hand_size(n, land_oracle(c))}

    # CREATURE SUBTYPES, 2026-10-22 (§0z151): Cavern of Souls names a creature
    # type, and `opponents.cavern_covers` asks whether a creature spell shares
    # one with the commander. From the type line, never by hand (§0z4). A
    # changeling has every type and no subtype list says so: it raises, so
    # the first one forces a rule rather than reading as typeless.
    creature_subtypes = {n: tuple(sorted(subtypes(c)))
                         for n, c in cards.items() if n in creatures}
    changelings = sorted(n for n in creature_subtypes
                         if "Changeling" in cards[n].get("keywords", []))
    if changelings:
        raise SystemExit(f"tag_flying: changeling creature(s) {changelings}: "
                         "CREATURE_SUBTYPES cannot say 'every type'; give "
                         "opponents.cavern_covers a rule first")

    # LAND SUBTYPES, 2026-11-17 (§0z226): a land's subtypes from its type
    # line (Plains, Island, ...), for landcycling's "search your library for a
    # Plains card". Read by `engine.cycle_step`.
    land_subtypes = {n: tuple(sorted(subtypes(c))) for n, c in cards.items()
                     if n in everything and everything[n].is_land
                     and subtypes(c)}

    # CYCLING, 2026-11-17 (§0z226; 702.29): name -> (kind, cost). kind None
    # is plain cycling (draw a card); a land subtype ("Plains") or "basic
    # land" is landcycling (702.29e: search for that card). The cost from the
    # text, {N} generic and {W}{U}{B}{R}{G}{C}; any cost this repo cannot
    # read RAISES -- a flagged gap, never a silent free cycle.
    cycling = {}
    for n, c in cards.items():
        if n not in everything or not any(
                k.endswith("cycling") or k == "Cycling"
                for k in c.get("keywords", [])):
            continue
        for m in re.finditer(r"^(?:(\w[\w ]*?))?cycling (\{[^ (]+\})",
                             land_oracle(c), re.M | re.I):
            prefix = (m.group(1) or "").strip()
            cost = {}
            for sym in re.findall(r"\{([^}]+)\}", m.group(2)):
                if sym.isdigit():
                    cost["gen"] = cost.get("gen", 0) + int(sym)
                elif sym in ("W", "U", "B", "R", "G", "C"):
                    cost[sym] = cost.get(sym, 0) + 1
                else:
                    raise SystemExit(f"tag_flying: cannot read {n!r}'s "
                                     f"cycling cost {m.group(2)!r}")
            if prefix == "":
                kind = None
            elif prefix.lower() == "basic land":
                kind = "basic land"
            elif re.fullmatch(r"[A-Z][a-z]+", prefix):
                kind = prefix                  # a land type: Plainscycling
            else:
                raise SystemExit(f"tag_flying: cannot read {n!r}'s "
                                 f"{prefix!r}cycling")
            cycling[n] = (kind, cost)
        if n not in cycling:
            raise SystemExit(f"tag_flying: {n!r} has a cycling keyword and "
                             f"no cycling cost this repo can read")

    # SAGAS, 2026-12-01 (§0z286; CR 714): name -> (read_ahead, ((chapter,
    # text), ...)). The FRONT face, the one that is cast: a Saga is a
    # subtype, so it is data from the type line, never a tag typed in a deck
    # module (§0z4). Each chapter line "I, II — text" gives the same text to
    # each numeral (714.2c); an ability word ("I — Lunge — ...") stays in the
    # text. A Saga whose chapters this cannot read RAISES -- a flagged gap,
    # never a Saga with no chapters (714.2d would make it final at 0).
    sagas = {}
    for n, c in cards.items():
        face = (c.get("card_faces") or [c])[0]
        line = face.get("type_line") or ""
        if n not in everything or "—" not in line \
                or "Saga" not in line.split("—", 1)[1].split():
            continue
        text = face.get("oracle_text") or ""
        chapters = {}
        for m in re.finditer(r"^([IVX]+(?:, [IVX]+)*) — (.+)$", text, re.M):
            for numeral in m.group(1).split(", "):
                chapters[roman(numeral)] = m.group(2).strip()
        if not chapters:
            raise SystemExit(f"tag_flying: {n!r} is a Saga and no chapter "
                             f"line of its text could be read")
        read_ahead = "Read ahead" in c.get("keywords", []) or bool(
            re.search(r"^Read ahead\b", text, re.M))
        sagas[n] = (read_ahead, tuple(sorted(chapters.items())))

    # SPELL LIFE LOSS, 2026-10-22 (§0z151): an instant or sorcery whose own
    # text says "You lose N life." (Anguished Unmaking) -> N. The front face
    # only: a modal card cast as its back face is a land. Read by
    # `opponents.countered` on the cast that resolves; an ADDITIONAL COST
    # ("pay X life", Toxic Deluge) is not here, it is paid where X is known.
    spell_life_loss = {}
    for n, c in cards.items():
        face = (c.get("card_faces") or [c])[0]
        if n in everything and re.search(r"\b(Instant|Sorcery)\b",
                                         face.get("type_line") or ""):
            m = re.search(r"\byou lose (\d+) life\.",
                          (face.get("oracle_text") or "").lower())
            if m:
                spell_life_loss[n] = int(m.group(1))

    # POD TOKENS (§0z347): the creature token your card creates under an
    # OPPONENT's control. Read by `opponents.pod_tokens_given`.
    pod_tokens = {n: row for n, c in cards.items() if n in everything
                  for row in [pod_token_row(n, c)] if row is not None}

    # MODAL LANDS, 2026-10-22 (§0z151): a modal double-faced card with a land
    # on BOTH faces (the Pathways). You choose one face as you play it and it
    # taps for that face's colour only; Scryfall's `produced_mana` lists both,
    # which is how the module came to carry both. Read by `engine.enter_land`.
    modal_lands = {n for n, c in cards.items()
                   if n in everything and everything[n].is_land
                   and c.get("layout") == "modal_dfc"
                   and all("Land" in (f.get("type_line") or "")
                           for f in c.get("card_faces") or [{}])}

    land_rules = {}
    for n, c in cards.items():
        if n in everything and everything[n].is_land:
            rule = classify_land(land_oracle(c))
            if rule:
                land_rules[n] = rule

    print(f"{len(cards)}/{len(everything)} cards resolved "
          f"({len(creatures)} of them creatures)\n")
    print(f"UNCONDITIONAL FLYING ({len(flying)}):")
    for n in sorted(flying):
        print(f"    {n}")
    print(f"\nUNCONDITIONAL MENACE ({len(menace)}):")
    for n in sorted(menace):
        print(f"    {n}")
    print(f"\nUNCONDITIONAL TRAMPLE ({len(trample)}):")
    for n in sorted(trample):
        print(f"    {n}")
    print(f"\nUNCONDITIONAL DEATHTOUCH ({len(deathtouch)}):")
    for n in sorted(deathtouch):
        print(f"    {n}")
    print(f"\nCONDITIONAL — handled in opponents.flying_of(), not tagged:")
    for n, why in sorted(CONDITIONAL.items()):
        seen = "in deck" if n in creatures else "NOT IN ANY DECK"
        print(f"    {n:26} {why}   [{seen}]")
    print(f"\nUNCONDITIONAL INDESTRUCTIBLE ({len(indestructible)}), all card "
          f"types:")
    for n in sorted(indestructible):
        c = everything[n]
        print(f"    {n:26} {'LAND' if c.is_land else ''}")
    granted = {n for n, c in cards.items()
               if n not in indestructible
               and "indestructible" in (c.get("oracle_text") or "").lower()}
    if granted:
        print("\nGRANTS or CONDITIONS indestructible in its text — correctly "
              "NOT tagged\n(a tag would claim the permanent always has it):")
        for n in sorted(granted):
            print(f"    {n}")
    print(f"\nHUMAN ({len(humans)}) — Return of the Wildspeaker reads the "
          f"complement of this set:")
    for n in sorted(humans):
        print(f"    {n}")
    print(f"\nFOREST ({len(forests)}) — Sapling Nursery's affinity and Nissa, "
          f"Who Shakes the World\ncount these; a nonbasic that is not a Forest "
          f"is not one, however green it looks:")
    for n in sorted(forests):
        print(f"    {n}")
    print(f"\nPLAINS ({len(plains)}) — a fetchland's or Fortified Village's "
          f"'Plains card':")
    for n in sorted(plains):
        print(f"    {n}")
    print(f"\nLEGENDARY ({len(legendary)}) — the legend rule on a token copy:")
    for n in sorted(legendary):
        print(f"    {n}")
    print(f"\nELF or ELEMENTAL ({len(elf_elemental)}) — what Nissa, Resurgent "
          f"Animist can reveal.\nThe hit RATE is the card, so a name missing "
          f"here is a whiff that should have been a card:")
    for n in sorted(elf_elemental):
        print(f"    {n:34} {' '.join(sorted({'Elf', 'Elemental'} & subtypes(cards[n])))}")

    print(f"\nPLANT ({len(plants)}) — Avenger of Zendikar's landfall pumps "
          f"these as well as its tokens:")
    for n in sorted(plants):
        print(f"    {n}")

    print(f"\nFLASHBACK ({len(flashback)}) -- the card's own flashback cost:")
    for n in sorted(flashback):
        print(f"    {n:42} {flashback[n]}")

    print(f"\nREBOUND ({len(rebound)}) -- cast from hand, exiled, recast free "
          f"next upkeep:")
    for n in sorted(rebound):
        print(f"    {n}")

    print(f"\nINSECT or SPIDER ({len(insect_spider)}) -- The Swarmweaver's "
          f"delirium pumps these:")
    for n in sorted(insect_spider):
        print(f"    {n}")

    print(f"\nDEFENDER ({len(defender)}) -- can't attack:")
    for n in sorted(defender):
        print(f"    {n}")

    print(f"\nHEXPROOF ({len(hexproof)}) -- the pod's removal cannot target:")
    for n in sorted(hexproof):
        print(f"    {n}")
    print(f"\nVIGILANCE ({len(vigilance)}) -- attacks without tapping:")
    for n in sorted(vigilance):
        print(f"    {n}")

    print(f"\nFIRST STRIKE ({len(first_strike)}):")
    for n in sorted(first_strike):
        print(f"    {n}")

    print(f"\nREACH ({len(reach)}):")
    for n in sorted(reach):
        print(f"    {n}")

    print(f"\nCAN'T BLOCK ({len(cant_block)}):")
    for n in sorted(cant_block):
        print(f"    {n}")

    print(f"\nDOUBLE STRIKE ({len(double_strike)}):")
    for n in sorted(double_strike):
        print(f"    {n}")

    print(f"\nATTACK TAX ({len(attack_tax)}) -- {{N}} per attacker:")
    for n in sorted(attack_tax):
        print(f"    {n:42} {attack_tax[n]}")

    print(f"\nLAND RULES ({len(land_rules)}) -- entering, tapping and life, "
          f"from the oracle text:")
    for n in sorted(land_rules):
        print(f"    {n:42} {land_rules[n]}")

    missed = {n for n, c in cards.items()
              if n in creatures and n not in flying and n not in CONDITIONAL
              and "flying" in (c.get("oracle_text") or "").lower()}
    if missed:
        print(f"\nMentions 'flying' but does NOT have it (reach reminder text,")
        print(f"or it makes flying tokens) — correctly NOT tagged:")
        for n in sorted(missed):
            print(f"    {n}")

    if "--write" in sys.argv:
        with open(OUT, "w", encoding="utf-8") as fh:
            fh.write('"""GENERATED by tag_flying.py — do not edit by hand.\n\n'
                     f"Unconditional flying for every creature in the {len(decks)} decks,\n"
                     "read from Scryfall's `keywords` array. Conditional fliers are\n"
                     "NOT here: see opponents.flying_of(). Regenerate with\n"
                     "`python -m tools.tag_flying --write` after any deck change.\n"
                     '"""\n\nFLYING = {\n')
            for n in sorted(flying):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\n# Unconditional menace (creatures only), from the "
                     "same keywords array.\n# Read by opponents.menace_of(): a "
                     "menace attacker costs two blockers.\nMENACE = {\n")
            for n in sorted(menace):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\n# Unconditional trample (creatures only), from the "
                     "same keywords array.\n# Read by opponents.trample_of(): a "
                     "blocked trampler assigns the excess (§0z92).\nTRAMPLE = {\n")
            for n in sorted(trample):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\n# Unconditional deathtouch (creatures only), from the "
                     "same keywords array.\n# Read by opponents.deathtouch_of(): "
                     "a blocker it damages dies (§0z132).\nDEATHTOUCH = {\n")
            for n in sorted(deathtouch):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\n# Token subtypes that fly, from the text of the card "
                     "that makes them.\nFLYING_TOKENS = {\n")
            for n in sorted(FLYING_TOKENS):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\n"
                     "# UNCONDITIONAL indestructible, every card type -- two of "
                     "them are LANDS,\n"
                     "# so L() has to consult this as well as C(). Granted "
                     "(Heroic Intervention,\n"
                     "# Boros Charm) and conditional (Voice of the Blessed at "
                     "ten counters)\n"
                     "# indestructibility is deliberately absent: a static tag "
                     "would be a lie.\n"
                     "INDESTRUCTIBLE = {\n")
            for n in sorted(indestructible):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\n"
                     "# SUBTYPES, read from the type line's subtype half.\n"
                     "# `Card.types` holds CARD types only, so a card that "
                     "reads a creature or\n"
                     "# land subtype has to consult these.\n"
                     "#\n"
                     "#   HUMAN   Return of the Wildspeaker counts and pumps "
                     "the COMPLEMENT of\n"
                     "#           this set. A Human missing from here would be "
                     "pumped and\n"
                     "#           counted when the card says it is not.\n"
                     "#   FOREST  Sapling Nursery's affinity, Nissa, Who Shakes "
                     "the World's mana\n"
                     "#           doubler, and Castle Garenbrig's "
                     "enters-untapped condition.\n"
                     "#           Dryad Arbor is one; no other nonbasic in any "
                     "list is.\n"
                     "#   ELF_ELEMENTAL\n"
                     "#           Nissa, Resurgent Animist reveals until it "
                     "hits one of these, so\n"
                     "#           the SIZE of this set is most of what that "
                     "card is worth. NOT\n"
                     "#           restricted to creatures: the card says 'Elf "
                     "or Elemental CARD',\n"
                     "#           and a card carries its subtypes in every "
                     "zone.\n"
                     "HUMAN = {\n")
            for n in sorted(humans):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\nFOREST = {\n")
            for n in sorted(forests):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\n# PLAINS: the land half of 'a Forest or Plains card' "
                     "(trostani's fetches,\n# Fortified Village). FOREST's rule.\n"
                     "PLAINS = {\n")
            for n in sorted(plains):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\n# LEGENDARY, every card type, from the type line's "
                     "supertype half.\n# A token copy of one of these meets the "
                     "legend rule (704.5j).\nLEGENDARY = {\n")
            for n in sorted(legendary):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\nELF_ELEMENTAL = {\n")
            for n in sorted(elf_elemental):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# PLANT creature cards: Avenger of Zendikar's landfall "
                     "puts a counter on\n# each Plant creature you control, "
                     "and that is not only its tokens.\nPLANT = {\n")
            for n in sorted(plants):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# ANGEL and CLERIC creature cards (§0z117): "
                     "shilgengar's tribe, from the type\n# line -- its "
                     "`angel`/`cleric` tags are derived from these.\n"
                     "ANGEL = {\n")
            for n in sorted(angels):
                fh.write(f"    {n!r},\n")
            fh.write("}\n\nCLERIC = {\n")
            for n in sorted(clerics):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# LAND TYPES: a land's basic land types (Plains, "
                     "Island, Swamp, Mountain,\n# Forest), from the type line. "
                     "A check land, a snarl, a fetch and Witch's\n# Cottage "
                     "read these (§0z115).\nLAND_TYPES = {\n")
            for n in sorted(land_types):
                fh.write(f"    {n!r}: {land_types[n]!r},\n")
            fh.write("}\n")
            fh.write("\n# LAND RULES: what each land's own text says about "
                     "entering, tapping and\n# life, classified by "
                     "`tag_flying.classify_land` (which raises on text it\n# "
                     "cannot read). Read by `edhmc.lands` (§0z115).\n"
                     "LAND_RULES = {\n")
            for n in sorted(land_rules):
                fh.write(f"    {n!r}: {land_rules[n]!r},\n")
            fh.write("}\n")
            fh.write("\n# FLASHBACK: a card's OWN flashback cost, from its "
                     "\"Flashback {..}\" line\n# (a grant such as Past in "
                     "Flames' carries the keyword and no cost, and\n# is not "
                     "here). Read by lorehold's main phase (702.34a).\n"
                     "FLASHBACK = {\n")
            for n in sorted(flashback):
                fh.write(f"    {n!r}: {flashback[n]!r},\n")
            fh.write("}\n")
            fh.write("\n# REBOUND: cards with the keyword, from Scryfall "
                     "(702.88a). Read by lorehold's\n# resolve_spell: cast from "
                     "hand, exiled, recast free next upkeep.\nREBOUND = {\n")
            for n in sorted(rebound):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# INSECT_SPIDER: creature cards that are an Insect or "
                     "a Spider, from the\n# type line. The Swarmweaver's "
                     "delirium pumps them (§0z125).\nINSECT_SPIDER = {\n")
            for n in sorted(insect_spider):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# DEFENDER: creatures with the keyword, unconditional "
                     "(702.3b: can't\n# attack). Read by rendmaw's `combat` "
                     "(§0z125).\nDEFENDER = {\n")
            for n in sorted(defender):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# HEXPROOF: permanents with their own hexproof or "
                     "shroud (702.11b, 702.18a).\n# Read by `opponents."
                     "untargetable` (§0z291).\nHEXPROOF = {\n")
            for n in sorted(hexproof):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# PROTECTION_FROM: the qualities a permanent's own "
                     "protection names\n# (702.16). Read by `pod_colours."
                     "guard_of_yours` (§0z355).\nPROTECTION_FROM = {\n")
            for n in sorted(protection):
                fh.write(f"    {n!r}: frozenset({protection[n]!r}),\n")
            fh.write("}\n")
            fh.write("\n# VIGILANCE: creatures with the keyword, unconditional "
                     "(702.20b: attacking\n# doesn't tap them). Read by "
                     "`opponents.vigilant` (§0z186).\nVIGILANCE = {\n")
            for n in sorted(vigilance):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# FIRST STRIKE / DOUBLE STRIKE: creatures with the "
                     "keyword, unconditional\n# (510.4). Read by "
                     "`opponents.first_strike_of` (§0z198).\nFIRST_STRIKE = {\n")
            for n in sorted(first_strike):
                fh.write(f"    {n!r},\n")
            fh.write("}\nDOUBLE_STRIKE = {\n")
            for n in sorted(double_strike):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# REACH and CAN'T BLOCK: creatures with the keyword, and "
                     "creatures whose\n# own text says \"this creature can't "
                     "block\", unconditional. Read by\n# `opponents.your_blockers` "
                     "(§0z199).\nREACH = {\n")
            for n in sorted(reach):
                fh.write(f"    {n!r},\n")
            fh.write("}\nCANT_BLOCK = {\n")
            for n in sorted(cant_block):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# ATTACK TAXES: \"creatures can't attack you unless "
                     "their controller\n# pays {N} for each creature ...\" "
                     "-> N. Read by `opponents.attack_tax_through`\n"
                     "# under `pod_threats` (§0z138).\nATTACK_TAX = {\n")
            for n in sorted(attack_tax):
                fh.write(f"    {n!r}: {attack_tax[n]},\n")
            fh.write("}\n")
            fh.write("\n# WARD: a permanent's own ward -> its cost, N (generic "
                     "mana) or\n# (\"life\", N). Read by `opponents.ward_of` "
                     "(§0z224).\nWARD = {\n")
            for n in sorted(ward):
                fh.write(f"    {n!r}: {ward[n]!r},\n")
            fh.write("}\n")
            fh.write("\n# SPELL LIFE LOSS: an instant or sorcery's own \"You "
                     "lose N life.\" -> N.\n# Charged by `opponents.countered` "
                     "when the spell is not countered\n# (§0z151).\n"
                     "SPELL_LIFE_LOSS = {\n")
            for n in sorted(spell_life_loss):
                fh.write(f"    {n!r}: {spell_life_loss[n]},\n")
            fh.write("}\n")
            fh.write("\n# POD TOKENS: a creature token your card creates "
                     "under an OPPONENT's control\n# -> (how many, power, "
                     "toughness, flying, its creature type), or on a die "
                     "table\n# (the line's highest result, that) each. "
                     "Read by\n"
                     "# `opponents.pod_tokens_given` (§0z347).\n"
                     "POD_TOKENS = {\n")
            for n in sorted(pod_tokens):
                fh.write(f"    {n!r}: {pod_tokens[n]!r},\n")
            fh.write("}\n")
            fh.write("\n# MODAL LANDS: a land on both faces of a modal "
                     "double-faced card. One face\n# is chosen as it is "
                     "played; read by `engine.enter_land` (§0z151).\n"
                     "MODAL_LANDS = {\n")
            for n in sorted(modal_lands):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# UNCOUNTERABLE: \"This spell can't be countered.\" -- "
                     "the card's own\n# clause, not a grant. Read by "
                     "`opponents.uncounterable` (§0z151).\n"
                     "UNCOUNTERABLE = {\n")
            for n in sorted(uncounterable):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# NO_MAX_HAND_SIZE: \"You have no maximum hand size.\" "
                     "(CR 402.2), the card's\n# own static. Read by "
                     "`engine.max_hand_size` at the cleanup step (§0z171).\n"
                     "NO_MAX_HAND_SIZE = {\n")
            for n in sorted(no_max_hand):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
            fh.write("\n# CREATURE SUBTYPES, from the type line's subtype half. "
                     "Read by\n# `opponents.cavern_covers`: Cavern of Souls "
                     "names the commander's type\n# (§0z151).\n"
                     "CREATURE_SUBTYPES = {\n")
            for n in sorted(creature_subtypes):
                fh.write(f"    {n!r}: {creature_subtypes[n]!r},\n")
            fh.write("}\n")
            fh.write("\n# LAND SUBTYPES: a land's subtypes from its type line. "
                     "Read by\n# `engine.cycle_step` for landcycling "
                     "(§0z226).\nLAND_SUBTYPES = {\n")
            for n in sorted(land_subtypes):
                fh.write(f"    {n!r}: {land_subtypes[n]!r},\n")
            fh.write("}\n")
            fh.write("\n# CYCLING (702.29): name -> (kind, cost). kind None "
                     "draws a card; a land\n# subtype or 'basic land' "
                     "searches for one (702.29e). Read by\n# "
                     "`engine.cycle_step` (§0z226).\nCYCLING = {\n")
            for n in sorted(cycling):
                fh.write(f"    {n!r}: {cycling[n]!r},\n")
            fh.write("}\n")
            fh.write("\n# SAGAS (CR 714, §0z286): name -> (read_ahead, "
                     "((chapter, text), ...)),\n# the front face's chapter "
                     "lines. Read by `edhmc.sagas`.\nSAGA = {\n")
            for n in sorted(sagas):
                fh.write(f"    {n!r}: {sagas[n]!r},\n")
            fh.write("}\n")
            fh.write("\n# EVERY CARD NAME THIS RUN SCANNED, deck members and "
                     "module-level candidates\n"
                     "# alike. `check_docs` compares it with the cards the deck "
                     "modules construct\n"
                     "# TODAY and fails on any difference: a card added without "
                     "re-running this\n"
                     "# generator is constructed with flying=False whatever "
                     "Scryfall says (§0z29).\n"
                     "SCANNED = {\n")
            for n in sorted(everything):
                fh.write(f"    {n!r},\n")
            fh.write("}\n")
        print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()
