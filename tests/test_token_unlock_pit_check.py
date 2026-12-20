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


def test_license_text_detection_fail_closed():
    mit = "MIT License\n\nCopyright (c) 2023 X\n\nPermission is hereby granted, free of charge, to any person"
    assert p.license_spdx_from_text(mit) == "MIT"
    assert p.license_spdx_from_text("Apache License\n Version 2.0, January 2004") == "Apache-2.0"
    assert p.license_spdx_from_text("GNU GENERAL PUBLIC LICENSE Version 3") == "NOASSERTION"
    assert p.license_spdx_from_text("") is None


def test_git_fallback_on_local_repo(tmp_path):
    import subprocess
    src = tmp_path / "src"
    (src / "protocols" / "sub").mkdir(parents=True)
    for i in range(3):
        (src / "protocols" / f"a{i}.ts").write_text("x")
    (src / "protocols" / "sub" / "b.ts").write_text("y")
    (src / "LICENSE").write_text("MIT License\n\nPermission is hereby granted, free of charge, to any person")
    env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
           "GIT_AUTHOR_DATE": "2023-02-01T00:00:00Z", "GIT_COMMITTER_DATE": "2023-02-01T00:00:00Z", "PATH": "/usr/bin:/bin"}
    for c in (["git", "init", "-q"], ["git", "add", "-A"], ["git", "commit", "-q", "-m", "i"]):
        subprocess.run(c, cwd=src, check=True, env=env)
    meta, files, dirs, err = p.c2_via_git("file://" + str(src))
    assert err is None and files == 3 and dirs == 1
    assert meta["license"]["spdx_id"] == "MIT" and meta["created_at"].startswith("2023-02-01")
    r = p.evaluate(402, meta, files, 1)
    assert r["verdict"] == "NO_FREE_SOURCE" and r["c2"]["created"] == "2023-02-01"


def test_not_public_repo_is_measured_no_source():
    base = p.evaluate(402, None, None, 3)
    err = "RuntimeError: rc=128: fatal: could not read Username for 'https://github.com': No such device"
    assert p.classify_not_public(dict(base), 404, err)["verdict"] == "NO_FREE_SOURCE"
    assert p.classify_not_public(dict(base), 403, err)["verdict"] == "C2_UNMEASURED"      # limit API ≠ neexistence
    assert p.classify_not_public(dict(base), 404, "TimeoutExpired")["verdict"] == "C2_UNMEASURED"
    assert p.classify_not_public(p.evaluate(200, None, None, 3), 404, err)["verdict"] == "S1_FREE_AGAIN"


# --- C2b (předregistrace běh #261, 2026-12-19; DODATEK C2b-1 běh #264, 2026-12-20 dle GPT-Q129-FIX-20261220-01) ---
import json as _j

import pytest


def _it(n, pushed, private=False, fork=True):
    return {"name": n.split("/")[1], "full_name": n, "pushed_at": pushed, "private": private, "fork": fork}


def _sr(items, total=None, incomplete=False):
    return {"total_count": len(items) if total is None else total, "incomplete_results": incomplete, "items": items}


T1, T2, T3 = "2025-01-01T00:00:00Z", "2026-01-01T00:00:00Z", "2026-06-01T00:00:00Z"


def _gh_ok(monkeypatch, obj):
    monkeypatch.setattr(p, "_gh", lambda url: (200, (obj if isinstance(obj, bytes) else _j.dumps(obj).encode())))


def test_c2b_pick_filters_name_private_and_sorts():
    js = _sr([_it("a/emissions-adapters", T1), _it("b/Emissions-Adapters", T2),
              _it("c/emissions-adapters-x", T3), _it("d/emissions-adapters", T3, private=True)])
    assert p.c2b_pick_forks(js) == ["b/Emissions-Adapters", "a/emissions-adapters"]
    many = _sr([_it(f"u{i}/emissions-adapters", f"2026-01-{i+1:02d}T00:00:00Z") for i in range(9)])
    assert p.c2b_pick_forks(many, max_n=5)[0] == "u8/emissions-adapters" and len(p.c2b_pick_forks(many)) == 5
    with pytest.raises(ValueError):
        p.c2b_pick_forks(None)


def test_c2b_select_deterministic_and_fail_closed():
    good = lambda f, c: {"candidate": True, "protocol_files": f, "created": c}
    best, summ = p.c2b_select([("z/e", good(100, "2022-01-01")), ("a/e", good(100, "2022-01-01")),
                                ("m/e", good(90, "2021-01-01")), ("x/e", None),
                                ("y/e", {"candidate": False, "protocol_files": 500, "created": "2021-01-01"})])
    assert best == "a/e" and len(summ) == 5 and summ[3]["reasons"] == ["nezměřeno"]
    assert p.c2b_select([("x/e", None)])[0] is None


# R1 shodný pushed_at v obou pořadích API ⇒ stejný výběr (tie-break full_name)
def test_r1_tie_independent_of_api_order():
    a, b = _it("b/emissions-adapters", T2), _it("A/emissions-adapters", T2)
    assert p.c2b_pick_forks(_sr([a, b]), max_n=1) == p.c2b_pick_forks(_sr([b, a]), max_n=1) == ["A/emissions-adapters"]


# R2 nefork (fork=False) se nevybere
def test_r2_nonfork_rejected():
    assert p.c2b_pick_forks(_sr([_it("u/emissions-adapters", T2, fork=False)])) == []


@pytest.mark.parametrize("obj", [
    _sr([_it("a/emissions-adapters", T2)], incomplete=True),                        # R3 incomplete_results=true
    _sr([], total=10, incomplete=True),                                             # R3b incomplete + prázdné items
    _sr([_it("a/emissions-adapters", T2)], total=150),                              # R4 total_count > items (stránka)
    b"{not json",                                                                   # R5 nevalidní JSON
    _sr([{**_it("a/emissions-adapters", T2), "pushed_at": None}]),                  # R7 chybějící pushed_at
    _sr([_it("a/emissions-adapters", T2), _it("A/Emissions-Adapters", T1)]),        # R8 duplicitní repo
    {"items": [_it("a/emissions-adapters", T2)], "total_count": 1},                 # chybí značka úplnosti
    _sr([{k: v for k, v in _it("a/emissions-adapters", T2).items() if k != "fork"}]),  # chybí fork
])
def test_r3_to_r8_incomplete_or_invalid_is_unmeasured(monkeypatch, obj):
    _gh_ok(monkeypatch, obj)
    monkeypatch.setattr(p, "c2_via_git", lambda url: (META, 300, 10, None))
    r = p.run_c2b(402, 3)
    assert r["c2b_verdict"] == "C2B_UNMEASURED" and r["c2b_selected"] is None and r["c2b_forks"] == []


# R6 úplné prázdné hledání = změřeno, žádný fork ⇒ NO_FREE_SOURCE
def test_r6_complete_empty_is_no_free_source(monkeypatch):
    _gh_ok(monkeypatch, _sr([]))
    assert p.run_c2b(402, 3)["c2b_verdict"] == "NO_FREE_SOURCE"


# R9 validní kandidát
def test_r9_valid_candidate(monkeypatch):
    _gh_ok(monkeypatch, _sr([_it("a/emissions-adapters", T2)]))
    monkeypatch.setattr(p, "c2_via_git", lambda url: (META, 300, 10, None))
    r = p.run_c2b(402, 3)
    assert r["c2b_verdict"] == "CANDIDATE_C2B" and r["c2b_selected"] == "a/emissions-adapters"
    monkeypatch.setattr(p, "c2_via_git", lambda url: (META, 10, 1, None))
    assert p.run_c2b(402, 3)["c2b_verdict"] == "NO_FREE_SOURCE"


# R10 jeden klon nezměřen ⇒ C2B_UNMEASURED i když jiný fork projde (nezměřený mohl vyhrát)
def test_r10_one_clone_unmeasured_blocks_candidate(monkeypatch):
    _gh_ok(monkeypatch, _sr([_it("a/emissions-adapters", T3), _it("b/emissions-adapters", T2)]))
    monkeypatch.setattr(p, "c2_via_git", lambda url: (META, 300, 10, None) if "/a/" in url
                        else (None, None, None, "RuntimeError: x"))
    r = p.run_c2b(402, 3)
    assert r["c2b_verdict"] == "C2B_UNMEASURED" and r["c2b_selected"] is None
    monkeypatch.setattr(p, "c2_via_git", lambda url: (META, 300, 10, "partial"))   # meta s chybou = nezměřeno
    assert p.run_c2b(402, 3)["c2b_verdict"] == "C2B_UNMEASURED"


# Kapacitní limit: > C2B_MAX způsobilých a žádný z top 5 neprojde ⇒ ne globální NO_FREE_SOURCE
def test_top5_limit_is_not_global_no_source(monkeypatch):
    _gh_ok(monkeypatch, _sr([_it(f"u{i}/emissions-adapters", f"2026-01-{i+1:02d}T00:00:00Z") for i in range(7)]))
    monkeypatch.setattr(p, "c2_via_git", lambda url: (META, 10, 1, None))
    r = p.run_c2b(402, 3)
    assert r["c2b_verdict"] == "C2B_TOP5_NO_CANDIDATE" and r["c2b_eligible_n"] == 7 and len(r["c2b_forks"]) == 5


def test_c2b_search_http_failure_unmeasured(monkeypatch):
    monkeypatch.setattr(p, "_gh", lambda url: (403, None))
    assert p.run_c2b(402, 3)["c2b_verdict"] == "C2B_UNMEASURED"
