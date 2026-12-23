"""CORPORATE_BTC_TREASURY_DISCLOSURE — krok 0: datový / power audit (PROTOCOL_STEP0.md, FROZEN před daty). Jen GitHub Actions, PAPER.

Žádné ceny, žádné výnosy, žádné PnL. SEC EDGAR full-text search + archiv podání (zdarma, bez klíče).
Použití:
  python -I research/btc_treasury_step0/audit.py run --outdir DIR      # stažení + events.csv + snippets.csv + step0.json
  python -I research/btc_treasury_step0/audit.py recount --outdir DIR  # nezávislý přepočet z events.csv
"""
import csv
import gzip
import hashlib
import html
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

E1 = "https://efts.sec.gov/LATEST/search-index"
ARCH = "https://www.sec.gov/Archives/edgar/data/{cik}/{nodash}/{name}"
QUERIES = ('bitcoin "acquired approximately"', 'bitcoin "purchased approximately"', '"purchased bitcoin"',
           '"acquired bitcoin"', '"bitcoin purchase"', '"bitcoin purchases"')
FORMS = "8-K,6-K"
CAL0, CAL1 = date(2020, 8, 1), date(2026, 11, 30)
HIST_MAX = date(2021, 6, 30)
HOLD_FRAC = 0.2
GATE_DEV, GATE_HOLD, GATE_T0, GATE_PIT = 300, 75, 0.95, 0.99
BUDGET = 15000
WINDOW_H = 24
SEED, N_SNIP, SNIP_CTX = 20261224, 40, 150
NY = ZoneInfo("America/New_York")
UA = {"User-Agent": "xrp-bot-v6 PAPER research audit sedlacekpetrsp-crypto@users.noreply.github.com",
      "Accept-Encoding": "identity"}
PURCHASE_RE = re.compile(
    r"\b(acquired|purchased|bought)\s+(an\s+aggregate\s+of\s+)?(approximately\s+|about\s+)?"
    r"(\d[\d,]*(?:\.\d+)?)\s+(additional\s+)?(bitcoins?|btc)\b", re.IGNORECASE)
SOURCES = []


# ---------------------------------------------------------------- čisté funkce (offline, testované)
def html_to_text(raw):
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw or "")
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = html.unescape(t).replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


def purchase_matches(text):
    """Seznam (množství, start, end) pro shody s množstvím > 0."""
    out = []
    for m in PURCHASE_RE.finditer(text or ""):
        try:
            q = float(m.group(4).replace(",", ""))
        except ValueError:
            continue
        if q > 0:
            out.append((q, m.start(), m.end()))
    return out


def parse_acceptance(raw):
    """ACCEPTANCE-DATETIME (America/New_York) → datetime UTC, nebo None."""
    m = re.search(r"ACCEPTANCE-DATETIME>\s*(\d{14})", raw or "")
    if not m:
        return None
    dt = datetime.strptime(m.group(1), "%Y%m%d%H%M%S").replace(tzinfo=NY)
    return dt.astimezone(timezone.utc)


def split_id(_id):
    """'0001050446-24-000123:form8-k.htm' → (adsh, soubor)."""
    adsh, _, name = (_id or "").partition(":")
    return adsh, name


def greedy_neff(t0s, window_h=WINDOW_H):
    last, n = None, 0
    for t in sorted(t0s):
        if last is None or t >= last + timedelta(hours=window_h):
            n += 1
            last = t
    return n


def holdout_start(cal0=CAL0, cal1=CAL1, frac=HOLD_FRAC):
    d = (cal1 - cal0).days + 1
    return cal1 - timedelta(days=round(frac * d) - 1)


def pit_ok(t0_utc, file_date):
    return t0_utc.astimezone(NY).date() <= file_date + timedelta(days=1)


def gate(s):
    """s: dict s klíči access, budget_ok, earliest (date|None), neff_dev, neff_hold, t0_rate, pit_rate."""
    if not s["access"]:
        return "NO-GO", "BLOCKER_ACCESS"
    if not s["budget_ok"]:
        return "NO-GO", "BLOCKER_BUDGET"
    if s["earliest"] is None or s["earliest"] > HIST_MAX:
        return "NO-GO", "BLOCKER_HISTORY"
    if s["neff_dev"] < GATE_DEV or s["neff_hold"] < GATE_HOLD:
        return "NO-GO", "POWER_NO-GO"
    if s["t0_rate"] < GATE_T0 or s["pit_rate"] < GATE_PIT:
        return "NO-GO", "PIT_FAIL"
    return "GO_PRECISION_REVIEW", None


def summarize(events, n_matched, access=True, budget_ok=True):
    """events: list dict s t0 (datetime|None), file_date (date), cik. n_matched = podání se shodou."""
    with_t0 = [e for e in events if e["t0"] is not None]
    in_cal = [e for e in with_t0 if CAL0 <= e["t0"].date() <= CAL1]
    hs = holdout_start()
    dev = [e["t0"] for e in in_cal if e["t0"].date() < hs]
    hold = [e["t0"] for e in in_cal if e["t0"].date() >= hs]
    pit = [pit_ok(e["t0"], e["file_date"]) for e in with_t0]
    s = {
        "access": access, "budget_ok": budget_ok,
        "n_matched_filings": n_matched, "n_with_t0": len(with_t0), "n_in_calendar": len(in_cal),
        "earliest": min((e["t0"].date() for e in in_cal), default=None),
        "holdout_start": hs.isoformat(),
        "neff_dev": greedy_neff(dev), "neff_hold": greedy_neff(hold),
        "distinct_days_dev": len({t.date() for t in dev}), "distinct_days_hold": len({t.date() for t in hold}),
        "t0_rate": (len(with_t0) / n_matched) if n_matched else 0.0,
        "pit_rate": (sum(pit) / len(pit)) if pit else 0.0,
    }
    by_year, by_hour, by_cik = {}, {}, {}
    for e in in_cal:
        by_year[e["t0"].year] = by_year.get(e["t0"].year, 0) + 1
        by_hour[e["t0"].hour] = by_hour.get(e["t0"].hour, 0) + 1
        by_cik[e["cik"]] = by_cik.get(e["cik"], 0) + 1
    top = sorted(by_cik.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    s["by_year"] = {str(k): v for k, v in sorted(by_year.items())}
    s["by_hour_utc"] = {str(k): v for k, v in sorted(by_hour.items())}
    s["top_filers"] = top
    s["top_filer_share"] = (top[0][1] / len(in_cal)) if in_cal else 0.0
    s["verdict"], s["fail_code"] = gate(s)
    if s["earliest"] is not None:
        s["earliest"] = s["earliest"].isoformat()
    return s


# ---------------------------------------------------------------- síť (jen Actions)
def fetch(url, tries=4):
    for i in range(tries):
        time.sleep(0.13)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                body = r.read()
                SOURCES.append({"url": url, "status": r.status, "sha256": hashlib.sha256(body).hexdigest(),
                                "bytes": len(body)})
                return r.status, body
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and i < tries - 1:
                time.sleep(2 * (i + 1))
                continue
            SOURCES.append({"url": url, "status": e.code, "sha256": None, "bytes": 0})
            return e.code, b""
        except Exception as e:  # noqa: BLE001
            if i < tries - 1:
                time.sleep(2 * (i + 1))
                continue
            SOURCES.append({"url": url, "status": None, "error": repr(e)[:200], "sha256": None, "bytes": 0})
            return None, b""
    return None, b""


def fts(q, a, b, frm):
    url = E1 + "?" + urllib.parse.urlencode({"q": q, "forms": FORMS, "dateRange": "custom",
                                              "startdt": a.isoformat(), "enddt": b.isoformat(), "from": frm})
    st, body = fetch(url)
    if st != 200:
        return st, None
    return st, json.loads(body)


def months(a, b):
    cur = a.replace(day=1)
    while cur <= b:
        nxt = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
        yield max(cur, a), min(nxt - timedelta(days=1), b)
        cur = nxt


def collect_hits(q, a, b, hits, status):
    st, js = fts(q, a, b, 0)
    status.append(st)
    if js is None:
        return
    total = js.get("hits", {}).get("total", {}).get("value", 0)
    if total >= 10000 and a < b:
        mid = a + (b - a) // 2
        collect_hits(q, a, mid, hits, status)
        collect_hits(q, mid + timedelta(days=1), b, hits, status)
        return
    frm = 0
    while True:
        page = js.get("hits", {}).get("hits", [])
        for h in page:
            src = h.get("_source", {})
            hits.setdefault(h.get("_id"), src)
        frm += len(page)
        if not page or frm >= min(total, 10000):
            break
        st, js = fts(q, a, b, frm)
        status.append(st)
        if js is None:
            break


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    hits, status = {}, []
    # rozšíření o 31 dní před/po kalendáři kvůli file_date ≠ datum t₀ (podání po 17:30 ET)
    for q in QUERIES:
        for a, b in months(CAL0 - timedelta(days=31), CAL1 + timedelta(days=31)):
            collect_hits(q, a, b, hits, status)
    access = any(s == 200 for s in status)
    budget_ok = len(hits) <= BUDGET
    filings, snippets, n_doc_ok = {}, [], 0
    if access and budget_ok:
        for _id, src in sorted(hits.items()):
            adsh, name = split_id(_id)
            ciks = src.get("ciks") or []
            if not adsh or not name or not ciks:
                continue
            cik = str(int(ciks[0]))
            st, body = fetch(ARCH.format(cik=cik, nodash=adsh.replace("-", ""), name=name))
            if st != 200:
                continue
            n_doc_ok += 1
            text = html_to_text(body.decode("utf-8", "replace"))
            ms = purchase_matches(text)
            if not ms:
                continue
            f = filings.setdefault(adsh, {"adsh": adsh, "cik": cik, "filer": (src.get("display_names") or [""])[0],
                                          "form": src.get("form", ""), "file_date": src.get("file_date", ""),
                                          "n_match": 0, "max_btc": 0.0})
            f["n_match"] += len(ms)
            f["max_btc"] = max(f["max_btc"], max(q for q, _, _ in ms))
            for q, s0, s1 in ms:
                snippets.append((adsh, text[max(0, s0 - SNIP_CTX):s1 + SNIP_CTX]))
        e3_status = []
        for adsh, f in sorted(filings.items()):
            st, body = fetch(ARCH.format(cik=f["cik"], nodash=adsh.replace("-", ""), name=adsh + "-index-headers.html"))
            e3_status.append(st)
            t0 = parse_acceptance(body.decode("utf-8", "replace")) if st == 200 else None
            f["t0_utc"] = t0.isoformat() if t0 else ""
        if filings and not any(s == 200 for s in e3_status):
            access = False
    write_outputs(outdir, filings, snippets, access, budget_ok, len(hits), n_doc_ok)


def load_events(rows):
    ev = []
    for r in rows:
        ev.append({"t0": datetime.fromisoformat(r["t0_utc"]) if r["t0_utc"] else None,
                   "file_date": date.fromisoformat(r["file_date"]), "cik": r["cik"]})
    return ev


def write_outputs(outdir, filings, snippets, access, budget_ok, n_hits, n_doc_ok):
    cols = ["adsh", "cik", "filer", "form", "file_date", "t0_utc", "n_match", "max_btc"]
    rows = [{c: f.get(c, "") for c in cols} for _, f in sorted(filings.items())]
    with open(os.path.join(outdir, "events.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    rng = random.Random(SEED)
    sample = rng.sample(snippets, min(N_SNIP, len(snippets))) if snippets else []
    with open(os.path.join(outdir, "snippets.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["adsh", "snippet", "is_new_purchase(ručně)"])
        for adsh, sn in sample:
            w.writerow([adsh, sn, ""])
    s = summarize(load_events(rows), len(rows), access=access, budget_ok=budget_ok)
    s.update({"n_fts_hits": n_hits, "n_docs_fetched": n_doc_ok, "budget": BUDGET, "queries": list(QUERIES),
              "forms": FORMS, "calendar": [CAL0.isoformat(), CAL1.isoformat()]})
    with open(os.path.join(outdir, "step0.json"), "w", encoding="utf-8") as fh:
        json.dump(s, fh, ensure_ascii=False, indent=1, sort_keys=True)
    with gzip.open(os.path.join(outdir, "sources.json.gz"), "wt", encoding="utf-8") as fh:
        json.dump(SOURCES, fh)
    print(json.dumps({k: s[k] for k in ("verdict", "fail_code", "neff_dev", "neff_hold", "n_matched_filings",
                                         "earliest", "t0_rate", "pit_rate", "n_fts_hits")}, ensure_ascii=False))


# ---------------------------------------------------------------- nezávislý přepočet (jiná cesta)
def recount(outdir):
    with open(os.path.join(outdir, "step0.json"), encoding="utf-8") as fh:
        ref = json.load(fh)
    with open(os.path.join(outdir, "events.csv"), encoding="utf-8") as fh:
        rows = list(csv.reader(fh))[1:]
    n = len(rows)
    hs = date.fromisoformat(ref["holdout_start"])
    stamps = []
    for r in rows:
        if r[5]:
            stamps.append((datetime.fromisoformat(r[5]).timestamp(), r[4], r[5]))
    t0_rate = len(stamps) / n if n else 0.0
    pit_n = 0
    for _, fd, t in stamps:
        ny = datetime.fromisoformat(t).astimezone(NY).date()
        pit_n += (ny - date.fromisoformat(fd)).days <= 1
    pit_rate = pit_n / len(stamps) if stamps else 0.0
    dev, hold = [], []
    for ts, _, t in sorted(stamps):
        d = datetime.fromtimestamp(ts, timezone.utc).date()
        if CAL0 <= d <= CAL1:
            (dev if d < hs else hold).append(ts)

    def neff(xs):
        c, last = 0, -1e18
        for x in xs:
            if x - last >= WINDOW_H * 3600:
                c, last = c + 1, x
        return c
    got = {"neff_dev": neff(dev), "neff_hold": neff(hold), "n_matched_filings": n,
           "t0_rate": round(t0_rate, 9), "pit_rate": round(pit_rate, 9)}
    exp = {k: (round(ref[k], 9) if isinstance(ref[k], float) else ref[k]) for k in got}
    first = min((datetime.fromtimestamp(x, timezone.utc).date() for x in dev + hold), default=None)
    v = gate({"access": ref["access"], "budget_ok": ref["budget_ok"], "earliest": first,
              "neff_dev": got["neff_dev"], "neff_hold": got["neff_hold"], "t0_rate": t0_rate, "pit_rate": pit_rate})
    got["verdict"], exp["verdict"] = v[0], ref["verdict"]
    res = {"match": got == exp, "recount": got, "reference": exp}
    with open(os.path.join(outdir, "recount.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print("MATCH" if res["match"] else "MISMATCH", json.dumps(got, ensure_ascii=False))
    return 0 if res["match"] else 1


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[2] != "--outdir" or sys.argv[1] not in ("run", "recount"):
        sys.exit(__doc__)
    if sys.argv[1] == "run":
        run(sys.argv[3])
    else:
        sys.exit(recount(sys.argv[3]))
