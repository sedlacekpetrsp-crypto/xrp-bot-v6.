import csv
import importlib.util
import json
import os
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location(
    "bt_audit", os.path.join(HERE, "..", "research", "btc_treasury_step0", "audit.py"))
A = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(A)


def test_html_to_text_strips_tags_and_entities():
    assert A.html_to_text("<p>acquired&nbsp;approximately <b>5,000</b></p><script>x()</script>") == \
        "acquired approximately 5,000"


def test_purchase_regex_positive_variants():
    t = ("MicroStrategy acquired approximately 12,333 bitcoins for $1.1 billion. "
         "The company purchased an aggregate of 0.5 BTC. We bought 100 additional bitcoin.")
    qs = [q for q, _, _ in A.purchase_matches(t)]
    assert qs == [12333.0, 0.5, 100.0]


def test_purchase_regex_negative():
    assert A.purchase_matches("The Company holds approximately 5,000 bitcoins.") == []
    assert A.purchase_matches("we may purchase bitcoin in the future") == []
    assert A.purchase_matches("acquired 0 bitcoin") == []
    assert A.purchase_matches("mined 300 bitcoin during May") == []


def test_parse_acceptance_new_york_to_utc_dst():
    t = A.parse_acceptance("<ACCEPTANCE-DATETIME>20240715083012")  # EDT = UTC-4
    assert t == datetime(2024, 7, 15, 12, 30, 12, tzinfo=timezone.utc)
    t = A.parse_acceptance("<ACCEPTANCE-DATETIME>20240115083012")  # EST = UTC-5
    assert t == datetime(2024, 1, 15, 13, 30, 12, tzinfo=timezone.utc)
    assert A.parse_acceptance("no header") is None


def test_split_id():
    assert A.split_id("0001050446-24-000123:form8-k.htm") == ("0001050446-24-000123", "form8-k.htm")


def test_greedy_neff_24h():
    t = datetime(2024, 1, 1, tzinfo=timezone.utc)
    xs = [t, t + timedelta(hours=10), t + timedelta(hours=24), t + timedelta(hours=47), t + timedelta(hours=48)]
    assert A.greedy_neff(xs) == 3  # 0h, 24h, 48h


def test_holdout_start_is_last_20pct():
    hs = A.holdout_start()
    d = (A.CAL1 - A.CAL0).days + 1
    assert (A.CAL1 - hs).days + 1 == round(0.2 * d)


def test_pit_ok_after_hours_next_business_day():
    # přijato pá 18:00 ET, file_date po 2024-01-08 => OK; přijato o 3 dny později než file_date => chyba
    t = datetime(2024, 1, 5, 23, 0, tzinfo=timezone.utc)
    assert A.pit_ok(t, date(2024, 1, 8))
    assert not A.pit_ok(datetime(2024, 1, 11, 15, tzinfo=timezone.utc), date(2024, 1, 8))


def test_gate_order():
    base = {"access": True, "budget_ok": True, "earliest": date(2020, 9, 1), "neff_dev": 300, "neff_hold": 75,
            "t0_rate": 0.95, "pit_rate": 0.99}
    assert A.gate(base) == ("GO_PRECISION_REVIEW", None)
    assert A.gate({**base, "access": False, "neff_dev": 0}) == ("NO-GO", "BLOCKER_ACCESS")
    assert A.gate({**base, "budget_ok": False}) == ("NO-GO", "BLOCKER_BUDGET")
    assert A.gate({**base, "earliest": date(2021, 7, 1)}) == ("NO-GO", "BLOCKER_HISTORY")
    assert A.gate({**base, "neff_hold": 74}) == ("NO-GO", "POWER_NO-GO")
    assert A.gate({**base, "pit_rate": 0.98}) == ("NO-GO", "PIT_FAIL")


def test_write_and_recount_match(tmp_path):
    t = datetime(2020, 9, 1, 14, tzinfo=timezone.utc)
    filings = {}
    for i in range(30):
        adsh = f"0000000001-20-{i:06d}"
        tt = t + timedelta(days=60 * i)
        filings[adsh] = {"adsh": adsh, "cik": str(1 + i % 3), "filer": "X", "form": "8-K",
                         "file_date": tt.date().isoformat(), "n_match": 1, "max_btc": 10.0,
                         "t0_utc": tt.isoformat() if i != 5 else ""}
    A.write_outputs(str(tmp_path), filings, [("a", "s")], True, True, 30, 30)
    s = json.load(open(tmp_path / "step0.json"))
    assert s["verdict"] == "NO-GO" and s["fail_code"] == "POWER_NO-GO"
    assert s["n_matched_filings"] == 30 and abs(s["t0_rate"] - 29 / 30) < 1e-12
    assert A.recount(str(tmp_path)) == 0
    rows = list(csv.DictReader(open(tmp_path / "events.csv")))
    assert len(rows) == 30


def test_empty_access_fail(tmp_path):
    A.write_outputs(str(tmp_path), {}, [], False, True, 0, 0)
    s = json.load(open(tmp_path / "step0.json"))
    assert s["fail_code"] == "BLOCKER_ACCESS"
    assert A.recount(str(tmp_path)) == 0
