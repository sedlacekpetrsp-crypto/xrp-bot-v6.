"""Offline testy kroku 0 UPBIT_KRW_LISTING_SHOCK (bez sítě, syntetická data)."""
import csv
import json
import os
from datetime import date, datetime, timezone

from research.upbit_listing_step0 import audit as A

PERPS = {"ABC": [("ABCUSDT", date(2020, 1, 1), date(2026, 11, 30))],
         "PEPE": [("1000PEPEUSDT", date(2023, 5, 5), date(2026, 11, 30))]}


def test_title_filter():
    assert A.is_krw_listing("[거래] 에이비씨(ABC) KRW, USDT 마켓 디지털 자산 추가")
    assert A.is_krw_listing("[거래] 원화 마켓 신규 거래지원 안내 (ABC)")
    assert not A.is_krw_listing("[거래] 에이비씨(ABC) BTC 마켓 디지털 자산 추가")
    assert not A.is_krw_listing("[거래] 에이비씨(ABC) KRW 마켓 거래지원 종료 안내")
    assert not A.is_krw_listing("[거래] 에이비씨(ABC) KRW 마켓 디지털 자산 추가 일정 변경")
    assert not A.is_krw_listing("[입출금] 에이비씨(ABC) KRW 마켓 입출금 일시 중단")


def test_tickers():
    assert A.tickers("[거래] 에이(ABC), 비(DEFG) KRW, BTC, USDT 마켓 디지털 자산 추가") == ["ABC", "DEFG"]
    assert A.tickers("(KRW) (BTC) (USDT) (X)") == []


def test_parse_ts_and_pick():
    assert A.parse_ts("2024-03-05T14:00:00+09:00") == datetime(2024, 3, 5, 5, 0, tzinfo=timezone.utc)
    assert A.parse_ts("2024-03-05 14:00:00") == datetime(2024, 3, 5, 5, 0, tzinfo=timezone.utc)   # bez posunu = KST
    t, f = A.pick_t0({"listed_at": "2024-03-06T10:00:00+09:00", "first_listed_at": "2024-03-05T10:00:00+09:00"})
    assert f == "first_listed_at" and t.day == 5
    assert A.pick_t0({"listed_at": "garbage"}) == (None, None)


def test_extract_items():
    assert A.extract_items({"data": {"notices": [{"id": 1}], "total_pages": 3}}) == ([{"id": 1}], 3)
    assert A.extract_items({"data": {"list": [{"id": 2}]}}) == ([{"id": 2}], None)
    assert A.extract_items({"success": False}) == ([], None)


def _n(i, ts, title):
    return (i, A.parse_ts(ts), "listed_at", title)


def test_build_events_perp_window_dedup_calendar():
    t = "[거래] 에이비씨(ABC) KRW 마켓 디지털 자산 추가"
    rows = A.build_events([
        _n(1, "2020-01-05T10:00:00+09:00", t),            # perp jen 4 dny ⇒ bez_perpu
        _n(2, "2021-02-01T10:00:00+09:00", t),            # ok
        _n(3, "2021-02-20T10:00:00+09:00", t),            # dedup30
        _n(4, "2021-03-05T10:00:00+09:00", t),            # 32 dní ⇒ ok
        _n(5, "2026-11-29T10:00:00+09:00", t),            # mimo kalendář
        _n(6, "2024-01-01T10:00:00+09:00", "[거래] 페페(PEPE) KRW 마켓 디지털 자산 추가"),   # 1000PEPE
        _n(7, "2024-01-01T10:00:00+09:00", "[거래] 엑스(XYZ) KRW 마켓 디지털 자산 추가"),    # bez perpu
    ], PERPS)
    r = {x["id"]: x["reason"] for x in rows}
    assert r == {1: "bez_perpu", 2: "ok", 3: "dedup30", 4: "ok", 5: "mimo_kalendar", 6: "ok", 7: "bez_perpu"}
    assert [x["perp"] for x in rows if x["id"] == 6] == ["1000PEPEUSDT"]


def test_perp_after_condition():
    assert A.perp_ok([("S", date(2020, 1, 1), date(2021, 1, 2))], date(2021, 1, 1)) is None
    assert A.perp_ok([("S", date(2020, 1, 1), date(2021, 1, 3))], date(2021, 1, 1)) == "S"


def test_power_split_counts_days_once():
    h0 = A.split_day()
    n = (A.CAL1 - A.CAL0).days + 1
    assert (A.CAL1 - h0).days + 1 == round(0.2 * n)
    rows = [{"t0": "2021-01-01T01:00:00Z", "eligible": 1}, {"t0": "2021-01-01T05:00:00Z", "eligible": 1},
            {"t0": h0.isoformat() + "T00:00:00Z", "eligible": 1}, {"t0": "2021-01-02T00:00:00Z", "eligible": 0}]
    pw = A.power(rows)
    assert pw["n_eff_dev"] == 1 and pw["n_eff_hold"] == 1 and pw["n_events"] == 3


def test_gate_order():
    pw_ok = {"n_eff_dev": 300, "n_eff_hold": 75}
    assert A.gate(False, None, pw_ok, 1, 50, 1, 50) == ("NO-GO", "BLOCKER_ACCESS")
    assert A.gate(True, "2020-07-01", pw_ok, 1, 50, 1, 50) == ("NO-GO", "BLOCKER_HISTORY")
    assert A.gate(True, "2018-01-01", {"n_eff_dev": 299, "n_eff_hold": 75}, 1, 50, 1, 50)[1] == "POWER_NO-GO"
    assert A.gate(True, "2018-01-01", pw_ok, 0.95, 29, 1, 50)[1] == "COVERAGE_FAIL"
    assert A.gate(True, "2018-01-01", pw_ok, 0.95, 30, 0.89, 50)[1] == "COVERAGE_FAIL"
    assert A.gate(True, "2018-01-01", pw_ok, 0.9, 30, 0.9, 30) == ("GO_FREEZE_PROTOCOL", "PASS")


def test_precision_recall():
    rows = [{"t0": "2021-02-01T01:00:00Z", "ticker": "ABC", "eligible": 1},
            {"t0": "2023-06-01T01:00:00Z", "ticker": "PEPE", "eligible": 1}]
    fc = {"ABC": date(2021, 2, 2), "PEPE": date(2023, 7, 1)}
    p = A.precision_checks(rows, fc)
    assert [c["ok"] for c in p] == [1, 0]
    rc = A.recall_checks(rows, fc, PERPS)
    assert [(c["ticker"], c["ok"]) for c in rc] == [("ABC", 1), ("PEPE", 0)]


def test_recount_matches(tmp_path):
    rows = [{"id": 1, "t0": "2021-02-01T01:00:00Z", "field": "listed_at", "ticker": "ABC", "perp": "ABCUSDT",
             "eligible": 1, "reason": "ok"}]
    checks = [{"kind": "precision", "ticker": "ABC", "t0_date": "2021-02-01", "first_candle": "2021-02-02", "ok": 1}]
    A.write_csv(tmp_path / "events.csv", rows, A.EV_FIELDS)
    A.write_csv(tmp_path / "checks.csv", checks, A.CK_FIELDS)
    pw = A.power(rows)
    pr, pn = A.rate(checks, "precision")
    rc, rn = A.rate(checks, "recall")
    v, _ = A.gate(True, "2018-01-01", pw, pr, pn, rc, rn)
    json.dump({"access": True, "earliest_notice": "2018-01-01", "power": pw, "precision": pr, "recall": rc,
               "verdict": v}, open(tmp_path / "step0.json", "w"))
    A.recount(str(tmp_path))
    assert json.load(open(tmp_path / "recount.json"))["match"] is True
