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


def signal(t,side=1):return dict(close=t,side=side)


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
        self.assertTrue(z['halted']);self.assertEqual(z['incomplete_cost_trades'],1);self.assertEqual(z['eligible_trades'],0)
        self.assertEqual(z['net_pnl'],0);self.assertIsNone(events[0]['net_pnl']);self.assertFalse(events[0]['cost_complete'])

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
                self.assertTrue(z['halted'])
                self.assertEqual(z['eligible_trades'],0)
    def test_missing_funding_quarantines_even_before_old_boundary(self):
        now=T+5000
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T)},{'BTCUSDT':now+8*3600000},now)
        t=now+20000
        z,e=b.advance(s,{}, {},{},t)
        self.assertTrue(z['halted'])
        self.assertTrue(z['positions']['BTCUSDT']['funding_uncertain'])
        z,e=b.advance(z,{'BTCUSDT':quote(t+20000)}, {},{'BTCUSDT':now+8*3600000},t+20000)
        self.assertIsNone(e[0]['net_pnl'])
    def test_gap_quarantines_even_if_funding_endpoint_recovers(self):
        now=T+5000
        s,_=b.advance(b.initial(),{'BTCUSDT':quote(now)},{'BTCUSDT':signal(T)},{'BTCUSDT':now+8*3600000},now)
        t=now+b.MAX_FUNDING_GAP+1
        z,e=b.advance(s,{'BTCUSDT':quote(t)}, {},{'BTCUSDT':now+8*3600000},t)
        self.assertTrue(z['halted']);self.assertIsNone(e[0]['net_pnl'])
    def test_funding_source_time(self):
        now=T+5000
        self.assertEqual(b.valid_funding({'time':now,'nextFundingTime':now+100000},now),now+100000)
        for data in ({'time':now-b.MAX_QUOTE_AGE-1,'nextFundingTime':now+100000},{'time':now+1,'nextFundingTime':now+100000},{'nextFundingTime':now+100000}):
            self.assertIsNone(b.valid_funding(data,now))


class RateGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_guard_honors_long_ban_and_stops_queued_calls(self):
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
                with patch('market_data.market',gate):
                    with self.assertRaises((httpx.HTTPStatusError,RuntimeError)):
                        await b.capture(client)
                    await asyncio.sleep(.01)
                    self.assertEqual(client.calls,1)
                    self.assertGreater(gate.blocked['binance']-time.time(),7100)
                    with self.assertRaises(RuntimeError): await b.capture(client)
                    self.assertEqual(client.calls,1)

    async def test_worker_restores_persisted_ban_before_network(self):
        import asyncio, time, httpx
        from unittest.mock import patch, AsyncMock, Mock
        from market_data import MarketData
        gate=MarketData();deadline=time.time()+1800
        class Client:
            async def __aenter__(self): return self
            async def __aexit__(self,*args): return False
        persist=Mock();capture=AsyncMock()
        async def stop_sleep(delay):
            self.assertGreater(delay,1700)
            raise asyncio.CancelledError
        rt={}
        with patch('market_data.market',gate),patch.object(httpx,'AsyncClient',return_value=Client()),patch.object(b,'init_db'),patch.object(b,'read_cooldown',return_value=deadline),patch.object(b,'persist_cooldown',persist),patch.object(b,'capture',capture),patch.object(asyncio,'sleep',side_effect=stop_sleep):
            with self.assertRaises(asyncio.CancelledError):
                await b.worker(rt,'not-a-real-db')
        capture.assert_not_awaited()
        self.assertGreaterEqual(persist.call_count,1)
        self.assertTrue(all(call.args==('not-a-real-db',deadline) for call in persist.call_args_list))
        self.assertEqual(rt['status'],'WAIT_API_COOLDOWN')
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


if __name__=='__main__':unittest.main()
