import unittest

from research.magma_scan import scan, STEP


class ScanTest(unittest.TestCase):
    def setUp(self):
        end = self.end = 6_000 * STEP
        self.now = end + 3000
        self.symbols = ["X%02dUSDT" % i for i in range(61)]
        self.key = self.symbols[-1]
        self.frozen = self.symbols[:-1]
        self.snap = dict(seen=end, spot=[], instruments=[], prices={})
        for i, sym in enumerate(self.symbols):
            base = sym[:-4]
            inst = base + "-USDT-SWAP"
            self.snap["spot"].append(dict(symbol=sym, lastPrice=101,
                                          quoteVolume=100000-i, closeTime=end-1))
            self.snap["prices"][inst] = 101
            self.snap["instruments"].append(dict(instId=inst, state="live", instType="SWAP",
                ctType="linear", settleCcy="USDT", ctValCcy=base, listTime=1,
                ctVal=1, lotSz=1, minSz=1))
        s = [[t, 0, 0, 0, 100, 10, t+STEP-1, 1000, 0, 7]
             for t in range(end-25*STEP, end, STEP)]
        p = [row[:] for row in s[-2:]]
        s[-1][4], s[-1][7] = 101, 3500
        self.bars = {self.key: dict(seen=end+1000, spot=s, perp=p)}

    def run_scan(self):
        return scan(self.now, self.snap, self.bars, self.frozen)

    def test_outside_top60_and_missing_history(self):
        r = self.run_scan()
        self.assertEqual(len(r), 61)
        self.assertIsNone(r[self.frozen[0]]["watch"])
        x = r[self.key]
        self.assertTrue(x["outside"] and x["watch"] and x["baseline_long"])
        self.assertIsNone(x["confirmed"])

    def test_spot_only_without_swap(self):
        self.snap["instruments"].pop()
        x = self.run_scan()[self.key]
        self.assertTrue(x["watch"])
        self.assertEqual(x["status"], "spot_only")
        self.assertIsNone(x["baseline_long"])
        self.assertIsNone(x["confirmed"])

    def test_rebuild_from_snapshot(self):
        self.snap["spot"].pop()
        self.assertNotIn(self.key, self.run_scan())

    def test_future_data(self):
        self.bars[self.key]["seen"] = self.now+1
        self.assertIsNone(self.run_scan()[self.key]["watch"])
        self.snap["seen"] = self.now+1
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_future_ticker(self):
        self.snap["spot"][-1]["closeTime"] = self.now+1
        with self.assertRaises(ValueError):
            self.run_scan()

    def test_missing_perp_and_incomplete_spot(self):
        x = self.bars[self.key]
        del x["perp"]
        self.assertEqual(self.run_scan()[self.key]["status"], "unknown_perp")
        x["spot"].pop(0)
        self.assertIsNone(self.run_scan()[self.key]["watch"])

    def test_confirmed_requires_complete_history(self):
        bins = {t: (t, 1) for t in range(self.end-24*STEP, self.end+1, STEP)}
        bins[self.end] = (self.now, 3)
        self.bars[self.key]["short_bins"] = bins
        self.assertTrue(self.run_scan()[self.key]["confirmed"])
        del bins[self.end-STEP]
        self.assertIsNone(self.run_scan()[self.key]["confirmed"])

    def test_stretched_price_and_mismatch(self):
        self.snap["prices"]["X60-USDT-SWAP"] = 80
        self.bars[self.key]["spot"][-1][4] = 108
        x = self.run_scan()[self.key]
        self.assertFalse(x["paired"])
        self.assertFalse(x["watch"])

    def test_duplicate_and_stale(self):
        self.snap["spot"].append(self.snap["spot"][-1])
        with self.assertRaises(ValueError):
            self.run_scan()
        self.snap["spot"].pop()
        self.snap["seen"] = self.end-1
        with self.assertRaises(ValueError):
            self.run_scan()
