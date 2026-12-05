"""Clipboard texts for every kind of item the price check must handle (3.29+ format: tiers and roll ranges are always
copied). Used by tests/test_item_types.py. Names / stat texts are real game data; the rolls are made up."""

CURRENCY = """Item Class: Stackable Currency
Rarity: Currency
Divine Orb
--------
Stack Size: 7/20
--------
Randomises the numeric values of the random modifiers on an item
--------
Right click this item then left click a magic, rare or unique item to apply it.
Shift click to unstack.
"""

ESSENCE = """Item Class: Stackable Currency
Rarity: Currency
Deafening Essence of Greed
--------
Stack Size: 3/9
--------
Upgrades a normal item to rare with one guaranteed property
Properties restricted to level 84 and below
--------
Weapon: +(173-187) to maximum Life
Armour: +(110-124) to maximum Life
--------
Right click this item then left click a normal item to apply it.
"""

CATALYST = """Item Class: Stackable Currency
Rarity: Currency
Prismatic Catalyst
--------
Stack Size: 10/10
--------
Adds quality that enhances Resistance modifiers on a ring, amulet or belt
--------
Right click this item then left click a ring, amulet or belt to apply it.
"""

DIV_CARD = """Item Class: Divination Cards
Rarity: Divination Card
The Doctor
--------
Stack Size: 3/8
--------
Headhunter
Leather Belt
--------
A fine cut of mutton
"""

FRAGMENT = """Item Class: Map Fragments
Rarity: Normal
Sacrifice at Dawn
--------
Can be used in a personal Map Device to add modifiers to a Map.
"""

THREAD = """Item Class: Map Fragments
Rarity: Normal
Breach Thread
--------
Stack Size: 3/20
"""

MAP_RARE = """Item Class: Maps
Rarity: Rare
Grim Hollow
Map (Tier 16)
--------
Map Tier: 16
Item Quantity: +82% (augmented)
Item Rarity: +46% (augmented)
Monster Pack Size: +28% (augmented)
--------
Item Level: 83
--------
{ Prefix Modifier "Hexproof" }
Monsters are Hexproof
{ Suffix Modifier "of Smothering" }
Players have 40% less Recovery Rate of Life and Energy Shield
--------
Travel to this Map by using it in a personal Map Device. Maps can only be used once.
"""

MAP_OLD = MAP_RARE.replace("Map (Tier 16)", "Strand Map")          # the name scheme before the maps were renamed

GEM = """Item Class: Skill Gems
Rarity: Gem
Vaal Grace
--------
Vaal, Aura, Spell, AoE, Duration
Level: 21 (Max)
Reservation: 50% Mana
Cooldown Time: 1.20 sec
Cast Time: 0.60 sec
Quality: +20% (augmented)
--------
Requirements:
Level: 72
Dex: 156
--------
Casts an aura that grants evasion to you and your allies.
--------
Experience: 1/1
--------
Corrupted
"""

GEM_TRANSFIGURED = """Item Class: Skill Gems
Rarity: Gem
Kinetic Blast of Clustering
--------
Attack, AoE, Projectile
Level: 20 (Max)
Quality: +20% (augmented)
--------
Requirements:
Level: 70
Int: 155
--------
Fires a projectile from a Wand that will explode in a series of small explosions.
"""

GEM_SUPPORT = """Item Class: Support Gems
Rarity: Gem
Awakened Added Fire Damage Support
--------
Support, Fire
Level: 5 (Max)
Quality: +20% (augmented)
--------
Requirements:
Level: 72
Str: 115
--------
Supports any skill that hits enemies.
"""

JEWEL_RARE = """Item Class: Jewels
Rarity: Rare
Corruption Spark
Cobalt Jewel
--------
Item Level: 84
--------
{ Prefix Modifier "Fecund" (Tier: 1) — Life }
7(7-8)% increased maximum Life
{ Suffix Modifier "of Resilience" (Tier: 1) — Elemental, Resistance }
+15(14-16)% to all Elemental Resistances
{ Prefix Modifier "Inspiring" (Tier: 2) — Damage, Critical }
+12(10-13)% to Global Critical Strike Multiplier
{ Suffix Modifier "of Zeal" (Tier: 1) — Attack, Speed }
4(3-4)% increased Attack Speed
--------
Place into an allocated Jewel Socket on the Passive Skill Tree. Right click to remove from the Socket.
"""

ABYSS_JEWEL = """Item Class: Abyss Jewels
Rarity: Rare
Ghoul Eye
Searching Eye Jewel
--------
Abyss
--------
Item Level: 84
--------
{ Prefix Modifier "Hale" (Tier: 1) — Life }
+40(36-40) to maximum Life
{ Suffix Modifier "of the Wind" (Tier: 2) — Attack, Speed }
Adds 9(8-10) to 17(15-18) Physical Damage to Attacks
--------
Place into an Abyssal Socket on an Item or into an allocated Jewel Socket on the Passive Skill Tree. Right click to remove from the Socket.
"""

CLUSTER = """Item Class: Jewels
Rarity: Rare
Kraken Spark
Large Cluster Jewel
--------
Requirements:
Level: 54
--------
Item Level: 84
--------
Adds 8 Passive Skills (enchant)
2 Added Passive Skills are Jewel Sockets (enchant)
Added Small Passive Skills grant: 12% increased Fire Damage (enchant)
--------
{ Prefix Modifier "Prismatic" }
1 Added Passive Skill is Prismatic Heart
{ Prefix Modifier "Smoking" }
1 Added Passive Skill is Burning Bright
{ Suffix Modifier "of Fame" (Tier: 1) — Damage }
Added Small Passive Skills also grant: +5(4-5)% to Fire Resistance
--------
Place into an allocated Large Jewel Socket on the Passive Skill Tree. Added passives do not interact with jewel radiuses. Right click to remove from the Socket.
"""

TIMELESS = """Item Class: Jewels
Rarity: Unique
Lethal Pride
Timeless Jewel
--------
Limited to: 1 Historic
Radius: Large
--------
Item Level: 84
--------
Commanded leadership over 18000 warriors under Kaom
Passives in radius are Conquered by the Karui
Historic
--------
They believed themselves the strongest of all, and they believed themselves undefeated.
--------
Place into an allocated Jewel Socket on the Passive Skill Tree. Right click to remove from the Socket.
"""

WATCHERS_EYE = """Item Class: Jewels
Rarity: Unique
Watcher's Eye
Prismatic Jewel
--------
Limited to: 1
Radius: Medium
--------
Item Level: 86
--------
{ Unique Modifier — Life }
5(4-6)% increased maximum Energy Shield
{ Unique Modifier — Life }
5(4-6)% increased maximum Life
{ Unique Modifier — Mana }
5(4-6)% increased maximum Mana
{ Unique Modifier — Aura }
60(40-60)% increased Critical Strike Chance while affected by Wrath
--------
One by one, they stood their ground against a creature they had no hope of understanding.
"""

FLASK_MAGIC = """Item Class: Utility Flasks
Rarity: Magic
Experimenter's Quicksilver Flask of the Cheetah
--------
Lasts 4.80 (augmented) Seconds
Consumes 30 of 60 Charges on use
Currently has 60 Charges
40% increased Movement Speed
--------
Requirements:
Level: 61
--------
Item Level: 84
--------
{ Prefix Modifier "Experimenter's" (Tier: 1) }
40(36-40)% increased Duration
{ Suffix Modifier "of the Cheetah" (Tier: 1) — Speed }
14(12-14)% increased Movement Speed during Effect
--------
Right click to drink. Can only hold charges while in belt. Refills as you kill monsters.
"""

AMULET_ANOINTED = """Item Class: Amulets
Rarity: Rare
Golem Talisman
Onyx Amulet
--------
Item Level: 85
--------
{ Enchant }
Allocates Whispers of Doom (enchant)
--------
{ Implicit Modifier — Attribute }
+12(10-16) to all Attributes (implicit)
--------
{ Prefix Modifier "Fecund" (Tier: 1) — Life }
+86(80-89) to maximum Life
{ Suffix Modifier "of the Rainbow" (Tier: 3) — Elemental, Resistance }
+10(9-11)% to all Elemental Resistances
{ Prefix Modifier "Flaring" (Tier: 1) — Damage }
+29(26-30)% to Global Critical Strike Multiplier
--------
Requirements:
Level: 68
"""

BELT_ELDRITCH = """Item Class: Belts
Rarity: Rare
Kraken Clasp
Stygian Vise
--------
Item Level: 86
--------
{ Searing Exarch Implicit Modifier (Greater) — Damage }
12(10-12)% increased Attack Damage (implicit)
{ Eater of Worlds Implicit Modifier (Grand) — Life }
8(7-8)% increased maximum Life (implicit)
{ Implicit Modifier }
Has 1 Abyssal Socket (implicit)
--------
{ Prefix Modifier "Rotund" (Tier: 1) — Life }
+105(100-109) to maximum Life
{ Suffix Modifier "of the Ice" (Tier: 2) — Elemental, Cold, Resistance }
+42(42-45)% to Cold Resistance
{ Suffix Modifier "of Stamina" (Tier: 4) }
+25(21-25) to Strength
--------
Searing Exarch Item
Eater of Worlds Item
"""

BOW_6L = """Item Class: Bows
Rarity: Rare
Grim Song
Spine Bow
--------
Bow
Physical Damage: 168-500 (augmented)
Critical Strike Chance: 6.50%
Attacks per Second: 1.60 (augmented)
--------
Requirements:
Level: 64
Dex: 212
--------
Sockets: G-G-G-G-G-B
--------
Item Level: 86
--------
{ Implicit Modifier }
+1 to Level of Socketed Bow Gems (implicit)
--------
{ Prefix Modifier "Merciless" (Tier: 1) — Damage, Physical, Attack }
177(170-179)% increased Physical Damage
{ Prefix Modifier "Dictator's" (Tier: 2) — Damage, Physical, Attack }
70(65-74)% increased Physical Damage
+175(165-174) to Accuracy Rating
{ Suffix Modifier "of Celebration" (Tier: 1) — Attack, Speed }
16(16-17)% increased Attack Speed
--------
"""

SHIELD_INFLUENCED = """Item Class: Shields
Rarity: Rare
Sol Ward
Titanium Spirit Shield
--------
Chance to Block: 25%
Energy Shield: 210 (augmented)
--------
Item Level: 86
--------
{ Implicit Modifier }
+11(10-15)% to all Elemental Resistances (implicit)
--------
{ Prefix Modifier "Unfaltering" (Tier: 1) — Defences, Energy Shield }
+59(56-62) to maximum Energy Shield
{ Suffix Modifier "of the Crusade" (Crusader) (Tier: 1) — Spell, Critical }
+15(13-15)% to Critical Strike Multiplier for Spell Damage
{ Prefix Modifier "Scholar's" (Tier: 2) — Damage, Caster }
+64(60-69)% increased Spell Damage
--------
Crusader Item
"""

HELMET_FRACTURED = """Item Class: Helmets
Rarity: Rare
Grim Visage
Hubris Circlet
--------
Energy Shield: 220 (augmented)
--------
Item Level: 86
--------
{ Fractured Prefix Modifier "Prime" (Tier: 1) — Life }
+90(90-99) to maximum Life (fractured)
{ Suffix Modifier "of the Tempest" (Tier: 3) — Elemental, Lightning, Resistance }
+36(36-41)% to Lightning Resistance
--------
Fractured Item
"""

BODY_6L_UNIQUE = """Item Class: Body Armours
Rarity: Unique
Kaom's Heart
Glorious Plate
--------
Armour: 1006
--------
Requirements:
Level: 68
Str: 191
--------
Sockets: R-R-R-R-R-R
--------
Item Level: 84
--------
{ Unique Modifier — Life }
+500 to maximum Life
{ Unique Modifier — Damage, Elemental, Fire }
37(20-40)% increased Fire Damage
--------
The warrior who fears will fall.
"""

UNIQUE_FOULBORN = """Item Class: Belts
Rarity: Unique
Foulborn Headhunter
Leather Belt
--------
Item Level: 84
--------
{ Implicit Modifier — Life }
+35(25-40) to maximum Life (implicit)
--------
{ Unique Modifier — Attribute }
+50(40-55) to Strength
{ Unique Modifier — Attribute }
+50(40-55) to Dexterity
{ Foulborn Unique Modifier — Life }
+60(50-60) to maximum Life
--------
"A man's soul rules from a cavern of bone, learns and judges through flesh-born windows."
"""

HEIST_CONTRACT = """Item Class: Contracts
Rarity: Magic
Contract: Mansion of the Unrelenting
--------
Client: Isla
Heist Target: Ancient Tome (Moderate Value)
Area Level: 83
Requires Lockpicking (Level 5)
--------
Item Level: 83
--------
{ Prefix Modifier "Unrelenting" }
Patrol Packs have 20% more Monsters
--------
Give this Contract to Adiyah in the Rogue Harbour to start the Heist.
"""

LOGBOOK = """Item Class: Expedition Logbooks
Rarity: Magic
Expedition Logbook of Fortune
--------
Area Level: 83
--------
Item Level: 83
--------
{ Suffix Modifier "of Fortune" }
Area contains 1 additional Remnant
--------
Druids of the Broken Circle
Area contains an Expedition Encounter
--------
Take this item to Dannig in your Hideout to open portals to an expedition.
"""

TINCTURE = """Item Class: Tinctures
Rarity: Magic
Bleeding Rosethorn Tincture of the Rabid
--------
Inflicts Mana Burn every 0.70 Seconds
20 seconds Cooldown when Deactivated
50% increased Melee Weapon Damage
--------
Item Level: 84
--------
{ Suffix Modifier "of the Rabid" }
25(20-25)% increased Attack Speed with Melee Weapons
--------
Right click to activate. Only one Tincture in your belt can be active at a time.
"""

MAGIC_RING = """Item Class: Rings
Rarity: Magic
Hale Coral Ring of the Whelpling
--------
Item Level: 50
--------
{ Implicit Modifier — Life }
+25(20-30) to maximum Life (implicit)
--------
{ Prefix Modifier "Hale" (Tier: 6) — Life }
+38(35-49) to maximum Life
{ Suffix Modifier "of the Whelpling" (Tier: 8) — Elemental, Fire, Resistance }
+15(12-17)% to Fire Resistance
"""

NORMAL_BASE = """Item Class: Body Armours
Rarity: Normal
Astral Plate
--------
Armour: 711
--------
Requirements:
Level: 62
Str: 180
--------
Sockets: R-R-R-R-R-R
--------
Item Level: 86
--------
{ Implicit Modifier — Elemental, Resistance }
+12(8-12)% to all Elemental Resistances (implicit)
"""

ALL = {name: text for name, text in list(globals().items()) if name.isupper() and isinstance(text, str)}
