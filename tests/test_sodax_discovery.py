import importlib.util
from pathlib import Path

_P = Path(__file__).resolve().parents[1] / "research/sodax_discovery_20261208/fetch_discovery.py"
_spec = importlib.util.spec_from_file_location("fetch_discovery", _P)
fd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fd)


def test_targets_only_public_sodax_get():
    assert all(u.startswith("https://api.sodax.com/") for _, u in fd.TARGETS)
    assert len(fd.TARGETS) == 4


def test_summarize_openapi():
    doc = {"openapi": "3.0.0", "paths": {"/a": {"get": {}, "parameters": []}},
           "components": {"schemas": {"S": {"properties": {"x": {}, "a": {}}}}}}
    s = fd.summarize_openapi(doc)
    assert s["valid_openapi"] and s["paths"] == {"/a": ["get"]} and s["schema_props"] == {"S": ["a", "x"]}
    assert fd.summarize_openapi({"x": 1}) == {"valid_openapi": False}


def test_summarize_items():
    s = fd.summarize_items({"items": [{"amt": "1", "n": 2, "src": {"chain": "x"}}], "hasMore": True})
    assert s["n_items"] == 1 and s["first_item_types"] == {"amt": "string", "n": "number", "src": "object"}
    assert s["first_item_nested_keys"] == {"src": ["chain"]}
    assert fd.summarize_items([])["n_items"] == 0


def test_classify():
    ok = {"status": 200, "json_valid": True}
    bad = {"status": 404, "json_valid": True}
    assert fd.classify({"be_openapi": ok, "volume_page1": ok}) == "OK"
    assert fd.classify({"be_openapi": bad, "volume_page1": ok}) == "PARTIAL"
    assert fd.classify({"be_openapi": bad, "volume_page1": {"status": None}}) == "FAILED"


def test_main_offline(tmp_path, monkeypatch):
    monkeypatch.setattr(fd, "fetch", lambda url: (200, "application/json", b'{"items": [], "hasMore": false}', ""))
    fd.main(str(tmp_path))
    import json
    meta = json.loads((tmp_path / "meta.json").read_text())
    assert set(meta["targets"]) == {n for n, _ in fd.TARGETS}
    assert meta["verdict"] == "OK"  # dle PROTOKOL §4: jen HTTP 200 + validní JSON u (1) a (3)
    summ = json.loads((tmp_path / "summary.json").read_text())
    assert summ["be_openapi"] == {"valid_openapi": False}
