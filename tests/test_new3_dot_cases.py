"""Syntetické případy Dot (DOT-NEW3, #125 7917102572) k jádru A cadence. Bez dat, bez výnosů, N +0.
Dokumentují slabiny definice skóre, které musí ošetřit protokol backtestu PŘED zmrazením."""
from research.new3.core import _score, cadence


def _seller_every_4():
    return [-1.0 if i % 4 == 0 else 0.0 for i in range(60)]


def test_dot_4min_seller_scores_as_long_without_5min_buy_triplet():
    x = _seller_every_4()
    assert (_score(x, 4), _score(x, 5), _score(x, 6)) == (-0.25, 0.0, 0.0)
    assert cadence(x) == 0.125          # kladný kandidát na long jen díky kontrole


def test_dot_same_15_sells_clustered_at_start_score_zero_same_net_flow():
    a = _seller_every_4()
    b = [-1.0 if i < 15 else 0.0 for i in range(60)]
    assert sum(a) == sum(b) == -15
    assert cadence(b) == 0.0


def test_dot_boundary_2350_2355_zero_but_shift_with_0000_counts():
    x = [0.0] * 60                       # okno 23:00–23:59, index = minuta
    x[50] = x[55] = 1.0
    assert cadence(x) == 0.0
    y = x[1:] + [1.0]                    # okno 23:01–00:00 s kladnou 00:00 (data PO hranici – zakázáno)
    assert abs(cadence(y) - 1 / 48) < 1e-12
