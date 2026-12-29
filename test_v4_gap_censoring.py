"""Characterization (Dot DOT-20261229-1500-EXIT-OBSERVABILITY, #188 8188019638): after a sticky
funding_gap V4 never runs R2_TRAIL / R3_FADE and stops recording MFE (frozen protocol rev 3a §3).
Documents censoring only; no behaviour change. A censored MFE is NOT a zero opportunity."""
from research import spot_led_forward_v4 as v4

def _pos():
    return {'side': 1, 'entry_at': 0, 'filled_at': 0, 'funding_boundary': 10**12, 'signal_close': 0}

def test_sticky_gap_blocks_r2_and_mfe():
    p = _pos()
    # first reachable tick with verified costs: MFE recorded
    assert v4.exit_policy(p, {'at': 1000}, 5., True, None, 0., False) is None
    assert p['mfe_bps'] == 5.
    # gap now sticky (funding_ok False): +80 then +20 -> no R2, MFE frozen at 5
    assert v4.exit_policy(p, {'at': 2000}, 80., False, None, .008, False) is None
    assert v4.exit_policy(p, {'at': 3000}, 20., False, None, .002, False) is None
    assert p['mfe_bps'] == 5.

def test_same_path_with_verified_costs_trails():
    p = _pos()
    assert v4.exit_policy(p, {'at': 1000}, 80., True, None, .008, False) is None
    assert v4.exit_policy(p, {'at': 2000}, 20., True, None, .002, False) == 'R2_TRAIL'

def test_sticky_gap_blocks_r3_fade_but_not_reversal():
    p = _pos(); p['pending_r3'] = {'received_at': 500, 'side': 0, 'close': 300}
    assert v4.exit_policy(p, {'at': 1000}, -5., False, None, -.0005, False) is None
    p['pending_r3'] = {'received_at': 1500, 'side': -1, 'close': 600}
    assert v4.exit_policy(p, {'at': 2000}, -5., False, None, -.0005, False) == 'R3_REVERSAL'
