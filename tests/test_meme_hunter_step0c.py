import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "research/meme_hunter_step0c/step0c.py"
_spec = importlib.util.spec_from_file_location("step0c", _p)
s = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s)

MINT = "TokMint1111pump"
POOL = "PoolPda111"
PAYER = "Payer111"


def _bal(idx, owner, mint, raw, dec):
    return {"accountIndex": idx, "owner": owner, "mint": mint,
            "uiTokenAmount": {"amount": str(raw), "decimals": dec, "uiAmount": raw / 10 ** dec}}


def _amm_tx(pumpswap=True, payer_sol_delta=-1_000_000_000, fee=5000):
    keys = [PAYER, "x", s.PUMPSWAP if pumpswap else "Other"]
    return {"transaction": {"message": {"accountKeys": keys}},
            "meta": {"fee": fee, "preBalances": [5_000_000_000], "postBalances": [5_000_000_000 + payer_sol_delta - fee],
                     "preTokenBalances": [_bal(1, POOL, MINT, 210_000_000_000_000, 6),
                                          _bal(2, POOL, s.WSOL, 84_000_000_000, 9)],
                     "postTokenBalances": [_bal(1, POOL, MINT, 207_500_000_000_000, 6),
                                           _bal(2, POOL, s.WSOL, 85_000_000_000, 9),
                                           _bal(3, PAYER, MINT, 2_500_000_000_000, 6)]}}


def test_amm_reserves_from_pool_vaults():
    r = s.amm_reserves(_amm_tx(), MINT)
    assert r["owner"] == POOL and r["wsol"] == 85_000_000_000 and r["tok"] == 207_500_000_000_000
    assert abs(r["price"] - 85 / 207_500_000) < 1e-15 and r["pumpswap"] is True


def test_amm_requires_change_and_both_mints():
    tx = _amm_tx()
    tx["meta"]["preTokenBalances"] = list(tx["meta"]["postTokenBalances"][:2])  # beze změny
    assert s.amm_reserves(tx, MINT) is None
    tx2 = _amm_tx()
    tx2["meta"]["postTokenBalances"] = [b for b in tx2["meta"]["postTokenBalances"] if b["mint"] != s.WSOL]
    assert s.amm_reserves(tx2, MINT) is None


def test_payer_never_pool():
    tx = _amm_tx()
    for b in tx["meta"]["postTokenBalances"] + tx["meta"]["preTokenBalances"]:
        b["owner"] = PAYER
    assert s.amm_reserves(tx, MINT) is None


def test_loaded_addresses_detect_pumpswap():
    tx = _amm_tx(pumpswap=False)
    tx["meta"]["loadedAddresses"] = {"writable": [], "readonly": [s.PUMPSWAP]}
    assert s.amm_reserves(tx, MINT)["pumpswap"] is True


def test_price_tx_order_and_sanity():
    kind, det = s.price_tx(_amm_tx(), MINT)
    assert kind == "AMM"
    # payer zaplatil 1 SOL za 2,5 M tokenů ⇒ 4e-7; pool 85/207,5M ≈ 4,096e-7 ⇒ |ln| ≈ 0,024
    assert det["sanity"] is not None and det["sanity"] < 0.05


def test_price_tx_fallback_when_no_pool():
    tx = _amm_tx()
    tx["meta"]["postTokenBalances"] = [b for b in tx["meta"]["postTokenBalances"] if b["owner"] == PAYER]
    tx["meta"]["preTokenBalances"] = []
    assert s.price_tx(tx, MINT)[0] == "FALLBACK"


def _m(**kw):
    m = {"n_launch_A": 100, "complete_frac_A": 0.95, "reserve_frac_A": 0.95, "tokens_per_6h_A": 700,
         "sanity_n": 30, "sanity_med": 0.03, "post_den": 60, "post_frac": 0.9}
    m.update(kw)
    return m


def test_verdict_rules():
    assert s.verdict(True, _m()) == "PASS_0C"
    assert s.verdict(False, _m()) == "BLOCKER_ACCESS"
    assert s.verdict(True, _m(post_den=10)) == "INCONCLUSIVE_0C"
    assert s.verdict(True, _m(post_frac=0.5)) == "BLOCKER_HISTORY_0C"
    assert s.verdict(True, _m(n_launch_A=70)) == "BLOCKER_HISTORY_0C"
    assert s.verdict(True, _m(sanity_med=0.2)) == "BLOCKER_HISTORY_0C"
    assert s.verdict(True, _m(sanity_n=5, sanity_med=0.5)) == "PASS_0C"
    assert s.verdict(True, _m(post_den=10, reserve_frac_A=0.5)) == "BLOCKER_HISTORY_0C"


def test_summarize_layers():
    a = [{"complete": True, "n_priced": 10, "n_event": 8, "n_amm": 2, "n_fallback": 0, "sec": 10.0}]
    b = [{"complete": True, "n_priced": 50, "n_event": 0, "n_amm": 48, "n_fallback": 2, "sec": 30.0}]
    m = s.summarize(a, b, 1, 1250.0, True, [0.01, 0.02])
    assert m["reserve_frac_A"] == 1.0 and m["post_den"] == 52 and abs(m["post_frac"] - 50 / 52) < 1e-4
    assert m["complete_frac_A"] == 1.0
