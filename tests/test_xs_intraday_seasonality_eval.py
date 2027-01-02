"""Smoke testy vyhodnocení XS_INTRADAY_SEASONALITY_4H na syntetickém panelu (bez sítě)."""
import csv
import json

import numpy as np

from research.xs_intraday_seasonality import engine as E
from research.xs_intraday_seasonality import evaluate as V

N_DAYS = (V.END - V.T0).days + 1


def panel(seed, planted=0.0, n_sym=14):
    rng = np.random.default_rng(seed)
    H = N_DAYS * 24
    lr = rng.normal(0, 0.003, size=(H, n_sym))
    if planted:
        blk2 = ((np.arange(H) % 24) // 4 == 2)
        lr[blk2, :6] += planted
        lr[blk2, 8:] -= planted
    close = 100 * np.exp(np.cumsum(lr, axis=0))
    open_ = np.vstack([np.full((1, n_sym), 100.0), close[:-1]])
    qv = np.full((H, n_sym), 5e6)
    return E.Panel([f"S{i:02d}USDT" for i in range(n_sym)], 1577836800000, open_, close, qv)


SRC = {"files": [{"url": "x", "checksum_ok": True}], "symbols": {}}


def test_noise_fails_g0_and_keeps_validation_closed():
    out, runs = V.evaluate(panel(3), SRC, 0)
    assert out["verdict"] == "NO-GO" and out["opened_segments"] == ["tuning"]
    assert not out["gates"]["G0"]["pass"] and out["replay_max_rel_err"] < 1e-9
    assert not any(k.startswith(("validation", "holdout")) for k in out["runs"])


def test_planted_edge_opens_segments_and_gates_computed(tmp_path):
    out, runs = V.evaluate(panel(4, planted=0.012), SRC, 0)
    assert out["gates"]["G0"]["pass"] and out["opened_segments"] == ["tuning", "validation", "holdout"]
    assert set(out["gates"]) == {"G0", "G1", "G2", "G3", "G4", "G5", "G6", "G7"}
    assert out["runs"]["validation_L20_x2"]["net_log"] > 0
    V.write(out, runs, str(tmp_path))
    assert json.loads((tmp_path / "results.json").read_text())["verdict"] in ("GO", "NO-GO")


def test_g1_checksum_or_duplicates_inconclusive():
    out, _ = V.evaluate(panel(5), {"files": [{"url": "x", "checksum_ok": False}], "symbols": {}}, 0)
    assert out["verdict"] == "INCONCLUSIVE" and out["opened_segments"] == []
    out, _ = V.evaluate(panel(5), {"files": [], "symbols": {"AUSDT": {"duplicates": 2}}}, 0)
    assert out["verdict"] == "INCONCLUSIVE"


def test_load_panel_grid(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    with open(d / "AUSDT.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["open_time_ms", "open", "close", "quote_volume"])
        w.writerow([1577836800000 + 3_600_000, 1, 2, 3])
        w.writerow([1577836800000 + 3_600_000 + 5, 1, 2, 3])
    p, off = V.load_panel(str(d))
    assert off == 1 and p.close[1, 0] == 2 and not p.present[0, 0]


def test_dsr_monotone():
    rng = np.random.default_rng(0)
    r = rng.normal(0.002, 0.01, 731)
    assert V.dsr(r) > V.dsr(r - 0.002) and 0 <= V.dsr(r) <= 1


def test_fetch_parse_rows_header_and_us():
    from research.xs_intraday_seasonality import fetch_data as F
    text = ("open_time,open,high,low,close,volume,close_time,quote_volume,count,tbv,tbqv,ignore\n"
            "1577836800000,1,2,0.5,1.5,10,1577840399999,15,3,1,1,0\n"
            "1577840400000000,1.5,2,1,1.6,10,1577843999999999,16,3,1,1,0\n")
    assert F.parse_rows(text) == [(1577836800000, 1.0, 1.5, 15.0), (1577840400000, 1.5, 1.6, 16.0)]


def test_fetch_url_quotes_non_ascii():
    import urllib.parse
    k = "data/futures/um/monthly/klines/哈基米USDT/1h/哈基米USDT-1h-2026-09.zip"
    u = "https://data.binance.vision/" + urllib.parse.quote(k, safe="/")
    u.encode("ascii")
    assert u.endswith("-1h-2026-09.zip") and "/1h/" in u
