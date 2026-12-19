"""XS_TAKER_FLOW_IMBALANCE_1D — signál (5d průměr taker-buy podílu v PIT top-30) a denní rozvrh. Výhradně PAPER, bez sítě.

Implementuje ZMRAZENÝ research/xs_taker_flow/PROTOCOL.md (6a3070f). Univerzum, simulace s náklady, nezávislý přepočet a
Newey–West jsou PŘEVZATY beze změny z research/xs_intraday_seasonality/engine.py (1a0df04); G8 regrese z
research/xs_size_liquidity/engine.py (63dea03). Tady jen taker podíl, skóre TF a denní koš.
"""
import csv
import glob
import math
import os

import numpy as np

from research.xs_intraday_seasonality import engine as X
from research.xs_intraday_seasonality import evaluate as XE
from research.xs_size_liquidity import engine as SL

LEG_MAIN = 6
LEG_NEIGH = (4, 8)
MIN_ELIGIBLE = 12
WIN = 5
NW_LAG = 5
TB_TOL = 1e-9


def load_taker(data_dir, p):
    """(H, S) taker_buy_quote_volume na stejné mřížce a ve stejném pořadí souborů jako XE.load_panel; NaN = chybí."""
    files = sorted(glob.glob(f"{data_dir}/*.csv"))
    assert [os.path.basename(f)[:-4] for f in files] == p.symbols
    tb = np.full((p.H, p.S), np.nan)
    for j, f in enumerate(files):
        with open(f) as fh:
            for r in csv.DictReader(fh):
                t = int(r["open_time_ms"]) - p.t0_ms
                if t % 3_600_000:
                    continue
                h = t // 3_600_000
                if 0 <= h < p.H and not np.isfinite(tb[h, j]) and r.get("taker_buy_quote_volume", "") != "":
                    tb[h, j] = float(r["taker_buy_quote_volume"])
    return tb


def taker_ratio(p, tb, complete=None):
    """(D, S) TBR = tb/qv dne; NaN, pokud den není taker-platný (neúplný, qv ≤ 0, chybí tb nebo tb mimo [0, qv])."""
    if complete is None:
        complete = p.present.reshape(p.D, 24, p.S).all(axis=1)
    qv = np.where(np.isfinite(p.qvol), p.qvol, 0.0).reshape(p.D, 24, p.S).sum(axis=1)
    tbh = tb.reshape(p.D, 24, p.S)
    tb_ok = np.isfinite(tbh).all(axis=1)
    tbd = np.where(np.isfinite(tbh), tbh, 0.0).sum(axis=1)
    ok = complete & tb_ok & (qv > 0) & (tbd >= 0) & (tbd <= qv * (1 + TB_TOL))
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(ok, tbd / qv, np.nan)


def taker_score(tbr):
    """(D, S): TF(s, D) = průměr (TBR − 0,5) přes dny D−5 … D−1; NaN, pokud kterýkoli z nich není taker-platný."""
    D, S = tbr.shape
    out = np.full((D, S), np.nan)
    for d in range(WIN, D):
        w = tbr[d - WIN:d]
        ok = np.isfinite(w).all(axis=0)
        out[d] = np.where(ok, np.where(np.isfinite(w), w, 0.0).mean(axis=0) - 0.5, np.nan)
    return out


def basket(p, tf, tables, d, leg):
    """Koš dne D: long `leg` nejvyšších TF, short `leg` nejnižších (±1/(2·leg)); jen způsobilí s open v 00:00 dne D."""
    complete, qvol30, hist = tables
    h0 = d * 24
    elig = [s for s in X.universe(p, qvol30, hist, d) if np.isfinite(tf[d, s]) and p.present[h0, s]]
    if len(elig) < max(MIN_ELIGIBLE, 2 * leg):
        return {}
    order = sorted(elig, key=lambda s: (tf[d, s], p.symbols[s]))
    w = {s: -1.0 / (2 * leg) for s in order[:leg]}
    w.update({s: 1.0 / (2 * leg) for s in order[-leg:]})
    return w


def strategy_schedule(p, tf, leg, d_start, d_end, tables=None):
    """Denní rozvrh (h0, h0+24, {s: w}) bez překryvu (K = 1)."""
    tables = tables if tables is not None else X.day_tables(p)
    return [(d * 24, d * 24 + 24, basket(p, tf, tables, d, leg)) for d in range(d_start, d_end + 1)]


def invalid_share(p, tbr, tables, d_start, d_end):
    """G1 (§2): podíl úplných dní (symbol v U(D), dny D−5 … D−1), které nejsou taker-platné."""
    complete, qvol30, hist = tables
    n = bad = 0
    for d in range(max(d_start, WIN), d_end + 1):
        for s in X.universe(p, qvol30, hist, d):
            for k in range(1, WIN + 1):
                if complete[d - k, s]:
                    n += 1
                    bad += not np.isfinite(tbr[d - k, s])
    return bad / n if n else 0.0


def tf_ret5_spearman(p, tf, tables, d_start, d_end):
    """Informačně (§5): průměrná průřezová Spearmanova korelace TF(s, D) s ln výnosem D−5 … D−1 v U(D)."""
    complete, qvol30, hist = tables
    rs = []
    for d in range(max(d_start, WIN), d_end + 1):
        h_a, h_b = (d - WIN) * 24, d * 24 - 1
        uni = [s for s in X.universe(p, qvol30, hist, d) if np.isfinite(tf[d, s])
               and p.present[h_a, s] and p.present[h_b, s]]
        if len(uni) < MIN_ELIGIBLE:
            continue
        a = np.array([tf[d, s] for s in uni])
        r = np.array([math.log(p.close[h_b, s] / p.open[h_a, s]) for s in uni])
        ra, rr = a.argsort().argsort().astype(float), r.argsort().argsort().astype(float)
        if ra.std() > 0 and rr.std() > 0:
            rs.append(float(np.corrcoef(ra, rr)[0, 1]))
    return float(np.mean(rs)) if rs else None


alpha_regression = SL.alpha_regression
load_panel = XE.load_panel
