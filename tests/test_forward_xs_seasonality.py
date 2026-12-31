"""Offline testy forward runneru XS_INTRADAY_SEASONALITY_4H (syntetická data, bez sítě)."""
import json
from datetime import timedelta

import numpy as np

from research.forward.xs_seasonality_4h import run as R


def synth_rows(n_sym=16, n_days=60, seed=3):
    rng = np.random.default_rng(seed)
    p0 = R.build_panel(["X"], {}, R.PANEL_START)            # jen pro t0
    t0 = p0.t0_ms
    syms = [f"S{i:02d}USDT" for i in range(n_sym)]
    rows = {}
    for j, s in enumerate(syms):
        lr = rng.normal(0, 0.003, n_days * 24)
        c = 100 * np.exp(np.cumsum(lr))
        o = np.concatenate([[100.0], c[:-1]])
        rows[s] = [(t0 + h * 3_600_000, o[h], c[h], 5e7 + 1e7 * j) for h in range(n_days * 24)]
    return syms, rows


def test_panel_grid_and_missing():
    syms, rows = synth_rows(n_sym=2, n_days=55)
    rows["S01USDT"] = rows["S01USDT"][:-5]
    last = R.PANEL_START + timedelta(days=54)
    p = R.build_panel(syms, rows, last)
    assert p.D == 55 and p.present[:, 0].all() and not p.present[-5:, 1].any()


def test_evaluate_forward_only_and_replay(tmp_path):
    syms, rows = synth_rows()
    last = R.PANEL_START + timedelta(days=59)
    p = R.build_panel(syms, rows, last)
    s, res = R.evaluate(p)
    assert s["days"] == (last - R.FORWARD_START).days + 1 == 10
    assert s["blocks"] == 60
    first_block_ms = res["blocks"][0][0] * 3_600_000 + p.t0_ms
    start_ms = int(R.datetime(2026, 12, 18, tzinfo=R.timezone.utc).timestamp() * 1000)
    assert first_block_ms == start_ms                      # žádný obchod před forward startem
    assert s["replay_max_rel_err"] < 1e-9
    assert s["x1"]["net_return"] > s["x2"]["net_return"] > s["x3"]["net_return"]
    s.update(last_day=last.isoformat(), files=0, pool_n=len(syms), run_at="t", state="RUNNING")
    R.write_outputs(str(tmp_path), s, res, p)
    assert "NE ověřená strategie" in (tmp_path / "STATUS.md").read_text()
    assert "Neověřené nohy: 0" in (tmp_path / "STATUS.md").read_text()
    assert json.loads((tmp_path / "summary.json").read_text())["days"] == 10


def test_no_lookahead_future_shock():
    syms, rows = synth_rows()
    last = R.PANEL_START + timedelta(days=59)
    p1 = R.build_panel(syms, rows, last)
    sch1 = R.E.strategy_schedule(p1, R.L, 50, 59)
    rows2 = {k: list(v) for k, v in rows.items()}
    cut = p1.t0_ms + (55 * 24) * 3_600_000
    rows2["S03USDT"] = [(t, o * 3, c * 3, q * 50) if t >= cut else (t, o, c, q) for t, o, c, q in rows["S03USDT"]]
    p2 = R.build_panel(syms, rows2, last)
    sch2 = R.E.strategy_schedule(p2, R.L, 50, 59)
    k = (55 - 50) * 6
    assert sch1[:k] == sch2[:k]                            # bloky před šokem beze změny


def test_track_revisions(tmp_path):
    k_old = "data/futures/um/daily/klines/AUSDT/1h/AUSDT-1h-2026-12-20.zip"
    k_late = "data/futures/um/daily/klines/BUSDT/1h/BUSDT-1h-2026-12-20.zip"
    k_new = "data/futures/um/daily/klines/AUSDT/1h/AUSDT-1h-2026-12-21.zip"
    (tmp_path / "data_source.json").write_text(json.dumps({"files_sha256": {k_old: "a"}}))
    (tmp_path / "summary.json").write_text(json.dumps({"last_day": "2026-12-20"}))
    n = R.track_revisions(str(tmp_path), {k_old: "a", k_late: "b", k_new: "c"}, "t1")
    revs = json.loads((tmp_path / "revisions.json").read_text())
    assert n == 1 and revs[0]["key"] == k_late and revs[0]["kind"] == "added"   # nový den se nepočítá
    assert R.track_revisions(str(tmp_path), {k_old: "a"}, "t2") == 1            # kumulativní, bez duplicity
