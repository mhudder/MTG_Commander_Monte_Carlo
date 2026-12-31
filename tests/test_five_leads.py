#!/usr/bin/env python3
"""Pin the wide search's five leaders, in six decks (§0z395, §0z401).

    python -m tests.test_five_leads
    python -m tests.test_five_leads --mutate   # 9 mutations, exact sets

Oracle text from api.scryfall.com, 2026-12-30, verbatim on each Proposal.

CASES
  EW1  Essence Warden (azusa): 1 life for a creature, for a token and for
       Dryad Arbor; none for herself, a Forest or an artifact
  EW2  (rendmaw) a Bird under each of four players is 4 life, 3 with one out
  EW3  an opponent's two tokens are 2 life
  EW4  a creature given back to you did not enter; Grist is no creature here
  EW5  a token copy of her is heard by her, and then both hear a creature
  TC1  True Conviction: a 2/2 deals 4 to a player and gains 4; without it 2, 0
  LR1  Return to the Light Realms: the creature and the artifact enter, the
       land and the sorcery stay, and nothing was cast
  LR2  not cast for a graveyard of a land and a sorcery; cast for one rock
  SS1  Scour for Scrap: the best artifact found, the best dead one back
  SS2  with no artifact in the graveyard, one card
  ST1  Splinter's Technique finds the loop's missing half
  ST2  sneaked for {1}{B}: the unblocked token is gone, the card is in hand,
       and two of four lands are tapped
  ST3  not for the commander, nor for a creature that costs five
  ST4  `sneak_hold`: it waits in main phase 1 for a cheap attacker, and not in
       main phase 2; off, the default, in neither

MUTATIONS, WRITTEN BEFORE THE FIRST RUN, exact sets:
  Essence Warden is a stranger              -> EW1, EW2, EW3, EW5
  she is deaf to the pod                    -> EW2, EW3
  a change of control is an entering        -> EW4
  True Conviction is a stranger             -> TC1
  lands come back too                       -> LR1 (LR2 was written here
                 first: a land's mana value is 0, so the gate holds)
  every card is an artifact                 -> SS1, SS2
  sneak_spells off                          -> ST2, ST4
  sneak_give 99                             -> ST3
  the wait is unread                        -> ST4
"""
import sys

import edhmc.azusa as AZ
import edhmc.engine as EN
import edhmc.karlov as KA
import edhmc.keywords as KW
import edhmc.lorehold as LH
import edhmc.rendmaw as RM
import edhmc.shilgengar as SH
import edhmc.tivit as TV
from edhmc import opponents as OPP
from edhmc.decks import (azusa_v1, karlov_v2, lorehold_v17, rendmaw_v12,
                         shilgengar_v1, tivit_v1)
from edhmc.engine import Card, Permanent
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
EXTRA = {}
MODULES = {AZ: (AZ.AzusaGame, azusa_v1), RM: (RM.Game, rendmaw_v12),
           SH: (SH.ShilgengarGame, shilgengar_v1),
           LH: (LH.LoreholdGame, lorehold_v17), TV: (TV.TivitGame, tivit_v1),
           KA: (KA.KarlovGame, karlov_v2)}
WARDEN = azusa_v1.ESSENCE_WARDEN


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(mod, *cards, **kw):
    """Turn 6, an empty board, hand and graveyard, three opponents at 40;
    `cards` are in the library, so what they print is known."""
    EN.begin_game()
    cls, module = MODULES[mod]
    deck, cmd = module.build()
    cfg = dict(DEFAULT_CFG, turns=20, **{**EXTRA, **kw})
    g = cls(list(cards) + list(deck), cmd, cfg,
            EN.make_rng(1, cfg) if mod is RM else 1)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.turn = 6
    for o in g.opponents:
        o.life, o.creatures = 40.0, 0.0
        o.bodies = []
    KW.start(g)
    EN.wake_wardens(g)
    return g


def put(g, card, **kw):
    p = Permanent(card=card, sick=False, base_p=card.power,
                  base_t=card.toughness, **kw)
    g.board.append(p)
    return p


def bear(name="Bear", p=2, t=2, mv=2):
    return Card(name=name, types=frozenset({"Creature"}), power=p, toughness=t,
                cost={"gen": mv})


def spell(kind, mv, name, **kw):
    return Card(name=name, types=frozenset({kind}), cost={"gen": mv}, **kw)


def land(name="Forest", c="G"):
    return Card(name=name, types=frozenset({"Land"}), is_land=True,
                produces=frozenset({c}))


def gained(g, do):
    was = g.your_life
    do()
    return g.your_life - was


def listed(module, name):
    return next(c for c in module.build()[0] if c.name == name)


def warden():
    g = game(AZ, WARDEN)
    own = gained(g, lambda: put(g, WARDEN))
    check("EW1 none for herself, 1 each for creature, token, Dryad Arbor, "
          "none for a land or a rock", [own] + [gained(g, do) for do in (
              lambda: put(g, bear()),
              lambda: put(g, bear("Elf token", 1, 1), is_token=True),
              lambda: put(g, listed(azusa_v1, "Dryad Arbor")),
              lambda: put(g, land()),
              lambda: put(g, spell("Artifact", 2, "Rock")))],
          [0, 1, 1, 1, 0, 0])
    seen = []
    for out in (0, 1):
        g = game(RM, WARDEN)
        put(g, WARDEN)
        g.opponents[0].alive = not out

        def birds():
            g.goaded_birds(1)
            g.give_opponents_birds(1)
        seen.append(gained(g, birds))
    check("EW2 a Bird a player: 4, or 3 with one out", seen, [4, 3])
    g = game(AZ, WARDEN)
    put(g, WARDEN)
    check("EW3 an opponent's two tokens", gained(
        g, lambda: OPP.pod_token(g, g.opponents[1], "Beast", 3, 3, n=2)), 2)
    g = game(RM, WARDEN)
    put(g, WARDEN)
    check("EW4 given back, and Grist", (
        gained(g, lambda: g.board.taken(Permanent(card=bear()))),
        gained(g, lambda: put(g, listed(rendmaw_v12,
                                        "Grist, the Hunger Tide")))), (0, 0))
    g = game(AZ, WARDEN)
    put(g, WARDEN)
    copy = EN.token_of(WARDEN)
    check("EW5 her copy, then a creature both hear", (
        gained(g, lambda: put(g, copy, is_token=True)),
        gained(g, lambda: put(g, bear()))), (1, 2))


def conviction():
    seen = []
    for out in (False, True):
        g = game(SH)
        p = put(g, bear())
        if out:
            put(g, shilgengar_v1.TRUE_CONVICTION)
        life = g.your_life
        g.combat()
        seen.append((120 - sum(o.life for o in g.opponents),
                     g.your_life - life, p.tapped))
    check("TC1 2 and 0; 4 and 4", seen, [(2, 0, True), (4, 4, True)])


def realms():
    CARD = lorehold_v17.RETURN_TO_THE_LIGHT_REALMS
    g = game(LH)
    g.graveyard = [bear(), spell("Artifact", 3, "Rock"), land("Plains", "W"),
                   spell("Sorcery", 3, "A sorcery")]
    cast = g.m["spells_cast"]
    LH.light_realms(g)
    check("LR1 two enter, two stay, none cast", (
        sorted(p.card.name for p in g.board),
        sorted(c.name for c in g.graveyard), g.m["spells_cast"] - cast,
        g.m["realms_returns"], g.m["realms_mv"]),
        (["Bear", "Rock"], ["A sorcery", "Plains"], 0, 2, 5))
    seen = []
    for more in ([], [spell("Artifact", 2, "Rock")]):
        g = game(LH)
        g.graveyard = [land("Plains", "W"),
                       spell("Sorcery", 3, "A sorcery"), *more]
        seen.append(LH.pilot_may_cast(g, CARD))
    check("LR2 nothing to return, or a rock", seen, [False, True])


def scour():
    CARD = tivit_v1.SCOUR_FOR_SCRAP
    for label, dead, want in (
            ("SS1 the library's best and the graveyard's best",
             [spell("Artifact", 2, "Low", priority=1.0),
              spell("Artifact", 2, "High", priority=5.0),
              spell("Sorcery", 2, "No", priority=9.0)], ["Good", "High"]),
            ("SS2 nothing dead: one card",
             [spell("Sorcery", 2, "No", priority=9.0)], ["Good"])):
        g = game(TV)
        g.library = [spell("Artifact", 2, "Poor", priority=2.0),
                     spell("Artifact", 2, "Good", priority=6.0),
                     spell("Enchantment", 2, "Best", priority=12.0)]
        g.graveyard = list(dead)
        TV.resolve(g, CARD)
        check(label, sorted(c.name for c in g.hand), want)


def technique():
    CARD = karlov_v2.SPLINTERS_TECHNIQUE
    BLOOD = listed(karlov_v2, "Exquisite Blood")
    BOND = listed(karlov_v2, "Sanguine Bond")

    def g_(*mine, **kw):
        g = game(KA, CARD, **kw)
        for _ in range(4):
            put(g, land("Swamp", "B"))
        g.library = [bear("Some", mv=1), BLOOD, listed(karlov_v2, "Sol Ring")]
        g.hand = [CARD]
        return g, [put(g, c, is_token=t) for c, t in mine]
    g, _ = g_((BOND, False))
    KA.resolve(g, CARD)
    check("ST1 Exquisite Blood with the Bond out",
          (g.m["technique_found"], [c.name for c in g.hand if c is not CARD]),
          (1, ["Exquisite Blood"]))
    g, (tok,) = g_((bear("Spirit token", 1, 1), True))
    out = KW.swap(g, [tok])
    check("ST2 the token is gone, the card found, {1}{B} paid", (
        out, any(p is tok for p in g.board), len(g.hand), CARD in g.hand,
        sum(p.tapped for p in g.board), CARD in g.graveyard),
        ([], False, 1, False, 2, True))
    g, mine = g_((bear("Five", 1, 1, mv=5), False), (g.commander, False))
    out = KW.swap(g, mine)
    check("ST3 neither goes home", (len(out), CARD in g.hand), (2, True))
    seen = []
    for hold, main in ((True, 1), (True, 2), (False, 1)):
        g, mine = g_((bear("One", 1, 1, mv=1), False), sneak_hold=hold)
        g.kw.main = main
        seen.append(OPP.hold_answer(g, CARD))
    check("ST4 held in main 1, cast in main 2", seen, [True, False, False])


def run_cases():
    PASS.clear()
    FAIL.clear()
    for part in (warden, conviction, realms, scour, technique):
        part()
    return set(FAIL)


def main():
    global EXTRA
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    hears, pool = EN.warden_hears, LH.realms_pool
    muts = {
        "Essence Warden is a stranger": (
            {"EW1", "EW2", "EW3", "EW5"}, {}, [(EN, "ESSENCE_WARDEN", "x")]),
        "she is deaf to the pod": (
            {"EW2", "EW3"}, {},
            [(EN, "warden_hears", lambda g, perm=None, n=1:
              hears(g, perm, n) if perm is not None else None)]),
        "a change of control is an entering": (
            {"EW4"}, {}, [(EN.Board, "taken", EN.Board.append)]),
        "True Conviction is a stranger": (
            {"TC1"}, {}, [(SH, "CONVICTION", "x")]),
        "lands come back too": (
            {"LR1"}, {},
            [(LH, "realms_pool", lambda g: pool(g) + [
                c for c in g.graveyard if c.is_land])]),
        "every card is an artifact": (
            {"SS1", "SS2"}, {}, [(TV, "is_artifact", lambda g, c: True)]),
        "sneak_spells off": ({"ST2", "ST4"}, {"sneak_spells": False}, []),
        "sneak_give 99": ({"ST3"}, {"sneak_give": 99}, []),
        "the wait is unread": (
            {"ST4"}, {}, [(KW, "sneak_held", lambda g, c: False)]),
    }
    bad = 0
    for label, (want, extra, patches) in muts.items():
        print(f"-- {label}")
        EXTRA = extra
        old = [(o, k, getattr(o, k)) for o, k, _v in patches]
        for o, k, v in patches:
            setattr(o, k, v)
        try:
            broke = run_cases()
        finally:
            EXTRA = {}
            for o, k, v in old:
                setattr(o, k, v)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
