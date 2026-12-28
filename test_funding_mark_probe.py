"""Offline tests for research/funding_prospective_gate/mark_probe.py (PAPER, data-only)."""
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'research' / 'funding_prospective_gate'))
import mark_probe as mp  # noqa: E402

FT = 1_800_000_000_000 - (1_800_000_000_000 % 3_600_000)


class Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _run_dir(tmp, iid, fts):
    d = tmp / 'run'
    d.mkdir()
    raw = json.dumps(dict(code='0', data=[dict(instId=iid, fundingTime=str(t), realizedRate='0.0001')
                                          for t in fts])).encode()
    (d / f'B-{iid}-x.raw').write_bytes(raw)
    (d / f'B-{iid}-x.meta.json').write_text('{}')
    return d


def _cohort(tmp, filled, closed):
    p = tmp / 'c.csv'
    p.write_text(f'bot,symbol,side,filled_at_ms,closed_at_ms\nv4,ICPUSDT,-1,{filled},{closed}\n')
    return p


def _opener(candles, missing=()):
    def op(req, timeout=30):
        u = req.full_url
        if 'instruments' in u:
            return Resp(json.dumps(dict(code='0', data=[dict(ctVal='1', ctMult='1', ctValCcy='ICP',
                                                             ctType='linear', state='live')])).encode())
        return Resp(json.dumps(dict(code='0', data=candles)).encode())
    return op


def _bars(confirm='1', skip=()):
    return [[str(t), '1', '1', '1', '1', confirm] for t in range(FT - mp.WIN_MS, FT + mp.WIN_MS, 60_000)
            if t not in skip]


def test_hit_in_padding_detected_and_complete(tmp_path):
    run = _run_dir(tmp_path, 'ICP-USDT-SWAP', [FT, FT - 8 * 3_600_000])
    coh = _cohort(tmp_path, FT + 60_000, FT + 600_000)   # hit 1 min before fill -> padding only
    s, res = mp.probe(coh, run, tmp_path / 'out', opener=_opener(_bars()))
    assert s['hits'] == 1 and s['complete'] == 1 and s['inside_exact_fill_close'] == 0
    assert res[0]['present'] == res[0]['expected'] == 20 and res[0]['missing'] == []
    assert s['instruments']['ICP-USDT-SWAP']['ctVal'] == '1'
    assert 'reserve' not in json.dumps(res) and 'pnl' not in json.dumps(res).lower()


def test_missing_and_unconfirmed_bars_fail_closed(tmp_path):
    run = _run_dir(tmp_path, 'ICP-USDT-SWAP', [FT])
    coh = _cohort(tmp_path, FT - 60_000, FT + 60_000)
    s, res = mp.probe(coh, run, tmp_path / 'o1', opener=_opener(_bars(skip={FT})))
    assert res[0]['status'] == 'MARK_WINDOW_INCOMPLETE' and res[0]['missing'] == [FT]
    s, res = mp.probe(coh, run, tmp_path / 'o2', opener=_opener(_bars(confirm='0')))
    assert res[0]['status'] == 'MARK_WINDOW_INCOMPLETE' and res[0]['confirmed'] == 0


def test_no_hit_outside_margin(tmp_path):
    run = _run_dir(tmp_path, 'ICP-USDT-SWAP', [FT])
    coh = _cohort(tmp_path, FT + 6 * 60_000, FT + 20 * 60_000)
    s, res = mp.probe(coh, run, tmp_path / 'o', opener=_opener(_bars()))
    assert s['hits'] == 0 and res == []


def test_network_error_is_incomplete(tmp_path):
    run = _run_dir(tmp_path, 'ICP-USDT-SWAP', [FT])
    coh = _cohort(tmp_path, FT - 60_000, FT + 60_000)

    def bad(req, timeout=30):
        raise OSError('down')
    s, res = mp.probe(coh, run, tmp_path / 'o', opener=bad)
    assert res[0]['status'] == 'MARK_WINDOW_INCOMPLETE' and res[0]['error'].startswith('OSError')
