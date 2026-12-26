"""Offline testy DERIBIT_OPTION_FLOW_1D krok 0 (bez sítě, syntetická data)."""
import gzip
import json
import math
import os
import sys
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from research.deribit_optflow_step0 import audit as A  # noqa: E402


def _t(tid, ts, inst, direction="buy", amount=1.0, idx=100.0, block=None):
    d = {"trade_id": tid, "timestamp": ts, "instrument_name": inst, "direction": direction,
         "amount": amount, "index_price": idx}
    if block:
        d["block_trade_id"] = block
    return d


def test_aggregate_dedupe_window_and_sides():
    tr = [_t("1", 10, "BTC-27DEC24-100000-C"), _t("1", 10, "BTC-27DEC24-100000-C"),
          _t("2", 11, "BTC-27DEC24-90000-P", amount=2), _t("3", 12, "BTC-27DEC24-90000-P", direction="sell"),
          _t("4", 99, "BTC-27DEC24-90000-C"), _t("5", 5, "BTC-27DEC24-90000-C"),
          _t("6", 13, "BTC-27DEC24-90000-C", block="B1")]
    g = A.aggregate(tr, 10, 20)
    assert g["n_trades"] == 4                       # 1, 2, 3, 6 (duplikát a mimo okno vyřazeny)
    assert g["CB"] == 200.0 and g["PB"] == 200.0 and g["block"] == 100.0
    assert A.flow_of(g["CB"], g["PB"]) == 0.0
    assert A.flow_of(0, 0) is None


def test_zscore_uses_only_past_and_min_base():
    d0 = date(2020, 1, 1)
    dl = A.days(d0, d0 + timedelta(days=120))
    flows = {d: (0.1 if i % 2 else -0.1) for i, d in enumerate(dl)}
    target = dl[-1]
    flows[target] = 0.5
    flows[target - timedelta(days=1)] = 99.0           # D−1 se do báze nepočítá (báze D−91 … D−2)
    z = A.zscores(flows, [target, dl[30]])
    base = [flows[target - timedelta(days=k)] for k in range(2, 92)]
    m = sum(base) / len(base)
    sd = math.sqrt(sum((x - m) ** 2 for x in base) / (len(base) - 1))
    assert abs(z[target] - (0.5 - m) / sd) < 1e-12
    assert z[dl[30]] is None                            # < 60 platných dní báze


def test_n_eff_persistence_and_cap():
    alt = [1, -1] * 200
    assert A.n_eff(alt) == 400.0                        # ρ1 < 0 ⇒ bez snížení
    blocks = ([1] * 5 + [0] * 5) * 40
    assert A.n_eff(blocks) < 200
    assert A.n_eff([0] * 50) == 0.0


def test_spearman_ties_and_min_pairs():
    a = list(range(150))
    assert abs(A.spearman(a, [2 * x for x in a]) - 1.0) < 1e-12
    assert A.spearman(a[:50], a[:50]) is None
    b = [x if x % 3 else None for x in a]
    assert A.spearman(a, b) is not None


def test_segment_split():
    assert A.segment(A.D0) == "dev" and A.segment(A.D1) == "hold"
    n = (A.D1 - A.D0).days + 1
    hold = sum(1 for d in A.days(A.D0, A.D1) if A.segment(d) == "hold")
    assert hold == round(n * 0.2)


def test_parse_binance_ms_and_us():
    t1 = "1577836800000,1,2,0.5,1.5,10,1577923199999,100,5,60,40,0"
    t2 = "1735689600000000,1,2,0.5,1.5,10,1735775999999999,100,5,60,40,0"
    out = A.parse_binance_1d(t1 + "\n" + t2)
    assert out[date(2020, 1, 1)] == (2.0, 0.5, 1.5, 100.0, 40.0)
    assert date(2025, 1, 1) in out


def test_controls_no_lookahead():
    d = date(2021, 3, 10)
    spot = {d - timedelta(days=k): (110.0, 100.0, 100.0 + k, 1000.0, 600.0) for k in range(1, 40)}
    spot[d] = (1e9, 1.0, 1e9, 1.0, 1.0)                 # den D se nesmí použít
    tot = {d - timedelta(days=k): 10.0 for k in range(0, 40)}
    c = A.controls(spot, tot, d)
    assert abs(c["ret1d"] - math.log(101 / 102)) < 1e-12
    assert abs(c["ret5d"] - math.log(101 / 106)) < 1e-12
    assert abs(c["rng"] - math.log(1.1)) < 1e-12
    assert abs(c["tf1d"] - 0.1) < 1e-12
    assert abs(c["tbuy_opt"]) < 1e-12


def _synthetic_rows():
    rows = []
    for a in A.ASSETS:
        opt = {}
        for i, d in enumerate(A.days(A.FETCH0, A.D1)):
            cb = 100 + (i * 37 % 61)
            pb = 100 + (i * 53 % 67)
            opt[d] = {"n_trades": 500, "CB": float(cb), "PB": float(pb), "block": 0.0, "pages": 1}
        opt[date(2022, 5, 5)] = None
        spot = {d: (2.0 + (i % 7) / 10, 1.0, 1.5 + (i * 13 % 17) / 10, 100.0, 50.0 + (i % 11))
                for i, d in enumerate(A.days(A.FETCH0, A.D1))}
        rows += A.build_rows(a, opt, spot, A.days(A.D0, A.D1))
    return rows


def test_build_rows_states_and_signal():
    rows = _synthetic_rows()
    by = {(r["asset"], r["D"]): r for r in rows}
    assert by[("BTC", "2022-05-06")]["state"] == "incomplete"
    v = [r for r in rows if r["state"] == "valid"]
    assert v and all((r["s"] != 0) == (abs(r["z"]) >= 1) for r in v)
    assert all(r["s"] == 0 for r in rows if r["state"] != "valid")


def test_run_stats_and_recount_roundtrip(tmp_path):
    rows = _synthetic_rows()
    A.write_panel(tmp_path / "panel.csv.gz", rows)
    res = A.stats(A.read_panel(tmp_path / "panel.csv.gz"))
    res["completeness_verify"] = {"ok": True}
    assert res["verdict"] in ("GO_FREEZE_PROTOCOL", "POWER_NO-GO", "OVERLAP_NO-GO", "DATA_NO-GO")
    (tmp_path / "step0.json").write_text(json.dumps(res, default=str))
    A.recount(str(tmp_path))
    assert json.loads((tmp_path / "recount.json").read_text())["match"] is True
    res["n_eff"]["dev"] += 1.0
    (tmp_path / "step0.json").write_text(json.dumps(res, default=str))
    try:
        A.recount(str(tmp_path))
        raise AssertionError("recount měl selhat")
    except SystemExit:
        pass


def test_gate_order_coverage_first():
    rows = []
    for a in A.ASSETS:
        for i, d in enumerate(A.days(A.D0, A.D1)):
            rows.append({"asset": a, "D": d.isoformat(), "seg": A.segment(d),
                         "state": "incomplete" if i % 10 == 0 else "valid", "n_trades": "500", "CB": "1", "PB": "1", "block": "0",
                         "flow": "0", "z": str((i % 5) - 2), "s": str(1 if i % 5 == 4 else 0),
                         **{k: str(i % 7) for k in A.CONTROLS}})
    assert A.stats(rows)["verdict"] == "DATA_NO-GO"


def test_fetch_day_pagination_and_failclosed():
    d = date(2023, 1, 1)
    s = A.day_ms(d)
    p1 = {"result": {"trades": [_t(str(i), s + i, "BTC-X-1-C") for i in range(1000)], "has_more": True}}
    p2 = {"result": {"trades": [_t("999", s + 999, "BTC-X-1-C"), _t("1000", s + 1000, "BTC-X-1-P")], "has_more": False}}
    pages = iter([json.dumps(p1).encode(), json.dumps(p2).encode()])
    with mock.patch.object(A, "_get", lambda url: next(pages)):
        g, hs = A.fetch_day("BTC", d)
    assert g["n_trades"] == 1001 and len(hs) == 2 and g["pages"] == 2
    stuck = {"result": {"trades": [_t(str(i), s, "BTC-X-1-C") for i in range(1000)], "has_more": True}}
    with mock.patch.object(A, "_get", lambda url: json.dumps(stuck).encode()):
        g, _ = A.fetch_day("BTC", d)
    assert g is None
    with mock.patch.object(A, "_get", mock.Mock(side_effect=RuntimeError("x"))):
        g, _ = A.fetch_day("BTC", d)
    assert g is None


# ---------------------------------------------------------------- DODATEK 1 (Dot DOT-20261226-1630-PR187)
def test_failclosed_schema():
    ok = _t("1", 10, "BTC-X-1-C")
    assert A.aggregate([ok], 0, 20) is not None
    for bad in ({**ok, "trade_id": None}, {**ok, "trade_id": ""}, {**ok, "amount": 0}, {**ok, "index_price": None},
                {**ok, "direction": "x"}, {**ok, "instrument_name": "BTC-PERPETUAL"}, {**ok, "timestamp": "10"}):
        assert A.aggregate([ok, bad], 0, 20) is None


def test_missing_has_more_failclosed():
    d = date(2023, 1, 1)
    page = {"result": {"trades": [_t("1", A.day_ms(d) + 1, "BTC-X-1-C")]}}
    with mock.patch.object(A, "_get", lambda url: json.dumps(page).encode()):
        g, _ = A.fetch_day("BTC", d)
    assert g is None
    page["result"]["has_more"] = "false"
    with mock.patch.object(A, "_get", lambda url: json.dumps(page).encode()):
        g, _ = A.fetch_day("BTC", d)
    assert g is None


def _rows_from_signals(sb, se, z_ctrl=None):
    rows = []
    for a, sig in (("BTC", sb), ("ETH", se)):
        for i, d in enumerate(A.days(A.D0, A.D1)):
            v = sig[i]
            rows.append({"asset": a, "D": d.isoformat(), "seg": A.segment(d), "state": "valid", "n_trades": "500",
                         "CB": "1", "PB": "1", "block": "0", "flow": "0", "z": str((i * 37 % 101) / 50 - 1),
                         "s": str(v), **{k: str((i * 53 % 97) / 97) for k in A.CONTROLS}})
    return rows


def test_pooled_neff_identical_series_not_doubled():
    n = (A.D1 - A.D0).days + 1
    alt = [(1 if (i // 2) % 2 == 0 else -1) if i % 2 == 0 else 0 for i in range(n)]
    res_same = A.stats(_rows_from_signals(alt, alt))
    res_one = A.stats(_rows_from_signals(alt, [0] * n))
    assert res_same["n_eff"] == res_one["n_eff"]          # shodná řada = žádné zdvojení vzorku
    assert res_same["pooled_calendar"]["dev"]["days_both_active"] == res_same["pooled_calendar"]["dev"]["days_any_active"]
    desc = sum(res_same["assets"][a]["dev"]["n_eff_asset_descriptive"] for a in A.ASSETS)
    assert desc > res_same["n_eff"]["dev"]


def test_p5_gate_dev_only():
    n = (A.D1 - A.D0).days + 1
    rows = _rows_from_signals([0] * n, [0] * n)
    for r in rows:                                       # v holdoutu kontrola = z ⇒ |ρ| = 1, gate to nesmí vidět
        if r["seg"] == "hold":
            r["ret1d"] = r["z"]
    res = A.stats(rows)
    assert res["gates"]["P5_overlap"] is True
    assert abs(res["assets"]["BTC"]["rho_hold_reused_descriptive"]["ret1d"] - 1.0) < 1e-12


def test_verify_day_hourly():
    d = date(2023, 1, 1)
    s = A.day_ms(d)
    trades = [_t(str(i), s + i * 3_600_000 + 5, "BTC-X-1-C") for i in range(24)]

    def fake(url):
        q = dict(x.split("=") for x in url.split("?")[1].split("&"))
        lo, hi = int(q["start_timestamp"]), int(q["end_timestamp"])
        return json.dumps({"result": {"trades": [t for t in trades if lo <= t["timestamp"] <= hi],
                                      "has_more": False}}).encode()
    with mock.patch.object(A, "_get", fake):
        g, _ = A.fetch_day("BTC", d)
        assert g["n_trades"] == 24
        assert A.verify_day_hourly("BTC", d, g["ids"]) is True
        assert A.verify_day_hourly("BTC", d, g["ids"] + ["extra"]) is False
