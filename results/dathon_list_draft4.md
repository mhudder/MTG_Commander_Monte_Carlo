# Dathon, His Heart Open -- draft list 4 (for the owner's review)

Prepared 2026-12-01 from draft 3 (`results/dathon_list_draft3.md`; drafts 1-3
kept for comparison). **A preliminary list, not measured.** 100 cards. The record of how it was
built and what is next is §0z288 and queue item 57.

**The owner's rules** are draft 2's: Game Changers and fetchlands are fine;
Mana Drain, Fierce Guardianship, The One Ring and Jeska's Will are HELD for
cost, not rejected; Mystic Remora is in.

## Changes from draft 3

The owner: "go to 37, cut Weatherseed Treaty and Magus Sisters".

- **Out:** The Weatherseed Treaty, Summon: Magus Sisters. **In:** two Forests
  (6 Forest, 2 Island, 2 Mountain): the spells ask for 43 green mana symbols
  to 21 blue and 14 red, from 20, 17 and 17 sources.
- **Why 37.** Published guides put a moderate-ramp deck at ~37-38 lands
  and a ramp-heavy one at 33-34; the owner's seven decks run 34-41, median
  35 (the census, §0z235). A mana-only simulation of this list's ten ramp
  pieces (`diagnostics/run_land_count.py`; 200,000 games per count, on the draw, London mulligan, every other
  card a blank, the Sagas' own mana uncounted -- a floor):

  | lands | 3 mana T3 | 4 by T4 | 5 by T5 | 6 by T6 | <3 mana on T4 | 3+ spare lands in hand T6 |
  |---|---|---|---|---|---|---|
  | 35 | 95.7% | 88.7% | 78.7% | 65.0% | 2.4% | 0.8% |
  | 37 | 96.7% | 90.9% | 82.2% | 69.8% | 1.8% | 1.1% |

  The late turns are where it pays: Bahamut, Kiora, Kyoshi and Kujata cost
  6-9, and every spare {2} is a lore counter through Dathon.

Every card checked on Scryfall: Commander-legal, inside green-blue-red, no
duplicates. Game Changers (Scryfall's flag): Rhystic Study, Cyclonic Rift.
Average mana value 3.31; 37 lands, 11 of them fetchlands (corrected from
drafts 2-3, which said 10) with 15 lands to find.


## Sagas (24) -- each cast draws a card and deals 2 to every opponent with Dathon out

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

## Saga and enchantment engines (15)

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
| Jhoira, Weatherlight Captain | 4 | 1062 | Sagas are historic: a card per Saga cast |
| The Sixth Doctor | 6 | 6762 | copies your first historic spell each turn -- a Saga |
| Inexorable Tide | 5 | 986 | proliferate (every Saga) on every spell |
| Flux Channeler | 3 | 1232 | proliferate on each noncreature spell |
| Evolution Sage | 3 | 401 | proliferate on landfall |
| Ezuri, Stalker of Spheres | 4 | 3302 | a card per proliferate |
| Rydia, Summoner of Mist | 2 | 4649 | Sagas back from the graveyard |

## Ramp (10)

| card | mv | EDHREC rank | why |
|---|---|---|---|
| Sol Ring | 1 | 1 | ramp |
| Arcane Signet | 2 | 3 | ramp |
| Birds of Paradise | 1 | 35 | ramp, any colour |
| Llanowar Elves | 1 | 54 | ramp |
| Cultivate | 3 | 20 | ramp + fixing |
| Farseek | 2 | 23 | ramp + fixing (duals) |
| Nature's Lore | 2 | 26 | untapped Forest (duals) |
| Three Visits | 2 | 40 | untapped Forest (duals) |
| Rampant Growth | 2 | 29 | ramp |
| Kodama's Reach | 3 | 42 | ramp + fixing |

## Card draw (4)

| card | mv | EDHREC rank | why |
|---|---|---|---|
| Rhystic Study | 3 | 46 | draw (Game Changer) |
| Sylvan Library | 2 | 262 | card selection |
| Eternal Witness | 3 | 122 | recursion |
| Mystic Remora | 1 | 103 | cheap enchantment: draws on opponents' noncreature spells, and is an enchantment cast for Dathon and the enchantresses |

## Interaction and protection (9)

| card | mv | EDHREC rank | why |
|---|---|---|---|
| Counterspell | 2 | 16 | protect the engine |
| Arcane Denial | 2 | 52 | cheap counter |
| Swan Song | 1 | 63 | protects against removal on your enchantments |
| Beast Within | 3 | 25 | any permanent |
| Chaos Warp | 3 | 28 | any permanent |
| Cyclonic Rift | 2 | 58 | reset / finisher (Game Changer) |
| Krosan Grip | 3 | 684 | artifact/enchantment |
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
| Shivan Reef |  | 111 |  |
| Yavimaya Coast |  | 140 |  |
| Karplusan Forest |  | 211 |  |
| Cinder Glade |  | 91 |  |
| Ketria Triome |  | 361 |  |

## Basic lands (10)

| card | mv | EDHREC rank | why |
|---|---|---|---|
| 6 Forest | | | |
| 2 Island | | | |
| 2 Mountain | | | |
