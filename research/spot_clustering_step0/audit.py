"""SPOT_TRADE_CLUSTERING_RISK_OVERLAY_1D krok 0 (PROTOCOL.md, FROZEN): DATA-ONLY audit.

PAPER research only. Čte z Binance Vision BTCUSDT spot 1s klines VÝHRADNĚ open time (sl. 0), close time (sl. 6)
a počet obchodů (sl. 8). Cenové sloupce (1–4), objemy ani výnosy se nečtou, neukládají ani nepočítají.
Žádný P&L, žádné objednávky, žádné secrets.
    python -I audit.py sample --outdir DIR   # ohraničený vzorek (30 dní): přenos/čas/parser, bez bran
    python -I audit.py run --outdir DIR      # plný krok 0: úplnost, S_d, w_d, N_eff, překryv
"""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction

SYMBOL = 'BTCUSDT'
D_START, D_END = date(2022, 10, 1), date(2026, 10, 1)  # polouzavřený [D_START, D_END)
HOLD_START = date(2025, 9, 30)  # vývoj [D_START, HOLD_START), holdout [HOLD_START, D_END)
AVAIL_HOUR = 8  # konzervativní dostupnost: max(LastModified ZIP, CHECKSUM) <= D+1 08:00Z
WARMUP = 180  # w_d = 1 − percentil S_d proti 180 předchozím eligible skóre
NEFF_K = 10  # Bartlettovo okno pro N_eff
GATE_DEV, GATE_HOLD = 300, 75
RHO_MAX = 0.5
DATA_MIN_SHARE = 0.95  # podíl eligible dní s platným obsahem
SAMPLE_STEP = 50  # sample: každý 50. den D (30 dní)
LIST_URL = 'https://s3-ap-northeast-1.amazonaws.com/data.binance.vision'
PREFIX = f'data/spot/daily/klines/{SYMBOL}/1s/'
FILE_URL = 'https://data.binance.vision/' + PREFIX + SYMBOL + '-1s-{d}.zip'
DAY = timedelta(days=1)
S3NS = '{http://s3.amazonaws.com/doc/2006-03-01/}'


# ---------- čistá logika (testovaná offline) ----------
def parse_rows(text):
    """→ list (open_ms, close_ms, count). Normalizuje µs → ms (Vision od 2025). Čte jen sloupce 0, 6, 8."""
    out = []
    for line in text.splitlines():
        p = line.split(',')
        if len(p) < 9 or not p[0].strip().isdigit():
            continue
        o, c, n = int(p[0]), int(p[6]), int(p[8])
        if o > 10 ** 14:
            o //= 1000
            c //= 1000
        out.append((o, c, n))
    return out


def validate_day(rows, d):
    """Kontrola úplnosti dne d. → (ok, errors dict, counts list 86400)."""
    t0 = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()) * 1000
    err = {'rows': len(rows), 'ts_errors': 0, 'close_errors': 0, 'neg_count': 0}
    counts = [None] * 86400
    for o, c, n in rows:
        k, rem = divmod(o - t0, 1000)
        if rem or not 0 <= k < 86400 or counts[k] is not None:
            err['ts_errors'] += 1
            continue
        if c != o + 999:
            err['close_errors'] += 1
        if n < 0:
            err['neg_count'] += 1
        counts[k] = n
    err['missing_seconds'] = sum(1 for x in counts if x is None)
    ok = (err['rows'] == 86400 and err['ts_errors'] == 0 and err['close_errors'] == 0
          and err['neg_count'] == 0 and err['missing_seconds'] == 0)
    return ok, err, counts


def minute_terms(c):
    """Jedna minuta (60 počtů). R_i = 60·c_i − Σc (= 60·r_i). → (QR, LR) = (ΣR_i², Σ_{i=1}^{59} R_i·R_{i+1})."""
    tot = sum(c)
    R = [60 * x - tot for x in c]
    return sum(x * x for x in R), sum(R[i] * R[i + 1] for i in range(59))


def day_score(counts):
    """S_d = Σ_min(L + Q/60) / Σ_min Q = Σ(60·LR + QR) / (60·ΣQR), minuta s chybějící sekundou vyloučena,
    Q = 0 přispívá nulou. ΣQ = 0 ⇒ None. Vrací (Fraction|None, num, den, minut použito)."""
    num = den = used = 0
    for m in range(len(counts) // 60):
        c = counts[60 * m:60 * m + 60]
        if any(x is None for x in c):
            continue
        qr, lr = minute_terms(c)
        num += 60 * lr + qr
        den += 60 * qr
        used += 1
    if den == 0:
        return None, num, den, used
    return Fraction(num, den), num, den, used


def day_descriptors(counts):
    """Popisné ex-ante veličiny pro překryv (jen počty): celkový počet, podíl nulových sekund, Fano minutových součtů."""
    tot = sum(counts)
    zero = sum(1 for x in counts if x == 0) / len(counts)
    mins = [sum(counts[60 * m:60 * m + 60]) for m in range(len(counts) // 60)]
    mu = sum(mins) / len(mins)
    var = sum((x - mu) ** 2 for x in mins) / len(mins)
    return tot, zero, (var / mu if mu else float('nan'))


def percentile_weight(s, prior):
    """w = 1 − (#{p < s} + ½·#{p == s}) / len(prior). prior = přesně WARMUP předchozích eligible skóre."""
    lt = sum(1 for p in prior if p < s)
    eq = sum(1 for p in prior if p == s)
    return 1 - Fraction(2 * lt + eq, 2 * len(prior))


def weights(series):
    """series: [(date, S|None, eligible)] chronologicky. w jen pro eligible dny s definovaným S a ≥ WARMUP
    předchozími eligible definovanými S (as-of: jen dny s dostupností do D+1 08Z, tj. dřívější dny)."""
    hist, out = [], []
    for d, s, el in series:
        if not el or s is None:
            continue
        if len(hist) >= WARMUP:
            out.append((d, percentile_weight(s, hist[-WARMUP:])))
        hist.append(s)
    return out


def acf(x, k):
    n = len(x)
    mu = sum(x) / n
    v = sum((a - mu) ** 2 for a in x)
    if v == 0:
        return 0.0
    return sum((x[i] - mu) * (x[i + k] - mu) for i in range(n - k)) / v


def n_eff(x, K=NEFF_K):
    """N_eff = n / (1 + 2·Σ_{k=1}^{K} (1 − k/(K+1))·max(ρ_k, 0)); záporné ρ nezvyšují N_eff nad n."""
    n = len(x)
    if n <= K + 1:
        return 0.0
    f = 1 + 2 * sum((1 - k / (K + 1)) * max(acf(x, k), 0.0) for k in range(1, K + 1))
    return n / f


def ranks(x):
    idx = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and x[idx[j + 1]] == x[idx[i]]:
            j += 1
        for t in range(i, j + 1):
            r[idx[t]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x, y):
    rx, ry = ranks(x), ranks(y)
    n = len(x)
    mx, my = sum(rx) / n, sum(ry) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    sy = math.sqrt(sum((b - my) ** 2 for b in ry))
    return sxy / (sx * sy) if sx and sy else float('nan')


def avail_deadline(d):
    return datetime(d.year, d.month, d.day, AVAIL_HOUR, tzinfo=timezone.utc) + DAY


def verdict(data_share, neff_dev, neff_hold, rhos):
    data_ok = data_share >= DATA_MIN_SHARE
    power_ok = neff_dev >= GATE_DEV and neff_hold >= GATE_HOLD
    overlap_ok = all(not math.isnan(r) and abs(r) < RHO_MAX for r in rhos.values())
    if not data_ok:
        v = 'DATA_NO-GO'
    elif not power_ok:
        v = 'POWER_NO-GO'
    elif not overlap_ok:
        v = 'OVERLAP_NO-GO'
    else:
        v = 'STEP0_PASS_PIT_HOLD'
    return {'data_ok': data_ok, 'power_ok': power_ok, 'overlap_ok': overlap_ok, 'pit': 'UNPROVEN', 'verdict': v}


# ---------- síť (jen v GitHub Actions) ----------
def http(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def list_objects():
    objs, marker, pages = {}, '', 0
    while True:
        q = {'prefix': PREFIX, 'max-keys': '1000'}
        if marker:
            q['marker'] = marker
        root = ET.fromstring(http(LIST_URL + '?' + urllib.parse.urlencode(q)))
        pages += 1
        keys = root.findall(S3NS + 'Contents')
        for k in keys:
            key = k.find(S3NS + 'Key').text
            lm = datetime.strptime(k.find(S3NS + 'LastModified').text, '%Y-%m-%dT%H:%M:%S.%fZ').replace(tzinfo=timezone.utc)
            objs[key] = {'last_modified': lm, 'size': int(k.find(S3NS + 'Size').text)}
        if root.find(S3NS + 'IsTruncated').text != 'true' or not keys:
            return objs, pages
        marker = keys[-1].find(S3NS + 'Key').text


def fetch_day(d):
    url = FILE_URL.format(d=d.isoformat())
    z = http(url)
    chk = http(url + '.CHECKSUM').decode().split()[0].lower()
    sha = hashlib.sha256(z).hexdigest()
    with zipfile.ZipFile(io.BytesIO(z)) as zf:
        names = zf.namelist()
        text = zf.read(names[0]).decode()
    return sha, chk, len(z), text


def days_in(a, b):
    d = a
    while d < b:
        yield d
        d += DAY


def process_days(days, objs):
    rows_out = []
    for d in days:
        kz = f'{PREFIX}{SYMBOL}-1s-{d.isoformat()}.zip'
        oz, oc = objs.get(kz), objs.get(kz + '.CHECKSUM')
        rec = {'date': d.isoformat(), 'segment': 'dev' if d < HOLD_START else 'hold',
               'zip_exists': oz is not None, 'checksum_exists': oc is not None}
        if oz and oc:
            lm = max(oz['last_modified'], oc['last_modified'])
            rec['last_modified'] = lm.isoformat()
            rec['eligible'] = lm <= avail_deadline(d)
        else:
            rec['eligible'] = False
        rec['content_ok'] = False
        if rec['eligible']:
            sha, chk, size, text = fetch_day(d)
            rec.update(sha256=sha, sha_match=(sha == chk), bytes=size)
            ok, err, counts = validate_day(parse_rows(text), d)
            rec.update(err)
            rec['content_ok'] = ok and rec['sha_match']
            s, num, den, used = day_score(counts)
            rec.update(S_num=num, S_den=den, minutes_used=used, S=(float(s) if s is not None else ''))
            if ok:
                tot, zero, fano = day_descriptors(counts)
                rec.update(total_count=tot, zero_share=round(zero, 8), fano=fano)
        rows_out.append(rec)
    return rows_out


def write_csv(path, rows):
    keys = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    with open(path, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def summarize(rows):
    el = [r for r in rows if r['eligible']]
    good = [r for r in el if r['content_ok'] and r['S_den']]
    series = [(r['date'], Fraction(r['S_num'], r['S_den']) if (r['content_ok'] and r['S_den']) else None,
               r['eligible']) for r in rows]
    w = weights(series)
    seg = {r['date']: r['segment'] for r in rows}
    wd = [float(x) for d, x in w if seg[d] == 'dev']
    wh = [float(x) for d, x in w if seg[d] == 'hold']
    dev_good = [r for r in good if r['segment'] == 'dev']
    S = [r['S_num'] / r['S_den'] for r in dev_good]
    rhos = {
        'S_vs_log_total_count': spearman(S, [math.log(r['total_count']) for r in dev_good]),
        'S_vs_zero_share': spearman(S, [r['zero_share'] for r in dev_good]),
        'S_vs_fano_minute_counts': spearman(S, [r['fano'] for r in dev_good]),
    }
    data_share = len(good) / len(el) if el else 0.0
    ne_dev, ne_hold = n_eff(wd), n_eff(wh)
    out = {
        'days_total': len(rows),
        'days_dev': sum(1 for r in rows if r['segment'] == 'dev'),
        'days_hold': sum(1 for r in rows if r['segment'] == 'hold'),
        'zip_and_checksum_exist': sum(1 for r in rows if r['zip_exists'] and r['checksum_exists']),
        'eligible_dev': sum(1 for r in el if r['segment'] == 'dev'),
        'eligible_hold': sum(1 for r in el if r['segment'] == 'hold'),
        'content_ok_with_S': len(good),
        'sha_mismatch': sum(1 for r in el if not r.get('sha_match', True)),
        'data_share': data_share,
        'w_days_dev': len(wd), 'w_days_hold': len(wh),
        'acf_w_dev_1_10': [round(acf(wd, k), 6) for k in range(1, 11)] if len(wd) > 11 else [],
        'acf_w_hold_1_10': [round(acf(wh, k), 6) for k in range(1, 11)] if len(wh) > 11 else [],
        'n_eff_dev': ne_dev, 'n_eff_hold': ne_hold,
        'spearman_dev': rhos,
        'S_dev_mean': sum(S) / len(S) if S else None,
        'S_dev_sorted_quantiles': ([sorted(S)[int(q * (len(S) - 1))] for q in (0.05, 0.25, 0.5, 0.75, 0.95)] if S else []),
    }
    out.update(verdict(data_share, ne_dev, ne_hold, rhos))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['sample', 'run'])
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.outdir, exist_ok=True)
    t0 = time.time()
    objs, pages = list_objects()
    days = list(days_in(D_START, D_END))
    if a.mode == 'sample':
        days = days[::SAMPLE_STEP]
    rows = process_days(days, objs)
    write_csv(os.path.join(a.outdir, 'days.csv'), rows)
    meta = {'mode': a.mode, 'list_pages': pages, 'objects_listed': len(objs),
            'bytes_downloaded_zip': sum(r.get('bytes', 0) for r in rows),
            'seconds': round(time.time() - t0, 1),
            'columns_read': ['open_time(0)', 'close_time(6)', 'number_of_trades(8)'],
            'prices_or_returns_read': False}
    if a.mode == 'run':
        meta['summary'] = summarize(rows)
    else:
        el = [r for r in rows if r['eligible']]
        meta['sample'] = {'days': len(rows), 'eligible': len(el),
                          'content_ok': sum(1 for r in el if r['content_ok']),
                          'sha_match': sum(1 for r in el if r.get('sha_match'))}
    with open(os.path.join(a.outdir, 'step0.json'), 'w') as f:
        json.dump(meta, f, indent=1, default=str)
    print(json.dumps(meta, indent=1, default=str))


if __name__ == '__main__':
    sys.exit(main())
