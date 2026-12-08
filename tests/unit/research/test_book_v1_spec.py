"""Book version 1 conforms to the family 1 prereg section 5 and embeds the family spec."""

import json
import shutil
from pathlib import Path

from src.intelligence.research.spec import BookSpec, FamilySpec, load_spec_from_file

ROOT = Path(__file__).resolve().parents[3]
BOOK = "research/specs/book_v1.yaml"
FAMILY = "research/specs/family1_intraday_periodicity.yaml"


def test_book_v1_values():
    loaded = load_spec_from_file(ROOT / BOOK, root=ROOT)
    book, (fam,) = loaded.model, [f.model for f in loaded.families]
    assert isinstance(book, BookSpec) and isinstance(fam, FamilySpec)
    assert book.families == [FAMILY]
    for field in ("construction", "scoring", "guards", "costs"):
        assert getattr(book, field) == getattr(fam, field), field
    assert book.power.planted_rank_ic == 0.002  # prereg section 5
    assert book.power.participation_ratio == 60.0  # D-20
    assert book.power.replicates == 100  # D-23
    assert len(fam.members) == 4  # all four members, none dropped


def test_book_hash_moves_with_the_family(tmp_path):
    for rel in (BOOK, FAMILY):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    before = load_spec_from_file(tmp_path / BOOK, root=tmp_path).spec_hash
    fam = tmp_path / FAMILY
    fam.write_text(fam.read_text().replace("seed: 183\n", "seed: 184\n", 1))
    assert load_spec_from_file(tmp_path / BOOK, root=tmp_path).spec_hash != before


def test_an_unset_signal_share_leaves_the_canonical_form_and_a_set_one_enters_it(tmp_path):
    """Plan 2 R16: `power.signal_share` is optional, so a book without it keeps its pre-R16
    canonical form and hash (test_spec_hash_does_not_move pins the value); a set share is
    counted, so it moves the hash."""
    for rel in (BOOK, FAMILY):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    before = load_spec_from_file(tmp_path / BOOK, root=tmp_path)
    assert before.model.power.signal_share is None
    assert sorted(json.loads(before.canonical)["book"]["power"]) == [
        "calibration_panels",
        "calibration_seed",
        "calibration_tolerance",
        "n_common_factors",
        "participation_ratio",
        "plant_lags_sessions",
        "planted_rank_ic",
        "replicates",
        "seed",
    ]
    book = tmp_path / BOOK
    text = book.read_text()
    assert "\npower:\n" in text
    book.write_text(text.replace("\npower:\n", "\npower:\n  signal_share: 0.5\n", 1))
    after = load_spec_from_file(book, root=tmp_path)
    assert after.model.power.signal_share == 0.5
    assert after.spec_hash != before.spec_hash
