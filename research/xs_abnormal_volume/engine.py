"""XS_ABNORMAL_VOLUME_1D — signál (objemový šok v PIT top-30) a překrývající se 7denní rozvrh. Výhradně PAPER, bez sítě.

Implementuje ZMRAZENÝ research/xs_abnormal_volume/PROTOCOL.md (58e9e06). Univerzum, simulace s náklady, nezávislý přepočet a
Newey–West jsou PŘEVZATY beze změny z research/xs_intraday_seasonality/engine.py (1a0df04); G8 regrese z
research/xs_size_liquidity/engine.py (63dea03). Tady jen AV signál, tranše a jejich překryv.
"""
import math

import numpy as np

from research.xs_intraday_seasonality import engine as X
from research.xs_size_liquidity import engine as SL

LEG_MAIN = 6
LEG_NEIGH = (4, 8)
MIN_ELIGIBLE = 12
K_HOLD = 7
BASE_WIN = 30
NW_LAG = 7


def daily_qv(p):
    """(D, S) součet quote volume 24 hodin (chybějící hodina = 0, konvence day_tables)."""
    return np.where(np.isfinite(p.qvol), p.qvol, 0.0).reshape(p.D, 24, p.S).sum(axis=1)


def abnormal_volume(p, complete=None):
    """(D, S): AV(s, D) = ln(qv(D−1) / průměr qv(D−31 … D−2)); NaN, pokud D−1 nebo kterýkoli den základny není úplný či qv ≤ 0."""
    if complete is None:
        complete = p.present.reshape(p.D, 24, p.S).all(axis=1)
    qv = daily_qv(p)
    cq = np.vstack([np.zeros((1, p.S)), np.cumsum(qv, axis=0)])
    cc = np.vstack([np.zeros((1, p.S), dtype=int), np.cumsum(complete.astype(int), axis=0)])
    out = np.full((p.D, p.S), np.nan)
    for d in range(BASE_WIN + 1, p.D):
        base = (cq[d - 1] - cq[d - 1 - BASE_WIN]) / BASE_WIN          # dny D−31 … D−2
        nbase = cc[d - 1] - cc[d - 1 - BASE_WIN]
        last = qv[d - 1]
        ok = complete[d - 1] & (nbase == BASE_WIN) & (base > 0) & (last > 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[d] = np.where(ok, np.log(last / base), np.nan)
    return out


def tranche(p, av, tables, f, leg):
    """Váhy tranše formované v den F: long `leg` nejvyšších AV, short `leg` nejnižších (±1/(2·leg))."""
    complete, qvol30, hist = tables
    if f < 0 or f >= p.D:
        return {}
    h0 = f * 24
    elig = [s for s in X.universe(p, qvol30, hist, f) if np.isfinite(av[f, s]) and p.present[h0, s]]
    if len(elig) < max(MIN_ELIGIBLE, 2 * leg):
        return {}
    order = sorted(elig, key=lambda s: (av[f, s], p.symbols[s]))
    w = {s: -1.0 / (2 * leg) for s in order[:leg]}
    w.update({s: 1.0 / (2 * leg) for s in order[-leg:]})
    return w


def strategy_schedule(p, leg, d_start, d_end, tables=None, av=None):
    """Denní rozvrh (h0, h0+24, {s: w}); cíl dne D = (1/K)·Σ tranší D−K+1 … D, jen symboly s open v 00:00 dne D."""
    tables = tables if tables is not None else X.day_tables(p)
    av = abnormal_volume(p, tables[0]) if av is None else av
    cache = {}
    out = []
    for d in range(d_start, d_end + 1):
        h0 = d * 24
        w = {}
        for k in range(K_HOLD):
            f = d - k
            if f not in cache:
                cache[f] = tranche(p, av, tables, f, leg)
            for s, v in cache[f].items():
                if p.present[h0, s]:
                    w[s] = w.get(s, 0.0) + v / K_HOLD
        w = {s: v for s, v in w.items() if abs(v) > 1e-15}
        out.append((h0, h0 + 24, w))
    return out


def av_lagret_spearman(p, av, tables, d_start, d_end):
    """Informačně (§5): průměrná průřezová Spearmanova korelace AV(s, D) s ln výnosem dne D−1 v U(D)."""
    complete, qvol30, hist = tables
    rs = []
    for d in range(d_start, d_end + 1):
        h_prev = (d - 1) * 24
        if h_prev < 0:
            continue
        uni = [s for s in X.universe(p, qvol30, hist, d) if np.isfinite(av[d, s]) and complete[d - 1, s]]
        if len(uni) < MIN_ELIGIBLE:
            continue
        a = np.array([av[d, s] for s in uni])
        r = np.array([math.log(p.close[h_prev + 23, s] / p.open[h_prev, s]) for s in uni])
        ra, rr = a.argsort().argsort().astype(float), r.argsort().argsort().astype(float)
        if ra.std() > 0 and rr.std() > 0:
            rs.append(float(np.corrcoef(ra, rr)[0, 1]))
    return float(np.mean(rs)) if rs else None


alpha_regression = SL.alpha_regression
