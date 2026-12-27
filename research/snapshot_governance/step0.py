"""SNAPSHOT_GOVERNANCE_VALUE_ACCRUAL krok 0: jen počty událostí a pokrytí PIT polí (bez cen, bez PnL).

Spouští se v GitHub Actions: python -I research/snapshot_governance/step0.py OUT_DIR
Definice viz PROTOCOL.md (FROZEN).
"""
import collections
import concurrent.futures as cf
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.request

HUB = "https://hub.snapshot.org/graphql"
UA = "xrp-bot-v6-research/1.0 (PAPER, step0 audit)"
START = int(dt.datetime(2021, 1, 1, tzinfo=dt.timezone.utc).timestamp())
STOP = int(dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc).timestamp())
SPLIT = int(dt.datetime(2025, 1, 1, tzinfo=dt.timezone.utc).timestamp())
REGEX = re.compile(r"buyback|buy-back|burn|fee switch|revenue shar|fee shar|emission(s)? (cut|reduc)|reduce emission", re.I)
EXCLUDED_SYMBOLS = {"USDT", "USDC", "DAI", "BUSD", "ETH", "WETH", "BTC", "WBTC"}
ALLOWED_TYPES = {"single-choice", "basic"}
DEDUP_SECONDS = 7 * 86400
GATE_DEV, GATE_HOLD, GATE_PIT = 300, 75, 0.95


def gql(query, variables, tries=6):
    body = json.dumps({"query": query, "variables": variables}).encode()
    for i in range(tries):
        req = urllib.request.Request(HUB, data=body, headers={"User-Agent": UA, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                out = json.loads(r.read())
            if "errors" in out:
                raise RuntimeError(json.dumps(out["errors"])[:300])
            return out["data"]
        except (urllib.error.URLError, TimeoutError, RuntimeError, json.JSONDecodeError) as e:
            wait = 5 * (i + 1)
            print(f"gql retry {i + 1}/{tries} po chybě {str(e)[:200]}; čekám {wait}s", flush=True)
            time.sleep(wait)
    raise RuntimeError("hub nedostupný")


SCAN_Q = """query($gte:Int!,$lt:Int!){proposals(first:1000,orderBy:"end",orderDirection:asc,
 where:{state:"closed",end_gte:$gte,end_lt:$lt}){id title end}}"""

DETAIL_Q = """query($ids:[String]!){proposals(first:1000,where:{id_in:$ids}){id title created end type state
 choices scores scores_total scores_state ipfs strategies{name params} space{id verified}}}"""


def scan_titles():
    """Vrátí (matching_ids, total_scanned, pages, last_end). Kurzor end_gte, dedup id; konec jen při prázdné stránce
    nebo bez posunu (oprava běhu 51683377000: hub může vrátit < 1000 řádků i uprostřed historie)."""
    seen, matches = set(), []
    cur, pages, last = START, 0, START
    while cur < STOP:
        rows = gql(SCAN_Q, {"gte": cur, "lt": STOP})["proposals"]
        pages += 1
        if not rows:
            break
        new = 0
        for r in rows:
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            new += 1
            if REGEX.search(r.get("title") or ""):
                matches.append(r["id"])
        last = rows[-1]["end"]
        nxt = last if (new > 0 and last > cur) else last + 1
        if nxt <= cur:
            nxt = cur + 1
        cur = nxt
        if pages % 50 == 0:
            print(f"sken: stránek {pages}, návrhů {len(seen)}, shod {len(matches)}, end {dt.datetime.utcfromtimestamp(last)}", flush=True)
        time.sleep(0.8)
    return matches, len(seen), pages, last


def fetch_details(ids, batch=25):
    """Detaily po malých dávkách; při chybě dávku půlí až na 1 id (oprava: dávka 200 vracela HTTP 500).
    Id, které ani samostatně nejde načíst, se eviduje jako nenačtené (ne tiše vynechané)."""
    out, failed = [], []

    def get(chunk):
        try:
            return gql(DETAIL_Q, {"ids": chunk}, tries=3)["proposals"]
        except RuntimeError:
            if len(chunk) == 1:
                failed.append(chunk[0])
                return []
            h = len(chunk) // 2
            return get(chunk[:h]) + get(chunk[h:])

    for i in range(0, len(ids), batch):
        out += get(ids[i:i + batch])
        time.sleep(0.8)
    return out, failed


def symbol_of(p):
    syms = set()
    for s in p.get("strategies") or []:
        params = s.get("params") or {}
        v = params.get("symbol") if isinstance(params, dict) else None
        if isinstance(v, str) and v.strip():
            syms.add(v.strip().upper())
    if len(syms) != 1:
        return None
    sym = syms.pop()
    if sym in EXCLUDED_SYMBOLS or not re.fullmatch(r"[A-Z0-9]{2,12}", sym):
        return None
    return sym


def winner_first_majority(p):
    if p.get("type") not in ALLOWED_TYPES:
        return False
    tot, sc = p.get("scores_total") or 0, p.get("scores") or []
    return bool(tot) and tot > 0 and len(sc) > 0 and sc[0] / tot > 0.5


def vision_exists(sym, day):
    url = f"https://data.binance.vision/data/spot/daily/klines/{sym}USDT/1d/{sym}USDT-1d-{day}.zip"
    for i in range(4):
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status == 200
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return False
            time.sleep(3 * (i + 1))
        except (urllib.error.URLError, TimeoutError):
            time.sleep(3 * (i + 1))
    return None


def dedup(events):
    last, kept = {}, []
    for e in sorted(events, key=lambda x: (x["end"], x["id"])):
        if e["symbol"] in last and e["end"] - last[e["symbol"]] < DEDUP_SECONDS:
            continue
        last[e["symbol"]] = e["end"]
        kept.append(e)
    return kept


def pit_ok(e):
    return bool(e.get("created")) and bool(e.get("end")) and bool(e.get("ipfs")) and e["created"] < e["end"]


def verdict(n_dev, n_hold, pit_share):
    if pit_share < GATE_PIT:
        return "DATA_NO-GO"
    if n_dev < GATE_DEV or n_hold < GATE_HOLD:
        return "POWER_NO-GO"
    return "GO_FREEZE_PROTOCOL"


def main(out_dir):
    res = {"protocol": "research/snapshot_governance/PROTOCOL.md", "started_utc": dt.datetime.utcnow().isoformat() + "Z"}
    try:
        ids, scanned, pages, last_end = scan_titles()
        res.update(scanned_closed=scanned, scan_pages=pages, title_regex_matches=len(ids),
                   scan_last_end_utc=dt.datetime.utcfromtimestamp(last_end).isoformat() + "Z")
        props, failed = fetch_details(ids)
        res.update(details_fetched=len(props), details_failed=len(failed))
        win = [p for p in props if winner_first_majority(p)]
        res["first_choice_majority"] = len(win)
        cand = []
        for p in win:
            sym = symbol_of(p)
            if sym:
                cand.append({"id": p["id"], "symbol": sym, "end": p["end"], "created": p.get("created"),
                             "ipfs": p.get("ipfs"), "space": (p.get("space") or {}).get("id"),
                             "verified": bool((p.get("space") or {}).get("verified")),
                             "scores_state": p.get("scores_state"), "title": p.get("title", "")[:160]})
        res["mapped_symbol"] = len(cand)
        res["unknown_symbol"] = len(win) - len(cand)
        keys = sorted({(c["symbol"], dt.datetime.utcfromtimestamp(c["end"]).strftime("%Y-%m-%d")) for c in cand})
        with cf.ThreadPoolExecutor(8) as ex:
            exists = dict(zip(keys, ex.map(lambda k: vision_exists(*k), keys)))
        res["vision_checks"] = len(keys)
        res["vision_unreachable"] = sum(1 for v in exists.values() if v is None)
        uni = [c for c in cand if exists[(c["symbol"], dt.datetime.utcfromtimestamp(c["end"]).strftime("%Y-%m-%d"))]]
        res["in_universe"] = len(uni)
        ev = dedup(uni)
        dev = [e for e in ev if e["end"] < SPLIT]
        hold = [e for e in ev if e["end"] >= SPLIT]
        pit_share = sum(pit_ok(e) for e in ev) / len(ev) if ev else 0.0
        days = lambda xs: len({dt.datetime.utcfromtimestamp(e["end"]).date() for e in xs})
        kw = collections.Counter()
        for e in ev:
            m = REGEX.search(e["title"])
            kw[m.group(0).lower() if m else "?"] += 1
        res.update(
            n_eff_dev=len(dev), n_eff_holdout=len(hold), distinct_days_dev=days(dev), distinct_days_holdout=days(hold),
            pit_fields_share=round(pit_share, 4), verified_share=round(sum(e["verified"] for e in ev) / len(ev), 4) if ev else 0.0,
            scores_final_share=round(sum(e["scores_state"] == "final" for e in ev) / len(ev), 4) if ev else 0.0,
            top_symbols=collections.Counter(e["symbol"] for e in ev).most_common(10),
            by_keyword=kw.most_common(), events_by_year=sorted(collections.Counter(
                dt.datetime.utcfromtimestamp(e["end"]).year for e in ev).items()),
            verdict=verdict(len(dev), len(hold), pit_share)
            if res["vision_unreachable"] == 0 and len(failed) <= 0.05 * max(len(ids), 1) else "BLOCKER_ACCESS",
        )
        with open(f"{out_dir}/events.csv", "w") as f:
            f.write("id,symbol,end_utc,created_utc,ipfs,space,verified,split,title\n")
            for e in ev:
                t = e["title"].replace('"', "'")
                f.write(f'{e["id"]},{e["symbol"]},{dt.datetime.utcfromtimestamp(e["end"]).isoformat()}Z,'
                        f'{dt.datetime.utcfromtimestamp(e["created"]).isoformat() + "Z" if e["created"] else ""},'
                        f'{e["ipfs"] or ""},{e["space"]},{int(e["verified"])},{"dev" if e["end"] < SPLIT else "holdout"},"{t}"\n')
    except Exception as e:  # noqa: BLE001 — výsledek musí vzniknout vždy
        res.update(verdict="BLOCKER_ACCESS", error=str(e)[:500])
    res["finished_utc"] = dt.datetime.utcnow().isoformat() + "Z"
    with open(f"{out_dir}/step0_result.json", "w") as f:
        json.dump(res, f, indent=1, ensure_ascii=False)
    print(json.dumps(res, ensure_ascii=False)[:3000])


if __name__ == "__main__":
    main(sys.argv[1])
