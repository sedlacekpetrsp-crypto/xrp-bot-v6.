"""USDT_PEG_PRESSURE_1D krok 0 (PROTOCOL.md, FROZEN): PIT datový/power/překryvový audit.

PAPER research only. Stahuje Binance Vision spot 1m stablecoinových párů (jen v GitHub Actions), počítá denní prémii USDT,
signál, stavy a epizody a Spearman ρ s minulými výnosy BTC. Žádné budoucí výnosy, žádný P&L, žádné objednávky.
    python -I audit.py run --outdir DIR
"""
import argparse
import gzip
import hashlib
import io
import json
import math
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction

PAIRS = ('USDCUSDT', 'BUSDUSDT', 'TUSDUSDT', 'USDPUSDT', 'PAXUSDT', 'FDUSDUSDT')
START, END, DEV_END = date(2020, 1, 1), date(2026, 11, 30), date(2024, 12, 31)
FIRST_MONTH, LAST_MONTH = (2018, 12), (2026, 11)
MIN_ROWS = 1296
BASE_WIN, BASE_MIN = 7, 5
LOOKBACK, MIN_VALID, PCT = 365, 300, 80
DESCRIPTIVE_PCT = (70, 90)
GATE_TOTAL, GATE_HOLD, RHO_MAX = 300, 75, 0.5
MIN_COVERAGE, MIN_RHO_SHARE, MAX_ZERO_SHARE = 0.90, 0.90, 0.20
BTC_SHA = 'b773893ed64f1da53d6c782252343725bbd51a21041992d59e9c6b9867cf8eaf'
BTC_SRC = 'research/usdt_mint_flow_step0/run/btc_1d.csv.gz'
VISION = 'https://data.binance.vision/data/spot/monthly/klines/{p}/1m/{p}-1m-{ym}.zip'
DAY = timedelta(days=1)
E8 = 10 ** 8


# ---------- parsování ----------
def price_int(s):
    """Cena jako celé číslo v jednotkách 1e-8 (přesně z desetinného řetězce)."""
    s = s.strip()
    whole, _, frac = s.partition('.')
    frac = (frac + '0' * 8)[:8]
    if s.partition('.')[2][8:].strip('0'):
        raise ValueError(f'víc než 8 desetinných míst: {s}')
    return int(whole) * E8 + int(frac)


def daily_from_csv(text):
    """{date: [ceny int]} z 1m CSV Binance Vision (ms nebo µs, s/bez hlavičky)."""
    out = {}
    for line in text.splitlines():
        p = line.split(',')
        if len(p) < 5 or not p[0].strip().isdigit():
            continue
        t = int(p[0])
        if t > 10 ** 14:
            t //= 1000
        d = datetime.fromtimestamp(t / 1000, tz=timezone.utc).date()
        out.setdefault(d, []).append(price_int(p[4]))
    return out


def day_row(prices):
    """(n, dolní medián int)."""
    v = sorted(prices)
    return len(v), v[(len(v) - 1) // 2]


# ---------- signál ----------
def premium(daily):
    """daily: {pair: {date: (n, cmed_int)}} → {pair: {date: Y int}} jen platné dny."""
    return {p: {d: E8 - c for d, (n, c) in rows.items() if n >= MIN_ROWS} for p, rows in daily.items()}


def deviation(Y):
    """z(p,x) = Y(x) − průměr platných Y(x−7..x−1) (≥ 5), Fraction."""
    z = {}
    for p, ys in Y.items():
        zp = {}
        for x, y in ys.items():
            base = [ys[x - DAY * k] for k in range(1, BASE_WIN + 1) if (x - DAY * k) in ys]
            if len(base) >= BASE_MIN:
                zp[x] = Fraction(y) - Fraction(sum(base), len(base))
        z[p] = zp
    return z


def median_frac(v):
    v = sorted(v)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def signal(z):
    """s(x) = medián z přes páry; také počet párů."""
    days = set()
    for zp in z.values():
        days |= set(zp)
    s, npairs = {}, {}
    for x in days:
        vals = [zp[x] for zp in z.values() if x in zp]
        s[x] = median_frac(vals)
        npairs[x] = len(vals)
    return s, npairs


def pct_linear(vals, q):
    v = sorted(vals)
    h = Fraction(len(v) - 1) * q / 100
    lo = math.floor(h)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (h - lo) * (v[hi] - v[lo])


def state(s, d, q=PCT):
    x = s.get(d - DAY)
    if x is None:
        return None
    hist = [s[d - DAY * k] for k in range(2, LOOKBACK + 2) if (d - DAY * k) in s]
    if len(hist) < MIN_VALID:
        return None
    return x > 0 and x >= pct_linear(hist, q)


def count(s, q):
    out = {'days': 0, 'valid': 0, 'true': 0, 'episodes': 0, 'ep_dev': 0, 'ep_hold': 0, 'mean_true_run': 0.0}
    prev, run, runs, d = None, 0, [], START
    while d <= END:
        out['days'] += 1
        st = state(s, d, q)
        if st is not None:
            out['valid'] += 1
            if st:
                out['true'] += 1
                run += 1
                if prev is False:
                    out['episodes'] += 1
                    out['ep_dev' if d <= DEV_END else 'ep_hold'] += 1
            else:
                if run:
                    runs.append(run)
                run = 0
            prev = st
        d += DAY
    if run:
        runs.append(run)
    out['mean_true_run'] = round(sum(runs) / len(runs), 3) if runs else 0.0
    return out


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


def analyze(daily, close):
    Y = premium(daily)
    s, npairs = signal(deviation(Y))
    main = count(s, PCT)
    xs, r1, r7, zero = [], [], [], 0
    d = START
    while d <= END:
        if state(s, d) is not None:
            x = s[d - DAY]
            zero += x == 0
            c = [close.get(d - DAY * k) for k in (1, 2, 8)]
            if all(c):
                xs.append(x)
                r1.append(math.log(c[0] / c[1]))
                r7.append(math.log(c[0] / c[2]))
        d += DAY
    by_year = {}
    for x, k in npairs.items():
        if START - DAY <= x <= END:
            b = by_year.setdefault(str(x.year), {'days': 0, 'pairs_sum': 0, 'single': 0})
            b['days'] += 1
            b['pairs_sum'] += k
            b['single'] += k == 1
    res = {
        'coverage': round(main['valid'] / main['days'], 6),
        'n_rho': len(xs), 'zero_share': round(zero / main['valid'], 6) if main['valid'] else 1.0,
        'rho_r1': spearman(xs, r1) if len(xs) > 2 else float('nan'),
        'rho_r7': spearman(xs, r7) if len(xs) > 2 else float('nan'),
        'main_p80': main, 'episodes': main['episodes'], 'ep_dev': main['ep_dev'], 'ep_hold': main['ep_hold'],
        'descriptive': {
            **{f'p{q}': count(s, q) for q in DESCRIPTIVE_PCT},
            'valid_days_by_pair': {p: len(v) for p, v in Y.items()},
            'pairs_by_year': {y: {'days': b['days'], 'mean_pairs': round(b['pairs_sum'] / b['days'], 3),
                                  'single_pair_days': b['single']} for y, b in sorted(by_year.items())},
            's_p50_abs_bp': float(pct_linear([abs(v) for v in s.values()], 50)) / 1e4 if s else None,
        },
    }
    res['verdict'] = gate(res)
    return res


def gate(res):
    m = res['main_p80']
    if res['coverage'] < MIN_COVERAGE or res['n_rho'] < MIN_RHO_SHARE * m['valid'] or res['zero_share'] >= MAX_ZERO_SHARE:
        return 'DATA_BLOCKED'
    if res['episodes'] < GATE_TOTAL or res['ep_hold'] < GATE_HOLD:
        return 'POWER_NO-GO'
    r = [abs(res['rho_r1']), abs(res['rho_r7'])]
    if any(v != v for v in r) or max(r) >= RHO_MAX:
        return 'NO-GO_OVERLAP'
    return 'GO_PERF_PROTOCOL'


# ---------- I/O ----------
def write_daily(path, daily):
    lines = ['pair,date,n,cmed']
    for p in sorted(daily):
        for d in sorted(daily[p]):
            n, c = daily[p][d]
            lines.append(f'{p},{d.isoformat()},{n},{c}')
    with open(path, 'wb') as f:
        f.write(gzip.compress(('\n'.join(lines) + '\n').encode(), mtime=0))


def read_btc(path):
    raw = open(path, 'rb').read()
    if hashlib.sha256(raw).hexdigest() != BTC_SHA:
        raise RuntimeError('BTC SHA mismatch')
    out = {}
    for line in gzip.decompress(raw).decode().splitlines():
        d, c = line.split(',')
        out[date.fromisoformat(d)] = float(c)
    return out


def _get(url):
    err = None
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'xrp-bot-v6-paper-research/1.0'})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            err = e
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(5 * (i + 1))
    raise RuntimeError(f'{url}: {err}')


def months():
    y, m = FIRST_MONTH
    while (y, m) <= LAST_MONTH:
        yield f'{y:04d}-{m:02d}'
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    shutil.copyfile(BTC_SRC, f'{outdir}/btc_1d.csv.gz')
    sources = {'vision': [], 'btc_1d': {'src': BTC_SRC, 'sha256': BTC_SHA}}
    daily = {p: {} for p in PAIRS}
    try:
        close = read_btc(f'{outdir}/btc_1d.csv.gz')
        for p in PAIRS:
            for ym in months():
                url = VISION.format(p=p, ym=ym)
                z = _get(url)
                if z is None:
                    continue
                ck = _get(url + '.CHECKSUM')
                h = hashlib.sha256(z).hexdigest()
                ok = ck is not None and ck.decode().split()[0].lower() == h
                sources['vision'].append({'file': url.rsplit('/', 1)[1], 'sha256': h, 'checksum_ok': ok})
                if not ok:
                    raise RuntimeError(f'CHECKSUM {p} {ym}')
                with zipfile.ZipFile(io.BytesIO(z)) as zf:
                    txt = zf.read(zf.namelist()[0]).decode()
                for d, prices in daily_from_csv(txt).items():
                    daily[p][d] = day_row(prices)
    except Exception as e:  # noqa: BLE001
        res = {'verdict': 'DATA_BLOCKED', 'reason': str(e)}
    else:
        write_daily(f'{outdir}/daily_pairs.csv.gz', daily)
        sources['daily_pairs_sha256'] = hashlib.sha256(open(f'{outdir}/daily_pairs.csv.gz', 'rb').read()).hexdigest()
        res = analyze(daily, close)
    json.dump(sources, open(f'{outdir}/sources.json', 'w'), indent=1)
    json.dump(res, open(f'{outdir}/step0.json', 'w'), indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in res.items() if k != 'descriptive'}, ensure_ascii=False))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=('run',))
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args(argv)
    run(a.outdir)
    return 0


if __name__ == '__main__':
    sys.exit(main())
