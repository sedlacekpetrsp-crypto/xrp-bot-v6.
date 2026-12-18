from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest
from research.aave_borrow_pressure_step0 import Snapshot, rates_as_of, pressure_event, count_events

D = datetime(2026, 12, 18, tzinfo=timezone.utc)
DAY = timedelta(days=1)
H = '0x' + 'a'*64


def sample(day, bps=300):
    return [Snapshot(a, day-timedelta(hours=1), day-timedelta(minutes=1), 20, 19, H, bps*10**23) for a in ('USDC', 'USDT')]


class TestGate(unittest.TestCase):
    def test_event_and_no_event(self):
        hist = {D-DAY*i: sample(D-DAY*i) for i in range(1,29)}
        hist[D] = sample(D,350)
        self.assertTrue(pressure_event(hist,D))
        hist[D] = sample(D,349)
        self.assertFalse(pressure_event(hist,D))

    def test_late_publication_and_unfinalized(self):
        a,b = sample(D)
        self.assertIsNone(rates_as_of([replace(a,observed_at=D+DAY),b],D))
        self.assertIsNone(rates_as_of([replace(a,finalized_through=18),b],D))

    def test_hash_and_assets(self):
        a,b = sample(D)
        self.assertIsNone(rates_as_of([a,replace(b,block_hash='0x'+'b'*64)],D))
        self.assertIsNone(rates_as_of([a,a],D))

    def test_missing_and_no_future(self):
        hist = {D-DAY*i: sample(D-DAY*i) for i in range(28)}
        hist[D+DAY] = sample(D+DAY,900)
        self.assertIsNone(pressure_event(hist,D))
        self.assertEqual(count_events(hist,D,D),{'valid_days':0,'missing_days':1,'event_days':0})

    def test_stale_and_nan_like(self):
        a,b = sample(D)
        self.assertIsNone(rates_as_of([replace(a,block_time=D-timedelta(hours=7)),b],D))
        self.assertIsNone(rates_as_of([replace(a,annual_rate_ray=float('nan')),b],D))

    def test_one_asset_spike_not_event(self):
        hist = {D-DAY*i: sample(D-DAY*i) for i in range(1,29)}
        a,b = sample(D,400)
        hist[D] = [a,replace(b,annual_rate_ray=300*10**23)]
        self.assertFalse(pressure_event(hist,D))

if __name__ == '__main__':
    unittest.main()
