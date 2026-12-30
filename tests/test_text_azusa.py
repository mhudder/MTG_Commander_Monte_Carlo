#!/usr/bin/env python3
"""§0z400: lines of azusa's cards the engine did not play.

    python -m tests.test_text_azusa
    python -m tests.test_text_azusa --mutate   # 8 mutations, exact sets
"""
import sys

from edhmc import azusa as AZ
from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
EXTRA = {}
LIST, CMD = build_pending("azusa")
KNOWN = P.known("azusa")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def card(g, name):
    c = next((c for c in g.library if c.name == name), None)
    if c is not None:
        EN.remove_card(g.library, c)
        return c
    return EN._replace(KNOWN[name])


def game(lands=(), board=(), hand=(), out=False, **cfg):
    g = P.quiet(AZ.AzusaGame(list(LIST), CMD, dict(
        DEFAULT_CFG, turns=20, watch=frozenset(), **{**EXTRA, **cfg}), 1234))
    g.opening_hand()
    g.library.extend(g.hand)
    g.hand, g.board, g.turn, g.graveyard = [], EN.Board(), 6, []
    g.commander_cast = False
    for n in (*lands, *board):
        put(g, n)
    if out:
        g.commander_cast = True
        g.board.append(EN.Permanent(card=CMD, sick=False))
    g.hand = [card(g, n) for n in hand]
    return g


def put(g, name, sick=False):
    p = EN.Permanent(card=card(g, name), sick=sick)
    EN.enter_loyalty(p)
    g.board.append(p)
    return p


def tokens(g, power):
    return sum(1 for p in g.board if p.is_token and p.card.power == power)


# -- cases --------------------------------------------------------------------
def horn():
    g = game(board=["Horn of Greed"])
    o = g.opponents[0]
    g.on_pod_land_played(o)
    check("H1 an opponent's land drop: they draw from Horn of Greed",
          (len(o.deck.hand), g.m["horn_opp_draws"]), (1, 1))


def titania():
    for tag, land in (("H2", "Forest"), ("H3", "Dryad Arbor")):
        g = game(board=["Titania, Protector of Argoth", land])
        OPP.destroy(g, g.board[-1], destroys=True)
        check(f"{tag} the pod destroys a {land}: one 5/3", tokens(g, 5), 1)


def sage():
    g = game(lands=["Forest"] * 3)
    nissa = EN.Permanent(card=AZ.NISSA_SAGE_ANIMIST, sick=False)
    g.board.append(nissa)
    nissa.counters = 7
    g._nissa_sage_animist(nissa)
    g.expire_animations(end_of_turn=True)
    g.turn += 1
    g.expire_animations()
    check("H4 Sage Animist -7: the 6/6 lands stay creatures",
          sum(g.counts_as_creature(p) for p in g.board if p.card.is_land), 3)


def temple():
    g = game(lands=["Temple of the False God", "Forest"],
             board=["Ashaya, Soul of the Wild", "Bane of Progress",
                    "Titania, Protector of Argoth"])
    t = g.board[0]
    check("H5 Temple counts Ashaya's creature-lands",
          sum(1 for o in g.available_mana().owners if o is t), 2)


def bounty():
    g = game(board=["Primeval Bounty", "Bane of Progress"])
    g.response_cast(KNOWN["Crop Rotation"])
    check("H6 an instant on the pod's turn: three counters",
          g.board[-1].counters, 3)


def ulamog():
    g = game()
    o = P.perms(g.opponents[0], "Rhystic Study")
    g.spell_countered(card(g, "Ulamog, the Infinite Gyre"))
    check("H7 a countered Ulamog still destroys", len(o.perms), 0)


def walker_main2():
    g = game(lands=["Forest"] * 5, out=True,
             hand=["Nissa, Who Shakes the World"])
    g.land_drops_used = 9
    g.turn_main2()
    check("H8 a walker cast in main 2 activates that turn",
          g.m["pw_activations"], 1)


def mid_step():
    g = game(hand=["Forest", "Forest", "Exploration"])
    g.land_drops_used = 0
    g.turn_main1()
    check("H9 Exploration cast after the first drop: the second is played",
          sum(p.card.is_land for p in g.board), 2)


def costs():
    g = game(lands=["Forest"] * 4, out=True, hand=["Momentous Fall"])
    g.turn_main1()
    check("M1 Momentous Fall with no creature to give up stays in hand",
          [c.name for c in g.hand], ["Momentous Fall"])
    g = game(board=["Bane of Progress"])
    g.pay_sacrifice(KNOWN["Momentous Fall"])
    check("M2 the creature is gone as the spell is cast",
          [p.card.name for p in g.board], [])
    g = game(lands=["Forest"])
    g.pay_sacrifice(KNOWN["Crop Rotation"])
    check("M3 Crop Rotation's land is gone as it is cast",
          (len(g.board), [c.name for c in g.graveyard]), (0, ["Forest"]))


def doubled():
    g = game(board=["Ancient Greenwarden", "Ashaya, Soul of the Wild"])
    before = len(g.graveyard)
    g.graveyard = [card(g, "Forest"), card(g, "Forest")]
    perm = g.make_permanent(card(g, "Eternal Witness"))
    g.etb(KNOWN["Eternal Witness"], perm)
    check("D1 a creature-land's ETB triggers twice under Greenwarden",
          len(g.hand), 2)


def arbor():
    g = game()
    g.library.append(card(g, "Dryad Arbor"))
    n = g.m["landfall_triggers"]
    g.tutor_creature(0)
    check("D2 a tutored Dryad Arbor is a landfall",
          g.m["landfall_triggers"] - n, 1)


def bane():
    g = game(board=["Bane of Progress"])
    o = P.field(g.opponents[0], "Solemn Simulacrum", P.body(3, 3))
    g.bane_etb(g.board[0])
    check("B1 Bane takes an artifact creature and counts it",
          (o.creatures, g.board[0].counters), (1.0, 1))


def grounds():
    g = game(lands=["Forest"] * 6, board=["Scavenger Grounds"])
    o = g.opponents[0]
    o.deck.graveyard = [P.CARD["Solemn Simulacrum"]] * 4
    g.utility_land_step()
    check("G1 Scavenger Grounds empties the graveyards",
          (len(o.deck.graveyard), len(g.graveyard),
           g.has("Scavenger Grounds")), (0, 0, False))


def homeward():
    g = game(lands=["Homeward Path"], board=["Bane of Progress"])
    AZ.TH.from_you(g, g.opponents[0], g.board[-1], "take")
    g.homeward_step()
    check("G2 Homeward Path takes your creature back",
          ([p.card.name for p in g.board][-1], g.opponents[0].creatures),
          ("Bane of Progress", 0.0))


def nylea():
    g = game(lands=["Forest"] * 3)
    o = P.field(g.opponents[0], P.body(4, 4, reach=True),
                P.body(4, 4, reach=True), P.body(2, 2))
    g.resolve(card(g, "Nylea's Intervention"))
    check("N1 Nylea's damage mode takes the fliers, not the lands",
          (o.creatures, len(g.hand)), (1.0, 0))


def hall():
    g = game(lands=["Forest"] * 2, board=["Hall of Gemstone"])
    o = g.opponents[0]
    o.deck.hand = [P.CARD["Counterspell"]] * 2
    g.pod_upkeep(0)
    check("C1 in their turn your Forests make their colour, not green",
          g.can_afford({"G": 1}), False)
    g.turn_upkeep()
    check("C2 NEIGHBOUR: your own turn is green again",
          g.can_afford({"G": 1}), True)


def titan():
    g = game(lands=["Forest"] * 2)
    g.graveyard = [card(g, "Kozilek, Butcher of Truth"), card(g, "Forest")]
    g.main_phase()
    check("T1 Kozilek in the graveyard is shuffled away before a cast",
          g.graveyard, [])


CASES = (horn, titania, sage, temple, bounty, ulamog, walker_main2, mid_step,
         costs, doubled, arbor, bane, grounds, homeward, nylea, hall, titan)


def run_cases():
    PASS.clear()
    FAIL.clear()
    for case in CASES:
        try:
            case()
        except Exception as e:                     # a mutation may crash one
            check(f"{case.__name__} raised", repr(e), None)
    return set(FAIL)


def _no(*args, **kw):
    return None


G = AZ.AzusaGame
# (label, the exact set it breaks -- written before the run, patches, cfg)
MUTS = [
    ("Horn draws nothing for them", {"H1"},
     [(G, "on_pod_land_played", _no)], {}),
    ("no sacrifice is paid", {"M2", "M3"}, [(G, "pay_sacrifice", _no)], {}),
    ("nothing is doubled", {"D1"}, [(G, "etb_reps", lambda *a: 1)], {}),
    ("Titania misses the pod", {"H2", "H3"},
     [(G, "land_put_in_yard", _no)], {}),
    ("Hall dyes nothing", {"C1"}, [(G, "hall_dye", lambda g, u: u)], {}),
    ("Grounds is never used", {"G1"}, [], {"grounds_yard_mv": 999}),
    ("the titans never shuffle", {"T1"}, [(G, "titan_shuffle", _no)], {}),
    ("Nylea only ever searches", {"N1"}, [], {"nylea_fly_power": 999}),
]


def main() -> int:
    if not MUTATE:
        print("§0z400: azusa's missing lines\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for label, want, patches, cfg in MUTS:
        print(f"-- {label}")
        saved = [(o, n, o.__dict__.get(n)) for o, n, _v in patches]
        EXTRA.clear()
        EXTRA.update(cfg)
        for o, n, v in patches:
            setattr(o, n, v)
        try:
            broke = run_cases()
        finally:
            EXTRA.clear()
            for o, n, v in saved:
                if v is None:
                    delattr(o, n)
                else:
                    setattr(o, n, v)
        bad += broke != want
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(MUTS)} mutations, {len(MUTS) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
