import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / 'research' / 'funding_settlement_audit'))
import audit  # noqa: E402

H = 3_600_000
M = audit.ASSESSMENT_MARGIN_MS


def test_inst_id():
    assert audit.inst_id('PEPEUSDT') == 'PEPE-USDT-SWAP'
    with pytest.raises(ValueError):
        audit.inst_id('USDT')


def test_classify_inside_edges_and_coverage():
    h = [dict(fundingTime=t) for t in (0, 8 * H, 16 * H)]
    assert audit.classify(h, 8 * H, 8 * H + 1)[0] == 'SETTLEMENT_IN_WINDOW'   # lo edge inclusive
    assert audit.classify(h, 7 * H, 8 * H)[0] == 'SETTLEMENT_IN_WINDOW'       # hi edge inclusive
    assert audit.classify(h, H, 2 * H)[0] == 'COVERED_NO_SETTLEMENT'
    assert audit.classify(h, 17 * H, 18 * H)[0] == 'NOT_COVERED'              # nothing after -> not zero
    assert audit.classify(h, -2 * H, -H)[0] == 'NOT_COVERED'
    assert audit.classify([], 1, 2)[0] == 'NOT_COVERED'


def test_parse_page_errors():
    with pytest.raises(ValueError):
        audit.parse_page({'code': '50011', 'data': []})
    assert audit.parse_page({'code': '0', 'data': [{'instId': 'X-USDT-SWAP', 'fundingTime': '5'}]})[0]['fundingTime'] == 5


class _Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _opener(pages):
    calls = []
    def op(req, timeout=30):
        calls.append(req.full_url)
        return _Resp(json.dumps(pages[len(calls) - 1]).encode())
    op.calls = calls
    return op


def _rows(iid, ts):
    return {'code': '0', 'data': [{'instId': iid, 'fundingTime': str(t), 'realizedRate': '0.0001'} for t in ts]}


def test_run_end_to_end(tmp_path):
    csvp = tmp_path / 'i.csv'
    base = 100 * H
    csvp.write_text('bot,symbol,side,filled_at_ms,closed_at_ms\n'
                    f'v3,AAAUSDT,-1,{base + H},{base + H + 15 * 60_000}\n'          # no settlement
                    f'v4,AAAUSDT,1,{base + 8 * H - 2 * 60_000},{base + 8 * H + 60_000}\n'  # crosses
                    f'v4,AAAUSDT,1,{base + 30 * H},{base + 30 * H + 60_000}\n')     # after newest
    pages = [_rows('AAA-USDT-SWAP', [base + 16 * H, base + 8 * H, base]), _rows('AAA-USDT-SWAP', [base - 8 * H]), _rows('AAA-USDT-SWAP', [])]
    op = _opener(pages)
    s = audit.run(csvp, tmp_path / 'out', opener=op)
    assert s['counts'] == {'COVERED_NO_SETTLEMENT': 1, 'SETTLEMENT_IN_WINDOW': 1, 'NOT_COVERED': 1}
    assert 'after=' in op.calls[1]
    assert (tmp_path / 'out' / 'raw' / 'AAA-USDT-SWAP_p0.meta').exists()


def test_run_source_error_is_not_zero(tmp_path):
    csvp = tmp_path / 'i.csv'
    csvp.write_text('bot,symbol,side,filled_at_ms,closed_at_ms\nv3,BBBUSDT,-1,1000000,2000000\n')
    s = audit.run(csvp, tmp_path / 'out', opener=_opener([{'code': '51001', 'msg': 'x'}]))
    assert s['counts'] == {'SOURCE_ERROR': 1} and 'BBB-USDT-SWAP' in s['source_errors']


def test_duplicate_identity_fails_closed(tmp_path):
    with pytest.raises(ValueError):
        audit.fetch_inst('A-USDT-SWAP', 10**15, tmp_path,
                         _opener([_rows('A-USDT-SWAP', [5, 5]), _rows('A-USDT-SWAP', [])]))


def test_frozen_csv_shape():
    rows = audit.load_intervals(Path(__file__).parent / 'research' / 'funding_settlement_audit' / 'intervals.csv')
    assert len(rows) == 47 and max(r['closed_at'] for r in rows) <= 1798414831000
