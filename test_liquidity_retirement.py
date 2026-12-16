"""Owner retirement of Liquidity Hunter V2 (2026-12-14, PAPER only): no new entries, exits kept, history kept."""
import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import liquidity_local as local

POS = dict(id='liquidity-v2:1', symbol='XRPUSDT', side='LONG', direction=1, entry_price=100., entry_market=100.,
           qty=1., stop_loss=98., take_profit=104., risk_usdt=2., opened_at='x', signal_candle=1)
SIG = dict(candle=300000, signal='LONG', stop=98)


class FakeDB:
    def __init__(self, state):
        self.state, self.sql = copy.deepcopy(state), []
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def execute(self, sql, args=None):
        self.sql.append(sql)
        if sql.startswith('UPDATE liquidity_v2_state'):
            self.state = json.loads(args[0])
        return self
    def fetchone(self): return [copy.deepcopy(self.state)]


def old(position=None):
    s = local.initial()
    s.update(balance=9522.6, count=50, wins=11, activated_at=1, trades=[{'id': 'h', 'pnl': -1}],
             last_cycle_at=local.iso(1000), position=copy.deepcopy(position))
    return s


def test_retired_flag_on():
    assert local.RETIRED is True


def test_flat_signal_opens_no_entry():
    s = local.advance(old(), dict(price=100, time=300010), SIG, 300010)
    assert s['position'] is None and s['count'] == 50 and s['balance'] == 9522.6


def test_existing_position_still_exits_and_history_kept():
    s = local.advance(old(POS), dict(price=97, time=300010), None, 300010)
    assert s['position'] is None and s['count'] == 51 and s['trades'][0]['reason'] == 'STOP LOSS'
    assert s['trades'][1]['id'] == 'h'
    s2 = local.advance(s, dict(price=100, time=300020), SIG, 300020)   # no re-entry after drain
    assert s2['position'] is None and s2['count'] == 51


def test_tick_flat_no_write_no_epoch_reset():
    db = FakeDB(old())
    with patch.object(local, 'connect', return_value=db), \
         patch.object(local.paper_epoch, 'maybe_reset', side_effect=AssertionError('reset')):
        out = local.tick('t', dict(price=100, time=300010), SIG, 300010)
    assert out['balance'] == 9522.6 and out['count'] == 50 and out['position'] is None
    assert not any(x.startswith('UPDATE') or x.startswith('INSERT') for x in db.sql)


def test_tick_draining_position_closes_and_persists():
    db = FakeDB(old(POS))
    with patch.object(local, 'connect', return_value=db), \
         patch.object(local.paper_epoch, 'maybe_reset', side_effect=AssertionError('reset')):
        local.tick('t', dict(price=105, time=300010), None, 300010)
    assert db.state['position'] is None and db.state['count'] == 51
    assert db.state['trades'][0]['reason'] == 'TAKE PROFIT' and db.state['trades'][1]['id'] == 'h'
    assert any('INSERT INTO liquidity_v2_trades' in x for x in db.sql)


def test_snapshot_retired_vs_draining_vs_unknown():
    with patch.object(local, 'runtime', dict(state=old(), persistence='postgres')):
        d = local.snapshot()
        assert d['retirement_status'] == 'RETIRED' and d['healthy'] and not d['entries_enabled']
        assert d['trades_count'] == 50 and d['balance'] == 9522.6
    with patch.object(local, 'runtime', dict(state=old(POS), persistence='postgres')):
        d = local.snapshot()
        assert d['retirement_status'] == 'DRAINING' and not d['healthy'] and not d['entries_enabled']
    with patch.object(local, 'runtime', {}):
        d = local.snapshot()
        assert d['retirement_status'] == 'UNKNOWN' and not d['healthy']
    with patch.object(local, 'runtime', dict(state=old(), last_error='db down')):
        assert not local.snapshot()['healthy']


def test_worker_restart_flat_exits_without_tick_or_scan():
    calls = []
    core = SimpleNamespace(DATABASE_URL='t')
    async def no_price(*a, **k): raise AssertionError('price fetched')
    core.get_live_price = no_price
    with patch.object(local, 'runtime', {}), \
         patch.object(local, 'init_db', lambda u: calls.append('init')), \
         patch.object(local, 'load_state', lambda u: old()), \
         patch.object(local, 'tick', side_effect=AssertionError('tick')):
        asyncio.run(asyncio.wait_for(local.worker(core), 5))
        assert calls == ['init'] and local.runtime['state']['count'] == 50


def test_worker_retries_archive_load_before_ready():
    n = {'load': 0}
    def load(u):
        n['load'] += 1
        if n['load'] == 1: raise RuntimeError('db not ready')
        return old()
    async def fast_sleep(*a, **k): return None
    core = SimpleNamespace(DATABASE_URL='t')
    with patch.object(local, 'runtime', {}), patch.object(local, 'init_db', lambda u: None), \
         patch.object(local, 'load_state', load), patch.object(local.asyncio, 'sleep', fast_sleep):
        asyncio.run(asyncio.wait_for(local.worker(core), 5))
    assert n['load'] == 2


def test_dashboard_source_drops_v2_card_keeps_lh_whale():
    src = Path(__file__).with_name('app_v8_fly.py').read_text()
    for gone in ('lhv2', 'refreshLiquidityHunterV2', '🎯 LIQUIDITY HUNTER V2'):
        assert gone not in src
    assert 'lh_whale_dashboard.CARD' in src and "'/whale/status'" in src
    assert '@app.get("/liquidity-v2/status")' in src   # status/history API preserved
