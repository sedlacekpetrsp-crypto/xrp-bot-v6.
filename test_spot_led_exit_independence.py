"""PAPER regression: retrying entry capture must not interrupt funding/exit observations."""
import asyncio
import unittest
from contextlib import ExitStack
from unittest.mock import patch
import httpx
from research import spot_led_forward as v2, spot_led_forward_v3 as v3
from market_data import MarketData

T=1_800_000_000_000
K='BTCUSDT'
META=dict(ct=1.,lot=1.,min=1.)


def quote(t):
    return dict(time=t,bidPrice=100,askPrice=100.01,bidQty=100,askQty=100)


class FundingContinuity(unittest.IsolatedAsyncioTestCase):
    async def verify_worker(self, mod):
        start=T+5000; due=start+v2.HOLD
        boundary=start+8*3600000
        s=mod.initial()
        if mod is v3: s.update(universe=[K],universe_meta={K:dict(inst='BTC-USDT-SWAP',**META)})
        s,_=mod.advance(s,{K:quote(start)},{K:dict(close=T,side=1,received_at=T+2000,spot_return=.003,perp_return=.0005,taker_buy_share=.7)},{K:boundary},start)
        for now in range(start+20000,due-10000,20000):
            s,_=mod.advance(s,{K:quote(now)},{},{K:boundary},now)
        first=asyncio.Event(); retrying=asyncio.Event(); closed=asyncio.Event(); wait_forever=asyncio.Event()
        clients=[]; exit_clients=[]; entry_clients=[]; events=[]; clock=[due-10000,due]
        real_sleep=asyncio.sleep; loop=asyncio.get_running_loop()
        class Client:
            async def __aenter__(self): clients.append(self); return self
            async def __aexit__(self,*args): return False
        async def capture(client,*args,**kwargs):
            entry_clients.append(client)
            await first.wait()
            raise RuntimeError('simulated entry capture failure')
        async def held(client,legs):
            exit_clients.append(client)
            if not first.is_set(): return {K:quote(clock[0])},{K:boundary},clock[0]
            await retrying.wait()
            return {K:quote(clock[1])},{K:boundary},clock[1]
        async def sleep(delay):
            if delay==20:
                retrying.set()
                await wait_forever.wait()
            else: await real_sleep(0)
        def commit(url,q,sig,f,now,exits_only=False):
            nonlocal s
            if exits_only:
                s,e=mod.advance(s,q,sig,f,now,exits_only=True)
                events.extend(e)
                loop.call_soon_threadsafe(first.set)
                if any(x['kind']=='CLOSE' for x in e): loop.call_soon_threadsafe(closed.set)
            else:
                # Simulate the real worker error commit between the two exit observations.
                # Wall clock is mapped to the fixture timeline; no data can create a fill.
                s,e=mod.advance(s,q,sig,f,due-5000)
                events.extend(e)
            return s
        async def instruments(client): return {K:META}
        async def legs(st): return {K:('BTC-USDT-SWAP',META)}
        async def meta(client,u,m): return m
        async def cooldown(url): return 0
        with ExitStack() as st:
            for obj,name,val in [(httpx,'AsyncClient',lambda **kw:Client()),(asyncio,'sleep',sleep),
                                 (v2,'held_tick',held),(v2,'init_db',lambda u:None),(v2,'read_cooldown',lambda u:0.),
                                 (v2,'persist_cooldown',lambda *a:None),(v2,'instruments',instruments),
                                 (mod,'read_state',lambda u:s),(mod,'commit_tick',commit),(mod,'capture',capture)]:
                st.enter_context(patch.object(obj,name,val))
            st.enter_context(patch('market_data.market',MarketData()))
            if mod is v3:
                for name,val in [('init_db',lambda u:None),('refresh_meta',meta),('legs_from_state',legs),('persist_spot_cooldown',cooldown),('sync_spot_cooldown',cooldown)]:
                    st.enter_context(patch.object(mod,name,val))
            task=asyncio.create_task(mod.worker({},'not-real-db'))
            try:
                await asyncio.wait_for(retrying.wait(),1)
                await asyncio.wait_for(closed.wait(),1)
                self.assertEqual(len(events),1)
                self.assertTrue(events[0]['cost_complete'])
                self.assertFalse(events[0]['funding_gap'])
                self.assertEqual(s['eligible_trades'],1)
                self.assertEqual(s['incomplete_cost_trades'],0)
                self.assertTrue(all(c is not entry_clients[0] for c in exit_clients))
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError): await task

    async def test_v2_exit_and_funding_survive_entry_retry(self): await self.verify_worker(v2)
    async def test_v3_exit_and_funding_survive_entry_retry(self): await self.verify_worker(v3)
