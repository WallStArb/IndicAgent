from datetime import UTC, datetime

from src.providers.base import OHLCVBar


class TestOHLCVBar:
    def test_bar_creation(self):
        bar = OHLCVBar(
            symbol="ESH6",
            timeframe="1m",
            timestamp=datetime(2026, 2, 21, 10, 0, tzinfo=UTC),
            open=5100.0,
            high=5105.0,
            low=5098.0,
            close=5102.0,
            volume=1500,
            source="ibkr",
        )
        assert bar.timeframe == "1m"
        assert bar.high == 5105.0
