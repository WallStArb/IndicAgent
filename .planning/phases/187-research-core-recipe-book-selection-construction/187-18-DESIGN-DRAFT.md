# 187-18 research package split: design draft (2026-12-16, 0f15f1)

Status: draft of 2026-12-16, parked here 2026-12-30 from `wip/187-18-design-draft` (7bc3889cf); nothing landed or edited in src. Counts and line ranges are of 2026-12-16 (`runner.py` is 3,937 lines on 2026-12-30): re-measure them before the move. Replaces the October wording of `187-18-PLAN.md` where the code has moved on: `runner.py` is now 3,738 lines (the plan assumed about 2,400) and 84 test monkeypatches target `runner` attributes.

## Facts that decide the order

- `code_key` hashes the sorted module names plus AST-normalized source of the import closure (`src/core/code_identity.py`). `runner`, `snapshot` and `spec` are in the StepM closure (117 modules). A package `__init__` joins the closure and a re-export is followed to its defining module, so a split keeps the closure complete but changes the module-name set. Any move therefore re-keys every fingerprinted run once, whatever the bodies say. The split lands with the todo 723 re-pin batch and after the counted 1d read, never between a pin and its run.
- Bodies must not change. Today's determinism proof (`repro_frozen`) is vacuous until todo 746. The pure-move proof is mechanical: a script that parses the old `runner.py` and the new package and compares, per top-level name, `ast.dump` of each def and class after dropping docstrings. Equal sets of (name, dump) means a pure move.
- Importers: about 60 files import `src.intelligence.research.runner`; the 84 monkeypatches in `tests/unit/research/` patch private names (`_member_fn`, `_sub_panel`, `_check_spec`, `_load_panel`...) on the `runner` module. A patch on a re-export does not reach the call site inside the new module, so each patched test needs its target moved to the defining submodule. That is the real cost of the split, about 40 test files, and it is why the move cannot be done blind.
- `SignalSource` to `Predictor` (todo 430 step 4) is still pending: 4 files in `scripts/research/determinism/signals.py`, `guards.py` (3), `evaluate.py` (1), `signals.py`, tests. Separate commit, after the split (plan rule: rename and move never share a commit).

## Layer map (current line ranges in `runner.py`)

| New module | Contents (names) | Lines |
|---|---|---|
| `runner/types.py` | FACTOR_SPECS, BudgetConfig, ContributionConfig, RunRefused, LedgerPort, RunContext, Residuals, InputSources, MemberIndex | 152-190, 315-386, 1182-1260 |
| `runner/gate.py` (pure spec checks, no I/O) | _input_members, _check_input_column, _check_pins, _check_supported_subset, _certificate_request, _admit, _check_member_signal, _check_input_mix, _check_book_routes, _check_input_members, ridge-multi checks, _member_memory, _check_member_memory, _check_spec, _require_r1, _check_spec_tree, static_gate, static_precondition, _static_refusal | 702-1130, 1569-1665, 1927-2003 |
| `runner/loading.py` (S0 and preflight, the I/O side) | _universe, _source_configs, _control_members, preflight_*, _default_build, _source_requests, _build_fields, _prepare_panel, _analysis_panel, _load_panel, _symbol_digest, _check_prices, _prefix_ok, _source_match, _scored_mask, _trade, _gate | 191-314, 1142-1181, 1591-1614, 1666-1926 |
| `runner/members.py` | compute_residuals, _s1_input, _member_fn, compute_members, compute_family_members, _sub_panel, _probe_rows, stream_members, _evict_member_index, real_guards, member_guards, _s1_guards, member_index, member_input, the probe functions, _guard_input_member | 387-673, 1233-1568 |
| `runner/family.py` | run_family, overlap_sessions_for, vol_window, _vol, _shift_diagnostic | 1869-1926, 1999-2228 |
| `runner/book.py` | run_book, _combiner and kind helpers, _book_test, _book_segment_rule, _stored combiner classes, _preflight_book_shape, _book_memory_budget | 2467-3112, 3113-3440 |
| `runner/contribution.py` | _contribution, _refit_subset, subset refit start and finish, _safe_diagnostics, _safe_contribution | 3440-3737 |
| `runner/recording.py` | family_identities, book_identities, family_module, family_plant, check_family_plant, _log, power problem builders and mask writers | 674-701, 2229-2466 |
| `runner/__init__.py` | re-exports of the public surface: run_family, run_book, run_pod, RunContext, BudgetConfig, RunRefused, FACTOR_SPECS, static_gate, compute_residuals, InputSources | |

Dependencies point one way: types <- gate <- loading <- members <- family, book <- contribution; recording is imported by family and book only. `gate.py` has no I/O and no import of loading, so it stays unit-testable alone. The plan's three-way split (loading, execution, recording) is too coarse for 3,700 lines: execution alone would be about 2,000.

## Order that makes it a pure move

1. Preconditions: the counted 1d read finished, 746's replacement proof landed or the lead rules the AST-equality script sufficient, no resumable fingerprinted run, the 723 re-pin batch scheduled in the same window.
2. Write `tools/check_pure_move.py` (AST name-and-dump comparison across old file and new package; also fails on a name present in both or in neither). Run it green before and after every commit.
3. One branch, one commit per module in the dependency order above, `git mv runner.py runner/__init__.py` first so history follows the larger part, each commit leaving `__init__` re-exporting everything moved so far. Each commit: move bodies verbatim, add imports only, run `check_pure_move`, the touched tests, and the monkeypatch targets for names that moved.
4. After the last move: `__init__` holds only the re-export list; delete leftover private re-exports; full suite at the final head.
5. One landing, one push, then the re-pin: recompute `battery_code_key`, rebuild and ic_measure keys, record them in the pin entry. Parity gate (`test_spec_hashes_pinned`, `--compare-all`) must be equal: the spec hash does not read code.
6. Only then the `SignalSource` rename as its own commit, with the glossary exemption retired and the baseline lowered.

## Cost and risks

- Mechanical move: about 4 h. Test retargeting of 84 patches: about 4 to 6 h and the main risk (a missed patch still passes if it patches a name the new module no longer calls: add an assertion test that each patched name is looked up in its defining module).
- Circular import risk: `RunContext` and `LedgerPort` are used by gate and loading, so they live in `types.py`; `_gate` (loading) calls gate checks, never the reverse.
- Hash risk is the whole point: land only with the re-pin; never merge the split mid-run.
- Not in scope: splitting `snapshot.py` (1,559) or `ic_math.py` (1,260); size alone is not a seam (601 protocol step 5).
