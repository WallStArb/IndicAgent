"""
Tests for Settings class after Plan 091-04 instrument registry migration.

Settings no longer has a contracts field or build_contracts() validator.
Instrument config lives in the DB; get_active_contracts() is the access point.
"""

import pytest

from src.config.settings import Settings, instrument_from_instruments_row


class TestSettingsHasNoContracts:
    """Verify that Settings no longer has a contracts field (Plan 091-04)."""

    def test_settings_instantiation(self):
        """Settings() should succeed without a contracts field."""
        s = Settings()
        assert s is not None

    def test_settings_has_no_contracts_attribute(self):
        """Lock-in test: Settings must not have a contracts attribute post Plan 091-04."""
        s = Settings()
        assert not hasattr(s, "contracts"), "Settings.contracts removed; use get_active_contracts()"


# ---------------------------------------------------------------------------
# Plan 067-01 Task 2: Alerting Settings Fields
# ---------------------------------------------------------------------------


# instrument_from_instruments_row (moved from the deleted CacheManager's tests, todo 509)


def _smh_contract(**extra) -> dict:
    return {
        "symbol": "SMH",
        "asset_class": "equity",
        "exchange": "SMART",
        "sector": "technology",
        "session_id": "nyse",
        **extra,
    }


def test_instrument_row_sector_comes_from_the_classification():
    inst = instrument_from_instruments_row("SMH", "SMH", _smh_contract(), "Information Technology")
    assert inst.sector == "Information Technology"


def test_instrument_row_without_a_current_assignment_is_unclassified():
    inst = instrument_from_instruments_row("SMH", "SMH", _smh_contract(), None)
    assert inst.sector == "indicagent_v1:unclassified"


def test_instrument_row_missing_session_id_raises():
    """No guessed session: the old default named a session absent from SESSION_REGISTRY."""
    contract = _smh_contract()
    del contract["session_id"]
    with pytest.raises(ValueError, match="session_id"):
        instrument_from_instruments_row("SMH", "SMH", contract, None)
