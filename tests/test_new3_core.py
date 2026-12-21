import math, random
import pytest
from research.new3.core import share, cadence, basket


# 9 kontrol ChatGPT (R1) beze změny
def test_gpt_share():
    assert share(3, 1) == .75
    assert share(30, 10) == share(3, 1)
    with pytest.raises(ValueError):
        share(0, 1)


def test_gpt_cadence():
    assert cadence([1] * 60) == 0
    assert cadence([1, 0, 0, 0, 0] * 12) > 0
    assert cadence([-1, 0, 0, 0, 0] * 12) < 0


def test_gpt_basket():
    assert basket([-1] * 60, [[-1] * 60] * 14 + [[1] * 60] * 5) is None
    assert basket([-1] * 60, [[-1] * 60] * 15 + [[1] * 60] * 4) == 1
    assert basket([1] * 60, [[-1] * 60] * 19) == -1


# Claude: doplňky (posun fáze, škála, konstantní znaménko, NaN)
def test_gpt_link_values():
    assert cadence([1, 0, 0, 0, 0] * 12) == pytest.approx(0.1875)
    assert cadence([1] * 12 + [0] * 48) == 0.0


@pytest.mark.parametrize("phase", range(5))
def test_cadence_phase_shift_invariant_for_full_periodic_pattern(phase):
    base = [1, 0, 0, 0, 0] * 13
    x = base[phase:phase + 60]
    # periodický 5m vzor: 48 hodnoceným minutám (12..59) odpovídá 9 nebo 10 impulzů ⇒ skóre 9/48 nebo 10/48
    assert cadence(x) in (pytest.approx(9 / 48), pytest.approx(10 / 48))


def test_cadence_ignores_first_12_minutes():
    # impulzy jen v minutách 0..11 se nikdy nehodnotí jako x[i] (jen jako zpožděné hodnoty)
    x = [1 if i < 12 and i % 5 == 0 else 0 for i in range(60)]
    assert cadence(x) == 0


def test_cadence_constant_sign_any_magnitude_is_zero():
    rnd = random.Random(1)
    x = [rnd.uniform(0.01, 1) for _ in range(60)]
    assert cadence(x) == pytest.approx(0, abs=1e-15)


def test_cadence_sign_symmetry():
    rnd = random.Random(2)
    x = [rnd.uniform(-1, 1) for _ in range(60)]
    assert cadence([-v for v in x]) == pytest.approx(-cadence(x))


def test_cadence_rejects_nan_and_length():
    with pytest.raises(ValueError):
        cadence([0.0] * 59 + [math.nan])
    with pytest.raises(ValueError):
        cadence([0.0] * 59)


def test_basket_threshold_and_nan():
    assert basket([0.5] * 60, [[-1] * 60] * 19) == -0.5
    with pytest.raises(ValueError):
        basket([0.0] * 60, [[-1] * 60] * 18)
    with pytest.raises(ValueError):
        basket([math.nan] * 60, [[-1] * 60] * 19)
