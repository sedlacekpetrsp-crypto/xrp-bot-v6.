"""Offline fake-clock tests for the funding accounting gate NÁVRH (Dot FUNDING-CONTINUITY-R1)."""
import pathlib
import unittest
from research import funding_accounting_gate as g
from research import spot_led_forward as v2

H8 = 8*3600_000
S0 = 20_000*86_400_000          # a settlement (fundingTime) at a day boundary
INST = 'ICP-USDT-SWAP'
ENTRY, EXIT = S0+20*60_000, S0+35*60_000      # 15 min holding, far from settlements
AFTER = S0+H8+g.PUBLISH_LAG_MS                # fetch once the next settlement is published


def row(ft, rate='0.0001', inst=INST): return dict(instId=inst, fundingTime=str(ft), realizedRate=rate)
def hist(*fts, **k): return [row(t, **k) for t in sorted(fts, reverse=True)]   # OKX: newest first


class Gate(unittest.TestCase):
    def st(self, *a, **k): return g.gate(*a, **k)

    def test_complete_only_with_bracketing_published_history(self):
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0-H8, S0, S0+H8), AFTER), (g.COMPLETE, 'no_settlement_proven'))
        self.assertTrue(g.cost_complete(INST, ENTRY, EXIT, hist(S0, S0+H8), AFTER))

    def test_empty_history_is_not_zero(self):
        self.assertEqual(self.st(INST, ENTRY, EXIT, [], AFTER)[0], g.UNKNOWN)

    def test_too_early_and_not_yet_settled(self):
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0), EXIT+60_000), (g.UNKNOWN, 'no_settlement_after_exit_yet'))
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0, S0+H8), S0+H8+1000), (g.UNKNOWN, 'too_early_publication'))

    def test_truncated_page_without_anchor(self):
        # page of 2 rows, both after entry -> earlier rows (incl. a possible in-window one) not proven
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0+H8, S0+2*H8), S0+2*H8+g.PUBLISH_LAG_MS, limit=2), (g.UNKNOWN, 'truncated'))

    def test_future_row_and_identity_and_duplicates(self):
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0, S0+H8, S0+2*H8), AFTER), (g.UNKNOWN, 'future_row'))
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0, S0+H8, inst='ICP-USDT'), AFTER), (g.UNKNOWN, 'identity_mismatch'))
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0, S0+H8)+[row(S0, '0.0002')], AFTER), (g.UNKNOWN, 'conflicting_duplicate'))
        self.assertEqual(self.st(INST, ENTRY, EXIT, [row(S0, ''), row(S0+H8)], AFTER), (g.UNKNOWN, 'missing_realized_rate'))

    def test_unobserved_settlement_inside_window_quarantines(self):
        # period changed to 1h: an hourly settlement at S0+30min falls between two live observations
        mid = S0+30*60_000
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0, mid, mid+3600_000), mid+3600_000+g.PUBLISH_LAG_MS), (g.QUARANTINE, 'settlement_in_window'))
        # boundary exactly at entry or exit is treated as inside
        self.assertEqual(self.st(INST, S0, EXIT, hist(S0-H8, S0, S0+H8), AFTER)[0], g.QUARANTINE)
        self.assertEqual(self.st(INST, ENTRY, S0+H8, hist(S0, S0+H8, S0+2*H8), S0+2*H8+g.PUBLISH_LAG_MS)[0], g.QUARANTINE)

    def test_period_change_after_exit_still_needs_next_row(self):
        # 8h -> 4h after the exit: next settlement S0+4h is the bracketing row, nothing assumed
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0, S0+4*3600_000), S0+4*3600_000+g.PUBLISH_LAG_MS)[0], g.COMPLETE)

    def test_diagnostic_conflicts_block(self):
        b = S0+H8
        ok = [(ENTRY, b), (ENTRY+64_000, b), (ENTRY+154_000, b)]          # 64 s and 90 s cadence, valid
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0, S0+H8), AFTER, observations=ok)[0], g.COMPLETE)
        dup = ok+[(ENTRY+154_000, b)]                                       # stale duplicate, same boundary: harmless
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0, S0+H8), AFTER, observations=dup)[0], g.COMPLETE)
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0, S0+H8), AFTER, observations=ok+[(ENTRY+100_000, b)]), (g.UNKNOWN, 'diag_src_regress'))
        self.assertEqual(self.st(INST, ENTRY, EXIT, hist(S0, S0+H8), AFTER, observations=ok+[(ENTRY+154_000, b+3600_000)]), (g.UNKNOWN, 'diag_same_src_boundary_conflict'))

    def test_bad_window(self):
        self.assertEqual(self.st(INST, EXIT, ENTRY, hist(S0, S0+H8), AFTER)[0], g.UNKNOWN)
        self.assertEqual(self.st(INST, None, EXIT, hist(S0, S0+H8), AFTER)[0], g.UNKNOWN)

    def test_exhaustive_unverified_never_complete(self):
        """Every variant lacking a proof element must not reach COMPLETE."""
        base = dict(inst_id=INST, filled_at=ENTRY, closed_at=EXIT, history=hist(S0, S0+H8), fetched_at=AFTER)
        self.assertTrue(g.cost_complete(**base))
        broken = [dict(history=[]), dict(history=hist(S0)), dict(history=hist(S0+H8)), dict(fetched_at=S0+H8),
                  dict(history=hist(S0, ENTRY+1, S0+H8)), dict(inst_id='XRP-USDT-SWAP'),
                  dict(history=hist(S0+H8), limit=1), dict(observations=[(ENTRY, 1), (ENTRY-1, 1)])]
        for b in broken:
            with self.subTest(b=b): self.assertFalse(g.cost_complete(**{**base, **b}))


class Isolation(unittest.TestCase):
    def test_running_bot_does_not_import_gate(self):
        root = pathlib.Path(__file__).resolve().parent/'research'
        for f in root.glob('spot_led_forward*.py'):
            self.assertNotIn('funding_accounting_gate', f.read_text(), f.name)

    def test_live_engine_unchanged_64s_cadence_still_gaps(self):
        """Documents today's live behaviour (0650): with a source period of 64 s the 60 s
        continuity limit flags funding_gap on the first fresh source after entry."""
        self.assertEqual(v2.MAX_FUNDING_GAP, 60_000)
        self.assertEqual(v2.MAX_QUOTE_AGE, 25_000)
        last, src = ENTRY, ENTRY+64_000
        self.assertTrue(src-last > v2.MAX_FUNDING_GAP)


if __name__ == '__main__':
    unittest.main()
