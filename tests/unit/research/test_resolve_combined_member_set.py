"""The combined-feature book's member-set resolver (todo 442, plan 2 T1). No database: the
registry reads (controls, stored 1d rows) are injected; the kernel registry is the code's own."""

import json

import pytest

from scripts.research import resolve_combined_member_set as resolver
from src.intelligence.research import null_battery_combined_features as nb

# Real kernel outputs: two price, one smc, and a control (origin "control" in the registry).
_FIXTURE = {"rsi_slow": 1148, "active_demand_zones": 858, "canary_noise_gaussian": 0}
_HEADER = {"config_projection_hash": "ab" * 32}


def _run(tmp_path, memory, *, controls, stored):
    src = tmp_path / "memory.json"
    src.write_text(
        json.dumps({"_header": _HEADER, "reach_bars": {}, "member_memory_sessions": memory})
    )
    out = tmp_path / "member_set.json"
    resolver.main([str(src), "--out", str(out)], reads=lambda cols: (set(controls), set(stored)))
    return json.loads(out.read_text())


def test_the_resolver_on_a_fixture_registry_writes_count_maximum_names_and_origins(tmp_path):
    body = _run(
        tmp_path,
        _FIXTURE,
        controls={"canary_noise_gaussian"},
        stored=set(_FIXTURE),
    )
    assert body["columns"] == ["active_demand_zones", "rsi_slow"]
    assert body["members"] == 2 and body["max_member_memory"] == 1148
    assert body["memory_sessions"] == {"active_demand_zones": 858, "rsi_slow": 1148}
    assert body["origin"] == {"active_demand_zones": "smc", "rsi_slow": "price"}
    assert body["controls_excluded"] == ["canary_noise_gaussian"] and body["candidates"] == 3
    assert body["config_projection_hash"] == _HEADER["config_projection_hash"]  # R18, carried
    # the file is what the battery reads, and it round-trips to the same member set
    ms = nb.MemberSet.from_json(body)
    assert (ms.members, ms.max_member_memory) == (2, 1148)


def test_a_control_is_dropped_by_its_flag_and_never_by_its_name(tmp_path):
    body = _run(tmp_path, _FIXTURE, controls=set(), stored=set(_FIXTURE))
    assert "canary_noise_gaussian" in body["columns"]  # unflagged, so it stays


def test_a_column_with_no_stored_1d_rows_is_refused(tmp_path):
    with pytest.raises(ValueError, match="no stored 1d row.*rsi_slow"):
        _run(
            tmp_path,
            _FIXTURE,
            controls={"canary_noise_gaussian"},
            stored={"active_demand_zones", "canary_noise_gaussian"},
        )


def test_an_unknown_or_recorder_refused_column_is_refused():
    origins = {"a": "price", "r": "regime"}
    with pytest.raises(ValueError, match="not in the kernel registry.*'zz'"):
        resolver.resolve(
            {"a": 1, "zz": 2}, controls=(), origins=origins, stored={"a", "zz"}, inadmissible=()
        )
    with pytest.raises(ValueError, match="refused by the sweep recorder.*'r'"):
        resolver.resolve(
            {"a": 1, "r": 2}, controls=(), origins=origins, stored={"a", "r"}, inadmissible={"r"}
        )


def test_the_recorder_refusals_are_the_recorders_own():
    # regime origin and path-dependent columns are refused by the recorder's own rule
    from src.intelligence.features.contract.registry import default_registry

    refused = resolver.recorder_inadmissible(["rsi_slow", "regime_volatility"], default_registry())
    assert refused == {"regime_volatility"}


@pytest.mark.parametrize(
    "raw",
    [
        _FIXTURE,
        {"reach_bars": _FIXTURE},
        {"memory_sessions": _FIXTURE},
        [1, 2],
        {"member_memory_sessions": _FIXTURE},
        {"_header": {"config": "defaults"}, "member_memory_sessions": _FIXTURE},
    ],
    ids=["flat map", "reach only", "old key", "not a map", "no header", "defaults capture"],
)
def test_only_the_captures_member_memory_map_is_read(tmp_path, raw):
    """A flat map or a reach map does not say it holds member memory (reach plus max_age_rows):
    refused, so the capture's reach (one session short) is never read as member memory."""
    src = tmp_path / "memory.json"
    src.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="member_memory_sessions|config_projection_hash"):
        resolver.main([str(src), "--out", str(tmp_path / "out.json")], reads=lambda cols: ({}, {}))


def test_the_database_reads_refuse_outside_the_heavy_slot(tmp_path, monkeypatch):
    monkeypatch.delenv("GUARDED_STAGE", raising=False)
    src = tmp_path / "memory.json"
    src.write_text(json.dumps({"_header": _HEADER, "member_memory_sessions": _FIXTURE}))
    with pytest.raises(SystemExit, match="member_set_launch.sh"):
        resolver.main([str(src), "--out", str(tmp_path / "out.json")])
    assert not (tmp_path / "out.json").exists()
    resolver.require_heavy_slot("member_set")  # the launcher's label passes
    monkeypatch.setenv("GUARDED_STAGE", "member_set")
    from src.config.settings import Settings

    assert Settings().guarded_stage == "member_set"  # the label reaches the job through Settings
