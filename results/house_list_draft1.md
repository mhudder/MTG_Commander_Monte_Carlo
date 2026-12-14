# Mr. House, President and CEO -- draft list 1 (for the owner's review)

Prepared 2026-12-14 (§0z324). **A preliminary list, not measured: the simulator has no die-roll engine yet.** 100 cards: Mr. House + 99.

**The commander** ({R}{W}{B}, legendary artifact creature): *whenever you roll a 4 or higher, create a 3/3 Robot artifact token; on a 6 or higher, that and a Treasure. {4}, {T}: roll a d6, plus a d6 for each mana from Treasures spent.* Every die is a trigger, so the list wants (1) many rolls -- cards that roll, and cards that roll several dice (Clown Car, Attempted Murder, Luck Bobblehead); (2) higher rolls -- Barbarian Class and Wyll (roll one more die, drop the lowest; note a d20 roll of 4+ is 85%), Night Shift (+1 to a roll); (3) payoffs for every roll (Brazen Dwarf, Vexing Puzzlebox) and for the Robots and Treasures (doublers, Xorn, Academy Manufactor, sacrifice outlets).

**How it was picked** -- the Dathon list's method (§0z288, §0z289): EDHREC inclusion on Mr. House's page (23,822 decks) and the other die-roll commanders' (Vrondiss 3,067, Farideh 1,037, Wyll 49), against every Commander-legal Mardu card whose text rolls a die (Scryfall), because a rank under-counts new cards. `python -m diagnostics.run_house_pool` writes `results/house_edhrec_pool.md` from the frozen snapshot `results/house_edhrec_snapshot.json`. Within each role the most-played cards on Mr. House's page were taken, leaning to rolls. EDHREC has no dice theme page. **Popularity, not win rate.**

**The owner's Dathon rules, carried over**: game changers and fetchlands are fine (Smothering Tithe and Teferi's Protection are Game Changers); every appropriate fetchland is in (the nine pay-1-life fetches that find a Plains, Swamp or Mountain, and Prismatic Vista); the most expensive cards are HELD: the original duals (Plateau, Badlands, Scrubland), The One Ring, Jeska's Will, Demonic and Vampiric Tutor.

Every card checked on Scryfall: Commander-legal, inside white-black-red, its oracle text read for the reason given. Average nonland mana value 3.11.

## The land count (`python -m diagnostics.run_land_count --kit=house1`)

The Dathon goldfish (§0z288) with this list's five rocks (Sol Ring, Arcane Signet, three Talismans); 200,000 games per count. Every Treasure (the commander, Smothering Tithe, Hoarding Ogre, Big Score...) is uncounted, so each number is a FLOOR.

| lands | 3 mana T3 | 4 by T4 | 5 by T5 | 6 by T6 | <3 mana on T4 | 3+ spare lands in hand T6 |
|---|---|---|---|---|---|---|
| 34 | 93.0% | 81.1% | 65.7% | 50.2% | 4.2% | 0.7% |
| 35 | 93.8% | 82.7% | 68.2% | 53.0% | 3.7% | 0.8% |
| 36 | 94.5% | 84.3% | 70.5% | 55.7% | 3.2% | 1.0% |
| 37 | 95.2% | 85.8% | 72.7% | 58.4% | 2.8% | 1.2% |
| 38 | 95.7% | 87.1% | 74.9% | 61.1% | 2.4% | 1.5% |

**36 chosen**, one below Dathon's 37: the Treasures the goldfish cannot see. 37 (cut Pitiless Plunderer) is the alternative if the owner prefers Dathon's count.


## Dice: rollers, re-rollers and roll payoffs (32) -- every roll of 4+ is a 3/3 Robot, 6+ adds a Treasure

| card | mv | House inclusion | EDHREC rank | why |
|---|---|---|---|---|
| Barbarian Class | 1 | 94% | 4141 | one more die on every roll, ignore the lowest; level 2 +2/+0 and menace per roll, level 3 haste |
| Wyll, Blade of Frontiers | 2 | 93% | 4309 | one more die on every roll, ignore the lowest; grows on each roll |
| Vexing Puzzlebox | 3 | 86% | 3690 | a mana rock that rolls a d20 on every tap; charge counters from every roll |
| Hoarding Ogre | 4 | 85% | 3681 | rolls a d20 on every attack: one to three Treasures |
| Contraband Livestock | 2 | 84% | 5327 | instant exile that rolls a d20 |
| Delina, Wild Mage | 4 | 82% | 1771 | rolls a d20 on attack: a token copy, and on 15+ rolls again |
| Wyll's Reversal | 3 | 81% | 2986 | instant: rolls a d20 to redirect a spell or ability |
| Wand of Wonder | 4 | 80% | 2555 | {4}: rolls a d20, casts opponents' instants and sorceries free |
| Component Pouch | 3 | 79% | 4844 | taps to roll a d20; its counters make two mana |
| Myrkul's Edict | 2 | 77% | 6285 | edict that rolls a d20 |
| The Deck of Many Things | 5 | 76% | 4600 | repeatable roller; card draw and reanimation on high |
| Lightfoot Rogue | 2 | 72% | 7679 | 2-drop that rolls when it attacks |
| Chaos Dragon | 3 | 70% | 4130 | hasty flier; every player rolls a d20 each combat |
| Comet, Stellar Pup | 4 | 70% | 6542 | planeswalker: rolls a d6 each activation |
| Brazen Dwarf | 2 | 62% | 6369 | each roll pings every opponent |
| Maddening Hex | 3 | 58% | 3889 | rolls every time an opponent casts noncreature |
| Chaos Channeler | 4 | 58% | 6774 | rolls on every attack; card advantage on high |
| Iron Mastiff | 4 | 57% | 7141 | attacks roll a d20 for each opponent |
| Attempted Murder | 2 | 57% | 7644 | rolls X d6 as removal: each roll a House trigger |
| Danse Macabre | 5 | 57% | 7671 | mass reanimation with a roll |
| Celebr-8000 | 5 | 55% | 7441 | rolls two d6 at each combat on your turn |
| Clown Car | 0 | 55% | 4052 | rolls X d6: each odd a 1/1 Clown Robot, each roll a House trigger |
| Treasure Chest | 3 | 54% | 5002 | rolls on sacrifice; Treasures or a big hit |
| Ancient Copper Dragon | 6 | 52% | 626 | rolls d20 on combat damage: that many Treasures |
| Revivify | 3 | 52% | 8571 | reanimation that rolls |
| Luck Bobblehead | 3 | 50% | 4527 | a fixing rock; {1} rolls a d6 per Bobblehead |
| Six-Sided Die | 3 | 46% | 9189 | instant removal that rolls |
| Night Shift of the Living Dead | 4 | 45% | 8978 | 1 life: a 3 becomes a 4, a 5 a 6, once a turn; Zombie on a 6 |
| Reckless Endeavor | 7 | 42% | 3486 | rolls two d12: a sweeper and that many Treasures |
| Sword of Hours | 2 | 40% | 5226 | rolls on combat damage; equipment |
| Ancient Gold Dragon | 7 | 41% | 2200 | rolls d20 on combat damage: that many 1/1 Faerie Dragons |
| Berserker's Frenzy | 3 | 47% | 7388 | instant: rolls two d20 for combat tricks |

## Robots, Treasures and artifact payoffs (14)

| card | mv | House inclusion | EDHREC rank | why |
|---|---|---|---|---|
| Academy Manufactor | 3 | 70% | 265 | each House Treasure also makes a Clue and a Food |
| Xorn | 3 | 69% | 871 | an extra Treasure whenever Treasures are made |
| Jan Jansen, Chaos Crafter | 3 | 69% | 4263 | a Robot into two Treasures; a Treasure into two Constructs |
| Mirkwood Bats | 4 | 68% | 233 | each Treasure or Robot made or sacrificed drains |
| Losheel, Clockwork Scholar | 3 | 60% | 1609 | draws on artifact creatures entering; shields Robots in combat |
| Reckless Fireweaver | 2 | 57% | 654 | artifact entering pings each opponent |
| Securitron Squadron | 2 | 49% | 4671 | squad copies; each creature token entering grows it |
| Goldspan Dragon | 5 | 49% | 361 | Treasures on attack; Treasures make two mana |
| Professional Face-Breaker | 3 | 42% | 200 | Treasures on combat damage; turns Treasures into cards |
| Mondrak, Glory Dominus | 4 | 36% | 440 | doubles Robots and Treasures |
| Anointed Procession | 4 | 31% | 365 | doubles Robots and Treasures |
| Smothering Tithe | 4 | 35% | 69 | Treasures off every opposing draw (Game Changer) |
| Idol of Oblivion | 2 | 42% | 191 | draws once a token was made this turn |
| Pitiless Plunderer | 4 | 26% | 226 | Treasure each time a creature of yours dies |

## Ramp (5)

| card | mv | House inclusion | EDHREC rank | why |
|---|---|---|---|---|
| Sol Ring | 1 | 88% | 1 | fast mana for the {4} activation |
| Arcane Signet | 2 | 81% | 3 | rock |
| Talisman of Conviction | 2 | 29% | 151 | rock, white-red |
| Talisman of Indulgence | 2 | 26% | 127 | rock, black-red |
| Talisman of Hierarchy | 2 | 22% | 135 | rock, white-black |

## Card draw (3)

| card | mv | House inclusion | EDHREC rank | why |
|---|---|---|---|---|
| Deadly Dispute | 2 | 54% | 131 | sacrifice a Robot or Treasure: two cards and a Treasure |
| Black Market Connections | 3 | 19% | 126 | cards, Treasures or shapeshifters each turn |
| Big Score | 4 | 27% | 138 | discard to draw two, two Treasures |

## Interaction and protection (9)

| card | mv | House inclusion | EDHREC rank | why |
|---|---|---|---|---|
| Swords to Plowshares | 1 | 57% | 11 | removal |
| Path to Exile | 1 | 39% | 14 | removal |
| Dispatch | 1 | 34% | 421 | exile removal with metalcraft (Robots are artifacts) |
| Chaos Warp | 3 | 21% | 28 | removal of any permanent |
| Anguished Unmaking | 3 | 21% | 149 | removal of any nonland permanent |
| Generous Gift | 3 | 10% | 66 | removal of any permanent |
| Ruinous Ultimatum | 7 | 48% | 660 | one-sided wipe of opponents' nonland permanents |
| Teferi's Protection | 3 | 13% | 111 | protection against a wipe (Game Changer) |
| Lightning Greaves | 2 | 35% | 13 | haste and shroud for the commander |

## Lands (26 nonbasic)

| card | mv | House inclusion | EDHREC rank | why |
|---|---|---|---|---|
| Command Tower | 0 | 93% | 2 |  |
| Exotic Orchard | 0 | 52% | 9 |  |
| Nomad Outpost | 0 | 67% | 383 |  |
| Savai Triome | 0 | 39% | 498 |  |
| Clifftop Retreat | 0 | 65% | 76 |  |
| Dragonskull Summit | 0 | 62% | 82 |  |
| Isolated Chapel | 0 | 60% | 86 |  |
| Smoldering Marsh | 0 | 45% | 95 |  |
| Godless Shrine | 0 | 42% | 58 |  |
| Sacred Foundry | 0 | 41% | 72 |  |
| Blood Crypt | 0 | 41% | 65 |  |
| Luxury Suite | 0 | 35% | 160 |  |
| Spectator Seating | 0 | 35% | 168 |  |
| Vault of Champions | 0 | 33% | 169 |  |
| Underdark Rift | 0 | 34% | 7065 | a land that rolls |
| Treasure Vault | 0 | 33% | 461 | an artifact land; Treasures late |
| Bloodstained Mire | 0 | 25% | 42 |  |
| Arid Mesa | 0 | 25% | 55 |  |
| Marsh Flats | 0 | 23% | 51 |  |
| Windswept Heath | 0 | -- | 44 |  |
| Flooded Strand | 0 | -- | 38 |  |
| Polluted Delta | 0 | -- | 36 |  |
| Wooded Foothills | 0 | -- | 47 |  |
| Scalding Tarn | 0 | -- | 50 |  |
| Verdant Catacombs | 0 | -- | 49 |  |
| Prismatic Vista | 0 | -- | 190 |  |

## Basic lands (10)

| card | mv | House inclusion | EDHREC rank | why |
|---|---|---|---|---|
| 4 Plains | 0 | -- | -- | |
| 3 Swamp | 0 | -- | -- | |
| 3 Mountain | 0 | -- | -- | |

## Not done

- **Nothing here is simulated.** No engine rolls dice; Mr. House needs one (the way Dathon needed the Saga engine), with CRN-addressed rolls (`crn_randrange`, §0z17) and every replacement on a roll (Barbarian Class, Wyll, Night Shift) as a shared rule. Queue item 58.
- 42 of the 63 nonland cards are named nowhere in `edhmc/` (every die card among them); the other 21 (rocks, removal, Treasure and token doublers) are known to some engine.
