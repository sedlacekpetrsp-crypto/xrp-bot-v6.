"""AAVE_STABLE_BORROW_PRESSURE krok 0 (i): power audit z DefiLlama (PROTOCOL_STEP0.md, FROZEN af28410).

PAPER research only. Čte jen denní sazby výpůjček (apyBaseBorrow), žádné ceny, žádné výnosy, žádné objednávky.
Použití:  python -I power.py run --outdir DIR      (síť; jen v GitHub Actions)
          python -I power.py recount --outdir DIR  (offline přepočet z uložených surových odpovědí)
"""
import argparse
import gzip
import hashlib
import json
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from statistics import median

ASSETS = ('USDC', 'USDT')
LOOKBACK = 28
THRESHOLD_PP = 0.50          # 50 bps v procentních bodech APY (FROZEN)
DESCRIPTIVE_PP = (0.25, 1.00)  # jen popisně
DEV_END = date(2024, 12, 31)
END = date(2026, 11, 30)
GATE_TOTAL, GATE_HOLD = 300, 75
NOGO_TOTAL, NOGO_HOLD = 200, 50
MIN_COVERAGE = 0.90
POOLS_URL = 'https://yields.llama.fi/pools'
CHART_URL = 'https://yields.llama.fi/chartLendBorrow/{}'
DAY = timedelta(days=1)


def select_pools(pools):
    """§3: aave-v3 / Ethereum / USDC|USDT / prázdný poolMeta; při víc kandidátech max tvlUsd."""
    chosen, cands = {}, {a: [] for a in ASSETS}
    for p in pools:
        if p.get('project') == 'aave-v3' and p.get('chain') == 'Ethereum' and p.get('symbol') in ASSETS \
                and not p.get('poolMeta'):
            cands[p['symbol']].append({'pool': p.get('pool'), 'tvlUsd': p.get('tvlUsd'), 'poolMeta': p.get('poolMeta')})
    for a in ASSETS:
        if cands[a]:
            chosen[a] = max(cands[a], key=lambda c: (c['tvlUsd'] or 0))['pool']
    return chosen, cands


def _parse_ts(s):
    if isinstance(s, (int, float)):
        return datetime.fromtimestamp(s, tz=timezone.utc)
    t = datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def daily_rates(rows):
    """R(D) = poslední záznam v UTC dni D−1 (nejpozdější hodnota před D 00:00). Neplatné hodnoty vynechány."""
    last = {}
    for r in rows:
        v = r.get('apyBaseBorrow')
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v != v or v < 0 or v == float('inf'):
            continue
        t = _parse_ts(r['timestamp'])
        d = t.date()
        if d not in last or t >= last[d][0]:
            last[d] = (t, float(v))
    return {d + DAY: v for d, (t, v) in last.items()}


def signal(series, d, thr):
    """True/False/None(UNKNOWN). series: {asset: {date: rate}}."""
    for a in ASSETS:
        s = series[a]
        if d not in s or any(d - DAY * i not in s for i in range(1, LOOKBACK + 1)):
            return None
    return all(series[a][d] - median(series[a][d - DAY * i] for i in range(1, LOOKBACK + 1)) >= thr for a in ASSETS)


def count(series, thr, first, last):
    """Epizoda = TRUE, kdy poslední předchozí platný stav byl FALSE; UNKNOWN neresetuje."""
    prev, d = None, first
    out = {'valid_days': 0, 'unknown_days': 0, 'true_days': 0, 'episodes': [], 'true_runs': []}
    run = 0
    while d <= last:
        s = signal(series, d, thr)
        if s is None:
            out['unknown_days'] += 1
        else:
            out['valid_days'] += 1
            if s:
                out['true_days'] += 1
                run += 1
                if prev is False:
                    out['episodes'].append(d.isoformat())
            else:
                if run:
                    out['true_runs'].append(run)
                run = 0
            prev = s
        d += DAY
    if run:
        out['true_runs'].append(run)
    ep = out['episodes']
    out['n_eff'] = len(ep)
    out['n_dev'] = sum(1 for e in ep if date.fromisoformat(e) <= DEV_END)
    out['n_holdout'] = out['n_eff'] - out['n_dev']
    out['mean_true_run'] = round(sum(out['true_runs']) / len(out['true_runs']), 2) if out['true_runs'] else 0
    del out['true_runs']
    return out


def evaluate(series):
    starts = [min(series[a]) for a in ASSETS if series[a]]
    if len(starts) < 2:
        return {'verdict': 'DATA_BLOCKED_i', 'reason': 'chybí řada'}
    both_start = max(starts)
    days = (END - both_start).days + 1
    covered = sum(1 for i in range(days) if all(both_start + DAY * i in series[a] for a in ASSETS))
    coverage = covered / days if days > 0 else 0.0
    first = both_start + DAY * LOOKBACK
    main = count(series, THRESHOLD_PP, first, END)
    res = {'both_start': both_start.isoformat(), 'coverage': round(coverage, 4), 'first_signal_day': first.isoformat(),
           'main_50bps': main,
           'descriptive': {f'{int(t*100)}bps': {k: v for k, v in count(series, t, first, END).items() if k != 'episodes'}
                           for t in DESCRIPTIVE_PP}}
    if coverage < MIN_COVERAGE:
        res['verdict'] = 'DATA_BLOCKED_i'
    elif main['n_eff'] < NOGO_TOTAL or main['n_holdout'] < NOGO_HOLD:
        res['verdict'] = 'POWER_NO-GO'
    elif main['n_eff'] < GATE_TOTAL or main['n_holdout'] < GATE_HOLD:
        res['verdict'] = 'HRANICNI'
    else:
        res['verdict'] = 'STEP0_i_PASS'
    return res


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


def load_series(outdir, chosen):
    series = {}
    for a in ASSETS:
        raw = gzip.open(f'{outdir}/raw_chart_{a}.json.gz').read()
        series[a] = daily_rates(json.loads(raw)['data'])
    return series


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['run', 'recount'])
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args(argv)
    import os
    os.makedirs(a.outdir, exist_ok=True)
    meta = {'protocol': 'research/aave_borrow_pressure_step0/PROTOCOL_STEP0.md (FROZEN af28410)',
            'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds')}
    if a.mode == 'run':
        try:
            st, body = _get(POOLS_URL)
            chosen, cands = select_pools(json.loads(body)['data'])
        except Exception as e:  # noqa: BLE001
            meta.update(verdict='DATA_BLOCKED_i', reason=f'pools: {e}')
            json.dump(meta, open(f'{a.outdir}/step0.json', 'w'), indent=2, ensure_ascii=False)
            return 0
        meta['pool_candidates'] = cands
        meta['pools'] = chosen
        if set(chosen) != set(ASSETS):
            meta.update(verdict='DATA_BLOCKED_i', reason='chybí pool')
            json.dump(meta, open(f'{a.outdir}/step0.json', 'w'), indent=2, ensure_ascii=False)
            return 0
        meta['sha256'] = {}
        for asset in ASSETS:
            try:
                st, body = _get(CHART_URL.format(chosen[asset]))
                json.loads(body)['data']
            except Exception as e:  # noqa: BLE001
                meta.update(verdict='DATA_BLOCKED_i', reason=f'chart {asset}: {e}')
                json.dump(meta, open(f'{a.outdir}/step0.json', 'w'), indent=2, ensure_ascii=False)
                return 0
            with gzip.GzipFile(f'{a.outdir}/raw_chart_{asset}.json.gz', 'wb', mtime=0) as f:
                f.write(body)
            meta['sha256'][asset] = hashlib.sha256(body).hexdigest()
        json.dump({'pools': chosen, 'sha256': meta['sha256']}, open(f'{a.outdir}/sources.json', 'w'), indent=2)
    else:
        src = json.load(open(f'{a.outdir}/sources.json'))
        chosen = src['pools']
        for asset in ASSETS:
            raw = gzip.open(f'{a.outdir}/raw_chart_{asset}.json.gz').read()
            assert hashlib.sha256(raw).hexdigest() == src['sha256'][asset], f'SHA mismatch {asset}'
        meta['pools'], meta['sha256'] = chosen, src['sha256']
    series = load_series(a.outdir, chosen)
    meta.update(evaluate(series))
    name = 'step0.json' if a.mode == 'run' else 'recount.json'
    json.dump(meta, open(f'{a.outdir}/{name}', 'w'), indent=2, ensure_ascii=False)
    print(json.dumps({k: meta[k] for k in ('verdict',) if k in meta}, ensure_ascii=False),
          meta.get('main_50bps', {}).get('n_eff'), meta.get('main_50bps', {}).get('n_holdout'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
