# Shrimp Overlay - roadmap

What players expect from a PoE price checker, what Shrimp already does, and what to build next.

* **Expected by now**: hotkey price check with per-modifier filters and rolls, bulk-exchange pricing for currency-like
  items, wiki / poedb lookups, stash-search regex, trade whispers, an economy view, loot-filter editing, a
  divination-card explorer with expected value, chat macros, themes / UI scale, and the game's own typeface for names.

## In Shrimp 1.0
Price check (clipboard) - filters and sliders for every modifier - ~30 combined stats (resistances, attributes,
life / mana incl. Str / Int, ES, speed, crit, damage types, regen, leech, rarity) with the single mods kept visible - a mod also
matches its stronger forms (explicit|fractured, crafted|explicit|fractured; badge `EXP+`) - category search with every ticked
modifier (no silent fall-back to a base price) - one listing per seller, "only listings newer than" - realistic price vs floor with
outlier handling - stack totals - poe.ninja economy with 7-day trends - divination cards with drop locations - map-scry ranking -
history with full item detail and re-check - wiki / poedb hotkeys - rarity-coloured names - installer that updates itself at every
start - free, local, no accounts.

## Next (small, high value)
1. ~~**Tiers and roll ranges**~~: in (from the item text itself: the game copies tiers and ranges since 3.29), see Phase 2.
2. ~~**Empty affix filter**~~: in 1.6 ("Open affixes" on rares / magic items). Cluster jewels: done in 1.5.
3. ~~**Quick price**~~: in 1.7 (Alt+D, `ui/quick.py`).
4. ~~**Remember how you price**~~: filter ticks (1.0.1) and minimums (1.8), `learning.py`, bulb.
5. ~~**UI scale and theme**~~: in 1.9.
6. ~~**Currency exchange depth**~~: in 1.13 (`trade.exchange_depth` / `cost_to_buy` / `depth_text`, under bulk-exchange prices).

## In 1.4 (from reading the other tools again)
* **Trade companion**: trade whispers from Client.txt as a pop-up with invite / trade / thanks / busy / sold, "in your area".
* **Chat macros**: any command on a hotkey, `{last}` = last whisperer, several commands per key.
* **Dust on price checks** for uniques (exact ilvl / quality / influence).
* **Unidentified uniques**: pick which unique it is from the uniques on that base (poe.ninja value on each), searched
  among unidentified copies; before, it was priced as "any unique on this base", which mixed different items.

## In 1.12
* **Atlas tab** (`ui/tab_atlas.py`): 65 strategies / 24 mechanics from `atlas_guide.py` (tier, niche flag, threads,
  core notables, option picks, avoid list, map preferences, sources per strategy), best maps per strategy
  (`best_maps`, map data from `divcards` incl. Maps of Exile tags and boss notes), the Maps view, notes per strategy.
* **Atlas tree** (`atlastree.py`, `ui/atlas_panel.py`): GGG's atlas tree export -> `assets/data/atlas_tree.json`
  (`tools/build_atlas_tree.py`, re-run when a league changes the tree); `plan` fills a strategy's tree to 150 points
  (core, map clusters, strategy fill, mechanic notables, general juice, then useful small passives);
  `choices_for` names the option per notable; click to take / drop, picks per strategy (`cfg["atlas_alloc"]`).
* Next there: strategies for Torment / Sentinel / Harbinger once there are guides.
* In 1.12.1 - icons (`gameicons.py`, art from the trade site's static items): mechanics in the Atlas chips / Trends
  mechanics table, map tier per strategy (`atlas_guide.MAP_TIERS`, T16 by default), tier icons on the Maps view; the
  Regex tab's map-stash style tier / special-map row (`mapregex.tier_term` / `special_term`, also taken by the Search
  tab's map search via `livesearch.maps_from_regex`). "Live search" tab renamed "Search". No Thaumaturgic Dust icon:
  it is not in the static data and no CDN path for it is known.
* In 1.12.1 - the shrimp app icon: `assets/shrimp.ico` (48 / 32 / 24 / 16; 256 / 128 / 64 from `shrimp_256.png` added after the release) for the exe, installer and shortcuts,
  `shrimp_48.png` / `shrimp_24.png` for the window icon and the title bar corner (`gfx.logo_img`, `widgets.draw_logo`).
* After 1.13.0 - mechanic icons are the atlas tree's own emblems (`gameicons.ATLAS_EMBLEMS` / `emblem`, sprite boxes in
  `assets/data/atlas_icons.json` from `tools/build_atlas_icons.py`; `icons.sprite` urls are cropped from one cached sheet,
  WebP accepted); special-map icons fall back to poe.ninja's (`gameicons.special(..., ninja)`, BlightRavagedMap type);
  Viridian Wildwood split from Mirage (`atlas_guide.related`); the atlas tree fits itself until zoomed; Atlas pages kept
  per mechanic and cards drawn progressively (first paint ~0.25 s, was up to 1.6 s; revisits instant); native taskbar
  icon (`winutil.set_window_icon`); Items › Corruptions shows the odds before any scan.
* Map / stash tracker: dropped in 1.12.1. Without GGG's OAuth (new applications closed, December 2026) loot could only
  come from price checks or typed values - too tedious; players use Wealthy Exile for stash tracking. Revisit if GGG
  opens OAuth registration again (public client, account:stashes).

## In 1.10
* **Sell speed** (`pace.py`): market pace from listing ages, "gone since your last check" from the trade site's listing
  ids (`historydb.previous`), bait marks (far under the next listing and old / seller away, or a stale cheapest).
* **Tier pills**: T1 / T2 / T3+ on filter rows and listed items (P / S for prefix / suffix).
* **Live search** (`livesearch.py`, `ui/tab_live.py`): maps / warrants / jewels / saved, and Live ↗ from a price check;
  the search is posted once and opened in the browser at its "/live" page (the logged-in browser streams it; the
  session cookie never enters the overlay).
* **1.11 work**: plain Search ↗ next to Live; warrant skills / supports to pick and a market scan with stars
  (`livesearch.scan_warrant` / `mod_stars`, instant buyout cheapest vs dearest under 200 div, kept a day); jewel modifiers
  to pick (`assets/data/jewel_mods.json` from `tools/build_jewel_mods.py`); instant-buyout listings get "buy ↗" (the
  seller's listing on the trade site, `livesearch.seller_query`).
* **Map regex data**: map implicits, default-tagged map mods (Nemesis rare / Bloodlines magic monsters ...), the nine
  3.30 rare-only suffixes, Delirium reward types and the 3.30 rewordings (`RARE_ONLY` / `RENAMED` / `DELIRIUM_TYPES` in
  `tools/build_map_mods.py` until the RePoE export has them); Delirious min / max (`mapregex.at_most`).

## In 1.9
* **Themes**: Liquid gold (default), Frost, Ember, Silver - the accent, surfaces tinted toward it, the frosted
  backdrop's tint and the light in drawn controls; shared colours a theme would collide with move aside.
* **UI scale** 90% - 150%: text via Tk scaling, controls / title bar / side panels / graphs / window via `theme.px`.
  Both apply at start; Settings offers "Restart now" (`App.restart`, the new copy waits for the old one's lock).

## In 1.8
* **Learned minimums**: how far below the roll you set minimums when you search, per kind of item and per modifier
  (a unique's ranged lines as a share of their range), with the same shrinkage and fading as the learned ticks.
  New checks start there; a bulb marks a learned minimum; Reset returns to it, "Forget my habits" clears it.

## In 1.7
* **Quick price** (Alt+D): the same check as the window (same filters, history, learning) shown in a small bubble at
  the cursor: name, price (poe.ninja while the trade search runs, then the trade price with floor and confidence), how
  many are listed. Leaves like the window (move away, or after a few seconds), Esc hides it, a click opens the window.

## In 1.6
* **Open affixes**: free prefix / suffix slots counted from the copied text's modifier headers, searched with the
  trade site's empty-modifier stats (unticked by default; the learned ticks pick it up if you always use it).
* **One screen price check**: listings, the searched-for line and the spread graph in a side panel (same machinery as
  the card fly-out, `ui/sidepanel.py`); one slider open at a time; Exact / -10% / -30% presets that search at once.
  Div card rows re-flow to the window width (they were cut off in a narrow window).
* **Snappier tabs**: glass cards drawn narrow and stretched (same pixels, ~10x faster) and cached; visited tabs stay
  laid out while the window is open; every tab laid out once after start-up; list icons decoded off the UI thread.

## In 1.5 (every kind of item)
* **Tiers and roll ranges** drive the default ticks (see Phase 2). **Unidentified uniques** picker.
* **Every item type checked** against the live trade data (`tests/samples_types.py`, `tests/test_item_types.py`): maps
  by tier (the renamed "Map (Tier N)", blighted / not, plain maps on the exchange), transfigured gems as their own item
  (the cached item list had lost the discriminators), Foulborn uniques by name, influence as "Has X Influence" stats,
  Searing Exarch / Eater of Worlds / twice corrupted chips with the current ids, anoints and cluster enchants sent as
  options, hybrid modifiers added into one row, logbook / contract area level, Threads on poe.ninja.
* **Per-type defaults** (`filters.item_rules`): uniques line by line (fixed lines unticked), weapons by DPS, white bases
  by base + item level, cluster jewels (enchant, passive count, sockets, notables), timeless seed exact, Watcher's Eye.
* Trade catalogues refresh every 3 days (a stale copy is used when the trade site is down).
* Still open: the Logbook faction, tincture modifiers, heist contract job level.

## GGG's rules (checked December 2026, pathofexile.com/developer/docs#policy) - every feature must keep these
* A macro is invoked manually, has one fixed function and performs **one action that touches the game** per key press /
  click. Timers and "reacting to file changes" may not trigger game actions. (Fixed in 1.4: no chained commands, one
  Ctrl+C per price check, Thanks and Kick are separate buttons.)
* Screen / clipboard / game-log data: only read while the user knows what is done with it; clipboard **once per key press**.
* No reading or touching the game's memory or files beyond its logs; required notice "not affiliated with or endorsed by GGG".
* Official APIs need an OAuth client (GGG is "currently unable to process new applications"); the trade site's search is an
  internal endpoint every price checker uses user-initiated and rate-limited. **So: no background crawling of the trade site.**
  Market data comes from poe.ninja / poe.watch (they hold Public Stash API access), from searches the user starts, and from
  the user's own Client.txt. A Public Stash API collector stays a later option if GGG grants a client.

## Market intelligence (the big plan)
Asking prices are not sales. Everything below says "listed" / "asking"; only the user's own accepted trades are sales.

**Architecture**
1. Collectors - poe.ninja (whole economy every refresh, daily series), poe.watch (uniques, bases, vestigial), trade searches
   the user runs anyway (price checks, corruption scans: every listing seen is recorded, zero extra requests), Client.txt
   (your trades and their prices).
2. Local history DB - SQLite in %LOCALAPPDATA% (stdlib, no server): snapshots, listings by item id (relists and
   disappearances are visible), rolls, implicits, prices, your trades. Collection priority = what the user looks at.
3. Analysis - valuation (quantiles, outliers, relist de-duplication), trends, anomalies, expected value, confidence.
4. Overlay - Price check, Market Radar, Corruption Lab, Profit Lab read the DB; a click never costs extra trade requests
   when the DB already has a fresh answer.

**Phase 1** (next)
* **Regex module**: map rolling is in (Map regex tab: avoid / want, any or all, quantity / rarity / pack size minimums,
  presets; tokens built by `tools/build_map_mods.py` from the RePoE export into `assets/data/map_mods.json`, re-run
  each league). Still to do: check the 250-character limit and the tokens against the game, corrupted / not, a
  "read a copied map, flag deadly mods" helper, then vendor (links, sockets, movement speed) and stash item regex.
  poe.re itself is AGPL, not copied.
* **Vaal EV** (in: `vaal.py`, button on unique price checks, even-split odds labelled as assumed) on a unique's price check: outcomes of a Vaal Orb (unchanged / new implicit / reroll / sockets) priced from
  corruption scans + poe.watch -> "corrupting is worth ~X on average, Y% chance to brick". Double-corrupt (Temple) later.
* **History DB plumbing** (in: `historydb.py`, same-query recap under the price): record every search result; show "seen N times in 14 days, asking fell 20%" on the price check.
* **Market Radar v1** (in: `radar.py`, Trends > Radar, hourly poe.ninja listing snapshots in `historydb.market`; from poe.ninja only, so free): shortages (listing count collapsing), spikes and dumps with
  liquidity, each signal with its reason and a confidence, marked Investigate / Monitor.

**Phase 2**
* ~~**Corruption Lab**~~ in 1.13 as *Corruptions* (`corruptions.py`, `assets/data/corruptions.json` from
  `tools/build_corruptions.py`; game spawn weights per base x the corruption scan; feeds the Vaal EV). In 1.13.2:
  Dearest and Doubles scans (`watch.corrupted_query(mode=)`, doubles by the trade site's "# Implicit Modifiers" >= 2,
  `watch.double_summary`). Still open: double-corruption odds (not published), abyss-jewel corruptions. Was: per unique, every implicit outcome with its frequency (game corruption weights) x observed price, best
  implicits, rolls that matter, floor per outcome; built from scans (yours, cached) + poe.watch.
* **Tiers and roll percentiles** (in: `itemtext.rolls`, `filters.roll_position` / `unique_min` / `_tick_top_tiers`): the item
  text carries each mod's tier and its tier's range, so no mod database is needed - T1-T2 ticked on rares, roll position
  in the tier range on every row, unique minimums inside the roll's own range. Still open: a population percentile
  ("top 5% of all rolls") needs the tier weights from RePoE, and the minimum for rares could follow the tier floor.
* ~~**Your trades**~~ in 1.13.10: History > Your trades (sold / bought from Client.txt, the whispers' prices, totals). Time-to-sell: `pace.py`.

**Phase 3** (very high effort)
* **Modifier-combination valuation**: learn price from the mods of listings the user has seen (per base category), show
  which mods drive the price.
* **Crafting profit scanner**: base + craft cost (poe.ninja) vs outcome asking prices, starting narrow (cluster jewels,
  essence crafts), with the regex module producing the search string for the good outcomes.
* **Build demand**: poe.ninja build usage vs price movement, "rising demand" signals.

## Next round (ideas, in order)
Test for every new feature: does it make the price check more accurate, or help decide what to pick up / sell? Most selling
now goes through merchant tabs (instant buyout, no whisper), so whisper-based tools are kept but not grown.
* ~~**Why this price + price tags**~~ in 1.13.12 (`pricing.py`). ~~**Instant buyouts in the price**~~ in 1.13.13: two or
  more among the listings read set the price (`trade.INSTANT_MIN`), else the cheapest is named in the why line.
  In 1.13.14: item searches read instant buyouts only by default, whisper-only prices far under poe.ninja count as
  price-fixing (poe.ninja's price is shown), instant buyouts are never bait.
* **League-start readiness** (next): one command that rebuilds every data file (map mods, corruptions, atlas tree, jewel
  mods) and re-runs the real-item sweep / probe, then says what broke.

1. **Economy audit**: bulk retier a whole section of your loot filter from poe.ninja prices (div cards, uniques by base,
   currency, scarabs / Threads) with a preview of what moves, built on `filteredit` (one undoable override section).
2. **Map danger + stash regex**: read a copied map's mods, flag the ones you marked as deadly for your build, and build the
   regex for the map device / stash search (our own token search over the game's map mod texts).
3. *(on hold)* **Socket recolour**: cheapest way to the colours you want (chromatic expected cost vs the bench recipes), from the item's
   requirements; shown on the price check of a socketed item.
4. *(on hold: whisper trades are fewer)* **Stash grid highlight**: draw the trade card's "left 5, top 3" on the stash grid (calibrated once) so the item is found
   instantly - pairs with the trade companion.
5. **Price tag helper**: the card part is in 1.13.12; still open: click a listing to copy a `~price` note at that price (or "undercut by 1").
6. *(on hold: mostly in 1.13.10, whisper trades only)* **Trade stats**: sold-per-day from accepted trades in Client.txt, what sold and for how much.
7. **Ctrl + wheel** stash tab scrolling (needs a mouse hook).

## Medium
7. **Regex for stash search**: from the item's modifiers, build the string you paste into the stash search box.
8. ~~Divination-card EV for a map~~: done (Div cards > By map). Next there: scarab / Thread-juiced pools, a "my atlas" filter.
9. **Map info**: danger / rating of map modifiers from the copied text.
10. **Saved searches with alerts** (live trade search) for items you are hunting.
11. **Stash helper**: highlight items worth more than N chaos (needs reading the stash; the hardest item here).

## Where Shrimp can be better than all three (quality)
* **Honest pricing**: always show floor, realistic price, how many listings, how stale - and say so when a price is a guess.
* **Free and offline-first**: no paid services, caches everything, works when the trade site is slow.
* **Cloud gaming**: works where the clipboard is shared (Boosteroid etc.) - most overlays assume a local game window.
* **Explainability** (in 1.13.12): a "why this price" line (which filters were on, which listings were ignored as outliers).
* **Speed**: parse -> show item immediately, price streams in; target under one second on a warm cache.
* **Accessibility**: UI scale, high-contrast theme, keyboard-only use.
