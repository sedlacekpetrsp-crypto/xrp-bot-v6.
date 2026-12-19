import base64
import importlib.util
import struct
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "research/meme_hunter_step0b/step0b.py"
_spec = importlib.util.spec_from_file_location("step0b", _p)
s = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s)

MINT_B = bytes(range(1, 33))
MINT = s.b58encode(MINT_B)


def _event(mint_b=MINT_B, vsol=40_000_000_000, vtok=800_000_000_000_000):
    return (s.TRADE_DISC + mint_b + struct.pack("<QQ", 1, 2) + b"\x01" + bytes(32)
            + struct.pack("<qQQ", 1_700_000_000, vsol, vtok) + bytes(16))


def test_b58_roundtrip():
    for b in (MINT_B, b"\x00\x00abc", bytes(32)):
        assert s.b58decode(s.b58encode(b)) == b


def test_event_from_program_data_log():
    tx = {"meta": {"logMessages": ["Program data: " + base64.b64encode(_event()).decode()]}}
    p, vsol, vtok = s.event_price(tx, MINT)
    assert vsol == 40_000_000_000 and vtok == 800_000_000_000_000
    assert abs(p - 40 / 800_000_000) < 1e-15


def test_event_from_emit_cpi_inner_ix():
    data = s.b58encode(s.EMIT_CPI + _event())
    tx = {"meta": {"logMessages": [], "innerInstructions": [{"instructions": [{"data": data}]}]}}
    assert s.event_price(tx, MINT) is not None


def test_event_wrong_mint_ignored():
    other = bytes(range(2, 34))
    tx = {"meta": {"logMessages": ["Program data: " + base64.b64encode(_event(mint_b=other)).decode()]}}
    assert s.event_price(tx, MINT) is None


def test_fallback_price_buy():
    payer = "Payer1111"
    tx = {"transaction": {"message": {"accountKeys": [payer]}},
          "meta": {"fee": 5000, "preBalances": [2_000_000_000], "postBalances": [1_000_000_000 - 5000 + 5000 - 5000],
                   "preTokenBalances": [], "postTokenBalances": [
                       {"owner": payer, "mint": MINT, "uiTokenAmount": {"uiAmount": 1000.0}}]}}
    p = s.fallback_price(tx, MINT)
    assert p is not None and abs(p - 1.0 / 1000) < 1e-6


def test_fallback_same_sign_rejected():
    payer = "P"
    tx = {"transaction": {"message": {"accountKeys": [payer]}},
          "meta": {"fee": 0, "preBalances": [1], "postBalances": [2], "preTokenBalances": [],
                   "postTokenBalances": [{"owner": payer, "mint": MINT, "uiTokenAmount": {"uiAmount": 5.0}}]}}
    assert s.fallback_price(tx, MINT) is None


def test_select_sigs_last_per_bucket_and_oldest():
    t = 1000
    sigs = [  # nejnovější první
        {"signature": "out", "blockTime": t + s.WIN},
        {"signature": "b1_late", "blockTime": t + 1000},
        {"signature": "b1_early", "blockTime": t + 950},
        {"signature": "b0_late", "blockTime": t + 100},
        {"signature": "create", "blockTime": t},
    ]
    sel = s.select_sigs(sigs, t)
    assert sel == ["create", "b0_late", "b1_late"]
    assert s.n_buckets(sigs, t) == 2


def test_complete_and_verdict():
    assert s.is_complete(True, 0, 0)
    assert not s.is_complete(False, 0, 0)
    assert s.is_complete(True, 20, 19)
    assert not s.is_complete(True, 20, 18)
    assert s.verdict(True, 0.8, 0.8, 300) == "PASS_0B"
    assert s.verdict(True, 0.79, 0.9, 900) == "BLOCKER_HISTORY_0B"
    assert s.verdict(True, 0.9, 0.5, 900) == "BLOCKER_HISTORY_0B"
    assert s.verdict(True, 0.9, 0.9, 299) == "BLOCKER_HISTORY_0B"
    assert s.verdict(False, 1, 1, 1000) == "BLOCKER_ACCESS"


def test_classify_bucket_dodatek1():
    ev_tx = {"meta": {"logMessages": ["Program data: " + base64.b64encode(_event()).decode()]}}
    nontrade = {"meta": {"logMessages": []}}
    txs = {"t_new": nontrade, "t_old": ev_tx}
    lst = [{"signature": "t_new"}, {"signature": "t_old"}]
    assert s.classify_bucket(lst, MINT, fetch=txs.get) == "PRICED_EVENT"
    assert s.classify_bucket([{"signature": "t_new"}], MINT, fetch=txs.get) == "NO_TRADE"
    assert s.classify_bucket([{"signature": "missing"}], MINT, fetch=txs.get) == "UNRESOLVED"
    many = [{"signature": "t_new"}] * (s.MAX_TX_PER_BUCKET + 1)
    assert s.classify_bucket(many, MINT, fetch=txs.get) == "UNRESOLVED"
