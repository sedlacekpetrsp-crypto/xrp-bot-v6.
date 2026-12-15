import asyncio
import os
import unittest
from unittest.mock import patch

import httpx

import lh_whale_multi as m

T0 = 300000  # candle close stamp


def sig(side, stop):
    return dict(candle=T0, signal=side, base_signal=True, data_status='available', futures_provider='binance', stop=stop)


def q(price, t=T0+10):
    return dict(price=price, time=t)


class Tests(unittest.TestCase):
    def fresh(self):
        s = m.initial(); s['activated_at'] = 1
        return s

    def test_same_risk_and_target_as_lh_whale_with_project_costs(self):
        for side, stop in (('LONG', 98.), ('SHORT', 102.)):
            s = m.advance(self.fresh(), {'BTCUSDT': q(100)}, {'BTCUSDT': sig(side, stop)}, T0+10)
            p = s['positions']['BTCUSDT']
            loss = -m.net(p, p['stop_loss'])[0]
            self.assertLessEqual(loss, 50.000001)
            self.assertAlmostEqual(m.net(p, p['take_profit'])[0]/loss, 2.5)
            self.assertEqual(m.FEE, .00095)

    def test_several_symbols_trade_in_parallel_with_limits(self):
        syms = list(m.SYMBOLS[:8])
        s = m.advance(self.fresh(), {k: q(100) for k in syms}, {k: sig('LONG', 99.) for k in syms}, T0+10)
        self.assertEqual(len(s['positions']), m.MAX_SAME_SIDE)  # same-direction cap (correlation)
        self.assertEqual(s['funnel'][syms[3]]['skipped'].get('max_same_side'), 1)
        mixed = {k: sig('LONG', 99.) if i % 2 == 0 else sig('SHORT', 101.) for i, k in enumerate(syms)}
        s2 = m.advance(self.fresh(), {k: q(100) for k in syms}, mixed, T0+10)
        self.assertEqual(len(s2['positions']), m.MAX_OPEN)
        notional = sum(p['entry_price']*p['qty'] for p in s2['positions'].values())
        self.assertLessEqual(notional, s2['balance']+1e-6)

    def test_no_filter_relaxed_wait_and_unconfirmed_do_not_trade(self):
        a = dict(candle=T0, signal='WAIT', base_signal=True, data_status='available')
        s = m.advance(self.fresh(), {'ETHUSDT': q(100)}, {'ETHUSDT': a}, T0+10)
        self.assertEqual(s['positions'], {})
        f = s['funnel']['ETHUSDT']
        self.assertEqual((f['candles'], f['base_signals'], f['confirmed'], f['entries']), (1, 1, 0, 0))
        self.assertEqual(f['skipped'], {'futures_not_3of3': 1})

    def test_duplicate_late_and_stale_quote(self):
        s = m.advance(self.fresh(), {'SOLUSDT': q(100)}, {'SOLUSDT': sig('LONG', 98.)}, T0+10)
        s = m.advance(s, {'SOLUSDT': q(98, T0+20)}, {}, T0+20)  # stop hit
        self.assertEqual(s['count'], 1); s['cooldown'] = {}
        s = m.advance(s, {'SOLUSDT': q(100, T0+30)}, {'SOLUSDT': sig('LONG', 98.)}, T0+30)
        self.assertEqual(s['positions'], {})  # same candle not traded twice
        late = dict(sig('LONG', 98.), candle=T0+STEP)
        s = m.advance(s, {'SOLUSDT': q(100, T0+STEP+200000)}, {'SOLUSDT': late}, T0+STEP+200000)
        self.assertEqual(s['funnel']['SOLUSDT']['skipped'].get('late'), 1)
        s = m.advance(self.fresh(), {'BNBUSDT': q(100, T0-60000)}, {'BNBUSDT': sig('LONG', 98.)}, T0+10)
        self.assertEqual(s['funnel']['BNBUSDT']['skipped'].get('no_quote'), 1)

    def test_take_profit_closes_and_books_fees(self):
        s = m.advance(self.fresh(), {'ETHUSDT': q(100)}, {'ETHUSDT': sig('SHORT', 102.)}, T0+10)
        tp = s['positions']['ETHUSDT']['take_profit']
        s = m.advance(s, {'ETHUSDT': q(tp-0.01, T0+20)}, {}, T0+20)
        t = s['trades'][0]
        self.assertEqual((t['reason'], t['symbol'], s['wins']), ('TAKE PROFIT', 'ETHUSDT', 1))
        self.assertGreater(t['fees'], 0)
        self.assertAlmostEqual(s['balance'], 10000+t['pnl'])

    def test_universe_fixed_30_and_slippage_tiers(self):
        self.assertEqual(len(m.SYMBOLS), 30); self.assertEqual(len(set(m.SYMBOLS)), 30)
        self.assertTrue(all(x.endswith('USDT') for x in m.SYMBOLS))
        self.assertEqual((m.SLIPS['BTCUSDT'], m.SLIPS['UNIUSDT'], m.SLIPS['CKBUSDT']), (.0002, .0005, .0010))
        a = m.advance(self.fresh(), {'CKBUSDT': q(100)}, {'CKBUSDT': sig('LONG', 98.)}, T0+10)['positions']['CKBUSDT']
        self.assertAlmostEqual(a['entry_price'], 100*1.001)
        loss = -m.net(a, a['stop_loss'])[0]
        self.assertAlmostEqual(m.net(a, a['take_profit'])[0]/loss, 2.5)

    def test_disabled_by_default_registers_only_status(self):
        class App:
            def __init__(self): self.routes, self.events = [], []
            def get(self, path):
                self.routes.append(path); return lambda f: f
            def on_event(self, e):
                self.events.append(e); return lambda f: f
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('LH_WHALE_MULTI_ENABLED', None)
            app = App(); m.install(app, None)
        self.assertEqual((app.routes, app.events), (['/lh-whale-multi/status'], []))

    def test_futures_fetched_only_for_candidate_and_okx_instrument_per_symbol(self):
        calls = []

        def handler(req):
            calls.append(str(req.url))
            return httpx.Response(200, json=[])

        class Core:
            async def get_klines(self, sym, interval, limit):
                return []
        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
                with self.assertRaises(ValueError):  # missing candles -> fail closed, no futures call
                    await m.analyze_symbol(Core(), c, 'ETHUSDT')
        asyncio.run(run())
        self.assertEqual(calls, [])

        seen = []

        def okx(req):
            seen.append(req.url.params.get('instId'))
            return httpx.Response(200, json=dict(code='1'))
        async def run2():
            async with httpx.AsyncClient(transport=httpx.MockTransport(okx)) as c:
                with self.assertRaises(ValueError):
                    await m._okx_stats(c, 'DOGEUSDT', T0)
        asyncio.run(run2())
        self.assertIn('DOGE-USDT-SWAP', seen)


class FundingTests(unittest.TestCase):
    def test_funding_charged_per_crossed_settlement_never_credited(self):
        H8 = m.FUNDING_STEP
        for side, stop in (('LONG', 98.), ('SHORT', 102.)):
            s = m.initial(); s['activated_at'] = 1
            t0 = 3*H8+T0
            a = dict(candle=t0-10, signal=side, base_signal=True, data_status='available', futures_provider='binance', stop=stop)
            s = m.advance(s, {'BTCUSDT': q(100, t0)}, {'BTCUSDT': a}, t0)
            p = s['positions']['BTCUSDT']
            notional = p['entry_price']*p['qty']
            self.assertEqual(m.funding(p, t0+H8//2), 0.)          # no settlement crossed
            self.assertAlmostEqual(m.funding(p, 4*H8), notional*m.FUNDING_RATE)
            self.assertAlmostEqual(m.funding(p, 6*H8+1), 3*notional*m.FUNDING_RATE)
            base = m.net(p, 100.)[0]
            self.assertAlmostEqual(base-m.net(p, 100., 4*H8)[0], notional*m.FUNDING_RATE)  # cost for both sides
            s = m.advance(s, {'BTCUSDT': q(stop, 4*H8+5)}, {}, 4*H8+5)  # stop after one settlement
            t = s['trades'][0]
            self.assertAlmostEqual(t['funding'], notional*m.FUNDING_RATE)
            self.assertAlmostEqual(s['balance'], m.START+t['pnl'])

    def test_legacy_position_without_open_time_has_no_funding(self):
        p = dict(entry_price=100., qty=1., direction=1)
        self.assertEqual(m.funding(p, 10*m.FUNDING_STEP), 0.)


STEP = m.STEP5

if __name__ == '__main__':
    unittest.main()
