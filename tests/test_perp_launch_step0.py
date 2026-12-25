import io
import zipfile
from datetime import date

from research.perp_launch_step0 import step0 as s


def _zip(rows):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("x.csv", "\n".join(",".join(map(str, r)) for r in rows))
    return b.getvalue()


def test_spot_symbol_prefixes():
    assert s.spot_symbol_for("1000SHIBUSDT", {"SHIBUSDT"}) == "SHIBUSDT"
    assert s.spot_symbol_for("XRPUSDT", {"XRPUSDT"}) == "XRPUSDT"
    assert s.spot_symbol_for("BTCDOMUSDT", {"BTCUSDT"}) is None


def test_volume_days_ms_and_us():
    ms = 1_600_000_000_000  # 2020-09-13
    p = _zip([[ms, 1, 1, 1, 1, 5.0], [ms * 1000 + 86_400_000_000, 1, 1, 1, 1, 0.0]])
    vd = s.volume_days(p)
    assert vd[date(2020, 9, 13)] == 5.0 and vd[date(2020, 9, 14)] == 0.0


def test_classify_age_boundary_and_activity():
    perp = {"first_day": date(2023, 3, 31)}
    assert s.classify(perp, "A", date(2023, 3, 1), 1.0)          # přesně 30 d
    assert not s.classify(perp, "A", date(2023, 3, 2), 1.0)      # 29 d
    assert not s.classify(perp, "A", date(2023, 1, 1), 0.0)      # spot neaktivní den před
    assert not s.classify(perp, None, None, None)


def test_gates_neff_counts_distinct_days():
    d1, d2 = date(2024, 1, 1), date(2025, 2, 1)
    rows = [{"event": True, "split": "dev", "first_day": d1, "spot": "A", "S": d1},
            {"event": True, "split": "dev", "first_day": d1, "spot": "B", "S": d1},
            {"event": True, "split": "holdout", "first_day": d2, "spot": "C", "S": d1}]
    g = s.gates(rows)
    assert g["events_dev"] == 2 and g["neff_dev_days"] == 1 and g["neff_holdout_days"] == 1
    assert g["verdict"] == "POWER_NO-GO"


def test_gates_d1_blocks_verdict():
    rows = [{"event": False, "split": "dev", "first_day": date(2024, 1, 1), "spot": "A", "S": None}]
    assert s.gates(rows)["verdict"] == "DATA_NO-GO"


def test_split():
    assert s.split_of(date(2024, 12, 31)) == "dev" and s.split_of(date(2025, 1, 1)) == "holdout"


def test_listings_sha_frozen():
    import hashlib
    assert hashlib.sha256(s.LISTINGS.read_bytes()).hexdigest() == s.LISTINGS_SHA
