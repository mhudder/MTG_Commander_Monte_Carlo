#!/usr/bin/env python3
"""What do this table's own decks answer with, and what does it cost?

    python -m tools.removal_census            # print the census
    python -m tools.removal_census --write    # regenerate edhmc/decks/_removal.py
                                              # and edhmc/decks/_pod_mana.py

Every targeted answer, wipe and counterspell in the project's own lists, read
from Scryfall's oracle text and classified by the explicit rules below -- not
remembered. "destroy" is destroy or damage, which indestructible survives;
"other" is exile, bounce, tuck, shuffle, sacrifice or -X/-X, which it does
not. `opponents` reads each of YOUR answers' reach from its clause here. The
opponents' own answers are the cards of their real decks
(`tools.pod_deck_census`).

Every card's class and the clause that decided it are written into the
generated file, so a misread rule is visible in review rather than hidden in a
number.
"""
import re
import statistics
import sys

# Checked BEFORE the wipe rules: text that reads like a wipe and is not one.
EARLY_RULES = (
    # Vault 11: "destroy each creature with the most votes" -- targeted by vote.
    ("spot", "destroy", r"destroy each [^.]*with the most votes"),
    # Damn: "Destroy target creature ... Overload" -- at a Commander table it
    # is cast as the wipe. Destroy either way.
    ("wipe", "destroy", r"destroy target creature[^\n]*\n?overload"),
)
WIPE_RULES = (
    # (class, pattern) -- first match wins. "destroy" = indestructible SURVIVES.
    ("destroy", r"\bdestroy (all|each)\b"),
    ("destroy", r"deals (\d+|x) damage to each creature"),
    ("other", r"\bexile (all|each) (creatures?|nonland permanents?|artifacts?|"
              r"enchantments?|other)"),
    ("other", r"each creature gets -"),
    ("other", r"creatures [^.]*get -(\d+|x)/-(\d+|x)"),
    ("other", r"all creatures get -"),
    ("other", r"return (all|each) [^.]*to (its|their) owners?'? hands?"),
    ("other", r"sacrifices? the rest"),
    ("other", r"each (player|opponent) sacrifices (all|each)"),
)
SPOT_RULES = (
    # "(an)?other target" (§0z255, §0z262's queue item 53): "another target"
    # and "other target" -- Angel of Serenity's "up to three other target
    # creatures" was missed by "(another )?" alone.
    ("destroy", r"\bdestroy (up to (one|two|three) )?(an)?(other )?target "
                r"([\w-]+,? )*(permanent|creature|artifact|enchantment|planeswalker)"),
    # "any target" is left out on purpose: Aetherflux Reservoir's 50 damage
    # is a win, not an answer (the first census counted it).
    ("destroy", r"deals (\d+|x) damage to target (creature|planeswalker)"),
    ("other", r"\bexile (up to (one|two|three) )?(an)?(other )?target "
              r"([\w-]+,? )*(permanent|creature|artifact|enchantment|planeswalker)"),
    ("other", r"target creature gets [+-](\d+|x)/-(\d+|x)"),
    ("other", r"exile each permanent with the most votes"),
    ("other", r"(target player|each opponent|target opponent) sacrifices"),
    ("other", r"target [^.]*gets -(\d+|x)/-(\d+|x)"),
    ("other", r"shuffles? (it|that permanent|target [^.]*) into"),
    ("other", r"put target [^.]*(on the (top|bottom)|into its owner's library)"),
    ("other", r"return target (nonland )?(permanent|creature)[^.]* to its "
              r"owner's hand"),
)
# HOW AN "other" ANSWER MAKES THE PERMANENT LEAVE (§0z340). Only being put
# into a graveyard from the battlefield is dying (700.4): a sacrifice and
# lethal -X/-X are; exile, a bounce and a tuck are not. Read from the clause
# that decided the class, first match wins, exile before sacrifice ("{G},
# sacrifice this creature: exile target ..."). A clause no rule reads RAISES.
FATES = ("dies", "exile", "hand", "library")
FATE_RULES = (
    ("exile", r"\bexile (all|each|up to|target|another|any)"),
    ("library", r"\bshuffles? |into its owner's library|on the (top|bottom)"),
    ("hand", r"\breturn [^.]*\bhands?\b"),
    ("dies", r"\bsacrifices?\b|gets? [+-](\d+|x)/-(\d+|x)"),
)


def fate_of(name, clause):
    for fate, pat in FATE_RULES:
        if re.search(pat, clause):
            return fate
    raise ValueError(f"tools/removal_census.py: no FATE_RULES entry reads "
                     f"{name}: {clause!r}")


# "target creature you control" and friends are YOUR permanents: a blink or a
# protection spell, never an answer to the pod.
MINE = re.compile(r"target [^.]*you control")


def oracle_of(card):
    """The FRONT face's text for a modal double-faced card (its back is the
    land), every face otherwise."""
    faces = card.get("card_faces")
    if faces and "Land" in faces[-1].get("type_line", "") \
            and "Land" not in faces[0].get("type_line", ""):
        return faces[0].get("oracle_text", "")
    if faces:
        return "\n".join(f.get("oracle_text", "") for f in faces)
    return card.get("oracle_text", "")


def classify(text):
    """(kind, class, clause) or None. `kind` is "wipe" or "spot"."""
    low = text.lower()
    for kind, cls, pat in EARLY_RULES:
        m = re.search(pat, low)
        if m is not None:
            return kind, cls, m.group(0)[:120]
    for kind, rules in (("wipe", WIPE_RULES), ("spot", SPOT_RULES)):
        for cls, pat in rules:
            m = re.search(pat, low)
            if m is None:
                continue
            sentence = low[max(0, low.rfind(".", 0, m.start()) + 1):
                           low.find(".", m.end()) + 1 or len(low)].strip()
            if kind == "spot" and MINE.search(sentence):
                continue
            return kind, cls, sentence[:120]
    return None


def deck_lists():
    """deck -> every NONLAND name in its committed module list or its staged
    list. Needs no network, so `check_docs` compares it with SCANNED."""
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS, POD_DECKS   # drafts out, §0z286
    per_deck = {}
    for deck in POD_DECKS:
        staged, _ = build_pending(deck)
        module, _ = DECKS[deck].build()
        per_deck[deck] = sorted({c.name for c in list(staged) + list(module)
                                 if not c.is_land})
    return per_deck


def census():
    """(table, per_deck, scanned). A card is COUNTED once per deck that runs
    it -- in its committed module list or its staged list -- so an answer four
    decks play weighs four times: the unit is 'how often this table's decks
    hold this answer', not 'how many different answers exist'."""
    from tools.tag_flying import scryfall_collection
    per_deck = deck_lists()
    names = sorted({n for ns in per_deck.values() for n in ns})
    oracle = scryfall_collection(names)
    # A double-faced card comes back under its COMBINED name; the deck
    # modules call it by its front face. Index both.
    for full, card in list(oracle.items()):
        oracle.setdefault(full.split(" // ")[0], card)
    table, counters = {}, {}
    census.spell_mv = {}
    census.oracle = oracle
    for n in names:
        card = oracle.get(n) or oracle.get(n.split(" // ")[0])
        if card is None:
            print(f"  NOT FOUND on Scryfall: {n}", file=sys.stderr)
            continue
        hit = classify(oracle_of(card))
        if hit is not None:
            table[n] = hit
            # §0z224: a SPOT answer that is a SPELL (an instant or sorcery):
            # its mana value, for what the pod's removal costs
            # (`SPOT_SPELL_MV`). Creatures and permanents that remove on
            # entering or by an ability are not spells cast at a target.
            tl = card.get("type_line", "")
            if hit[0] == "spot" and ("Instant" in tl or "Sorcery" in tl):
                census.spell_mv[n] = float(card.get("cmc", 0))
        ctr = classify_counter(oracle_of(card))
        if ctr is not None:
            counters[n] = ctr
    return table, per_deck, names, counters


# COUNTERSPELLS (item 24, change 3; §0z134): what each one can counter, from
# the clause, so `opponents.counter_hits` decides without a hand list. First
# match wins. An ability counter ("counter target activated ability") is not
# a spell counter and is not read.
COUNTER_RULES = (
    ("instant_sorcery", r"counter target instant or sorcery spell"),
    # Swan Song (§0z313): an enchantment, an instant or a sorcery.
    ("enchantment_instant_sorcery",
     r"counter target enchantment, instant, or sorcery spell"),
    ("noncreature", r"counter target noncreature spell"),
    ("spell", r"counter target spell"),
)


def classify_counter(text):
    """(what, clause) or None."""
    low = text.lower()
    for what, pat in COUNTER_RULES:
        m = re.search(pat, low)
        if m is not None:
            end = low.find(".", m.end())
            return what, low[m.start():(end + 1) if end >= 0 else None][:120]
    return None


def spot_spell_mv(per_deck) -> float:
    """§0z224: the MEDIAN mana value of the spot-removal SPELLS in the six
    lists, each counted once per deck that runs it -- what the pod's spot removal costs, which `opponents.ward_choice` reads."""
    mvs = sorted(mv for d, ns in per_deck.items() for n in ns
                 for mv in [getattr(census, "spell_mv", {}).get(n)]
                 if mv is not None)
    if not mvs:
        return 2.0
    k = len(mvs)
    return mvs[k // 2] if k % 2 else (mvs[k // 2 - 1] + mvs[k // 2]) / 2.0


def render(table, per_deck, scanned, counters=None):
    mv_n = sum(1 for d, ns in per_deck.items() for n in ns
               if n in getattr(census, "spell_mv", {}))
    lines = [
        '"""GENERATED by `python -m tools.removal_census --write` -- do not edit.',
        "",
        "Every targeted answer and every wipe in the six current lists, classified",
        "from Scryfall oracle text: 'destroy' is destroy or damage (indestructible",
        "survives), 'other' is exile, bounce, tuck, shuffle, sacrifice or -X/-X",
        '(it does not) (§0z87)."""',
        "",
        "# the median mana value of the spot-removal SPELLS (instants and "
        f"sorceries), {mv_n} counted",
        "# once per deck that runs one: what the pod's spot removal costs, "
        "read by",
        "# `opponents.ward_choice` (§0z224)",
        f"SPOT_SPELL_MV = {spot_spell_mv(per_deck):.1f}",
        "",
        "# name -> (kind, class, the clause that decided it)",
        "INTERACTION = {",
    ]
    for n, (k, c, clause) in sorted(table.items()):
        lines.append(f"    {n!r}: ({k!r}, {c!r}, {clause!r}),")
    lines += ["}", "", "# deck -> the interaction it runs, as counted above",
              "RUN_BY = {"]
    for d, ns in sorted(per_deck.items()):
        lines.append(f"    {d!r}: {sorted(n for n in ns if n in table)!r},")
    lines += ["}", "", "# name -> (what it counters, the clause): spell, noncreature or",
              "# instant_sorcery (§0z134)", "COUNTERS = {"]
    for n, (w, clause) in sorted((counters or {}).items()):
        lines.append(f"    {n!r}: ({w!r}, {clause!r}),")
    lines += ["}", "", "# every nonland name the census read", "SCANNED = {"]
    lines += [f"    {n!r}," for n in scanned]
    lines += ["}", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# MANA: which card is ramp, and which of yours hands an opponent mana (§0z235)
# ---------------------------------------------------------------------------
# `classify_ramp` reads one card; `pod_permanent_census.read` asks it which of
# an opponent's permanents make mana.
#
# EVERY CARD WHOSE TEXT READS LIKE MANA IS CLASSIFIED OR THE CENSUS RAISES
# (§0z115's rule for lands, applied to ramp): `RAMP_CANDIDATE` decides what
# must be read; a candidate no rule reads is an error naming the card.
RAMP_CANDIDATE = re.compile(
    r"\badd (\{|one |two |three |x |ten |an additional|mana |an amount )|"
    r"additional lands?|"
    r"tapped for mana|land cards?[^.]*onto the battlefield|treasure tokens?")
# (reason, pattern): NOT the pod's ramp. First match wins, checked first.
NOT_RAMP_RULES = (
    # Your spell hands the TARGET'S CONTROLLER mana: under item 50 that is
    # the pod ramping off your removal. Kept as `POD_GIFTS`, for the engine.
    # And your permanent that hands EACH OPPONENT WHO TAKES IT a Treasure
    # (Tempting Contract, Master of Ceremonies, §0z245): the census read
    # only the first wording until 2026-11-22, so the second was free.
    ("gift", r"its controller (may search their library for a basic land|"
             r"creates (a|an|one|two|three|\w+) treasure)|"
             r"each opponent may create a treasure|"
             r"you and that player each create a treasure"),
    # A Treasure is one-shot mana (111.10a), not a source.
    ("treasure", r"\btreasure tokens?\b"),
    ("sacrifice outlet", r"(^|\n)sacrifice a creature: add"),
    ("net zero", r"as an additional cost to cast this spell, sacrifice a land"),
    ("symmetric", r"each player may play an additional land"),
    ("land trigger", r"whenever (you tap a land for mana|a land you control "
                     r"enters), add"),
    ("fixing", r"lands tapped for mana produce mana of the chosen color"),
    ("reveal", r"reveal the top [^.]*\.? ?[^.]*land cards?[^.]*onto the "
               r"battlefield"),
    ("repeatable outlet", r"sacrifice a creature: search your library for "
                          r"[^.]*land"),
    ("modal", r"you may play up to \w+ additional lands this turn"),
)
CREATURE_MANA = re.compile(r"(^|\n|\")\{t\}[^:\n]*: add|you may play an "
                           r"additional land")
ROCK_ABILITY = re.compile(r"(?:^|\n)((?:\{[^}]+\}, )*\{t\}(?:, [^:\n]*)?): "
                          r"add ([^.\n]*)")
LAND_FETCH = re.compile(
    r"search your library for (?:up to (one|two|three) )?[^.]*?land cards?"
    r"[^.]*?put (them|it|that card|one|those cards)[^.]*? onto the "
    r"battlefield( tapped)?")
EXTRA_DROP = re.compile(r"you may play an additional land on each of your "
                        r"turns")
# A LAND AURA (§0z313, the Dathon list's Fertile Ground, Wild Growth, Utopia
# Sprawl): "whenever enchanted land is tapped for mana, its controller adds an
# additional ..." -- one more mana each turn its land taps, read as a source.
LAND_AURA = re.compile(r"whenever enchanted (land|forest) is tapped for "
                       r"mana, its controller adds an additional ([^.\n]*)")
WORDS = {"one": 1, "two": 2, "three": 3}


def generic(cost: str) -> int:
    """The generic mana in a cost string: "{1}, {T}" is 1, "{T}" is 0."""
    return sum(int(x) for x in re.findall(r"\{(\d+)\}", cost))


def produced(add: str, name: str) -> int:
    """How much mana one activation adds: "{C}{C}" is 2, "{R} or {W}" is 1,
    "one mana of any color" is 1. Raises on text it cannot read."""
    best = 0
    for alt in add.split(" or "):
        n = len(re.findall(r"\{[wubrgc]\}", alt))
        m = re.match(r"\s*(one|two|three) mana\b", alt)
        if m:
            n = max(n, WORDS[m.group(1)])
        best = max(best, n)
    if best <= 0:
        raise ValueError(f"mana census: cannot read how much {name!r} adds: "
                         f"{add!r}")
    return best


def mv_of_cost(cost: str) -> float:
    """Mana value of a mana-cost string ("{2}{W}{W}" is 4; X is 0)."""
    mv = 0
    for sym in re.findall(r"\{([^}]+)\}", cost):
        if sym.isdigit():
            mv += int(sym)
        elif sym.lower() != "x":
            mv += 1
    return float(mv)


def classify_ramp(name: str, type_line: str, text: str, mv: float):
    """One card's mana, for the pod's library. Returns None (not mana), or

        ("rock", mv, net mana a turn, flags, clause)   a noncreature permanent
                                                       with a repeatable {T}: Add
        ("land", total cost, lands onto the battlefield, flags, clause)
        ("drop", mv, extra land drops a turn, flags, clause)
        ("not", reason, clause)                        read, and not ramp

    `flags` is a tuple: "tapped" (enters, or puts its land, tapped),
    "untaps_each_turn" (Bender's Waterskin). Raises on a candidate it cannot
    read."""
    low = text.lower()
    if not RAMP_CANDIDATE.search(low):
        return None
    for reason, pat in NOT_RAMP_RULES:
        m = re.search(pat, low)
        if m:
            return ("not", reason, m.group(0).strip()[:120])
    creature = "Creature" in type_line
    if creature and CREATURE_MANA.search(low) and not LAND_FETCH.search(low):
        return ("not", "on a creature: queue item 52",
                CREATURE_MANA.search(low).group(0).strip()[:120])
    if ("Instant" in type_line or "Sorcery" in type_line) \
            and re.search(r"\badd\b", low) and not LAND_FETCH.search(low):
        return ("not", "ritual: one-shot mana", re.search(
            r"[^.\n]*\badd\b[^.\n]*", low).group(0).strip()[:120])
    # A SAGA's chapter that adds mana adds it once (§0z313): a ritual. Its
    # reminder text "add a lore counter" is not mana, so the clause is the
    # chapter's own "add {...}" / "add one mana ...".
    saga_add = re.search(r"[^.\n]*\badd (\{|one |two |three |x )[^.\n]*",
                         low)
    if "Saga" in type_line and saga_add and not LAND_FETCH.search(low):
        return ("not", "ritual: one-shot mana",
                saga_add.group(0).strip()[:120])
    flags = []
    if not creature and ("Artifact" in type_line or "Enchantment" in type_line):
        nets = [produced(add, name) - generic(cost)
                for cost, add in ROCK_ABILITY.findall(low)
                if "sacrifice" not in cost]
        if nets:
            if re.search(r"enters tapped", low):
                flags.append("tapped")
            if re.search(r"untap this \w+ during each other player's untap "
                         r"step", low):
                flags.append("untaps_each_turn")
            return ("rock", float(mv), max(nets), tuple(flags),
                    ROCK_ABILITY.search(low).group(0).strip()[:120])
    m = LAND_FETCH.search(low)
    if m:
        n = 1
        if m.group(2) in ("them", "those cards") and m.group(1):
            n = WORDS[m.group(1)]
        if m.group(3):
            flags.append("tapped")
        line = low[:m.start()].rsplit("\n", 1)[-1]
        cost = float(mv) + (generic(line.split(":")[0]) if ":" in line else 0)
        return ("land", cost, n, tuple(flags), m.group(0)[:120])
    if not creature and EXTRA_DROP.search(low):
        return ("drop", float(mv), 1, (), EXTRA_DROP.search(low).group(0))
    m = LAND_AURA.search(low)
    if m and not creature:
        return ("rock", float(mv), produced(m.group(2), name), ("aura",),
                m.group(0)[:120])
    raise ValueError(f"mana census: {name!r} reads like mana and no rule "
                     f"reads it: {text[:160]!r}")


def read_gift(name: str, text: str) -> tuple:
    """(kind, amount, tapped, clause) of a card that hands the TARGET'S
    CONTROLLER mana (§0z241): "land" -- a basic onto the battlefield, tapped
    or not -- or "treasure", how many. A symmetric gift (§0z245) is one
    Treasure for EACH opponent who takes it: the amount is per taker, and
    the engine gives it once per taker. Raises on a gift it cannot read."""
    low = text.lower()
    m = re.search(r"each opponent may create a treasure token|you and that "
                  r"player each create a treasure token", low)
    if m:
        return ("treasure", 1, False, m.group(0)[:120])
    m = re.search(r"its controller may search their library for a basic "
                  r"land card, put (it|that card) onto the battlefield"
                  r"( tapped)?", low)
    if m:
        return ("land", 1, bool(m.group(2)), m.group(0)[:120])
    m = re.search(r"its controller creates (a|an|one|two|three) treasure",
                  low)
    if m:
        n = {"a": 1, "an": 1}.get(m.group(1)) or WORDS[m.group(1)]
        return ("treasure", n, False, m.group(0)[:120])
    raise ValueError(f"mana census: cannot read {name!r}'s gift: "
                     f"{text[:160]!r}")


def module_lists():
    """deck -> every card name in its COMMITTED MODULE list (the 99), lands
    included. Needs no network, so `check_docs` compares it with
    `_pod_mana.MODULE_LISTS`."""
    from edhmc.registry import DECKS, POD_DECKS   # drafts out, §0z286
    return {d: sorted(c.name for c in DECKS[d].build()[0]) for d in POD_DECKS}


def mana_census(oracle, per_deck):
    """Everything `_pod_mana.py` holds; see `render_mana`."""
    from edhmc.registry import DECKS, POD_DECKS   # drafts out, §0z286
    gifts, mod = {}, module_lists()
    lands = {d: sum(1 for c in DECKS[d].build()[0] if c.is_land)
             for d in POD_DECKS}
    for n in sorted({n for ns in (*per_deck.values(), *mod.values())
                     for n in ns}):
        card = oracle.get(n) or oracle.get(n.split(" // ")[0])
        if card is None or "Land" in card.get("type_line",
                                              "").split(" // ")[0]:
            continue
        hit = classify_ramp(n, card.get("type_line", ""), oracle_of(card),
                            card.get("cmc", 0))
        if hit is not None and hit[:2] == ("not", "gift"):
            gifts[n] = read_gift(n, oracle_of(card))
    return dict(gifts=gifts, lands=lands, module=mod)


def render_mana(mc, per_deck):
    lines = [
        '"""GENERATED by `python -m tools.removal_census --write` -- do not edit.',
        "",
        "Your cards that hand an opponent mana (§0z235), and how many lands a",
        'committed list plays."""',
        "",
        "# lands in each committed list, and their median: the lands a nonbasic",
        "# share is taken of (`pod_permanents.destroy_land`)",
        f"LANDS_BY_DECK = {dict(sorted(mc['lands'].items()))!r}",
        f"POD_LANDS = {round(statistics.median(mc['lands'].values()))}",
        "",
        "# YOUR cards that hand the pod mana -- its controller searches for a",
        "# land, or makes Treasure, or each opponent who takes it makes one",
        "# (the amount is then per taker): name -> (kind, amount, tapped,",
        "# clause), read by `opponents.pod_gift` (§0z235, §0z241, §0z245)",
        "POD_GIFTS = {"]
    for n, g in sorted(mc["gifts"].items()):
        lines.append(f"    {n!r}: {g!r},")
    lines += ["}", "",
              "# deck -> every card in its committed module list (`check_docs`)",
              "MODULE_LISTS = {"]
    for d, names in mc["module"].items():
        lines.append(f"    {d!r}: {names!r},")
    lines += ["}", "", "# every nonland name read (`check_docs`)",
              "SCANNED = {"]
    lines += [f"    {n!r}," for n in sorted({n for ns in per_deck.values() for n in ns})]
    lines += ["}", ""]
    return "\n".join(lines)


def main() -> int:
    table, per_deck, scanned, counters = census()
    for kind in ("spot", "wipe"):
        rows = [(n, r) for n, r in sorted(table.items()) if r[0] == kind]
        print(f"{kind}: {len(rows)}, "
              f"{sum(r[1] == 'destroy' for _n, r in rows)} destroy")
        for n, (_k, c, clause) in rows:
            print(f"    {c:<8} {n:<42} {clause[:70]}")
    print("counterspells:")
    for n, (w, clause) in sorted(counters.items()):
        print(f"    {w:<16} {n:<32} {clause[:60]}")
    mc = mana_census(census.oracle, per_deck)
    print(f"lands by deck {dict(sorted(mc['lands'].items()))}")
    print("your cards that hand an opponent mana:")
    for n, g in sorted(mc["gifts"].items()):
        print(f"    {n:<34} {g}")
    if "--write" in sys.argv:
        open("edhmc/decks/_removal.py", "w").write(
            render(table, per_deck, scanned, counters))
        print("wrote edhmc/decks/_removal.py")
        open("edhmc/decks/_pod_mana.py", "w").write(render_mana(mc, per_deck))
        print("wrote edhmc/decks/_pod_mana.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
