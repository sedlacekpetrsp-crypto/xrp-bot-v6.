import copy
import unittest
from research import spot_led_forward as b

T=1_800_000_000_000
# T is deliberately aligned to a 5-minute boundary.
assert T%b.STEP==0

def bar(t,c,vol=100,buy=70):
    return [t,c,c,c,c,vol,t+b.STEP-1,0,0,buy,0,0]


def quote(t,bid=100,ask=100.01,depth=100):
    return dict(time=t,bidPrice=bid,askPrice=ask,bidQty=depth,askQty=depth)


def signal(t,side=1):return dict(close=t,side=side,received_at=t+2000)


def observed_until(s,end,f):
    # Normal continuous observation, not an unexplained 15-minute data gap.
    for tick in range(s['last_tick']+20000,end,20000):
        s,_=b.advance(s,{'BTCUSDT':quote(tick)}, {},f,tick)
    return s


class TestForward(unittest.TestCase):
    def data(self,now,side=1,symbol='BTCUSDT'):
        return {symbol:quote(now)}, {symbol:signal(now//b.STEP*b.STEP,side)}, {symbol:now+8*3600000}

    def test_closed_pair_no_lookahead_and_direction(self):
        s=[bar(T-2*b.STEP,100),bar(T-b.STEP,100.3),bar(T,500)]
        p=[bar(T-2*b.STEP,100),bar(T-b.STEP,100.05),bar(T,1)]
        a=b.closed_pair(s,p,T+5000);self.assertEqual(a['side'],1)
        self.assertEqual(a,b.closed_pair(s[:-1],p[:-1],T+5000))
        self.assertIsNone(b.closed_pair(s[:1],p,T+5000))
        self.assertIsNone(b.closed_pair(s,p,T+80000))
        s=[bar(T-2*b.STEP,100,buy=20),bar(T-b.STEP,99.7,buy=20)]
        p=[bar(T-2*b.STEP,100),bar(T-b.STEP,99.95)]
        self.assertEqual(b.closed_pair(s,p,T+5000)['side'],-1)

    def test_long_roundtrip_and_idempotency(self):
        now=T+5000;q,g,f=self.data(now);s,e=b.advance(b.initial(),q,g,f,now)
        self.assertEqual(len(e),1);self.assertEqual(e[0]['kind'],'OPEN');self.assertEqual(s['trades'],0)
        self.assertEqual(s['cash'],10000);self.assertLess(s['equity'],10000)
        dup,events=b.advance(s,q,g,f,now);self.assertEqual(dup,s);self.assertEqual(events,[])
        late=now+b.HOLD;s=observed_until(s,late,f);closed,events=b.advance(s,{'BTCUSDT':quote(late,101,101.01)}, {},f,late)
        self.assertEqual(len(events),1);self.assertEqual(closed['trades'],1);self.assertEqual(closed['eligible_trades'],1)
        self.assertGreater(events[0]['net_pnl'],0);self.assertEqual(closed['cash'],10000+events[0]['net_pnl'])
        self.assertEqual(closed['positions'],{})

    def test_short_fee_inclusive_loss_flat_price(self):
        now=T+5000;q,g,f=self.data(now,-1);s,_=b.advance(b.initial(),q,g,f,now)
        late=now+b.HOLD;s=observed_until(s,late,f);z,events=b.advance(s,{'BTCUSDT':quote(late)}, {},f,late)
        self.assertLess(events[0]['net_pnl'],0);self.assertLess(z['cash'],10000)

    def test_no_trade_stale_invalid_or_expired_quote(self):
        now=T+5000;q,g,f=self.data(now);q['BTCUSDT']['time']=now-b.MAX_QUOTE_AGE-1
        s,e=b.advance(b.initial(),q,g,f,now);self.assertFalse(e);self.assertEqual(s['positions'],{})
        q,g,f=self.data(now);q['BTCUSDT']['askPrice']=float('nan');self.assertEqual(b.advance(b.initial(),q,g,f,now)[1],[])

    def test_cadence_target_not_a_quota_or_risk_override(self):
        now=T+5000;q={x:quote(now) for x in b.SYMBOLS};g={x:signal(T) for x in b.SYMBOLS};f={x:now+8*3600000 for x in b.SYMBOLS}
        s,e=b.advance(b.initial(),q,g,f,now);self.assertEqual(len(e),10)
        self.assertLessEqual(sum(p['entry']*p['qty'] for p in s['positions'].values()),2000+1e-8)
        self.assertEqual(s['signals'],12)
        s0=b.initial();s0['halted']=True;self.assertEqual(b.advance(s0,q,g,f,now)[1],[])
        self.assertEqual(b.advance(b.initial(),q,{x:signal(T,0) for x in b.SYMBOLS},f,now)[1],[])

    def test_funding_guard_and_quarantine(self):
        now=T+5000;q,g,f=self.data(now);self.assertEqual(b.advance(b.initial(),q,g,{'BTCUSDT':now+b.HOLD},now)[1],[])
        f={'BTCUSDT':now+b.HOLD+180000};s,_=b.advance(b.initial(),q,g,f,now)
        late=f['BTCUSDT']+5000
        z,events=b.advance(s,{'BTCUSDT':quote(late)}, {},{},late)
        # V2: the trade is quarantined (excluded from net P/L), the account is NOT halted.
        self.assertFalse(z['halted']);self.assertEqual(z['incomplete_cost_trades'],1);self.assertEqual(z['eligible_trades'],0)
        self.assertEqual(z['net_pnl'],0);self.assertIsNone(events[0]['net_pnl']);self.assertFalse(events[0]['cost_complete'])
        self.assertEqual(events[0]['reason'],'FUNDING_UNCERTAIN')
        self.assertEqual(z['quarantine_reasons'].get('funding_crossed'),1);self.assertEqual(z['quarantine_reason_trades'],1)

    def test_depth_and_stale_mark_do_not_force_fill(self):
        now=T+5000;q,g,f=self.data(now);s,_=b.advance(b.initial(),q,g,f,now)
        late=now+b.HOLD;z,events=b.advance(s,{'BTCUSDT':quote(late,depth=.01)}, {},f,late)
        self.assertFalse(events);self.assertIn('BTCUSDT',z['positions']);self.assertIsNone(z['equity'])
        q,g,f=self.data(now);q['BTCUSDT']['askQty']=.01;self.assertEqual(b.advance(b.initial(),q,g,f,now)[1],[])

    def test_observed_stop_not_hypothetical_fill(self):
        now=T+5000;q,g,f=self.data(now);s,_=b.advance(b.initial(),q,g,f,now)
        late=now+10000;z,e=b.advance(s,{'BTCUSDT':quote(late,97,97.01)}, {},f,late)
        self.assertEqual(e[0]['reason'],'STOP_OBSERVED');self.assertEqual(e[0]['exit'],97*(1-b.ADVERSE));self.assertLess(e[0]['net_pnl'],0)

    def test_no_reentry_same_signal_after_tick(self):
        now=T+5000;q,g,f=self.data(now);s,_=b.advance(b.initial(),q,g,f,now)
        late=now+10000;z,e=b.advance(s,{'BTCUSDT':quote(late,97,97.01)},g,f,late)
        self.assertEqual(len(e),1);self.assertEqual(e[0]['kind'],'CLOSE');self.assertFalse(z['positions'])

    def test_distinct_account_no_mutation(self):
        s=b.initial();old=copy.deepcopy(s);now=T+5000;b.advance(s,*self.data(now),now)
        self.assertEqual(s,old)

class DashboardTests(unittest.TestCase):
    def test_dashboard_card_once(self):
        html = '<body><div class="card muted" id="health"></div></body>'
        rendered = b.enhance(html)
        self.assertIn('id="spotLedForward"', rendered)
        self.assertIn('/spot-led-forward/status', rendered)
        self.assertEqual(b.enhance(rendered), rendered)

class FundingRegressionTests(unittest.TestCase):
    def test_earlier_boundary_persisted_without_executable_quote(self):
        now=T+5000
        for stale_quote in ({}, {'BTCUSDT':quote(now-60000)}, {'BTCUSDT':quote(now+30000,depth=.01)}):
            with self.subTest(stale_quote=stale_quote):
                s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T)},{'BTCUSDT':now+8*3600000},now)
                earlier=now+120000
                z,e=b.advance(s,stale_quote,{}, {'BTCUSDT':earlier},now+30000)
                self.assertEqual(z['positions']['BTCUSDT']['funding_boundary'],earlier)
                self.assertEqual(e,[])
                late=now+b.HOLD
                z,e=b.advance(z,{'BTCUSDT':quote(late)}, {},{'BTCUSDT':late+8*3600000},late)
                self.assertEqual(e[0]['reason'],'FUNDING_UNCERTAIN')
                self.assertFalse(e[0]['cost_complete'])
                self.assertIsNone(e[0]['net_pnl'])
                self.assertFalse(z['halted'])
                self.assertEqual(z['eligible_trades'],0)
    def test_single_failed_tick_before_boundary_does_not_halt_or_quarantine(self):
        # Review 0618 MAJOR: one transient capture failure must not stop the experiment.
        now=T+5000
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T)},{'BTCUSDT':now+8*3600000},now)
        t=now+20000
        z,e=b.advance(s,{}, {},{},t)
        self.assertFalse(z['halted']);self.assertFalse(z['positions']['BTCUSDT'].get('funding_uncertain'))
        z=observed_until(z,now+b.HOLD,{'BTCUSDT':now+8*3600000})
        late=now+b.HOLD
        z,e=b.advance(z,{'BTCUSDT':quote(late,101,101.01)}, {},{'BTCUSDT':now+8*3600000},late)
        self.assertEqual(e[0]['reason'],'TIME_EXIT');self.assertTrue(e[0]['cost_complete']);self.assertIsNotNone(e[0]['net_pnl'])
        # New signal an hour later is accepted (no permanent halt).
        nxt=T+12*b.STEP+5000
        z,e=b.advance(z,{'BTCUSDT':quote(nxt)},{'BTCUSDT':signal(T+12*b.STEP)},{'BTCUSDT':nxt+8*3600000},nxt)
        self.assertEqual(e[0]['kind'],'OPEN')
    def test_gap_quarantines_trade_only(self):
        now=T+5000
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T)},{'BTCUSDT':now+8*3600000},now)
        t=now+b.MAX_FUNDING_GAP+1
        z,e=b.advance(s,{'BTCUSDT':quote(t)}, {},{'BTCUSDT':now+8*3600000},t)
        self.assertTrue(z['positions']['BTCUSDT']['funding_gap']);self.assertFalse(z['halted'])
        late=now+b.HOLD;z=observed_until(z,late,{'BTCUSDT':now+8*3600000})
        z,e=b.advance(z,{'BTCUSDT':quote(late)}, {},{'BTCUSDT':now+8*3600000},late)
        self.assertIsNone(e[0]['net_pnl']);self.assertTrue(e[0]['funding_gap']);self.assertEqual(z['incomplete_cost_trades'],1)
        self.assertEqual(z['quarantine_reasons'].get('funding_gap'),1)
        self.assertFalse(z['halted'])
    def test_drawdown_still_halts(self):
        s=b.initial();s['peak']=10000.;s['cash']=9790.
        z,_=b.advance(s,{'BTCUSDT':quote(T+5000)},{},{},T+5000)
        self.assertTrue(z['halted'])
    def test_funding_source_time(self):
        now=T+5000
        ok={'ts':now,'fundingTime':now+100000,'nextFundingTime':now+28900000}
        self.assertEqual(b.valid_funding(ok,now),now+100000)
        for change in ({'ts':now-b.MAX_QUOTE_AGE-1},{'ts':now+1},{'nextFundingTime':now+100000},{'fundingTime':'x'}):
            self.assertIsNone(b.valid_funding(dict(ok,**change),now))
        self.assertIsNone(b.valid_funding({'fundingTime':now+1,'nextFundingTime':now+2},now))
        # Empty/missing nextFundingTime must not block all entries (review MAJOR).
        self.assertEqual(b.valid_funding(dict(ok,nextFundingTime=''),now),now+100000)
        self.assertEqual(b.valid_funding({'ts':now,'fundingTime':now+100000},now),now+100000)


class OkxSourceTests(unittest.TestCase):
    META=dict(instId='XRP-USDT-SWAP',state='live',instType='SWAP',ctType='linear',settleCcy='USDT',ctValCcy='XRP',ctVal='100',lotSz='1',minSz='1')
    def test_instrument_identity(self):
        self.assertEqual(b.okx_instrument(self.META),('XRPUSDT',dict(ct=100.,lot=1.,min=1.)))
        for change in ({'ctValCcy':'USDT'},{'ctType':'inverse'},{'state':'suspend'},{'instId':'XRP-USD-SWAP'},{'settleCcy':'USDC'},{'ctVal':'0'},{'instId':'PEPE-USDT-SWAP','ctValCcy':'PEPE'}):
            with self.subTest(change=change): self.assertIsNone(b.okx_instrument(dict(self.META,**change)))
    def test_quote_contract_units_and_lot_rounding(self):
        inst=dict(ct=100.,lot=1.,min=1.)
        raw=b.okx_quote(dict(instId='XRP-USDT-SWAP',ts=T,bidPx='1.0',askPx='1.01',bidSz='3',askSz='2'),inst)
        q=b.valid_quote(raw,T)
        self.assertEqual((q['bidqty'],q['askqty']),(300.,200.))
        self.assertEqual(b.lot_qty(q,250.),200.);self.assertEqual(b.lot_qty(q,99.),0.)
        self.assertIsNone(b.okx_quote({'ts':T},inst))
    def test_lot_rejection_in_advance(self):
        now=T+5000;q=dict(quote(now),ct=100000.,lot=1.,min=1.)
        s,e=b.advance(b.initial(),{'BTCUSDT':q},{'BTCUSDT':signal(T)},{'BTCUSDT':now+8*3600000},now)
        self.assertEqual(e,[]);self.assertEqual(s['rejected'],{'lot_size':1})
        q=dict(quote(now),ct=.01,lot=.01,min=.01)
        s,e=b.advance(b.initial(),{'BTCUSDT':q},{'BTCUSDT':signal(T)},{'BTCUSDT':now+8*3600000},now)
        self.assertEqual(e[0]['kind'],'OPEN');n=e[0]['qty']/.0001;self.assertLess(abs(n-round(n)),1e-6)
    def test_okx_candles_confirmed_only_and_signal(self):
        def c(t,px,conf='1'):return [str(t),px,px,px,px,'10','1','10',conf]
        okx=[c(T,'1','0'),c(T-b.STEP,'100.05'),c(T-2*b.STEP,'100')]
        rows=b.okx_rows(okx)
        self.assertEqual([r[0] for r in rows],[T-2*b.STEP,T-b.STEP])
        spot=[bar(T-2*b.STEP,100),bar(T-b.STEP,100.3)]
        self.assertEqual(b.closed_pair(spot,rows,T+5000)['side'],1)
        self.assertIsNone(b.closed_pair(spot,b.okx_rows([c(T-b.STEP,'100.05','0'),c(T-2*b.STEP,'100')]),T+5000))
        with self.assertRaises(ValueError): b.okx_rows([[T,'1']])


class RateGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_guard_honors_long_ban_and_stops_queued_calls(self):
        # Binance spot ban: first 418/429 sets the shared guard; later spot calls never hit
        # the network, while OKX data (mocked) keeps flowing for position management.
        import asyncio, time, httpx
        from unittest.mock import patch
        from market_data import MarketData
        for code in (418,429):
            with self.subTest(code=code):
                gate=MarketData()
                class Client:
                    calls=0
                    async def get(self,url,params=None,timeout=None):
                        self.calls+=1
                        return httpx.Response(code,headers={'Retry-After':'7200'},json={},request=httpx.Request('GET',url))
                client=Client()
                async def okx(c,path,params):
                    return {'/api/v5/market/tickers':[],'/api/v5/public/funding-rate':[]}.get(path,[])
                in_window=(T+5000)/1000
                with patch('market_data.market',gate),patch.object(b,'okx_get',side_effect=okx),patch.object(b,'instruments',return_value={'BTCUSDT':dict(ct=.01,lot=.01,min=.01)}),patch.object(b.time,'time',return_value=in_window):
                    with self.assertRaises(httpx.HTTPStatusError):
                        await b.capture(client)
                    self.assertEqual(client.calls,1)
                    self.assertGreater(gate.blocked['binance']-in_window,7100)
                    q,sig,f,now=await b.capture(client)
                    self.assertEqual(client.calls,1);self.assertEqual(sig,{})

    async def test_worker_restores_persisted_ban_and_keeps_managing_positions(self):
        import asyncio, time, httpx
        from unittest.mock import patch, AsyncMock, Mock
        from market_data import MarketData
        gate=MarketData();deadline=time.time()+1800
        class Client:
            async def __aenter__(self): return self
            async def __aexit__(self,*args): return False
        persist=Mock();capture=AsyncMock(return_value=({},{},{},1))
        commit=Mock(return_value={'fresh_quotes':3})
        async def stop_sleep(delay):
            raise asyncio.CancelledError
        rt={}
        with patch('market_data.market',gate),patch.object(httpx,'AsyncClient',return_value=Client()),patch.object(b,'init_db'),patch.object(b,'read_cooldown',return_value=deadline),patch.object(b,'persist_cooldown',persist),patch.object(b,'capture',capture),patch.object(b,'commit_tick',commit),patch.object(asyncio,'sleep',side_effect=stop_sleep):
            with self.assertRaises(asyncio.CancelledError):
                await b.worker(rt,'not-a-real-db')
        capture.assert_awaited_once()
        self.assertGreaterEqual(persist.call_count,1)
        self.assertTrue(all(call.args==('not-a-real-db',deadline) for call in persist.call_args_list))
        self.assertEqual(rt['status'],'WAIT_API_COOLDOWN');self.assertEqual(rt['last_error'],'BinanceSpotCooldown')
        self.assertEqual(gate.blocked['binance'],deadline)

    async def test_cancel_after_new_ban_persists_deadline(self):
        import asyncio, time, httpx
        from unittest.mock import patch, Mock
        from market_data import MarketData
        gate=MarketData();deadline=time.time()+7200
        class Client:
            async def __aenter__(self): return self
            async def __aexit__(self,*args): return False
        persist=Mock()
        async def banned_then_cancelled(client):
            gate.blocked['binance']=deadline
            raise asyncio.CancelledError
        with patch('market_data.market',gate),patch.object(httpx,'AsyncClient',return_value=Client()),patch.object(b,'init_db'),patch.object(b,'read_cooldown',return_value=0.),patch.object(b,'persist_cooldown',persist),patch.object(b,'capture',side_effect=banned_then_cancelled):
            with self.assertRaises(asyncio.CancelledError):
                await b.worker({},'not-a-real-db')
        persist.assert_called_once_with('not-a-real-db',deadline)



    async def test_cancel_during_error_handler_queued_write_retries_in_finally(self):
        import asyncio, time, httpx
        from unittest.mock import patch, Mock
        from market_data import MarketData
        gate=MarketData();deadline=time.time()+7200
        class Client:
            async def __aenter__(self): return self
            async def __aexit__(self,*args): return False
        persist=Mock(); reached=asyncio.Event(); attempts=0
        async def fake_to_thread(fn,*args):
            nonlocal attempts
            if fn is persist:
                attempts+=1
                if attempts==1:
                    reached.set()
                    await asyncio.Future()  # queued write cancelled before starting
            return fn(*args)
        async def banned_then_error(client):
            gate.blocked['binance']=deadline
            raise RuntimeError('simulated provider ban')
        with patch('market_data.market',gate),patch.object(httpx,'AsyncClient',return_value=Client()),patch.object(b,'init_db'),patch.object(b,'read_cooldown',return_value=0.),patch.object(b,'persist_cooldown',persist),patch.object(b,'capture',side_effect=banned_then_error),patch.object(asyncio,'to_thread',side_effect=fake_to_thread):
            task=asyncio.create_task(b.worker({},'not-a-real-db'))
            await asyncio.wait_for(reached.wait(),timeout=1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError): await task
        self.assertEqual(attempts,2)
        persist.assert_called_once_with('not-a-real-db',deadline)


class CaptureEndToEndTests(unittest.IsolatedAsyncioTestCase):
    async def test_capture_okx_payloads_to_open_position(self):
        import httpx
        from unittest.mock import patch
        from market_data import MarketData
        now=T+5000
        inst=dict(instId='XRP-USDT-SWAP',state='live',instType='SWAP',ctType='linear',settleCcy='USDT',ctValCcy='XRP',ctVal='100',lotSz='1',minSz='1')
        def okx(data): return {'code':'0','msg':'','data':data}
        def c(t,px,conf='1'):return [str(t),px,px,px,px,'10','1','10',conf]
        routes={
          '/api/v5/public/instruments':okx([inst,dict(inst,instId='BTC-USD-SWAP')]),
          '/api/v5/market/tickers':okx([dict(instId='XRP-USDT-SWAP',ts=str(now),bidPx='1.0000',askPx='1.0001',bidSz='50',askSz='50'),dict(instId='ETH-USDT-SWAP',ts=str(now),bidPx='1',askPx='2',bidSz='1',askSz='1')]),
          '/api/v5/public/funding-rate':okx([dict(instId='XRP-USDT-SWAP',ts=str(now-500),fundingTime=str(now+8*3600000),nextFundingTime=str(now+16*3600000),fundingRate='0.0001')]),
          '/api/v5/market/candles':okx([c(T,'1','0'),c(T-b.STEP,'1.0005'),c(T-2*b.STEP,'1.0000')]),
          '/api/v3/klines':[bar(T-2*b.STEP,1.0),bar(T-b.STEP,1.003)],
        }
        class Client:
            urls=[]
            async def get(self,url,params=None,timeout=None):
                path='/'+url.split('/',3)[3]
                self.urls.append(path)
                return httpx.Response(200,json=routes[path],request=httpx.Request('GET',url))
        client=Client();b._instruments.update(at=0.,map={})
        with patch('market_data.market',MarketData()),patch.object(b.time,'time',return_value=now/1000),patch.object(b.OKX_GATE,'next',0.):
            q,sig,f,t=await b.capture(client)
        self.assertEqual(set(q),{'XRPUSDT'});self.assertEqual(q['XRPUSDT']['askQty'],5000.)
        self.assertEqual(sig['XRPUSDT']['side'],1);self.assertEqual(f,{'XRPUSDT':now+8*3600000})
        self.assertTrue(all(u.startswith('/api/v5/') or u=='/api/v3/klines' for u in client.urls))
        self.assertFalse(any('order' in u or 'account' in u or 'trade' in u for u in client.urls))
        s,e=b.advance(b.initial(),q,sig,f,t)
        self.assertEqual(e[0]['kind'],'OPEN');self.assertEqual(e[0]['symbol'],'XRPUSDT')
        self.assertEqual(e[0]['qty'],100.)  # 200 USDT / ~1.0001 -> 199.97 XRP -> 1 lot of 100 XRP
        self.assertEqual(s['build'],'SPOT_LED_MULTI_5M_FORWARD_V2_OKX')


class CaptureFundingErrorTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_funding_5xx_skips_instrument_429_propagates(self):
        import httpx
        from unittest.mock import patch
        from market_data import MarketData
        now=T+200000  # outside the entry window: no candle requests
        insts={'BTCUSDT':dict(ct=.01,lot=.01,min=.01),'ETHUSDT':dict(ct=.1,lot=.01,min=.01)}
        for code,expect_raise in ((503,False),(429,True)):
            with self.subTest(code=code):
                async def okx(c,path,params):
                    if path=='/api/v5/market/tickers': return []
                    if params['instId']=='BTC-USDT-SWAP':
                        rq=httpx.Request('GET','x');raise httpx.HTTPStatusError('e',request=rq,response=httpx.Response(code,request=rq))
                    return [dict(instId='ETH-USDT-SWAP',ts=str(now),fundingTime=str(now+9*3600000),nextFundingTime='')]
                with patch('market_data.market',MarketData()),patch.object(b,'okx_get',side_effect=okx),patch.object(b,'instruments',return_value=insts),patch.object(b.time,'time',return_value=now/1000):
                    if expect_raise:
                        with self.assertRaises(httpx.HTTPStatusError): await b.capture(object())
                    else:
                        q,sig,f,_=await b.capture(object())
                        self.assertEqual(f,{'ETHUSDT':now+9*3600000});self.assertEqual(sig,{})


class TradesPageTests(unittest.TestCase):
    def test_closed_trades_table_escaped_and_marked(self):
        ev=[dict(id='a:close',kind='CLOSE',symbol='XRPUSDT',at=T+900000,entry=1.0,exit=1.01,qty=100.,side=1,net_pnl=0.6,provisional_ex_funding=0.6,cost_complete=True,reason='TIME_EXIT'),
            dict(id='b:close',kind='CLOSE',symbol='<script>x</script>',at=T+800000,entry=2.0,exit=1.9,qty=1.,side=-1,net_pnl=None,provisional_ex_funding=0.1,cost_complete=False,reason='FUNDING_UNCERTAIN'),
            dict(id='c:open',kind='OPEN',symbol='BTCUSDT',at=T)]
        st=dict(b.initial(),trades=2,incomplete_cost_trades=1,net_pnl=0.6,positions={'ETHUSDT':dict(entry=3000.,qty=.066,side=1,entry_at=T,exit_due=T+b.HOLD)})
        h=b.trades_html(ev,st)
        self.assertNotIn('<script>x',h);self.assertIn('&lt;script&gt;',h)
        self.assertIn('<td>XRP</td>',h);self.assertIn('LONG',h);self.assertIn('SHORT',h)
        self.assertIn('čas (15 min)',h);self.assertIn('funding (karanténa)',h);self.assertIn('0,10 *',h)
        self.assertIn('class="win"',h);self.assertIn('class="q"',h)
        self.assertIn('<td>ETH</td>',h);self.assertIn('Posledních 2 uzavřených',h)
        self.assertLess(h.index('<td>XRP</td>'),h.index('&lt;script'))
    def test_empty_page(self):
        h=b.trades_html([],dict(b.initial()))
        self.assertIn('Zatím žádný uzavřený obchod',h);self.assertIn('Žádná otevřená pozice',h)
    def test_query_reads_only_own_table(self):
        import inspect
        src=inspect.getsource(b.recent_events)
        self.assertIn('SELECT event FROM {EVENT_TABLE}',src);self.assertNotIn('INSERT',src);self.assertNotIn('UPDATE',src)
    def test_card_links_trades_page(self):
        r=b.enhance('<body><div class="card muted" id="health"></div></body>')
        self.assertIn('/spot-led-forward/trades',r)


if __name__=='__main__':unittest.main()


class DotAuditFixTests(unittest.TestCase):
    """Dot audit 2026-12-25 (PR #168 DOT-20261225-1938-PR168, PR #169 DOT-20261225-1938-PR169)."""
    def test_pre_signal_quote_cannot_open(self):
        now=T+5000;g={'BTCUSDT':signal(T,1)};f={'BTCUSDT':now+8*3600000}
        s,e=b.advance(b.initial(),{'BTCUSDT':quote(T-1000)},g,f,now)
        self.assertEqual(e,[]);self.assertEqual(s['rejected'].get('quote_before_signal'),1)
        s,e=b.advance(b.initial(),{'BTCUSDT':quote(T+3000)},g,f,now);self.assertEqual(e[0]['kind'],'OPEN')

    def test_time_exit_needs_quote_after_due(self):
        now=T+5000;g={'BTCUSDT':signal(T,1)};f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},g,f,now)
        s=observed_until(s,now+b.HOLD,f);due=now+b.HOLD
        z,e=b.advance(s,{'BTCUSDT':quote(due-19000,101,101.01)},{},f,due+1000)
        self.assertEqual(e,[]);self.assertIn('BTCUSDT',z['positions'])
        z,e=b.advance(z,{'BTCUSDT':quote(due+1500,101,101.01)},{},f,due+2000)
        self.assertEqual(e[0]['reason'],'TIME_EXIT')

    def test_quote_at_entry_cannot_close(self):
        now=T+5000;g={'BTCUSDT':signal(T,1)};f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},g,f,now)
        z,e=b.advance(s,{'BTCUSDT':quote(now,50,50.01)},{},f,now+20000)
        self.assertEqual(e,[])

    def test_quarantine_keeps_account_provisional_after_flat(self):
        st=dict(b.initial(),trades=1,incomplete_cost_trades=1,net_pnl=0.,provisional_pnl_ex_funding=10.,cash=10010.)
        self.assertTrue(b.account_provisional(st));self.assertEqual(b.quarantine_pnl(st),10.)
        self.assertTrue(b.account_provisional(None))
        self.assertFalse(b.account_provisional(dict(b.initial())))
        h=b.trades_html([],st);self.assertIn('účet neověřený',h)

    def test_quarantine_stats_display(self):
        self.assertIsNone(b.quarantine_stats(None))
        legacy=b.quarantine_stats(dict(b.initial(),trades=2,incomplete_cost_trades=2))
        self.assertFalse(legacy['reasons_complete'])
        self.assertTrue(b.quarantine_stats(dict(b.initial(),trades=2,incomplete_cost_trades=2,quarantine_reason_trades=2))['reasons_complete'])
        self.assertTrue(b.quarantine_stats(dict(b.initial()))['reasons_complete'])
        z=b.quarantine_stats(dict(b.initial()))
        self.assertIsNone(z['share']);self.assertFalse(z['warning']);self.assertEqual(z['pnl_incl_quarantine'],0.)
        st=dict(b.initial(),trades=2,incomplete_cost_trades=2,cash=10012.5,equity=10020.,quarantine_reasons={'funding_crossed':2})
        z=b.quarantine_stats(st)
        self.assertEqual(z['share'],1.);self.assertAlmostEqual(z['pnl_incl_quarantine'],12.5);self.assertEqual(z['net_pnl_ex_quarantine'],0.)
        self.assertFalse(z['warning'])  # too few trades to warn
        z=b.quarantine_stats(dict(st,trades=10,incomplete_cost_trades=5));self.assertTrue(z['warning'])
        z=b.quarantine_stats(dict(st,trades=10,incomplete_cost_trades=4));self.assertFalse(z['warning'])
        self.assertIn('spotLedForwardQ',b.CARD);self.assertIn('P/L vč. karantény',b.CARD)

    def test_unknown_state_is_unavailable_not_zero(self):
        h=b.trades_html([],None)
        self.assertIn('Stav účtu nedostupný',h);self.assertIn('Stav nedostupný',h);self.assertNotIn('Uzavřeno celkem 0',h)
        h=b.trades_html([],dict(b.initial()),snapshot_at='2026-12-25 19:40:00+00')
        self.assertIn('Žádná otevřená pozice',h);self.assertIn('snímek DB',h)

    def test_snapshot_query_single_readonly_transaction_close_only(self):
        import inspect
        src=inspect.getsource(b.trades_snapshot)
        self.assertIn('REPEATABLE READ READ ONLY',src);self.assertIn("event->>'kind'='CLOSE'",src)
        self.assertNotIn('INSERT',src);self.assertNotIn('UPDATE',src)


class DotAuditPR172Tests(unittest.TestCase):
    """Dot DOT-20261226-0801-PR172."""
    def test_quote_must_follow_signal_availability(self):
        now=T+60000;f={'BTCUSDT':now+8*3600000}
        g={'BTCUSDT':dict(signal(T,1),received_at=T+50000)}
        s,e=b.advance(b.initial(),{'BTCUSDT':quote(T+45000)},g,f,now)
        self.assertEqual(e,[]);self.assertEqual(s['rejected'].get('quote_before_signal'),1)
        s,e=b.advance(b.initial(),{'BTCUSDT':quote(T+51000)},g,f,now);self.assertEqual(e[0]['kind'],'OPEN')

    def test_closed_pair_records_received_at(self):
        s=[bar(T-2*b.STEP,100),bar(T-b.STEP,100.3)];p=[bar(T-2*b.STEP,100),bar(T-b.STEP,100.05)]
        self.assertEqual(b.closed_pair(s,p,T+50000)['received_at'],T+50000)

    def test_snapshot_statement_order_and_close_limit(self):
        from unittest.mock import patch
        calls=[]
        class Cur:
            def __init__(self,sql): self.sql=sql
            def fetchone(self): return ({'cash':1},) if 'FROM' in self.sql and 'state' in self.sql else ('2026-12-26',)
            def fetchall(self): return [({'kind':'CLOSE'},)]
        class Conn:
            def __enter__(self): return self
            def __exit__(self,*a): return False
            def execute(self,sql,params=None): calls.append((sql,params)); return Cur(sql)
        with patch.object(b,'connect',lambda url:Conn()):
            st,ev,at=b.trades_snapshot('x',limit=100)
        self.assertTrue(calls[0][0].startswith('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY'))
        self.assertIn("event->>'kind'='CLOSE'",calls[2][0]);self.assertEqual(calls[2][1],(100,))
        self.assertEqual(st,{'cash':1});self.assertEqual(ev,[{'kind':'CLOSE'}])


class ExitPreTickTests(unittest.IsolatedAsyncioTestCase):
    """Dot PR #168 MAJOR 2 + ChatGPT PR #179 review MAJOR (funding on exit-only pre-tick)."""
    INST=dict(ct=100.,lot=1.,min=1.)
    def legs(self,*ks): return {k:(k[:-4]+'-USDT-SWAP',self.INST) for k in ks}

    async def run_held(self,fund,now=T):
        from unittest.mock import patch
        calls=[]
        async def fake_get(client,path,params):
            calls.append((path,(params or {}).get('instId')))
            if path.endswith('funding-rate'):
                r=fund.get(params['instId'])
                if isinstance(r,Exception): raise r
                return [r] if r else []
            return [dict(instId='XRP-USDT-SWAP',ts=str(now),bidPx='1.0',askPx='1.0001',bidSz='5',askSz='5'),
                    dict(instId='BTC-USDT-SWAP',ts=str(now),bidPx='100',askPx='100.1',bidSz='5',askSz='5')]
        with patch.object(b,'okx_get',fake_get),patch.object(b.time,'time',return_value=now/1000):
            out=await b.held_tick(None,self.legs('XRPUSDT','BTCUSDT'))
        return out,calls

    async def test_missing_funding_keeps_quote_one_bulk_ticker(self):
        f=lambda i,bnd:dict(instId=i,ts=str(T),fundingTime=str(bnd),nextFundingTime='')
        (q,fund,now),calls=await self.run_held({'XRP-USDT-SWAP':f('XRP-USDT-SWAP',T+3600000),'BTC-USDT-SWAP':ValueError('rejected')})
        self.assertEqual(sum(c[0].endswith('tickers') for c in calls),1)
        self.assertEqual(set(q),{'XRPUSDT','BTCUSDT'});self.assertEqual(fund,{'XRPUSDT':T+3600000});self.assertEqual(now,T)

    async def test_429_on_funding_propagates(self):
        class R: status_code=429
        class E(Exception): response=R()
        with self.assertRaises(E): await self.run_held({'XRP-USDT-SWAP':E()})

    def test_earlier_boundary_seen_on_pretick_quarantines_not_eligible(self):
        # ChatGPT #179 scenario: stale 8h boundary until exit_due, then an earlier boundary.
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        s=observed_until(s,now+b.HOLD,f);due=now+b.HOLD
        z,e=b.advance(s,{'BTCUSDT':quote(due+100)},{},{'BTCUSDT':due+50},due+100)
        self.assertEqual(e[0]['reason'],'FUNDING_UNCERTAIN');self.assertFalse(e[0]['cost_complete'])
        self.assertEqual(z['eligible_trades'],0);self.assertEqual(z['incomplete_cost_trades'],1)

    def test_pretick_without_fresh_funding_has_no_quote_so_no_close(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        s=observed_until(s,now+b.HOLD,f);due=now+b.HOLD
        z,e=b.advance(s,{},{},{},due+100)
        self.assertEqual(e,[]);self.assertIn('BTCUSDT',z['positions'])

    def test_open_event_stores_signal_received_at_and_strict_guard(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,e=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        self.assertEqual(e[0]['signal_received_at'],T+2000);self.assertEqual(e[0]['quote_at'],now)
        s,e=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':dict(close=T,side=1)},f,now)
        self.assertEqual(e,[]);self.assertEqual(s['rejected'].get('signal_time_unknown'),1)

    async def test_exit_loop_reads_db_and_commits_exits_only(self):
        import asyncio
        from unittest.mock import patch, AsyncMock, Mock
        calls=[]
        held=AsyncMock(return_value=({'BTCUSDT':'q'},{'BTCUSDT':123},T))
        commit=Mock(side_effect=lambda *a:(calls.append(a) or {'positions':{}}))
        async def legs_of(st): return {k:('X',self.INST) for k in st['positions']}
        async def stop_sleep(d): raise asyncio.CancelledError
        rt={'state':None}
        with patch.object(b,'held_tick',held),patch.object(asyncio,'sleep',side_effect=stop_sleep):
            with self.assertRaises(asyncio.CancelledError):
                await b.exit_loop(rt,'db',None,legs_of,read=lambda url:{'positions':{'BTCUSDT':{}}},commit=commit)
        self.assertEqual(calls,[('db',{'BTCUSDT':'q'},{},{'BTCUSDT':123},T,True)]);self.assertEqual(rt['exit_verified_at'],T)

    async def test_exit_loop_failure_recorded_and_loop_continues(self):
        import asyncio
        from unittest.mock import patch, AsyncMock
        n=[]
        async def legs_of(st): return {}
        async def sleep(d):
            n.append(d)
            if len(n)==2: raise asyncio.CancelledError
        rt={}
        with patch.object(b,'held_tick',AsyncMock(side_effect=RuntimeError('OKX cooldown'))),patch.object(asyncio,'sleep',side_effect=sleep):
            with self.assertRaises(asyncio.CancelledError):
                await b.exit_loop(rt,'db',None,legs_of,read=lambda url:{'positions':{'BTCUSDT':{}}},commit=lambda *a:None)
        self.assertEqual(rt['exit_error'],'RuntimeError');self.assertEqual(n,[b.EXIT_PERIOD,b.EXIT_PERIOD])

    def test_workers_start_independent_exit_task(self):
        import inspect
        from research import spot_led_forward_v3 as v3
        for src in (inspect.getsource(b.worker),inspect.getsource(v3.worker)):
            self.assertIn('exit_loop(',src);self.assertIn('stop_task(exits)',src);self.assertNotIn('held_tick',src)


class TwoClockTests(unittest.TestCase):
    """Owner-approved 2026-12-26: separate exit/entry clocks."""
    def opened(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        return observed_until(s,now+b.HOLD,f),now+b.HOLD,f

    def test_exits_only_never_opens_and_has_own_clock(self):
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(T+5000)},{'BTCUSDT':signal(T,1)},{'BTCUSDT':T+9*3600000},T+5000,exits_only=True)
        self.assertEqual(s['positions'],{});self.assertEqual(s['last_tick'],0);self.assertEqual(s['last_exit_tick'],T+5000)

    def test_late_full_tick_after_exit_tick_keeps_entries_skips_exits(self):
        s,due,f=self.opened()
        z,e=b.advance(s,{'BTCUSDT':quote(due+5000,101,101.01)},{},f,due+5000,exits_only=True)
        self.assertEqual([x['kind'] for x in e],['CLOSE'])
        # full tick captured earlier (now < last_exit_tick) but newer than last entry tick: entries still evaluated
        nxt=(due//b.STEP+1)*b.STEP
        z2,e2=b.advance(dict(z,last_exit_tick=nxt+60000),{'ETHUSDT':quote(nxt+5000)},{'ETHUSDT':signal(nxt,1)},{'ETHUSDT':nxt+9*3600000},nxt+5000,symbols=('BTCUSDT','ETHUSDT'))
        # Dot #180 MAJOR 1: no retroactive fill behind the exit watermark; signal consumed + counted
        self.assertEqual(e2,[]);self.assertNotIn('ETHUSDT',z2['positions']);self.assertEqual(z2['last_exit_tick'],nxt+60000)
        self.assertEqual(z2['rejected'].get('stale_full_tick'),1);self.assertEqual(z2['last_signal']['ETHUSDT'],nxt);self.assertEqual(z2['last_tick'],nxt+5000)

    def test_stale_exit_tick_ignored(self):
        s,due,f=self.opened()
        z,_=b.advance(s,{},{},{},due+9000,exits_only=True)
        z2,e=b.advance(z,{'BTCUSDT':quote(due+5000,101,101.01)},{},f,due+5000,exits_only=True)
        self.assertEqual(e,[]);self.assertEqual(z2,z)


class DotPR179Tests(unittest.IsolatedAsyncioTestCase):
    """Dot DOT-20261226-0953-PR179."""
    def test_close_without_same_tick_funding_is_quarantined_pre_and_full(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        s=observed_until(s,now+b.HOLD,f);due=now+b.HOLD
        # pre-tick: funding timeout -> no quote -> no close
        s1,e1=b.advance(s,{},{},{},due+100);self.assertEqual(e1,[])
        # full tick: quote after due, funding timeout again -> close but NOT cost-complete
        s2,e2=b.advance(s1,{'BTCUSDT':quote(due+150,101,101.01)},{},{},due+200)
        self.assertEqual(e2[0]['reason'],'TIME_EXIT');self.assertFalse(e2[0]['cost_complete'])
        self.assertFalse(e2[0]['funding_verified_at_close']);self.assertIsNone(e2[0]['net_pnl'])
        self.assertEqual(s2['eligible_trades'],0);self.assertEqual(s2['incomplete_cost_trades'],1)
        self.assertTrue(b.account_provisional(s2))

    def test_close_with_same_tick_funding_is_eligible(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        s=observed_until(s,now+b.HOLD,f);due=now+b.HOLD
        z,e=b.advance(s,{'BTCUSDT':quote(due+150,101,101.01)},{},f,due+200)
        self.assertTrue(e[0]['cost_complete']);self.assertTrue(e[0]['funding_verified_at_close']);self.assertEqual(z['eligible_trades'],1)

    async def test_held_tick_funding_requests_run_concurrently(self):
        import asyncio
        from unittest.mock import patch
        started=[];release=asyncio.Event()
        inst=dict(ct=100.,lot=1.,min=1.)
        async def fake_get(client,path,params):
            if path.endswith('funding-rate'):
                started.append(params['instId'])
                if len(started)==2: release.set()
                await asyncio.wait_for(release.wait(),timeout=1)  # sequential code would time out here
                return [dict(instId=params['instId'],ts=str(T),fundingTime=str(T+3600000),nextFundingTime='')]
            return [dict(instId=i,ts=str(T),bidPx='1',askPx='1.0001',bidSz='5',askSz='5') for i in ('XRP-USDT-SWAP','BTC-USDT-SWAP')]
        with patch.object(b,'okx_get',fake_get),patch.object(b.time,'time',return_value=T/1000):
            q,fund,now=await b.held_tick(None,{'XRPUSDT':('XRP-USDT-SWAP',inst),'BTCUSDT':('BTC-USDT-SWAP',inst)})
        self.assertEqual(set(q),{'XRPUSDT','BTCUSDT'});self.assertEqual(len(started),2)


class DotPR179R2ContractTests(unittest.IsolatedAsyncioTestCase):
    """Dot DOT-20261226-1000-PR179-R2 contract for the independent exit loop."""
    INST=dict(ct=100.,lot=1.,min=1.)

    def opened(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        return observed_until(s,now+b.HOLD,f),now+b.HOLD,f

    async def test_funding_hang_is_bounded_and_does_not_delay_other_pair(self):
        import asyncio
        from unittest.mock import patch
        async def fake_get(client,path,params):
            if path.endswith('funding-rate'):
                if params['instId']=='XRP-USDT-SWAP': await asyncio.Event().wait()  # hangs forever
                return [dict(instId=params['instId'],ts=str(T),fundingTime=str(T+3600000),nextFundingTime='')]
            return [dict(instId=i,ts=str(T),bidPx='1',askPx='1.0001',bidSz='5',askSz='5') for i in ('XRP-USDT-SWAP','BTC-USDT-SWAP')]
        legs={'XRPUSDT':('XRP-USDT-SWAP',self.INST),'BTCUSDT':('BTC-USDT-SWAP',self.INST)}
        loop=asyncio.get_running_loop();t0=loop.time()
        with patch.object(b,'okx_get',fake_get),patch.object(b,'FUNDING_WAIT',.05),patch.object(b.time,'time',return_value=T/1000):
            q,fund,now=await b.held_tick(None,legs)
        self.assertLess(loop.time()-t0,.5)
        self.assertEqual(set(q),{'XRPUSDT','BTCUSDT'});self.assertEqual(set(fund),{'BTCUSDT'})

    async def test_exit_loop_keeps_cadence_while_entry_capture_hangs(self):
        import asyncio
        from unittest.mock import patch, AsyncMock
        commits=[];state={'positions':{'BTCUSDT':{}}}
        async def legs_of(st): return {'BTCUSDT':('BTC-USDT-SWAP',self.INST)}
        held=AsyncMock(return_value=({'BTCUSDT':'q'},{},T))
        hang=asyncio.Event()
        async def entry_capture(): await hang.wait()   # entry path stuck
        with patch.object(b,'held_tick',held),patch.object(b,'EXIT_PERIOD',.02):
            entry=asyncio.create_task(entry_capture())
            ex=asyncio.create_task(b.exit_loop({},'db',None,legs_of,read=lambda u:state,commit=lambda *a:(commits.append(a) or state)))
            t0=asyncio.get_running_loop().time()
            while len(commits)<3: await asyncio.sleep(.005)
            elapsed=asyncio.get_running_loop().time()-t0
            self.assertFalse(entry.done())
            await b.stop_task(ex);await b.stop_task(entry)
        self.assertTrue(all(c[5] is True for c in commits));self.assertLess(elapsed,.5)

    def test_two_competing_exit_transactions_one_close(self):
        s,due,f=self.opened()
        q={'BTCUSDT':quote(due+500,101,101.01)}
        z1,e1=b.advance(s,q,{},f,due+600,exits_only=True)
        z2,e2=b.advance(z1,q,{},f,due+700,exits_only=True)
        self.assertEqual(len(e1),1);self.assertEqual(e2,[]);self.assertEqual(z2['trades'],1)

    def test_old_quote_cannot_close_new_position_same_symbol(self):
        s,due,f=self.opened()
        z,_=b.advance(s,{'BTCUSDT':quote(due+500,101,101.01)},{},f,due+600,exits_only=True)
        nxt=(due//b.STEP+1)*b.STEP;t=nxt+5000
        z,e=b.advance(z,{'BTCUSDT':quote(t)},{'BTCUSDT':signal(nxt,1)},{'BTCUSDT':t+8*3600000},t)
        self.assertEqual(e[0]['kind'],'OPEN')
        # exit observation captured before P2 entry (quote at < entry_at) must not touch P2
        z2,e2=b.advance(z,{'BTCUSDT':quote(t-100,50,50.01)},{},{'BTCUSDT':t+8*3600000},t+100,exits_only=True)
        self.assertEqual(e2,[]);self.assertIn('BTCUSDT',z2['positions'])

    def test_stale_exit_observation_fills_nothing_at_commit(self):
        q={'BTCUSDT':quote(T)}
        self.assertEqual(b.exit_inputs_at_commit(q,T,T+b.STALE_EXIT_MS+1),{})
        self.assertEqual(b.exit_inputs_at_commit(q,T,T+1000),q)

    def test_late_full_tick_does_not_move_equity_backward(self):
        s,due,f=self.opened()
        z,_=b.advance(s,{'BTCUSDT':quote(due-1000,100,100.01)},{},f,due+9000,exits_only=True)
        z['equity']=12345.
        z2,_=b.advance(z,{'BTCUSDT':quote(due-2000,90,90.01)},{},f,due+8000)
        self.assertEqual(z2['equity'],12345.);self.assertEqual(z2['max_dd'],z['max_dd'])

    def test_quarantine_reason_counted(self):
        s,due,f=self.opened()
        z,e=b.advance(s,{'BTCUSDT':quote(due+500,101,101.01)},{},{},due+600,exits_only=True)
        self.assertEqual(e[0]['quarantine_reason'],'funding_unverified_at_close')
        self.assertEqual(z['quarantine_reasons'],{'funding_unverified_at_close':1})


class FundingIncidentTests(unittest.TestCase):
    """ChatGPT #180 8089257556: V3 PAPER, 14/14 closes funding_gap."""
    def setUp(self): b.FUNDING_DIAG.update(counts={},ts_age_ms_max=0,ts_age_ms_last=None,by_symbol={})

    def test_funding_reason_codes(self):
        row=lambda ts,ft='5000000',nxt='':dict(ts=str(ts),fundingTime=ft,nextFundingTime=nxt)
        now=1_000_000
        self.assertEqual(b.funding_reason(row(now-1000),now)[:2],(5000000,'ok'))
        self.assertEqual(b.funding_reason(row(now-b.MAX_QUOTE_AGE-1),now)[1],'ts_stale')
        self.assertEqual(b.funding_reason(row(now+1),now)[1],'ts_in_future')
        self.assertEqual(b.funding_reason(row(now,'5000000','4000000'),now)[1],'bad_next_funding_time')
        self.assertEqual(b.funding_reason({},now)[1],'unparseable')
        b.valid_funding(row(now-30000),now,'BTCUSDT')
        self.assertEqual(b.FUNDING_DIAG['counts'],{'ts_stale':1});self.assertEqual(b.FUNDING_DIAG['ts_age_ms_max'],30000)
        self.assertEqual(b.FUNDING_DIAG['by_symbol']['BTCUSDT']['last_reason'],'ts_stale')

    def reset_diag(self):
        for k in ('src_last','src_interval_ms','recv_minus_src_ms','fetch_rtt_ms','funding_gate_wait_ms','fetch_outcomes','cache_age_ms','diag_errors'):
            b.FUNDING_DIAG.pop(k,None)
        b.CAPTURE_DIAG.clear();b.CAPTURE_DIAG.update(v2=b._capture_leg(),v3=b._capture_leg())

    def test_source_cadence_and_fetch_diag(self):
        # Dot DOT-20261227-1000/-1100: raw source cadence / receive lag, status-only.
        self.reset_diag()
        row=lambda ts:dict(instId='XRP-USDT-SWAP',ts=str(ts),fundingTime='9000000',nextFundingTime='')
        for ts,now in ((1_000_000,1_001_000),(1_000_000,1_030_000),(1_060_000,1_061_000),(1_150_000,1_151_000)):
            b.valid_funding(row(ts),now,'XRPUSDT')
        d=b.FUNDING_DIAG['src_interval_ms']
        self.assertEqual((d['n'],d['max'],d['hist']),(2,90000,{'le60s':1,'le90s':1}))   # repeated ts not counted
        b.record_fetch(dict(gate_ms=5,rtt_ms=120.4,recv_wall_ms=1_070_000),row(1_060_000),'XRP-USDT-SWAP')
        b.record_fetch(dict(gate_ms=0,rtt_ms=80),None,'XRP-USDT-SWAP')
        b.record_fetch(dict(rtt_ms=10,recv_wall_ms=1_000_000),row(1_060_000),'BTC-USDT-SWAP')      # foreign identity
        b.record_fetch({},None,'XRP-USDT-SWAP',error='ReadTimeout')
        self.assertEqual(b.FUNDING_DIAG['fetch_rtt_ms']['n'],3)
        self.assertEqual(b.FUNDING_DIAG['recv_minus_src_ms']['n'],1)
        self.assertEqual(b.FUNDING_DIAG['recv_minus_src_ms']['last'],10000)
        self.assertEqual(b.FUNDING_DIAG['fetch_outcomes'],{'ok':1,'empty':1,'identity_mismatch':1,'error_ReadTimeout':1})
        self.assertNotIn('src_last',b.initial())

    def test_negative_receive_lag_is_not_masked(self):
        self.reset_diag()
        b.record_fetch(dict(rtt_ms=1,recv_wall_ms=1_000_000),dict(instId='X',ts='1_000_500'.replace('_',''),fundingTime='9'),'X')
        d=b.FUNDING_DIAG['recv_minus_src_ms']
        self.assertEqual((d['last'],d['min'],d['hist']),(-500,-500,{'neg':1}))

    def test_rejected_rows_do_not_enter_cadence(self):
        # Dot -1100 MAJOR 3: a future/garbage ts must not poison src_last; next valid sample is clean.
        self.reset_diag()
        row=lambda ts:dict(ts=str(ts),fundingTime='9000000',nextFundingTime='')
        now=1_000_000
        self.assertIsNone(b.valid_funding(row(now+86_400_000),now,'XRPUSDT'))          # ts_in_future
        self.assertIsNone(b.valid_funding(dict(ts='1e400',fundingTime='9000000'),now,'XRPUSDT'))   # unparseable
        self.assertIsNone(b.valid_funding(dict(ts=str(now),fundingTime='0'),now,'XRPUSDT'))        # bad_boundary
        self.assertNotIn('XRPUSDT',b.FUNDING_DIAG.get('src_last',{}))
        b.valid_funding(row(now-1000),now,'XRPUSDT');b.valid_funding(row(now+59_000),now+60_000,'XRPUSDT')
        self.assertEqual(b.FUNDING_DIAG['src_interval_ms']['hist'],{'le60s':1})
        self.assertIsNone(b.funding_src({'ts':float('inf')}))                        # OverflowError covered
        self.assertNotIn('diag_errors',b.FUNDING_DIAG)

    def test_diag_failure_never_breaks_tick(self):
        self.reset_diag()
        b.FUNDING_DIAG['src_interval_ms']='corrupt'
        b.FUNDING_DIAG['src_last']={'XRPUSDT':1}
        row=dict(ts='1000',fundingTime='9000000',nextFundingTime='')
        self.assertEqual(b.valid_funding(row,1500,'XRPUSDT'),9000000)
        self.assertEqual(b.FUNDING_DIAG['diag_errors'],1)
        self.reset_diag()

    def test_capture_diag_windows_bounded_unique_coverage(self):
        self.reset_diag()
        for w in range(20):
            b.capture_window('v2',w*300000,['XRPUSDT','BTCUSDT'])
            b.record_capture('v2','ok','XRPUSDT',w*300000,5,w*300000)
        win=19*300000
        b.record_capture('v2','http_429','BTCUSDT',win)
        b.record_capture('v2','ok','BTCUSDT',win,1)
        b.record_capture('v2','ok','BTCUSDT',win,1)      # retry in the same window: attempts grow, coverage not
        b.record_capture('v2','http_500','XRPUSDT',win)  # never downgrades an ok symbol
        sm=b.capture_summary('v2')['windows']
        self.assertEqual(len(sm),12)
        self.assertEqual((sm[str(win)]['expected'],sm[str(win)]['ok_unique'],sm[str(win)]['attempts']),(2,2,5))
        self.assertEqual(b.CAPTURE_DIAG['v2']['attempts']['http_429'],1)
        self.assertEqual(b.CAPTURE_DIAG['v2']['gate_wait_ms']['n'],22)

    def test_capture_window_absent_skipped_and_finalize(self):
        self.reset_diag()
        b.capture_window('v3',0,['AAAUSDT','BBBUSDT','CCCUSDT'],['BABYUSDT'])
        b.record_capture('v3','ok','AAAUSDT',0,0,0);b.record_capture('v3','http_400','BBBUSDT',0)
        b.capture_finalize('v3',0,{},{'AAAUSDT':{'side':1}},{})
        w=b.capture_summary('v3')['windows']['0']
        self.assertEqual(w['not_ok'],{'BBBUSDT':'http_400','CCCUSDT':'not_attempted','BABYUSDT':'absent_meta'})
        self.assertEqual((w['expected'],w['ok_unique']),(4,1))
        self.assertEqual(w['final'],{'signals':1,'side_signals':1,'missing_quote':['AAAUSDT'],'side_missing_funding':['AAAUSDT']})
        b.capture_window('v3',300000,['AAAUSDT'],skipped='binance_blocked')
        w=b.capture_summary('v3')['windows']['300000']
        self.assertEqual((w['skipped'],w['by_outcome']),('binance_blocked',{'binance_blocked':1}))
        self.assertEqual(b.capture_summary('v2')['windows'],{})   # legs are separate


class OkxTimingTests(unittest.IsolatedAsyncioTestCase):
    """Dot -1100 MAJOR 2: gate wait (lock+spacing) and HTTP RTT are measured separately (fake clock)."""
    async def run_case(self,gate_s,http_s):
        import asyncio
        from unittest.mock import patch
        clock=[1000.]
        async def fake_sleep(d): clock[0]+=max(0.,d)
        class Resp:
            status_code=200
            def raise_for_status(self): pass
            def json(self): return {'code':'0','data':[dict(instId='XRP-USDT-SWAP',ts='1000',fundingTime='9000000')]}
        class Client:
            async def get(self,url,params=None,timeout=None):
                clock[0]+=http_s; return Resp()
        for k in ('fetch_rtt_ms','funding_gate_wait_ms','fetch_outcomes','recv_minus_src_ms'): b.FUNDING_DIAG.pop(k,None)
        with patch.object(b.time,'monotonic',lambda:clock[0]),patch.object(b.asyncio,'sleep',fake_sleep),\
             patch.object(b.OKX_GATE,'next',clock[0]+gate_s),patch.object(b.OKX_GATE,'requests',0):
            await b.fetch_funding(Client(),'XRP-USDT-SWAP')
        return b.FUNDING_DIAG['funding_gate_wait_ms']['last'],b.FUNDING_DIAG['fetch_rtt_ms']['last']

    async def test_gate_and_rtt_are_distinguished(self):
        self.assertEqual(await self.run_case(1.5,0.05),(1500,50))
        self.assertEqual(await self.run_case(0.,1.55),(0,1550))
        self.assertEqual(b.FUNDING_DIAG['fetch_outcomes'],{'ok':1})

    def test_exit_loop_funding_keeps_trade_verified_while_entry_ticks_are_slow(self):
        # 60-pair entry capture takes long (no full ticks for 3 min); exit-only ticks every 5 s
        # carry valid funding -> last_funding_seen stays fresh, close is cost-complete.
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        t=now
        while t<now+b.HOLD:
            t+=5000;s,e=b.advance(s,{'BTCUSDT':quote(t)},{},f,t,exits_only=True)
        self.assertEqual(e[0]['kind'],'CLOSE');self.assertTrue(e[0]['cost_complete']);self.assertFalse(e[0]['funding_gap'])

    def test_full_ticks_only_with_70s_cycle_produce_gap(self):
        # Reproduces the incident mechanism: observations only every 70 s (> MAX_FUNDING_GAP).
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        t=now;e=[]
        while not e:
            t+=70000;s,e=b.advance(s,{'BTCUSDT':quote(t)},{},f,t)
        self.assertTrue(e[0]['funding_gap']);self.assertFalse(e[0]['cost_complete'])


class DotPR180Tests(unittest.TestCase):
    """Dot DOT-20261226-1005-PR180."""
    def opened(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        return observed_until(s,now+b.HOLD,f),now+b.HOLD,f

    def test_p1_closed_by_later_exit_then_older_full_tick_cannot_open_p2_same_symbol(self):
        s,due,f=self.opened()
        nxt=(due//b.STEP+1)*b.STEP
        z,e=b.advance(s,{'BTCUSDT':quote(nxt+60000,101,101.01)},{},f,nxt+60000,exits_only=True)
        self.assertEqual(e[0]['kind'],'CLOSE')
        z2,e2=b.advance(z,{'BTCUSDT':quote(nxt+5000)},{'BTCUSDT':signal(nxt,1)},f,nxt+5000)
        self.assertEqual(e2,[]);self.assertEqual(z2['positions'],{});self.assertEqual(z2['rejected'].get('stale_full_tick'),1)

    def test_exit_only_flat_equity_equals_cash(self):
        s,due,f=self.opened();s['equity']=10000.
        z,e=b.advance(s,{'BTCUSDT':quote(due+500,99,99.01)},{},f,due+600,exits_only=True)
        self.assertEqual(e[0]['kind'],'CLOSE');self.assertEqual(z['positions'],{})
        self.assertEqual(z['equity'],z['cash']);self.assertLess(z['cash'],10000.)

    def test_exit_only_incomplete_marks_equity_none(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000,'ETHUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now),'ETHUSDT':quote(now)},{'BTCUSDT':signal(T,1),'ETHUSDT':signal(T,1)},f,now)
        self.assertEqual(len(s['positions']),2)
        z,_=b.advance(s,{'BTCUSDT':quote(now+5000)},{},f,now+5000,exits_only=True)
        self.assertIsNone(z['equity'])


class DotPR180R2Tests(unittest.TestCase):
    """Dot DOT-20261226-1030-PR180-R2."""
    def test_entry_quote_before_exit_watermark_rejected_same_bar(self):
        # P1 open on BTC; within next bar C: P2 signal (ETH) received C+2s, entry quote C+5s,
        # exit of P1 commits at C+10s, full tick commits at C+20s -> P2 must not fill at C+5s.
        now=T+5000;f={'BTCUSDT':now+8*3600000,'ETHUSDT':now+9*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now,symbols=('BTCUSDT','ETHUSDT'))
        s=observed_until(s,now+b.HOLD,f)
        C=((now+b.HOLD)//b.STEP+1)*b.STEP
        s,e=b.advance(s,{'BTCUSDT':quote(C+10000,101,101.01)},{},f,C+10000,symbols=('BTCUSDT','ETHUSDT'),exits_only=True)
        self.assertEqual(e[0]['kind'],'CLOSE')
        z,e2=b.advance(s,{'ETHUSDT':quote(C+5000)},{'ETHUSDT':signal(C,1)},f,C+20000,symbols=('BTCUSDT','ETHUSDT'))
        self.assertEqual(e2,[]);self.assertEqual(z['rejected'].get('quote_before_watermark'),1)
        # fresh re-observed quote after the watermark fills
        z,e3=b.advance(s,{'ETHUSDT':quote(C+15000)},{'ETHUSDT':signal(C,1)},f,C+20000,symbols=('BTCUSDT','ETHUSDT'))
        self.assertEqual(e3[0]['kind'],'OPEN')

    def test_commit_time_quote_age_uses_quote_timestamp(self):
        q={'BTCUSDT':quote(T)}
        # 24 s old quote + 4 s DB wait = 28 s at commit -> dropped (both paths)
        self.assertEqual(b.inputs_at_commit(q,T+24000,T+28000,exits_only=True),{})
        self.assertEqual(b.inputs_at_commit(q,T+24000,T+28000),{})
        self.assertEqual(b.inputs_at_commit(q,T+1000,T+2000),q)
        self.assertEqual(b.inputs_at_commit({'X':{'time':'bad'}},T,T),{})


class DotPR180R3Tests(unittest.TestCase):
    """Dot DOT-20261226-1100-PR180-R3: entry window binds decision AND fill time."""
    def test_fill_after_window_rejected_decision_inside(self):
        now=T+74000;f={'BTCUSDT':now+8*3600000}
        s,e=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now,fill_at=T+77000)
        self.assertEqual(e,[]);self.assertEqual(s['rejected'].get('fill_outside_entry_window'),1)
        s,e=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now,fill_at=T+75000)
        self.assertEqual(e[0]['kind'],'OPEN');self.assertEqual(e[0]['filled_at'],T+75000);self.assertEqual(e[0]['entry_at'],now)

    def test_funding_buffer_uses_fill_time(self):
        now=T+5000;fill=T+60000
        f={'BTCUSDT':fill+b.HOLD+120000}   # inside buffer at fill time, outside at decision time
        s,e=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now,fill_at=fill)
        self.assertEqual(e,[]);self.assertEqual(s['rejected'].get('funding_window'),1)


class DotPR183Tests(unittest.TestCase):
    """Dot DOT-20261226-1200-PR183."""
    def test_quote_before_fill_cannot_close_and_exit_due_from_fill(self):
        now=T+5000;fill=T+9000;f={'BTCUSDT':now+8*3600000}
        s,e=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now,fill_at=fill)
        p=s['positions']['BTCUSDT'];self.assertEqual(p['filled_at'],fill);self.assertEqual(p['exit_due'],fill+b.HOLD)
        # pending quote from C+7s (before fill C+9s) showing a >1 % loss: must not close
        z,e2=b.advance(s,{'BTCUSDT':quote(T+7000,98.5,98.51)},{},f,T+10000,exits_only=True)
        self.assertEqual(e2,[]);self.assertIn('BTCUSDT',z['positions'])
        z,e3=b.advance(s,{'BTCUSDT':quote(T+9500,98.5,98.51)},{},f,T+10000,exits_only=True)
        self.assertEqual(e3[0]['reason'],'STOP_OBSERVED')

    def test_legacy_position_without_filled_at_uses_entry_at(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        del s['positions']['BTCUSDT']['filled_at']
        z,e=b.advance(s,{'BTCUSDT':quote(now,98.5,98.51)},{},f,now+5000,exits_only=True)
        self.assertEqual(e,[])

    def test_publish_state_ignores_older_revision(self):
        rt={'state':None}
        b.publish_state(rt,{'rev':5,'positions':{}},status='RUNNING')
        b.publish_state(rt,{'rev':4,'positions':{'BTCUSDT':{}}},verified_at=1)   # late older commit (entry thread A)
        self.assertEqual(rt['state'],{'rev':5,'positions':{}});self.assertEqual(rt['verified_at'],1);self.assertEqual(rt['status'],'RUNNING')
        b.publish_state(rt,{'rev':6,'positions':{'X':{}}});self.assertEqual(rt['state']['rev'],6)


class FundingSourceContinuityTests(unittest.TestCase):
    """Dot DOT-20261226-1630-V4-CAPACITY-R2: continuity on SOURCE time."""
    def opened(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},b.Funding(f,src={'BTCUSDT':now}),now)
        return s,now,f

    def test_cache_hit_does_not_renew_and_70s_source_gap_detected(self):
        s,now,f=self.opened()
        s,_=b.advance(s,{'BTCUSDT':quote(now+10000)},{},b.Funding(f,src={'BTCUSDT':now}),now+10000,exits_only=True)   # cache hit, same src
        self.assertEqual(s['positions']['BTCUSDT']['last_funding_seen'],now)
        s,_=b.advance(s,{'BTCUSDT':quote(now+70000)},{},b.Funding(f,src={'BTCUSDT':now+70000}),now+70000,exits_only=True)
        self.assertTrue(s['positions']['BTCUSDT']['funding_gap'])

    def test_repeated_source_ts_cannot_fake_continuity(self):
        s,now,f=self.opened()
        for t in range(now+5000,now+70000,5000):
            s,_=b.advance(s,{'BTCUSDT':quote(t)},{},b.Funding(f,src={'BTCUSDT':now}),t,exits_only=True)
        self.assertTrue(s['positions']['BTCUSDT']['funding_gap'])

    def test_fresh_sources_keep_continuity(self):
        s,now,f=self.opened()
        for t in range(now+5000,now+120000,5000):
            s,_=b.advance(s,{'BTCUSDT':quote(t)},{},b.Funding(f,src={'BTCUSDT':t-1000}),t,exits_only=True)
        self.assertFalse(s['positions']['BTCUSDT'].get('funding_gap',False))

    def test_funding_at_commit_drops_stale_source(self):
        f=b.Funding({'A':1,'B':2},src={'A':T,'B':T-b.MAX_QUOTE_AGE-1})
        out=b.funding_at_commit(f,T+1000)
        self.assertEqual(dict(out),{'A':1});self.assertEqual(out.src,{'A':T})
        self.assertEqual(b.funding_at_commit({'X':1},T),{'X':1})


class FundingEntrySourceInitTests(unittest.TestCase):
    """Dot DOT-20261227-0900-V4-FUNDING-DIAG MAJOR: continuity initialised at the entry SOURCE ts."""
    def open_with(self,src):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,ev=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},b.Funding(f,src=src),now)
        return s,ev,now,f

    def test_stale_but_valid_entry_then_46s_source_detects_70s_gap(self):
        s,_,now,f=self.open_with({'BTCUSDT':T+5000-24000})
        self.assertEqual(s['positions']['BTCUSDT']['last_funding_seen'],now-24000)
        s,_=b.advance(s,{'BTCUSDT':quote(now+46000)},{},b.Funding(f,src={'BTCUSDT':now+46000}),now+46000,exits_only=True)
        self.assertTrue(s['positions']['BTCUSDT']['funding_gap'])

    def test_stale_but_valid_entry_then_continuous_series_stays_clean(self):
        s,_,now,f=self.open_with({'BTCUSDT':T+5000-24000})
        for t in (now+30000,now+80000,now+130000):
            s,_=b.advance(s,{'BTCUSDT':quote(t)},{},b.Funding(f,src={'BTCUSDT':t-5000}),t,exits_only=True)
        self.assertFalse(s['positions']['BTCUSDT'].get('funding_gap'))
        self.assertEqual(s['positions']['BTCUSDT']['last_funding_seen'],now+125000)

    def test_missing_source_ts_fails_closed(self):
        s,_,now,f=self.open_with({})
        self.assertEqual(s['positions'],{})
        self.assertEqual(s['rejected'].get('funding_source_unknown'),1)

    def test_future_source_ts_fails_closed(self):
        s,_,now,f=self.open_with({'BTCUSDT':T+5000+1})
        self.assertEqual(s['positions'],{})

    def test_open_event_carries_source_ts(self):
        now_src=T+5000-3000
        s,ev,now,f=self.open_with({'BTCUSDT':now_src})
        o=[e for e in ev if e['kind']=='OPEN'][0]
        self.assertEqual(o['last_funding_seen'],now_src)

    def test_plain_dict_legacy_keeps_tick_time(self):
        now=T+5000;f={'BTCUSDT':now+8*3600000}
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T,1)},f,now)
        self.assertEqual(s['positions']['BTCUSDT']['last_funding_seen'],now)
