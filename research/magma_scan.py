"""PAPER only. Run scan once per archived five-minute snapshot, never on a live account.

snapshot: first-seen copy of Binance spot USDT tickers (active only),
OKX instruments and last prices at snapshot['seen'] (UTC ms).
bars[symbol]: first-seen batch of spot history, optional perp history
(normalized as for closed_pair) and optional short_bins as in magma_step0.
seen must cover the latest arrival of all supplied candles. No revised data.
"""
from statistics import median

from research.magma_step0 import LOOKBACK, classify
from research.spot_led_forward import STEP, ENTRY_WINDOW, finite
from research.spot_led_forward_v3 import EXCLUDED_BASES, select_universe


def _spot_watch(rows, end):
    """Spot-only observation. Never synthesize a futures price or a tradable signal."""
    recent = {}
    for row in rows:
        t = int(row[0])
        if t % STEP or int(row[6]) != t + STEP - 1 or t in recent:
            raise ValueError("invalid bar")
        if t < end:
            if finite(row[4]) <= 0 or finite(row[7]) <= 0:
                raise ValueError("invalid price or volume")
            recent[t] = row
    last = recent[end - STEP]
    prior = [finite(recent[end - i * STEP][7]) for i in range(2, LOOKBACK + 2)]
    ratio = finite(finite(last[7]) / median(prior))
    move = finite(finite(last[4]) / finite(recent[end - 2 * STEP][4]) - 1)
    vol, buys = finite(last[5]), finite(last[9])
    if not 0 <= buys <= vol or vol <= 0:
        raise ValueError("invalid taker volume")
    return ratio >= 3 and buys / vol > .65 and .002 < move < .05


def scan(now, snapshot, bars, frozen):
    """Return all spot observations including explicit gaps. frozen is for comparison only."""
    if type(now) is not int or now <= 0 or not 2000 <= now % STEP <= ENTRY_WINDOW:
        raise ValueError("outside decision window")
    end = now // STEP * STEP
    seen = snapshot["seen"]
    if type(seen) is not int or not end <= seen <= now:
        raise ValueError("missing contemporaneous market snapshot")
    eligible = {}
    for row in snapshot["spot"]:
        sym = row["symbol"]
        if not sym.endswith("USDT") or sym[:-4] in EXCLUDED_BASES:
            continue
        if sym in eligible:
            raise ValueError("duplicate ticker")
        if not seen - STEP <= int(row["closeTime"]) <= seen:
            raise ValueError("stale or future ticker")
        if finite(row["quoteVolume"]) > 0 and finite(row["lastPrice"]) > 0:
            eligible[sym] = row
    if not eligible:
        raise ValueError("empty spot universe")
    _, paired = select_universe(eligible.values(), snapshot["instruments"], seen,
                                size=len(eligible), okx_last=snapshot["prices"] or {})
    result = {}
    for sym in sorted(eligible):
        entry = result[sym] = dict(outside=sym not in frozen, paired=sym in paired,
                                   watch=None, confirmed=None, baseline_long=None,
                                   status="unknown_spot")
        try:
            batch = bars[sym]
            ts = batch["seen"]
            if type(ts) is not int or not end <= ts <= now:
                continue
            rows = list(batch["spot"])
            entry["watch"] = _spot_watch(rows, end)
            if sym not in paired:
                entry["status"] = "spot_only"
                continue
            entry["status"] = "unknown_perp"
            signal = classify(rows, batch.get("perp"), now, batch.get("short_bins"))
            if signal is not None:
                entry.update(signal, status="paired")
        except (ValueError, KeyError, TypeError, IndexError, OverflowError, ZeroDivisionError):
            continue
    return result
