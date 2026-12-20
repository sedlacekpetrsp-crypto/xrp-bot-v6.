import datetime as dt
import importlib.util
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "research" / "wiki_attention_step0" / "step0.py"
_spec = importlib.util.spec_from_file_location("wiki_step0", _p)
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

D0 = dt.date(2021, 1, 1)


def flat(n=200, v=1000, start=D0):
    return {start + dt.timedelta(days=i): v for i in range(n)}


def test_shock_detected_and_cooldown():
    v = flat()
    v[D0 + dt.timedelta(days=40)] = 3000  # přesně 3× medián
    v[D0 + dt.timedelta(days=45)] = 5000  # v cooldownu ⇒ ignorováno
    v[D0 + dt.timedelta(days=48)] = 5000  # D+8 ⇒ počítá se
    ev = m.detect_events(v, D0, D0 + dt.timedelta(days=199))
    assert [d for d, _ in ev] == [D0 + dt.timedelta(days=40), D0 + dt.timedelta(days=48)]


def test_below_threshold_and_low_base():
    v = flat()
    v[D0 + dt.timedelta(days=40)] = 2999
    assert m.detect_events(v, D0, D0 + dt.timedelta(days=199)) == []
    low = flat(v=99)
    low[D0 + dt.timedelta(days=40)] = 10000
    assert m.detect_events(low, D0, D0 + dt.timedelta(days=199)) == []


def test_incomplete_base_skipped():
    v = flat()
    del v[D0 + dt.timedelta(days=35)]
    v[D0 + dt.timedelta(days=40)] = 9000
    assert m.detect_events(v, D0, D0 + dt.timedelta(days=199)) == []


def test_base_uses_only_past():
    v = flat()
    d = D0 + dt.timedelta(days=40)
    v[d] = 3000
    v[d + dt.timedelta(days=1)] = 10 ** 6  # budoucnost nesmí ovlivnit bázi dne d
    assert m.detect_events(v, D0, d)[0][0] == d


def test_n_eff_clusters_by_date_and_split():
    a = dt.date(2024, 12, 31)
    b = dt.date(2025, 1, 1)
    ne = m.n_eff([a, a, b, b, b])
    assert ne == {"total": 2, "dev": 1, "holdout": 1}


def test_verdict_rules():
    assert m.verdict(18, 0, {"total": 300, "dev": 225, "holdout": 75}) == "STEP0_GO"
    assert m.verdict(18, 0, {"total": 300, "dev": 226, "holdout": 74}) == "POWER_NO-GO"
    assert m.verdict(9, 0, {"total": 900, "dev": 500, "holdout": 400}) == "DATA_BLOCKED"
    assert m.verdict(14, 4, {"total": 900, "dev": 500, "holdout": 400}) == "DATA_BLOCKED"


def test_coverage_and_month_after():
    v = flat(n=10)
    assert m.coverage(v, D0, D0 + dt.timedelta(days=19)) == 0.5
    assert m.month_after(dt.date(2023, 1, 31)) == "2023-02"
