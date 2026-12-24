import importlib.util, pathlib
spec = importlib.util.spec_from_file_location("s0", pathlib.Path(__file__).with_name("step0.py"))
s0 = importlib.util.module_from_spec(spec); spec.loader.exec_module(s0)

def test_regex():
    for t in ["Enable Fee Switch", "UNI buyback program", "Token BURN", "Emission cut 20%", "Reduce emissions", "Revenue sharing v2", "emissions reduction"]:
        assert s0.REGEX.search(t), t
    for t in ["Treasury grant", "Add new pool", "Emission schedule"]:
        assert not s0.REGEX.search(t), t

def test_majority():
    assert s0.winner_first_majority({"type": "basic", "scores": [60, 30, 10], "scores_total": 100})
    assert not s0.winner_first_majority({"type": "basic", "scores": [50, 40, 10], "scores_total": 100})
    assert not s0.winner_first_majority({"type": "weighted", "scores": [90], "scores_total": 100})
    assert not s0.winner_first_majority({"type": "single-choice", "scores": [], "scores_total": 0})

def test_symbol():
    assert s0.symbol_of({"strategies": [{"params": {"symbol": " uni "}}, {"params": {"symbol": "UNI"}}]}) == "UNI"
    assert s0.symbol_of({"strategies": [{"params": {"symbol": "UNI"}}, {"params": {"symbol": "veUNI"}}]}) is None
    assert s0.symbol_of({"strategies": [{"params": {"symbol": "USDC"}}]}) is None
    assert s0.symbol_of({"strategies": [{"params": {}}]}) is None

def test_dedup_and_verdict():
    d = 86400
    ev = [{"id": "a", "symbol": "X", "end": 0}, {"id": "b", "symbol": "X", "end": 6 * d}, {"id": "c", "symbol": "X", "end": 7 * d}, {"id": "d", "symbol": "Y", "end": d}]
    assert [e["id"] for e in s0.dedup(ev)] == ["a", "d", "c"]
    assert s0.verdict(300, 75, 0.95) == "GO_FREEZE_PROTOCOL"
    assert s0.verdict(299, 75, 1.0) == "POWER_NO-GO"
    assert s0.verdict(500, 100, 0.9) == "DATA_NO-GO"

def test_fetch_details_split(monkeypatch):
    monkeypatch.setattr(s0.time, "sleep", lambda *_: None)
    def fake(q, v, tries=6):
        if len(v["ids"]) > 4 or "bad" in v["ids"]:
            raise RuntimeError("500")
        return {"proposals": [{"id": i} for i in v["ids"]]}
    monkeypatch.setattr(s0, "gql", fake)
    ids = [f"p{i}" for i in range(10)] + ["bad"]
    out, failed = s0.fetch_details(ids, batch=25)
    assert sorted(x["id"] for x in out) == sorted(ids[:-1]) and failed == ["bad"]
