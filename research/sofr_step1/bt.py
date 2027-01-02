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
LIMITS = {'forced': 0.01, 'noprice': 0.005, 'stale': 0.03}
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
    """Binance spot 1h CSV → {open_time_ms: open}; jen konečné kladné ceny, zarovnané na hodinu."""
    out = {}
    for line in text.splitlines():
        f = line.split(',')
        if len(f) < 5 or not f[0].strip().isdigit():
            continue
        t = ts_ms(f[0])
        o = float(f[1])
        if t % HOUR_MS == 0 and math.isfinite(o) and o > 0:
            out[t] = o
    return out


def exec_price(bars, d):
    """Open svíčky D 06:00 UTC; chybí ⇒ první open v (06:00, 24:00) D (`forced`); nic ⇒ None. Nikdy cena před 06:00."""
    base = (d - date(1970, 1, 1)).days * DAY_MS
    t0 = base + EXEC_H * HOUR_MS
    if t0 in bars:
        return bars[t0], False
    for h in range(EXEC_H + 1, 24):
        if base + h * HOUR_MS in bars:
            return bars[base + h * HOUR_MS], True
    return None, False


def months_for(d0, d1):
    out, y, m = [], d0.year, d0.month
    while (y, m) <= (d1.year, d1.month):
        out.append(f'{y:04d}-{m:02d}')
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def http_get(url, tries=4):   # pragma: no cover - síť jen v CI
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


def load_prices(months, getter=http_get):
    bars, recs = {}, []
    for ym in months:
        text, rec = fetch_month(ym, getter)
        recs.append(rec)
        if text is not None:
            bars.update(parse_1h(text))
    return bars, recs


# ---------------------------------------------------------------- simulace (driftované váhy, netting)
def simulate(days, px, key, k=1, const=None, drift0=0.0):
    """Denní P/L. Na začátku dne D rebalance z driftované váhy na cíl (obrat |t − drift|), náklad = obrat × SIDE_COST × k
    z kapitálu, pak výnos t·R (R = p(D+1)/p(D) − 1, p = exec_price). Den bez ceny D nebo D+1 ⇒ `noprice`: bez
    rebalance a bez P/L (váha zůstává). Start z hotovosti (strategie) / z w̄ (exposure-matched); bez závěrečného
    uzavření (jednorázové, shodné pro fáze 1 a 2). Hotovost nese 0 %."""
    rows, drift = [], drift0
    for d in days:
        t = const if const is not None else d['t'][key]
        p0, p1 = px.get(d['D']), px.get(d['D'] + timedelta(days=1))
        if p0 is None or p1 is None:
            rows.append({'D': d['D'], 'seg': d['seg'], 't': t, 'drift_in': drift, 'R': 0.0, 'gross': 0.0,
                         'turn': 0.0, 'cost': 0.0, 'net': 0.0, 'noprice': True})
            continue
        R = p1 / p0 - 1
        turn = abs(t - drift)
        g = t * R
        drift_out = t * (1 + R) / (1 + g) if 1 + g > 0 else 0.0
        cost = turn * SIDE_COST * k
        net = (1 - cost) * (1 + g) - 1
        rows.append({'D': d['D'], 'seg': d['seg'], 't': t, 'drift_in': drift, 'R': R, 'gross': g, 'turn': turn,
                     'cost': cost, 'net': net, 'noprice': False})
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


def ols_alpha(y, x):
    n = len(y)
    if n < 3:
        return 0.0, 0.0
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sxx if sxx > 0 else 0.0
    a = my - b * mx
    res = [c - b * v for c, v in zip(y, x)]
    return a, newey_west_t(res)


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


def seg_eval(sim, days, seg):
    """Statistiky segmentu pro všechny varianty a k; TV = strategie − exposure-matched konstantní mix (w̄ segmentu,
    denně rebalancovaný, stejné náklady), obojí jen na P/L dnech segmentu."""
    sd = [d for d in days if d['seg'] == seg]
    out = {'days': len(sd), 'stale': sum(d['stale'] for d in sd)}
    for v in VARIANTS:
        rows = {k: seg_rows(sim[v][k], seg) for k in COST_K}
        wbar = mean([r['t'] for r in rows[1]])
        em = {k: simulate(sd, sim['_px'], v, k, const=wbar, drift0=wbar) for k in COST_K}
        ok = [i for i, r in enumerate(rows[1]) if not r['noprice']]
        tvg = [rows[1][i]['gross'] - em[1][i]['gross'] for i in ok]
        vo = {'wbar': wbar, 'mean_t': wbar, 'n_priced': len(ok), 'noprice': len(rows[1]) - len(ok),
              'tv_gross_mean': mean(tvg), 'tv_gross_nw_t': newey_west_t(tvg), 'outcome_neff': S0.neff(tvg),
              'cost1_mean': mean([rows[1][i]['cost'] for i in ok]),
              'cost1_em_mean': mean([em[1][i]['cost'] for i in ok]),
              'bh_gross_sharpe': sharpe([rows[1][i]['R'] for i in ok]),
              'bh_max_dd': max_dd([rows[1][i]['R'] for i in ok])}
        for k in COST_K:
            s = [rows[k][i]['net'] for i in ok]
            e = [em[k][i]['net'] for i in ok]
            tv = [a - b for a, b in zip(s, e)]
            vo[f'x{k}'] = {'net_mean': mean(s), 'em_net_mean': mean(e), 'tv_net_mean': mean(tv),
                           'tv_cum_log': sum(math.log1p(a) for a in s) - sum(math.log1p(b) for b in e),
                           'sharpe': sharpe(s), 'em_sharpe': sharpe(e), 'max_dd': max_dd(s), 'em_max_dd': max_dd(e),
                           'cum_log': sum(math.log1p(a) for a in s)}
        vo['_tv_net'] = {k: [rows[k][i]['net'] - em[k][i]['net'] for i in ok] for k in COST_K}
        vo['_tv_gross'] = tvg
        vo['_D'] = [rows[1][i]['D'] for i in ok]
        out[v] = vo
    return out


# ---------------------------------------------------------------- brány (PROTOCOL §6)
def g1_segment(ev, seg, px_stats):
    p = ev['primary']
    n = ev['days']
    checks = {
        f'{seg}_days': n >= POWER_DAYS[seg],
        f'{seg}_outcome_neff': p['outcome_neff'] >= POWER_NEFF[seg],
        f'{seg}_noprice': n > 0 and p['noprice'] / n <= LIMITS['noprice'],
        f'{seg}_forced': n > 0 and px_stats.get(seg, 0) / n <= LIMITS['forced'],
        f'{seg}_stale': n > 0 and ev['stale'] / n <= LIMITS['stale'],
    }
    return checks


def gate_g0(lad):
    p = lad['primary']
    dc = p['cost1_mean'] - p['cost1_em_mean']
    return {'G0_edge_ge_3cost': p['tv_gross_mean'] >= 3 * max(dc, 0.0), 'G0_edge_pos': p['tv_gross_mean'] > 0,
            'G0_nw_t_ge_2': p['tv_gross_nw_t'] >= 2, 'delta_cost1_mean': dc}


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


def verdict(g1, g0, g0r, later):
    if not all(v for k, v in g1.items()):
        return 'INCONCLUSIVE'
    if not (g0['G0_edge_ge_3cost'] and g0['G0_edge_pos'] and g0['G0_nw_t_ge_2']):
        return 'NO-GO'
    if not all(g0r[f'G0R_net1_gt_{b}'] and g0r[f'G0R_alpha_ok_{b}'] for b in ('rate_change', 'calendar')):
        return 'NO-GO'
    if later is None:
        return 'PHASE2_PENDING'
    return 'GO_FORWARD_PAPER_ONLY' if all(later[k] for k in LATER_KEYS) else 'NO-GO'


# ---------------------------------------------------------------- běh
def build_px(bars, days):
    px, forced = {}, {}
    need = sorted({d['D'] for d in days} | {d['D'] + timedelta(days=1) for d in days})
    seg_of = {d['D']: d['seg'] for d in days}
    for D in need:
        p, f = exec_price(bars, D)
        if p is not None:
            px[D] = p
            if f:
                s = seg_of.get(D, seg_of.get(D - timedelta(days=1), 'purge'))
                forced[s] = forced.get(s, 0) + 1
    return px, forced


def run_all(days, px):
    sim = {v: {k: simulate(days, px, v, k) for k in COST_K} for v in VARIANTS}
    sim['_px'] = px
    return sim


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if not str(k).startswith('_')}
    return o


def write_trades(path, sim):
    cols = ['variant', 'k', 'D', 'seg', 't', 'drift_in', 'R', 'gross', 'turn', 'cost', 'net', 'noprice']
    with gzip.open(path, 'wt', newline='') as f:
        w = csv.writer(f)
        w.writerow(cols)
        for v in VARIANTS:
            for k in COST_K:
                for r in sim[v][k]:
                    w.writerow([v, k] + [repr(r[c]) if isinstance(r[c], float) else str(r[c]) for c in cols[2:]])


def run(outdir, getter=http_get, raw_dir=RAW_DIR):
    os.makedirs(outdir, exist_ok=True)
    dec = decisions(signal(raw_dir))
    days = plan_days(dec)
    res = {'n_trials': N_TRIALS, 'decisions': len(dec), 'first_decision': str(dec[0][0]), 'pl_days': len(days),
           'segments': {s: sum(d['seg'] == s for d in days) for s in ('lad', 'val', 'hold', 'purge')}}
    # ---- fáze 1: jen ceny ladění (P/L dny D < LAD_END ⇒ ceny do LAD_END 06:00)
    lad_days = [d for d in days if d['D'] < LAD_END]
    bars, recs = load_prices(months_for(lad_days[0]['D'], LAD_END), getter)
    px, forced = build_px(bars, lad_days)
    sim = run_all(lad_days, px)
    lad = seg_eval(sim, lad_days, 'lad')
    g1 = {'checksum_all': bool(recs) and all(r['match'] for r in recs), **g1_segment(lad, 'lad', forced)}
    g0, g0r = gate_g0(lad), gate_g0r(lad)
    ev, later = {'lad': lad}, None
    status = verdict(g1, g0, g0r, None)
    if status == 'PHASE2_PENDING':
        # ---- fáze 2: validace + holdout (jen po G1L + G0 + G0R)
        bars2, recs2 = load_prices(months_for(LAD_END, END_D + timedelta(days=1)), getter)
        bars.update(bars2)
        recs += recs2
        px, forced = build_px(bars, days)
        sim = run_all(days, px)
        ev = {s: seg_eval(sim, days, s) for s in ('lad', 'val', 'hold')}
        g1 = {'checksum_all': all(r['match'] for r in recs)}
        for s in ('lad', 'val', 'hold'):
            g1.update(g1_segment(ev[s], s, forced))
        later = later_gates(ev)
        status = verdict(g1, gate_g0(ev['lad']), gate_g0r(ev['lad']), later)
    res.update({'status': status, 'G1': g1, 'G0': g0, 'G0R': g0r, 'later': later, 'forced': forced,
                'segments_eval': strip(ev), 'sources': recs, 'pit': 'DATE_WITNESS_RECEIPT_UNPROVEN'})
    write_trades(os.path.join(outdir, 'trades.csv.gz'), sim)
    with open(os.path.join(outdir, 'days.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['D', 'decision', 'seg', 'stale', 't_primary', 't_rate_change', 't_calendar'])
        for d in days:
            w.writerow([d['D'], d['dec'], d['seg'], d['stale'], repr(d['t']['primary']), repr(d['t']['rate_change']),
                        repr(d['t']['calendar'])])
    json.dump(res, open(os.path.join(outdir, 'results.json'), 'w'), indent=1, default=str)
    print(json.dumps({k: res[k] for k in ('status', 'G1', 'G0', 'G0R', 'later')}, indent=1, default=str))
    return res


# ---------------------------------------------------------------- nezávislý přepočet z trades.csv.gz
def recount(outdir):
    """Z trades.csv.gz znovu: gross = t·R, obrat = |t − drift_in| (+ uzavření), drift řetězec, net; a souhrny TV
    primary vs exposure-matched pro každý otevřený segment. MATCH ⇔ vše |Δ| ≤ 1e-9."""
    res = json.load(open(os.path.join(outdir, 'results.json')))
    rows = {}
    with gzip.open(os.path.join(outdir, 'trades.csv.gz'), 'rt') as f:
        for r in csv.DictReader(f):
            rows.setdefault((r['variant'], int(r['k'])), []).append(r)
    worst = 0.0
    for (v, k), lst in rows.items():
        drift = 0.0
        for r in lst:
            t, R, noprice = float(r['t']), float(r['R']), r['noprice'] == 'True'
            worst = max(worst, abs(float(r['drift_in']) - drift))
            if noprice:
                continue
            g = t * R
            turn = abs(t - drift)
            drift = t * (1 + R) / (1 + g) if 1 + g > 0 else 0.0
            net = (1 - turn * SIDE_COST * k) * (1 + g) - 1
            worst = max(worst, abs(g - float(r['gross'])), abs(turn - float(r['turn'])), abs(net - float(r['net'])))
    seg_check = {}
    for seg, ev in res['segments_eval'].items():
        allr = [r for r in rows[('primary', 1)] if r['seg'] == seg]
        wbar = sum(float(r['t']) for r in allr) / len(allr)
        lst = [r for r in allr if r['noprice'] != 'True']
        tvg = [float(r['gross']) - wbar * float(r['R']) for r in lst]
        m = sum(tvg) / len(tvg)
        d = abs(m - ev['primary']['tv_gross_mean'])
        seg_check[seg] = d
        worst = max(worst, d)
    out = {'worst_abs_diff': worst, 'segment_tv_gross_diff': seg_check, 'match': worst <= 1e-9}
    json.dump(out, open(os.path.join(outdir, 'recount.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1))
    return 0 if out['match'] else 1


def main():   # pragma: no cover
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['run', 'recount'])
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args()
    if a.mode == 'run':
        run(a.outdir)
        return 0
    return recount(a.outdir)


if __name__ == '__main__':
    sys.exit(main())
