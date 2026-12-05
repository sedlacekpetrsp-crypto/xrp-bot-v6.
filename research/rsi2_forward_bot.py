"""Forward PAPER bot RSI(2) pullback na Renderu — zrcadlo forward testu z research/autopilot.

Pravidla PŘESNĚ jako PR #13 a `research/forward/rsi2_pullback/run.py` (výjimka vlastníka 2026-11-06,
post-hoc, B6 nesplněno): close > SMA200 a RSI(2, Wilder) < 10 ⇒ nákup za open t+1; close > SMA5 ⇒
prodej za open t+1; bez stopu. Poplatek 0,095 % + skluz 0,02 % na stranu (×1 a ×2). Každé aktivum
= virtuální sleeve 10 000 USDT. Start = první denní svíčka po 2026-11-07.

Bezpečnost: jen veřejné denní svíčky `data-api.binance.vision` (stejný zdroj jako ostatní boti),
žádné klíče, žádné objednávky, ŽÁDNÉ zápisy do databáze. Stav se při každém skenu deterministicky
přepočítá z dat od startu, takže restart/deploy nic neztratí ani nezdvojí. Při chybě dat se
sken zahodí a ponechá se poslední platný stav (fail closed).
"""
import json
import os
import threading
import time
from datetime import date, datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

STRATEGY = "RSI2_PULLBACK_FORWARD_PAPER"
START = date(2026, 11, 7)
SYMBOLS = ("BTCUSDT", "ETHUSDT", "XRPUSDT", "LTCUSDT")
FEE, SLIP = 0.00095, 0.0002
RSI_N, RSI_ENTRY, SMA_TREND, SMA_EXIT = 2, 10.0, 200, 5
SLEEVE = 10_000.0
DAY_MS = 86_400_000
KLINES = "https://data-api.binance.vision/api/v3/klines"
LIMIT = 600
POLL_SECONDS = max(300, int(os.getenv("RSI2_PAPER_POLL_SECONDS", "900")))

_lock = threading.Lock()
_state = {"status": "STARTING", "snapshot": None, "last_error": None, "last_scan_utc": None}


# ---------------------------------------------------------------- pure logic (identical to run.py)
def day(ts):
    return datetime.fromtimestamp(ts / 1000, timezone.utc).date()


def rsi_wilder(closes, n=RSI_N):
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    g = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    l = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    ag, al = sum(g[:n]) / n, sum(l[:n]) / n
    for i in range(n, len(closes)):
        if i > n:
            ag = (ag * (n - 1) + g[i - 1]) / n
            al = (al * (n - 1) + l[i - 1]) / n
        out[i] = 100.0 if al == 0 else 100.0 - 100.0 / (1 + ag / al)
    return out


def sma(closes, n):
    out, acc = [None] * len(closes), 0.0
    for i, c in enumerate(closes):
        acc += c
        if i >= n:
            acc -= closes[i - n]
        if i >= n - 1:
            out[i] = acc / n
    return out


def _first_open(bars):
    for b in bars:
        if day(b["ts"]) >= START:
            return b["open"]
    return float("nan")


def forward(bars, mult, symbol):
    """Stejná logika jako research/forward/rsi2_pullback/run.py forward()."""
    fee, slip = FEE * mult, SLIP * mult
    closes = [b["close"] for b in bars]
    rsi, s200, s5 = rsi_wilder(closes), sma(closes, SMA_TREND), sma(closes, SMA_EXIT)
    trades, curve, cash, pos, pending = [], [], SLEEVE, None, None
    for i, bar in enumerate(bars):
        d = day(bar["ts"])
        if d < START:
            continue
        if pending == "buy" and pos is None:
            px = bar["open"] * (1 + slip)
            qty = cash / (px * (1 + fee))
            pos = {"entry_day": d, "entry_px": px, "qty": qty, "entry_fee": qty * px * fee}
            cash -= qty * px + pos["entry_fee"]
        elif pending == "sell" and pos is not None:
            px = bar["open"] * (1 - slip)
            proceeds = pos["qty"] * px
            xfee = proceeds * fee
            gross = (px - pos["entry_px"]) * pos["qty"]
            trades.append({"symbol": symbol, "cost_multiplier": mult, "entry_day": pos["entry_day"].isoformat(),
                           "exit_day": d.isoformat(), "entry_px": pos["entry_px"], "exit_px": px, "qty": pos["qty"],
                           "gross_pnl": gross, "fees": pos["entry_fee"] + xfee, "net_pnl": gross - pos["entry_fee"] - xfee})
            cash += proceeds - xfee
            pos = None
        pending = None
        if pos is not None and s5[i] is not None and bar["close"] > s5[i]:
            pending = "sell"
        elif pos is None and rsi[i] is not None and rsi[i] < RSI_ENTRY and s200[i] is not None and bar["close"] > s200[i]:
            pending = "buy"
        curve.append({"symbol": symbol, "cost_multiplier": mult, "day": d.isoformat(),
                      "equity": cash + (pos["qty"] * bar["close"] if pos else 0.0),
                      "bh_equity": SLEEVE * bar["close"] / _first_open(bars)})
    open_pos = None if pos is None else {"symbol": symbol, "entry_day": pos["entry_day"].isoformat(),
                                         "entry_px": pos["entry_px"], "mark": bars[-1]["close"],
                                         "unrealized_pnl": pos["qty"] * (bars[-1]["close"] - pos["entry_px"])
                                         - pos["entry_fee"]}
    last = None
    if bars:
        i = len(bars) - 1
        last = {"day": day(bars[i]["ts"]).isoformat(), "close": closes[i], "rsi2": rsi[i],
                "sma200": s200[i], "sma5": s5[i]}
    return trades, curve, open_pos, pending, last


def parse_klines(rows, now_ms):
    """Binance /api/v3/klines 1d -> uzavřené denní svíčky; fail closed na jakoukoli vadu."""
    bars, prev = [], None
    for r in rows:
        if not isinstance(r, list) or len(r) < 7:
            raise ValueError("invalid kline row")
        ts, close_ts = int(r[0]), int(r[6])
        if ts % DAY_MS or close_ts != ts + DAY_MS - 1:
            raise ValueError("kline not aligned to UTC day")
        if close_ts >= now_ms:
            continue  # neuzavřený den
        o, h, lo, c = (float(r[k]) for k in (1, 2, 3, 4))
        if not (0 < lo <= min(o, c) <= max(o, c) <= h):
            raise ValueError("invalid OHLC")
        if prev is not None and ts != prev + DAY_MS:
            raise ValueError("gap or disorder in daily klines")
        prev = ts
        bars.append({"ts": ts, "open": o, "high": h, "low": lo, "close": c})
    if len(bars) < SMA_TREND + 1:
        raise ValueError("not enough closed daily klines")
    if now_ms - (bars[-1]["ts"] + DAY_MS) > 2 * DAY_MS:
        raise ValueError("stale daily klines")
    return bars


def max_dd(values):
    peak, dd = None, 0.0
    for v in values:
        peak = v if peak is None else max(peak, v)
        dd = max(dd, 1 - v / peak)
    return 100 * dd


def build_snapshot(bars_by_symbol, now_ms):
    trades, curve, opens, pend, indicators = [], [], [], {}, {}
    for s in SYMBOLS:
        bars = bars_by_symbol[s]
        for mult in (1, 2):
            tr, cv, op, pe, last = forward(bars, mult, s)
            trades += tr
            curve += cv
            if mult == 1:
                indicators[s] = last
                if op:
                    opens.append(op)
                if pe:
                    pend[s] = pe
    days = sorted({c["day"] for c in curve})
    by_cost = {}
    for mult in (1, 2):
        tr = [t for t in trades if t["cost_multiplier"] == mult]
        eq_d, bh_d = {}, {}
        for c in curve:
            if c["cost_multiplier"] == mult:
                eq_d[c["day"]] = eq_d.get(c["day"], 0.0) + c["equity"]
                bh_d[c["day"]] = bh_d.get(c["day"], 0.0) + c["bh_equity"]
        eq = [eq_d[d] for d in sorted(eq_d)]
        bh = [bh_d[d] for d in sorted(bh_d)]
        cap = SLEEVE * len(SYMBOLS)
        by_cost[f"x{mult}"] = {
            "closed_trades": len(tr), "wins": sum(1 for t in tr if t["net_pnl"] > 0),
            "net_pnl_closed": sum(t["net_pnl"] for t in tr),
            "equity": eq[-1] if eq else cap,
            "return_pct": 100 * (eq[-1] / cap - 1) if eq else 0.0,
            "bh_return_pct": 100 * (bh[-1] / cap - 1) if bh else 0.0,
            "max_dd_pct": max_dd(eq) if eq else 0.0, "bh_max_dd_pct": max_dd(bh) if bh else 0.0}
    return {"strategy": STRATEGY, "mode": "PAPER_ONLY", "execution_enabled": False, "start": START.isoformat(),
            "symbols": list(SYMBOLS), "updated_for": days[-1] if days else None, "days": len(days),
            "generated_at_utc": datetime.fromtimestamp(now_ms / 1000, timezone.utc).isoformat(timespec="seconds"),
            "rules": "close>SMA200 a RSI(2)<10 ⇒ nákup open t+1; close>SMA5 ⇒ prodej open t+1; bez stopu",
            "costs": {"fee_per_side": FEE, "slippage_per_side": SLIP},
            "by_cost": by_cost, "open_positions": opens, "pending_next_open": pend,
            "indicators": indicators, "trades": [t for t in trades if t["cost_multiplier"] == 1][-50:],
            "note": "Post-hoc výjimka vlastníka (B6 nesplněno). Není prokázaná zisková strategie."}


# ---------------------------------------------------------------- I/O
def _get_klines(symbol):
    url = KLINES + "?" + urlencode({"symbol": symbol, "interval": "1d", "limit": LIMIT})
    req = Request(url, headers={"User-Agent": "paper-rsi2-monitor/1.0"})
    with urlopen(req, timeout=20) as r:
        payload = json.load(r)
    if not isinstance(payload, list):
        raise ValueError("invalid klines payload")
    return payload


def scan(get=_get_klines, now_ms=None):
    now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    try:
        bars = {s: parse_klines(get(s), now_ms) for s in SYMBOLS}
        snap = build_snapshot(bars, now_ms)
    except Exception as exc:  # noqa: BLE001 - fail closed, keep last valid snapshot
        with _lock:
            _state.update(status="DATA_ERROR" if _state["snapshot"] is None else "RUNNING_STALE",
                          last_error=f"{type(exc).__name__}: {exc}"[:300],
                          last_scan_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        return False
    with _lock:
        _state.update(status="RUNNING", snapshot=snap, last_error=None,
                      last_scan_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return True


def run_forever():
    while True:
        try:
            scan()
        except Exception as exc:  # pragma: no cover - never kill the thread
            print("RSI2_PAPER scan failed: " + repr(exc), flush=True)
        time.sleep(POLL_SECONDS)


def status_payload():
    with _lock:
        st = dict(_state)
    body = {"strategy": STRATEGY, "mode": "PAPER_ONLY", "execution_enabled": False, "persistence": "none (recompute)"}
    body.update({k: v for k, v in st.items() if k != "snapshot"})
    body.update(st["snapshot"] or {})
    return (200 if st["snapshot"] else 503), body


PAGE = """<!doctype html><html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RSI(2) pullback · PAPER</title><style>
body{background:#0f1720;color:#e6edf3;font-family:system-ui,sans-serif;margin:0}main{max-width:900px;margin:auto;padding:16px}
.card{background:#16222f;border:1px solid #2b3b4d;border-radius:10px;padding:14px;margin:12px 0}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:6px;border-bottom:1px solid #2b3b4d;text-align:left}
.green{color:#4ade80}.red{color:#f87171}.muted{color:#9fb0c2;font-size:12px}a{color:#7dd3fc}</style></head>
<body><main><a href="/">← zpět na přehled</a><h1>📉 RSI(2) pullback · forward PAPER</h1>
<p class="muted">BTC · ETH · XRP · LTC, denní svíčky. Nákup: close &gt; SMA200 a RSI(2) &lt; 10 → open dalšího dne; prodej: close &gt; SMA5.
Jen veřejná data, žádné objednávky. Post-hoc výjimka vlastníka — <b>není prokázaná zisková strategie</b>.</p>
<div class="card" id="summary">Načítám…</div><div class="card"><h3>Aktiva</h3><table id="ind"></table></div>
<div class="card"><h3>Uzavřené obchody (náklady ×1)</h3><table id="trades"></table></div>
<div class="card muted" id="health"></div>
<script>
const $=id=>document.getElementById(id);const f=(x,d=2)=>x==null?'—':Number(x).toFixed(d);
const col=v=>'<td class="'+(v>=0?'green':'red')+'">'+(v>=0?'+':'')+f(v)+'</td>';
async function refresh(){try{const r=await fetch('/rsi2/status',{cache:'no-store'});const d=await r.json();
$('health').textContent='Stav: '+d.status+' • poslední sken '+(d.last_scan_utc||'—')+(d.last_error?' • '+d.last_error:'');
if(!d.by_cost){$('summary').textContent='Čekám na první platná data.';return;}
const a=d.by_cost.x1,b=d.by_cost.x2;
$('summary').innerHTML='Start '+d.start+' • data do '+d.updated_for+' ('+d.days+' dní)<br>Equity ×1 <b>'+f(a.equity)+' USDT</b> ('+f(a.return_pct)+' %) • ×2 '+f(b.return_pct)+' % • buy&amp;hold '+f(a.bh_return_pct)+' %<br>Uzavřené obchody '+a.closed_trades+' (výhry '+a.wins+') • max DD '+f(a.max_dd_pct)+' % (B&amp;H '+f(a.bh_max_dd_pct)+' %)<br>Otevřené pozice: '+(d.open_positions.map(o=>o.symbol+' od '+o.entry_day).join(', ')||'žádné')+' • signál na příští open: '+(Object.entries(d.pending_next_open).map(([s,x])=>s+' '+x).join(', ')||'žádný');
$('ind').innerHTML='<tr><th>Coin</th><th>Den</th><th>Close</th><th>RSI(2)</th><th>SMA200</th><th>Trend</th></tr>'+Object.entries(d.indicators).map(([s,i])=>'<tr><td>'+s.replace('USDT','')+'</td><td>'+i.day+'</td><td>'+f(i.close,4)+'</td><td>'+f(i.rsi2,1)+'</td><td>'+f(i.sma200,4)+'</td><td>'+(i.close>i.sma200?'nad SMA200 ✅':'pod SMA200 ⛔')+'</td></tr>').join('');
const tr=d.trades||[];$('trades').innerHTML=tr.length?'<tr><th>Coin</th><th>Vstup</th><th>Výstup</th><th>P/L</th></tr>'+tr.map(t=>'<tr><td>'+t.symbol.replace('USDT','')+'</td><td>'+t.entry_day+'</td><td>'+t.exit_day+'</td>'+col(t.net_pnl)+'</tr>').join(''):'<tr><td>Zatím žádný uzavřený obchod.</td></tr>';
}catch(e){$('health').textContent='Chyba načtení: '+e.message;}}refresh();setInterval(refresh,30000);
</script></main></body></html>"""


def install(app):
    """Stránka /rsi2, JSON /rsi2/status a vlákno skeneru. Žádná DB, žádné objednávky."""
    from starlette.responses import HTMLResponse, JSONResponse

    async def rsi2_status():
        code, body = status_payload()
        return JSONResponse(body, status_code=code, headers={"Cache-Control": "no-store"})

    async def rsi2_dashboard():
        return HTMLResponse(PAGE, headers={"Cache-Control": "no-store"})

    app.add_api_route("/rsi2/status", rsi2_status, methods=["GET"])
    app.add_api_route("/rsi2", rsi2_dashboard, methods=["GET"], include_in_schema=False)

    @app.on_event("startup")
    async def _start_rsi2_paper_monitor():
        if os.getenv("RSI2_PAPER_ENABLED", "1") != "1":
            return
        threading.Thread(target=run_forever, name="rsi2-paper", daemon=True).start()
