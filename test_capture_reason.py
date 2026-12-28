import itertools
import random
import unittest

from research import spot_led_forward as b
from research.capture_reason import reason, REASONS, okx_presence, refine

T = 1_800_000_000_000
assert T % b.STEP == 0


def bar(t, c=100., vol=100., buy=70.):
    return [t, c, c, c, c, vol, t+b.STEP-1, 0, 0, buy, 0, 0]


def ref(spot, perp, now):
    try:
        return 'ok' if b.closed_pair(spot, perp, now) is not None else None
    except (ValueError, IndexError):
        return 'bad_bars'


class Reasons(unittest.TestCase):
    now = T + 10_000

    def both(self, **kw):
        s = [bar(T-2*b.STEP), bar(T-b.STEP, **kw)]
        p = [bar(T-2*b.STEP), bar(T-b.STEP)]
        return s, p

    def test_named_causes(self):
        s, p = self.both()
        self.assertEqual(reason(s, p, self.now), 'ok')
        self.assertEqual(reason(s, p, T+1000), 'too_early')
        self.assertEqual(reason(s, p, T+b.ENTRY_WINDOW+1), 'too_late')
        self.assertEqual(reason(s[1:], p, self.now), 'spot_missing_prev')
        self.assertEqual(reason(s[:1], p, self.now), 'spot_missing_last')
        self.assertEqual(reason(s, p[1:], self.now), 'perp_missing_prev')
        self.assertEqual(reason(s, p[:1], self.now), 'perp_missing_last')
        self.assertEqual(reason(*self.both(vol=0., buy=0.), self.now), 'spot_zero_volume')
        self.assertEqual(reason(*self.both(buy=101.), self.now), 'spot_bad_taker_share')
        self.assertEqual(reason(s+[s[1]], p, self.now), 'bad_bars')
        self.assertEqual(reason(s, [bar(T-2*b.STEP, c=0.)]+p[1:], self.now), 'bad_bars')

    def test_unfinished_bar_is_missing_not_inferred(self):
        s, p = self.both()
        # the still-forming current bar (end >= now) is ignored, exactly like closed_pair
        self.assertEqual(reason(s+[bar(T)], p+[bar(T)], self.now), 'ok')
        self.assertEqual(reason(s[:1]+[bar(T)], p, self.now), 'spot_missing_last')
        late = [bar(T-2*b.STEP), [T-b.STEP, 1, 1, 1, 1, 100, T+b.STEP*10, 0, 0, 70, 0, 0]]
        self.assertEqual(reason(late, p, self.now), 'bad_bars')

    def test_equivalence_with_closed_pair_random(self):
        rnd = random.Random(20261228)
        n = 0
        for _ in range(4000):
            def leg(spot):
                rows = []
                for k in (3, 2, 1):
                    if rnd.random() < .15: continue
                    vol = rnd.choice([0., 0., 50., 100.]) if spot else 100.
                    buy = rnd.choice([0., 30., 70., 120.])
                    c = rnd.choice([100., 100.5, 0.]) if rnd.random() < .05 else 100.
                    rows.append(bar(T-k*b.STEP, c=c, vol=vol, buy=buy))
                if rnd.random() < .03 and rows: rows.append(rows[0])
                return rows
            s, p = leg(True), leg(False)
            now = T + rnd.choice([500, 2000, 10_000, b.ENTRY_WINDOW, b.ENTRY_WINDOW+1])
            got, want = reason(s, p, now), ref(s, p, now)
            self.assertIn(got, REASONS)
            if want is None: self.assertNotIn(got, ('ok', 'bad_bars'))
            else: self.assertEqual(got, want)
            n += 1
        self.assertEqual(n, 4000)

    def test_short_row_is_bad_bars(self):
        s, p = self.both()
        self.assertEqual(reason([s[0], s[1][:5]], p, self.now), 'bad_bars')
        self.assertEqual(ref([s[0], s[1][:5]], p, self.now), 'bad_bars')

    def test_okx_absent_vs_unconfirmed(self):
        def okx(t, conf): return [str(t), '1', '1', '1', '1', '10', '10', '10', conf]
        last, prev = T-b.STEP, T-2*b.STEP
        raw = [okx(last, '0'), okx(prev, '1')]
        pres = okx_presence(raw, [prev, last])
        self.assertEqual(pres, {prev: 'confirmed', last: 'unconfirmed'})
        self.assertEqual(okx_presence([okx(prev, '1')], [prev, last])[last], 'absent')
        self.assertEqual(okx_presence(raw+[okx(prev, '1')], [prev])[prev], 'malformed')
        self.assertEqual(okx_presence([['x'], 'junk', okx(prev, '1')], [prev])[prev], 'confirmed')
        # normalized bars lose the distinction; refine restores it only from raw evidence
        s, p = self.both()
        cause = reason(s, p[:1], self.now)
        self.assertEqual(cause, 'perp_missing_last')
        self.assertEqual(refine(cause, None, pres, T), 'perp_missing_last:unconfirmed')
        self.assertEqual(refine(cause, None, okx_presence([], [last]), T), 'perp_missing_last:absent')
        self.assertEqual(refine(cause, None, None, T), 'perp_missing_last')
        self.assertEqual(refine('spot_zero_volume', pres, pres, T), 'spot_zero_volume')


if __name__ == '__main__':
    unittest.main()
