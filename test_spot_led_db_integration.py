"""Real-Postgres integration tests for SPOT-LED V2 accounting (Dot #172/#180 requests).

Runs only when SPOT_LED_TEST_DB_URL points to a THROWAWAY local database (localhost /
127.0.0.1); otherwise skipped. Never point this at the Render/production database.
"""
import copy, json, os, threading, time, unittest
from urllib.parse import urlparse

URL = os.getenv('SPOT_LED_TEST_DB_URL', '')
LOCAL = urlparse(URL).hostname in ('localhost', '127.0.0.1') if URL else False


@unittest.skipUnless(LOCAL, 'needs SPOT_LED_TEST_DB_URL to a local throwaway Postgres')
class SpotLedDbIntegration(unittest.TestCase):
    def setUp(self):
        from research import spot_led_forward as b
        self.b = b
        with b.connect(URL) as c:
            c.execute(f'DROP TABLE IF EXISTS {b.STATE_TABLE}'); c.execute(f'DROP TABLE IF EXISTS {b.EVENT_TABLE}')
        b.init_db(URL)

    def seed_position(self, sym='BTCUSDT'):
        b = self.b; wall = int(time.time()*1000)
        s = b.initial(); entry = wall-20*60000
        s['last_tick'] = s['last_exit_tick'] = wall-30000; s['started_at'] = entry
        s['positions'][sym] = dict(id=f'{sym}:{entry}', entry=100., entry_at=entry, filled_at=entry, qty=1., side=1,
                                   signal_close=entry-5000, signal_received_at=entry-3000, exit_due=entry+b.HOLD,
                                   funding_boundary=wall+8*3600000, last_funding_seen=wall-30000)
        with b.connect(URL) as c:
            c.execute(f'UPDATE {b.STATE_TABLE} SET state=%s::jsonb WHERE id=1', (json.dumps(s),))
        return wall

    def raw_quote(self, t, px=101.):
        return dict(time=t, bidPrice=px, askPrice=px+0.01, bidQty=100., askQty=100.)

    def test_concurrent_exit_transactions_create_exactly_one_close(self):
        b = self.b; self.seed_position()
        errors, results = [], []
        def run():
            try:
                now = int(time.time()*1000)
                results.append(b.commit_tick(URL, {'BTCUSDT': self.raw_quote(now)}, {}, {'BTCUSDT': now+8*3600000}, now, True))
            except Exception as exc: errors.append(exc)
        ts = [threading.Thread(target=run) for _ in range(4)]
        for t in ts: t.start()
        for t in ts: t.join()
        self.assertEqual(errors, [])
        with b.connect(URL) as c:
            n = c.execute(f"SELECT count(*) FROM {b.EVENT_TABLE} WHERE event->>'kind'='CLOSE'").fetchone()[0]
            st = c.execute(f'SELECT state FROM {b.STATE_TABLE} WHERE id=1').fetchone()[0]
        self.assertEqual(n, 1); self.assertEqual(st['trades'], 1); self.assertEqual(st['positions'], {})
        self.assertEqual(st['eligible_trades'], 1); self.assertAlmostEqual(st['equity'], st['cash'])

    def test_stale_quote_at_commit_fills_nothing(self):
        b = self.b; wall = self.seed_position()
        old = wall-b.MAX_QUOTE_AGE-5000
        s = b.commit_tick(URL, {'BTCUSDT': self.raw_quote(old)}, {}, {'BTCUSDT': wall+8*3600000}, int(time.time()*1000), True)
        self.assertIn('BTCUSDT', s['positions'])

    def test_trades_snapshot_is_one_consistent_snapshot_and_limits_closes(self):
        b = self.b
        with b.connect(URL) as c:
            for i in range(105):
                c.execute(f'INSERT INTO {b.EVENT_TABLE} VALUES (%s,%s::jsonb)', (f'c{i}', json.dumps(dict(kind='CLOSE', at=1000+i))))
            for i in range(10):
                c.execute(f'INSERT INTO {b.EVENT_TABLE} VALUES (%s,%s::jsonb)', (f'o{i}', json.dumps(dict(kind='OPEN', at=5000+i))))
        real = b.connect
        class Wrapped:
            def __init__(self, conn): self.conn = conn
            def __enter__(self): self.conn.__enter__(); return self
            def __exit__(self, *a): return self.conn.__exit__(*a)
            def execute(self, sql, params=None):
                cur = self.conn.execute(sql, params)
                if sql.startswith('SELECT state'):
                    with real(URL) as other:   # concurrent commit between the two SELECTs
                        other.execute(f'INSERT INTO {b.EVENT_TABLE} VALUES (%s,%s::jsonb)', ('late', json.dumps(dict(kind='CLOSE', at=99999))))
                        other.execute(f"UPDATE {b.STATE_TABLE} SET state=jsonb_set(state,'{{trades}}','999') WHERE id=1")
                return cur
        b.connect = lambda url: Wrapped(real(url))
        try:
            st, closes, at = b.trades_snapshot(URL)
        finally:
            b.connect = real
        self.assertEqual(len(closes), 100); self.assertTrue(all(e['kind'] == 'CLOSE' for e in closes))
        self.assertNotIn(99999, [e['at'] for e in closes]); self.assertNotEqual(st['trades'], 999)
        self.assertEqual(closes[0]['at'], 1104)
