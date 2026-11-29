"""Unit tests for ServiceAuditor -- TDD.

Uses __new__ pattern (service test convention) to bypass __init__.
Tests: DAG ordering, systemctl output parsing, which units are judged, the report-only
transition machine (down, degraded, recovered; never a restart), the service-up gauge,
DB event schema, dynamic discovery.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _make_agent():
    from services.service_auditor import ServiceAuditor

    agent = ServiceAuditor.__new__(ServiceAuditor)
    agent.name = "service_auditor_agent"
    agent._stop_event = asyncio.Event()
    agent.logger = MagicMock()
    agent.tracer = MagicMock()
    agent.settings = MagicMock(env_name="")
    agent._db_pool = AsyncMock()
    agent._config_cache = {}
    agent._service_states = {}
    return agent


# -- DAG order ────────────────────────────────────────────────────────────────


def test_dag_order_covers_required_services():
    from services.service_auditor import _DAG_ORDER

    required = {
        "indicagent-bar-replay",
        "indicagent-provider-merger",
        "indicagent-bar-aggregator",
        "indicagent-bar-auditor",
        # indicagent-parity-auditor and indicagent-feature-snapshot-writer removed:
        # these services do not exist in the live system (not in /etc/systemd/system/).
    }
    units = set(_DAG_ORDER.keys())
    assert not required - units, f"Missing from _DAG_ORDER: {required - units}"


def test_dag_order_has_at_least_20_entries():
    from services.service_auditor import _DAG_ORDER

    assert len(_DAG_ORDER) >= 20


def test_dag_order_sources_before_sinks():
    from services.service_auditor import _DAG_ORDER

    assert _DAG_ORDER["indicagent-bar-replay"] < _DAG_ORDER["indicagent-provider-merger"]
    assert _DAG_ORDER["indicagent-provider-merger"] < _DAG_ORDER["indicagent-bar-aggregator"]


# -- systemctl parsing ─────────────────────────────────────────────────────────


def test_parse_systemctl_show_splits_units_into_blocks():
    from services.service_auditor import UnitStatus, _parse_systemctl_show

    output = (
        "Id=indicagent-api.service\nActiveState=failed\nSubState=start-limit-hit\n"
        "UnitFileState=enabled\nType=simple\nNRestarts=7\nRestart=always\n\n"
        "Id=indicagent-ic-measure.service\nActiveState=inactive\nSubState=dead\n"
        "UnitFileState=static\nType=oneshot\nNRestarts=\n"
    )
    assert _parse_systemctl_show(output) == {
        "indicagent-api": UnitStatus("failed", "start-limit-hit", "enabled", "simple", 7, "always"),
        "indicagent-ic-measure": UnitStatus("inactive", "dead", "static", "oneshot", 0, "unknown"),
    }


def test_parse_systemctl_show_empty():
    from services.service_auditor import _parse_systemctl_show

    assert _parse_systemctl_show("") == {}


@pytest.mark.parametrize(
    ("active", "up"),
    [("active", True), ("reloading", True), ("activating", False), ("failed", False)],
)
def test_reloading_counts_as_up(active, up):
    from services.service_auditor import UnitStatus

    assert UnitStatus(active, "x", "enabled", "simple").up is up


def test_every_daemon_unit_restarts_itself():
    """The auditor restarts nothing (todo 693), so every non-oneshot daemon in production/systemd
    declares Restart=always or on-failure, except a unit whose exit is its normal end."""
    from pathlib import Path

    finite = {"indicagent-bar-replay.service": "a replay exits when its window is replayed"}
    missing = []
    for path in sorted(Path("production/systemd").glob("indicagent-*.service")):
        props = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
        if props.get("Type", "simple") == "oneshot" or path.name in finite:
            continue
        if props.get("Restart") not in ("always", "on-failure"):
            missing.append(f"{path.name}: Restart={props.get('Restart')}")
    assert not missing, missing


@pytest.mark.parametrize(
    ("file_state", "unit_type", "judged"),
    [
        ("enabled", "simple", True),
        ("enabled", "notify", True),
        ("disabled", "simple", False),  # a dormant streaming daemon: neither down nor watched
        ("enabled", "oneshot", False),  # inactive between runs by design
        ("static", "oneshot", False),
    ],
)
def test_only_enabled_daemons_are_judged(file_state, unit_type, judged):
    from services.service_auditor import UnitStatus

    status = UnitStatus("inactive", "dead", file_state, unit_type, restart_policy="always")
    assert status.judged is judged


def test_a_finite_unit_is_not_judged():
    """Restart=no marks a unit that exits when its work ends (bar-replay): never reported down."""
    from services.service_auditor import UnitStatus

    assert not UnitStatus("inactive", "dead", "enabled", "simple", restart_policy="no").judged


def test_the_auditor_loads_its_own_apr_keys():
    from services.service_auditor import ServiceAuditor

    with (
        patch("services.service_auditor.get_settings"),
        patch("src.core.agent.base.BaseDaemon.__init__", return_value=None),
    ):
        agent = ServiceAuditor()
    assert "infra.service_auditor." in agent._config_prefixes
    assert "alert.lag." in agent._config_prefixes


# -- Dynamic discovery ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_discover_services_returns_sorted_list():
    """_discover_services() parses systemctl output and sorts by DAG order."""
    agent = _make_agent()

    # Mock systemctl output: bar-auditor (dag 3) before bar-replay (dag 1)
    mock_stdout = (
        b"indicagent-bar-auditor.service loaded active running\n"
        b"indicagent-bar-replay.service loaded active running\n"
        b"indicagent-api.service loaded active running\n"
    )

    mock_proc = AsyncMock()
    mock_proc.communicate = AsyncMock(return_value=(mock_stdout, b""))

    with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
        result = await agent._discover_services()

    # Should be sorted by DAG order: bar-replay (1) < bar-auditor (3) < api (10)
    # Unit names are normalized (stripped of .service suffix) to match _DAG_ORDER keys
    assert result[0] == "indicagent-bar-replay"
    assert result[1] == "indicagent-bar-auditor"
    assert result[2] == "indicagent-api"


@pytest.mark.asyncio
async def test_discover_services_empty_output():
    """_discover_services() handles empty systemctl output gracefully."""
    agent = _make_agent()

    mock_proc = AsyncMock()
    mock_proc.communicate = AsyncMock(return_value=(b"", b""))

    with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
        result = await agent._discover_services()

    assert result == []


@pytest.mark.asyncio
async def test_discover_services_strips_bullet_prefix_from_failed_units():
    """_discover_services() handles ● bullet prefix on failed units."""
    agent = _make_agent()

    mock_stdout = (
        b"\xe2\x97\x8f indicagent-bar-auditor.service loaded failed failed\n"
        b"indicagent-bar-replay.service loaded active running\n"
    )

    mock_proc = AsyncMock()
    mock_proc.communicate = AsyncMock(return_value=(mock_stdout, b""))

    with patch("asyncio.create_subprocess_exec", return_value=mock_proc):
        result = await agent._discover_services()

    assert "indicagent-bar-auditor" in result
    assert "indicagent-bar-replay" in result


# -- Cycle and service-up gauge ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_check_once_gauges_judged_units_only_and_restarts_nothing():
    """One cycle: enabled daemons get 1 or 0 and their NRestarts, disabled and oneshot units are
    absent, a unit judged last cycle and gone now drops out, and no subprocess runs."""
    import services.service_auditor as svc
    from services.service_auditor import ServiceState, UnitStatus

    agent = _make_agent()
    agent._lag_thresholds = {}
    agent._emit_health_event = AsyncMock()
    agent._fetch_prometheus_lag = AsyncMock(return_value={})
    statuses = {
        "indicagent-compression-auditor": UnitStatus(
            "active", "running", "enabled", "notify", 2, "always"
        ),
        "indicagent-api": UnitStatus("failed", "failed", "enabled", "simple", 9, "always"),
        "indicagent-bar-replay": UnitStatus("inactive", "dead", "disabled", "simple"),
        "indicagent-ic-measure": UnitStatus("inactive", "dead", "static", "oneshot"),
    }
    agent._discover_services = AsyncMock(return_value=list(statuses))
    agent._read_unit_statuses = AsyncMock(return_value=statuses)
    agent._service_states["indicagent-removed"] = ServiceState(last_known_state="down")
    svc._snapshot["up"] = {"indicagent-removed": 0}

    with patch("asyncio.create_subprocess_exec") as exec_mock:
        await agent._check_once()

    exec_mock.assert_not_called()
    assert svc._snapshot["up"] == {"indicagent-compression-auditor": 1, "indicagent-api": 0}
    assert svc._snapshot["restarts"] == {"indicagent-compression-auditor": 2, "indicagent-api": 9}
    assert "indicagent-removed" not in agent._service_states
    events = [
        (c.kwargs["service"], c.kwargs["event_type"])
        for c in agent._emit_health_event.call_args_list
    ]
    assert events == [("indicagent-api", "down")]


@pytest.mark.asyncio
async def test_gauges_update_even_when_event_writes_and_lag_fail():
    """A database outage (event write raises) and a Prometheus outage never freeze the gauges,
    and one unit's failed write does not stop the next unit's."""
    import services.service_auditor as svc
    from services.service_auditor import UnitStatus

    agent = _make_agent()
    agent._lag_thresholds = {}
    agent._emit_health_event = AsyncMock(side_effect=RuntimeError("db down"))
    agent._fetch_prometheus_lag = AsyncMock(side_effect=RuntimeError("prometheus down"))
    statuses = {
        "indicagent-api": UnitStatus(
            "failed", "failed", "enabled", "simple", restart_policy="always"
        ),
        "indicagent-dashboard": UnitStatus(
            "failed", "failed", "enabled", "simple", restart_policy="always"
        ),
    }
    agent._discover_services = AsyncMock(return_value=list(statuses))
    agent._read_unit_statuses = AsyncMock(return_value=statuses)

    await agent._check_once()

    assert svc._snapshot["up"] == {"indicagent-api": 0, "indicagent-dashboard": 0}
    assert agent._emit_health_event.await_count == 2


@pytest.mark.asyncio
async def test_systemd_read_failure_empties_the_gauges():
    """A hung or failing systemctl never leaves a stale value standing: the series goes absent
    so ServiceUpAbsent fires."""
    import services.service_auditor as svc

    agent = _make_agent()
    agent._discover_services = AsyncMock(side_effect=TimeoutError())
    svc._snapshot["up"] = {"indicagent-api": 1}
    svc._snapshot["restarts"] = {"indicagent-api": 0}

    await agent._check_once()

    assert svc._snapshot == {"up": {}, "restarts": {}}


@pytest.mark.asyncio
async def test_unknown_lag_keeps_a_degraded_unit_degraded():
    from services.service_auditor import ServiceState

    agent = _make_agent()
    agent._service_states["indicagent-bar-auditor"] = ServiceState(last_known_state="degraded")
    agent._emit_health_event = AsyncMock()

    await agent._evaluate("indicagent-bar-auditor", _st(), None, 1000)

    agent._emit_health_event.assert_not_called()
    assert agent._service_states["indicagent-bar-auditor"].last_known_state == "degraded"


@pytest.mark.asyncio
async def test_a_hung_systemctl_is_killed_and_reaped():
    from services.service_auditor import ServiceAuditor

    agent = _make_agent()
    agent._config_cache["infra.service_auditor.subprocess_timeout_seconds"] = 0.01
    proc = MagicMock()
    proc.communicate = AsyncMock(side_effect=asyncio.Event().wait)  # never returns
    proc.wait = AsyncMock()
    with (
        patch("asyncio.create_subprocess_exec", AsyncMock(return_value=proc)),
        pytest.raises(TimeoutError),
    ):
        await ServiceAuditor._run_systemctl(agent, "show")
    proc.kill.assert_called_once()
    proc.wait.assert_awaited_once()


def test_the_auditor_cannot_restart_a_unit():
    """Report only (todo 693): no restart path exists in the module."""
    import inspect

    import services.service_auditor as svc

    source = inspect.getsource(svc)
    assert '"start"' not in source and "reset-failed" not in source


# -- Phase 106 regression tests ────────────────────────────────────────────────


def test_all_live_services_in_dag_order():
    """9 services added in 106-02 are present in _DAG_ORDER with expected priorities."""
    from services.service_auditor import _DAG_ORDER

    # Infrastructure sentinels: priority 0
    assert _DAG_ORDER["indicagent-redpanda-ready"] == 0
    assert _DAG_ORDER["indicagent-redpanda-watchdog"] == 0
    # Oneshot/analytics tier: priority 8
    assert _DAG_ORDER["indicagent-ic-measure"] == 8
    # API / dashboard: priority 10
    assert _DAG_ORDER["indicagent-api"] == 10
    assert _DAG_ORDER["indicagent-dashboard"] == 10


def test_lag_thresholds_cover_consumers():
    """Lag threshold keys for graduation-compute etc. must be in the migration SQL.

    Phase 109 Plan 05 Task 3: _LAG_THRESHOLDS was removed and replaced with
    config_state rows (alert.lag.*). This test verifies the migration contains
    the expected keys for the consumers that previously had entries.
    """
    migration_path = "production/migrations/103_config_foundation.sql"
    with open(migration_path) as f:
        migration_sql = f.read()

    assert "alert.lag.graduation-compute" in migration_sql
    # graduation-writer and signal-metrics-writer ARE Kafka consumers
    assert "alert.lag.graduation-writer" in migration_sql
    assert "alert.lag.signal-metrics-writer" in migration_sql


def test_service_auditor_has_unique_highest_priority():
    """service-auditor must have a strictly higher priority than all monitored services.

    Sharing a priority wave with monitored services means the auditor could be
    restarted mid-cascade alongside the services it is supposed to restart.
    """
    from services.service_auditor import _DAG_ORDER

    auditor_priority = _DAG_ORDER["indicagent-service-auditor"]
    other_priorities = {k: v for k, v in _DAG_ORDER.items() if k != "indicagent-service-auditor"}
    assert all(
        auditor_priority > p for p in other_priorities.values()
    ), f"service-auditor priority {auditor_priority} must exceed all other service priorities"


# -- Transitions (report only) ─────────────────────────────────────────────────


def _st(active="active", sub="running"):
    from services.service_auditor import UnitStatus

    return UnitStatus(active, sub, "enabled", "simple", restart_policy="always")


@pytest.mark.asyncio
async def test_healthy_service_no_event():
    agent = _make_agent()
    agent._emit_health_event = AsyncMock()

    await agent._evaluate("indicagent-bar-auditor", _st(), 0, 1000)

    agent._emit_health_event.assert_not_called()


@pytest.mark.asyncio
async def test_down_service_emits_one_down_event_per_transition():
    agent = _make_agent()
    agent._emit_health_event = AsyncMock()

    await agent._evaluate("indicagent-bar-auditor", _st("failed", "start-limit-hit"), 0, 1000)
    await agent._evaluate("indicagent-bar-auditor", _st("failed", "start-limit-hit"), 0, 1000)

    agent._emit_health_event.assert_called_once()
    kwargs = agent._emit_health_event.call_args.kwargs
    assert kwargs["event_type"] == "down"
    assert kwargs["reason"] == "failed/start-limit-hit"


@pytest.mark.asyncio
async def test_high_lag_degrades_after_two_checks():
    agent = _make_agent()
    agent._emit_health_event = AsyncMock()

    await agent._evaluate("indicagent-bar-auditor", _st(), 2000, 1000)
    assert agent._service_states["indicagent-bar-auditor"].degraded_check_count == 1
    agent._emit_health_event.assert_not_called()

    await agent._evaluate("indicagent-bar-auditor", _st(), 2000, 1000)
    await agent._evaluate("indicagent-bar-auditor", _st(), 2000, 1000)
    assert [c.kwargs["event_type"] for c in agent._emit_health_event.call_args_list] == ["degraded"]


@pytest.mark.asyncio
async def test_recovery_emits_recovered_event_with_duration():
    from services.service_auditor import ServiceState

    agent = _make_agent()
    state = ServiceState(
        last_known_state="down", unhealthy_since=datetime.now(UTC) - timedelta(seconds=120)
    )
    agent._service_states["indicagent-bar-auditor"] = state
    agent._emit_health_event = AsyncMock()

    await agent._evaluate("indicagent-bar-auditor", _st(), 0, 1000)

    agent._emit_health_event.assert_called_once()
    kwargs = agent._emit_health_event.call_args.kwargs
    assert kwargs["event_type"] == "recovered"
    assert kwargs["duration_degraded_s"] >= 100
    assert state.last_known_state == "healthy" and state.unhealthy_since is None


# -- DB persistence ────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_emit_health_event_inserts_correct_schema():
    agent = _make_agent()
    mock_conn = AsyncMock()
    agent._db_pool.acquire = MagicMock(
        return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        )
    )
    await agent._emit_health_event(
        service="indicagent-bar-auditor",
        event_type="down",
        previous_state="healthy",
        reason="failed/start-limit-hit",
        lag_messages=None,
        duration_degraded_s=None,
    )

    mock_conn.execute.assert_called_once()
    sql_and_args = mock_conn.execute.call_args[0]
    assert "service_health_events" in sql_and_args[0]
    assert "indicagent-bar-auditor" in sql_and_args
    assert "down" in sql_and_args
