# Economic series reload from ALFRED release records (todo 482)

Status: built on branch `wip/482-alfred-release-dates`, nothing applied. Every step below needs the
owner's go in the lead window first (the migration touches the live DB; the delete removes derived
FRED rows, rebuildable from the vendor). Replaces the FRED `assumed_lag` rows with
`release_record` rows. NY Fed and Yahoo rows are not touched.

Preconditions: the branch is landed on main (or run from a worktree at that sha with
`PYTHONPATH=.` and `/home/bg/dev/indicagent/.venv/bin/python`); no hypertable decompression job
runs; `FRED_API_KEY` is set in `.env` (never print it). All commands run on ubuntu1.

```bash
export PGPASSWORD=postgres
PSQL="psql -U postgres -h localhost -d indicagent -v ON_ERROR_STOP=1"
FRED="'BAA10Y','BAMLC0A0CM','BAMLC0A4CBBB','BAMLH0A0HYM2','BAMLH0A3HYC','DFII10','DGS10','DGS2','NASDAQ100','NASDAQCOM','SP500','T10Y2Y','THREEFYTP10'"
mkdir -p /home/bg/backups
```

## 0. Baseline counts (expect fred 96,575 rows over 13 series, all assumed_lag)

```bash
$PSQL -c "SELECT source, availability_basis, count(*), count(DISTINCT series_id) FROM economic_series_observation GROUP BY 1,2 ORDER BY 1,2"
```

Record the nyfed and yahoo counts; step 5 must show them unchanged. No fred row may have basis
`fetch` (a revision row): step 4b re-inserts snapshot rows under their snapshot basis, and a revision
row among them would be re-inserted as a first value. Stop if this prints anything but 0:

```bash
$PSQL -Atc "SELECT count(*) FROM economic_series_observation WHERE source='fred' AND availability_basis <> 'assumed_lag'"
```

## 1. Snapshot the 13 FRED series outside the table

```bash
$PSQL -c "\copy (SELECT * FROM economic_series_observation WHERE source='fred' ORDER BY series_id, observation_date, available_at) TO '/home/bg/backups/482-fred-observation.csv' CSV HEADER"
$PSQL -c "\copy (SELECT * FROM economic_series_observation_coverage WHERE series_id IN ($FRED)) TO '/home/bg/backups/482-fred-coverage.csv' CSV HEADER"
$PSQL -Atc "SELECT config_value FROM config_state WHERE config_key='infra.economic_series.sources'" > /home/bg/backups/482-sources-apr.json
wc -l /home/bg/backups/482-fred-observation.csv /home/bg/backups/482-fred-coverage.csv   # rows + 1 header; 96,576 and 14
```

Stop if the observation file does not hold the step 0 fred count plus the header line. Then dry-run
the rollback parse of both files into temp tables, so a restore that cannot parse is found before
step 3 deletes anything (the live column order is series_id, covered_from, covered_to, checked_at,
unit; the snapshot predates the step 2 `kind` column). Both counts must match the file lines minus
the header (96,575 and 13):

```bash
$PSQL <<SQL
CREATE TEMP TABLE obs_dry (LIKE economic_series_observation);
\copy obs_dry FROM '/home/bg/backups/482-fred-observation.csv' CSV HEADER
CREATE TEMP TABLE cov_dry (series_id text, covered_from date, covered_to date, checked_at timestamptz, unit text);
\copy cov_dry FROM '/home/bg/backups/482-fred-coverage.csv' CSV HEADER
SELECT (SELECT count(*) FROM obs_dry) AS observation_rows, (SELECT count(*) FROM cov_dry) AS coverage_rows;
SQL
```

## 2. Apply the migration and commit in the same breath

```bash
$PSQL -f production/migrations/683_economic_series_release_record.sql
$PSQL -c "SELECT series_id, kind FROM economic_series_observation_coverage ORDER BY 1" | head -5   # all daily_level
$PSQL -Atc "SELECT config_value::jsonb -> 0 FROM config_state WHERE config_key='infra.economic_series.sources'"  # has kind, no revision
```

The migration deletes and relabels no observation row, and a rerun changes nothing.

## 3. Delete the FRED rows only, in one transaction

The table's trigger forbids DELETE, so it is disabled inside the transaction and re-enabled before
the commit; DELETE touches only `source='fred'`. The coverage rows go too, so each series reads as a
first fetch.

```bash
$PSQL <<SQL
BEGIN;
ALTER TABLE economic_series_observation DISABLE TRIGGER economic_series_observation_append_only;
DELETE FROM economic_series_observation WHERE source = 'fred';
ALTER TABLE economic_series_observation ENABLE TRIGGER economic_series_observation_append_only;
DELETE FROM economic_series_observation_coverage WHERE series_id IN ($FRED);
SELECT source, count(*) FROM economic_series_observation GROUP BY 1;   -- nyfed, yahoo only
COMMIT;
SQL
```

## 4. Reload: canary series first, then the rest, then the idempotence run

Run steps 4 and 4b during the US day (Central time). The writer ends each ALFRED window at today's
date in America/Chicago, ALFRED's calendar, and stamps a value released today with the fetch time;
run late in the UTC day or just after Central midnight and the windows and stamps shift by a day.

The canary checks the one assumption not verified offline: that an `output_type=4` window returns
each observation's first release (windows of `alfred_window_days`, merged by earliest release date).

```bash
mkdir -p logs/lead/482
.venv/bin/python services/economic_series_writer.py --series THREEFYTP10 2>&1 | tee logs/lead/482/reload-canary.log
$PSQL -c "SELECT observation_date, value, available_at, availability_basis FROM economic_series_observation WHERE series_id='THREEFYTP10' ORDER BY observation_date, available_at LIMIT 6"
```

Expect the 2024-01-02 observation (if the series covers it) with `available_at` 2024-01-10 06:00 UTC
(the end of 2024-01-09 in Chicago, CST; first published 2024-01-09), basis `release_record`, or
`first_vintage` if the series' V0 equals 2024-01-09. If the canary fails or looks wrong, go to
rollback; do not run the rest.

```bash
.venv/bin/python services/economic_series_writer.py \
  --series BAA10Y BAMLC0A0CM BAMLC0A4CBBB BAMLH0A0HYM2 BAMLH0A3HYC DFII10 DGS10 DGS2 NASDAQ100 NASDAQCOM SP500 T10Y2Y \
  2>&1 | tee logs/lead/482/reload.log
```

A series that fails (a loud `without a release record`, an ALFRED error) is reported at the end and
leaves no rows or coverage for it; fix, then rerun with `--series <id>`. About 60 to 90 requests in
all; FRED allows about 120 a minute.

## 4b. Re-insert the snapshot days the reload no longer serves

FRED serves the ICE BofA series only over a trailing window, so a reload loses the days that fell
out of it since the first load (the snapshot holds them; about 50 business days per series for the
ICE BofA series, 2023-10-02 to the new start, and SP500 from 2016-10-03; unmeasured, and the windows
now start at the first vintage date so the reload may serve more days and lose far fewer). Those
days are kept: any snapshot day the reload lacks is re-inserted from the snapshot under its snapshot
basis (today all `assumed_lag`, which step 0 checks), original `available_at` and value, in one
transaction. The caps below stay as a guard. The step stops and rolls back, and you report
to the lead, if more than 400 rows would be re-inserted or any one series would lose more than 80
days.

```bash
$PSQL <<SQL
BEGIN;
CREATE TEMP TABLE snap (LIKE economic_series_observation);
\copy snap FROM '/home/bg/backups/482-fred-observation.csv' CSV HEADER
CREATE TEMP TABLE lost AS
  SELECT s.* FROM snap s
  WHERE NOT EXISTS (SELECT 1 FROM economic_series_observation o
                    WHERE o.series_id = s.series_id AND o.observation_date = s.observation_date);
SELECT series_id, count(DISTINCT observation_date) AS lost_days, count(*) AS rows_to_reinsert,
       min(observation_date) AS first_day, max(observation_date) AS last_day
FROM lost GROUP BY 1 ORDER BY 1;
DO \$\$
DECLARE n_rows int; worst int;
BEGIN
  SELECT count(*) INTO n_rows FROM lost;
  SELECT coalesce(max(d), 0) INTO worst
    FROM (SELECT count(DISTINCT observation_date) AS d FROM lost GROUP BY series_id) t;
  IF n_rows > 400 OR worst > 80 THEN
    RAISE EXCEPTION 'reload lost % snapshot rows, worst series % days: stop and report', n_rows, worst;
  END IF;
END \$\$;
INSERT INTO economic_series_observation SELECT * FROM lost;
-- The re-inserted days precede the served span, so the coverage start moves back to them.
UPDATE economic_series_observation_coverage c
SET covered_from = LEAST(c.covered_from, l.first_day)
FROM (SELECT series_id, min(observation_date) AS first_day FROM lost GROUP BY 1) l
WHERE c.series_id = l.series_id;
COMMIT;
SQL
```

A raised exception aborts the transaction (nothing is inserted); the first listing is the loss per
series, save it in `logs/lead/482/reinsert.log`. Verify that nothing is left missing (must print 0)
and count what was re-inserted per series (rows under the snapshot basis, today `assumed_lag`):

```bash
$PSQL <<SQL
CREATE TEMP TABLE snap (LIKE economic_series_observation);
\copy snap FROM '/home/bg/backups/482-fred-observation.csv' CSV HEADER
SELECT count(*) AS snapshot_days_missing FROM (
  SELECT DISTINCT series_id, observation_date FROM snap
  EXCEPT SELECT series_id, observation_date FROM economic_series_observation) m;
SQL
$PSQL -c "SELECT series_id, count(*) AS reinserted_rows, count(DISTINCT observation_date) AS days FROM economic_series_observation WHERE source='fred' AND availability_basis='assumed_lag' GROUP BY 1 ORDER BY 1"
```

## 5. Verify

```bash
# Counts and bases: fred has release_record, first_vintage and fetch (revisions), plus the step 4b
# assumed_lag rows; nyfed and yahoo match step 0.
$PSQL -c "SELECT source, availability_basis, count(*), count(DISTINCT series_id) FROM economic_series_observation GROUP BY 1,2 ORDER BY 1,2"
# Every FRED series has its first-release rows (one per served observation date); at_v0 counts the
# days released on the series' first vintage date (not true first prints). "One per served
# observation date" may over-count for series whose ALFRED history exceeds FRED's served window,
# and step 4b's lost count drops toward 0 accordingly.
$PSQL -c "SELECT series_id, count(*) FILTER (WHERE availability_basis IN ('release_record','first_vintage')) AS first_rows, count(*) FILTER (WHERE availability_basis='first_vintage') AS at_v0, count(*) FILTER (WHERE availability_basis='assumed_lag') AS reinserted, count(DISTINCT observation_date) AS days, count(*) FILTER (WHERE availability_basis='fetch') AS revisions FROM economic_series_observation WHERE source='fred' GROUP BY 1 ORDER BY 1"
```

Point in time (both must return 0; the first covers every FRED basis, the re-inserted assumed_lag
rows and first_vintage included):

```bash
# No row is available before the end of its observation day.
$PSQL -Atc "SELECT count(*) FROM economic_series_observation WHERE source='fred' AND available_at < (observation_date::timestamp AT TIME ZONE 'UTC') + interval '1 day'"
# An as-of read the day before THREEFYTP10's first release (2024-01-09) must not see the 2024-01-02 value.
$PSQL -Atc "SELECT count(*) FROM economic_series_observation WHERE series_id='THREEFYTP10' AND observation_date='2024-01-02' AND available_at <= '2024-01-09 23:59:59+00'"
```

Measured lags (Q1 2024, first release minus observation day; todo 482 measured DGS10 and DFII10 at
1 day 49 times, 3 days 10, 4 days 2; BAA10Y 1 day 47, 2 days 1, 3 days 10, 4 days 3):

```bash
$PSQL -c "SELECT series_id, (available_at::date - 1 - observation_date) AS lag_days, count(*) FROM economic_series_observation WHERE series_id IN ('DGS10','DFII10','BAA10Y') AND availability_basis='release_record' AND observation_date BETWEEN '2024-01-01' AND '2024-03-31' GROUP BY 1,2 ORDER BY 1,2"
```

Differences are reported, not repaired: the stored rows are what the publisher released. ALFRED
reports the first vintage date V0 for observations that predate its coverage; those rows carry basis
`first_vintage` and may show a later `available_at` than the true release (conservative, never
early). The release windows start at V0, so every observation dated before V0 carries release date
V0 and basis `first_vintage`. A `release_record` row is the first release ALFRED holds from V0 on,
which is a true first print only when its release date is after V0; one served from a single
later window is the value as first seen by ALFRED, not audited against the publisher.

Canaries (both must print 0). Under V0 windows ALFRED serves days the trailing FRED window dropped,
so `release_record` rows dated before `covered_from` are expected and are not a gate. The checks that
catch a revised value stored as a first print are per series: (a) every `first_vintage` row of a
series shares one `available_at` (V0), and (b) no `release_record` row is available at or before
that V0 stamp.

```bash
# (a) series whose first_vintage rows carry more than one available_at.
$PSQL -Atc "SELECT count(*) FROM (SELECT series_id FROM economic_series_observation WHERE source='fred' AND availability_basis='first_vintage' GROUP BY 1 HAVING count(DISTINCT available_at) > 1) a"
# (b) release_record rows stamped at or before the series' first_vintage stamp.
$PSQL -Atc "SELECT count(*) FROM economic_series_observation r JOIN (SELECT series_id, min(available_at) AS v0_at FROM economic_series_observation WHERE source='fred' AND availability_basis='first_vintage' GROUP BY 1) v USING (series_id) WHERE r.source='fred' AND r.availability_basis='release_record' AND r.available_at <= v.v0_at"
```

Informational only (not a gate): the count of `release_record` rows dated before `covered_from`.
Rows ALFRED serves outside `[covered_from, covered_to]` are expected.

```bash
$PSQL -Atc "SELECT count(*) FROM economic_series_observation o JOIN economic_series_observation_coverage c USING (series_id) WHERE o.source='fred' AND o.availability_basis='release_record' AND o.observation_date < c.covered_from"
```

Idempotence (the second run appends nothing) and audits:

```bash
$PSQL -Atc "SELECT count(*) FROM economic_series_observation" > logs/lead/482/count-before.txt
.venv/bin/python services/economic_series_writer.py --series BAA10Y BAMLC0A0CM BAMLC0A4CBBB BAMLH0A0HYM2 BAMLH0A3HYC DFII10 DGS10 DGS2 NASDAQ100 NASDAQCOM SP500 T10Y2Y THREEFYTP10 2>&1 | tee logs/lead/482/rerun.log
$PSQL -Atc "SELECT count(*) FROM economic_series_observation" | diff - logs/lead/482/count-before.txt && echo unchanged
grep -E "economic_series_writer.(audit|done)" logs/lead/482/rerun.log
```

Expect `inserted=0 revised=0` in `economic_series_writer.done` and the `T10Y2Y_eq_DGS10_minus_DGS2`
audit line (todo 482 measured 3 days off, worst 2 bp, on 2026-10-01). A day the rerun appends means a
value FRED changed since step 4 (a revision, as designed) or a defect: inspect before accepting.

## Rollback: restore the snapshot

Rollback of the data (migration stays, the constraint still admits assumed_lag rows):

```bash
$PSQL <<SQL
BEGIN;
ALTER TABLE economic_series_observation DISABLE TRIGGER economic_series_observation_append_only;
DELETE FROM economic_series_observation WHERE source = 'fred';
ALTER TABLE economic_series_observation ENABLE TRIGGER economic_series_observation_append_only;
DELETE FROM economic_series_observation_coverage WHERE series_id IN ($FRED);
\copy economic_series_observation FROM '/home/bg/backups/482-fred-observation.csv' CSV HEADER
CREATE TEMP TABLE cov_stage (series_id text, covered_from date, covered_to date, checked_at timestamptz, unit text);
\copy cov_stage FROM '/home/bg/backups/482-fred-coverage.csv' CSV HEADER
INSERT INTO economic_series_observation_coverage (series_id, unit, covered_from, covered_to, checked_at, kind)
SELECT series_id, unit, covered_from, covered_to, checked_at, 'daily_level' FROM cov_stage;
COMMIT;
SQL
```

`\copy ... CSV HEADER` skips the header and maps columns by position, so `cov_stage` is declared in
the live table order (series_id, covered_from, covered_to, checked_at, unit); step 1's dry run
parsed it. Compare the restored count with step 0. If the coverage CSV has a `kind` column (a
snapshot taken after step 2, `kind` last), append `kind text` to `cov_stage` and select it instead
of the literal.

Rollback of the schema as well (only after the data rollback; no release_record, first_vintage
or declared_rule row may remain):

```bash
$PSQL <<SQL
\set old_sources \`cat /home/bg/backups/482-sources-apr.json\`
BEGIN;
ALTER TABLE economic_series_observation DROP CONSTRAINT economic_series_observation_availability_basis_check;
ALTER TABLE economic_series_observation ADD CONSTRAINT economic_series_observation_availability_basis_check
    CHECK (availability_basis IN ('assumed_lag', 'fetch'));
ALTER TABLE economic_series_observation_coverage DROP COLUMN kind;
DELETE FROM controlled_vocabulary WHERE namespace IN ('economic_series_source', 'economic_series_basis', 'economic_series_kind');
WITH restored AS (
  UPDATE config_state SET config_value = :'old_sources', version = version + 1, updated_at = NOW()
  WHERE config_key = 'infra.economic_series.sources'
  RETURNING config_key, config_value, version
)
INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'rollback_683',
       'sources restored to the pre-migration value (todo 482 rollback)'
FROM restored;
DELETE FROM config_state WHERE config_key IN ('infra.economic_series.alfred_window_days', 'infra.economic_series.audit_tolerance');
DELETE FROM config_schema WHERE config_key IN ('infra.economic_series.alfred_window_days', 'infra.economic_series.audit_tolerance');
COMMIT;
SQL
```

Then revert the code (the old writer reads `revision`). The `config_history` rows stay (append-only),
and the `sources` default in `config_schema` keeps the rewritten value and description (it is not
read at run time; the restored `config_state` value is). A rerun of migration 683 after a schema
rollback re-applies it, including the two schema keys.
