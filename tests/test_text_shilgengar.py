"""Shilgengar's card text, line by line (§0z400): one small state per line.

    python -m tests.test_text_shilgengar
    python -m tests.test_text_shilgengar --mutate   # exact sets
"""
import sys

from edhmc import attach as AT
from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc import shilgengar as S
from edhmc.pending import build_pending
from tests import _pod as P
from tests import test_deck_changes as D

check, put = D.check, D.put
MUTATE = "--mutate" in sys.argv
D.CLS["shilgengar"] = S.ShilgengarGame
D.LISTS["shilgengar"] = build_pending("shilgengar")
D.KNOWN["shilgengar"] = D.P.known("shilgengar")


def game(lands=(), hand=(), out=False, **cfg):
    return D.game("shilgengar", lands=lands, hand=hand, out=out, **cfg)


def names(g):
    return [p.card.name for p in g.board]


def angel(g, name):
    return g.make_permanent(D.card(g, name), sick=False)


def clamp():
    g = game(lands=["Plains"])
    put(g, "Skullclamp")
    g.make_spirit_tokens(1)
    g.activations()
    return g


def cases_clamp():
    g = clamp()
    check("C1 Skullclamp equips a 1/1 for {1}, it dies, two cards",
          (len(g.hand), g.m["equips"], g.m["clamp_kills"],
           g.m["clamp_death_draws"]), (2, 1, 1, 2))
    g = game()
    put(g, "Skullclamp")
    g.make_spirit_tokens(1)
    spirit = next(p for p in g.board if p.is_token)
    AT.attach(g, next(p for p in g.board if p.card.name == "Skullclamp"),
              spirit)
    OPP.state_based(g)
    check("C2 its bearer at toughness 0, the anthem gone, dies: two cards",
          (any(p is spirit for p in g.board), len(g.hand)), (False, 2))


def cases_tithe():
    g = game()
    put(g, "Smothering Tithe")
    OPP.owe(g, "tithe", 2)
    check("T1 Tithe's Treasures are there the moment they are owed",
          (g.treasures, OPP.pod_owed(g)["tithe"]), (2, 0))


def cases_bloodcaster():
    for tag, flipped, want in (("B1 Bloodcaster", False, 1),
                               ("B2 Bloodbat Summoner makes no", True, 0)):
        g = game()
        caster = put(g, S.BLOODCASTER)
        if flipped:
            g.bloodbat_flipped[id(caster)] = caster
        seer = put(g, "Viscera Seer")
        OPP.destroy(g, seer)
        check(f"{tag} Blood on a death", g.blood, want)


def foe_creature(g):
    """One real creature of an opponent's onto its board; no other bodies."""
    for o in g.opponents:
        o.creatures, o.bodies[:], o.body_tapped[:] = 0, [], []
        o.perms[:] = []
    o = g.opponents[0]
    card = next(c for c in OPP.PD.cards() if c.kind == "creature"
                and not c.statics and not c.effects and c.body.toughness > 0)
    OPP.PD.enter(g, o, card)
    return o, card


def cases_serenity():
    g = game(answer_permanents="all")
    o, theirs = foe_creature(g)
    mine = D.card(g, "Angel of Despair")
    g.graveyard.append(mine)
    seren = angel(g, "Angel of Serenity")
    check("A1 Serenity exiles their creature and your graveyard card",
          (len(OPP.pod_bodies(g, o)), mine in g.graveyard,
           len(g.serenity_yard)), (0, False, 1))
    held = len(o.deck.hand)
    OPP.destroy(g, seren)
    check("A2 she leaves: both go to their owners' hands",
          (len(o.deck.hand) - held, theirs in o.deck.hand, mine in g.hand),
          (1, True, True))


def cases_lands():
    g = game(lands=["High Market"])
    seer_fodder = angel(g, "Angel of Despair")
    life = g.your_life
    check("H1 High Market answers removal",
          (g.sacrifice_response(seer_fodder, "exile"), g.your_life - life,
           seer_fodder.card in g.graveyard), (True, 1, True))
    g = game(lands=["Phyrexian Tower"], hand=["Viscera Seer"])
    g.make_spirit_tokens(1)
    check("W1 Tower gives {B}{B} for a token, to cast the Seer",
          (g.tower_sacrifice(0), g.tower_mana, g.pay({"B": 1}), g.tower_mana),
          (True, 2, True, 1))
    g = game(lands=["Silent Clearing"] + ["Plains"] * 6)
    g.silent_clearing()
    check("K1 Silent Clearing is sacrificed to draw",
          (len(g.hand), "Silent Clearing" in names(g)), (1, False))


def cases_wurm():
    g = game()
    o = g.opponents[0]
    P.field(o, P.body(4, 5))
    g.wurm_etb(D.card(g, "Massacre Wurm"))
    now = [(b.power, b.toughness) for b in OPP.pod_bodies(g, o)]
    OPP.your_turn_ended(g)
    check("M1 Massacre Wurm's -2/-2 lasts the turn",
          (now, [(b.power, b.toughness) for b in OPP.pod_bodies(g, o)]),
          ([(2, 3)], [(4, 5)]))


def cases_resplendent():
    g = game(lands=["Plains"] * 12)
    a = angel(g, "Resplendent Angel")
    g.resplendent_step([a])
    check("R1 Resplendent Angel pumps as often as spare mana pays",
          (g.power_of(a), g.m["resplendent_pumps"]), (7, 2))


def cases_shepherd():
    g = game(lands=["Plains"])
    g.new_turn()
    ring = put(g, "Skullclamp")
    g.was_in_play.add(id(ring.card))
    OPP.destroy(g, ring)
    g.shepherd_etb()
    check("S1 Twilight Shepherd returns a noncreature card too",
          [c.name for c in g.hand], ["Skullclamp"])


def cases_titan():
    g = game()
    put(g, "Emeria Shepherd")
    g.graveyard += [D.card(g, "Plains"), D.card(g, "Angel of Despair")]
    g.graveyard.reverse()
    land = next(c for c in g.graveyard if c.is_land)
    g.graveyard[:] = [land]
    g._sun_titan_reanimate()
    check("L1 a land Sun Titan returns enters as a land",
          (g.m["titan_lands"], len(g.land_entry_log)), (1, 1))


def cases_mdfc():
    g = game(hand=["Malakir Rebirth // Malakir Mire"])
    put(g, "Emeria Shepherd")
    g.graveyard.append(D.card(g, "Angel of Despair"))
    g.land_step()
    check("E1 Emeria Shepherd hears a back-face land",
          "Angel of Despair" in [c.name for c in g.hand], True)


def cases_phased():
    g = game(lands=["Plains"])
    g.teferi_turn = g.turn
    check("P1 phased out, nothing of yours is there",
          (OPP.phased_out(g), g.has("Plains"), g.count("Plains")),
          (True, False, 0))


def cases_ultimate():
    g = game(out=True)
    g.graveyard += [D.card(g, "Angel of Despair"), D.card(g, "Sun Titan")]
    put(g, S.NORN)
    g.make_angel_tokens(1)
    plan = g.ult_plan()
    for p in plan or []:
        g.sacrifice(p, to_shilgengar=True)
    check("U1 the ultimate's plan still makes six after its anthem is fed",
          plan is None or g.blood_total() >= 6, True)


def cases_ultimate_yard():
    """§0z404: between the announcing and the resolving a card left the
    graveyard and another came. It returns what it finds (608.2h)."""
    g = game()
    g.commander_cast, g.blood = True, 6
    went, stays, came = (D.card(g, n) for n in (
        "Angel of Despair", "Sun Titan", "Blood Artist"))
    g.graveyard += [went, stays]
    g.ult_payment = lambda: {"gen": 0}

    def pay(cost, card=None):
        EN.remove_card(g.graveyard, went)
        g.graveyard.append(came)
        return True
    g.pay = pay
    g.shilgengar_ultimate()
    check("U2 the ultimate returns what is there as it resolves",
          sorted(names(g)), ["Blood Artist", "Sun Titan"])


REAL_YARD = S.ShilgengarGame.yard_creatures
CASES = (cases_ultimate, cases_ultimate_yard, cases_clamp, cases_tithe, cases_bloodcaster, cases_serenity,
         cases_lands, cases_wurm, cases_resplendent, cases_shepherd,
         cases_titan, cases_mdfc, cases_phased)

PASS, FAIL = D.PASS, D.FAIL


def run_cases():
    PASS.clear()
    FAIL.clear()
    for fn in CASES:
        try:
            fn()
        except Exception as e:                      # a mutation may raise
            check(f"{fn.__name__} raised", repr(e), None)
    return set(FAIL)


# (label, the EXACT failing set, written before the run, patches)
class Unread:
    """`opponents`'s view of `attach`, blind to who bears the Skullclamp."""
    bearer = staticmethod(lambda g, name: None)

    def __getattr__(self, name):
        return getattr(AT, name)


MUTS = (
    ("the state check reads no Skullclamp", {"C2"}, ((OPP, "AT", Unread()),)),
    ("Skullclamp is never equipped", {"C1"},
     ((AT, "equip", lambda g, n, t: False),)),
    ("Tithe waits for the upkeep", {"T1"},
     ((S.ShilgengarGame, "collect_tax", lambda self, kind: None),)),
    ("both faces make Blood", {"B2"},
     ((S.ShilgengarGame, "bloodcaster_sees", lambda self, p: True),)),
    ("Serenity keeps what she exiled", {"A2"},
     ((S.ShilgengarGame, "serenity_check", lambda self: None),)),
    ("Serenity takes no graveyard card", {"A1", "A2"},
     ((S.ShilgengarGame, "serenity_takes_yard", lambda self: None),)),
    ("the utility lands are only lands", {"H1", "W1", "K1"},
     ((S.ShilgengarGame, "sacrifice_response", lambda self, p, f: False),
      (S.ShilgengarGame, "tower_sacrifice", lambda self, r: False),
      (S.ShilgengarGame, "silent_clearing", lambda self: None))),
    ("anthems are fed in the fodder's order", {"U1"},
     ((S.ShilgengarGame, "feed_order",
       lambda self, plan: (plan, sum(map(self.blood_yield, plan)))),)),
    ("the ultimate takes its list as it is announced", {"cases_ultimate_yard"},
     ((S.ShilgengarGame, "yard_creatures",
       lambda self: self.__dict__.setdefault("_yard", REAL_YARD(self))),)),
    ("nothing phases", {"P1"},
     ((EN.BaseGame, "has", lambda self, name: name in self.board.names),
      (EN.BaseGame, "count",
       lambda self, name: self.board.names.get(name, 0)))),
    ("Twilight Shepherd hears no new turn", {"S1"},
     ((S.ShilgengarGame, "shepherd_etb", lambda self: None),)),
)


def main() -> int:
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    bad = 0
    for label, want, patches in MUTS:
        saved = [(o, n, getattr(o, n)) for o, n, _v in patches]
        for o, n, v in patches:
            setattr(o, n, v)
        try:
            broke = run_cases()
        finally:
            for o, n, v in saved:
                setattr(o, n, v)
        bad += broke != want
        print(f"-- {label}: broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(MUTS)} mutations, {len(MUTS) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
