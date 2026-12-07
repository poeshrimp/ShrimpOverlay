# Shrimp Overlay (PoE1) - notes for Claude Code

Windows price-check overlay for Path of Exile 1: hotkey -> game copies the hovered item (clipboard) -> parse -> price from the
trade site + poe.ninja -> tkinter overlay. Python 3.12, tkinter + Pillow + requests; Windows-only bits are guarded (`winutil.IS_WIN`)
so everything else runs and tests on Linux/macOS. The owner (poeshrimp) wants it to be a **better price checker than the other PoE tools**,
with a clean glass / liquid-gold look. See `ROADMAP.md` for the plan and `RELEASING.md` for shipping.

## Commands
* Run from source: `pip install -r requirements.txt` then `python shrimp_overlay.py` (Windows). Users install with the Inno Setup
  installer; there are no .bat helpers any more. Tests (no network, no game, no display): `for t in tests/test_*.py; do python $t || break; done`
* Speed: `python tools/bench.py` (start-up loading + parse / resolve / filters on every fixture item), `live [n]` adds n real
  checks (search / fetch round trips). Dec 2026: filters 1.2 ms median, StatIndex 0.33 s, a live check ~0.55 s (250 ms search
  + 200 ms fetch); drawing a rare's filters is the biggest local cost (~0.37 s, mostly Tk creating native windows), done
  while the search runs. Old filter / listing rows are taken off screen and destroyed 1.5 s later (`PriceTab._discard`).
* See the UI without the game: `python tools/ui_preview.py out_dir` (Linux: `xvfb-run -a python tools/ui_preview.py out_dir`) renders every tab
  with mock data to PNG. **Look at the PNGs after UI changes.** Fixtures: `tools/preview_data.py`.
* Release: raise `VERSION` in `shrimp/config.py`, commit, push, `git tag vX.Y.Z && git push origin vX.Y.Z` (repo `poeshrimp/ShrimpOverlay`,
  started fresh at 1.0.0). `.github/workflows/release.yml` tests, builds (PyInstaller folder + Inno Setup) and publishes; installed copies
  check at every start and install a found update by themselves (`shrimp/updater.py`, `cfg["auto_install_updates"]`).

## Layout
* `shrimp/itemtext.py` parse clipboard item text; `items.py` item index + trade categories; `statmatch.py` mod text -> trade stat ids (also the game's own wordings via `set_aliases`: RePoE's every wording per stat, built in `gamedata.build_compact` as `aliases`; 'reduced' / 'less' = the trade stat at a negative value, also the other way round when the trade stat itself reads 'reduced' (`_neg_form`: '18% increased Flask Charges used' = -18), stats that wrap over lines are tried as 2-3 joined lines first in `engine.build_state`; reminder text '(...)' is skipped, also when it wraps; `derived_norms`: the site's '(Shields)' tag, 'Grants ... Skill', 'Supported by Level # X' without 'Support'; a site text whose last # is words ('Unique Boss drops # additional Rare #' = '... Rare Two Hand Axes') matches by `word_slot` (only texts with a number # before it); `not_on_trade`: a game wording with no trade stat is listed as not searchable, never fuzzy-guessed; an alias is kept only when its words overlap the trade text (`_similar`: one RePoE entry can hold unrelated stats); no alias: `_plain` ('reduced' -> 'increased' negated, 'Players have' dropped, `_SITE_WORDS`) by exact text only; the value takes only the numbers at the site text's '#' (`rolled_numbers`: 'per 25 Rampage Kills', 'up to a maximum of 20%' are fixed); fuzzy: candidates by shared words (ties: nearest length, `_best`), a line whose every word is unknown is corrected against the catalogue's words first (flavour text ends there at once); `_choose` weighs fixed numbers in the text, the site's class tag vs `MatchCtx.item_class`, sign, local vs global on weapons; `twins` = other stats with the same text, searched together in one OR group by `filters.any_of`);
  `pseudo.py` combined totals (resistances, attributes, life incl. Str/2 ...; folded mods stay
  listed, unticked); `filters.py` which filters exist / are ticked by default (`empty_affix_rows` = open prefix / suffix slots from `itemtext` `affix_count`; `item_rules` = per item type: uniques, weapons vs DPS,
  white bases, cluster / timeless / Watcher's Eye, maps / logbooks) + `or_ids` (explicit|fractured, crafted|explicit|fractured; none on uniques, which cannot be fractured / crafted); `trade.py` query building (logged out the trade site allows 3 count groups: `fold_groups` merges more into one count group needing all of them; `stat_filter`: "id|option" stats such as anoints / cluster enchants go as options) + search/fetch + valuation + bulk exchange (`exchange_prices`: one currency per query, the site sorts by the raw number; divine too only when poe.ninja says the item is dear or nobody sells for chaos; `valuation(bait=False)` for bulk: no bait rule, price = cheapest level where `BULK_QTY` can be bought; the shown price is still poe.ninja's (below); the valuation also says what it left out: `low_dropped` / `high_dropped`, `basis` = how many cheapest kept listings the median is of, `stock_short`; instant buyouts (`listing["instant"]`, merchant tabs): `INSTANT_MIN` = 2 of them kept -> `instant_led`, the price is the middle of the cheapest 5 instant ones, `instant_floor` / `n_instant`; never on bulk; a cheap instant buyout is never dropped as bait, only trolls) + depth (`exchange_depth`) (catalogues refresh every 3 days); `engine.py` the pipeline (item searches read instant buyouts only by default: status "securable", `state["instant"]` / `cfg["instant_only"]`, the price tab's "Instant buyout" chip; whisper-only results under `UNDER_NINJA` = half of poe.ninja are price-fixing: `_finish` sets the valuation's `realistic` to poe.ninja's, `ninja_led` + `trade_realistic`, said on the card, the why line and the bubble; the bulk exchange is whisper-only (it ignores "securable"), so a bulk price is always poe.ninja's when it has one (it follows the game's own Currency Exchange, which trades instantly; 91 Stacked Decks were priced 364c from whispers while the game gave 408c), the offers stay as `trade_realistic`)
  (state building (gems / cards / currency: their lines are the item, no modifier rows; a rare's picture = the art most same-base listings share, `art_key`), `_search`, history snapshots; unidentified uniques: `unid_candidates` / `pick_unid`, never "any unique on the base"); `ninja.py` poe.ninja economy (`lookup_item`: a unique is never priced as its base - unique maps from `UniqueMap` by name, blighted / blight-ravaged maps from their own lists) (+ negative cache for categories that do not exist);
  `icons.py` (`sprite(url, x, y, w, h)` = "url#crop=..." cropped from one cached sheet), `gameicons.py` (mechanic -> the atlas tree's
  emblem (`ATLAS_EMBLEMS`, boxes in `assets/data/atlas_icons.json` by `tools/build_atlas_icons.py`), else static item art; map tier / special map
  -> static art, special maps fall back to poe.ninja's icon; none when nothing fits; plain map art per tier from `assets/data/map_icons.json` (`tools/build_map_icons.py`, read from listed maps): the trade site's and poe.ninja's 'Map (Tier N)' pictures carry the Originator flag `mm` (`is_originator`), which `engine._icon_for` never shows for a map; the Atlas map list draws every map as T16; every other item's art: `base_icon` (a rare / magic / white item shows its base's) and `unique_icon` from `assets/data/base_icons.json`, built from poe.ninja by `tools/build_base_icons.py` (re-run per league), first in `engine._icon_source`; a base it lacks takes a same-base listing's art, never another base's), `gamedata.py`, `scry.py` (poewiki card sources for the card panel); `divcards.py` Div card explorer model
  (Maps of Exile cards/maps + wraeclast.cards league weights, value per map, outlier rule); `trends.py` biggest movers (24h/7d from poe.ninja's daily series, thin markets left out) + per-mechanic
  loot index (price-weighted, never drops per hour); `watch.py` poe.watch (get2 uniques, bases, vestigial-mods; corrupted implicits come from our own trade search,
  `engine.scan_corruptions(mode=)`: "cheap" 40 cheapest, "dear" 20 dearest under 50x the normal price, "double" =
  `pseudo.pseudo_number_of_implicit_mods` >= 2 grouped by pair in `watch.double_summary`); `dust.py` Thaumaturgic Dust per unique (our own table of the game's
  disenchant values in `assets/data/dust_values.json`, bundled by the spec; formula in the module doc); `filteredit.py` retier/hide: local "(Shrimp)" copy + override section, replayed on
  upstream updates; `lootfilter.py` parse a
  .filter and style an item by Class/BaseType (game's selected filter, else NeverSink's from GitHub, else price tiers);
  `radar.py` Market Radar (shortage / spike / dump / steady climb from poe.ninja series + our hourly listing-count
  snapshots `historydb.market`, recorded by `engine.record_market` on each poe.ninja refresh; thin markets left out);
  `pricing.py` the price card's "Why:" sentence (`why`, from the valuation's fields; always ends "Asking prices, not sales.") and the price tags to copy (`tags` / `note`: "~price 12 chaos", divines from one divine up when one decimal is within `DIV_SLACK` 1%, else chaos; "Sell fast" = 95% of the floor rounded down, "Fair" = the ≈ price (poe.ninja's when `ninja_led`, then no "Sell fast"); a stack is priced whole), drawn by `PriceTab._show_why`;
  `pace.py` sell speed (listing ages -> pace, last run's listing ids -> "gone", bait marks (never on an instant buyout: it is bought without the seller); `engine._pace`);
  `historydb.py` SQLite search history (`query_key` = hash of the exact query, so only the same search is
  compared; `engine.search` reads the recap then records; 60-day retention); `corruptions.py` the Corruptions panels (price tab + Items › Corruptions `_odds_grid`; implicits a Vaal Orb can add per base with the game's spawn weights, `assets/data/corruptions.json` by `tools/build_corruptions.py` from RePoE; joined with the scan by text without numbers; never named "Lab" in the UI); `vaal.py` Vaal Orb expected value for a unique (even-split odds, labelled: the real odds are not published;
  values from `engine.scan_corruptions`, cached scans reused via `engine.cached_corruptions`); `mapregex.py` map rolling regex (tokens per map modifier line from `assets/data/map_mods.json`, built by
  `tools/build_map_mods.py` from RePoE; `Selection` = the Regex tab's picks / presets incl. the Delirious range, `ui/tab_regex.py`; 3.30 lines the RePoE export lacks are
  supplied by the builder's `RARE_ONLY` / `RENAMED` / `DELIRIUM_TYPES`); `atlastree.py` the atlas passive tree (`assets/data/atlas_tree.json` from GGG's atlastree-export via
  `tools/build_atlas_tree.py`; `allocate` greedy paths, `plan` = a full 150-point tree, `connected` after a node is dropped); `atlas_guide.py` Atlas tab
  strategies (24 mechanics, 65 strategies incl. niche, written from linked guides; `tree_for` / `choices_for`; `best_maps` scores
  divcards' map ratings / tags);
  `livesearch.py` live searches (query builders for maps (Atlas Drops = the site's map filter `map_bonus`; 3.30 maps have no Item Quantity, a `map_iiq` minimum found nothing) /
  warrants / jewels / a price check, `Store` of saved ones, `open_live` = one POST then the browser opens the "/live" page, or the plain page with `live=False`;
  `scan_warrant` / `mod_stars` warrant market scan (stars = commoner on the dearest instant buyouts under `SCAN_CAP_DIV` than on the
  cheapest; `ScanCache` a day); `jewel_mods` from `assets/data/jewel_mods.json` (`tools/build_jewel_mods.py`, RePoE + trade stats);
  `seller_query` = a search narrowed to one seller, behind the price tab's "buy ↗" on instant-buyout listings (`listing["instant"]`
  = fee and no whisper; warrant listings carry `merc` = skills / supports as `mercenary.skill_*` / `mercenary.support_*`);
  shown by `ui/tab_live.py`); `updater.py` self-update; `whispers.py` trade companion
  (off on a new install: `cfg["trade_companion"]` False until turned on in Settings; Client.txt lines -> trade whispers, `LogTail`, open trades, macro `{last}` / `{name}` expansion), shown by `ui/trade_popup.py`; `sales.py` your trades from the same log (`Ledger`: buyer's whisper + joined + "Trade accepted." = sold, your whisper + accepted = bought, more than one fit = unsure; no names kept; `backfill` reads the log's end at start; stored by `historydb.add_trade`, History tab > Your trades, `TradesView`; whisper trades only: merchant-tab sales never reach the log, said in the view)
  (no-activate pop-up; `TradeCompanion` also runs the chat macros from `cfg["macros"]`).
* `shrimp/ui/` `theme.py` palette/fonts (single source of colours), `gfx.py` all control rendering (pure PIL, supersampled, unit-testable),
  `fx.py` Tk controls that display gfx (Button, Chip, Check, Switch, RangeSlider), `widgets.py` (prices: `money(app, chaos)` = (text, currency icon) for RowTable "money" cells / `money_label` / `Money`, divines from ~1 div up; `money_text` for running text) NavHeader (title row with the
  glass icon tab buttons, glyphs from `gfx.nav_icon`)/table/helpers, `tab_cards.py` Div card explorer (By map / By card), `tab_atlas.py` Atlas tab (strategies, maps,
  notes; pages kept per view/mechanic in `rebuild`, `invalidate()` when their data changes; cards after the first two drawn by `after`) + `atlas_panel.py` the tree beside it (`SidePanel.PREFER = "right"`), `quick.py` the quick-price bubble (Alt+D; `App._to_bubble` forwards a quick check's steps, `bubble_text` is pure),
  `sidepanel.py` the slide-out window beside the overlay
  (`flyout.py` card art, `market_panel.py` the price check's listings + spread graph, `cfg["listings_side"]`),
  `tab_*.py` the tabs, `app.py` shell, app icon: `assets/shrimp.ico` (exe / installer / tray `gfx.tray_img`; installer runs `ie4uinit -show` and the app `winutil.refresh_shell_icon` once per version, as Windows caches an exe's icon by path) + `shrimp_24.png` / `shrimp_48.png` (`gfx.logo_img`: title bar, window icon; the taskbar / Task Manager icon of the overrideredirect window needs `winutil.set_window_icon`, WM_SETICON + class icon), `fonts.py` font registration (bundled Alegreya SC; Fontin used if installed).
* Tests: `tests/stub_tk.py` fakes tkinter so UI logic runs headless; `tests/test_pipeline.py` is the search-pipeline suite (Bisco/flask cases);
  `tests/test_item_types.py` every item type (samples in `tests/samples_types.py`); `tests/test_pseudo.py` combined stats / OR groups / trade options; `tests/test_overlay_behaviour.py` close rules, listed items, learning; `tests/test_updater.py` the self-update; `tests/test_item_kinds.py` items priced whole (`engine.WHOLE_ITEM`: gems, cards, currency, beasts, corpses), property blocks, Wickerman parts ('Lesser' / 'Greater' are one trade type: `items.resolve` -> "viscera tier"), the probe's findings (`ProbeFindings`: Vaal gems are named by their own one-line 'Vaal ...' block after the plain gem's ('Vaal Impurity of Lightning'), 'Synthesised X' = base X + the synthesised flag, a Valdo map's 'Chance for dropped Maps to convert to' block is properties, beasts priced from poe.ninja's Beast list). **Real items:** `tools/item_sweep.py fetch` saves a few listed items of every trade category (text + the site's stat per line) to `tests/fixtures/trade_items.json`; `check` (and `tests/test_real_items.py`, skipped without the downloaded catalogues) runs each through parse -> resolve -> read -> query and compares with the site's stats. `probe` (live, paced by `PACE`) runs the overlay's own search for fresh listings of every category + `EXTRA` kinds (unid / corrupted / fractured / influenced / Foulborn / gems / blighted) narrowed to the seller: the listing must come back; `BULK` items: our price vs poe.ninja (`bulk_verdict`); `game_text` re-adds the game's tags, each copied line once (an implicit and an explicit can share a wording); saved to `tests/fixtures/probe_items.json` (no seller), re-read by `check` and the test. Re-fetch / re-probe after a league start and fix what fails by pattern.

## Rules that matter
* **Honest prices.** Never show a price for a different search than the one the user set up. No silent dropping of ticked modifiers
  (an earlier "base only" fallback was the root cause of wrong prices). Label relaxed searches; say what was searched (`_scope_text`).
* Non-unique items are searched by **trade category + "nonunique" rarity** (the usual default), exact base only via the "Exact base" chip. A white (Normal) weapon / armour / accessory / jewel is a crafting base: searched as "normal" rarity (`engine.WHITE_BASES`; rare and fractured bricked copies are other items), and a white cluster jewel's passive count is exact (`filters._cluster_rules(white=True)`; a rare one keeps "this many or fewer"). Its item level chip is the bracket (`filters.cluster_ilvl`: 84 / 75 / 68 / 50). Weapons / armour / flasks at 20%+ quality get a "Quality ≥ N%" chip, ticked above 20 (gems keep their own). Clicking the item's name on the price card switches Exact base (`PriceTab._toggle_base`, hint line `base_tip`).
* Do not invent data (icons, prices, drop sources). Real graphics come from the CDN; placeholders are neutral tiles.
* Glass / theme: `theme.configure(glass, theme)` runs in `shrimp_overlay.main` BEFORE other UI imports (gfx copies colours at import).
  Glass palette = black base (`T.GLASS`), which DWM replaces with the blurred backdrop (`winutil.enable_glass`: acrylic
  accent on Win10, blur-behind on Win11, rounded corners on 11); never use pure #000000 for anything that must look
  solid. Themes (`theme.THEMES`) swap the accent (`T.GOLD*` names stay), surfaces and text: take colours from `T`
  (light tints in gfx from `SHEEN` / `GLINT`), never hard-code a warm hex. UI scale: `T.SCALE` = the Settings scale (to 250%) x Windows' display scale (`T.SCREEN`, never `T.DISPLAY`: that is the heading font; `winutil.display_scale`; the app is DPI-aware, so without it a 4K screen at 150% drew the 100% size; a saved window size follows a new display scale, `app.follow_display`); fonts follow Tk scaling; item pictures / placeholders / header glyphs take `T.px` sizes; pixel
  sizes that must grow with text go through `T.px(n)` at run time (not in default arguments). Both apply at start
  (`App.restart`). `widgets.card()` = rounded glass face (`gfx.card_img`) behind the children; `place()` measures inside padding.
* UI: gold is the single accent; item names use the game's rarity colours (`theme.rarity_color`); selection = glowing golden glass; hover = tiny
  light sweep. Keep it minimal. Animation must be optional (`cfg["animations"]`) and idle must cost nothing. Window drag: moves merged per idle turn (`App._drag_move`); on Windows 10 acrylic lags while a window moves, so `winutil.drag_glass` swaps to plain blur until release.
* **Tab switching:** visited tabs stay placed under the current one while the window is open (`App.show_tab`, taken down on
  hide / resize, `App._prewarm` after start-up). A hidden tab is still "mapped" for Tk: use `widgets.shown(w)`, never
  `winfo_ismapped()`, to decide whether to refresh or animate. `gfx.card_img` is cached: never draw on its result.
  Icons in lists use `icons.photo(..., lazy=True)` (decoded on a worker thread).
* **Checks never block each other:** `engine._busy` covers copying the item only (a check that held it through its search and a rate-limit wait swallowed every later hotkey, in 1.13.13); a replaced check's later steps are dropped by `App._stale` (state is not `engine.state`). The silent self-update was seen working in the owner's log (1.13.7 -> 1.13.13 at start-up).
* **Rate limit:** `_Limiter.wait` sleeps outside its lock (the footer bar reads `status()` meanwhile; holding it froze the window for the wait) and `status()["wait"]` includes a window wait, shown as a countdown.
* **Hotkeys:** read by `winutil.HotkeyPoller` (GetAsyncKeyState, not in the input path). Never install a low-level keyboard
  hook by default (the `keyboard` library; also its `is_pressed`): while one runs every key in the game waits for Python, and Ctrl /
  Alt lagged in game. Only "Block the check key" hooks, the check keys only (`winutil.hooked_hotkeys`). The copy lets go of the hotkey's Alt / Shift first (`clipboard.send_copy`: Ctrl+Alt+C is AltGr+C on many layouts, so Ctrl+Alt+D found no item), and a fired hotkey's key stays taken until it is let go (`HotkeyPoller.step`), so the still-held Ctrl+D is not a second check.
* **tkinter gotcha:** never name widget attributes `_w`, `master`, `children`, `tk`, `widgetName`, `_name` ... (Tk internals). It broke `RangeSlider` once.
* Tests must not touch the network or need a display; add a test with every behaviour change. Keep `README.md` UTF-8 (a Notepad save to UTF-16 made
  GitHub treat it as binary).

## Known unverified things (check against reality first)
* Checked in 1.13.10 (Dec 2026): poe.ninja answers Threads as type "Thread" (`ninja.THREAD_API_NAMES`, the others are only
  tried if it stops answering); the card icon fallback (`icons.DEFAULT_CARD_ICON`) is served by the CDN; map tokens hit their
  own lines on listed rare / blighted maps and nothing else of a rolled map (3.30 maps have no "Map Tier:" or
  "Item Quantity" line: the tier term is `"tier 1[4-6]"` on the name's "Map (Tier N)", quantity is "Atlas Drops:");
  Delirium reward types are `explicit.delirium_reward_*` on listed maps ("Delirium Reward Type: Currency").
* Map regex in the game itself: the 250-character limit (`mapregex.MAX_LEN`) and the special-map words
  (`mapregex.SPECIAL_TOKENS`) are unchecked; "tier 1" also hits T10-16 (said in the tab). Unique / Valdo maps' own text
  (flavour lines, names) can be hit by tokens; they are not rolled.
* Live search opens `<search url>/live`: not yet confirmed that the trade site starts live mode from that URL by itself
  (the page sits behind a bot check for automated browsers: confirm by hand).
  Atlas strategies come from public guides, not our own testing; the map ratings are Maps of Exile's (the map itself).
  The atlas tree file must be rebuilt when a league changes the tree.
  Strongbox-filled and calcified special maps are not in the regex data: their exact item text is still unknown.
  An Originator map is told by its implicit "Area is Influenced by the Originator's Memories" (`filters.is_originator_row`): kept ticked when every other map modifier is not, and the map keeps the Originator art (`engine._originator`); the copied text was assumed, not yet seen from the game.
* Your trades (`sales.py`) follow the trade site's whisper format and the log's "Trade accepted." / joined lines; not yet
  seen on a real log with trades.
* Fontin is not bundled (licence unclear); it is picked up automatically if installed or dropped into `assets/fonts`.

## Other tools
* Other open-source PoE tools may be read for ideas; never copy their code. **Do not name other price checkers anywhere
  in this repo** (code, comments, docs, commit messages) - the owner's wish.

## Next up (details in ROADMAP.md)
1. ~~Tiers / roll ranges~~ in 1.5 (from the copied text: `itemtext.rolls`, `filters.roll_position` / `unique_min` / `_tick_top_tiers`).
   Phase 2: Corruptions in 1.13, your trades from Client.txt in 1.13.10 (History > Your trades).
2. **Empty affix pseudo** ("# Empty Prefix/Suffix Modifiers") and cluster-jewel passive-count rules.
3. ~~Quick-price bubble~~ in 1.7 (`ui/quick.py`, `engine.check(quick=True)`, `state["quick"]` routes steps to it). 4. ~~Learned minimums~~ in 1.8 (`learning.looseness` / `apply_minimums`, `learned_min=True` rows get the bulb). 5. ~~UI scale + themes~~ in 1.9. 6. Exchange depth (how many listed at the best prices).
* In 1.0: combined stats (`pseudo.py`), variant OR groups (`count` min 1, badge `EXP+`), one listing per seller (`collapse`),
  "listed within" (`indexed`), 60 s search cache in `trade.search_and_fetch`.
* In 1.0.1: learned filter ticks (`learning.py`: context levels, empirical-Bayes shrinkage,
  7-week half-life; since 1.13.7 only your own changes from the shipped tick count, 5 of them (careful 10) on that kind of item, combined rows never; `learned=True` rows get a bulb; since 1.8 also minimums as "m:v:*" / "m:r:<row>" counters), listed-item details under a clicked seller (`trade.item_details`), close rules (a Ctrl+Alt+D window stays while the cursor wanders but closes on a click outside it and its side panels, `leave.clicked_away` / `App._poll_click_away`; pinned or moved by hand: never)
  in `ui/leave.py` + footer pin, links chip only for 6-socket classes. Tests import
  `tests/_isolate.py` first so they never write into the real `%LOCALAPPDATA%` folder.
