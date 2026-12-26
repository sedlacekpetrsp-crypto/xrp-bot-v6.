import unittest
from decimal import Decimal
from research import spot_led_okx_source as s

T=1_800_000_000_000
class SourceTests(unittest.TestCase):
    def setUp(self):
        self.meta=dict(instId='XRP-USDT-SWAP',state='live',ctType='linear',settleCcy='USDT',ctValCcy='XRP',instType='SWAP',ctVal='100',lotSz='1',minSz='1')
        self.inst=s.instrument('XRP',self.meta)
    def test_instrument_currency_mismatch(self):
        with self.assertRaises(ValueError):s.instrument('XRP',dict(self.meta,ctValCcy='USDT'))
    def test_contract_units_and_lot(self):
        q=s.quote(self.inst,dict(instId=self.inst.inst_id,ts=T,bidPx='1.0',askPx='1.01',bidSz='3',askSz='2'),T)
        self.assertEqual(q['bid_base_qty'],300)
        self.assertEqual(s.round_size(self.inst,250,q['ask_base_qty']),200)
        self.assertEqual(s.round_size(self.inst,99,500),0)
    def test_quote_rejects_stale_future_cross(self):
        q=dict(instId=self.inst.inst_id,ts=T,bidPx='1',askPx='1.01',bidSz='3',askSz='2')
        for change in (dict(ts=T-25001),dict(ts=T+1),dict(bidPx='1.03'),dict(askSz='0')):
            with self.subTest(change=change),self.assertRaises(ValueError):s.quote(self.inst,dict(q,**change),T)
    def test_funding_earliest_not_next(self):
        f=s.funding(self.inst,dict(instId=self.inst.inst_id,ts=T,fundingTime=T+50000,nextFundingTime=T+28800000),T)
        self.assertEqual(f['boundary'],T+50000)
        self.assertFalse(s.entry_funding_safe(f,T))
    def test_funding_past_does_not_skip(self):
        f=s.funding(self.inst,dict(instId=self.inst.inst_id,ts=T,fundingTime=T-1,nextFundingTime=T+28800000),T)
        self.assertFalse(s.entry_funding_safe(f,T))
    def test_funding_stale_or_ambiguous(self):
        f=dict(instId=self.inst.inst_id,ts=T,fundingTime=T+2000000,nextFundingTime=T+28800000)
        for change in (dict(ts=T-25001),dict(nextFundingTime=T)):
            with self.assertRaises(ValueError):s.funding(self.inst,dict(f,**change),T)
    def row(self,t,c,confirm='1'):return [t,c,c,c,c,10,10,10,confirm]
    def bn(self,t,c,buy):return [t,c,c,c,c,100,t+s.STEP-1,0,1,buy,0,0]
    def test_cross_venue_final_bars(self):
        spot=[self.bn(T-2*s.STEP,100,70),self.bn(T-s.STEP,'100.3',70),self.bn(T,900,70)]
        swap=[self.row(T-2*s.STEP,100),self.row(T-s.STEP,'100.05'),self.row(T,12,'0')]
        r=s.signal(spot,swap,T+5000)
        self.assertEqual(r['side'],1);self.assertEqual(r['swap_venue'],'OKX')
        self.assertEqual(r,s.signal(spot[:-1],swap[:-1],T+5000))
        self.assertIsNone(s.signal(spot,swap,T+80000))
    def test_unconfirmed_or_missing_prior(self):
        a=self.row(T-2*s.STEP,100);b=self.row(T-s.STEP,100,'0')
        with self.assertRaises(ValueError):s.okx_closes([a,b],T)
    def test_duplicate_bar(self):
        a=self.row(T-2*s.STEP,100);b=self.row(T-s.STEP,100)
        with self.assertRaises(ValueError):s.okx_closes([a,b,b],T)
    def test_no_trade_with_rounded_min(self):
        self.assertEqual(s.round_size(self.inst,Decimal('50'),Decimal('100')),0)
if __name__=='__main__':unittest.main()
