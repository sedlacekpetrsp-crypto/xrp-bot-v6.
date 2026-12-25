"""Mechanické offline testy H-B krok 0 (syntetická data, bez sítě; NE důkaz čehokoli o trhu)."""
from datetime import datetime, timezone

from research.token_unlock_step0 import fetch_step0 as f


def ts(d):
    return int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


EM = {
    "documentedData": {"data": [
        {"label": "team", "data": [{"timestamp": ts("2024-01-01"), "unlocked": 100.0},
                                    {"timestamp": ts("2024-06-01"), "unlocked": 150.0}]},
        {"label": "public", "data": [{"timestamp": ts("2023-01-01"), "unlocked": 900.0}]},
    ]},
    "metadata": {"events": [
        {"timestamp": ts("2024-06-01"), "noOfTokens": [30, 20], "unlockType": "cliff"},
        {"timestamp": ts("2024-06-15"), "noOfTokens": [40], "unlockType": "cliff"},       # < 30 dní ⇒ dedup
        {"timestamp": ts("2024-09-01"), "noOfTokens": [5], "unlockType": "cliff"},        # < 2 %
        {"timestamp": ts("2024-10-01"), "noOfTokens": [500], "unlockType": "linear"},     # lineární ⇒ ven
        {"timestamp": ts("2020-06-01"), "noOfTokens": [500], "unlockType": "cliff"},      # před oknem
    ]},
}


def test_circulating_before_excludes_day_d():
    s = f.schedule_series(EM)
    assert f.circulating_before(s, "2024-06-01") == 1000.0     # 100 + 900, bod 06-01 se nepočítá
    assert f.circulating_before(s, "2024-06-02") == 1050.0


def test_extract_events_cliff_only_and_sum():
    ev = f.extract_events(EM)
    assert ("2024-06-01", 50.0) in ev
    assert all(d != "2024-10-01" for d, _ in ev)


def test_select_events_filters():
    sel = f.select_events("X", f.extract_events(EM), f.schedule_series(EM))
    assert [e["D"] for e in sel] == ["2024-06-01"]
    assert sel[0]["pct"] == 5.0


def test_months_between_crosses_year():
    assert f.months_between(f.dshift("2025-01-03", -8), f.dshift("2025-01-03", 2)) == ["2024-12", "2025-01"]


def test_perp_candidates():
    assert f.perp_candidates("pepe") == ["PEPEUSDT", "1000PEPEUSDT"]


def test_snapshot_match_requires_date_and_size():
    txt = "Next unlock: Jun 1, 2024 — 50.2 tokens (5.0% of circ)"
    assert f.snapshot_matches(txt, "2024-06-01", 50.0, 5.0)
    assert f.snapshot_matches(txt, "2024-06-02", 50.0, 5.0)          # ± 1 den
    assert not f.snapshot_matches(txt, "2024-06-05", 50.0, 5.0)      # datum mimo
    assert not f.snapshot_matches("Jun 1, 2024 unlock of 999 tokens", "2024-06-01", 50.0, 0)


def test_pct_needs_percent_sign_and_years_ignored():
    assert not f.snapshot_matches("Jun 1, 2024 page 5 of 9", "2024-06-01", 0, 5.0)
    assert f.snapshot_matches("Jun 1, 2024 unlock 5.1 %", "2024-06-01", 0, 5.0)
    assert not f.snapshot_matches("Jun 1, 2024", "2024-06-01", 2000.0, 0)


def test_date_word_boundary():
    assert not f.snapshot_matches("11 jun 2024 unlock 50 tokens", "2024-06-01", 50.0, 0)


def test_snapshot_match_unix_ms_and_suffix():
    txt = '{"date":%d,"amount":"12.5M"}' % (ts("2025-03-10") * 1000)
    assert f.snapshot_matches(txt, "2025-03-10", 12_000_000, 0)


def test_gate_logic():
    ev = [{"D": "2025-02-01"}] * 20 + [{"D": "2023-01-01"}] * 40
    pit_ok = [{"match": True}] * 24 + [{"match": False}] * 6
    cov_ok = [{"complete": True}] * 60
    assert f.gate(ev, pit_ok, cov_ok)["verdict"] == "GO"
    assert f.gate(ev, [{"match": True}] * 23 + [{"match": False}] * 7, cov_ok)["verdict"] == "INCONCLUSIVE (PIT)"
    assert f.gate(ev[:59], pit_ok, cov_ok)["verdict"] == "NO-GO (data)"
    assert f.gate(ev, pit_ok, [{"complete": True}] * 56 + [{"complete": False}] * 4)["verdict"] == "NO-GO (data)"
    assert f.gate([], [], [])["verdict"] == "NO-GO (data)"


def test_sample_deterministic():
    ev = [{"i": i} for i in range(100)]
    a, b = f.sample(ev), f.sample(ev)
    assert a == b and len(a) == 30
    assert f.sample(ev[:10]) == ev[:10]


# ---- DODATEK 1b (Dot DOT-Q129, 2026-12-20): jedna událost + snímek přísně před vstupem open D−7 ----
def test_dot_two_events_one_line_not_combined():
    txt = "Unlocks: Aug 20, 2026 — 100M tokens · Sep 10, 2026 — 200M tokens"
    assert not f.snapshot_matches(txt, "2026-08-20", 200e6, 0)       # Dot regrese: datum a objem ze dvou událostí
    assert not f.snapshot_matches(txt, "2026-08-20", 100e6, 0)       # jeden řádek se dvěma daty ⇒ nejednoznačné


def test_dot_two_events_separate_records():
    html = "<ul><li>Aug 20, 2026 — 100M tokens</li><li>Sep 10, 2026 — 200M tokens</li></ul>"
    assert not f.snapshot_matches(html, "2026-08-20", 200e6, 0)
    assert f.snapshot_matches(html, "2026-08-20", 100e6, 0)
    assert f.snapshot_matches(html, "2026-09-10", 200e6, 0)
    rows = "<table><tr><td>2026-08-20</td><td>100,000,000</td></tr><tr><td>2026-09-10</td><td>200,000,000</td></tr></table>"
    assert not f.snapshot_matches(rows, "2026-08-20", 200e6, 0)
    assert f.snapshot_matches(rows, "2026-08-20", 100e6, 0)


def test_dot_two_events_json_array():
    js = '[{"date":%d,"amount":"100M"},{"date":%d,"amount":"200M"}]' % (ts("2026-08-20"), ts("2026-09-10"))
    assert not f.snapshot_matches(js, "2026-08-20", 200e6, 0)
    assert f.snapshot_matches(js, "2026-08-20", 100e6, 0)


def test_percent_not_combined_across_events():
    txt = "<li>Aug 20, 2026: 1.0% of circ</li><li>Sep 10, 2026: 5.0% of circ</li>"
    assert not f.snapshot_matches(txt, "2026-08-20", 0, 5.0)
    assert f.snapshot_matches(txt, "2026-08-20", 0, 1.0)


def test_slash_date_ambiguity_fail_closed_only_when_foreign():
    assert f.snapshot_matches("20/08/2026 unlock 100M", "2026-08-20", 100e6, 0)
    assert not f.snapshot_matches("20/08/2026 and 09/10/2026 unlock 100M", "2026-08-20", 100e6, 0)


def test_dot_cutoff_strictly_before_entry_open():
    assert f.pit_cutoff("2026-08-20") == "20260812235959"
    ok = "https://web.archive.org/web/20260812235959id_/https://token.unlocks.app/x"
    noon = "https://web.archive.org/web/20260813120000id_/https://token.unlocks.app/x"   # Dot regrese
    midnight = "https://web.archive.org/web/20260813000000id_/https://token.unlocks.app/x"
    assert f.snapshot_ts_ok(ok, "2026-08-20")
    assert not f.snapshot_ts_ok(noon, "2026-08-20")
    assert not f.snapshot_ts_ok(midnight, "2026-08-20")


def test_redirect_to_later_snapshot_rejected_and_unparseable_fail_closed():
    later = "https://web.archive.org/web/20260815093000id_/https://token.unlocks.app/x"  # přesměrováno z 0812
    assert not f.snapshot_ts_ok(later, "2026-08-20")
    assert not f.snapshot_ts_ok("https://token.unlocks.app/x", "2026-08-20")
    assert not f.snapshot_ts_ok(None, "2026-08-20")
