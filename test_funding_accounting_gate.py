"""Offline fake-clock tests for the funding accounting gate NÁVRH r2 (Dot FUNDING-CONTINUITY-R2)."""
import hashlib
import json
import pathlib
import unittest
from research import funding_accounting_gate as g
from research import spot_led_forward as v2

H8 = 8*3600_000
S0 = 20_000*86_400_000          # a settlement (fundingTime) at a day boundary
INST = 'ICP-USDT-SWAP'
ENTRY, EXIT = S0+20*60_000, S0+35*60_000      # 15 min holding, far from settlements
AFTER = S0+H8+g.PUBLISH_LAG_MS                # earliest attempt once the next settlement is due


def row(ft, rate='0.0001', inst=INST, it='SWAP'): return dict(instType=it, instId=inst, fundingTime=str(ft), realizedRate=rate)


def page(rows, recv=AFTER, limit=100, after=None, status=200, code='0', inst=INST, raw=None):
    raw = json.dumps({'code': code, 'data': rows}) if raw is None else raw
    return dict(http_status=status, raw=raw, sha256=hashlib.sha256(raw.encode()).hexdigest(),
                request=dict(instId=inst, instType='SWAP', limit=limit, after=after), server_ts=recv-100, recv_ts=recv)


def ev(*fts, source='okx_rest', recv=AFTER, recheck=True, **k):
    rows = [row(t) for t in sorted(fts, reverse=True)]                          # OKX: newest first
    e = dict(source=source, pages=[page(rows, recv, **k)], known_gaps=[], conflicts=[])
    if recheck:
        e['recheck'] = ev(*fts, source='okx_rest_recheck', recv=recv+g.STABILITY_MS, recheck=False, **k)
    return e


class Gate(unittest.TestCase):
    def st(self, *a, **k): return g.gate(*a, **k)

    def test_complete_only_with_full_evidence(self):
        self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0-H8, S0, S0+H8)), (g.COMPLETE, 'no_settlement_proven'))
        self.assertTrue(g.funding_cost_complete(INST, ENTRY, EXIT, ev(S0, S0+H8)))

    def test_bare_list_or_bracketing_without_coverage_is_unknown(self):
        """Dot R2 MAJOR 1: rows t=0 and t=8h with the real t=30min settlement missing."""
        bare = [row(S0+H8), row(S0)]
        self.assertEqual(self.st(INST, ENTRY, EXIT, bare)[0], g.UNKNOWN)
        self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, S0+H8, recheck=False)), (g.UNKNOWN, 'no_independent_check'))
        for k in ('known_gaps', 'conflicts'):
            e = ev(S0, S0+H8); del e[k]
            with self.subTest(k=k): self.assertEqual(self.st(INST, ENTRY, EXIT, e)[0], g.UNKNOWN)
        e = ev(S0, S0+H8); e['known_gaps'] = [(S0, S0+H8)]
        self.assertEqual(self.st(INST, ENTRY, EXIT, e)[0], g.UNKNOWN)

    def test_missing_row_detected_by_independent_recheck(self):
        mid = S0+30*60_000
        e = ev(S0, S0+H8)                                        # primary omitted the t=30 min row
        e['recheck'] = ev(S0, mid, S0+H8, source='okx_rest_recheck', recv=AFTER+g.STABILITY_MS, recheck=False)
        self.assertEqual(self.st(INST, ENTRY, EXIT, e), (g.UNKNOWN, 'recheck_mismatch'))
        same = ev(S0, S0+H8); same['recheck']['source'] = 'okx_rest'
        self.assertEqual(self.st(INST, ENTRY, EXIT, same), (g.UNKNOWN, 'recheck_not_independent'))
        early = ev(S0, S0+H8); early['recheck'] = ev(S0, S0+H8, source='x', recv=AFTER+1000, recheck=False)
        self.assertEqual(self.st(INST, ENTRY, EXIT, early), (g.UNKNOWN, 'recheck_fetched_before_close'))

    def test_page_metadata_validated(self):
        bad = {'http': dict(status=500), 'code': dict(code='51000'), 'inst': dict(inst='XRP-USDT-SWAP'),
               'unparseable': dict(raw='{not json')}
        for name, k in bad.items():
            with self.subTest(name=name): self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, S0+H8, **k))[0], g.UNKNOWN)
        e = ev(S0, S0+H8); e['pages'][0]['sha256'] = '0'*64
        self.assertEqual(self.st(INST, ENTRY, EXIT, e), (g.UNKNOWN, 'hash_mismatch'))
        e = ev(S0, S0+H8); e['pages'][0]['request']['after'] = str(S0)
        self.assertEqual(self.st(INST, ENTRY, EXIT, e), (g.UNKNOWN, 'broken_cursor_chain'))

    def test_original_order_and_pagination_chain(self):
        rows = [row(S0), row(S0+H8)]                             # oldest first = not the OKX order
        e = ev(S0, S0+H8); e['pages'][0] = page(rows)
        self.assertEqual(self.st(INST, ENTRY, EXIT, e), (g.UNKNOWN, 'order_violation'))
        # full page of 2 without anchor before entry -> truncated; chained second page completes it
        p1 = page([row(S0+2*H8), row(S0+H8)], recv=S0+2*H8+g.PUBLISH_LAG_MS, limit=2)
        e = dict(source='okx_rest', pages=[p1], known_gaps=[], conflicts=[])
        self.assertEqual(self.st(INST, ENTRY, EXIT, e), (g.UNKNOWN, 'truncated'))
        p2 = page([row(S0)], recv=S0+2*H8+g.PUBLISH_LAG_MS, limit=2, after=str(S0+H8))
        e['pages'].append(p2)
        self.assertEqual(self.st(INST, ENTRY, EXIT, e), (g.UNKNOWN, 'no_independent_check'))
        e['pages'][1] = page([row(S0)], recv=S0+2*H8+g.PUBLISH_LAG_MS, limit=2, after=str(S0+2*H8))
        self.assertEqual(self.st(INST, ENTRY, EXIT, e), (g.UNKNOWN, 'broken_cursor_chain'))

    def test_invalid_numbers_never_complete(self):
        """Dot R2 MAJOR 2: nan/inf rates, fractional/bool/negative ms, bad lag."""
        for rate in ('nan', 'inf', '-inf', float('nan'), float('inf'), True, '', None):
            e = ev(S0, S0+H8); body = json.loads(e['pages'][0]['raw']); body['data'][1]['realizedRate'] = rate
            e['pages'][0] = page(body['data'], raw=json.dumps(body))
            with self.subTest(rate=rate): self.assertEqual(self.st(INST, ENTRY, EXIT, e), (g.UNKNOWN, 'bad_realized_rate'))
        for ft in ('1.9', '-5', '0', ' 1', True):
            e = ev(S0, S0+H8); body = json.loads(e['pages'][0]['raw']); body['data'][1]['fundingTime'] = ft
            e['pages'][0] = page(body['data'], raw=json.dumps(body))
            with self.subTest(ft=ft): self.assertEqual(self.st(INST, ENTRY, EXIT, e)[0], g.UNKNOWN)
        for w in [(1.9, EXIT), (True, EXIT), (-1, EXIT), (ENTRY, float(EXIT)), (EXIT, ENTRY), (None, EXIT)]:
            with self.subTest(w=w): self.assertEqual(self.st(INST, *w, ev(S0, S0+H8)), (g.UNKNOWN, 'bad_window'))
        for lag in (-1, 0, 1.5, True, None):
            with self.subTest(lag=lag): self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, S0+H8), publish_lag=lag), (g.UNKNOWN, 'bad_publish_lag'))
        self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, S0+H8, recv=EXIT-1)), (g.UNKNOWN, 'fetched_before_close'))
        e = ev(S0, S0+H8); e['pages'][0]['server_ts'] = AFTER+g.MAX_SKEW_MS+1
        self.assertEqual(self.st(INST, ENTRY, EXIT, e), (g.UNKNOWN, 'bad_page_time'))

    def test_too_early_and_future(self):
        self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, recv=EXIT+60_000)), (g.UNKNOWN, 'no_settlement_after_exit_yet'))
        self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, S0+H8, recv=S0+H8+1000)), (g.UNKNOWN, 'too_early_publication'))
        self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, S0+H8, S0+2*H8)), (g.UNKNOWN, 'future_row'))

    def test_unobserved_settlement_inside_window_quarantines(self):
        mid = S0+30*60_000
        self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, mid, mid+3600_000, recv=mid+3600_000+g.PUBLISH_LAG_MS)), (g.QUARANTINE, 'settlement_in_window'))
        self.assertEqual(self.st(INST, S0, EXIT, ev(S0-H8, S0, S0+H8))[0], g.QUARANTINE)
        self.assertEqual(self.st(INST, ENTRY, S0+H8, ev(S0, S0+H8, S0+2*H8, recv=S0+2*H8+g.PUBLISH_LAG_MS))[0], g.QUARANTINE)

    def test_period_change_after_exit_uses_observed_row(self):
        t4 = S0+4*3600_000
        self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, t4, recv=t4+g.PUBLISH_LAG_MS))[0], g.COMPLETE)

    def test_diagnostic_observations(self):
        b = S0+H8
        def o(i, src, ft=b, nxt=b+H8, **k): return dict(dict(instId=INST, src=src, recv=src+300, fundingTime=ft, nextFundingTime=nxt, obs_id=i, position_id='p1'), **k)
        ok = [o(1, ENTRY), o(2, ENTRY+64_000), o(3, ENTRY+154_000), o(4, ENTRY+154_000)]   # stale dup, same keys
        self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, S0+H8), observations=ok)[0], g.COMPLETE)
        cases = {'diag_src_regress': ok+[o(5, ENTRY+100_000)],
                 'diag_same_src_conflict': ok+[o(5, ENTRY+154_000, ft=b+3600_000)],
                 'diag_obs_id_regress': ok+[o(4, ENTRY+200_000)],
                 'diag_recv_before_src': [o(1, ENTRY, recv=ENTRY-1)],
                 'diag_identity': [o(1, ENTRY, instId='XRP-USDT-SWAP')],
                 'diag_unparseable': [o(1, 1.5)]}
        for reason, obs in cases.items():
            with self.subTest(reason=reason): self.assertEqual(self.st(INST, ENTRY, EXIT, ev(S0, S0+H8), observations=obs), (g.UNKNOWN, reason))

    def test_exhaustive_unverified_never_complete(self):
        base = dict(inst_id=INST, filled_at=ENTRY, closed_at=EXIT, evidence=ev(S0, S0+H8))
        self.assertTrue(g.funding_cost_complete(**base))
        broken = [dict(evidence=[]), dict(evidence=ev(S0)), dict(evidence=ev(S0+H8)), dict(evidence=ev(S0, S0+H8, recv=S0+H8)),
                  dict(evidence=ev(S0, ENTRY+1, S0+H8)), dict(inst_id='XRP-USDT-SWAP'),
                  dict(evidence=ev(S0+H8, limit=1)), dict(evidence=ev(S0, S0+H8, recheck=False))]
        for b in broken:
            with self.subTest(b=str(b)[:60]): self.assertFalse(g.funding_cost_complete(**{**base, **b}))


class Isolation(unittest.TestCase):
    def test_running_bot_does_not_import_gate(self):
        root = pathlib.Path(__file__).resolve().parent/'research'
        for f in root.glob('spot_led_forward*.py'):
            self.assertNotIn('funding_accounting_gate', f.read_text(), f.name)

    def test_interface_is_funding_only(self):
        self.assertFalse(hasattr(g, 'cost_complete'))
        self.assertTrue(callable(g.funding_cost_complete))


def _quote(t, bid=100, ask=100.01, depth=100): return dict(time=t, bidPrice=bid, askPrice=ask, bidQty=depth, askQty=depth)


class LiveEngineFakeClock(unittest.TestCase):
    """Dot R2: a real fake-clock pass through v2.advance (not constant arithmetic). Documents
    unchanged live behaviour: OKX source ts updating every ~64 s > MAX_FUNDING_GAP=60 s -> gap."""
    T = 1_800_000_000_000

    def run_cadence(self, period_ms):
        now = self.T+5000; f = {'BTCUSDT': now+H8}
        s, _ = v2.advance(v2.initial(), {'BTCUSDT': _quote(now)}, {'BTCUSDT': dict(close=self.T, side=1, received_at=self.T+2000)},
                          v2.Funding(f, src={'BTCUSDT': now}), now)
        self.assertIn('BTCUSDT', s['positions'])
        t = now
        for _ in range(30):                                                 # 5 s exit ticks, 150 s
            t += 5000
            src = now+((t-now)//period_ms)*period_ms                        # source ts advances every period
            s, _ = v2.advance(s, {'BTCUSDT': _quote(t)}, {}, v2.Funding(f, src={'BTCUSDT': src}), t, exits_only=True)
            if 'BTCUSDT' not in s['positions']: break
        return s['positions'].get('BTCUSDT', {}).get('funding_gap', False)

    def test_64s_source_cadence_gaps_in_engine(self):
        self.assertEqual(v2.MAX_FUNDING_GAP, 60_000)
        self.assertTrue(self.run_cadence(64_000))

    def test_30s_source_cadence_stays_clean(self):
        self.assertFalse(self.run_cadence(30_000))


if __name__ == '__main__':
    unittest.main()
