#!/usr/bin/env python3
"""§0z347: the creature tokens your answers give the pod, and the three
answers that are not a cast (Aura Shards, Haywire Mite, Venser's -2).

    python -m tests.test_given_tokens
    python -m tests.test_given_tokens --mutate   # 8 mutations, exact sets

Each case: a game on turn 6 with every opponent's board, permanents and
route emptied, and only what the case names put back. An opponent's route
is out ("complete") when `piece_lands` is 1, not yet played when 99.

CASES
  A  Beast Within's Beast is a 3/3 of its own: one body more, 3/3, and the
     next creature of its pool still to come (not taken unpaid)
  B  Beast Within cast at a route piece: that opponent gets the Beast, no
     one else
  C  Terastodon with one opponent's two artifact pieces out: two Elephants
     there (one for each permanent destroyed), none elsewhere
  D  a full board of seven given a Beast has eight, and still eight after
     its growth
  E  a Bird given on its own turn (Swan Song) cannot attack that turn; after
     its next untap step it can
  F  Master of Ceremonies: seat 0 money, 1 friends, 2 secrets: only seat 1 a
     Citizen
  G  Contraband Livestock's table: 9 an Ox 4/4, 10 a Boar 2/2, 20 a Goat 0/1
  H  Aura Shards, a creature entering: an enchantment piece goes; with none,
     a rock no answer is spent on otherwise; an indestructible one stays
  I  Haywire Mite in your main phase: {G} paid, the artifact piece exiled,
     2 life, the Mite in the graveyard; with no green mana, nothing
  J  Haywire Mite and a creature piece out: "noncreature", so nothing
  K  Haywire Mite on the pod's turn: a piece landing as that seat's kill
     fires is exiled; a kill three rounds off, not
  L  Venser with Tivit out and one route complete: the -2 (loyalty 2), one
     permanent back from each opponent that has one, its piece first; no
     route complete: the +1 on Tivit
  M  Kambal copies the pod's own 4/4 token at 4/4

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the token is a count, not a body (the old Benevolent Offering)
                                                  -> A, B, C, E, F, G
      (D counts creatures; M's hook is fed by the same function, but the
      stand-in still announces)
  the growth cap takes the eighth creature        -> D
  nothing is ever sick                            -> E
  the Citizen is given by `pod_gift` too          -> F
  Shards aims only at engines                     -> H
  "noncreature" read as "creature"                -> J
  the -2 never taken                              -> L
  Kambal's copy is a 1/1                          -> M
"""
import copy
import random
import sys

import edhmc.azusa as AZ_
import edhmc.engine as EN
import edhmc.house as HO_
import edhmc.opponents as OPP
import edhmc.pod_kills as KL
import edhmc.pod_permanents as PP
import edhmc.rendmaw as RM_
import edhmc.tivit as TI_
import edhmc.trostani as TR_
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.decks import tivit_v1

# These cases set the pod's board by hand: a pod with no deck (§0z348).
DEFAULT_CFG = dict(DEFAULT_CFG, pod_real_decks=False)

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
GAME = {"azusa": AZ_.AzusaGame, "house": HO_.HouseGame, "rendmaw": RM_.Game,
        "tivit": TI_.TivitGame, "trostani": TR_.TrostaniGame}
LISTS = {d: build_pending(d) for d in GAME}
BY_NAME = {c.name: c for d in GAME for c in [*LISTS[d][0], LISTS[d][1]]}
BY_NAME["Venser, Visionary Traveler"] = tivit_v1.VENSER_VISIONARY_TRAVELER


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def perm(name):
    return EN.Permanent(card=copy.copy(BY_NAME[name]), sick=False)


def game(deck, *board, seat=None, **cfg):
    cards, cmd = LISTS[deck]
    g = (RM_.Game(list(cards), cmd, dict(DEFAULT_CFG, **cfg),
                  random.Random(1), seed_for_pod=1)
         if deck == "rendmaw" else
         GAME[deck](list(cards), cmd, dict(DEFAULT_CFG, **cfg), 1))
    g.board, g.hand, g.graveyard = EN.Board(), [], []
    for x in board:
        g.board.append(perm(x))
    g.turn, g.pod_seat = 6, seat
    for o in g.opponents:
        o.bodies, o.body_tapped, o.creatures = [], [], 0.0
        o.perms, o.commander, o.next_body = [], None, 0
        o.mana_left, o.kill_turn = 0.0, 99
        o.pieces, o.piece_lands = (piece("Creature"),), [99]
    return g


def piece(kind, mv=3):
    return OPP.ThreatPiece(kind, mv, 2, 1)


def out(o, *kinds):
    """These are `o`'s whole route, all on the battlefield."""
    o.pieces = tuple(piece(k) for k in kinds)
    o.piece_lands = [1] * len(kinds)


def sizes(g):
    return [[(b.power, b.toughness) for b in OPP.pod_bodies(g, o)]
            for o in g.opponents]


def rock(hardy=False):
    return PP.PodPerm(("A", 2, "other", 0, 0, hardy))


def forest():
    return EN.Permanent(card=EN.Card(
        name="Forest", types=frozenset({"Land"}), is_land=True,
        produces=frozenset("G")), sick=False)


def run_cases():
    PASS.clear()
    FAIL.clear()

    g = game("azusa")
    o = g.opponents[0]
    OPP.pod_gift(g, o, "Beast Within")
    check("A the Beast is a 3/3 of its own", (sizes(g)[0], o.next_body),
          ([(3, 3)], 0))

    g = game("azusa")
    out(g.opponents[1], "Artifact")
    OPP.answer_pod_threat(g, BY_NAME["Beast Within"])
    check("B Beast Within at a piece: its controller's Beast", sizes(g),
          [[], [(3, 3)], []])

    g = game("azusa")
    out(g.opponents[2], "Artifact", "Artifact")
    OPP.answer_pod_threat(g, BY_NAME["Terastodon"])
    check("C Terastodon: an Elephant for each one destroyed", sizes(g),
          [[], [], [(3, 3), (3, 3)]])

    g = game("azusa")
    o = g.opponents[0]
    o.creatures = 7.0
    OPP.pod_gift(g, o, "Beast Within")
    given = o.creatures
    OPP.grow_board(g, o)
    check("D a full board keeps the one you gave it", (given, o.creatures),
          (8.0, 8.0))

    g = game("azusa", seat=0)
    o = g.opponents[0]
    OPP.pod_gift(g, o, "Swan Song")
    now = KL.attackers(o, OPP.pod_bodies(g, o))
    OPP.pod_untap(g, 0)
    check("E a Bird given on its own turn attacks on its next",
          (now, KL.attackers(o, OPP.pod_bodies(g, o)), sizes(g)[0]),
          ([], [0], [(2, 2)]))

    g = game("tivit", "Master of Ceremonies")
    g.library = list(LISTS["tivit"][0][:20])
    picks = {f"ceremonies{i}": i for i in range(3)}
    saved = TI_.crn_randrange
    TI_.crn_randrange = lambda g, name, n: picks[name]
    try:
        TI_.upkeep(g)
    finally:
        TI_.crn_randrange = saved
    check("F friends, and only friends, a Citizen", sizes(g),
          [[], [(1, 1)], []])

    g = game("house")
    for r in (9, 10, 20):
        OPP.pod_tokens_given(g, g.opponents[0], "Contraband Livestock",
                             rolled=r)
    check("G Livestock's table", sizes(g)[0], [(4, 4), (2, 2), (0, 1)])

    def shards(**kw):
        g = game("trostani", "Aura Shards")
        o = g.opponents[0]
        if "piece" in kw:
            out(o, kw["piece"])
        o.perms = list(kw.get("perms", ()))
        g.put_creature(copy.copy(BY_NAME["Trostani, Selesnya's Voice"]))
        return o.piece_lands != [1], len(o.perms)
    check("H Aura Shards: a piece, else any permanent it can destroy",
          (shards(piece="Enchantment"), shards(perms=[rock()]),
           shards(perms=[rock(hardy=True)])),
          ((True, 0), (True, 0), (True, 1)))

    def mite(kind, lands=1):
        g = game("rendmaw", "Haywire Mite")
        for _ in range(lands):
            g.board.append(forest())
        out(g.opponents[0], kind)
        life = g.your_life
        RM_.haywire_mite(g, "main")
        return (g.opponents[0].piece_lands != [1], g.your_life - life,
                [c.name for c in g.graveyard],
                sum(p.tapped for p in g.board))
    check("I Haywire Mite exiles an artifact piece for {G}",
          (mite("Artifact"), mite("Artifact", lands=0)),
          ((True, 2, ["Haywire Mite"], 1), (False, 0, [], 0)))
    check("J not a creature piece", mite("Creature"), (False, 0, [], 0))

    def on_landing(kill_in):
        g = game("rendmaw", "Haywire Mite", seat=1)
        g.board.append(forest())
        o, t = g.opponents[1], OPP.pod_turn(g)
        o.pieces, o.piece_lands = (piece("Artifact"),), [t]
        o.kill_turn, o.route = t + kill_in, "combo"
        g.pod_pieces_window()
        return o.piece_lands != [t]
    check("K the Mite at a landing piece, only as the kill fires",
          (on_landing(0), on_landing(3)), (True, False))

    def venser(*route):
        g = game("tivit", "Venser, Visionary Traveler",
                 "Tivit, Seller of Secrets")
        next(p for p in g.board if "Venser" in p.card.name).counters = 4
        out(g.opponents[0], *route)
        if len(route) > 1:
            g.opponents[0].piece_lands[1] = 99
        g.opponents[0].perms = [rock()]
        g.opponents[1].perms = [rock()]
        TI_.walker_step(g)
        v = next(p for p in g.board if "Venser" in p.card.name)
        return (v.counters, g.venser_return,
                g.opponents[0].piece_lands[0] != 1,
                [len(o.perms) for o in g.opponents])
    check("L Venser's -2 at a complete route, else the +1",
          (venser("Creature"), venser("Creature", "Artifact")),
          ((2, False, True, [1, 0, 0]), (5, True, False, [1, 1, 0])))

    g = game("tivit", "Kambal, Profiteering Mayor", seat=0)
    PP._token(g, g.opponents[0], PP.PodPerm(("E", 5, "tokens", 4, 4, False)))
    check("M Kambal copies the pod's 4/4",
          [(g.power_of(p), g.toughness_of(p), p.tapped)
           for p in g.board if p.is_token], [(4, 4, True)])
    return set(FAIL)


def counted(g, o, kind, p, t, fly=False, n=1, announce=True, heard=True):
    """The old path: the count alone, so the next creatures of its pool."""
    o.creatures += n
    hook = getattr(g, "pod_tokens_enter", None)
    if announce and hook is not None:
        hook(kind, n, p, t)


REAL_GIFT = OPP.pod_gift
REAL_ANSWERED = PP.answered
REAL_KAMBAL = TI_.pod_tokens_enter


def gift_and_token(g, o, name, announce=True):
    REAL_GIFT(g, o, name, announce)
    if name in OPP.POD_GIFTS:
        OPP.pod_tokens_given(g, o, name, announce=announce)


def main() -> int:
    if not MUTATE:
        print("§0z347: tokens given to the pod, and three more answers\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    mite = OPP.ABILITY_ANSWERS["Haywire Mite"]
    muts = {
        "the token is a count, not a body": (
            set("ABCEFG"), [(OPP, "pod_token", counted)]),
        "the growth cap takes the eighth creature": (
            {"D"}, [(OPP, "board_cap", lambda g, o: 7.0)]),
        "nothing is ever sick": ({"E"}, [(OPP, "is_sick",
                                          lambda o, b: False)]),
        "the Citizen is given by pod_gift too": (
            {"F"}, [(OPP, "pod_gift", gift_and_token)]),
        "Shards aims only at engines": (
            {"H"}, [(PP, "answered", lambda g, name, reach, anything=False:
                     REAL_ANSWERED(g, name, reach))]),
        '"noncreature" read as "creature"': (
            {"J"}, [(OPP, "ABILITY_ANSWERS",
                     dict(OPP.ABILITY_ANSWERS, **{
                         "Haywire Mite": mite._replace(
                             types=mite.types | {"Creature"})}))]),
        "the -2 never taken": ({"L"}, [(TI_, "venser_bounces",
                                        lambda g: False)]),
        "Kambal's copy is a 1/1": (
            {"M"}, [(TI_, "pod_tokens_enter",
                     lambda g, kind, n, p=1, t=1: REAL_KAMBAL(g, kind, n))]),
    }
    bad = 0
    for label, (want, patches) in muts.items():
        print(f"-- {label}")
        saved = [(m, a, getattr(m, a)) for m, a, _ in patches]
        for m, a, v in patches:
            setattr(m, a, v)
        try:
            broke = run_cases()
        finally:
            for m, a, v in saved:
                setattr(m, a, v)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if ok else 'MISMATCH'}\n")
    print(f"{len(muts) - bad} of {len(muts)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
