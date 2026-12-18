"""PAPER research only: prospective Aave stablecoin borrow-pressure data gate.
No network, orders, prices, return calculation, or historical performance test.
Input observations must have been captured as finalized at observation time.
This layer checks declared metadata only; independent provenance and hash
corroboration are required. Raw event-days do not measure independent events.
Threshold and lookback are provisional hypotheses, not optimized parameters.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from statistics import median

ASSETS = frozenset({'USDC', 'USDT'})
MAX_AGE = timedelta(hours=6)
LOOKBACK = 28
THRESHOLD_BPS = Decimal('50')  # annualized rate increase, not trading return
DAY = timedelta(days=1)


@dataclass(frozen=True)
class Snapshot:
    asset: str
    block_time: datetime
    observed_at: datetime
    finalized_through: int
    block_number: int
    block_hash: str
    annual_rate_ray: int


def utc(t):
    return isinstance(t, datetime) and t.tzinfo is not None and t.utcoffset() == timedelta(0)


def rates_as_of(rows, decision):
    """Fail closed: exactly one matching, source-observed finalized snapshot per asset."""
    if not utc(decision) or (decision.hour, decision.minute, decision.second, decision.microsecond) != (0, 0, 0, 0):
        raise ValueError('decision must be UTC midnight')
    if len(rows) != 2 or {r.asset for r in rows} != ASSETS:
        return None
    a, b = rows
    for r in rows:
        if not (utc(r.block_time) and utc(r.observed_at)):
            return None
        if not (decision - MAX_AGE <= r.block_time <= r.observed_at <= decision):
            return None
        if not (type(r.block_number) is int and type(r.finalized_through) is int and 0 <= r.block_number <= r.finalized_through):
            return None
        if not (type(r.annual_rate_ray) is int and 0 <= r.annual_rate_ray <= 10**29):
            return None
        if not (isinstance(r.block_hash, str) and len(r.block_hash) == 66 and r.block_hash.startswith('0x') and all(c in '0123456789abcdef' for c in r.block_hash[2:])):
            return None
    if (a.block_number, a.block_hash, a.block_time) != (b.block_number, b.block_hash, b.block_time):
        return None
    return {r.asset: Decimal(r.annual_rate_ray) / Decimal(10**23) for r in rows}


def pressure_event(daily, day):
    """Use only preceding 28 fully available UTC days plus the current snapshot.
    Return None on missing/invalid data, False for a valid no-event, True for event.
    Does not calculate returns or place simulated orders.
    """
    current = rates_as_of(daily.get(day, []), day)
    if current is None:
        return None
    history = [rates_as_of(daily.get(day - DAY*i, []), day - DAY*i) for i in range(1, LOOKBACK+1)]
    if any(v is None for v in history):
        return None
    return all(current[a] - median(v[a] for v in history) >= THRESHOLD_BPS for a in ASSETS)


def count_events(daily, first, last):
    if not utc(first) or not utc(last) or first > last:
        raise ValueError('invalid UTC interval')
    d = first
    out = {'valid_days': 0, 'missing_days': 0, 'event_days': 0}
    while d <= last:
        e = pressure_event(daily, d)
        if e is None:
            out['missing_days'] += 1
        else:
            out['valid_days'] += 1
            out['event_days'] += int(e)
        d += DAY
    return out
