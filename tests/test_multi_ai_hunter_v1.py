import unittest
from unittest.mock import patch
from research import multi_ai_hunter as s
class Feed(unittest.TestCase):
    def test_fill(self):
        self.assertEqual(s.fill([[100,3],[200,1]],500,True),4)
        self.assertEqual(s.fill([[99,3],[98,1]],4,False),395)
        with self.assertRaises(ValueError): s.fill([[100,1]],500,True)
    def test_windows(self):
        t=36000
        rows=[[(t-i*900)*1000,0,0,0,0,0,(t-i*900+900)*1000-1,100,0,0,50] for i in range(25,0,-1)]
        rows[-1][7]=250;rows[-1][10]=200
        with patch.object(s,'get',return_value=rows),patch.object(s.time,'time',return_value=t+2),patch.object(s,'book') as mock:
            mock.return_value=({},t+.3,2)
            self.assertEqual(s.scan('BTCUSDT',t)[1]['status'],'SIGNAL')
            mock.return_value=({},t+2,2)
            self.assertEqual(s.scan('BTCUSDT',t)[1]['status'],'PREVIEW')
            rows.pop()
            with self.assertRaises(ValueError): s.scan('BTCUSDT',t)
import unittest
from research.multi_ai_hunter import evaluate
def sample():
    return dict(close=3600,symbol='BTCUSDT',buy=150,sell=50,history=[100]*24,spread_bp=2,
        ask=100,bid_exit=100,entry_ts=3630,exit_ts=7170,single_cost=0,team_cost=0,
        votes={k:dict(received=3629,allow=True) for k in ('chatgpt','grok','claude','dot')})
class Checks(unittest.TestCase):
    def test_flat(self): self.assertAlmostEqual(evaluate([sample()])['net_usdt']['rules'],-1.15)
    def test_late(self):
        r=sample();r['votes']['dot']['received']=3630
        self.assertEqual(evaluate([r])['trades'],dict(rules=1,single=1,team=0))
    def test_missing(self):
        r=sample();r['votes']={}
        self.assertEqual(evaluate([r])['incomplete'],1)
    def test_veto(self):
        r=sample();r['votes']['claude']['allow']=False;r['team_cost']=.1
        self.assertEqual(evaluate([r])['net_usdt']['team'],-.1)
    def test_duplicate(self):
        with self.assertRaises(ValueError): evaluate([sample()]*2)
    def test_time(self):
        with self.assertRaises(ValueError): evaluate([dict(sample(),entry_ts=3601)])
    def test_stress(self): self.assertAlmostEqual(evaluate([sample()],4)['net_usdt']['team'],-1.35)
    def test_low_volume(self): self.assertEqual(evaluate([dict(sample(),buy=55)])['trades']['rules'],0)

class Integration(unittest.TestCase):
    def test_dashboard(self):
        for page in ['<body></body>','<div class="card muted" id="health"></div></body>']:
            self.assertEqual(s.enhance(page).count('id="multiAiHunterV1"'),1)
    def test_startup(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        app=FastAPI()
        s.install(app)
        with patch.object(s,'archive',lambda:None),patch.object(s,'supervise',lambda:None),TestClient(app) as c:
            d=c.get('/multi-ai-hunter/status').json()
            self.assertTrue(d['running'])
            self.assertFalse(d['orders_enabled'])
            self.assertEqual(d['mode'],'PAPER')
