"""Stop/archive owner decision: fail closed, keep exits, preserve read-only ledgers."""
import asyncio
import copy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import unittest
import elite_paper as elite
import news_paper as news
from test_elite_paper import PaperTest, snapshot
from test_news_paper import NOW, KEY_NEWS, CONFIG, signal


def _elite_retired_blocks_valid_entry_and_preserves_exit(family):
    now=PaperTest.now
    with patch.object(elite,'signal',return_value=(10.,False,86400000)):
        initial,_=elite.advance(elite.initial(),family,snapshot(now),now)
        t=now+14400000
        active,events=elite.advance(initial,family,snapshot(t),t)
        assert events[0]['kind']=='OPEN'
        retired,events=elite.advance(initial,family,snapshot(t),t,entries_enabled=False)
        assert retired['position'] is None and not events and retired['cash']==10000
        d=snapshot(t+20000); d['price']=active['position']['stop']
        closed,events=elite.advance(active,family,d,t+20000,entries_enabled=False)
        assert closed['position'] is None and closed['trades']==1
        assert [x['kind'] for x in events]==['CLOSE']


def test_elite_v18_archive():
    _elite_retired_blocks_valid_entry_and_preserves_exit('V18')


def test_elite_v56_archive():
    _elite_retired_blocks_valid_entry_and_preserves_exit('V56')


def test_news_retired_blocks_valid_entry_and_preserves_exit():
    q=dict(price=1.4,time=NOW)
    initial=news.initial()
    active=news.advance(initial,q,signal(),KEY_NEWS,NOW,CONFIG)
    assert active['position']
    retired=news.advance(initial,q,signal(),KEY_NEWS,NOW,CONFIG,entries_enabled=False)
    assert retired['position'] is None and retired['balance']==10000 and retired['count']==0
    q=dict(price=active['position']['take_profit']*1.001,time=NOW+1000)
    closed=news.advance(active,q,None,dict(KEY_NEWS,status='stale'),NOW+1000,CONFIG,entries_enabled=False)
    assert closed['position'] is None and closed['count']==1


def test_elite_readonly_missing_never_flat():
    c=MagicMock()
    c.__enter__.return_value=c
    c.execute.return_value.fetchone.side_effect=[(elite.initial(),),(elite.initial(),)]
    with patch.object(elite,'connect',return_value=c):
        accounts=elite.read_archived_accounts('unused')
        assert elite.archive_flat(accounts)
        assert all(x.args[0].startswith('SELECT ') for x in c.execute.call_args_list)
    assert not elite.archive_flat({})
    assert not elite.archive_flat({'V18':{'position':None},'V56':{}})
    assert not elite.archive_flat({'V18':{'position':None},'V56':{'position':{}}})
    c.execute.return_value.fetchone.side_effect=[None]
    with patch.object(elite,'connect',return_value=c),unittest.TestCase().assertRaises(ValueError):
        elite.read_archived_accounts('unused')


def test_news_readonly_missing_rejected():
    c=MagicMock()
    c.__enter__.return_value=c
    state=news.initial()
    c.execute.return_value.fetchone.return_value=(state,)
    with patch.object(news,'connect',return_value=c):
        assert news.read_archived_state('unused')==state
        assert c.execute.call_args.args[0].startswith('SELECT ')
        c.execute.return_value.fetchone.return_value=None
        with unittest.TestCase().assertRaises(ValueError):
            news.read_archived_state('unused')


def test_elite_flat_worker_skips_market_and_writes():
    accounts={family:elite.initial() for family in elite.FAMILIES}
    before=copy.deepcopy(elite.runtime)
    async def run():
        with patch.object(elite.httpx,'AsyncClient'), patch.object(elite,'read_archived_accounts',return_value=accounts), \
             patch.object(elite,'capture',new_callable=AsyncMock) as capture, \
             patch.object(elite,'commit_tick') as tick, patch.object(elite,'init_db') as init, \
             patch.object(elite.asyncio,'sleep',side_effect=asyncio.CancelledError):
            with unittest.TestCase().assertRaises(asyncio.CancelledError):
                await elite.worker(SimpleNamespace(DATABASE_URL='unused',BINANCE_API='unused'))
            capture.assert_not_called(); tick.assert_not_called(); init.assert_not_called()
            assert elite.runtime['status']=='archived'
            assert elite.archive_flat(elite.runtime['accounts'])
    try: asyncio.run(run())
    finally: elite.runtime.clear();elite.runtime.update(before)


def test_news_flat_worker_skips_market_and_writes():
    before=copy.deepcopy(news.runtime)
    state=news.initial()
    base=SimpleNamespace(FEE_RATE=.001,SLIPPAGE_RATE=.0004,MIN_STOP_RATE=.004,MAX_STOP_RATE=.012,
                         SETUP_PARAMS={'BREAKOUT':{'atr_mult':1.05}},DATABASE_URL='unused',
                         get_live_price=AsyncMock())
    async def run():
        with patch.object(news,'read_archived_state',return_value=state), \
             patch.object(news,'tick') as tick, patch.object(news,'init_db') as init, \
             patch.object(news.asyncio,'sleep',side_effect=asyncio.CancelledError):
            with unittest.TestCase().assertRaises(asyncio.CancelledError):
                await news.worker(base)
            base.get_live_price.assert_not_called();tick.assert_not_called();init.assert_not_called()
            assert news.runtime['state']==state
            assert news.runtime['last_verified_at']>0
    try: asyncio.run(run())
    finally: news.runtime.clear();news.runtime.update(before)


def test_dashboard_hides_only_fresh_explicit_flat_archive():
    for module in (__import__('elite_paper_dashboard'),__import__('news_dashboard')):
        assert 'd.archived===true && d.entries_enabled===false && d.flat_confirmed===true && d.healthy===true' in module.SCRIPT
    assert elite.ARCHIVED is True and news.ARCHIVED is True
