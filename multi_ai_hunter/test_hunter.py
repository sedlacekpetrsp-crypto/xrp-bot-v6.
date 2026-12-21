import unittest
from hunter import evaluate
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
