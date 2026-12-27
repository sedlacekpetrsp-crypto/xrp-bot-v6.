"""XS_SMART_RETAIL_DIVERGENCE_1D — DODATEK A ke kroku 0 (ADDENDUM_A.md, FROZEN před daty). Výhradně PAPER, N +0.

Neměnná zmrazená cesta kroku 0 (audit.py @ 647eac49) se NEPŘEPISUJE. Tento modul jen přidává přísnější podmínky, které musí
platit, aby formální GO_FREEZE_PROTOCOL kroku 0 smělo vést ke zmrazení protokolu kroku 1 (Dot DOT-20261227-1630-PR193, 3 MAJOR):
  A1  D2 z platných členo-dnů ukončených symbolů po splitech + rozlišení „chybí perp“ vs „perp je, chybí metrics“ (díra).
  A2  P5 po splitech zvlášť: minimum dní, |průměr ρ|, průměr |ρ|, podíl dní |ρ| ≥ 0,5.
  A3c fail-closed přísný parser metrics (symbol ≠ perp souboru, neúplná hlavička, nečitelný čas / špatný počet sloupců ⇒ soubor
      neplatný; duplicitní slot ⇒ den neplatný), znovu bránami kroku 0 na přísném panelu.
Žádné ceny od D 00:00 UTC dál, žádné výnosy ani PnL. Použití:
  python -I research/xs_srdiv_step0/addendum_a.py evaluate --outdir research/xs_srdiv_step0/run   (offline, z panelu)
  python -I research/xs_srdiv_step0/addendum_a.py strict   --outdir research/xs_srdiv_step0/run   (jen Actions, síť)
"""
import concurrent.futures as cf
import gzip
import json
import math
import os
import sys
import urllib.parse
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from research.xs_srdiv_step0 import audit as S        # noqa: E402  (647eac49, beze změny)

A = S.A
REQ = ("create_time", "symbol", "sum_open_interest", "sum_toptrader_long_short_ratio", "count_long_short_ratio")
A1_SDEL_VALID = 5            # ukončené symboly s ≥ 1 platným členo-dnem ve způsobilém dni (oba splity dohromady)
A1_HOLE_RATIO, A1_HOLE_ABS = 2.0, 0.10   # díra: podíl „perp je, metrics chybí“ u ukončených > 2× živé A > 10 %
A2_MIN_DAYS = {"dev": 300, "hold": 75}
A2_RHO = 0.5
A2_SHARE = 0.20              # podíl dní s |ρ| ≥ 0,5 (při nulové korelaci a n≈16–20 je očekávaně ≈ 3–4 %)


# ---------------------------------------------------------------- A3c přísný parser (offline, testovaný)
def strict_parse(text, perp, day):
    """→ (slots | None, diag). slots = {slot: (oi, top, glob)} jen pro datum souboru `day`; None = soubor/den neplatný.
    Soubor neplatný: chybí hlavička nebo některý z REQ sloupců, řádek se špatným počtem sloupců, nečitelný create_time,
    symbol ≠ perp souboru. Den neplatný: duplicitní slot (i se shodnými hodnotami). Neplatná hodnota poměru/OI nebo čas mimo
    5min mřížku = jen neplatný bod (stejně jako zmrazený parser); řádek jiného data se ignoruje a počítá."""
    diag = {"rows": 0, "bad_value": 0, "off_grid": 0, "other_date": 0, "dup_same": 0, "dup_diff": 0, "reason": None}
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        diag["reason"] = "empty"
        return None, diag
    head = [x.strip() for x in lines[0].split(",")]
    h = {n: i for i, n in enumerate(head)}
    if not set(REQ) <= set(h):
        diag["reason"] = "header"
        return None, diag
    slots = {}
    for ln in lines[1:]:
        p = [x.strip() for x in ln.split(",")]
        if len(p) != len(head):
            diag["reason"] = "ncols"
            return None, diag
        diag["rows"] += 1
        try:
            t = datetime.fromisoformat(p[h["create_time"]])
        except ValueError:
            diag["reason"] = "time"
            return None, diag
        if p[h["symbol"]] != perp:
            diag["reason"] = "symbol"
            return None, diag
        if t.date() != day:
            diag["other_date"] += 1
            continue
        if t.second or t.minute % 5:
            diag["off_grid"] += 1
            continue
        try:
            oi, top, glob = (float(p[h[c]]) for c in REQ[2:])
        except ValueError:
            diag["bad_value"] += 1
            continue
        if not all(math.isfinite(x) and x > 0 for x in (oi, top, glob)):
            diag["bad_value"] += 1
            continue
        k = (t.hour * 60 + t.minute) // 5
        if k in slots:
            diag["dup_same" if slots[k] == (oi, top, glob) else "dup_diff"] += 1
            continue
        slots[k] = (oi, top, glob)
    if diag["dup_same"] or diag["dup_diff"]:
        diag["reason"] = "dup_slot"
        return None, diag
    return slots, diag


def strict_panel(panel, mdays_strict):
    """Přísný panel: valid jen pokud byl platný ve zmrazeném panelu A sig jde spočítat z přísných dnů (ten samý perp);
    sig/lvl/doi/n_slots z přísných dnů. Ostatní sloupce beze změny. Přísnost může členy jen ubrat."""
    out = []
    for r in panel:
        q = dict(r)
        sg = S.signal(mdays_strict.get(r["perp"], {}), r["D"]) if (r["valid"] and r["perp"]) else None
        if sg is None:
            if q["valid"]:
                q["valid"] = False
                for k in ("sig", "lvl", "doi", "n_slots") + ("ret1d", "av", "size", "ret7d", "tf5"):
                    q[k] = None
        else:
            q.update(sg)
        out.append(q)
    return out


# ---------------------------------------------------------------- A1 / A2 (offline, z panelu)
def a1(panel, dead):
    """Platné členo-dny ukončených symbolů ve způsobilých dnech po splitech + díra vs delisting."""
    status, vdays = S.group(panel)
    dead = set(dead)
    res = {"dev": {}, "hold": {}}
    for seg in ("dev", "hold"):
        syms = {r["sym"] for d, rows in vdays.items() if S.segment(d) == seg for r in rows if r["sym"] in dead}
        md = sum(1 for d, rows in vdays.items() if S.segment(d) == seg for r in rows if r["sym"] in dead)
        res[seg] = {"s_del_valid": len(syms), "dead_valid_member_days_eligible": md}
    all_syms = {r["sym"] for rows in vdays.values() for r in rows if r["sym"] in dead}

    def _cls(rows):
        n = len(rows)
        noperp = sum(1 for r in rows if not r["valid"] and not r["perp"])
        hole = sum(1 for r in rows if not r["valid"] and r["perp"])
        return {"member_days": n, "invalid_no_perp": noperp, "invalid_perp_no_metrics": hole,
                "hole_share": hole / n if n else None}
    # jen dny od prvního dne s metrics (2021-12-09), jinak by díra byla definičně všude
    first = date(2021, 12, 9)
    cd = _cls([r for r in panel if r["sym"] in dead and r["D"] >= first])
    cl = _cls([r for r in panel if r["sym"] not in dead and r["D"] >= first])
    hole_flag = (cd["hole_share"] is not None and cl["hole_share"] is not None
                 and cd["hole_share"] > A1_HOLE_ABS and cd["hole_share"] > A1_HOLE_RATIO * cl["hole_share"])
    return {"by_split": res, "s_del_valid": len(all_syms), "dead": cd, "alive": cl, "hole_bias": hole_flag,
            "pass": len(all_syms) >= A1_SDEL_VALID and not hole_flag}


def a2(panel):
    """P5 po splitech zvlášť (ρ jen mezi sig a kontrolami známými ≤ D−1 — v holdoutu se nečtou žádné výnosy)."""
    _, vdays = S.group(panel)
    out, ok = {}, True
    for key in S.CONTROLS:
        out[key] = {}
        for seg in ("dev", "hold"):
            vals = []
            for d, rows in vdays.items():
                if S.segment(d) != seg or any(r[key] is None for r in rows):
                    continue
                v = A._spearman([r["sig"] for r in rows], [r[key] for r in rows])
                if v is not None:
                    vals.append(v)
            n = len(vals)
            m = sum(vals) / n if n else None
            ma = sum(abs(v) for v in vals) / n if n else None
            sh = sum(abs(v) >= A2_RHO for v in vals) / n if n else None
            p = (n >= A2_MIN_DAYS[seg] and abs(m) < A2_RHO and ma < A2_RHO and sh <= A2_SHARE) if n else False
            out[key][seg] = {"days": n, "mean": m, "mean_abs": ma, "share_abs_ge05": sh, "pass": p}
            ok = ok and p
    return {"controls": out, "pass": ok}


def final_verdict(frozen, strict_gate, r1, r2):
    """Pořadí: zmrazený verdikt kroku 0 → brány kroku 0 na přísném panelu → A1 → A2. První selhání rozhoduje; STOP bez variant."""
    if frozen != "GO_FREEZE_PROTOCOL":
        return frozen
    if strict_gate is not None and strict_gate != "GO_FREEZE_PROTOCOL":
        return f"{strict_gate}_STRICT"
    if not r1["pass"]:
        return "BLOCKER_SURVIVORSHIP_A1"
    if not r2["pass"]:
        return "OVERLAP_NO-GO_A2"
    return "GO_FREEZE_PROTOCOL_A" if strict_gate is not None else "PENDING_STRICT"


# ---------------------------------------------------------------- příkazy
def evaluate(outdir, panel=None, strict_gate=None, tag="addendum_a"):
    res0 = json.load(open(f"{outdir}/step0.json"))
    panel = panel if panel is not None else S.read_panel(f"{outdir}/panel.csv.gz")
    r1, r2 = a1(panel, res0["survivorship"]["dead"]), a2(panel)
    out = {"frozen_verdict": res0["gate"]["verdict"], "strict_gate": strict_gate, "A1": r1, "A2": r2,
           "verdict": final_verdict(res0["gate"]["verdict"], strict_gate, r1, r2),
           "note": "DODATEK A (ADDENDUM_A.md): přísnější podmínky před krokem 1; žádné výnosy/PnL; N +0. "
                   "Ani GO_FREEZE_PROTOCOL_A není důkaz hrany ani PIT (A3a/A3b platí pro krok 1)."}
    with open(f"{outdir}/{tag}.json", "w") as f:
        json.dump(out, f, indent=1, default=str, ensure_ascii=False)
    print(json.dumps({"verdict": out["verdict"], "A1": r1["pass"], "A2": r2["pass"], "strict": strict_gate}))
    return out


def _fetch_strict(url_sha):
    url, sha = url_sha
    key = urllib.parse.unquote(url[len(A.FILES):])
    perp = key[len(S.METRICS):].split("/")[0]
    day = date.fromisoformat(S.DAY_RE.search(key).group(1))
    text, src = A.fetch_zip(key)
    if src["sha256"] != sha:
        raise RuntimeError(f"SHA změna proti sources.json.gz: {url}")
    slots, diag = strict_parse(text, perp, day)
    return perp, day, (S.day_value(slots) if slots is not None else None), diag


def strict(outdir):
    src = json.load(gzip.open(f"{outdir}/sources.json.gz", "rt"))
    jobs = sorted({(f["url"], f["sha256"]) for f in src["files"] if "/daily/metrics/" in f["url"]})
    mdays, reasons, counts = {}, {}, {"dup_same": 0, "dup_diff": 0, "off_grid": 0, "bad_value": 0, "other_date": 0}
    with cf.ThreadPoolExecutor(A.WORKERS) as ex:
        for i, (perp, day, dv, diag) in enumerate(ex.map(_fetch_strict, jobs)):
            mdays.setdefault(perp, {})[day] = dv
            if diag["reason"]:
                reasons[diag["reason"]] = reasons.get(diag["reason"], 0) + 1
            for k in counts:
                counts[k] += diag[k]
            if i % 5000 == 0:
                print(f"strict {i}/{len(jobs)}", flush=True)
    panel = S.read_panel(f"{outdir}/panel.csv.gz")
    sp = strict_panel(panel, mdays)
    S.write_panel(f"{outdir}/panel_strict.csv.gz", sp)
    res0 = json.load(open(f"{outdir}/step0.json"))
    sres = S.analyze(S.read_panel(f"{outdir}/panel_strict.csv.gz"),
                     {k: res0["survivorship"][k] for k in ("s_del", "dead", "ever")})
    lost = sum(1 for a, b in zip(panel, sp) if a["valid"] and not b["valid"])
    changed = sum(1 for a, b in zip(panel, sp) if a["valid"] and b["valid"] and abs(a["sig"] - b["sig"]) > 1e-12)
    with open(f"{outdir}/strict_step0.json", "w") as f:
        json.dump({"files": len(jobs), "invalid_reasons": reasons, "counts": counts, "valid_lost": lost,
                   "sig_changed": changed, "gate": sres["gate"], "segments": sres["segments"],
                   "rho_mean": sres["rho_mean"], "finished": datetime.now(timezone.utc).isoformat(),
                   "run_id": os.environ.get("GITHUB_RUN_ID")}, f, indent=1, default=str)
    evaluate(outdir, panel=S.read_panel(f"{outdir}/panel_strict.csv.gz"), strict_gate=sres["gate"]["verdict"])


if __name__ == "__main__":
    cmd, od = sys.argv[1], sys.argv[sys.argv.index("--outdir") + 1]
    {"evaluate": evaluate, "strict": strict}[cmd](od)
