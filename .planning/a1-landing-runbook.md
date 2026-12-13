# A1 landing runbook (streaming path deletion, wip/a1-streaming)

## Preconditions

Run 8432096a is recorded and not resumable: the branch edits `src/config/settings.py` and `src/observability/metrics.py`, which that run executes. It moves no job, battery, rebuild, certificate or feature kernel key.

## Lead steps

1. Merge `origin/wip/a1-streaming` onto origin/main, rerun the full suite and `tools/lint_env_check.sh`. If slot K landed first, expect `vulture_whitelist` and ratchet conflicts; re-measure.
2. Dry run, then apply `production/migrations/675_retire_streaming_path_tables_apr.sql` in the same step as the push. It drops `market_data_gaps`, `remediation_ledger` and `remediation_success_rates` (0 rows on 2026-12-13) and retires 12 APR keys; `config_history` is kept. The drops are one-way.
3. Push, then `tools/ci_status.py --wait`, then fast-forward the shared checkout.

## Owner steps (sudo)

All eight units are inactive and disabled (2026-12-13). From the repo root:

```
sudo cp production/systemd/indicagent-wave1.target production/systemd/indicagent-wave2.target production/systemd/indicagent-wave4.target /etc/systemd/system/
for u in alerting-agent bar-aggregator bar-auditor bar-replay $(ls /etc/systemd/system/ | sed -n "s/^indicagent-\(dlq-.*\)\.service$/\1/p") outbox-dispatcher provider-merger self-healing-agent; do
  sudo rm /etc/systemd/system/indicagent-$u.service
done
sudo systemctl daemon-reload
sudo rm /etc/indicagent/self-healing.env   # orphaned; held CONFIG_WEBHOOK_SHARED_SECRET
grep -l -E 'indicagent-(alerting-agent|bar-aggregator|bar-auditor|bar-replay|dlq-[a-z]+|outbox-dispatcher|provider-merger|self-healing-agent)' /etc/systemd/system/*.target   # expect nothing
systemctl --failed
```

Then `curl -X POST localhost:9090/-/reload` and `docker compose restart grafana` in `production/`. The `deleteRules` block in `alert-rules.yml` removes the five old rules.

## CLAUDE.md wording this makes stale (lead's edit)

- DAG invariant 1: replace with "`market.bars` and the streaming daemons are removed (audit A1); any future live feed has a single writer to its bar topic."
- Architecture, data flow: replace the first sentence with "There is no streaming path; data arrives by nightly batch backfill."
- IBKR line: drop "and `no_data_confirmation_chunks`" from the list of what remains (migration 675 retires the key).

## Follow-ups not in this branch

- `BaseWriter` has no subclass in `services/`, so `BaseDaemon._send_to_dlq`'s publish branch and `DLQPayload` are unreachable.
- Dead names held in `tools/vulture_whitelist.py` because their files are inside a key: `BarAccumulator`, `TF_SECONDS`, `generate_session_slots`.
