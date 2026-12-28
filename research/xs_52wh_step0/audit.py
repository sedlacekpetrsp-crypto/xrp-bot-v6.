"""XS_52W_HIGH_FRESH_BREAKOUT_3D — krok 0 (datový / survivorship / power / překryvový audit). Výhradně PAPER, N +0, bez výnosů.

Implementuje ZMRAZENÝ research/xs_52wh_step0/PROTOCOL_STEP0.md. Síť, PIT univerzum, parsování 1d, perp_ok, daily_features a
survivorship jsou importované beze změny z research/xs_rskew_step0/audit.py (FROZEN a5d030fa) a research/new3_cadence_step0/audit.py.
Použití (jen GitHub Actions): python -I research/xs_52wh_step0/audit.py run|recount --outdir DIR
"""
import concurrent.futures as cf
import csv
import gzip
import hashlib
import json
import math
import os
import sys
from collections import deque
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.new3_cadence_step0 import audit as A  # noqa: E402  (beze změny)
from research.xs_rskew_step0 import audit as R      # noqa: E402  (beze změny)

D0, D1 = A.D0, A.D1                       # formační dny 2020-01-01 … 2026-11-30
SPOT_FIRST, M_LAST = "2018-11", A.M_LAST  # spot 1d o 12 měsíců dřív (roční okno)
TOP, MIN_VALID, LEG = 20, 16, 5
LOOK, MIN_PRESENT, FRESH, HOLD, MOM = 365, 330, 30, 3, 56
GATE_DEV, GATE_HOLD, GATE_SHARE, GATE_SDEL = 300, 75, 0.5, 5
CONTROLS = ("ret56", "ret1d", "av")
COLS = ["D", "seg", "rank", "sym", "valid", "raw", "fresh", "ret56", "ret1d", "av"]
segment = A.segment


# ---------------------------------------------------------------- signál (offline, testované)
def raw_series(closes, d_from, d_to):
    """{D: raw} pro D ∈ [d_from, d_to]: C(D−1) > max C(D−366 … D−2) při platné historii (první den ≤ D−366,
    ≥ 330 přítomných closů v okně), jinak False. Klouzavé maximum přes monotónní frontu (jen přítomné dny)."""
    if not closes:
        return {d_from + timedelta(days=i): False for i in range((d_to - d_from).days + 1)}
    first = min(closes)
    out, dq, present = {}, deque(), deque()
    start = d_from - timedelta(days=LOOK + 1)        # první den, který může vstoupit do okna pro d_from
    nxt = start                                      # další den k přidání do okna (okno končí D−2)
    d = d_from
    while d <= d_to:
        lo, hi = d - timedelta(days=LOOK + 1), d - timedelta(days=2)
        while nxt <= hi:
            c = closes.get(nxt)
            if c is not None:
                while dq and dq[-1][1] <= c:
                    dq.pop()
                dq.append((nxt, c))
                present.append(nxt)
            nxt += timedelta(days=1)
        while dq and dq[0][0] < lo:
            dq.popleft()
        while present and present[0] < lo:
            present.popleft()
        last = closes.get(d - timedelta(days=1))
        ok = first <= lo and len(present) >= MIN_PRESENT and last is not None and dq
        out[d] = bool(ok and last > dq[0][1])
        d += timedelta(days=1)
    return out


def fresh_of(raw, d):
    """fresh(D) = raw(D) ∧ ¬raw(D−k) pro k = 1 … 30 (chybějící den = False)."""
    return raw.get(d, False) and not any(raw.get(d - timedelta(days=k), False) for k in range(1, FRESH + 1))


def hist_ok(closes, d):
    lo, hi = d - timedelta(days=LOOK + 1), d - timedelta(days=2)
    if not closes or min(closes) > lo:
        return False
    n = sum(1 for k in range(2, LOOK + 2) if (d - timedelta(days=k)) in closes)
    return n >= MIN_PRESENT and hi >= lo


def ret56(closes, d):
    a, b = closes.get(d - timedelta(days=1)), closes.get(d - timedelta(days=MOM + 1))
    return math.log(a / b) if a and b and a > 0 and b > 0 else None


def day_status(n_univ, n_valid):
    if n_univ < TOP:
        return "univ_lt20"
    if n_valid < MIN_VALID:
        return "incomplete"
    return "valid"


def blocks(event_days):
    """Počet nepřekrývajících se 3denních bloků (chronologicky, greedy)."""
    n, nxt = 0, None
    for d in sorted(event_days):
        if nxt is None or d >= nxt:
            n += 1
            nxt = d + timedelta(days=HOLD)
    return n


def in_top(rows, sym, key):
    """Je člen mezi 5 nejvyššími hodnotami `key` (remíza na 5. místě ⇒ ano)? None = kontrola nedostupná."""
    vals = [r[key] for r in rows if r[key] is not None]
    me = next(r[key] for r in rows if r["sym"] == sym)
    if me is None or len(vals) < LEG:
        return None
    fifth = sorted(vals, reverse=True)[LEG - 1]
    return me >= fifth


def pct(rows, sym, key):
    vals = [r[key] for r in rows if r[key] is not None]
    me = next(r[key] for r in rows if r["sym"] == sym)
    if me is None or len(vals) < 2:
        return None
    return sum(v < me for v in vals) / (len(vals) - 1)


# ---------------------------------------------------------------- analýza
def group(panel):
    by = {}
    for r in panel:
        by.setdefault(r["D"], []).append(r)
    status, vdays = {}, {}
    for d, rows in by.items():
        ok = [r for r in rows if r["valid"]]
        status[d] = day_status(len(rows), len(ok))
        if status[d] == "valid":
            vdays[d] = ok
    return status, vdays


def analyze(panel, surv):
    status, vdays = group(panel)
    res = {"segments": {}, "overlap_share": {}, "overlap_share_dev": {}, "overlap_n": {}, "pct_mean": {}}
    for seg in ("dev", "hold"):
        sd = {d: s for d, s in status.items() if segment(d) == seg}
        cnt = {}
        for s in sd.values():
            cnt[s] = cnt.get(s, 0) + 1
        vd = {d: rows for d, rows in vdays.items() if segment(d) == seg}
        ev = {d: [r for r in rows if r["fresh"]] for d, rows in vd.items()}
        ev = {d: e for d, e in ev.items() if e}
        res["segments"][seg] = {"days": len(sd), "status": cnt, "eligible_days": len(vd), "event_days": len(ev),
                                "events": sum(len(e) for e in ev.values()), "neff": blocks(ev),
                                "mean_members_eligible": (sum(len(r) for r in vd.values()) / len(vd)) if vd else None}
    for key in CONTROLS:
        hits, dev_hits, ps = [], [], []
        for d, rows in sorted(vdays.items()):
            for r in rows:
                if not r["fresh"]:
                    continue
                t = in_top(rows, r["sym"], key)
                if t is not None:
                    hits.append(t)
                    if segment(d) == "dev":
                        dev_hits.append(t)
                p = pct(rows, r["sym"], key)
                if p is not None:
                    ps.append(p)
        res["overlap_share"][key] = sum(hits) / len(hits) if hits else None
        res["overlap_share_dev"][key] = sum(dev_hits) / len(dev_hits) if dev_hits else None
        res["overlap_n"][key] = len(hits)
        res["pct_mean"][key] = sum(ps) / len(ps) if ps else None
    dead = set(surv["dead"])
    md = [r for r in panel if r["sym"] in dead]
    surv = dict(surv)
    surv["member_days_dead"] = len(md)
    surv["member_days_dead_valid"] = sum(r["valid"] for r in md)
    surv["events_dead"] = sum(1 for d, rows in vdays.items() for r in rows if r["fresh"] and r["sym"] in dead)
    surv["member_days_total"] = len(panel)
    res["survivorship"] = surv
    res["gate"] = gate(res)
    return res


def gate(res):
    dev, hold, sh = res["segments"]["dev"]["neff"], res["segments"]["hold"]["neff"], res["overlap_share"]
    checks = {"s_del>=5": res["survivorship"]["s_del"] >= GATE_SDEL,
              "neff_dev>=300": dev >= GATE_DEV, "neff_hold>=75": hold >= GATE_HOLD}
    for k in CONTROLS:
        checks[f"share_top5_{k}<0.5"] = sh[k] is not None and sh[k] < GATE_SHARE
    if not checks["s_del>=5"]:
        verdict = "BLOCKER_SURVIVORSHIP"
    elif not (checks["neff_dev>=300"] and checks["neff_hold>=75"]):
        verdict = "POWER_NO-GO"
    elif not all(checks[f"share_top5_{k}<0.5"] for k in CONTROLS):
        verdict = "OVERLAP_NO-GO"
    else:
        verdict = "GO_FREEZE_PROTOCOL"
    return {"checks": checks, "verdict": verdict}


# ---------------------------------------------------------------- nezávislý přepočet (jiná cesta: bez group/blocks/in_top)
def recount(panel):
    days = {}
    for r in panel:
        days.setdefault(r["D"], []).append(r)
    res = {}
    elig = {}
    for d in sorted(days):
        rows = days[d]
        ok = [r for r in rows if r["valid"]]
        if len(rows) >= TOP and len(ok) >= MIN_VALID:
            elig[d] = ok
    for seg in ("dev", "hold"):
        ed = [d for d in sorted(elig) if segment(d) == seg]
        evd = [d for d in ed if any(r["fresh"] for r in elig[d])]
        n, busy_until = 0, date.min
        for d in evd:
            if (d - busy_until).days >= 0:
                n += 1
                busy_until = d + timedelta(days=HOLD)
        res[seg] = {"eligible_days": len(ed), "event_days": len(evd),
                    "events": sum(sum(1 for r in elig[d] if r["fresh"]) for d in evd), "neff": n}
    for key in CONTROLS:
        num = den = 0
        for d in sorted(elig):
            rows = elig[d]
            avail = sorted((r[key] for r in rows if r[key] is not None), reverse=True)
            if len(avail) < LEG:
                continue
            for r in rows:
                if r["fresh"] and r[key] is not None:
                    den += 1
                    num += 1 if sum(1 for v in avail if v > r[key]) < LEG else 0
        res[f"share_{key}"] = num / den if den else None
    return res


# ---------------------------------------------------------------- I/O panelu
def write_panel(path, panel):
    with gzip.open(path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for r in panel:
            w.writerow([r["D"].isoformat(), segment(r["D"]), r["rank"], r["sym"], int(r["valid"]), int(r["raw"]),
                        int(r["fresh"])] + ["" if r.get(k) is None else repr(r[k]) for k in COLS[7:]])


def read_panel(path):
    out = []
    with gzip.open(path, "rt", newline="") as f:
        for row in csv.DictReader(f):
            r = {"D": date.fromisoformat(row["D"]), "rank": int(row["rank"]), "sym": row["sym"],
                 "valid": row["valid"] == "1", "raw": row["raw"] == "1", "fresh": row["fresh"] == "1"}
            for k in COLS[7:]:
                r[k] = float(row[k]) if row[k] != "" else None
            out.append(r)
    return out


# ---------------------------------------------------------------- běh v Actions
def _fetch_spot(sym):
    mk = A.month_keys(A.SPOT, sym, "1d")
    daily, srcs = {}, []
    for m in A._months(SPOT_FIRST, M_LAST):
        if m in mk:
            text, src = A.fetch_zip(mk[m])
            daily.update(R.parse_1d(text))
            srcs.append(src)
    return sym, daily, srcs


def build_member(d, rank, s, spot, closes, raw, perp1d, perps):
    ok = (hist_ok(closes, d) and (d - timedelta(days=1)) in closes and (d - timedelta(days=MOM + 1)) in closes
          and R.perp_ok(perp1d, perps, d))
    f = R.daily_features(spot, d)
    r = {"D": d, "rank": rank, "sym": s, "valid": ok, "raw": bool(ok and raw.get(d, False)),
         "fresh": bool(ok and fresh_of(raw, d))}
    r["ret56"] = ret56(closes, d) if ok else None
    r["ret1d"] = f["ret1d"] if ok else None
    r["av"] = f["av"] if ok else None
    return r


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    t0 = datetime.now(timezone.utc).isoformat()
    sp, _ = A.s3_list(A.SPOT)
    up, _ = A.s3_list(A.UM)
    spot_all = sorted(p[len(A.SPOT):].strip("/") for p in sp)
    perps = {p[len(A.UM):].strip("/") for p in up}
    perp_of = {s: A.perp_for(s, perps) for s in spot_all if A.eligible_spot(s)}
    perp_of = {s: p for s, p in perp_of.items() if p}
    print(f"spot {len(spot_all)}, perps {len(perps)}, kandidáti {len(perp_of)}", flush=True)
    sources = {"started": t0, "spot_listing_sha256": hashlib.sha256("\n".join(spot_all).encode()).hexdigest(),
               "um_listing_sha256": hashlib.sha256("\n".join(sorted(perps)).encode()).hexdigest(),
               "spot_listing_count": len(spot_all), "um_listing_count": len(perps),
               "perp_of": {k: list(v) for k, v in perp_of.items()}, "files": []}
    perp1d = {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for perp, daily, srcs in ex.map(R._fetch_1d, [(A.UM, p) for p in sorted({p for ps in perp_of.values() for p in ps})]):
            sources["files"] += srcs
            perp1d[perp] = daily
    spot1d = {}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for sym, daily, srcs in ex.map(_fetch_spot, sorted(perp_of)):
            sources["files"] += srcs
            if daily:
                spot1d[sym] = daily
    print(f"perp 1d {len(perp1d)}, spot 1d {len(spot1d)}, souborů {len(sources['files'])}", flush=True)
    univ, ever = {}, set()
    d = D0
    while d <= D1:
        univ[d] = R.universe_pit(spot1d, perp1d, perp_of, d)
        ever |= set(univ[d])
        d += timedelta(days=1)
    panel = []
    for s in sorted(ever):
        closes = {k: v[2] for k, v in spot1d[s].items() if v[2] > 0}
        raw = raw_series(closes, D0 - timedelta(days=FRESH), D1)
        for d, syms in univ.items():
            if s in syms:
                panel.append(build_member(d, syms.index(s) + 1, s, spot1d[s], closes, raw, perp1d, perp_of[s]))
    panel.sort(key=lambda r: (r["D"], r["rank"]))
    write_panel(f"{outdir}/panel.csv.gz", panel)
    surv = R.survivorship({s: max(v) for s, v in spot1d.items() if v}, ever)
    res = analyze(read_panel(f"{outdir}/panel.csv.gz"), surv)
    res.update({"protocol": "research/xs_52wh_step0/PROTOCOL_STEP0.md", "universe": "R.universe_pit (perp D−1 před pořadím)",
                "started": t0, "finished": datetime.now(timezone.utc).isoformat(), "run_id": os.environ.get("GITHUB_RUN_ID"),
                "symbols_ever_top20": len(ever), "files_total": len(sources["files"]),
                "panel_sha256": hashlib.sha256(open(f"{outdir}/panel.csv.gz", "rb").read()).hexdigest(),
                "note": "Krok 0: žádné ceny po rozhodnutí (D 00:00 UTC), žádné výnosy/PnL. N +0."})
    with gzip.open(f"{outdir}/sources.json.gz", "wt") as f:
        json.dump(sources, f)
    with open(f"{outdir}/step0.json", "w") as f:
        json.dump(res, f, indent=1, ensure_ascii=False, default=str)
    print(json.dumps({k: res[k] for k in ("segments", "overlap_share", "gate")}, indent=1, default=str))


def do_recount(outdir):
    res = json.load(open(f"{outdir}/step0.json"))
    rc = recount(read_panel(f"{outdir}/panel.csv.gz"))
    cmp = {}
    for seg in ("dev", "hold"):
        for k in ("eligible_days", "event_days", "events", "neff"):
            cmp[f"{seg}_{k}"] = (res["segments"][seg][k], rc[seg][k])
    for k in CONTROLS:
        cmp[f"share_{k}"] = (res["overlap_share"][k], rc[f"share_{k}"])
    ok = all((a is None and b is None) or (a is not None and b is not None and abs(a - b) <= 1e-9)
             for a, b in cmp.values())
    out = {"compare": cmp, "match": ok, "recount": rc}
    with open(f"{outdir}/recount.json", "w") as f:
        json.dump(out, f, indent=1, default=str)
    print(json.dumps(out["compare"], default=str), "MATCH" if ok else "MISMATCH")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) != 3 or a[0] not in ("run", "recount") or a[1] != "--outdir":
        sys.exit("usage: audit.py run|recount --outdir DIR")
    if a[0] == "recount":
        do_recount(a[2])
    else:
        run(a[2])
