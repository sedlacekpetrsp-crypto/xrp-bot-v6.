import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "autopilot"))
import db_freshness as d  # noqa: E402

NOW = "2026-12-09T10:00:00.000000+00:00"


def rows(lh="2026-12-09T09:59:55+00:00", liq="2026-12-09T09:59:57.100000+00:00",
         wh="2026-12-09T09:59:52.000000+00:00"):
    return [{"worker": "LH-WHALE", "ts": lh, "db_now": NOW},
            {"worker": "LIQUIDITY-LOCAL", "ts": liq, "db_now": NOW},
            {"worker": "WHALE", "ts": wh, "db_now": NOW}]


def ep(worker, execution="OK", alarms=(), pause="NOT_PAUSED"):
    return {"worker": worker, "execution": execution, "alarms": list(alarms), "pause": pause}


def test_freshness_sql_passes_read_only_guard():
    assert d.assert_read_only_sql(d.FRESHNESS_SQL).lower().startswith("select")


@pytest.mark.parametrize("sql", [
    "UPDATE lh_whale_state SET state='{}'", "SELECT 1; DELETE FROM x", "select 1; drop table x",
    "WITH x AS (DELETE FROM t RETURNING *) SELECT * FROM x", "SET statement_timeout=0",
    "select pg_sleep(1) from t for update", "", "COPY t TO '/tmp/x'"])
def test_guard_rejects_writes_and_multi_statements(sql):
    with pytest.raises(ValueError):
        d.assert_read_only_sql(sql)


def test_guard_ignores_keywords_inside_string_literals():
    assert d.assert_read_only_sql("SELECT 'update' AS x")


def test_all_fresh():
    out = d.classify_rows(rows())
    assert {r["db_write"] for r in out.values()} == {"FRESH"}
    assert out["LH-WHALE"]["age_s"] == 5.0


def test_stale_per_worker_thresholds():
    out = d.classify_rows(rows(lh="2026-12-09T09:58:00+00:00", wh="2026-12-09T09:58:30+00:00"))
    assert out["LH-WHALE"]["db_write"] == "STALE"  # 120 s > 60 s
    assert out["WHALE"]["db_write"] == "FRESH"      # 90 s <= 120 s
    assert out["LIQUIDITY-LOCAL"]["db_write"] == "FRESH"


@pytest.mark.parametrize("ts,reason", [
    (None, "no_timestamp_stored"), ("", "no_timestamp_stored"),
    ("2026-12-09T09:59:55", "timestamp_unparseable_or_naive"),
    ("garbage", "timestamp_unparseable_or_naive"),
    ("2026-12-09T10:05:00+00:00", "future_timestamp")])
def test_bad_timestamps_are_unknown_not_healthy(ts, reason):
    out = d.classify_rows(rows(lh=ts))
    assert out["LH-WHALE"]["db_write"] == "UNKNOWN"
    assert out["LH-WHALE"]["reason"] == reason


def test_missing_row_and_query_failure_are_unknown():
    out = d.classify_rows(rows()[:2])
    assert out["WHALE"] == {"worker": "WHALE", "db_write": "UNKNOWN", "reason": "row_missing"}
    failed = d.classify_rows(None, query_error="OperationalError: timeout")
    assert {r["reason"] for r in failed.values()} == {"query_failed"}
    assert {r["db_write"] for r in failed.values()} == {"UNKNOWN"}


def test_duplicate_row_is_unknown():
    out = d.classify_rows(rows() + [rows()[0]])
    assert out["LH-WHALE"]["db_write"] == "UNKNOWN"


def test_db_clock_not_checker_clock():
    # ts and db_now both far in the past: still fresh, because age uses the DB clock.
    r = [{"worker": "LH-WHALE", "ts": "2020-01-01T00:00:00+00:00", "db_now": "2020-01-01T00:00:10+00:00"}]
    assert d.classify_rows(r)["LH-WHALE"]["db_write"] == "FRESH"


def test_combine_requires_both_layers_for_healthy():
    db = d.classify_rows(rows())
    eps = [ep("LH-WHALE"), ep("LIQUIDITY"), ep("WHALE", pause="PAUSED_BY_CONFIG")]
    rep = d.build_ops_report(eps, db)
    assert rep["overall"] == "HEALTHY"
    # endpoint-only evidence (HTTP 200, execution OK) without SQL is UNKNOWN, not HEALTHY
    rep2 = d.build_ops_report(eps, d.classify_rows(None, query_error="x"))
    assert rep2["overall"] == "UNKNOWN"
    # no endpoint evidence but fresh DB is still UNKNOWN
    rep3 = d.build_ops_report([], db)
    assert rep3["overall"] == "UNKNOWN"


def test_stale_db_is_alarm():
    db = d.classify_rows(rows(liq="2026-12-09T09:50:00+00:00"))
    rep = d.build_ops_report([ep("LH-WHALE"), ep("LIQUIDITY"), ep("WHALE")], db)
    assert rep["overall"] == "ALARM"
    liq = next(r for r in rep["workers"] if r["worker"] == "LIQUIDITY-LOCAL")
    assert liq["verdict"] == "ALARM" and liq["db_write"] == "STALE"


def test_liquidity_monitor_is_alias_not_separate_check():
    rep = d.build_ops_report([ep("LH-WHALE"), ep("LIQUIDITY"), ep("WHALE")], d.classify_rows(rows()))
    mon = next(r for r in rep["workers"] if r["worker"] == "LIQUIDITY-MONITOR")
    assert mon["alias_of"] == "LIQUIDITY-LOCAL" and mon["verdict"] == "HEALTHY"


def test_research_keys_rejected_from_ops_report():
    with pytest.raises(ValueError):
        d.build_ops_report([], d.classify_rows(rows()), extra={"xrp_backtest_sharpe": 1.2})
    assert d.build_ops_report([], d.classify_rows(rows()), extra={"render_logs_complete": True})


def test_with_retries_bounded_and_never_raises():
    calls, sleeps = [], []

    def boom():
        calls.append(1)
        raise TimeoutError("t")

    res, err, tries = d.with_retries(boom, attempts=3, base_delay_s=1, sleep=sleeps.append)
    assert res is None and tries == 3 and len(calls) == 3 and sleeps == [1, 2]
    assert err.startswith("TimeoutError")
    seq = iter([ValueError("x"), 42])

    def flaky():
        v = next(seq)
        if isinstance(v, Exception):
            raise v
        return v

    assert d.with_retries(flaky, sleep=lambda s: None)[:2] == (42, None)
    with pytest.raises(ValueError):
        d.with_retries(boom, attempts=10)


def test_collect_pages_complete_capped_and_cycle():
    pages = {None: ([1, 2], "a"), "a": ([3], "b"), "b": ([4], None)}
    assert d.collect_pages(lambda c: pages[c]) == ([1, 2, 3, 4], True)
    assert d.collect_pages(lambda c: pages[c], max_pages=2) == ([1, 2, 3], False)
    loop = {None: ([1], "a"), "a": ([2], "a")}
    assert d.collect_pages(lambda c: loop[c])[1] is False


@pytest.mark.parametrize("key", ["overall", "scope", "workers"])
def test_extra_cannot_override_computed_keys(key):
    # issue #103 (Dot 7580954894): extra={"overall": "HEALTHY"} over a real UNKNOWN must fail
    with pytest.raises(ValueError):
        d.build_ops_report([], d.classify_rows(None, query_error="x"), extra={key: "HEALTHY"})


def test_wait_signal_with_fresh_db_is_healthy_and_db_outage_unknown():
    eps = [dict(ep("LH-WHALE"), signal="WAIT"), dict(ep("LIQUIDITY"), signal="WAIT"), ep("WHALE")]
    assert d.build_ops_report(eps, d.classify_rows(rows()))["overall"] == "HEALTHY"
    assert d.build_ops_report(eps, d.classify_rows(None, query_error="conn refused"))["overall"] == "UNKNOWN"
    # missing HTTP evidence for one worker => UNKNOWN, never HEALTHY
    assert d.build_ops_report(eps[:2], d.classify_rows(rows()))["overall"] == "UNKNOWN"


def test_archived_hunter_v2_is_explicit_state_not_alarm():
    # #100/#108: ARCHIVED only from explicit endpoint lifecycle; still needs fresh DB heartbeat.
    db = d.classify_rows(rows())
    arch = dict(ep("LIQUIDITY"), lifecycle="ARCHIVED")
    rep = d.build_ops_report([ep("LH-WHALE"), arch, ep("WHALE", pause="PAUSED_BY_CONFIG")], db)
    w = {r["worker"]: r for r in rep["workers"]}
    assert w["LIQUIDITY-LOCAL"]["verdict"] == "ARCHIVED" and w["LIQUIDITY-LOCAL"]["archived"] is True
    assert w["LIQUIDITY-MONITOR"]["verdict"] == "ARCHIVED"
    assert w["LH-WHALE"]["verdict"] == "HEALTHY" and w["LH-WHALE"]["archived"] is False
    assert rep["overall"] == "HEALTHY"
    # archived but heartbeat stale -> still ALARM (an open position may still need management)
    stale = d.classify_rows(rows(liq="2026-12-09T09:50:00+00:00"))
    assert {r["worker"]: r for r in d.build_ops_report([arch], stale)["workers"]}["LIQUIDITY-LOCAL"]["verdict"] == "ALARM"
    # no explicit lifecycle (e.g. zero trades) is never ARCHIVED
    rep2 = d.build_ops_report([ep("LIQUIDITY")], db)
    assert {r["worker"]: r for r in rep2["workers"]}["LIQUIDITY-LOCAL"]["verdict"] == "HEALTHY"
