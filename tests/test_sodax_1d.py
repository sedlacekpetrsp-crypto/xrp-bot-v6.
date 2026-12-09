import importlib.util
import sys
from pathlib import Path

_D = Path(__file__).resolve().parents[1] / "research/sodax_discovery_20261208"
sys.path.insert(0, str(_D))
_spec = importlib.util.spec_from_file_location("fetch_1d", _D / "fetch_1d.py")
f1d = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(f1d)

DOC = {"sonic": {"0xa": {"asset": "0xA", "symbol": "S"}, "0xb": {"asset": "0xH", "symbol": "sodaXRP"}},
       "xrp": {"rX": {"asset": "0xH", "vault": "0xV", "decimal": 6, "symbol": "XRP", "name": "XRP"},
               "rU": {"asset": "0xU", "symbol": "RLUSD"}}}


def test_hub_rows_and_pick():
    rows = f1d.hub_rows(DOC)
    assert {(r["chainKey"], r["symbol"]) for r in rows} == {("sonic", "sodaXRP"), ("xrp", "XRP"), ("xrp", "RLUSD")}
    assert f1d.pick_hub(rows) == "0xh"


def test_pick_ambiguous_or_missing():
    two = {"xrp": {"a": {"asset": "0x1", "symbol": "XRP"}, "b": {"asset": "0x2", "symbol": "xrp"}}}
    assert f1d.pick_hub(f1d.hub_rows(two)) is None
    assert f1d.pick_hub(f1d.hub_rows({"sonic": {"a": {"asset": "0x1", "symbol": "XRP"}}})) is None
    assert f1d.hub_rows([1]) == []


def test_token_items_and_feed():
    n, out = f1d.token_items([{"symbol": "XRP", "address": "x", "junk": 1}, {"symbol": "USDC"}])
    assert n == 2 and out == [{"symbol": "XRP", "address": "x"}]
    s = f1d.feed_summary({"items": [{"timestamp": 5}, {"timestamp": 2}, {}, {}], "cursor": "c"})
    assert s["n"] == 4 and s["ts_min"] == 2 and s["ts_max"] == 5 and len(s["first3"]) == 3


def test_main_ambiguous_skips_feeds(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(f1d.fd, "fetch", lambda u: (calls.append(u), (200, "", b"{}", ""))[1])
    f1d.main()
    assert len(calls) == 2 and "HUB_XRP_AMBIGUOUS" in capsys.readouterr().out


def test_window_fixed():
    assert (f1d.FROM_TS, f1d.TO_TS) == (1794182400, 1796774400)
