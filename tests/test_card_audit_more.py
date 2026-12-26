#!/usr/bin/env python3
"""The rest of the card-by-card audit of 2026-12-26 (§0z389; `test_card_audit`
has Mr. House and the Dathon list): one state built by hand per clause.

    python -m tests.test_card_audit_more
    python -m tests.test_card_audit_more --mutate   # 15 mutations, exact sets

TIVIT
  A  Muddle the Mixture is discarded for Time Sieve; not with a Sieve out
  B  a blink with no Tivit takes Custodi Squire; Displacer Kitten, a tapped
     rock
  C  Expropriate exiles itself
LOREHOLD
  D  Mizzix's Mastery overloaded (8 mana) casts all three; at 4, one
  E  Soulfire Eruption: each opponent takes its OWN card's mana value, and
     the exiled cards can be played through the next turn, not after
  F  the spells whose text exiles them are the ones the engine exiles
  G  an instant cast in response is a cast: Guttersnipe hears it, and Perch
     Protection makes its four Birds
  H  Reforge the Soul is miracled for {1}{R} with no Lorehold out
  I  Storm-Kiln Artist: a Treasure for a copy
  R  Emeria's Call: your non-Angels are indestructible, its Angels are not,
     until your next untap step (Shilgengar too)
SHILGENGAR
  J  the ultimate's group enters together: Righteous Valkyrie, last in the
     graveyard, gains for the Angel AND the Cleric that came with her
  K  {W/B}{W/B}{W/B} is not paid by Sol Ring
AZUSA
  L  a fetchland put into play is cracked at the next land step
  M  Kozilek in the graveyard: the graveyard is the library's
  N  Greater Good: a 7-power creature is seven cards, three discarded
  O  Avenger of Zendikar counts Ashaya's Forests
KARLOV and RENDMAW
  P  Dawn of Hope: a lifelink Soldier for {3}{W}
  Q  Baba Lysaga taps, and you gain the 3; Cauldron of Essence's creature
     card goes to the graveyard
THE POD'S
  S  "~ or another nontoken creature dies" is not every creature's death; one
     Snail grows, there is not a Snail for each Rat. (Taborax's, whose text
     the grammar cannot finish, is the census's "once a turn".)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets: beside each one below.
"""
import re
import sys

import edhmc.azusa as AZ
import edhmc.engine as EN
import edhmc.karlov as KA
import edhmc.lorehold as LO
import edhmc.opponents as OPP
import edhmc.rendmaw as RE
import edhmc.shilgengar as SH
import edhmc.tivit as TI
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import _pod as P
from tools import card_db as DB
from tools import pod_deck_census as PC
from tools import pod_deck_statics as ST

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
KIND = {"tivit": TI.TivitGame, "lorehold": LO.LoreholdGame,
        "shilgengar": SH.ShilgengarGame, "azusa": AZ.AzusaGame,
        "karlov": KA.KarlovGame, "rendmaw": RE.Game}
LIST = {d: build_pending(d)[:2] for d in KIND}
CARDS = {c.name: c for cards, cmd in LIST.values() for c in [*cards, cmd]}
U = frozenset({"Creature"})


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def card(name, **more):
    """That card, or a plain one of this name."""
    return CARDS[name] if name in CARDS else EN.Card(
        name=name, types=more.pop("types", U), **more)


def game(deck, *names, lands=0, hand=(), yard=()):
    """Turn 3, quiet opponents, these permanents, all untapped and unsick."""
    cards, cmd = LIST[deck]
    cfg = dict(DEFAULT_CFG, turns=20)
    if deck == "rendmaw":
        g = KIND[deck](list(cards), cmd, EN.engine_cfg(cfg),
                       EN.make_rng(7, cfg), seed_for_pod=7)
    else:
        g = KIND[deck](list(cards), cmd, cfg, 7)
    P.quiet(g)
    basic = {"tivit": "Island", "lorehold": "Mountain", "karlov": "Plains",
             "shilgengar": "Swamp"}.get(deck, "Forest")
    g.board = EN.Board()
    for n in [*names, *[basic] * lands]:
        g.board.append(EN.Permanent(card=card(n), sick=False))
    g.hand, g.graveyard = [card(n) for n in hand], [card(n) for n in yard]
    g.turn = 3
    return g


def names(cards):
    return sorted(getattr(c, "card", c).name for c in cards)


def tivit_cases():
    def muddle(*out):
        g = game("tivit", *out, lands=4, hand=["Muddle the Mixture"])
        TI.transmute_step(g)
        return names(g.hand)
    check("A Muddle the Mixture is Time Sieve, once",
          (muddle(), muddle("Time Sieve")),
          (["Time Sieve"], ["Muddle the Mixture"]))
    g = game("tivit", "Custodi Squire", yard=["Sol Ring"])
    first = TI.blink_other(g, "Soulherder"), len(g.graveyard)
    k = game("tivit", "Sol Ring")
    k.board[0].tapped = True
    check("B a blink with no Tivit: the Squire's vote; the Kitten's rock",
          (first, TI.blink_other(k, "Displacer Kitten"), k.board[0].tapped),
          ((True, 0), True, False))
    g = game("tivit", lands=9)
    TI.resolve(g, CARDS["Expropriate"])
    check("C Expropriate exiles itself", names(g.graveyard), [])


def lorehold_cases():
    def mastery(paid):
        g = game("lorehold", yard=[
            "Path to Exile", "Swords to Plowshares", "Generous Gift"])
        LO.resolve_spell(g, CARDS["Mizzix's Mastery"], paid)
        return g.m["mastery_copies"]
    check("D Mizzix's Mastery: three overloaded, one not",
          (mastery(8), mastery(4)), (3, 1))

    g = game("lorehold")
    top = [card(f"Rock {n}", types=frozenset({"Artifact"}), cost={"gen": n})
           for n in (2, 5, 7)]
    g.library += top
    life = [o.life for o in g.opponents]
    LO.soulfire_eruption(g)
    hit = sorted(a - o.life for a, o in zip(life, g.opponents))
    kept = []
    for _ in range(2):                        # this turn's end, the next's
        kept.append(len(g.impulse))
        g.turn_cleanup()
        g.turn += 1
    check("E Soulfire Eruption: 2, 5 and 7; playable through the next turn",
          (hit, kept, len(g.impulse)), ([2, 5, 7], [3, 3], 0))

    says = {c.name for c in LIST["lorehold"][0] if c.types & LO.INSTANT_SORCERY
            and re.search(r"\bExile " + re.escape(c.name),
                          DB.find(c.name)["text"])}
    check("F the self-exiling spells are the texts'",
          sorted(says ^ (LO.SELF_EXILING & set(CARDS))), [])

    g = game("lorehold", "Guttersnipe")
    was = sum(o.life for o in g.opponents)
    g.response_cast(CARDS[LO.PERCH])
    check("G a response is a cast: 2 to each; four Birds",
          (was - sum(o.life for o in g.opponents),
           sum(p.card.name == "Bird token" for p in g.board)), (6, 4))

    g = game("lorehold", lands=2, hand=["Sol Ring"])
    g.commander_cast = False
    g.library.append(CARDS["Reforge the Soul"])
    check("H Reforge the Soul's own miracle", LO.miracle_window(g)[1], True)

    g = game("lorehold", "Storm-Kiln Artist")
    was = g.treasures
    LO.apply_spell_effects(g, CARDS["Path to Exile"], is_copy=True)
    check("I Storm-Kiln Artist hears a copy", g.treasures - was, 1)


    got = []
    for deck, cast in (("lorehold", LO.apply_spell_effects),
                       ("shilgengar", KIND["shilgengar"].resolve)):
        g = game(deck, "Guttersnipe")
        cast(g, next(c for c in LIST[deck][0]
                     if c.name.startswith("Emeria's Call")))
        got.append([OPP.is_hardy(g, p) for p in g.board])
        g.before_untap()
        got.append(any(OPP.is_hardy(g, p) for p in g.board))
    check("R Emeria's Call shields the others", got,
          [[True, False, False], False] * 2)


def shilgengar_cases():
    g = game("shilgengar", "Shilgengar, Sire of Famine", lands=3,
             yard=["Giada, Font of Hope", "Speaker of the Heavens",
                   "Righteous Valkyrie"])
    g.commander_cast, g.blood = True, 6
    was = g.your_life
    g.shilgengar_ultimate()
    check("J the Valkyrie hears both: 2 + 1", g.your_life - was, 3)
    g = game("shilgengar", "Sol Ring", lands=2)
    a = g.ult_payment()
    g = game("shilgengar", "Sol Ring", lands=3)
    check("K no Sol Ring in {W/B}{W/B}{W/B}",
          (a, g.ult_payment() is not None), (None, True))


def azusa_cases():
    g = game("azusa", "Wooded Foothills")
    g.land_step()
    check("L a fetchland already out is cracked",
          ("Wooded Foothills" in names(g.graveyard), g.m["idle_fetches"]),
          (True, 1))
    g = game("azusa", yard=["Kozilek, Butcher of Truth", "Regrowth"])
    was = len(g.library)
    g.titan_shuffle()
    check("M Kozilek shuffles the graveyard in",
          (len(g.graveyard), len(g.library) - was), (0, 2))
    g = game("azusa", "Greater Good", "Ancient Greenwarden")
    g.board[1].counters = 2
    g.greater_good_step()
    check("N Greater Good: seven, less three",
          (len(g.hand), "Ancient Greenwarden" in names(g.graveyard)),
          (4, True))
    g = game("azusa", "Ashaya, Soul of the Wild", "Quirion Ranger", lands=3)
    # Ashaya, the Ranger and the Avenger are Forests beside the three.
    perm = EN.Permanent(card=CARDS["Avenger of Zendikar"], sick=True)
    g.board.append(perm)
    g.etb(perm.card, perm)
    check("O Avenger of Zendikar: six lands, six Plants",
          sum(p.card.name == "Plant token" for p in g.board), 6)


def other_cases():
    g = game("karlov", "Dawn of Hope", lands=9)
    KA.dawn_soldiers(g)
    made = [p for p in g.board if p.card.name == "Soldier token"]
    check("P Dawn of Hope: two Soldiers of nine mana, lifelink",
          (len(made), all(p.card.lifelink for p in made)), (2, True))

    g = game("rendmaw", "Forest")
    baba = card("Baba Lysaga, Night Witch", power=3, toughness=3)
    for c in (baba, card("Rock", types=frozenset({"Artifact"})),
              card("Aura", types=frozenset({"Enchantment"})),
              card("Bear", power=2, toughness=2)):
        g.board.append(EN.Permanent(card=c, sick=False))
    was = g.your_life
    RE.activations(g)
    RE.activations(g)
    got = (g.m["baba_activations"], g.your_life - was)
    g = game("rendmaw", lands=2, yard=["Grave Titan"])
    for c in (card("Cauldron of Essence", types=frozenset({"Artifact"})),
              card("Bear", power=2, toughness=2)):
        g.board.append(EN.Permanent(card=c, sick=False))
    g.board.append(EN.Permanent(card=card(
        "Swamp-ish", types=frozenset({"Land"}), is_land=True,
        produces=frozenset({"B"})), sick=False))
    RE.activations(g)
    check("Q Baba once, 3 life; the Cauldron's Bear is in the graveyard",
          (got, "Bear" in names(g.graveyard)), ((1, 3), True))


def pod_cases():
    ST.learn([dict(type_line="Creature \u2014 Rat Snail")])
    def heard(name, what):
        r = DB.find(name)
        return sorted(e[0] for e in PC.effects_of(dict(
            oracle_text=r["text"], type_line=r["type"], keywords=r["kw"]),
            name) if e[1] == what)
    check("S Totentanz: its own and nontokens'; Taborax once a turn",
          (heard("Totentanz, Swarm Piper", "token"),
           heard("Taborax, Hope's Demise", "grow"),
           heard("Wick, the Whorled Mind", "grow")),
          (["dies", "ydies"], ["turn"], ["enters"]))


def run_cases():
    PASS.clear()
    FAIL.clear()
    tivit_cases()
    lorehold_cases()
    shilgengar_cases()
    azusa_cases()
    other_cases()
    pod_cases()
    return set(FAIL)


def _one_by_one(self, cards, finality=False):
    for c in cards:
        EN.remove_card(self.graveyard, c)
    for c in cards:
        self.creature_entered(self.make_permanent(c))


MUTATIONS = {
    "nothing is transmuted": (TI, "transmute_step",
                              lambda g, first=False: False, {"A"}),
    "only Tivit is blinked": (TI, "blink_other", lambda g, s: False, {"B"}),
    "no spell exiles itself": (LO, "SELF_EXILING", set(), {"F"}),
    "the damage goes to one player": (
        LO, "deal_pod_damage",
        lambda g, n, target=None, **kw: setattr(
            g.opponents[0], "life", g.opponents[0].life - n), {"E"}),   # G adds up the table
    "a response is no cast": (LO.LoreholdGame, "response_cast",
                              lambda self, c: None, {"G"}),
    "Emeria's Call makes Angels only": (EN, "emeria_shield", lambda g: None,
                                        {"R"}),
    "Storm-Kiln Artist is deaf": (LO, "storm_kiln", lambda g, c: None, {"I"}),
    "the ultimate returns them one by one": (
        SH.ShilgengarGame, "enter_together", _one_by_one, {"J"}),
    "the pips are generic": (SH, "ULT_COSTS", ({"gen": 3},), {"K"}),
    "an idle fetch stays": (AZ.AzusaGame, "crack_idle_fetches",
                            lambda self: None, {"L"}),
    "no titan shuffles": (AZ, "ELDRAZI_TITANS", frozenset(), {"M"}),
    "Greater Good waits": (AZ.AzusaGame, "greater_good_step",
                           lambda self: None, {"N"}),
    "a creature is no land": (AZ.AzusaGame, "creature_lands",
                              lambda self: [], {"O"}),
    "no filter of a death is read": (ST, "DIE", re.compile("(?!)"), {"S"}),
    "Dawn of Hope only draws": (KA, "dawn_soldiers", lambda g: None, {"P"}),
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
        ok = broke == want
        good += ok
        print(f"   {label}: broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    n = len(MUTATIONS)
    print(f"{good} passed, {n - good} failed ({n} mutations, exact sets)")
    return 0 if good == n else 1


if __name__ == "__main__":
    sys.exit(main())
