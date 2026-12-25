"""USDT_MINT_FLOW_1D krok 0b: PIT on-chain oběh USDT (ETH + Tron), power + překryv (PROTOCOL_STEP0B.md, FROZEN).

PAPER research only. Čte on-chain převody USDT z/do treasury přes veřejné RPC bez klíče, minulé denní close BTC
(uložené z kroku 0) a DefiLlama oběh po řetězcích jen pro kontrolu mapy. Žádné budoucí výnosy, žádný P&L, žádné objednávky.
Použití:  python -I audit.py run --outdir DIR      (síť; jen v GitHub Actions)
          python -I audit.py analyze --outdir DIR  (offline z uložených surových dat)
"""
import argparse
import gzip
import hashlib
import json
import math
import os
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone

START, END = date(2020, 1, 1), date(2026, 11, 30)
DEV_END = date(2024, 12, 31)
FETCH_FIRST, FETCH_LAST = date(2019, 1, 1), date(2026, 11, 30)  # dny x; okno x = [x 00:00 − 30 min, x+1 00:00 − 30 min)
FINALITY_S = 1800
PCT, DESCRIPTIVE_PCT = 80.0, (70.0, 90.0)
LOOKBACK, MIN_VALID = 365, 300
GATE_EPI_TOTAL, GATE_EPI_HOLD = 300, 75
RHO_MAX, MIN_COVERAGE, MIN_NRHO_SHARE, MIN_MAP_CORR = 0.5, 0.90, 0.90, 0.80
DAY = timedelta(days=1)

ETH_USDT = '0xdac17f958d2ee523a2206206994597c13d831ec7'
ETH_TREASURY = '0x5754284f345afc66a98fbb0a0afe71e0f007b949'
ETH_ZERO = '0x' + '0' * 40
TRON_USDT = 'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t'
TRON_TREASURY = 'TKHuVq1oKVruCGLvqVexFs6dawKv6fQgFs'
TRON_ZERO = 'T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb'
ETH_RPCS = ['https://ethereum-rpc.publicnode.com', 'https://eth.llamarpc.com', 'https://eth.drpc.org', 'https://1rpc.io/eth']
TRONGRID = 'https://api.trongrid.io'
LLAMA_CHAIN = 'https://stablecoins.llama.fi/stablecoincharts/{}?stablecoin=1'
BTC_FILE = 'research/usdt_mint_flow_step0/run/btc_1d.csv.gz'
BTC_SHA = 'b773893ed64f1da53d6c782252343725bbd51a21041992d59e9c6b9867cf8eaf'
STEP0_LLAMA = 'research/usdt_mint_flow_step0/run/raw_usdt_supply.json.gz'
REUSE_DIR = 'research/usdt_mint_flow_step0b/run_attempt1'  # DODATEK 1


# ---------- Keccak-256 (pro topic0; bez závislostí) ----------
_RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B,
       0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088,
       0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
       0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
       0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_M = (1 << 64) - 1


def _rol(v, n):
    return ((v << n) | (v >> (64 - n))) & _M if n else v


def _f(a):
    for rc in _RC:
        c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
        a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _rol(a[x][y], _ROT[x][y])
        a = [[b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        a[0][0] ^= rc
    return a


def keccak256(data: bytes) -> bytes:
    rate = 136
    p = bytearray(data) + b'\x01'
    while len(p) % rate:
        p.append(0)
    p[-1] |= 0x80
    a = [[0] * 5 for _ in range(5)]
    for off in range(0, len(p), rate):
        blk = p[off:off + rate]
        for i in range(rate // 8):
            a[i % 5][i // 5] ^= int.from_bytes(blk[8 * i:8 * i + 8], 'little')
        a = _f(a)
    out = b''.join(a[i % 5][i // 5].to_bytes(8, 'little') for i in range(4))
    return out


def topic(sig):
    return '0x' + keccak256(sig.encode()).hex()


TOPIC_TRANSFER = topic('Transfer(address,address,uint256)')
TOPIC_DBF = topic('DestroyedBlackFunds(address,uint256)')

# ---------- Base58Check (Tron) ----------
_B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'


def b58check_encode(payload: bytes) -> str:
    full = payload + hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    n = int.from_bytes(full, 'big')
    s = ''
    while n:
        n, r = divmod(n, 58)
        s = _B58[r] + s
    return '1' * (len(full) - len(full.lstrip(b'\x00'))) + s


def b58check_decode(s: str) -> bytes:
    n = 0
    for ch in s:
        n = n * 58 + _B58.index(ch)
    full = n.to_bytes(25, 'big')
    payload, chk = full[:-4], full[-4:]
    if hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4] != chk:
        raise ValueError('bad checksum')
    return payload


def tron_hex_to_b58(h: str) -> str:
    h = h.lower().removeprefix('0x')
    h = h[-40:]
    return b58check_encode(bytes.fromhex('41' + h))


# ---------- oběh ----------
def delta_circulation(mint, burn, d_treasury):
    """Δcirculation = mint − burn − Δtreasury (ChatGPT GPT-USDT-PIT-20261222-01)."""
    return mint - burn - d_treasury


def event_delta(ev, treasury, zero):
    """Příspěvek jedné události k oběhu daného řetězce (USDT jednotky × 10^6, int)."""
    a = int(ev['amount'])
    if ev['kind'] == 'dbf':
        return 0 if ev.get('user') in treasury else -a
    f, t = ev['from'], ev['to']
    if f == zero:                      # mint
        return 0 if t in treasury else a
    if t == zero:                      # burn
        return 0 if f in treasury else -a
    fi, ti = f in treasury, t in treasury
    if fi and not ti:
        return a
    if ti and not fi:
        return -a
    return 0


def day_of(ts):
    """Den x, do jehož okna [x 00:00 − 30 min, x+1 00:00 − 30 min) patří čas bloku ts (unix s)."""
    return datetime.fromtimestamp(int(ts) + FINALITY_S, tz=timezone.utc).date()


def daily(events, treasury, zero, first=FETCH_FIRST, last=FETCH_LAST):
    """{x: ΔC} pro všechny dny okna (kompletní řetězec ⇒ den bez událostí = 0). Jednotky USDT (float)."""
    out = {}
    d = first
    while d <= last:
        out[d] = 0
        d += DAY
    for ev in events:
        x = day_of(ev['ts'])
        if first <= x <= last:
            out[x] += event_delta(ev, treasury, zero)
    return {k: v / 1e6 for k, v in out.items()}


def combine(chains):
    """Součet řetězců; den platný jen když jsou všechny řetězce platné (chybějící řetězec ≠ 0)."""
    keys = set.intersection(*(set(c) for c in chains)) if chains else set()
    return {k: sum(c[k] for c in chains) for k in keys}


# ---------- statistika ----------
def pct_linear(vals, q):
    v = sorted(vals)
    h = (len(v) - 1) * q / 100.0
    lo = math.floor(h)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (h - lo) * (v[hi] - v[lo])


def state(x, d, q=PCT):
    """TRUE/FALSE/None pro den rozhodnutí d (x(d−1) vs historie x(d−366)…x(d−2))."""
    v = x.get(d - DAY)
    if v is None:
        return None
    hist = [x[d - DAY * k] for k in range(2, LOOKBACK + 2) if (d - DAY * k) in x]
    if len(hist) < MIN_VALID:
        return None
    return v > 0 and v >= pct_linear(hist, q)


def _rank(a):
    idx = sorted(range(len(a)), key=lambda i: a[i])
    r = [0.0] * len(a)
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and a[idx[j + 1]] == a[idx[i]]:
            j += 1
        for k in range(i, j + 1):
            r[idx[k]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return r


def pearson(a, b):
    n = len(a)
    if n < 3:
        return float('nan')
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    return cov / math.sqrt(va * vb) if va > 0 and vb > 0 else float('nan')


def spearman(a, b):
    return pearson(_rank(a), _rank(b))


def states(x, q=PCT, first=START, last=END):
    out, d = {}, first
    while d <= last:
        out[d] = state(x, d, q)
        d += DAY
    return out


def episodes(st):
    tot = hold = 0
    prev = None
    for d in sorted(st):
        s = st[d]
        if s is None:
            continue
        if s and prev is False:
            tot += 1
            hold += d > DEV_END
        prev = s
    return tot, hold


def run_lengths(st):
    runs, run = [], 0
    for d in sorted(st):
        s = st[d]
        if s is None:
            continue
        if s:
            run += 1
        elif run:
            runs.append(run)
            run = 0
    if run:
        runs.append(run)
    return runs


def acf1(st):
    pairs = [(1.0 if st[d] else 0.0, 1.0 if st[d + DAY] else 0.0)
             for d in sorted(st) if st[d] is not None and st.get(d + DAY) is not None]
    return pearson([p[0] for p in pairs], [p[1] for p in pairs]) if pairs else float('nan')


def btc_feats(close, d):
    try:
        return math.log(close[d - DAY] / close[d - 2 * DAY]), math.log(close[d - DAY] / close[d - 8 * DAY])
    except KeyError:
        return None


def month_changes_onchain(x):
    """{(y, m): Σ x v měsíci} pro 2019-02 … 2026-11 (jen úplné měsíce)."""
    out = {}
    for d, v in x.items():
        if date(2019, 2, 1) <= d <= date(2026, 11, 30):
            out[(d.year, d.month)] = out.get((d.year, d.month), 0.0) + v
    return out


def month_changes_llama(series):
    """{(y, m): S(1. den dalšího měsíce) − S(1. den měsíce)} z {date: S}."""
    out = {}
    y, m = 2019, 2
    while (y, m) <= (2026, 11):
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        a, b = series.get(date(y, m, 1)), series.get(date(ny, nm, 1))
        if a is not None and b is not None:
            out[(y, m)] = b - a
        y, m = ny, nm
    return out


def parse_llama(payload):
    out = {}
    for r in payload:
        try:
            d = datetime.fromtimestamp(int(r['date']), tz=timezone.utc).date()
            v = float(r['totalCirculating']['peggedUSD'])
        except (KeyError, TypeError, ValueError):
            continue
        if math.isfinite(v):
            out[d] = v
    return out


def mapping_check(chain_x, llama):
    """Korelace měsíčních změn on-chain vs DefiLlama (součet + po řetězcích) a relativní chyba za období."""
    res = {}
    on_tot, ll_tot = {}, {}
    for ch in chain_x:
        on, ll = month_changes_onchain(chain_x[ch]), month_changes_llama(llama.get(ch, {}))
        ks = sorted(set(on) & set(ll))
        for k in ks:
            on_tot[k] = on_tot.get(k, 0.0) + on[k]
            ll_tot[k] = ll_tot.get(k, 0.0) + ll[k]
        s_on, s_ll = sum(on[k] for k in ks), sum(ll[k] for k in ks)
        res[ch] = {'months': len(ks), 'corr': _r(pearson([on[k] for k in ks], [ll[k] for k in ks])),
                   'sum_onchain': round(s_on), 'sum_llama': round(s_ll),
                   'rel_err': _r((s_on - s_ll) / abs(s_ll)) if s_ll else None}
    common = sorted(k for k in on_tot if all(k in month_changes_llama(llama.get(ch, {})) for ch in chain_x))
    res['total'] = {'months': len(common),
                    'corr': _r(pearson([on_tot[k] for k in common], [ll_tot[k] for k in common]))}
    return res


def _r(v, n=6):
    return None if v is None or (isinstance(v, float) and not math.isfinite(v)) else round(v, n)


def analyze(chain_x, close, llama=None, step0_true=None):
    x = combine(list(chain_x.values()))
    st = states(x)
    days = len(st)
    valid = [d for d, s in st.items() if s is not None]
    tdays = [d for d in valid if st[d]]
    ep_tot, ep_hold = episodes(st)
    xs, r1s, r7s = [], [], []
    for d in valid:
        f = btc_feats(close, d)
        if f is not None and (d - DAY) in x:
            xs.append(x[d - DAY])
            r1s.append(f[0])
            r7s.append(f[1])
    runs = run_lengths(st)
    res = {
        'days': days, 'valid': len(valid), 'coverage': _r(len(valid) / days),
        'true': len(tdays), 'true_dev': sum(1 for d in tdays if d <= DEV_END),
        'true_hold': sum(1 for d in tdays if d > DEV_END),
        'episodes': ep_tot, 'episodes_dev': ep_tot - ep_hold, 'episodes_hold': ep_hold,
        'n_rho': len(xs), 'rho_r1': _r(spearman(xs, r1s), 9), 'rho_r7': _r(spearman(xs, r7s), 9),
        'acf1_true': _r(acf1(st)),
        'runs': {'mean': _r(sum(runs) / len(runs)) if runs else 0.0, 'max': max(runs) if runs else 0,
                 'hist_1_2_3_4plus': [sum(1 for r in runs if r == 1), sum(1 for r in runs if r == 2),
                                      sum(1 for r in runs if r == 3), sum(1 for r in runs if r >= 4)]},
        'zero_share_x': _r(sum(1 for d in valid if x.get(d - DAY) == 0) / len(valid)) if valid else None,
        'descriptive_pct': {},
    }
    for q in DESCRIPTIVE_PCT:
        e_t, e_h = episodes(states(x, q))
        res['descriptive_pct'][str(int(q))] = {'episodes': e_t, 'episodes_hold': e_h}
    if step0_true is not None:
        a, b = set(tdays), set(step0_true)
        res['jaccard_vs_step0'] = _r(len(a & b) / len(a | b)) if (a | b) else None
    res['mapping'] = mapping_check(chain_x, llama) if llama is not None else None
    res['verdict'] = gate(res)
    return res, st


def gate(res):
    if res.get('blocked') or res['coverage'] < MIN_COVERAGE or res['n_rho'] < MIN_NRHO_SHARE * res['valid']:
        return 'DATA_BLOCKED'
    m = (res.get('mapping') or {}).get('total', {}).get('corr')
    if m is None or m < MIN_MAP_CORR:
        return 'MAPPING_SUSPECT'
    if res['episodes'] < GATE_EPI_TOTAL or res['episodes_hold'] < GATE_EPI_HOLD:
        return 'POWER_NO-GO'
    if max(abs(res['rho_r1']), abs(res['rho_r7'])) >= RHO_MAX:
        return 'NO-GO_OVERLAP'
    return 'GO_PERF_PROTOCOL'


# ---------- síť (jen Actions) ----------
UA = {'User-Agent': 'xrp-bot-v6-paper-research/1.0', 'Content-Type': 'application/json', 'Accept': 'application/json'}


def _http(url, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=UA, method='POST' if data else 'GET')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


class Eth:
    def __init__(self):
        self.calls = 0
        self.used = {}

    def rpc(self, method, params, endpoints=None):
        err = ''
        for ep in endpoints or ETH_RPCS:
            for i in range(2):
                try:
                    self.calls += 1
                    r = _http(ep, {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})
                    if 'error' in r:
                        raise RuntimeError(str(r['error'])[:200])
                    self.used[ep] = self.used.get(ep, 0) + 1
                    return r['result']
                except Exception as e:  # noqa: BLE001
                    err = (err + ' | ' if err else '') + f'{ep}: {str(e)[:160]}'
                    time.sleep(1 + 2 * i)
        raise RuntimeError(err)

    def block_ts(self, n):
        return int(self.rpc('eth_getBlockByNumber', [hex(n), False])['timestamp'], 16)

    def block_ts_batch(self, nums, endpoints=None):
        """Dávka eth_getBlockByNumber; při jakékoli vadě odpovědi po jednom (stejný výsledek, jen pomaleji)."""
        body = [{'jsonrpc': '2.0', 'id': i, 'method': 'eth_getBlockByNumber', 'params': [hex(n), False]}
                for i, n in enumerate(nums)]
        for ep in endpoints or ETH_RPCS:
            try:
                self.calls += 1
                r = _http(ep, body)
                if isinstance(r, list) and len(r) == len(nums) and all(x.get('result') for x in r):
                    self.used[ep] = self.used.get(ep, 0) + 1
                    return {nums[x['id']]: int(x['result']['timestamp'], 16) for x in r}
            except Exception:  # noqa: BLE001
                time.sleep(1)
        return {n: int(self.rpc('eth_getBlockByNumber', [hex(n), False], endpoints)['timestamp'], 16) for n in nums}

    def call_batch(self, calls, block, endpoints=None):
        """Dávka eth_call v jednom bloku (DODATEK 2); při vadě po jednom. Prázdný výsledek '0x' = chyba (ne 0)."""
        body = [{'jsonrpc': '2.0', 'id': i, 'method': 'eth_call', 'params': [c, hex(block)]} for i, c in enumerate(calls)]
        for ep in endpoints or ETH_RPCS:
            try:
                self.calls += 1
                r = _http(ep, body)
                if isinstance(r, list) and len(r) == len(calls) and \
                        all(isinstance(x.get('result'), str) and len(x['result']) > 2 for x in r):
                    self.used[ep] = self.used.get(ep, 0) + 1
                    return [x['result'] for x in sorted(r, key=lambda x: x['id'])]
            except Exception:  # noqa: BLE001
                time.sleep(1)
        out = []
        for c in calls:
            v = self.rpc('eth_call', [c, hex(block)], endpoints)
            if not isinstance(v, str) or len(v) <= 2:
                raise RuntimeError(f'eth_call prázdný výsledek v bloku {block}')
            out.append(v)
        return out

    def block_at(self, ts):
        """Nejmenší blok s timestamp ≥ ts."""
        lo, hi = 1, int(self.rpc('eth_blockNumber', []), 16)
        while lo < hi:
            mid = (lo + hi) // 2
            if self.block_ts(mid) < ts:
                lo = mid + 1
            else:
                hi = mid
        return lo

    def logs(self, frm, to, topics, log):
        out, cur, size = [], frm, 50_000
        while cur <= to:
            end = min(to, cur + size - 1)
            try:
                res = self.rpc('eth_getLogs', [{'address': ETH_USDT, 'fromBlock': hex(cur), 'toBlock': hex(end),
                                                'topics': topics}])
                out.extend(res)
                cur = end + 1
                if len(res) < 2000:
                    size = min(size * 2, 500_000)
            except RuntimeError as e:
                if size <= 1000:
                    raise RuntimeError(f'getLogs {cur}-{end} nedotaženo: {e}')
                size //= 2
                log(f'  getLogs halve -> {size} ({str(e)[:120]})')
        return out


BLOCKSCOUT = 'https://eth.blockscout.com/api'   # DODATEK 1: keyless Etherscan-kompatibilní API (s timeStamp bloku)
BS_CAP = 1000


def _hex(v):
    v = str(v or '').strip()
    return 0 if v in ('', '0x') else int(v, 16) if v.lower().startswith('0x') else int(v)


def parse_blockscout(js):
    """Seznam logů z odpovědi Blockscout getLogs; prázdný výsledek = []; jinak chyba ⇒ RuntimeError."""
    res = js.get('result')
    if isinstance(res, list):
        return res
    msg = str(js.get('message', ''))
    if js.get('status') == '0' and ('no logs' in msg.lower() or 'no records' in msg.lower()) and not res:
        return []
    raise RuntimeError(f'blockscout: {msg[:120]} {str(res)[:120]}')


def _bs_get(params, log):
    q = '&'.join(f'{k}={v}' for k, v in params.items())
    err = None
    for i in range(5):
        try:
            time.sleep(0.25)
            return parse_blockscout(_http(f'{BLOCKSCOUT}?{q}', timeout=120))
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f'blockscout {q[:160]}: {err}')


def blockscout_logs(frm, to, topics, log):
    """Všechny logy USDT v [frm, to] pro topics {0: t0, 1: t1 | 2: t2}; rozsah se půlí, dokud výsledek < BS_CAP."""
    base = {'module': 'logs', 'action': 'getLogs', 'address': ETH_USDT, 'topic0': topics[0]}
    for k in (1, 2):
        if topics.get(k):
            base[f'topic{k}'] = topics[k]
            base[f'topic0_{k}_opr'] = 'and'
    out, cur, size = [], frm, 500_000
    while cur <= to:
        end = min(to, cur + size - 1)
        res = _bs_get({**base, 'fromBlock': cur, 'toBlock': end}, log)
        if len(res) >= BS_CAP:
            if size <= 1:
                raise RuntimeError(f'blockscout: > {BS_CAP} logů v jednom bloku {cur}')
            size = max(1, size // 4)
            continue
        out.extend(res)
        cur = end + 1
        if len(res) < BS_CAP // 4:
            size = min(size * 2, 2_000_000)
    return out


def fetch_eth(outdir, log):
    """DODATEK 2: jen archivní stav (eth_getLogs/Blockscout selhaly 2× — §6 úlohy, neopakovat)."""
    return fetch_eth_state(outdir, log)


def fetch_eth_blockscout(outdir, log):
    eth = Eth()
    t0 = int(datetime(2018, 12, 31, 23, 30, tzinfo=timezone.utc).timestamp())
    t1 = int(datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc).timestamp())
    owner = '0x' + eth.rpc('eth_call', [{'to': ETH_USDT, 'data': '0x8da5cb5b'}, 'latest'])[-40:].lower()
    treasury = sorted({ETH_TREASURY, owner})
    b0, b1 = eth.block_at(t0), eth.block_at(t1) - 1
    log(f'ETH (blockscout) owner {owner}, bloky {b0}..{b1}')
    raw = []
    for a in treasury:
        pad = '0x' + '0' * 24 + a[2:]
        raw += blockscout_logs(b0, b1, {0: TOPIC_TRANSFER, 1: pad}, log)
        log(f'  from {a}: {len(raw)}')
        raw += blockscout_logs(b0, b1, {0: TOPIC_TRANSFER, 2: pad}, log)
        log(f'  to {a}: {len(raw)}')
    raw += blockscout_logs(b0, b1, {0: TOPIC_DBF}, log)
    log(f'  +DBF: {len(raw)}')
    seen, events = set(), []
    for lg in raw:
        n, idx = _hex(lg['blockNumber']), _hex(lg.get('logIndex'))
        k = (lg['transactionHash'], idx)
        if k in seen:
            continue
        seen.add(k)
        ts = _hex(lg['timeStamp'])
        tp = [t for t in lg['topics'] if t]
        if tp[0].lower() == TOPIC_TRANSFER:
            events.append({'kind': 'transfer', 'ts': ts, 'block': n, 'tx': lg['transactionHash'], 'idx': idx,
                           'from': '0x' + tp[1][-40:].lower(), 'to': '0x' + tp[2][-40:].lower(),
                           'amount': str(int(lg['data'], 16))})
        elif tp[0].lower() == TOPIC_DBF:
            d = lg['data'][2:]
            events.append({'kind': 'dbf', 'ts': ts, 'block': n, 'tx': lg['transactionHash'], 'idx': idx,
                           'user': '0x' + d[24:64].lower(), 'amount': str(int(d[64:128], 16))})
    events.sort(key=lambda e: (e['block'], e['idx']))
    return {'chain': 'ETH', 'source': 'blockscout', 'owner': owner, 'treasury': treasury, 'blocks': [b0, b1],
            'rpc_calls': eth.calls, 'endpoints_used': eth.used}, events


def fetch_eth_rpc(outdir, log):
    eth = Eth()
    t0 = int(datetime(2018, 12, 31, 23, 30, tzinfo=timezone.utc).timestamp())
    t1 = int(datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc).timestamp())
    owner = '0x' + eth.rpc('eth_call', [{'to': ETH_USDT, 'data': '0x8da5cb5b'}, 'latest'])[-40:].lower()
    treasury = sorted({ETH_TREASURY, owner})
    b0, b1 = eth.block_at(t0), eth.block_at(t1) - 1
    log(f'ETH owner {owner}, bloky {b0}..{b1}')
    pads = ['0x' + '0' * 24 + a[2:] for a in treasury]
    raw = []
    raw += eth.logs(b0, b1, [TOPIC_TRANSFER, pads], log)
    log(f'  from-T logs {len(raw)}')
    raw += eth.logs(b0, b1, [TOPIC_TRANSFER, None, pads], log)
    log(f'  +to-T logs {len(raw)}')
    raw += eth.logs(b0, b1, [TOPIC_DBF], log)
    log(f'  +DBF logs {len(raw)}')
    seen, uniq = set(), []
    for lg in raw:
        k = (lg['transactionHash'], lg['logIndex'])
        if k not in seen:
            seen.add(k)
            uniq.append(lg)
    ts = {}
    for lg in uniq:
        if lg.get('blockTimestamp'):
            ts[int(lg['blockNumber'], 16)] = int(lg['blockTimestamp'], 16)
    missing = sorted({int(lg['blockNumber'], 16) for lg in uniq} - set(ts))
    log(f'  timestampy z logů {len(ts)}, dotahuji {len(missing)}')
    for i in range(0, len(missing), 50):
        ts.update(eth.block_ts_batch(missing[i:i + 50]))
        if i % 5000 == 0:
            log(f'    ts {i}/{len(missing)}')
    events = []
    for lg in uniq:
        n = int(lg['blockNumber'], 16)
        t0_ = lg['topics'][0].lower()
        if t0_ == TOPIC_TRANSFER:
            events.append({'kind': 'transfer', 'ts': ts[n], 'block': n, 'tx': lg['transactionHash'],
                           'idx': int(lg['logIndex'], 16), 'from': '0x' + lg['topics'][1][-40:].lower(),
                           'to': '0x' + lg['topics'][2][-40:].lower(), 'amount': str(int(lg['data'], 16))})
        elif t0_ == TOPIC_DBF:
            d = lg['data'][2:]
            events.append({'kind': 'dbf', 'ts': ts[n], 'block': n, 'tx': lg['transactionHash'],
                           'idx': int(lg['logIndex'], 16), 'user': '0x' + d[24:64].lower(),
                           'amount': str(int(d[64:128], 16))})
    events.sort(key=lambda e: (e['block'], e['idx']))
    return {'chain': 'ETH', 'owner': owner, 'treasury': treasury, 'blocks': [b0, b1], 'rpc_calls': eth.calls,
            'endpoints_used': eth.used}, events


# ---------- DODATEK 2 (běh #292): Ethereum ze STAVU (archivní eth_call), ne z eth_getLogs ----------
# Probe vlna 3 (Actions 51714227583, research/p3-host-probe-20261224 @ výsledek): archivní eth_call v bloku 7 000 000
# vrátil shodné totalSupply i balanceOf(Treasury) na 4 bezklíčových endpointech (pořadí podle latence).
ETH_ARCHIVE_RPCS = ['https://eth.drpc.org', 'https://eth-mainnet.public.blastapi.io', 'https://eth-pokt.nodies.app',
                    'https://cloudflare-eth.com']
SEL_TOTAL_SUPPLY, SEL_BALANCE_OF, SEL_OWNER = '0x18160ddd', '0x70a08231', '0x8da5cb5b'
STATE_BUDGET_S = 190 * 60


def boundary_ts(x):
    """Hranice okna dne x: x 00:00 UTC − 30 min (unix s)."""
    return int(datetime(x.year, x.month, x.day, tzinfo=timezone.utc).timestamp()) - FINALITY_S


def circ_from_state(total_supply, balances):
    """Oběh řetězce ve stavu bloku: totalSupply − Σ balanceOf(T) (int, jednotky × 10^6)."""
    return int(total_supply) - sum(int(b) for b in balances)


def daily_from_state(rows, first=FETCH_FIRST, last=FETCH_LAST):
    """rows: {x_iso: {'total': str, 'bal': [str,...]}} pro hranice x = first … last+1.
    ΔC(x) = C(stav po posledním bloku s ts < b(x+1)) − C(stav po posledním bloku s ts < b(x)) = toky v okně finality x.
    Chybějící hranice ⇒ den chybí (žádné 0)."""
    out, d = {}, first
    while d <= last:
        a, b = rows.get(d.isoformat()), rows.get((d + DAY).isoformat())
        if a is not None and b is not None:
            out[d] = (circ_from_state(b['total'], b['bal']) - circ_from_state(a['total'], a['bal'])) / 1e6
        d += DAY
    return out


def last_block_before(ts_fn, target, lo, hi, k=16):
    """Největší blok n v [lo, hi] s ts(n) < target; předpoklad ts(lo) < target ≤ ts(hi).
    k-ární hledání: ts_fn(list_bloků) → {blok: ts} (jedna dávka na krok)."""
    while hi - lo > 1:
        step = max(1, (hi - lo) // k)
        cand = list(range(lo + step, hi, step))[:k]
        t = ts_fn(cand)
        for n in cand:
            if t[n] < target:
                lo = n
            else:
                hi = n
                break
    return lo


def _bal_data(a):
    return SEL_BALANCE_OF + a[2:].lower().rjust(64, '0')


def fetch_eth_state(outdir, log, eth=None, first=FETCH_FIRST, last=FETCH_LAST):
    t_start = time.time()
    eth = eth or Eth()
    ep = ETH_ARCHIVE_RPCS
    owner = '0x' + eth.rpc('eth_call', [{'to': ETH_USDT, 'data': SEL_OWNER}, 'latest'], ep)[-40:].lower()
    treasury = sorted({ETH_TREASURY, owner})
    head = int(eth.rpc('eth_blockNumber', [], ep), 16)
    cache = {}

    def ts_fn(nums):
        need = [n for n in nums if n not in cache]
        if need:
            cache.update(eth.block_ts_batch(need, ep))
        return {n: cache[n] for n in nums}

    def ts1(n):
        return ts_fn([n])[n]

    log(f'ETH (archivní stav) owner {owner}, head {head}, endpointy {ep}')
    rows, prev, rate = {}, None, 1 / 13.0
    x = first
    while x <= last + DAY:
        if time.time() - t_start > STATE_BUDGET_S:
            _save_gz(f'{outdir}/state_eth_partial.json.gz', rows)
            raise RuntimeError(f'časový rozpočet vyčerpán u hranice {x} ({len(rows)} hotovo; částečně uloženo)')
        tgt = boundary_ts(x)
        if prev is None:
            lo, hi = 1, head
        else:
            guess = prev[0] + max(1, int((tgt - prev[1]) * rate))
            lo, hi = max(prev[0], guess - 400), min(head, guess + 400)
            while ts1(lo) >= tgt:
                lo = max(prev[0], lo - 4000)
            while ts1(hi) < tgt:
                hi = min(head, hi + 4000)
        b = last_block_before(ts_fn, tgt, lo, hi)
        tb, tn = ts1(b), ts1(b + 1)
        if not (tb < tgt <= tn):
            raise RuntimeError(f'hranice {x}: blok {b} ts {tb}/{tn} nesplňuje ts < {tgt} ≤ ts(b+1)')
        calls = [{'to': ETH_USDT, 'data': SEL_TOTAL_SUPPLY}] + [{'to': ETH_USDT, 'data': _bal_data(a)} for a in treasury]
        res = eth.call_batch(calls, b, ep)
        rows[x.isoformat()] = {'block': b, 'ts': tb, 'ts_next': tn, 'total': str(int(res[0], 16)),
                               'bal': [str(int(r, 16)) for r in res[1:]]}
        if prev is not None and tb > prev[1]:
            rate = (b - prev[0]) / (tb - prev[1])
        prev = (b, tb)
        if x.day == 1 and x.month in (1, 7):
            log(f'  {x} blok {b} ({len(rows)} hranic, {eth.calls} volání, {int(time.time() - t_start)} s)')
        x += DAY
    meta = {'chain': 'ETH', 'source': 'archive_state', 'owner': owner, 'treasury': treasury,
            'blocks': [rows[first.isoformat()]['block'], rows[(last + DAY).isoformat()]['block']],
            'boundaries': len(rows), 'rpc_calls': eth.calls, 'endpoints_used': eth.used}
    return meta, rows


def _tron_get(path, log):
    err = None
    for i in range(6):
        try:
            time.sleep(0.35)
            return _http(TRONGRID + path)
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f'TronGrid {path[:120]}: {err}')


def _month_bounds():
    y, m = 2018, 12
    while (y, m) <= (2026, 11):
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        a = datetime(y, m, 1, tzinfo=timezone.utc)
        b = datetime(ny, nm, 1, tzinfo=timezone.utc)
        if (y, m) == (2018, 12):
            a = datetime(2018, 12, 31, 23, 30, tzinfo=timezone.utc)
        if (ny, nm) == (2026, 12):
            b = datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc)
        yield int(a.timestamp() * 1000), int(b.timestamp() * 1000)
        y, m = ny, nm


def fetch_tron(outdir, log):
    r = _http(TRONGRID + '/wallet/triggerconstantcontract',
              {'owner_address': TRON_TREASURY, 'contract_address': TRON_USDT, 'function_selector': 'owner()',
               'parameter': '', 'visible': True})
    owner = tron_hex_to_b58(r['constant_result'][0])
    treasury = sorted({TRON_TREASURY, owner})
    log(f'TRON owner {owner}')
    seen, events, pages = set(), [], 0
    for addr in treasury:
        for a, b in _month_bounds():
            fp = ''
            while True:
                q = (f'/v1/accounts/{addr}/transactions/trc20?only_confirmed=true&limit=200&contract_address={TRON_USDT}'
                     f'&min_timestamp={a}&max_timestamp={b - 1}&order_by=block_timestamp,asc')
                js = _tron_get(q + (f'&fingerprint={fp}' if fp else ''), log)
                if not js.get('success', True):
                    raise RuntimeError(f'TronGrid success=false {addr} {a}')
                pages += 1
                for it in js.get('data', []):
                    if it.get('type', 'Transfer') != 'Transfer':
                        continue
                    k = (it['transaction_id'], it['from'], it['to'], it['value'])
                    if k in seen:
                        continue
                    seen.add(k)
                    events.append({'kind': 'transfer', 'ts': int(it['block_timestamp']) // 1000,
                                   'tx': it['transaction_id'], 'from': it['from'], 'to': it['to'],
                                   'amount': str(int(it['value']))})
                fp = (js.get('meta') or {}).get('fingerprint') or ''
                if not fp:
                    break
        log(f'  {addr}: události {len(events)}, stránky {pages}')
    a0, b0 = next(_month_bounds())[0], int(datetime(2026, 11, 30, 23, 30, tzinfo=timezone.utc).timestamp() * 1000)
    fp, n_dbf = '', 0
    while True:
        q = (f'/v1/contracts/{TRON_USDT}/events?event_name=DestroyedBlackFunds&only_confirmed=true&limit=200'
             f'&min_block_timestamp={a0}&max_block_timestamp={b0 - 1}&order_by=block_timestamp,asc')
        js = _tron_get(q + (f'&fingerprint={fp}' if fp else ''), log)
        if not js.get('success', True):
            raise RuntimeError('TronGrid DBF success=false')
        for it in js.get('data', []):
            res = it.get('result', {})
            u = res.get('_blackListedUser') or res.get('0') or ''
            user = tron_hex_to_b58(u) if u.lower().startswith(('0x', '41')) and len(u) >= 40 else u
            amt = res.get('_balance') or res.get('1')
            events.append({'kind': 'dbf', 'ts': int(it['block_timestamp']) // 1000, 'tx': it['transaction_id'],
                           'user': user, 'amount': str(int(amt))})
            n_dbf += 1
        fp = (js.get('meta') or {}).get('fingerprint') or ''
        if not fp:
            break
    log(f'  DBF {n_dbf}')
    events.sort(key=lambda e: (e['ts'], e['tx']))
    return {'chain': 'TRON', 'owner': owner, 'treasury': treasury, 'pages': pages, 'dbf': n_dbf}, events


def _save_gz(path, obj):
    raw = gzip.compress(json.dumps(obj, separators=(',', ':')).encode(), mtime=0)
    open(path, 'wb').write(raw)
    return hashlib.sha256(raw).hexdigest()


def load_btc():
    raw = open(BTC_FILE, 'rb').read()
    if hashlib.sha256(raw).hexdigest() != BTC_SHA:
        raise RuntimeError('BTC SHA mismatch')
    close = {}
    for line in gzip.decompress(raw).decode().splitlines():
        d, c = line.split(',')
        close[date.fromisoformat(d)] = float(c)
    return close


def step0_true_days():
    """TRUE dny kroku 0 (ne-PIT DefiLlama) jen pro popisný Jaccard."""
    import importlib.util
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'usdt_mint_flow_step0', 'audit.py')
    spec = importlib.util.spec_from_file_location('usdt_step0_audit', p)
    a0 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(a0)
    sup = a0.parse_supply(json.loads(gzip.open(STEP0_LLAMA).read()))
    g, _ = a0.growth(sup)
    out, d = [], START
    while d <= END:
        if a0.state(g, d):
            out.append(d)
        d += DAY
    return out


def run(outdir):
    os.makedirs(outdir, exist_ok=True)
    logf = open(f'{outdir}/log.txt', 'w')

    def log(m):
        line = f'{datetime.now(timezone.utc):%H:%M:%S} {m}'
        print(line, flush=True)
        logf.write(line + '\n')
        logf.flush()

    sources, blocked = {'btc': {'file': BTC_FILE, 'sha256': BTC_SHA}}, []
    reuse = json.load(open(f'{REUSE_DIR}/sources.json')) if os.path.exists(f'{REUSE_DIR}/sources.json') else {}
    for name, fn in (('ETH', fetch_eth), ('TRON', fetch_tron)):
        meta = reuse.get(name, {})
        src_file = f'{REUSE_DIR}/events_{name.lower()}.json.gz'
        if meta.get('sha256') and os.path.exists(src_file):     # DODATEK 1: znovupoužití úplně staženého řetězce
            raw = open(src_file, 'rb').read()
            if hashlib.sha256(raw).hexdigest() == meta['sha256']:
                open(f'{outdir}/events_{name.lower()}.json.gz', 'wb').write(raw)
                sources[name] = {**meta, 'reused_from': src_file}
                log(f'{name}: znovupoužito {src_file} (SHA OK)')
                continue
        try:
            meta, ev = fn(outdir, log)
            if meta.get('source') == 'archive_state':          # DODATEK 2
                meta['sha256'] = _save_gz(f'{outdir}/state_eth.json.gz', ev)
            else:
                meta['events'] = len(ev)
                meta['sha256'] = _save_gz(f'{outdir}/events_{name.lower()}.json.gz', ev)
            sources[name] = meta
        except Exception as e:  # noqa: BLE001
            log(f'{name} BLOCKED: {e}')
            sources[name] = {'blocked': str(e)[:500]}
            blocked.append(name)
    llama = {}
    for ch, key in (('Ethereum', 'ETH'), ('Tron', 'TRON')):
        try:
            req = urllib.request.Request(LLAMA_CHAIN.format(ch), headers={'User-Agent': UA['User-Agent']})
            raw = urllib.request.urlopen(req, timeout=120).read()
            open(f'{outdir}/llama_{key.lower()}.json.gz', 'wb').write(gzip.compress(raw, mtime=0))
            sources[f'llama_{key}'] = {'url': LLAMA_CHAIN.format(ch), 'sha256': hashlib.sha256(raw).hexdigest()}
        except Exception as e:  # noqa: BLE001
            log(f'llama {ch}: {e}')
            sources[f'llama_{key}'] = {'error': str(e)[:300]}
    json.dump(sources, open(f'{outdir}/sources.json', 'w'), indent=1, ensure_ascii=False)
    logf.close()
    return do_analyze(outdir)


def do_analyze(outdir):
    sources = json.load(open(f'{outdir}/sources.json'))
    zero = {'ETH': ETH_ZERO, 'TRON': TRON_ZERO}
    chain_x, llama, blocked = {}, {}, []
    for ch in ('ETH', 'TRON'):
        meta = sources.get(ch, {})
        if meta.get('blocked') or 'sha256' not in meta:
            blocked.append(ch)
            continue
        state = meta.get('source') == 'archive_state'          # DODATEK 2
        raw = open(f'{outdir}/' + ('state_eth.json.gz' if state else f'events_{ch.lower()}.json.gz'), 'rb').read()
        assert hashlib.sha256(raw).hexdigest() == meta['sha256'], f'{ch} SHA mismatch'
        obj = json.loads(gzip.decompress(raw))
        chain_x[ch] = daily_from_state(obj) if state else daily(obj, set(meta['treasury']), zero[ch])
        p = f'{outdir}/llama_{ch.lower()}.json.gz'
        if os.path.exists(p):
            llama[ch] = parse_llama(json.loads(gzip.open(p).read()))
    close = load_btc()
    if blocked:
        res = {'verdict': 'DATA_BLOCKED', 'blocked_chains': blocked}
    else:
        res, _ = analyze(chain_x, close, llama if len(llama) == 2 else None, step0_true_days())
    res['blocked_chains'] = blocked
    json.dump(res, open(f'{outdir}/step0b.json', 'w'), indent=1, ensure_ascii=False, default=str)
    print(json.dumps(res, ensure_ascii=False, default=str))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['run', 'analyze'])
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args(argv)
    (run if a.cmd == 'run' else do_analyze)(a.outdir)


if __name__ == '__main__':
    main()
