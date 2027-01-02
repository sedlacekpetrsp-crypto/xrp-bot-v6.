"""Syntetické testy kroku 0 NEW3 A CADENCE (bez sítě, bez dat)."""
import random
from datetime import date, timedelta

from research.new3.core import cadence
from research.new3_cadence_step0 import audit as A


def _mins(xs_by_off):
    """offset → (q, tb) z požadovaného x (q = 100)."""
    return {o: (100.0, 50.0 * (1 + x)) for o, x in xs_by_off.items()}


def test_ts_microseconds_and_day():
    ms = 1_735_689_600_000          # 2025-01-01 00:00 UTC
    assert A.ts_ms(str(ms)) == ms
    assert A.ts_ms(str(ms * 1000)) == ms
    assert A.day_of(ms) == date(2025, 1, 1)


def test_parse_1m_window_offsets_and_filter():
    base = 1_735_689_600_000        # 2025-01-01
    lines = []
    for minute in range(1440):
        ts = base + minute * 60_000
        lines.append(f"{ts * 1000},1,1,1,1,1,0,{100 + minute},5,0,{40 + minute},0")
    out = A.parse_1m_window("\n".join(lines), {date(2025, 1, 1)})
    m = out[date(2025, 1, 1)]
    assert len(m) == 64 and min(m) == 0 and max(m) == 63
    assert m[0] == (100.0 + 22 * 60 + 56, 40.0 + 22 * 60 + 56)
    assert A.parse_1m_window("\n".join(lines), {date(2025, 1, 2)}) == {}


def test_parse_1d_header_skipped():
    t = "open_time,o,h,l,c,v,ct,qv,n,tbb,tbq,i\n1735689600000,1,1,1,1,1,0,200,5,0,120,0\n"
    assert A.parse_1d(t) == {date(2025, 1, 1): (200.0, 120.0)}


def test_member_features_matches_core_and_shift():
    random.seed(1)
    xs = {o: random.uniform(-0.9, 0.9) for o in range(64)}
    f = A.member_features(_mins(xs))
    assert abs(f["cad"] - cadence([xs[o] for o in range(4, 64)])) < 1e-12
    assert abs(f["c2"] - cadence([xs[o] for o in range(2, 62)])) < 1e-12
    assert abs(f["sumx"] - sum(xs[o] for o in range(4, 64))) < 1e-9
    assert abs(f["nf"] - sum(xs[o] for o in range(4, 64)) / 60) < 1e-9   # stejné q ⇒ nf = průměr x


def test_member_invalid_on_gap_zero_or_bad_tb():
    xs = {o: 0.1 for o in range(64)}
    m = _mins(xs)
    del m[30]
    assert A.member_features(m) is None
    m = _mins(xs)
    m[10] = (0.0, 0.0)
    assert A.member_features(m) is None
    m = _mins(xs)
    m[10] = (100.0, 101.0)
    assert A.member_features(m) is None
    m = _mins(xs)
    del m[0]                       # chybí jen minuta posunu s=4 ⇒ člen platný, c4 None
    f = A.member_features(m)
    assert f is not None and f["c4"] is None and f["c3"] is not None
    assert A.member_features(None) is None


def test_perp_mapping_and_eligibility():
    perps = {"BTCUSDT", "1000SHIBUSDT", "1000000MOGUSDT", "PEPEUSDT", "1000PEPEUSDT"}
    assert A.perp_for("BTCUSDT", perps) == ("BTCUSDT",)
    assert A.perp_for("SHIBUSDT", perps) == ("1000SHIBUSDT",)
    assert A.perp_for("MOGUSDT", perps) == ("1000000MOGUSDT",)
    assert A.perp_for("PEPEUSDT", perps) == ("PEPEUSDT", "1000PEPEUSDT")
    assert A.perp_for("ETHUSDT", perps) == ()
    assert not A.eligible_spot("USDCUSDT") and not A.eligible_spot("FDUSDUSDT") and not A.eligible_spot("BTCBUSD")
    assert A.eligible_spot("XRPUSDT")


def test_universe_pit_turnover_perp_and_history():
    d = date(2021, 3, 1)
    mk = lambda v, n=30: {d - timedelta(days=k): (v, v / 2) for k in range(1, n + 1)}  # noqa: E731
    spot = {"AUSDT": mk(10.0), "BUSDT": mk(30.0), "CUSDT": mk(20.0), "DUSDT": mk(99.0, 29), "EUSDT": mk(50.0)}
    spot["AUSDT"][d] = (1e12, 0)    # den D se nesmí použít
    span = ({"2021-03"}, date(2020, 1, 1), date(2022, 1, 1))
    info = {"AUSDT": span, "BUSDT": span, "CUSDT": span, "DUSDT": span,
            "EUSDT": ({"2021-03"}, date(2021, 3, 2), date(2022, 1, 1))}      # perp až po D
    po = {s: (s,) for s in spot}
    assert A.universe(spot, info, po, d) == ["BUSDT", "CUSDT", "AUSDT"]


def test_tf5_and_segment():
    d = date(2021, 1, 10)
    daily = {d - timedelta(days=k): (100.0, 60.0) for k in range(1, 6)}
    assert abs(A.tf5(daily, d) - 0.1) < 1e-12
    del daily[d - timedelta(days=5)]
    assert A.tf5(daily, d) is None
    assert A.segment(date(2025, 7, 13)) == "dev" and A.segment(date(2025, 7, 14)) == "hold"


def _panel(n_days, seed=0, persist=0.0):
    random.seed(seed)
    syms = [f"S{i:02d}USDT" for i in range(20)]
    prev = {s: random.gauss(0, 1) for s in syms}
    out = []
    d = A.D0
    for _ in range(n_days):
        for r, s in enumerate(syms, 1):
            v = persist * prev[s] + random.gauss(0, 1)
            prev[s] = v
            out.append({"D": d, "rank": r, "sym": s, "valid": True, "cad": v, "sumx": v + random.gauss(0, 3),
                        "nf": random.gauss(0, 1), "tf5": random.gauss(0, 1), "c1": v, "c2": None, "c3": v, "c4": v})
        d += timedelta(days=1)
    return out


def test_analyze_and_recount_agree_and_neff():
    p = _panel(120, persist=0.8)
    res = A.analyze(p)
    rc = A.recount(p)
    dev = res["segments"]["dev"]
    assert dev["valid"] == rc["dev"]["valid"] == 120
    assert abs(dev["neff"] - rc["dev"]["neff"]) < 1e-9
    assert dev["neff"] < 120 * 0.5                   # perzistentní signál ⇒ N_eff výrazně menší
    for k in ("sumx", "nf", "tf5"):
        assert abs(res["rho_mean"][k] - rc[f"rho_{k}"]) < 1e-9
    assert res["leg_overlap_phase"]["c1"] == 1.0 and res["leg_overlap_phase"]["c2"] is None
    p0 = _panel(120, seed=3, persist=0.0)
    assert A.analyze(p0)["segments"]["dev"]["neff"] > 100   # nezávislé dny ⇒ N_eff ≈ N


def test_day_tie_incomplete_and_gate():
    p = _panel(3)
    for r in p:
        if r["D"] == A.D0 and r["rank"] in (1, 2):
            r["valid"] = False
    day2 = [r for r in p if r["D"] == A.D0 + timedelta(days=1)]
    order = sorted(day2, key=lambda r: -r["cad"])
    order[5]["cad"] = order[4]["cad"]                 # remíza na hranici top-5
    res = A.analyze(p)
    st = res["segments"]["dev"]
    assert st["incomplete"] == 1 and st["tie"] == 1 and st["valid"] == 1
    assert A.recount(p)["dev"]["valid"] == 1
    assert res["gate"]["verdict"] == "NO-GO"           # N_eff 1 < 300
    g = A.gate({"segments": {"dev": {"neff": 400}, "hold": {"neff": 80}},
                "rho_mean": {"sumx": 0.3, "nf": -0.2, "tf5": 0.1}})
    assert g["verdict"] == "GO_FREEZE_PROTOCOL"
    g = A.gate({"segments": {"dev": {"neff": 400}, "hold": {"neff": 80}},
                "rho_mean": {"sumx": 0.55, "nf": -0.2, "tf5": 0.1}})
    assert g["verdict"] == "NO-GO"


def test_panel_roundtrip(tmp_path):
    p = _panel(2)
    p[0]["valid"] = False
    for k in ("cad", "sumx", "nf", "c1", "c3", "c4"):
        p[0][k] = None
    path = tmp_path / "panel.csv.gz"
    A.write_panel(path, p)
    q = A.read_panel(path)
    assert len(q) == len(p) and q[0]["valid"] is False and q[0]["cad"] is None
    assert q[1]["cad"] == p[1]["cad"] and q[1]["c2"] is None
