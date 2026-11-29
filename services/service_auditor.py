"""ServiceAuditor -- reports the health of every enabled indicagent daemon. Report only.

Each cycle (every 30 s) it reads systemd for every indicagent service unit and judges only the
enabled, non-oneshot ones: a disabled unit (a dormant streaming daemon) is neither down nor
watched, and a oneshot is judged by its own job_completed_total alerts. For each judged unit it

  - sets indicagent_service_up{unit} to 1 when ActiveState is active, else 0 (the series the
    ServiceDown alert reads; a unit that stops being judged drops out of the gauge), and
  - sets indicagent_service_restarts{unit} to systemd's NRestarts (automatic Restart= restarts,
    the crash-loop signal a 30 s up/down sample can miss), and
  - writes a service_health_events row on a transition: down, degraded (consumer lag above its
    alert.lag.* threshold on two consecutive checks), recovered (with the time spent unhealthy).

It never restarts anything (todo 693, 2026-11-28): restarts belong to each unit's systemd
Restart= policy, and the auditor runs as an unprivileged user that cannot start units anyway.
Alert rules: ServiceDown, ServiceCrashLooping, ServiceUpAbsent (production/alertmanager-rules.yml).
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

import _path_bootstrap  # noqa: F401 -- project root on sys.path
import aiohttp
import asyncpg

from src.config.settings import get_settings
from src.core.agent.base import BaseDaemon
from src.core.database_manager import create_pool as create_db_pool
from src.observability.metrics import unit_snapshot_gauge

_PROMETHEUS_URL_KEY = "infra.service_auditor.prometheus_query_url"
_PROMETHEUS_TIMEOUT_KEY = "infra.service_auditor.prometheus_timeout_seconds"
_CHECK_INTERVAL_KEY = "infra.service_auditor.check_interval_seconds"
_DEGRADED_CHECKS_KEY = "infra.service_auditor.degraded_checks"


# ---------------------------------------------------------------------------
# DAG topology: unit name -> DAG layer (lower = upstream); the registry of every indicagent
# unit (CLAUDE.md, Service DAG). The auditor sorts its report by it and restarts nothing.
# Changes rarely -- much smaller than the old ServiceSpec registry.
_DAG_ORDER: dict[str, int] = {
    # Priority 0 — infrastructure sentinels: must exist before any consumer starts
    "indicagent-redpanda-ready": 0,  # infra tier: Redpanda readiness sentinel
    "indicagent-redpanda-watchdog": 0,  # infra tier: Redpanda liveness watchdog
    "indicagent-timescaledb-ready": 0,  # infra tier: TimescaleDB readiness sentinel
    # Layer 1 — data ingestion
    "indicagent-bar-replay": 1,  # priority 1: alternate data source; the root of the streaming chain
    "indicagent-provider-merger": 2,  # priority 2: downstream of bar-replay (1)
    # Layer 2 — bar processing
    "indicagent-bar-aggregator": 3,  # priority 3: downstream of provider-merger (2)
    "indicagent-bar-auditor": 3,  # priority 3: parallel with bar-aggregator (3)
    # Timer-triggered oneshot analytics (inactive between runs is correct — not failures)
    # Phase 138 IC pipeline oneshots (inactive between IC pipeline runs is correct)
    "indicagent-ic-measure": 8,  # oneshot; fresh IC jobs -> feature_ic_scores via bulk_load (phase 186, D-17)
    "indicagent-feature-lifecycle": 8,  # oneshot (todo 402); feature_ic_scores -> concept_evaluation + concept_registry
    # Phase 185 D2b derived grid (plan 11): tradeable 5m -> derived 15m/1h + digests.
    # Oneshot with no timer: the IBKR history fetcher runs the grid stage after a run that
    # inserted 5m rows (phase 189); inactive between runs is correct.
    "indicagent-bar-derivation": 8,  # Phase 185 oneshot; archive-verify-delete-insert per symbol
    # Todo 480: external economic series (FRED, NY Fed); no upstream unit, a daily timer, no
    # Kafka. Ordered with the other oneshots; inactive between runs is correct.
    "indicagent-economic-series-writer": 8,  # oneshot; FRED + NY Fed -> economic_series_observation
    # Phase 185 D7 (plan 23): reconciliation audit; reads only, reports to integrity_monitor
    # and Prometheus. Its own daily timer since the 189-06 cutover.
    "indicagent-bar-reconciliation-audit": 8,  # oneshot; inactive between runs is correct
    # Phase 187 plan 13: nightly render of docs/research/research-ledger.md from the database.
    # A oneshot with no Kafka consumer, so no alert.lag.* key (oneshots carry
    # no lag entry); plan 16 replaces _DAG_ORDER with the manifest.
    "indicagent-research-ledger-render": 8,  # oneshot; DB -> research-ledger.md, commits on change
    # Massive flat-file archive and its raw load; a daily timer, no Kafka, so no alert.lag.* key.
    "indicagent-massive-nightly": 8,  # oneshot; vendor listing -> archive -> ohlcv_raw (massive)
    # Layer 7 — audit, parity, alerting (observe everything, act on anomalies)
    "indicagent-alerting-agent": 9,  # priority 9: depends on all above for alert sources
    "indicagent-dlq-drain": 9,  # priority 9: writes DLQ topics from all above layers to dlq_events
    "indicagent-compression-auditor": 9,  # priority 9: DB-only, no pipeline dependency beyond TimescaleDB (tier 0); todo 233
    # Phase 109 services (config foundation + self-healing engine).
    # Lag thresholds for these units, when needed, will be seeded into config_state
    # under alert.lag.* keys by Plan 05 Task 3.
    "indicagent-config-service": 9,  # priority 9: OPS config HTTP API (port 9001)
    "indicagent-outbox-dispatcher": 9,  # priority 9: transactional outbox -> Kafka publisher
    "indicagent-self-healing-agent": 9,  # priority 9: Alertmanager webhook + remediation engine
    # Layer 8 — top-level services (API, dashboard — always-on, no DAG dependency)
    "indicagent-api": 10,  # priority 10: always-on top-level; no upstream ordering constraint
    "indicagent-dashboard": 10,  # priority 10: always-on top-level; no upstream ordering constraint
    # Layer 9 - meta: reports on all of the above
    "indicagent-service-auditor": 11,  # priority 11: meta-monitor; uniquely highest, after everything it reports on
}

# Lag thresholds are loaded from config_state (alert.lag.* keys) via
# ServiceAuditor._load_lag_thresholds() at startup and hot-reloaded via
# _on_config_message_received when alert.lag.* Kafka updates arrive.
# The original 21 entries were seeded into config_schema and config_state
# by production/migrations/103_config_foundation.sql (Phase 109 Plan 05 Task 3).

# Maps persistence_consumer_lag agent_id label -> systemd unit name.
# Keys MUST match the auto-derived agent_id from BaseDaemon._to_snake_case(ClassName)
# because that becomes the agent_id label on PERSISTENCE_CONSUMER_LAG in base.py.
_AGENT_ID_TO_UNIT: dict[str, str] = {
    "bar_aggregator": "indicagent-bar-aggregator",
    "bar_auditor": "indicagent-bar-auditor",
    "provider_merger": "indicagent-provider-merger",
    "bar_replay_provider": "indicagent-bar-replay",
    "dlq_writer": "indicagent-dlq-drain",
    "compression_auditor": "indicagent-compression-auditor",  # todo 233
    "config_service": "indicagent-config-service",
    "outbox_dispatcher_agent": "indicagent-outbox-dispatcher",
    "self_healer": "indicagent-self-healing-agent",
}

# ---------------------------------------------------------------------------
# Service-up gauge: an observable gauge, so each export carries exactly the units judged in the
# last cycle (a unit disabled or removed drops out instead of holding a stale 0 that would keep
# ServiceDown firing).
# ---------------------------------------------------------------------------

# The last cycle's values; each is replaced in one assignment, never mutated in place.
_snapshot: dict[str, dict[str, int]] = {"up": {}, "restarts": {}}

unit_snapshot_gauge(
    "indicagent_service_up",
    "1 when an enabled indicagent daemon is active, else 0; keyed by systemd unit",
    lambda: _snapshot["up"],
)
unit_snapshot_gauge(
    "indicagent_service_restarts",
    "systemd NRestarts of an enabled indicagent daemon (automatic restarts since load)",
    lambda: _snapshot["restarts"],
)


# ---------------------------------------------------------------------------
# Pure helpers (no I/O -- easily unit-testable)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class UnitStatus:
    """The systemd properties the auditor judges a unit by."""

    active_state: str
    sub_state: str
    unit_file_state: str
    unit_type: str
    n_restarts: int = 0
    restart_policy: str = "unknown"

    @property
    def judged(self) -> bool:
        """Only an enabled daemon is judged: a disabled unit is dormant by design, a oneshot is
        inactive between runs by design, and a Restart=no unit is finite (it exits when its
        work ends, e.g. a replay)."""
        return (
            self.unit_file_state == "enabled"
            and self.unit_type != "oneshot"
            and self.restart_policy != "no"
        )

    @property
    def up(self) -> bool:
        """A reload keeps the unit serving; activating (a start or an auto-restart in
        progress) does not count as up."""
        return self.active_state in ("active", "reloading")


_SHOW_PROPERTIES = "Id,ActiveState,SubState,UnitFileState,Type,NRestarts,Restart"
# A hung systemctl or D-Bus call fails the read after this many seconds, never wedges the loop.
_SUBPROCESS_TIMEOUT_KEY = "infra.service_auditor.subprocess_timeout_seconds"


def _parse_systemctl_show(output: str) -> dict[str, UnitStatus]:
    """Parse `systemctl show --property=<_SHOW_PROPERTIES> <unit>...` output: one block per unit,
    blocks separated by a blank line, keyed by Id without `.service`. A missing or empty
    property reads "unknown" (NRestarts reads 0)."""
    statuses: dict[str, UnitStatus] = {}
    for block in output.strip().split("\n\n"):
        props: dict[str, str] = {}
        for line in block.splitlines():
            if "=" in line:
                k, _, v = line.partition("=")
                props[k.strip()] = v.strip()
        unit = props.get("Id", "").removesuffix(".service")
        if not unit:
            continue

        def get(key: str, props: dict[str, str] = props) -> str:
            return props.get(key) or "unknown"

        restarts = props.get("NRestarts", "")
        statuses[unit] = UnitStatus(
            get("ActiveState"),
            get("SubState"),
            get("UnitFileState"),
            get("Type"),
            int(restarts) if restarts.isdigit() else 0,
            get("Restart"),
        )
    return statuses


@dataclass
class ServiceState:
    """The last judged state of one unit, so events are written on transitions only."""

    last_known_state: str = "healthy"  # healthy | down | degraded
    unhealthy_since: datetime | None = None
    degraded_check_count: int = 0


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------


class ServiceAuditor(BaseDaemon):
    """Reports the health of every enabled indicagent daemon; restarts nothing."""

    def __init__(self) -> None:
        _settings = get_settings()
        super().__init__(
            name="service_auditor_agent",
            max_idle_seconds=600,
            settings=_settings,
        )
        self._db_pool: asyncpg.Pool | None = None
        self._http_session: aiohttp.ClientSession | None = None
        self._service_states: dict[str, ServiceState] = {}
        # Lag thresholds from config_state (alert.lag.* keys), hot-reloaded on Kafka updates.
        self._config_prefixes = ("alert.lag.", "infra.service_auditor.")
        self._lag_thresholds: dict[str, int] = {}

    async def _setup(self) -> None:
        self._db_pool = await create_db_pool(
            self.settings.database_url, pool_name="service_auditor", min_size=1, max_size=3
        )
        self._http_session = aiohttp.ClientSession()
        self._load_lag_thresholds()
        self.logger.info(
            "service_auditor.setup_complete",
            env=self.env_name,
            lag_threshold_count=len(self._lag_thresholds),
        )

    def _load_lag_thresholds(self) -> None:
        """Lag thresholds from config_state: alert.lag.<suffix> -> indicagent-<suffix>; a value
        that is not an int is skipped."""
        prefix = "alert.lag."
        thresholds: dict[str, int] = {}
        for key, value in self._config_cache.items():
            if key.startswith(prefix):
                try:
                    thresholds[f"indicagent-{key[len(prefix):]}"] = int(value)
                except (TypeError, ValueError):
                    continue
        self._lag_thresholds = thresholds

    async def _on_config_message_received(self, key: str, value: object) -> None:
        if key.startswith("alert.lag."):
            self._load_lag_thresholds()

    async def _teardown(self) -> None:
        if self._http_session:
            await self._http_session.close()
        if self._db_pool:
            await self._db_pool.close()

    async def _run(self) -> None:
        while self.running:
            await self._check_once()
            interval = float(self.get_config(_CHECK_INTERVAL_KEY, 30))
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval)
            except TimeoutError:
                pass

    # -- Discovery and systemd ------------------------------------------------

    async def _run_systemctl(self, *args: str) -> str:
        """Run systemctl with list args (no shell injection) and return stdout. On timeout the
        child is killed and reaped before the error propagates, so a hung D-Bus call never
        leaves a process behind per cycle."""
        proc = await asyncio.create_subprocess_exec(
            "systemctl",
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            stdout, _ = await asyncio.wait_for(
                proc.communicate(), float(self.get_config(_SUBPROCESS_TIMEOUT_KEY, 20))
            )
        except TimeoutError:
            proc.kill()
            await proc.wait()
            raise
        return stdout.decode()

    async def _discover_services(self) -> list[str]:
        """Every loaded indicagent service unit (timers excluded), in _DAG_ORDER."""
        output = await self._run_systemctl(
            "list-units", "--all", "--type=service", "--no-legend", "--no-pager", "indicagent-*"
        )
        units = []
        for line in output.strip().splitlines():
            parts = line.split()
            if not parts:
                continue
            # Strip leading bullet character (● for failed units in systemctl output)
            unit_raw = parts[0].lstrip("●").strip()
            if not unit_raw:
                unit_raw = parts[1] if len(parts) > 1 else ""
            unit = unit_raw.removesuffix(".service")
            if unit:
                units.append(unit)
        return sorted(units, key=lambda u: _DAG_ORDER.get(u, 99))

    async def _read_unit_statuses(self, units: list[str]) -> dict[str, UnitStatus]:
        """One `systemctl show` for every unit."""
        if not units:
            return {}
        output = await self._run_systemctl(
            "show", f"--property={_SHOW_PROPERTIES}", *(f"{unit}.service" for unit in units)
        )
        return _parse_systemctl_show(output)

    # -- Check cycle ----------------------------------------------------------

    async def _check_once(self) -> None:
        """One cycle: read systemd, publish the gauges, then write transitions. The gauges come
        from systemd alone, so a database or Prometheus outage cannot freeze them; when systemd
        itself cannot be read they are emptied, so the series goes absent and ServiceUpAbsent
        fires instead of a stale value standing. Each unit's event write is its own failure
        domain."""
        try:
            statuses = await self._read_unit_statuses(await self._discover_services())
        except Exception as error:
            _snapshot["up"], _snapshot["restarts"] = {}, {}
            self.logger.error("service_auditor.systemd_read_failed", error=str(error))
            return
        judged = {unit: status for unit, status in statuses.items() if status.judged}
        _snapshot["up"] = {unit: int(status.up) for unit, status in judged.items()}
        _snapshot["restarts"] = {unit: status.n_restarts for unit, status in judged.items()}
        for unit in set(self._service_states) - set(judged):
            del self._service_states[unit]  # no longer judged: no stale state on re-enable

        lag_map: dict[str, int] | None
        try:
            lag_map = await self._fetch_prometheus_lag()
        except Exception as error:
            self.logger.warning("service_auditor.lag_fetch_failed", error=str(error))
            lag_map = None  # unknown, not zero: no degraded or recovered decision this cycle
        for unit, status in judged.items():
            try:
                lag = None if lag_map is None else lag_map.get(unit, 0)
                await self._evaluate(unit, status, lag, self._lag_thresholds.get(unit, 0))
            except Exception as error:
                self.logger.error("service_auditor.event_failed", unit=unit, error=str(error))

    # -- Transitions ------------------------------------------------------------

    async def _evaluate(
        self, unit: str, status: UnitStatus, lag_messages: int | None, lag_threshold: int
    ) -> None:
        """Write an event when a judged unit goes down, degrades or recovers. Report only. An
        unknown lag (None: Prometheus unreachable) leaves a degraded unit degraded."""
        state = self._service_states.setdefault(unit, ServiceState())
        now = datetime.now(UTC)

        if not status.up:
            state.degraded_check_count = 0
            if state.last_known_state != "down":
                await self._emit_health_event(
                    service=unit,
                    event_type="down",
                    previous_state=state.last_known_state,
                    reason=f"{status.active_state}/{status.sub_state}",
                    lag_messages=None,
                    duration_degraded_s=None,
                )
                state.last_known_state = "down"
                state.unhealthy_since = state.unhealthy_since or now
            return

        if lag_messages is None:
            if state.last_known_state == "degraded":
                return
            lag_messages = 0
        if lag_threshold > 0 and lag_messages > lag_threshold:
            state.degraded_check_count += 1
            if (
                state.degraded_check_count >= int(self.get_config(_DEGRADED_CHECKS_KEY, 2))
                and state.last_known_state != "degraded"
            ):
                await self._emit_health_event(
                    service=unit,
                    event_type="degraded",
                    previous_state=state.last_known_state,
                    reason=f"lag={lag_messages}>{lag_threshold}",
                    lag_messages=lag_messages,
                    duration_degraded_s=None,
                )
                state.last_known_state = "degraded"
                state.unhealthy_since = state.unhealthy_since or now
            return

        if state.last_known_state in ("down", "degraded"):
            duration = (
                (now - state.unhealthy_since).total_seconds() if state.unhealthy_since else None
            )
            await self._emit_health_event(
                service=unit,
                event_type="recovered",
                previous_state=state.last_known_state,
                reason=None,
                lag_messages=lag_messages,
                duration_degraded_s=duration,
            )
        state.last_known_state = "healthy"
        state.unhealthy_since = None
        state.degraded_check_count = 0

    # -- Prometheus interface -------------------------------------------------

    async def _fetch_prometheus_lag(self) -> dict[str, int]:
        results = await self._query_prometheus("persistence_consumer_lag_records")
        out: dict[str, int] = {}
        for r in results:
            unit = _AGENT_ID_TO_UNIT.get(r["metric"].get("agent_id", ""))
            if unit:
                out[unit] = int(float(r["value"][1]))
        return out

    async def _query_prometheus(self, query: str) -> list[dict]:
        assert self._http_session is not None
        async with self._http_session.get(
            str(self.get_config(_PROMETHEUS_URL_KEY, "http://localhost:9090/api/v1/query")),
            params={"query": query},
            timeout=aiohttp.ClientTimeout(total=float(self.get_config(_PROMETHEUS_TIMEOUT_KEY, 5))),
        ) as resp:
            if resp.status != 200:
                raise RuntimeError(f"prometheus answered {resp.status} for {query}")
            data = await resp.json()
        return data.get("data", {}).get("result", [])

    # -- Persistence ----------------------------------------------------------

    async def _emit_health_event(
        self,
        service: str,
        event_type: str,
        previous_state: str | None,
        reason: str | None,
        lag_messages: int | None,
        duration_degraded_s: float | None,
    ) -> None:
        """Persist one transition to service_health_events (restart_count stays NULL: the
        auditor restarts nothing)."""
        self.logger.info(
            "service_auditor.event", service=service, event_type=event_type, reason=reason
        )
        async with self._db_pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO service_health_events
                  (ts, service, event_type, previous_state, reason, lag_messages,
                   duration_degraded_s)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                """,
                datetime.now(UTC),
                service,
                event_type,
                previous_state,
                reason,
                lag_messages,
                duration_degraded_s,
            )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    asyncio.run(ServiceAuditor().start())
