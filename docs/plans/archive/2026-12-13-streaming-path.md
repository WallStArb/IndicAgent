# Streaming path (archived)

Date: 2026-12-13. Deleted by audit finding A1, which supersedes todo 579's keep.
Outcome: providers, the merger, the bar aggregator, auditor and replay services, the outbox dispatcher, the dead letter drain, the alerting agent and the self-healing agent are deleted. Data arrives by nightly batch backfill. A multi-timeframe live feed, intraday included, is expected after historical research.

Ideas kept for that feed:

- One writer publishes live bars; compute never reads raw vendor streams.
- Fail over after N silent bars and switch back, and record both events.
- Detect gaps against the market calendar, then request the missing bars again.
- A shared vendor base holds reconnect backoff, gap fill and health metrics; vendor adapters stay thin.
- Replay history through the live path; intraday values must match research values.
- Never replay placeholder bars as trades.
- Keep failed messages queryable and do not deduplicate them.
- Self-healing needs a measured pre-state, and is idempotent and rate-limited from a durable ledger.

Full text: git history, last commit on main with the code `fa773b704`.
