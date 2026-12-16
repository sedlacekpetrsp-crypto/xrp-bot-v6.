"""XS_SIZE_LIQUIDITY_1D — signál (pořadí likvidity v PIT top-30) a alfa vůči trhu. Výhradně PAPER, bez sítě.

Implementuje ZMRAZENÝ research/xs_size_liquidity/PROTOCOL.md (89ca955). Univerzum, simulace s náklady, nezávislý přepočet a
Newey–West jsou PŘEVZATY beze změny z research/xs_intraday_seasonality/engine.py (1a0df04); tady jen denní rozvrh vah a G8 regrese.
"""
import math

import numpy as np

from research.xs_intraday_seasonality import engine as X

LEG_MAIN = 6
LEG_NEIGH = (4, 8)
MIN_ELIGIBLE = 12
NW_LAG = 5


def strategy_schedule(p, leg, d_start, d_end, tables=None):
    """Denní rozvrh (h0, h0+24, {s: w}): long `leg` nejméně likvidních, short `leg` nejlikvidnějších z U(D).

    Pořadí = pořadí `X.universe` (30d quote volume sestupně, shoda abecedně). Způsobilý = open v hodině 00:00 dne D.
    """
    complete, qvol30, hist = tables if tables is not None else X.day_tables(p)
    out = []
    for d in range(d_start, d_end + 1):
        h0 = d * 24
        elig = [s for s in X.universe(p, qvol30, hist, d) if p.present[h0, s]]
        w = {}
        if len(elig) >= max(MIN_ELIGIBLE, 2 * leg):
            for s in elig[:leg]:                    # nejlikvidnější ⇒ short
                w[s] = -1.0 / (2 * leg)
            for s in elig[-leg:]:                   # nejméně likvidní ⇒ long
                w[s] = 1.0 / (2 * leg)
        out.append((h0, h0 + 24, w))
    return out


def alpha_regression(y, x, lag=NW_LAG):
    """OLS y = a + b·x; vrací (a, b, r2, NW t interceptu). Newey–West HAC (Bartlett) na kovarianční matici koeficientů."""
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float)
    n = len(y)
    if n < 5 or np.var(x) == 0:
        return 0.0, 0.0, 0.0, 0.0
    Xm = np.column_stack([np.ones(n), x])
    XtX_inv = np.linalg.inv(Xm.T @ Xm)
    beta = XtX_inv @ Xm.T @ y
    e = y - Xm @ beta
    u = Xm * e[:, None]
    S = u.T @ u
    for k in range(1, lag + 1):
        g = u[k:].T @ u[:-k]
        S += (1 - k / (lag + 1)) * (g + g.T)
    V = XtX_inv @ S @ XtX_inv
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - float(e @ e) / ss_tot if ss_tot > 0 else 0.0
    se_a = math.sqrt(V[0, 0]) if V[0, 0] > 0 else 0.0
    return float(beta[0]), float(beta[1]), r2, float(beta[0] / se_a) if se_a > 0 else 0.0
