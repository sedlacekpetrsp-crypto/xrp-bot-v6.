"""H-B TOKEN_UNLOCK_PRE_DRIFT — krok 0: datová brána B1–B3 (PROTOCOL.md, FROZEN 4fb90de). Jen GitHub Actions.

Použití: python -I research/token_unlock_step0/fetch_step0.py run
Čte jen veřejné zdroje bez klíčů: S1 DefiLlama emissions (+ /protocols a /v2/chains jen pro mapování ticker),
S2 Wayback CDX + snímky, S3 Binance Vision S3 výpis + zip/CHECKSUM (zip se NErozbaluje ⇒ žádné ceny, žádné PnL).
Výstupy run/: events.csv, pit_sample.csv, s3_coverage.csv, source.json (SHA-256 odpovědí), verdict.json.
Technická chyba (neznámé schéma S1, 0 událostí z parseru) ⇒ výjimka, NE verdikt.
"""
import csv
import hashlib
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

D_FIRST, D_LAST = "2021-01-01", "2026-11-30"   # PROTOCOL §Definice
RECENT_FROM = "2025-01-01"                      # B1 druhá podmínka
MIN_PCT = 2.0                                   # ≥ 2 % oběžné zásoby
DEDUP_DAYS = 30
B1_TOTAL, B1_RECENT = 60, 20
B2_N, B2_SEED, B2_MIN = 30, 20261214, 0.80
B3_MIN = 0.95
PRE_DAYS, POST_DAYS = 8, 2                      # D−8 … D+2
PIT_LAG_DAYS = 7                                # snímek < D−7 00:00Z (vstup = open D−7; DODATEK 1b)
DATE_TOL_DAYS, SIZE_TOL = 1, 0.25

LLAMA = "https://api.llama.fi"
S3_LIST = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?delimiter=/&prefix={p}"
S3_KLINES = "data/futures/um/monthly/klines/"
VISION = "https://data.binance.vision/"
TRACKERS = ("token.unlocks.app/{s}", "tokenomist.ai/{s}", "cryptorank.io/price/{s}/vesting",
            "defillama.com/unlocks/{s}")
UA = {"User-Agent": "xrp-bot-v6-research-step0 (PAPER, public data)"}

SOURCES = []


# ---------------------------------------------------------------- síť (jen Actions)
def _fetch(url, tries=4, timeout=60, record=True):
    """(blob, konečná URL po přesměrování); 404 ⇒ (None, None)."""
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                blob = r.read()
                final = r.geturl()
            if record:
                SOURCES.append({"url": url, "final_url": final, "sha256": hashlib.sha256(blob).hexdigest(),
                                "bytes": len(blob)})
            return blob, final
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None, None
            if i == tries - 1:
                raise RuntimeError(f"{url}: HTTP {e.code}") from e
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise RuntimeError(f"{url}: {e}") from e
        time.sleep(3 * (i + 1))


def _get(url, tries=4, timeout=60, record=True):
    return _fetch(url, tries, timeout, record)[0]


def _json(url):
    blob = _get(url)
    if blob is None:
        return None
    obj = json.loads(blob)
    if isinstance(obj, dict) and isinstance(obj.get("body"), str):   # /emission/{p} vrací {"body": "<json>"}
        obj = json.loads(obj["body"])
    return obj


# ---------------------------------------------------------------- čisté funkce (testované offline)
def day(ts):
    ts = float(ts)
    if ts > 1e11:
        ts /= 1000.0
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def dshift(d, n):
    return (datetime.strptime(d, "%Y-%m-%d") + timedelta(days=n)).strftime("%Y-%m-%d")


def months_between(a, b):
    y, m = int(a[:4]), int(a[5:7])
    out = []
    while (y, m) <= (int(b[:4]), int(b[5:7])):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _num(x):
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, list):
        return float(sum(_num(v) for v in x))
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def schedule_series(emission):
    """Kumulativní odemčení po sekcích: [[(ts_s, unlocked)], ...] z documentedData, jinak rawData."""
    for key in ("documentedData", "rawData"):
        blk = emission.get(key) if isinstance(emission, dict) else None
        data = blk.get("data") if isinstance(blk, dict) else None
        if isinstance(data, list) and data:
            series = []
            for sec in data:
                pts = sec.get("data") if isinstance(sec, dict) else None
                if not isinstance(pts, list):
                    continue
                s = []
                for p in pts:
                    if isinstance(p, dict) and "timestamp" in p and "unlocked" in p:
                        ts = float(p["timestamp"])
                        s.append((ts / 1000.0 if ts > 1e11 else ts, _num(p["unlocked"])))
                if s:
                    series.append(sorted(s))
            if series:
                return series
    return []


def circulating_before(series, d):
    """Σ kumulativního odemčení sekcí k poslednímu bodu < 00:00Z dne D (proxy oběžné zásoby dle S1)."""
    t = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
    tot = 0.0
    for s in series:
        last = None
        for ts, u in s:
            if ts < t:
                last = u
            else:
                break
        if last is not None:
            tot += last
    return tot


def extract_events(emission):
    """Jednorázové/cliff události z metadata.events: [(D, tokens)]. Lineární (unlockType != cliff) vyřazeny."""
    meta = emission.get("metadata") if isinstance(emission, dict) else None
    evs = meta.get("events") if isinstance(meta, dict) else None
    out = []
    for e in evs or []:
        if not isinstance(e, dict) or "timestamp" not in e:
            continue
        ut = str(e.get("unlockType", "cliff")).lower()
        if ut != "cliff":
            continue
        tok = _num(e.get("noOfTokens", 0))
        if tok > 0:
            out.append((day(e["timestamp"]), tok))
    agg = {}
    for d, tok in out:                       # více cliffů téhož dne = jedna událost
        agg[d] = agg.get(d, 0.0) + tok
    return sorted(agg.items())


def select_events(token, raw_events, series):
    """Filtr definice: okno D, ≥ 2 % oběžné k D, dedup 30 dní (první)."""
    out, last = [], None
    for d, tok in raw_events:
        if not (D_FIRST <= d <= D_LAST):
            continue
        circ = circulating_before(series, d)
        if circ <= 0:
            continue
        pct = 100.0 * tok / circ
        if pct < MIN_PCT:
            continue
        if last is not None and (datetime.strptime(d, "%Y-%m-%d") - datetime.strptime(last, "%Y-%m-%d")).days < DEDUP_DAYS:
            continue
        out.append({"token": token, "D": d, "tokens": tok, "circ": circ, "pct": round(pct, 4)})
        last = d
    return out


def perp_candidates(sym):
    s = re.sub(r"[^A-Z0-9]", "", str(sym).upper())
    return [f"{s}USDT", f"1000{s}USDT"] if s else []


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def date_tokens(d):
    """Textové podoby data D (± DATE_TOL_DAYS) hledané ve snímku."""
    toks = set()
    for k in range(-DATE_TOL_DAYS, DATE_TOL_DAYS + 1):
        x = datetime.strptime(dshift(d, k), "%Y-%m-%d")
        mon = MONTHS[x.month - 1]
        full = x.strftime("%B").lower()
        toks |= {x.strftime("%Y-%m-%d"), x.strftime("%d/%m/%Y"), x.strftime("%m/%d/%Y"),
                 f"{mon} {x.day}, {x.year}", f"{mon} {x.day:02d}, {x.year}", f"{x.day} {mon} {x.year}",
                 f"{full} {x.day}, {x.year}", f"{x.day} {full} {x.year}", f"{x.day:02d} {mon} {x.year}"}
        t0 = int(x.replace(tzinfo=timezone.utc).timestamp())
        toks.add(("TS", t0))
    return toks


NUM_RE = re.compile(r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*([kKmMbB]|million|billion)?")
PCT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*%")
MULT = {"k": 1e3, "m": 1e6, "b": 1e9, "million": 1e6, "billion": 1e9}


def numbers_in(text):
    out = []
    for m in NUM_RE.finditer(text):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        suf = (m.group(2) or "").lower()
        out.append(v * MULT.get(suf, 1.0))
    return out


MON_RE = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DATE_PATTERNS = [
    ("ymd", re.compile(r"(?<![0-9])(\d{4})-(\d{1,2})-(\d{1,2})(?![0-9])")),
    ("slash", re.compile(r"(?<![0-9])(\d{1,2})/(\d{1,2})/(\d{4})(?![0-9])")),
    ("mdy", re.compile(r"\b" + MON_RE + r"\s+(\d{1,2}),?\s+(\d{4})(?![0-9])")),
    ("dmy", re.compile(r"(?<![0-9])(\d{1,2})\s+" + MON_RE + r",?\s+(\d{4})(?![0-9])")),
    ("unix", re.compile(r"(?<![0-9])(\d{13}|\d{10})(?![0-9])")),
]
UNIX_MIN, UNIX_MAX = 1420070400, 1924992000     # 2015-01-01 … 2031-01-01 (jinak číslo není datum)
SEG_SPLIT = re.compile(r"[\r\n{}\[\]]|<\s*/?\s*(?:tr|li|br|p|table|tbody|thead|ul|ol|h[1-6])\b[^>]*>", re.I)


def _mk(y, m, dd):
    try:
        return datetime(int(y), int(m), int(dd)).strftime("%Y-%m-%d")
    except ValueError:
        return None


def date_occurrences(seg):
    """Každý výskyt data v segmentu ⇒ množina možných výkladů (d/m vs m/d); nevalidní výklady pryč."""
    low, out = seg.lower(), []
    for kind, rx in DATE_PATTERNS:
        for m in rx.finditer(low):
            g = m.groups()
            if kind == "ymd":
                c = {_mk(g[0], g[1], g[2])}
            elif kind == "slash":
                c = {_mk(g[2], g[1], g[0]), _mk(g[2], g[0], g[1])}
            elif kind == "mdy":
                c = {_mk(g[2], MONTHS.index(g[0]) + 1, g[1])}
            elif kind == "dmy":
                c = {_mk(g[2], MONTHS.index(g[1]) + 1, g[0])}
            else:
                t = int(g[0]) // (1000 if len(g[0]) == 13 else 1)
                c = {datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")} if UNIX_MIN <= t < UNIX_MAX else set()
            c.discard(None)
            if c:
                out.append(c)
    return out


def segments(text):
    """Kandidátní záznamy jedné události (řádek, <tr>, <li>, JSON objekt …). Delší celek se NEslučuje."""
    return [s for s in SEG_SPLIT.split(text) if s and s.strip()]


def _segment_matches(seg, d, tokens, pct):
    low = seg.lower()
    date_ok = False
    for t in date_tokens(d):
        if isinstance(t, tuple):
            for unit in (1, 1000):
                for s in range(-86400, 86401, 86400):
                    if re.search(r"(?<![0-9])%d(?![0-9])" % ((t[1] + s) * unit), low):
                        date_ok = True
        elif re.search(r"(?<![0-9])" + re.escape(t) + r"(?![0-9])", low):   # „1 jun“ ≠ „11 jun“
            date_ok = True
    if not date_ok:
        return False
    ok_days = {dshift(d, k) for k in range(-DATE_TOL_DAYS, DATE_TOL_DAYS + 1)}
    if any(not (occ & ok_days) for occ in date_occurrences(seg)):
        return False                                  # jiné datum v témže záznamu ⇒ nejednoznačné (DODATEK 1b)
    for v in numbers_in(seg):
        if 1900 <= v <= 2100 and v == int(v):
            continue                                  # roky nejsou velikost (fail closed proti falešné shodě)
        if tokens > 0 and abs(v - tokens) <= SIZE_TOL * tokens:
            return True
    if pct > 0:                                       # % oběžné jen s explicitním znakem %
        for m in PCT_RE.finditer(seg):
            v = float(m.group(1))
            if abs(v - pct) <= SIZE_TOL * pct:
                return True
    return False


def snapshot_matches(text, d, tokens, pct):
    """Shoda snímku: JEDEN záznam události obsahuje datum D ± 1 den, žádné jiné datum, A velikost ± 25 %.
    Datum a velikost z různých záznamů se nespojují (DODATEK 1b, Dot 2026-12-20)."""
    return any(_segment_matches(seg, d, tokens, pct) for seg in segments(text))


def pit_cutoff(d):
    """Poslední přípustný čas snímku: přísně před vstupem open D−7 00:00Z ⇒ D−8 23:59:59Z (CDX `to`)."""
    return dshift(d, -(PIT_LAG_DAYS + 1)).replace("-", "") + "235959"


WB_TS = re.compile(r"/web/(\d{14})(?:[a-z]{2}_)?/")


def snapshot_ts_ok(final_url, d):
    """Skutečný čas snímku z KONEČNÉ URL (po přesměrování Wayback) musí být ≤ pit_cutoff(d); jinak/nečitelné ⇒ ne."""
    m = WB_TS.search(final_url or "")
    return bool(m) and m.group(1) <= pit_cutoff(d)


def gate(events, pit_rows, cov_rows):
    b1_total = len(events)
    b1_recent = sum(1 for e in events if e["D"] >= RECENT_FROM)
    b1 = b1_total >= B1_TOTAL and b1_recent >= B1_RECENT
    n2 = len(pit_rows)
    k2 = sum(1 for r in pit_rows if r["match"])
    b2_frac = k2 / n2 if n2 else 0.0
    b2 = n2 > 0 and b2_frac >= B2_MIN
    n3 = len(cov_rows)
    k3 = sum(1 for r in cov_rows if r["complete"])
    b3_frac = k3 / n3 if n3 else 0.0
    b3 = n3 > 0 and b3_frac >= B3_MIN
    if not (b1 and b3):
        verdict = "NO-GO (data)"
    elif not b2:
        verdict = "INCONCLUSIVE (PIT)"
    else:
        verdict = "GO"
    return {"B1": {"total": b1_total, "recent": b1_recent, "pass": b1},
            "B2": {"n": n2, "match": k2, "frac": round(b2_frac, 4), "pass": b2},
            "B3": {"n": n3, "complete": k3, "frac": round(b3_frac, 4), "pass": b3},
            "verdict": verdict}


def sample(events, n=B2_N, seed=B2_SEED):
    if len(events) <= n:
        return list(events)
    idx = sorted(random.Random(seed).sample(range(len(events)), n))
    return [events[i] for i in idx]


# ---------------------------------------------------------------- síťové kroky
def s3_list(prefix):
    keys, prefixes, marker = [], [], ""
    while True:
        url = S3_LIST.format(p=urllib.parse.quote(prefix)) + (f"&marker={urllib.parse.quote(marker)}" if marker else "")
        xml = _get(url, record=False).decode()
        keys += re.findall(r"<Key>([^<]+)</Key>", xml)
        prefixes += re.findall(r"<Prefix>([^<]+)</Prefix>", xml)[1:]   # 1. = dotazovaný prefix
        if "<IsTruncated>true</IsTruncated>" not in xml:
            return keys, prefixes
        nm = re.findall(r"<NextMarker>([^<]+)</NextMarker>", xml)
        marker = nm[0] if nm else (keys[-1] if keys else prefixes[-1])


def ticker_map():
    m = {}
    for p in _json(f"{LLAMA}/protocols") or []:
        sym = p.get("symbol")
        if sym and sym != "-":
            for k in (p.get("name"), p.get("slug"), p.get("gecko_id")):
                if k:
                    m.setdefault(str(k).lower(), sym)
    for c in _json(f"{LLAMA}/v2/chains") or []:
        sym = c.get("tokenSymbol")
        if sym:
            for k in (c.get("name"), c.get("gecko_id")):
                if k:
                    m.setdefault(str(k).lower(), sym)
    return m


def run(out="run"):
    os.makedirs(out, exist_ok=True)
    lst = _json(f"{LLAMA}/emissions")
    if not isinstance(lst, list) or not lst:
        raise RuntimeError("S1 /emissions: neočekávané schéma nebo prázdné")
    tmap = ticker_map()
    _, perp_pref = s3_list(S3_KLINES)
    perps = {x.rstrip("/").split("/")[-1] for x in perp_pref}
    if not perps:
        raise RuntimeError("S3 výpis USDT-M klines prázdný")
    diag = {"protocols": len(lst), "no_symbol": 0, "no_perp": 0, "no_schedule": 0, "raw_cliffs": 0, "fetch_fail": 0}
    events = []
    for it in lst:
        name = str(it.get("name") or "")
        slug = name.lower().replace(" ", "-")
        gecko = str(it.get("token") or "").split(":")[-1].lower() if str(it.get("token") or "").startswith("coingecko:") else str(it.get("gecko_id") or "").lower()
        sym = it.get("symbol") or tmap.get(name.lower()) or tmap.get(slug) or (tmap.get(gecko) if gecko else None)
        if not sym:
            diag["no_symbol"] += 1
            continue
        perp = next((c for c in perp_candidates(sym) if c in perps), None)
        if not perp:
            diag["no_perp"] += 1
            continue
        try:
            em = _json(f"{LLAMA}/emission/{urllib.parse.quote(slug)}")
        except RuntimeError:
            em = None
        if not isinstance(em, dict):
            diag["fetch_fail"] += 1
            continue
        series = schedule_series(em)
        raw = extract_events(em)
        diag["raw_cliffs"] += len(raw)
        if not series:
            diag["no_schedule"] += 1
            continue
        for e in select_events(name, raw, series):
            e.update({"symbol": sym, "perp": perp, "slug": slug, "gecko": gecko})
            events.append(e)
        time.sleep(0.2)
    print("S1 diag", json.dumps(diag), "events", len(events), flush=True)
    if diag["raw_cliffs"] == 0:
        raise RuntimeError("S1: parser nenašel žádné cliff události ⇒ technická chyba schématu, ne verdikt")
    events.sort(key=lambda e: (e["D"], e["perp"]))

    # S3 úplnost (B3): měsíce D−8 … D+2, zip + CHECKSUM (zip se nerozbaluje)
    listing, cov = {}, []
    for e in events:
        need = months_between(dshift(e["D"], -PRE_DAYS), dshift(e["D"], POST_DAYS))
        if e["perp"] not in listing:
            keys, _ = s3_list(f"{S3_KLINES}{e['perp']}/1d/")
            listing[e["perp"]] = set(keys)
        ok, missing = True, []
        for ym in need:
            key = f"{S3_KLINES}{e['perp']}/1d/{e['perp']}-1d-{ym}.zip"
            if key not in listing[e["perp"]] or key + ".CHECKSUM" not in listing[e["perp"]]:
                ok = False
                missing.append(ym)
                continue
            blob = _get(VISION + key)
            chk = _get(VISION + key + ".CHECKSUM")
            if blob is None or chk is None or hashlib.sha256(blob).hexdigest() != chk.decode().split()[0].strip().lower():
                ok = False
                missing.append(ym + "!chk")
        cov.append({"perp": e["perp"], "D": e["D"], "months": "|".join(need), "complete": ok, "missing": "|".join(missing)})

    # B2 PIT: vzorek 30 (seed), Wayback snímek < D−7 00:00Z (konečná URL) se shodou data a velikosti v JEDNOM záznamu
    pit = []
    for e in sample(events):
        cutoff = pit_cutoff(e["D"])
        slugs = [s for s in dict.fromkeys([e["slug"], e["gecko"], e["symbol"].lower()]) if s]
        best = {"token": e["token"], "D": e["D"], "url": "", "ts": "", "match": False, "checked": 0}
        for tpl in TRACKERS:
            for s in slugs:
                target = tpl.format(s=s)
                cdx = f"https://web.archive.org/cdx/search/cdx?url={urllib.parse.quote(target)}&to={cutoff}&output=json&filter=statuscode:200&limit=-3"
                try:
                    rows = _json(cdx) or []
                except (RuntimeError, ValueError):
                    rows = []
                for r in rows[1:][::-1]:
                    ts, orig = r[1], r[2]
                    try:
                        blob, final = _fetch(f"https://web.archive.org/web/{ts}id_/{orig}")
                    except RuntimeError:
                        blob, final = None, None
                    time.sleep(1.0)
                    if blob is None or not snapshot_ts_ok(final, e["D"]):
                        continue                      # přesměrování na pozdější snímek ⇒ neshoda (fail closed)
                    ts = WB_TS.search(final).group(1)
                    best["checked"] += 1
                    if snapshot_matches(blob.decode("utf-8", "replace"), e["D"], e["tokens"], e["pct"]):
                        best.update({"url": orig, "ts": ts, "match": True})
                        break
                if best["match"]:
                    break
            if best["match"]:
                break
        pit.append(best)

    g = gate(events, pit, cov)
    _csv(f"{out}/events.csv", events, ["token", "symbol", "perp", "D", "tokens", "circ", "pct", "slug", "gecko"])
    _csv(f"{out}/pit_sample.csv", pit, ["token", "D", "url", "ts", "match", "checked"])
    _csv(f"{out}/s3_coverage.csv", cov, ["perp", "D", "months", "complete", "missing"])
    with open(f"{out}/source.json", "w") as f:
        json.dump({"fetched_at": datetime.now(timezone.utc).isoformat(), "diag": diag, "responses": SOURCES}, f, indent=1)
    with open(f"{out}/verdict.json", "w") as f:
        json.dump(g, f, indent=1)
    # kompaktní výpis do logu (artefakty Actions nejsou ze shellu autopilota dostupné)
    print("VERDICT", json.dumps(g), flush=True)
    for name in ("events.csv", "pit_sample.csv", "s3_coverage.csv"):
        txt = open(f"{out}/{name}").read()
        print(f"=== {name} sha256={hashlib.sha256(txt.encode()).hexdigest()} lines={txt.count(chr(10))}")
        print(txt, flush=True)
    return g


def _csv(path, rows, cols):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        sys.exit("použití: fetch_step0.py run")
    run()
