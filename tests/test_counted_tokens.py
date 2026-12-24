#!/usr/bin/env python3
"""§0z380: a wipe that takes artifacts takes the artifact tokens an engine
keeps as a COUNT -- Treasures, Clues, Food, Blood, Powerstones -- and the
Treasures an opponent holds. A token has mana value 0.

    python -m tests.test_counted_tokens
    python -m tests.test_counted_tokens --mutate   # 5 mutations, exact sets

Opponent 0 casts each wipe by its own text (`pod_decks.sweep`) at a battlefield
set by hand, nothing in your hand.

CASES
  A  rendmaw, Vandalblast overloaded: an artifact and 5 Treasures go
  B  NEIGHBOUR: a wrath of creatures, and one of mana value 3 or more, leave
     the 5 Treasures
  C  tivit, destroyed: Treasures, Clues, Food and Powerstones all go;
     Nadier's Nightblade hears 5 leave (5 each, 15) though it dies in the same
     wipe, and Marionette Master 5 artifacts die (4 each, at one player)
  D  exiled (Farewell): Nightblade hears them, Marionette Master does not
  E  indestructible for the event, and Avacyn: "destroy" leaves them, exile
     does not
  F  azusa's Treasures (`bonus_mana`) and Clues; shilgengar's Blood
  G  the opponents: one holding 3 Treasures and 5 untapped has 2 left; one that
     has already spent two of its 3 (1 untapped) has 0; the caster of
     "artifacts your opponents control" keeps its own
  H  YOUR Farewell: with one 2-mana artifact on the other side and 8 Treasures
     of yours the pilot leaves artifacts alone; with 3 dear ones there it takes
     them, their Treasures and yours

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  your counted tokens stay (the old gap)        -> A, C, D, E, F, H
  every wipe takes them                         -> B
  indestructible does not save them             -> E
  the opponents' Treasures stay                 -> G, H
  the pilot counts its own at nothing           -> H
"""
import random
import sys

import edhmc.azusa as AZ
import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_permanents as PP
import edhmc.shilgengar as SH
from edhmc.experiment import DEFAULT_CFG
from edhmc.registry import DECKS
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
FAREWELL = ("all", "exile", "CAE", 99, 99, 0, 0)
RUIN = ("theirs", "destroy", "CAEP", 99, 99, 0, 0)


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(deck, *names):
    """A game of this deck: these permanents of yours and nothing else."""
    d = DECKS[deck]
    cards, cmd = d.build()
    cfg = dict(DEFAULT_CFG, pod_responses=False)
    g = make(deck, list(cards), cmd, cfg)
    P.quiet(g)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    for n in names:
        put(g, n)
    return g


def make(deck, cards, cmd, cfg):
    import edhmc.lorehold as LH
    import edhmc.rendmaw as RM_
    import edhmc.tivit as TV
    if deck == "rendmaw":
        return RM_.Game(cards, cmd, cfg, random.Random(1), seed_for_pod=1)
    cls = {"tivit": TV.TivitGame, "azusa": AZ.AzusaGame,
           "shilgengar": SH.ShilgengarGame, "lorehold": LH.LoreholdGame}[deck]
    return cls(cards, cmd, cfg, 1)


def put(g, name, *types):
    g.board.append(EN.Permanent(card=EN.Card(
        name=name, types=frozenset(types or ("Creature",)), power=1,
        toughness=1, cost={"gen": 3}), sick=False))


def wipe(g, a):
    PD.sweep(g, g.opponents[0], a, (0.999,) * 8, "a test wipe")


def tivit(*names):
    g = game("tivit", *names)
    g.tokens.update(Treasure=2, Clue=1, Food=1, Powerstone=1)
    g.treasures_tapped = 1
    return g


def run_cases():
    PASS.clear()
    FAIL.clear()

    blast = P.CARD["Vandalblast"].data
    g = game("rendmaw")
    put(g, "Relic", "Artifact")
    g.treasures = 5
    wipe(g, ("theirs",) + blast[1:])
    check("A Vandalblast overloaded: the artifact and 5 Treasures",
          (len(g.board), g.treasures, g.m["pod_wipe_tokens"]), (0, 0, 5))

    got = []
    for a in (("all", "destroy", "C", 99, 99, 0, 0),
              ("all", "destroy", "CAE", 99, 99, 3, 0)):
        g = game("rendmaw", "Bear")
        g.treasures = 5
        wipe(g, a)
        got.append((len(g.board), g.treasures))
    check("B creatures only, or mana value 3 or more: they stay", got,
          [(0, 5), (0, 5)])

    out = {}
    for fate, a in (("destroy", RUIN), ("exile", FAREWELL)):
        g = tivit("Nadier's Nightblade", "Marionette Master")
        life = sum(o.life for o in g.opponents)
        wipe(g, a)
        out[fate] = (sum(g.tokens.values()), g.treasures_tapped, len(g.board),
                     g.m["token_drain"], g.m["artifact_drain"],
                     life - sum(o.life for o in g.opponents))
    check("C tivit, destroyed: every pile, Nightblade 15, the Master 20",
          out["destroy"], (0, 0, 0, 15.0, 20.0, 35.0))
    check("D tivit, exiled: every pile, Nightblade 15, the Master nothing",
          out["exile"], (0, 0, 0, 15.0, 0, 15.0))

    got = []
    for how in ("event", "Avacyn, Angel of Hope"):
        for fate in ("destroy", "exile"):
            g = game("lorehold", *([] if how == "event" else [how]))
            g.treasures, g.tapped_treasures = 3, 1
            with OPP.event_indestructible(g, how == "event"):
                wipe(g, ("theirs", fate, "A", 99, 99, 0, 0))
            got.append(g.treasures + g.tapped_treasures)
    check("E indestructible: destroy leaves all 4, exile none", got,
          [4, 0, 4, 0])

    g = game("azusa")
    g.bonus_mana = [AZ.TreasureMana(frozenset("G")) for _ in range(2)]
    g.clues = 3
    wipe(g, RUIN)
    s = game("shilgengar")
    s.blood, s.treasures = 4, 1
    wipe(s, RUIN)
    check("F azusa's Treasures and Clues, shilgengar's Blood",
          (g.bonus_mana, g.clues, g.m["pod_wipe_tokens"], s.blood,
           s.treasures, s.m["pod_wipe_tokens"]), ([], 0, 5, 0, 0, 5))

    g = game("rendmaw")
    for o, mana in zip(g.opponents, (4.0, 5.0, 1.0)):
        o.treasures, o.mana_left = 3.0, mana
    wipe(g, ("theirs",) + blast[1:])
    check("G the opponents' Treasures, less what they had spent",
          [(o.treasures, o.mana_left) for o in g.opponents],
          [(3.0, 4.0), (0.0, 2.0), (0.0, 0.0)])

    got = []
    farewell = next(c for c in DECKS["lorehold"].build()[0]
                    if c.name == "Farewell")
    for theirs in (("Mind Stone",), ("Gilded Lotus",) * 3):
        g = game("lorehold")
        g.treasures = 8
        o = P.perms(g.opponents[1], *theirs)
        o.treasures, o.mana_left = 2.0, 2.0
        OPP.resolve_own_wipe(g, card=farewell)
        got.append((g.treasures, len(o.perms), o.treasures))
    check("H your Farewell prices your Treasures, and takes them", got,
          [(8, 1, 2.0), (0, 0, 0.0)])
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("§0z380: artifact tokens kept as a count\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    resolve, sweep_, worth = (OPP.resolve_wrath, OPP.sweep_counted_tokens,
                              OPP.counted_tokens)

    def always(*a, **k):
        return resolve(*a, **{**k, "tokens": True})

    def hers(g, letters, real=PP._your_worth):
        OPP.counted_tokens = lambda g: 0
        try:
            return real(g, letters)
        finally:
            OPP.counted_tokens = worth

    muts = {
        "your counted tokens stay": (set("ACDEFH"), [
            (OPP, "sweep_counted_tokens", lambda g, fate: 0)]),
        "every wipe takes them": ({"B"}, [(OPP, "resolve_wrath", always)]),
        "indestructible does not save them": ({"E"}, [
            (OPP, "sweep_counted_tokens", lambda g, fate: sweep_(
                g, "dies" if fate == "destroy" else fate))]),
        "the opponents' Treasures stay": ({"G", "H"}, [
            (OPP, "rival_treasures_lost", lambda g, o: 0)]),
        "the pilot counts its own at nothing": ({"H"}, [
            (PP, "_your_worth", hers)]),
    }
    bad = 0
    for label, (want, patches) in muts.items():
        print(f"-- {label}")
        saved = [(m, n, getattr(m, n)) for m, n, _ in patches]
        for m, n, val in patches:
            setattr(m, n, val)
        try:
            broke = run_cases()
        finally:
            for m, n, val in saved:
                setattr(m, n, val)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if ok else 'MISMATCH'}\n")
    print(f"{len(muts) - bad} of {len(muts)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
