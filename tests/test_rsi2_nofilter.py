"""Mechanika testu RSI(2) bez filtru SMA200 (syntetika, není důkaz ziskovosti)."""
import math
import random
from datetime import date, datetime, timedelta, timezone

import pytest

from research.rsi2_nofilter import run as nf
from research.rsi2_pullback import run as base

D0 = datetime(2020, 1, 1, tzinfo=timezone.utc)


def series(seed, n=2500, drift=0.0005):
    rnd, p, out = random.Random(seed), 100.0, []
    for i in range(n):
        o = p
        p *= math.exp(rnd.gauss(drift, 0.035))
        out.append({"ts": int((D0 + timedelta(days=i)).timestamp() * 1000), "open": o,
                    "high": max(o, p) * 1.01, "low": min(o, p) * 0.99, "close": p})
    return out


@pytest.fixture(scope="module")
def evaluated():
    market = {"BTCUSDT": series(1), "ETHUSDT": series(2)}
    return market, nf.evaluate(market)


def test_no_filter_trades_superset_of_signals(evaluated):
    _, (res, ledger) = evaluated
    for k in res["strategy"]:
        assert res["strategy"][k]["trades"] >= res["with_filter"][k]["trades"]


def test_with_filter_equals_pr13_code(evaluated):
    market, (res, _) = evaluated
    b, _, _ = base.run_variant(market, "validation", 2)
    assert res["with_filter"]["validation/x2"] == b


def test_no_filter_ignores_sma200(evaluated):
    market, (res, ledger) = evaluated
    rows = [r for r in ledger if r["variant"] == "RSI2_NO_SMA200" and r["period"] == "final_test" and r["cost_multiplier"] == 1]
    closes = [b["close"] for b in market["BTCUSDT"]]
    s200 = base.sma(closes, 200)
    idx = {base.day(b["ts"]).isoformat(): i for i, b in enumerate(market["BTCUSDT"])}
    below = [r for r in rows if r["symbol"] == "BTCUSDT" and closes[idx[r["entry_day"]] - 1] < s200[idx[r["entry_day"]] - 1]]
    assert below, "synthetic data should produce entries below SMA200"


def test_recount_detects_tampering(evaluated):
    _, (res, ledger) = evaluated
    assert res["recount"]["status"] == "MATCH"
    bad = [dict(r) for r in ledger]
    bad[0]["net_pnl"] += 1.0
    with pytest.raises(RuntimeError):
        nf.recount(res, bad)


def test_criterion6_requires_beating_filter(evaluated):
    _, (res, _) = evaluated
    r = {k: (dict(v) if isinstance(v, dict) else v) for k, v in res.items()}
    r["strategy"] = dict(res["strategy"]); r["with_filter"] = dict(res["with_filter"])
    r["with_filter"]["final_test/x2"] = dict(res["strategy"]["final_test/x2"])
    assert nf.verdict(r)["checks"]["6_final_x2_net_and_sharpe_beat_with_filter"] is False
    assert nf.verdict(r)["status"] == "ZAMÍTNUTO"


def test_forward_block_descriptive():
    m = {s: series(i + 10, n=700) for i, s in enumerate(nf.FORWARD_SYMBOLS)}
    # shift so the series covers the forward start
    shift = int((datetime(2025, 3, 1, tzinfo=timezone.utc) - D0).total_seconds() * 1000)
    for s in m:
        for b in m[s]:
            b["ts"] += shift
    fwd = nf.forward_block(m)
    assert fwd["start"] == "2026-11-07" and set(fwd["variants"]) == {"no_sma200/x1", "no_sma200/x2", "with_sma200/x1", "with_sma200/x2"}
    assert fwd["variants"]["no_sma200/x1"]["trades"] >= fwd["variants"]["with_sma200/x1"]["trades"]
