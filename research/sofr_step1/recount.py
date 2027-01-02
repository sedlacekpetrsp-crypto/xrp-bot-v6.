"""SOFR krok 1 — nezávislý přepočet z knihy run/trades.csv.gz + run/days.csv (R1 MAJOR 3).

Vlastní implementace (ne import bt): integrita knihy (časy/ceny značek, spojitost p1(D) = p0(D+1), drift, obrat,
náklad, net), cíle proti days.csv, exposure-matched mix po nákladech, TV, NW t, HAC t(α), outcome N_eff, Sharpe, DD,
DSR, brány G0/G0R/G2–G9, G1 (dny/forced/stale/N_eff) a verdikt. Z bt se přebírá jen deterministický blokový bootstrap
(stejný seed) na nezávisle přepočtené řadě a konstanty protokolu. MATCH ⇔ vše shodné (|Δ| ≤ 1e-9, bool/str přesně).
    python -I research/sofr_step1/bt.py recount --outdir DIR
"""
import bisect
import calendar
import csv
import gzip
import hashlib
import io
import json
import math
import os
import re
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from statistics import NormalDist

from research.sofr_step0 import step0 as S0   # FROZEN krok 0 (parser, páry, inovace, w)
from research.sofr_step1 import bt as B      # jen konstanty + block_boot_p

TOL = 1e-9
HOUR = 3_600_000
KEYS = [(v, k) for v in ('primary', 'rate_change', 'calendar') for k in (1, 2, 3)]


def _f(s):
    return float(s)


def load(outdir):
    res = json.load(open(os.path.join(outdir, 'results.json')))
    days = {r['D']: r for r in csv.DictReader(open(os.path.join(outdir, 'days.csv')))}
    led = {}
    p = os.path.join(outdir, 'trades.csv.gz')
    if os.path.exists(p):
        with gzip.open(p, 'rt') as f:
            for r in csv.DictReader(f):
                led.setdefault((r['variant'], int(r['k'])), []).append(r)
    return res, days, led


def check_ledger(led, days, errs):
    for (v, k), rows in led.items():
        drift, prev = 0.0, None
        for r in rows:
            D = r['D']
            if D not in days or days[D]['seg'] != r['seg'] or _f(days[D]['t_' + v]) != _f(r['t']):
                errs.append(f'{v}/{k} {D}: cíl/segment ≠ days.csv')
            if prev is not None and (date.fromisoformat(D) - date.fromisoformat(prev['D'])).days != 1:
                errs.append(f'{v}/{k} {D}: mezera v knize')
            if prev is not None and (prev['p1'] != r['p0'] or prev['ts1'] != r['ts0']):
                errs.append(f'{v}/{k} {D}: značka D ≠ značka D+1 předchozího dne')
            for side, day in (('0', D), ('1', None)):
                ts = datetime.fromtimestamp(int(r['ts' + side]) / 1000, timezone.utc)
                want = date.fromisoformat(D) if side == '0' else date.fromordinal(date.fromisoformat(D).toordinal() + 1)
                forced = r['f' + side] == 'True'
                if ts.date() != want or ts.minute or ts.hour < B.EXEC_H or (ts.hour != B.EXEC_H) != forced:
                    errs.append(f'{v}/{k} {D}: neplatný čas značky {side}')
            t, p0, p1 = _f(r['t']), _f(r['p0']), _f(r['p1'])
            R = p1 / p0 - 1
            g = t * R
            turn = abs(t - drift)
            net = (1 - turn * B.SIDE_COST * k) * (1 + g) - 1
            for name, val in (('drift_in', drift), ('R', R), ('gross', g), ('turn', turn), ('net', net),
                              ('cost', turn * B.SIDE_COST * k)):
                if abs(val - _f(r[name])) > TOL:
                    errs.append(f'{v}/{k} {D}: {name}')
            drift = t * (1 + R) / (1 + g) if 1 + g > 0 else 0.0
            prev = r


# ---------------------------------------------------------------- R3: integrita evidence (Dot 8310825324)
def own_months(d0, d1):
    out, y, m = [], d0.year, d0.month
    while (y, m) <= (d1.year, d1.month):
        out.append(f'{y:04d}-{m:02d}')
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def expected_days():
    """Nezávislý plán P/L dnů a cílů ze zmrazených raw CSV kroku 0 (vlastní kontrola SHA, vlastní w_rc, vlastní
    výběr řídicího rozhodnutí, stale, segment/purge a kalendářní okno). Vrací seřazený seznam (D, řádek)."""
    raw = {}
    for s in S0.SERIES:
        for n, _, _ in S0.CHUNKS:
            data = open(os.path.join(B.RAW_DIR, f'{s}_{n}.csv'), 'rb').read()
            if hashlib.sha256(data).hexdigest() != S0.REF_SHA[(s, n)]:
                raise ValueError(f'SOURCE {s}/{n}')
            raw[(s, n)] = data
    merged = [S0.merge_rows([S0.parse_csv(raw[(s, n)], s) for n, _, _ in S0.CHUNKS])[0] for s in S0.SERIES]
    inn = S0.add_weights(S0.innovations(S0.build_pairs(*merged)))
    hist, dec = [], []
    for e in inn:
        if len(hist) >= S0.WARMUP:
            win = hist[-S0.WARMUP:]
            below = sum(1 for h in win if h < e['dmed_bps'])
            eq = sum(1 for h in win if h == e['dmed_bps'])
            wrc = 1 - Fraction(2 * below + eq, 2 * S0.WARMUP)
            dec.append((e['decision'], float(e['w']), float(wrc)))
        hist.append(e['dmed_bps'])

    def seg(d):
        return 'lad' if d < B.LAD_END else ('val' if d < B.CUT else 'hold')

    out, j, D = [], 0, dec[0][0]
    while D <= B.END_D:
        while j + 1 < len(dec) and dec[j + 1][0] <= D:
            j += 1
        dd, wp, wr = dec[j]
        stale = (D - dd).days > B.STALE_MAX
        sg = seg(dd) if seg(dd) == seg(D) else 'purge'
        n_last = calendar.monthrange(D.year, D.month)[1]
        win = D.day <= 2 or D.day > n_last - (4 if D.month % 3 == 0 else 2)
        out.append((str(D), {'decision': str(dd), 'seg': sg, 'stale': str(stale),
                             't_primary': 0.0 if stale else wp, 't_rate_change': 0.0 if stale else wr,
                             't_calendar': 0.0 if win else 1.0}))
        D += timedelta(days=1)
    return out


def _fin(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def scan_finite(o, path, errs):
    if isinstance(o, dict):
        for k, v in o.items():
            scan_finite(v, f'{path}.{k}', errs)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            scan_finite(v, f'{path}[{i}]', errs)
    elif isinstance(o, float) and not math.isfinite(o):
        errs.append(f'{path}: nekonečné/NaN')


def check_days(days_rows, exp, errs):
    got = [(r['D'], r) for r in days_rows]
    if [d for d, _ in got] != [d for d, _ in exp]:
        errs.append('days.csv: množina/pořadí dní ≠ nezávislý plán')
        return
    for (d, r), (_, e) in zip(got, exp):
        if r['decision'] != e['decision'] or r['seg'] != e['seg'] or r['stale'] != e['stale'] or any(
                _fin(r[c]) != e[c] for c in ('t_primary', 't_rate_change', 't_calendar')):
            errs.append(f'days.csv {d}: ≠ nezávislý plán')


def load_marks(outdir, errs):
    marks = {}
    p = os.path.join(outdir, 'marks.csv')
    if not os.path.exists(p):
        errs.append('marks.csv chybí')
        return marks
    for r in csv.DictReader(open(p)):
        D = r['D']
        if D in marks:
            errs.append(f'marks {D}: duplicita')
        price, ts = _fin(r['price']), int(r['ts']) if r['ts'].isdigit() else None
        forced = r['forced']
        if price is None or price <= 0 or ts is None or ts % HOUR or forced not in ('True', 'False'):
            errs.append(f'marks {D}: neplatná hodnota')
            continue
        dt = datetime.fromtimestamp(ts / 1000, timezone.utc)
        if str(dt.date()) != D or dt.hour < B.EXEC_H or (dt.hour != B.EXEC_H) != (forced == 'True'):
            errs.append(f'marks {D}: čas značky')
        marks[D] = (r['price'], r['ts'], forced)
    return marks


def check_sources(res, first_d, errs):
    want = own_months(first_d, B.LAD_END)
    if res.get('phase2') is not None:
        want += [m for m in own_months(B.LAD_END, B.END_D + timedelta(days=1)) if m not in want]
    keys = [r.get('key') for r in res.get('sources', [])]
    ok = keys == [B.KEY.format(m) for m in want]
    if not ok:
        errs.append('sources: seznam měsíců ≠ očekávaný (pořadí, duplicity, chybějící)')
    for r in res.get('sources', []):
        sha = r.get('sha256') or ''
        if not (r.get('status') == 200 and r.get('match') is True and re.fullmatch(r'[0-9a-f]{64}', sha)
                and sha == r.get('checksum')):
            ok = False
            errs.append(f'sources {r.get("key")}: CHECKSUM/stav')
    return ok


def _same12(a, b):
    if not isinstance(a, dict) or not isinstance(b, dict) or set(a) != set(b):
        return False
    for k in a:
        x, y = a[k], b[k]
        if isinstance(x, bool) or isinstance(y, bool) or isinstance(x, str) or isinstance(y, str):
            if x != y:
                return False
        elif not (isinstance(x, (int, float)) and isinstance(y, (int, float)) and abs(x - y) <= 1e-12):
            return False
    return True


def check_ledger_shape(led, days_order, marks, errs):
    if sorted(led) != sorted(KEYS):
        errs.append(f'kniha: řetězce {sorted(led)} ≠ 9 očekávaných')
    for key in KEYS:
        rows = led.get(key, [])
        if [r['D'] for r in rows] != days_order:
            errs.append(f'{key}: množina/pořadí dní ≠ očekávané (chybí/duplicita/navíc)')
        for r in rows:
            D = r['D']
            D1 = str(date.fromisoformat(D) + timedelta(days=1))
            for c in ('t', 'drift_in', 'p0', 'p1', 'R', 'gross', 'turn', 'cost', 'net'):
                if _fin(r[c]) is None:
                    errs.append(f'{key} {D}: {c} není konečné číslo')
            t = _fin(r['t'])
            if t is None or not 0 <= t <= 1:
                errs.append(f'{key} {D}: váha mimo [0,1]')
            if D not in marks or D1 not in marks or (r['p0'], r['ts0'], r['f0']) != marks[D] \
                    or (r['p1'], r['ts1'], r['f1']) != marks[D1]:
                errs.append(f'{key} {D}: značka ≠ marks.csv')


def em_path(Rs, wbar, k):
    out, drift = [], wbar
    for R in Rs:
        g = wbar * R
        c = abs(wbar - drift) * B.SIDE_COST * k
        out.append(((1 - c) * (1 + g) - 1, g, c))
        drift = wbar * (1 + R) / (1 + g) if 1 + g > 0 else 0.0
    return out


def avg(x):
    return math.fsum(x) / len(x) if x else 0.0


def nw(x, L=B.NW_LAG):
    n = len(x)
    if n < 3:
        return 0.0
    m = avg(x)
    e = [a - m for a in x]
    acc = math.fsum(a * a for a in e)
    for j in range(1, L + 1):
        acc += 2 * (1 - j / (L + 1)) * math.fsum(e[i] * e[i + j] for i in range(n - j))
    var = acc / n / n
    return m / math.sqrt(var) if var > 0 else 0.0


def hac_alpha(y, x, L=B.NW_LAG):
    n = len(y)
    if n < 3:
        return 0.0, 0.0
    mx, my = avg(x), avg(y)
    dx = [a - mx for a in x]
    sxx = math.fsum(a * a for a in dx)
    if not sxx > 0:
        return 0.0, 0.0
    beta = math.fsum(a * (c - my) for a, c in zip(dx, y)) / sxx
    alpha = my - beta * mx
    infl = [(1 / n - mx * a / sxx) * (c - alpha - beta * xi) for a, c, xi in zip(dx, y, x)]
    acc = math.fsum(a * a for a in infl)
    for j in range(1, L + 1):
        acc += 2 * (1 - j / (L + 1)) * math.fsum(infl[i] * infl[i + j] for i in range(n - j))
    return (alpha, alpha / math.sqrt(acc)) if acc > 0 else (alpha, 0.0)


def neff(x, K=10):
    n = len(x)
    if n <= K + 1:
        return 0.0
    m = avg(x)
    e = [a - m for a in x]
    v = math.fsum(a * a for a in e)
    if v == 0:
        return 0.0
    s = math.fsum((1 - j / (K + 1)) * max(math.fsum(e[i] * e[i + j] for i in range(n - j)) / v, 0.0)
                  for j in range(1, K + 1))
    return n / (1 + 2 * s)


def sharpe(r):
    n = len(r)
    if n < 3:
        return 0.0
    m = avg(r)
    sd = math.sqrt(math.fsum((a - m) ** 2 for a in r) / (n - 1))
    return m / sd * math.sqrt(365) if sd > 0 else 0.0


def mdd(r):
    eq = peak = 1.0
    worst = 0.0
    for a in r:
        eq *= 1 + a
        peak = max(peak, eq)
        worst = max(worst, 1 - eq / peak)
    return worst


def dsr(r, N=B.N_TRIALS, V=B.SR_VAR_ANN):
    T = len(r)
    if T < 3:
        return 0.0
    m = avg(r)
    sd = math.sqrt(math.fsum((a - m) ** 2 for a in r) / (T - 1))
    if sd == 0:
        return 0.0
    sr = m / sd
    sk = math.fsum(((a - m) / sd) ** 3 for a in r) / T
    ku = math.fsum(((a - m) / sd) ** 4 for a in r) / T
    nd, gam = NormalDist(), 0.5772156649
    sr0 = math.sqrt(V / 365) * ((1 - gam) * nd.inv_cdf(1 - 1 / N) + gam * nd.inv_cdf(1 - 1 / (N * math.e)))
    return nd.cdf((sr - sr0) * math.sqrt(T - 1) / math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr * sr, 1e-12)))


def seg_stats(led, days, seg):
    sd = [D for D in sorted(days) if days[D]['seg'] == seg]
    rows0 = [r for r in led[('primary', 1)] if r['seg'] == seg]
    out = {'days': len(sd), 'stale': sum(days[D]['stale'] == 'True' for D in sd),
           'forced_marks': sum(r['f0'] == 'True' for r in rows0)}
    series = {}
    for v in B.VARIANTS:
        rk = {k: [r for r in led[(v, k)] if r['seg'] == seg] for k in B.COST_K}
        Rs = [_f(r['R']) for r in rk[1]]
        wbar = avg([_f(r['t']) for r in rk[1]])
        em = {k: em_path(Rs, wbar, k) for k in B.COST_K}
        tvg = [_f(r['gross']) - e[1] for r, e in zip(rk[1], em[1])]
        vo = {'wbar': wbar, 'tv_gross_mean': avg(tvg), 'tv_gross_nw_t': nw(tvg), 'outcome_neff': neff(tvg),
              'cost1_mean': avg([_f(r['cost']) for r in rk[1]]), 'cost1_em_mean': avg([e[2] for e in em[1]]),
              'bh_sharpe': sharpe(Rs), 'bh_max_dd': mdd(Rs), 'bh_cum_log': math.fsum(math.log1p(a) for a in Rs)}
        tvn = {}
        for k in B.COST_K:
            s = [_f(r['net']) for r in rk[k]]
            e = [x[0] for x in em[k]]
            tvn[k] = [a - b for a, b in zip(s, e)]
            vo[f'x{k}'] = {'net_mean': avg(s), 'em_net_mean': avg(e), 'tv_net_mean': avg(tvn[k]),
                           'tv_cum_log': math.fsum(math.log1p(a) for a in s) - math.fsum(math.log1p(b) for b in e),
                           'net_cum_log': math.fsum(math.log1p(a) for a in s), 'sharpe': sharpe(s),
                           'em_sharpe': sharpe(e), 'max_dd': mdd(s), 'em_max_dd': mdd(e)}
        out[v] = vo
        series[v] = {'tvg': tvg, 'tvn': tvn, 'D': [r['D'] for r in rk[1]]}
    return out, series


def gates(ev, ser):
    lad, p = ev['lad'], ev['lad']['primary']
    dc = p['cost1_mean'] - p['cost1_em_mean']
    g0 = {'G0_edge_ge_3cost': p['tv_gross_mean'] >= 3 * max(dc, 0.0), 'G0_edge_pos': p['tv_gross_mean'] > 0,
          'G0_nw_t_ge_2': p['tv_gross_nw_t'] >= 2, 'delta_cost1_mean': dc,
          'tv_gross_mean': p['tv_gross_mean'], 'tv_gross_nw_t': p['tv_gross_nw_t']}
    g0r = {}
    for b in ('rate_change', 'calendar'):
        g0r[f'G0R_net1_gt_{b}'] = p['x1']['tv_net_mean'] > lad[b]['x1']['tv_net_mean']
        a, t = hac_alpha(ser['lad']['primary']['tvg'], ser['lad'][b]['tvg'])
        g0r[f'G0R_alpha_{b}'], g0r[f'G0R_alpha_t_{b}'] = a, t
        g0r[f'G0R_alpha_ok_{b}'] = a > 0 and t >= B.G0R_T
    later = None
    if 'val' in ev:
        pv, ph = ev['val']['primary'], ev['hold']['primary']
        tv2 = ser['val']['primary']['tvn'][2]
        later = {'G2_val_tv_cum_log_x2_pos': pv['x2']['tv_cum_log'] > 0,
                 'G2_val_sharpe_gt_em_x2': pv['x2']['sharpe'] > pv['x2']['em_sharpe'],
                 'G3_hold_tv_cum_log_x2_pos': ph['x2']['tv_cum_log'] > 0,
                 'G3_hold_gross_sign_as_lad': (ph['tv_gross_mean'] > 0) == (p['tv_gross_mean'] > 0),
                 'G4_dsr_val_x2': dsr(tv2),
                 'G6_dd_val': pv['x2']['max_dd'] <= pv['x2']['em_max_dd'],
                 'G6_dd_hold': ph['x2']['max_dd'] <= ph['x2']['em_max_dd'],
                 'G7_val_tv_cum_log_x3_pos': pv['x3']['tv_cum_log'] > 0,
                 'G9_val_net_cum_log_x2_pos': pv['x2']['net_cum_log'] > 0,
                 'G9_hold_net_cum_log_x2_pos': ph['x2']['net_cum_log'] > 0}
        later['G4_dsr_ok'] = later['G4_dsr_val_x2'] >= 0.95
        yrs = {y: 0.0 for y in B.G5_YEARS}
        for s in ('lad', 'val'):
            for D, v in zip(ser[s]['primary']['D'], ser[s]['primary']['tvn'][2]):
                if int(D[:4]) in yrs:
                    yrs[int(D[:4])] += v
        later['G5_years'] = {str(y): v for y, v in yrs.items()}
        later['G5_ok'] = sum(v > 0 for v in yrs.values()) >= 3
        later['G8_boot_p'] = {str(L): B.block_boot_p(tv2, L) for L in B.BOOT_L}
        later['G8_ok'] = all(v <= 0.05 for v in later['G8_boot_p'].values())
    return g0, g0r, later


def g1_of(ev):
    g = {}
    for s, e in ev.items():
        n = e['days']
        g[f'{s}_days'] = n >= B.POWER_DAYS[s]
        g[f'{s}_outcome_neff'] = e['primary']['outcome_neff'] >= B.POWER_NEFF[s]
        g[f'{s}_forced'] = n > 0 and e['forced_marks'] / n <= B.LIMITS['forced']
        g[f'{s}_stale'] = n > 0 and e['stale'] / n <= B.LIMITS['stale']
    return g


def status_of(g1, g0, g0r, later):
    if not all(g1.values()):
        return 'INCONCLUSIVE'
    if not (g0['G0_edge_ge_3cost'] and g0['G0_edge_pos'] and g0['G0_nw_t_ge_2']):
        return 'NO-GO'
    if not all(g0r[f'G0R_net1_gt_{b}'] and g0r[f'G0R_alpha_ok_{b}'] for b in ('rate_change', 'calendar')):
        return 'NO-GO'
    if later is None:
        return 'PHASE2_PENDING'
    keys = ('G2_val_tv_cum_log_x2_pos', 'G2_val_sharpe_gt_em_x2', 'G3_hold_tv_cum_log_x2_pos',
            'G3_hold_gross_sign_as_lad', 'G4_dsr_ok', 'G5_ok', 'G6_dd_val', 'G6_dd_hold', 'G7_val_tv_cum_log_x3_pos',
            'G8_ok')
    if not all(later[k] for k in keys):
        return 'NO-GO'
    return 'GO_FORWARD_PAPER_ONLY' if later['G9_val_net_cum_log_x2_pos'] and later['G9_hold_net_cum_log_x2_pos'] \
        else 'OVERLAY_ONLY_NOT_PROFIT'


def diff(exp, got, path, errs):
    if isinstance(exp, dict):
        if not isinstance(got, dict) or set(exp) != set(got):
            errs.append(f'{path}: klíče')
            return
        for k in exp:
            diff(exp[k], got[k], f'{path}.{k}', errs)
    elif isinstance(exp, (bool, str)) or exp is None:
        if exp != got:
            errs.append(f'{path}: {exp!r} ≠ {got!r}')
    elif not isinstance(got, (int, float)) or isinstance(got, bool) or abs(exp - got) > TOL:
        errs.append(f'{path}: {exp!r} ≠ {got!r}')


def recount(outdir):
    res, days, led = load(outdir)
    errs = []
    if not res['G1'].get('marks_complete', False) or not res['G1'].get('checksum_all', False):
        ok = res['status'] == 'INCONCLUSIVE' and not led and res['segments_eval'] == {}
        out = {'match': ok, 'note': 'INCONCLUSIVE bez měření (chybí značky/CHECKSUM)', 'errors': [] if ok else ['stav']}
    else:
        exp = expected_days()
        check_days(list(csv.DictReader(open(os.path.join(outdir, 'days.csv')))), exp, errs)   # vč. duplicit
        phase2 = res.get('phase2') is not None
        order = [d for d, _ in exp if phase2 or date.fromisoformat(d) < B.LAD_END]
        need = set(order) | {str(date.fromisoformat(d) + timedelta(days=1)) for d in order}
        marks = load_marks(outdir, errs)
        if set(marks) != need:
            errs.append('marks.csv: množina dní ≠ potřebné D a D+1')
        check_ledger_shape(led, order, marks, errs)
        src_ok = check_sources(res, date.fromisoformat(exp[0][0]), errs)
        scan_finite(res, 'results', errs)
        check_ledger(led, days, errs)
        segs = [s for s in ('lad', 'val', 'hold') if s in res['segments_eval']]
        ev, ser = {}, {}
        for s in segs:
            ev[s], ser[s] = seg_stats(led, days, s)
        diff(ev, res['segments_eval'], 'segments_eval', errs)
        g0, g0r, later = gates(ev, ser)
        diff(g0, res['phase2']['G0'] if res['phase2'] else res['G0'], 'G0', errs)
        diff(g0r, res['phase2']['G0R'] if res['phase2'] else res['G0R'], 'G0R', errs)
        diff(later, res['later'], 'later', errs)
        g1 = {'checksum_all': src_ok, 'marks_complete': set(marks) == need, **g1_of(ev)}
        if res['phase2']:
            g1['phase_consistent'] = _same12(res['G0'], res['phase2']['G0']) and _same12(res['G0R'], res['phase2']['G0R'])
            diff(res['G0'], res['phase2']['G0'], 'phase1_vs_phase2.G0', errs)
            diff(res['G0R'], res['phase2']['G0R'], 'phase1_vs_phase2.G0R', errs)
        diff(g1, res['G1'], 'G1', errs)
        diff(status_of(g1, g0, g0r, later), res['status'], 'status', errs)
        out = {'match': not errs, 'errors': errs[:50], 'n_errors': len(errs), 'ledger_rows': sum(map(len, led.values())),
               'marks': len(marks), 'sources': len(res.get('sources', []))}
    json.dump(out, open(os.path.join(outdir, 'recount.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0 if out['match'] else 1


# ---------------------------------------------------------------- nezávislý source recount po běhu (síť, jen CI)
def verify_sources(outdir, getter=None):
    """Znovu stáhne každý zip z manifestu results.json, ověří SHA-256 = manifest = .CHECKSUM, vlastním parserem
    přečte 1h open a nezávisle odvodí značku každého dne marks.csv (06:00, jinak první další hodina téhož dne).
    MATCH ⇔ vše shodné. Výstup source_recount.json."""
    res = json.load(open(os.path.join(outdir, 'results.json')))
    errs, opens = [], {}
    get = getter or (lambda u: (200, urllib.request.urlopen(u, timeout=120).read()))
    for r in res.get('sources', []):
        st, z = get(B.VISION + r['key'])
        st2, ck = get(B.VISION + r['key'] + '.CHECKSUM')
        sha = hashlib.sha256(z).hexdigest()
        if st != 200 or sha != r.get('sha256') or st2 != 200 or ck.decode().split()[0] != sha:
            errs.append(f'{r["key"]}: SHA/stav')
            continue
        with zipfile.ZipFile(io.BytesIO(z)) as zf:
            for line in io.TextIOWrapper(zf.open(zf.namelist()[0])):
                c = line.strip().split(',')
                if len(c) > 4 and c[0].isdigit():
                    t = int(c[0])
                    t = t // 1000 if t >= 10 ** 15 else t
                    if t % HOUR == 0 and float(c[1]) > 0:
                        opens.setdefault(t, set()).add(float(c[1]))
    if any(len(v) > 1 for v in opens.values()):
        errs.append('konfliktní 1h open')
    n = 0
    p = os.path.join(outdir, 'marks.csv')
    for r in (csv.DictReader(open(p)) if os.path.exists(p) else []):
        n += 1
        base = int(datetime.fromisoformat(r['D']).replace(tzinfo=timezone.utc).timestamp()) * 1000
        hit = next(((h, opens[base + h * HOUR]) for h in range(B.EXEC_H, 24) if base + h * HOUR in opens), None)
        if hit is None or float(r['price']) not in hit[1] or int(r['ts']) != base + hit[0] * HOUR \
                or (r['forced'] == 'True') != (hit[0] != B.EXEC_H):
            errs.append(f'marks {r["D"]}: ≠ zdroj')
    out = {'match': not errs, 'marks_checked': n, 'zips': len(res.get('sources', [])), 'errors': errs[:50]}
    json.dump(out, open(os.path.join(outdir, 'source_recount.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0 if out['match'] else 1
