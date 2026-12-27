import unittest
from research import spot_led_forward as v2
from research import spot_led_forward_v3 as b

T = 1_800_000_000_000
assert T % v2.STEP == 0
DAY = 86400_000


def inst(base, listed=T-30*DAY, **kw):
    r = dict(instId=f'{base}-USDT-SWAP', state='live', instType='SWAP', ctType='linear', settleCcy='USDT',
             ctValCcy=base, ctVal='1', lotSz='1', minSz='1', listTime=str(listed))
    r.update(kw); return r


def spot(sym, qv, close=T): return dict(symbol=sym, quoteVolume=str(qv), closeTime=close)


def bar(t, c, vol=100, buy=70): return [t, c, c, c, c, vol, t+v2.STEP-1, 0, 0, buy, 0, 0]


def quote(t, bid=100, ask=100.01, depth=100): return dict(time=t, bidPrice=bid, askPrice=ask, bidQty=depth, askQty=depth)


class UniverseTests(unittest.TestCase):
    def test_rule_ranking_and_filters(self):
        insts = [inst('BTC'), inst('ETH'), inst('USDC'), inst('NEW', listed=T-3*DAY), inst('INV', ctType='inverse'),
                 inst('OLD'), inst('MISM', ctValCcy='USDT'), inst('XRP')]
        sp = [spot('BTCUSDT', 9e9), spot('ETHUSDT', 5e9), spot('USDCUSDT', 8e9), spot('NEWUSDT', 7e9), spot('INVUSDT', 6e9),
              spot('OLDUSDT', 4e9, close=T-3*DAY), spot('MISMUSDT', 3e9), spot('XRPUSDT', 1e9), spot('XRPBTC', 9e12),
              spot('NOOKXUSDT', 9e10)]
        syms, meta = b.select_universe(sp, insts, T)
        self.assertEqual(syms, ['BTCUSDT', 'ETHUSDT', 'XRPUSDT'])
        self.assertEqual(meta['XRPUSDT']['inst'], 'XRP-USDT-SWAP')
        syms, _ = b.select_universe(sp, insts, T, size=2)
        self.assertEqual(syms, ['BTCUSDT', 'ETHUSDT'])

    def test_deterministic_and_capped_at_60(self):
        bases = [f'C{i:03d}' for i in range(80)]
        insts = [inst(x) for x in bases]
        sp = [spot(x+'USDT', 1000+i) for i, x in enumerate(bases)]
        a, _ = b.select_universe(sp, insts, T); c, _ = b.select_universe(list(reversed(sp)), list(reversed(insts)), T)
        self.assertEqual(a, c); self.assertEqual(len(a), 60); self.assertEqual(a[0], 'C079USDT')


class FunnelAndAdvanceTests(unittest.TestCase):
    def state(self, universe=('AAAUSDT', 'BBBUSDT')):
        s = b.initial(); s['universe'] = list(universe); return s

    def test_funnel_counts_conditions(self):
        now = T+5000
        sig = {'AAAUSDT': dict(close=T, side=1, spot_return=.003, perp_return=.0005, taker_buy_share=.7, received_at=T+2000),
               'BBBUSDT': dict(close=T, side=0, spot_return=.003, perp_return=.0005, taker_buy_share=.5)}
        s, _ = b.advance(self.state(), {}, sig, {}, now)
        f = s['funnel']
        self.assertEqual((f['observed'], f['move'], f['flow'], f['lag'], f['move_flow'], f['all']), (2, 2, 1, 2, 1, 1))
        s2, _ = b.advance(s, {}, sig, {}, now+20000)  # same bar again is not recounted
        self.assertEqual(s2['funnel']['observed'], 2)

    def test_trades_only_universe_and_build_preserved(self):
        now = T+5000
        sig = {'AAAUSDT': dict(close=T, side=1, spot_return=.003, perp_return=.0005, taker_buy_share=.7, received_at=T+2000),
               'BTCUSDT': dict(close=T, side=1, spot_return=.003, perp_return=.0005, taker_buy_share=.7, received_at=T+2000)}
        q = {'AAAUSDT': quote(now), 'BTCUSDT': quote(now)}
        f = {'AAAUSDT': now+8*3600000, 'BTCUSDT': now+8*3600000}
        s, e = b.advance(self.state(), q, sig, f, now)
        self.assertEqual([x['symbol'] for x in e], ['AAAUSDT'])
        self.assertEqual(s['build'], b.BUILD); self.assertEqual(s['universe'], ['AAAUSDT', 'BBBUSDT'])
        with self.assertRaises(ValueError): b.advance(v2.initial(), q, sig, f, now)

    def test_empty_universe_is_safe(self):
        s, e = b.advance(b.initial(), {}, {}, {}, T+5000)
        self.assertEqual(e, []); self.assertEqual(s['fresh_quotes'], 0)

    def test_same_risk_rules_as_v2(self):
        now = T+5000; u = [f'C{i:02d}USDT' for i in range(20)]
        sig = {k: dict(close=T, side=1, spot_return=.003, perp_return=.0005, taker_buy_share=.7, received_at=T+2000) for k in u}
        s, e = b.advance(self.state(u), {k: quote(now) for k in u}, sig, {k: now+8*3600000 for k in u}, now)
        self.assertEqual(len(e), v2.MAX_POSITIONS)
        self.assertEqual(s['rejected'].get('portfolio_cap'), 10)

    def test_card_and_trades_page(self):
        r = b.enhance('<body><div class="card muted" id="health"></div></body>')
        self.assertIn('/spot-led-v3/trades', r); self.assertEqual(b.enhance(r), r)
        h = v2.trades_html([], None, title=b.TITLE, status_path=b.STATUS_PATH)
        self.assertIn('V3 · 60 párů', h); self.assertIn('/spot-led-v3/status', h)


class CaptureTests(unittest.IsolatedAsyncioTestCase):
    async def test_capture_paired_sources_and_selective_funding(self):
        import httpx
        from unittest.mock import patch
        from market_data import MarketData
        now = T+5000
        meta = {'AAAUSDT': dict(inst='AAA-USDT-SWAP', ct=1., lot=1., min=1.), 'BBBUSDT': dict(inst='BBB-USDT-SWAP', ct=1., lot=1., min=1.)}
        def okx(d): return {'code': '0', 'msg': '', 'data': d}
        def c(t, px, conf='1'): return [str(t), px, px, px, px, '10', '1', '10', conf]
        def tick(i): return dict(instId=i, ts=str(now), bidPx='1.0000', askPx='1.0001', bidSz='500', askSz='500')
        calls = []
        class Client:
            async def get(self, url, params=None, timeout=None):
                path = '/'+url.split('/', 3)[3]; calls.append((path, (params or {}).get('instId') or (params or {}).get('symbol')))
                if path == '/api/v5/market/tickers': body = okx([tick('AAA-USDT-SWAP'), tick('BBB-USDT-SWAP')])
                elif path == '/api/v5/public/funding-rate':
                    body = okx([dict(instId=params['instId'], ts=str(now), fundingTime=str(now+8*3600000), nextFundingTime='')])
                elif path == '/api/v5/market/candles': body = okx([c(T, '1', '0'), c(T-v2.STEP, '1.0005'), c(T-2*v2.STEP, '1.0000')])
                elif path == '/api/v3/klines':
                    body = [bar(T-2*v2.STEP, 1.0), bar(T-v2.STEP, 1.003 if params['symbol'] == 'AAAUSDT' else 1.0)]
                else: raise AssertionError(path)
                return httpx.Response(200, json=body, request=httpx.Request('GET', url))
        with patch('market_data.market', MarketData()), patch.object(v2.time, 'time', return_value=now/1000), patch.object(v2.OKX_GATE, 'next', 0.):
            q, sig, f, t = await b.capture(Client(), ['AAAUSDT', 'BBBUSDT'], meta, [])
        self.assertEqual(set(q), {'AAAUSDT', 'BBBUSDT'})
        self.assertEqual((sig['AAAUSDT']['side'], sig['BBBUSDT']['side']), (1, 0))
        self.assertEqual(f, {'AAAUSDT': now+8*3600000})  # funding only for the fresh signal
        self.assertEqual([x for x in calls if x[0] == '/api/v5/public/funding-rate'], [('/api/v5/public/funding-rate', 'AAA-USDT-SWAP')])
        self.assertFalse(any('order' in p or 'account' in p or 'trade' in p for p, _ in calls))

    async def test_capture_diag_v3_leg_absent_meta_and_http_error(self):
        # Dot DOT-20261227-1100 MAJOR 1: the 60-pair V3/V4 leg records its own per-symbol window outcome.
        import httpx
        from unittest.mock import patch
        from market_data import MarketData
        now = T+5000
        v2.CAPTURE_DIAG.clear(); v2.CAPTURE_DIAG.update(v2=v2._capture_leg(), v3=v2._capture_leg())
        v2.FUNDING_DIAG.pop('fetch_outcomes', None)
        meta = {'AAAUSDT': dict(inst='AAA-USDT-SWAP', ct=1., lot=1., min=1.), 'BBBUSDT': dict(inst='BBB-USDT-SWAP', ct=1., lot=1., min=1.)}
        def okx(d): return {'code': '0', 'msg': '', 'data': d}
        def c(t, px, conf='1'): return [str(t), px, px, px, px, '10', '1', '10', conf]
        def tick(i): return dict(instId=i, ts=str(now), bidPx='1.0000', askPx='1.0001', bidSz='500', askSz='500')
        class Client:
            async def get(self, url, params=None, timeout=None):
                path = '/'+url.split('/', 3)[3]; req = httpx.Request('GET', url)
                if path == '/api/v5/market/tickers': body = okx([tick('AAA-USDT-SWAP'), tick('BBB-USDT-SWAP')])
                elif path == '/api/v5/public/funding-rate':
                    body = okx([dict(instId=params['instId'], ts=str(now), fundingTime=str(now+8*3600000), nextFundingTime='')])
                elif path == '/api/v5/market/candles': body = okx([c(T, '1', '0'), c(T-v2.STEP, '1.0005'), c(T-2*v2.STEP, '1.0000')])
                elif path == '/api/v3/klines':
                    if params['symbol'] == 'BBBUSDT': return httpx.Response(400, json={'code': -1121}, request=req)
                    body = [bar(T-2*v2.STEP, 1.0), bar(T-v2.STEP, 1.003)]
                else: raise AssertionError(path)
                return httpx.Response(200, json=body, request=req)
        import asyncio
        # own gate locks: an asyncio.Lock binds to the first loop that contends on it (test isolation only)
        with patch('market_data.market', MarketData()), patch.object(v2.time, 'time', return_value=now/1000), patch.object(v2.OKX_GATE, 'next', 0.), \
             patch.object(v2.OKX_GATE, 'lock', asyncio.Lock()), patch.object(v2.SPOT_GATE, 'lock', asyncio.Lock()):
            q, sig, f, t = await b.capture(Client(), ['AAAUSDT', 'BBBUSDT', 'BABYUSDT'], meta, [])
            await asyncio.sleep(0.3)   # let the orphaned sibling candle request of the failed BBB gather finish
        self.assertEqual(set(sig), {'AAAUSDT'})
        w = v2.capture_summary('v3')['windows'][str(T)]
        self.assertEqual((w['expected'], w['ok_unique'], w['attempts']), (3, 1, 2))
        self.assertEqual(w['not_ok'], {'BBBUSDT': 'http_400', 'BABYUSDT': 'absent_meta'})
        self.assertEqual(w['final']['side_missing_funding'], [])
        self.assertEqual(v2.capture_summary('v2')['windows'], {})
        self.assertEqual(v2.FUNDING_DIAG['fetch_outcomes'].get('ok'), 1)

    async def test_spot_ban_is_shared_and_skips_candles(self):
        import time, httpx
        from unittest.mock import patch
        from market_data import MarketData
        gate = MarketData(); gate.blocked['binance'] = time.time()+3600
        calls = []
        class Client:
            async def get(self, url, params=None, timeout=None):
                calls.append(url)
                return httpx.Response(200, json={'code': '0', 'data': []}, request=httpx.Request('GET', url))
        meta = {'AAAUSDT': dict(inst='AAA-USDT-SWAP', ct=1., lot=1., min=1.)}
        with patch('market_data.market', gate), patch.object(v2.OKX_GATE, 'next', 0.):
            q, sig, f, t = await b.capture(Client(), ['AAAUSDT'], meta, [])
        self.assertEqual(sig, {}); self.assertFalse(any('klines' in u or 'candles' in u for u in calls))

    async def test_spot_418_sets_shared_ban(self):
        import time, httpx
        from unittest.mock import patch
        from market_data import MarketData
        gate = MarketData()
        class Client:
            async def get(self, url, params=None, timeout=None):
                return httpx.Response(418, headers={'Retry-After': '7200'}, json={}, request=httpx.Request('GET', url))
        with patch('market_data.market', gate):
            with self.assertRaises(httpx.HTTPStatusError): await b.spot_get(Client(), '/api/v3/klines', {})
        self.assertGreater(gate.blocked['binance']-time.time(), 7100)



class ReviewFixTests(unittest.IsolatedAsyncioTestCase):
    def test_price_gap_excludes_ticker_collisions(self):
        insts = [inst('AAA'), inst('BBB')]
        sp = [dict(spot('AAAUSDT', 2e9), lastPrice='10.0'), dict(spot('BBBUSDT', 1e9), lastPrice='1.0')]
        syms, _ = b.select_universe(sp, insts, T, okx_last={'AAA-USDT-SWAP': '10.1', 'BBB-USDT-SWAP': '3.0'})
        self.assertEqual(syms, ['AAAUSDT'])
        syms, _ = b.select_universe(sp, insts, T, okx_last={'AAA-USDT-SWAP': '10.1'})
        self.assertEqual(syms, ['AAAUSDT'])

    async def test_spot_works_after_provider_failover_to_kraken(self):
        import httpx
        from unittest.mock import patch
        from market_data import MarketData
        gate = MarketData(); gate.provider = 'kraken'
        class Client:
            async def get(self, url, params=None, timeout=None):
                return httpx.Response(200, json=[1], request=httpx.Request('GET', url))
        with patch('market_data.market', gate):
            self.assertEqual(await v2.spot_get(Client(), '/api/v3/klines', {}), [1])

    async def test_refresh_meta_updates_lot_and_drops_dead(self):
        from unittest.mock import patch
        frozen = {'AAAUSDT': dict(inst='AAA-USDT-SWAP', ct=1., lot=1., min=1.), 'BBBUSDT': dict(inst='BBB-USDT-SWAP', ct=1., lot=1., min=1.)}
        rows = [inst('AAA', ctVal='10', lotSz='0.1', minSz='0.1'), inst('BBB', state='suspend')]
        async def okx(c, path, params): return rows
        b._meta_cache.update(at=0., meta={})
        with patch.object(v2, 'okx_get', side_effect=okx):
            m = await b.refresh_meta(object(), ['AAAUSDT', 'BBBUSDT'], frozen)
        self.assertEqual(m, {'AAAUSDT': dict(inst='AAA-USDT-SWAP', ct=10., lot=.1, min=.1)})
        b._meta_cache.update(at=0., meta={})


if __name__ == '__main__': unittest.main()


class DotPR170FixTests(unittest.IsolatedAsyncioTestCase):
    """Worker tests: deterministic sync (asyncio.Event, no fixed sleeps); HTTP client is a
    MockTransport that fails the test on any unexpected network request."""

    def test_out_of_order_tick_leaves_state_identical(self):
        s = b.initial(); s['universe'] = ['AAAUSDT', 'BBBUSDT']
        sa = {'AAAUSDT': dict(close=T, side=1, spot_return=.003, perp_return=.0005, taker_buy_share=.7)}
        s1, _ = b.advance(s, {}, sa, {}, T+30000)
        sb = {'BBBUSDT': dict(close=T, side=1, spot_return=.003, perp_return=.0005, taker_buy_share=.7)}
        s2, ev = b.advance(s1, {}, sb, {}, T+20000)  # late tick (now < last_tick) with new signal B
        self.assertEqual(s2, s1); self.assertEqual(ev, [])

    def client_factory(self):
        import httpx
        unexpected = self.unexpected = []
        def reject(request):
            unexpected.append(str(request.url)); raise AssertionError(f'unexpected request {request.url}')
        real = httpx.AsyncClient
        return lambda **kw: real(transport=httpx.MockTransport(reject))

    async def run_worker(self, gate, until, patches):
        """Start the worker, wait until `until` (an asyncio.Event) is set, then cancel it."""
        import asyncio, httpx
        from unittest.mock import patch
        from contextlib import ExitStack
        rt = {}
        with ExitStack() as st:
            st.enter_context(patch('market_data.market', gate))
            st.enter_context(patch.object(httpx, 'AsyncClient', self.client_factory()))
            for (obj, name), val in patches.items(): st.enter_context(patch.object(obj, name, val))
            task = asyncio.create_task(b.worker(rt, 'db'))
            await asyncio.wait_for(until.wait(), timeout=5)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError): await task
        self.assertEqual(self.unexpected, [])
        return rt

    async def test_v3_418_ban_survives_restart_without_v2_persistence(self):
        import asyncio, time, httpx
        from market_data import MarketData
        loop = asyncio.get_running_loop()
        durable = {'until': 0.}  # shared V2 field; V2 never writes in this scenario
        persisted = asyncio.Event()
        def read_cd(url): return durable['until']
        def persist_cd(url, d):
            durable['until'] = max(durable['until'], float(d)); loop.call_soon_threadsafe(persisted.set)
        st = b.initial(); st['universe'] = ['AAAUSDT']; st['universe_meta'] = {}
        async def meta(client, u, m): return m
        common = {(v2, 'read_cooldown'): read_cd, (v2, 'persist_cooldown'): persist_cd, (v2, 'init_db'): lambda u: None,
                  (b, 'init_db'): lambda u: None, (b, 'read_state'): lambda u: st, (b, 'refresh_meta'): meta,
                  (b, 'commit_tick'): lambda *a: st}
        gate = MarketData()
        async def capture_418(client, u, m, p, **kw):
            gate.blocked['binance'] = time.time()+7200
            raise httpx.HTTPStatusError('418', request=httpx.Request('GET', 'x'), response=httpx.Response(418))
        await self.run_worker(gate, persisted, {**common, (b, 'capture'): capture_418})
        self.assertGreater(durable['until']-time.time(), 7100)  # V3 persisted its own ban
        gate = MarketData(); self.assertEqual(gate.blocked['binance'], 0)  # restart: in-memory guard empty
        seen, reached = [], asyncio.Event()
        async def capture_check(client, u, m, p, **kw):
            seen.append(gate.blocked['binance'] > time.time()); reached.set()
            return {}, {}, {}, int(time.time()*1000)
        await self.run_worker(gate, reached, {**common, (b, 'capture'): capture_check})
        self.assertEqual(seen[0], True)  # deadline restored before the first spot request

    async def test_cooldown_read_failure_is_fail_closed(self):
        import asyncio
        from market_data import MarketData
        failed, called = asyncio.Event(), []
        class Runtime(dict):
            def update(self, *a, **kw):
                super().update(*a, **kw)
                if kw.get('status') == 'WAIT_DATA_OR_DB': failed.set()
        def boom(url): raise RuntimeError('db down')
        async def capture(*a, **kw): called.append(1); return {}, {}, {}, 0
        import httpx
        from unittest.mock import patch
        rt = Runtime()
        with patch('market_data.market', MarketData()), patch.object(httpx, 'AsyncClient', self.client_factory()), \
             patch.object(v2, 'read_cooldown', boom), patch.object(v2, 'init_db', lambda u: None), \
             patch.object(b, 'init_db', lambda u: None), patch.object(b, 'capture', capture), \
             patch.object(b, 'commit_tick', lambda *a: {}):
            task = asyncio.create_task(b.worker(rt, 'db'))
            await asyncio.wait_for(failed.wait(), timeout=5)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError): await task
        self.assertEqual(called, []); self.assertEqual(self.unexpected, [])
        self.assertEqual(rt['last_error'], 'RuntimeError')

    async def test_418_persisted_before_slow_sibling_requests_finish(self):
        """Dot PR177: A gets 418 while B's requests hang; the ban must be durable before gather ends."""
        import asyncio, time, httpx
        from unittest.mock import patch
        from market_data import MarketData
        gate, hang, persisted, durable = MarketData(), asyncio.Event(), asyncio.Event(), {}
        class Client:
            async def get(self, url, params=None, timeout=None):
                req = httpx.Request('GET', url)
                if 'tickers' in url: return httpx.Response(200, json={'code': '0', 'data': []}, request=req)
                if 'klines' in url and (params or {}).get('symbol') == 'AAAUSDT':
                    return httpx.Response(418, headers={'Retry-After': '7200'}, json={}, request=req)
                await hang.wait()  # B spot + all OKX candles stay in flight
                raise AssertionError('unreachable')
        async def on_ban():
            durable['until'] = gate.blocked['binance']; persisted.set()
        meta = {k: dict(inst=k[:3]+'-USDT-SWAP', ct=1., lot=1., min=1.) for k in ('AAAUSDT', 'BBBUSDT')}
        with patch('market_data.market', gate), patch.object(v2.OKX_GATE, 'next', 0.), \
             patch('time.time', return_value=(T+5000)/1000):
            task = asyncio.create_task(b.capture(Client(), ['AAAUSDT', 'BBBUSDT'], meta, [], on_ban=on_ban))
            await asyncio.wait_for(persisted.wait(), timeout=5)
            self.assertFalse(task.done())  # siblings still pending, ban already persisted
            self.assertGreater(durable['until']-(T+5000)/1000, 7100)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError): await task
