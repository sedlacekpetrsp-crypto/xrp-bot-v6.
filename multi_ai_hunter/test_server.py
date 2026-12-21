import unittest
from unittest.mock import patch
import server as s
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
