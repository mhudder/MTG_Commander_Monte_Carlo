#!/usr/bin/env python3
"""The owner's Dathon list on the Saga engine (§0z290): each new card's
clauses, on game states built by hand.

    python -m tests.test_dathonlist
    python -m tests.test_dathonlist --mutate   # 11 mutations, exact sets

CASES, one per clause (oracle text quoted in `edhmc/saga.py`):
  A  Year of Hell I: you draw one, take 2, each opponent takes 2
  B  All Good Things...: three lands exiled, IV gains 10
  C  The Aesir Escape Valhalla: I exiles and gains its mana value, II puts
     that many counters, III returns the Saga and the card to hand
  D  The Legend of Kyoshi: I draws by the greatest power, III flips, Avatar
     Kyoshi taps for that many
  E  The Legend of Roku I: three cards playable, not in hand, gone after the
     end of your next turn
  E2 ... and a land among them is played by the land step
  F  Kiora Bests the Sea God I: an 8/8 Kraken
  H  The Wrath of Khan II: a surplus land exiled for a card
  I  Herald of the Pantheon: an enchantment costs {1} less, a creature does
     not; the cast gains 1 life and draws nothing
  J  Argothian Enchantress: a card per enchantment cast, none per creature
  K  Destiny Spinner: creature and enchantment spells can't be countered, an
     instant can
  L  Weaver of Harmony: other enchantment creatures +1/+1, not itself, not
     a plain creature
  L2 ... and it copies a chapter for {G}, tapping
  M  the land Auras: an extra unit on the enchanted land; Utopia Sprawl
     chooses a colour; an Aura whose land leaves goes to the graveyard
  N  Wildsear: an enchantment cast from hand cascades past a land into a
     cheaper card, cast free; the land goes to the bottom; from elsewhere,
     no cascade
  O  O'aka takes an age counter off Mystic Remora and draws; Power Conduit
     rewinds a Saga and puts a +1/+1 counter on the best creature
  P  Rydia: Summon returns a Saga with finality (exiled, not to the
     graveyard, when it goes); landfall rummages a surplus land
  Q  Mystic Remora: upkeep paid at age 1, sacrificed past `remora_keep`; a
     noncreature pod spell unpaid owes a draw, a creature spell nothing
  R  Rhystic Study: what the pod owes is drawn in the upkeep
  S  Pia: the worst card discarded for an enchantment
  T  Eternal Witness: a card back from the graveyard
  U  the cast guard: an enchantment whose forced draws would deck is not
     cast; with a library, it is; a creature is not asked
  V  Arcane Denial, Swan Song, Cyclonic Rift are held (`CENSUS_BLIND`)
  W  Blasphemous Act: {1} less per creature
  X  `chapter_draws` reads the generated text
  Y  Avatar Roku: {8}, a 4/4 flying Dragon
  AA smoke: 40 games of the list, every counter below fires

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  Argothian Enchantress is not an enchantress      -> J
  cost_of returns the printed cost                 -> I, W
  uncounterable False (cfg)                        -> K
  weaver_copies False (cfg)                        -> L2, AA
  cast_draw_guard False (cfg)                      -> U
  remora_keep 0 (cfg)                              -> Q, AA
  counter_remove "off" (cfg)                       -> O, AA
  the land step ignores Roku's cards               -> E2
  prune_auras does nothing                         -> M
  cascade does nothing                             -> N, AA
  finality is ignored                              -> P

UNMUTATED (§0z15): A, B, C, D, E, F, H, R, S, T, V, X and Y pin a chapter's
or a card's reading, and a mutation of each would be the case restated. AA
is a smoke test: it proves each counter fires, not how often.
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.saga as SA
import edhmc.sagas as S
from edhmc.decks import dathonlist_v1 as DL
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, CMD = DL.build()
CARD = {c.name: c for c in DECK}
LANDS = [c for c in DECK if c.name in ("Forest", "Island", "Mountain")]
# The pod never counters these hand-built casts: the cases pin the cards.
QUIET = {"counter_threshold": 99.0}

SMOKE = ("weaver_copies", "cascade_casts", "conduit_uses", "oaka_draws",
         "remora_upkeep_paid", "rhystic_draws", "auras_attached",
         "roku_exiled", "year_of_hell_damage", "aesir_returns", "pia_tutors",
         "enchantress_life", "rydia_rummages", "kyoshi_draws")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(dathon=False, lands=0, **cfg):
    g = SA.SagaGame(list(DECK), CMD,
                    dict(DEFAULT_CFG, turns=20, **QUIET, **CFG, **cfg), 1)
    g.board = EN.Board()
    g.hand, g.graveyard, g.lore = [], [], {}
    g.turn = 3
    if dathon:
        g.commander_cast = True
        g.make_permanent(CMD, sick=False)
    for _ in range(lands):
        g.board.append(EN.Permanent(card=CARD["Forest"], sick=False))
    return g


def put(g, name, sick=False):
    """A permanent onto the battlefield with no entering effects."""
    return g.make_permanent(CARD[name], sick=sick)


def opp_life(g):
    return sum(o.life for o in OPP.living(g))


def run_cases():
    PASS.clear()
    FAIL.clear()
    n_opp = 3

    g = game()
    hand, life, opp = len(g.hand), g.your_life, opp_life(g)
    g.enter_permanent(CARD["Year of Hell"])
    check("A Year of Hell I: you draw one, take 2, each opponent takes 2",
          (len(g.hand) - hand, life - g.your_life, opp - opp_life(g)),
          (1, 2, 2 * n_opp))

    g = game(lands=4)
    g.hand = [LANDS[0], LANDS[6], LANDS[8]]          # Forest, Island, Mountain
    life = g.your_life
    s = g.enter_permanent(CARD["All Good Things..."])
    for _ in range(3):
        S.precombat_main(g)
    gone = g.agt.get(id(s), [])
    check("B All Good Things...: three lands exiled, IV gains 10",
          (len(gone), all(c.is_land for c in gone), g.your_life - life,
           S.on_battlefield(g, s)), (3, True, 10, False))

    g = game()
    birds = put(g, "Birds of Paradise")
    titan = CARD["Summon: Titan"]
    g.graveyard = [titan]
    life = g.your_life
    s = g.enter_permanent(CARD["The Aesir Escape Valhalla"])
    one = (titan in g.exile, g.your_life - life)
    S.precombat_main(g)
    two = birds.counters
    S.precombat_main(g)
    check("C Aesir: I exiles and gains 5, II puts 5 counters, III returns "
          "both to hand",
          (one, two, titan in g.hand,
           CARD["The Aesir Escape Valhalla"] in g.hand,
           S.on_battlefield(g, s),
           CARD["The Aesir Escape Valhalla"] in g.graveyard),
          ((True, 5), 5, True, True, False, False))

    g = game()
    put(g, "Wildsear, Scouring Maw")                 # power 6
    hand = len(g.hand)
    s = g.enter_permanent(CARD["The Legend of Kyoshi"])
    drew = len(g.hand) - hand
    S.put_lore(g, s, 2)
    av = [p for p in g.board if p.card is SA.KYOSHI]
    for p in av:
        p.sick = False
    check("D Kyoshi: I draws 6, III flips, Avatar Kyoshi taps for 6",
          (drew, len(av), len(g.available_mana())), (6, 1, 6))

    g = game()
    top = list(g.library[-3:])
    hand = len(g.hand)
    g.enter_permanent(CARD["The Legend of Roku"])
    seen = ({id(c) for c in g.playable} == {id(c) for c in top},
            len(g.hand) - hand)
    g.end_turn()                                     # turn 3: still playable
    kept = len(g.playable)
    g.turn = 4
    g.end_turn()                                     # turn 4: gone
    check("E Roku I: three playable, not in hand, gone after your next turn",
          (seen, kept, len(g.playable), all(c in g.exile for c in top)),
          ((True, 0), 3, 0, True))

    g = game()
    island = LANDS[6]
    g.playable = [island]
    g.playable_until[id(island)] = 4
    g.land_step()
    check("E2 Roku I: a land among them is played by the land step",
          (any(p.card is island for p in g.board), g.playable), (True, []))

    g = game()
    g.enter_permanent(CARD["Kiora Bests the Sea God"])
    k = [p for p in g.board if p.card is SA.KRAKEN]
    check("F Kiora I: an 8/8 Kraken",
          (len(k), k and g.power_of(k[0])), (1, 8))

    g = game(lands=5)
    land = LANDS[6]
    g.hand = [land]
    s = g.enter_permanent(CARD["The Wrath of Khan"])
    S.put_lore(g, s, 1)
    check("H Wrath of Khan II: a surplus land exiled for a card",
          (land in g.exile, len(g.hand), g.m["khan_loots"]), (True, 1, 1))

    g = game()
    put(g, "Herald of the Pantheon")
    song, birds_c = CARD["Song of Freyalise"], CARD["Birds of Paradise"]
    life, hand = g.your_life, len(g.hand)
    g.on_cast(song)
    check("I Herald: an enchantment costs {1} less, a creature does not; "
          "the cast gains 1, draws none",
          (g.cost_of(song), g.cost_of(birds_c), g.your_life - life,
           len(g.hand) - hand),
          ({"gen": 0, "G": 1}, {"G": 1}, 1, 0))

    g = game()
    put(g, "Argothian Enchantress")
    hand = len(g.hand)
    g.on_cast(CARD["Song of Freyalise"])
    one = len(g.hand) - hand
    g.on_cast(CARD["Birds of Paradise"])
    check("J Argothian Enchantress: a card per enchantment cast, none per "
          "creature", (one, len(g.hand) - hand), (1, 1))

    g = game()
    before = OPP.uncounterable(g, CARD["Song of Freyalise"])
    put(g, "Destiny Spinner")
    check("K Destiny Spinner: creature and enchantment spells can't be "
          "countered, an instant can",
          (before, OPP.uncounterable(g, CARD["Song of Freyalise"]),
           OPP.uncounterable(g, CARD["Birds of Paradise"]),
           OPP.uncounterable(g, CARD["Counterspell"])),
          (False, True, True, False))

    g = game()
    w = put(g, "Weaver of Harmony")
    sw = put(g, "Sanctum Weaver")
    b = put(g, "Birds of Paradise")
    check("L Weaver of Harmony: other enchantment creatures +1/+1",
          (g.power_of(sw), g.toughness_of(sw), g.power_of(w),
           g.power_of(b)), (1, 3, 2, 0))

    g = game(lands=2)
    w = put(g, "Weaver of Harmony")
    hand, life = len(g.hand), g.your_life
    g.enter_permanent(CARD["Year of Hell"])
    check("L2 Weaver copies Year of Hell I for {G}: two draws, 4 damage",
          (len(g.hand) - hand, life - g.your_life, w.tapped,
           g.m["weaver_copies"]), (2, 4, True, 1))

    g = game(lands=2)
    units = len(g.available_mana())
    g.resolve(CARD["Wild Growth"])
    grown = len(g.available_mana())
    g.resolve(CARD["Utopia Sprawl"])
    sprawl = [p for p in g.board if p.card.name == "Utopia Sprawl"]
    chosen = g.aura_colour.get(id(sprawl[0])) if sprawl else None
    land = g.enchanted[id([p for p in g.board
                           if p.card.name == "Wild Growth"][0])]
    g.board.remove(land)
    g.available_mana()
    check("M land Auras: one more unit; Sprawl chooses a colour; the Aura "
          "of a land that left is in the graveyard",
          (grown - units, chosen in ("G", "U", "R"),
           CARD["Wild Growth"] in g.graveyard, g.has("Wild Growth")),
          (1, True, True, False))

    g = game()
    put(g, "Wildsear, Scouring Maw")
    forest, song = LANDS[1], CARD["Song of Freyalise"]
    g.library = [c for c in g.library if c is not song and c is not forest]
    g.library += [song, forest]                     # the top is the end
    g.cast_and_resolve(CARD["City of Death"], from_hand=True)
    first = (g.has("Song of Freyalise"), g.library[0] is forest,
             g.m["cascade_casts"])
    g2 = game()
    put(g2, "Wildsear, Scouring Maw")
    g2.cast_and_resolve(CARD["City of Death"], from_hand=False)
    check("N Wildsear: cascade past a land into a cheaper card, cast free; "
          "the land to the bottom; not from elsewhere",
          (first, g2.m["cascades"]), ((True, True, 1), 0))

    g = game()
    rem = put(g, "Mystic Remora")
    g.age[id(rem)] = 2
    put(g, "O'aka, Traveling Merchant")
    hand = len(g.hand)
    g.counter_removal()
    oaka = (g.age[id(rem)], len(g.hand) - hand)
    g = game()
    b = put(g, "Birds of Paradise")
    s = g.enter_permanent(CARD["The First Iroan Games"])
    S.put_lore(g, s, 1)                              # II: three counters
    before = sum(p.counters for p in g.creatures())
    put(g, "Power Conduit")
    g.counter_removal()
    check("O O'aka: an age counter off Remora, a card; Power Conduit "
          "rewinds a Saga, a +1/+1 counter",
          (oaka, S.lore_of(g, s),
           sum(p.counters for p in g.creatures()) - before),
          ((1, 1), 1, 1))

    g = game(lands=5)
    r = put(g, "Rydia, Summoner of Mist")
    song = CARD["Song of Freyalise"]
    g.graveyard = [song]
    g.rydia_step()
    back = [p for p in g.board if p.card is song]
    summoned = (len(back), r.tapped, bool(back) and id(back[0]) in g.hasty)
    if back:
        g.sacrifice(back[0])
    gone = (song in g.exile, song in g.graveyard)
    g.hand = [LANDS[6]]
    hand = len(g.hand)
    g.landfall(g.board[0])
    check("P Rydia: Summon returns a Saga, hasty, with finality; landfall "
          "rummages a surplus land",
          (summoned, gone, LANDS[6] in g.graveyard, len(g.hand) - hand),
          ((1, True, True), (True, False), True, 0))

    g = game(lands=1)
    rem = put(g, "Mystic Remora")
    g.upkeep()
    paid = (g.age.get(id(rem)), S.on_battlefield(g, rem))
    g.age[id(rem)] = 3
    for p in g.board:
        p.tapped = False
    g.upkeep()
    sacked = S.on_battlefield(g, rem)
    g = game()
    put(g, "Mystic Remora")
    o = g.opponents[0]
    o.mana_left = 0.0
    g.on_pod_cast(o, "spot", None)
    g.on_pod_cast(o, "body", None)
    owed = g.remora_owed
    hand = len(g.hand)
    g.board.remove(g.board[0])                       # owed, whatever comes
    g.upkeep()
    check("Q Mystic Remora: paid at age 1, sacrificed past remora_keep; a "
          "noncreature spell unpaid owes a draw, a creature spell none",
          (paid, sacked, owed, len(g.hand) - hand), ((1, True), False, 1, 1))

    g = game()
    put(g, "Rhystic Study")
    OPP.pod_owed(g)["rhystic"] = 2
    hand = len(g.hand)
    g.upkeep()
    check("R Rhystic Study: what the pod owes is drawn in the upkeep",
          (len(g.hand) - hand, g.m["rhystic_draws"]), (2, 2))

    g = game()
    island = LANDS[6]
    g.hand = [island]
    g.enter_permanent(CARD["Pia, Aether Ascetic"])
    check("S Pia: the worst card discarded for an enchantment",
          (island in g.graveyard, len(g.hand),
           all("Enchantment" in c.types for c in g.hand)), (True, 1, True))

    g = game()
    ring = CARD["Sol Ring"]
    g.graveyard = [ring]
    g.enter_permanent(CARD["Eternal Witness"])
    check("T Eternal Witness: a card back", (ring in g.hand, g.graveyard),
          (True, []))

    g = game(dathon=True)
    big = g.worth_casting(CARD["Song of Freyalise"])
    g.library = g.library[:5]
    check("U the cast guard: an enchantment that would deck is held, a "
          "creature is not asked",
          (big, g.worth_casting(CARD["Song of Freyalise"]),
           g.worth_casting(CARD["Birds of Paradise"])), (True, False, True))

    g = game()
    check("V the cards the census does not read are held",
          [g.worth_casting(CARD[n]) for n in ("Arcane Denial", "Swan Song",
                                               "Cyclonic Rift")],
          [False, False, False])

    g = game()
    for o in g.opponents:
        o.creatures = 0
    act = CARD["Blasphemous Act"]
    bare = g.cost_of(act)["gen"]
    put(g, "Birds of Paradise")
    put(g, "Wildsear, Scouring Maw")
    check("W Blasphemous Act: {1} less per creature",
          (bare, g.cost_of(act)["gen"]), (8, 6))

    g = game()
    put(g, "Wildsear, Scouring Maw")
    check("X chapter_draws reads the generated text",
          (SA.chapter_draws(g, CARD["The Bath Song"], 1),
           SA.chapter_draws(g, CARD["Year of Hell"], 2),
           SA.chapter_draws(g, CARD["The Legend of Kyoshi"], 1),
           SA.chapter_draws(g, CARD["Fable of the Mirror-Breaker"], 1)),
          (2, 1, 6, 0))

    g = game(lands=8)
    g.make_permanent(SA.ROKU, sick=False)
    g.roku_dragons()
    check("Y Avatar Roku: {8}, one 4/4 flying Dragon",
          g.count(SA.ROKU_DRAGON.name), 1)

    tot = {k: 0 for k in SMOKE}
    for seed in range(5000, 5040):
        r = SA.simulate(DECK, CMD, dict(DEFAULT_CFG, turns=20, **CFG), seed)
        for k in SMOKE:
            tot[k] += r[k]
    check("AA smoke: every counter fires in 40 games",
          sorted(k for k, v in tot.items() if v <= 0), [])
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return set(FAIL)


def main():
    if not MUTATE:
        return 1 if run_cases() else 0
    real_ench = dict(SA.ENCHANTRESS)
    real_cost = SA.SagaGame.cost_of
    real_land = SA.SagaGame.land_step
    real_prune = SA.SagaGame.prune_auras
    real_cascade = SA.SagaGame.cascade
    real_final = SA.SagaGame.exiled_instead_of_dying

    def no_argothian():
        SA.ENCHANTRESS.pop("Argothian Enchantress")

    def printed_cost():
        SA.SagaGame.cost_of = lambda g, card: card.cost

    def plain_land_step():
        # The land step as it was before Roku: the hand's lands only.
        def land_step(g):
            before = {id(p) for p in g.board if p.card.is_land}
            EN.play_land(g)
            for p in [p for p in g.board if p.card.is_land
                      and id(p) not in before]:
                g.landfall(p)
        SA.SagaGame.land_step = land_step

    def no_prune():
        SA.SagaGame.prune_auras = lambda g: None

    def no_cascade():
        SA.SagaGame.cascade = lambda g, card: None

    def no_finality():
        SA.SagaGame.exiled_instead_of_dying = lambda g, perm: False

    muts = [
        ("Argothian is not an enchantress", {"J"}, None, no_argothian),
        ("cost_of returns the printed cost", {"I", "W"}, None, printed_cost),
        ("uncounterable False", {"K"}, {"uncounterable": False}, None),
        ("weaver_copies False", {"L2", "AA"}, {"weaver_copies": False},
         None),
        ("cast_draw_guard False", {"U"}, {"cast_draw_guard": False}, None),
        ("remora_keep 0", {"Q", "AA"}, {"remora_keep": 0}, None),
        ("counter_remove off", {"O", "AA"}, {"counter_remove": "off"}, None),
        ("the land step ignores Roku's cards", {"E2"}, None,
         plain_land_step),
        ("prune_auras does nothing", {"M"}, None, no_prune),
        ("cascade does nothing", {"N", "AA"}, None, no_cascade),
        ("finality is ignored", {"P"}, None, no_finality),
    ]
    bad = 0
    for label, want, cfg, patch in muts:
        CFG.clear()
        if cfg:
            CFG.update(cfg)
        if patch:
            patch()
        try:
            got = run_cases()
        finally:
            SA.ENCHANTRESS.clear()
            SA.ENCHANTRESS.update(real_ench)
            SA.SagaGame.cost_of = real_cost
            SA.SagaGame.land_step = real_land
            SA.SagaGame.prune_auras = real_prune
            SA.SagaGame.cascade = real_cascade
            SA.SagaGame.exiled_instead_of_dying = real_final
            CFG.clear()
        ok = got == want
        bad += not ok
        print(f"\n{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    print(f"{len(muts) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
