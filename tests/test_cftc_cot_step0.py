import datetime as dt
import importlib.util
import io
import pathlib
import zipfile

P = pathlib.Path(__file__).resolve().parents[1] / "research/cftc_cot_step0/step0.py"
spec = importlib.util.spec_from_file_location("cot0", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

HDR = ["Market_and_Exchange_Names", "As_of_Date_In_Form_YYMMDD", "Report_Date_as_YYYY-MM-DD",
       "CFTC_Contract_Market_Code"] + m.REQ_FIELDS


def mkzip(rows, hdr=HDR):
    lines = [",".join(f'"{h}"' for h in hdr)]
    for r in rows:
        lines.append(",".join(f'"{r.get(h, "")}"' for h in hdr))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("FinFut.txt", "\n".join(lines))
    return b.getvalue()


def row(d, code="133741", name="BITCOIN - CHICAGO MERCANTILE EXCHANGE", fill="5"):
    r = {"Market_and_Exchange_Names": name, "Report_Date_as_YYYY-MM-DD": d.isoformat(),
         "As_of_Date_In_Form_YYMMDD": d.strftime("%y%m%d"), "CFTC_Contract_Market_Code": code}
    r.update({f: fill for f in m.REQ_FIELDS})
    return r


def weekly(a, b):
    d = a
    while d <= b:
        yield d
        d += dt.timedelta(days=7)


def test_counts_and_exclusion():
    dates = list(weekly(dt.date(2017, 12, 19), dt.date(2026, 12, 22)))
    files = {}
    for d in dates:
        files.setdefault(d.year, []).append(row(d))
    files[2020].append(row(dt.date(2020, 1, 7), code="146021", name="ETHER CASH SETTLED - CHICAGO MERCANTILE EXCHANGE"))
    files[2020].append(row(dt.date(2020, 1, 7), code="999", name="S&P 500 - CHICAGO MERCANTILE EXCHANGE"))
    res = m.analyse({y: mkzip(r) for y, r in files.items()})
    p = res["primary"]
    assert res["blockers"] == []
    assert p["n_reports"] == len(dates)
    assert "999" not in res["markets"] and "146021" in res["markets"]
    exp_dev = sum(1 for d in dates if m.DEV[0] <= d <= m.DEV[1] and not m.excluded(d))
    assert p["n_dev"] == exp_dev and p["excluded_unknown_pit"] > 0
    assert res["verdict"] == "GO_FREEZE_STEP1"


def test_incomplete_rows_not_counted_and_power_fail():
    dates = list(weekly(dt.date(2023, 1, 3), dt.date(2025, 6, 24)))
    files = {}
    for i, d in enumerate(dates):
        files.setdefault(d.year, []).append(row(d, fill="" if i % 2 else "5"))
    res = m.analyse({y: mkzip(r) for y, r in files.items()})
    assert res["primary"]["n_complete"] == (len(dates) + 1) // 2
    assert res["verdict"] == "POWER_NO-GO"


def test_missing_field_is_blocker():
    hdr = [h for h in HDR if h != "Lev_Money_Positions_Long_All"]
    res = m.analyse({2020: mkzip([row(dt.date(2020, 1, 7))], hdr)})
    assert res["verdict"] == "BLOCKER"


def test_date_fallback_yymmdd():
    assert m.parse_date({"As_of_Date_In_Form_YYMMDD": "191231"}) == dt.date(2019, 12, 31)
    assert m.parse_date({"Report_Date_as_MM_DD_YYYY": "01/07/2020"}) == dt.date(2020, 1, 7)


def test_no_price_access():
    src = P.read_text(encoding="utf-8").lower()
    for bad in ("binance", "klines", "close", "ohlc"):
        assert bad not in src
