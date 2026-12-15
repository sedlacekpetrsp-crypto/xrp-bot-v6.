"""Forward RSI(2) — průběžná kontrola po 40 dnech (protokol INTERIM_REVIEW_PROTOCOL.md, zmrazen 2026-12-15).

Jen kontrola shody forwardu s backtestem + stop-loss pravidlo. NEhodnotí ziskovost. Výhradně PAPER, veřejná data.

    python research/forward/rsi2_pullback/interim_review.py --cache /tmp/vision --outdir research/forward/rsi2_pullback
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import math
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("rsi2_forward_run", HERE / "run.py")
fwd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fwd)

CUTOFF = date(2026, 12, 15)               # poslední signální den kontroly (FINAL)
BT_FROM, BT_TO = date(2020, 9, 1), date(2026, 10, 31)
HISTORY_FROM = (2019, 6)                  # dost na SMA200 před 2020-09-01
P_ALPHA, Z_LIMIT, MIN_N_K3 = 0.05, -2.0, 5
REF = {"pr13": ("reference/backtest_pr13_trades.csv",
                "2cc578b9ade7852cf9c2da4466cf34f8fda17d105417c22f868f47a82a468332", ("BTCUSDT", "ETHUSDT")),
       "pr24": ("reference/backtest_pr24_trades.csv",
                "59ddd403c78b6a4ef1ef374fc212e6d0ca76db20d1f1f5b1e1d01e900ed12e23", ("XRPUSDT", "LTCUSDT"))}


def poisson_cdf(k, mu):
    if k < 0:
        return 0.0
    if mu == 0:
        return 1.0
    term = math.exp(-mu)
    acc = term
    for i in range(1, k + 1):
        term *= mu / i
        acc += term
    return min(1.0, acc)


def poisson_two_sided(s, mu):
    lo = poisson_cdf(s, mu)
    hi = 1.0 - poisson_cdf(s - 1, mu)
    return min(1.0, 2 * min(lo, hi))


def regime_counts(bars, d_from, d_to):
    """(způsobilé dny, signální dny, množina signálních dní) v [d_from, d_to]."""
    closes = [b["close"] for b in bars]
    rsi, s200 = fwd.rsi_wilder(closes), fwd.sma(closes, fwd.SMA_TREND)
    elig, sig, sig_days = 0, 0, set()
    for i, b in enumerate(bars):
        d = fwd.day(b["ts"])
        if d < d_from or d > d_to or rsi[i] is None or s200[i] is None:
            continue
        if b["close"] > s200[i]:
            elig += 1
            if rsi[i] < fwd.RSI_ENTRY:
                sig += 1
                sig_days.add(d)
    return elig, sig, sig_days


def load_reference(base=HERE):
    """Backtestové obchody ze zmrazených kopií; ověří SHA-256. Vrací {mult: [výnos % nominálu]}, počty ×1 dle aktiva."""
    rets, counts = {1: [], 2: []}, {}
    for key, (rel, sha, symbols) in REF.items():
        raw = (base / rel).read_bytes()
        got = hashlib.sha256(raw).hexdigest()
        if got != sha:
            raise SystemExit(f"reference {rel}: SHA-256 {got} != {sha}")
        for r in csv.DictReader(raw.decode().splitlines()):
            if key == "pr13" and r.get("variant") != "RSI2":
                continue
            if r["symbol"] not in symbols:
                continue
            m = int(r["cost_multiplier"])
            if m not in rets:
                continue
            rets[m].append(100 * float(r["net_pnl"]) / (float(r["entry_px"]) * float(r["qty"])))
            if m == 1:
                counts[r["symbol"]] = counts.get(r["symbol"], 0) + 1
    return rets, counts


def review(bars_by_symbol, forward_trades, forward_status, ref_rets, ref_counts, cutoff_used):
    per, mu, S, E_tot = {}, 0.0, 0, 0
    sig_days_fwd = {}
    for s, bars in bars_by_symbol.items():
        e_bt, s_bt, _ = regime_counts(bars, BT_FROM, BT_TO)
        e_f, s_f, sd = regime_counts(bars, fwd.START, cutoff_used)
        p = s_bt / e_bt if e_bt else 0.0
        per[s] = {"bt_eligible_days": e_bt, "bt_signal_days": s_bt, "p_signal_per_eligible_day": p,
                  "fwd_eligible_days": e_f, "fwd_signal_days": s_f, "fwd_signal_dates": sorted(x.isoformat() for x in sd),
                  "bt_trades_x1": ref_counts.get(s, 0)}
        mu += p * e_f
        S += s_f
        E_tot += e_f
        sig_days_fwd[s] = sd
    # K1
    if E_tot == 0:
        k1 = {"verdict": "SOULAD (triviálně: 0 způsobilých dní, filtr SMA200 vypnul vstupy)" if S == 0 else "CHYBA MECHANIKY",
              "mu": 0.0, "S": S, "p_two_sided": None}
    else:
        p2 = poisson_two_sided(S, mu)
        k1 = {"verdict": "SOULAD" if p2 >= P_ALPHA else "NESOULAD", "mu": mu, "S": S, "p_two_sided": p2}
    # K2
    entries = [t for t in forward_trades if int(t["cost_multiplier"]) == 1]
    bad = []
    for t in entries:
        ed = date.fromisoformat(t["entry_day"])
        if (ed - timedelta(days=1)) not in sig_days_fwd.get(t["symbol"], set()):
            bad.append(f"{t['symbol']} {t['entry_day']}")
    open_entries = [o for o in forward_status.get("open_positions", [])]
    n_entries = len(entries) + len(open_entries)
    k2_ok = not bad and n_entries <= S
    k2 = {"verdict": "OK" if k2_ok else "CHYBA MECHANIKY", "entries_x1_incl_open": n_entries, "bad_entries": bad}
    # K3
    f_rets = [100 * float(t["net_pnl"]) / (float(t["entry_px"]) * float(t["qty"])) for t in entries]
    m_b, sd_b = statistics.mean(ref_rets[1]), statistics.stdev(ref_rets[1])
    if len(f_rets) < MIN_N_K3:
        k3 = {"verdict": f"nelze (n < {MIN_N_K3})", "n_forward": len(f_rets), "bt_mean_pct": m_b, "bt_sd_pct": sd_b,
              "fwd_mean_pct": statistics.mean(f_rets) if f_rets else None, "z": None}
    else:
        z = (statistics.mean(f_rets) - m_b) / (sd_b / math.sqrt(len(f_rets)))
        k3 = {"verdict": "NESOULAD" if z < Z_LIMIT else "SOULAD", "n_forward": len(f_rets), "bt_mean_pct": m_b,
              "bt_sd_pct": sd_b, "fwd_mean_pct": statistics.mean(f_rets), "z": z}
    k4 = {"verdict": "shodný model, neměřitelné v PAPER bez exekuce", "fee_per_side": fwd.FEE, "slip_per_side": fwd.SLIP}
    # K5
    x2 = forward_status["by_cost"]["x2"]
    tr2 = sorted((t for t in forward_trades if int(t["cost_multiplier"]) == 2), key=lambda t: t["exit_day"])
    streak = 0
    for t in reversed(tr2):
        if float(t["net_pnl"]) > 0:
            break
        streak += 1
    k5_fire = x2["return_pct"] < -10 or streak >= 5
    k5 = {"verdict": "SPUŠTĚNO ⇒ hlásit vlastníkovi" if k5_fire else "nespuštěno",
          "x2_return_pct": x2["return_pct"], "x2_loss_streak": streak}
    days = (cutoff_used - fwd.START).days + 1
    bt_days = (BT_TO - BT_FROM).days + 1
    lam = len(ref_rets[1]) / bt_days * days
    i1 = {"expected_trades_unconditional": lam, "p_zero_trades": math.exp(-lam), "forward_days": days,
          "bt_trades_x1": len(ref_rets[1]), "bt_days": bt_days}
    flags = [k for k, v in (("K1", k1), ("K2", k2), ("K3", k3)) if v["verdict"].startswith(("NESOULAD", "CHYBA"))]
    decision = ("pokračovat beze změny do hlavního vyhodnocení (≥ 30 obchodů, nejdřív 2027-01-05)"
                if not flags and not k5_fire else
                "hlásit vlastníkovi: " + ", ".join(flags + (["K5"] if k5_fire else [])))
    return {"per_symbol": per, "K1": k1, "K2": k2, "K3": k3, "K4": k4, "K5": k5, "I1": i1, "decision": decision}


def to_md(res):
    L = [f"# Forward RSI(2) — průběžná kontrola ({res['status']})", "",
         f"Protokol `INTERIM_REVIEW_PROTOCOL.md` (zmrazen před výpočtem). Signální dny {res['window'][0]} … {res['window'][1]}. "
         "Jen shoda s backtestem + stop-loss pravidlo; **nehodnotí ziskovost**. Post-hoc výjimka, B6 nesplněno.", "",
         "| aktivum | BT způsobilé dny | BT signály | p/způs. den | FWD způsobilé dny | FWD signály | BT obchody ×1 |",
         "|---|---|---|---|---|---|---|"]
    for s, v in res["per_symbol"].items():
        L.append(f"| {s} | {v['bt_eligible_days']} | {v['bt_signal_days']} | {v['p_signal_per_eligible_day']:.4f} | "
                 f"{v['fwd_eligible_days']} | {v['fwd_signal_days']} | {v['bt_trades_x1']} |")
    k1 = res["K1"]
    L += ["", f"- **K1 četnost signálů | režim:** {k1['verdict']} (μ = {k1['mu']:.2f}, S = {k1['S']}, "
              f"p = {'—' if k1['p_two_sided'] is None else format(k1['p_two_sided'], '.3f')})",
          f"- **K2 mechanika:** {res['K2']['verdict']} (vstupy ×1 vč. otevřených {res['K2']['entries_x1_incl_open']}"
          f"{'; ' + ', '.join(res['K2']['bad_entries']) if res['K2']['bad_entries'] else ''})",
          f"- **K3 průměrný obchod:** {res['K3']['verdict']} (n = {res['K3']['n_forward']}, BT Ø {res['K3']['bt_mean_pct']:.2f} %"
          f" ± {res['K3']['bt_sd_pct']:.2f} %)",
          f"- **K4 skluz:** {res['K4']['verdict']}",
          f"- **K5 stop-loss:** {res['K5']['verdict']} (×2 {res['K5']['x2_return_pct']:.2f} %, ztráty po sobě {res['K5']['x2_loss_streak']})",
          f"- I1 (informace): nepodmíněně očekáváno {res['I1']['expected_trades_unconditional']:.2f} obchodů za "
          f"{res['I1']['forward_days']} dní, P(0) = {res['I1']['p_zero_trades']:.3f} — nerozhoduje (ignoruje režim).",
          "", f"**Rozhodnutí:** {res['decision']}.", "",
          "Výhradně PAPER výzkum. Není to zisková strategie.", ""]
    return "\n".join(L)


def main(argv=None, fetcher=fwd.fetch, today=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args(argv)
    out = Path(a.outdir)
    js = out / "interim_review.json"
    if js.exists() and json.loads(js.read_text()).get("status") == "FINAL":
        print("FINAL už existuje — nepřepočítávám.")
        return None
    status = json.loads((out / "status.json").read_text())
    with (out / "trades.csv").open() as f:
        ftrades = list(csv.DictReader(f))
    # jen vstupy ze signálních dní v uzávěrce (vstup nejpozději open dne po CUTOFF)
    ftrades = [t for t in ftrades if date.fromisoformat(t["entry_day"]) <= CUTOFF + timedelta(days=1)]
    upd = date.fromisoformat(status["updated_for"])
    final = upd >= CUTOFF
    cutoff_used = CUTOFF if final else upd
    today = today or datetime.now(timezone.utc).date()
    load_today = min(today, CUTOFF + timedelta(days=1)) if final else upd + timedelta(days=1)
    fwd.HISTORY_FROM = HISTORY_FROM
    bars_by, manifest = {}, []
    for s in status["symbols"]:
        bars, man = fwd.load(s, a.cache, load_today, fetcher)
        bars_by[s] = bars
        manifest += man
    ref_rets, ref_counts = load_reference(out)
    res = review(bars_by, ftrades, status, ref_rets, ref_counts, cutoff_used)
    res = {"status": "FINAL" if final else "PRELIM", "window": [fwd.START.isoformat(), cutoff_used.isoformat()],
           "forward_updated_for": status["updated_for"], **res}
    js.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    (out / "INTERIM_REVIEW.md").write_text(to_md(res))
    (out / "interim_review_data_source.json").write_text(json.dumps({"archives": manifest}, indent=0) + "\n")
    print(json.dumps({k: res[k] for k in ("status", "K1", "K2", "K3", "K5", "decision")}, ensure_ascii=False, indent=1))
    return res


if __name__ == "__main__":
    main()
