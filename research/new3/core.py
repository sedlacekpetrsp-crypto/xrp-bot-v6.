"""NEW3 (ChatGPT GPT-NEW3-20261221-R1, #125 7910873447) — izolované jádro skóre A/B/C.
Převzato beze změny logiky z komentáře ChatGPT; jen validace vstupů. Žádná data, žádné výnosy (krok 0 ještě neproběhl)."""
import math


def _finite(seq):
    return all(isinstance(v, (int, float)) and math.isfinite(v) for v in seq)


def share(u, t):
    """B: podíl USDC objemu (oba v USDT dobovou cenou)."""
    if not _finite([u, t]) or min(u, t) <= 0:
        raise ValueError("share: nekladný nebo nekonečný objem")
    return u / (u + t)


def _score(x, k):
    return sum(x[i] for i in range(12, 60) if x[i] * x[i - k] > 0 and x[i] * x[i - 2 * k] > 0) / 48


def cadence(x):
    """A: x = 60 uzavřených minut, x=(2*taker_buy_quote-quote)/quote; skóre 5m rytmu minus kontrola 4/6 min."""
    if len(x) != 60 or not _finite(x):
        raise ValueError("cadence: potřeba 60 konečných hodnot")
    return _score(x, 5) - (_score(x, 4) + _score(x, 6)) / 2


def basket(x, others):
    """C: vlastní prodejní tlak v minutách, kdy prodává >=15 z ostatních 19."""
    if len(x) != 60 or len(others) != 19 or any(len(y) != 60 for y in others):
        raise ValueError("basket: rozměry")
    if not _finite(x) or not all(_finite(y) for y in others):
        raise ValueError("basket: nekonečné hodnoty")
    sell = [i for i in range(60) if sum(y[i] < 0 for y in others) >= 15]
    if not sell:
        return None
    return -sum(x[i] for i in sell) / len(sell)
