"""Offline testy MEME_HUNTER_V1 krok 0 (bez sítě)."""
import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "research" / "meme_hunter_step0" / "step0.py"
_spec = importlib.util.spec_from_file_location("mh_step0", _p)
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
P = S.PUMP


def _tx(logs, pre=(), post=(), err=None):
    return {"meta": {"err": err, "logMessages": logs,
                     "preTokenBalances": [{"mint": m} for m in pre],
                     "postTokenBalances": [{"mint": m} for m in post]}}


CREATE = [f"Program {P} invoke [1]", "Program log: Instruction: Create", f"Program {P} success"]


def test_create_detected_and_mint():
    tx = _tx(CREATE, pre=["So11111111111111111111111111111111111111112"],
             post=["So11111111111111111111111111111111111111112", "AbcXYZpump"])
    assert S.is_create_tx(tx)
    assert S.new_mint(tx) == "AbcXYZpump"


def test_failed_tx_and_buy_not_launch():
    assert not S.is_create_tx(_tx(CREATE, err={"InstructionError": [0, "x"]}))
    buy = [f"Program {P} invoke [1]", "Program log: Instruction: Buy", f"Program {P} success"]
    assert not S.is_create_tx(_tx(buy, post=["Qpump"]))


def test_create_log_from_other_program_ignored():
    logs = ["Program Other111 invoke [1]", "Program log: Instruction: Create", "Program Other111 success"]
    assert not S.is_create_tx(_tx(logs, post=["Qpump"]))


def test_launches_in_block_dedup():
    tx = _tx(CREATE, post=["Mpump"])
    assert S.launches_in_block({"transactions": [tx, tx, _tx(["x"])]}) == ["Mpump"]


def test_secant_and_cover():
    assert S.secant_slot(150, 0, 0, 100, 100) == 150
    assert S.covers_24h([[1000, 1, 1, 1, 1, 1]], 900)
    assert not S.covers_24h([[1000 + 90000, 1, 1, 1, 1, 1]], 900)


def test_verdict_rules():
    assert S.verdict(False, 50, 1.0, 1000) == "BLOCKER_ACCESS"
    assert S.verdict(True, 50, 0.9, 400) == "PASS"
    assert S.verdict(True, 39, 0.9, 400) == "BLOCKER_HISTORY"
    assert S.verdict(True, 50, 0.79, 400) == "BLOCKER_HISTORY"
    assert S.verdict(True, 50, 0.9, 299) == "BLOCKER_HISTORY"
