"""The G0 probe (todo 650): every stop rule, the pace and the file-only footprint, against a fake
transport. Nothing here sends a request."""

from __future__ import annotations

import gzip
import json
import subprocess
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from scripts.ops.bars import ops_alpaca_batch_probe as probe

NOW = datetime(2026, 12, 3, 14, 0, tzinfo=UTC)


def _row(minute: int) -> dict:
    return {"t": f"2026-12-01T14:{minute:02d}:00Z", "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5, "v": 10}


def _body(bars: Mapping[str, list], token: str | None = None) -> bytes:
    return json.dumps({"bars": bars, "next_page_token": token}).encode()


class Fake:
    """A scripted transport: `script(params, call_index)` returns a Reply or raises."""

    def __init__(self, script):
        self.script = script
        self.calls: list[dict] = []

    def get(self, params):
        self.calls.append(dict(params))
        return self.script(params, len(self.calls))


def ok(params, bars_per_symbol: int = 3, token: str | None = None) -> probe.Reply:
    symbols = params["symbols"].split(",")
    bars = {s: [_row(i) for i in range(bars_per_symbol)] for s in symbols}
    return probe.Reply(200, {}, _body(bars, token), 0.05)


class Clock:
    """A fake clock that only the pacer's sleep advances (plus an explicit jump)."""

    def __init__(self):
        self.t = 1000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds


def make(tmp_path: Path, script, clock: Clock | None = None) -> tuple[probe.Probe, Fake, Clock]:
    clock = clock or Clock()
    fake = Fake(script)
    p = probe.Probe(
        transport=fake,
        out_dir=tmp_path / "g0",
        feed="sip",
        clock=clock,
        sleep=clock.sleep,
        now=lambda: NOW,
    )
    return p, fake, clock


def ask(p: probe.Probe, symbols=("A",), token=None):
    start, end = p.window(1, "1d")
    return p.ask("t", list(symbols), "1d", start, end, token)


def test_auth_refusals_stop_at_once_and_are_not_retried(tmp_path):
    for status in (401, 403):
        p, fake, _ = make(tmp_path, lambda params, n, s=status: probe.Reply(s, {}, b"{}", 0.01))
        with pytest.raises(probe.Stop) as stop:
            ask(p)
        assert stop.value.reason == "auth_refused" and len(fake.calls) == 1


def test_one_429_stops_with_retry_after_and_is_never_retried(tmp_path):
    p, fake, clock = make(
        tmp_path, lambda params, n: probe.Reply(429, {"retry-after": "7"}, b"{}", 0.01)
    )
    with pytest.raises(probe.Stop) as stop:
        ask(p)
    assert stop.value.reason == "rate_limited" and stop.value.detail["retry_after"] == "7"
    assert len(fake.calls) == 1 and clock.slept == []


def test_two_consecutive_5xx_or_timeouts_stop_but_a_success_between_resets(tmp_path):
    def flaky(params, n):
        if n in (1, 3):
            return probe.Reply(503, {}, b"", 0.01)
        if n == 2:
            return ok(params)
        raise probe.TransportTimeout("slow")

    p, _, _ = make(tmp_path, flaky)
    ask(p)  # 503 (1 failure)
    ask(p)  # ok: resets
    ask(p)  # 503 (1 failure again)
    with pytest.raises(probe.Stop) as stop:
        ask(p)  # timeout: second consecutive
    assert stop.value.reason == "consecutive_failures"


def test_the_request_cap_stops_before_the_121st_request(tmp_path):
    p, fake, _ = make(tmp_path, lambda params, n: ok(params))
    for _ in range(probe.MAX_REQUESTS):
        ask(p)
    with pytest.raises(probe.Stop) as stop:
        ask(p)
    assert stop.value.reason == "request_cap" and len(fake.calls) == probe.MAX_REQUESTS


def test_the_wall_time_cap_stops_after_fifteen_minutes(tmp_path):
    p, fake, clock = make(tmp_path, lambda params, n: ok(params))
    ask(p)
    clock.t += probe.MAX_WALL_SECONDS
    with pytest.raises(probe.Stop) as stop:
        ask(p)
    assert stop.value.reason == "wall_time_cap" and len(fake.calls) == 1


def test_the_pace_is_sixty_requests_a_minute(tmp_path):
    p, _, clock = make(tmp_path, lambda params, n: ok(params))
    start = clock.t
    for _ in range(5):
        ask(p)
    assert clock.t - start == pytest.approx(4 * 60.0 / probe.PACE_PER_MINUTE)
    assert all(s == pytest.approx(60.0 / probe.PACE_PER_MINUTE) for s in clock.slept)


def test_an_answer_keyed_by_an_unasked_symbol_stops(tmp_path):
    def wrong(params, n):
        return probe.Reply(200, {}, _body({"ZZZ": [_row(0)]}), 0.01)

    p, _, _ = make(tmp_path, wrong)
    with pytest.raises(probe.Stop) as stop:
        ask(p, ("A", "B"))
    assert stop.value.reason == "unasked_symbol" and stop.value.detail["symbols"] == ["ZZZ"]


def test_a_4xx_refusal_is_the_ladders_cap_not_a_stop(tmp_path):
    p, _, _ = make(tmp_path, lambda params, n: probe.Reply(414, {}, b"", 0.01))
    bars, token, entry = ask(p)
    assert bars == {} and token is None and entry["refused"] is True


def test_bad_rows_are_findings_not_stops(tmp_path):
    bad = {"t": "2026-12-01T14:00:00+05:00", "o": float("nan"), "h": 2, "l": 1, "c": 1, "v": 1}
    body = json.dumps({"bars": {"A": [bad]}}).replace("NaN", "NaN").encode()
    p, _, _ = make(tmp_path, lambda params, n: probe.Reply(200, {}, body, 0.01))
    ask(p)
    assert p.findings["non_finite_price"] == 1 and p.findings["non_utc_stamp"] == 1


def test_limit_scope_and_split_symbols_are_read_from_the_pages():
    across = [
        {
            "bars": probe.PAGE_LIMIT,
            "has_next": True,
            "symbols_answered": 12,
            "symbol_list": ["A", "B"],
        },
        {"bars": 40, "has_next": False, "symbols_answered": 2, "symbol_list": ["B", "C"]},
    ]
    assert probe.limit_scope(across) == "across_symbols"
    assert probe.split_symbols(across) == ["B"]
    assert (
        probe.limit_scope([{"bars": probe.PAGE_LIMIT + 1, "has_next": True, "symbols_answered": 1}])
        == "per_symbol"
    )
    assert (
        probe.limit_scope([{"bars": 5, "has_next": False, "symbols_answered": 1}]) == "undetermined"
    )


def _cands(n: int, inactive_every: int = 3, differs_every: int = 7) -> list[dict]:
    return [
        {
            "symbol": f"S{i:04d}",
            "ticker": f"T{i:04d}",
            "inactive": i % inactive_every == 0,
            "ticker_differs": i % differs_every == 0,
        }
        for i in range(n)
    ]


def test_select_names_is_deterministic_stratified_and_loud_when_short():
    cands = _cands(400)
    a = probe.select_names(cands, 50, min_inactive=10, min_differs=5)
    assert a == probe.select_names(list(reversed(cands)), 50, min_inactive=10, min_differs=5)
    assert len({c["symbol"] for c in a}) == 50
    assert (
        sum(1 for c in a if c["inactive"]) >= 10 and sum(1 for c in a if c["ticker_differs"]) >= 5
    )
    with pytest.raises(ValueError, match="needed"):
        probe.select_names(cands[:20], 50)
    with pytest.raises(ValueError, match="quotas"):
        probe.select_names(_cands(400, inactive_every=10_000), 50, min_inactive=10)


def _universe_script(tmp_path):
    """A fake vendor: 3 bars per symbol per ask, equal for a symbol alone or in a batch."""
    return lambda params, n: ok(params)


def test_a_full_run_writes_only_files_under_its_out_dir_and_controls_match(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, "CAP_LADDER", (2, 4))
    p, fake, _ = make(tmp_path, _universe_script(tmp_path))
    names = [f"T{i:03d}" for i in range(6)]
    record = p.run(names, names[:4])
    assert record["stopped"] is None and record["cap_largest_answered"] == 4
    assert record["controls"] and all(c["equal"] for c in record["controls"])
    assert len(record["latency_short_s"]) == probe.LATENCY_REPEATS
    files = sorted((tmp_path / "g0").iterdir())
    assert files and all(f.suffix == ".gz" for f in files)
    assert {m["symbols"] for m in fake.calls} >= {"T000,T001"}
    first = json.loads(gzip.decompress(files[0].read_bytes()))
    assert "bars" in first
    assert {f.parent for f in files} == {tmp_path / "g0"}


def test_a_stop_in_the_run_is_recorded_not_raised(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, "CAP_LADDER", (2,))
    p, _, _ = make(tmp_path, lambda params, n: probe.Reply(429, {"retry-after": "3"}, b"{}", 0.0))
    record = p.run(["A", "B"], ["A"])
    assert record["stopped"]["reason"] == "rate_limited" and record["requests"] == 1


def test_a_split_across_pages_and_the_per_page_limit_are_measured(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, "PAGE_LIMIT", 6)
    monkeypatch.setattr(probe, "CAP_LADDER", (2,))

    def paged(params, n):
        if "page_token" not in params:  # 6 bars: A has 3, B has 3 of its 5 (a split)
            bars = {"A": [_row(i) for i in range(3)], "B": [_row(i) for i in range(3)]}
            return probe.Reply(200, {}, _body(bars, "tok"), 0.01)
        return probe.Reply(200, {}, _body({"B": [_row(3), _row(4)]}), 0.01)

    p, _, _ = make(tmp_path, paged)
    merged, pages = p.paged("x", ["A", "B"], "5m", *p.window(1, "5m"))
    summary = p._limit_summary(merged, pages)
    assert summary["limit_scope"] == "across_symbols" and summary["split_symbols"] == ["B"]
    assert summary["bars_by_page"] == [6, 2]


def test_the_module_imports_no_database_driver():
    root = Path(__file__).resolve().parents[3]
    code = (
        f"import sys; sys.path.insert(0, {str(root)!r}); "
        "import scripts.ops.bars.ops_alpaca_batch_probe; "
        "bad = [m for m in ('psycopg', 'psycopg2', 'asyncpg', 'sqlalchemy') if m in sys.modules]; "
        "print(bad); sys.exit(1 if bad else 0)"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "INSERT" not in Path(probe.__file__).read_text()


def test_plan_sends_nothing_and_run_needs_approval_and_a_clear_window(tmp_path, capsys):
    c1, c5 = tmp_path / "c1.json", tmp_path / "c5.json"
    c1.write_text(json.dumps(_cands(1500)))
    c5.write_text(json.dumps(_cands(300)))
    boom = Fake(lambda params, n: pytest.fail("a request was sent"))
    base = ["--candidates-1d", str(c1), "--candidates-5m", str(c5)]
    assert probe.main(["--plan", *base], transport=boom) == 0
    assert json.loads(capsys.readouterr().out)["request_cap"] == probe.MAX_REQUESTS
    assert probe.main(["--run", *base], transport=boom) == 1
    assert "approved-by" in capsys.readouterr().out
    assert probe.refused_window(datetime(2026, 12, 3, 2, 0, tzinfo=UTC)) is not None
    assert probe.refused_window(datetime(2026, 12, 3, 14, 0, tzinfo=UTC)) is None
    assert boom.calls == []


def test_the_real_transport_asks_the_slashless_path_with_the_key_headers():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["key"] = request.headers.get("APCA-API-KEY-ID")
        return httpx.Response(200, json={"bars": {}})

    client = httpx.Client(
        base_url=probe.BASE_URL,
        headers={"APCA-API-KEY-ID": "k"},
        transport=httpx.MockTransport(handler),
    )
    reply = probe.HttpxTransport(client).get({"symbols": "A"})
    assert reply.status == 200 and seen == {"path": "/v2/stocks/bars", "key": "k"}


def test_a_batched_ask_and_its_control_share_one_window_even_as_time_advances(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(probe, "CAP_LADDER", (2,))
    clock_now = [NOW]
    p, fake, _ = make(tmp_path, lambda params, n: ok(params))
    p.now = lambda: clock_now[0]
    names = ["A", "B"]
    record = p.run(names[:2], names[:2])
    starts = {}
    for call in fake.calls:
        starts.setdefault(call["timeframe"], set()).add((call["start"], call["end"]))
        clock_now[0] = clock_now[0].replace(hour=min(clock_now[0].hour + 1, 23))
    # one 5m window; two 1d windows (the 3-day ladder and the 45-day limit step), each fixed for
    # its batched ask and its controls however much the clock advanced between them
    assert len(starts["5Min"]) == 1 and len(starts["1Day"]) == 2, starts
    assert all(c["equal"] for c in record["controls"])
    start, end = p.window(3, "1d")
    assert end.hour == 0 and end.minute == 0  # a 1d window ends at the last UTC midnight


def test_a_failed_page_leaves_the_ask_incomplete_and_skips_q2_q3_q6(tmp_path, monkeypatch):
    monkeypatch.setattr(probe, "CAP_LADDER", (2,))
    calls = {"n": 0}

    def script(params, n):
        if params["timeframe"] == "5Min" and "page_token" not in params:
            return probe.Reply(200, {}, _body({"A": [_row(0)], "B": [_row(1)]}, "tok"), 0.01)
        if params["timeframe"] == "5Min":
            calls["n"] += 1
            return probe.Reply(503, {}, b"", 0.01)
        return ok(params)

    p, _, _ = make(tmp_path, script)
    record = p.run(["A", "B"], ["A", "B"])
    assert record["limit_5m"]["incomplete"] is True and "digests" not in record["limit_5m"]
    assert all(
        c["timeframe"] != "5m" for c in record["controls"]
    )  # no control against a partial digest


def test_a_transient_failure_on_the_ladder_is_asked_again_not_read_as_a_refusal(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(probe, "CAP_LADDER", (2, 4))
    seen = {"n": 0}

    def script(params, n):
        seen["n"] += 1
        if seen["n"] == 2:  # the 4-symbol rung fails once
            return probe.Reply(503, {}, b"", 0.01)
        return ok(params)

    p, _, _ = make(tmp_path, script)
    record: dict = {"cap_ladder": []}
    p._ladder(["A", "B", "C", "D"], record)
    assert record["cap_largest_answered"] == 4 and len(record["cap_ladder"]) == 2


def test_a_run_that_drifts_into_the_refused_window_stops(tmp_path):
    p, fake, _ = make(tmp_path, lambda params, n: ok(params))
    p.now = lambda: datetime(2026, 12, 3, 1, 0, tzinfo=UTC)
    with pytest.raises(probe.Stop) as stop:
        ask(p)
    assert stop.value.reason == "refused_window" and fake.calls == []


def test_run_id_cannot_escape_the_out_root(tmp_path, capsys):
    c1, c5 = tmp_path / "c1.json", tmp_path / "c5.json"
    c1.write_text(json.dumps(_cands(1500)))
    c5.write_text(json.dumps(_cands(300)))
    boom = Fake(lambda params, n: pytest.fail("a request was sent"))
    code = probe.main(
        [
            "--run",
            "--candidates-1d",
            str(c1),
            "--candidates-5m",
            str(c5),
            "--approved-by",
            "t",
            "--run-id",
            "../../x",
        ],
        transport=boom,
    )
    out = capsys.readouterr().out
    assert code == 1 and boom.calls == [] and ("run-id" in out or "refused window" in out)
