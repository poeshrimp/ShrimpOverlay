"""The price check's market side: listings (cheapest first), what was searched and the price spread, in a panel
that slides out beside the overlay - so the overlay itself holds the item and its filters and fits on one screen.
PriceTab builds its listing widgets into `self.inner`; this class only owns the window."""
from __future__ import annotations

from . import theme as T
from .sidepanel import SidePanel
from .widgets import ScrollFrame


class MarketPanel(SidePanel):
    W = 400

    def _build(self):
        self.scroll = ScrollFrame(self.body)
        self.scroll.pack(fill="both", expand=True, padx=(0, 2), pady=(6, 6))
        self.inner = self.scroll.body
        self.body.on_wheel = self.scroll.on_wheel              # the overlay's wheel handler walks up to this
        self.inner.configure(bg=T.GLASS)

    def to_top(self):
        self.scroll.to_top()

    def wraplength(self):
        """Text width inside the panel (listing details, messages)."""
        return self.W - 60


def wants_side(cfg) -> bool:
    return bool(cfg.get("listings_side", True))

