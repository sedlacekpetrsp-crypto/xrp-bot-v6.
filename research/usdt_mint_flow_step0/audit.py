"""USDT_MINT_FLOW_1D krok 0: power + překryv audit (PROTOCOL_STEP0.md, FROZEN).

PAPER research only. Čte denní oběžnou zásobu USDT (DefiLlama) a minulé denní close BTCUSDT (Binance Vision) jen pro
bránu překryvu. Žádné budoucí výnosy, žádný P&L, žádné objednávky.
Použití:  python -I audit.py run --outdir DIR      (síť; jen v GitHub Actions)
          python -I audit.py recount --outdir DIR  (offline nezávislý přepočet bez numpy)
"""
import argparse
import gzip
import hashlib
import io
import json
import math
import sys
import time
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone

START, END = date(2020, 1, 1), date(2026, 11, 30)
DEV_END = date(2024, 12, 31)
PCT = 80.0
DESCRIPTIVE_PCT = (70.0, 90.0)
LOOKBACK, MIN_VALID = 365, 300
GATE_TOTAL, GATE_HOLD = 300, 75
RHO_MAX = 0.5
MIN_COVERAGE, MAX_ZERO_SHARE = 0.90, 0.20
LLAMA_URL = 'https://stablecoins.llama.fi/stablecoincharts/all?stablecoin=1'
VISION = 'https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-{}.zip'
DAY = timedelta(days=1)


# ---------- parsování ----------
def parse_supply(payload):
    """{date: S} z odpovědi DefiLlama; jen platná kladná čísla `totalCirculating.peggedUSD`."""
    out = {}
    for r in payload:
        try:
            d = datetime.fromtimestamp(int(r['date']), tz=timezone.utc).date()
            v = r['totalCirculating']['peggedUSD']
        except (KeyError, TypeError, ValueError):
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            continue
        out[d] = float(v)
    return out


def parse_1d(text):
    """{date: close} z Binance Vision 1d CSV (s/bez hlavičky, ms nebo µs)."""
    out = {}
    for line in text.splitlines():
        p = line.strip().split(',')
        if len(p) < 5 or not p[0].strip().isdigit():
            continue
        t = int(p[0])
        if t > 10 ** 14:
            t //= 1000
        out[datetime.fromtimestamp(t / 1000, tz=timezone.utc).date()] = float(p[4])
    return out


# ---------- signál ----------
def growth(supply):
    """g(x) = (S(x) − S(x−1)) / S(x−1); zero = množina x s ΔS = 0."""
    g, zero = {}, set()
    for d, s in supply.items():
        p = supply.get(d - DAY)
        if p:
            g[d] = (s - p) / p
            if s == p:
                zero.add(d)
    return g, zero


def pct_linear(vals, q):
    """Percentil s lineární interpolací (shodné s numpy method='linear')."""
    v = sorted(vals)
    h = (len(v) - 1) * q / 100.0
    lo = math.floor(h)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (h - lo) * (v[hi] - v[lo])


def state(g, d, q=PCT):
    """TRUE/FALSE/None pro den rozhodnutí d (používá g(d−1) a historii g(d−366)…g(d−2))."""
    x = g.get(d - DAY)
    if x is None:
        return None
    hist = [g[d - DAY * k] for k in range(2, LOOKBACK + 2) if (d - DAY * k) in g]
    if len(hist) < MIN_VALID:
        return None
    return x > 0 and x >= pct_linear(hist, q)


def btc_feats(close, d):
    try:
        return math.log(close[d - DAY] / close[d - 2 * DAY]), math.log(close[d - DAY] / close[d - 8 * DAY])
    except KeyError:
        return None


def _rank(x):
    idx = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and x[idx[j + 1]] == x[idx[i]]:
            j += 1
        for k in range(i, j + 1):
            r[idx[k]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = _rank(a), _rank(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra)
    vb = sum((y - mb) ** 2 for y in rb)
    return cov / math.sqrt(va * vb) if va > 0 and vb > 0 else float('nan')


def count(g, q, first=START, last=END):
    out = {'days': 0, 'valid': 0, 'true': 0, 'true_dev': 0, 'true_hold': 0, 'episodes': 0, 'runs': []}
    prev, run, d = None, 0, first
    while d <= last:
        out['days'] += 1
        s = state(g, d, q)
        if s is not None:
            out['valid'] += 1
            if s:
                out['true'] += 1
                out['true_dev' if d <= DEV_END else 'true_hold'] += 1
                run += 1
                if prev is False:
                    out['episodes'] += 1
            else:
                if run:
                    out['runs'].append(run)
                run = 0
            prev = s
        d += DAY
    if run:
        out['runs'].append(run)
    out['mean_true_run'] = round(sum(out['runs']) / len(out['runs']), 3) if out['runs'] else 0.0
    del out['runs']
    return out


def analyze(supply, close, spear=spearman):
    g, zero = growth(supply)
    main = count(g, PCT)
    days = main['days']
    period = [START + DAY * i for i in range(days)]
    zero_share = sum(1 for d in period if d in zero) / days
    xs, r1s, r7s = [], [], []
    for d in period:
        if state(g, d) is None:
            continue
        f = btc_feats(close, d)
        if f is None:
            continue
        xs.append(g[d - DAY])
        r1s.append(f[0])
        r7s.append(f[1])
    rho1 = spear(xs, r1s) if len(xs) > 2 else float('nan')
    rho7 = spear(xs, r7s) if len(xs) > 2 else float('nan')
    gp = [g[d - DAY] for d in period if (d - DAY) in g]
    res = {
        'supply_first': min(supply).isoformat() if supply else None,
        'supply_last': max(supply).isoformat() if supply else None,
        'coverage': round(main['valid'] / days, 6), 'zero_share': round(zero_share, 6),
        'main_p80': main, 'n_eff': main['true'], 'n_dev': main['true_dev'], 'n_holdout': main['true_hold'],
        'rho_r1': rho1, 'rho_r7': rho7, 'n_rho': len(xs),
        'descriptive': {
            'median_abs_g': pct_linear([abs(v) for v in gp], 50) if gp else None,
            'neg_g_days': sum(1 for v in gp if v < 0),
            **{f'p{int(q)}': count(g, q) for q in DESCRIPTIVE_PCT},
        },
    }
    res['verdict'] = gate(res)
    return res


def gate(res):
    if res['coverage'] < MIN_COVERAGE or res['zero_share'] >= MAX_ZERO_SHARE:
        return 'DATA_BLOCKED'
    if res['n_eff'] < GATE_TOTAL or res['n_holdout'] < GATE_HOLD:
        return 'POWER_NO-GO'
    r = [abs(res['rho_r1']), abs(res['rho_r7'])]
    if any(v != v for v in r) or max(r) >= RHO_MAX:
        return 'NO-GO_OVERLAP'
    return 'GO_STEP0B'


# ---------- síť (jen Actions) ----------
def _get(url):
    err = None
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'xrp-bot-v6-paper-research/1.0'})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, r.read()
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f'{url}: {err}')


def _months():
    y, m = 2018, 12
    while (y, m) <= (END.year, END.month):
        yield f'{y:04d}-{m:02d}'
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _numpy_spearman(a, b):
    import numpy as np
    from numpy import argsort

    def rk(x):
        x = np.asarray(x, dtype=float)
        o = argsort(x, kind='mergesort')
        r = np.empty(len(x))
        r[o] = np.arange(1, len(x) + 1)
        for v in np.unique(x):            # průměrné pořadí pro shody
            m = x == v
            if m.sum() > 1:
                r[m] = r[m].mean()
        return r
    return float(np.corrcoef(rk(a), rk(b))[0, 1])


def run(outdir):
    import os
    os.makedirs(outdir, exist_ok=True)
    sources = {'llama': None, 'vision': []}
    try:
        st, raw = _get(LLAMA_URL)
        open(f'{outdir}/raw_usdt_supply.json.gz', 'wb').write(gzip.compress(raw, mtime=0))
        sources['llama'] = {'url': LLAMA_URL, 'status': st, 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
        supply = parse_supply(json.loads(raw))
    except Exception as e:  # noqa: BLE001
        return _finish(outdir, sources, {'verdict': 'DATA_BLOCKED', 'reason': f'llama: {e}'})
    close, lines = {}, []
    for ym in _months():
        url = VISION.format(ym)
        try:
            _, z = _get(url)
            _, ck = _get(url + '.CHECKSUM')
        except Exception as e:  # noqa: BLE001
            return _finish(outdir, sources, {'verdict': 'DATA_BLOCKED', 'reason': f'vision {ym}: {e}'})
        h = hashlib.sha256(z).hexdigest()
        exp = ck.decode().split()[0].lower()
        sources['vision'].append({'file': url.rsplit('/', 1)[1], 'sha256': h, 'checksum_ok': h == exp})
        if h != exp:
            return _finish(outdir, sources, {'verdict': 'DATA_BLOCKED', 'reason': f'checksum {ym}'})
        with zipfile.ZipFile(io.BytesIO(z)) as zf:
            txt = zf.read(zf.namelist()[0]).decode()
        close.update(parse_1d(txt))
    for d in sorted(close):
        lines.append(f'{d.isoformat()},{close[d]!r}')
    open(f'{outdir}/btc_1d.csv.gz', 'wb').write(gzip.compress(('\n'.join(lines) + '\n').encode(), mtime=0))
    if not supply:
        return _finish(outdir, sources, {'verdict': 'DATA_BLOCKED', 'reason': 'prázdná zásoba'})
    res = analyze(supply, close, spear=_numpy_spearman)
    return _finish(outdir, sources, res)


def _finish(outdir, sources, res):
    json.dump(sources, open(f'{outdir}/sources.json', 'w'), indent=1)
    res['generated_utc'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    json.dump(res, open(f'{outdir}/step0.json', 'w'), indent=1, ensure_ascii=False, default=str)
    print(json.dumps({k: res.get(k) for k in ('verdict', 'reason', 'n_eff', 'n_dev', 'n_holdout', 'rho_r1', 'rho_r7',
                                               'coverage', 'zero_share')}, ensure_ascii=False))
    return res


def do_recount(outdir):
    src = json.load(open(f'{outdir}/sources.json'))
    raw = gzip.open(f'{outdir}/raw_usdt_supply.json.gz').read()
    assert hashlib.sha256(raw).hexdigest() == src['llama']['sha256'], 'SHA mismatch'
    supply = parse_supply(json.loads(raw))
    close = {}
    for line in gzip.open(f'{outdir}/btc_1d.csv.gz').read().decode().splitlines():
        d, c = line.split(',')
        close[date.fromisoformat(d)] = float(c)
    rc = analyze(supply, close, spear=spearman)
    orig = json.load(open(f'{outdir}/step0.json'))
    keys = ('n_eff', 'n_dev', 'n_holdout', 'verdict')
    match = all(rc[k] == orig.get(k) for k in keys) and all(
        abs(rc[k] - orig[k]) <= 1e-9 for k in ('rho_r1', 'rho_r7'))
    out = {'match': 'MATCH' if match else 'MISMATCH', **{k: rc[k] for k in keys + ('rho_r1', 'rho_r7')}}
    json.dump(out, open(f'{outdir}/recount.json', 'w'), indent=1, ensure_ascii=False)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if match else 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=('run', 'recount'))
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args(argv)
    if a.cmd == 'run':
        run(a.outdir)
        return 0
    return do_recount(a.outdir)


if __name__ == '__main__':
    sys.exit(main())
