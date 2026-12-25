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
        late=now+b.HOLD;closed,events=b.advance(s,{'BTCUSDT':quote(late,101,101.01)}, {},f,late)
        self.assertEqual(len(events),1);self.assertEqual(closed['trades'],1);self.assertEqual(closed['eligible_trades'],1)
        self.assertGreater(events[0]['net_pnl'],0);self.assertEqual(closed['cash'],10000+events[0]['net_pnl'])
        self.assertEqual(closed['positions'],{})

    def test_short_fee_inclusive_loss_flat_price(self):
        now=T+5000;q,g,f=self.data(now,-1);s,_=b.advance(b.initial(),q,g,f,now)
        late=now+b.HOLD;z,events=b.advance(s,{'BTCUSDT':quote(late)}, {},f,late)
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

if __name__=='__main__':unittest.main()

class DashboardTests(unittest.TestCase):
    def test_dashboard_card_once(self):
        html = '<body><div class="card muted" id="health"></div></body>'
        rendered = b.enhance(html)
        self.assertIn('id="spotLedForward"', rendered)
        self.assertIn('/spot-led-forward/status', rendered)
        self.assertEqual(b.enhance(rendered), rendered)
