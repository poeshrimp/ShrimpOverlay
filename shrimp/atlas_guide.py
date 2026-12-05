"""Atlas strategies: per league mechanic, the ways people farm it in 3.30 (league start to high investment, plus niche
ones), what each pairs with, a complete atlas tree per strategy, and which maps suit it - plus scoring the atlas maps.

The notes are our own short summaries of 3.30 community guides (SOURCES; each strategy lists the ones it rests on).
Node names are checked against the bundled atlas tree by the tests. A strategy's tree = its core notables (from the
guides), then the map-drop foundation, the strategy's `fill` notables, the mechanic's other notables and general
map-modifier notables, up to 150 points (`tree_for`); `avoid` names are never taken. `choices` names the option the
guides pick on notables that have one. Map ratings (layout / density / boss, 0-10) and tags come from Maps of Exile's
community data (divcards.py): they describe the map itself - density is its own monsters, before map mods and league
mechanics add theirs (Strand rates 0 there and is still a top pick once rolled).
"""
from __future__ import annotations

from . import atlastree as AT

SOURCES = {
    "maxroll": ("Maxroll - PoE currency strategies", "https://maxroll.gg/poe/category/currency"),
    "mx_essence": ("Maxroll - Essence farming (3.30)", "https://maxroll.gg/poe/currency/corrupted-essences"),
    "mx_harvest": ("Maxroll - Harvest (3.30)", "https://maxroll.gg/poe/currency/harvest-strategy"),
    "mx_mirror": ("Maxroll - Delirium Mirror (3.30)", "https://maxroll.gg/poe/currency/delirium-mirror"),
    "mx_ultimatum": ("Maxroll - Ultimatum farming (3.30)", "https://maxroll.gg/poe/currency/ultimatum-farming"),
    "mx_ritual": ("Maxroll - Ritual farming (3.30)", "https://maxroll.gg/poe/currency/ritual-farming"),
    "mx_expedition": ("Maxroll - Big Boom Expedition (3.30)", "https://maxroll.gg/poe/currency/big-boom-expedition"),
    "aoeah": ("AOEAH - 3.30 atlas tree, threads and farming", "https://www.aoeah.com/news/4918--poe-330-best-atlas-tree-thread--map-farming-strats-covens-of-umbra"),
    "planner": ("PoE Atlas Planner - 3.30 farming trees", "https://poeatlasplanner.com/guides/best-atlas-tree"),
    "community": ("PoE Atlas Planner - community trees", "https://poeatlasplanner.com/community"),
    "vhpg_essence": ("VHPG - Essence farming 3.30", "https://www.vhpg.com/poe-essence-farming-3-30/"),
    "vhpg_harvest": ("VHPG - Harvest farming 3.30", "https://www.vhpg.com/poe-harvest-farming-3-30/"),
    "vhpg_abyss": ("VHPG - Abyss farming 3.30", "https://www.vhpg.com/poe-abyss-farming-3-30/"),
    "vhpg_blight": ("VHPG - Blight farming 3.30", "https://www.vhpg.com/poe-blight-farming-3-30/"),
    "vhpg_delirium": ("VHPG - Delirium farming 3.30", "https://www.vhpg.com/poe-delirium-farming-3-30/"),
    "vhpg_ritual": ("VHPG - Ritual farming 3.30", "https://www.vhpg.com/poe-ritual-farming-3-30/"),
    "vhpg_legion": ("VHPG - Legion farming 3.30", "https://www.vhpg.com/poe-legion-farming-3-30/"),
    "vhpg_expedition": ("VHPG - Expedition farming 3.30", "https://www.vhpg.com/poe-expedition-farming-3-30/"),
    "vhpg_mercs": ("VHPG - Mercenaries farming 3.30", "https://www.vhpg.com/poe-mercenaries-farming-3-30/"),
    "vhpg_settlers": ("VHPG - Settlers farming 3.30", "https://www.vhpg.com/poe-settlers-farming-3-30/"),
    "wiki": ("poe330.wiki - endgame farming", "https://poe330.wiki/atlas/poe-330-endgame-farming-strategy"),
    "xp": ("PoECurrency - 3.30 XP atlas", "https://www.poecurrency.com/news/poe-3-30-xp-farming-atlas-passive-tree-mapping-strategy"),
    "dagon": ("3.30 atlas tree summary (note.com)", "https://note.com/mrdagonn/n/n971b20846086?hl=en"),
    "iggm": ("IGGM - 3.30 atlas tree changes", "https://www.iggm.com/news/poe-3-30-new-atlas-tree-change-mapping-strategies"),
}

GENERAL = ("3.30 atlas: 150 points; Threads replace Scarabs (three thread slots per map); ten Shaped Regions, each tied "
           "to a thread type, hand out free threads in their region when you finish its encounter; Atlas Drops replaced "
           "Item Quantity on map mods and scales maps, threads and league resources. Unwavering Vision allows two more "
           "threads but only one thread type.")

TIERS = {"start": "league start", "mid": "mid budget", "high": "high budget"}

# map preference keys: weights for the 0-10 ratings, bonuses for map tags, maps the guides name
TAGS = {"boss_rushable": "boss rushable", "league_mechanics": "room for mechanics", "few_obstacles": "few obstacles",
        "linear": "linear", "outdoors": "open / outdoors", "delirium_mirror": "delirium mirror spot",
        "boss_phases": "boss has phases", "boss_separated": "boss in its own arena", "boss_not_spawned": "boss spawns late"}

# every tree starts with the three map-drop clusters (all guides take them first) and ends with general map juice
FOUNDATION = ["Shaping the Mountains", "Shaping the Skies", "Shaping the World"]
GENERIC = ["Malignant Modifiers", "Mounting Modifiers", "Invasive Adversaries", "Group Solidarity", "Deep Bloodlines",
           "Seeing Double", "Imperfect Reflections", "Emerging Realities", "Multiplying Modifiers"]
ALWAYS_AVOID = ["Ghostflame Communion",       # tormented shrines: called very lethal for little gain
                "Unthreaded", "Threadbare"]     # thread bans: only with a reason (a core pick)

# map preference presets (weights for layout / density / boss, tag bonuses)
_CLEAR = {"w": {"layout": 1.0, "density": 0.4, "boss": 0.4}, "tags": {"few_obstacles": 1.0, "linear": 0.8, "league_mechanics": 0.6}}
_OPEN = {"w": {"layout": 1.0, "density": 0.3, "boss": 0.3}, "tags": {"league_mechanics": 1.5, "few_obstacles": 1.2, "outdoors": 0.8}}
_BOSS = {"w": {"layout": 0.6, "density": 0.0, "boss": 1.5}, "tags": {"boss_rushable": 3.0, "boss_phases": -1.0}}


def _m(base, prefer=(), **kw):
    d = {"w": dict(base["w"]), "tags": dict(base["tags"]), "prefer": list(prefer)}
    d.update(kw)
    return d


def S(id, name, tier, summary, how, nodes, maps, sources, threads="", choices=None, fill=(), avoid=(), niche=False):
    return {"id": id, "name": name, "tier": tier, "niche": niche, "summary": summary, "how": how, "threads": threads,
            "nodes": nodes, "choices": choices or {}, "fill": list(fill), "avoid": list(avoid), "maps": maps,
            "sources": sources}


ESSENCE_CORE = ["Prolific Essence", "Amplified Energies", "Crystal Lattice", "Recrystallisation"]
EMOTIONS = ["Repressed Emotion", "Ill Feeling", "Buried Feeling", "Unbecoming Emotion"]
HARVEST_CORE = ["Call of the Grove", "Doubling Season", "Rich Soil", "Arboriculture"]
BLIGHT_CORE = ["Biological Vector", "Epidemiology", "Mycelial Swarm", "Sprawling Veins", "Rampant Infection",
               "Virulent Plague", "Immunosuppression", "Templar Ingenuity"]
RITUAL_CORE = ["Occult Devotion", "Exacting Tribute", "Blood Pact", "Flexible Dogma", "Burial Rites"]
RITUAL_AVOID = ["A Light in the Dark", "Blind Allegiance", "Arbitrary Tenets"]
SHRINES = ["Path of Worship", "Supplication", "Syncretism", "Drawn to Power"]
MIRAGE = ["Outside Entities", "Fata Morgana", "Timeworn Sands"]

MECHANICS = [
    {"id": "essence", "name": "Essence", "pattern": r"Essence|Imprisoned",
     "strategies": [
         S("essence_alch", "Alch-and-go essences", "start",
           "Cheap rolled maps, kill every imprisoned monster; the number of essences scales with Atlas Drops. "
           "No threads needed.",
           ["Alch (or exalt) every map; scour and re-alch what you cannot run.",
            "Vaal the purple ones (Misery, Envy, Dread, Scorn) and any monster with 3+ essences - Recrystallisation "
            "gives a second try.",
            "Steer the essence types with the four emotion notables; sell in bulk, upgrade to Deafening."],
           ESSENCE_CORE + EMOTIONS + ["Path of Worship"],
           _m(_CLEAR, ["Dunes", "Strand", "City Square", "Mesa", "Beach"]),
           ["mx_essence", "vhpg_essence", "aoeah", "planner"],
           choices={"Ill Feeling": "Envy or Scorn (whichever sells)", "Repressed Emotion": "Zeal",
                    "Buried Feeling": "Contempt", "Unbecoming Emotion": "Rage", "Path of Worship": "Acceleration Shrine",
                    "Blended Realities": "Imprisoned Monster"},
           fill=[["Blended Realities", "Supplication"]],
           avoid=["Commensurate Corruption", "Supernatural Genesis", "Shaping the Valleys"]),
         S("essence_calcified", "Calcified Maps (T16 bosses)", "mid",
           "Crystal Resonance: tier 16 final bosses drop a Calcified Map at 3% per Essence modifier on them (up to 15%).",
           ["Run tier 16 maps; do not kill the boss before the essences are freed.",
            "City Square splits the essence mods over three bosses.",
            "Guides add one Ritual and one Bestiary thread and the rare-monster nodes."],
           ESSENCE_CORE + EMOTIONS + ["Crystal Resonance", "Seeing Double"],
           _m(_BOSS, ["City Square", "Dunes", "Strand"]),
           ["mx_essence", "vhpg_essence", "aoeah"], threads="1 Ritual + 1 Bestiary",
           choices={"Ill Feeling": "Envy or Scorn"}, fill=[["Imperfect Reflections", "Anomie"]],
           avoid=["Commensurate Corruption"]),
         S("essence_yellow", "Yellow-map Strand essences", "start",
           "Scoured tier 6-7 Strand, about a minute each: Supernatural Genesis turns Rogue Exiles into essence carriers, "
           "Vaal the shrieking stacks.",
           ["Scour T6-7 Strands and buy them in bulk.", "Check every imprisoned monster; Vaal shrieking stacks.",
            "Kill the boss, next map - batches of 60."],
           ESSENCE_CORE + ["Supernatural Genesis", "Seeing Double", "Crystal Resonance"] + MIRAGE[:1],
           _m(_CLEAR, ["Strand"]), ["community"], niche=True,
           choices={"Outside Entities": "Mirage"}, avoid=["Commensurate Corruption"]),
     ],
     "synergies": [{"with": "shrine", "why": "Shrine buffs speed up the imprisoned-monster kills; the guides' base tree already holds the shrine wheel."},
                   {"with": "harvest", "why": "Harvest bench re-rolls Corrupted / Deafening essences, and Sacred Flora wisps can be sent to imprisoned monsters (Nature's Favour)."}]},

    {"id": "harvest", "name": "Harvest", "pattern": r"Sacred Flora|Sacred Fauna|Lifeforce|Harvest",
     "strategies": [
         S("harvest_t16", "T16 Lifeforce", "start",
           "Sacred Flora now spawn in maps; kill the boss first, then the pillars - Lifeforce is most of the profit.",
           ["Alch / scour the pillars for extra T3 Fauna, Lifeforce quantity or duplicated drops.",
            "Kill the map boss before activating pillars (spread wisps make it much harder).",
            "Arboriculture on the dearest Lifeforce colour; sell most of it."],
           HARVEST_CORE + ["Nature's Favour"],
           _m(_OPEN, ["City Square", "Dunes", "Mesa", "Strand", "Jungle Valley"]),
           ["mx_harvest", "vhpg_harvest", "aoeah", "planner"], threads="optional: Breach / Abyss / Bestiary",
           choices={"Arboriculture": "the dearest Lifeforce (Vivid / Wild / Primal)"},
           avoid=["Bountiful Harvest", "Heart of the Grove"]),
         S("harvest_ritual", "Harvest with Ritual", "mid",
           "Sacred Flora next to a Ritual grows seeds that hatch on activation - more Lifeforce per pillar.",
           ["Three threads incl. Ritual; roll for pack size 30%+.",
            "See every Ritual page, defer the good offers.", "Use a Ritual Vessel on altars with unique monsters."],
           HARVEST_CORE + ["Occult Devotion", "Blood Pact"],
           _m(_OPEN, ["City Square", "Dunes"]), ["mx_harvest"], threads="Breach / Abyss / Ritual",
           avoid=["Heart of the Grove"] + RITUAL_AVOID),
         S("harvest_bosses", "Sacred Fauna bosses", "high",
           "Heart of the Grove: pillars at least magic, more Fauna bosses; Bountiful Harvest spreads wisps to rares.",
           ["Strong build only - Fauna bosses hit hard.", "Rich Soil makes pillar mods stronger.",
            "Sacred Blossom opens Oshabi's arena (self-found players keep it)."],
           HARVEST_CORE + ["Heart of the Grove", "Bountiful Harvest", "Verdant Lands"],
           _m(_OPEN, ["City Square", "Dunes"]), ["vhpg_harvest", "mx_harvest", "community"]),
         S("harvest_anomaly", "Harvest and Anomalies", "mid",
           "Farm the Flora on quick maps, then finish the map for an Atlas Anomaly.",
           ["T16 Dunes or Mesa.", "Blended Realities on Sacred Flora.", "Complete the map after the pillars."],
           HARVEST_CORE + ["Blended Realities", "Emerging Realities"],
           _m(_OPEN, ["Dunes", "Mesa"]), ["planner"], niche=True,
           choices={"Blended Realities": "Sacred Flora", "Arboriculture": "Vivid Roots"}),
     ],
     "synergies": [{"with": "essence", "why": "Both need no threads and run on the same cheap maps; the bench re-rolls essences."},
                   {"with": "breach", "why": "Breach threads add packs for the wisps; community trees pair Breach with Sacred Flora."}]},

    {"id": "breach", "name": "Breach", "pattern": r"\bBreach|Hive|Wombgift",
     "strategies": [
         S("breach_clear", "Unstable Breaches", "mid",
           "Six to eight Breach threads on a quick, open map: every breach floods the path with packs and splinters.",
           ["Thread Breach; Divide and Conquer on Unstable Breaches.",
            "Open, linear maps so the hands open along your route.", "Clear each breach before moving on."],
           ["Divide and Conquer", "Massing Forces", "Multiple Fronts", "Clawed Open"],
           _m(_CLEAR, ["Strand", "Dunes"]), ["planner", "community"], threads="6-8 Breach",
           choices={"Divide and Conquer": "Unstable Breaches"}),
         S("breach_hives", "Hives and Fortresses", "mid",
           "The Breach wheel that pushes Hives toward Fortresses, for the Fortress rewards and Wombgifts.",
           ["Divide and Conquer on Hives.", "Open each hive and push toward the fortress.",
            "Pick the Wombgift type you sell with Fertile Ground."],
           ["Divide and Conquer", "Fortified Dominance", "Protracted Siege", "Fertile Ground", "Fecund Colony",
            "Kindled Flame"],
           _m(_OPEN), ["community"], choices={"Divide and Conquer": "Hives", "Fertile Ground": "Ancient"}),
         S("breach_mercs", "Breach with Mercenaries", "start",
           "A cheap tree: Hives plus the Mercenary rucksack nodes - two reward streams on any map.",
           ["Check every Mercenary's gear and rucksack.", "Run the Breach as it comes.",
            "Sell warrants (Live tab > Warrants shows what is wanted)."],
           ["Divide and Conquer", "Fortified Dominance", "Fertile Ground", "Loot and Pillage", "High Stakes",
            "Renowned Fighter"],
           _m(_OPEN), ["community"], niche=True, choices={"Divide and Conquer": "Hives", "Fertile Ground": "Ancient"}),
     ],
     "synergies": [{"with": "abyss", "why": "Both bring their own monsters along the path - one fast clear of a dense map pays for both (a common XP setup)."},
                   {"with": "delirium", "why": "Breach monsters inside the fog fill the Delirium reward bars quickly (Simulacrum Splinters)."}]},

    {"id": "abyss", "name": "Abyss", "pattern": r"Abyss",
     "strategies": [
         S("abyss_alch", "Strand alch-and-go (XP and gold)", "start",
           "One to three Abyss threads on a long linear map: cracks follow your path, pits pay jewels, currency, gold.",
           ["Alch, 1-3 Abyss threads (three give a guaranteed extra pit).", "Follow each crack to its pit.",
            "Do not force full clears."],
           ["Abyssal Army", "Sustained Horde", "Sinistral Threads"],
           _m(_CLEAR, ["Strand", "Dunes"], tags={"linear": 1.5, "few_obstacles": 0.8}),
           ["vhpg_abyss", "community", "aoeah"], threads="1-3 Abyss", choices={"Sinistral Threads": "Abyss"},
           avoid=["Gilded Armour"]),
         S("abyss_stacked", "Ten-thread Abyss", "high",
           "Unwavering Vision: ten Abyss threads, pit count rolled twice (higher kept), extra rare guards.",
           ["Eight threads + two from Unwavering Vision.", "Juice pack size - pits scale with it.",
            "Servants of the Well and Lightless Chasm for more pits and guards."],
           ["Unwavering Vision", "Abyssal Army", "Darkness Rising", "Servants of the Well", "Subterranean Treasures",
            "Lightless Chasm", "Reactive Swarm"],
           _m(_CLEAR, ["Dunes", "Strand"]), ["vhpg_abyss", "planner"], threads="10 Abyss (Unwavering Vision)",
           choices={"Outside Entities": "Viridian Wildwood"}, fill=[["Outside Entities"]]),
         S("abyss_ritual", "Abyss and Ritual in Jungle Valley", "high",
           "Originator Jungle Valley scried from Crimson Temple, Searing Exarch influence: five Abyss and five Ritual "
           "threads, then the King's Audience sacrifice.",
           ["5 Abyss + 5 Ritual threads; aim for 70%+ Atlas Drops.", "Clear along the cracks, complete the Rituals.",
            "Use the sacrifice after the last altar."],
           ["Abyssal Army", "Servants of the Well", "Occult Devotion", "Exacting Tribute", "Blood Pact"],
           _m(_CLEAR, ["Jungle Valley"]), ["community"], niche=True, threads="5 Abyss + 5 Ritual",
           avoid=RITUAL_AVOID),
         S("abyss_jewels", "Corrupted Abyss Jewels", "mid",
           "Suffused with Darkness: Abyss Jewels can drop corrupted with 5-6 mods - a lottery for jewel crafters.",
           ["Abyss threads on any quick map.", "Check every Abyss Jewel (the price check shows the mod tiers).",
            "Awakened Depths for the depths bosses."],
           ["Suffused with Darkness", "Abyssal Army", "Awakened Depths", "Subterranean Treasures"],
           _m(_CLEAR, ["Strand"]), ["aoeah", "planner"], niche=True, threads="3-6 Abyss",
           choices={"Suffused with Darkness": "corrupted, 5-6 mods"}),
     ],
     "synergies": [{"with": "betrayal", "why": "Guides run Abyss threads on shaped Betrayal regions and the other way round - neither slows the other."},
                   {"with": "breach", "why": "Both add monsters along the path; a common fast-XP pairing on Strand."}]},

    {"id": "blight", "name": "Blight", "pattern": r"Blight",
     "strategies": [
         S("blight_threads", "Blight threads in maps", "start",
           "Blight encounters from threads in normal maps; 3 / 6 / 8 threads raise the chance of magic and rare lanes.",
           ["Start with one thread; Seismic and Chilling towers with Empowering.",
            "Build where lanes leave the pump area; Waste Pool's lanes are short.",
            "Sell Oils; keep Blighted Maps for later."],
           BLIGHT_CORE[:5] + ["Sinistral Threads"],
           _m(_CLEAR, ["Waste Pool"], tags={"linear": 1.0, "few_obstacles": 1.0}),
           ["vhpg_blight", "aoeah"], threads="1-8 Blight", choices={"Sinistral Threads": "Blight"}),
         S("blight_essence", "Blight and Essence", "mid",
           "Blight chests drop more Blighted Maps; essences fill the time while the pumps run.",
           ["Run Blighted Maps with your Oils.", "Essence monsters carry the highest tier.",
            "Shrine wheel with Acceleration Shrine."],
           BLIGHT_CORE[:4] + ["Repressed Emotion", "Ill Feeling", "Buried Feeling", "Path of Worship",
                              "Blended Realities", "Sinistral Threads"],
           _m(_CLEAR, ["Waste Pool"]), ["planner"],
           choices={"Repressed Emotion": "Zeal", "Ill Feeling": "Scorn", "Buried Feeling": "Contempt",
                    "Path of Worship": "Acceleration Shrine", "Blended Realities": "Shrine",
                    "Sinistral Threads": "Blight"}),
         S("blight_ritual", "Blight and Ritual", "mid",
           "The Blight base plus four Ritual altars with extra favour rerolls.",
           ["Same Blight base.", "Four altars, two extra rerolls (Flexible Dogma).", "Defer the dear offers."],
           BLIGHT_CORE[:4] + ["Occult Devotion", "Flexible Dogma", "Path of Worship", "Sinistral Threads"],
           _m(_CLEAR, ["Waste Pool", "City Square"]), ["planner"], avoid=RITUAL_AVOID,
           choices={"Path of Worship": "Acceleration Shrine", "Sinistral Threads": "Blight"}),
         S("blight_nightmare", "Waste Pool loot explosion", "mid",
           "Roll Waste Pool to 4-8 mods; the Blight outer ring adds packs - a freezing-tower ring holds the lanes.",
           ["A Chilling Tower ring anoint; a Freezing Tower per lane, Stunning where freeze-immune.",
            "Filter out 'cannot be stunned' and 'action speed cannot be reduced'.",
            "Needs all four Voidstones."],
           BLIGHT_CORE + ["Group Solidarity", "Deep Bloodlines", "Seeing Double"],
           _m(_CLEAR, ["Waste Pool"]), ["aoeah"], niche=True, avoid=["Path of Worship", "Supplication"]),
     ],
     "synergies": [{"with": "essence", "why": "A low-effort second reward while the pumps run."},
                   {"with": "ritual", "why": "Guides pair Blight with four Ritual altars and extra favour rerolls."}]},

    {"id": "delirium", "name": "Delirium", "pattern": r"Delirium|Delirious",
     "strategies": [
         S("delirium_mirror", "Delirium Mirror splinters", "mid",
           "T16 maps with a Mirror of Delirium (trade filter), Abyss threads and shrine packs fill the reward bars.",
           ["Buy uncorrupted, non-Shaper/Elder T16 maps with a Mirror; exalt to 6 mods.",
            "Take shrines, prioritise currency altars, complete the Abyss.",
            "Aim for 7 reward levels, then the boss; repeat in a Mirage."],
           ["That Which You Seek", "Descent Into Madness", "Drawn to Power", "Abyssal Army", "Darkness Rising"],
           _m(_CLEAR, ["Strand", "Waste Pool"], tags={"delirium_mirror": 2.5, "league_mechanics": 1.0}),
           ["mx_mirror", "vhpg_delirium"], threads="3 Abyss + 1 Breach + 1 Ritual",
           fill=[["Malignant Modifiers", "Multiplying Modifiers", "Mounting Modifiers", "Invasive Adversaries"]]),
         S("delirium_juiced", "Delirious maps with Abyss, Breach, Legion", "high",
           "Delirious maps packed with three monster-heavy mechanics: splinters scale with monsters killed in the fog.",
           ["Start from Delirium, add Abyss, Breach and Legion.", "Exarch influence.",
            "Track splinter value against map cost and loot time."],
           ["Divide and Conquer", "Blood Feud", "Outside Entities", "That Which You Seek", "Abyssal Army"],
           _m(_CLEAR, ["Strand", "Dunes"]), ["planner"],
           choices={"Outside Entities": "Mirage", "Divide and Conquer": "Unstable Breaches",
                    "Blood Feud": "Vaal army"}),
         S("delirium_decks", "100% Delirious Strand Stacked Decks", "mid",
           "Five Diviner's Delirium Orbs on an alched T16 Strand: clear for Stacked Decks (60-72 per map reported), "
           "a Mirage for a second pass.",
           ["Alch, five Diviner's Delirium Orbs, exalt to six mods.", "One Abyss + one Ritual thread + a cheap third.",
            "15+ maps an hour; skip nothing that drops decks."],
           ["Outside Entities", "Path of Worship", "Malignant Modifiers"],
           _m(_CLEAR, ["Strand"]), ["planner"], niche=True, threads="1 Abyss + 1 Ritual + 1 cheap",
           choices={"Outside Entities": "Mirage", "Path of Worship": "Covetous Shrine"}),
     ],
     "synergies": [{"with": "breach", "why": "Breach monsters inside the fog fill the bars fast."},
                   {"with": "abyss", "why": "Maxroll's mirror setup runs three Abyss threads - pits keep monsters coming."}]},

    {"id": "ritual", "name": "Ritual", "pattern": r"Ritual|Tribute",
     "strategies": [
         S("ritual_ten", "Ten-thread Ritual", "high",
           "Ten Ritual threads (Unwavering Vision): 60% more favours and three random thread modifiers per map.",
           ["T16 City Square or Dunes, six mods, pack size 30%+ (45% on Originator).",
            "Kill the boss first if an altar is on it (unique-monster tribute).",
            "Defer anything over ~10c and reroll; buy the deferred ones on the last altar."],
           RITUAL_CORE + ["Sacrificial Due", "Unwavering Vision", "Celestial Presence"],
           _m(_CLEAR, ["City Square", "Dunes", "Jungle Valley"]), ["mx_ritual", "vhpg_ritual", "community"],
           threads="8 Ritual + 2 (Unwavering Vision)", choices={"Celestial Presence": "Influenced Monsters"},
           avoid=RITUAL_AVOID),
         S("ritual_budget", "Three-thread Ritual", "start",
           "Three Ritual threads (20% more favours): a steady stream of omens, corpses and bubblegum currency.",
           ["Three threads, alch maps.", "Complete altars as you find them.", "Reroll once; defer the dear ones."],
           ["Occult Devotion", "Flexible Dogma", "Blood Pact"],
           _m(_CLEAR, ["City Square", "Jungle Valley"]), ["vhpg_ritual"], threads="3 Ritual", avoid=RITUAL_AVOID),
         S("ritual_vessel", "Blood-filled Vessels", "mid",
           "Sacrificial Due drops Vessels at the final altar; three Vessel slots at eight threads; Mirage repeats it.",
           ["Eight threads for three Vessel slots.", "Put Vessels on altars with unique monsters.",
            "Run any Mirage."],
           RITUAL_CORE + ["Sacrificial Due"] + MIRAGE,
           _m(_CLEAR, ["City Square"]), ["mx_ritual", "vhpg_ritual"], threads="8 Ritual",
           choices={"Outside Entities": "Mirage"}, avoid=RITUAL_AVOID),
     ],
     "synergies": [{"with": "blight", "why": "Guides pair Blight with four Ritual altars and extra favour rerolls."},
                   {"with": "harvest", "why": "Sacred Flora next to a Ritual grows seeds - more Lifeforce."}]},

    {"id": "ultimatum", "name": "Ultimatum", "pattern": r"Ultimatum|Inscribed|Catalyst",
     "strategies": [
         S("ultimatum_inscribed", "Inscribed Ultimatums and Catalysts", "mid",
           "Only take altars whose first reward is a Catalyst or Inscribed Ultimatum; Bound for Utzaal turns "
           "Catalysts into Inscribed.",
           ["T16 Jungle Valley (small, linear), Searing Exarch influence.",
            "Add a hard modifier each round; double down at 7-8.", "Take the loot on the last round unless you can kill the Trialmaster."],
           ["Controlled Chaos", "Bound for Utzaal", "Trialmaster's Boon", "Prove Yourself Worthy",
            "Ancient Machinations", "Renowned Fighter", "Explorer's Reliquary"],
           _m(_CLEAR, ["Jungle Valley"]), ["mx_ultimatum", "aoeah"], threads="6 Ultimatum (4 / 6 / 8 / 10 breakpoints)",
           choices={"Controlled Chaos": "Protect the Altar or Slaughter (Survive if you cannot)"},
           avoid=["Gruelling Gauntlet"]),
         S("ultimatum_alch", "Alch-and-go 2+2", "start",
           "Two Ultimatum threads plus two from Unwavering Vision: only Catalyst / Inscription altars, Mirage repeats.",
           ["2+2 threads at start, 4+2 mid, 6+2 geared.", "Skip everything but Catalyst / Inscription.",
            "Sell risky high-value Inscriptions."],
           ["Controlled Chaos", "Unwavering Vision", "Renowned Fighter"] + MIRAGE,
           _m(_CLEAR, ["Jungle Valley"]), ["aoeah"], threads="2 Ultimatum + 2", choices={"Outside Entities": "Mirage"},
           avoid=["Gruelling Gauntlet", "Trialmaster's Boon"]),
         S("ultimatum_survive", "Survive with Ruinous Wager", "mid",
           "Ruinous Wager halves Ultimatum damage (fail at 7 Ruin); currency rewards and 46% duplication.",
           ["Red maps; start at a thread count you can finish.", "Controlled Chaos on Survive.",
            "Merged Worlds on Ore Deposits for side income."],
           ["Trialmaster's Boon", "Controlled Chaos", "Ruinous Wager", "Prove Yourself Worthy", "Merged Worlds"],
           _m(_CLEAR, ["Jungle Valley"]), ["planner"], niche=True,
           choices={"Controlled Chaos": "Survive", "Trialmaster's Boon": "Currency", "Merged Worlds": "Ore Deposits"},
           avoid=["Gruelling Gauntlet"]),
     ],
     "synergies": [{"with": "mercenaries", "why": "Guides keep the Mercenary nodes - Infamous mercenaries drop Divines alongside."},
                   {"with": "mirage", "why": "A Mirage runs the Ultimatum again."}]},

    {"id": "legion", "name": "Legion", "pattern": r"\bLegion|Timeless|Splinter",
     "strategies": [
         S("legion_shrines", "Legion with Shrines", "mid",
           "Ten Legion threads; Acceleration Shrine helps break the frozen army before the timer ends.",
           ["Unwavering Vision for ten threads.", "Blood Feud on the army you sell (Maraketh in the guides).",
            "Grab a shrine before stepping into the monolith."],
           ["Unwavering Vision", "Blood Feud", "Extra Provisions", "Chain of Command", "Spoils of War",
            "Leader of Men", "Path of Worship", "Blended Realities"],
           _m(_OPEN, ["Dunes", "Jungle Valley"]), ["planner", "vhpg_legion"], threads="10 Legion",
           choices={"Blood Feud": "Maraketh", "Path of Worship": "Acceleration Shrine", "Blended Realities": "Shrine"}),
         S("legion_budget", "Three-thread Legion", "start",
           "Three threads give one extra encounter; Prolonged Struggle helps weaker clears.",
           ["3 threads (6 balanced, 8 high).", "Avoid narrow indoor maps.", "Sell splinters; Emblems later."],
           ["Extra Provisions", "Prolonged Struggle", "Spoils of War", "Leader of Men"],
           _m(_OPEN, ["Dunes", "Jungle Valley"]), ["vhpg_legion"], threads="3 Legion"),
         S("legion_mirage", "Legion with Mirage", "high",
           "Chest rewards spread to released monsters; the Mirage passes over the map again.",
           ["Ten threads, Mirage chance nodes.", "Break the army, then run the Mirage.",
            "Monsters get 50% more life per extra reward - bring damage."],
           ["Unwavering Vision", "Blood Feud", "Battle-Tested", "Spoils of War"] + MIRAGE,
           _m(_OPEN, ["Dunes"]), ["planner"], threads="10 Legion",
           choices={"Outside Entities": "Mirage", "Blood Feud": "Maraketh"}),
         S("legion_emblems", "Generals and Emblems", "mid",
           "Leader of Men: both Generals, more splinters - for Emblems / Domain of Timeless Conflict.",
           ["Blood Feud on the faction whose jewels you want.", "100 splinters = one Emblem.",
            "Selling Emblems is often as good as running the Domain."],
           ["Leader of Men", "Blood Feud", "Chain of Command"],
           _m(_OPEN, ["Dunes"]), ["vhpg_legion"], niche=True),
     ],
     "synergies": [{"with": "shrine", "why": "Shrine buffs speed up breaking the army inside the timer."},
                   {"with": "mirage", "why": "Mirage lets Legion's chest rewards spread to released monsters."}]},

    {"id": "strongbox", "name": "Strongbox", "pattern": r"Strongbox",
     "strategies": [
         S("strongbox_mirage", "Strongboxes with Mirage", "mid",
           "Reopenable strongboxes, Arcanist's / Artisan's types, Exarch altars; any Mirage runs them again.",
           ["Open boxes as you clear.", "Run every Mirage.", "Searing Exarch influence."],
           ["Augured Cache", "Merged Worlds", "Twice Tempted", "Secret Compartments", "Fortune Seeker",
            "Tamper-Proof"] + MIRAGE,
           _m(_CLEAR), ["planner"], choices={"Augured Cache": "Arcanist's / Artisan's", "Merged Worlds": "Strongbox",
                                             "Outside Entities": "Mirage"}),
         S("strongbox_divine", "Diviner's boxes", "start",
           "Augured Cache on Diviner's: card strongboxes on cheap maps, cards sell or stack toward rewards.",
           ["Alch maps.", "Open every Diviner's strongbox.", "Pair with a card-pool map (Div cards tab)."],
           ["Augured Cache", "Twice Tempted", "Fortune Seeker", "Security Measures"],
           _m(_CLEAR, cards=1.0), ["planner"], niche=True, choices={"Augured Cache": "Diviner's"}),
         S("strongbox_apparatus", "Empyrean Apparatus", "high",
           "Explorer's Reliquary replaces T16 strongboxes with the Empyrean Apparatus; Hidden Horrors adds packs.",
           ["T16 maps only.", "Rare boxes (Tamper-Proof) with stronger mods (Security Measures).",
            "Unique boxes from Exotic Repositories."],
           ["Explorer's Reliquary", "Tamper-Proof", "Security Measures", "Hidden Horrors", "Exotic Repositories",
            "Twice Tempted"],
           _m(_CLEAR), ["mx_ultimatum", "planner"], niche=True),
     ],
     "synergies": [{"with": "mirage", "why": "A Mirage opens the boxes a second time."},
                   {"with": "ore", "why": "Settlers guides pair strongboxes with ore - both are found on the way, no threads."}]},

    {"id": "shrine", "name": "Shrines", "pattern": r"Shrine",
     "strategies": [
         S("shrine_free", "Free shrines, zero map cost", "start",
           "The guides' 66-point base: three map clusters, the shrine wheel (about five shrines a map) and Path of Worship.",
           ["Head south, take the three map clusters first.", "Shrine wheel plus Blended Realities on shrines.",
            "Acceleration Shrine with Path of Worship."],
           SHRINES + ["Blended Realities"],
           _m(_CLEAR), ["aoeah", "planner"], choices={"Path of Worship": "Acceleration Shrine",
                                                       "Blended Realities": "Shrine"},
           avoid=["False Prophets"]),
         S("shrine_xp", "Shrine XP", "start",
           "All shrine nodes for speed, monster density everywhere, one point each in Expedition and Incursion.",
           ["Take every shrine node except Ghostflame Communion.", "Run 8-mod maps if you can.",
            "Omen of Amelioration cuts the death penalty."],
           SHRINES + ["Beckoning Horror", "False Prophets"],
           _m(_CLEAR), ["xp", "planner"], choices={"Path of Worship": "Acceleration Shrine"}),
         S("shrine_gloom", "Gloom Shrine XP with Abyss and Breach", "mid",
           "Dense Strand for level 100: Gloom Shrine, Abyss and Breach threads, Demonic Evocators.",
           ["Strand rolled to what the build handles.", "Abyss and Breach threads.", "Gloom Shrine via Path of Worship."],
           ["Path of Worship", "Outside Entities", "Suffused with Darkness", "Divide and Conquer"],
           _m(_CLEAR, ["Strand"]), ["planner"], niche=True, threads="Abyss + Breach",
           choices={"Path of Worship": "Gloom Shrine", "Outside Entities": "Demonic Evocator",
                    "Divide and Conquer": "Unstable Breaches"}),
     ],
     "synergies": [{"with": "legion", "why": "Acceleration shrines speed up breaking Legion's army."},
                   {"with": "essence", "why": "The shrine base is where the Essence guides start."}]},

    {"id": "eldritch", "name": "Eldritch altars", "pattern": r"Eldritch|Searing Exarch|Eater of Worlds",
     "strategies": [
         S("altars_exarch", "Red altars (Searing Exarch)", "mid",
           "Exarch altars with an extra upside (Wrath of the Cosmos doubles the downside), Eldritch Ember duplication.",
           ["Alch-and-go; pick altars with currency / map-drop upsides.", "Prefix-scaled maps (Malignant Modifiers).",
            "Shrine wheel on the side."],
           ["Wrath of the Cosmos", "The Light of Dawn", "Word of the Exarch", "Baptised by Fire",
            "Celestial Presence", "Path of Worship", "Blended Realities"],
           _m(_CLEAR), ["planner", "wiki"], choices={"Path of Worship": "Acceleration Shrine",
                                                      "Blended Realities": "Shrine",
                                                      "Malignant Modifiers": "Prefixes"}),
         S("altars_eater", "Eater of Worlds altars", "mid",
           "Eater altars with stronger upsides and an extra downside; Currency Duplication altars pay for Expedition / "
           "Legion juicing.",
           ["Pick currency-duplication upsides.", "Pair with a monster-heavy mechanic.",
            "Ichor duplicates with Rampant Growth."],
           ["Eldritch Gaze", "The Shadow of Hunger", "Rampant Growth", "Etched by Acid", "Celestial Presence"],
           _m(_CLEAR), ["mx_expedition", "wiki"]),
     ],
     "synergies": [{"with": "expedition", "why": "Maxroll's Big Boom runs Eater influence for Currency Duplication altars."},
                   {"with": "ritual", "why": "Ritual guides prefer Exarch influence for the influenced-monster altars."}]},

    {"id": "betrayal", "name": "Betrayal", "pattern": r"Syndicate|Betrayal|Safehouse|Veiled",
     "strategies": [
         S("betrayal_abyss", "Betrayal and Abyss regions", "start",
           "Betrayal threads on shaped Abyss regions and Abyss threads on shaped Betrayal; Mirage on top.",
           ["Rush Voidstones first.", "Clear each shaped region, then respawn it from the atlas centre.",
            "Scale from 1-2 threads to 6-8."],
           ["Hidden Flank", "Hard Bargain", "Secrets Unveiled", "Head of the Snake", "Coercive Interrogation",
            "Amplified Artefacts", "Suffused with Darkness", "Servants of the Well"] + MIRAGE[:2],
           _m(_CLEAR), ["aoeah"], threads="Betrayal + Abyss", choices={"Outside Entities": "Mirage"}),
         S("betrayal_safehouse", "Safehouse rushing", "mid",
           "Coercive Interrogation can open a Safehouse anomaly in level 83+ maps; keep members' ranks.",
           ["Interrogate in T16 maps.", "Unconditional Release keeps ranks; Enduring Legacy raises them.",
            "Run the Safehouse when the board is set."],
           ["Coercive Interrogation", "Head of the Snake", "Unconditional Release", "Enduring Legacy"],
           _m(_CLEAR), ["maxroll", "aoeah"]),
         S("betrayal_veiled", "Veiled items and Allflames", "mid",
           "Secrets Unveiled: double-veiled items or Allflames from veiled drops - for crafters.",
           ["Hard Bargain for more item bargains.", "Leaders drop an extra veiled item.",
            "Unveil at Jun or sell."],
           ["Secrets Unveiled", "Hard Bargain", "Head of the Snake", "Hidden Flank"],
           _m(_CLEAR), ["aoeah"], niche=True, choices={"Secrets Unveiled": "Double-Veiled or Allflames"}),
     ],
     "synergies": [{"with": "abyss", "why": "Opposite threads on each other's shaped regions."},
                   {"with": "mirage", "why": "Guides take the Mirage nodes on the Betrayal tree."}]},

    {"id": "incursion", "name": "Incursion", "pattern": r"Incursion|Architect|Temple",
     "strategies": [
         S("incursion_temple", "Temple flipping", "start",
           "One Incursion thread per map; Power Struggle jumps rooms a tier; sell a built temple about every four maps.",
           ["Prioritise Locus of Corruption, Doryani's Institute, Cradle of Creation.",
            "Map mods do not change the temple's value.", "Incursion does not work with Mirage."],
           ["Power Struggle", "Artefacts of the Vaal", "Passage of Time"],
           _m(_CLEAR), ["aoeah"], threads="1 Incursion",
           choices={"Power Struggle": "non-resident Architects"}),
         S("incursion_ten", "Ten-thread Incursion", "high",
           "Four incursions per map, bigger packs, all monsters magic+ in a third of them.",
           ["Ten threads with Unwavering Vision.", "Time Dilation halves time from kills but +25% pack size.",
            "Monster-heavy maps."],
           ["Unwavering Vision", "Time Dilation", "Artefacts of the Vaal", "Military Reserves", "Soldiers of Yore",
            "Outside Entities"],
           _m(_CLEAR), ["planner"], threads="10 Incursion",
           choices={"Time Dilation": "halved (bigger packs)", "Outside Entities": "Viridian Wildwood"}),
     ],
     "synergies": [{"with": "bosses", "why": "Guides add Destructive Play once the temple setup runs."},
                   {"with": "shrine", "why": "The temple strategy sits on the shared shrine base tree."}]},

    {"id": "expedition", "name": "Expedition", "pattern": r"Expedition|Explosive|Logbook|Remnant|Artifact",
     "strategies": [
         S("expedition_boom", "Big Boom Expedition", "high",
           "Extreme Archaeology: one explosive, 200% radius - every remnant on every monster. Ten Expedition threads.",
           ["T16 Dunes, full clear with altars first.", "One explosive at the centre, offset to catch runic monsters.",
            "Needs a strong DoT or burst build."],
           ["Extreme Archaeology", "Celestial Presence", "Runic Distortion", "Nothing Ventured, Nothing Gained",
            "Unwavering Vision", "Multiplying Modifiers"],
           _m(_OPEN, ["Dunes"]), ["mx_expedition"], threads="10 Expedition",
           choices={"Celestial Presence": "Players"}, avoid=["Shaping the Valleys"]),
         S("expedition_logbook", "Logbooks and artifacts", "start",
           "One to six threads; runic monsters drop Logbooks, vendor currency for Tujen / Dannig / Rog / Gwennen.",
           ["1 thread at start, 3-6 mid, 8 high.", "Activate valuable remnants early in the chain.",
            "Sell Logbooks or run them for the bosses."],
           ["Dead and Buried", "What Lies Beneath", "Ancient Writings", "Distinguished Demolitionist",
            "Untold Riches", "Kalguuran Companionship", "Controlled Detonation"],
           _m(_OPEN, ["Dunes"]), ["vhpg_expedition"], threads="1-8 Expedition"),
     ],
     "synergies": [{"with": "eldritch", "why": "Eater of Worlds altars with Currency Duplication on the boom."}]},

    {"id": "mercenaries", "name": "Mercenaries", "pattern": r"Mercenar",
     "strategies": [
         S("merc_fast", "Fast mercenaries in low maps", "start",
           "Minor Fiefdoms: cheap simple maps, look at each Mercenary's gear and rucksack, duel if worth it.",
           ["Cheap simple maps (Mesa).", "Inspect gear and rucksack first.", "Move on - encounters are not guaranteed."],
           ["Minor Fiefdoms", "Merged Worlds", "Loot and Pillage"],
           _m(_CLEAR, ["Mesa"]), ["vhpg_mercs"], choices={"Merged Worlds": "Mercenary"}),
         S("merc_infamous", "Infamous mercenaries", "high",
           "Renowned Fighter: Infamous mercenaries with at least three uniques; T16 maps with more modifiers.",
           ["Properly rolled T16 maps.", "Inspect Infamous gear before picking the reward.",
            "Warrants record one for a rematch - use or sell (Live tab > Warrants)."],
           ["Renowned Fighter", "Minor Fiefdoms", "High Stakes", "House Supremacy", "Contract Killers",
            "Trarthan Policy"],
           _m(_CLEAR), ["vhpg_mercs", "community"]),
         S("merc_rucksack", "Rucksack farming", "mid",
           "Loot and Pillage: full rucksacks, 10% chance a mercenary drops all its items; Stacked Odds brings two more.",
           ["Frequency first (Minor Fiefdoms).", "Stacked Odds for two wild mercenaries each.",
            "Kill rather than hire when the gear sells."],
           ["Loot and Pillage", "Stacked Odds", "Minor Fiefdoms"],
           _m(_CLEAR), ["vhpg_mercs"], niche=True),
     ],
     "synergies": [{"with": "ultimatum", "why": "Ultimatum guides keep Renowned Fighter for Divine-dropping mercenaries."},
                   {"with": "breach", "why": "A cheap community tree pairs Breach Hives with the rucksack nodes."}]},

    {"id": "ore", "name": "Ore Deposits", "pattern": r"Ore Deposit|Bismuth|Orichalcum|Crimson Iron|Petrified Amber|Verisium",
     "strategies": [
         S("ore_gold", "Petrified Amber gold", "start",
           "Amber Blood duplicates gold while active; compact maps keep the deposits on your route.",
           ["Alch-and-go T6-16.", "Mine amber, then clear with the buff.", "Ship medium loads (800k-1M)."],
           ["Amber Infusion", "Prospector's Luck", "Yield Upon Yield", "Fortune's Favour", "Mineral Influence"],
           _m(_CLEAR), ["vhpg_settlers"]),
         S("ore_shipments", "Verisium and Bismuth shipments", "mid",
           "Bismuth and Verisium for shipments; Verisium doubles its XP / dust buff to 60 s.",
           ["T16 rare maps.", "Breach or strongboxes on the side.", "Ships run while you map."],
           ["Verisium Infusion", "Bismuth Infusion", "Metamorphic Refinement", "Lost in Transit", "Prospector's Luck",
            "Yield Upon Yield"],
           _m(_CLEAR), ["vhpg_settlers"]),
     ],
     "synergies": [{"with": "strongbox", "why": "Both are found on the way; Settlers guides add strongboxes."},
                   {"with": "bosses", "why": "Boss rushers stop for ore and Lost Shipments on the way."}]},

    {"id": "mirage", "name": "Mirage", "pattern": r"Mirage",
     "strategies": [
         S("mirage_second", "Mirage as a second pass", "mid",
           "Any mechanic in the map can repeat inside a Mirage; stack the three Mirage chance notables.",
           ["Outside Entities on Mirage.", "Pick a mechanic that pays per encounter (Legion, Strongbox, Ritual).",
            "Enter the Mirage after the first pass."],
           MIRAGE + ["Blended Realities"],
           _m(_CLEAR), ["planner", "aoeah"], choices={"Outside Entities": "Mirage"}),
     ],
     "synergies": [{"with": "legion", "why": "Legion rewards spread inside the Mirage."},
                   {"with": "strongbox", "why": "Strongboxes open again in the Mirage."}]},

    {"id": "wildwood", "name": "Viridian Wildwood", "pattern": r"Viridian Wildwood|Wildwood|Wisp",
     "strategies": [
         S("mirage_wildwood", "Viridian Wildwood", "mid",
           "The Wildwood notables on Viridian Wildwood: Blight / Abyss trees take it as their Outside Entities pick.",
           ["Outside Entities on Viridian Wildwood.", "Wisps empower monsters - more loot, more danger.",
            "Thorough Exploration empowers the boss when the map is cleared."],
           ["Mystical Woods", "Twilit Hollow", "Merged Worlds", "Outside Entities"],
           _m(_OPEN), ["planner"], niche=True, choices={"Outside Entities": "Viridian Wildwood"}),
     ],
     "synergies": [{"with": "blight", "why": "Blight trees take Viridian Wildwood as their Outside Entities pick."},
                   {"with": "abyss", "why": "Abyss trees take it as their Outside Entities pick too."}]},

    {"id": "bosses", "name": "Map bosses", "pattern": r"Map Boss|Maven|Witness",
     "strategies": [
         S("boss_rush", "Boss rush", "start",
           "Maps whose boss is quick to reach and easy; skip the clear, take the boss drops and Maven witnesses.",
           ["Boss-rushable maps with an easy boss.", "Kill the boss and leave.",
            "Maven witnessing for Invitations."],
           ["Remnants of the Past", "Conquered Conquerors", "Vivid Memories", "Affluent Parasites"],
           _m(_BOSS, ["City Square", "Jungle Valley", "Dunes"]), ["maxroll", "aoeah", "community"]),
         S("boss_grim", "Grim Fates on Conqueror maps", "high",
           "Maven-witnessed six-mod Conqueror maps with three Coven Fates on the boss; Destructive Play adds 1-3 bosses.",
           ["Collect three Fates to empower the boss; leave thread slots empty.",
            "Leave few monsters so Destructive Play summons more.", "Run anomalies (except Planned Heist)."],
           ["Destructive Play", "The Most Toys", "Conquered Conquerors", "Remnants of the Past", "Affluent Parasites"],
           _m(_BOSS), ["community", "wiki"]),
         S("boss_nightmare", "Nightmare Catarina rush", "high",
           "Nightmare maps with Exarch influence straight to Catarina for Devouring / Blazing fragments.",
           ["Buy maps with mods you can take.", "Go straight to Catarina; skip Grim Fates if close.",
            "Stop for ore or Lost Shipments."],
           ["Malignant Modifiers", "Merged Worlds", "Vivid Memories"],
           _m(_BOSS), ["planner"], niche=True, choices={"Merged Worlds": "Ore Deposits"}),
         S("boss_ziggurat", "Ziggurat and Scholar's Vault", "mid",
           "Ziggurat rush to Catarina; three cheap thread types for Multiplying Modifiers; Scholar's Vault after.",
           ["85%+ Atlas Drops rolls, no no-regen.", "Kill packs on the way, grab shrines.",
            "Open the Scholar's Vault after completion (about half the maps)."],
           ["Multiplying Modifiers", "Path of Worship", "Minor Fiefdoms", "Malignant Modifiers"],
           _m(_BOSS), ["community"], niche=True, threads="Ritual + Expedition + Ultimatum (cheap)",
           choices={"Path of Worship": "Acceleration Shrine", "Malignant Modifiers": "Prefixes"}),
     ],
     "synergies": [{"with": "divination", "why": "Fate Bespoken moves the map's card drops onto its boss."},
                   {"with": "ore", "why": "Boss rushers stop for ore on the way."}]},

    {"id": "divination", "name": "Divination cards", "pattern": r"Divination|Stacked Deck",
     "strategies": [
         S("div_pool", "Card-pool maps", "start",
           "Maps whose own card pool is worth the most (Div cards tab), with the Divination-Touched pack notable.",
           ["Pick from the Div cards tab's By map list.", "Haruspicy adds four card packs.",
            "Diviner's strongboxes on the side."],
           ["Haruspicy", "Altered Prophecy", "Augured Cache"],
           _m(_CLEAR, cards=1.5), ["dagon", "aoeah"], choices={"Augured Cache": "Diviner's"}),
         S("div_boss", "Fate Bespoken boss runs", "mid",
           "Cards are stolen by the final boss, which drops them with 30% duplication - rush maps with good pools.",
           ["Boss-rushable maps with a valuable pool.", "The boss grows stronger per stolen card.",
            "Scrying Orbs from Altered Prophecy."],
           ["Fate Bespoken", "Haruspicy", "Altered Prophecy"],
           _m(_BOSS, cards=1.2), ["dagon"]),
         S("div_jun", "Jun scry to City Square", "mid",
           "Scry City Square with the Nurse or Doctor pool; Jun's Syndicate on the side.",
           ["Scry City Square.", "Card packs and Diviner's boxes.", "Betrayal on the side."],
           ["Haruspicy", "Fate Bespoken", "Head of the Snake"],
           _m(_BOSS, ["City Square"], cards=1.0), ["community"], niche=True),
     ],
     "synergies": [{"with": "bosses", "why": "Fate Bespoken makes the boss carry the cards."},
                   {"with": "strongbox", "why": "Diviner's strongboxes add cards on the way."}]},

    {"id": "rares", "name": "Rare monsters", "pattern": r"Rare Monster",
     "strategies": [
         S("rares_stack", "Rare monster stacking", "mid",
           "Duplicated and mirrored rares plus an extra modifier each - currency and threads from rares.",
           ["Roll rare-monster mods.", "Amplified Artefacts: rares drop threads per modifier.",
            "Imperfect Reflections adds three mirrored packs."],
           ["Seeing Double", "Imperfect Reflections", "Anomie", "Amplified Artefacts", "Group Solidarity"],
           _m(_CLEAR), ["maxroll", "aoeah"]),
     ],
     "synergies": [{"with": "essence", "why": "Calcified essence setups take the rare-monster nodes."},
                   {"with": "exiles", "why": "Rogue Exiles count as rares and drop uniques."}]},

    {"id": "exiles", "name": "Rogue Exiles", "pattern": r"Rogue Exile",
     "strategies": [
         S("exiles_uniques", "Rogue Exiles for uniques", "start",
           "Up to 610% Rogue Exile chance, Ruckus for twenty more, extra rewards - self-found gearing.",
           ["Merged Worlds on Rogue Exiles.", "Ruckus: 8% chance of twenty exiles.",
            "Rogue Trader for extra rewards (they get more life)."],
           ["Unexpected Stranger", "Ruckus", "Rogue Trader", "Merged Worlds", "Arch Enemy"],
           _m(_CLEAR), ["aoeah", "wiki"], niche=True, choices={"Merged Worlds": "Rogue Exile"}),
     ],
     "synergies": [{"with": "essence", "why": "Supernatural Genesis turns exiles into essence carriers."}]},

    {"id": "bestiary", "name": "Bestiary", "pattern": r"Beast",
     "strategies": [
         S("bestiary_red", "Red beasts", "mid",
           "Red-beast nodes for Bestiary crafting beasts; Bonded for Life copies captures.",
           ["Hunting Grounds on the region whose beasts sell.", "Herd Mentality upgrades yellow to red.",
            "Bonded for Life: 20% copies."],
           ["Hunting Grounds", "Herd Mentality", "Bonded for Life", "Endangered Species", "Nose-to-Tail"],
           _m(_CLEAR), ["maxroll", "wiki"], niche=True),
     ],
     "synergies": [{"with": "essence", "why": "Calcified essence setups run a Bestiary thread."}]},

    {"id": "sustain", "name": "Map sustain", "pattern": r"Maps found|tier higher|additional Map",
     "strategies": [
         S("sustain_shaping", "Early Shaping route", "start",
           "The first points: the three map clusters (up to 70% for a map one tier higher), then shrines.",
           ["Shaping the Mountains, Skies and World.", "Kirac's missions and the 3-to-1 vendor recipe.",
            "Voidstones and the atlas centre next."],
           FOUNDATION + ["Path of Worship", "Supplication"],
           _m(_CLEAR), ["aoeah", "planner", "wiki"], choices={"Path of Worship": "Acceleration Shrine"}),
         S("sustain_maven", "Maven progression", "start",
           "Toward Voidstones: Destructive Play bossing with Maven witnesses and guardian map drops.",
           ["T14-16 maps, Guardian maps for Shaper / Elder.", "Maven invitations.",
            "Stop once Voidstones and T16 sustain are secured."],
           ["Destructive Play", "The Most Toys", "Affluent Parasites", "Remnants of the Past"],
           _m(_BOSS), ["community", "wiki"]),
     ],
     "synergies": [{"with": "shrine", "why": "Every guide's base tree pairs the map clusters with the shrine wheel."},
                   {"with": "bosses", "why": "Boss drops (guardian, conqueror maps) feed progression."}]},
]

BY_ID = {m["id"]: m for m in MECHANICS}
# what a mechanic's name is in a strategy's option picks ("Outside Entities": "Mirage")
CHOICE_NAMES = {"mirage": ("Mirage",), "wildwood": ("Viridian Wildwood",)}
STRATEGIES = {s["id"]: dict(s, mechanic=m["id"]) for m in MECHANICS for s in m["strategies"]}

def related(mid):
    """Strategies of other mechanics that also use this one: they pick it on a notable with options
    (CHOICE_NAMES) or say so in their name."""
    names = CHOICE_NAMES.get(mid, ())
    me = BY_ID.get(mid, {}).get("name", "")
    out = []
    for sid, st in STRATEGIES.items():
        if st["mechanic"] == mid:
            continue
        picks = set((st.get("choices") or {}).values())
        if any(n in picks for n in names) or (me and me.lower() in st["name"].lower()):
            out.append(st)
    return out


# Which maps a strategy runs, where its own text says so: (lowest tier, highest tier, special map key or "").
# Everything else is a T16 strategy. Special keys are gameicons.SPECIAL_MAPS'.
MAP_TIERS = {
    "essence_yellow": (6, 7, ""),           # "Scoured tier 6-7 Strand"
    "ultimatum_survive": (11, 16, ""),      # "Red maps"
    "ore_gold": (6, 16, ""),                # "Alch-and-go T6-16"
    "merc_fast": (1, 16, ""),               # "cheap simple maps", any tier
    "sustain_shaping": (1, 16, ""),         # the climb from white maps
    "sustain_maven": (14, 16, "guardian"),  # "T14-16 maps, Guardian maps"
    "boss_nightmare": (16, 16, "nightmare"),
    "blight_essence": (16, 16, "blighted"),  # "Run Blighted Maps"
}


def map_tiers(strategy):
    """-> {"lo", "hi", "special", "label"} for a strategy (dict or id)."""
    sid = strategy if isinstance(strategy, str) else (strategy or {}).get("id")
    lo, hi, special = MAP_TIERS.get(sid, (16, 16, ""))
    label = f"T{lo}" if lo == hi else "any tier" if (lo, hi) == (1, 16) else f"T{lo}-{hi}"
    if special:
        label = {"nightmare": "Nightmare maps", "guardian": f"{label} + Guardian maps",
                 "blighted": "Blighted maps"}.get(special, label)
    return {"lo": lo, "hi": hi, "special": special, "label": label}
_TREES = {}


def tree_for(strategy, tree=None):
    """The complete atlas tree for a strategy (set of node ids, start included), cached."""
    tree = tree or AT.load()
    key = (strategy["id"], id(tree))
    if key not in _TREES:
        mech = BY_ID.get(strategy.get("mechanic")) or {}
        fill = [FOUNDATION] + [list(g) for g in strategy.get("fill") or ()]
        if mech.get("pattern"):
            fill.append(mech["pattern"])
        fill.append(GENERIC)
        core = {n.lower() for n in strategy["nodes"]}
        avoid = [a for a in list(strategy.get("avoid") or ()) + ALWAYS_AVOID if a.lower() not in core]
        _TREES[key] = AT.plan(tree, strategy["nodes"], fill, avoid, small=mech.get("pattern"))
    return set(_TREES[key])


def choices_for(strategy, alloc, tree=None):
    """{node name: option} for the allocated notables that have options: the guide's pick, else the one option whose
    text names the strategy's mechanic (e.g. Blended Realities -> Sacred Flora on a Harvest tree)."""
    import re
    tree = tree or AT.load()
    out = dict(strategy.get("choices") or {})
    mech = BY_ID.get(strategy.get("mechanic")) or {}
    rx = re.compile(mech["pattern"], re.I) if mech.get("pattern") else None
    for i in alloc:
        n = tree["nodes"].get(i)
        if not n or n["k"] == "s" or n["n"] in out:
            continue
        opts = [s[len("Option: "):] for s in n["s"] if s.startswith("Option: ")]
        hit = [o for o in opts if rx and rx.search(o)]
        if opts and len(hit) == 1:
            out[n["n"]] = re.sub(r"^Your Maps (?:have )?|\s*in your Maps", "", hit[0])[:70]
    return out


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
    """Which strategies rate this map highest (for the Maps view's detail): named-in-guides first, then by score."""
    out = []
    for st in STRATEGIES.values():
        s, _ = score_map(m, st.get("maps") or {})
        out.append((s, st["id"], st))
    out.sort(key=lambda x: (-x[0], x[1]))
    return [st for _, _, st in out[:top]]


def niche():
    """Every niche strategy, for the Atlas tab's Niche chip."""
    return [s for s in STRATEGIES.values() if s.get("niche")]
