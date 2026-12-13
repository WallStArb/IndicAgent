"""Tests for OTel metrics (Phase 67 Task 3, updated for OTel in Phase 083-03)."""

# ---------------------------------------------------------------------------
# Phase-105 regression: latency instruments expose .record()
# ---------------------------------------------------------------------------


class TestLatencyMetricInstrumentTypes:
    """Latency/histogram instruments must expose .record() not .add().

    Phase-105 HF-4: OTel histograms created via create_histogram() expose .record().
    Using .add() on a histogram is incorrect — histograms measure distributions
    (latency, response time), not cumulative totals.

    Regression: PLUGIN_DURATION_MS must use .record() at its call sites, and the
    instrument must expose this method.
    """

    def test_plugin_duration_ms_exposes_record(self):
        from src.observability.metrics import PLUGIN_DURATION_MS

        assert hasattr(PLUGIN_DURATION_MS, "record"), (
            "PLUGIN_DURATION_MS must be a histogram (expose .record()) "
            "for latency distribution measurement"
        )
        PLUGIN_DURATION_MS.record(5.0, {"plugin_name": "test", "tier": "i1"})
