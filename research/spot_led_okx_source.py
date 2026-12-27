"""Research-only cross-venue source normalization; no orders, network or runtime.
Independent candidate: Binance spot flow paired with OKX linear USDT swaps.
No P/L or achieved frequency claim. Do not feed this into deployed Binance V1.
"""
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
from dataclasses import dataclass

SYMBOLS = ('BTC','ETH','XRP','SOL','BNB','DOGE','ADA','LTC','LINK','AVAX','SUI','BCH')
STEP = 300_000
MAX_SOURCE_AGE = 25_000
ENTRY_WINDOW = 75_000
FUNDING_BUFFER = 120_000
HOLD = 900_000


def dec(value):
    try:
        n = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as e:
        raise ValueError('invalid numeric field') from e
    if not n.is_finite(): raise ValueError('nonfinite field')
    return n


def positive(value):
    n = dec(value)
    if n <= 0: raise ValueError('nonpositive field')
    return n


def stamp(value):
    n = dec(value)
    if n <= 0 or n != n.to_integral_value(): raise ValueError('invalid timestamp')
    return int(n)


def fresh(value, now):
    t = stamp(value)
    if not 0 <= now-t <= MAX_SOURCE_AGE: raise ValueError('stale or future observation')
    return t


@dataclass(frozen=True)
class Instrument:
    inst_id: str
    contract_base: Decimal
    lot_contracts: Decimal
    min_contracts: Decimal


def instrument(symbol, row):
    expected = symbol + '-USDT-SWAP'
    if (symbol not in SYMBOLS or row.get('instId') != expected or row.get('state') != 'live'
        or row.get('ctType') != 'linear' or row.get('settleCcy') != 'USDT'
        or row.get('ctValCcy') != symbol or row.get('instType') != 'SWAP'):
        raise ValueError('unexpected instrument identity/type/currency')
    return Instrument(expected, positive(row['ctVal']), positive(row['lotSz']), positive(row['minSz']))


def quote(inst, row, now):
    if row.get('instId') != inst.inst_id: raise ValueError('quote instrument mismatch')
    at=fresh(row['ts'], now);bid=positive(row['bidPx']);ask=positive(row['askPx'])
    if bid>ask: raise ValueError('crossed quote')
    return {'at':at,'bid':bid,'ask':ask,
            'bid_base_qty':positive(row['bidSz'])*inst.contract_base,
            'ask_base_qty':positive(row['askSz'])*inst.contract_base}


def round_size(inst, base_qty, available_base_qty):
    cap=min(positive(base_qty),positive(available_base_qty))
    count=((cap/inst.contract_base)/inst.lot_contracts).to_integral_value(rounding=ROUND_FLOOR)*inst.lot_contracts
    if count<inst.min_contracts: return Decimal(0)
    return count*inst.contract_base


def funding(inst, row, now):
    if row.get('instId')!=inst.inst_id: raise ValueError('funding instrument mismatch')
    source=fresh(row['ts'],now)
    # OKX fundingTime denotes upcoming settlement; nextFundingTime is following.
    # Preserve the earlier boundary, even if it is already past at read time.
    at=stamp(row['fundingTime']);following=stamp(row['nextFundingTime'])
    if following<=at: raise ValueError('ambiguous funding schedule')
    return {'at':source,'boundary':at,'following':following}


def entry_funding_safe(schedule, now):
    return schedule['boundary']>now+HOLD+FUNDING_BUFFER


def okx_closes(rows, boundary):
    selected={}
    for row in rows:
        if len(row)!=9: raise ValueError('invalid OKX candle')
        t=stamp(row[0]); confirm=str(row[8])
        if t % STEP or confirm not in ('0','1'): raise ValueError('invalid OKX time/confirmation')
        if confirm!='1' or t+STEP>boundary: continue
        if t in selected: raise ValueError('duplicate candle')
        selected[t]=positive(row[4])
    a,b=boundary-2*STEP,boundary-STEP
    if a not in selected or b not in selected: raise ValueError('missing final consecutive candles')
    return selected[a],selected[b]


def binance_spot(rows,boundary):
    chosen={}
    for row in rows:
        t=stamp(row[0]);end=stamp(row[6])
        if t%STEP or end!=t+STEP-1: raise ValueError('malformed spot bar')
        if end>=boundary:continue
        if t in chosen:raise ValueError('duplicate spot bar')
        close=positive(row[4]);total=positive(row[5]);take=dec(row[9])
        if not 0<=take<=total:raise ValueError('invalid spot taker volume')
        chosen[t]=(close,take/total)
    a,b=boundary-2*STEP,boundary-STEP
    if a not in chosen or b not in chosen:raise ValueError('missing final spot candles')
    return chosen[a][0],*chosen[b]


def signal(spot_rows,okx_rows,now):
    boundary=now//STEP*STEP
    if not 2000<=now-boundary<=ENTRY_WINDOW:return None
    s0,s1,share=binance_spot(spot_rows,boundary); p0,p1=okx_closes(okx_rows,boundary)
    rs=s1/s0-1;rp=p1/p0-1
    side=1 if share>Decimal('.65') and rs>Decimal('.002') and rp<Decimal('.001') else -1 if share<Decimal('.35') and rs<Decimal('-.002') and rp>Decimal('-.001') else 0
    return {'close':boundary,'side':side,'spot_return':rs,'swap_return':rp,'taker_buy_share':share,
            'spot_venue':'BINANCE','swap_venue':'OKX'}
