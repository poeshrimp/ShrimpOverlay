# Shrimp Overlay - roadmap

What the three tools people compare against do, what Shrimp already does, and what to build next. The competitor lists
below come from their public documentation / READMEs as read in December 2026 - treat them as a guide, not a spec.

* **Awakened PoE Trade** (and its PoE2 sibling **Exiled Exchange 2**): hotkey price check with per-modifier filters and
  rolls, bulk-exchange pricing for currency-like items, quick wiki / poedb lookups, stash-search helpers, small widgets
  (timer, notes, image strips), and the game's own typeface (Fontin) for names.
* **PoE Overlay** (Overwolf / community fork): price check + item info, map and item overlays, trade whispers and a
  currency / economy view.
* **Scalpel**: price check that remembers how you price, loot-filter editing and sync, regex generation for stash
  search, an economy audit, a divination-card explorer with expected value, macros, themes / UI scale, plugins.

## In Shrimp 1.0
Price check (clipboard) - filters and sliders for every modifier - ~30 combined stats like Awakened (resistances, attributes,
life / mana incl. Str / Int, ES, speed, crit, damage types, regen, leech, rarity) with the single mods kept visible - a mod also
matches its stronger forms (explicit|fractured, crafted|explicit|fractured; badge `EXP+`) - category search with every ticked
modifier (no silent fall-back to a base price) - one listing per seller, "only listings newer than" - realistic price vs floor with
outlier handling - stack totals - poe.ninja economy with 7-day trends - divination cards with drop locations - map-scry ranking -
history with full item detail and re-check - wiki / poedb hotkeys - rarity-coloured names - installer that updates itself at every
start - free, local, no accounts.

## Next (small, high value)
1. **Tiers and roll ranges** from a built-in modifier database (the main accuracy gap on rares) - see "Quality" below.
2. **Empty affix filter** ("# Empty Prefix / Suffix Modifiers", like Awakened) and cluster-jewel passive-count rules.
3. **Quick price**: a tiny result bubble (no window) for fast checks while mapping; the full window stays for deeper work.
4. **Remember how you price** - filters: done (`learning.py`, bulb). Still open: the roll position you prefer per item class.
5. **UI scale and theme** (the palette is already centralised in `shrimp/ui/theme.py`).
6. **Currency exchange depth**: show how many are listed at the top prices, not only the cheapest.

## In 1.4 (from reading PoE Overlay and the other tools again)
* **Trade companion**: trade whispers from Client.txt as a pop-up with invite / trade / thanks / busy / sold, "in your area".
* **Chat macros**: any command on a hotkey, `{last}` = last whisperer, several commands per key.
* **Dust on price checks** for uniques (exact ilvl / quality / influence).

## Next round (ideas, in order)
1. **Economy audit**: bulk retier a whole section of your loot filter from poe.ninja prices (div cards, uniques by base,
   currency, scarabs / Threads) with a preview of what moves, built on `filteredit` (one undoable override section).
2. **Map danger + stash regex**: read a copied map's mods, flag the ones you marked as deadly for your build, and build the
   regex for the map device / stash search (our own token search over the game's map mod texts).
3. **Socket recolour**: cheapest way to the colours you want (chromatic expected cost vs the bench recipes), from the item's
   requirements; shown on the price check of a socketed item.
4. **Stash grid highlight**: draw the trade card's "left 5, top 3" on the stash grid (calibrated once) so the item is found
   instantly - pairs with the trade companion.
5. **Price tag helper**: click a listing to copy a `~price` note at that price (or "undercut by 1").
6. **Trade stats**: sold-per-day from accepted trades in Client.txt, what sold and for how much.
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
* **Explainability**: a "why this price" line (which filters were on, which listings were ignored as outliers).
* **Speed**: parse -> show item immediately, price streams in; target under one second on a warm cache.
* **Accessibility**: UI scale, high-contrast theme, keyboard-only use.
