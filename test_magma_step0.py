import unittest

from research.magma_step0 import STEP, classify


class MagmaTest(unittest.TestCase):
    def setUp(self):
        self.end = 25 * STEP
        self.now = self.end + 3000
        self.s = [[i*STEP, 0, 0, 0, 100, 10, (i+1)*STEP-1, 1000, 0, 7]
                  for i in range(25)]
        self.p = [r[:] for r in self.s[-2:]]
        self.s[-1][4] = 101
        self.s[-1][7] = 3000
        self.b = {t: (t, 1) for t in range(STEP, self.end+1, STEP)}
        self.b[self.end] = (self.now, 2)

    def label(self):
        return classify(self.s, self.p, self.now, self.b)

    def test_overlap(self):
        self.assertTrue(self.label()["baseline_long"])
        self.assertTrue(self.label()["confirmed"])
        self.p[-1][4] = 101
        self.assertFalse(self.label()["baseline_long"])
        self.assertTrue(self.label()["watch"])

    def test_missing_late_or_tied(self):
        self.b[self.end] = (self.now, 1)
        self.assertIs(self.label()["confirmed"], False)
        self.b[self.end] = (self.now+1, 100)
        self.assertIsNone(self.label()["confirmed"])
        del self.b[self.end]
        self.assertIsNone(self.label()["short_spike"])
        self.assertTrue(self.label()["watch"])

    def test_filters(self):
        for index, value in [(7, 2999), (9, 6.5), (4, 106), (4, 99)]:
            old = self.s[-1][index]
            self.s[-1][index] = value
            self.assertFalse(self.label()["watch"])
            self.s[-1][index] = old

    def test_bad_history(self):
        self.assertIsNone(classify(self.s + self.s[:1], self.p, self.now))
        self.assertIsNone(classify(self.s[1:], self.p, self.now))
        self.s[0][7] = "nan"
        self.assertIsNone(self.label())

    def test_unclosed_bar_ignored_and_stale_rejected(self):
        self.s.append([self.end, 0, 0, 0, 300, 10, self.end+STEP-1, 99999, 0, 10])
        self.assertEqual(self.label()["volume_ratio"], 3)
        self.now += 80000
        self.assertIsNone(self.label())
