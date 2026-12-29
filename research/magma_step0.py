"""Offline PAPER labels for archived SPOT-LED ticks. No orders or runtime hook.

For one eligible symbol supply the original spot/OKX rows available at
received_at (epoch ms), plus archived spot history. Liquidations must be
complete short-close USDT totals for that instrument and venue, keyed by
exclusive 5m close -> (first available ms, amount). Never infer quiet bins.
"""
from statistics import median

from research.spot_led_forward import STEP, closed_pair, finite

LOOKBACK = 24


def _positive(value):
    n = finite(value)
    if n <= 0:
        raise ValueError("nonpositive")
    return n


def _squeeze(times, bins, now):
    amounts = []
    try:
        for end in times:
            seen, amount = bins[end]
            amount = finite(amount)
            if type(seen) is not int or not end <= seen <= now or amount < 0:
                return None
            amounts.append(amount)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        return None
    return amounts[-1] > max(amounts[:-1])


def classify(spot, perp, received_at, short_bins=None):
    """Return None if tick/history unusable. Missing liquidation data retains watch."""
    if type(received_at) is not int or received_at <= 0:
        return None
    try:
        rows = list(spot)
        signal = closed_pair(rows, perp, received_at)
        if signal is None:
            return None
        end = signal["close"]
        times = range(end - LOOKBACK * STEP, end + STEP, STEP)
        history = {int(r[0]) + STEP: r for r in rows}
        volumes = [_positive(history[t][7]) for t in times]  # quote USDT
        ratio = finite(volumes[-1] / median(volumes[:-1]))
        move = finite(signal["spot_return"])
        finite(signal["perp_return"])
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, ZeroDivisionError):
        return None
    watch = ratio >= 3 and signal["taker_buy_share"] > .65 and .002 < move < .05
    squeeze = _squeeze(times, short_bins, received_at)
    return dict(close=end, received_at=received_at, volume_ratio=ratio,
                baseline_long=signal["side"] == 1, watch=watch,
                short_spike=squeeze, confirmed=watch and squeeze)
