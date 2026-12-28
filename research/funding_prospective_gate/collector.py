"""FPG data-only collector: two real, time-separated reads of OKX funding-rate-history (PAPER, not imported by any bot).

Dot DOT-20261228-1000-FPG-1-R2 (#188 8145043564): "2 skutečné fetch >= 10 min, čistě metadatový výsledek".
Cohort = CSV argument, hash-pinned in FROZEN.sha256: intervals.csv (47 CLOSE, run 1) or
cohort_filled_since_20261227T2005Z.csv (22 CLOSE with filled_at >= 20:05Z, read-only SQL 2026-12-28 ~10:45Z, run 2). Subset "new" = filled_at >= 2026-12-27T20:05Z (Dot MINOR 8146620851; was closed_at) is reported separately. The collector itself reads no DB.
Per instrument: read A, wait SEPARATION, read B (one page limit=100: covers >= 4 days even at 1h funding).
Each read stores the exact raw bytes, sha256, HTTP Date, http status, local receive time and a unique fetch_id
(append-only under run/<GITHUB_RUN_ID>/). Evaluation = gate.evaluate (FPG-1r3) WITHOUT notional (mark/qty not in
the cohort) -> hits stay UNKNOWN(NO_NOTIONAL). Output = metadata only: no prices, no P/L, no reserve in USD.
"""
from __future__ import annotations

import csv
import email.utils
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import gate  # noqa: E402

URL = 'https://www.okx.com/api/v5/public/funding-rate-history'
NEW_FROM_MS = 1798401900000            # 2026-12-27T20:05:00Z (deploy e385ad82 cohort start, Dot)
SEPARATION_S = gate.MIN_SEPARATION_MS // 1000 + 45


def inst_id(symbol):
    if not symbol.endswith('USDT') or len(symbol) <= 4:
        raise ValueError(f'unexpected symbol {symbol!r}')
    return f'{symbol[:-4]}-USDT-SWAP'


def load(path):
    rows = []
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            rows.append(dict(bot=r['bot'], instId=inst_id(r['symbol']), side=int(r['side']),
                             filled_at=int(r['filled_at_ms']), closed_at=int(r['closed_at_ms'])))
    return rows


def fetch(iid, outdir, tag, opener=urllib.request.urlopen):
    """-> evidence object (dict) or None with error string. Raw bytes written before parsing."""
    fid = f'{tag}-{iid}-{uuid.uuid4().hex[:12]}'
    url = f'{URL}?instId={iid}&limit=100'
    req = urllib.request.Request(url, headers={'User-Agent': 'xrp-bot-paper-fpg/1'})
    try:
        with opener(req, timeout=30) as resp:
            body, status, date = resp.read(), resp.status, resp.headers.get('Date')
        t = int(time.time() * 1000)
    except (urllib.error.URLError, OSError) as e:
        return None, f'{type(e).__name__}: {str(e)[:200]}'
    sha = hashlib.sha256(body).hexdigest()
    (outdir / f'{fid}.raw').write_bytes(body)
    try:
        sd = int(email.utils.parsedate_to_datetime(date).timestamp() * 1000) if date else None
    except (TypeError, ValueError):
        sd = None
    meta = dict(fetch_id=fid, url=url, retrieved_at_ms=t, server_date=date, server_date_ms=sd,
                http_status=status, sha256=sha, bytes=len(body))
    (outdir / f'{fid}.meta.json').write_text(json.dumps(meta))
    return dict(meta, raw=body), None


def run(cohort_csv, outroot, opener=urllib.request.urlopen, sleep=time.sleep):
    out = Path(outroot) / os.environ.get('GITHUB_RUN_ID', 'local')
    out.mkdir(parents=True, exist_ok=False)          # append-only: never overwrite an earlier run
    rows = load(cohort_csv)
    insts = sorted({r['instId'] for r in rows})
    reads, errs = {'A': {}, 'B': {}}, {'A': {}, 'B': {}}
    for tag in ('A', 'B'):
        if tag == 'B':
            sleep(SEPARATION_S)
        for iid in insts:
            ev, err = fetch(iid, out, tag, opener)
            if ev is None:
                errs[tag][iid] = err
            else:
                reads[tag][iid] = ev
            time.sleep(0.25)
    results = []
    for r in rows:
        res = gate.evaluate(dict(instId=r['instId'], side=r['side'], filled_at=r['filled_at'],
                                 closed_at=r['closed_at']),
                            reads['A'].get(r['instId']), reads['B'].get(r['instId']))
        a, b = reads['A'].get(r['instId']), reads['B'].get(r['instId'])
        results.append(dict(bot=r['bot'], instId=r['instId'], closed_at=r['closed_at'],
                            new=r['filled_at'] >= NEW_FROM_MS, status=res['status'],
                            bracket_complete=res['bracket_complete'], hit_count=res['hit_count'],
                            usable_from=res['usable_from'],
                            fetch_a=a and a['fetch_id'], sha_a=a and a['sha256'],
                            fetch_b=b and b['fetch_id'], sha_b=b and b['sha256']))

    def counts(sub):
        c = {}
        for x in sub:
            c[x['status']] = c.get(x['status'], 0) + 1
        return dict(n=len(sub), counts=c,
                    stable_zero=c.get('FUNDING_COMPLETE_ZERO', 0),
                    hit_unknown=sum(1 for x in sub if x['hit_count'] and x['status'].startswith('UNKNOWN')))
    sep = {i: dict(local_ms=reads['B'][i]['retrieved_at_ms'] - reads['A'][i]['retrieved_at_ms'],
                   server_ms=(reads['B'][i]['server_date_ms'] or 0) - (reads['A'][i]['server_date_ms'] or 0),
                   same_hash=reads['B'][i]['sha256'] == reads['A'][i]['sha256'])
           for i in insts if i in reads['A'] and i in reads['B']}
    summary = dict(rules=gate.RULES_VERSION, cohort=str(cohort_csv), n_inst=len(insts),
                   all=counts(results), new_since_20261227T2005Z=counts([x for x in results if x['new']]),
                   source_errors=errs, separation=sep, mark_qty_available=False,
                   note='data-only metadata; no prices/P&L/reserve; UNKNOWN != zero funding')
    (out / 'results.json').write_text(json.dumps(results, indent=1))
    (out / 'summary.json').write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    return summary


if __name__ == '__main__':
    run(sys.argv[1], sys.argv[2])
