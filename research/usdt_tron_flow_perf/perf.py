"""USDT_TRON_FLOW_1D — výkonnostní PAPER backtest dle research/usdt_tron_flow_perf/PROTOCOL.md (FROZEN před cenami perpu).

Výhradně PAPER, žádné objednávky, žádné klíče, žádné placené API. Signál = frozen krok 0c (audit_0c.py, SHA ověřena),
ceny/funding = veřejné Binance Vision (každý zip ověřen `.CHECKSUM`). Síť jen v Actions.
Použití (z kořene repozitáře):
  python -I research/usdt_tron_flow_perf/perf.py run --outdir research/usdt_tron_flow_perf/run
"""
import argparse
import gzip
import hashlib
import importlib.util
import io
import json
import math
import os
import random
import sys
import time
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from statistics import NormalDist

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STEP0C = 'research/usdt_tron_flow_step0c/audit_0c.py'
STEP0C_FROZEN = 'research/usdt_tron_flow_step0c/FROZEN.sha256'
STEP0C_RUN = 'research/usdt_tron_flow_step0c/run'
STEP0C_EXPECT = {'true': 617, 'episodes': 339, 'episodes_hold': 102, 'valid': 2526}   # step0c.json (062977b)

START, DEV_END, END = date(2020, 1, 1), date(2024, 12, 31), date(2026, 11, 30)
DAY = timedelta(days=1)
SIDE_COST = 0.00115            # 9,5 bp fee + 2 bp skluz na stranu (×1)
FUND_FALLBACK = 0.0003         # 3 × 0,01 % na den, jako náklad (jen chybí-li měsíční soubor)
NW_LAG, SR_VAR_ANN = 5, 0.5
N_TRIALS = 485                 # 482 + USDT_MINT_FLOW + tato primární + citlivost bez skokových měsíců
G0_MULT, G0_T, G3_P, G4_DSR, G8_T = 3.0, 2.0, 0.05, 0.95, 1.65
POWER_DEV, POWER_HOLD = 150, 75
MAX_MISSING_PX, MAX_FALLBACK = 0.005, 0.05
SHIFT_MIN = 30
BOOT_REPS, BOOT_BLOCK, BOOT_SEED = 5000, 10, 20261223
WF_YEARS = (2020, 2021, 2022, 2023, 2024)
# měsíce s mezisměsíčním skokem gap > 0,5 mld (DIAG_2024.md §1): oba měsíce každého skoku (od i do), ex ante
JUMP_MONTHS = frozenset(['2021-04', '2021-05', '2022-05', '2022-06', '2022-11', '2022-12', '2023-01', '2023-07',
                         '2023-08', '2024-08', '2024-09', '2024-11', '2024-12', '2025-02', '2025-03', '2025-04'])
FILES = 'https://data.binance.vision/'
KL = 'data/futures/um/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-{}.zip'
FR = 'data/futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-{}.zip'


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- signál (frozen 0c)
def load_0c():
    want = dict(reversed(line.split()) for line in open(os.path.join(ROOT, STEP0C_FROZEN)))
    raw = open(os.path.join(ROOT, STEP0C), 'rb').read()
    if sha(raw) != want[STEP0C]:
        raise RuntimeError('INVALID_RUN: frozen audit_0c.py změněn')
    spec = importlib.util.spec_from_file_location('usdt_tron_0c', os.path.join(ROOT, STEP0C))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def signal_states():
    """{D: True/False/None} pro D ∈ [START, END] přesně jako krok 0c; kontrola shody se step0c.json."""
    a = load_0c()
    s0, core = a.load_step0()
    ev_raw = open(os.path.join(ROOT, s0.EVENTS[0]), 'rb').read()
    if sha(ev_raw) != s0.EVENTS[1]:
        raise RuntimeError('INVALID_RUN: SHA událostí 0b')
    run = os.path.join(ROOT, STEP0C_RUN)
    c0 = json.load(open(os.path.join(run, 'step0c.json')))
    ex_raw = open(os.path.join(run, 'events_extra.json.gz'), 'rb').read()
    iss_raw = open(os.path.join(run, 'issuers.json'), 'rb').read()
    if sha(ex_raw) != c0['inputs']['events_extra'] or sha(iss_raw) != c0['inputs']['issuers_json']:
        raise RuntimeError('INVALID_RUN: SHA výstupů 0c')
    events = a.merge_events(json.loads(gzip.decompress(ev_raw)), json.loads(gzip.decompress(ex_raw)))
    x = a.daily_pit(core, events, json.loads(iss_raw)['first_seen'])
    st = core.states(x)
    chk = {'true': sum(1 for v in st.values() if v), 'valid': sum(1 for v in st.values() if v is not None)}
    chk['episodes'], chk['episodes_hold'] = core.episodes(st)
    if chk != STEP0C_EXPECT:
        raise RuntimeError(f'INVALID_RUN: signál neodpovídá 0c {chk}')
    return st, x


# ---------------------------------------------------------------- data (Actions)
def _get(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise RuntimeError(f'{url}: {e}') from e
            time.sleep(2 * (i + 1))


def fetch_zip(key, missing_ok=False):
    url = FILES + key
    try:
        blob = _get(url)
    except RuntimeError:
        if missing_ok:
            return None, None
        raise
    h = sha(blob)
    chk = _get(url + '.CHECKSUM').decode().split()[0].strip().lower()
    if h != chk:
        raise RuntimeError(f'INVALID_RUN: CHECKSUM mismatch {url}')
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        return z.read(z.namelist()[0]).decode(), {'url': url, 'sha256': h}


def ts_ms(v):
    t = int(float(v))
    return t // 1000 if t > 10 ** 14 else t


def utc_day(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date()


def parse_1d(text):
    """{D: (open, close)} z UM 1d CSV (open time musí být přesně D 00:00 UTC)."""
    out = {}
    for line in text.splitlines():
        p = line.split(',')
        if len(p) < 5 or not p[0].strip().isdigit():
            continue
        ms = ts_ms(p[0])
        if ms % 86_400_000:
            continue
        o, c = float(p[1]), float(p[4])
        if math.isfinite(o) and math.isfinite(c) and o > 0 and c > 0:
            out[utc_day(ms)] = (o, c)
    return out


def parse_funding(text):
    out = []
    for line in text.splitlines():
        p = line.split(',')
        if len(p) < 2 or not p[0].strip().isdigit():
            continue
        out.append((ts_ms(p[0]), float(p[-1])))
    return out


def months(a=START, b=END):
    out, y, m = [], a.year, a.month
    while (y, m) <= (b.year, b.month):
        out.append(f'{y:04d}-{m:02d}')
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def funding_day(events, have, d):
    """Σ sazeb v (D 00:00, D+1 00:00]; None ⇒ chybí měsíční soubor (fallback)."""
    if d.strftime('%Y-%m') not in have or (d + DAY).strftime('%Y-%m') not in have:
        return None
    t0 = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)
    t1 = t0 + 86_400_000
    return sum(r for t, r in events if t0 < t <= t1)


# ---------------------------------------------------------------- simulace (čisté funkce)
def build_daily(st, px, fund):
    """Řádky po dnech D ∈ [START, END]: pos, ret_px, fund, entry, exit (počty stran), valid.
    Rozhodnutí v D 00:00 = st[D] (používá jen x(D−1)); vstup open(D), výstup close(D) ≈ open(D+1)."""
    rows, d = [], START
    while d <= END:
        s = st.get(d)
        p = px.get(d)
        valid = s is not None and p is not None
        rows.append({'date': d, 'state': s, 'valid': valid, 'pos': 1 if (valid and s) else 0,
                     'ret': (p[1] / p[0] - 1.0) if p else None, 'fund': fund.get(d) if valid else None})
        d += DAY
    for i, r in enumerate(rows):   # segmenty nezávislé: na hranici vývoj/holdout povinný výstup a nový vstup
        prev = rows[i - 1]['pos'] if (i and r['date'] != DEV_END + DAY) else 0
        nxt = rows[i + 1]['pos'] if (i + 1 < len(rows) and r['date'] != DEV_END) else 0
        r['entry'] = 1 if (r['pos'] and not prev) else 0
        r['exit'] = 1 if (r['pos'] and not nxt) else 0
    return rows


def net(r, k):
    """Čistý denní výnos strategie při násobku nákladů k (funding skutečný, nenásobí se)."""
    if not r['pos']:
        return 0.0
    f = FUND_FALLBACK if r['fund'] is None else r['fund']
    return r['ret'] - f - k * SIDE_COST * (r['entry'] + r['exit'])


def excess(rows):
    """E = průměr ret v TRUE dny − průměr ret všech platných dní."""
    v = [r for r in rows if r['valid']]
    t = [r['ret'] for r in v if r['state']]
    if not v or not t:
        return float('nan')
    return sum(t) / len(t) - sum(r['ret'] for r in v) / len(v)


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


def ols_nw(y, x, lag=NW_LAG):
    """OLS y = a + b x; vrací (a, b, NW t sklonu b, NW t interceptu přes y − b̂x)."""
    n = len(y)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    b = sum((a - mx) * (c - my) for a, c in zip(x, y)) / sxx if sxx > 0 else 0.0
    a = my - b * mx
    u = [c - a - b * v for c, v in zip(y, x)]
    # HAC rozptyl sklonu (Bartlett)
    z = [(v - mx) * e for v, e in zip(x, u)]
    s = sum(q * q for q in z) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * sum(z[i] * z[i - k] for i in range(k, n)) / n
    var_b = n * s / (sxx * sxx) if sxx > 0 else float('inf')
    tb = b / math.sqrt(var_b) if var_b > 0 else 0.0
    return a, b, tb, newey_west_t([c - b * v for c, v in zip(y, x)], lag)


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
    sr0 = math.sqrt(sr_var_ann / 365) * ((1 - g) * nd.inv_cdf(1 - 1 / n_trials) + g * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr * sr, 1e-12))
    return nd.cdf((sr - sr0) * math.sqrt(T - 1) / den)


def max_dd(rets):
    eq, peak, dd = 1.0, 1.0, 0.0
    for v in rets:
        eq *= 1 + v
        peak = max(peak, eq)
        dd = max(dd, 1 - eq / peak)
    return dd


def shift_placebo(ind, ret, shift_min=SHIFT_MIN):
    """Kruhové posuny indikátoru vůči výnosům (zachová autokorelaci obou): p = (1 + #{E_k ≥ E}) / (1 + K)."""
    n = len(ind)
    mu = sum(ret) / n

    def e(sh):
        t = [ret[i] for i in range(n) if ind[(i - sh) % n]]
        return sum(t) / len(t) - mu if t else float('nan')
    e0 = e(0)
    ks = range(shift_min, n - shift_min + 1)
    ge = sum(1 for k in ks if e(k) >= e0)
    return e0, (1 + ge) / (1 + len(ks))


def stationary_boot_ci(ind, ret, reps=BOOT_REPS, block=BOOT_BLOCK, seed=BOOT_SEED):
    """Stacionární bootstrap (Politis–Romano) dvojic (ind, ret); 95% interval E (popisně)."""
    rng = random.Random(seed)
    n, p = len(ind), 1.0 / block
    out = []
    for _ in range(reps):
        i, s_all, n_all, s_t, n_t = rng.randrange(n), 0.0, 0, 0.0, 0
        for _j in range(n):
            s_all += ret[i]
            n_all += 1
            if ind[i]:
                s_t += ret[i]
                n_t += 1
            i = rng.randrange(n) if rng.random() < p else (i + 1) % n
        if n_t:
            out.append(s_t / n_t - s_all / n_all)
    out.sort()
    return out[int(0.025 * len(out))], out[int(0.975 * len(out)) - 1]


def seg(rows, a, b):
    return [r for r in rows if a <= r['date'] <= b]


def seg_summary(rows):
    v = [r for r in rows if r['valid']]
    on = [r for r in v if r['pos']]
    out = {'valid_days': len(v), 'true_days': len(on), 'episodes': sum(r['entry'] for r in on),
           'exposure': len(on) / len(v) if v else 0.0, 'E_gross': excess(v),
           'mean_ret_true': sum(r['ret'] for r in on) / len(on) if on else float('nan'),
           'mean_ret_all': sum(r['ret'] for r in v) / len(v) if v else float('nan'),
           'fund_mean_true': sum((FUND_FALLBACK if r['fund'] is None else r['fund']) for r in on) / len(on) if on else 0.0,
           'fallback_days': sum(1 for r in on if r['fund'] is None)}
    for k in (1, 2, 3):
        nr = [net(r, k) for r in v]
        out[f'sumlog_net{k}'] = sum(math.log1p(q) for q in nr)
        out[f'maxdd_net{k}'] = max_dd(nr)
    out['sumlog_always_long_gross'] = sum(math.log1p(r['ret']) for r in v)
    out['maxdd_always_long_gross'] = max_dd([r['ret'] for r in v])
    out['sumlog_always_long_fund'] = sum(math.log1p(r['ret'] - (FUND_FALLBACK if r['fund'] is None else r['fund']))
                                         for r in v)
    return out


def evaluate(rows, open_holdout_fn=None):
    """Brány PROTOCOL §6 v pořadí. Holdout se vyhodnotí jen při G1 ∧ G0 (open_holdout_fn)."""
    dev = seg(rows, START, DEV_END)
    vd = [r for r in dev if r['valid']]
    S = {'dev': seg_summary(dev)}
    G = {}
    missing = sum(1 for r in rows if r['state'] is not None and not r['valid'])
    on_all = [r for r in rows if r['pos']]
    fb = sum(1 for r in on_all if r['fund'] is None)
    hold_rows = seg(rows, DEV_END + DAY, END)
    ep_hold = sum(r['entry'] for r in hold_rows if r['pos'])
    G['G1'] = (missing <= MAX_MISSING_PX * len(rows) and fb <= MAX_FALLBACK * max(1, len(on_all))
               and S['dev']['episodes'] >= POWER_DEV and ep_hold >= POWER_HOLD)
    S['data'] = {'missing_px_days': missing, 'fallback_days': fb, 'pos_days': len(on_all), 'episodes_hold': ep_hold}
    ind = [1 if r['state'] else 0 for r in vd]
    ret = [r['ret'] for r in vd]
    d = S['dev']
    c_bar = 2 * SIDE_COST * d['episodes'] / d['true_days'] + max(0.0, d['fund_mean_true']) if d['true_days'] else float('inf')
    _, b, tb, _ = ols_nw(ret, ind)
    d.update({'c_bar': c_bar, 'hurdle': G0_MULT * c_bar, 'slope_true_minus_false': b, 'nw_t_slope': tb})
    G['G0'] = bool(G['G1'] and d['E_gross'] >= G0_MULT * c_bar and tb >= G0_T)
    # popisně i bez G0 (jen vývoj): placebo a bootstrap
    e0, p = shift_placebo(ind, ret)
    d['placebo_p'] = p
    d['boot_ci95'] = stationary_boot_ci(ind, ret)
    G['G2'] = d['sumlog_net2'] > 0
    G['G3'] = p <= G3_P
    d['dsr_net2'] = dsr([math.log1p(net(r, 2)) for r in vd])
    G['G4'] = d['dsr_net2'] >= G4_DSR
    yrs = {}
    for y in WF_YEARS:
        ys = seg_summary(seg(rows, date(y, 1, 1), date(y, 12, 31)))
        yrs[y] = {'E_gross': ys['E_gross'], 'sumlog_net2': ys['sumlog_net2'], 'true_days': ys['true_days']}
    S['years'] = yrs
    G['G5'] = (sum(1 for y in yrs.values() if y['sumlog_net2'] > 0) >= 3
               and sum(1 for y in yrs.values() if y['E_gross'] > 0) >= 3)
    a, _, _, ta = ols_nw([net(r, 2) for r in vd], ret)
    d.update({'alpha_net2_vs_long': a, 'alpha_nw_t': ta})
    sens = [r for r in dev if not ((r['date'] - DAY).strftime('%Y-%m') in JUMP_MONTHS)]
    S['sens_dev_excl_jump'] = {k: seg_summary(sens)[k] for k in ('valid_days', 'true_days', 'E_gross', 'sumlog_net2')}
    opened = bool(G['G1'] and G['G0'])
    if opened:
        h = seg_summary(hold_rows)
        vh = [r for r in hold_rows if r['valid']]
        ah, _, _, tah = ols_nw([net(r, 2) for r in vh], [r['ret'] for r in vh])
        h.update({'alpha_net2_vs_long': ah, 'alpha_nw_t': tah})
        S['hold'] = h
        hs = [r for r in hold_rows if not ((r['date'] - DAY).strftime('%Y-%m') in JUMP_MONTHS)]
        S['sens_hold_excl_jump'] = {k: seg_summary(hs)[k] for k in ('valid_days', 'true_days', 'E_gross', 'sumlog_net2')}
        G['G6'] = h['sumlog_net2'] > 0 and h['E_gross'] > 0
        G['G7'] = (d['maxdd_net2'] <= 0.6 * d['maxdd_always_long_gross']
                   and h['maxdd_net2'] <= 0.6 * h['maxdd_always_long_gross'])
        G['G8'] = a > 0 and ta >= G8_T and ah > 0
    else:
        G['G6'] = G['G7'] = G['G8'] = None
    if not G['G1']:
        verdict = 'INCONCLUSIVE'
    elif all(G[k] for k in ('G0', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7', 'G8')):
        verdict = 'GO_FORWARD_PAPER'
    else:
        verdict = 'NO-GO'
    return {'verdict': verdict, 'gates': G, 'stats': S, 'holdout_opened': opened, 'n_trials': N_TRIALS}


# ---------------------------------------------------------------- běh
def write_daily(rows, path, last):
    with gzip.open(path, 'wt', newline='') as f:
        f.write('date,state,valid,pos,ret,fund,entry,exit\n')
        for r in rows:
            if r['date'] > last:
                break
            f.write(f"{r['date']},{'' if r['state'] is None else int(r['state'])},{int(r['valid'])},{r['pos']},"
                    f"{'' if r['ret'] is None else repr(r['ret'])},{'' if r['fund'] is None else repr(r['fund'])},"
                    f"{r['entry']},{r['exit']}\n")


def run(outdir):
    os.chdir(ROOT)
    os.makedirs(outdir, exist_ok=True)
    st, _ = signal_states()
    px, ev, have, src = {}, [], set(), []
    for m in months(START, END):
        t, s = fetch_zip(KL.format(m))
        px.update(parse_1d(t))
        src.append(s)
        t, s = fetch_zip(FR.format(m), missing_ok=True)
        if t is not None:
            ev += parse_funding(t)
            have.add(m)
            src.append(s)
    ev.sort()
    fund, d = {}, START
    while d <= END:
        fund[d] = funding_day(ev, have, d)
        d += DAY
    rows = build_daily(st, px, fund)
    res = evaluate(rows)
    last = END if res['holdout_opened'] else DEV_END
    write_daily(rows, os.path.join(outdir, 'daily.csv.gz'), last)
    with gzip.open(os.path.join(outdir, 'sources.json.gz'), 'wt') as f:
        json.dump(src, f, indent=0)
    res['inputs'] = {'n_zips': len(src), 'funding_months': len(have), 'sources_sha': sha(json.dumps(src).encode()),
                     'step0c_expect': STEP0C_EXPECT}
    json.dump(res, open(os.path.join(outdir, 'results.json'), 'w'), indent=1, ensure_ascii=False, default=str)
    print(json.dumps({'verdict': res['verdict'], 'gates': res['gates']}, default=str))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['run'])
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args(argv)
    return run(a.outdir)


if __name__ == '__main__':
    sys.exit(main())
