# The pod's cards against their text (2026-12-27)

The 720 cards most played in the pod's decks, each generated row read against
its oracle text and the code that plays it, by four readers who could change
nothing. The number after a name is the share of the pod's decks that hold it,
in percent. CONFIRMED since against the rows or the code: Toxic Deluge, the
zero-toughness bodies, the on-top tutors, the free life, and about thirty
rows looked up (all as reported). The rest is as reported.
FIXED 2026-12-29 (§0z396, queue item 74): the causes by grammar, about eighty cards one by one
(`tools/pod_deck_fixes.py`). What is still left out is named there and under the section.

## part3 (180 read)
- Self life loss free (no "you lose N life" effect in pod census): Reanimate 17.8%, Infernal Grasp 3.4, Lotho 3.4, Read the Bones 1.7, Midnight Reaper 1.9, Pact of the Serpent 1.6
- Additional cost free (discard/sacrifice): Big Score 6.6, Village Rites 5.0; Springbloom Druid's land sac 2.0
- Conditions dropped: Garruk's Uprising 12.2 (power 4), Idol of Oblivion 4.3, Ocelot Pride 2.2, Tataru Taru 1.9 (turn,treasure,2 every upkeep), Zurgo Stormrender 1.7 (both modes), Mayhem Devil 3.0 (free ping every upkeep), All Will Be One 1.7 (drain each upkeep), Monument to Endurance 2.8 (all three modes at once)
- Limits dropped: Sun Titan 3.7 (mv 3), Elspeth Sun's Champion 2.5 (power 4+), Austere Command 3.0 (two modes, all three types swept)
- Wrong cost: Tezzeret Master of the Bridge 2.0 costs 1 (affinity static read as its own); Colossus Hammer 1.7 equip 3 not 8
- Understated: Professional Face-Breaker 6.2 / Ohran Frostfang 2.2 (only own hit), Growth Spiral 6.0 (land), Ripples of Undeath 4.1, Sink into Stupor 3.8, Reaver Cleaver 3.1, Maelstrom Wanderer 2.4 (cascade), Shalai 2.3, Teferi Time Raveler 2.4, Skyshroud Claim 2.1 (one land), Sheoldred WO 2.0 (edict), Teferi's Ageless Insight, Coat of Arms, Growing Rites, Necropotence, Trumpeting Carnosaur, Summon: Knights of Round
- Wayward Swordtooth 2.0 attacks freely; Goldvein Hydra 2.0 0/0 dies
## part1 (180 read)
- Toxic Deluge 17.0%: NEVER cast (toughness -1 for X matches nothing in hits_body/wrath_wanted); also no life charged
- Upkeep price free: Mystic Remora 12.2 (cumulative upkeep)
- Self life loss free: Black Market Connections 9.8 (all 3 modes), Sylvan Library 6.3, Sign in Blood 4.4, Bitterbloom Bearer 2.3
- Conditions dropped: Morbid Opportunist 4.2 (once each turn lost, counted twice), Loyal Apprentice 2.7, Twilight Prophet 2.2, Evolution Witness 2.5
- Always a creature: Purphoros 3.5, Xenagos 1.7
- Wipes too wide: Kindred Dominance 3.8, Raise the Palisade 2.6, Hour of Reckoning 1.8 (tokens; convoke)
- Torment of Hailfire 2.2: 2 mana, drain 3, X lost
- Anthem too wide: Bastion Protector 1.9, Mikaeus 1.7
- 0/0 dies: Mossborn Hydra 1.7; Urza's construct 2.4 none
- Descent into Avernus 1.6 one-sided; Scapeshift 1.9 free land
- Nothing: Reflections of Littjara 3.3, Darksteel Mutation 2.4, Goblin Anarchomancer 2.3
(Toxic Deluge: CONFIRMED by me: row toughness -1, hits_body asks left <= -1, sweep's 5 is reached too late.)
## part0 (180 read)
- Self life loss free: Phyrexian Arena 9.2, Night's Whisper 3.9, Withering Torment 3.0
- Additional cost free: Deadly Dispute 7.7, Harrow 4.3, Demand Answers 1.9; Gamble 5.0 (random discard); Disciple of Freyalise 1.7
- Edicts spare the caster: Accursed Marauder 3.2, Fleshbag 2.3; Liliana Dreadhorde -4 one not two 2.4
- Windfall 8.0: caster draws 3 AND wheels
- 0-toughness bodies never cast: Spark Double 2.6, Hydroid Krasis 2.2, Kalonian Hydra 1.9, 71 rows in all (Phyrexian Metamorph 5.0, Walking Ballista 2.7: check other paths)
- Top 4.4: +1 card every turn; Mystical Tutor 6.1 to hand not top
- "turn" fallback with no condition: Braids 4.0, Bloodchief Ascension 2.8, Gitrog 2.8, Vilis 2.6, Exemplar of Light 2.3, Ophiomancer 2.1, Insidious Roots 1.8, Mirari's Wake 2.0 (double)
- Deathrite 3.3 (taps thrice, no graveyard); Dawn's Truce 1.6
- Anthem filters: Flowering of the White Tree 2.5, Rising of the Day 2.2, Forsaken Monument 1.7, Vanquisher's Banner 4.1
- Topiary Stomper 2.0; Curse of the Swine 2.0 (nothing, Boar to caster); Dark Deal 2.0; Howling Mine 2.9 one-sided; Archon of Cruelty 1.9 part
- Nothing: Etali 3.7, Unnatural Growth 3.4, Ozolith 4.8, Chatterfang 2.6, Delney 2.3, Jodah 1.9, Dreadhorde Invasion 1.8, Simulacrum Synthesizer 1.7; Orcish Bowmasters 5.2 no Army
## part2 (180 read)
- Self life loss free: Vampiric Tutor 18.2, Anguished Unmaking 12.5, Feed the Swarm 12.2, Bitterblossom 3.4, Circle of Power 1.8
- "On top" goes to hand: Vampiric 18.2, Enlightened 13.4 (and Mystical 6.1)
- Protect spell plays its other mode too: Boros Charm 10.1
- Arcane Denial 15.6 cast by the pod: caster draws nothing
- Additional cost free: Crop Rotation 6.6, Entish Restoration 1.9, Thrill of Possibility 4.4, Unexpected Windfall 4.1, Diabolic Intent 4.7
- Rapid Hybridization 5.0: caster gets a Frog too; Entomb 4.5, Buried Alive 4.0 to hand; Life from the Loam 2.8 a creature
- Beastmaster Ascension 3.9 +5/+5 at once; Kutzil 5.4 unconditional; Culling Ritual 2.3 no mv 2 limit
- "turn" fallback: Marionette Apprentice 3.7, Nadier's Nightblade 1.6, Terrasymbiosis 3.0, Padeem 2.6, Thopter Spy Network 2.5, Inga and Esika 1.9, Tribute to the World Tree 1.7, Charismatic Conqueror 2.7, Ghostly Pilferer 1.7, Narset 1.9, Uthros Research Craft 1.8
- Wipes too wide: Dusk 1.8 (and costs 9), Promise of Loyalty 1.6
- Green Sun's Zenith 2.3 finds nothing; Loran 3.2 no removal; Walking Ballista 2.9; Dreamtide Whale 2.2 vanishing; Scourge of Valkas 2.4; Pest Infestation 2.0; Spelunking 2.6; Silent Hallcreeper 2.0; Rites of Flourishing 1.8
- Nothing or half: Sheoldred Apocalypse 4.2 (their draws), Academy Manufactor 5.6, Voice of Victory 3.0, Balefire Dragon 2.9, Razorkin Needlehead 2.5, Ghalta ST 2.4, Ureni 2.3, Apex Devastator 2.1, Dracogenesis 2.0, Revel in Riches 2.1, Meren 1.7, Gishath 1.6, Kodama of the East Tree 1.6; Kodama's Reach 17.6 second land never to hand
