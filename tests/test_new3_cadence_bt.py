"""Offline testy NEW3 A CADENCE_5M_1D backtestu (research/new3_cadence_bt/bt.py). Syntetická data, bez sítě, bez výnosů z trhu."""
import math
from datetime import date, timedelta

import pytest

from research.new3_cadence_bt import bt


def mins_from_x(xs, q=100.0):
    """60 hodnot x → minuty okna (offset 4..63 = 23:00–23:59)."""
    return {4 + i: (q, (x + 1) * q / 2) for i, x in enumerate(xs)}


def row(sym, cad, s5=None, valid=True, entry=1.0, ret=0.0, fund=0.0, nf=0.0):
    s5 = (cad if s5 is None else s5)
    return {"sym": sym, "valid": valid, "cad": cad if valid else None, "s4": 0.0, "s5": s5 if valid else None, "s6": 0.0,
            "nf": nf, "entry": entry, "ret": ret if entry is not None else None, "fund": fund, "perp": sym, "exit_flag": "ok"}


def day20(cads, **kw):
    return [row(f"S{i:02d}", c, **kw) for i, c in enumerate(cads)]


CADS = [0.10 - 0.01 * i for i in range(20)]      # 0,10 … −0,09 bez remíz


# ---------------------------------------------------------------- příznaky
def test_member_scores_5m_buyer_and_invalid():
    f = bt.member_scores(mins_from_x([1, 0, 0, 0, 0] * 12))
    assert f["cad"] > 0 and f["s5"] > 0 and f["s4"] == 0 and f["s6"] == 0
    m = mins_from_x([1, 0, 0, 0, 0] * 12)
    del m[30]
    assert bt.member_scores(m) is None
    assert bt.member_scores(None) is None


def test_four_minute_seller_is_neutral_by_s5_filter():
    """Dot (i): 4min prodejce má cad > 0, ale S5 = 0 ⇒ není long-kandidát."""
    f = bt.member_scores(mins_from_x([-1, 0, 0, 0] * 15))
    assert f["cad"] > 0 and f["s5"] == 0
    rows = day20(CADS)
    rows[0].update(cad=0.5, s5=f["s5"])
    lo, sh, why = bt.select(rows)
    assert why is None and "S00" not in {r["sym"] for r in lo}


# ---------------------------------------------------------------- výběr noh
def test_select_strict_basic():
    lo, sh, why = bt.select(day20(CADS))
    assert why is None
    assert [r["sym"] for r in lo] == ["S00", "S01", "S02", "S03", "S04"]
    assert [r["sym"] for r in sh] == ["S19", "S18", "S17", "S16", "S15"]


def test_select_strict_vs_relaxed_invalid_member():
    rows = day20(CADS)
    rows[7] = row("S07", 0, valid=False)
    assert bt.select(rows, "strict")[2] == "incomplete"
    lo, sh, why = bt.select(rows, "relaxed")
    assert why is None and len(lo) == 5 and len(sh) == 5
    for i in (8, 9, 10, 11, 12):
        rows[i] = row(f"S{i:02d}", 0, valid=False)
    assert bt.select(rows, "relaxed")[2] == "incomplete"      # 14 platných < 15


def test_select_universe_lt20_few_tie_noquote():
    assert bt.select(day20(CADS)[:19])[2] == "univ_lt20"
    rows = day20([0.1] * 3 + [-0.1 - 0.01 * i for i in range(17)])
    assert bt.select(rows)[2] == "few"                          # jen 3 long-kandidáti
    rows = day20(CADS)
    rows[5].update(cad=rows[4]["cad"], s5=rows[4]["cad"])
    assert bt.select(rows)[2] == "tie"
    rows = day20(CADS)
    rows[0].update(entry=None, ret=None)                        # bez kotace v 00:05 ⇒ evidováno, nevstupuje
    lo, _, why = bt.select(rows)
    assert why is None and "S00" not in {r["sym"] for r in lo} and "S05" in {r["sym"] for r in lo}


def test_select_no_overlap_unfiltered_needs_10():
    rows = day20(CADS)
    for r in rows[:11]:
        r.update(entry=None, ret=None)
    assert bt.select(rows, "strict", "cad", sign_filter=False)[2] == "few"


# ---------------------------------------------------------------- PnL
def test_day_pnl_costs_and_funding():
    lo = [row(f"L{i}", 1, ret=0.02, fund=0.0003) for i in range(5)]
    sh = [row(f"S{i}", -1, ret=-0.01, fund=0.0003) for i in range(5)]
    p = bt.day_pnl(lo, sh)
    assert p["gross"] == pytest.approx(0.5 * 0.02 + 0.5 * 0.01)
    assert p["fund"] == pytest.approx(-0.5 * 0.0003 + 0.5 * 0.0003)
    assert p["net1"] == pytest.approx(p["gross"] - 0.0023)
    assert p["net3"] == pytest.approx(p["gross"] - 3 * 0.0023)
    sh[0]["fund"] = None                                         # fallback = náklad i pro short
    p2 = bt.day_pnl(lo, sh)
    assert p2["fund"] == pytest.approx(p["fund"] - 0.1 * 0.0003 - 0.1 * 0.0003)


def test_recount_matches_day_pnl():
    lo = [row(f"L{i}", 1, ret=0.01 * i, fund=0.0001 * i) for i in range(5)]
    sh = [row(f"S{i}", -1, ret=-0.003 * i, fund=None if i == 2 else 0.0002) for i in range(5)]
    p = bt.day_pnl(lo, sh)
    tr = [{"rule": "strict", "D": "2021-01-01", "side": s, "ret": repr(r["ret"]), "fund": "" if r["fund"] is None else repr(r["fund"])}
          for s, leg in (("L", lo), ("S", sh)) for r in leg]
    rc = bt.recount_daily(tr)[("strict", "2021-01-01")]
    assert rc["net2"] == pytest.approx(p["net2"], abs=1e-12) and rc["gross"] == pytest.approx(p["gross"], abs=1e-12)


# ---------------------------------------------------------------- ceny a funding
def _ms(d, h, m):
    return (d - date(1970, 1, 1)).days * 86_400_000 + (h * 60 + m) * 60_000


def _csv(bars, us=False):
    out = ["open_time,open,high,low,close,volume"]
    for t, o, c in bars:
        out.append(f"{t * 1000 if us else t},{o},{o},{c},{c},1")
    return "\n".join(out)


def test_parse_5m_entry_exit_resolution():
    d = date(2024, 3, 1)
    px = bt.parse_5m(_csv([(_ms(d, 0, 0), 9, 9.5), (_ms(d, 0, 5), 10, 10.5), (_ms(d, 23, 55), 11, 12)], us=True))
    assert px[d]["x"] == 10 and px[d]["lc"] == (_ms(d, 23, 55) % 86_400_000, 12)
    d2 = d + timedelta(days=1)
    px.update(bt.parse_5m(_csv([(_ms(d2, 0, 15), 13, 13)])))
    assert bt.resolve_exit(px, d2) == (13, "forced")            # výpadek 00:05 ⇒ první dosažitelná kotace
    assert bt.resolve_exit(px, d) == (10, "ok")
    d9 = d + timedelta(days=5)
    assert bt.resolve_exit(px, d9) == (13, "unresolved")       # nic dál ⇒ jen ocenění posledním close


def test_entry_requires_exact_0005_open():
    d = date(2024, 3, 1)
    px = bt.parse_5m(_csv([(_ms(d, 0, 10), 10, 10)]))
    assert px[d]["x"] is None                                   # kotace v 00:05 chybí ⇒ nezpůsobilý


def test_funding_window_and_missing_month():
    d = date(2024, 3, 31)
    t_in = _ms(d, 0, 5)
    ev = bt.parse_funding("calc_time,funding_interval_hours,last_funding_rate\n"
                          f"{_ms(d, 0, 0)},8,0.5\n{_ms(d, 8, 0)},8,0.001\n{_ms(d, 16, 0)},8,0.002\n"
                          f"{_ms(d + timedelta(days=1), 0, 0)},8,0.003\n{_ms(d + timedelta(days=1), 8, 0)},8,0.9")
    assert bt.funding_sum(ev, {"2024-03", "2024-04"}, t_in, t_in + 86_400_000) == pytest.approx(0.006)
    assert bt.funding_sum(ev, {"2024-03"}, t_in, t_in + 86_400_000) is None


# ---------------------------------------------------------------- brány a simulace
def _univ(days, ret_long, ret_short):
    out = {}
    for i in range(days):
        d = date(2020, 1, 1) + timedelta(days=i)
        rows = day20(CADS)
        for j, r in enumerate(rows):
            r["ret"] = ret_long(i) if j < 10 else ret_short(i)
            r["fund"] = 0.0001
        out[d] = rows
    return out


def test_g0_fail_keeps_validation_closed():
    u = _univ(2400, lambda i: 0.001 * ((-1) ** i), lambda i: 0.0)
    daily, trades, bench, reasons, descr = bt.simulate(u, ("lad",))
    assert all(bt.seg_of(date.fromisoformat(t["D"])) == "lad" for t in trades)
    res = bt.evaluate(daily, bench, {"x": True})
    assert res["opened"] == ["lad"] and res["verdict"] == "NO-GO" and not res["gates"]["G0"]["pass"]


def test_strong_synthetic_edge_passes_g0_and_power_gates():
    u = _univ(2525, lambda i: 0.02 + 0.002 * math.sin(i), lambda i: -0.02 + 0.002 * math.cos(i))
    daily, trades, bench, reasons, descr = bt.simulate(u)
    res = bt.evaluate(daily, bench, {"x": True})
    assert res["gates"]["G0"]["pass"] and res["gates"]["G1"]["pass"] and res["gates"]["G2"]["pass"]
    assert res["opened"] == ["lad", "val", "hold"]
    assert descr["s5_zero"] == 0 and descr["unfiltered_legs"] > 0


def test_dsr_and_nw_sane():
    assert bt.dsr([0.0] * 10) == 0.0
    assert bt.newey_west_t([0.01] * 10) == 0.0
    assert bt.profit_factor([1, -0.5]) == 2
    assert bt.max_dd([0.1, -0.5, 0.2]) == pytest.approx(0.5)
    assert bt.N_TRIALS == 482
