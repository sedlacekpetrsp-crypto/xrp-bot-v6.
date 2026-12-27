import math
import random
from datetime import date, timedelta

from research.onchain_activity_step0 import audit as A


def test_base_mapping():
    assert A.base_of("BTCUSDT") == "btc"
    assert A.base_of("1000SATSUSDT") == "sats"
    assert A.base_of("SUSDT") is None and A.base_of("WUSDT") is None
    assert A.base_of("PAXGUSDT") is None and A.base_of("USDCUSDT") is None
    assert A.base_of("币安人生USDT") is None
    assert A.base_of("BTCBUSD") is None


def test_aa_uses_only_d_minus_2_and_earlier():
    d = date(2024, 3, 1)
    s = {d - timedelta(days=k): 100.0 for k in range(2, 40)}
    s[d - timedelta(days=2)] = 200.0
    s[d - timedelta(days=1)] = 1e9  # D−1 a D se nesmí použít
    s[d] = 1e9
    aa, gr7 = A.aa_feature(s, d)
    assert abs(aa - math.log(2.0)) < 1e-12
    assert gr7 is not None


def test_aa_missing_or_zero():
    d = date(2024, 3, 1)
    s = {d - timedelta(days=k): 100.0 for k in range(2, 40)}
    del s[d - timedelta(days=20)]
    assert A.aa_feature(s, d)[0] is None
    s[d - timedelta(days=20)] = 0.0
    assert A.aa_feature(s, d)[0] is None


def test_day_status():
    assert A.day_status(19, list(range(15))) == "univ_lt20"
    assert A.day_status(20, list(range(9))) == "incomplete"
    assert A.day_status(20, [float(x) for x in range(12)]) == "valid"
    v = [5.0, 5.0, 5.0, 5.0] + [float(x) for x in range(8)]
    assert A.day_status(20, v) == "tie"


def test_avg_rank_ties():
    assert A.avg_rank([3.0, 1.0, 3.0]) == [2.5, 1.0, 2.5]


def _synthetic(ndays=400, persist=0.0, seed=1):
    rnd = random.Random(seed)
    syms = [f"S{i:02d}USDT" for i in range(20)]
    prev = {s: rnd.gauss(0, 1) for s in syms}
    rows = []
    d0 = date(2021, 1, 1)
    for t in range(ndays):
        d = d0 + timedelta(days=t)
        seg = "dev" if t < int(ndays * 0.8) else "hold"
        for i, s in enumerate(syms):
            v = persist * prev[s] + rnd.gauss(0, 1)
            prev[s] = v
            rows.append({"D": d, "seg": seg, "rank": i + 1, "sym": s, "valid": True, "aa": v,
                         "gr7": rnd.gauss(0, 1), "av": v + rnd.gauss(0, 3), "an": rnd.gauss(0, 1),
                         "size": rnd.gauss(0, 1), "ret1d": rnd.gauss(0, 1),
                         "tf5": None if t % 50 == 0 else rnd.gauss(0, 1)})
    return rows


def test_analyze_recount_match_and_iid_neff():
    p = _synthetic()
    res = A.analyze(p)
    rc = A.recount(p)
    for seg in ("dev", "hold"):
        assert res["segments"][seg]["valid"] == rc[seg]["valid"]
        assert abs(res["segments"][seg]["neff"] - rc[seg]["neff"]) < 1e-9
    for k in A.CONTROLS:
        assert abs(res["rho_mean"][k] - rc[f"rho_{k}"]) < 1e-9
    assert res["segments"]["dev"]["neff"] > 250  # iid ⇒ N_eff ≈ N (320)


def test_persistence_reduces_neff():
    a = A.analyze(_synthetic(persist=0.0))["segments"]["dev"]["neff"]
    b = A.analyze(_synthetic(persist=0.9))["segments"]["dev"]["neff"]
    assert b < a / 3


def test_gate_logic():
    res = {"segments": {"dev": {"neff": 300.0}, "hold": {"neff": 75.0}},
           "rho_mean": {k: 0.1 for k in A.CONTROLS}}
    assert A.gate(res)["verdict"] == "GO_FREEZE_PROTOCOL"
    res["rho_mean"]["av"] = 0.5
    assert A.gate(res)["verdict"] == "NO-GO"
    res["rho_mean"]["av"] = 0.1
    res["segments"]["hold"]["neff"] = 74.9
    assert A.gate(res)["verdict"] == "NO-GO"


def test_universe_input_readable():
    u = A.read_universe()
    assert len(u) == 50065
    assert u[0]["D"] == date(2020, 1, 1)
    assert {r["seg"] for r in u} == {"dev", "hold"}
