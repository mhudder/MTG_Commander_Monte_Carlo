#!/usr/bin/env python3
"""The owner's Dathon list on the Saga engine (§0z290): each new card's
clauses, on game states built by hand.

    python -m tests.test_dathonlist
    python -m tests.test_dathonlist --mutate   # 39 mutations, exact sets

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
     (under the old "rewind" rule, pinned since the lock is the default)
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
  DS Dathon's sink (§0z314, `dathon_skip` "ending"): with eight mana, a
     creature Saga and a Saga one counter from its last chapter get none;
     City of Death goes 1 -> 5, one short of its sixth chapter
  DK Dathon's sink keeps a held Counterspell's {U}{U} (`dathon_keep`): two
     Forests and two Islands buy one counter, and {U}{U} is still there
  V  since the promotion (§0z313) the census reads Arcane Denial, Swan Song
     and Cyclonic Rift: none is census-blind; the two counterspells are
     held for a response window and Rift until it has a target
     (`hold_answer`), so neither a main phase nor a cascade fires them
  W  Blasphemous Act: {1} less per creature
  X  `chapter_draws` reads the generated text
  Y  Avatar Roku: {8}, a 4/4 flying Dragon
  AA smoke: 40 games of the list, every counter below fires

THE SIX §0z290 LEFT BLIND (§0z291):
  HX Argothian Enchantress is not the pod's target (hexproof/shroud,
     generated); a nonhexproof creature is
  EB Kyoshi II earthbends a land: X counters, a 0/0 base, a creature here,
     hasty; trample with Avatar Kyoshi; back tapped when it dies
  EB2 ... and its mana is kept for combat before it, given after
  EW ... and the pod sees it: its wrath and your own take it, its spot
     removal may target it -- not while Avatar Kyoshi gives lands hexproof
  ST a stunned body cannot block now and stays tapped through its
     controller's next untap, then untaps
  KI Kiora II stuns every body of the opponent with the most power
  ED The Wrath of Khan III: each opponent sacrifices a land
  YH Year of Hell: each opponent's card is played in its next main phase,
     not before the pod's third turn
  CH Otawara is channelled as an answer once five lands are out, not
     before
  VB Valefor I: each opponent returns its greatest-mana-value creature

THE PACING PILOT (§0z295, `pace_until`):
  PC with a budget spent, an enchantment whose draws would pass it is not
     cast, a "may" draw is declined, a lethal Saga is cast anyway; with
     `pace_casts` False the cast is made; off, nothing is paced

THE RAMP CANDIDATES for Mystic Remora's slot (§0z296; Llanowar Elves won
and is in the list, the rest are not):
  RA Wolfwillow Haven adds one unit on its land, Overgrowth two
  RB Exploration: entering in the main phase it opens a second drop this
     turn, and a turn starts with two drops while it is out
  RC Llanowar Elves taps for {G} once it is no longer summoning sick

THE START-OF-TURN BATCH (§0z297, `plan_triggers`; the owner's rules):
  LK `counter_remove` "lock": two final chapters, one remover -- the
     greater mana value (Maximum Carnage) is locked: a lore counter off it
     with III on the stack, so it stays and III fires again next turn; Year
     of Hell is sacrificed
  WB `weaver_copies` "best": Weaver copies the greater-mana-value Saga's
     chapter of the batch, not the first in board order (True does)
  WW "best" waits when the main phase will cast a bigger Saga first (no
     copy in the batch, the floor is its mana value); "batch" copies

ETERNAL WITNESS (§0z298, `return_pick`):
  RW `return_by_row` True returns the graveyard's highest row in the
     list's table: the card and its costlier, lower-ranked decoy are
     DERIVED from the generated rank (read at import, before any
     mutation; §0z336: a rebuild moved the top from Herald to Kiora, and
     the typed names went stale); False returns the want order's card,
     which is not that one

HEAVEN SENT (§0z299, a candidate, not in the list):
  HS1 I investigates: a Clue, cracked for a card from spare {2}
  HS2 III with no opponent dying: 1 damage to each, the Saga exiled and
      castable this turn; the main phase recasts it (a new Clue)
  HS3 III that drops an opponent to 0: seven cards, and the Saga is
      sacrificed, not exiled

THE LAND POLICIES (§0z301; `saga_late_land` adopted in §0z303, the other
two off by default):
  LL `saga_late_land` (on by default since §0z303): a land drawn after the
     land step is played while a drop is left (§0z182's late drop), not
     once the drop is used; off, it waits; and in 12 games of the list the
     turn takes it
  KL `cleanup_keep_lands` 1: cleanup keeps the hand's one land; 0 discards
     it, and `cleanup_pick` at 0 discards what the shared order does
  RT `tower_first`: Reliquary Tower is played over a land of two missing
     colours (off, the colours win), and then nothing is discarded
  RT2 ... and the land cleanup keeps is the Tower, not the Forest before it
  CG `cast_guard_chapter` (§0z303): the cast guard counts a Saga's chapter
     I draws -- Year of Hell with Dathon out and eleven cards left is held
     (two draws, under this engine's reserve of ten); off, it is cast (one
     counted)

THE FOUR CANDIDATES (§0z304; module constants, not in the list):
  CK Cloud Key, enchantment chosen: an enchantment costs {1} less, a
     creature does not
  NG Nesting Grounds: {1} and its own tap move a lore counter from the
     cheapest Saga onto the dearest, whose next chapter fires; with one
     Saga nothing moves; in 12 games in Sylvan Library's slot it moves
  EL Elixir of Immortality: at 15 cards it gains 5 and shuffles itself and
     the graveyard back; with a full library and high life it waits
  TV Thought Vessel: no maximum hand size, and {C}
  NG2 `nesting_when` "spare" (§0z305): a {1} is paid from the Forest and
     Nesting Grounds stays untapped; under "main1" the colourless land is
     tapped first
  NG3 `nesting_source` "repeat" (§0z305): the counter comes off the dearest
     Saga whose current chapter is live, not one whose next is its last
     (Year of Hell, not The Bath Song); "cheap" takes it off Song of
     Freyalise

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  Argothian Enchantress is not an enchantress      -> J
  cost_of returns the printed cost                 -> I, W, CK (CK added
                                                      after its run: Cloud
                                                      Key's {1} is in cost_of)
  uncounterable False (cfg)                        -> K
  weaver_copies False (cfg)                        -> L2, AA
  cast_draw_guard False (cfg)                      -> U, CG (CG added after
                                                      its run: it reads the
                                                      guard this turns off)
  remora_keep 0 (cfg)                              -> Q (Remora is out of
                                                      the list, §0z296)
  counter_remove "off" (cfg)                       -> O, AA
  the land step ignores Roku's cards               -> E2 (RB's entry plays
                                                      one land either way)
  prune_auras does nothing                         -> M
  cascade does nothing                             -> N, AA
  finality is ignored                              -> P
  opponents.untargetable answers False             -> HX
  (was "hexproof_text False (cfg)", the switch, until Stage 3.4, §0z335;
  the rule's function is mutated now, with the same set)
  earthbend_attacks False (cfg)                    -> EB2
  untap_bodies ignores a stun                      -> ST, KI
  edict_takes "off" (cfg)                          -> ED
  pod_extra_cards False (cfg)                      -> YH
  channel_min_lands 99 (cfg)                       -> CH
  bounce_greatest_mv bounces nothing               -> VB
  the engine's animated_lands hook says none       -> EW
  paced() always allows                            -> PC
  Overgrowth adds one unit, not two                -> RA
  turn_land_drops ignores Exploration              -> RB
  lock_saga does nothing                           -> LK
  plan_triggers plans nothing                      -> LK, WB, WW
  castable_soon is always False                    -> WW
  the return rank is empty                         -> RW
  crack_clues does nothing                         -> HS1
  Heaven Sent III only deals the damage            -> HS2, HS3
  late_land never plays                            -> LL
  cleanup_pick is the shared order's tail          -> KL, RT2
  play_one_land ignores tower_first                -> RT
  land_rank is 0 for every land                    -> RT2
  cast_guard_chapter False (cfg)                   -> CG
  cloud_key_type "Instant" (cfg)                   -> CK
  nesting_step does nothing                        -> NG, NG3 (NG3 added
                                                      after its run: it
                                                      calls nesting_step)
  elixir_library 0, elixir_life 0 (cfg)            -> EL
  Thought Vessel out of NO_MAX_HAND_SIZE           -> TV
  nesting_when "main1" (cfg)                       -> NG, NG2
  nesting_source "cheap" (cfg)                     -> NG3

UNMUTATED (§0z15): A, B, C, D, E, F, H, R, S, T, V, X, Y and RC pin a chapter's
or a card's reading, and a mutation of each would be the case restated. AA
is a smoke test: it proves each counter fires, not how often.
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_permanents as PP
import edhmc.saga as SA
import edhmc.sagas as S
from edhmc.decks import dathonlist_v1 as DL
from edhmc.experiment import DEFAULT_CFG
from edhmc.decks._return_rank import RANK as _RANK

# These cases set the pod's board by hand: a pod with no deck (§0z348).
DEFAULT_CFG = dict(DEFAULT_CFG, pod_real_decks=False)

# The list's return rank AS GENERATED (tools.return_rank, from its table),
# copied before any mutation clears it: RW's expected card is derived from
# it, never typed (§0z336, §0q).
WITNESS_RANK = dict(_RANK["dathonlist"])

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, CMD = DL.build()
CARD = {c.name: c for c in DECK}
# The cut (§0z296): out of the list, its rule still pinned (Q, O).
CARD["Mystic Remora"] = DL.MYSTIC_REMORA
# The cuts of §0z302: out of the list, their rules still pinned (J, HX).
CARD["Argothian Enchantress"] = DL.ARGOTHIAN_ENCHANTRESS
CARD["Verduran Enchantress"] = DL.VERDURAN_ENCHANTRESS
for _c in DL.FOUR_CANDIDATES:                    # §0z304, candidates
    CARD[_c.name] = _c
# The cuts of §0z312: out of the list, their rules still pinned (A, YH, CG).
CARD["Sylvan Library"] = DL.SYLVAN_LIBRARY
CARD["Year of Hell"] = DL.YEAR_OF_HELL
# The cut of §0z320: out of the list, its rule still pinned (O).
CARD["O'aka, Traveling Merchant"] = DL.OAKA
LANDS = [c for c in DECK if c.name in ("Forest", "Island", "Mountain")]
# The pod never counters these hand-built casts: the cases pin the cards.
QUIET = {"counter_threshold": 99.0}

# The list's own counters, each smoked in its real games (AA).
# `year_of_hell_damage` left with the card (§0z312); its rule is A and YH.
SMOKE = ("weaver_copies", "cascade_casts", "conduit_uses",
         "rhystic_draws", "auras_attached",
         "roku_exiled", "aesir_returns", "pia_tutors",
         "enchantress_life", "rydia_rummages", "kyoshi_draws")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(dathon=False, lands=0, **cfg):
    g = SA.SagaGame(list(DECK), CMD,
                    # A mutation's knob (CFG) wins over a case's own.
                    dict(DEFAULT_CFG, turns=20, **QUIET, **{**cfg, **CFG}), 1)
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

    g = game(lands=2, weaver_copies=True)   # the copy rule, pinned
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
    g = game(counter_remove="rewind")     # the old rule, pinned (§0z297)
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

    g = game(dathon=True, lands=8)
    sk = [put(g, n) for n in ("Summon: Titan", "The Bath Song",
                              "City of Death")]
    for p, n in zip(sk, (1, 2, 1)):
        g.lore[id(p)] = n
    g.dathon_step()
    check("DS Dathon's sink skips a creature Saga and one it would end; "
          "City of Death to one short of its last chapter",
          ([S.lore_of(g, p) for p in sk], g.m["dathon_lore"],
           all(p in g.board for p in sk)), ([1, 2, 5], 4, True))

    g = game(dathon=True, lands=2)
    for _ in range(2):
        g.board.append(EN.Permanent(card=CARD["Island"], sick=False))
    g.hand = [CARD["Counterspell"]]
    city = put(g, "City of Death")
    g.lore[id(city)] = 1
    g.dathon_step()
    check("DK Dathon's sink keeps Counterspell's {U}{U}: one counter, "
          "kept once, {U}{U} still payable",
          (g.m["dathon_lore"], g.m["dathon_kept"], g.can_afford({"U": 2})),
          (1, 1, True))

    g = game()
    three = [CARD[n] for n in ("Arcane Denial", "Swan Song", "Cyclonic Rift")]
    check("V the census reads all three (§0z313); the counterspells wait "
          "for a response, Rift for a target",
          ([g.census_blind(c) for c in three],
           [OPP.hold_answer(g, c) for c in three],
           [OPP.counter_hits("Swan Song", k)
            for k in ("instant_sorcery", "Enchantment", "Creature")]),
          ([False, False, False], [True, True, True], [True, True, False]))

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

    # -- §0z291: the six left blind ---------------------------------------
    g = game()
    arg = put(g, "Argothian Enchantress")
    her = put(g, "Herald of the Pantheon")
    tg = OPP._spot_targets(g)
    check("HX Argothian Enchantress is not the pod's target; Herald is",
          (any(p is arg for p in tg), any(p is her for p in tg)),
          (False, True))

    g = game(lands=3)
    for p in g.board:
        p.sick = True
    g.hand = [LANDS[6], LANDS[7], LANDS[8]]
    SA._kyoshi_2(g, None)
    land = next(iter(g.earthbent.values()), None)
    ok = land is not None
    seen = ((land.counters, g.base_pt(land), any(p is land for p in
            g.creatures()), any(p is land for p in g.attackers()),
             g.animation_of(land)) if ok else None)
    if ok:
        g.make_permanent(SA.KYOSHI, sick=False)
        tr = OPP.trample_of(g, land)
        g.board.remove(land)
        g.graveyard.append(land.card)
        had = {id(p) for p in g.board}
        g.earthbend_returns()
        back = [p for p in g.board if id(p) not in had]
        ret = (len(back), bool(back) and back[0].tapped, g.earthbent)
    check("EB Kyoshi II: X counters on a 0/0 land creature, hasty; trample "
          "with Avatar Kyoshi; back tapped when it dies",
          (seen, tr, ret) if ok else None,
          ((3, (0, 0), True, True, None), True, (1, True, {})))

    g = game(lands=3)
    g.hand = [LANDS[6]]
    SA._kyoshi_2(g, None)
    g.precombat = True
    before = len(g.available_mana())
    g.precombat = False
    check("EB2 an earthbent land's mana is kept for combat, given after",
          (before, len(g.available_mana())), (2, 3))

    g = game(lands=2)
    g.hand = [LANDS[6], LANDS[7]]
    SA._kyoshi_2(g, None)
    land = next(iter(g.earthbent.values()), None)
    act = CARD["Blasphemous Act"]
    seen = (any(p is land for p in OPP._spot_targets(g)),
            any(p is land for p in OPP.own_wipe_victims(g, act)),
            OPP.threat_of(g, land) > 0)
    g.make_permanent(SA.KYOSHI, sick=False)
    check("EW the pod sees an earthbent land: targetable, swept, a threat; "
          "not targetable under Avatar Kyoshi",
          (seen, any(p is land for p in OPP._spot_targets(g)),
           any(p is land for p in OPP.own_wipe_victims(g, act))),
          ((True, True, True), False, True))

    g = game()
    o = g.opponents[0]
    o.creatures = 2.0
    bodies = OPP.pod_bodies(g, o)
    for q in g.opponents[1:]:
        q.creatures = 0.0
    stunned = OPP.stun_best_body(g)
    k = max(range(len(bodies)), key=lambda i: (bodies[i].power,
                                               bodies[i].toughness))
    blk = [b.ref for b in OPP.available_blockers(g, o)[0]]
    OPP.untap_bodies(o, len(bodies))
    first = (OPP.body_tapped(o, k), OPP.body_tapped(o, 1 - k))
    OPP.untap_bodies(o, len(bodies))
    check("ST a stunned body cannot block, stays tapped through one untap, "
          "then untaps",
          (stunned, k in blk, first, OPP.body_tapped(o, k)),
          (True, False, (True, False), False))

    g = game()
    for q, n in zip(g.opponents, (1.0, 3.0, 0.0)):
        q.creatures = n
        OPP.pod_bodies(g, q)
    g.enter_permanent(CARD["Kiora Bests the Sea God"])
    S.put_lore(g, [p for p in g.board
                   if p.card.name == "Kiora Bests the Sea God"][0], 1)
    big = max(g.opponents, key=lambda q: sum(
        b.power for b in OPP.pod_bodies(g, q)))
    n = len(OPP.pod_bodies(g, big))
    OPP.untap_bodies(big, n)
    check("KI Kiora II: every body of the opponent with the most power is "
          "stunned",
          (g.m["bodies_stunned"], all(OPP.body_tapped(big, i)
                                      for i in range(n))), (n, True))

    g = game()
    s = g.enter_permanent(CARD["The Wrath of Khan"])
    o = g.opponents[0]
    t = OPP.pod_turn(g)
    lands = OPP.pod_lands(g, o, t)
    S.put_lore(g, s, 2)
    check("ED Wrath of Khan III: each opponent sacrifices a land",
          ([q.lands_lost for q in g.opponents],
           round(lands - OPP.pod_lands(g, o, t), 6)),
          ([1.0, 1.0, 1.0], 1.0))

    g = game()
    g.enter_permanent(CARD["Year of Hell"])
    owed = dict(g.pod_cards_owed)
    g.turn = 2
    g.pod_main(0)
    early = dict(g.pod_cards_owed)
    g.turn = 6
    g.pod_main(0)
    check("YH Year of Hell: each opponent's card is played in its next main "
          "phase, from the pod's third turn",
          (owed, early, g.pod_cards_owed, g.m["pod_extra_cards_played"]),
          ({0: 1, 1: 1, 2: 1}, {0: 1, 1: 1, 2: 1}, {1: 1, 2: 1}, 1))

    def channel_game(lands):
        g = game()
        g.turn = 15
        for _ in range(lands - 1):
            g.board.append(EN.Permanent(card=CARD["Forest"], sick=False))
        g.board.append(EN.Permanent(card=LANDS[6], sick=False))   # {U}
        g.hand = [CARD["Otawara, Soaring City"]]
        for o in g.opponents:                  # one thing worth a card
            o.perms, o.bodies, o.body_tapped, o.creatures = [], [], [], 0.0
        g.opponents[0].perms = [PP.PodPerm(("A", 3, "draw", 0, 0, False))]
        return g
    g = channel_game(5)
    target = OPP.answer_target(g, OPP.Reach(frozenset(OPP.PIECE_TYPES), 1,
                                            99, 0)) is not None
    g.channel_step()
    g4 = channel_game(4)
    g4.channel_step()
    check("CH Otawara is channelled as an answer once five lands are out, "
          "not before",
          (target, g.m["channels"], g.m["pod_perms_answered"],
           len(g.opponents[0].perms),
           CARD["Otawara, Soaring City"] in g.graveyard, g4.m["channels"]),
          (True, 1, 1, 0, True, 0))

    g = game(pod_threats=False)
    for q in g.opponents:
        q.creatures = 2.0
        OPP.pod_bodies(g, q)
    SA._valefor_1(g, None)
    check("VB Valefor I: each opponent returns its greatest-mana-value "
          "creature", [q.creatures for q in g.opponents], [1.0, 1.0, 1.0])

    def paced_game(**cfg):
        g = game(dathon=True, pace_until=10, **cfg)
        g.turn = 8                          # budget: lib0 / 2
        g.pace_lib0 = len(g.library)
        for _ in range(len(g.library) // 2):
            g.library.pop()                 # this turn's budget spent
        return g
    song, saga = CARD["Song of Freyalise"], CARD["Year of Hell"]
    g = paced_game()
    held = g.worth_casting(song)
    hand = len(g.hand)
    declined = (g.may_draw(1), len(g.hand) - hand)
    for o in g.opponents:
        o.life = 2.0
    lethal = g.worth_casting(saga)
    g2 = paced_game(pace_casts=False)
    g3 = game(dathon=True)
    g3.turn = 8
    g3.pace_lib0 = len(g3.library)
    check("PC the pacing pilot: over budget a cast is held and a may-draw "
          "declined, a lethal Saga cast; draws only casts; off paces nothing",
          (held, declined, lethal, g2.worth_casting(song),
           g3.paced(5)),
          (False, (False, 0), True, True, True))

    # THE RAMP CANDIDATES (§0z296): not in the list, so built from the
    # module's constants.
    g = game(lands=2)
    units = len(g.available_mana())
    g.resolve(DL.WOLFWILLOW_HAVEN)
    haven = len(g.available_mana())
    g.resolve(DL.OVERGROWTH)
    check("RA Wolfwillow Haven adds one unit on its land, Overgrowth two",
          (haven - units, len(g.available_mana()) - haven), (1, 2))

    g = game(lands=2)
    g.hand = [CARD["Forest"], CARD["Island"]]
    g.land_drops, g.land_drops_used = 1, 1   # this turn's drop is used
    g.resolve(DL.EXPLORATION)
    played = sum(1 for p in g.board if p.card.is_land) - 2
    check("RB Exploration opens a second drop this turn; a turn starts "
          "with two while it is out",
          (played, g.hand == [CARD["Island"]] or g.hand == [CARD["Forest"]],
           g.turn_land_drops()), (1, True, 2))

    g = game(lands=2)
    elves = g.resolve(DL.LLANOWAR_ELVES)
    sick = len(g.available_mana())
    elves.sick = False
    check("RC Llanowar Elves taps for {G} once it is not summoning sick",
          (sick, len(g.available_mana())), (2, 3))

    # THE START-OF-TURN BATCH (§0z297): the turn's own steps, by hand.
    def batch(g):
        for p in g.board:
            p.tapped = False
        g.plan_triggers()
        g.in_batch = True
        S.precombat_main(g)
        g.in_batch = False

    g = game(lands=2)
    g.cfg["counter_remove"] = "lock"
    conduit = put(g, "Power Conduit")
    yh, carnage = put(g, "Year of Hell"), put(g, "Maximum Carnage")
    g.lore[id(yh)] = g.lore[id(carnage)] = 2
    batch(g)
    first = (carnage in g.board, yh in g.board, conduit.tapped,
             g.lore.get(id(carnage)))
    life = opp_life(g)
    batch(g)
    check("LK the lock: Carnage (5) kept at lore 2 with III on the stack "
          "and III again next turn; Year of Hell (3) sacrificed",
          (first, life - opp_life(g), g.m["sagas_locked"]),
          ((True, False, True, 2), 15, 2))

    calls = []

    def record(name, n):
        real = SA.CHAPTERS[name][n]
        SA.CHAPTERS[name][n] = lambda g, s: (calls.append(name), real(g, s))
        return real

    got = []
    for how in (True, "best"):
        calls.clear()
        g = game(lands=3)
        g.cfg["weaver_copies"] = how
        put(g, "Weaver of Harmony")
        song, kiora = put(g, "Song of Freyalise"), put(
            g, "Kiora Bests the Sea God")
        g.lore[id(song)] = g.lore[id(kiora)] = 0
        reals = [record("Song of Freyalise", 1),
                 record("Kiora Bests the Sea God", 1)]
        try:
            batch(g)
        finally:
            SA.CHAPTERS["Song of Freyalise"][1] = reals[0]
            SA.CHAPTERS["Kiora Bests the Sea God"][1] = reals[1]
        got.append(calls.count("Kiora Bests the Sea God"))
    check("WB Weaver 'best' copies the batch's greater mana value (Kiora, "
          "7) where True copies the first (Song, 2)", got, [1, 2])

    got = []
    for how in ("best", "batch"):
        calls.clear()
        g = game(lands=9)
        g.cfg["weaver_copies"] = how
        put(g, "Weaver of Harmony")
        song = put(g, "Song of Freyalise")
        g.lore[id(song)] = 0
        g.hand = [CARD["Kiora Bests the Sea God"]]
        real = record("Song of Freyalise", 1)
        try:
            batch(g)
        finally:
            SA.CHAPTERS["Song of Freyalise"][1] = real
        got.append((calls.count("Song of Freyalise"), g.weaver_floor))
    check("WW 'best' waits for the Kiora (7) the main phase casts first; "
          "'batch' copies Song now", got, [(1, 7), (2, 0)])

    # ETERNAL WITNESS (§0z298). The pair is DERIVED from the generated
    # rank (§0z336): `top`, the highest-ranked nonland with a costlier card
    # ranked below it, and `heavy`, the costliest such card -- so the row
    # rule (top), the mana-value fallback an empty rank leaves (heavy) and
    # the want order (Three Visits, the turn-9 land search) all differ.
    pool = sorted(n for n in WITNESS_RANK
                  if n in CARD and not CARD[n].is_land and n != "Three Visits")
    pairs = [(a, b) for a in pool for b in pool
             if WITNESS_RANK[a] > WITNESS_RANK[b] and CARD[b].mv > CARD[a].mv]
    top = max({a for a, _ in pairs}, key=WITNESS_RANK.__getitem__)
    heavy = max((b for a, b in pairs if a == top),
                key=lambda n: (CARD[n].mv, n))
    got = []
    for by_row in (True, False):
        g = game(lands=6, return_by_row=by_row)
        g.graveyard = [CARD[n] for n in ("Three Visits", heavy, top, "Forest")]
        got.append(g.return_pick(list(g.graveyard)).name)
    check(f"RW Witness: by row, {top} (its row above {heavy}'s, which costs "
          f"more); by the want order, another card",
          (got[0], got[1] != top), (top, True))

    # HEAVEN SENT (§0z299).
    g = game(lands=2)
    hs = put(g, "Heaven Sent")
    g.lore[id(hs)] = 0
    S.put_lore(g, hs, 1)
    clues = sum(1 for p in g.board if p.card is SA.CLUE)
    hand = len(g.hand)
    g.crack_clues()
    check("HS1 Heaven Sent I: a Clue, cracked for a card with {2}",
          (clues, len(g.hand) - hand,
           sum(1 for p in g.board if p.card is SA.CLUE)), (1, 1, 0))

    def ur_game():
        g = game(lands=2)
        g.commander_cast = True
        for n in ("Island", "Mountain"):
            g.board.append(EN.Permanent(card=CARD[n], sick=False))
        hs = put(g, "Heaven Sent")
        g.lore[id(hs)] = 2
        return g, hs

    g, hs = ur_game()
    life = opp_life(g)
    S.put_lore(g, hs, 1)
    exiled = (hs in g.board, CARD["Heaven Sent"] in g.playable,
              life - opp_life(g))
    g.main_phase(precombat=True)
    check("HS2 III: 1 to each, exiled and recast this turn (a new Clue)",
          (exiled, g.m["heaven_recasts"], g.has("Heaven Sent"),
           sum(1 for p in g.board if p.card is SA.CLUE)),
          ((False, True, 3), 1, True, 1))

    g, hs = ur_game()
    OPP.living(g)[0].life = 1
    hand = len(g.hand)
    S.put_lore(g, hs, 1)
    check("HS3 III kills: seven cards, the Saga sacrificed, not exiled",
          (len(g.hand) - hand, g.has("Heaven Sent"),
           CARD["Heaven Sent"] in g.playable,
           CARD["Heaven Sent"] in g.graveyard), (7, False, False, True))

    # THE LAND POLICIES (§0z301), each off by default.
    g = game(lands=3, saga_late_land=True)
    g.hand = [LANDS[0]]                     # drawn after the land step
    first = (g.late_land("main1"), LANDS[0] in g.hand,
             sum(p.card.is_land for p in g.board), g.m["late_land_main1"])
    g.hand = [LANDS[1]]
    second = (g.late_land("main2"), LANDS[1] in g.hand)
    g2 = game(lands=3, saga_late_land=False)
    g2.hand = [LANDS[0]]
    off = (g2.late_land("main1"), LANDS[0] in g2.hand)
    late = {}
    for on in (False, True):
        late[on] = 0
        for seed in range(5000, 5012):
            r = SA.simulate(DECK, CMD, dict(DEFAULT_CFG, turns=20, **{
                "saga_late_land": on, **CFG}), seed)
            late[on] += r["late_land_drops"]
    check("LL the late land drop: a land drawn after the land step is "
          "played, not once the drop is used; off it waits; the turn takes it",
          (first, second, off, late[False], late[True] > 0),
          ((True, False, 4, 1), (False, True), (False, True), 0, True))

    SPELLS = [CARD[n] for n in (
        "Song of Freyalise", "Year of Hell", "Sylvan Library",
        "Rhystic Study", "Eternal Witness", "Pia, Aether Ascetic",
        "Herald of the Pantheon", "Argothian Enchantress")]
    kept = {}
    for keep in (0, 1):
        g = game(lands=7, cleanup_keep_lands=keep)
        g.hand = SPELLS + [LANDS[0]]
        kept[keep] = (g.cleanup(), LANDS[0] in g.hand, len(g.hand))
    shared = []
    for pick in (None, SA.SagaGame.cleanup_pick):
        g = game(lands=7, cleanup_keep_lands=0)
        g.hand = SPELLS[:5] + [LANDS[0]] + SPELLS[5:] + [LANDS[1], LANDS[2]]
        EN.cleanup_step(g, pick=pick)
        # The same cards; not the same order (the tail goes best first,
        # the pick worst first), which nothing here reads.
        shared.append(sorted(c.name for c in g.graveyard))
    check("KL cleanup_keep_lands: 1 keeps the hand's one land, 0 discards "
          "it; the pick at 0 discards what the shared order does",
          (kept[1], kept[0], shared[0] == shared[1], len(shared[0])),
          ((2, True, 7), (2, False, 7), True, 4))

    tower, vents = CARD["Reliquary Tower"], CARD["Steam Vents"]
    played = {}
    for on in (False, True):
        g = game(lands=1, tower_first=on)       # a Forest: {U}{R} missing
        g.hand = [vents, tower]
        g.land_step()
        played[on] = (g.has("Reliquary Tower"), g.has("Steam Vents"),
                      vents in g.hand)
        if on:
            g.hand = SPELLS + [CARD["Eternal Witness"]]
            no_max = (g.cleanup(), len(g.hand), g.m["tower_first"])
    check("RT tower_first: the Tower over a land of two missing colours "
          "(off, the colours win); then nothing is discarded",
          (played[False], played[True], no_max),
          ((False, True, False), (True, False, True), (0, 9, 1)))

    g = game(lands=7, cleanup_keep_lands=1, tower_first=True)
    g.hand = SPELLS + [LANDS[0], tower]
    g.cleanup()
    check("RT2 the land cleanup keeps is the Tower, not the Forest before it",
          (tower in g.hand, LANDS[0] in g.hand), (True, False))

    held = {}
    for on in (False, True):
        g = game(dathon=True, cast_guard_chapter=on)
        g.library = g.library[:11]          # the reserve is ten (§0z303)
        held[on] = (g.cast_draws(CARD["Year of Hell"]),
                    g.worth_casting(CARD["Year of Hell"]))
    check("CG the cast guard counts chapter I: Year of Hell with eleven "
          "cards left is held; off, it is cast",
          (held[True], held[False]), ((2, False), (1, True)))

    # THE FOUR CANDIDATES (§0z304).
    g = game()
    song, witness = CARD["Song of Freyalise"], CARD["Eternal Witness"]
    before = (g.cost_of(song), g.cost_of(witness))
    put(g, "Cloud Key")
    check("CK Cloud Key (enchantment): an enchantment costs {1} less, a "
          "creature does not",
          (before, g.cost_of(song), g.cost_of(witness)),
          (({"gen": 1, "G": 1}, {"gen": 1, "G": 2}), {"gen": 0, "G": 1},
           {"gen": 1, "G": 2}))

    g = game(lands=2)
    nest = g.make_permanent(CARD["Nesting Grounds"], sick=False)
    cheap, dear = put(g, "Song of Freyalise"), put(g, "Maximum Carnage")
    g.lore[id(cheap)] = g.lore[id(dear)] = 1
    fired = g.m["chapters_resolved"]
    g.nesting_step()
    moved = (S.lore_of(g, cheap), S.lore_of(g, dear), nest.tapped,
             g.m["chapters_resolved"] - fired, g.m["nesting_moves"])
    g2 = game(lands=2)
    g2.make_permanent(CARD["Nesting Grounds"], sick=False)
    one = put(g2, "Maximum Carnage")
    g2.lore[id(one)] = 1
    g2.nesting_step()
    slot = [CARD["Nesting Grounds"] if c.name == "Sylvan Library" else c
            for c in DL.before_pair(DECK)]       # the list it was pinned on
    moves = {}
    for when in ("off", "main1"):
        moves[when] = sum(SA.simulate(slot, CMD, dict(
            DEFAULT_CFG, turns=20, **{"nesting_when": when, **CFG}),
            seed)["nesting_moves"] for seed in range(5000, 5012))
    check("NG Nesting Grounds: a lore counter from the cheapest Saga onto "
          "the dearest, whose next chapter fires; one Saga, no move; the "
          "turn moves",
          (moved, g2.m["nesting_moves"], moves["off"], moves["main1"] > 0),
          ((0, 2, True, 1, 1), 0, 0, True))

    got = {}
    for lib, life in ((15, 30), (60, 30)):
        g = game(lands=2)
        put(g, "Elixir of Immortality")
        g.library = g.library[:lib]
        g.graveyard = [CARD["Sol Ring"], CARD["Year of Hell"],
                       CARD["Song of Freyalise"]]
        g.your_life = life
        g.elixir_step()
        got[lib] = (g.your_life - life, len(g.library), len(g.graveyard),
                    g.has("Elixir of Immortality"), g.m["elixir_uses"])
    check("EL Elixir: at 15 cards it gains 5 and shuffles itself and the "
          "graveyard back; with a full library and high life it waits",
          (got[15], got[60][0], got[60][4]),
          ((5, 19, 0, False, 1), 0, 0))

    tapped = {}
    for when in ("main1", "spare"):
        g = game(lands=1, nesting_when=when)
        nest = g.make_permanent(CARD["Nesting Grounds"], sick=False)
        g.hand = [CARD["Song of Freyalise"]]          # the hand wants {G}
        g.pay({"gen": 1})
        tapped[when] = (nest.tapped, g.board[0].tapped)
    check("NG2 spare: the {1} is paid from the Forest, Nesting Grounds kept; "
          "main1 taps the colourless land first",
          (tapped["spare"], tapped["main1"]), ((False, True), (True, False)))

    took = {}
    for source in ("cheap", "repeat"):
        g = game(lands=2, nesting_source=source)
        g.make_permanent(CARD["Nesting Grounds"], sick=False)
        sagas = {n: put(g, n) for n in ("Maximum Carnage", "Year of Hell",
                                         "Song of Freyalise", "The Bath Song")}
        for n, perm in sagas.items():
            g.lore[id(perm)] = 2 if n == "The Bath Song" else 1
        g.nesting_step()
        took[source] = tuple(S.lore_of(g, sagas[n]) for n in sagas)
    check("NG3 repeat: off the dearest live Saga not at its last chapter's "
          "edge (Year of Hell); cheap: off Song of Freyalise",
          (took["repeat"], took["cheap"]), ((2, 0, 1, 2), (2, 1, 0, 2)))

    g = game()
    units = len(g.available_mana())
    put(g, "Thought Vessel")
    g.hand = list(SPELLS) + [CARD["Eternal Witness"]]
    check("TV Thought Vessel: no maximum hand size, and {C}",
          (g.cleanup(), len(g.hand), len(g.available_mana()) - units),
          (0, 9, 1))

    tot = {k: 0 for k in SMOKE}
    for seed in range(5000, 5040):
        # Weaver copies here so its counter is smoked (False is the
        # default since §0z297); a mutation's knob wins.
        r = SA.simulate(DECK, CMD, dict(DEFAULT_CFG, turns=20, **{
            "weaver_copies": True, **CFG}), seed)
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
        # The land step as it was before Roku: the hand's lands only
        # (through `play_one_land`, so it mutates Roku and not §0z301).
        def land_step(g, every_drop=True):
            before = {id(p) for p in g.board if p.card.is_land}
            g.play_one_land()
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

    real_untap = OPP.untap_bodies
    real_bounce = OPP.bounce_greatest_mv
    real_untargetable = OPP.untargetable

    def targetable():
        OPP.untargetable = lambda g, perm: False

    def untap_all():
        def untap(o, n):
            o.body_tapped = [False] * n
        OPP.untap_bodies = untap

    def no_bounce():
        OPP.bounce_greatest_mv = lambda g, o: ""

    real_anim = SA.SagaGame.animated_lands
    real_paced = SA.SagaGame.paced

    def no_pacing():
        SA.SagaGame.paced = lambda g, n: True

    def no_animated():
        SA.SagaGame.animated_lands = lambda g, targeted=False: []

    real_drops = SA.SagaGame.turn_land_drops
    real_lock = SA.SagaGame.lock_saga
    real_plan = SA.SagaGame.plan_triggers
    real_soon = SA.SagaGame.castable_soon

    def no_lock():
        SA.SagaGame.lock_saga = lambda g, perm, n: None

    def no_plan():
        def plan(g):
            g.lock_plan, g.weaver_plan, g.weaver_floor = set(), [], 0
        SA.SagaGame.plan_triggers = plan

    import edhmc.decks._return_rank as RRK
    real_rank = dict(RRK.RANK["dathonlist"])

    def empty_rank():
        RRK.RANK["dathonlist"].clear()

    real_clues = SA.SagaGame.crack_clues
    real_h3 = SA.CHAPTERS["Heaven Sent"][3]

    def no_clues():
        SA.SagaGame.crack_clues = lambda g: None

    def h3_damage_only():
        SA.CHAPTERS["Heaven Sent"][3] = lambda g, s: g.deal_pod_damage(
            OPP.pod_size(g), each=True)

    def never_soon():
        SA.SagaGame.castable_soon = lambda g, card, extra=0: False

    def one_unit():
        SA.AURAS["Overgrowth"] = "G"

    def one_drop():
        SA.SagaGame.turn_land_drops = lambda g: 1

    real_nest = SA.SagaGame.nesting_step
    real_nomax = set(EN.NO_MAX_HAND_SIZE)

    def no_nest():
        SA.SagaGame.nesting_step = lambda g: None

    def no_vessel():
        EN.NO_MAX_HAND_SIZE.discard("Thought Vessel")

    real_blind = SA.SagaGame.census_blind

    def blind_by_name():
        # The draft's rule (§0z290): held by name, whatever the census reads.
        SA.SagaGame.census_blind = lambda g, card: card.name in SA.CENSUS_BLIND

    real_late = SA.SagaGame.late_land
    real_pick = SA.SagaGame.cleanup_pick
    real_one = SA.SagaGame.play_one_land
    real_lrank = SA.SagaGame.land_rank

    def no_late():
        SA.SagaGame.late_land = lambda g, step="main": False

    def tail_pick():
        SA.SagaGame.cleanup_pick = lambda g: EN.want_order(g, g.hand)[-1]

    def no_tower():
        SA.SagaGame.play_one_land = lambda g: EN.play_land(g)

    def flat_rank():
        SA.SagaGame.land_rank = lambda g, card: 0.0

    muts = [
        ("Argothian is not an enchantress", {"J"}, None, no_argothian),
        ("cost_of returns the printed cost", {"I", "W", "CK"}, None,
         printed_cost),
        ("uncounterable False", {"K"}, {"uncounterable": False}, None),
        ("weaver_copies False", {"L2", "AA"}, {"weaver_copies": False},
         None),
        ("cast_draw_guard False", {"U", "CG"}, {"cast_draw_guard": False},
         None),
        ("remora_keep 0", {"Q"}, {"remora_keep": 0}, None),
        ("counter_remove off", {"O", "AA"}, {"counter_remove": "off"}, None),
        ("the land step ignores Roku's cards", {"E2"}, None,
         plain_land_step),
        ("prune_auras does nothing", {"M"}, None, no_prune),
        ("cascade does nothing", {"N", "AA"}, None, no_cascade),
        ("finality is ignored", {"P"}, None, no_finality),
        ("opponents.untargetable answers False", {"HX"}, None, targetable),
        ("earthbend_attacks False", {"EB2"}, {"earthbend_attacks": False},
         None),
        ("untap_bodies ignores a stun", {"ST", "KI"}, None, untap_all),
        ("edict_takes off", {"ED"}, {"edict_takes": "off"}, None),
        ("pod_extra_cards False", {"YH"}, {"pod_extra_cards": False}, None),
        ("channel_min_lands 99", {"CH"}, {"channel_min_lands": 99}, None),
        ("bounce_greatest_mv bounces nothing", {"VB"}, None, no_bounce),
        ("animated_lands says none", {"EW"}, None, no_animated),
        ("paced() always allows", {"PC"}, None, no_pacing),
        ("Overgrowth adds one unit, not two", {"RA"}, None, one_unit),
        ("turn_land_drops ignores Exploration", {"RB"}, None, one_drop),
        ("lock_saga does nothing", {"LK"}, None, no_lock),
        ("plan_triggers plans nothing", {"LK", "WB", "WW"}, None, no_plan),
        ("castable_soon is always False", {"WW"}, None, never_soon),
        ("the return rank is empty", {"RW"}, None, empty_rank),
        ("crack_clues does nothing", {"HS1"}, None, no_clues),
        ("Heaven Sent III only deals the damage", {"HS2", "HS3"}, None,
         h3_damage_only),
        ("late_land never plays", {"LL"}, None, no_late),
        ("cleanup_pick is the shared order's tail", {"KL", "RT2"}, None,
         tail_pick),
        ("play_one_land ignores tower_first", {"RT"}, None, no_tower),
        ("land_rank is 0 for every land", {"RT2"}, None, flat_rank),
        ("cast_guard_chapter False", {"CG"}, {"cast_guard_chapter": False},
         None),
        ("cloud_key_type Instant", {"CK"}, {"cloud_key_type": "Instant"},
         None),
        ("nesting_step does nothing", {"NG", "NG3"}, None, no_nest),
        ("elixir thresholds 0", {"EL"}, {"elixir_library": 0,
                                         "elixir_life": 0}, None),
        ("Thought Vessel out of NO_MAX_HAND_SIZE", {"TV"}, None, no_vessel),
        ("census_blind by name, as a draft", {"V"}, None, blind_by_name),
        ("dathon_skip none", {"DS"}, {"dathon_skip": "none"}, None),
        ("dathon_keep False", {"DK"}, {"dathon_keep": False}, None),
        ("nesting_when main1", {"NG", "NG2"}, {"nesting_when": "main1"},
         None),
        ("nesting_source cheap", {"NG3"}, {"nesting_source": "cheap"}, None),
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
            OPP.untap_bodies = real_untap
            OPP.bounce_greatest_mv = real_bounce
            OPP.untargetable = real_untargetable
            SA.SagaGame.animated_lands = real_anim
            SA.SagaGame.paced = real_paced
            SA.SagaGame.turn_land_drops = real_drops
            SA.SagaGame.lock_saga = real_lock
            SA.SagaGame.plan_triggers = real_plan
            SA.SagaGame.castable_soon = real_soon
            RRK.RANK["dathonlist"].clear()
            RRK.RANK["dathonlist"].update(real_rank)
            SA.SagaGame.crack_clues = real_clues
            SA.CHAPTERS["Heaven Sent"][3] = real_h3
            SA.AURAS["Overgrowth"] = "GG"
            SA.SagaGame.late_land = real_late
            SA.SagaGame.nesting_step = real_nest
            SA.SagaGame.census_blind = real_blind
            EN.NO_MAX_HAND_SIZE.clear()
            EN.NO_MAX_HAND_SIZE.update(real_nomax)
            SA.SagaGame.cleanup_pick = real_pick
            SA.SagaGame.play_one_land = real_one
            SA.SagaGame.land_rank = real_lrank
            CFG.clear()
        ok = got == want
        bad += not ok
        print(f"\n{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    print(f"{len(muts) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
