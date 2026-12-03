/**
 * Response shapes of the read-only API (src/api/routes/). Every route returns one envelope
 * (src/api/envelope.py): `source` is the table or system it read, `as_of` the newest timestamp in
 * it, and route-specific extras sit in `meta`
 * (docs/plans/2026-10-26-dashboard-v35-cockpit-design.md decision 4).
 */

/** Every section's meta may carry `error`: its query raised and its rows are empty. */
export interface Envelope<Row, Meta = Record<string, unknown>> {
  source: string | null;
  as_of: string | null;
  rows: Row[];
  meta: Meta & { error?: string };
}

export type StageName = "ingest" | "feature" | "regime" | "measure" | "research" | "book";
export type StageStatus = "ok" | "stale" | "failing" | "error" | "empty" | "not_built";

export interface Stage extends Envelope<Record<string, unknown>, { failing_rows?: number; detail?: string; ic_rows?: number; error?: string }> {
  stage: StageName;
  status: StageStatus;
}

export interface PipelineSummary {
  generated_at: string;
  refresh_seconds: number;
  stale_hours: number;
  stages: Stage[];
}

export interface UiConfig {
  refresh_seconds: number;
  passport_refresh_seconds: number;
  stale_hours: number;
}

export interface UnitRow {
  unit: string;
  active: string;
  sub: string;
  description: string;
  timer: string | null;
  last_run: string | null;
  next_run: string | null;
}

export interface DlqRow {
  dlq_topic: string;
  error_type: string;
  events: number;
  newest: string;
  quarantined: number;
}

export type UnitsResponse = Envelope<UnitRow>;
export type DlqResponse = Envelope<DlqRow, { window_days: number }>;

export interface FeedRow {
  timeframe: string;
  provider: string;
  symbols: number;
  newest_bar: string | null;
  last_fetch: string | null;
  failing: number;
  /** Judged by the API with the Pipeline ingest card's function and APR bounds. */
  status: "ok" | "stale" | "failing";
}

export interface FailingRow {
  symbol: string;
  timeframe: string;
  provider: string;
  consecutive_failures: number;
  last_fetch_status: string | null;
  last_fetched_at: string | null;
}

export interface IntegrityRow {
  monitor_type: string;
  metric_name: string;
  failed: number;
  evaluated: number;
  evaluated_at: string;
}

export interface RestatementRow {
  symbol: string;
  timeframe: string;
  vendor: string;
  kind: string;
  n_stored: number;
  n_changed: number;
  share: number;
  flagged_at: string;
}

export interface ListingEndRow {
  symbol: string;
  last_session: string;
  reason: string;
  recorded_at: string;
}

export interface DividendRow {
  source: string;
  symbols: number;
  covered_from: string | null;
  covered_to: string | null;
  checked_at: string | null;
}

/** One canonical-source span per timeframe, from the source policy (src/api/routes/data.py). */
export interface SourceRow {
  timeframe: string;
  source: string;
  mode: string;
  valid_from: string | null;
  valid_to: string | null;
  rules: number;
  name_rules: number;
}

/** GET /api/data/summary: the seven Data sections; a failed section is empty with meta.error. */
export interface DataSummary {
  feeds: Envelope<FeedRow, { error?: string; failing_rows?: number }>;
  sources: Envelope<SourceRow, { error?: string }>;
  failing: Envelope<FailingRow, { error?: string }>;
  integrity: Envelope<IntegrityRow, { error?: string; window_hours?: number }>;
  restatements: Envelope<RestatementRow, { error?: string }>;
  listing_ends: Envelope<ListingEndRow, { error?: string }>;
  dividends: Envelope<DividendRow, { error?: string }>;
}

/** The one state the universe map colours a name by, judged by the API (src/api/routes/universe.py). */
export type NameState = "current" | "stale" | "failing" | "ended" | "inactive" | "no_data";

/** One name of the universe summary; the API leaves out a key that is null or false, so every field
 *  but symbol and state may be absent (`is_active` is the `inactive` state). */
export interface UniverseRow {
  symbol: string;
  name?: string;
  compute_eligible?: boolean;
  compute_eligible_1d?: boolean;
  asset_class?: string;
  sector?: string;
  newest_bar?: string;
  failing_feeds?: number;
  feeds?: number;
  listing_ended?: string;
  state: NameState;
}

/** GET /api/universe/summary. */
export type UniverseSummary = Envelope<UniverseRow, { stale_hours: number }>;

export interface IdentityRow {
  symbol: string;
  name: string | null;
  exchange: string | null;
  is_active: boolean;
  compute_eligible: boolean;
  compute_eligible_1d: boolean;
  live_tradeable: boolean;
  level_1: string | null;
  level_2: string | null;
  level_3: string | null;
  level_4: string | null;
  listing_ended: string | null;
  listing_end_reason: string | null;
}

/** Bars per UTC session for one (timeframe, vendor) lane, as parallel arrays. */
export interface LaneRow {
  timeframe: string;
  vendor: string;
  sessions: string[];
  bars: number[];
}

export interface CloseSeries {
  t: string[];
  close: number[];
}

type Section<R> = Envelope<R, { error?: string }>;

/** GET /api/universe/{symbol}: one name's data passport; a failed section has meta.error. */
export interface Passport {
  identity: Section<IdentityRow>;
  coverage: Section<Record<string, unknown>>;
  lanes: Section<LaneRow>;
  closes: Envelope<CloseSeries, { timeframe: string }>;
  restatements: Section<Record<string, unknown>>;
  tags: Section<Record<string, unknown>>;
}

/** The UCR lifecycle, in the order a concept moves through it. */
export const CONCEPT_STATUSES = ["candidate", "shadow_only", "active", "deprecated"] as const;
export type ConceptStatus = (typeof CONCEPT_STATUSES)[number];

/** One registry concept with its latest evaluation and transition (src/api/routes/concepts.py). */
export interface ConceptRow {
  domain: string;
  name: string;
  group_name: string | null;
  status: ConceptStatus;
  enabled: boolean;
  is_control: boolean;
  control_expectation: string | null;
  evidence_kind: string | null;
  /** The IC regime-shift guard (feature_ic evidence only); the verdict is `passed`. */
  guard_status: string | null;
  passed: boolean | null;
  statistic: number | null;
  n_cells: number | null;
  evaluated_at: string | null;
  from_status: string | null;
  to_status: string | null;
  trigger_reason: string | null;
  triggered_at: string | null;
}

export interface IcStoreRow {
  tf: string;
  regime_scope: string;
  lookahead_bars: number;
  rows: number;
  features: number;
  features_passing_fdr: number;
  window_end: string | null;
  computed_at: string | null;
}

/** GET /api/concepts/summary. */
export interface ConceptsSummary {
  concepts: Section<ConceptRow>;
  ic: Envelope<IcStoreRow, { detail?: string }>;
}

/** Attempts per (vintage, kind, mode) by terminal status (src/api/routes/research.py). */
export interface VintageRow {
  vintage: string;
  kind: string;
  mode: string;
  attempts: number;
  /** Attempts the vintage's budget counts: all but the ledger's uncharged statuses. */
  charged: number;
  completed: number;
  failed: number;
  guard_failed: number;
  refused: number;
  /** Still `started`: in progress, or its runner died before finishing. */
  unfinished: number;
  newest: string | null;
}

/** One research_run attempt with its stored headline numbers. */
export interface RunRow {
  run_group: string;
  started_at: string;
  finished_at: string | null;
  kind: string;
  mode: string;
  status: string;
  spec_path: string;
  concept: string;
  statistic: string | null;
  decision_t: number | null;
  decision_p: number | null;
  gross_sharpe: number | null;
  mean_session_pnl: number | null;
  n_sessions: number | null;
  span_start: string | null;
  span_end: string | null;
  /** Why the ledger refused the attempt, or the error it failed with. */
  note: string | null;
}

export interface GateRow {
  gate_id: string;
  result: string;
  run_ts: string;
}

/** GET /api/research/summary. */
export interface ResearchSummary {
  vintages: Section<VintageRow>;
  /** The newest attempts up to `limit`; `run_groups` counts the whole ledger. */
  runs: Envelope<RunRow, { limit?: number; run_groups?: number }>;
  /** The newest whole-book attempts, under the same cap. */
  book_tests: Envelope<RunRow, { limit?: number }>;
  gates: Section<GateRow>;
}
