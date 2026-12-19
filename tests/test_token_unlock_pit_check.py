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


# --- C2b (předregistrace běh #261, 2026-12-19) ---
def _it(n, pushed, private=False):
    return {"name": n.split("/")[1], "full_name": n, "pushed_at": pushed, "private": private}


def test_c2b_pick_filters_name_private_and_sorts():
    js = {"items": [_it("a/emissions-adapters", "2025-01-01"), _it("b/Emissions-Adapters", "2026-01-01"),
                    _it("c/emissions-adapters-x", "2026-06-01"), _it("d/emissions-adapters", "2026-07-01", True)]}
    assert p.c2b_pick_forks(js) == ["b/Emissions-Adapters", "a/emissions-adapters"]
    assert p.c2b_pick_forks({"items": [_it(f"u{i}/emissions-adapters", f"2026-01-{i+1:02d}") for i in range(9)]},
                            max_n=5)[0] == "u8/emissions-adapters"
    assert p.c2b_pick_forks(None) == []


def test_c2b_select_deterministic_and_fail_closed():
    good = lambda f, c: {"candidate": True, "protocol_files": f, "created": c}
    best, summ = p.c2b_select([("z/e", good(100, "2022-01-01")), ("a/e", good(100, "2022-01-01")),
                                ("m/e", good(90, "2021-01-01")), ("x/e", None),
                                ("y/e", {"candidate": False, "protocol_files": 500, "created": "2021-01-01"})])
    assert best == "a/e" and len(summ) == 5 and summ[3]["reasons"] == ["nezměřeno"]
    assert p.c2b_select([("x/e", None)])[0] is None


def test_c2b_run_verdicts(monkeypatch):
    import json as _j
    monkeypatch.setattr(p, "_gh", lambda url: (403, None))
    assert p.run_c2b(402, 3)["c2b_verdict"] == "C2B_UNMEASURED"
    monkeypatch.setattr(p, "_gh", lambda url: (200, _j.dumps({"items": []}).encode()))
    assert p.run_c2b(402, 3)["c2b_verdict"] == "NO_FREE_SOURCE"
    monkeypatch.setattr(p, "_gh", lambda url: (200, _j.dumps({"items": [_it("a/emissions-adapters", "2026")]}).encode()))
    monkeypatch.setattr(p, "c2_via_git", lambda url: (META, 300, 10, None))
    r = p.run_c2b(402, 3)
    assert r["c2b_verdict"] == "CANDIDATE_C2B" and r["c2b_selected"] == "a/emissions-adapters"
    monkeypatch.setattr(p, "c2_via_git", lambda url: (META, 10, 1, None))
    assert p.run_c2b(402, 3)["c2b_verdict"] == "NO_FREE_SOURCE"
    monkeypatch.setattr(p, "c2_via_git", lambda url: (None, None, None, "RuntimeError: x"))
    assert p.run_c2b(402, 3)["c2b_verdict"] == "C2B_UNMEASURED"
