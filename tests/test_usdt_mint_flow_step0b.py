"""Offline testy USDT_MINT_FLOW krok 0b (PROTOCOL_STEP0B.md). Bez sítě, bez výnosů."""
import gzip
import hashlib
import importlib.util
import json
import os
import random
from datetime import date, datetime, timedelta, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'research', 'usdt_mint_flow_step0b')


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(D, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


A = _load('usdt0b_audit', 'audit.py')
R = _load('usdt0b_recount', 'recount.py')
T = {'TREAS', 'OWNER'}
Z = 'ZERO'


def tr(f, t, a, ts=1_600_000_000):
    return {'kind': 'transfer', 'from': f, 'to': t, 'amount': str(a), 'ts': ts}


# --- 5 syntetických případů ChatGPT (GPT-USDT-PIT-20261222-01) ---
@pytest.mark.parametrize('mint,burn,dtr,exp', [(100, 0, 100, 0), (0, 0, -100, 100), (0, 0, 100, -100), (0, 100, -100, 0)])
def test_chatgpt_cases_formula(mint, burn, dtr, exp):
    assert A.delta_circulation(mint, burn, dtr) == exp


def test_chatgpt_cases_events_equivalent():
    # (100,0,100): mint do treasury
    assert A.event_delta(tr(Z, 'OWNER', 100), T, Z) == 0
    # (0,0,-100): treasury → klient
    assert A.event_delta(tr('TREAS', 'cli', 100), T, Z) == 100
    # (0,0,+100): klient → treasury
    assert A.event_delta(tr('cli', 'TREAS', 100), T, Z) == -100
    # (0,100,-100): burn z treasury
    assert A.event_delta(tr('OWNER', Z, 100), T, Z) == 0


def test_chatgpt_chain_swap_neutral():
    # chain swap: na Tronu mint 100 do T a T → klient; na ETH klient → T (čisté treasury +100) ⇒ součet 0
    ts = int(datetime(2021, 5, 5, 12, tzinfo=timezone.utc).timestamp())
    tron = A.daily([tr(Z, 'OWNER', 100_000_000, ts), tr('OWNER', 'TREAS', 100_000_000, ts), tr('TREAS', 'cli', 100_000_000, ts)], T, Z)
    eth = A.daily([tr('cli', 'TREAS', 100_000_000, ts)], T, Z)
    tot = A.combine([tron, eth])
    assert tot[date(2021, 5, 5)] == 0
    assert tron[date(2021, 5, 5)] == 100 and eth[date(2021, 5, 5)] == -100


def test_internal_and_dbf_and_mint_to_client():
    assert A.event_delta(tr('TREAS', 'OWNER', 5), T, Z) == 0
    assert A.event_delta(tr('a', 'b', 5), T, Z) == 0
    assert A.event_delta({'kind': 'dbf', 'user': 'bad', 'amount': '7', 'ts': 0}, T, Z) == -7
    assert A.event_delta(tr(Z, 'cli', 9), T, Z) == 9
    assert A.event_delta(tr('cli', Z, 9), T, Z) == -9


def test_topics_and_base58():
    assert A.TOPIC_TRANSFER == '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
    assert A.keccak256(b'').hex() == 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470'
    for s in (A.TRON_USDT, A.TRON_TREASURY, A.TRON_ZERO):
        assert A.b58check_encode(A.b58check_decode(s)) == s
    assert A.tron_hex_to_b58('0x' + A.b58check_decode(A.TRON_USDT).hex()[2:]) == A.TRON_USDT


def test_finality_window():
    t = lambda *a: int(datetime(*a, tzinfo=timezone.utc).timestamp())  # noqa: E731
    assert A.day_of(t(2021, 3, 1, 23, 29, 59)) == date(2021, 3, 1)
    assert A.day_of(t(2021, 3, 1, 23, 30, 0)) == date(2021, 3, 2)
    assert A.day_of(t(2021, 3, 1, 0, 0, 0)) == date(2021, 3, 1)
    assert A.day_of(t(2021, 2, 28, 23, 30, 0)) == date(2021, 3, 1)


def test_missing_chain_is_not_zero():
    a = {date(2021, 1, 1): 5.0, date(2021, 1, 2): 1.0}
    b = {date(2021, 1, 1): 2.0}
    assert A.combine([a, b]) == {date(2021, 1, 1): 7.0}


def test_state_excludes_signal_day_from_history():
    x = {date(2020, 1, 1) - timedelta(days=k): float(k % 7) for k in range(1, 400)}
    d = date(2020, 1, 1)
    hist = [x[d - timedelta(days=k)] for k in range(2, 367)]
    x[d - timedelta(days=1)] = A.pct_linear(hist, 80.0)
    assert A.state(x, d) is True
    x[d - timedelta(days=1)] = A.pct_linear(hist, 80.0) - 1e-9
    assert A.state(x, d) is False
    x[d - timedelta(days=1)] = 0.0
    assert A.state(x, d) is False  # x musí být > 0


def test_episodes_unknown_does_not_reset():
    st = {date(2020, 1, 1): False, date(2020, 1, 2): True, date(2020, 1, 3): None, date(2020, 1, 4): True,
          date(2020, 1, 5): False, date(2025, 2, 1): True}
    assert A.episodes(st) == (2, 1)
    assert A.run_lengths(st) == [2, 1]


def test_gate_order():
    base = {'coverage': 1.0, 'valid': 100, 'n_rho': 100, 'episodes': 400, 'episodes_hold': 90,
            'rho_r1': 0.1, 'rho_r7': 0.1, 'mapping': {'total': {'corr': 0.9}}}
    assert A.gate(base) == 'GO_PERF_PROTOCOL'
    assert A.gate({**base, 'n_rho': 89}) == 'DATA_BLOCKED'
    assert A.gate({**base, 'coverage': 0.89}) == 'DATA_BLOCKED'
    assert A.gate({**base, 'mapping': {'total': {'corr': 0.79}}}) == 'MAPPING_SUSPECT'
    assert A.gate({**base, 'mapping': None}) == 'MAPPING_SUSPECT'
    assert A.gate({**base, 'episodes': 299}) == 'POWER_NO-GO'
    assert A.gate({**base, 'episodes_hold': 74}) == 'POWER_NO-GO'
    assert A.gate({**base, 'rho_r7': -0.5}) == 'NO-GO_OVERLAP'


def _synthetic_outdir(tmp_path):
    rnd = random.Random(7)
    ev = {'ETH': [], 'TRON': []}
    d = date(2019, 1, 1)
    llama = {'ETH': [], 'TRON': []}
    level = {'ETH': 1e9, 'TRON': 1e9}
    while d <= date(2026, 12, 1):
        for ch in ('ETH', 'TRON'):
            ts = int(datetime(d.year, d.month, d.day, 12, tzinfo=timezone.utc).timestamp())
            llama[ch].append({'date': int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()),
                              'totalCirculating': {'peggedUSD': level[ch]}})
            if rnd.random() < 0.8:
                amt = rnd.randint(1, 50) * 10 ** 12
                out = rnd.random() < 0.6
                ev[ch].append(tr('TREAS' if out else 'cli', 'cli' if out else 'TREAS', amt, ts))
                level[ch] += (amt if out else -amt) / 1e6
        d += timedelta(days=1)
    src = {'btc': {'file': os.path.relpath(os.path.join(ROOT, A.BTC_FILE)), 'sha256': A.BTC_SHA}}
    for ch in ('ETH', 'TRON'):
        raw = gzip.compress(json.dumps(ev[ch]).encode(), mtime=0)
        (tmp_path / f'events_{ch.lower()}.json.gz').write_bytes(raw)
        src[ch] = {'treasury': ['TREAS'], 'sha256': hashlib.sha256(raw).hexdigest()}
        (tmp_path / f'llama_{ch.lower()}.json.gz').write_bytes(gzip.compress(json.dumps(llama[ch]).encode()))
    (tmp_path / 'sources.json').write_text(json.dumps(src))
    return tmp_path


@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, 'research/usdt_mint_flow_step0/run/btc_1d.csv.gz')),
                    reason='BTC soubor kroku 0 chybí')
def test_end_to_end_synthetic_recount_match(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    out = _synthetic_outdir(tmp_path)
    res = A.do_analyze(str(out))
    assert res['coverage'] == 1.0 and res['n_rho'] == res['valid']
    assert res['mapping']['total']['corr'] > 0.99  # syntetická llama = přesný kumulativní oběh
    assert R.main(['--outdir', str(out)]) == 0
    assert json.load(open(out / 'recount.json'))['match'] == 'MATCH'


# --- DODATEK 1 (jen získání dat ETH) ---
def test_blockscout_parse_and_hex():
    assert A.parse_blockscout({'status': '0', 'message': 'No logs found', 'result': []}) == []
    assert A.parse_blockscout({'status': '1', 'message': 'OK', 'result': [{'a': 1}]}) == [{'a': 1}]
    with pytest.raises(RuntimeError):
        A.parse_blockscout({'status': '0', 'message': 'Max rate limit reached', 'result': None})
    assert A._hex('0x') == 0 and A._hex('0x1a') == 26 and A._hex('15') == 15 and A._hex(None) == 0


def test_blockscout_range_splitting(monkeypatch):
    calls = []

    def fake(params, log):
        calls.append((params['fromBlock'], params['toBlock']))
        n = params['toBlock'] - params['fromBlock'] + 1
        return [{'x': i} for i in range(min(n // 100, A.BS_CAP))]
    monkeypatch.setattr(A, '_bs_get', fake)
    out = A.blockscout_logs(0, 999_999, {0: A.TOPIC_TRANSFER}, print)
    assert len(out) == sum((b - a + 1) // 100 for a, b in calls if (b - a + 1) // 100 < A.BS_CAP)
    covered = sorted((a, b) for a, b in calls if (b - a + 1) // 100 < A.BS_CAP)
    assert covered[0][0] == 0 and covered[-1][1] == 999_999
    assert all(covered[i][1] + 1 == covered[i + 1][0] for i in range(len(covered) - 1))
