import json
import os
import sys
from pathlib import Path

import pytest

HERE = os.path.dirname(__file__)
sys.path.insert(0, HERE)
import assemble_d2 as A  # noqa: E402
import eval_d2 as E  # noqa: E402

E0 = A.E0


def st(ts, winner="UP", cost=9.8, su=10.0, sd=10.0, nf=2, status="resolved"):
    return {"ts": ts, "winner": winner, "cost": cost, "shares_up": su, "shares_dn": sd, "fills": nf, "status": status}


def fills_pair(t, cu=4.9, cd=4.9):
    return [("UP", t, 10.0, cu), ("DOWN", t + 0.1, 10.0, cd)]


def test_population_basic_and_exclusions():
    fills = {"ok": fills_pair(E0 + 100), "pre": fills_pair(E0 - 50), "dep": fills_pair(E0 + 5000),
             "bad": fills_pair(E0 + 200, 4.9, 4.8), "c": fills_pair(E0 + 300), "late": fills_pair(A.E1 - 60),
             "cl": fills_pair(E0 + 400)}
    settles = {"ok": st(E0 + 400), "pre": st(E0 + 10), "dep": st(E0 + 5400), "bad": st(E0 + 500),
               "late": st(A.E1 + 100), "cl": st(A.E1 + A.C_GRACE + 1)}
    pop, why = A.population(fills, settles, set(), [E0 + 5000 - 300])
    assert pop["eval"] == ["ok"]
    assert pop["excl_pre"] == ["pre"]
    assert pop["excl_deploy"] == ["dep"]
    assert pop["recon_bad"] == ["bad"] and why["bad"] == "cost"
    assert sorted(pop["c"]) == ["c", "cl"]  # settlement po E1 + 1 h = C
    assert "late" not in sum(pop.values(), [])  # vypořádáno v [E1, E1 + 1 h) = mimo okno


def test_reconcile_tolerance_and_reasons():
    f = fills_pair(E0, 4.90004, 4.90004)
    assert A.reconcile(f, st(E0, cost=9.8)) is None  # 8e-5 ≤ 2·1e-4
    assert A.reconcile(f, st(E0, cost=9.8003)) == "cost"
    assert A.reconcile(f, st(E0, su=10.001)) == "shares"
    assert A.reconcile(f, st(E0, nf=4)) == "n_fills"
    assert A.reconcile(f, st(E0, winner="")) == "status"


def test_dup_settlement_is_recon_bad():
    rows = [("x", E0 + 10, "UP", 9.8, 10, 10, 2, "resolved"), ("x", E0 + 20, "UP", 9.8, 10, 10, 2, "resolved")]
    settles, dup = A.parse_settlements(rows)
    pop, why = A.population({"x": fills_pair(E0 + 1)}, settles, dup, [])
    assert pop["recon_bad"] == ["x"] and why["x"] == "dup_settlement"


def test_settlement_without_fills_is_recon_bad():
    pop, why = A.population({}, {"z": st(E0 + 10)}, set(), [])
    assert pop["recon_bad"] == ["z"] and why["z"] == "no_fills"


def test_parse_fills_rejects_unknown_side():
    with pytest.raises(ValueError):
        A.parse_fills([("x", "LEFT", "1", "1", "1")])


def meta():
    return {"conditionId": "0xc", "tokens": {"UP": "tu", "DOWN": "td"}, "rate": 0.01}


def tr(tok, ts, price, size, side="BUY"):
    return {"token_id": tok, "timestamp": ts, "price": price, "size": size, "side": side}


def test_complete_history_rules():
    trades = [tr("tu", 100, 0.5, 1), tr("td", 100, 0.5, 1)]
    assert A.complete_history(None, True, True, trades, 200) == (False, "gamma")
    assert A.complete_history(meta(), False, True, trades, 200) == (False, "page_error")
    assert A.complete_history(meta(), True, True, [{"token_id": "tu"}], 200) == (False, "fields")
    assert A.complete_history(meta(), True, True, trades, 200) == (True, "natural_end")
    assert A.complete_history(meta(), True, False, trades, 200) == (True, "coverage")
    assert A.complete_history(meta(), True, False, trades, 150)[0] is False


def test_build_markets_and_integrity_scaling():
    fills = {"a": fills_pair(E0 + 100), "b": fills_pair(E0 + 200), "c": fills_pair(E0 + 300)}
    settles = {s: st(E0 + 1000) for s in fills}
    pop, _ = A.population(fills, settles, set(), [])
    fetched = {"a": {"meta": meta(), "complete": True, "trades": [tr("tu", E0 + 102, 0.49, 30)]},
               "b": {"meta": meta(), "complete": False, "trades": []},
               "c": {"meta": None, "complete": False, "trades": []}}
    ms, n_tok, n_comp, excl = A.build_markets(E, pop, fills, settles, fetched)
    assert [m.slug for m in ms] == ["a"] and n_tok == 2 and n_comp == 1
    assert excl == {"b": "incomplete_trades", "c": "no_meta"}
    s = A.integrity_stats(pop, n_tok, n_comp, False)
    assert s["n_total"] == 3 and abs(s["n_token_found"] - 2) < 1e-12
    assert "token/sazba < 99 %" in E.integrity_issues(s)
    assert ms[0].legs[0].trades and not ms[0].legs[1].trades  # obchody přiřazeny podle token_id


def test_overlap_requires_shared_liquidity():
    p = 0.49
    legs = [E.Leg("UP", E0 + 0.5, 10, 10 * p, [E.Trade(E0 + 2, "BUY", p, 30)]),
            E.Leg("UP", E0 + 3.2, 10, 10 * p, [E.Trade(E0 + 2, "BUY", p, 30)])]
    m = E.Market("x", E0 + 900, "UP", 0.0, legs)
    assert E.overlap_shares(legs, 0) == 20
    # 30 < 2·20 ⇒ žádná noha (dříve by každá zvlášť prošla 30 ≥ 20)
    assert E.market_pnl(m, 1, 2) == (0.0, "missed")
    far = [legs[0], E.Leg("UP", E0 + 60.5, 10, 10 * p, [])]
    assert E.overlap_shares(far, 0) == 10


def test_c_markets_cost():
    fills = {"c": fills_pair(E0 + 5, 4.0, 5.0)}
    pop, _ = A.population(fills, {}, set(), [])
    assert A.c_markets(pop, fills) == ((E0 + 5, 9.0),)


def test_run_e_end_to_end_offline(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    for f in ("eval_d2.py", "assemble_d2.py", "fetch_0b.py", "run_e.py"):
        (src / f).write_text(Path(HERE, f).read_text())
    t = E0 + 100.25
    (src / "e_fills.tsv").write_text("slug\tside\tts\tshares\tcost\n"
                                     f"m1\tUP\t{t}\t10.0\t4.92499\nm1\tDOWN\t{t + 0.1}\t10.0\t4.92499\n")
    (src / "e_settlements.tsv").write_text("h\n" f"m1\t{E0 + 900}\tUP\t9.85\t10.0\t10.0\t2\tresolved\n")
    (src / "e_deploys.json").write_text(json.dumps({"deploy_ts": [], "instant_pair_code_changed": False}))
    sys.path.insert(0, str(src))
    import run_e as R
    gamma = json.dumps([{"slug": "m1", "markets": [{"conditionId": "0xc", "clobTokenIds": '["tu","td"]', "outcomes": '["Up","Down"]',
                                      "feeSchedule": {"rate": 0.01}}]}]).encode()
    trades = json.dumps({"data": [tr("tu", E0 + 103, 0.49, 25), tr("td", E0 + 103, 0.49, 25),
                                  tr("tu", E0 + 101, 0.49, 1, "SELL"), tr("tu", E0 + 111, 0.49, 1)],
                         "pagination": {"next_cursor": None}}).encode()
    real_load = R.load

    def fake_load(d, name):
        mod = real_load(d, name)
        if name == "fetch_0b":
            mod.get_retry = lambda url, tries=3: ((gamma if "gamma" in url else trades), None)
        return mod
    monkeypatch.setattr(R, "load", fake_load)
    monkeypatch.setattr(R.time, "sleep", lambda s: None)
    out = tmp_path / "out"
    assert R.main(str(src), str(out)) == 0
    # vadná odpověď Gamma (HTML/chyba) ⇒ trh bez tokenu, ne pád běhu
    gamma_ok = gamma
    gamma = b"<html>502</html>"
    out_bad = tmp_path / "out_bad"
    assert R.main(str(src), str(out_bad)) == 0
    rb = json.loads((out_bad / "results.json").read_text())
    assert rb["verdict"] == "INVALID_RUN" and rb["n_markets_evaluated"] == 0
    gamma = gamma_ok.replace(b'"slug": "m1"', b'"slug": "other"')  # jiný event ⇒ bez tokenu
    out_bad2 = tmp_path / "out_bad2"
    assert R.main(str(src), str(out_bad2)) == 0
    assert json.loads((out_bad2 / "results.json").read_text())["n_markets_evaluated"] == 0
    gamma = gamma_ok
    res = json.loads((out / "results.json").read_text())
    assert res["counts"]["eval"] == 1 and res["n_markets_evaluated"] == 1
    assert res["verdict"] == "NEPRŮKAZNÉ" and res["n_exec"] == 1  # n < 500
    legs = (out / "legs.csv").read_text().strip().splitlines()
    assert len(legs) == 3 and legs[1].endswith(",1,1,0")  # L1, L2 proveditelné, L5 okno [t+5, t+10] bez obchodu
    tw = (out / "trades_windows.csv").read_text().strip().splitlines()
    assert len(tw) == 4  # okno [⌊t⌋+1, ⌊t⌋+10]: 2 BUY + SELL na hraně +1; +11 mimo
    # nezávislý přepočet PnL L2 k1: obě nohy, vítěz UP ⇒ 10 − Σ cost
    mk = (out / "markets.csv").read_text().strip().splitlines()[1].split(",")
    assert abs(float(mk[4 + 3]) - (10 - 2 * 10 * (0.49 + 0.01 * 0.49 * 0.51))) < 1e-9


def test_c_market_with_deploy_is_excluded_not_c():
    fills = {"c": fills_pair(E0 + 300), "c2": fills_pair(E0 + 90000)}
    pop, _ = A.population(fills, {}, set(), [E0 + 600])
    assert pop["excl_deploy"] == ["c"] and pop["c"] == ["c2"]


def test_unparsable_settlement_is_recon_bad():
    settles, dup = A.parse_settlements([("x", E0 + 10, "UP", "", "10", "10", "2", "resolved")])
    pop, why = A.population({"x": fills_pair(E0 + 1)}, settles, dup, [])
    assert pop["recon_bad"] == ["x"] and why["x"] == "status"


def test_version_flag_must_be_bool():
    pop = {"eval": [], "recon_bad": [], "c": []}
    with pytest.raises(ValueError):
        A.integrity_stats(pop, 0, 0, "false")


def test_bootstrap_includes_c_losses_in_blocks():
    p = 0.49
    legs = [E.Leg("UP", E0 + 0.5, 10, 10 * p, [E.Trade(E0 + 3, "BUY", p, 30)])]
    ms = [E.Market(f"m{i}", E0 + 3600 * i + 10, "UP", 0.0, list(legs)) for i in range(3)]
    stats = {"n_total": 1000, "n_recon_bad": 0, "n_c": 0, "n_token_found": 1000, "n_trades_complete": 1000}
    r0 = E.evaluate(ms, stats)
    r1 = E.evaluate(ms, stats, ((E0 + 7200 + 5, 5.0),))
    # C ztráta v bloku hodiny 2 ⇒ dolní mez ≤ původní − 5 (nejhorší replika může blok opakovat)
    assert r1["boot_lower_99"] < r0["boot_lower_99"] - 5 + 1e-9
