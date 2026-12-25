"""Every recorded spec's hash is pinned (phase 187 plan 07, the E17 parity gate's first half).

A spec hash names a counted attempt: a spec.py change that moves one (a new field not routed
through `_OPTIONAL_*_FIELDS`, a canonical-form change) silently detaches every recorded run from
its spec. The literals were computed at HEAD on 2026-10-27. The recorded runs they were checked
against were removed by the 2026-10-30 reset, so the literals themselves are the record.
"""

from pathlib import Path

import pytest

from src.intelligence.research.spec import load_spec_from_file

ROOT = Path(__file__).resolve().parents[3]

PINNED = {
    "book_v1.yaml": "4cf8d2e98e5e140c120062c560b53b9914cc866581e9a992e38202193f9e2604",
    "family1_h2.yaml": "52184708730f79343ed9d44b2167e2e15b630175f11803cffad0a1d06bc7532e",
    "family1_h26.yaml": "53d3b9b3bfe6dbcd16189c67f68ac7ec425cc5baa82e4a28b5c62a722ef2c30f",
    "family1_h4.yaml": "4bfea743fd45f0060c9f30ff899b9b35a7e859f99619312694f8cf974825401b",
    "family1_h8.yaml": "950b7100ef299ba610cfb29a7506f4984a87729abeb0889a5aa13eecd15a01d7",
    "family1_intraday_periodicity.yaml": (
        "b828c285a369b97f35790585327e7a8d8ae98af2db65ec059204603fae172466"
    ),
    # Amended 2026-11-18 (prereg section 10, A1 universe and A2 sixth member) before any real-data
    # number, so no recorded run holds the old hash; the amendment moved it on purpose. A3 (2026-11-18)
    # dropped the two 5-session reversal members, again before any real-data number. A4 (2026-11-21)
    # dropped the sixth member (battery size excess), again before any real-data number.
    # A5 (2026-12-03, prereg section 11, after the 2026-12-03b reset, before any real-data number on the
    # rebuilt corpus): panel from 2004-01-02, trading_start 2006-02-28; the price-only arm is the Q2
    # fallback's declared sensitivity. The old hash's voided rows were deleted by 2026-12-03b.
    # A6 (owner 2026-12-24, todo 846 option A, before any real-data number): unknown dividends take
    # the price return and dividend_yield is blanked.
    "combined_features_h5.yaml": "88629601f09cf7d508aac5e5c983b6d87ed86b6e5764e0276fa829439cc2a6a1",
    "combined_features_book_h5.yaml": (
        "8fa6d196c84cfd4f5dbd584d7159c2c90aabb854b22a2abafb0d2475c62a5f37"
    ),
    "daily_residual_h5.yaml": "d749707d9b67176d2b0a77b12dcee18ca62e958780e9bbbfef5be60d04157705",
    "daily_residual_h5_price_only.yaml": (
        "03517286eb34db528c5816f95db8f9f2e1ac662924b63bd4a878bbd8b1471492"
    ),
    "daily_residual_h5_core.yaml": (
        "7308dafd538db35598802622280d2e53f5dcfdc7e335da0da69ea7e676eb47dd"
    ),
    "seasonality_h5.yaml": "94257654b7ab3a1bb047d7245262662ea5e81c32680b34895713de4e52ae4b75",
    "seasonality_h5_core.yaml": (
        "57c0072c4ab37d49b45e7d2f2280659d3e040e100c7b5c4a9da5a5fa8fa2f563"
    ),
    # Recorded 2026-11-23 (ledger 2026-11-23d) before any real-data run; re-pinned the same day when declared_memory_rows
    # moved 525 to 252 (the runner refuses 525 for a panel_source member: no S1 reach). No run row exists for the old hashes.
    "family9_high_anchor_h5.yaml": (
        "1c8e5ed17525852c3c489d8f4d549d9f22acd61ae5e470c9c66c8963c5227d8d"
    ),
    "family9_high_anchor_h5_core.yaml": (
        "f1241b4970e14b1088373fcb109061fddc3c3d6dae321b3371327630cffe1ca4"
    ),
    # Family 10 (todo 663, ledger 2026-11-23e), before any real-data number.
    "family10_volume_shock_h5.yaml": (
        "597a275c4579ba02054892b59e47f735f141a9c3546b1220e2914573659f7265"
    ),
    "family10_volume_shock_h5_core.yaml": (
        "7d4dbf497ef62f0be35f807b5ad85e1abee7b1810d388e9d3276ec5245b143e1"
    ),
    "family2_overnight_intraday.yaml": (
        "e898745795b34ddc4b00f8de306c9f461d38f6e8b0112a8888d0f5f768c3d845"
    ),
    # Family 1, short interest (2026-12-05), DRAFTS: computed before any real-data number and not
    # recorded; the open bootstrap block (42) may re-pin them before the registration is filed.
    "short_interest_h21.yaml": ("8d8aec0af1add498da7e317b860cf7496f29395c4f021a5b83c816733ae9171b"),
    "short_interest_h21_core.yaml": (
        "e7eca4df0119f4860038f0fb49d5886364ecfcb2128ec80dea31d2c11b168bcd"
    ),
}


def test_every_spec_file_is_pinned():
    assert sorted(p.name for p in (ROOT / "research/specs").glob("*.yaml")) == sorted(PINNED)


@pytest.mark.parametrize("name", sorted(PINNED))
def test_spec_hash_does_not_move(name):
    loaded = load_spec_from_file(ROOT / "research/specs" / name, root=ROOT)
    assert loaded.spec_hash == PINNED[name]
