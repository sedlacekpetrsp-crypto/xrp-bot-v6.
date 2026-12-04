"""Synthetic tests for the G1 G0 data run + calendar binding. No network, no data, no model."""
from __future__ import annotations

import copy
import hashlib
import io
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

from research.top_risk_radar_v1 import g1_g0_data as g0

UTC = timezone.utc


def _row(t: datetime, unit="ms", price=1.0, trades=5) -> str:
    ep = int(t.timestamp() * (1000 if unit == "ms" else 1_000_000))
    close = ep + (59_999 if unit == "ms" else 59_999_999)
    return f"{ep},{price},{price*1.01},{price*0.99},{price},10,{close},10,{trades},5,5,0"


def _lines(ym, unit="ms", skip=(), start=None, extra=()):
    s, e = g0.month_bounds(ym)
    t = start or s
    out = []
    while t < e:
        if t not in skip:
            out.append(_row(t, unit))
        t += timedelta(minutes=1)
    return out + list(extra)


def _zip(name, lines):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(name[:-4] + ".csv", "\n".join(lines) + "\n")
    return b.getvalue()


def _chk(name, data):
    return f"{hashlib.sha256(data).hexdigest()}  {name}"


SMALL = ((2026, 9), (2026, 10))


@pytest.fixture
def small_grid(monkeypatch):
    monkeypatch.setattr(g0, "FIRST_MONTH", SMALL[0])
    monkeypatch.setattr(g0, "LAST_MONTH", SMALL[1])
    monkeypatch.setattr(g0, "months", lambda first=SMALL[0], last=SMALL[1]: list(SMALL))


def _fetcher(store):
    def fetch(url):
        if url not in store:
            raise OSError("404")
        return store[url]
    return fetch


def _store(mutate=None):
    store = {}
    for ym in SMALL:
        for s in g0.SYMBOLS:
            name = g0.archive_name(s, ym)
            lines = _lines(ym, unit="us")
            if mutate:
                lines = mutate(s, ym, lines)
            data = _zip(name, lines)
            url = g0.archive_url(s, ym)
            store[url] = data
            store[url + ".CHECKSUM"] = _chk(name, data).encode()
    return store


def test_frozen_grid_and_calendar_are_data_independent():
    ms = g0.months()
    assert ms[0] == (2018, 5) and ms[-1] == (2026, 10) and len(ms) == 102
    assert g0.CALENDAR_START.isoformat() == "2018-05-01T00:05:00+00:00"
    assert g0.CALENDAR_END.isoformat() == "2026-10-31T00:05:00+00:00"
    assert g0.calendar_days() == (datetime(2026, 10, 31) - datetime(2018, 5, 1)).days + 1
    assert g0.AS_OF == datetime(2026, 11, 1, tzinfo=UTC)
    assert g0.archive_url("XRPUSDT", (2018, 5)).endswith("/XRPUSDT/1m/XRPUSDT-1m-2018-05.zip")


def test_checksum_mismatch_and_wrong_name_fail_closed():
    name = "XRPUSDT-1m-2026-10.zip"
    data = _zip(name, _lines((2026, 10)))
    assert g0.verify_zip(data, _chk(name, data), name) == hashlib.sha256(data).hexdigest()
    with pytest.raises(g0.G0Error, match="differs"):
        g0.verify_zip(data + b"x", _chk(name, data), name)
    with pytest.raises(g0.G0Error, match="names"):
        g0.verify_zip(data, _chk("BTCUSDT-1m-2026-10.zip", data), name)
    with pytest.raises(g0.G0Error, match="malformed"):
        g0.verify_zip(data, "nonsense", name)


def test_zip_member_contract():
    name = "XRPUSDT-1m-2026-10.zip"
    with pytest.raises(g0.G0Error, match="single member"):
        g0.zip_csv_lines(_zip("OTHER-1m-2026-10.zip", ["x"]), name)
    with pytest.raises(g0.G0Error, match="not a ZIP"):
        g0.zip_csv_lines(b"garbage", name)


def test_qa_month_counts_gaps_zero_trades_and_units():
    ym = (2026, 10)
    s, _ = g0.month_bounds(ym)
    gap = {s + timedelta(minutes=i) for i in range(10, 400)}  # 390 min ~ 0.87 % => flagged
    lines = _lines(ym, unit="us", skip=gap)
    lines[0] = lines[0].replace(",5,5,5,0", ",0,5,5,0")  # zero-trade minute
    rep, present = g0.qa_month("XRPUSDT", ym, lines, "a" * 64)
    assert rep["missing_minutes"] == 390 and rep["flagged_missing_gt_0_5pct"] is True
    assert rep["zero_trade_minutes"] == 1
    assert rep["timestamp_units"] == {"us": len(lines)}
    assert len(present) == 31 * 1440 - 390
    rep2, _ = g0.qa_month("XRPUSDT", ym, _lines(ym, skip=set(list(gap)[:5])), "a" * 64)
    assert rep2["flagged_missing_gt_0_5pct"] is False


def test_listing_month_counts_from_first_minute():
    ym = (2018, 5)
    first = datetime(2018, 5, 4, 8, 0, tzinfo=UTC)
    rep, present = g0.qa_month("XRPUSDT", ym, _lines(ym, start=first), "a" * 64, series_first=first)
    assert rep["missing_minutes"] == 0 and rep["span_start"] == first.isoformat()
    rep_full, _ = g0.qa_month("XRPUSDT", ym, _lines(ym, start=first), "a" * 64)
    assert rep_full["flagged_missing_gt_0_5pct"] is True


@pytest.mark.parametrize("defect", ["duplicate", "outside", "unit", "ohlc"])
def test_structural_defects_are_invalid(defect):
    ym = (2026, 10)
    lines = _lines(ym)
    if defect == "duplicate":
        lines.insert(5, lines[4])
    elif defect == "outside":
        lines.append(_row(datetime(2026, 11, 1, tzinfo=UTC)))
    elif defect == "unit":
        lines[3] = "1" + lines[3]  # 14-digit timestamp
    else:
        p = lines[7].split(",")
        p[3] = "5.0"  # low > high
        lines[7] = ",".join(p)
    with pytest.raises(g0.G0Error):
        g0.qa_month("XRPUSDT", ym, lines, "a" * 64)


def test_cross_check():
    a = {datetime(2026, 10, 1, 0, i, tzinfo=UTC) for i in range(5)}
    b = {datetime(2026, 10, 1, 0, i, tzinfo=UTC) for i in range(1, 7)}
    r = g0.cross_check(a, b, (2026, 10), datetime(2026, 10, 1, tzinfo=UTC))
    assert r == {"month": "2026-10", "only_xrp": 1, "only_btc": 2}


def test_run_pass_locks_manifest_and_binds_calendar(small_grid, monkeypatch):
    m = g0.run_g0(_fetcher(_store()), {"code_commit": "x"})
    assert m["verdict"] == "G0_PASS" and m["status"] == "LOCKED" and m["invalid_reason"] is None
    assert m["manifest_sha256"] == g0.manifest_sha256(m)
    assert len(m["archives"]) == 4 and m["flagged_months"] == []
    # verify_locked_manifest checks the archive set against the (patched) grid
    assert g0.verify_locked_manifest(m) == (g0.CALENDAR_START, g0.CALENDAR_END, g0.AS_OF)
    asm = {"calendar_start": g0.CALENDAR_START.isoformat(), "calendar_end": g0.CALENDAR_END.isoformat(),
           "calendar_days": g0.calendar_days()}
    g0.assert_calendar_bound(asm, m)
    for bad in ({**asm, "calendar_start": "2018-06-01T00:05:00+00:00"}, {**asm, "calendar_days": 10}):
        with pytest.raises(g0.G0Error, match="not bound"):
            g0.assert_calendar_bound(bad, m)
    obs = {a["archive"]: a["sha256"] for a in m["archives"]}
    g0.assert_archives_match(obs, m)
    with pytest.raises(g0.G0Error, match="differs"):
        g0.assert_archives_match({**obs, "XRPUSDT-1m-2026-10.zip": "0" * 64}, m)
    with pytest.raises(g0.G0Error, match="differs"):
        g0.assert_archives_match({k: v for k, v in list(obs.items())[1:]}, m)


def test_tampered_or_unlocked_manifest_rejected(small_grid):
    m = g0.run_g0(_fetcher(_store()), {"code_commit": "x"})
    t = copy.deepcopy(m)
    t["archives"][0]["sha256"] = "0" * 64
    with pytest.raises(g0.G0Error, match="tampered"):
        g0.verify_locked_manifest(t)
    t = copy.deepcopy(m)
    t["calendar"]["calendar_end"] = "2026-10-17T00:05:00+00:00"
    t["manifest_sha256"] = g0.manifest_sha256(t)  # re-hashed, but calendar != frozen
    with pytest.raises(g0.G0Error, match="calendar"):
        g0.verify_locked_manifest(t)
    t = copy.deepcopy(m)
    t["archives"].pop()
    t["manifest_sha256"] = g0.manifest_sha256(t)
    with pytest.raises(g0.G0Error, match="archive set"):
        g0.verify_locked_manifest(t)
    t = copy.deepcopy(m)
    t["status"] = "INVALID"
    t["manifest_sha256"] = g0.manifest_sha256(t)
    with pytest.raises(g0.G0Error, match="not LOCKED"):
        g0.verify_locked_manifest(t)


def test_run_invalid_on_missing_archive_bad_checksum_and_short_data(small_grid):
    store = _store()
    del store[g0.archive_url("BTCUSDT", (2026, 10))]
    m = g0.run_g0(_fetcher(store), {})
    assert m["verdict"] == "INVALID_RUN" and m["status"] == "INVALID" and "download failed" in m["invalid_reason"]
    with pytest.raises(g0.G0Error):
        g0.verify_locked_manifest(m)

    store = _store()
    store[g0.archive_url("XRPUSDT", (2026, 9)) + ".CHECKSUM"] = ("0" * 64 + "  XRPUSDT-1m-2026-09.zip").encode()
    assert "differs" in g0.run_g0(_fetcher(store), {})["invalid_reason"]

    def cut_end(s, ym, lines):
        return lines[:-1] if (s, ym) == ("XRPUSDT", (2026, 10)) else lines
    m = g0.run_g0(_fetcher(_store(cut_end)), {})
    assert m["verdict"] == "INVALID_RUN" and "before AS_OF" in m["invalid_reason"]


def test_build_manifest_rejects_inconsistent_verdict():
    with pytest.raises(g0.G0Error):
        g0.build_manifest([], [], verdict="GO", invalid_reason=None, run_meta={})
    with pytest.raises(g0.G0Error):
        g0.build_manifest([], [], verdict="G0_PASS", invalid_reason="x", run_meta={})


def test_render_qa_md_runs(small_grid):
    md = g0.render_qa_md(g0.run_g0(_fetcher(_store()), {}))
    assert "G0_PASS" in md and "No model" in md


def test_anomaly_census_classifies_all_rows_without_stopping():
    from research.top_risk_radar_v1 import g1_g0_anomaly_census as cen
    ym = (2026, 10)
    lines = _lines(ym)[:10]
    p = lines[3].split(",")
    p[6] = str(int(p[6]) + 3_600_000)  # close_time one hour late
    lines[3] = ",".join(p)
    lines.insert(6, lines[5])  # duplicate
    counts, samples, n = cen.classify(lines, ym)
    assert n == 11 and counts["close_time"] == 1 and counts["dup_or_disorder"] == 1
    assert sum(counts.values()) == 2 and len(samples) == 2


def test_dodatek1_early_close_bar_accepted_and_counted_other_close_defects_rejected():
    ym = (2018, 7)
    lines = _lines(ym)
    p = lines[4342].split(",")  # 2018-07-04 00:22 analogue of census row 4343
    p[6] = str(int(p[0]) + 28_667)  # close 28.667 s after open (halt)
    lines[4342] = ",".join(p)
    rep, _ = g0.qa_month("XRPUSDT", ym, lines, "a" * 64)
    assert rep["truncated_close_bars"] == 1 and rep["missing_minutes"] == 0
    for bad in (int(p[0]) - 1, int(p[0]) + 60_000):  # before open / in the next minute
        q = list(p)
        q[6] = str(bad)
        ls = list(lines)
        ls[4342] = ",".join(q)
        with pytest.raises(g0.G0Error, match="close_time"):
            g0.qa_month("XRPUSDT", ym, ls, "a" * 64)


def test_dodatek1b_inverted_close_zero_volume_dropped_as_missing_else_invalid():
    ym = (2020, 12)
    s, _ = g0.month_bounds(ym)
    lines = _lines(ym)
    i = 29648  # 2020-12-21 14:08 analogue
    p = lines[i].split(",")
    p[6] = str(int(p[0]) - 1_238_344)  # close 20 min before open (census row)
    p[5], p[7], p[8] = "0.00000000", "0.00000000", "0"
    lines[i] = ",".join(p)
    rep, present = g0.qa_month("XRPUSDT", ym, lines, "a" * 64)
    assert rep["missing_minutes"] == 1 and rep["dropped_inverted_close_zero_volume"] == [
        (s + timedelta(minutes=i)).isoformat()]
    assert rep["truncated_close_bars"] == 0
    q = list(p)
    q[8] = "3"  # same inversion but with trades => still a structural defect
    lines[i] = ",".join(q)
    with pytest.raises(g0.G0Error, match="close_time"):
        g0.qa_month("XRPUSDT", ym, lines, "a" * 64)
