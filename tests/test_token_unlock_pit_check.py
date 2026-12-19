"""Offline testy týdenní kontroly bezplatných PIT zdrojů H-B (bez sítě; jen rozhodovací pravidlo)."""
from research.token_unlock_step0 import pit_source_check as p

META = {"license": {"spdx_id": "MIT"}, "created_at": "2023-03-01T00:00:00Z", "pushed_at": "2026-12-01T00:00:00Z"}


def test_paid_s1_and_good_repo_is_candidate():
    r = p.evaluate(402, META, 300, 5)
    assert r["verdict"] == "CANDIDATE_C2" and r["c2"]["candidate"] and not r["c1_free"]


def test_s1_free_again_has_priority():
    assert p.evaluate(200, META, 300, 5)["verdict"] == "S1_FREE_AGAIN"


def test_fail_closed_on_license_size_age_and_missing():
    assert p.evaluate(402, {**META, "license": None}, 300, 5)["verdict"] == "NO_FREE_SOURCE"
    assert p.evaluate(402, META, 59, 5)["verdict"] == "NO_FREE_SOURCE"
    assert p.evaluate(402, {**META, "created_at": "2024-01-01T00:00:00Z"}, 300, 5)["verdict"] == "NO_FREE_SOURCE"


def test_reasons_listed():
    r = p.evaluate(402, {**META, "license": {"spdx_id": "GPL-3.0"}}, 10, None)
    assert len(r["c2"]["reasons"]) == 2


def test_unmeasured_c2_is_not_no_free_source():
    # 1. kontrola 2026-12-19: GitHub API 404 ⇒ C2 nezměřeno ⇒ nesmí to být NO_FREE_SOURCE
    assert p.evaluate(402, None, None, 3)["verdict"] == "C2_UNMEASURED"
    assert p.evaluate("ERR URLError", None, None, None)["verdict"] == "C2_UNMEASURED"
    assert p.evaluate(402, META, None, 5)["verdict"] == "C2_UNMEASURED"
    assert p.evaluate(200, None, None, None)["verdict"] == "S1_FREE_AGAIN"


def test_gh_retries_anonymously(monkeypatch):
    calls = []

    def fake(url, timeout=60, auth=True):
        calls.append(auth)
        return (404, None) if auth else (200, b"{}")
    monkeypatch.setattr(p, "_get", fake)
    assert p._gh(p.C2_API) == (200, b"{}") and calls == [True, False]
