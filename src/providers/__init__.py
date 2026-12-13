"""
IndicAgent data providers.

Usage:
    from src.providers import history_leaf
    from src.providers.base import OHLCVBar
"""

from src.providers.base import (
    FetchBudget,
    HistoryPage,
    HistoryProvider,
    HistoryRequest,
    NoDataVerdict,
    OHLCVBar,
)

__all__ = [
    "FetchBudget",
    "HistoryPage",
    "HistoryProvider",
    "HistoryRequest",
    "NoDataVerdict",
    "OHLCVBar",
    "history_leaf",
]


def history_leaf(name: str, settings=None, **kwargs) -> HistoryProvider:
    """The vendor-name seam for batch history (phase 190): callers dispatch through
    this factory and the HistoryProvider protocol, never a concrete leaf (the same
    fence the boundary test enforces on imports). A new vendor is one leaf module
    plus one entry here."""
    if name == "alpaca":
        from src.providers.alpaca import AlpacaProvider

        return AlpacaProvider(settings=settings, **kwargs)
    raise ValueError(f"no history leaf for vendor {name!r}; known: alpaca")
