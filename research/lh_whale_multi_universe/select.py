"""Pevné pravidlo výběru univerza LH-WHALE-MULTI (stanoveno PŘED výsledky, 2026-12-14).

Pravidlo: Binance spot páry *USDT se stavem TRADING; vyřadit stablecoiny/fiat/zabalené/pákové tokeny;
musí existovat OKX swap <BASE>-USDT-SWAP (live) kvůli záložnímu futures potvrzení;
seřadit podle součtu quote objemu za posledních 30 uzavřených denních svíček (Binance spot); vzít top 30.
Žádná cena ani výsledek strategie se nepoužívá. Jen veřejné GET, bez klíčů.
"""
import json, sys, time, urllib.request

SPOT = 'https://data-api.binance.vision/api/v3/'
OKX = 'https://www.okx.com/api/v5/public/instruments?instType=SWAP'
EXCLUDE = {'USDC', 'FDUSD', 'TUSD', 'BUSD', 'USDP', 'DAI', 'EUR', 'EURI', 'AEUR', 'USDE', 'USD1', 'RLUSD', 'XUSD',
           'PAXG', 'WBTC', 'WBETH', 'BFUSD', 'USDS', 'PYUSD', 'GBP', 'TRY', 'BRL'}


def get(url):
    for i in range(4):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                return json.load(r)
        except Exception:
            if i == 3:
                raise
            time.sleep(2 ** i)


def main(n=30):
    info = get(SPOT + 'exchangeInfo?permissions=SPOT')
    okx = {i['instId'] for i in get(OKX)['data'] if i.get('state') == 'live'}
    cands = []
    for s in info['symbols']:
        b = s['baseAsset']
        if s['quoteAsset'] != 'USDT' or s['status'] != 'TRADING' or b in EXCLUDE:
            continue
        if b.endswith(('UP', 'DOWN', 'BULL', 'BEAR')) and len(b) > 4:
            continue
        if f'{b}-USDT-SWAP' not in okx:
            continue
        cands.append(s['symbol'])
    tick = {t['symbol']: float(t['quoteVolume']) for t in get(SPOT + 'ticker/24hr')}
    pre = sorted(cands, key=lambda x: -tick.get(x, 0))[:80]  # předvýběr podle 24 h, finální řazení 30 d
    vol = {}
    for sym in pre:
        k = get(SPOT + f'klines?symbol={sym}&interval=1d&limit=31')[:-1]  # jen uzavřené dny
        vol[sym] = sum(float(r[7]) for r in k)
    top = sorted(vol, key=lambda x: -vol[x])[:n]
    out = dict(rule=__doc__.strip().splitlines()[2:5], generated_utc=time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()),
               candidates=len(cands), top=[dict(symbol=s, quote_volume_30d=round(vol[s])) for s in top])
    print('UNIVERSE_JSON ' + json.dumps(out))
    print('UNIVERSE_TUPLE ' + repr(tuple(top)))


if __name__ == '__main__':
    main()
