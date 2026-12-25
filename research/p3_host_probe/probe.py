"""P3 host probe (PAPER, bez dat): jen HTTP status, velikost a content-type odpovědi z GitHub Actions.

Účel: poučení #284/#285 (2× BLOCKER_ACCESS) — před zmrazením kroku 0 na novém hostiteli doložit dostupnost z Actions.
Tělo odpovědi se NEUKLÁDÁ ani neparsuje (jen SHA-256 a délka), takže probe nic neprozradí o hypotézách. N +0.
"""
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request

UA = "xrp-bot-v6 PAPER research probe sedlacekpetrsp-crypto@users.noreply.github.com"
HOSTS = [
    ("sec_efts_ua_contact", "https://efts.sec.gov/LATEST/search-index?q=bitcoin&forms=8-K"),
    ("sec_data_submissions", "https://data.sec.gov/submissions/CIK0001050446.json"),
    ("sec_archives_index", "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&output=atom"),
    ("deribit_history", "https://history.deribit.com/api/v2/public/get_last_trades_by_currency?currency=BTC&count=1"),
    ("deribit_api", "https://www.deribit.com/api/v2/public/get_index_price?index_name=btc_usd"),
    ("bybit_public_archive", "https://public.bybit.com/trading/"),
    ("okx_public", "https://www.okx.com/api/v5/market/history-candles?instId=BTC-USDT&bar=1D&limit=1"),
    ("okx_static_data", "https://static.okx.com/cdn/okex/traderecords/"),
    ("coinbase_exchange", "https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400"),
    ("kraken_public", "https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440"),
    ("bitstamp_public", "https://www.bitstamp.net/api/v2/ohlc/btcusd/?step=86400&limit=1"),
    ("hyperliquid_info", "https://api.hyperliquid.xyz/info"),
    ("coinmetrics_community", "https://community-api.coinmetrics.io/v4/catalog/assets?assets=btc"),
    ("mempool_space", "https://mempool.space/api/v1/mining/hashrate/3m"),
    ("blockchain_com_charts", "https://api.blockchain.info/charts/n-transactions?timespan=1year&format=json"),
    ("alternative_me_fng", "https://api.alternative.me/fng/?limit=1"),
    ("fred_csv", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"),
    ("stooq_csv", "https://stooq.com/q/d/l/?s=spy.us&i=d"),
    ("coingecko_public", "https://api.coingecko.com/api/v3/ping"),
    ("cryptocompare", "https://min-api.cryptocompare.com/data/v2/histoday?fsym=BTC&tsym=USD&limit=1"),
    ("github_api_public", "https://api.github.com/repos/bitcoin/bitcoin"),
    ("xrpl_s2", "https://s2.ripple.com:51234/"),
    ("binance_vision", "https://data.binance.vision/?prefix=data/spot/daily/klines/BTCUSDT/1d/"),
]

# Vlna 2 (běh #290, 2026-12-24): zdroje mimo zamítnuté rodiny P4, dosud neověřené z Actions.
HOSTS_WAVE2 = [
    ("snapshot_hub_graphql", "https://hub.snapshot.org/graphql"),
    ("gharchive_hourly", "https://data.gharchive.org/2015-01-01-15.json.gz"),
    ("eth_publicnode_rpc", "https://ethereum-rpc.publicnode.com"),
    ("beaconcha_in_api", "https://beaconcha.in/api/v1/epoch/1"),
    ("llama_protocols", "https://api.llama.fi/protocols"),
    ("ipfs_gateway", "https://ipfs.io/ipfs/bafkqaaa"),
]

POST_BODIES = {
    "hyperliquid_info": b'{"type":"meta"}',
    "xrpl_s2": b'{"method":"server_info"}',
    "snapshot_hub_graphql": b'{"query":"{proposals(first:1,orderBy:\\"created\\",orderDirection:asc){id created}}"}',
    "eth_publicnode_rpc": b'{"jsonrpc":"2.0","method":"eth_blockNumber","params":[],"id":1}',
}


def probe(name, url):
    data = POST_BODIES.get(name)
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            b = r.read()
            st, ct = r.status, r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        b, st, ct = b"", e.code, e.headers.get("Content-Type", "") if e.headers else ""
    except Exception as e:  # noqa: BLE001
        return {"name": name, "url": url, "status": None, "error": type(e).__name__}
    return {"name": name, "url": url, "status": st, "bytes": len(b), "content_type": ct.split(";")[0],
            "sha256": hashlib.sha256(b).hexdigest() if b else None, "ms": int(1000 * (time.time() - t))}


# Vlna 3 (běh #292, 2026-12-25): ARCHIVNÍ eth_call (stav v historickém bloku) na bezklíčových ETH RPC.
# Účel: USDT_MINT_FLOW_1D krok 0b je DATA_BLOCKED jen kvůli hromadnému eth_getLogs (PR #150, 2 pokusy). Oběh
# C = totalSupply − Σ balanceOf(T) ve stavu posledního bloku před D 00:00 − 30 min je stavově ekvivalentní §1 protokolu
# (ΔC mezi dvěma hraničními bloky = toky událostí v okně finality). Probe jen zjistí, zda některý endpoint odpoví na
# eth_call v bloku 7 000 000 (2019-01) a jakou má latenci. Hodnota totalSupply v jednom bloku 2019 nic neříká o signálu. N +0.
ETH_ENDPOINTS_WAVE3 = [
    "https://ethereum-rpc.publicnode.com",
    "https://eth.llamarpc.com",
    "https://eth.drpc.org",
    "https://1rpc.io/eth",
    "https://cloudflare-eth.com",
    "https://eth.merkle.io",
    "https://ethereum.blockpi.network/v1/rpc/public",
    "https://eth-mainnet.public.blastapi.io",
    "https://rpc.mevblocker.io",
    "https://eth.api.onfinality.io/public",
    "https://rpc.payload.de",
    "https://eth-pokt.nodies.app",
]
USDT = "0xdac17f958d2ee523a2206206994597c13d831ec7"
TREASURY = "0x5754284f345afc66a98fbb0a0afe71e0f007b949"
OLD_BLOCK = 7_000_000


def _rpc(url, method, params):
    body = json.dumps({"jsonrpc": "2.0", "method": method, "params": params, "id": 1}).encode()
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, "Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            st, b = r.status, r.read()
    except urllib.error.HTTPError as e:
        return {"status": e.code, "ok": False, "err": "HTTP", "ms": int(1000 * (time.time() - t))}
    except Exception as e:  # noqa: BLE001
        return {"status": None, "ok": False, "err": type(e).__name__, "ms": int(1000 * (time.time() - t))}
    ms = int(1000 * (time.time() - t))
    try:
        j = json.loads(b)
    except ValueError:
        return {"status": st, "ok": False, "err": "non-json", "ms": ms}
    if "error" in j or j.get("result") in (None, "0x"):
        return {"status": st, "ok": False, "err": str(j.get("error", j.get("result")))[:160], "ms": ms}
    return {"status": st, "ok": True, "result": j["result"] if isinstance(j["result"], str) else "obj", "ms": ms}


def probe_archive(url):
    blk = hex(OLD_BLOCK)
    supply = _rpc(url, "eth_call", [{"to": USDT, "data": "0x18160ddd"}, blk])
    bal = _rpc(url, "eth_call", [{"to": USDT, "data": "0x70a08231" + TREASURY[2:].rjust(64, "0")}, blk])
    bb = _rpc(url, "eth_getBlockByNumber", [blk, False])
    out = {"url": url, "archive_totalSupply": supply, "archive_balanceOf": bal, "old_block": bb}
    if supply["ok"] and bal["ok"]:
        lat = []
        for k in range(20):  # 20 sekvenčních archivních volání v různých blocích 2019–2026 (propustnost)
            r = _rpc(url, "eth_call", [{"to": USDT, "data": "0x18160ddd"}, hex(7_000_000 + k * 1_000_000)])
            lat.append(r["ms"] if r["ok"] else None)
        out["throughput_20_calls_ms"] = lat
    return out


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[2] == "wave3":
        res = [probe_archive(u) for u in ETH_ENDPOINTS_WAVE3]
        for r in res:
            print(r["url"], r["archive_totalSupply"]["ok"], r["archive_balanceOf"]["ok"], r["old_block"]["ok"],
                  r["archive_totalSupply"].get("err", ""))
        json.dump(res, open(sys.argv[1], "w"), indent=1)
        sys.exit(0)
    hosts = HOSTS_WAVE2 if len(sys.argv) > 2 and sys.argv[2] == "wave2" else HOSTS
    out = [probe(n, u) for n, u in hosts]
    for r in out:
        print(r["name"], r.get("status"), r.get("bytes"), r.get("error", ""))
    json.dump(out, open(sys.argv[1], "w"), indent=1)
