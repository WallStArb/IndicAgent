"""Plan 2 T18 (todo 442): the power-study driver on a small synthetic grid and masks. The study
itself never runs here: calibration and the replicates are stubbed (one test runs the mask
unpacking through the runner's own `write_member_masks`)."""

from __future__ import annotations

import dataclasses
import datetime
import hashlib
import json

import numpy as np
import pytest

from scripts.ops import extract_member_masks as masks
from scripts.research import combined_features_power_study as study
from scripts.research import generate_combined_feature_spec as gen
from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import power, runner
from src.intelligence.research import synthetic_members as sm
from tests.unit.research.test_capture_member_memory import PIN
from tests.unit.research.test_generate_combined_feature_spec import SESSIONS, _fixture_set

N_NAMES = 3


@pytest.fixture(scope="module")
def _resolved() -> nb.MemberSet:
    return _fixture_set()


ELIGIBILITY = {
    "types": ["ADRC", "CS"],
    "dollar_volume_enter": 1e6,
    "dollar_volume_exit": 5e5,
    "min_close": 1.0,
}


@pytest.fixture
def world(tmp_path, monkeypatch, _resolved):
    """A root holding the member-set file, the S0 grid and a mask directory with its manifest."""
    ms = _resolved
    monkeypatch.setattr(nb, "active_member_set", lambda: ms)
    memory = dict(ms.memory_sessions)
    member_path = tmp_path / nb.MEMBER_SET_PATH
    member_path.parent.mkdir(parents=True)
    member_path.write_text("{}")
    monkeypatch.setattr(nb.MemberSet, "from_json", classmethod(lambda cls, raw: ms))
    monkeypatch.setattr(gen, "member_set_pin", lambda raw: PIN)

    sessions = np.array(SESSIONS, dtype="datetime64[ns]")
    symbols = [f"S{j}" for j in range(N_NAMES)]
    shape = (len(sessions), N_NAMES)
    s0 = {
        "start": gen.PANEL_START.isoformat(),
        "end_exclusive": gen.END_EXCLUSIVE.isoformat(),
        "config_projection_hash": PIN,
        "membership": {"eligibility": ELIGIBILITY},
    }
    grid = tmp_path / "grid.npz"
    np.savez(
        grid,
        sessions=sessions,
        symbols=np.array(symbols),
        member=np.ones(shape, dtype=bool),
        s0=np.array(json.dumps(s0)),
    )
    mask_dir = tmp_path / "masks"
    mask_dir.mkdir()
    rng = np.random.default_rng(3)
    files, truth = {}, {}
    for name in (*ms.columns, masks.TARGET_NAME, masks.RESID_BAR_NAME):
        truth[name] = rng.random(shape) > 0.3
        files[name] = masks.write_mask(mask_dir, name, truth[name], shape)
    masks.write_manifest(
        mask_dir,
        files,
        sessions=sessions,
        symbols=symbols,
        member_set_sha256=hashlib.sha256(member_path.read_bytes()).hexdigest(),
        commit="abc",
        horizon=nb.HORIZON,
        exit_wait=nb.TARGET_WINDOW["exit_wait_sessions"],
        coverage_floor=nb.COVERAGE_FLOOR,
        memory_bars=memory,
        s0=s0,
    )
    return {"root": tmp_path, "grid": grid, "masks": mask_dir, "truth": truth, "ms": ms}


def _load(world):
    return study.load_inputs(world["root"], world["grid"], world["masks"])


def _stub(monkeypatch, powered_at: float | None, calls: list, error_at: float | None = None):
    def problem(book, plant, stored, bar_mask, target_mask, *rest, unequal):
        ic = book.power.planted_rank_ic
        calls.append((ic, book.power.seed, book.power.calibration_seed, bar_mask.tobytes()))
        if ic == error_at:
            raise ValueError("calibration did not converge")
        return ic, sm.Calibration(0.1, ic, 0.001, 3)

    def estimate(ic, *, replicates, min_power, seed, workers, pool_factory):
        passed = ic == powered_at
        decision = power.PowerDecision(passed, 80, 0, replicates, min_power, 80)
        return power.PowerRun(decision, (power.ReplicateOutcome(passed, 0.5, 0.0),), 1.0)

    monkeypatch.setattr(runner, "_member_power_problem", problem)
    monkeypatch.setattr(power, "estimate_power", estimate)
    monkeypatch.setattr(study, "_check_resources", lambda *a: None)


def _run(world, inputs, **kwargs):
    root = world["root"]
    args = {
        "signal_share": 0.3,
        "log_vol_spread": 0.0,
        "bar": 0.05 / 30,
        "workers": 1,
        "work_dir": root / "work",
        "record_path": root / "record.json",
        "report_path": root / "report.json",
        "provenance": {"commit": "abc"},
        "pool_factory": None,
    }
    return study.run_study(inputs, **{**args, **kwargs})


def test_the_study_stops_at_the_first_powered_ic_and_writes_the_record(world, monkeypatch):
    calls: list = []
    _stub(monkeypatch, 0.01, calls)
    record = _run(world, _load(world))
    assert [c[0] for c in calls] == [0.005, 0.01]  # ascending, 0.02 never tried
    assert calls[0][1:] == (6_452_000, 6_453_000, world["truth"][masks.RESID_BAR_NAME].tobytes())
    written = gen.read_power_record(world["root"] / "record.json")
    assert written == gen.PowerRecord(gen.BOOK, 0.3, 0.01)
    assert [row["planted_rank_ic"] for row in record["grid"]] == [0.005, 0.01]
    assert record["vol_mask"] == masks.RESID_BAR_MASK_NOTE
    assert not list((world["root"] / "work").iterdir())  # the scratch masks are removed


def test_no_powered_ic_writes_the_report_and_no_record(world, monkeypatch):
    calls: list = []
    _stub(monkeypatch, None, calls)
    with pytest.raises(study.StudyStopped, match="go to the lead"):
        _run(world, _load(world))
    assert [c[0] for c in calls] == list(gen.PLANTED_IC_GRID)
    assert not (world["root"] / "record.json").exists()
    assert len(json.loads((world["root"] / "report.json").read_text())["grid"]) == 3


def test_a_calibration_failure_stops_the_study(world, monkeypatch):
    calls: list = []
    _stub(monkeypatch, 0.02, calls, error_at=0.005)
    with pytest.raises(study.StudyStopped, match="did not converge"):
        _run(world, _load(world))
    assert len(calls) == 1 and not (world["root"] / "record.json").exists()


def test_the_smoke_share_and_an_existing_record_refuse_before_any_compute(world, monkeypatch):
    calls: list = []
    _stub(monkeypatch, 0.005, calls)
    inputs = _load(world)
    with pytest.raises(ValueError, match="smoke-only"):
        _run(world, inputs, signal_share=gen.SIGNAL_SHARE_SMOKE)
    (world["root"] / "record.json").write_text("{}")
    with pytest.raises(study.StudyRefused, match="frozen"):
        _run(world, inputs)
    assert not calls


def test_the_masks_become_the_member_store_in_member_order(world, tmp_path):
    """Block edges that are not byte-aligned (3 names, 21 rows) unpack to T17's masks, through
    the runner's own store-to-mask path."""
    ms = world["ms"]
    shape = (len(SESSIONS), N_NAMES)
    out = tmp_path / "store"
    out.mkdir()
    stored = study.write_availability(world["masks"], ms.columns, shape, out, 21)
    full = np.load(runner.write_member_masks(stored, 21))
    for k, column in enumerate(ms.columns):
        np.testing.assert_array_equal(full[:, :, k], world["truth"][column])


def test_a_partial_or_foreign_mask_directory_refuses(world):
    manifest = world["masks"] / "manifest.json"
    original = manifest.read_text()
    column = world["ms"].columns[0]
    bits = world["masks"] / f"{column}{masks.MASK_SUFFIX}"
    blob = bits.read_bytes()

    bits.write_bytes(blob[:-1] + bytes([blob[-1] ^ 0x80]))
    with pytest.raises(study.StudyRefused, match="not the one the manifest names"):
        _load(world)
    bits.write_bytes(blob)

    manifest.write_text(json.dumps({**json.loads(original), "horizon": 1}))
    with pytest.raises(study.StudyRefused, match="horizon"):
        _load(world)

    manifest.unlink()
    with pytest.raises(study.StudyRefused, match="did not finish"):
        _load(world)


def test_a_missing_member_set_file_refuses(world):
    (world["root"] / nb.MEMBER_SET_PATH).unlink()
    with pytest.raises(study.StudyRefused, match="resolver"):
        _load(world)


def test_the_study_book_is_the_generators_at_the_study_seeds(world):
    inputs = _load(world)
    book, memory = study.study_book(inputs, 0.3, 0.02)
    days = [d.item() for d in inputs.sessions.astype("datetime64[D]")]
    _family, _text, rules = gen.generate(
        inputs.member_set, PIN, days, gen.PowerRecord(gen.BOOK, 0.3, 0.02)
    )
    assert memory == rules.memory_sessions
    assert (book.power.seed, book.power.calibration_seed) == (6_452_000, 6_453_000)
    assert (book.power.signal_share, book.power.planted_rank_ic) == (0.3, 0.02)
    assert book.scoring.trading_start == datetime.date(2004, 1, 2).isoformat()


@pytest.mark.parametrize(
    ("share", "load_error", "run_error", "code"),
    [
        (str(gen.SIGNAL_SHARE_SMOKE), None, None, 2),
        ("1.5", None, None, 2),
        ("0.3", ValueError("the member-set file names no pin"), None, 2),
        ("0.3", None, study.StudyRefused("short of memory"), 2),
        ("0.3", None, study.StudyStopped("no powered IC"), 4),
    ],
)
def test_main_tells_a_refused_input_from_a_stopped_study(
    monkeypatch, tmp_path, share, load_error, run_error, code
):
    """Exit 4 is a design finding for the lead, so no bad input may share it or a crash's 1."""

    async def apr(dsn):
        return {"alpha.research.budget_m": 30, "alpha.research.screen_alpha": 0.05}

    def raising(error):
        def stub(*args, **kwargs):
            if error is not None:
                raise error

        return stub

    monkeypatch.setattr(masks, "require_heavy_slot", lambda *a: None)
    monkeypatch.setattr(study, "_apr", apr)
    monkeypatch.setattr(study, "load_inputs", raising(load_error))
    monkeypatch.setattr(study, "run_study", raising(run_error))
    argv = ["--grid", "g", "--masks", "m", "--signal-share", share, "--log-vol-spread", "0"]
    argv += ["--work-dir", str(tmp_path), "--report", str(tmp_path / "r.json")]
    assert study.main(argv) == code


def test_a_grid_built_without_the_familys_predicate_is_refused(world):
    inputs = _load(world)
    study.study_family(inputs)
    bare = dataclasses.replace(inputs, manifest={**inputs.manifest, "s0": {}})
    with pytest.raises(study.StudyRefused, match="eligibility"):
        study.study_family(bare)


def _stub_forms(monkeypatch, powered: set, calls: list):
    """A study whose power decision depends on the IC and the planted form."""

    def problem(book, plant, stored, bar_mask, target_mask, *rest, unequal):
        form = None if unequal is None else (unequal.form, unequal.log_vol_spread)
        calls.append((book.power.planted_rank_ic, form))
        return (book.power.planted_rank_ic, form), sm.Calibration(0.1, 0.01, 0.001, 3)

    def estimate(key, *, replicates, min_power, seed, workers, pool_factory):
        ic, form = key
        passed = (ic, form and form[0]) in powered
        decision = power.PowerDecision(passed, 80, 0, replicates, min_power, 80)
        return power.PowerRun(decision, (), 1.0)

    monkeypatch.setattr(runner, "_member_power_problem", problem)
    monkeypatch.setattr(power, "estimate_power", estimate)
    monkeypatch.setattr(study, "_check_resources", lambda *a: None)


def test_under_unequal_volatility_the_lower_of_the_two_forms_decides(world, monkeypatch):
    calls: list = []
    powered = {(0.01, "score"), (0.02, "score"), (0.02, "score_times_vol")}
    _stub_forms(monkeypatch, powered, calls)
    record = _run(world, _load(world), log_vol_spread=0.47)
    both = [(form, 0.47) for form in sm.VOL_FORMS]
    assert calls == [(ic, form) for ic in (0.005, 0.01, 0.02) for form in both]
    assert record["planted_rank_ic"] == 0.02  # 0.01 passes on one form only
    assert record["log_vol_spread"] == 0.47
    at_001 = record["grid"][1]
    assert not at_001["powered"]
    assert [at_001["forms"][f]["powered"] for f in sm.VOL_FORMS] == [True, False]
    written = gen.read_power_record(world["root"] / "record.json")
    assert written == gen.PowerRecord(gen.BOOK, 0.3, 0.02)


def test_zero_spread_runs_once_as_the_equal_volatility_study(world, monkeypatch):
    calls: list = []
    _stub_forms(monkeypatch, {(0.005, None)}, calls)
    record = _run(world, _load(world))
    assert calls == [(0.005, None)]
    assert "forms" not in record["grid"][0] and record["grid"][0]["powered"]


def test_a_negative_spread_is_refused_before_any_compute(world, monkeypatch):
    calls: list = []
    _stub_forms(monkeypatch, set(), calls)
    with pytest.raises(ValueError, match="log_vol_spread"):
        _run(world, _load(world), log_vol_spread=-0.1)
    assert not calls
