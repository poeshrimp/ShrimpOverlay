# Shrimp Overlay - Path of Exile 1 price checker

Hover an item in the game, press **Ctrl+D**, and Shrimp Overlay prices it on the official trade site and poe.ninja -
right next to your cursor, without taking focus from the game. Free, local, no accounts.

## Install
1. Download **`ShrimpOverlay-Setup-<version>.exe`** from the [Releases](https://github.com/poeshrimp/ShrimpOverlay/releases) page.
2. Run it. It installs for your Windows user only (no administrator prompt). Optional: desktop shortcut, start with Windows,
   and "always run as administrator" (only needed if the game itself runs as administrator).

**Updates install themselves.** Every time the tool starts it asks GitHub for a newer release; if there is one it downloads it,
checks its SHA-256, installs it and restarts - a few seconds, settings and history kept. Updates that appear while it is running
show as **"Update x.y.z"** in the footer. Both can be turned off in Settings > Updates.

## Hotkeys
| Key | What |
|---|---|
| **Ctrl+D** | Price check. Opens next to the item and **closes when you move the mouse away** from the item and the window; once you have moved into the window it closes when you leave it. Hold Ctrl to keep it, or click "pin" in the footer. |
| **Ctrl+Alt+D** | Price check in a **locked window** that stays until Esc - for tweaking filters. Also shows tiers and roll ranges. |
| **Alt+D** | **Quick price**: a small bubble beside the cursor with the item's price and how many are listed (poe.ninja's figure while the trade search runs). No window; it goes when you move away. Click it for the full window with the same check. |
| **Alt+W** / **Alt+G** | Open the hovered item on the **wiki** / **poedb**. |
| **F5** | Go to your **hideout** (types `/hideout` into the game chat; only while the game window is in front). |
| F6 / F4 / F8 / Esc / Ctrl+Shift+Q | trade search / show-hide / refresh data / hide / quit |
| *your own* | **Chat macros**: any chat command on a hotkey (`/dnd`, `/kingsmarch`, `/invite {last}` ...). `{last}` is whoever whispered you last. One command per key, as the game's rules require. Settings > Chat macros. |

All keys can be changed in Settings. The game has to share the clipboard with Windows (a normal PC client); cloud-gaming
clients that do not forward the clipboard cannot be read.

## What it prices
Everything the game can copy: rare, magic, normal and unique gear, jewellery, jewels (cluster, abyss, timeless, Watcher's Eye),
flasks, tinctures, gems (level, quality, transfigured, Vaal, corrupted), currency, fragments, Threads, divination cards, maps
(tier, blighted), essences, fossils, oils, heist contracts / blueprints and logbooks (area level) - with links, corruption
(twice corrupted too), influences, Searing Exarch / Eater of Worlds, fractured / synthesised, Foulborn, anoints, implicit /
crafted / enchant modifiers, item level, quality and stack size.

Each kind of item starts with the filters that decide its price:
* **Rares / magic**: top-tier modifiers and combined totals; on a weapon its DPS (the local damage, speed and crit lines
  are already inside it). **White bases**: the exact base with its item level and links, no modifiers.
* **Uniques**: the lines that roll, each on its own (lines that are the same on every copy are listed but not ticked).
* **Cluster jewels**: the enchant, passive count (fewer is better), jewel sockets and the notables.
* **Timeless jewels**: the exact seed and its conqueror. **Watcher's Eye**: its aura modifiers.
* **Maps**: tier, not blighted (plain white / magic maps go to the bulk exchange). **Logbooks / contracts**: area level.
* **Gems**: level, quality, uncorrupted unless the gem is; transfigured gems are their own item.

## How a price is decided
* **Uniques** are searched by name with every modifier you leave ticked (a roll is a minimum, 10% below the item's).
* **Everything else** is searched by *item category* with the "non-unique" rarity plus every ticked modifier. **Exact base** pins the base type. Magic items start with all their modifiers ticked.
* **Combined stats**: resistances, attributes, life and mana (Strength / Intelligence included), energy shield, speed, crit, damage
  types, regeneration and leech are added up into the trade site's totals, so any item with the same total matches. The single
  modifiers stay listed ("in total") with their tier.
* **Tiers and rolls**: the game copies each modifier's tier and the range that tier rolls in. Every row shows them
  (`T2 "of the Panther" 38-42`) with where the roll sits in that range (`75%`, `perfect`). On rares the tier 1-2
  modifiers are ticked by default (a combined total that holds one is ticked instead); a unique's minimum stays inside
  its own range (the roll minus 10% of the range; a perfect roll searches for perfect ones).
* **Open affixes**: a rare or magic item that can still be changed shows how many prefix / suffix slots are free
  (from the copied text). Unticked; tick it when room for a bench craft is what makes the item worth more.
* A modifier also matches its stronger forms: an explicit mod accepts a fractured copy, a crafted mod an explicit one (badge `EXP+`;
  click it to search one form only).
* **One listing per seller** (on by default) so a single price-fixer cannot fill the cheapest rows; optional "only listings newer than".
* A ticked modifier is **never dropped behind your back**. With no exact matches the same modifiers are searched with 20% lower rolls
  (labelled); a line under the listings always says what was searched. Fewer than 3 matches is flagged as a guess.
* **Click a seller** to see the item they listed: name, base, item level, sockets, influences and every modifier, with a ✓ on the
  modifiers your ticked filters searched for - so you can see why it costs what it costs.
* **How fast it sells**: under the listings, the market's pace from the listing ages ("fast market: 7 of the 10
  cheapest listed in the last day") and, when you check the same thing again, how many of last time's listings are
  gone and at what prices. A cheap listing far under the next ones that is old or from an away seller is marked
  **bait?** with the reason. All from your own searches - no extra requests. Modifier tiers show as **T1 / T4** pills.
* **It learns how you price**: when you keep ticking or unticking the same filter on the same kind of
  item, it starts doing that for you after 2 checks (or 5, or never - Settings > Trade search). A learned tick has a small bulb next to
  it and is counted in the line under the listings. **Minimums too**: if you always search, say, 30% under the roll
  (or exact rolls on a unique), new checks of that kind of item start there, with the same bulb. Old habits fade over a few weeks; "Forget my habits" clears them. Stored only on
  your PC.
* Stacks are priced as the stack (total and price each). Repeating a search within a minute costs no trade-site requests.

## Tabs
* **Price** - the item with its real icon, price with floor / spread, filters with range sliders; the listings (with
  whisper copy), what was searched and the price spread slide out in a panel beside the window, so the item and its
  filters fit on one screen. One slider is open at a time (click a filter to adjust it). **Exact / -10% / -30%**
  set every minimum to the item's own rolls or that much below them and search at once (Settings switches the panel
  and the one-slider mode off if you prefer one long column).
  An unidentified unique shows only its base, so the tab lists every unique on that base with its poe.ninja value
  (dearest first); click the one you think it is (or switch later) and it is searched among other *unidentified*
  copies (untick *Unidentified* to compare with identified ones). A base with one unique is named straight away.
  On an uncorrupted unique, *Vaal it?* runs one search of corrupted copies and shows the expected value of a Vaal Orb
  against today's price and the chance it ends worth less. The game does not publish the outcome odds, so it assumes an
  even split (1/4 each: no change, new implicit, sockets, turns rare) and says so on screen. *Corruptions* under it
  lists every implicit a Vaal Orb can add to that base with the game's own odds (spawn weights from the game data) and
  what corrupted copies with it sell for; the "new implicit" value then weighs each implicit's price by its odds.
  Bulk-exchange prices (currency, cards, Threads ...) show the depth: how many are for sale at the best price and
  within 5 / 10 / 25% of it, and what buying your stack (or 10 / 100) costs on average.
  Every search is remembered (for 60 days, `searches.sqlite` in the data folder): when you run the *same* search again,
  a small line under the price says how often you ran it, how the asking price moved since the first time and how
  many more or fewer are listed.
* **Economy** - every poe.ninja category with chaos and divine price and a 7-day trend.
* **Items** - uniques, *Corruptions* (pick any unique: every implicit a Vaal Orb can add to its base with the game's
  odds at once; three scans, one trade search each and only when clicked: *Cheapest* (40 copies: how many with each
  implicit, the cheapest, against the normal price), *Dearest* (the 20 dearest, asks over 50x the normal price left
  out) and *Doubles* (double-corrupted copies grouped by their pair of implicits; the game publishes no odds for
  those)), *Foulborn* variants against the normal unique, *Vestigial* modifiers and the uniques that
  carry them, *Bases* by influence and item level, and *Dust*: which uniques give the most Thaumaturgic Dust at
  Faustus for their price (per chaos, per inventory slot, or most dust; your loot filter's tier for each, so you
  know which cheap ones it hides). Prices from poe.watch; low-confidence prices hidden.
* **Loot filter retier** - the price check shows how your filter draws the item; click it to move the item to another
  tier or hide it (right-click a card in the Div card explorer). An online FilterBlade filter is copied to
  "<name> (Shrimp)" and your changes are re-applied whenever FilterBlade updates it.
* **Trends** - *Radar*: items whose market does something unusual now, each with its reason and confidence:
  *shortage* (fewer listed than a day ago while the price holds - from an hourly copy of poe.ninja's listing counts
  the app keeps), *spike* / *dump* (20%+ in 24 hours, or a flood of new listings), *steady climb* (up four days
  running). Thin markets are left out; select one and *Monitor* it to keep it on top with its change since. Also the biggest risers and fallers over 24 hours or 7 days across every category (thin markets left
  out), and *Mechanics*: how the market for each league mechanic's loot (Harvest, Expedition, Delirium ...) is moving.
  It shows what the drops are worth, not how many you get per hour.
* **Div cards** - an explorer with two views. *By map* ranks maps by what their divination cards are worth
  (drop weights from this league's community data x live poe.ninja prices, per 1,000 cards), with each map's
  layout / density / boss ratings; open a map to see every card, its weight, price and share, and flip a card in or
  out (cheap common cards with an inflated price, and cards your loot filter hides, are left out automatically).
  Cards look the way your **loot filter** shows them - card art next to the filter's label (white + blue = top tier):
  the filter the game uses is picked up by itself - online FilterBlade filters too, from the copy the game saves when
  it loads one, and it follows their updates - else NeverSink's, which FilterBlade builds on. Nothing to download. *By card* is the price list with
  7-day trends, card art and reward, and where the selected card drops.
* **Atlas** - 65 farming strategies over 25 mechanics (two to four each, from league start to high budget, plus a
  **★ Niche** list of lesser-known ones), each with how to run it, the threads it uses, what it pairs with, the five
  atlas maps that suit it best (layout / density / boss ratings, layout facts such as boss rushable or linear, card
  value for card strategies) and a notes box. **Atlas tree ↗** opens a complete 150-point atlas tree for that strategy
  beside the overlay: the guide's notables, then map drops, the mechanic's other notables and map juice, with the
  options to pick on notables that have them (Blended Realities, Path of Worship ...). Zoom with the wheel, drag to
  move, click a node to take it (with its path) or drop it; your picks are kept per strategy. The tree fits the panel
  by itself (also when the panel is resized) until you zoom or drag; *Fit* goes back to that. *Maps* lists the atlas
  maps sorted by layout, density, boss or card value (L / D / B); click one for its boss, neighbours and the strategies it suits.
  Strategies are summarised from public guides (linked on each); the ratings are of the map itself. Mechanics carry
  their emblem from the game's atlas tree (Viridian Wildwood has its own page; a mechanic other strategies lean on
  lists those too), and each strategy shows the map tier it runs (white / yellow / red map art; Nightmare, Blighted and
  Guardian maps where the strategy uses them).
* **Map regex** - pick map tiers from a row of map icons laid out like the map stash tab (T1-T16, shift-click for a
  range) and special maps (Nightmare, Shaper Guardian, Blighted, Blight-ravaged), click map modifiers red (never run
  it) or green (want it), set minimum quantity / rarity / pack size, and copy the string into the stash or map device search box (Ctrl+F). The length is shown against the game's
  250-character limit, and picks can be saved as presets. Each modifier gets the shortest piece of its text that no
  other map modifier or map implicit contains, so a short string still hits only the lines you picked. Map implicits
  (Originator's Memories for the "T16.5" maps, Delirious, influence, area contents), the 3.30 rare-only suffixes
  (buried Sentinels, Mirage, Viridian Wildwood, Evocators, Mirror of Delirium) and Delirium reward types are in the
  list, and a **Delirious** range (min and max) handles the random share a Delirium Orb rolls.
* **Search** (live search inside it) - build a trade search here and open it live on the trade site in your browser, where new listings
  that match show up (and chime) as they are listed. Maps: tier, quantity / rarity / pack size, atlas drops, a
  Delirious range and reward type, Originator / Nightmare maps, blighted, corrupted, and the Map regex tab's picks.
  Also **mercenary warrants** - pick the mercenary, then click the skills and supports it must have; *Scan market*
  compares its cheapest and dearest instant-buyout warrants and stars (★ to ★★★) the skills / supports the dear ones
  carry more often - and **jewels**, whose modifiers you pick from the list of what that jewel kind can roll (with a
  minimum each). **Live ↗** on any price check watches that exact search. Every view also has a plain **Search ↗**.
  A maximum price under the usual one catches bulk sellers' cheap listings. Searches you keep are in *Saved*. Opening
  one costs one search request; the overlay never touches your login, buys or whispers.
* **Buying a listed item** - listings with instant buyout show **⌂ buy ↗**: it opens that seller's listing on the
  trade site, where *Travel to Hideout* buys it (the trade site needs your login for that, so it happens in your
  browser). Other listings keep *whisper*.
* **History** - past checks with the item, its price and the cheapest listings; re-check with one click.
* **Settings** - hotkeys, chat macros, trade companion, league, trade-search options, updates, animations, diagnostics.

## Trade companion
When someone whispers you from the trade site, a small pop-up shows the buyer, the item, the price and where it sits in
your stash, with **Invite / Trade / Thanks / Kick / Busy / Sold** buttons (your own whispers get **Hideout / Still? / Again /
Thanks**). The card turns green when the buyer enters your area. It reads the game's own chat log (`logs\Client.txt`,
found next to the running game), never takes focus from the game, and the reply texts are yours to change in Settings.
Nothing is ever sent by itself: each click sends exactly one command, following GGG's third-party rules (one action per
manual key press or click, the user knows what is read).
Unique price checks also show the **dust** Faustus gives for that exact item (its item level, quality and influence).

## Look
Frosted glass and liquid gold: on Windows 10 (1803+) and Windows 11 the window is real frosted glass - the game shows
through blurred and darkened behind rounded glass cards (Settings > Frosted glass window; it follows Windows'
"Transparency effects" switch and falls back to warm obsidian). Item names in the game's rarity colours. Path of Exile's typeface **Fontin** is used if it is
installed (or dropped into `assets\fonts`); otherwise the bundled **Alegreya SC** (SIL Open Font License). Settings > Animations turns
all motion off.

**Themes and UI scale** (Settings > General): Liquid gold, Frost, Ember or Silver as the accent, and the text and
controls at 90% - 150% (for 1440p / 4K screens). Both apply when the overlay starts; "Restart now" does that for you.

## Files
Settings, history and caches: `%LOCALAPPDATA%\ShrimpOverlay-POE1\` (kept when you uninstall; delete it for a clean start).
If something is wrong, use Settings > Diagnostics > *Copy report* and include `shrimp.log` from that folder.

## Development
Python 3.12 on Windows.
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python shrimp_overlay.py
```
* Tests (no game, network or display needed): `for t in tests/test_*.py; do python $t || break; done`
* See every tab with mock data: `python tools/ui_preview.py out_dir` (PNG files).
* Releasing: see [RELEASING.md](RELEASING.md). Plans: [ROADMAP.md](ROADMAP.md).

This product isn't affiliated with or endorsed by Grinding Gear Games in any way.
