# Testing

**Version:** 3.0
**Status:** current
**Last Updated:** 2026-12-12

## Running tests

```bash
.venv/bin/pytest tests/unit/ -n auto          # unit suite (-n 0 for pdb)
.venv/bin/pytest tests/unit/path/test_x.py -v # one file
docker compose -f production/docker-compose.testdb.yml -p indicagent-testdb up -d --wait
.venv/bin/pytest tests/integration/ -v        # integration, on that disposable cluster
```

Judge a run by its exit code or summary line. `docs/operations/operations-infrastructure.md`
("Integration test cluster") describes the cluster; do not start it beside a counted run.

## Layout and markers

Unit tests are in `tests/unit/` and must run in CI; integration tests are in `tests/integration/`.
Markers are declared in `pytest.ini` with their meaning (`--strict-markers` refuses others); the
ones that change what runs are `requires_db`, `host_data`, `live_db`, `live_catalog`, `parity` and
`live_writer_subprocess`.

## CI

`.github/workflows/ci.yml` runs lint and format (with vulture and mypy against its baseline), alert
rule tests, plugin invariants, the unit tests and the database tests.
`tools/lint_env_check.sh` runs the lint job locally. `tools/ci_status.py --wait` reads the result.

## Pitfalls

Mocking and service-test patterns are in `docs/reference/gotchas.md`, section Testing.
