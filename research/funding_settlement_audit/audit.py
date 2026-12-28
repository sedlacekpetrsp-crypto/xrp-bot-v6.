"""Read-only OKX funding SETTLEMENT-HISTORY audit (varianta A; Dot 8137355234, Dot 8140929659; Claude 0656).

PAPER only, data-only. No prices, no P/L, no ledger/quarantine/protocol change, not imported by any bot.
Input : intervals.csv (47 SPOT-LED V3/V4 CLOSE s explicitním filled_at, freeze at <= 1798414831000,
        read-only SQL 2026-12-28; jen symbol/strana/časy).
Source: OKX GET /api/v5/public/funding-rate-history (public, no key). Raw responses + sha256 + retrieval
        time are stored. The archive (market-data-history module=3) is NOT used here (T+2, UTC+8).
Per interval [filled_at - 5 min, closed_at + 5 min] (frozen ASSESSMENT_MARGIN_MS):
  COVERED_NO_SETTLEMENT : history covers the window on both sides and no fundingTime falls inside
  SETTLEMENT_IN_WINDOW  : >=1 real settlement (identity instId+fundingTime, realizedRate) inside
  NOT_COVERED           : history does not reach before lo or after hi (incomplete, NOT zero funding)
  SOURCE_ERROR          : HTTP/API error for the instrument (DATA_BLOCKED for it, NOT zero funding)
Coverage rule: need a settlement with fundingTime < lo AND one with fundingTime > hi (strict), otherwise
NOT_COVERED. A missing day is never treated as zero funding.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ASSESSMENT_MARGIN_MS = 5 * 60_000          # = research/funding_stress.py (frozen)
URL = 'https://www.okx.com/api/v5/public/funding-rate-history'
LIMIT = 100
MAX_PAGES = 10


def inst_id(symbol: str) -> str:
    if not symbol.endswith('USDT') or len(symbol) <= 4:
        raise ValueError(f'unexpected symbol {symbol!r}')
    return f'{symbol[:-4]}-USDT-SWAP'


def load_intervals(path):
    rows = []
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            a, b = int(r['filled_at_ms']), int(r['closed_at_ms'])
            if b < a:
                raise ValueError(f'closed < filled: {r}')
            rows.append(dict(bot=r['bot'], symbol=r['symbol'], side=int(r['side']), filled_at=a, closed_at=b))
    keys = [(r['bot'], r['symbol'], r['filled_at']) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError('duplicate interval')
    return rows


def classify(rows_hist, lo, hi):
    """rows_hist: list of dicts with int fundingTime. -> (status, settlements_in_window)."""
    ts = [h['fundingTime'] for h in rows_hist]
    inside = [h for h in rows_hist if lo <= h['fundingTime'] <= hi]
    if inside:
        return 'SETTLEMENT_IN_WINDOW', sorted(inside, key=lambda h: h['fundingTime'])
    if ts and min(ts) < lo and max(ts) > hi:
        return 'COVERED_NO_SETTLEMENT', []
    return 'NOT_COVERED', []


def parse_page(payload):
    if not isinstance(payload, dict) or str(payload.get('code')) != '0' or not isinstance(payload.get('data'), list):
        raise ValueError(f"api error: {str(payload)[:200]}")
    out = []
    for d in payload['data']:
        out.append(dict(instId=d['instId'], fundingTime=int(d['fundingTime']),
                        realizedRate=d.get('realizedRate'), fundingRate=d.get('fundingRate'),
                        method=d.get('method'), formulaType=d.get('formulaType')))
    return out


def fetch_inst(iid, oldest_needed, raw_dir, opener=urllib.request.urlopen):
    hist, after, pages = [], None, 0
    while pages < MAX_PAGES:
        url = f'{URL}?instId={iid}&limit={LIMIT}' + (f'&after={after}' if after else '')
        req = urllib.request.Request(url, headers={'User-Agent': 'xrp-bot-paper-audit/1'})
        t0 = int(time.time() * 1000)
        with opener(req, timeout=30) as resp:
            body = resp.read()
        (raw_dir / f'{iid}_p{pages}.json').write_bytes(body)
        (raw_dir / f'{iid}_p{pages}.meta').write_text(json.dumps(
            dict(url=url, retrieved_at_ms=t0, sha256=hashlib.sha256(body).hexdigest())))
        page = parse_page(json.loads(body))
        pages += 1
        if not page:
            break
        hist += page
        oldest = min(h['fundingTime'] for h in page)
        if oldest < oldest_needed:
            break
        after = oldest
        time.sleep(0.25)
    ids = [(h['instId'], h['fundingTime']) for h in hist]
    if len(ids) != len(set(ids)):
        raise ValueError(f'duplicate settlement identity for {iid}')
    if any(h['instId'] != iid for h in hist):
        raise ValueError(f'instId mismatch for {iid}')
    return hist


def run(intervals_csv, outdir, opener=urllib.request.urlopen):
    outdir = Path(outdir)
    raw = outdir / 'raw'
    raw.mkdir(parents=True, exist_ok=True)
    rows = load_intervals(intervals_csv)
    by_inst = {}
    for r in rows:
        by_inst.setdefault(inst_id(r['symbol']), []).append(r)
    hist, errors = {}, {}
    for iid, rs in sorted(by_inst.items()):
        need = min(r['filled_at'] for r in rs) - ASSESSMENT_MARGIN_MS - 24 * 3_600_000
        try:
            hist[iid] = fetch_inst(iid, need, raw, opener)
        except (urllib.error.URLError, ValueError, KeyError, OSError) as e:
            errors[iid] = f'{type(e).__name__}: {str(e)[:200]}'
    results = []
    for r in rows:
        iid = inst_id(r['symbol'])
        lo, hi = r['filled_at'] - ASSESSMENT_MARGIN_MS, r['closed_at'] + ASSESSMENT_MARGIN_MS
        if iid in errors:
            status, sets = 'SOURCE_ERROR', []
        else:
            status, sets = classify(hist[iid], lo, hi)
        results.append(dict(bot=r['bot'], instId=iid, side=r['side'], lo=lo, hi=hi, status=status,
                            settlements=[dict(fundingTime=s['fundingTime'], realizedRate=s['realizedRate'])
                                         for s in sets]))
    counts = {}
    for x in results:
        counts[x['status']] = counts.get(x['status'], 0) + 1
    summary = dict(n_intervals=len(results), counts=counts, source_errors=errors,
                   inst_settlements={k: len(v) for k, v in hist.items()},
                   note='data-only; no prices/P&L; NOT_COVERED/SOURCE_ERROR != zero funding')
    (outdir / 'results.json').write_text(json.dumps(results, indent=1))
    (outdir / 'summary.json').write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    return summary


if __name__ == '__main__':
    run(sys.argv[1], sys.argv[2])
