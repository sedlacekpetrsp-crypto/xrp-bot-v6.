import importlib.util, pathlib
p = pathlib.Path(__file__).resolve().parents[1] / "research/xrp_whale_385m_20261210/verify_xrpl.py"
spec = importlib.util.spec_from_file_location("v", p); v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)

def test_amounts():
    assert v.xrp_amount("385000000000000") == 385_000_000.0
    assert v.xrp_amount({"currency": "USD"}) is None

def test_iso():
    assert v.iso(0) == "2000-01-01T00:00:00Z"

def test_summarize_tx_v2():
    res = {"hash": "H", "validated": True, "ledger_index": 5, "close_time_iso": "2026-12-10T14:12:00Z",
           "tx_json": {"TransactionType": "Payment", "Account": "rA", "Destination": "rB", "DeliverMax": "1000000", "Fee": "12"},
           "meta": {"TransactionResult": "tesSUCCESS", "delivered_amount": "385000000000000"}}
    s = v.summarize_tx(res)
    assert s["delivered_xrp"] == 385e6 and s["account"] == "rA" and s["destination"] == "rB" and s["result"] == "tesSUCCESS"

def test_summarize_account_domain():
    s = v.summarize_account({"account_data": {"Account": "rA", "Balance": "14720000000000", "Domain": "6578616d706c652e636f6d"}})
    assert s["balance_xrp"] == 14_720_000.0 and s["domain"] == "example.com"
