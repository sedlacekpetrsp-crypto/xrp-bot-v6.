"""USDT_TRON_FLOW_1D krok 0c: dobová PIT mapa emitenta USDT na Tronu (PROTOCOL_0C.md, FROZEN).

PAPER research only. Žádné budoucí výnosy, žádný P&L, žádné objednávky, žádné secrets, žádné placené API.

Režimy (z kořene repozitáře):
  fetch    (jen Actions, síť TronGrid bez klíče): Issue/Redeem události kontraktu → volající (owner) každé transakce →
           dobová množina emitenta; transfery nových adres (měsíční okna); sonda úplnosti (nativní transakce adres T
           volající kontrakt USDT) → DIR/issuers.json, DIR/events_extra.json.gz, DIR/probe.json
  analyze  (offline): sloučí frozen události 0b + events_extra, PIT množina T(t), frozen jádro 0b analyze(),
           brána = frozen gate() kroku 0 (audit_tron.py) + předbrány §4 → DIR/step0c.json
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STEP0 = 'research/usdt_tron_flow_step0/audit_tron.py'
STEP0_FROZEN = 'research/usdt_tron_flow_step0/FROZEN.sha256'
BASE_T = ('TKHuVq1oKVruCGLvqVexFs6dawKv6fQgFs', 'TBPxhVAsuzoFnKyXtc1o2UySEydPHgATto')
PROBE_FIRST_MS, PROBE_LAST_MS = 1546299000000, 1588017600000   # 2018-12-31 23:30 UTC … 2020-04-27 20:00 UTC


def sha(b):
    return hashlib.sha256(b).hexdigest()


def _load(path, frozen, name):
    want = dict(reversed(line.split()) for line in open(os.path.join(ROOT, frozen)))
    raw = open(os.path.join(ROOT, path), 'rb').read()
    if sha(raw) != want[path]:
        raise RuntimeError(f'INVALID_RUN: frozen {path} změněn')
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load_step0():
    s0 = _load(STEP0, STEP0_FROZEN, 'usdt_tron_step0')
    return s0, s0.load_core()


# ---------- čisté funkce (testované offline) ----------
def issuer_first_seen(calls, base=BASE_T):
    """calls: [{'ts': s, 'caller': addr}] Issue/Redeem → {addr: první ts}; base adresy od -∞ (0)."""
    out = {a: 0 for a in base}
    for c in sorted(calls, key=lambda c: c['ts']):
        a = c.get('caller')
        if a and a not in out:
            out[a] = int(c['ts'])
    return out


def treasury_at(first_seen, ts):
    return {a for a, t0 in first_seen.items() if t0 <= ts}


def merge_events(base_events, extra_events):
    """Sjednocení podle klíče (kind, tx, from, to, user, amount); pořadí dle (ts, tx)."""
    seen, out = set(), []
    for e in list(base_events) + list(extra_events):
        k = (e.get('kind'), e.get('tx'), e.get('from'), e.get('to'), e.get('user'), str(e.get('amount')))
        if k in seen:
            continue
        seen.add(k)
        out.append(e)
    out.sort(key=lambda e: (int(e['ts']), str(e.get('tx'))))
    return out


def daily_pit(core, events, first_seen):
    """Jako core.daily, ale T = dobová množina v okamžiku události (PIT)."""
    out = {}
    d = core.FETCH_FIRST
    while d <= core.FETCH_LAST:
        out[d] = 0
        d += core.DAY
    for ev in events:
        x = core.day_of(ev['ts'])
        if core.FETCH_FIRST <= x <= core.FETCH_LAST:
            out[x] += core.event_delta(ev, treasury_at(first_seen, int(ev['ts'])), core.TRON_ZERO)
    return {k: v / 1e6 for k, v in out.items()}


def pregate(issuers, probe):
    """§4 předbrány: zdroj mapy nedostupný / prokázaná mezera historie TronGrid ⇒ DATA_BLOCKED (None = pokračovat)."""
    if not issuers or issuers.get('n_issue_events', 0) < 1 or issuers.get('callers_unresolved', 1) > 0:
        return 'DATA_BLOCKED'
    if probe and probe.get('gap_months'):
        return 'DATA_BLOCKED'
    return None


# ---------- síť (jen Actions) ----------
def _contract_events(core, name, log):
    out = []
    for a, b in core._month_bounds():
        fp = ''
        while True:
            q = (f'/v1/contracts/{core.TRON_USDT}/events?event_name={name}&only_confirmed=true&limit=200'
                 f'&min_block_timestamp={a}&max_block_timestamp={b - 1}&order_by=block_timestamp,asc')
            js = core._tron_get(q + (f'&fingerprint={fp}' if fp else ''), log)
            if not js.get('success', True):
                raise RuntimeError(f'TronGrid {name} success=false')
            for it in js.get('data', []):
                out.append({'event': name, 'ts': int(it['block_timestamp']) // 1000, 'tx': it['transaction_id']})
            fp = (js.get('meta') or {}).get('fingerprint') or ''
            if not fp:
                break
    log(f'  {name}: {len(out)}')
    return out


def _caller(core, tx, log):
    err = None
    for i in range(6):
        try:
            time.sleep(0.35)
            js = core._http(core.TRONGRID + '/wallet/gettransactionbyid', {'value': tx, 'visible': True})
            return js['raw_data']['contract'][0]['parameter']['value']['owner_address']
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(3 * (i + 1))
    log(f'  caller unresolved {tx}: {err}')
    return None


def _account_transfers(core, addr, log):
    events, seen = [], set()
    for a, b in core._month_bounds():
        fp = ''
        while True:
            q = (f'/v1/accounts/{addr}/transactions/trc20?only_confirmed=true&limit=200&contract_address={core.TRON_USDT}'
                 f'&min_timestamp={a}&max_timestamp={b - 1}&order_by=block_timestamp,asc')
            js = core._tron_get(q + (f'&fingerprint={fp}' if fp else ''), log)
            if not js.get('success', True):
                raise RuntimeError(f'TronGrid success=false {addr} {a}')
            for it in js.get('data', []):
                if it.get('type', 'Transfer') != 'Transfer':
                    continue
                k = (it['transaction_id'], it['from'], it['to'], it['value'])
                if k in seen:
                    continue
                seen.add(k)
                events.append({'kind': 'transfer', 'ts': int(it['block_timestamp']) // 1000, 'tx': it['transaction_id'],
                               'from': it['from'], 'to': it['to'], 'amount': str(int(it['value']))})
            fp = (js.get('meta') or {}).get('fingerprint') or ''
            if not fp:
                break
    log(f'  {addr}: {len(events)} transferů')
    return events


def _probe(core, addrs, trc20_first, log):
    """Sonda úplnosti: měsíce 2019-01…2020-04-27, kdy adresa T volala kontrakt USDT (nativní tx), ale nemá žádný TRC-20
    transfer před svým prvním uloženým transferem ⇒ mezera historie endpointu trc20."""
    gaps, calls = [], {}
    for addr in addrs:
        fp, n = '', 0
        months = set()
        while True:
            q = (f'/v1/accounts/{addr}/transactions?only_confirmed=true&limit=200&min_timestamp={PROBE_FIRST_MS}'
                 f'&max_timestamp={PROBE_LAST_MS}&order_by=block_timestamp,asc')
            js = core._tron_get(q + (f'&fingerprint={fp}' if fp else ''), log)
            if not js.get('success', True):
                raise RuntimeError(f'TronGrid probe success=false {addr}')
            for it in js.get('data', []):
                try:
                    c = it['raw_data']['contract'][0]
                    v = c['parameter']['value']
                    ca = v.get('contract_address', '')
                except (KeyError, IndexError, TypeError):
                    continue
                if c.get('type') != 'TriggerSmartContract':
                    continue
                if ca.startswith('41') and len(ca) == 42:
                    ca = core.tron_hex_to_b58(ca)
                if ca != core.TRON_USDT:
                    continue
                ts = int(it.get('block_timestamp') or it['raw_data']['timestamp']) // 1000
                n += 1
                if trc20_first.get(addr) is None or ts < trc20_first[addr]:
                    months.add(time.strftime('%Y-%m', time.gmtime(ts)))
            fp = (js.get('meta') or {}).get('fingerprint') or ''
            if not fp:
                break
        calls[addr] = n
        gaps += [f'{addr}:{m}' for m in sorted(months)]
    log(f'  probe calls {calls}, gaps {gaps}')
    return {'usdt_calls_pre_2020_04_27': calls, 'gap_months': gaps, 'trc20_first_ts': trc20_first}


def fetch(outdir):
    os.chdir(ROOT)
    s0, core = load_step0()
    os.makedirs(outdir, exist_ok=True)
    logf = open(os.path.join(outdir, 'fetch.log'), 'a')

    def log(m):
        line = f'{time.strftime("%H:%M:%S", time.gmtime())} {m}'
        print(line, flush=True)
        logf.write(line + '\n')

    raw = open(s0.EVENTS[0], 'rb').read()
    if sha(raw) != s0.EVENTS[1]:
        raise RuntimeError('INVALID_RUN: SHA událostí 0b nesouhlasí')
    base = json.loads(gzip.decompress(raw))
    ev = []
    for name in ('Issue', 'Redeem'):
        ev += _contract_events(core, name, log)
    calls = []
    for e in ev:
        calls.append({'event': e['event'], 'ts': e['ts'], 'tx': e['tx'], 'caller': _caller(core, e['tx'], log)})
    fs = issuer_first_seen(calls)
    issuers = {'n_issue_events': sum(1 for c in calls if c['event'] == 'Issue'),
               'n_redeem_events': sum(1 for c in calls if c['event'] == 'Redeem'),
               'callers_unresolved': sum(1 for c in calls if not c['caller']),
               'first_seen': fs, 'calls': calls}
    json.dump(issuers, open(os.path.join(outdir, 'issuers.json'), 'w'), indent=1)
    extra = []
    for a in sorted(fs):
        if a not in BASE_T:
            extra += _account_transfers(core, a, log)
    with gzip.GzipFile(os.path.join(outdir, 'events_extra.json.gz'), 'wb', mtime=0) as g:
        g.write(json.dumps(extra, sort_keys=True).encode())
    allev = merge_events(base, extra)
    first = {}
    for e in allev:
        for k in ('from', 'to'):
            a = e.get(k)
            if a in fs and a not in first:
                first[a] = int(e['ts'])
    probe = _probe(core, sorted(fs), first, log)
    json.dump(probe, open(os.path.join(outdir, 'probe.json'), 'w'), indent=1)
    log(f'hotovo: issuers {len(fs)}, extra {len(extra)}')
    return 0


def analyze(outdir):
    os.chdir(ROOT)
    s0, core = load_step0()
    ev_raw = open(s0.EVENTS[0], 'rb').read()
    ll_raw = gzip.decompress(open(s0.LLAMA[0], 'rb').read())
    if sha(ev_raw) != s0.EVENTS[1] or sha(ll_raw) != s0.LLAMA[1]:
        raise RuntimeError('INVALID_RUN: SHA vstupních dat 0b nesouhlasí')
    issuers = json.load(open(os.path.join(outdir, 'issuers.json')))
    probe = json.load(open(os.path.join(outdir, 'probe.json')))
    ex_raw = open(os.path.join(outdir, 'events_extra.json.gz'), 'rb').read()
    events = merge_events(json.loads(gzip.decompress(ev_raw)), json.loads(gzip.decompress(ex_raw)))
    fs = issuers['first_seen']
    x = daily_pit(core, events, fs)
    llama = {'TRON': core.parse_llama(json.loads(ll_raw))}
    res, _ = core.analyze({'TRON': x}, core.load_btc(), llama, core.step0_true_days())
    res.pop('verdict')
    pg = pregate(issuers, probe)
    res['verdict'] = pg or s0.gate(res, core)
    res['issuers'] = {k: issuers[k] for k in ('n_issue_events', 'n_redeem_events', 'callers_unresolved', 'first_seen')}
    res['probe'] = probe
    res['identity'] = s0.identity_stats(events)
    res['inputs'] = {'events_tron': s0.EVENTS[1], 'llama_tron_raw': s0.LLAMA[1], 'btc': core.BTC_SHA,
                     'events_extra': sha(ex_raw), 'issuers_json': sha(open(os.path.join(outdir, 'issuers.json'), 'rb').read())}
    json.dump(res, open(os.path.join(outdir, 'step0c.json'), 'w'), indent=1, ensure_ascii=False, default=str)
    print(json.dumps({k: res[k] for k in ('verdict', 'episodes', 'episodes_hold', 'mapping')}, default=str))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['fetch', 'analyze'])
    ap.add_argument('--outdir', required=True)
    a = ap.parse_args(argv)
    return fetch(a.outdir) if a.mode == 'fetch' else analyze(a.outdir)


if __name__ == '__main__':
    sys.exit(main())
