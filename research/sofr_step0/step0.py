"""SOFR_UPPER_TAIL_FUNDING_STRESS_1D — krok 0 (DATA-ONLY). FROZEN podle research/sofr_step0/PROTOCOL.md.

Čte jen veřejné ALFRED exporty SOFR99 a SOFR (initial release only). Žádné ceny, výnosy ani P/L.
    python -I research/sofr_step0/step0.py {fetch|run} --outdir DIR
"""
import argparse
import bisect
import csv
import hashlib
import http.cookiejar
import io
import json
import math
import os
import re
import statistics
import sys
import urllib.parse
import urllib.request
import zipfile
from datetime import date, timedelta
from fractions import Fraction

SERIES = ('SOFR99', 'SOFR')
URL = 'https://alfred.stlouisfed.org/series/downloaddata?seid={}'
CHUNKS = (
    ('early', '2019-03-29', '2020-12-31'),
    ('2021', '2021-01-01', '2021-12-31'),
    ('2022', '2022-01-01', '2022-12-31'),
    ('2023', '2023-01-01', '2023-12-31'),
    ('2024', '2024-01-01', '2024-12-31'),
    ('late', '2025-01-01', '2026-10-01'),
)
# Referenční SHA-256 CSV členů (Dot #125 8305993478, root/helper 12/12 MATCH).
REF_SHA = {
    ('SOFR99', 'early'): 'f45ffd5ee059cd562cbf09c01d5f4f545e35baed7aee9b8de55de4048ca9721a',
    ('SOFR', 'early'): '67efadccf89143a42dfae2f1648942b317c9ad669d261868b03fbea20ffab53f',
    ('SOFR99', '2021'): 'c7ae6e97792cd2897fae9b3d9846fafeee27037caab771a923d0d495932944fc',
    ('SOFR', '2021'): '614b46aee195102b720b66f22dc13ae7be1bb7a1fe4465988cebac3409f147fc',
    ('SOFR99', '2022'): '6c72f05b875ae03af44878dce459f375ca6a3f367adab2b7e98ac6117a451966',
    ('SOFR', '2022'): '82c08c2d92a68a96b65325d4bb1b1e0ac07d03273d2c0e76986a3e4c3543e666',
    ('SOFR99', '2023'): '9eb8973881ad0403ae80e87f3c587f5ad2c6fcd6a9fbd69d83a3dda08d695c14',
    ('SOFR', '2023'): '51f0bae10914ab6761abbad20d8358a2fdfa4afde2fc2cd8545d217d6793f2a7',
    ('SOFR99', '2024'): '5b152ed50397d82bd77bbc814a9a0bbe46f8da3ba5e58ff6ef03c9016b9128bb',
    ('SOFR', '2024'): '92b25adfafb8e397b81f12bd7fdc6163c5cc3531629650de5c922eaaa65338cc',
    ('SOFR99', 'late'): 'c6c0a9315b44c08878082abe375356de65478b55554480703685f4cc808f68a8',
    ('SOFR', 'late'): '0529c93ab1f93a41be4ba0a314871657f2c380818eabe46c5a9c3b7e7235ca72',
}
VINTAGE_START, VINTAGE_END = date(2019, 3, 29), date(2026, 10, 1)   # release r ∈ [start, end)
CUT = date(2024, 11, 14)                                             # rozhodnutí < CUT = vývoj, ≥ CUT = holdout
WARMUP, K = 180, 10
MAX_VINTAGES = 450
# Brána překryvu: samotná sazba/změna, kalendář, proxy politiky. spread_level_bps jen popisně (x je jeho diference).
OVERLAP_GATED = ('median_level', 'dmedian_bps', 'abs_dmedian_bps', 'month_end', 'quarter_end', 'post_period_end',
                 'policy_move')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
NUM_RE = re.compile(r'^-?\d+(\.\d+)?$')


# ---------------------------------------------------------------- stažení (jen GitHub Actions)
def parse_vintages(html):
    """Všechny hodnoty <option value="YYYY-MM-DD"> (seznam vintage), seřazené, unikátní."""
    return sorted(set(re.findall(r'<option[^>]*\bvalue="(\d{4}-\d{2}-\d{2})"', html)))


def hidden_fields(html):
    out = []
    for tag in re.findall(r'<input\b[^>]*>', html):
        if re.search(r'\btype="hidden"', tag):
            n, v = re.search(r'\bname="([^"]*)"', tag), re.search(r'\bvalue="([^"]*)"', tag)
            if n:
                out.append((n.group(1), v.group(1) if v else ''))
    return out


def chunk_vintages(vintages, start, end):
    sel = [v for v in vintages if start <= v <= end]
    if not sel:
        raise ValueError(f'chunk {start}..{end}: žádné vintage')
    if len(sel) > MAX_VINTAGES:
        raise ValueError(f'chunk {start}..{end}: {len(sel)} vintage > {MAX_VINTAGES}')
    return sel


def form_fields(hidden, start, end, selected):
    obs_start = (date.fromisoformat(start) - timedelta(days=7)).isoformat()
    own = {'form[units]', 'form[obs_start_date]', 'form[obs_end_date]', 'form[entered_vintage_dates]',
           'form[file_type]', 'form[file_format]', 'form[download_data]', 'form[selected_vintage_dates][]'}
    f = [(n, v) for n, v in hidden if n not in own]
    f += [('form[units]', 'lin'), ('form[obs_start_date]', obs_start), ('form[obs_end_date]', end),
          ('form[entered_vintage_dates]', ''), ('form[file_type]', '4'), ('form[file_format]', 'csv'),
          ('form[download_data]', 'Download data')]
    f += [('form[selected_vintage_dates][]', v) for v in selected]
    return f


def extract_csv(blob):
    """CSV člen *_initial_release_only.csv ze ZIP, nebo přímo CSV. Vrací (jméno, bytes)."""
    if blob[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(blob))
        names = [n for n in z.namelist() if n.lower().endswith('.csv') and 'initial_release' in n.lower()]
        if len(names) != 1:
            raise ValueError(f'ZIP: očekáván 1 CSV initial_release, nalezeno {z.namelist()}')
        return names[0], z.read(names[0])
    if blob[:len(b'period_start_date')] == b'period_start_date':
        return '(plain)', blob
    raise ValueError('odpověď není ZIP ani CSV: ' + blob[:80].decode('latin-1'))


def fetch_all():   # pragma: no cover - síť jen v CI
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    op.addheaders = [('User-Agent', 'xrp-bot-v6-paper-research-step0')]
    raw, meta = {}, {}
    for s in SERIES:
        html = op.open(URL.format(s), timeout=60).read().decode('utf-8', 'replace')
        vint, hid = parse_vintages(html), hidden_fields(html)
        meta[s] = {'vintage_options': len(vint), 'hidden_fields': [n for n, _ in hid]}
        for name, a, b in CHUNKS:
            sel = chunk_vintages(vint, a, b)
            body = urllib.parse.urlencode(form_fields(hid, a, b, sel)).encode()
            blob = op.open(urllib.request.Request(URL.format(s), data=body), timeout=120).read()
            member, data = extract_csv(blob)
            raw[(s, name)] = data
            meta[s][name] = {'vintages': len(sel), 'member': member, 'bytes': len(data),
                             'sha256': hashlib.sha256(data).hexdigest()}
    return raw, meta


# ---------------------------------------------------------------- parser (striktní, R1 MINOR)
def parse_csv(data, series):
    """Striktně: hlavička přesně period_start_date,<series>,realtime_start_date; ISO data; hodnota číslo, nebo '.'/'' =
    chybí (ALFRED píše prázdné pole, zjištěno fetch během 53312490035)."""
    text = data.decode('utf-8-sig')
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or rows[0] != ['period_start_date', series, 'realtime_start_date']:
        raise ValueError(f'{series}: neočekávaná hlavička {rows[:1]}')
    out = []
    for i, r in enumerate(rows[1:], 2):
        if r == []:
            continue
        if len(r) != 3 or not DATE_RE.match(r[0]) or not DATE_RE.match(r[2]):
            raise ValueError(f'{series}: řádek {i} neplatný: {r}')
        if r[1] not in ('.', '') and not NUM_RE.match(r[1]):
            raise ValueError(f'{series}: řádek {i} hodnota neplatná: {r}')
        out.append((date.fromisoformat(r[0]), None if r[1] in ('.', '') else Fraction(r[1]), date.fromisoformat(r[2])))
    return out


def merge_rows(chunks):
    """Sloučení chunků jedné řady. Pro každé obs nejmenší realtime_start s hodnotou; shodný realtime s jinou
    hodnotou = konflikt (obs neplatné). Vrací (obs -> (hodnota|None, realtime|None, konflikt), diagnostika)."""
    by = {}
    for rows in chunks:
        for obs, val, rt in rows:
            by.setdefault(obs, []).append((rt, val))
    out, diag = {}, {'rows': sum(len(c) for c in chunks), 'obs': len(by), 'dup_rows': 0, 'conflicts': 0}
    for obs, lst in by.items():
        diag['dup_rows'] += len(lst) - 1
        vals = [(rt, v) for rt, v in lst if v is not None]
        if not vals:
            out[obs] = (None, None, False)
            continue
        rt0 = min(rt for rt, _ in vals)
        cand = {v for rt, v in vals if rt == rt0}
        if len(cand) != 1:
            diag['conflicts'] += 1
            out[obs] = (None, rt0, True)
        else:
            out[obs] = (cand.pop(), rt0, False)
    return out, diag


# ---------------------------------------------------------------- konstrukce x_t a w_t
def build_pairs(p99, med):
    """Seřazené obs (sjednocení obou řad) s platností páru. Pár platný ⇔ obě hodnoty, bez konfliktu,
    realtime ≥ obs (jinak clock mismatch), r = max(realtime) ∈ [VINTAGE_START, VINTAGE_END)."""
    # Řádek bez hodnoty v OBOU řadách (a bez konfliktu) = den bez fixingu (svátek SIFMA), ne pozorování: nepočítá se
    # do seznamu obs a nepřerušuje adjacency (fetch 53312669976: 84 takových řádků; 2 obs jen bez SOFR99 = chybí).
    obs_all = sorted(d for d in set(p99) | set(med)
                     if p99.get(d, (None, None, False))[0] is not None or med.get(d, (None, None, False))[0] is not None
                     or p99.get(d, (None, None, False))[2] or med.get(d, (None, None, False))[2])
    rel_count = {}
    tmp = []
    for d in obs_all:
        a, b = p99.get(d, (None, None, False)), med.get(d, (None, None, False))
        rec = {'obs': d, 'p99': a[0], 'med': b[0], 'rt_p99': a[1], 'rt_med': b[1], 'reason': ''}
        if a[2] or b[2]:
            rec['reason'] = 'conflict'
        elif a[0] is None or b[0] is None:
            rec['reason'] = 'missing_p99' if a[0] is None else 'missing_median'
        else:
            r = max(a[1], b[1])
            rec['release'] = r
            if a[1] < d or b[1] < d:
                rec['reason'] = 'clock_mismatch'
            elif not (VINTAGE_START <= r < VINTAGE_END):
                rec['reason'] = 'outside_vintage_range'
            else:
                rel_count[r] = rel_count.get(r, 0) + 1
        tmp.append(rec)
    for rec in tmp:
        if not rec['reason'] and rel_count[rec['release']] > 1:
            rec['reason'] = 'multi_obs_release'
        rec['valid'] = not rec['reason']
        if rec['valid']:
            rec['spread_bps'] = (rec['p99'] - rec['med']) * 100
    return tmp


def innovations(pairs):
    """x_t = spread_t − spread_{předchozí obs}; platné jen když obs t i bezprostředně předchozí obs (v sjednoceném
    seznamu) jsou platné páry. Rozhodnutí = release + 1 kalendářní den (05:05 UTC)."""
    out = []
    for i, rec in enumerate(pairs):
        if not rec['valid'] or i == 0 or not pairs[i - 1]['valid']:
            continue
        prev = pairs[i - 1]
        if prev['release'] >= rec['release']:
            continue   # nejasná adjacency (pořadí zveřejnění) ⇒ žádné rozhodnutí
        out.append({'obs': rec['obs'], 'release': rec['release'], 'decision': rec['release'] + timedelta(days=1),
                    'x': rec['spread_bps'] - prev['spread_bps'], 'spread_bps': rec['spread_bps'],
                    'med': rec['med'], 'dmed_bps': (rec['med'] - prev['med']) * 100})
    return out


def add_weights(inn):
    """w = 1 − midrank(x vs předchozích 180 platných x) / 180 (přesné ties, Fraction). Prvních 180 = warmup."""
    hist = []
    for e in inn:
        if len(hist) >= WARMUP:
            win = sorted(hist[-WARMUP:])
            lt, le = bisect.bisect_left(win, e['x']), bisect.bisect_right(win, e['x'])
            e['w'] = 1 - Fraction(lt + le, 2 * WARMUP)
            e['segment'] = 'dev' if e['decision'] < CUT else 'hold'
        else:
            e['w'], e['segment'] = None, 'warmup'
        hist.append(e['x'])
    return inn


def neff(x, k=K):
    n = len(x)
    if n <= k + 1:
        return 0.0
    m = math.fsum(x) / n
    d = [a - m for a in x]
    v = math.fsum(a * a for a in d)
    if v == 0:
        return 0.0
    s = 0.0
    for j in range(1, k + 1):
        rho = math.fsum(d[i] * d[i + j] for i in range(n - j)) / v
        s += (1 - j / (k + 1)) * max(rho, 0.0)
    return n / (1 + 2 * s)


def acf1(x):
    n = len(x)
    m = math.fsum(x) / n
    d = [a - m for a in x]
    v = math.fsum(a * a for a in d)
    return math.fsum(d[i] * d[i + 1] for i in range(n - 1)) / v if v else 0.0


def _ranks(v):
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for t in range(i, j + 1):
            r[order[t]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = _ranks(a), _ranks(b)
    if len(set(ra)) < 2 or len(set(rb)) < 2:
        return 0.0
    return statistics.correlation(ra, rb)


def calendar_flags(pairs, inn):
    """month_end/quarter_end: obs je poslední obs měsíce/čtvrtletí v sjednoceném seznamu; post_period_end: první
    obs po konci měsíce; policy_move: |Δmedián| ≥ 10 bp (proxy FOMC/změny sazeb, bez externího kalendáře)."""
    obs = [p['obs'] for p in pairs]
    nxt = {obs[i]: (obs[i + 1] if i + 1 < len(obs) else None) for i in range(len(obs))}
    prv = {obs[i]: (obs[i - 1] if i else None) for i in range(len(obs))}
    for e in inn:
        d, n, p = e['obs'], nxt[e['obs']], prv[e['obs']]
        e['month_end'] = n is not None and (n.month != d.month or n.year != d.year)
        e['quarter_end'] = e['month_end'] and d.month in (3, 6, 9, 12)
        e['post_period_end'] = p is not None and (p.month != d.month or p.year != d.year)
        e['policy_move'] = abs(e['dmed_bps']) >= 10
    return inn


def evaluate(pairs, inn, sha_ok):
    dev = [e for e in inn if e['segment'] == 'dev']
    hold = [e for e in inn if e['segment'] == 'hold']
    wdev, whold = [float(e['w']) for e in dev], [float(e['w']) for e in hold]
    valid_pairs = sum(p['valid'] for p in pairs)
    reasons = {}
    for p in pairs:
        if p['reason']:
            reasons[p['reason']] = reasons.get(p['reason'], 0) + 1
    lags = {}
    for p in pairs:
        if p['valid']:
            L = (p['release'] - p['obs']).days
            lags[L] = lags.get(L, 0) + 1
    neg_spread = sum(1 for p in pairs if p['valid'] and p['spread_bps'] < 0)
    x_dev = [float(e['x']) for e in dev]
    feats = {
        'median_level': [float(e['med']) for e in dev],
        'dmedian_bps': [float(e['dmed_bps']) for e in dev],
        'abs_dmedian_bps': [abs(float(e['dmed_bps'])) for e in dev],
        'spread_level_bps': [float(e['spread_bps']) for e in dev],
        'month_end': [int(e['month_end']) for e in dev],
        'quarter_end': [int(e['quarter_end']) for e in dev],
        'post_period_end': [int(e['post_period_end']) for e in dev],
        'policy_move': [int(e['policy_move']) for e in dev],
    }
    rho = {k: (spearman(x_dev, v) if x_dev else 0.0) for k, v in feats.items()}
    extreme = [e for e in dev if e['w'] <= Fraction(1, 10)]
    cal = [e for e in extreme if e['month_end'] or e['quarter_end'] or e['post_period_end'] or e['policy_move']]
    cal_share = len(cal) / len(extreme) if extreme else 1.0
    summ = {
        'obs_union_with_value': len(pairs), 'valid_pairs': valid_pairs, 'invalid_reasons': reasons,
        'lag_days_valid_pairs': {str(k): v for k, v in sorted(lags.items())},
        'negative_spread_valid_pairs': neg_spread, 'clock_mismatch': reasons.get('clock_mismatch', 0),
        'innovations': len(inn), 'warmup': sum(e['segment'] == 'warmup' for e in inn),
        'w_days_dev': len(dev), 'w_days_hold': len(hold),
        'w_var_dev': statistics.pvariance(wdev) if wdev else 0.0,
        'w_var_hold': statistics.pvariance(whold) if whold else 0.0,
        'w_distinct_dev': len(set(wdev)), 'w_distinct_hold': len(set(whold)),
        'n_eff_dev': neff(wdev), 'n_eff_hold': neff(whold),
        'acf1_x_dev': acf1(x_dev) if len(x_dev) > 2 else 0.0,
        'acf1_x_hold': acf1([float(e['x']) for e in hold]) if len(hold) > 2 else 0.0,
        'spearman_x_dev': rho,
        'extreme_dev_w_le_0.1': len(extreme), 'extreme_dev_calendar_or_policy_share': cal_share,
        'reference_dot': {'valid_pairs_all': 1873, 'valid_innovations': 1866, 'w_days_dev': 1218, 'w_days_hold': 468,
                          'n_eff_dev': 1202.793241535, 'n_eff_hold': 411.039708878,
                          'lags_1_2_3_4': [1459, 21, 328, 64]},
    }
    data_ok = sha_ok and valid_pairs > 0 and len(inn) / valid_pairs >= 0.95 and neg_spread == 0 \
        and reasons.get('clock_mismatch', 0) == 0
    if not sha_ok:
        status = 'SOURCE_MISMATCH_STOP'
    elif not data_ok:
        status = 'DATA_NO-GO'
    elif min(summ['w_var_dev'], summ['w_var_hold']) <= 0 or min(summ['w_distinct_dev'], summ['w_distinct_hold']) < 20:
        status = 'DEGENERATE_NO-GO'
    elif summ['n_eff_dev'] < 300 or summ['n_eff_hold'] < 75:
        status = 'POWER_NO-GO'
    elif max(abs(v) for k, v in rho.items() if k in OVERLAP_GATED) >= 0.5 or cal_share >= 0.5:
        status = 'OVERLAP_NO-GO'
    else:
        status = 'STEP0_PASS_PIT_HOLD'
    summ['status'] = status
    summ['pit'] = 'DATE_WITNESS_RECEIPT_UNPROVEN'
    return summ


def _dump_days(path, pairs, inn):
    by = {e['obs']: e for e in inn}
    cols = ['obs', 'p99', 'med', 'rt_p99', 'rt_med', 'release', 'valid', 'reason', 'spread_bps', 'decision', 'x',
            'dmed_bps', 'segment', 'w', 'month_end', 'quarter_end', 'post_period_end', 'policy_move']
    with open(path, 'w', newline='') as f:
        wr = csv.writer(f)
        wr.writerow(cols)
        for p in pairs:
            e = by.get(p['obs'], {})
            row = {**p, **e}
            wr.writerow(['' if row.get(c) is None else (str(row[c]) if not isinstance(row[c], Fraction)
                                                          else f'{row[c].numerator}/{row[c].denominator}')
                         for c in cols])


def compute(raw):
    merged, diag = {}, {}
    for s in SERIES:
        merged[s], diag[s] = merge_rows([parse_csv(raw[(s, n)], s) for n, _, _ in CHUNKS])
    pairs = build_pairs(merged['SOFR99'], merged['SOFR'])
    inn = calendar_flags(pairs, add_weights(innovations(pairs)))
    return pairs, inn, diag


def main():   # pragma: no cover - síť jen v CI
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['fetch', 'run'])
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args()
    os.makedirs(os.path.join(a.outdir, 'raw'), exist_ok=True)
    raw, meta = fetch_all()
    sha = {f'{s}/{n}': meta[s][n]['sha256'] for s in SERIES for n, _, _ in CHUNKS}
    mism = [k for k in sha if sha[k] != REF_SHA[tuple(k.split('/'))]]
    for (s, n), data in raw.items():
        open(os.path.join(a.outdir, 'raw', f'{s}_{n}.csv'), 'wb').write(data)
    out = {'mode': a.mode, 'meta': meta, 'sha_mismatch': mism, 'sha_ok': not mism}
    print(json.dumps(meta, indent=1))
    print('SHA mismatch:', mism, flush=True)
    pairs, inn, diag = compute(raw)
    out['merge'] = diag
    if a.mode == 'fetch':
        out['summary'] = {'obs_union': len(pairs), 'valid_pairs': sum(p['valid'] for p in pairs),
                          'innovations': len(inn)}
    else:
        out['summary'] = evaluate(pairs, inn, not mism)
        _dump_days(os.path.join(a.outdir, 'days.csv'), pairs, inn)
    json.dump(out, open(os.path.join(a.outdir, 'step0.json'), 'w'), indent=1, default=str)
    print(json.dumps(out['summary'], indent=1, default=str))
    print('SHA mismatch:', mism)
    return 0


if __name__ == '__main__':
    sys.exit(main())
