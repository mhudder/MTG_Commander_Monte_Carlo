#!/usr/bin/env python3
"""A keyword granted to one creature, read by the pod's combat (§0z321):
`opponents.keyword_granted` and the Saga engine's `keyword_granted` hook.

    python -m tests.test_keyword_grants
    python -m tests.test_keyword_grants --mutate   # 2 mutations, exact sets

The generated TRAMPLE / FIRST_STRIKE / DOUBLE_STRIKE sets hold a card's own
keywords by name, so "target creature gains trample until end of turn" was
blind and six Sagas printed PARTLY for it.

CASES, on the owner's Dathon list's engine:
  (The creatures are Destiny Spinner and Birds of Paradise: neither has any
  of the three keywords of its own.)
  KG1 Summon: Titan III: the creature it pumps has trample, another does not;
      after the cleanup (`end_turn`), neither
  KG2 Triumph of Gerrard III: the best creature has first strike, and not
      double strike
  KG3 Origin of Spider-Man III: double strike, which is first strike too
  KG4 Vision of the Unspeakable (a token) has its own trample
  KG5 `granted_keywords` False: none of it (the blind reading)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  granted_keywords False (cfg)            -> KG1, KG2, KG3, KG4
  the engine's hook answers False         -> KG1, KG2, KG3, KG4
(KG5 sets the switch itself, so neither reaches it.)
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.saga as SA
from edhmc.decks import dathonlist_v1 as DL
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, CMD = DL.build()
CARD = {c.name: c for c in DECK}


QUIET = []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    if QUIET:
        return
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(**cfg):
    g = SA.SagaGame(list(DECK), CMD, dict(DEFAULT_CFG, turns=20,
                                          **{**cfg, **CFG}), 1)
    g.board = EN.Board()
    g.hand, g.graveyard, g.lore = [], [], {}
    g.turn = 3
    for _ in range(4):
        g.board.append(EN.Permanent(card=CARD["Forest"], sick=False))
    return g


def put(g, card):
    return g.make_permanent(card, sick=False)


def keys(g, p):
    return (OPP.trample_of(g, p), OPP.first_strike_of(g, p),
            OPP.double_strike_of(g, p))


def run_cases(cfg=None):
    PASS.clear()
    FAIL.clear()
    g = game(**(cfg or {}))
    maw, birds = put(g, CARD["Destiny Spinner"]), put(
        g, CARD["Birds of Paradise"])
    titan = put(g, CARD["Summon: Titan"])
    SA.CHAPTERS["Summon: Titan"][3](g, titan)
    turn = (OPP.trample_of(g, maw), OPP.trample_of(g, birds))
    g.end_turn()
    check("KG1 Summon: Titan III: the pumped creature tramples, another does "
          "not; neither after the cleanup",
          (turn, OPP.trample_of(g, maw)), ((True, False), False))

    g = game(**(cfg or {}))
    maw = put(g, CARD["Destiny Spinner"])
    SA.CHAPTERS["Triumph of Gerrard"][3](g, maw)
    check("KG2 Triumph of Gerrard III: first strike, not double strike",
          keys(g, maw), (False, True, False))

    g = game(**(cfg or {}))
    maw = put(g, CARD["Destiny Spinner"])
    SA.CHAPTERS["Origin of Spider-Man"][3](g, maw)
    check("KG3 Origin of Spider-Man III: double strike, so first strike",
          keys(g, maw), (False, True, True))

    g = game(**(cfg or {}))
    vision = g.make_permanent(SA.VISION, sick=False, is_token=True) \
        if "is_token" in SA.SagaGame.make_permanent.__code__.co_varnames \
        else put(g, SA.VISION)
    check("KG4 Vision of the Unspeakable, a token, tramples",
          OPP.trample_of(g, vision), True)
    return set(FAIL)


def run_all():
    run_cases()
    held = list(PASS), list(FAIL)
    QUIET.append(1)                 # the blind leg: its failures are KG5's
    run_cases({"granted_keywords": False})
    QUIET.clear()
    blind = not any(lab in PASS for lab in ("KG1", "KG2", "KG3", "KG4"))
    PASS[:], FAIL[:] = held
    check("KG5 granted_keywords False: no granted keyword is read", blind,
          True)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return set(FAIL)


def main():
    if not MUTATE:
        return 1 if run_all() else 0
    real = SA.SagaGame.keyword_granted
    muts = [
        ("granted_keywords False", {"KG1", "KG2", "KG3", "KG4"},
         {"granted_keywords": False}, None),
        ("the engine's hook answers False", {"KG1", "KG2", "KG3", "KG4"},
         None, lambda: setattr(SA.SagaGame, "keyword_granted",
                               lambda self, perm, kw: False)),
    ]
    bad = 0
    for label, want, cfg, patch in muts:
        CFG.clear()
        if cfg:
            CFG.update(cfg)
        if patch:
            patch()
        try:
            got = run_all()
        finally:
            SA.SagaGame.keyword_granted = real
            CFG.clear()
        ok = got == want
        bad += not ok
        print(f"\n{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    print(f"{len(muts) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
