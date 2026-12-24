#!/usr/bin/env python3
"""§0z263 (was §0z255): Angel of Serenity's ETB, a census answer.

    python -m tests.test_serenity
    python -m tests.test_serenity --mutate   # 4 mutations, exact sets

    "When this creature enters, you may exile up to three other target
    creatures from the battlefield and/or creature cards from graveyards.
    When this creature leaves the battlefield, return the exiled cards to
    their owners' hands."            ({4}{W}{W}{W}; Scryfall 2026-11-25)

The census missed the card -- its exile rule read "(another )?target" --
and §0z255 read it by hand in shilgengar. Since §0z263 the rule reads
"(an)?other target" and `answer_reach` reads "up to three" through twenty
characters, not twelve, so `opponents.ANSWERS` has it: its cast answers
from `countered` (`answer_pod_threat`), every other entry from
`answer_on_entry` (shilgengar's `ETB_RETURN_KNOBS`; no switch since Stage 3.4).

CASES (opponent 0 has the permanents out; the others nothing)
  A  the cast's answer, an artifact and three creatures out: the three
     creatures leave, the artifact stays
  B  a return (`make_permanent`), one creature: it leaves
  C  four creatures, a return: exactly three leave
  D  only an artifact, a return: nothing leaves; the entry counted
  (E read `serenity_etb_returns=False`, the old cast-only ETB; it went with
  the switch in Stage 3.4, §0z335.)
  F  the census clause reads three creature targets (`answer_reach`)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  ETB_RETURN_KNOBS without Serenity               -> B, C, D
  (was "serenity_etb_returns=False everywhere" -> B, C until Stage 3.4
  removed the switch. Its stand-in drops the card from the set the entry
  path reads, which also skips the entry counter D reads -- the switch kept
  the count -- so D is in this set, written before its run.)
  Serenity's reach cut to one target             -> A, C
  Serenity's reach reaches artifacts too         -> A, D
  answer_reach misses "up to three other"        -> F

UNMUTATED (§0z15): none.
"""
import sys

import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_permanents as PP
import edhmc.shilgengar as S
from edhmc.decks import _removal
from tests import test_oracle_remainder as B

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
EXTRA_CFG = {}
NAME = "Angel of Serenity"
REAL_KNOBS = dict(S.ETB_RETURN_KNOBS)
CREATURE, ARTIFACT, ENCHANTMENT = "Creature", "Artifact", "Enchantment"
# Cards of the pod's decks with no role of their own.
PLAIN = {ARTIFACT: "Mindcrank", ENCHANTMENT: "Authority of the Consuls"}
# The pod's real decks, any creature or permanent of theirs a target.
TABLE = dict(pod_real_decks=True, pod_mana=True, pod_permanents=True,
             answer_permanents="all")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def put(o, kind):
    """A creature, or a real noncreature permanent, of opponent `o`."""
    if kind == CREATURE:
        o.bodies.append(OPP.PodBody(3, 1))       # cheaper than the rest
        o.body_tapped.append(False)
        o.creatures += 1.0
        return
    card = next(c for c in PD.cards() if c.name == PLAIN[kind])
    perm = PP.PodPerm(card.data)
    perm.card = card
    o.perms.append(perm)


def game(pieces, **cfg):
    g = B.fresh("shilgengar", **{**TABLE, **EXTRA_CFG, **cfg})
    g.turn = 3
    for o in g.opponents:
        o.perms = []
    for kind in pieces:
        put(g.opponents[0], kind)
    return g, g.opponents[0]


def out(g, o):
    """What opponent `o` still has out, by card type."""
    kind = {letter: t for t, letter in PP.LETTER.items()}
    return (tuple(kind[p.types] for p in o.perms)
            + (CREATURE,) * len(o.bodies))


def angel():
    return B.card("shilgengar", NAME)


def run_cases():
    PASS.clear()
    FAIL.clear()

    g, o = game((ARTIFACT, CREATURE, CREATURE, CREATURE))
    OPP.answer_pod_threat(g, angel())
    check("A the cast: three creatures leave, the artifact stays",
          out(g, o), ("Artifact",))

    g, o = game((CREATURE,))
    g.make_permanent(angel())
    check("B a return: the creature leaves", out(g, o), ())

    g, o = game((CREATURE,) * 4)
    g.make_permanent(angel())
    check("C four creatures: three leave", out(g, o), ("Creature",))

    g, o = game((ARTIFACT,))
    g.make_permanent(angel())
    check("D only an artifact: nothing leaves, the entry counted",
          (out(g, o), g.m["etb_answer_returns"]), (("Artifact",), 1))

    r = OPP.answer_reach(_removal.INTERACTION[NAME][2])
    check("F the census clause: three creature targets",
          (sorted(r.types), r.n), (["Creature"], 3))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("§0z263: Angel of Serenity\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real = OPP.ANSWERS[NAME]
    real_reach = OPP.answer_reach

    def set_cfg(v):
        EXTRA_CFG.clear()
        EXTRA_CFG.update(v)

    def set_answer(v):
        OPP.ANSWERS[NAME] = v

    def set_knobs(v):
        S.ETB_RETURN_KNOBS.clear()
        S.ETB_RETURN_KNOBS.update(v)

    def set_reach(v):
        OPP.answer_reach = v

    def twelve(clause):
        r = real_reach(clause)
        return r._replace(n=1) if "three other target" in clause.lower() else r

    muts = {
        "ETB_RETURN_KNOBS without Serenity": (
            {"B", "C", "D"}, set_knobs,
            {k: v for k, v in REAL_KNOBS.items() if k != NAME}, REAL_KNOBS),
        "Serenity's reach cut to one target": (
            {"A", "C"}, set_answer, real._replace(n=1), real),
        "Serenity's reach reaches artifacts too": (
            {"A", "D"}, set_answer,
            real._replace(types=frozenset({"Creature", "Artifact"})), real),
        "answer_reach misses 'up to three other'": (
            {"F"}, set_reach, twelve, real_reach),
    }
    bad = 0
    for label, (want, setter, value, restore) in muts.items():
        print(f"-- {label}")
        setter(value)
        try:
            broke = run_cases()
        finally:
            setter(restore)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if ok else 'MISMATCH'}\n")
    print(f"{len(muts)} mutations, {len(muts) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
