"""Nezávislý přepočet průběžné kontroly forward RSI(2) (DODATEK 1 k INTERIM_REVIEW_PROTOCOL.md, metodika bod 11).

Neimportuje `run.py` ani `interim_review.py`. Z cache Binance Vision znovu načte přesně archivy uvedené
v `interim_review_data_source.json` (ověří jejich SHA-256), vlastním kódem spočte SMA200, RSI(2, Wilder),
způsobilé/signální dny, μ, Poissonovo p (log-prostor), referenční Ø/sd backtestu ze zmrazených CSV a K5 z equity/trades,
a porovná s `interim_review.json`. Výsledek `interim_verify.json`: SHODA / NESHODA (s výčtem rozdílů).

Nemění kritéria ani verdikty K1–K5 — jen ověřuje, že výpočet odpovídá datům. Výhradně PAPER, veřejná data.

    python research/forward/rsi2_pullback/interim_verify.py --cache /tmp/vision --outdir research/forward/rsi2_pullback
"""
import argparse
import csv
import hashlib
import io
import json
import math
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path

BT = (date(2020, 9, 1), date(2026, 10, 31))
FWD_START = date(2026, 11, 7)
SLEEVE = 10_000.0
ENTRY_LIMIT = "2026-12-16"   # CUTOFF 2026-12-15 + 1 den (vstup za open dne po posledním signálním dni)
REL_TOL = 1e-9


# ---------- data ----------
def read_archive(cache, url, sha_expected):
    p = Path(cache) / url.rsplit("/", 1)[1]
    if not p.exists():
        raise FileNotFoundError(f"chybí v cache: {p.name}")
    raw = p.read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha_expected:
        raise ValueError(f"SHA-256 nesouhlasí: {p.name}")
    zf = zipfile.ZipFile(io.BytesIO(raw))
    rows = []
    for name in zf.namelist():
        for r in csv.reader(io.TextIOWrapper(zf.open(name), encoding="utf-8")):
            if len(r) < 5:
                continue
            try:
                t = int(r[0])
            except ValueError:  # hlavička
                continue
            if t >= 10 ** 15:   # mikrosekundy (Vision od 2025)
                t = t // 1000
            rows.append((t, float(r[4])))
    return rows


def closes_by_symbol(cache, manifest):
    per = {}
    for a in manifest:
        sym = a["url"].rsplit("/", 1)[1].split("-1d-")[0]
        for t, c in read_archive(cache, a["url"], a["sha256"]):
            d = datetime.fromtimestamp(t / 1000, timezone.utc).date()
            per.setdefault(sym, {})[d] = c
    return {s: sorted(v.items()) for s, v in per.items()}


# ---------- indikátory (vlastní implementace) ----------
def sma_at(cl, i, n):
    if i + 1 < n:
        return None
    return math.fsum(cl[i + 1 - n:i + 1]) / n


def wilder_rsi_series(cl, n=2):
    res = [None] * len(cl)
    if len(cl) < n + 1:
        return res
    diffs = [cl[k] - cl[k - 1] for k in range(1, len(cl))]
    up = math.fsum(max(x, 0.0) for x in diffs[:n]) / n
    dn = math.fsum(max(-x, 0.0) for x in diffs[:n]) / n
    for i in range(n, len(cl)):
        if i > n:
            x = diffs[i - 1]
            up = (up * (n - 1) + max(x, 0.0)) / n
            dn = (dn * (n - 1) + max(-x, 0.0)) / n
        res[i] = 100.0 if dn == 0 else 100.0 * up / (up + dn)
    return res


def counts(series, lo, hi):
    days = [d for d, _ in series]
    cl = [c for _, c in series]
    rsi = wilder_rsi_series(cl)
    elig = sig = 0
    sig_days = []
    for i, d in enumerate(days):
        if not (lo <= d <= hi):
            continue
        s = sma_at(cl, i, 200)
        if s is None or rsi[i] is None:
            continue
        if cl[i] > s:
            elig += 1
            if rsi[i] < 10.0:
                sig += 1
                sig_days.append(d.isoformat())
    return elig, sig, sig_days


# ---------- statistika ----------
def pois_logpmf(k, mu):
    return -mu + k * math.log(mu) - math.lgamma(k + 1)


def pois_two_sided(s, mu):
    if mu <= 0:
        return 1.0
    lower = math.fsum(math.exp(pois_logpmf(k, mu)) for k in range(0, s + 1))
    upper = 1.0 - math.fsum(math.exp(pois_logpmf(k, mu)) for k in range(0, s))
    return min(1.0, 2.0 * min(lower, upper))


def ref_stats(outdir):
    vals = []
    for rel, syms, need_variant in (("reference/backtest_pr13_trades.csv", {"BTCUSDT", "ETHUSDT"}, True),
                                    ("reference/backtest_pr24_trades.csv", {"XRPUSDT", "LTCUSDT"}, False)):
        with (Path(outdir) / rel).open() as f:
            for r in csv.DictReader(f):
                if need_variant and r["variant"] != "RSI2":
                    continue
                if r["symbol"] in syms and r["cost_multiplier"] == "1":
                    vals.append(100.0 * float(r["net_pnl"]) / (float(r["entry_px"]) * float(r["qty"])))
    n = len(vals)
    m = math.fsum(vals) / n
    sd = math.sqrt(math.fsum((v - m) ** 2 for v in vals) / (n - 1))
    return n, m, sd


def x2_checks(outdir, symbols):
    """×2 výnos z posledního dne equity.csv (celé forward okno jako status.json) a série ztrát ×2
    z obchodů se vstupem nejpozději den po uzávěrce (jako interim_review)."""
    last = {}
    with (Path(outdir) / "equity.csv").open() as f:
        for r in csv.DictReader(f):
            if r["cost_multiplier"] == "2":
                if r["symbol"] not in last or r["day"] >= last[r["symbol"]][0]:
                    last[r["symbol"]] = (r["day"], float(r["equity"]))
    total = math.fsum(last.get(s, (None, SLEEVE))[1] for s in symbols)
    ret = 100.0 * (total / (SLEEVE * len(symbols)) - 1.0)
    with (Path(outdir) / "trades.csv").open() as f:
        tr = sorted((r for r in csv.DictReader(f) if r["cost_multiplier"] == "2" and r["entry_day"] <= ENTRY_LIMIT),
                    key=lambda r: r["exit_day"])
    streak = 0
    for r in tr[::-1]:
        if float(r["net_pnl"]) > 0:
            break
        streak += 1
    return ret, streak


# ---------- porovnání ----------
def close(a, b, tol=REL_TOL):
    if a is None or b is None:
        return a is b
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def verify(cache, outdir):
    out = Path(outdir)
    rv = json.loads((out / "interim_review.json").read_text())
    man = json.loads((out / "interim_review_data_source.json").read_text())["archives"]
    hi = date.fromisoformat(rv["window"][1])
    series = closes_by_symbol(cache, man)
    diffs, per, mu, S = [], {}, 0.0, 0
    for sym, exp in rv["per_symbol"].items():
        e_bt, s_bt, _ = counts(series[sym], *BT)
        e_f, s_f, sd = counts(series[sym], FWD_START, hi)
        p = s_bt / e_bt if e_bt else 0.0
        mu += p * e_f
        S += s_f
        per[sym] = {"bt_eligible_days": e_bt, "bt_signal_days": s_bt, "fwd_eligible_days": e_f,
                    "fwd_signal_days": s_f, "fwd_signal_dates": sd}
        for k in ("bt_eligible_days", "bt_signal_days", "fwd_eligible_days", "fwd_signal_days", "fwd_signal_dates"):
            if per[sym][k] != exp[k]:
                diffs.append(f"{sym}.{k}: přepočet {per[sym][k]} vs. výsledek {exp[k]}")
    k1 = rv["K1"]
    if not close(mu, k1["mu"]):
        diffs.append(f"K1.mu: {mu} vs. {k1['mu']}")
    if S != k1["S"]:
        diffs.append(f"K1.S: {S} vs. {k1['S']}")
    p2 = pois_two_sided(S, mu) if mu > 0 else None
    if k1["p_two_sided"] is not None and not close(p2, k1["p_two_sided"], 1e-7):
        diffs.append(f"K1.p: {p2} vs. {k1['p_two_sided']}")
    n, m, sd = ref_stats(out)
    if n != rv["I1"]["bt_trades_x1"] or not close(m, rv["K3"]["bt_mean_pct"]) or not close(sd, rv["K3"]["bt_sd_pct"]):
        diffs.append(f"K3.ref: n={n} Ø={m} sd={sd} vs. {rv['I1']['bt_trades_x1']}/{rv['K3']['bt_mean_pct']}/{rv['K3']['bt_sd_pct']}")
    symbols = list(rv["per_symbol"])
    ret2, streak = x2_checks(out, symbols)
    if not close(ret2, rv["K5"]["x2_return_pct"], 1e-6) or streak != rv["K5"]["x2_loss_streak"]:
        diffs.append(f"K5: ×2 {ret2} % / série {streak} vs. {rv['K5']['x2_return_pct']} / {rv['K5']['x2_loss_streak']}")
    res = {"verifies": "interim_review.json", "verifies_status": rv["status"], "window": rv["window"],
           "archives_checked": len(man), "per_symbol": per, "mu": mu, "S": S, "p_two_sided": p2,
           "ref_n_x1": n, "ref_mean_pct": m, "ref_sd_pct": sd, "x2_return_pct_from_equity": ret2, "x2_loss_streak": streak,
           "verdict": "SHODA" if not diffs else "NESHODA", "differences": diffs}
    (out / "interim_verify.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    md = out / "INTERIM_REVIEW.md"
    if md.exists() and "Nezávislý přepočet" not in md.read_text():
        line = (f"\n**Nezávislý přepočet (DODATEK 1, `interim_verify.py`, {len(man)} archivů se SHA-256):** {res['verdict']}"
                + ("" if not diffs else " — " + "; ".join(diffs)) + "\n")
        with md.open("a") as f:
            f.write(line)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args(argv)
    res = verify(a.cache, a.outdir)
    print(json.dumps({k: res[k] for k in ("verifies_status", "verdict", "differences", "mu", "S", "p_two_sided")},
                     ensure_ascii=False, indent=1))
    return res  # NESHODA nezastaví commit výsledku; je zapsána v JSON i v INTERIM_REVIEW.md


if __name__ == "__main__":
    main()
