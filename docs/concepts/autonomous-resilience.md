# Autonomous Resilience

**Version:** 1.1
**Status:** current
**Last Updated:** 2026-09-04
**Tags:** fault-tolerance, self-healing, circuit-breaker, reliability

> The system detects failures, routes around them, and recovers without human intervention.

## The Problem It Solves

A system that requires manual intervention to recover from failures is not a 24/7 trading system — it is a system that trades during business hours. Overnight crashes, stalled consumers, DB timeouts, and LLM provider failures all require the same human response: someone wakes up, diagnoses, and restarts. At scale, this is operationally untenable. The system must be its own first responder.

## The Principle

Resilience is layered: detect failure early (watchdogs), isolate it (circuit breakers), route around it (DLQ), and recover automatically (systemd `Restart=`), with the service auditor reporting what happened. Each layer handles a different failure mode:

1. **Watchdogs** — detect agent death or stall (no heartbeat within N seconds)
2. **Circuit breakers** — detect cascading failures and open the circuit before they compound
3. **Dead-letter queues (DLQ)** — route unparseable or consistently-failing messages out of the hot path
4. **Service auditor** - reports the health of every enabled daemon; systemd `Restart=` does the restarting

## How IndicAgent Applies It

**Watchdogs (systemd + OTel):** Every `BaseDaemon` emits `WATCHDOG=1` to systemd via sd_notify on each processed message. If the watchdog interval elapses without a ping, systemd restarts the service. `watchdog_notify_suppressed_total` distinguishes a stalled (alive but idle) agent from a crashed one.

**Circuit breakers** (the `circuit_breaker` module, removed from `src/observability/`): States are `CLOSED` (normal) → `OPEN` (failing) → `HALF_OPEN` (testing recovery). For manual tracking outside `call()`: use `allow_request()` (time-based OPEN→HALF_OPEN check) and `record_success()` (closes from HALF_OPEN). Do not call `record_failure()` and expect automatic recovery without one of these.

**DLQ:** `BaseWriter._parse_payload` returns `None` (route whole payload to DLQ) or `[]` (valid parse, no signals — do not DLQ). Every DLQ event increments `agent_dlq_total`. DLQ messages are quarantined for investigation, not silently dropped.

**Service Auditor (`ServiceAuditor`):** Report only since todo 693 (2026-11-28). Every cycle it reads systemd for every indicagent service unit, judges the enabled daemons (not oneshots, not `Restart=no` finite units), exports `indicagent_service_up` and `indicagent_service_restarts` (systemd `NRestarts`) for the `ServiceDown`, `ServiceCrashLooping` and `ServiceUpAbsent` alerts, and writes `down`, `degraded` and `recovered` rows to `service_health_events`. It restarts nothing; each unit's `Restart=` policy does, enforced by a test.

**Parity auditor (deleted 2026-11-28, todo 693):** the feature parity auditor guarded NULL fields in the v2.x `intelligence_features` table, which no longer exists; with one feature path left there is nothing to compare. A general live-versus-batch parity check is deferred todo 246.

## Invariants

- Every daemon service must emit `WATCHDOG=1` on each processed message — inherited from `BaseDaemon`.
- `_parse_payload` returning `None` routes the whole payload to DLQ. Return `[]` for valid-but-empty to prevent double-DLQ.
- The `_DAG_ORDER` in `service_auditor.py` is the single source of truth for the unit registry - never maintain a parallel list.
- Circuit breaker `OPEN→HALF_OPEN` recovery only fires inside `call()` — manual tracking requires explicit `allow_request()` calls.

## Recipe

When designing autonomous resilience for a new system:

1. **Define failure modes first** — agent crash, agent stall, message parse failure, DB timeout, external API failure. Each needs a different mechanism.
2. **Watchdogs on every daemon** — systemd `WatchdogSec=` + sd_notify is the simplest reliable approach.
3. **DLQ before alerting** — bad messages should be quarantined, not cause service crashes. Alerts fire on DLQ growth, not on parse errors.
4. **Circuit breakers on external dependencies** — DB, LLM APIs, external data providers. Internal agent failures use watchdogs instead.
5. **Restart in the init system, report in one place** - systemd restarts a unit under its own policy; one report-only auditor turns unit state into metrics and alerts. A monitor that also restarts hides the failures it fixes.
6. **Distinguish dead from stalled** — a crashed agent and a stalled-but-alive agent need different responses. Separate metrics for each.

## See Also

- Implementation: `docs/agents/agents-operations.md` — service auditor DAG, watchdog config
- Implementation: `docs/platform/platform-self-healing.md` — detailed self-healing patterns
- Code: the removed `circuit_breaker` module (git history) — CircuitBreaker with manual tracking API
- OTel Health Contract in `CLAUDE.md` — mandatory OTel signals (D-26), `BaseDaemon`-inherited
