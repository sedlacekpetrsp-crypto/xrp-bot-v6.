"""Syntetické testy DODATKU A ke kroku 0 XS_SMART_RETAIL_DIVERGENCE_1D (bez sítě, bez dat, bez výnosů)."""
import math
import random
from datetime import date, timedelta

from research.xs_srdiv_step0 import addendum_a as X
from research.xs_srdiv_step0 import audit as T

D = date(2024, 3, 1)
HDR = ("create_time,symbol,sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,"
       "sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio")


def _row(day, k, sym="XUSDT", top=2.0, glob=1.0, oi=100.0):
    return f"{day.isoformat()} {k * 5 // 60:02d}:{k * 5 % 60:02d}:00,{sym},{oi + k},{oi},1.1,{top},{glob},0.9"


def _csv(day, n=288, **kw):
    return "\n".join([HDR] + [_row(day, k, **kw) for k in range(n)])


def test_strict_parse_ok_matches_frozen_parser():
    txt = _csv(D) + "\n" + _row(D + timedelta(days=1), 0) + f"\n{D.isoformat()} 00:17:00,XUSDT,5,5,1,1,1,1"
    slots, diag = X.strict_parse(txt, "XUSDT", D)
    assert diag["reason"] is None and diag["other_date"] == 1 and diag["off_grid"] == 1 and diag["bad_value"] == 0
    assert slots == T.parse_metrics(_csv(D))[D]
    # A-r2 (Dot PR193-R2): duplicitní slot s NaN = duplikát ⇒ den neplatný (detekce slotu před validací hodnot)
    s, dg = X.strict_parse(_csv(D) + f"\n{D.isoformat()} 00:20:00,XUSDT,5,5,1,nan,1,1", "XUSDT", D)
    assert s is None and dg["reason"] == "dup_slot" and dg["dup_diff"] == 1
    # neplatný bod a poté platný řádek téhož slotu ⇒ také duplikát
    s, dg = X.strict_parse(_csv(D, n=3) + f"\n{D.isoformat()} 01:00:00,XUSDT,5,5,1,nan,1,1\n" + _row(D, 12), "XUSDT", D)
    assert s is None and dg["reason"] == "dup_slot"


def test_strict_parse_r2_time_and_header():
    # offset/zóna: fakticky jiný UTC den ⇒ soubor neplatný (ne slot 0)
    assert X.strict_parse(HDR + f"\n{D.isoformat()} 00:00:00+02:00,XUSDT,1,1,1,1,1,1", "XUSDT", D)[1]["reason"] == "time"
    assert X.strict_parse(HDR + f"\n{D.isoformat()} 00:00:00Z,XUSDT,1,1,1,1,1,1", "XUSDT", D)[1]["reason"] == "time"
    assert X.strict_parse(HDR + f"\n{D.isoformat()} 00:00:00.500000,XUSDT,1,1,1,1,1,1", "XUSDT", D)[1]["reason"] == "time"
    assert X.strict_parse(HDR + f"\n{D.isoformat()}T00:00:00,XUSDT,1,1,1,1,1,1", "XUSDT", D)[1]["reason"] == "time"
    assert X.strict_parse(HDR + f"\n{D.isoformat()} 24:00:00,XUSDT,1,1,1,1,1,1", "XUSDT", D)[1]["reason"] == "time"
    dup = HDR.replace("count_toptrader_long_short_ratio", "count_long_short_ratio")
    assert X.strict_parse(_csv(D).replace(HDR, dup), "XUSDT", D)[1]["reason"] == "header_dup"


def test_strict_parse_fail_closed_cases():
    assert X.strict_parse(_csv(D, sym="YUSDT"), "XUSDT", D)[1]["reason"] == "symbol"
    bad_hdr = HDR.replace("count_long_short_ratio", "foo")
    assert X.strict_parse(_csv(D).replace(HDR, bad_hdr), "XUSDT", D)[1]["reason"] == "header"
    assert X.strict_parse(_csv(D) + "\n1,2,3", "XUSDT", D)[1]["reason"] == "ncols"
    assert X.strict_parse(_csv(D) + "\nxx,XUSDT,1,1,1,1,1,1", "XUSDT", D)[1]["reason"] == "time"
    assert X.strict_parse("", "XUSDT", D)[1]["reason"] == "empty"
    s, dg = X.strict_parse(_csv(D) + "\n" + _row(D, 3), "XUSDT", D)          # shodný duplikát
    assert s is None and dg["reason"] == "dup_slot" and dg["dup_same"] == 1
    s, dg = X.strict_parse(_csv(D) + "\n" + _row(D, 3, top=9.0), "XUSDT", D)  # odlišný duplikát
    assert s is None and dg["dup_diff"] == 1
    # neplatná hodnota = jen neplatný bod, ne neplatný soubor
    s, dg = X.strict_parse(_csv(D, n=5) + f"\n{D.isoformat()} 01:00:00,XUSDT,5,5,1,nan,1,1", "XUSDT", D)
    assert s is not None and len(s) == 5 and dg["bad_value"] == 1


def _member(d, sym, perp="P", valid=True, sig=0.0):
    r = {"D": d, "rank": 1, "sym": sym, "perp": perp, "valid": valid, "sig": sig if valid else None, "lvl": 0.0,
         "doi": 0.0, "n_slots": 288.0}
    r.update({k: (0.0 if valid else None) for k in ("ret1d", "ret7d", "av", "size", "tf5")})
    return r


def test_strict_panel_only_removes_and_recomputes():
    mdays = {"P": {D - timedelta(days=k): (0.1 * k, 100.0, 288) for k in range(1, 9)}}
    p = [_member(D, "A"), _member(D, "B", valid=False), _member(D, "C", perp=None, valid=False)]
    sp = X.strict_panel(p, mdays)
    assert sp[0]["valid"] and abs(sp[0]["sig"] - (0.1 - sum(0.1 * k for k in range(2, 9)) / 7)) < 1e-12
    assert not sp[1]["valid"] and not sp[2]["valid"]                         # nepřidá platnost
    mdays["P"][D - timedelta(days=4)] = None                                  # přísně neplatný den ⇒ člen ztracen
    sp = X.strict_panel(p, mdays)
    assert not sp[0]["valid"] and sp[0]["sig"] is None and sp[0]["ret1d"] is None


def _xs_panel(days, rnd, dead=(), dead_valid=True, start=date(2022, 1, 1), corr=0.0):
    panel = []
    for j in range(days):
        d = start + timedelta(days=j)
        for i in range(20):
            s = f"S{i:02d}"
            x = rnd.gauss(0, 1)
            v = dead_valid or s not in dead
            r = {"D": d, "rank": i + 1, "sym": s, "perp": s, "valid": v, "sig": x if v else None, "lvl": x,
                 "n_slots": 288.0, "doi": 0.0}
            for k in T.CONTROLS:
                r[k] = (corr * x + rnd.gauss(0, 1)) if v else None
            panel.append(r)
    return panel


def test_a1_counts_and_hole_bias():
    rnd = random.Random(1)
    dead = [f"S{i:02d}" for i in range(6)]
    p = _xs_panel(60, rnd, dead=dead)
    r = X.a1(p, dead)
    assert r["s_del_valid"] == 6 and r["pass"] and not r["hole_bias"]
    # ukončené symboly: perp je, ale metrics chybí (díra) ⇒ neplatné; 4 z 6 zůstávají platné jen ve dnech < 20
    for row in p:
        if row["sym"] in dead[:2] or (row["sym"] in dead and row["D"] >= date(2022, 1, 20)):
            row["valid"], row["sig"] = False, None
    r = X.a1(p, dead)
    assert r["s_del_valid"] == 4 and not r["pass"] and r["hole_bias"]
    assert r["dead"]["invalid_perp_no_metrics"] > 0 and r["alive"]["invalid_perp_no_metrics"] == 0


def test_a2_per_split_minimum_days_and_abs_share():
    rnd = random.Random(2)
    p = _xs_panel(30, rnd)
    r = X.a2(p)
    assert not r["pass"]                                                     # málo dní (30 < 300)
    assert all(r["controls"][k]["dev"]["days"] > 0 for k in T.CONTROLS)
    p2 = _xs_panel(30, random.Random(3), corr=3.0)
    r2 = X.a2(p2)
    assert r2["controls"]["ret1d"]["dev"]["mean_abs"] > 0.5 and r2["controls"]["ret1d"]["dev"]["share_abs_ge05"] > 0.5


def test_a2_abs_catches_sign_cancellation(monkeypatch):
    # polovina dní ρ ≈ +0,9, polovina ≈ −0,9 ⇒ znaménkový průměr ≈ 0 projde zmrazenou bránou, |ρ| ne
    rnd = random.Random(4)
    p = _xs_panel(400, rnd)
    for row in p:
        sgn = 1 if row["D"].toordinal() % 2 else -1
        row["ret7d"] = sgn * row["sig"] + rnd.gauss(0, 0.1)
    monkeypatch.setattr(X.S, "segment", lambda d: "dev")
    r = X.a2(p)["controls"]["ret7d"]["dev"]
    assert abs(r["mean"]) < 0.2 and r["mean_abs"] > 0.8 and not r["pass"]


def test_final_verdict_order():
    ok, bad = {"pass": True}, {"pass": False}
    assert X.final_verdict("POWER_NO-GO", "GO_FREEZE_PROTOCOL", ok, ok) == "POWER_NO-GO"
    assert X.final_verdict("GO_FREEZE_PROTOCOL", "POWER_NO-GO", ok, ok) == "POWER_NO-GO_STRICT"
    assert X.final_verdict("GO_FREEZE_PROTOCOL", "GO_FREEZE_PROTOCOL", bad, ok) == "BLOCKER_SURVIVORSHIP_A1"
    assert X.final_verdict("GO_FREEZE_PROTOCOL", "GO_FREEZE_PROTOCOL", ok, bad) == "OVERLAP_NO-GO_A2"
    assert X.final_verdict("GO_FREEZE_PROTOCOL", "GO_FREEZE_PROTOCOL", ok, ok) == "GO_FREEZE_PROTOCOL_A"
    assert X.final_verdict("GO_FREEZE_PROTOCOL", None, ok, ok) == "PENDING_STRICT"
    assert math.isfinite(X.A2_SHARE)


def test_a1_d2_always_unverified_and_last_valid_day():
    rnd = random.Random(5)
    dead = [f"S{i:02d}" for i in range(6)]
    r = X.a1(_xs_panel(30, rnd, dead=dead), dead + ["ZZZ"])
    assert r["d2_status"] == "UNVERIFIED" and r["dead_never_valid"] == ["ZZZ"] and len(r["dead_last_valid_day"]) == 6


def test_guard_fail_closed(tmp_path):
    import gzip
    import hashlib
    import json
    import pytest
    (tmp_path / "panel.csv.gz").write_bytes(gzip.compress(b"x"))
    (tmp_path / "sources.json.gz").write_bytes(gzip.compress(b"{}"))
    sha = hashlib.sha256((tmp_path / "panel.csv.gz").read_bytes()).hexdigest()
    ok = {"gate": {"verdict": "GO_FREEZE_PROTOCOL"}, "panel_sha256": sha, "run_id": "1"}
    (tmp_path / "recount.json").write_text(json.dumps({"match": True}))
    for bad in ({**ok, "gate": {"verdict": "POWER_NO-GO"}}, {**ok, "panel_sha256": "0" * 64}, {**ok, "run_id": None}):
        (tmp_path / "step0.json").write_text(json.dumps(bad))
        with pytest.raises(SystemExit):
            X.guard(str(tmp_path))
    (tmp_path / "step0.json").write_text(json.dumps(ok))
    X.guard(str(tmp_path))
    (tmp_path / "recount.json").write_text(json.dumps({"match": False}))
    with pytest.raises(SystemExit):
        X.guard(str(tmp_path))
