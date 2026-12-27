"""`tools.keyword_census`: which keywords a card PRINTS, and their numbers
(§0z393).

    python -m tests.test_keyword_census
    python -m tests.test_keyword_census --mutate   # exact sets, below

  A  a number, a cost, a number and a cost, a flag; twice printed is two
  B  not one: a grant, a quoted ability, a reminder, a word in a sentence
  C  the long ones: escape, prototype, affinity, levels, station, kicked
  D  each face its own
  E  `decks/_keywords.py` is what the census writes now
  F  every keyword it can read is one `edhmc.keywords` plays, and back
"""
import sys

from edhmc.keywords import PLAYED
from tools import keyword_census as KC

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
BY_ENGINE_ONLY = {"kicked", "unblockable"}            # the screen's own flags


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    if not MUTATE:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}"
              + ("" if ok else f"   got {got!r}, want {want!r}"))


def read(text, *kw):
    return KC.face_specs(text, kw)


def run_cases():
    PASS.clear()
    FAIL.clear()
    check("A crew 3", read("Flying\nCrew 3 (Tap any number ...)", "Crew"),
          {"crew": 3})
    check("A evoke {1}{U}", read("Flash\nEvoke {1}{U}", "Flash", "Evoke"),
          {"flash": 1, "evoke": {"gen": 1, "U": 1}})
    check("A suspend 4", read("Suspend 4\u2014{U}", "Suspend"),
          {"suspend": (4, {"U": 1})})
    check("A two exalted, a hybrid cost, an X", (
        read("Exalted, exalted", "Exalted"), KC.cost("{2/W}{B/P}{X}")),
        ({"exalted": 2}, {"W": 1, "B": 1, "gen": 3}))
    check("B a grant is not one", read(
        "Creatures you control have exalted.\nWhenever a creature with "
        "persist dies, draw a card.", "Exalted", "Persist"), {})
    check("B nor a quoted one, nor a reminder", read(
        'Create a 1/1 token with "Crew 2"\n(It has haste)', "Crew"), {})
    check("C escape", read(
        "Escape\u2014{3}{B}{B}, Exile four other cards from your graveyard.",
        "Escape"), {"escape": ({"gen": 3, "B": 2}, 4)})
    check("C prototype", read("Prototype {1}{R} \u2014 2/1", "Prototype"),
          {"prototype": ({"gen": 1, "R": 1}, 2, 1)})
    check("C affinity", (read("Affinity for artifacts", "Affinity"),
                         read("Affinity for Elves", "Affinity")),
          ({"affinity": "Artifact"}, {"affinity": "kin:Elf"}))
    check("C levels", read(
        "Level up {1}\nLEVEL 1-3\n3/3\nLEVEL 4+\n6/6", "Level Up"),
        {"level up": {"gen": 1}, "levels": ((1, 3, 3), (4, 6, 6))})
    check("C station", read("Station\n8+ | Flying", "Station"),
          {"station": 8, "station flies": 1})
    check("C kicked counters", read(
        "Kicker {3}\nIf this creature was kicked, it enters with two +1/+1 "
        "counters on it.", "Kicker"),
        {"kicker": {"gen": 3}, "kicked counters": 2})
    check("C awaken, champion, bloodrush", (
        read("Awaken 3\u2014{4}{B}", "Awaken"),
        read("Champion an Elf", "Champion"),
        read("Champion a creature", "Champion"),
        read("Bloodrush \u2014 {1}{G}, Discard this card: Target attacking "
             "creature gets +3/+1 until end of turn.", "Bloodrush")),
        ({"awaken": (3, {"gen": 4, "B": 1})}, {"champion": "kin:Elf"},
         {"champion": "Creature"},
         {"bloodrush": ({"gen": 1, "G": 1}, 3, 1)}))
    check("D two faces", KC.specs(dict(
        name="Front // Back", text="Persist // Crew 1", kw=["Persist", "Crew"])),
        {"Front": {"persist": 1}, "Back": {"crew": 1}})
    with open(KC.OUT) as f:
        check("E the file is current (else: tools.keyword_census --write)",
              f.read() == KC.render(*KC.census()), True)
    can = {*KC.NUMBERS, *KC.COSTS, *KC.BOTH, *KC.FLAGS, "affinity", "escape",
           "prototype", "monstrosity", "adapt", "renew", "regenerate",
           "levels", "station flies", "kicked counters", "champion",
           "bloodrush"}
    check("F read and played are the same set",
          (sorted(can - set(PLAYED) - {"haste", "defender"}),
           sorted(set(PLAYED) - can - BY_ENGINE_ONLY)), ([], []))
    return set(FAIL)


# Written before the first run (§0z14).
MUTATIONS = {
    "a word anywhere is a keyword": (
        KC, "face_specs", lambda text, kw: {
            k: 1 for k in KC.FLAGS if k in text.lower()},
        {"A", "B", "C", "D", "E"}),
    "a cost is its mana value": (
        KC, "cost", lambda text: {"gen": text.count("{")},
        {"A", "C", "E"}),
    # (E was in this set before its first run: no listed card prints exalted.)
    "one flag unread": (KC, "FLAGS", KC.FLAGS[1:], {"A", "F"}),
}


def main() -> int:
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    good = 0
    for label, (obj, attr, value, want) in MUTATIONS.items():
        real = getattr(obj, attr)
        setattr(obj, attr, value)
        try:
            broke = run_cases()
        finally:
            setattr(obj, attr, real)
        good += broke == want
        print(f"  {'PASS' if broke == want else 'FAIL'}  {label}: "
              f"{sorted(broke)} (want {sorted(want)})")
    print(f"\n{good} passed, {len(MUTATIONS) - good} failed")
    return 0 if good == len(MUTATIONS) else 1


if __name__ == "__main__":
    sys.exit(main())
