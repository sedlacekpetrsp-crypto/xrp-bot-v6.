"""Offline syntetické testy kroku 0 SPOT_TRADE_CLUSTERING (bez sítě, bez cen)."""
import random
import sys
from datetime import date, datetime, timezone
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'research' / 'spot_clustering_step0'))
import audit as A  # noqa: E402


def _day_csv(d, counts, micro=False):
    t0 = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()) * 1000
    f = 1000 if micro else 1
    # sloupce 1–5 a 7, 9–11 nesou nesmyslné hodnoty: parser je nesmí číst
    return '\n'.join(f'{(t0 + 1000 * i) * f},X,X,X,X,X,{(t0 + 1000 * i + 999) * f},X,{c},X,X,X'
                     for i, c in enumerate(counts))


def _S(counts):
    return A.day_score(counts)[0]


def test_units_ms_and_us_and_price_columns_ignored():
    d = date(2025, 1, 1)
    c = [i % 7 for i in range(86400)]
    for micro in (False, True):
        ok, err, got = A.validate_day(A.parse_rows(_day_csv(d, c, micro)), d)
        assert ok and got == c, err


def test_missing_second_and_duplicate_detected_and_minute_excluded():
    d = date(2024, 2, 29)
    c = [3] * 86400
    rows = A.parse_rows(_day_csv(d, c))
    del rows[100]
    rows.append(rows[5])
    ok, err, counts = A.validate_day(rows, d)
    assert not ok and err['missing_seconds'] == 1 and err['ts_errors'] == 1
    assert A.day_score(counts)[3] == 1439


def test_permutation_identity_exact():
    # E_perm[Σ lag1 r r] = −Q/60 přesně: průměr přes všechny cyklické posuny neplatí, ověř přes všechny permutace malé ukázky
    rnd = random.Random(1)
    c = [rnd.randint(0, 9) for _ in range(60)]
    qr, _ = A.minute_terms(c)
    tot = 0
    n = 4000
    for _ in range(n):
        p = c[:]
        rnd.shuffle(p)
        tot += A.minute_terms(p)[1]
    assert abs(tot / n + qr / 60) < 4 * qr / 59 ** 0.5 / n ** 0.5
    R = [60 * x - sum(c) for x in c]
    assert sum(R) == 0
    # přesně: E[R_i R_{i+1}] = Σ_{a≠b} R_a R_b / (60·59) = −QR/(60·59); 59 párů ⇒ −QR/60
    assert Fraction(sum(a * b for i, a in enumerate(R) for j, b in enumerate(R) if i != j), 60 * 59) * 59 == Fraction(-qr, 60)


def test_null_iid_near_zero_and_clustered_positive():
    rnd = random.Random(7)
    iid = [rnd.randint(0, 20) for _ in range(86400)]
    assert abs(float(_S(iid))) < 0.02
    ar, x = [], 5.0
    for _ in range(86400):
        x = 0.8 * x + 0.2 * 5 + rnd.gauss(0, 2)
        ar.append(max(0, round(x)))
    assert float(_S(ar)) > 0.3


def test_regime_shift_between_minutes_not_counted():
    rnd = random.Random(3)
    c = []
    for m in range(1440):
        lvl = 1 if m % 2 else 50
        c += [rnd.randint(0, 2 * lvl) for _ in range(60)]
    assert abs(float(_S(c))) < 0.02


def test_constant_day_undefined_and_zero_q_minutes_neutral():
    assert _S([4] * 86400) is None
    rnd = random.Random(5)
    base = [rnd.randint(0, 9) for _ in range(60 * 10)]
    with_const = base + [2] * 60 * 5
    assert _S(base) == _S(with_const)


def test_lag_direction_adjacent_pairs_only():
    c = [0, 10] * 30
    qr, lr = A.minute_terms(c)
    assert lr < 0 and _S(c) < 0
    c2 = [0] * 30 + [10] * 30
    assert _S(c2) > 0


def test_percentile_ties_and_weights_asof():
    prior = [Fraction(i) for i in range(180)]
    assert A.percentile_weight(Fraction(-1), prior) == 1
    assert A.percentile_weight(Fraction(1000), prior) == 0
    assert A.percentile_weight(Fraction(0), prior) == 1 - Fraction(1, 360)
    series = [(i, Fraction(i), True) for i in range(185)]
    series.insert(50, (999, Fraction(10 ** 6), False))  # neeligible den nevstupuje do historie ani w
    series.insert(60, (998, None, True))
    w = A.weights(series)
    assert [d for d, _ in w] == [180, 181, 182, 183, 184]
    assert all(x == 0 for _, x in w)  # každý den nad všemi 180 předchozími ⇒ w = 0


def test_neff_iid_vs_ar():
    rnd = random.Random(11)
    iid = [rnd.random() for _ in range(2000)]
    assert A.n_eff(iid) > 1500
    x, ar = 0.0, []
    for _ in range(2000):
        x = 0.9 * x + rnd.gauss(0, 1)
        ar.append(x)
    assert A.n_eff(ar) < 600


def test_spearman_and_verdict_order():
    assert abs(A.spearman([1, 2, 3, 4], [10, 20, 30, 40]) - 1) < 1e-12
    assert abs(A.spearman([1, 2, 3, 4], [4, 3, 2, 1]) + 1) < 1e-12
    r = {'a': 0.1}
    assert A.verdict(0.9, 999, 999, r)['verdict'] == 'DATA_NO-GO'
    assert A.verdict(1.0, 299, 999, r)['verdict'] == 'POWER_NO-GO'
    assert A.verdict(1.0, 300, 74, r)['verdict'] == 'POWER_NO-GO'
    assert A.verdict(1.0, 300, 75, {'a': 0.5})['verdict'] == 'OVERLAP_NO-GO'
    v = A.verdict(1.0, 300, 75, r)
    assert v['verdict'] == 'STEP0_PASS_PIT_HOLD' and v['pit'] == 'UNPROVEN'


def test_segments_and_availability_deadline():
    days = list(A.days_in(A.D_START, A.D_END))
    assert len(days) == 1461
    assert sum(d < A.HOLD_START for d in days) == 1095
    assert A.avail_deadline(date(2025, 1, 1)) == datetime(2025, 1, 2, 8, tzinfo=timezone.utc)
    assert len(days[::A.SAMPLE_STEP]) == 30
