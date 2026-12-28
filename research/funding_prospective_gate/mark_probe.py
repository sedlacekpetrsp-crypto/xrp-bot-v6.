"""FPG mark-data availability probe (PAPER, data-only; Dot DOT-20261228-1200-FPG-SNAPSHOT, #188 8148079134).

For every cohort CLOSE with a funding hit (fundingTime inside [filled-5m, closed+5m], taken from the stored
B read of a finished collector run), read the public OKX history-mark-price-candles (1m) around the hit and the
public instrument metadata (ctVal/ctMult/ctValCcy). Records ONLY availability / completeness / missing minutes
and raw hashes. No P/L, no reserve value, no private API, no DB, not imported by any bot.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collector  # noqa: E402
import gate  # noqa: E402

MARK_URL = 'https://www.okx.com/api/v5/market/history-mark-price-candles'
INST_URL = 'https://www.okx.com/api/v5/public/instruments'
WIN_MS = 10 * 60_000          # +-10 min around fundingTime (covers possible assessment delay)
BAR_MS = 60_000


def _get(url, opener):
    req = urllib.request.Request(url, headers={'User-Agent': 'xrp-bot-paper-fpg-mark/1'})
    try:
        with opener(req, timeout=30) as r:
            return r.read(), r.status, None
    except (urllib.error.URLError, OSError) as e:
        return None, None, f'{type(e).__name__}: {str(e)[:200]}'


def hits_from_run(cohort, run_dir):
    """-> list of (row, fundingTime) using the stored B raw read per instId."""
    b = {}
    for m in sorted(Path(run_dir).glob('B-*.meta.json')):
        raw = Path(str(m).replace('.meta.json', '.raw')).read_bytes()
        data = json.loads(raw).get('data') or []
        iid = data[0]['instId'] if data else None
        if iid:
            b[iid] = sorted(int(d['fundingTime']) for d in data)
    out = []
    for r in cohort:
        lo, hi = r['filled_at'] - gate.MARGIN_MS, r['closed_at'] + gate.MARGIN_MS
        for ft in b.get(r['instId'], []):
            if lo <= ft <= hi:
                out.append((r, ft))
    return out


def completeness(candles, lo, hi):
    """candles: OKX rows [ts,o,h,l,c,confirm]. Expected 1m bars with ts in [lo, hi)."""
    exp = set(range(lo, hi, BAR_MS))
    got = {}
    for c in candles:
        try:
            got[int(c[0])] = str(c[5]) if len(c) > 5 else None
        except (ValueError, TypeError, IndexError):
            continue
    present = exp & set(got)
    return dict(expected=len(exp), present=len(present), missing=sorted(exp - present),
                confirmed=sum(1 for t in present if got[t] == '1'),
                unconfirmed=sorted(t for t in present if got[t] != '1'), complete=present == exp and
                all(got[t] == '1' for t in present))


def probe(cohort_csv, run_dir, outdir, opener=urllib.request.urlopen):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    rows = collector.load(cohort_csv)
    hits = hits_from_run(rows, run_dir)
    insts, res = {}, []
    for r, ft in hits:
        iid = r['instId']
        if iid not in insts:
            body, st, err = _get(f'{INST_URL}?instType=SWAP&instId={iid}', opener)
            meta = dict(http_status=st, error=err)
            if body is not None:
                meta['sha256'] = hashlib.sha256(body).hexdigest()
                (outdir / f'inst-{iid}.raw').write_bytes(body)
                try:
                    d = (json.loads(body).get('data') or [{}])[0]
                    meta.update({k: d.get(k) for k in ('ctVal', 'ctMult', 'ctValCcy', 'ctType', 'state')})
                except (ValueError, AttributeError, IndexError):
                    meta['error'] = 'BAD_JSON'
            insts[iid] = meta
        lo, hi = ft - WIN_MS, ft + WIN_MS
        # OKX: after = return records older than ts, before = newer than ts
        url = f'{MARK_URL}?instId={iid}&bar=1m&after={hi}&before={lo - 1}&limit=100'
        body, st, err = _get(url, opener)
        item = dict(bot=r['bot'], instId=iid, side=r['side'], filled_at=r['filled_at'], closed_at=r['closed_at'],
                    fundingTime=ft, inside_exact_fill_close=r['filled_at'] <= ft <= r['closed_at'],
                    window=[lo, hi], http_status=st, error=err, retrieved_at_ms=int(time.time() * 1000))
        if body is not None:
            item['sha256'] = hashlib.sha256(body).hexdigest()
            (outdir / f'mark-{iid}-{ft}.raw').write_bytes(body)
            try:
                j = json.loads(body)
                item['okx_code'] = j.get('code')
                item.update(completeness(j.get('data') or [], lo, hi))
            except (ValueError, AttributeError):
                item['error'] = 'BAD_JSON'
        item['status'] = 'MARK_WINDOW_COMPLETE' if item.get('complete') else 'MARK_WINDOW_INCOMPLETE'
        res.append(item)
    summary = dict(source_run=str(run_dir), hits=len(res),
                   complete=sum(1 for x in res if x['status'] == 'MARK_WINDOW_COMPLETE'),
                   inside_exact_fill_close=sum(1 for x in res if x['inside_exact_fill_close']),
                   instruments=insts,
                   note='availability only; OHLC is not proof of the single assessment tick; no P/L, no reserve')
    (outdir / 'mark_results.json').write_text(json.dumps(res, indent=1))
    (outdir / 'mark_summary.json').write_text(json.dumps(summary, indent=1))
    return summary, res


if __name__ == '__main__':
    s, _ = probe(sys.argv[1], sys.argv[2], sys.argv[3])
    print(json.dumps(s, indent=1))
