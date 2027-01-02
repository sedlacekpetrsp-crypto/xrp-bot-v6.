"""XS_INTRADAY_SEASONALITY_4H — jádro (signál, PIT univerzum, simulace s náklady). Výhradně PAPER, bez sítě.

Implementuje ZMRAZENÝ research/xs_intraday_seasonality/PROTOCOL.md (b12bf8e). Interpretace míst, která protokol
nechává otevřená (zapsáno PŘED daty, jen konzervativní varianty):
- Výnos bloku (pro skóre) je definován jen, když existují všechny 4 hodinové svíčky bloku (open i close).
- „≥ 30 úplných dní dat před D“: úplný den = 24 hodinových svíček s open i close.
- 30d quote volume = součet quote volume hodinových svíček D−30 … D−1 (chybějící hodina = 0); tentýž údaj určuje pásmo skluzu
  (konvence LH-WHALE-MULTI: součet za 30 dní ≥ 1 mld / 0,3–1 mld / < 0,3 mld USD).
- Funding 0,01 % × |notional| za každé zúčtování 00/08/16 UTC, při kterém je noha otevřená (u 4h bloků = noha držená
  v bloku, který na zúčtování začíná, včetně nově otevřené — konzervativně, vždy náklad).
- Rebalanc: cílové váhy z equity na open bloku; náklad z |Δq|·cena (unášená váha vs cíl), tedy noha, která v koši
  zůstává, platí jen dorovnání.
- Chybějící hodinová svíčka během držení ⇒ noha se uzavře za poslední dostupný close (resp. open, chybí-li hned první
  close) s náklady fee + 0,10 % (× násobek nákladů) a zbytek bloku je bez ní; počítá se do podílu „missing legs“ (G1).
- Konec segmentu: likvidace všech noh za close poslední hodiny s běžnými náklady (segment končí v hotovosti).
"""
import math

import numpy as np

FEE = 0.00095
FUNDING = 0.0001
FORCED_SLIP = 0.0010
FUNDING_HOURS = (0, 8, 16)
BLOCK_H = 4
N_BLOCKS = 6
TOP_N = 30
LEG_N = 6
MIN_ELIGIBLE = 12
MIN_HIST_DAYS = 30
VOL_WIN = 30
STABLE_BASES = {"USDC", "BUSD", "TUSD", "FDUSD", "USDP", "DAI", "EUR", "GBP", "AEUR", "USDE", "PAX"}


def excluded(symbol):
    """PROTOCOL §2: jen *USDT, bez '_' (kvartální/indexové), bez stablecoinů a fiat základů."""
    if not symbol.endswith("USDT") or "_" in symbol:
        return True
    return symbol[:-4] in STABLE_BASES


def slip_rate(qvol30):
    return 0.0002 if qvol30 >= 1e9 else 0.0005 if qvol30 >= 3e8 else 0.0010


class Panel:
    """Hodinová mřížka od t0_ms (00:00 UTC), n_days dní; open/close/qvol tvaru (H, S), NaN = chybějící svíčka."""

    def __init__(self, symbols, t0_ms, open_, close, qvol):
        self.symbols = list(symbols)
        self.t0_ms = int(t0_ms)
        self.open = np.asarray(open_, dtype=float)
        self.close = np.asarray(close, dtype=float)
        self.qvol = np.asarray(qvol, dtype=float)
        H, S = self.open.shape
        assert H % 24 == 0 and S == len(self.symbols)
        self.H, self.S, self.D = H, S, H // 24
        self.present = np.isfinite(self.open) & np.isfinite(self.close) & (self.open > 0) & (self.close > 0)

    def hour_ms(self, h):
        return self.t0_ms + int(h) * 3_600_000


# ------------------------------------------------------------------ PIT univerzum
def day_tables(p):
    """complete (D,S) bool, qvol30 (D,S) = součet D−30…D−1, hist (D,S) = počet úplných dní před D."""
    pres = p.present.reshape(p.D, 24, p.S)
    complete = pres.all(axis=1)
    qv = np.where(np.isfinite(p.qvol), p.qvol, 0.0).reshape(p.D, 24, p.S).sum(axis=1)
    cq = np.vstack([np.zeros((1, p.S)), np.cumsum(qv, axis=0)])
    qvol30 = np.zeros((p.D, p.S))
    for d in range(p.D):
        lo = max(0, d - VOL_WIN)
        qvol30[d] = cq[d] - cq[lo]
    cc = np.vstack([np.zeros((1, p.S), dtype=int), np.cumsum(complete.astype(int), axis=0)])
    hist = cc[:-1]
    return complete, qvol30, hist


def universe(p, qvol30, hist, d):
    """Top 30 podle 30d quote volume mezi nevyloučenými symboly s ≥ 30 úplnými dny před D (shoda ⇒ abecedně)."""
    cand = [s for s in range(p.S) if not excluded(p.symbols[s]) and hist[d, s] >= MIN_HIST_DAYS]
    cand.sort(key=lambda s: (-qvol30[d, s], p.symbols[s]))
    return cand[:TOP_N]


# ------------------------------------------------------------------ signál
def block_returns(p):
    """(D, 6, S): ln(close poslední hodiny / open první hodiny), NaN pokud chybí kterákoli ze 4 svíček."""
    o = p.open.reshape(p.D, N_BLOCKS, BLOCK_H, p.S)
    c = p.close.reshape(p.D, N_BLOCKS, BLOCK_H, p.S)
    full = p.present.reshape(p.D, N_BLOCKS, BLOCK_H, p.S).all(axis=2)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.log(c[:, :, -1, :] / o[:, :, 0, :])
    return np.where(full, r, np.nan)


def scores(br, L):
    """(D, 6, S): průměr br ve dnech D−L … D−1; NaN, pokud kterákoli z L hodnot chybí (nebo D < L)."""
    D = br.shape[0]
    ok = np.isfinite(br)
    v = np.where(ok, br, 0.0)
    cs = np.concatenate([np.zeros((1,) + br.shape[1:]), np.cumsum(v, axis=0)])
    cn = np.concatenate([np.zeros((1,) + br.shape[1:], dtype=int), np.cumsum(ok.astype(int), axis=0)])
    out = np.full(br.shape, np.nan)
    for d in range(L, D):
        n = cn[d] - cn[d - L]
        m = (cs[d] - cs[d - L]) / L
        out[d] = np.where(n == L, m, np.nan)
    return out


def strategy_schedule(p, L, d_start, d_end, tables=None, br=None):
    """Rebalance pro dny d_start … d_end (včetně): seznam (h0, h1, {s: w})."""
    complete, qvol30, hist = tables if tables is not None else day_tables(p)
    br = block_returns(p) if br is None else br
    sc = scores(br, L)
    out = []
    for d in range(d_start, d_end + 1):
        uni = universe(p, qvol30, hist, d)
        for b in range(N_BLOCKS):
            h0 = d * 24 + b * BLOCK_H
            elig = [s for s in uni if np.isfinite(sc[d, b, s]) and p.present[h0, s]]
            w = {}
            if len(elig) >= MIN_ELIGIBLE:
                order = sorted(elig, key=lambda s: (sc[d, b, s], p.symbols[s]))
                for s in order[:LEG_N]:
                    w[s] = -1.0 / (2 * LEG_N)
                for s in order[-LEG_N:]:
                    w[s] = 1.0 / (2 * LEG_N)
            out.append((h0, h0 + BLOCK_H, w))
    return out


def benchmark_schedule(p, d_start, d_end, tables=None):
    """Rovnovážný long top-30 PIT, denně rebalancovaný na 00:00 UTC (G7, informačně)."""
    complete, qvol30, hist = tables if tables is not None else day_tables(p)
    out = []
    for d in range(d_start, d_end + 1):
        h0 = d * 24
        uni = [s for s in universe(p, qvol30, hist, d) if p.present[h0, s]]
        w = {s: 1.0 / len(uni) for s in uni} if uni else {}
        out.append((h0, h0 + 24, w))
    return out


# ------------------------------------------------------------------ simulace
def simulate(p, schedule, mult=1.0, qvol30=None, capital=10_000.0, log=True):
    """Kvantitová simulace. Vrací dict: blocks (h0,h1,E_prev,gross,cost,E_end,n_legs), trades (řádky ledgeru),
    legs, missing_legs. Ledger: (seq, t_ms, symbol, kind, dq, price, cost, equity) — kind TRADE/FORCED/FUNDING/MARK/EQ."""
    if qvol30 is None:
        qvol30 = day_tables(p)[1]
    q = np.zeros(p.S)
    cash = float(capital)
    E_prev = float(capital)
    blocks, rows = [], []
    legs = missing = 0
    seq = 0

    def rec(t, s, kind, dq, price, cost, eq=""):
        nonlocal seq
        if log:
            rows.append((seq, t, p.symbols[s] if s is not None else "", kind, dq, price, cost, eq))
        seq += 1

    def trade(t, s, dq, price, rate):
        nonlocal cash
        notional = abs(dq) * price
        cost = notional * rate * mult
        cash -= dq * price + cost
        q[s] += dq
        rec(t, s, "TRADE", dq, price, cost)
        return cost

    last = len(schedule) - 1
    for k, (h0, h1, w) in enumerate(schedule):
        d = h0 // 24
        t0 = p.hour_ms(h0)
        cost_blk = 0.0
        # nohy bez open na h0 (mezera hned po minulém bloku) ⇒ nucené uzavření za poslední dostupný close
        for s in np.nonzero(q)[0]:
            if not p.present[h0, s]:
                px = p.close[h0 - 1, s] if h0 > 0 and np.isfinite(p.close[h0 - 1, s]) else p.open[h0 - 1, s]
                c = abs(q[s]) * px * (FEE + FORCED_SLIP) * mult
                cash += q[s] * px - c
                rec(t0, s, "FORCED", -q[s], px, c)
                q[s] = 0.0
                cost_blk += c
                missing += 1
        E = cash + float(sum(q[s] * p.open[h0, s] for s in np.nonzero(q)[0]))
        for s in sorted(set(np.nonzero(q)[0]) | set(w), key=lambda s: p.symbols[s]):
            tgt = w.get(s, 0.0) * E / p.open[h0, s]
            dq = tgt - q[s]
            if abs(dq) * p.open[h0, s] > 1e-9:
                cost_blk += trade(t0, s, dq, p.open[h0, s], FEE + slip_rate(qvol30[d, s]))
        held = [s for s in np.nonzero(q)[0]]
        legs += len(held)
        # držení: zúčtování fundingu a kontrola chybějících hodin
        for h in range(h0, h1):
            if h % 24 in FUNDING_HOURS:
                for s in np.nonzero(q)[0]:
                    if p.present[h, s]:
                        c = abs(q[s]) * p.open[h, s] * FUNDING * mult
                        cash -= c
                        rec(p.hour_ms(h), s, "FUNDING", 0.0, p.open[h, s], c)
                        cost_blk += c
            for s in np.nonzero(q)[0]:
                if not p.present[h, s]:
                    px = p.close[h - 1, s] if h > h0 else p.open[h0, s]
                    c = abs(q[s]) * px * (FEE + FORCED_SLIP) * mult
                    cash += q[s] * px - c
                    rec(p.hour_ms(h), s, "FORCED", -q[s], px, c)
                    q[s] = 0.0
                    cost_blk += c
                    missing += 1
        t_end = p.hour_ms(h1) - 1
        if k == last:
            for s in sorted(np.nonzero(q)[0], key=lambda s: p.symbols[s]):
                cost_blk += trade(t_end, s, -q[s], p.close[h1 - 1, s], FEE + slip_rate(qvol30[d, s]))
                q[s] = 0.0
        for s in np.nonzero(q)[0]:
            rec(t_end, s, "MARK", 0.0, p.close[h1 - 1, s], 0.0)
        E_end = cash + float(sum(q[s] * p.close[h1 - 1, s] for s in np.nonzero(q)[0]))
        rec(t_end, None, "EQ", 0.0, 0.0, 0.0, E_end)
        gross = (E_end - E_prev + cost_blk) / E_prev
        blocks.append((h0, h1, E_prev, gross, cost_blk / E_prev, E_end, len(held)))
        E_prev = E_end
    return {"blocks": blocks, "trades": rows, "legs": legs, "missing_legs": missing, "capital": capital}


def replay(rows, capital=10_000.0):
    """Nezávislý přepočet jen z ledgeru: hotovost, množství a equity v řádcích EQ. Vrací max |odchylka| relativně."""
    cash = float(capital)
    q, mark = {}, {}
    err = 0.0
    for _, _, sym, kind, dq, price, cost, eq in rows:
        if kind in ("TRADE", "FORCED"):
            cash -= float(dq) * float(price) + float(cost)
            q[sym] = q.get(sym, 0.0) + float(dq)
            if abs(q[sym]) * float(price) < 1e-9:           # nula v notional (ne v kusech: ceny 1e-8 … 1e5)
                q.pop(sym)
        elif kind == "FUNDING":
            cash -= float(cost)
        elif kind == "MARK":
            mark[sym] = float(price)
        elif kind == "EQ":
            e = cash + sum(v * mark[s] for s, v in q.items())
            err = max(err, abs(e - float(eq)) / max(abs(float(eq)), 1e-12))
            mark = {}
    return err, cash, q


def daily_equity(res):
    """Equity na konci každého dne (bloky končící v 24:00), včetně počátečního kapitálu."""
    out = [res["capital"]]
    for h0, h1, _, _, _, e, _ in res["blocks"]:
        if h1 % 24 == 0:
            out.append(e)
    return np.array(out)


def max_dd(eq):
    eq = np.asarray(eq, dtype=float)
    peak = np.maximum.accumulate(eq)
    return float((1 - eq / peak).max())


def newey_west_t(x, lag=6):
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 3:
        return 0.0
    m = x.mean()
    e = x - m
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        g = float(e[k:] @ e[:-k]) / n
        s += 2 * (1 - k / (lag + 1)) * g
    return float(m / math.sqrt(s / n)) if s > 0 else 0.0
