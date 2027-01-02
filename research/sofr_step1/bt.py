"""SOFR_UPPER_TAIL_FUNDING_STRESS_1D — krok 1 (PAPER výkonnostní backtest). FROZEN podle research/sofr_step1/PROTOCOL.md.

Výhradně PAPER, žádné objednávky, žádné klíče. Signál = zmrazený krok 0 (raw ALFRED CSV `c671aafa`, SHA = REF_SHA Dot),
přepočtený frozen kódem `research/sofr_step0/step0.py` (bez sítě). Ceny = Binance Vision spot BTCUSDT 1h (monthly zip +
.CHECKSUM), jen v GitHub Actions a jen po exact GO Dot/ChatGPT k commitu (rozhodnutí vlastníka 2026-12-30).
Dvoufázově: ceny validace + holdoutu se nestáhnou ani nespočtou, dokud na ladění neprojde G1L + G0 + G0R.
    python -I research/sofr_step1/bt.py run --outdir DIR
    python -I research/sofr_step1/bt.py recount --outdir DIR
"""
import argparse
import bisect
import calendar
import csv
import gzip
import hashlib
import io
import json
import math
import os
import random
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date, timedelta
from fractions import Fraction
from statistics import NormalDist

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from research.sofr_step0 import step0 as S0  # noqa: E402  (FROZEN 1da48efb: parser, páry, inovace, w, N_eff)

RAW_DIR = os.path.join(ROOT, 'research', 'sofr_step0', 'run', 'raw')
LAD_END = date(2023, 1, 1)             # rozhodnutí < LAD_END = ladění
CUT = S0.CUT                           # 2024-11-14: rozhodnutí ≥ CUT = holdout (jako krok 0)
END_D = date(2026, 10, 1)              # poslední P/L den (poslední možné rozhodnutí; cena D+1 06:00 = 2026-10-02)
STALE_MAX = 4                          # kalendářní dny od posledního rozhodnutí; > 4 ⇒ nečekaný výpadek ⇒ hotovost
EXEC_H = 6                             # rebalance = open 1h svíčky D 06:00 UTC (první celá hodina po rozhodnutí 05:05)
SIDE_COST = 0.00115                    # 9,5 bp fee + 2 bp skluz/half-spread na stranu a jednotku obratu (×1 = 23 bp RT)
COST_K = (1, 2, 3)
NW_LAG, SR_VAR_ANN, N_TRIALS = 5, 0.5, 499
VARIANTS = ('primary', 'rate_change', 'calendar')
POWER_DAYS = {'lad': 700, 'val': 500, 'hold': 400}
POWER_NEFF = {'lad': 150, 'val': 150, 'hold': 75}
LIMITS = {'forced': 0.01, 'stale': 0.03}
G0R_T = 1.65
BOOT_L, BOOT_B, SEED = (5, 10, 20), 2000, 20270102
G5_YEARS = (2021, 2022, 2023, 2024)
HOUR_MS, DAY_MS = 3_600_000, 86_400_000
VISION = 'https://data.binance.vision/'
KEY = 'data/spot/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-{}.zip'


# ---------------------------------------------------------------- signál (bez cen)
def load_raw(raw_dir=RAW_DIR):
    """12 zmrazených CSV kroku 0; SHA-256 musí přesně odpovídat S0.REF_SHA (jinak výjimka = SOURCE stop)."""
    raw = {}
    for s in S0.SERIES:
        for n, _, _ in S0.CHUNKS:
            data = open(os.path.join(raw_dir, f'{s}_{n}.csv'), 'rb').read()
            if hashlib.sha256(data).hexdigest() != S0.REF_SHA[(s, n)]:
                raise ValueError(f'SOURCE mismatch {s}/{n}')
            raw[(s, n)] = data
    return raw


def rate_change_weights(inn):
    """Baseline rate_change: tatáž transformace jako w (midrank vs 180 předchozích platných), ale na ΔSOFR (bp)
    místo inovace spreadu. Stejné inovace ⇒ stejné warmup, rozhodnutí i stale pravidlo."""
    hist = []
    for e in inn:
        if len(hist) >= S0.WARMUP:
            win = sorted(hist[-S0.WARMUP:])
            lt, le = bisect.bisect_left(win, e['dmed_bps']), bisect.bisect_right(win, e['dmed_bps'])
            e['w_rc'] = 1 - Fraction(lt + le, 2 * S0.WARMUP)
        else:
            e['w_rc'] = None
        hist.append(e['dmed_bps'])
    return inn


def signal(raw_dir=RAW_DIR):
    """Inovace + w (frozen krok 0) + w_rc. Kalendářní příznaky kroku 0 (z ex-post dalšího obs) se NEpoužívají."""
    raw = load_raw(raw_dir)
    merged = [S0.merge_rows([S0.parse_csv(raw[(s, n)], s) for n, _, _ in S0.CHUNKS])[0] for s in S0.SERIES]
    return rate_change_weights(S0.add_weights(S0.innovations(S0.build_pairs(*merged))))


def decisions(inn):
    """Seřazené (datum rozhodnutí, w primary, w rate_change) po warmup. Rozhodnutí = release + 1 den (05:05 UTC)."""
    out = [(e['decision'], float(e['w']), float(e['w_rc'])) for e in inn if e['w'] is not None]
    ds = [d for d, _, _ in out]
    if ds != sorted(ds) or len(set(ds)) != len(ds):
        raise ValueError('rozhodnutí nejsou striktně rostoucí')
    return out


def calendar_segment(d):
    return 'lad' if d < LAD_END else ('val' if d < CUT else 'hold')


def period_end_window(d):
    """Předem známý kalendář (bez dat SOFR): poslední 2 kalendářní dny měsíce (4 u konce čtvrtletí) a první
    2 kalendářní dny měsíce."""
    last = calendar.monthrange(d.year, d.month)[1]
    tail = 4 if d.month in (3, 6, 9, 12) else 2
    return d.day > last - tail or d.day <= 2


def plan_days(dec, end=END_D):
    """P/L dny D (kalendářní, 06:00 D → 06:00 D+1) od prvního rozhodnutí po warmup do end. Cíl = w posledního
    rozhodnutí s datem ≤ D; je-li starší než STALE_MAX dní ⇒ 0 (hotovost, `stale`). Segment = segment řídicího
    rozhodnutí; liší-li se od kalendářního segmentu D ⇒ `purge` (P/L přes hranici se nepočítá nikam)."""
    ds = [d for d, _, _ in dec]
    out = []
    d = ds[0]
    while d <= end:
        i = bisect.bisect_right(ds, d) - 1
        dd, wp, wr = dec[i]
        stale = (d - dd).days > STALE_MAX
        seg = calendar_segment(dd)
        if seg != calendar_segment(d):
            seg = 'purge'
        out.append({'D': d, 'dec': dd, 'seg': seg, 'stale': stale,
                    't': {'primary': 0.0 if stale else wp, 'rate_change': 0.0 if stale else wr,
                          'calendar': 0.0 if period_end_window(d) else 1.0}})
        d += timedelta(days=1)
    return out


# ---------------------------------------------------------------- ceny
def ts_ms(raw):
    v = int(raw)
    return v // 1000 if v > 10 ** 14 else v   # Binance spot od 2025 v µs



def parse_1h(text):
    """Binance spot 1h CSV → {open_time_ms: open}; jen konečné kladné ceny, zarovnané na hodinu. Duplicitní čas
    s jinou cenou ⇒ výjimka (fail-closed)."""
    out = {}
    for line in text.splitlines():
        f = line.split(',')
        if len(f) < 5 or not f[0].strip().isdigit():
            continue
        t = ts_ms(f[0])
        o = float(f[1])
        if t % HOUR_MS == 0 and math.isfinite(o) and o > 0:
            if t in out and out[t] != o:
                raise ValueError(f'duplicitní 1h svíčka {t}')
            out[t] = o
    return out


def exec_mark(bars, d):
    """Vykonatelná značka dne D: open svíčky D 06:00 UTC; chybí ⇒ první open v (06:00, 24:00) D (`forced`, skutečný
    čas se zapíše); nic ⇒ None. Nikdy cena před 06:00. Vrací (cena, ts_ms, forced) | None."""
    base = (d - date(1970, 1, 1)).days * DAY_MS
    for h in range(EXEC_H, 24):
        t = base + h * HOUR_MS
        if t in bars:
            return bars[t], t, h != EXEC_H
    return None


def months_for(d0, d1):
    out, y, m = [], d0.year, d0.month
    while (y, m) <= (d1.year, d1.month):
        out.append(f'{y:04d}-{m:02d}')
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def http_get(url, tries=4):   # pragma: no cover - síť jen v CI
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'xrp-bot-v6-paper'}),
                                        timeout=120) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return 404, b''
            err = e.code
        except Exception as e:   # noqa: BLE001
            err = repr(e)
        time.sleep(3 * (i + 1))
    return err, b''


def fetch_month(ym, getter=http_get):
    """Zip + .CHECKSUM; neshoda/chyba ⇒ (None, záznam) — fail-closed."""
    key = KEY.format(ym)
    st, z = getter(VISION + key)
    if st != 200:
        return None, {'key': key, 'status': st, 'match': False}
    st2, ck = getter(VISION + key + '.CHECKSUM')
    sha = hashlib.sha256(z).hexdigest()
    exp = ck.decode().split()[0] if st2 == 200 and ck else None
    rec = {'key': key, 'status': st, 'sha256': sha, 'checksum': exp, 'match': exp == sha}
    if exp != sha:
        return None, rec
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        return zf.read(zf.namelist()[0]).decode(), rec


def load_prices(months, getter=http_get, bars=None):
    """Každý měsíc se stáhne právě jednou; fáze 2 dostane jen měsíce, které fáze 1 nemá (R1 MAJOR 3)."""
    bars = {} if bars is None else bars
    recs = []
    for ym in months:
        text, rec = fetch_month(ym, getter)
        recs.append(rec)
        if text is not None:
            for t, o in parse_1h(text).items():
                if t in bars and bars[t] != o:
                    raise ValueError(f'konflikt značky {t}')
                bars[t] = o
    return bars, recs


def build_px(bars, days):
    """Značky pro všechna D a D+1 fáze. Vrací (px {D: (cena, ts, forced)}, chybějící data). Jakákoli chybějící
    značka ⇒ fáze INCONCLUSIVE bez měření (R1 BLOCKER 2: žádný budoucí skip ani nulový P/L)."""
    need = sorted({d['D'] for d in days} | {d['D'] + timedelta(days=1) for d in days})
    px, missing = {}, []
    for D in need:
        m = exec_mark(bars, D)
        if m is None:
            missing.append(str(D))
        else:
            px[D] = m
    return px, missing


# ---------------------------------------------------------------- simulace (driftované váhy, netting)
def simulate(days, px, key, k=1, const=None, drift0=0.0):
    """Denní P/L. Na začátku dne D v čase značky D rebalance z driftované váhy na cíl (obrat |t − drift|), náklad
    = obrat × SIDE_COST × k z kapitálu, pak výnos t·R (R = p(D+1)/p(D) − 1; forced značka ⇒ interval nestejné délky,
    čas v knize). Chybějící značka ⇒ KeyError (k tomu nesmí dojít: build_px ⇒ INCONCLUSIVE předem). Start z hotovosti
    (strategie) / z w̄ (exposure-matched); bez závěrečného uzavření. Hotovost nese 0 %."""
    rows, drift = [], drift0
    for d in days:
        t = const if const is not None else d['t'][key]
        (p0, ts0, f0), (p1, ts1, f1) = px[d['D']], px[d['D'] + timedelta(days=1)]
        R = p1 / p0 - 1
        turn = abs(t - drift)
        g = t * R
        drift_out = t * (1 + R) / (1 + g) if 1 + g > 0 else 0.0
        cost = turn * SIDE_COST * k
        net = (1 - cost) * (1 + g) - 1
        rows.append({'D': d['D'], 'seg': d['seg'], 't': t, 'drift_in': drift, 'ts0': ts0, 'p0': p0, 'f0': f0,
                     'ts1': ts1, 'p1': p1, 'f1': f1, 'R': R, 'gross': g, 'turn': turn, 'cost': cost, 'net': net})
        drift = drift_out
    return rows


def seg_rows(rows, seg):
    return [r for r in rows if r['seg'] == seg]


# ---------------------------------------------------------------- statistiky
def newey_west_t(x, lag=NW_LAG):
    n = len(x)
    if n < 3:
        return 0.0
    m = sum(x) / n
    e = [v - m for v in x]
    s = sum(v * v for v in e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * sum(e[i] * e[i - k] for i in range(k, n)) / n
    return m / math.sqrt(s / n) if s > 0 else 0.0


def dsr(r, n_trials=N_TRIALS, sr_var_ann=SR_VAR_ANN):
    nd = NormalDist()
    T = len(r)
    if T < 3:
        return 0.0
    m = sum(r) / T
    sd = math.sqrt(sum((v - m) ** 2 for v in r) / (T - 1))
    if sd == 0:
        return 0.0
    sr = m / sd
    z = [(v - m) / sd for v in r]
    skew, kurt = sum(v ** 3 for v in z) / T, sum(v ** 4 for v in z) / T
    g = 0.5772156649
    sr0 = math.sqrt(sr_var_ann / 365) * ((1 - g) * nd.inv_cdf(1 - 1 / n_trials)
                                          + g * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr * sr, 1e-12))
    return nd.cdf((sr - sr0) * math.sqrt(T - 1) / den)


def max_dd(rets):
    eq, peak, dd = 1.0, 1.0, 0.0
    for v in rets:
        eq *= 1 + v
        peak = max(peak, eq)
        dd = max(dd, 1 - eq / peak)
    return dd


def sharpe(r):
    n = len(r)
    if n < 3:
        return 0.0
    m = sum(r) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in r) / (n - 1))
    return m / sd * math.sqrt(365) if sd > 0 else 0.0


def ols_alpha(y, x, lag=NW_LAG):
    """OLS y = α + βx; t(α) z HAC (Bartlett, lag 5, bez small-sample korekce) přes vliv interceptu
    a_i = 1/n − x̄(x_i − x̄)/Sxx, tj. včetně nejistoty odhadnutého sklonu (R1 BLOCKER 1). Degenerace
    (n < 3, Sxx = 0, V ≤ 0, nekonečno) ⇒ (α|0, 0) fail-closed."""
    n = len(y)
    if n < 3 or n != len(x):
        return 0.0, 0.0
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    if not sxx > 0 or not math.isfinite(sxx):
        return 0.0, 0.0
    b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sxx
    a = my - b * mx
    u = [(1 / n - mx * (xi - mx) / sxx) * (yi - a - b * xi) for xi, yi in zip(x, y)]
    v = sum(w * w for w in u)
    for k in range(1, lag + 1):
        v += 2 * (1 - k / (lag + 1)) * sum(u[i] * u[i - k] for i in range(k, n))
    if not v > 0 or not math.isfinite(v):
        return a, 0.0
    return a, a / math.sqrt(v)


def block_boot_p(x, L, B=BOOT_B, seed=SEED):
    """Jednostranné p pohyblivého blokového bootstrapu: podíl průměrů centrované řady ≥ pozorovaný průměr."""
    n = len(x)
    if n < 2 * L:
        return 1.0
    m = sum(x) / n
    c = [v - m for v in x]
    rng = random.Random(seed + L)
    nb = -(-n // L)
    hits = 0
    for _ in range(B):
        s, cnt = 0.0, 0
        for _ in range(nb):
            j = rng.randrange(n - L + 1)
            take = min(L, n - cnt)
            s += sum(c[j:j + take])
            cnt += take
        if s / n >= m:
            hits += 1
    return (hits + 1) / (B + 1)


def mean(x):
    return sum(x) / len(x) if x else 0.0


def seg_eval(sim, days, seg, px):
    """Statistiky segmentu pro všechny varianty a k. TV = varianta − exposure-matched konstantní mix (w̄ segmentu
    ex post, denně rebalancovaný, stejné náklady, start z w̄) — popisný srovnávací benchmark, ne ex-ante realizovatelná
    strategie. Absolutní čistý výsledek (net_cum_log) se hodnotí zvlášť (G9)."""
    sd = [d for d in days if d['seg'] == seg]
    out = {'days': len(sd), 'stale': sum(d['stale'] for d in sd),
           'forced_marks': sum(1 for d in sd if px[d['D']][2])}
    for v in VARIANTS:
        rows = {k: seg_rows(sim[v][k], seg) for k in COST_K}
        wbar = mean([r['t'] for r in rows[1]])
        em = {k: simulate(sd, px, v, k, const=wbar, drift0=wbar) for k in COST_K}
        tvg = [a['gross'] - b['gross'] for a, b in zip(rows[1], em[1])]
        vo = {'wbar': wbar, 'tv_gross_mean': mean(tvg), 'tv_gross_nw_t': newey_west_t(tvg),
              'outcome_neff': S0.neff(tvg), 'cost1_mean': mean([r['cost'] for r in rows[1]]),
              'cost1_em_mean': mean([r['cost'] for r in em[1]]),
              'bh_sharpe': sharpe([r['R'] for r in rows[1]]), 'bh_max_dd': max_dd([r['R'] for r in rows[1]]),
              'bh_cum_log': sum(math.log1p(r['R']) for r in rows[1])}
        for k in COST_K:
            s = [r['net'] for r in rows[k]]
            e = [r['net'] for r in em[k]]
            vo[f'x{k}'] = {'net_mean': mean(s), 'em_net_mean': mean(e), 'tv_net_mean': mean([a - b for a, b in zip(s, e)]),
                           'tv_cum_log': sum(math.log1p(a) for a in s) - sum(math.log1p(b) for b in e),
                           'net_cum_log': sum(math.log1p(a) for a in s), 'sharpe': sharpe(s), 'em_sharpe': sharpe(e),
                           'max_dd': max_dd(s), 'em_max_dd': max_dd(e)}
        vo['_tv_net'] = {k: [a['net'] - b['net'] for a, b in zip(rows[k], em[k])] for k in COST_K}
        vo['_tv_gross'] = tvg
        vo['_D'] = [r['D'] for r in rows[1]]
        out[v] = vo
    return out


# ---------------------------------------------------------------- brány (PROTOCOL §6)
def g1_segment(ev, seg):
    n = ev['days']
    return {
        f'{seg}_days': n >= POWER_DAYS[seg],
        f'{seg}_outcome_neff': ev['primary']['outcome_neff'] >= POWER_NEFF[seg],
        f'{seg}_forced': n > 0 and ev['forced_marks'] / n <= LIMITS['forced'],
        f'{seg}_stale': n > 0 and ev['stale'] / n <= LIMITS['stale'],
    }


def gate_g0(lad):
    p = lad['primary']
    dc = p['cost1_mean'] - p['cost1_em_mean']
    return {'G0_edge_ge_3cost': p['tv_gross_mean'] >= 3 * max(dc, 0.0), 'G0_edge_pos': p['tv_gross_mean'] > 0,
            'G0_nw_t_ge_2': p['tv_gross_nw_t'] >= 2, 'delta_cost1_mean': dc,
            'tv_gross_mean': p['tv_gross_mean'], 'tv_gross_nw_t': p['tv_gross_nw_t']}


def gate_g0r(lad):
    p = lad['primary']
    out = {}
    for b in ('rate_change', 'calendar'):
        out[f'G0R_net1_gt_{b}'] = p['x1']['tv_net_mean'] > lad[b]['x1']['tv_net_mean']
        a, t = ols_alpha(p['_tv_gross'], lad[b]['_tv_gross'])
        out[f'G0R_alpha_{b}'] = a
        out[f'G0R_alpha_t_{b}'] = t
        out[f'G0R_alpha_ok_{b}'] = a > 0 and t >= G0R_T
    return out


def later_gates(ev):
    val, hold, lad = ev['val'], ev['hold'], ev['lad']
    pv, ph = val['primary'], hold['primary']
    g = {
        'G2_val_tv_cum_log_x2_pos': pv['x2']['tv_cum_log'] > 0,
        'G2_val_sharpe_gt_em_x2': pv['x2']['sharpe'] > pv['x2']['em_sharpe'],
        'G3_hold_tv_cum_log_x2_pos': ph['x2']['tv_cum_log'] > 0,
        'G3_hold_gross_sign_as_lad': (ph['tv_gross_mean'] > 0) == (lad['primary']['tv_gross_mean'] > 0),
        'G4_dsr_val_x2': dsr(pv['_tv_net'][2]),
        'G6_dd_val': pv['x2']['max_dd'] <= pv['x2']['em_max_dd'],
        'G6_dd_hold': ph['x2']['max_dd'] <= ph['x2']['em_max_dd'],
        'G7_val_tv_cum_log_x3_pos': pv['x3']['tv_cum_log'] > 0,
        'G9_val_net_cum_log_x2_pos': pv['x2']['net_cum_log'] > 0,
        'G9_hold_net_cum_log_x2_pos': ph['x2']['net_cum_log'] > 0,
    }
    g['G4_dsr_ok'] = g['G4_dsr_val_x2'] >= 0.95
    yrs = {}
    for seg in ('lad', 'val'):
        p = ev[seg]['primary']
        for D, v in zip(p['_D'], p['_tv_net'][2]):
            if D.year in G5_YEARS:
                yrs[D.year] = yrs.get(D.year, 0.0) + v
    g['G5_years'] = {str(y): yrs.get(y, 0.0) for y in G5_YEARS}
    g['G5_ok'] = sum(yrs.get(y, 0.0) > 0 for y in G5_YEARS) >= 3
    g['G8_boot_p'] = {str(L): block_boot_p(pv['_tv_net'][2], L) for L in BOOT_L}
    g['G8_ok'] = all(p <= 0.05 for p in g['G8_boot_p'].values())
    return g


LATER_KEYS = ('G2_val_tv_cum_log_x2_pos', 'G2_val_sharpe_gt_em_x2', 'G3_hold_tv_cum_log_x2_pos',
              'G3_hold_gross_sign_as_lad', 'G4_dsr_ok', 'G5_ok', 'G6_dd_val', 'G6_dd_hold',
              'G7_val_tv_cum_log_x3_pos', 'G8_ok')
G9_KEYS = ('G9_val_net_cum_log_x2_pos', 'G9_hold_net_cum_log_x2_pos')


def verdict(g1, g0, g0r, later):
    if not all(v for v in g1.values()):
        return 'INCONCLUSIVE'
    if not (g0['G0_edge_ge_3cost'] and g0['G0_edge_pos'] and g0['G0_nw_t_ge_2']):
        return 'NO-GO'
    if not all(g0r[f'G0R_net1_gt_{b}'] and g0r[f'G0R_alpha_ok_{b}'] for b in ('rate_change', 'calendar')):
        return 'NO-GO'
    if later is None:
        return 'PHASE2_PENDING'
    if not all(later[k] for k in LATER_KEYS):
        return 'NO-GO'
    return 'GO_FORWARD_PAPER_ONLY' if all(later[k] for k in G9_KEYS) else 'OVERLAY_ONLY_NOT_PROFIT'


# ---------------------------------------------------------------- běh
def run_all(days, px):
    return {v: {k: simulate(days, px, v, k) for k in COST_K} for v in VARIANTS}


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if not str(k).startswith('_')}
    return o


LEDGER_COLS = ['variant', 'k', 'D', 'seg', 't', 'drift_in', 'ts0', 'p0', 'f0', 'ts1', 'p1', 'f1', 'R', 'gross', 'turn',
               'cost', 'net']


def write_trades(path, sim):
    with gzip.open(path, 'wt', newline='') as f:
        w = csv.writer(f)
        w.writerow(LEDGER_COLS)
        for v in VARIANTS:
            for k in COST_K:
                for r in sim[v][k]:
                    w.writerow([v, k] + [repr(r[c]) if isinstance(r[c], float) else str(r[c]) for c in LEDGER_COLS[2:]])


def _phase(days, segs, bars):
    px, missing = build_px(bars, days)
    if missing:
        return None, px, missing, None
    sim = run_all(days, px)
    return sim, px, missing, {s: seg_eval(sim, days, s, px) for s in segs}


def run(outdir, getter=http_get, raw_dir=RAW_DIR):
    os.makedirs(outdir, exist_ok=True)
    dec = decisions(signal(raw_dir))
    days = plan_days(dec)
    res = {'n_trials': N_TRIALS, 'decisions': len(dec), 'first_decision': str(dec[0][0]), 'pl_days': len(days),
           'segments': {s: sum(d['seg'] == s for d in days) for s in ('lad', 'val', 'hold', 'purge')},
           'pit': 'DATE_WITNESS_RECEIPT_UNPROVEN', 'G0': None, 'G0R': None, 'later': None, 'phase2': None}
    # ---- fáze 1: jen ceny ladění (P/L dny D < LAD_END ⇒ značky do LAD_END 06:00 ⇒ měsíce do 2023-01)
    lad_days = [d for d in days if d['D'] < LAD_END]
    bars, recs = load_prices(months_for(lad_days[0]['D'], LAD_END), getter)
    g1 = {'checksum_all': bool(recs) and all(r['match'] for r in recs)}
    sim, px, missing, ev = _phase(lad_days, ('lad',), bars) if g1['checksum_all'] else (None, {}, ['checksum'], None)
    g1['marks_complete'] = not missing
    res['missing_marks'] = missing
    status = 'INCONCLUSIVE'
    if ev is not None:
        g1.update(g1_segment(ev['lad'], 'lad'))
        g0, g0r = gate_g0(ev['lad']), gate_g0r(ev['lad'])
        res['G0'], res['G0R'] = g0, g0r
        status = verdict(g1, g0, g0r, None)
    if status == 'PHASE2_PENDING':
        # ---- fáze 2: validace + holdout (jen po G1L + G0 + G0R); jen dosud nestažené měsíce
        have = {r['key'] for r in recs}
        more = [m for m in months_for(LAD_END, END_D + timedelta(days=1)) if KEY.format(m) not in have]
        bars, recs2 = load_prices(more, getter, bars)
        recs += recs2
        g1['checksum_all'] = all(r['match'] for r in recs)
        sim2, px2, missing2, ev2 = _phase(days, ('lad', 'val', 'hold'), bars) if g1['checksum_all'] \
            else (None, {}, ['checksum'], None)
        g1['marks_complete'] = not missing2
        res['missing_marks'] = missing2
        status = 'INCONCLUSIVE'
        if ev2 is not None:
            g0b, g0rb = gate_g0(ev2['lad']), gate_g0r(ev2['lad'])
            g1['phase_consistent'] = _same(g0, g0b) and _same(g0r, g0rb)
            for s in ('lad', 'val', 'hold'):
                g1.update(g1_segment(ev2[s], s))
            later = later_gates(ev2)
            res['later'] = later
            res['phase2'] = {'G0': g0b, 'G0R': g0rb}
            status = verdict(g1, g0b, g0rb, later)
            sim, px, ev = sim2, px2, ev2
        else:
            sim, ev = None, None
    res.update({'status': status, 'G1': g1, 'segments_eval': strip(ev) if ev else {}, 'sources': recs})
    if sim is not None:
        write_trades(os.path.join(outdir, 'trades.csv.gz'), sim)
        with open(os.path.join(outdir, 'marks.csv'), 'w', newline='') as f:   # evidence značek (R3) pro source recount
            w = csv.writer(f)
            w.writerow(['D', 'ts', 'price', 'forced'])
            for D in sorted(px):
                w.writerow([D, px[D][1], repr(px[D][0]), px[D][2]])
    with open(os.path.join(outdir, 'days.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['D', 'decision', 'seg', 'stale', 't_primary', 't_rate_change', 't_calendar'])
        for d in days:
            w.writerow([d['D'], d['dec'], d['seg'], d['stale'], repr(d['t']['primary']), repr(d['t']['rate_change']),
                        repr(d['t']['calendar'])])
    json.dump(res, open(os.path.join(outdir, 'results.json'), 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('status', 'G1', 'G0', 'G0R', 'later', 'missing_marks')}, indent=1,
                     default=str))
    return res


def _same(a, b, tol=1e-12):
    if a.keys() != b.keys():
        return False
    for k in a:
        x, y = a[k], b[k]
        if isinstance(x, bool) or isinstance(y, bool):
            if x != y:
                return False
        elif abs(x - y) > tol:
            return False
    return True


def main():   # pragma: no cover
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['run', 'recount', 'verify-sources'])
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args()
    if a.mode == 'run':
        run(a.outdir)
        return 0
    from research.sofr_step1 import recount as RC
    if a.mode == 'verify-sources':
        return RC.verify_sources(a.outdir)
    return RC.recount(a.outdir)


if __name__ == '__main__':
    sys.exit(main())
