"""Offline tests for H-AUCTION-01 step 0 parsing/gate (synthetic metadata, no network)."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "fs", Path(__file__).resolve().parents[1] / "research/h_auction_step0_20261209/fetch_step0.py")
fs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fs)

AMM, ISS, CUR = "rAMM", "rISS", "USD"
S = fs.WIN_START


def line(fin, prev=None):
    n = {"LedgerEntryType": "RippleState", "FinalFields": {
        "Balance": {"currency": CUR, "issuer": "rrrrrrrrrrrrrrrrrrrrBZbvji", "value": str(fin)},
        "HighLimit": {"issuer": AMM}, "LowLimit": {"issuer": ISS}}}
    if prev is not None:
        n["PreviousFields"] = {"Balance": {"currency": CUR, "value": str(prev)}}
    return {"ModifiedNode": n}


def root(fin, prev):
    return {"ModifiedNode": {"LedgerEntryType": "AccountRoot", "FinalFields": {"Account": AMM, "Balance": str(fin)},
                             "PreviousFields": {"Balance": str(prev)}}}


def amm_node(slot_acct, price, exp, lp, fee=500, prev_lp=None):
    n = {"LedgerEntryType": "AMM", "FinalFields": {
        "AuctionSlot": {"Account": slot_acct, "Price": {"value": str(price)}, "Expiration": exp},
        "LPTokenBalance": {"value": str(lp)}, "TradingFee": fee}}
    if prev_lp is not None:
        n["PreviousFields"] = {"LPTokenBalance": {"value": str(prev_lp)}}
    return {"ModifiedNode": n}


def meta(*nodes, ok=True):
    return {"TransactionResult": "tesSUCCESS" if ok else "tecFAILED", "AffectedNodes": list(nodes)}


def test_swap_classified_with_negative_trustline_sign():
    r = fs.classify({"TransactionType": "Payment", "date": S + 10, "Account": "rX", "hash": "H"},
                    meta(root(1_000_000, 2_000_000), line(-1050.5, -1000.0)), AMM, CUR, ISS)
    assert r["kind"] == "swap" and abs(r["usd"] - 50.5) < 1e-9 and r["stable_final"] == 1050.5


def test_failed_and_amm_types_not_swaps():
    m = meta(root(1, 2), line(5, 4), ok=False)
    assert fs.classify({"TransactionType": "Payment"}, m, AMM, CUR, ISS)["kind"] == "fail"
    m2 = meta(root(1, 2), line(5, 4))
    assert fs.classify({"TransactionType": "AMMDeposit"}, m2, AMM, CUR, ISS)["kind"] == "AMMDeposit"
    assert fs.classify({"TransactionType": "OfferCreate"}, meta(line(5, 4)), AMM, CUR, ISS)["kind"] == "other"


def test_other_trustline_ignored():
    n = line(5, 4)
    n["ModifiedNode"]["FinalFields"]["LowLimit"]["issuer"] = "rOTHER"
    assert fs.stable_line(meta(n), AMM, CUR, ISS) == (0.0, None, None)


def test_min_slot_price():
    assert abs(fs.min_slot_price(1_000_000, 500) - 200.0) < 1e-9  # 1e6 * 0.005 / 25


def test_union_coverage():
    assert fs.union_coverage([(0, 10), (5, 20), (30, 40)], 0, 100) == 0.3
    assert fs.union_coverage([(-50, 10)], 0, 100) == 0.1
    assert fs.union_coverage([], 0, 100) == 0.0


def test_bid_stats_uses_prev_lp_and_occupancy():
    rows = [fs.classify({"TransactionType": "AMMBid", "date": S + 86400, "Account": "rB", "hash": "b1"},
                        meta(amm_node("rB", 400, S + 2 * 86400, 990_000, 500, prev_lp=1_000_000)), AMM, CUR, ISS)]
    st = fs.bid_stats(rows, None)
    assert st["n_bids"] == 1 and abs(st["bids"][0]["ratio"] - 2.0) < 1e-9
    assert abs(st["occupied_frac"] - 1 / 30) < 1e-4 and st["top_holder"] == "rB"


def test_pre_state_slot_counts_from_window_start():
    pre = {"AuctionSlot": {"Account": "rP", "Expiration": S + 43200}}
    assert abs(fs.bid_stats([], pre)["occupied_frac"] - 0.5 / 30) < 1e-4


def test_daily_median_counts_zero_days():
    rows = [{"date": S + 100, "usd": 300.0, "stable_final": 500.0}]
    out = fs.daily_ratio_median(rows, tvl_now=1000.0, start_balance=500.0)
    assert out["days_with_swaps"] == 1 and out["median_vol_tvl"] == 0.0
    assert out["daily_volume_usd"][0] == 300.0 and out["daily_tvl_usd"][0] == 1000.0


def test_daily_median_high_activity():
    rows = [{"date": S + d * 86400 + 5, "usd": 200.0, "stable_final": 500.0} for d in range(30)]
    assert abs(fs.daily_ratio_median(rows, 1000.0, 500.0)["median_vol_tvl"] - 0.2) < 1e-12


def pool(i, ratio, ver=True, comp=True, found=True):
    return {"id": i, "found": found, "issuer_verified": ver, "complete": comp, "median_vol_tvl": ratio}


def test_gate():
    assert fs.gate([pool("a", 0.2), pool("b", 0.01)], True, True)["verdict"] == "GO"
    assert fs.gate([pool("a", 0.2)], True, False)["verdict"] == "INCONCLUSIVE"
    assert fs.gate([pool("a", 0.05), pool("b", 0.0)], True, True)["verdict"] == "NO-GO"
    assert fs.gate([pool("a", 0.05), pool("b", None, comp=False)], True, True)["verdict"] == "INCONCLUSIVE"
    assert fs.gate([pool("a", 0.5, ver=False)], True, True)["verdict"] == "INCONCLUSIVE"
    assert fs.gate([pool("a", 0.0), pool("z", None, found=False, ver=False, comp=False)], True, True)["verdict"] == "NO-GO"


def test_decode_domain():
    assert fs.decode_domain("726970706C652E636F6D") == "ripple.com" and fs.decode_domain("zz") == ""
