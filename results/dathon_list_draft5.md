# Dathon, His Heart Open -- draft list 5 (for the owner's review)

Prepared 2026-12-02 from draft 4 (`results/dathon_list_draft4.md`; drafts 1-4
kept for comparison). **A preliminary list, not measured.** 100 cards. The
record of how it was built and what is next is §0z288, §0z289 and queue item
57.

**The owner's rules** are draft 2's: Game Changers and fetchlands are fine;
Mana Drain, Fierce Guardianship, The One Ring and Jeska's Will are HELD for
cost, not rejected; Mystic Remora is in. 37 lands (draft 4).

## Changes from draft 4

The owner: "take all twelve swaps and make draft 5" -- the twelve §0z289
proposed from EDHREC (`results/dathon_edhrec_overlap.md`: the share of
Dathon's 1,011 EDHREC decks that play each card, in brackets).

| out | in | why |
|---|---|---|
| Llanowar Elves (10%) | Wild Growth (65%) | ramp that is an enchantment cast |
| Rampant Growth (12%) | Utopia Sprawl (62%) | the same |
| Kodama's Reach (--) | Fertile Ground (48%) | the same |
| Jhoira, Weatherlight Captain (7%) | Weaver of Harmony (38%) | copies a Saga chapter or another enchantment's trigger |
| Evolution Sage (9%) | Pia, Aether Ascetic (52%) | finds an enchantment |
| Ezuri, Stalker of Spheres (--) | O'aka, Traveling Merchant (49%) | a card per counter removed |
| The Sixth Doctor (16%) | Wildsear, Scouring Maw (50%) | enchantments from hand cascade |
| Krosan Grip (--) | Summon: Valefor (59%) | removal that is a Saga |
| Karplusan Forest (34%) | Spire Garden (53%) | untapped with two opponents, no pain |
| Yavimaya Coast (38%) | Rejuvenating Springs (54%) | the same |
| Shivan Reef (35%) | Training Center (50%) | the same |
| Cinder Glade (27%) | Exotic Orchard (63%) | any colour |

`--` = not in Dathon's EDHREC top lists. Popularity, not win rate: EDHREC
publishes none, and nothing here is simulated.

**What moved:**

- **37 enchantments, from 32** (25 Sagas, from 24; 26 after the proliferate
  cut below): every one a card from
  Dathon when cast, and a trigger for the enchantresses.
- **Average mana value 3.23**, from 3.31 (3.18 after the proliferate cut).
- **The mana is unchanged at 37 lands.** The land-count goldfish
  (`python -m diagnostics.run_land_count --kit=draft5`; 200,000 games, the
  same floor as draft 4's table) with the three land Auras for Llanowar
  Elves, Rampant Growth and Kodama's Reach:

  | 37 lands | 3 mana T3 | 4 by T4 | 5 by T5 | 6 by T6 | <3 mana on T4 | 3+ spare lands in hand T6 | lands in play T6 |
  |---|---|---|---|---|---|---|---|
  | draft 4 | 96.7% | 90.9% | 82.2% | 69.8% | 1.8% | 1.1% | 5.62 |
  | draft 5 | 97.1% | 91.3% | 82.1% | 69.9% | 1.6% | 1.1% | 5.35 |

  The same mana from fewer lands: the Auras make it, and an Aura goes when
  its land does (land destruction, a bounce, a wipe of enchantments).
- **Colour**: the spells ask for 42 green mana symbols, 20 blue and 14 red
  (43, 17 and 14 after the proliferate cut),
  from 29, 24 and 23 sources (lands that make or fetch the colour, mana
  creatures, rocks and the land Auras; draft 4 by the same count: 27, 21
  and 21 -- draft 4's own "20, 17 and 17" was a narrower count).

### Then: proliferate out

The owner: "cut Flux Channeler and Inexorable Tide too" -- the last of the
proliferate package draft 1 invented, which Dathon players do not run
(Flux Channeler in 11% of Dathon's EDHREC decks, Inexorable Tide not in
his lists). The two slots go to the next two non-land cards on the same
EDHREC ranking (the owner's earlier cuts, The Weatherseed Treaty and
Summon: Magus Sisters, skipped; Nesting Grounds ranks above both but is a
land, and the land slots are full):

| out | in | why |
|---|---|---|
| Flux Channeler (11%) | Power Conduit (35%; all seven other Saga commanders) | moves counters, as Dathon players do instead of proliferating |
| Inexorable Tide (--) | The Aesir Escape Valhalla (32%; six of seven) | a Saga that returns to hand: Dathon's trigger twice |

After both: 37 enchantments (26 Sagas), average mana value **3.18**; the
spells ask for 43 green, 17 blue and 14 red mana symbols; colour sources
unchanged.

Every card checked on Scryfall: Commander-legal, inside green-blue-red, no
duplicates. Game Changers (Scryfall's flag): Rhystic Study, Cyclonic Rift.
37 lands, 11 of them fetchlands. Prices: none of the incoming cards over
$10 (Training Center $7.93, Spire Garden $6.67, Power Conduit $6.54;
Wildsear unpriced).


## Sagas (26) -- each cast draws a card and deals 2 to every opponent with Dathon out

| card | mv | EDHREC rank | why |
|---|---|---|---|
| Fable of the Mirror-Breaker | 3 | 1753 | Goblin + Treasures, rummage, then Kiki-Jiki copies |
| Summon: Fenrir | 3 | 1892 | 3-mana creature Saga: land, counter, card |
| Summon: Titan | 5 | 1897 | 7/7 trample; returns your lands from the graveyard |
| There and Back Again | 5 | 2051 | Mountain, then Smaug (6/6 flier, 14 Treasures on death) |
| The Legend of Kyoshi | 6 | 2879 | draws by greatest power, flips into a mana Avatar |
| The Mending of Dominaria | 5 | 3601 | recursion and every land back |
| The Legend of Roku | 4 | 3976 | impulse draw, mana, flips to a 4/4 Avatar |
| City of Death | 3 | 4535 | Treasure, then five token copies |
| Maximum Carnage | 5 | 4596 | pod attacks away from you, RRR, 5 to each opponent |
| Song of Freyalise | 2 | 4659 | creatures tap for mana, then counters + indestructible |
| Azusa's Many Journeys | 2 | 4840 | 2-mana: extra land, life, flips to a 3/3 |
| The Bath Song | 4 | 5037 | draw 2/discard twice, UU |
| Kiora Bests the Sea God | 7 | 4717 | 8/8 hexproof, tap an opponent down, steal a permanent |
| Summon: Kujata | 6 | 5776 | 7/5 trample haste; discard-for-damage finisher |
| The Legend of Kuruk | 4 | 5794 | scry-draw twice, flips to a token-making Avatar |
| Jugan Defends the Temple | 3 | 6190 | mana dork, counters, flips to a 2/2 flier |
| The First Iroan Games | 3 | 6280 | token, three counters, draw 2, Gold |
| Boseiju Reaches Skyward | 4 | 6355 | two Forests to hand, flips to a big reach body |
| The Misty Mountains Cold | 3 | 6463 | Treasure each chapter, then a 6/6 flying Dragon |
| Song of Eärendil | 5 | 7662 | scry 2 draw 2, Treasure + flier, team flying |
| Summon: Bahamut | 9 | 1155 | 9/9 flier; destroys two nonland permanents, draws 2, then damage = your permanents' total mana value to each opponent |
| The Wrath of Khan | 3 | 25919 | 4 to a creature and borrow it, a loot, each opponent sacrifices a nontoken permanent |
| Year of Hell | 3 | 27276 | each chapter everyone draws and takes 2: with Dathon, 8 to each opponent -- and 6 to YOU |
| All Good Things... | 5 | 30160 | draw 2 exile 1, three times; IV gains 10 life (exile lands to make it) |
| Summon: Valefor | 5 | 4388 | removal that is a Saga: I returns each opponent's greatest-mana-value creature to hand; II-IV tap one and stun it; a flying Drake meanwhile |
| The Aesir Escape Valhalla | 3 | 6969 | I exiles a permanent card from your graveyard (life = its mana value), II puts that many +1/+1 counters on a creature, III returns the Saga and that card to your hand: cast it again for Dathon's card and 2 damage |

## Saga and enchantment engines (14)

| card | mv | EDHREC rank | why |
|---|---|---|---|
| Sanctum Weaver | 2 | 682 | mana = enchantments you control |
| Eidolon of Blossoms | 4 | 959 | constellation: a card per enchantment |
| Enchantress's Presence | 3 | 1055 | a card per enchantment cast |
| Setessan Champion | 3 | 1086 | constellation: counter + card |
| Destiny Spinner | 2 | 1067 | Sagas can't be countered; animates lands late |
| Argothian Enchantress | 2 | 3837 | shroud enchantress |
| Verduran Enchantress | 3 | 2449 | enchantress |
| Herald of the Pantheon | 2 | 1990 | enchantments cost 1 less; LIFE per enchantment cast |
| Weaver of Harmony | 2 | 2177 | {G}, {T}: copies a triggered or activated ability of an enchantment -- a Saga chapter, Enchantress's Presence, Eidolon of Blossoms, Mystic Remora (not Setessan Champion or the Enchantresses: plain creatures); other enchantment creatures +1/+1 |
| Wildsear, Scouring Maw | 5 | 3790 | enchantment spells from hand cascade |
| Power Conduit | 2 | 3111 | {T}, remove a counter from a permanent you control: a +1/+1 counter on a creature (or a charge counter on an artifact). A lore counter taken off a Saga is put back the next turn, and its chapter triggers again |
| Pia, Aether Ascetic | 3 | 5074 | on entering, discard a card to find an enchantment |
| O'aka, Traveling Merchant | 2 | 3233 | {T}, remove a counter from a nonland permanent: draw (a lore counter, or Setessan Champion's +1/+1 counters) |
| Rydia, Summoner of Mist | 2 | 4649 | Sagas back from the graveyard |

## Ramp (10)

| card | mv | EDHREC rank | why |
|---|---|---|---|
| Sol Ring | 1 | 1 | ramp |
| Arcane Signet | 2 | 3 | ramp |
| Birds of Paradise | 1 | 35 | ramp, any colour |
| Wild Growth | 1 | 221 | ramp that is an enchantment: Dathon draws, the enchantresses trigger, Sanctum Weaver counts it |
| Cultivate | 3 | 20 | ramp + fixing |
| Farseek | 2 | 23 | ramp + fixing (duals) |
| Nature's Lore | 2 | 26 | untapped Forest (duals) |
| Three Visits | 2 | 40 | untapped Forest (duals) |
| Utopia Sprawl | 1 | 353 | the same, on a Forest (6 basics, 3 Forest-typed duals any fetchland finds) |
| Fertile Ground | 2 | 1107 | the same, any colour |

## Card draw (4)

| card | mv | EDHREC rank | why |
|---|---|---|---|
| Rhystic Study | 3 | 46 | draw (Game Changer) |
| Sylvan Library | 2 | 262 | card selection |
| Eternal Witness | 3 | 122 | recursion |
| Mystic Remora | 1 | 103 | cheap enchantment: draws on opponents' noncreature spells, and is an enchantment cast for Dathon and the enchantresses |

## Interaction and protection (8)

| card | mv | EDHREC rank | why |
|---|---|---|---|
| Counterspell | 2 | 16 | protect the engine |
| Arcane Denial | 2 | 52 | cheap counter |
| Swan Song | 1 | 63 | protects against removal on your enchantments |
| Beast Within | 3 | 25 | any permanent |
| Chaos Warp | 3 | 28 | any permanent |
| Cyclonic Rift | 2 | 58 | reset / finisher (Game Changer) |
| Heroic Intervention | 2 | 27 | saves the board from a wipe |
| Blasphemous Act | 9 | 22 | wipe that spares your noncreature Sagas |

## Lands (27 nonbasic)

| card | mv | EDHREC rank | why |
|---|---|---|---|
| Command Tower |  | 2 |  |
| Reliquary Tower |  | 10 |  |
| Karn's Bastion |  | 209 |  |
| Boseiju, Who Endures |  | 78 |  |
| Otawara, Soaring City |  | 89 |  |
| Misty Rainforest |  | 41 |  |
| Wooded Foothills |  | 47 |  |
| Scalding Tarn |  | 50 |  |
| Fabled Passage |  | 37 |  |
| Polluted Delta |  | 36 | fetches an Island (shocks, Triome) |
| Flooded Strand |  | 38 | fetches an Island |
| Bloodstained Mire |  | 43 | fetches a Mountain |
| Windswept Heath |  | 45 | fetches a Forest |
| Verdant Catacombs |  | 48 | fetches a Forest |
| Arid Mesa |  | 55 | fetches a Mountain |
| Prismatic Vista |  | 191 | fetches a basic, untapped |
| Breeding Pool |  | 61 |  |
| Steam Vents |  | 62 |  |
| Stomping Ground |  | 69 |  |
| Sulfur Falls |  | 75 |  |
| Hinterland Harbor |  | 98 |  |
| Rootbound Crag |  | 128 |  |
| Training Center |  | 154 | U/R, the same |
| Rejuvenating Springs |  | 149 | G/U, the same |
| Spire Garden |  | 186 | R/G, untapped with two or more opponents |
| Exotic Orchard |  | 9 | any colour an opponent's land makes |
| Ketria Triome |  | 361 |  |

## Basic lands (10)

| card | mv | EDHREC rank | why |
|---|---|---|---|
| 6 Forest | | | |
| 2 Island | | | |
| 2 Mountain | | | |
