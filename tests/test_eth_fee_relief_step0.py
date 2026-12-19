"""Offline testy kroku 0 ETH_FEE_RELIEF_V1 (bez sítě, bez výnosů)."""
import importlib.util
import pathlib
import unittest

_p = pathlib.Path(__file__).resolve().parents[1] / "research/eth_fee_relief_step0/step0.py"
_s = importlib.util.spec_from_file_location("eth_step0", _p)
m = importlib.util.module_from_spec(_s)
_s.loader.exec_module(m)


class Step0(unittest.TestCase):
    def test_bounds_exact_without_missed_slots(self):
        b = m.block_bounds(100, 1000, 1000 + 12 * 4, n=4)
        self.assertEqual(b, [(1000, 1000), (1012, 1012), (1024, 1024), (1036, 1036)])

    def test_ambiguous_block_dropped(self):
        # 1 vynechaný slot: bloky mají nejistotu 12 s; blok přes hranici hodiny se vyřadí
        ts0 = 3600 * 10 - 900 - 18  # posunutá hranice (lag 900) leží uvnitř intervalu 2. bloku
        a, amb = m.assign_hours([(0, ts0, ts0 + 12 * 5, [1, 2, 3, 4])], lag=900)
        self.assertEqual(amb, 1)
        self.assertEqual(sum(len(v) for v in a.values()), 3)

    def test_lag_shifts_hour(self):
        a, _ = m.assign_hours([(0, 7200 + 100, 7200 + 100 + 12, [5])], lag=900)
        self.assertEqual(a, {10800: [5]})  # blok 2:01:40 patří hodině končící 3:00
        a, _ = m.assign_hours([(0, 7200 + 2800, 7200 + 2800 + 12, [5])], lag=900)
        self.assertEqual(a, {14400: [5]})  # 2:46:40 + 15 min ⇒ hodina končící 4:00

    def test_hourly_min_blocks(self):
        s = m.hourly_series({3600: [1] * 200, 7200: [1] * 199}, 3600, 7200)
        self.assertEqual(s, {3600: 1, 7200: None})

    def test_trigger_and_cooldown(self):
        ends = [3600 * k for k in range(60)]
        fee = {e: 10.0 for e in ends}
        close = {e: 100.0 for e in ends}
        fee[ends[29]] = 31.0        # předchozí hodina ≥ 3× baseline
        fee[ends[30]] = 15.0        # aktuální ≤ 1,5×
        close[ends[30]] = 97.9      # ≤ −2 % za 4 h
        fee[ends[39]], fee[ends[40]], close[ends[40]] = 31.0, 15.0, 97.0  # v cooldownu
        self.assertEqual(m.triggers(ends, fee, close), [ends[30]])
        ctl = m.triggers(ends, fee, close, use_fee=False)
        self.assertEqual(ctl, [ends[30]])  # 40 je v cooldownu i pro kontrolu

    def test_missing_fee_blocks_trigger(self):
        ends = [3600 * k for k in range(40)]
        fee = {e: 10.0 for e in ends}
        close = {e: 100.0 for e in ends}
        fee[ends[29]], fee[ends[30]], close[ends[30]] = 31.0, 15.0, 97.0
        fee[ends[10]] = None
        self.assertEqual(m.triggers(ends, fee, close), [])

    def test_vision_us_and_ms(self):
        c = m.vision_closes([["1700000000000", 0, 0, 0, "5"], ["1740000000000000", 0, 0, 0, "6"]])
        self.assertEqual(c, {1700000000 + 3600: 5.0, 1740000000 + 3600: 6.0})

    def test_range_limited_endpoint_skipped(self):
        import io as _io, json as _json
        from unittest import mock
        calls = []

        def fake(req, timeout=0):
            calls.append(req.full_url)
            if "cloudflare" in req.full_url:
                body = [{"id": 0, "error": {"code": -32047, "message": "Block range too large. Max range: 10"}},
                        {"id": 1, "result": {"timestamp": "0x1"}}]
            else:
                body = [{"id": 0, "result": {"oldestBlock": hex(5), "baseFeePerGas": ["0x7"] * 1025}},
                        {"id": 1, "result": {"timestamp": "0x10"}}]
            return mock.MagicMock(__enter__=lambda s_: _io.BytesIO(_json.dumps(body).encode()),
                                  __exit__=lambda *a: False)
        m.RANGE_LIMITED.clear()
        with mock.patch.object(m.urllib.request, "urlopen", fake), mock.patch.object(m.time, "sleep"):
            ep, ts, fees = m.fetch_chunk(5, prefer=2)  # začne na cloudflare
        self.assertNotIn("cloudflare", ep)
        self.assertIn("https://cloudflare-eth.com", m.RANGE_LIMITED)
        self.assertEqual((ts, len(fees), fees[0]), (16, 1024, 7))


if __name__ == "__main__":
    unittest.main()
