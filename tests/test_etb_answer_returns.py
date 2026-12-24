#!/usr/bin/env python3
"""§0z252: Angel of Despair's and Angel of the Ruins' ETBs on every entry,
not on a cast alone.

    python -m tests.test_etb_answer_returns
    python -m tests.test_etb_answer_returns --mutate   # 4 mutations, exact sets

    Angel of Despair: "When this creature enters, destroy target permanent."
    Angel of the Ruins: "When this creature enters, exile up to two target
    artifacts and/or enchantments."                    (Scryfall 2026-11-24)

Both are answers in the census (`opponents.ANSWERS`); on a CAST the
ETB resolves from `opponents.countered` (`answer_pod_threat`). Every other
entry -- the ultimate, Avacyn, Sun Titan, the upkeep and activated returns
-- goes through `ShilgengarGame.make_permanent` without `cast=True`, and
`opponents.answer_on_entry` resolves it there.

CASES
  A  Despair enters off the cast path, an opponent's creature out: it
     leaves, one entry answer
  B  Despair through `resolve` (the cast path, `cast=True`): no entry
     answer, the creature stays -- the cast's ETB is `countered`'s, not this
  C  Ruins enters off the cast path, an artifact, an enchantment and a
     creature out: the two noncreature permanents leave, the creature stays
  D  Ruins with only a creature out: a whiff, counted, the creature stays
  (E and F read `despair_etb_returns` / `ruins_etb_returns` False, the old
  cast-only ETBs; they went with the switches in Stage 3.4, §0z335.)
  G  a real return path: Avacyn's end-step return of Despair takes the
     creature
  H  `check_etb_return_knobs`: the real set passes; a stray name and an ETB
     answer with no switch each raise

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  answer_on_entry does nothing                  -> A, C, D, G
  make_permanent ignores its cast flag          -> B
  ETB_ANSWERS without Angel of the Ruins        -> C, D, H
  Ruins' reach cut to one target                -> C

UNMUTATED (§0z15): none.
"""
import sys

import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_permanents as PP
import edhmc.shilgengar as S
from tests import test_oracle_remainder as B

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DESPAIR = B.card("shilgengar", "Angel of Despair")
RUINS = B.card("shilgengar", "Angel of the Ruins")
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
        o.bodies.append(OPP.PodBody(3, 3))
        o.body_tapped.append(False)
        o.creatures += 1.0
        return
    card = next(c for c in PD.cards() if c.name == PLAIN[kind])
    perm = PP.PodPerm(card.data)
    perm.card = card
    o.perms.append(perm)


def game(pieces, **kw):
    """Your turn 3; opponent 0 has `pieces` out and nothing else; the other
    opponents have nothing, so every aim is at opponent 0."""
    g = B.fresh("shilgengar", **{**TABLE, **kw})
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


def raises(fn):
    try:
        fn()
    except SystemExit:
        return True
    return False


def run_cases():
    PASS.clear()
    FAIL.clear()

    g, o = game((CREATURE,))
    g.make_permanent(DESPAIR)
    check("A Despair off the cast path: the creature leaves",
          (out(g, o), g.m["entry_answers"]), ((), 1))

    g, o = game((CREATURE,))
    g.resolve(DESPAIR)
    check("B Despair through resolve: no entry answer, the creature stays",
          (out(g, o), g.m["entry_answers"]), (("Creature",), 0))

    g, o = game((ARTIFACT, ENCHANTMENT, CREATURE))
    g.make_permanent(RUINS)
    check("C Ruins: the artifact and enchantment leave, the creature stays",
          (out(g, o), g.m["entry_answers"]), (("Creature",), 1))

    g, o = game((CREATURE,))
    g.make_permanent(RUINS)
    check("D Ruins with only a creature out: a whiff, it stays",
          (out(g, o), g.m["entry_answers_whiffed"]), (("Creature",), 1))

    g, o = game((CREATURE,))
    g.graveyard = [DESPAIR]
    g.avacyn_queue = [DESPAIR]
    g.avacyn_returns()
    check("G Avacyn returns Despair: the creature leaves",
          (out(g, o), g.m["avacyn_returns"], g.m["entry_answers"]),
          ((), 1, 1))

    real = (not raises(S.check_etb_return_knobs),
            raises(lambda: S.check_etb_return_knobs(
                knobs={**S.ETB_RETURN_KNOBS, "Sol Ring": "x"})),
            raises(lambda: S.check_etb_return_knobs(
                knobs={"Angel of the Ruins": "ruins_etb_returns"},
                run_by=("Angel of Despair", "Angel of the Ruins"))))
    check("H the switch set is checked against the census", real,
          (True, True, True))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("§0z252: ETB answers on every entry\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_entry = OPP.answer_on_entry
    real_mp = S.ShilgengarGame.make_permanent
    real_etb = OPP.ETB_ANSWERS
    real_ruins = OPP.ANSWERS[RUINS.name]

    def ignore_cast(self, card, *a, cast=False, **k):
        return real_mp(self, card, *a, **k)

    def set_entry(v):
        OPP.answer_on_entry = v

    def set_mp(v):
        S.ShilgengarGame.make_permanent = v

    def set_etb(v):
        OPP.ETB_ANSWERS = v

    def set_ruins(v):
        OPP.ANSWERS[RUINS.name] = v

    muts = {
        "answer_on_entry does nothing": (
            {"A", "C", "D", "G"}, set_entry, lambda g, c: 0, real_entry),
        "make_permanent ignores its cast flag": (
            {"B"}, set_mp, ignore_cast, real_mp),
        "ETB_ANSWERS without Angel of the Ruins": (
            {"C", "D", "H"}, set_etb, real_etb - {RUINS.name}, real_etb),
        "Ruins' reach cut to one target": (
            {"C"}, set_ruins, real_ruins._replace(n=1), real_ruins),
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
