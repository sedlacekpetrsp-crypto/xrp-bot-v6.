"""Pevné pravidlo výběru univerza LH-WHALE-MULTI (stanoveno PŘED výsledky, 2026-12-14).

Pravidlo: Binance spot páry *USDT se stavem TRADING; vyřadit stablecoiny/fiat/zabalené/pákové tokeny;
musí existovat Binance USDⓈ-M perp (denní soubor za včerejšek na data.binance.vision; OKX/fapi z US runneru 403/451);
seřadit podle součtu quote objemu za posledních 30 uzavřených denních svíček (Binance spot); vzít top 30.
Žádná cena ani výsledek strategie se nepoužívá. Jen veřejné GET, bez klíčů.
"""
import json, sys, time, urllib.request

SPOT = 'https://data-api.binance.vision/api/v3/'
VISION = 'https://data.binance.vision/data/futures/um/daily/klines/'
EXCLUDE = {'USDC', 'FDUSD', 'TUSD', 'BUSD', 'USDP', 'DAI', 'EUR', 'EURI', 'AEUR', 'USDE', 'USD1', 'RLUSD', 'XUSD',
           'PAXG', 'XAUT', 'WBTC', 'WBETH', 'BFUSD', 'USDS', 'PYUSD', 'GBP', 'TRY', 'BRL'}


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
    cands = []
    for s in info['symbols']:
        b = s['baseAsset']
        if s['quoteAsset'] != 'USDT' or s['status'] != 'TRADING' or b in EXCLUDE:
            continue
        if b.endswith(('UP', 'DOWN', 'BULL', 'BEAR')) and len(b) > 4:
            continue
        cands.append(s['symbol'])
    tick = {t['symbol']: float(t['quoteVolume']) for t in get(SPOT + 'ticker/24hr')}
    pre = sorted(cands, key=lambda x: -tick.get(x, 0))[:80]  # předvýběr podle 24 h, finální řazení 30 d
    vol = {}
    day = time.strftime('%Y-%m-%d', time.gmtime(time.time()-86400))
    for sym in pre:
        if len(vol) >= n + 10:
            break
        try:
            urllib.request.urlopen(urllib.request.Request(f'{VISION}{sym}/1d/{sym}-1d-{day}.zip', method='HEAD'), timeout=20)
        except Exception:
            continue  # bez aktivního perpu = bez futures potvrzení
        k = get(SPOT + f'klines?symbol={sym}&interval=1d&limit=31')[:-1]  # jen uzavřené dny
        vol[sym] = sum(float(r[7]) for r in k)
    top = sorted(vol, key=lambda x: -vol[x])[:n]
    out = dict(rule=__doc__.strip().splitlines()[2:5], generated_utc=time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime()),
               candidates=len(cands), top=[dict(symbol=s, quote_volume_30d=round(vol[s])) for s in top])
    print('UNIVERSE_JSON ' + json.dumps(out))
    print('UNIVERSE_TUPLE ' + repr(tuple(top)))


if __name__ == '__main__':
    main()
