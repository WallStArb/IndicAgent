"""Lead ruling R18 (todo 442, plan 2): member memories are captured under the config the runner
reads, the stored 1d batches' provenance, never the code defaults. These tests fail if the
capture's config source and the runner's ever diverge. No database is read."""

from __future__ import annotations

import asyncio
import dataclasses
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts.research import capture_member_memory as cap
from scripts.research import generate_combined_feature_spec as gen
from src.intelligence.features.contract.registry import default_registry
from src.intelligence.features.feature_factory_config import FeatureFactoryConfig
from src.intelligence.research import feature_inputs as fi
from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import runner as runner_mod
from src.intelligence.research import snapshot
from src.intelligence.research.spec import parse_spec_text
from tests.unit.research.test_feature_inputs import _batch

FIXTURE = Path(__file__).parent / "fixtures" / "member_memory_199.json"
_CAPTURE = json.loads(FIXTURE.read_text())
_HEADER = _CAPTURE["_header"]
BLOCK = {
    "projection": _HEADER["config_projection"],
    "projection_hash": _HEADER["config_projection_hash"],
}
PIN = BLOCK["projection_hash"]
_LO, _HI = datetime(2003, 1, 1, tzinfo=UTC), datetime(2026, 12, 1, tzinfo=UTC)


def _batches() -> list[dict]:
    """Stored batches under the fixture's projection, one starting late (as in the database)."""
    return [
        _batch("b1", symbols=("AAA", "BBB"), start=_LO, end=_HI, snapshot=BLOCK["projection"]),
        _batch(
            "b2",
            symbols=("CCC",),
            start=datetime(2012, 1, 1, tzinfo=UTC),
            end=_HI,
            snapshot=BLOCK["projection"],
        ),
    ]


def _defaults() -> FeatureFactoryConfig:
    """Every window at its code default (the pre-R18 capture), the HMM keys, which have no
    default, from the provenance config."""
    hmm = fi.feature_config(BLOCK).hmm
    values = {f.metadata["apr_key"]: getattr(hmm, f.name) for f in dataclasses.fields(hmm)}
    return FeatureFactoryConfig.from_values(lambda key, default: values.get(key, default))


class _Pool:
    def __init__(self, rows):
        self.rows = rows

    async def fetch(self, *_args):
        return self.rows


def _runner_config(batches, symbols) -> FeatureFactoryConfig:
    """The config the runner's own reader (`snapshot._tf_configs`) builds from these batches."""
    req = snapshot.SourceRequest(cap.TF, PIN, (), False)
    lo, hi = datetime(2012, 1, 2, tzinfo=UTC), cap._day(gen.END_EXCLUSIVE)
    found = asyncio.run(
        snapshot._tf_configs(_Pool(batches), [req], symbols, {cap.TF: (lo, hi)}, default_registry())
    )
    return found[cap.TF]["config"]


def test_the_capture_config_is_the_runners_config_for_the_same_batches():
    batches = _batches()
    block = cap.provenance_block(batches, PIN)
    assert block["projection_hash"] == PIN
    ours = cap.config_of(block)
    assert ours == _runner_config(batches, ["AAA", "BBB", "CCC"])
    assert ours != _defaults()


def test_a_pin_other_than_the_stored_projection_refuses():
    with pytest.raises(fi.FeatureInputRefused, match="config_projection_hash pin"):
        cap.provenance_block(_batches(), "ab" * 32)
    with pytest.raises(fi.FeatureInputRefused, match="no completed"):
        cap.provenance_block([], PIN)


def test_batches_that_disagree_on_the_projection_refuse():
    other = {**BLOCK["projection"], "momentum_zscore_window": 7}
    batches = [*_batches(), _batch("b3", start=_LO, end=_HI, snapshot=other)]
    with pytest.raises(fi.FeatureInputRefused, match="disagree"):
        cap.provenance_block(batches, PIN)


def test_the_fixture_is_the_capture_under_its_recorded_projection():
    """Re-capturing the fixture's names under its header's projection gives its three maps."""
    names = sorted(_CAPTURE["member_memory_sessions"])
    again = cap.body(names, BLOCK, {k: _HEADER[k] for k in ("script", "registry_pin")})
    for key in ("reach_bars", "member_memory_sessions", "effective_memory_bars"):
        assert again[key] == _CAPTURE[key], key


def test_the_runner_computes_the_fixtures_memories_under_the_same_config():
    """The declared rows the generator writes (R14) pass the runner's memory check under the
    provenance config, and would not under the code defaults (the R18 defect)."""
    memory = _CAPTURE["member_memory_sessions"]
    member_set = nb.member_set_from_registry(memory, controls=(), origins={c: "x" for c in memory})
    family = parse_spec_text(gen.family_text(member_set, PIN, gen.scoring_rules(_sessions(), 100)))
    runner_mod._check_member_memory(family, {"1d": fi.feature_config(BLOCK)})
    with pytest.raises(runner_mod.RunRefused, match="declared_memory_rows"):
        runner_mod._check_member_memory(family, {"1d": _defaults()})


def _sessions():
    from tests.unit.research.test_generate_combined_feature_spec import SESSIONS

    return SESSIONS
