#!/usr/bin/env python3
"""Item 24's last answers (§0z138), all under `pod_threats`: Damn's
single-target mode, the voting answers, the attack taxes, and what a
sweeper's scope reaches.

    python -m tests.test_route_answers
    python -m tests.test_route_answers --mutate   # 8 mutations, exact sets

Texts (Scryfall, 2026-10-14): Damn "Destroy target creature ... Overload
{2}{W}{W}"; Council's Judgment "each player votes for a nonland permanent you
don't control. Exile each permanent with the most votes or tied for most
votes"; Vault 11, chapters II and III, "Each player secretly votes for up to
one creature ... destroy each creature with the most votes or tied for most
votes"; Ghostly Prison and Propaganda "Creatures can't attack you unless
their controller pays {2} for each creature they control that's attacking
you".

CASES (the pod's real decks, their boards set by hand, any permanent of
theirs a target)
  A  Damn's single-target reach comes from its census clause (a creature);
     the mode is ready only under `pod_threats`, with the knob on, and with a
     creature of theirs out
  B  the mode a cast is priced at: single when the gate refuses the wrath,
     single when the gate wants it but the overload cannot be paid, the
     overload when it can; never off `pod_threats`
  C  end to end, tivit's main phase with {B}{B}: Damn is cast at the creature,
     it dies, and the wrath half does not resolve (your creature lives)
  D  Council's Judgment: one vote against three loses; Tivit plus Ballot
     Broker ties three-all and the tie exiles the artifact
  E  Vault 11: winning kills their creature; losing kills your most-wanted
     creature (not an indestructible one); a tie takes both
  F  the hold: Council's Judgment waits while nothing is out under
     `pod_threats`, and is never held off it
  G  the tax: `ATTACK_TAX` is generated (both cards, {2}); through-share 1
     with none out, 0.5 with one, 0.25 with both, 1 off `pod_threats`
  J  the pod's chip damage at you is scaled by the through-share (one
     Prison in both legs; deflect 0 against 0.5)
  L  a sweeper takes what its scope reaches: Damnation their creature and
     not their artifact, Ondu Inversion both

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the single-target mode is never ready              -> A, B, C
  the overload's affordability is ignored            -> B
  a single cast resolves the wrath as well           -> C
  a tied council loses (Judgment)                    -> D
  Vault 11 never takes your creature                 -> E
  the hold ignores the voting answers                -> F
  the taxes let everything through                   -> G, J
  every sweeper takes every permanent                -> L
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_permanents as PP
import edhmc.tivit as T
import edhmc.voting as V
from edhmc.decks import _evasion
from edhmc.decks import karlov_v2 as KM
from edhmc.decks import tivit_v1 as TM
from edhmc.experiment import DEFAULT_CFG, POD_PRE_COMBAT

# §0z243: THE POD BEFORE ITEM 50'S FLIP, NAMED. This file pins a mechanism
# that is not the pod's mana, on opponents set up by hand with none; under
# the flipped pod its event would be gated by that mana instead. Set after
# the flip, no expectation changed; the mana model's own tests are
# tests/test_pod_*.py.
from edhmc.experiment import POD_PRE_ITEM50 as _PRE_ITEM50  # noqa: E402
DEFAULT_CFG = dict(DEFAULT_CFG, **_PRE_ITEM50)

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
# The pod's real decks, any creature or permanent of theirs a target.
TABLE = dict(pod_real_decks=True, pod_mana=True, pod_permanents=True,
             answer_permanents="all")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def find(module, name):
    deck, cmd = module.build()
    pool = list(deck) + [cmd] + [v for v in vars(module).values()
                                 if isinstance(v, EN.Card)]
    return next(c for c in pool if c.name == name)


def creature(o, n=1):
    for _ in range(n):
        o.bodies.append(OPP.PodBody(3, 3, False, 3))
        o.body_tapped.append(False)
        o.creatures += 1.0


def artifact(o):
    card = next(c for c in PD.cards() if c.name == "Mindcrank")
    perm = PP.PodPerm(card.data)
    perm.card = card
    o.perms.append(perm)


def tgame(**cfg):
    deck, cmd = TM.build()
    g = T.TivitGame(list(deck), cmd,
                    dict(DEFAULT_CFG, **{**TABLE, "pod_threats": True, **cfg}),
                    1)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.library = [EN.Card(name=f"L{i}", types=frozenset({"Creature"}))
                 for i in range(30)]
    g.turn = 6
    g.your_life = 40.0
    g.commander_cast = True
    for o in g.opponents:
        o.life, o.creatures, o.alive, o.counters_left = 40.0, 0.0, True, 0
        o.perms, o.bodies, o.body_tapped = [], [], []
    return g


def put(g, module, name, n=1):
    for _ in range(n):
        g.board.append(EN.Permanent(card=find(module, name), sick=False))


def body(g, power, threat=None, name=None):
    c = EN.Card(name=name or f"Body{power}", types=frozenset({"Creature"}),
                power=power, toughness=power, threat=threat)
    p = EN.Permanent(card=c, sick=False, base_p=power, base_t=power)
    g.board.append(p)
    return p


def run_cases():
    global PASS, FAIL
    PASS, FAIL = [], []
    damn = find(TM, "Damn")

    ready = []
    for cfg, piece in (({}, creature), ({"pod_threats": False}, creature),
                       ({"overload_single_target": False}, creature),
                       ({}, artifact)):
        g = tgame(**cfg)
        piece(g.opponents[0])
        ready.append(OPP.single_target_ready(g, damn))
    check("A Damn's reach from its clause; ready only at their creature",
          (OPP.SINGLE_TARGET["Damn"], ready),
          (OPP.Reach(frozenset({"Creature"}), 1, 99, 0, destroys=True,
                     name="Damn"),
           [True, False, False, False]))

    base, over = {"B": 2}, OPP.OVERLOAD_WIPES["Damn"]
    four = [frozenset({"W"}), frozenset({"W"}), frozenset({"B"}),
            frozenset({"B"})]
    two = [frozenset({"B"}), frozenset({"B"})]
    priced = []
    # 20 power of yours shuts the gate; none with six of theirs opens it.
    for threats, mine, units in ((True, 20, four), (True, 0, two),
                                 (True, 0, four), (False, 20, four)):
        g = tgame(pod_threats=threats)
        creature(g.opponents[0])
        creature(g.opponents[1], 6)
        if mine:
            body(g, mine)
        priced.append(OPP.wipe_mode_cost(g, damn, dict(base), units) == base)
    check("B single when the gate refuses or the overload is unaffordable",
          priced, [True, True, False, False])

    g = tgame()
    put(g, TM, "Swamp", 2)
    mine = body(g, 5)
    o = g.opponents[0]
    creature(o)
    g.hand = [damn]
    T.main_phase(g)
    check("C tivit casts Damn single-target: theirs dies, yours lives",
          (damn in g.hand, len(o.bodies), mine in g.board,
           g.m["single_target_casts"], g.m["own_wipes_cast"]),
          (False, 0, True, 1, 0))

    out = []
    for extras in ((), ("Tivit, Seller of Secrets", "Ballot Broker")):
        g = tgame()
        for name in extras:
            put(g, TM, name)
        o = g.opponents[0]
        artifact(o)
        out.append((V.judgment(g), not o.perms))
    check("D Council's Judgment: 1 v 3 loses; a 3-3 tie exiles theirs",
          out, [(False, False), (True, True)])

    out = []
    for extras in (("Tivit, Seller of Secrets", "Ballot Broker",
                    "Brago's Representative"),
                   (),
                   ("Tivit, Seller of Secrets", "Ballot Broker")):
        g = tgame()
        for name in extras:
            put(g, TM, name)
        hardy = body(g, 9, threat=50.0, name="Hardy")
        hardy.card = hardy.card.__class__(**{**vars(hardy.card),
                                            "indestructible": True})
        wanted = body(g, 4, threat=20.0, name="Wanted")
        o = g.opponents[0]
        creature(o)
        V.dilemma_vault(g)
        out.append((not o.bodies, wanted in g.board, hardy in g.board))
    check("E Vault 11: win kills theirs, loss your creature, tie both",
          out, [(True, True, True), (False, False, True),
                (True, False, True)])

    judge = find(TM, "Council's Judgment")
    held = []
    for threats in (True, False):
        g = tgame(pod_threats=threats)
        held.append(OPP.hold_answer(g, judge))
        artifact(g.opponents[0])
        held.append(OPP.hold_answer(g, judge))
    check("F Council's Judgment held while nothing is out, only on the pod",
          held, [True, False, False, False])

    through = []
    for threats, names in ((True, ()), (True, ("Ghostly Prison",)),
                           (True, ("Ghostly Prison", "Propaganda")),
                           (False, ("Ghostly Prison", "Propaganda"))):
        g = tgame(pod_threats=threats)
        for name in names:
            put(g, TM, name)
        through.append(OPP.attack_tax_through(g))
    check("G the tax is generated; through 1, 0.5, 0.25, and 1 off the pod",
          ({k: _evasion.ATTACK_TAX[k] for k in ("Ghostly Prison",
                                                 "Propaganda")}, through),
          ({"Ghostly Prison": 2, "Propaganda": 2}, [1.0, 0.5, 0.25, 1.0]))

    lost = []
    # The Prison is on the board in both legs: it carries threat, so its
    # presence moves your share of the swing on its own. The legs differ in
    # the tax alone (§0z137: drive both legs through the same steps).
    for d in (0.0, 0.5):
        # The formula chip (the pre-combat pod): the share let through
        # scales it exactly, which a combat with blocks would not.
        g = tgame(attack_tax_deflect=d, **{**POD_PRE_COMBAT,
                                           "pod_real_decks": False})
        put(g, TM, "Ghostly Prison")
        for i, x in enumerate(g.opponents):
            x.creatures = 4.0
        for i in range(len(g.opponents)):
            OPP.chip_damage_seat(g, i)
        lost.append(40.0 - g.your_life)
    check("J the pod's chip damage at you halves at deflect 0.5, one Prison",
          (lost[0] > 0, abs(lost[1] * 2 - lost[0]) < 1e-9), (True, True))

    damnation = find(KM, "Damnation")
    ondu = EN.Card(name="Ondu Inversion", types=frozenset({"Sorcery"}),
                   tags=("wipe",))
    out = []
    for card in (damnation, ondu):
        g = tgame()
        o = g.opponents[0]
        creature(o)
        artifact(o)
        OPP.resolve_own_wipe(g, card=card)
        out.append((len(o.bodies), len(o.perms)))
    check("L a sweeper takes what its scope reaches",
          out, [(0, 1), (0, 0)])

    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Item 24's last answers (§0z138)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_wmc, real_resolve = OPP.wipe_mode_cost, OPP.resolve_own_wipe
    real_destroy = OPP.destroy

    def no_afford(g, card, base, units=None):
        return real_wmc(g, card, base, None)

    def double(g, spare_own=False, card=None):
        g.single_cast = None
        return real_resolve(g, spare_own=spare_own, card=card)

    def judgment_tie_loses(g, name="Council's Judgment"):
        # `voting.judgment` with `won = mine > against`: a tie loses.
        mine, against = V.council_votes(g)
        pick = OPP.answer_target(g, OPP.VOTE_ANSWERS[name])
        if mine > against and pick is not None:
            OPP.remove_threat_piece(g, *pick)
            return True
        return False

    def spare_yours(g, perm, roll=None, destroys=None, kind=None):
        return False

    def vault_spares(g, name="Vault 11: Voter's Dilemma"):
        OPP.destroy = spare_yours
        try:
            return real_vault(g, name)
        finally:
            OPP.destroy = real_destroy

    real_vault = V.dilemma_vault

    muts = {
        "the single-target mode is never ready":
            ({"A", "B", "C"}, OPP, "single_target_ready",
             lambda g, card: False),
        "the overload's affordability is ignored":
            ({"B"}, OPP, "wipe_mode_cost", no_afford),
        "a single cast resolves the wrath as well":
            ({"C"}, OPP, "resolve_own_wipe", double),
        "a tied council loses (Judgment)":
            ({"D"}, V, "judgment", judgment_tie_loses),
        "Vault 11 never takes your creature":
            ({"E"}, V, "dilemma_vault", vault_spares),
        "the hold ignores the voting answers":
            ({"F"}, OPP, "vote_answers_on", lambda g: False),
        "the taxes let everything through":
            ({"G", "J"}, OPP, "attack_tax_through",
             lambda g: 1.0),
        "every sweeper takes every permanent":
            ({"L"}, PP, "swept",
             lambda g, card, scope, x=None: [
                 (o, p) for o in OPP.living(g) for p in o.perms]),
    }
    bad = 0
    for label, (want, mod, name, fn) in muts.items():
        print(f"-- {label}")
        orig = getattr(mod, name)
        setattr(mod, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(mod, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
