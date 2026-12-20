"""The book smoke's synthetic panel writer (todo 442, plan 2 T13; lead ruling 2026-12-07: the
smoke runs at a small synthetic shape, never full shape).

Pinned: the writer refuses a projection that is not the members' pin and a member that is not a
stored 1d feature; the panel spans the family's sessions with one float32 array per member, is
bit-identical across calls (seeded by the smoke bases together) and verifies on load; and
run_spec's book-smoke path runs a tiny generated panel end to end in synthetic mode (S0 through S8,
no ledger, no database).
"""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from threadpoolctl import threadpool_limits

from scripts.research import run_spec
from scripts.research import write_book_smoke_panel as wp
from src.intelligence.research import feature_inputs
from src.intelligence.research import null_battery_combined_features as nb
from src.intelligence.research import panel as panel_mod
from src.intelligence.research import runner as runner_mod
from src.intelligence.research.spec import LoadedSpec, PowerSpec
from tests.unit.research.test_runner_feature_spec import BLOCK
from tests.unit.research.test_runner_ridge_multi import _book, _combiner, _family, _memories

# short member memories, so a two-year span still holds tested sessions past L + 60
COLUMNS = ("bar_close_pos", "body_ratio", "intraday_ret", "range_to_close")
NAMES = 30
ORIGINS = ("bar_shape", "intraday")  # two origin groups, so leaving one out keeps members
# four years: L is max(M, 60) + 5 + 258 = 323 sessions at these members, so the persistent HAC
# needs a span well past trading_start + L + 60 (two years left it degenerate)
END_EXCLUSIVE = "2014-01-03"


@pytest.fixture
def family(monkeypatch):
    fam = _family(COLUMNS)
    fam = fam.model_copy(
        update={"panel": fam.panel.model_copy(update={"end_exclusive": END_EXCLUSIVE})}
    )
    memory = {m.input.column: mm.sessions for m, mm in zip(fam.members, _memories(fam).values())}
    origins = {c: ORIGINS[i % 2] for i, c in enumerate(sorted(memory))}
    ms = nb.member_set_from_registry(memory, controls=(), origins=origins)
    monkeypatch.setattr(nb, "active_member_set", lambda: ms)
    return fam


def test_the_panel_spans_the_family_with_one_float32_array_a_member(family, tmp_path) -> None:
    panel, arrays = wp.build(family, BLOCK["projection"], names=NAMES)
    assert len(panel.timestamps) == len(wp.sessions_of(family)) and len(panel.symbols) == NAMES
    assert sorted(arrays) == sorted(feature_inputs.feature_array_name("1d", c) for c in COLUMNS)
    for values in arrays.values():
        assert values.dtype == np.float32 and values.shape == (len(panel.timestamps), NAMES)
        assert 0 < np.isnan(values).mean() < 0.2
    source = panel.manifest["sources"]["1d"]
    assert (
        source["config_hash"] == source["provenance"]["projection_hash"] == BLOCK["projection_hash"]
    )
    path = wp.write(family, BLOCK["projection"], tmp_path / "a", names=NAMES)
    again = wp.write(family, BLOCK["projection"], tmp_path / "b", names=NAMES)
    assert path.name == again.name  # content hash: same bytes from the smoke seed bases
    loaded = panel_mod.load(path)  # verifies the content hash
    assert loaded.closes_at is not None and loaded.symbols == panel.symbols


def test_the_writer_refuses_another_projection_and_a_non_feature_member(family) -> None:
    other = {**BLOCK["projection"], "adx_period": BLOCK["projection"]["adx_period"] + 1}
    with pytest.raises(wp.SmokePanelRefused, match="the members pin"):
        wp.build(family, other, names=NAMES)
    bare = family.model_copy(
        update={"members": [family.members[0].model_copy(update={"input": None})]}
    )
    with pytest.raises(wp.SmokePanelRefused, match="not a stored 1d feature member"):
        wp.build(bare, BLOCK["projection"], names=NAMES)


def test_projection_of_reads_a_capture_header_or_a_bare_mapping() -> None:
    projection = {"a": 1}
    assert wp.projection_of({"_header": {"config_projection": projection}}) == projection
    assert wp.projection_of(projection) == projection


def test_run_specs_book_smoke_runs_a_generated_panel_end_to_end(
    family, monkeypatch, tmp_path
) -> None:
    """run_spec._main with --mode synthetic --book-smoke on the written panel: S0 through S8 run on
    the panel's member arrays. Only the spec file read is replaced (the spec is built in memory);
    --book-smoke forces the power decision itself (run_book's force_powered), so the path reaches
    S8 at a tiny shape and the record says forced; the test is about the code path, not power."""
    book = _book(family, combiner=_combiner(min_members=2)).model_copy(
        update={
            "power": PowerSpec(
                planted_rank_ic=0.02,
                participation_ratio=60.0,
                n_common_factors=10,
                plant_lags_sessions=40,
                replicates=2,
                seed=6_442_000,
                calibration_panels=1,
                calibration_seed=6_443_000,
                calibration_tolerance=0.01,
                signal_share=0.5,
            )
        }
    )
    fam_loaded = LoadedSpec("f.yaml", family, "", "f" * 64, None)
    loaded = LoadedSpec("b.yaml", book, "", "b" * 64, None, families=(fam_loaded,))
    path = wp.write(family, BLOCK["projection"], tmp_path / "panel", names=NAMES)
    seen = {}

    async def run_book(loaded_, ctx, **kw):
        seen["power"] = loaded_.model.power
        return await real_run_book(loaded_, ctx, **kw)

    real_run_book = runner_mod.run_book
    weight_vectors = []
    real_sign_stability = runner_mod.book_diagnostics.sign_stability

    def sign_stability(fold_weights, members):  # counts the weight vectors S8's walk sank
        weight_vectors.append(len(fold_weights))
        return real_sign_stability(fold_weights, members)

    monkeypatch.setattr(runner_mod.book_diagnostics, "sign_stability", sign_stability)
    monkeypatch.setattr(run_spec, "load_spec_from_file", lambda p, root=None: loaded)
    monkeypatch.setattr(run_spec, "run_book", run_book)
    monkeypatch.setattr(run_spec, "_print_book", lambda result, *a: seen.update(result=result))
    monkeypatch.setattr(
        sys,
        "argv",
        ["run_spec.py", "--spec", "b.yaml", "--mode", "synthetic", "--book-smoke"]
        + ["--panel", str(path), "--power-replicates", "2", "--snapshot-dir", str(tmp_path / "s")],
    )
    with threadpool_limits(1):  # as the launcher pins BLAS for the smoke (plan 2 section 1)
        assert run_spec.main() == 0
    assert (seen["power"].seed, seen["power"].calibration_seed) == (
        run_spec.SMOKE_POWER_SEED,
        run_spec.SMOKE_CALIBRATION_SEED,
    )
    result = seen["result"]
    assert result["status"] == "completed", json.dumps(result.get("evidence"), default=str)[:2000]
    assert result["run_id"] is None  # synthetic: nothing recorded
    power_record = result["evidence"]["power"]
    assert power_record["forced"] is True and isinstance(power_record["powered"], bool)
    assert np.isfinite(result["evidence"]["decision"]["t"])  # S8 scored the book
    assert "contribution" not in result  # a ridge_multi book records no contribution block
    # plan 2 T19: the diagnostics from S8's own walk; the rebuilt mean D_s equals S8's own
    diag = result["evidence"]["diagnostics"]
    assert "error" not in diag, diag
    assert len(weight_vectors) == 1  # one diagnostics pass over S8's own walk
    assert diag["lambda"]["refits"] == weight_vectors[0] > 0  # one lambda per weight vector
    assert set(diag["signs"]["agreement"]) == set(COLUMNS)
    contribution = diag["origin_contribution"]
    assert set(contribution["groups"]) == set(ORIGINS)
    assert all(g["members"] == 2 for g in contribution["groups"].values())
    assert contribution["full_mean"] == pytest.approx(diag["s8_mean"], rel=1e-9, abs=1e-15)


def test_main_writes_the_panel_of_a_one_family_book_and_prints_its_directory(
    family, monkeypatch, tmp_path, capsys
) -> None:
    book = _book(family)
    fam_loaded = LoadedSpec("f.yaml", family, "", "f" * 64, None)
    loaded = LoadedSpec("b.yaml", book, "", "b" * 64, None, families=(fam_loaded,))
    monkeypatch.setattr(wp, "load_spec_from_file", lambda p, root=None: loaded)
    capture = tmp_path / "capture.json"
    capture.write_text(json.dumps({"_header": {"config_projection": BLOCK["projection"]}}))
    argv = ["--book-spec", "b.yaml", "--projection", str(capture), "--out", str(tmp_path / "o")]
    assert wp.main([*argv, "--names", "3"]) == 0
    path = capsys.readouterr().out.strip()
    assert panel_mod.load(Path(path)).symbols == ("SMK0000", "SMK0001", "SMK0002")
    two = dataclasses.replace(loaded, families=(fam_loaded, fam_loaded))
    monkeypatch.setattr(wp, "load_spec_from_file", lambda p, root=None: two)
    with pytest.raises(wp.SmokePanelRefused, match="not a one-family book"):
        wp.main(argv)
