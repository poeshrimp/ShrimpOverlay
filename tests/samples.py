"""Real-format item texts (what Ctrl+C / Ctrl+Alt+C copies in Path of Exile 1)."""

RARE_GLOVES = """Item Class: Gloves
Rarity: Rare
Havoc Nails
Apothecary's Gloves
--------
Quality: +20% (augmented)
Armour: 214 (augmented)
Energy Shield: 83 (augmented)
--------
Requirements:
Level: 70
Str: 98 (gem)
Int: 155 (gem)
--------
Sockets: R-G-B-B 
--------
Item Level: 86
--------
+6% to Chaos Damage over Time Multiplier (implicit)
5% chance to Poison on Hit (implicit)
--------
+41 to Dexterity
+15 to maximum Energy Shield
+28 to maximum Life
+37% to Lightning Resistance
+28% to Chaos Resistance
44% increased Armour and Energy Shield
--------
Corrupted
"""

# the same gloves as the game copies them since 3.29 (tiers and roll ranges always included)
RARE_GLOVES_ADV = """Item Class: Gloves
Rarity: Rare
Havoc Nails
Apothecary's Gloves
--------
Quality: +20% (augmented)
Armour: 214 (augmented)
Energy Shield: 83 (augmented)
--------
Requirements:
Level: 70
Str: 98 (gem)
Int: 155 (gem)
--------
Sockets: R-G-B-B 
--------
Item Level: 86
--------
{ Implicit Modifier }
+6(5-7)% to Chaos Damage over Time Multiplier (implicit)
{ Implicit Modifier }
5(4-6)% chance to Poison on Hit (implicit)
--------
{ Suffix Modifier "of the Panther" (Tier: 2) — Attribute }
+41(38-42) to Dexterity
{ Prefix Modifier "Glowing" (Tier: 6) — Defences, Energy Shield }
+15(12-15) to maximum Energy Shield
{ Prefix Modifier "Stalwart" (Tier: 5) — Life }
+28(25-39) to maximum Life
{ Suffix Modifier "of the Thunderhead" (Tier: 3) — Elemental, Lightning, Resistance }
+37(36-41)% to Lightning Resistance
{ Suffix Modifier "of Expulsion" (Tier: 1) — Chaos, Resistance }
+28(26-30)% to Chaos Resistance
{ Prefix Modifier "Thickened" (Tier: 3) — Defences, Armour, Energy Shield }
44(39-50)% increased Armour and Energy Shield
--------
Corrupted
"""

UNIQUE = """Item Class: Body Armours
Rarity: Unique
Kaom's Heart
Glorious Plate
--------
Armour: 1000
--------
Sockets: R-R-R-R-R-R 
--------
Item Level: 84
--------
+(50-70) to maximum Life
--------
Flavour text here.
"""

GEM = """Item Class: Skill Gems
Rarity: Gem
Anomalous Cleave
--------
Attack, AoE, Melee, Physical
Level: 20
Quality: +20% (augmented)
--------
Requirements:
Level: 70
Str: 100
--------
Deals damage in an area.
--------
Corrupted
"""

CURRENCY = """Item Class: Stackable Currency
Rarity: Currency
Divine Orb
--------
Stack Size: 12/10
--------
Randomises the numeric values of the random modifiers on an item
Right click this item then left click a magic, rare or unique item to apply it.
"""

CARD = """Item Class: Divination Cards
Rarity: Divination Card
The Doctor
--------
Stack Size: 1/8
--------
Headhunter
--------
Place this card into a stack
"""

MAP = """Item Class: Maps
Rarity: Rare
Doom Crypt
Tower Map
--------
Map Tier: 16
Item Quantity: +80% (augmented)
--------
Item Level: 83
--------
Monsters deal 30% extra Damage as Cold
"""

MAGIC = """Item Class: Belts
Rarity: Magic
Rustic Sash of the Whelpling
--------
Item Level: 14
--------
14% increased Global Physical Damage (implicit)
--------
+8% to Fire Resistance
"""

ADVANCED = """Item Class: Rings
Rarity: Rare
Doom Loop
Coral Ring
--------
Item Level: 84
--------
{ Implicit Modifier \u2014 Life }
+30(20-30) to maximum Life (implicit)
--------
{ Prefix Modifier "Hale" (Tier: 4) \u2014 Life }
+77(70-79) to maximum Life
{ Master Crafted Suffix Modifier "of the Sage" (Rank: 2) \u2014 Resistance }
+12(10-14)% to Fire Resistance (crafted)
"""

WAND = """Item Class: Wands
Rarity: Rare
Foe Edge
Calling Wand
--------
Wand
Physical Damage: 13-25 (augmented)
Elemental Damage: 11-15 (augmented), 3-25 (augmented)
Critical Strike Chance: 7.00%
Attacks per Second: 1.40
--------
Requirements:
Level: 21 (unmet)
Int: 81 (unmet)
--------
Sockets: B-B 
--------
Item Level: 30
--------
Minions deal 2 to 3 additional Physical Damage (crucible)
"""
