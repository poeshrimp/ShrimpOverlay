"""Atlas strategies: per league mechanic, two ways people farm it in 3.30, what it pairs with, the atlas nodes that matter,
and which maps suit it - plus scoring the atlas maps for a strategy.

The notes are our own short summaries of 3.30 community guides (SOURCES; each mechanic lists which ones it rests on).
Node names are checked against the bundled atlas tree by the tests; a strategy's tree view also lights every notable
whose text mentions the mechanic (`pattern`). Map ratings (layout / density / boss, 0-10) and tags come from Maps of
Exile's community data (divcards.py): they describe the map itself - density is its own monsters, before map mods and
league mechanics add theirs (Strand rates 0 there and is still a top pick once rolled).
"""
from __future__ import annotations

SOURCES = {
    "maxroll": ("Maxroll - 3.30 league start", "https://maxroll.gg/poe/currency/league-start-alch-and-go"),
    "aoeah": ("AOEAH - 3.30 atlas tree, threads and farming", "https://www.aoeah.com/news/4918--poe-330-best-atlas-tree-thread--map-farming-strats-covens-of-umbra"),
    "planner": ("PoE Atlas Planner - 3.30 trees", "https://poeatlasplanner.com/guides/best-atlas-tree"),
    "dagon": ("3.30 atlas tree summary (note.com)", "https://note.com/mrdagonn/n/n971b20846086?hl=en"),
    "iggm": ("IGGM - 3.30 atlas tree changes", "https://www.iggm.com/news/poe-3-30-new-atlas-tree-change-mapping-strategies"),
}

GENERAL = ("3.30 atlas: 150 points; Threads replace Scarabs (three thread slots per map); ten Shaped Regions, each tied "
           "to a thread type, hand out free threads in their region when you finish its encounter; Atlas Drops replaced "
           "Item Quantity on map mods and scales maps, threads and league resources. Unwavering Vision allows two more "
           "threads but only one thread type.")

# map preference keys: weights for the 0-10 ratings, bonuses for map tags, maps the guides name
TAGS = {"boss_rushable": "boss rushable", "league_mechanics": "room for mechanics", "few_obstacles": "few obstacles",
        "linear": "linear", "outdoors": "open / outdoors", "delirium_mirror": "delirium mirror spot",
        "boss_phases": "boss has phases", "boss_separated": "boss in its own arena", "boss_not_spawned": "boss spawns late"}

MECHANICS = [
    {"id": "breach", "name": "Breach", "pattern": r"\bBreach", "sources": ["planner", "dagon"],
     "nodes": ["Divide and Conquer"],
     "strategies": [
         {"id": "breach_clear", "name": "Breach clear", "summary":
          "Breach thread on a quick, open map: every breach floods the path with packs and splinters.",
          "how": ["Thread Breach and roll pack size / magic and rare monster mods.",
                  "Pick linear, open maps so the hands open along your route.",
                  "Clear each breach fully before moving on; ignore side areas."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.4}, "tags": {"league_mechanics": 1.5, "few_obstacles": 1.0,
                                                                                "linear": 1.0}, "prefer": ["Strand"]}},
         {"id": "breach_hives", "name": "Hives and Fortresses", "summary":
          "Red maps with the Breach wheel that pushes Breach Hives toward Fortresses, for the Fortress rewards.",
          "how": ["Take the hive / fortress notables on the Breach wheel.",
                  "Run red maps; open each hive and push toward the fortress.",
                  "Keep a Mercenary spawn node if you also sell warrants (Live tab > Warrants)."],
          "maps": {"w": {"layout": 0.8, "density": 0.2, "boss": 0.6}, "tags": {"league_mechanics": 1.5, "outdoors": 0.8}}}],
     "synergies": [{"with": "abyss", "why": "Both bring their own monsters along the path - one fast clear of a dense map pays for both (a common XP setup)."},
                   {"with": "delirium", "why": "Breach monsters inside the fog fill the Delirium reward bars quickly (Simulacrum Splinters)."}]},

    {"id": "legion", "name": "Legion", "pattern": r"\bLegion", "sources": ["planner", "dagon"],
     "nodes": ["Blood Feud"],
     "strategies": [
         {"id": "legion_shrines", "name": "Legion with Shrines", "summary":
          "Ten Legion threads; shrine buffs help break the frozen army before the timer ends.",
          "how": ["Thread Legion (all ten if you use Unwavering Vision).", "Pick the army you want with Blood Feud.",
                  "Grab a shrine before stepping into the monolith."],
          "maps": {"w": {"layout": 1.0, "density": 0.2, "boss": 0.3}, "tags": {"league_mechanics": 1.5, "few_obstacles": 1.2,
                                                                                "outdoors": 0.8}}},
         {"id": "legion_mirage", "name": "Legion with Mirage", "summary":
          "Mirage passes over the map a second time; Legion chest rewards spread to the released monsters.",
          "how": ["Thread Legion and take the Mirage chance nodes.", "Break the army, then run the Mirage pass.",
                  "Open maps keep the army in one screen."],
          "maps": {"w": {"layout": 1.0, "density": 0.2, "boss": 0.3}, "tags": {"league_mechanics": 1.5, "few_obstacles": 1.2}}}],
     "synergies": [{"with": "shrine", "why": "Shrine buffs speed up breaking the army inside the timer."},
                   {"with": "mirage", "why": "Mirage lets Legion's chest rewards spread to released monsters."}]},

    {"id": "essence", "name": "Essence", "pattern": r"Essence|Imprisoned", "sources": ["maxroll", "aoeah", "planner", "dagon"],
     "nodes": ["Repressed Emotion", "Ill Feeling", "Buried Feeling", "Unbecoming Emotion", "Crystal Resonance",
               "Recrystallisation"],
     "strategies": [
         {"id": "essence_alch", "name": "Alch-and-go essences", "summary":
          "Cheap rolled maps, kill every imprisoned monster; the number of essences scales with Atlas Drops.",
          "how": ["Alch maps, no threads needed.", "Corrupt imprisoned monsters (Recrystallisation allows a second time) "
                  "on the high-value types (Misery, Envy, Dread, Scorn).", "Steer types with the four emotion notables."],
          "maps": {"w": {"layout": 1.0, "density": 0.4, "boss": 0.6}, "tags": {"few_obstacles": 1.0, "linear": 0.6}}},
         {"id": "essence_calcified", "name": "Calcified Maps (T16 bosses)", "summary":
          "Crystal Resonance: final bosses of tier 16 maps drop a Calcified Map at 3% per Essence modifier on them.",
          "how": ["Run tier 16 maps whose boss is quick to reach.", "Essence-touched bosses count - more essence mods, "
                  "more chance.", "City Square has several bosses in its centre."],
          "maps": {"w": {"layout": 0.6, "density": 0.1, "boss": 1.2}, "tags": {"boss_rushable": 2.0},
                   "prefer": ["City Square"]}}],
     "synergies": [{"with": "shrine", "why": "Shrine buffs speed up the imprisoned-monster kills."},
                   {"with": "harvest", "why": "A Harvest node gives crops for the Lifeforce you farm - essence maps clear fast enough to make it count."}]},

    {"id": "abyss", "name": "Abyss", "pattern": r"Abyss", "sources": ["aoeah", "planner", "dagon"],
     "nodes": ["Suffused with Darkness", "Servants of the Well"],
     "strategies": [
         {"id": "abyss_alch", "name": "Strand alch-and-go", "summary":
          "One Abyss thread on a long linear map: cracks follow your path, pits pay jewels and currency.",
          "how": ["Alch, one Abyss thread.", "Follow each crack to its pit; kill the rare guards.",
                  "Linear maps keep cracks on your route."],
          "maps": {"w": {"layout": 1.0, "density": 0.2, "boss": 0.5}, "tags": {"linear": 1.5, "few_obstacles": 0.8},
                   "prefer": ["Strand"]}},
         {"id": "abyss_stacked", "name": "Stacked Abyss", "summary":
          "Ten threads, pit count rolled twice (the higher kept), extra rare guards on pits.",
          "how": ["Thread Abyss heavily (Unwavering Vision for more).", "Servants of the Well for guard packs; "
                  "Suffused with Darkness for corrupted Abyss Jewels.", "Juice pack size - pits scale with it."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.4}, "tags": {"linear": 1.2, "league_mechanics": 1.0}}}],
     "synergies": [{"with": "betrayal", "why": "Guides run an Abyss thread on top of a shaped Betrayal region - both pay in their own currency without slowing each other."},
                   {"with": "breach", "why": "Both add monsters along the path; a common fast-XP pairing on Strand."}]},

    {"id": "blight", "name": "Blight", "pattern": r"Blight", "sources": ["aoeah", "planner"],
     "nodes": [],
     "strategies": [
         {"id": "blight_lane", "name": "Single-lane Blight", "summary":
          "Maps with one or few lanes, towers at the lane entries: fast, safe Blight chests.",
          "how": ["Thread Blight.", "Build towers where the lanes come out of the pump area.",
                  "Waste Pool's lanes are short and straight."],
          "maps": {"w": {"layout": 1.0, "density": 0.1, "boss": 0.3}, "tags": {"linear": 1.0, "few_obstacles": 1.0},
                   "prefer": ["Waste Pool"]}},
         {"id": "blight_plus", "name": "Blight with a second mechanic", "summary":
          "Blight plus Essence or Ritual - Blight's encounter time pairs with a second reward source.",
          "how": ["Thread Blight and the partner (or Ritual threads).", "Take the extra Blight boss / lucky chest nodes.",
                  "Strongboxes can be Blighted too."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.3}, "tags": {"few_obstacles": 1.0, "league_mechanics": 0.8}}}],
     "synergies": [{"with": "essence", "why": "A low-effort second reward while the pumps run."},
                   {"with": "ritual", "why": "Guides pair Blight with four Ritual altars and extra favour rerolls."}]},

    {"id": "delirium", "name": "Delirium", "pattern": r"Delirium|Delirious", "sources": ["planner", "dagon"],
     "nodes": [],
     "strategies": [
         {"id": "delirium_decks", "name": "Delirium Stacked Decks", "summary":
          "Fully delirious tier 16 Strand with Diviner's Delirium Orbs and an Abyss thread for more monsters in the fog.",
          "how": ["Delirium Orbs reroll a rare map with a random Delirious share (5-50% each) - use the Regex tab's "
                  "Delirious range to keep the good ones.", "Diviner's orbs for the card reward type.",
                  "Run fast, linear maps so the fog does not run out."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.4}, "tags": {"delirium_mirror": 1.5, "linear": 1.2},
                   "prefer": ["Strand"]}},
         {"id": "delirium_splinters", "name": "Simulacrum Splinters", "summary":
          "Delirium on top of a monster-adding mechanic (Abyss, Breach, Legion) fills the reward bars faster.",
          "how": ["Delirious maps plus an Abyss / Breach / Legion thread.", "Stay inside the fog; kill the extra packs.",
                  "Maps with a delirium-mirror spot near the start help."],
          "maps": {"w": {"layout": 1.0, "density": 0.4, "boss": 0.3}, "tags": {"delirium_mirror": 1.5, "league_mechanics": 1.0}}}],
     "synergies": [{"with": "abyss", "why": "Abyss packs inside the fog give Delirium progress and its own rewards."},
                   {"with": "divination", "why": "Diviner's Delirium Orbs make the Delirium rewards Divination Cards."}]},

    {"id": "ritual", "name": "Ritual", "pattern": r"Ritual", "sources": ["planner", "iggm"],
     "nodes": [],
     "strategies": [
         {"id": "ritual_ten", "name": "Ten Ritual threads", "summary":
          "Many Ritual threads on tier 16 Dunes; reroll the favours, fill Ritual Vessels.",
          "how": ["Thread Ritual on Dunes.", "Reroll favours for the expensive items; defer the rest.",
                  "Fill Ritual Vessels with the rare-monster blood and sell them."],
          "maps": {"w": {"layout": 1.0, "density": 0.4, "boss": 0.3}, "tags": {"few_obstacles": 1.0, "outdoors": 0.8},
                   "prefer": ["Dunes"]}},
         {"id": "ritual_blight", "name": "Ritual with Blight", "summary":
          "Four Ritual altars per map with extra favour rerolls, alongside Blight.",
          "how": ["Take the altar count and reroll nodes.", "Thread Blight as the second mechanic.",
                  "Open maps keep altars close together."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.3}, "tags": {"few_obstacles": 1.0, "league_mechanics": 0.8}}}],
     "synergies": [{"with": "blight", "why": "Guides pair four altars with Blight's chests."},
                   {"with": "delirium", "why": "Ritual pulls the area's monsters into the altar - more kills inside the fog."}]},

    {"id": "ultimatum", "name": "Ultimatum", "pattern": r"Ultimatum", "sources": ["aoeah", "planner", "dagon"],
     "nodes": ["Trialmaster's Boon", "Controlled Chaos", "Ruinous Wager", "Ancient Machinations"],
     "strategies": [
         {"id": "ultimatum_alch", "name": "Alch-and-go Ultimatum", "summary":
          "Cheap maps; only do the altars whose reward is worth it (catalysts, inscribed ultimatums).",
          "how": ["Thread Ultimatum.", "Look at the reward first - skip the poor ones.",
                  "Take the reward-duplication node."],
          "maps": {"w": {"layout": 1.0, "density": 0.1, "boss": 0.4}, "tags": {"few_obstacles": 1.2, "outdoors": 0.8}}},
         {"id": "ultimatum_survive", "name": "Survive setup (Ruinous Wager)", "summary":
          "Ruinous Wager: Ultimatum monsters deal half damage but you fail at seven Ruin - safer trials for tanky builds.",
          "how": ["Ruinous Wager plus the Ultimatum wheel.", "Keep Ruin low; avoid Ruin-adding modifiers.",
                  "Ore Deposits / Eater altars as side income."],
          "maps": {"w": {"layout": 1.0, "density": 0.1, "boss": 0.3}, "tags": {"few_obstacles": 1.2}}}],
     "synergies": [{"with": "mirage", "why": "Mirage can repeat the altar and its reward."},
                   {"with": "ore", "why": "Guides take Ore Deposits as a side investment on Ultimatum trees."}]},

    {"id": "harvest", "name": "Harvest / Wildwood", "pattern": r"Sacred Flora|Sacred Fauna|Wildwood|Harvest|Lifeforce",
     "sources": ["aoeah", "planner", "iggm"],
     "nodes": ["Rich Soil", "Verdant Lands", "Heart of the Grove", "Arboriculture"],
     "strategies": [
         {"id": "harvest_alch", "name": "T16 alch-and-go Harvest", "summary":
          "Sacred Flora on cheap tier 16 maps; finish the maps for Atlas Anomalies.",
          "how": ["Harvest cannot be threaded - the atlas nodes decide how often it appears.",
                  "Arboriculture for the Lifeforce colour you sell.", "Dunes and Mesa are quick to finish."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.6}, "tags": {"few_obstacles": 1.0, "outdoors": 0.8},
                   "prefer": ["Dunes", "Mesa"]}},
         {"id": "harvest_fauna", "name": "Sacred Fauna bosses", "summary":
          "Heart of the Grove and Verdant Lands: more boss Fauna, crops for Lifeforce, stronger Flora modifiers.",
          "how": ["Take Rich Soil, Verdant Lands, Heart of the Grove.", "Kill the Fauna for Lifeforce and crops.",
                  "Pairs with Essence for steady income."],
          "maps": {"w": {"layout": 1.0, "density": 0.4, "boss": 0.4}, "tags": {"few_obstacles": 1.0, "league_mechanics": 0.8}}}],
     "synergies": [{"with": "essence", "why": "The crops-for-Lifeforce node rewards fast clears like essence maps."},
                   {"with": "mirage", "why": "A Mirage pass gives the Flora a second round."}]},

    {"id": "strongbox", "name": "Strongbox", "pattern": r"Strongbox", "sources": ["aoeah", "planner", "dagon"],
     "nodes": ["Augured Cache"],
     "strategies": [
         {"id": "strongbox_mirage", "name": "Strongboxes with Mirage", "summary":
          "Strongbox chance, boxes that can be opened again, and every Mirage run for a second pass.",
          "how": ["Augured Cache for the box type you want (Arcanist's, Artisan's ...).",
                  "Open every box; the Mirage pass gives more.", "Exarch altar upsides help box rewards."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.4}, "tags": {"few_obstacles": 1.0, "outdoors": 0.6}}},
         {"id": "strongbox_blight", "name": "Blighted Strongboxes", "summary":
          "Strongboxes can be Blighted - a box farm on top of a Blight tree.",
          "how": ["Strongbox wheel plus Blight.", "Clear the box guards before the lanes reach the pump.",
                  "Short-lane maps keep both manageable."],
          "maps": {"w": {"layout": 1.0, "density": 0.2, "boss": 0.3}, "tags": {"few_obstacles": 1.0, "linear": 0.8}}}],
     "synergies": [{"with": "mirage", "why": "Mirage passes give boxes another round."},
                   {"with": "blight", "why": "Boxes can become Blighted strongboxes."}]},

    {"id": "shrine", "name": "Shrines", "pattern": r"Shrine", "sources": ["maxroll", "planner"],
     "nodes": ["Supplication", "Syncretism", "Drawn to Power", "Path of Worship", "Ghostflame Communion", "False Prophets",
               "Beckoning Horror"],
     "strategies": [
         {"id": "shrine_speed", "name": "Shrine speed", "summary":
          "More and stronger shrine buffs for clear speed and safety; cheap to path early.",
          "how": ["Supplication and Syncretism first.", "Path of Worship for the shrine type you like (Acceleration).",
                  "Combine with any fast alch-and-go mechanic."],
          "maps": {"w": {"layout": 1.0, "density": 0.5, "boss": 0.5}, "tags": {"few_obstacles": 0.8, "linear": 0.6}}},
         {"id": "shrine_t16", "name": "Tormented and Evolving Shrines", "summary":
          "Ghostflame Communion, False Prophets and Beckoning Horror: tormented, apparition and evolving shrines in T16.",
          "how": ["Run tier 16 maps for Beckoning Horror.", "Drawn to Power adds guard packs (more loot, more danger).",
                  "Pick shrines up before big packs."],
          "maps": {"w": {"layout": 1.0, "density": 0.6, "boss": 0.4}, "tags": {"few_obstacles": 0.8}}}],
     "synergies": [{"with": "legion", "why": "Buffs help break the Legion army in time."},
                   {"with": "essence", "why": "Buffs speed up the imprisoned-monster kills."}]},

    {"id": "betrayal", "name": "Betrayal", "pattern": r"Syndicate|Betrayal|Safehouse|Veiled", "sources": ["aoeah"],
     "nodes": ["Hard Bargain", "Hidden Flank", "Secrets Unveiled", "Head of the Snake", "Coercive Interrogation"],
     "strategies": [
         {"id": "betrayal_region", "name": "Shaped Betrayal region", "summary":
          "Run the shaped Betrayal region (free Betrayal threads) with an Abyss thread on top.",
          "how": ["Finish the region's encounter for its free threads.", "Add an Abyss thread per map.",
                  "Coercive Interrogation can open Safehouse anomalies in level 83+ maps."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.4}, "tags": {"few_obstacles": 0.8}}},
         {"id": "betrayal_veiled", "name": "Veiled items", "summary":
          "Once the Syndicate volume is high, switch toward Hard Bargain for item bargains and more veiled items.",
          "how": ["Head of the Snake for leaders, Hidden Flank for reinforcements.", "Then Hard Bargain.",
                  "Veiled items with fractured mods are the crafting value."],
          "maps": {"w": {"layout": 1.0, "density": 0.2, "boss": 0.4}, "tags": {"few_obstacles": 0.8}}}],
     "synergies": [{"with": "abyss", "why": "Guides stack an Abyss thread on Betrayal maps."},
                   {"with": "mirage", "why": "A second pass meets more Syndicate members."}]},

    {"id": "incursion", "name": "Incursion", "pattern": r"Incursion|Architect|Temple", "sources": ["aoeah"],
     "nodes": ["Power Struggle", "Architects of Demise"],
     "strategies": [
         {"id": "incursion_temple", "name": "Temple building", "summary":
          "Upgrade rooms with each Architect kill (Power Struggle) and open a well-built temple every few maps.",
          "how": ["Thread Incursion.", "Push the rooms you want (Locus of Corruption, Doryani's Institute, "
                  "Cradle of Creation).", "Mirage does not work with Incursion."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.4}, "tags": {"few_obstacles": 0.6}}},
         {"id": "incursion_architects", "name": "Possessed Architects", "summary":
          "Architects of Demise: tougher, possessed Architects with much more item rarity.",
          "how": ["Strong single target needed.", "Kill each Architect for the rarity-boosted drops.",
                  "Keep the room upgrades going at the same time."],
          "maps": {"w": {"layout": 1.0, "density": 0.2, "boss": 0.6}, "tags": {"few_obstacles": 0.6}}}],
     "synergies": [{"with": "shrine", "why": "Shrine buffs help with the timed Incursion rooms."}]},

    {"id": "mercenaries", "name": "Mercenaries", "pattern": r"Mercenar", "sources": ["aoeah", "planner"],
     "nodes": ["House Supremacy"],
     "strategies": [
         {"id": "merc_warrants", "name": "Warrant farming", "summary":
          "House Supremacy picks a mercenary class; beaten mercenaries drop warrants to sell.",
          "how": ["Pick the class whose warrants sell (Live tab > Warrants > Scan market shows the starred skills).",
                  "Take the Unique / Infamous mercenary nodes.", "Price warrants with the price check before listing."],
          "maps": {"w": {"layout": 1.0, "density": 0.2, "boss": 0.4}, "tags": {"few_obstacles": 0.8}}},
         {"id": "merc_side", "name": "Mercenaries on the side", "summary":
          "Keep a mercenary spawn node while farming something else (e.g. Breach hives).",
          "how": ["One or two mercenary nodes next to your main wheel.", "Fight or hire as they come.",
                  "Sell the warrants."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.4}, "tags": {"few_obstacles": 0.6}}}],
     "synergies": [{"with": "ultimatum", "why": "Guides pair the mercenary nodes with Ultimatum trees."},
                   {"with": "breach", "why": "Mercenaries keep spawning while you farm hives."}]},

    {"id": "ore", "name": "Ore Deposits", "pattern": r"Ore Deposit|Bismuth|Orichalcum|Crimson Iron|Petrified Amber|Verisium",
     "sources": ["planner", "dagon"],
     "nodes": ["Merged Worlds"],
     "strategies": [
         {"id": "ore_side", "name": "Ore on the side", "summary":
          "Merged Worlds set to Ore Deposits plus the ore-type nodes, as a side income.",
          "how": ["Set Merged Worlds to Ore Deposits.", "Steer ore types with the ore nodes.",
                  "Mine as you pass; it costs little time."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.4}, "tags": {"few_obstacles": 0.6}}},
         {"id": "ore_ultimatum", "name": "Ore with Ultimatum", "summary":
          "Guides add Ore Deposits to Ultimatum trees: both sit in the same corner of the tree.",
          "how": ["Ultimatum wheel first.", "Ore nodes with the leftover points.", "Alch-and-go maps."],
          "maps": {"w": {"layout": 1.0, "density": 0.2, "boss": 0.4}, "tags": {"few_obstacles": 1.0}}}],
     "synergies": [{"with": "ultimatum", "why": "Cheap to path from the Ultimatum wheel."},
                   {"with": "mirage", "why": "A Mirage pass can show more deposits."}]},

    {"id": "mirage", "name": "Mirage", "pattern": r"Mirage", "sources": ["aoeah", "planner"],
     "nodes": ["Timeworn Sands", "Outside Entities"],
     "strategies": [
         {"id": "mirage_second", "name": "Mirage as a second pass", "summary":
          "Raise the Mirage chance; a Mirage covers the whole map and gives the other mechanics another round.",
          "how": ["Timeworn Sands, Outside Entities set to Mirage.", "Rare maps can also roll 'Area contains a Mirage' "
                  "(Regex tab).", "Pair with what repeats well: strongboxes, Legion, Harvest."],
          "maps": {"w": {"layout": 1.0, "density": 0.4, "boss": 0.4}, "tags": {"few_obstacles": 1.0}}},
         {"id": "mirage_boxes", "name": "Mirage with Strongboxes", "summary":
          "Strongbox nodes plus every Mirage - boxes reopened in the second pass.",
          "how": ["Strongbox wheel plus Mirage chance.", "Run every Mirage.", "Exarch altars for box upsides."],
          "maps": {"w": {"layout": 1.0, "density": 0.3, "boss": 0.4}, "tags": {"few_obstacles": 1.0}}}],
     "synergies": [{"with": "strongbox", "why": "Boxes get a second round."},
                   {"with": "legion", "why": "Legion rewards spread to released monsters in the Mirage."}]},

    {"id": "bosses", "name": "Map bosses", "pattern": r"Map Boss|Maven|Witness", "sources": ["maxroll", "aoeah"],
     "nodes": ["Destructive Play", "The Most Toys", "Affluent Parasites", "Shaping the World"],
     "strategies": [
         {"id": "boss_rush", "name": "Boss rush", "summary":
          "Go straight to the boss: City Square has it in the centre, Jungle Valley keeps it out of the map until the arena.",
          "how": ["Maps that are boss rushable with an easy boss.", "Skip the clear; kill the boss and leave.",
                  "Shaping the World adds a chance for a higher-tier map from the boss."],
          "maps": {"w": {"layout": 0.6, "density": 0.0, "boss": 1.5}, "tags": {"boss_rushable": 3.0, "boss_phases": -1.0},
                   "prefer": ["City Square", "Jungle Valley"]}},
         {"id": "boss_maven", "name": "Maven witness", "summary":
          "Destructive Play adds Atlas bosses when the Maven witnesses; The Most Toys can count a kill twice.",
          "how": ["Feed Maven witnesses for Invitations.", "Affluent Parasites: golden volatiles from bosses.",
                  "Guardians / Elder Guardians toward Shaper and Elder."],
          "maps": {"w": {"layout": 0.5, "density": 0.0, "boss": 1.5}, "tags": {"boss_rushable": 2.0, "boss_phases": -1.0}}}],
     "synergies": [{"with": "essence", "why": "Crystal Resonance: essence-touched T16 bosses can drop Calcified Maps."},
                   {"with": "divination", "why": "Fate Bespoken hands the map's cards to the final boss, with a chance to duplicate."}]},

    {"id": "divination", "name": "Divination cards", "pattern": r"Divination", "sources": ["aoeah", "dagon"],
     "nodes": ["Fate Bespoken"],
     "strategies": [
         {"id": "div_pool", "name": "Card-pool maps", "summary":
          "Run the maps whose own card pool is worth the most (Cards tab > By map) with card quantity nodes.",
          "how": ["Pick from the Cards tab's value per map.", "Take the card-quantity nodes.",
                  "Rolled maps with Atlas Drops also scale cards."],
          "maps": {"w": {"layout": 0.6, "density": 0.4, "boss": 0.3}, "tags": {}, "cards": 3.0}},
         {"id": "div_boss", "name": "Fate Bespoken boss runs", "summary":
          "Cards dropped in the map are stolen by the final boss, which can drop them duplicated.",
          "how": ["Fate Bespoken.", "Always kill the final boss.", "Card-rich maps with quick bosses."],
          "maps": {"w": {"layout": 0.6, "density": 0.2, "boss": 1.0}, "tags": {"boss_rushable": 1.0}, "cards": 2.0}}],
     "synergies": [{"with": "delirium", "why": "Diviner's Delirium Orbs make Delirium rewards cards."},
                   {"with": "bosses", "why": "Fate Bespoken pays most when you always kill the boss."}]},

    {"id": "sustain", "name": "Map sustain", "pattern": r"Maps found|tier higher|additional Map", "sources": ["maxroll", "aoeah", "planner"],
     "nodes": ["Shaping the Mountains", "Shaping the Skies", "Shaping the World", "Mounting Modifiers"],
     "strategies": [
         {"id": "sustain_shaping", "name": "Early Shaping route", "summary":
          "Shaping the Mountains, Skies and World first: more maps and higher tiers while you progress.",
          "how": ["Shaping the Mountains first (more maps per explicit mod).", "Then Skies and World.",
                  "Roll maps with more explicit modifiers."],
          "maps": {"w": {"layout": 1.0, "density": 0.5, "boss": 0.6}, "tags": {"few_obstacles": 0.6}}},
         {"id": "sustain_kirac", "name": "Highest tier you can do", "summary":
          "Always run the highest tier you complete safely and check Kirac's map shop.",
          "how": ["Kirac sells higher tiers as you complete more maps.", "Complete maps (bonus objectives) as you go.",
                  "Voidstones from the pinnacle bosses raise every map."],
          "maps": {"w": {"layout": 1.0, "density": 0.4, "boss": 0.8}, "tags": {"boss_rushable": 0.6}}}],
     "synergies": [{"with": "essence", "why": "Cheap alch-and-go essence maps fund the progression."},
                   {"with": "shrine", "why": "Shrines are a cheap early speed boost."}]},
]

BY_ID = {m["id"]: m for m in MECHANICS}
STRATEGIES = {s["id"]: dict(s, mechanic=m["id"]) for m in MECHANICS for s in m["strategies"]}


def atlas_maps(model):
    """The atlas maps with ratings from the divcards model (Maps of Exile): [{"name", "levels", "rating", "tags", ...}]."""
    out = []
    for m in (model or {}).get("maps", {}).values():
        if m.get("type") == "map" and m.get("atlas") and m.get("rating"):
            out.append(m)
    return sorted(out, key=lambda m: m["name"])


def score_map(m, prefs, card_rank=None):
    """-> (score, reasons). prefs: a strategy's "maps" dict; card_rank: 0..1 (this map's card value among all maps)."""
    r, tags = m.get("rating") or {}, m.get("tags") or {}
    s, why = 0.0, []
    for k, w in (prefs.get("w") or {}).items():
        v = r.get(k)
        if v is not None:
            s += w * v
            if w >= 1.0 and v >= 8:
                why.append(f"{k} {v}")
    for t, w in (prefs.get("tags") or {}).items():
        if tags.get(t):
            s += w * 3
            if w > 0:
                why.append(TAGS.get(t, t))
    if m["name"] in (prefs.get("prefer") or ()):
        s += 6
        why.insert(0, "named in guides")
    if prefs.get("cards") and card_rank is not None:
        s += prefs["cards"] * 10 * card_rank
        if card_rank >= 0.8:
            why.append("rich card pool")
    return s, why


def best_maps(maps, strategy, card_values=None, n=5):
    """Top maps for a strategy: [(map, score, reasons)]. card_values: {map name: value} (Cards tab)."""
    prefs = strategy.get("maps") or {}
    ranks = {}
    if card_values:
        ordered = sorted(card_values, key=lambda k: card_values[k])
        ranks = {k: i / max(1, len(ordered) - 1) for i, k in enumerate(ordered)}
    scored = [(m, *score_map(m, prefs, ranks.get(m["name"]))) for m in maps]
    scored.sort(key=lambda x: (-x[1], x[0]["name"]))
    return scored[:n]


def strategies_for_map(m, card_values=None, top=8):
    """Which strategies rate this map highest (for the Maps view's detail): [(strategy, place)]."""
    out = []
    for sid, st in STRATEGIES.items():
        s, why = score_map(m, st.get("maps") or {})
        out.append((s, st))
    out.sort(key=lambda x: -x[0])
    return [st for _, st in out[:top]]
