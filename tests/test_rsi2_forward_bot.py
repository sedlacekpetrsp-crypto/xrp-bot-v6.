import asyncio
import random
import unittest
from datetime import datetime, timezone

from research import rsi2_forward_bot as bot

DAY = bot.DAY_MS
T0 = int(datetime(2025, 9, 1, tzinfo=timezone.utc).timestamp() * 1000)


def klines(n, seed=1, drift=0.004):
    rnd, p, out = random.Random(seed), 100.0, []
    for i in range(n):
        o = p
        p *= 1 + rnd.gauss(drift, 0.03)
        ts = T0 + i * DAY
        out.append([ts, str(o), str(max(o, p) * 1.01), str(min(o, p) * 0.99), str(p), "1", ts + DAY - 1])
    return out


class Rsi2ForwardBotTest(unittest.TestCase):
    def test_parse_drops_unclosed_day_and_rejects_defects(self):
        rows = klines(300)
        now = rows[-1][0] + 1000  # last day still open
        bars = bot.parse_klines(rows, now)
        self.assertEqual(len(bars), 299)
        gap = rows[:100] + rows[101:]
        with self.assertRaises(ValueError):
            bot.parse_klines(gap, now)
        bad = [list(r) for r in rows]
        bad[5][3] = "1e9"  # low above high
        with self.assertRaises(ValueError):
            bot.parse_klines(bad, now)
        with self.assertRaises(ValueError):
            bot.parse_klines(rows[:150], rows[149][0] + 1000)
        with self.assertRaises(ValueError):  # stale
            bot.parse_klines(rows, rows[-1][0] + 10 * DAY)

    def test_entry_and_exit_at_next_open_with_costs(self):
        rows = klines(700, seed=3)
        now = rows[-1][6] + 1
        bars = bot.parse_klines(rows, now)
        trades, curve, op, pend, last = bot.forward(bars, 1, "BTCUSDT")
        self.assertTrue(trades)
        by_day = {bot.day(b["ts"]).isoformat(): b for b in bars}
        for t in trades:
            self.assertGreaterEqual(t["entry_day"], bot.START.isoformat())
            self.assertAlmostEqual(t["entry_px"], by_day[t["entry_day"]]["open"] * (1 + bot.SLIP))
            self.assertAlmostEqual(t["exit_px"], by_day[t["exit_day"]]["open"] * (1 - bot.SLIP))
            self.assertAlmostEqual(t["net_pnl"], t["gross_pnl"] - t["fees"])
            self.assertGreater(t["fees"], 0)
        t2 = bot.forward(bars, 2, "BTCUSDT")[0]
        self.assertLess(sum(t["net_pnl"] for t in t2), sum(t["net_pnl"] for t in trades))
        self.assertEqual(last["day"], bot.day(bars[-1]["ts"]).isoformat())

    def test_no_signal_before_start_is_used(self):
        rows = klines(700, seed=5)
        bars = bot.parse_klines(rows, rows[-1][6] + 1)
        trades, curve, *_ = bot.forward(bars, 1, "XRPUSDT")
        self.assertTrue(all(c["day"] >= bot.START.isoformat() for c in curve))

    def test_scan_fail_closed_keeps_last_snapshot(self):
        rows = klines(700, seed=7)
        now = rows[-1][6] + 1
        self.assertTrue(bot.scan(get=lambda s: rows, now_ms=now))
        code, body = bot.status_payload()
        self.assertEqual((code, body["status"]), (200, "RUNNING"))
        self.assertFalse(body["execution_enabled"])
        self.assertEqual(body["by_cost"]["x1"]["closed_trades"] * 4 // 4, body["by_cost"]["x1"]["closed_trades"])

        def broken(symbol):
            raise OSError("down")
        self.assertFalse(bot.scan(get=broken, now_ms=now))
        code, body = bot.status_payload()
        self.assertEqual((code, body["status"]), (200, "RUNNING_STALE"))
        self.assertIn("down", body["last_error"])

    def test_snapshot_reconciles_with_trades(self):
        rows = klines(700, seed=9)
        now = rows[-1][6] + 1
        bars = {s: bot.parse_klines(rows, now) for s in bot.SYMBOLS}
        snap = bot.build_snapshot(bars, now)
        per = sum(len(bot.forward(bars[s], 1, s)[0]) for s in bot.SYMBOLS)
        self.assertEqual(snap["by_cost"]["x1"]["closed_trades"], per)
        self.assertEqual(snap["mode"], "PAPER_ONLY")

    def test_no_order_or_private_endpoint(self):
        src = open(bot.__file__, encoding="utf-8").read().lower()
        for word in ("api_key", "secret", "/order", "psycopg", "database_url", "insert ", "update "):
            self.assertNotIn(word, src)
        self.assertTrue(bot.KLINES.startswith("https://data-api.binance.vision/"))

    def test_install_registers_routes(self):
        try:
            import starlette  # noqa: F401
        except ImportError:
            self.skipTest("starlette not installed")

        class App:
            def __init__(self):
                self.routes, self.startup = {}, []

            def add_api_route(self, path, endpoint, **kwargs):
                self.routes[path] = endpoint

            def on_event(self, name):
                return lambda fn: self.startup.append((name, fn)) or fn

        app = App()
        bot.install(app)
        self.assertEqual(set(app.routes), {"/rsi2", "/rsi2/status"})
        self.assertIn("RSI(2)", asyncio.run(app.routes["/rsi2"]()).body.decode())


if __name__ == "__main__":
    unittest.main()
