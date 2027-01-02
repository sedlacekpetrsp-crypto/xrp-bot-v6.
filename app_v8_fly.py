from fastapi.responses import HTMLResponse, JSONResponse
# deploy marker 2026-09-26 quality fixes
from datetime import datetime, timezone, timedelta
import httpx
import app_v8 as base
import app_blue_whale_mirror as whale
import lead_lag_scalper as leadlag
import fast_scalper as fast
import news_signal
import news_paper
import news_dashboard
import tv_consensus_scalper as tv
import bestof_bot as bestof
import swing_paper
import p1_scan_retirement
import swing_dashboard
import lh_whale
import lh_whale_dashboard
import liquidity_monitor
import legacy_fly_recovery
import fly_accounting_reconcile
import research_market_evidence
from v8_fly_layer import install

install(base)
base.FLY_LEGACY_RECOVERY_PENDING = True

def _asset_key(symbol):
    s=str(symbol or "").upper()
    for q in ("USDC","USDT","USD"):
        if s.endswith(q):
            return s[:-len(q)]
    return s

PORTFOLIO_RISK_SHARES={
    "FLY":0.0014,
    "FAST":0.0008,
    "LEADLAG":0.0010,
    "TV":0.0008,
    "WHALE":0.0010,
    "WHALE_TRENDLINE":0.001,
    "BEST":0.0010,
}

def _portfolio_reference_balance():
    values=[
        float(getattr(base,"PAPER_BALANCE",0) or 0),
        float(fast.state.get("balance") or 0),
        float(leadlag.state.get("balance") or 0),
        float(tv.state.get("balance") or 0),
        float(whale.state.get("balance") or 0),
        float(getattr(bestof.core,"PAPER_BALANCE",0) or 0),
    ]
    values=[x for x in values if x>0]
    return min(values) if values else 10000.0

# User-requested pause, 2026-10-07. Keep portfolios and trade history intact.
# 2026-11-06: owner approved pausing WHALE (blue whale mirror incl. trendline) and BEST (BEST-OF)
# after the read-only audit (reports/production-bot-audit-20261106.md). Entries blocked; open
# positions keep their exit management; balances and history untouched.
PAUSED_BOTS = frozenset({"FLY", "FAST", "LEADLAG", "TV", "WHALE", "BEST"})

def portfolio_entry_allowed(bot_name, symbol, side):
    """Paused bots cannot enter; existing positions retain their exit management."""
    if bot_name in PAUSED_BOTS:
        return False, "USER_PAUSED"
    return True,"parallel positions allowed"

def _same_direction_fly_exposure(symbol, side):
    """Count existing FLY exposure in the same crypto direction, excluding this asset."""
    asset=_asset_key(symbol)
    positions=[]
    p=getattr(base,"POSITION",None)
    if isinstance(p,dict):
        positions.append(p)
    extra=getattr(base,"OPEN_POSITIONS",None)
    if isinstance(extra,dict):
        positions.extend(extra.values())
    elif isinstance(extra,list):
        positions.extend(extra)
    seen=set()
    count=0
    for pos in positions:
        if not isinstance(pos,dict):
            continue
        key=(str(pos.get("symbol") or ""),str(pos.get("opened_at") or pos.get("entry_time") or ""))
        if key in seen:
            continue
        seen.add(key)
        if str(pos.get("side") or "").upper()==str(side or "").upper() and _asset_key(pos.get("symbol"))!=asset:
            count+=1
    return count

def portfolio_risk_allowance(bot_name, symbol, side, desired_risk):
    """Cap bot risk; reduce only additional correlated FLY positions, never block them."""
    ref=float(whale.state["balance"])+sum(float(p.get("entry_fee",0)) for p in whale.state.get("open_positions",[])) if bot_name=="WHALE_TRENDLINE" else _portfolio_reference_balance()
    share=float(PORTFOLIO_RISK_SHARES.get(bot_name,0.0008))
    cap=max(1.0,ref*share)
    correlation_factor=1.0
    same_direction=0
    if bot_name=="FLY":
        same_direction=_same_direction_fly_exposure(symbol,side)
        if same_direction==1:
            correlation_factor=0.70
        elif same_direction>=2:
            correlation_factor=0.50
    cap*=correlation_factor
    allowed=min(max(0.0,float(desired_risk or 0)),cap)
    return allowed,{
        "asset":_asset_key(symbol),
        "side":side,
        "bot":bot_name,
        "reference_balance":ref,
        "risk_share":share,
        "risk_cap_usdc":cap,
        "same_direction_fly_positions":same_direction,
        "correlation_factor":correlation_factor,
    }

# Inject the coordinator without coupling the strategy modules to each other.
base.portfolio_entry_allowed=portfolio_entry_allowed
base.portfolio_risk_allowance=portfolio_risk_allowance
fast.portfolio_entry_allowed=portfolio_entry_allowed
fast.portfolio_risk_allowance=portfolio_risk_allowance
leadlag.portfolio_entry_allowed=portfolio_entry_allowed
leadlag.portfolio_risk_allowance=portfolio_risk_allowance
tv.portfolio_entry_allowed=portfolio_entry_allowed
tv.portfolio_risk_allowance=portfolio_risk_allowance
whale.portfolio_entry_allowed=portfolio_entry_allowed
whale.portfolio_risk_allowance=portfolio_risk_allowance
bestof.core.portfolio_entry_allowed=portfolio_entry_allowed
bestof.core.portfolio_risk_allowance=portfolio_risk_allowance

def _install_pause_cycle(module, bot_name, fly=False):
    original_cycle = module.cycle

    async def cycle_with_pause():
        if fly and getattr(module,"FLY_LEGACY_RECOVERY_PENDING",False):
            module.last_cycle_at = datetime.now(timezone.utc).isoformat()
            return
        if bot_name not in PAUSED_BOTS:
            return await original_cycle()
        position = module.paper_position if fly else module.state.get("open_position")
        if position:
            # Never abandon an existing position during a deployment.
            # The shared entry guard also prevents a replacement trade.
            await original_cycle()
        now = datetime.now(timezone.utc).isoformat()
        if fly:
            module.last_cycle_at = now
            if not position:
                module.last_error = None
        else:
            module.state["last_scan"] = now
            module.state["status"] = "paused"
            module.state["trading_paused"] = True
            if not position:
                module.state["error"] = None
                module.state["equity"] = module.state["balance"]

    module.cycle = cycle_with_pause

_install_pause_cycle(base, "FLY", fly=True)
_install_pause_cycle(fast, "FAST")
_install_pause_cycle(leadlag, "LEADLAG")
_install_pause_cycle(tv, "TV")

app = base.app


@app.on_event("startup")
async def recover_disabled_scanner_fly():
    # The legacy worker is disabled. Block FLY cycles until the one-time PAPER
    # recovery finishes so no stale manager can settle the same position.
    result = await legacy_fly_recovery.recover(base)
    if "FLY" not in PAUSED_BOTS:
        raise ValueError("FLY must remain paused during ledger reconciliation")
    reconciliation = fly_accounting_reconcile.reconcile(base)
    base.FLY_LEGACY_RECOVERY_PENDING = False
    print("FLY LEGACY RECOVERY",result,flush=True)
    print("FLY ACCOUNTING RECONCILIATION",reconciliation,flush=True)

_original_analyze = base.analyze
_original_dashboard = base.dashboard
_whale_task = None
_tv_task = None
_bestof_task = None

app.router.routes[:] = [
    route for route in app.router.routes
    if not (
        getattr(route, "path", None) in ("/", "/analyze")
        and "GET" in (getattr(route, "methods", set()) or set())
    )
]


@app.get("/analyze")
async def analyze_with_pnl_breakdown():
    data = await _original_analyze()
    p = data.get("position")
    gross = net = costs = 0.0
    if p:
        cached = base.price_cache.get(p["symbol"])
        if cached:
            px = float(cached["price"])
            entry = float(p["entry_price"])
            qty = float(p["qty"])
            side = p["side"]
            gross = ((px - entry) if side == "LONG" else (entry - px)) * qty
            net = base.estimated_net_per_unit(side, entry, px) * qty
            costs = max(gross - net, 0.0)
    data["fly_build"] = base.FLY_LAYER_BUILD
    data["fly_entry_diagnostics"] = getattr(base, "FLY_ENTRY_DIAGNOSTICS", {})
    data["unrealized_gross_pnl"] = gross
    data["unrealized_pnl"] = net
    data["estimated_costs"] = costs
    data["equity"] = float(data.get("paper_balance", 0.0)) + net
    risk = data.get("risk_status") or {}
    recovery = base.recovery_status() if hasattr(base, "recovery_status") else {}
    data["recovery_status"] = recovery
    data["trading_paused"] = "FLY" in PAUSED_BOTS
    if "FLY" in PAUSED_BOTS:
        data["trading_status"] = "PAUSED"
        data["trading_status_label"] = "POZASTAVENO – nové vstupy vypnuté"
    elif recovery.get("breached") and not recovery.get("used"):
        data["trading_status"] = "RECOVERY_MODE"
        data["trading_status_label"] = "RECOVERY MODE – ČEKÁM NA A+ XRP LONG"
    elif risk.get("blocked"):
        data["trading_status"] = "DAILY_LOSS_LIMIT"
        data["trading_status_label"] = "BLOKOVÁNO – DAILY LOSS LIMIT"
    elif p:
        data["trading_status"] = "POSITION_OPEN"
        data["trading_status_label"] = "OBCHOD OTEVŘEN"
    else:
        data["trading_status"] = "WAITING"
        data["trading_status_label"] = "ČEKÁM NA SETUP"
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


FLY_DASHBOARD_CARDS = (
    '<div class="card"><div id="stats" class="grid"></div></div>',
    '<div class="card"><h2>📌 Otevřená pozice</h2><div id="position" class="muted">—</div></div>',
    '<div class="card" id="flyTradesCard" style="display:none">',
)


def _hide_paused_fly_cards(html, paused):
    """Owner 2026-11-25: paused FLY must not appear in the bot list.

    The client-side check (DOMContentLoaded) ran before /analyze filled #stats,
    so the legacy FLY balance/trades/PnL card stayed visible. Hide the three FLY
    cards server-side (elements stay in the DOM so the existing JS keeps working)
    plus a CSS :has() fallback. Data and JSON endpoints are untouched.
    """
    if "FLY" not in paused:
        return html
    stats, position, trades = FLY_DASHBOARD_CARDS
    html = html.replace(stats, stats.replace('<div class="card">', '<div class="card" data-paused-bot="FLY" style="display:none">', 1), 1)
    html = html.replace(position, position.replace('<div class="card">', '<div class="card" data-paused-bot="FLY" style="display:none">', 1), 1)
    html = html.replace(trades, '<div class="card" id="flyTradesCard" data-paused-bot="FLY" style="display:none!important">', 1)
    css = ".card:has(> #stats),.card:has(> #position),#flyTradesCard{display:none!important}"
    return html.replace("</head>", "<style>" + css + "</style></head>", 1)


def active_paper_navigation():
    # Keep active links in normal document flow; retired links belong in /paper-archive.
    return (
        '<nav class="card" aria-label="Další aktivní PAPER strategie" '
        'style="display:flex;flex-wrap:wrap;gap:12px;align-items:center">'
        '<a href="/max-effect" style="color:#7dd3fc;font-weight:bold">🎲 MAX-efekt long/short · PAPER</a>'
        '<a href="/polymarket-paper" style="color:#c084fc;font-weight:bold">🎰 Polymarket UP/DOWN · PAPER</a>'
        '</nav>'
    )


@app.get("/", response_class=HTMLResponse)
async def dashboard_with_pnl_breakdown():
    html = await _original_dashboard()
    old = "const p=d.position; document.getElementById('position').innerHTML=p?`<b>${p.symbol} ${p.side}</b> • entry ${f(p.entry_price,6)} • SL ${f(p.stop_loss,6)} • TP ${f(p.take_profit,6)} • uPnL ${f(d.unrealized_pnl,2)}`:'Žádná otevřená pozice';"
    new = "const p=d.position; document.getElementById('position').innerHTML=p?`<b>${p.symbol} ${p.side}</b> • entry ${f(p.entry_price,6)} • SL ${f(p.stop_loss,6)} • TP ${f(p.take_profit,6)}<br>Hrubý P/L <b class=\"${Number(d.unrealized_gross_pnl)>=0?'green':'red'}\">${Number(d.unrealized_gross_pnl)>=0?'+':''}${f(d.unrealized_gross_pnl,2)} USDC</b> • Čistý P/L <b class=\"${Number(d.unrealized_pnl)>=0?'green':'red'}\">${Number(d.unrealized_pnl)>=0?'+':''}${f(d.unrealized_pnl,2)} USDC</b> • Náklady ${f(d.estimated_costs,2)} USDC`:'Žádná otevřená pozice';"
    html = html.replace(old, new)
    html = html.replace("</body>", active_paper_navigation() + "</body>", 1)
    html = html.replace("⚡ BOT V8 ADAPTIVE BREAKOUT SCALPER", "24/7 PAPER — aktivní strategie")
    html = html.replace("PAPER • pouze BREAKOUT • čisté R:R 1:1,3", "Aktivní PAPER boti • <a href=\"/paper-archive\">Archiv vyřazených strategií</a>")
    fly_guard_card = """
<div class="card" id="flyGuardCard" style="display:none;border:1px solid #7a2b2b;background:#2a1518">
  <h2 style="margin-top:0">🛑 FLY BLOKOVÁN</h2>
  <div id="flyGuardText" class="red" style="font-weight:700">BLOKOVÁNO – DAILY LOSS LIMIT</div>
</div>
"""
    html = html.replace('<div class="card"><h2>📡 Trhy</h2>', fly_guard_card + '<div class="card" style="border:2px solid #5ce68b;background:rgba(92,230,139,.035)"><h2>✈️ FLY · TRHY</h2>')
    html = html.replace('document.getElementById(\'trades\').innerHTML=(d.trade_history||[]).slice(0,20).map(t=>`<div class="trade"><span>${t.symbol}</span><span>${t.side}</span><span>${t.reason}<br><small class="muted">Uzavřeno: ${closedTime(t.closed_at)}</small></span><span class="${Number(t.pnl)>=0?\'green\':\'red\'}">${f(t.pnl,2)}</span></div>`).join(\'\')||\'<div class="muted">Zatím bez obchodů.</div>\';', "document.getElementById('trades').innerHTML=renderTradeHistory(d.trade_history||[], 'USDC');")
    whale_card = """
<div class="card" style="border:2px solid #7dd3fc;background:rgba(125,211,252,.03)">
  <h2>🐋 BLUE WHALE · FIB + VWAP + TRENDLINE</h2>
  <div class="muted">PAPER • FIB + VWAP: BTC / ETH / SOL / XRP • Trendline 4h: XRP LONG</div>
  <div id="whaleStats" class="grid" style="margin-top:10px"></div>
  <div id="whaleTrendline" class="coin" style="margin-top:10px"></div>
  <div id="whaleSignals" class="coin muted" style="margin-top:10px"></div>
  <div id="whalePaused" class="yellow" style="margin-top:10px;font-weight:700"></div>
  <div id="whalePosition" class="coin muted" style="margin-top:10px">Načítám…</div>
  <details id="whaleHistory" open style="margin-top:12px"><summary style="cursor:pointer;font-weight:700">Historie obchodů</summary><div id="whaleTrades" style="margin-top:10px"></div></details>
  <div id="whaleHealth" class="muted" style="margin-top:10px">Načítám…</div>
</div>
"""
    fast_card = """
<div class="card" style="border:2px solid #ffd166;background:rgba(255,209,102,.025)">
  <h2 style="color:#ffd166">⚡ FAST EDGE SCALPER</h2>
  <div class="muted" style="margin-bottom:10px">XRP / ETH / SOL • rychlý momentum scalp • PAPER</div>
  <div id="fastStats" class="grid"></div>
  <div id="fastTrades" style="display:none;margin-top:10px"></div>
  <div id="fastPosition" class="coin muted" style="margin-top:10px">Načítám…</div>
  <div id="fastAnalysis" style="margin-top:10px"></div>
  <div id="fastHealth" class="muted" style="margin-top:10px">Načítám…</div>
</div>
"""
    leadlag_card = """
<div class="card" style="border:2px solid #4fc3f7;background:rgba(79,195,247,.03)">
  <h2 style="color:#4fc3f7">🔗 XRP LEAD-LAG SCALPER</h2>
  <div class="muted" style="margin-bottom:10px">BTC + ETH lead • XRP lag • order book potvrzení • PAPER</div>
  <div id="leadlagStats" class="grid"></div>
  <div id="leadlagPosition" class="coin muted" style="margin-top:10px">Načítám…</div>
  <div id="leadlagAnalysis" class="coin muted" style="margin-top:10px">Načítám analýzu…</div>
  <div style="margin-top:12px"><b>Poslední obchody</b></div>
  <div id="leadlagTrades" style="display:none;margin-top:6px"></div>
  <div id="leadlagHealth" class="muted" style="margin-top:10px">Načítám…</div>
</div>
"""
    tv_card = """
<div class="card" style="border:2px solid #4fc3f7;background:rgba(79,195,247,.03)">
  <h2 style="color:#4fc3f7">📊 TV CONSENSUS XRP</h2>
  <div class="muted" style="margin-bottom:10px">MA + MACD/Momentum + RSI/Stoch/CCI + ADX • 15m trend • PAPER</div>
  <div id="tvPause" class="yellow" style="display:none;margin:12px 0;font-weight:700">POZASTAVENO – nové vstupy vypnuté do ověření strategie</div>
  <div id="tvPosition" role="status" aria-live="polite" style="padding:18px;border:2px solid #566475;border-radius:14px;margin-bottom:14px">Načítám stav pozice…</div>
  <div id="tvStats" class="grid"></div>
  <div id="tvSignal" class="coin muted" style="margin-top:10px">Načítám…</div>
  <details id="tvHistory" open style="margin-top:12px"><summary style="cursor:pointer;font-weight:700">Historie obchodů</summary><div id="tvTrades" style="margin-top:10px"></div></details>
</div>
"""
    liquidity_hunter_card = """
<div class="card" style="border:2px solid #22d3ee;background:rgba(34,211,238,.03)">
  <h2 style="color:#22d3ee">🎯 LIQUIDITY HUNTER V2</h2>
  <div class="muted">Liquidity sweep → reclaim → potvrzení • XRP • 24/7 PAPER • risk 0,5 % • RR 2:1</div>
  <div id="lhv2Stats" class="grid" style="margin-top:10px"></div>
  <details id="lhv2History" open style="margin-top:12px">
    <summary style="cursor:pointer;font-weight:700">Historie obchodů (<span id="lhv2TradeCount">0</span>)</summary>
    <div id="lhv2Trades" style="margin-top:8px">Načítám historii…</div>
  </details>
  <div id="lhv2Position" class="coin muted" style="margin-top:10px">Načítám…</div>
  <div id="lhv2Analysis" class="coin muted" style="margin-top:10px">Načítám…</div>
  <div id="lhv2Health" class="muted" style="margin-top:10px">Načítám…</div>
</div>
"""
    bestof_card = """
<div class="card" style="border:2px solid #b388ff;background:rgba(179,136,255,.03)">
  <h2 style="color:#b388ff">🏆 BEST-OF</h2>
  <div class="muted" style="margin-bottom:10px">Výběr nejlepších setupů • 24/7 • PAPER</div>
  <div id="bestofStats" class="grid"></div>
  <div id="bestofStrategies" style="margin-top:12px"></div>
  <div id="bestofPosition" class="coin muted" style="margin-top:10px">Načítám…</div>
  <div style="margin-top:12px"><b>Poslední obchody</b></div>
  <div id="bestofTrades" style="margin-top:6px"></div>
  <div id="bestofHealth" class="muted" style="margin-top:10px">Načítám…</div>
</div>
"""
    html = html.replace('<div class="card muted" id="health">', whale_card + tv_card + bestof_card + liquidity_hunter_card + '<div class="card muted" id="health">')
    whale_js = """

function historyEscape(v){
 return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function historyDate(v){
 if(!v)return null;
 const d=new Date(v);
 return Number.isFinite(d.getTime())?d:null;
}
function historyTime(v){
 const d=historyDate(v);
 if(!d)return '—';
 const date=d.toLocaleDateString('cs-CZ',{timeZone:'Europe/Prague',day:'2-digit',month:'2-digit',year:'numeric'});
 const time=d.toLocaleTimeString('cs-CZ',{timeZone:'Europe/Prague',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
 return `${date}<br>${time}`;
}
function renderTradeHistory(trades,currency){
 const rows=trades.slice().sort((a,b)=>(historyDate(b.closed_at)?.getTime()??0)-(historyDate(a.closed_at)?.getTime()??0)).slice(0,20);
 if(!rows.length)return '<div class="muted">Zatím žádné uzavřené obchody.</div>';
 const colors={BTC:'#f7931a',ETH:'#8c9eff',SOL:'#14f195',XRP:'#4fc3f7'};
 return '<div class="muted history-note">Posledních 20 obchodů · datum a čas uzavření · český čas</div><div class="trade history-row history-heading"><span>Obchod / uzavřeno</span><span>Vstup → výstup</span><span>Důvod ukončení</span><span>Čistý výsledek</span></div>'+rows.map(t=>{
  const symbol=String(t.symbol||'—');
  const asset=symbol.replace(/(USDC|USDT|USD)$/,'');
  const color=colors[asset]||'#a7b6c6';
  const value=t.net_pnl??t.pnl;
  const pnl=value==null?NaN:Number(value);
  const valid=Number.isFinite(pnl);
  const detail=t.setup==='EMA_4H'?'BEST – EMA 4h':(t.strategy||t.setup||'');
  return `<div class="trade history-row"><span><b style="color:${color}">${historyEscape(symbol)}</b><br><b class="${t.side==='LONG'?'green':t.side==='SHORT'?'red':'muted'}">${historyEscape(t.side||'—')}</b><br><span class="history-time">${historyTime(t.closed_at)}</span></span><span>${f(t.entry??t.entry_price,6)}<br>→<br>${f(t.exit??t.exit_price,6)}</span><span>${historyEscape(t.reason||'—')}${detail?'<br><small class="muted">'+historyEscape(detail)+'</small>':''}</span><span class="${valid?(pnl>=0?'green':'red'):'muted'}">${valid?(pnl>=0?'+':'')+f(pnl,2):'—'} ${historyEscape(currency)}</span></div>`;
 }).join('');
}
async function refreshFlyGuard(){
 try{
  const r=await fetch('/analyze',{cache:'no-store'}),d=await r.json();
  const guard=document.getElementById('flyGuardCard');
  const guardText=document.getElementById('flyGuardText');
  if(!guard)return;
  const rs=d.risk_status||{};
  const rec=d.recovery_status||{};
  if(rec.breached && !rec.used){
   guard.style.display='block';
   guard.querySelector('h2').innerHTML='🟠 FLY RECOVERY MODE';
   guardText.className='yellow';
   guardText.innerHTML=`ČEKÁM NA 1× A+ XRP LONG • risk 0,15 % • dnešní PnL ${f(rec.today_pnl,2)} USDC • limit -${f(rec.daily_loss_limit,2)} USDC`;
  }else if(rs.blocked){
   guard.style.display='block';
   guard.querySelector('h2').innerHTML='🛑 FLY BLOKOVÁN';
   guardText.className='red';
   guardText.innerHTML=`BLOKOVÁNO – DAILY LOSS LIMIT • dnešní PnL ${f(rs.today_pnl,2)} USDC • limit -${f(rs.daily_loss_limit,2)} USDC`;
  }else{
   guard.style.display='none';
  }
 }catch(e){}
}
async function refreshWhale(){
 try{
  const r=await fetch('/whale/status',{cache:'no-store'}),w=await r.json(),ts=w.trades||[];
  const wins=ts.filter(t=>Number(t.net_pnl)>0).length;
  const pnl=ts.reduce((a,t)=>a+Number(t.net_pnl||0),0);
  const wr=ts.length?100*wins/ts.length:0;
  const ps=w.open_positions||[];
  const p=ps[0]||w.open_position||null;
  const unreal=w.equity==null?NaN:Number(w.equity)-Number(w.balance);
  const unrealText=`<span class="${unreal>=0?'green':'red'}">${unreal>=0?'+':''}${Number.isFinite(unreal)?f(unreal,2):'—'} USD</span>`;
  const realizedText=`<span class="${pnl>=0?'green':'red'}">${pnl>=0?'+':''}${f(pnl,2)} USD</span>`;
  document.getElementById('whaleStats').innerHTML=[
   ['Balance',f(w.balance,2)+' USD'],['Equity',w.equity==null?'Data nejsou aktuální':f(w.equity,2)+' USD'],
   ['Uzavřené obchody',ts.length],['Otevřené obchody',ps.length|| (p?1:0)],
   ['Win rate',f(wr,1)+' %'],['Realizované PnL',realizedText],
   ['Nerealizované PnL',unrealText],['Status',w.status||'—'],
   ['Obchodní stav',p?'OBCHOD OTEVŘEN':'⏳ ČEKÁM NA OBCHOD']
  ].map(x=>x[0]==='Uzavřené obchody' ? `<div class="coin" onclick="const e=document.getElementById('whaleHistory');e.open=true;e.scrollIntoView({behavior:'smooth',block:'start'})" style="cursor:pointer"><div class="muted">Uzavřené obchody</div><b>${x[1]}</b><div class="muted" style="font-size:12px;margin-top:5px">Klepni pro historii</div></div>` : `<div class="coin"><div class="muted">${x[0]}</div><b>${x[1]}</b></div>`).join('');
  const nt=ts.filter(t=>t.strategy==='TRENDLINE_4H_LONG');
  const nw=nt.filter(t=>Number(t.net_pnl)>0).length;
  const np=nt.reduce((a,t)=>a+Number(t.net_pnl||0),0);
  document.getElementById('whaleTrendline').innerHTML=`<b>Nová strategie: Trendline 4h · XRP LONG</b><br>Uzavřené: ${nt.length} • Win rate: ${nt.length?f(100*nw/nt.length,1)+' %':'— (zatím bez obchodů)'} • Čisté P/L: ${f(np,2)} USD<br><span class="muted">PAPER • cílové riziko 0,1 % (max. 35 % kapitálu, bez páky) • pevný SL 2 ATR a TP 2R • bez časového výstupu</span>`;
  document.getElementById('whalePosition').innerHTML=ps.length
   ? ps.map((p,i)=>`<div style="${i?'margin-top:10px;padding-top:10px;border-top:1px solid #29343e':''}"><b>#${i+1} ${p.symbol||'BTCUSDT'} ${p.side} · ${p.strategy||'Původní signál'}</b> • entry ${f(p.entry,6)} • SL ${f(p.stop,6)} • TP ${f(p.tp,6)} • risk ${f(p.risk_dollars,2)} USD</div>`).join('')+`<div style="margin-top:8px">Celkové uPnL <b class="${unreal>=0?'green':'red'}">${unreal>=0?'+':''}${f(unreal,2)} USD</b></div>`
   : (p
      ? `<b>${p.symbol||'BTCUSDT'} ${p.side} · ${p.strategy||'Původní signál'}</b> • entry ${f(p.entry,6)} • SL ${f(p.stop,6)} • TP ${f(p.tp,6)} • risk ${f(p.risk_dollars,2)} USD • uPnL ${unreal>=0?'+':''}${f(unreal,2)} USD`
      : '<b class="yellow">⏳ ČEKÁM NA OBCHOD</b><div style="margin-top:6px">Žádná otevřená Whale pozice.</div>');
  document.getElementById('whaleTrades').innerHTML=renderTradeHistory(ts, 'USD');
  const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const symbolStyle={
   BTCUSDT:{label:'BTC',accent:'#f7931a',bg:'rgba(247,147,26,.08)'},
   ETHUSDT:{label:'ETH',accent:'#8c9eff',bg:'rgba(140,158,255,.08)'},
   SOLUSDT:{label:'SOL',accent:'#14f195',bg:'rgba(20,241,149,.07)'},
   XRPUSDT:{label:'XRP',accent:'#4fc3f7',bg:'rgba(79,195,247,.08)'}
  };
  const checks=w.signal_checks||[];
  document.getElementById('whalePaused').textContent=(w.paused_strategies||[]).includes('VWAP_REVERSION')?'VWAP Reversion: POZASTAVENO – nové vstupy vypnuté do ověření':'';
  const grouped={};
  checks.forEach(a=>(grouped[a.symbol]||(grouped[a.symbol]=[])).push(a));
  const order=['BTCUSDT','ETHUSDT','SOLUSDT','XRPUSDT'];
  document.getElementById('whaleSignals').innerHTML=order.map(sym=>{
   const rows=grouped[sym]||[];
   if(!rows.length)return '';
   const s=symbolStyle[sym]||{label:sym,accent:'#a7b6c6',bg:'rgba(167,182,198,.06)'};
   const body=rows.map(a=>{
    const reason=String(a.reason||'');
    const ready=/^Obchod otevřen|^.* potvrzen$/i.test(reason);
    const waiting=/Čekám|Swing je příliš malý|příliš malý/i.test(reason);
    const stateColor=ready?'#5ce68b':waiting?'#ffd166':'#ff8a80';
    return `<div style="padding:9px 0;border-top:1px solid rgba(255,255,255,.07)">
      <div style="font-weight:800">${esc(a.strategy)}</div>
      <div style="margin-top:3px;color:${stateColor};font-weight:700">${esc(reason)}</div>
      ${a.fib_618!=null?`<div class="muted" style="margin-top:4px">0,618: ${f(a.fib_618,6)} · 0,786: ${f(a.fib_786,6)}</div>`:''}
      ${a.vwap!=null?`<div class="muted" style="margin-top:4px">VWAP: ${f(a.vwap,6)}</div>`:''}
     </div>`;
   }).join('');
   return `<div style="margin:10px 0;padding:12px 14px;border:2px solid ${s.accent};border-radius:14px;background:${s.bg}">
     <div style="font-size:22px;font-weight:900;color:${s.accent};letter-spacing:.3px">${s.label}</div>
     ${body}
    </div>`;
  }).join('')||'Načítám podmínky vstupu…';
  document.getElementById('whaleHealth').innerHTML=
   `<b>BTC cena:</b> ${w.market_price ? f(w.market_price,2)+" USD" : "—"} • <b>Scan:</b> ${w.last_scan||'—'}<br><b>Ukládání:</b> ${w.persistence||'memory'} • <b>Chyba:</b> ${esc(w.error||w.persistence_error||'žádná')}`;
 }catch(e){
  document.getElementById('whaleHealth').textContent='Whale dashboard error: '+e;
 }
}
"""
    fast_js = """
async function refreshFast(){
 try{
  const r=await fetch('/fast/status',{cache:'no-store'}),w=await r.json(),ts=w.trades||[];
  const wins=ts.filter(t=>Number(t.net_pnl)>0).length;
  const pnl=ts.reduce((a,t)=>a+Number(t.net_pnl||0),0);
  const wr=ts.length?100*wins/ts.length:0;
  const p=w.open_position;
  const unreal=Number(w.equity||0)-Number(w.balance||0);
  const assetStyle={
   XRPUSDC:{label:'XRP',accent:'#4fc3f7',bg:'rgba(79,195,247,.08)'},
   ETHUSDC:{label:'ETH',accent:'#8c9eff',bg:'rgba(140,158,255,.08)'},
   SOLUSDC:{label:'SOL',accent:'#14f195',bg:'rgba(20,241,149,.07)'}
  };
  const pnlText=`<span class="${pnl>=0?'green':'red'}">${pnl>=0?'+':''}${f(pnl,2)} USDC</span>`;
  document.getElementById('fastStats').innerHTML=[
   ['Balance',f(w.balance,2)+' USDC'],['Equity',f(w.equity,2)+' USDC'],
   ['Obchody',ts.length],['Win rate',f(wr,1)+' %'],['Realizované PnL',pnlText],
   ['Status',w.status||'—']
  ].map(x=>x[0]==='Obchody'
    ? `<div class="coin" id="fastTradesToggle" role="button" tabindex="0" style="cursor:pointer;border:1px solid #6b5b2a;touch-action:manipulation;user-select:none"><div class="muted">Obchody <span id="fastTradesArrow">▼</span></div><b>${x[1]}</b><div class="muted" style="font-size:12px;margin-top:5px">Klepni pro historii</div></div>`
    : `<div class="coin"><div class="muted">${x[0]}</div><b>${x[1]}</b></div>`).join('');
  const fastToggle=document.getElementById('fastTradesToggle');
  if(fastToggle){
   const toggleFastTrades=()=>{
    const e=document.getElementById('fastTrades'),arrow=document.getElementById('fastTradesArrow');
    if(!e)return;
    const open=e.style.display!=='block';
    e.style.display=open?'block':'none';
    if(arrow)arrow.textContent=open?'▲':'▼';
    if(open)setTimeout(()=>e.scrollIntoView({behavior:'smooth',block:'nearest'}),0);
   };
   fastToggle.onclick=toggleFastTrades;
   fastToggle.onkeydown=(ev)=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();toggleFastTrades();}};
  }
  document.getElementById('fastPosition').innerHTML=p
   ? `<b style="color:${(assetStyle[p.symbol]||{}).accent||'#eef4f8'}">${(assetStyle[p.symbol]||{}).label||p.symbol}</b> <b>${p.side}</b> • entry ${f(p.entry,6)} • SL ${f(p.stop,6)} • TP ${f(p.tp,6)} • uPnL <b class="${unreal>=0?'green':'red'}">${unreal>=0?'+':''}${f(unreal,2)} USDC</b>`
   : '<b class="yellow">⏳ ČEKÁM NA OBCHOD</b>';
  document.getElementById('fastAnalysis').innerHTML=(w.analysis||[]).map(a=>{
   const st=assetStyle[a.symbol]||{label:a.symbol,accent:'#a7b6c6',bg:'rgba(167,182,198,.06)'};
   const sig=a.fast_signal||'WAIT';
   const stateColor=sig==='LONG'?'#5ce68b':sig==='SHORT'?'#ff6b6b':'#ffd166';
   return `<div style="margin:9px 0;padding:12px 14px;border:2px solid ${st.accent};border-radius:14px;background:${st.bg}">
    <div style="font-size:21px;font-weight:900;color:${st.accent}">${st.label}</div>
    <div style="margin-top:5px">Signál <b style="color:${stateColor}">${sig}</b> • score ${a.fast_score??'—'} • vol ${f(a.volume_ratio,2)}x • z ${f(a.z_momentum,2)} • book ${f(a.book_imbalance,3)}</div>
    <div class="muted" style="margin-top:4px">${(a.fast_blockers||[]).length?'Blokuje: '+a.fast_blockers.join(' • '):'Podmínky bez blokace'}</div>
   </div>`;
  }).join('')||'<div class="coin muted">Načítám analýzu…</div>';
  document.getElementById('fastTrades').innerHTML=renderTradeHistory(ts, 'USDC');
  document.getElementById('fastHealth').textContent=`Scan: ${w.last_scan||'—'} • ukládání: ${w.persistence||'memory'} • chyba: ${w.error||w.persistence_error||'žádná'}`;
 }catch(e){
  document.getElementById('fastHealth').textContent='FAST dashboard error: '+e;
 }
}
"""
    leadlag_js = """
async function refreshLeadLag(){
 try{
  const r=await fetch('/leadlag/status',{cache:'no-store'}),w=await r.json(),ts=w.trades||[];
  const wins=ts.filter(t=>Number(t.net_pnl)>0).length;
  const pnl=ts.reduce((a,t)=>a+Number(t.net_pnl||0),0);
  const fees=ts.reduce((a,t)=>a+Number(t.fees||0),0);
  const wr=ts.length?100*wins/ts.length:0;
  const p=w.open_position;
  const unreal=Number(w.equity||0)-Number(w.balance||0);
  const pnlText=`<span class="${pnl>=0?'green':'red'}">${pnl>=0?'+':''}${f(pnl,2)} USDC</span>`;
  const unrealText=`<span class="${unreal>=0?'green':'red'}">${unreal>=0?'+':''}${f(unreal,2)} USDC</span>`;
  document.getElementById('leadlagStats').innerHTML=[
   ['Balance',f(w.balance,2)+' USDC'],['Equity',f(w.equity,2)+' USDC'],
   ['Obchody',ts.length],['Win rate',f(wr,1)+' %'],
   ['Realizované PnL',pnlText],['Poplatky',f(fees,2)+' USDC'],
   ['Nerealizované PnL',unrealText],['Status',w.status||'—'],
   ['Obchodní stav',p?'OBCHOD OTEVŘEN':'⏳ ČEKÁM NA OBCHOD']
  ].map(x=>x[0]==='Obchody' ? `<div class="coin" onclick="const e=document.getElementById('leadlagTrades');const open=e.style.display!=='block';e.style.display=open?'block':'none';this.querySelector('.leadlag-arrow').textContent=open?'▲':'▼'" style="cursor:pointer"><div class="muted">Obchody <span class="leadlag-arrow">▼</span></div><b>${x[1]}</b><div class="muted" style="font-size:12px;margin-top:5px">Klepni pro historii</div></div>` : `<div class="coin"><div class="muted">${x[0]}</div><b>${x[1]}</b></div>`).join('');
  document.getElementById('leadlagPosition').innerHTML=p
   ? `<b>XRPUSDC ${p.side}</b> • entry ${f(p.entry,6)} • SL ${f(p.stop,6)} • TP ${f(p.tp,6)} • risk ${f(p.risk_dollars,2)} USDC • uPnL ${unreal>=0?'+':''}${f(unreal,2)} USDC`
   : '<b class="yellow">⏳ ČEKÁM NA OBCHOD</b><div style="margin-top:6px">Žádná otevřená Lead-Lag pozice.</div>';
  const a=w.analysis||{};
  const scanText=w.last_scan?new Date(w.last_scan).toLocaleString('cs-CZ'):'—';
  const blockerList=a.blockers||[];
  const blockerText=blockerList.length
   ? 'Blokuje vstup: '+blockerList.slice(0,5).join(' • ')
   : (a.signal==='WAIT'?'Čekám na nový setup':'Vstupní podmínky splněny');
  const tradeState=p?'🟢 OBCHOD OTEVŘEN':'⏳ ČEKÁM NA OBCHOD';
  document.getElementById('leadlagAnalysis').innerHTML=
   `<b class="${p?'green':'yellow'}">${tradeState}</b> • poslední scan ${scanText}<br>
   Signal <b>${a.signal||'WAIT'}</b> •
   <span style="color:#f7931a;font-weight:800">BTC ${f(Number(a.btc_return||0)*100,3)} %</span> •
   <span style="color:#8c9eff;font-weight:800">ETH ${f(Number(a.eth_return||0)*100,3)} %</span> •
   <span style="color:#4fc3f7;font-weight:800">XRP ${f(Number(a.xrp_return||0)*100,3)} %</span> •
   lag ${f(Number(a.lag_return||0)*100,3)} % • book ${f(a.book_imbalance,3)}<br><span class="muted">${blockerText}</span>`;
  document.getElementById('leadlagTrades').innerHTML=renderTradeHistory(ts, 'USDC');
  document.getElementById('leadlagHealth').textContent=
   `Scan: ${w.last_scan||'—'} • ukládání: ${w.persistence||'memory'} • chyba: ${w.error||w.persistence_error||'žádná'}`;
 }catch(e){
  document.getElementById('leadlagHealth').textContent='Lead-Lag dashboard error: '+e;
 }
}
"""
    tv_js = """
async function refreshTV(){
 try{
  const r=await fetch('/tv/status',{cache:'no-store'});
  if(!r.ok)throw new Error('HTTP '+r.status);
  const w=await r.json(),a=w.analysis||{},ts=w.trades||[];
  document.getElementById('tvPause').style.display=w.trading_paused?'block':'none';
  const p=w.open_position;
  const updated=Date.parse(w.last_scan||'');
  const stale=!Number.isFinite(updated)||Date.now()-updated>60000||Boolean(w.error)||Boolean(w.exit_error);
  const net=Number(w.equity)-Number(w.balance);
  const validNet=w.equity!=null&&w.balance!=null&&Number.isFinite(net);
  const color=stale?'#ffd166':p?(net>=0?'#5ce68b':'#ff6b6b'):'#a7b6c6';
  const positionBox=document.getElementById('tvPosition');
  positionBox.style.borderColor=color;
  positionBox.style.background=p&&!stale?(net>=0?'#10271d':'#2c171d'):'#10171f';
  const signedNet=validNet?(net>=0?'+':'')+f(net,2):'—';
  positionBox.innerHTML=p
    ? `<div style="font-size:22px;font-weight:800">● ${stale?'POSLEDNÍ ZNÁMÁ POZICE':'V POZICI'} — ${p.side}</div>
       <div style="margin-top:6px;font-weight:700">${p.symbol||'XRPUSDC'} • PAPER</div>
       <div style="margin-top:16px">${stale?'Poslední známý':'Aktuální'} čistý zisk / ztráta</div>
       <div style="font-size:clamp(30px,8vw,48px);font-weight:800;line-height:1.2;color:${color};margin:6px 0">${signedNet} <span style="font-size:18px">USDC</span></div>
       <div style="font-size:13px;opacity:.8">Po poplatcích a simulovaném skluzu při uzavření</div>
       <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:12px;margin-top:18px">
       <div>Vstup<br><b>${f(p.entry,6)}</b></div><div>Aktuální cena<br><b style="font-size:22px">${f(w.current_price??a.price,6)}</b></div><div>Stop-loss<br><b>${f(p.stop,6)}</b></div><div>Cíl zisku<br><b>${f(p.tp,6)}</b></div></div>
       <div style="margin-top:12px">${p.profit_protected?'🛡 Ochrana zisku aktivní':'Stop-loss aktivní'} • Otevřeno ${closedTime(p.opened_at)}</div>`
    : `<div style="font-size:22px;font-weight:800">${stale?'POSLEDNÍ ZNÁMÝ STAV: BEZ POZICE':'BEZ POZICE — ČEKÁ NA OBCHOD'}</div><div style="margin-top:12px">Žádný otevřený obchod • PAPER</div>`;
  positionBox.innerHTML+=`<div style="margin-top:12px;font-size:13px;color:${stale?'#ffd166':'#a7b6c6'}">${stale?'⚠ Data nejsou aktuální. ':''}Poslední výpočet: ${closedTime(w.last_scan)}</div>`;
  const wins=ts.filter(t=>Number(t.net_pnl)>0).length;
  const wr=ts.length?100*wins/ts.length:0;
  const pnl=ts.reduce((s,t)=>s+Number(t.net_pnl||0),0);
  document.getElementById('tvStats').innerHTML=`
   <div class="coin"><div class="muted">Balance</div><b>${f(w.balance,2)} USDC</b></div>
   <div class="coin"><div class="muted">Equity</div><b>${f(w.equity,2)} USDC</b></div>
   <div class="coin" id="tvTradesToggle" style="cursor:pointer;border:1px solid #334155">
    <div class="muted">Obchody</div><b>${ts.length}</b>
    <div class="muted" style="font-size:12px;margin-top:5px">Klepni pro historii</div>
   </div>
   <div class="coin"><div class="muted">Win rate</div><b>${f(wr,1)} %</b></div>
   <div class="coin"><div class="muted">Zisk / ztráta uzavřených obchodů</div><b>${pnl>=0?'+':''}${f(pnl,2)} USDC</b></div>
   <div class="coin"><div class="muted">Status</div><b>${w.status||'—'}</b></div>`;
  const toggle=document.getElementById('tvTradesToggle');
  if(toggle) toggle.onclick=()=>{
   const e=document.getElementById('tvHistory');e.open=true;e.scrollIntoView({behavior:'smooth',block:'start'});
  };
  const sig=a.signal||'WAIT', cls=sig==='LONG'?'green':sig==='SHORT'?'red':'yellow';
  document.getElementById('tvSignal').innerHTML=`<b class="${cls}">${sig}</b> • L/S ${f(a.long_score,1)} / ${f(a.short_score,1)} • accel ${f(a.long_accel,1)} / ${f(a.short_accel,1)} • 15m ${a.trend_15m||'—'}<br><span class="muted">MA buy/sell ${a.ma_buy??'—'}/${a.ma_sell??'—'} • ADX ${f(a.adx5,1)} • volume ${f(a.volume_ratio,2)}x • ${p?'OBCHOD OTEVŘEN':'ČEKÁM NA SETUP'}</span>`;
  const tvDetails = p
    ? `<br><b>XRPUSDC ${p.side}</b> • vstup ${f(p.entry,6)} • SL ${f(p.stop,6)} • TP ${f(p.tp,6)}<br>Čistý otevřený P/L ${f(Number(w.equity)-Number(w.balance),2)} USDC • ${p.profit_protected?'OCHRANA ZISKU AKTIVNÍ':'Základní stop-loss'}`
    : `<br>${w.status==='daily_loss_guard'?'Denní limit ztráty — nové vstupy pozastaveny do '+closedTime(w.guard_until):((a.blockers||[]).join(' • ') || 'Signál připraven / kontroluji rizikové limity')}${w.cooldown_until&&Date.parse(w.cooldown_until)>Date.now()?' • Pauza do '+closedTime(w.cooldown_until):''}<br>Cena ${f(w.current_price??a.price,6)} • ${w.build||''}`;
  document.getElementById('tvSignal').innerHTML += tvDetails;
  document.getElementById('tvTrades').innerHTML=renderTradeHistory(ts, 'USDC');
 }catch(e){
  document.getElementById('tvPosition').innerHTML='<b style="font-size:22px;color:#ffd166">⚠ STAV POZICE NELZE OVĚŘIT</b><div style="margin-top:10px">Spojení se nezdařilo. Čekám na nová data.</div>';
  document.getElementById('tvPosition').style.borderColor='#ffd166';
  document.getElementById('tvSignal').textContent='TV Consensus error: '+e;
 }
}
"""
    liquidity_hunter_js = """
async function refreshLiquidityHunterV2(){
 if(window.lhv2Retired)return; // archived + flat: card removed, no more polling
 try{
  const r=await fetch('/liquidity-v2/status',{cache:'no-store'}),d=await r.json();
  if(!r.ok)throw new Error(d.last_error||('HTTP '+r.status));
  {const ps0=d.positions||{}, open0=(Array.isArray(ps0)?ps0:Object.values(ps0)).length;
   if(d.archived&&d.flat_confirmed===true&&!open0){ // Owner 2026-12-10 (#100/#108): archived Hunter V2 leaves the active dashboard only after a loaded, fresh, explicitly flat state (Dot #103 7625313246); unknown/stale state keeps polling
    const card=document.getElementById('lhv2Stats').closest('.card'); if(card)card.style.display='none';
    if(card&&!document.getElementById('lhv2ArchiveNote'))card.insertAdjacentHTML('afterend','<div id="lhv2ArchiveNote" hidden aria-hidden="true" style="display:none!important"></div>');
    window.lhv2Retired=true; return;
   }}
  const ts=d.trades||[], wins=ts.filter(t=>Number(t.pnl)>0).length, wr=ts.length?100*wins/ts.length:0;
  document.getElementById('lhv2Stats').innerHTML=[['Balance',f(d.balance,2)+' USDT'],['Obchody',ts.length],['Win rate',f(wr,1)+' %'],['Risk',f(d.risk_per_trade_pct,1)+' %'],['RR','1:'+f(d.net_rr,1)],['Stav',d.archived?'ARCHIV':(d.running?'BĚŽÍ':'STOP')]].map(x=>`<div class="coin"><div class="muted">${x[0]}</div><b>${x[1]}</b></div>`).join('');
  document.getElementById('lhv2TradeCount').textContent=ts.length;
  document.getElementById('lhv2Trades').innerHTML=renderTradeHistory(ts,'USDT');
  const tradeStat=document.getElementById('lhv2Stats').children[1];
  const historyButton=document.createElement('button');
  historyButton.type='button';
  historyButton.style.cssText='cursor:pointer;color:inherit;background:transparent;border:1px solid #334155;border-radius:6px;padding:6px;margin-top:6px;font:inherit';
  historyButton.textContent='Zobrazit historii';
  historyButton.onclick=()=>{const history=document.getElementById('lhv2History');history.open=true;history.scrollIntoView({behavior:'smooth',block:'start'});};
  tradeStat.appendChild(historyButton);
  const ps=d.positions||{}, arr=Array.isArray(ps)?ps:Object.values(ps);
  document.getElementById('lhv2Position').innerHTML=arr.length?'<b class="green">OBCHOD OTEVŘEN</b>'+(d.archived?' • dobíhá do stopu/cíle, nové vstupy vypnuté':''):(d.archived?'<b class="muted">⏸ ARCHIVOVÁNO – nové vstupy vypnuté, historie zachována</b>':'<b class="yellow">ČEKÁM NA OBCHOD</b>');
  const a=(d.analysis||{}).XRPUSDT||Object.values(d.analysis||{})[0]||{};
  document.getElementById('lhv2Analysis').innerHTML=d.archived?historyEscape(d.archive_reason||'Archivováno'):'<b>'+historyEscape(a.signal||'WAIT')+'</b> • '+historyEscape(a.reason||'čekám na setup');
  document.getElementById('lhv2Health').innerHTML=(d.running?'<span class="green">● 24/7 BĚŽÍ</span>':'<span class="red">● STOP</span>')+' • poslední cyklus '+historyEscape(d.last_cycle_at||'—')+(d.last_error?'<br>'+historyEscape(d.last_error):'');
 }catch(e){document.getElementById('lhv2Health').innerHTML='<span class="yellow">Stav nelze načíst</span> • '+historyEscape(e);}
}
"""
    bestof_js = """
function renderBestOfPosition(p){
 const finite=v=>v!=null&&Number.isFinite(Number(v));
 const valid=finite(p.unrealized_net_pnl),net=Number(p.unrealized_net_pnl);
 const age=Date.now()-Date.parse(p.price_updated_at||'');
 const stale=p.price_stale||!Number.isFinite(age)||age>30000;
 const color=stale||!valid?'#ffd166':net>=0?'#5ce68b':'#ff6b6b';
 const signed=v=>(Number(v)>=0?'+':'')+f(v,2);
 return `<div style="border:2px solid ${color};border-radius:14px;padding:16px;margin-top:12px;background:#10171f">
 <div style="font-size:22px;font-weight:800">${historyEscape(p.symbol)} <span class="${p.side==='LONG'?'green':'red'}">${historyEscape(p.side)}</span></div>
 <div style="margin-top:6px">OTEVŘENÝ OBCHOD • PAPER • ${p.setup==='EMA_4H'?'BEST – EMA 4h':historyEscape(p.setup||'BEST')}</div>
 <div style="margin-top:14px">${stale?'Poslední známý':'Průběžný'} čistý zisk / ztráta</div>
 <div style="font-size:32px;font-weight:800;color:${color}">${valid?signed(net):'—'} USDT</div>
 <div>${finite(p.unrealized_net_pct)?signed(p.unrealized_net_pct)+' % z hodnoty pozice':''}</div>
 <div class="muted" style="font-size:12px;margin-top:5px">Odhad po vstupním a výstupním poplatku a skluzu při uzavření</div>
 <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:16px">
 <div>Vstupní cena<br><b>${f(p.entry_price,6)}</b></div>
 <div>${stale?'Poslední cena':'Aktuální cena'}<br><b>${finite(p.current_price)?f(p.current_price,6):'—'}</b></div>
 <div>Stop-loss<br><b>${f(p.stop_loss,6)}</b></div><div>Take-profit<br><b>${p.take_profit==null?'Posouvaný SL + EMA výstup':f(p.take_profit,6)}</b></div></div>
 <div style="margin-top:12px">Otevřeno: ${historyTime(p.opened_at)}</div>
 <div class="muted" style="margin-top:8px">Cena aktualizována: ${historyTime(p.price_updated_at)}</div>
 ${stale?'<div style="color:#ffd166;margin-top:8px">⚠ Cena není aktuální — čekám na nová data.</div>':''}</div>`;
}
async function refreshBestOf(){
 const box=document.getElementById('bestofPosition');
 try{
  const r=await fetch('/bestof/status',{cache:'no-store',signal:AbortSignal.timeout(10000)});
  if(!r.ok)throw new Error('HTTP '+r.status);
  const d=await r.json(),ts=d.trades||[];
  const wins=ts.filter(t=>Number(t.pnl)>0).length,wr=ts.length?100*wins/ts.length:0;
  const ps=Array.isArray(d.positions)?d.positions:Object.values(d.positions||{});
  document.getElementById('bestofStats').innerHTML=[['Balance',f(d.balance,2)+' USDT'],['Uzavřené obchody',ts.length],['Otevřené obchody',ps.length],['Win rate',f(wr,1)+' %']].map(x=>`<div class="coin"><div class="muted">${x[0]}</div><b>${x[1]}</b></div>`).join('');
  const ema=d.ema4h||{};
  document.getElementById('bestofStrategies').innerHTML=(ema.strategy_groups||ema.groups||[]).map(g=>`<div class="coin" style="margin-top:8px;border:1px solid ${g.setup==='EMA_4H'?'#b388ff':'#334155'}"><b>${historyEscape(g.label)}</b><br>Uzavřené: ${g.trades} • Otevřené: ${g.open_positions} • Win rate: ${g.win_rate==null?'—':f(g.win_rate,1)+' %'}<br>Čistý výsledek: <b class="${g.net_pnl>=0?'green':'red'}">${g.net_pnl>=0?'+':''}${f(g.net_pnl,2)} USDT</b></div>`).join('')+
   '<div class="muted" style="margin-top:8px">Statistiky: '+historyEscape(ema.stats_scope||'')+'<br>EMA 4h: PAPER LONG • risk 0,1 % • společně max. '+historyEscape(ema.max_shared_positions??2)+' pozice</div>'+Object.entries(ema.checks||{}).map(([sym,a])=>`<div class="muted" style="margin-top:5px"><b>${historyEscape(sym)}</b>: ${historyEscape(a.reason)}${a.candle_time?'<br>Poslední uzavřená 4h svíčka: '+historyTime(a.candle_time):''}</div>`).join('');
  box.innerHTML=ps.length?ps.map(renderBestOfPosition).join(''):'Žádná otevřená pozice — čekám na obchod';
  document.getElementById('bestofTrades').innerHTML=renderTradeHistory(ts,'USDT');
  const cycle=Date.parse(d.last_cycle_at||'');
  const healthy=Number.isFinite(cycle)&&Date.now()-cycle<90000&&!d.last_error;
  document.getElementById('bestofHealth').innerHTML='Build: '+historyEscape(d.build||'—')+' • '+(healthy?'<span class="green">Běží</span>':'<span class="yellow">Stav není aktuální</span>')+' • '+historyEscape(d.persistence||'—')+'<br>Obnova přehledu každých 15 sekund při aktivní záložce'+(d.last_error?'<br>'+historyEscape(d.last_error):'');
 }catch(e){
  box.innerHTML='<b class="yellow">⚠ Stav pozic nelze ověřit. Spojení se nezdařilo — čekám na nová data.</b>';
  document.getElementById('bestofHealth').textContent='BEST-OF status nedostupný';
 }
}
"""
    html = html.replace("refresh();setInterval(refresh,10000);", whale_js + tv_js + liquidity_hunter_js + bestof_js + "let dashboardRefreshBusy=false;async function refreshDashboardVisible(){if(document.hidden||dashboardRefreshBusy)return;dashboardRefreshBusy=true;try{await Promise.allSettled([refresh(),refreshWhale(),refreshTV(),refreshLiquidityHunterV2(),refreshBestOf()]);}finally{dashboardRefreshBusy=false;}}refreshDashboardVisible();setInterval(refreshDashboardVisible,15000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshDashboardVisible();});")
    # Bound dashboard fetches, including response body consumption.
    html = html.replace("fetch('/analyze',{cache:'no-store'})", "fetch('/analyze',{cache:'no-store',signal:AbortSignal.timeout(10000)})")
    for endpoint in ('/whale/status', '/tv/status', '/liquidity-v2/status'):
        html = html.replace("fetch('" + endpoint + "',{cache:'no-store'})", "fetch('" + endpoint + "',{cache:'no-store',signal:AbortSignal.timeout(10000)})")
    html = html.replace('</style>', """
/* Shared trade history: 2026-09-28 */
.history-note{font-size:12px;margin:8px 0}
.trade.history-row{grid-template-columns:1.2fr 1fr 1fr 1fr;align-items:start;gap:8px;padding:12px 0}
.history-row>span{min-width:0;overflow-wrap:anywhere}
.history-time{font-variant-numeric:tabular-nums}
.trade.history-heading{font-size:11px;color:#a7b6c6;padding:8px 0}
@media(max-width:420px){.trade.history-row{font-size:11px;gap:5px}.trade.history-heading{font-size:10px}}
</style>""")
    html = html.replace('</body>', """<script>
document.addEventListener('DOMContentLoaded',()=>{
  // Owner 2026-11-06: hide bots that do not run (paused FLY/FAST/LEADLAG/TV/WHALE/BEST/SWING); NEWS/ELITE have their own fresh-flat guards.
  // Data stays in the database and JSON endpoints; only the dashboard cards are hidden.
  const stopped=['✈️ FLY · TRHY','📜 Poslední obchody','🛑 FLY BLOKOVÁN','📊 TV CONSENSUS','🔗 XRP LEAD-LAG',
    '⚡ FAST EDGE','🐋 BLUE WHALE','🏆 BEST-OF','📈 AROON + SUPERTREND'];
  const hideStopped=()=>document.querySelectorAll('.card').forEach(card=>{
    const h=card.querySelector('h2');
    if(h && stopped.some(x=>h.textContent.includes(x))) card.style.display='none';
  });
  hideStopped(); setTimeout(hideStopped,1500); setInterval(hideStopped,5000);
  const topCards=[...document.querySelectorAll('.card')];
  topCards.forEach(card=>{
    const txt=(card.textContent||'');
    if(txt.includes('Balance') && txt.includes('Equity') && txt.includes('Win rate') && txt.includes('Fees') && !card.querySelector('h2')) card.style.display='none';
  });
});
</script></body>""")
    html = news_dashboard.enhance(html)
    html = swing_dashboard.enhance(html)
    html = __import__('elite_paper_dashboard').enhance(html)
    html = lh_whale_dashboard.enhance(html)
    # Force both liquidity cards into the same visible grid, independent of legacy injection points.
    if 'id="lhWhaleStatus"' not in html:
        html = html.replace('<div class="card muted" id="health">', lh_whale_dashboard.CARD + '<div class="card muted" id="health">', 1)
        html = html.replace('</body>', lh_whale_dashboard.SCRIPT + '</body>')
    # Move the original Hunter card directly before V2 so they are visibly adjacent.
    import re as _re
    _m = _re.search(r'(<div class="card" style="border:2px solid #66e0c1[\\s\\S]*?<div id="lhWhaleStatus"[\\s\\S]*?</div></div>)', html)
    if _m and '🎯 LIQUIDITY HUNTER V2' in html:
        _card = _m.group(1)
        html = html[:_m.start()] + html[_m.end():]
        html = html.replace('<div class="card" style="border:2px solid #22d3ee', _card + '<div class="card" style="border:2px solid #22d3ee', 1)
    if PAUSED_BOTS:
        banner = ''
        html = html.replace('<div class="wrap">', '<div class="wrap">' + banner, 1)
        html = html.replace("w.status||'—'", "w.status==='paused'?'⏸ POZASTAVENO':(w.status||'—')")
    html = _hide_paused_fly_cards(html, PAUSED_BOTS)
    if _hunter_v1 is not None:
        html = _hunter_v1.enhance(html)
    if _spot_led_forward is not None:
        html = _spot_led_forward.enhance(html)
    if _spot_led_v3 is not None:
        html = _spot_led_v3.enhance(html)
    if _spot_led_v4 is not None:
        html = _spot_led_v4.enhance(html)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.on_event("startup")
async def start_whale_worker():
    global _whale_task, _tv_task, _bestof_task
    whale.init_persistence()
    leadlag.install(base)
    fast.install(base)
    tv.install(base)
    # P1 (owner 2027-01-02, #145 8301610275): WHALE worker runs only while not verified fresh-flat.
    def _start_whale():
        global _whale_task
        if _whale_task is None or _whale_task.done():
            _whale_task = __import__("asyncio").create_task(whale.bot_loop())
        return _whale_task
    p1_scan_retirement.launch("WHALE", _start_whale, p1_scan_retirement.whale_check(whale))
    if not getattr(app.state, "leadlag_task", None) or app.state.leadlag_task.done():
        app.state.leadlag_task = __import__("asyncio").create_task(leadlag.bot_loop())
    if not getattr(app.state, "fast_task", None) or app.state.fast_task.done():
        app.state.fast_task = __import__("asyncio").create_task(fast.bot_loop())
    if _tv_task is None or _tv_task.done():
        _tv_task = __import__("asyncio").create_task(tv.bot_loop())
    if bestof.core.http_client is None:
        bestof.core.http_client = __import__("httpx").AsyncClient(
            timeout=__import__("httpx").Timeout(10.0),
            limits=__import__("httpx").Limits(max_connections=8,max_keepalive_connections=4,keepalive_expiry=30.0),
            headers={"User-Agent":"bestof-paper-24-7/1.0"},
        )
    bestof.core.init_db()
    bestof.core.load_state()
    # P1: BEST (incl. EMA 4h) scan loop only while not verified fresh-flat; core/http_client/
    # get_klines/get_live_price stay initialised for LH-WHALE/SWING/LIQUIDITY.
    def _start_bestof():
        global _bestof_task
        if _bestof_task is None or _bestof_task.done():
            _bestof_task = __import__("asyncio").create_task(bestof.core.trading_loop())
        return _bestof_task
    p1_scan_retirement.launch("BEST", _start_bestof, p1_scan_retirement.best_check(bestof.core))
    # P1: AROON + SUPERTREND share one worker; stops only when both families are fresh-flat.
    p1_scan_retirement.launch("SWING", lambda: swing_paper.start_worker(bestof.core),
                              p1_scan_retirement.swing_check(bestof.core, swing_paper))


@app.on_event("shutdown")
async def stop_p1_supervisors():
    await p1_scan_retirement.shutdown()

@app.on_event("startup")
async def start_polymarket_paper():
    # PAPER simulace Polymarket Up/Down (vlastní vlákno, žádné objednávky).
    try:
        import polymarket_paper.service as pm_paper
        pm_paper.start()
    except Exception as exc:
        print("PM PAPER start failed", repr(exc)[:300], flush=True)


@app.get("/polymarket-paper", response_class=HTMLResponse)
async def polymarket_paper_page():
    import polymarket_paper.service as pm_paper
    data = await __import__("asyncio").to_thread(pm_paper.status)
    return HTMLResponse(pm_paper.page_html(data), headers={"Cache-Control": "no-store"})


@app.get("/polymarket-paper/status")
async def polymarket_paper_status():
    import polymarket_paper.service as pm_paper
    data = await __import__("asyncio").to_thread(pm_paper.status)
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@app.get("/whale/status")
async def whale_status():
    data={k:v for k,v in whale.state.items() if k not in {"signal_journal","candidate_journal"}}
    data=p1_scan_retirement.status_overlay("WHALE",data)  # P1 R3: live supervisor, no stale archived flag
    return JSONResponse({**data,"trendline_stats":whale.whale_trendline.snapshot(whale.state)}, headers={"Cache-Control":"no-store"})


@app.get("/whale/signal-journal")
async def whale_signal_journal():
    return JSONResponse({"observations":whale.state.get("signal_journal",[]),
                         "capacity":500,"build":whale.SIGNAL_POLICY_VERSION,
                         "scope":"Recorded scan diagnostics and sampled prices; not a backtest"},
                        headers={"Cache-Control":"no-store"})


@app.get("/whale/candidate-journal")
async def whale_candidate_journal():
    return JSONResponse({"candidates":whale.state.get("candidate_journal",[]),"capacity":1000,
                         "scope":"Unique candidates with sampled future marks; not a profitability backtest"},
                        headers={"Cache-Control":"no-store"})


@app.get("/leadlag/status")
async def leadlag_status():
    return JSONResponse(leadlag.state, headers={"Cache-Control":"no-store"})


def _fly_trade_metrics(rows):
    rows=list(rows or [])
    wins=[t for t in rows if float(t.get("pnl") or 0)>0]
    losses=[t for t in rows if float(t.get("pnl") or 0)<0]
    pnl=sum(float(t.get("pnl") or 0) for t in rows)
    fees=sum(float(t.get("fees") or 0) for t in rows)
    avg_win=(sum(float(t.get("pnl") or 0) for t in wins)/len(wins)) if wins else 0.0
    avg_loss=(sum(float(t.get("pnl") or 0) for t in losses)/len(losses)) if losses else 0.0
    equity=peak=max_dd=0.0
    for t in reversed(rows):
        equity+=float(t.get("pnl") or 0)
        peak=max(peak,equity)
        max_dd=max(max_dd,peak-equity)
    return {
        "count":len(rows),"wins":len(wins),"losses":len(losses),
        "win_rate":(100.0*len(wins)/len(rows)) if rows else 0.0,
        "net_pnl":pnl,"fees":fees,"avg_win":avg_win,"avg_loss":avg_loss,
        "max_drawdown":max_dd,
    }


@app.get("/fly/status")
async def fly_status():
    rows=list(getattr(base,"trade_history",[]) or [])
    cutoff=datetime.now(timezone.utc)-timedelta(hours=24)
    recent=[]
    for t in rows:
        try:
            raw=t.get("closed_at")
            if raw and datetime.fromisoformat(str(raw).replace("Z","+00:00"))>=cutoff:
                recent.append(t)
        except Exception:
            pass
    return JSONResponse({
        "build":getattr(base,"FLY_LAYER_BUILD",None),
        "mode":"PAPER",
        "status":"paused" if "FLY" in PAUSED_BOTS else ("running" if getattr(base,"last_cycle_at",None) and not getattr(base,"last_error",None) else "error"),
        "trading_paused":"FLY" in PAUSED_BOTS,
        "last_cycle_at":getattr(base,"last_cycle_at",None),
        "error":getattr(base,"last_error",None),
        "persistence":"postgres" if getattr(base,"DATABASE_URL",None) else "memory",
        "balance":getattr(base,"PAPER_BALANCE",None),
        "open_position":getattr(base,"paper_position",None),
        "all_time":_fly_trade_metrics(rows),
        "last_24h":_fly_trade_metrics(recent),
        "last_trade_at":rows[0].get("closed_at") if rows else None,
    },headers={"Cache-Control":"no-store"})


@app.get("/fly/accounting-audit")
async def fly_accounting_audit():
    try:
        data=await __import__('asyncio').to_thread(__import__('v8_fly_layer').accounting_audit)
        return JSONResponse(data,headers={"Cache-Control":"no-store"})
    except Exception:
        return JSONResponse({"verified":False,"reason":"Accounting database unavailable"},
                            status_code=503,headers={"Cache-Control":"no-store"})


@app.get("/tv/status")
async def tv_status():
    return JSONResponse(tv.state, headers={"Cache-Control":"no-store"})

def _age_seconds(value):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
    except Exception:
        return None


@app.get("/liquidity-v2/status")
async def liquidity_v2_status():
    return JSONResponse(liquidity_monitor.snapshot(), headers={"Cache-Control":"no-store"})

@app.api_route("/combined/health", methods=["GET", "HEAD"])
async def combined_health():
    lh_status = lh_whale.snapshot()
    liquidity_status = liquidity_monitor.snapshot()
    fly_age = _age_seconds(getattr(base, "last_cycle_at", None))
    whale_age = _age_seconds(whale.state.get("last_scan"))
    leadlag_age = _age_seconds(leadlag.state.get("last_scan"))
    fast_age = _age_seconds(fast.state.get("last_scan"))
    tv_age = _age_seconds(tv.state.get("last_scan"))
    best_age = _age_seconds(getattr(bestof.core,"last_cycle_at",None))
    fly_ok = fly_age is not None and fly_age < 90 and not getattr(base, "last_error", None)
    whale_ok = whale_age is not None and whale_age < 180 and whale.state.get("persistence") == "postgres" and not whale.state.get("error")
    leadlag_ok = leadlag_age is not None and leadlag_age < 90 and leadlag.state.get("persistence") == "postgres" and not leadlag.state.get("error")
    fast_ok = fast_age is not None and fast_age < 90 and fast.state.get("persistence") == "postgres" and not fast.state.get("error")
    tv_ok = tv_age is not None and tv_age < 90 and tv.state.get("persistence") == "postgres" and not tv.state.get("error")
    best_ok = best_age is not None and best_age < 90 and bool(bestof.core.DATABASE_URL) and not bestof.core.last_error
    # P1: explicit ARCHIVED (fresh verified flat, supervisor alive) instead of a fake heartbeat.
    whale_archived = p1_scan_retirement.archived_ok("WHALE")
    best_archived = p1_scan_retirement.archived_ok("BEST")
    whale_ok = whale_ok or whale_archived
    best_ok = best_ok or best_archived
    return JSONResponse({
        "ok": bool(fly_ok and whale_ok and leadlag_ok and fast_ok and tv_ok and best_ok and lh_status["healthy"] and liquidity_status["healthy"]),
        "lh_whale": lh_status,
        "liquidity_monitor": liquidity_status,
        "paused_bots": sorted(PAUSED_BOTS),
        "archived_bots": ["LIQUIDITY_V2"] if liquidity_status.get("archived") else [],
        "p1_archived_bots": [n for n in ("WHALE", "BEST", "SWING") if p1_scan_retirement.archived_ok(n)],
        "p1_scan_retirement": p1_scan_retirement.snapshot(),
        "fly": {
            "healthy": fly_ok,
            "age_seconds": fly_age,
            "last_cycle_at": getattr(base, "last_cycle_at", None),
            "last_error": getattr(base, "last_error", None),
            "persistence": "postgres" if getattr(base, "DATABASE_URL", None) else "memory",
            "recovery": base.recovery_status() if hasattr(base, "recovery_status") else {},
            "balance": getattr(base, "PAPER_BALANCE", None),
            "open_position": getattr(base, "paper_position", None),
            "stats": base.stats() if hasattr(base, "stats") else {},
            "last_trade_at": (base.trade_history[0].get("closed_at") if getattr(base, "trade_history", None) else None),
        },
        "whale": {
            "healthy": whale_ok,
            "age_seconds": whale_age,
            "status": whale.state.get("status"),
            "error": whale.state.get("error"),
            "last_scan": whale.state.get("last_scan"),
            "persistence": whale.state.get("persistence"),
            "persistence_error": whale.state.get("persistence_error"),
            "balance": whale.state.get("balance"),
            "open_position": whale.state.get("open_position"),
            "open_positions": whale.state.get("open_positions", []),
        },
        "news": news_signal.cached_all(),
        "news_paper": news_paper.snapshot(),
        "fast": {
            "healthy": fast_ok,
            "age_seconds": fast_age,
            "status": fast.state.get("status"),
            "error": fast.state.get("error"),
            "last_scan": fast.state.get("last_scan"),
            "persistence": fast.state.get("persistence"),
            "persistence_error": fast.state.get("persistence_error"),
            "balance": fast.state.get("balance"),
            "equity": fast.state.get("equity"),
            "open_position": fast.state.get("open_position"),
            "trades": len(fast.state.get("trades", [])),
        },
        "tv_consensus": {
            "healthy": tv_ok,
            "age_seconds": tv_age,
            "status": tv.state.get("status"),
            "error": tv.state.get("error"),
            "last_scan": tv.state.get("last_scan"),
            "persistence": tv.state.get("persistence"),
            "persistence_error": tv.state.get("persistence_error"),
            "balance": tv.state.get("balance"),
            "equity": tv.state.get("equity"),
            "open_position": tv.state.get("open_position"),
            "analysis": tv.state.get("analysis"),
            "trades": len(tv.state.get("trades", [])),
        },
        "bestof": {"healthy":best_ok,"age_seconds":best_age,"last_cycle_at":bestof.core.last_cycle_at,"last_error":bestof.core.last_error,"persistence":"postgres" if bestof.core.DATABASE_URL else "memory","balance":bestof.core.PAPER_BALANCE,"open_positions":bestof.core.positions,"trades":len(bestof.core.trade_history)},
        "leadlag": {
            "healthy": leadlag_ok,
            "age_seconds": leadlag_age,
            "status": leadlag.state.get("status"),
            "error": leadlag.state.get("error"),
            "last_scan": leadlag.state.get("last_scan"),
            "persistence": leadlag.state.get("persistence"),
            "persistence_error": leadlag.state.get("persistence_error"),
            "balance": leadlag.state.get("balance"),
            "open_position": leadlag.state.get("open_position"),
        }
    }, headers={"Cache-Control":"no-store"})



@app.get("/news/status")
async def news_status(symbol: str = "ALL"):
    try:
        if symbol.upper() == "ALL":
            await news_signal.get_news("XRP")
            data = news_signal.cached_all()
        else:
            data = await news_signal.get_news(symbol)
    except ValueError:
        return JSONResponse({"error": "Supported assets: XRP, BTC, ETH, SOL"}, status_code=400)
    return JSONResponse(data, headers={"Cache-Control":"no-store"})


@app.get("/fast/status")
async def fast_status():
    return JSONResponse(fast.state, headers={"Cache-Control":"no-store"})



def _bestof_position_snapshot():
    """Read cached execution quotes without changing positions or placing orders."""
    import math
    rows = {}
    for symbol, position in list(bestof.core.positions.items()):
        p = dict(position)
        quote = dict(bestof.core.price_cache.get(symbol) or {})
        raw = quote.get("price")
        try:
            price = float(raw)
            if not math.isfinite(price) or price <= 0:
                price = None
        except (TypeError, ValueError):
            price = None
        updated = quote.get("updated_at")
        age = _age_seconds(updated)
        p.update(current_price=price, price_updated_at=updated,
                 price_stale=price is None or age is None or age > 30,
                 unrealized_net_pnl=None, unrealized_net_pct=None)
        if price is not None:
            entry, qty = float(p["entry_price"]), float(p["qty"])
            net = (bestof.ema4h.net_per_unit(p, price) if p.get("setup")==bestof.ema4h.SETUP else bestof.core.estimated_net_per_unit(p["side"], entry, price)) * qty
            p["unrealized_net_pnl"] = net
            p["unrealized_net_pct"] = net / (entry * qty) * 100 if entry * qty > 0 else None
        rows[symbol] = p
    return rows


@app.get("/bestof/status")
async def combined_bestof_status():
    return JSONResponse(p1_scan_retirement.status_overlay("BEST", {  # P1 R3 MINOR: main BEST route
        "mode":"PAPER","build":bestof.ema4h.BUILD,
        "ema4h":bestof.ema4h.summary(bestof.core),
        "allowed":[{"symbol":s,"setup":u,"side":d} for s,u,d in sorted(bestof.ALLOWED)]+[{"symbol":s,"setup":bestof.ema4h.SETUP,"side":"LONG"} for s in bestof.core.SYMBOLS],
        "balance":bestof.core.PAPER_BALANCE,
        "positions":_bestof_position_snapshot(),
        "trades":bestof.core.trade_history[:50],
        "last_cycle_at":bestof.core.last_cycle_at,
        "last_error":bestof.core.last_error,
        "persistence":"postgres" if bestof.core.DATABASE_URL else "memory"
    }),headers={"Cache-Control":"no-store"})


@app.get("/liquidity-hunter/status")
async def liquidity_hunter_status():
    return JSONResponse(liquidity_monitor.snapshot(),headers={"Cache-Control":"no-store"})

# Independent PAPER portfolios; deliberately separate from BEST balances and risk hooks.
swing_paper.install(app, bestof.core, autostart=False)  # P1: started via p1_scan_retirement
lh_whale.install(app, bestof.core, local_only=True)
research_market_evidence.install(app, base)

# Separate virtual accounts; user-authorized experimental forward test, PAPER only.
import elite_paper
elite_paper.install(app, base)
liquidity_monitor.install(app, bestof.core)

# News refresh and trading stay active independently of paused FLY.
news_signal.install(app)
news_paper.install(app, base)


@app.get("/stop-loss-policy")
async def stop_loss_policy_status():
    import paper_stop_policy
    return JSONResponse({"mode": "PAPER", **paper_stop_policy.status(),
        "bots": ["BEST", "BEST EMA 4h", "BLUE WHALE", "NEWS LONG", "LH WHALE",
                 "AROON", "SUPERTREND", "FLY", "FAST", "LEADLAG", "TV"],
        "paused_bots": sorted(PAUSED_BOTS)}, headers={"Cache-Control": "no-store"})


# Combined PAPER portfolio visibility. Read-only; never triggers trading.
@app.get("/combined/status")
async def combined_paper_status():
    from research.combined_paper_postgres import read
    try:
        state = read()
        result = {"strategy": "COMBINED_BEST_SIGNALS_V1", "mode": "PAPER_ONLY",
                  "execution_enabled": False, **(state.get("snapshot") or {})}
        result.update({key: value for key, value in state.items() if key != "snapshot"})
        return JSONResponse(result, headers={"Cache-Control": "no-store"})
    except Exception as exc:
        return JSONResponse({"strategy": "COMBINED_BEST_SIGNALS_V1",
                             "mode": "PAPER_ONLY", "execution_enabled": False,
                             "status": "DATABASE_UNAVAILABLE", "error": type(exc).__name__,
                             "persistence": "postgres"}, status_code=503,
                            headers={"Cache-Control": "no-store"})


# 2026-11-15 (rozhodnutí vlastníka): Combined nahrazen forward PAPER botem MAX-efekt.
# Stará adresa přesměruje; /combined/status zůstává jen pro čtení (historie v DB se nemaže).
@app.get("/combined", include_in_schema=False)
async def combined_paper_dashboard():
    from starlette.responses import RedirectResponse
    return RedirectResponse("/max-effect", status_code=307)


# Isolated combined PAPER signal monitor. No order execution or account credentials.
# A background daemon thread keeps the existing bot event loop unblocked.
import os as _combined_os
import threading as _combined_threading

@app.on_event("startup")
async def _start_combined_paper_monitor():
    if _combined_os.getenv("COMBINED_PAPER_ENABLED", "0") != "1":
        return
    from research.combined_best_signals_bot import run_forever
    _combined_threading.Thread(target=run_forever,
                               name="combined-paper-signals", daemon=True).start()


# Forward PAPER výzkumné hypotézy R12 (MAX efekt long/short), nahrazuje Combined.
# Jen veřejná data, žádné objednávky. Chyba modulu nesmí shodit ostatní boty.
try:
    from research import max_effect_forward_bot as _max_effect_bot
    _max_effect_bot.install(app)
except Exception as _max_effect_exc:  # pragma: no cover
    print("MAX_EFFECT_PAPER install failed: " + repr(_max_effect_exc), flush=True)


# RSI(2) retired. Static archive and offline candidate only.
try:
    from research import eth_fee_relief as _fee_relief
    _fee_relief.install(app)
except Exception as _fee_exc:  # pragma: no cover
    print("ETH_FEE_RELIEF pages failed: " + repr(_fee_exc), flush=True)

# Standalone public market reader and simulated control. No order execution.
try:
    from research import multi_ai_hunter as _hunter_v1
    _hunter_v1.install(app)
except Exception as exc:
    _hunter_v1 = None
    print("HUNTER_V1 install failed", type(exc).__name__, flush=True)

# Experimental forward PAPER, isolated simulated account; no real orders.
try:
    from research import spot_led_forward as _spot_led_forward
    _spot_led_forward.install(app, base)
except Exception as exc:
    _spot_led_forward = None
    print("SPOT_LED_FORWARD install failed", type(exc).__name__, flush=True)

# Experimental forward PAPER V3 (60 pairs), separate simulated account; no real orders.
try:
    from research import spot_led_forward_v3 as _spot_led_v3
    _spot_led_v3.install(app, base)
except Exception as exc:
    _spot_led_v3 = None
    print("SPOT_LED_V3 install failed", type(exc).__name__, flush=True)

# Experimental forward PAPER V4 (adaptive exits, frozen protocol rev 3a), separate simulated account.
try:
    from research import spot_led_forward_v4 as _spot_led_v4
    _spot_led_v4.install(app, base)
except Exception as exc:
    _spot_led_v4 = None
    print("SPOT_LED_V4 install failed", type(exc).__name__, flush=True)


# Read-only navigation for retired PAPER strategies. No runtime or database mutations.
@app.get("/paper-archive", response_class=HTMLResponse)
async def paper_strategy_archive():
    # The archive is a dated record, not a live health signal. Refer to the
    # status links for current data; full historical ledgers stay in PostgreSQL.
    links = (
        ("FLY", "/fly/status"),
        ("FAST EDGE SCALPER", "/fast/status"),
        ("XRP LEAD-LAG", "/leadlag/status"),
        ("TV CONSENSUS", "/tv/status"),
        ("BLUE WHALE", "/whale/status"),
        ("BEST-OF", "/bestof/status"),
        ("LIQUIDITY HUNTER V2", "/liquidity-v2/archive"),
        ("ELITE V18", "/elite-paper/status"),
        ("ELITE V56", "/elite-paper/status"),
        ("NEWS LONG", "/news-paper/status"),
        ("SEZÓNNOST 4 H", "/paper-seasonality"),
    )
    items = "".join(
        f'<li><strong>{name}</strong> — <a href="{url}">historie / stav</a></li>'
        for name, url in links
    )
    source = "https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./blob/archive/paper-portfolio-20261225/reports/paper-portfolio-archive-20261225.md"
    return HTMLResponse(
        '<!doctype html><html lang="cs"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Archiv PAPER strategií</title>'
        '<style>body{font-family:system-ui,sans-serif;background:#111827;color:#e5e7eb;'
        'max-width:680px;margin:0 auto;padding:24px;line-height:1.55}'
        'a{color:#7dd3fc}li{margin:12px 0}h1{font-size:1.6rem}</style></head>'
        '<body><a href="/">← Aktivní boti</a><h1>Archiv vyřazených PAPER strategií</h1>'
        '<p>Seznam k 25. 12. 2026. Zdrojové strategie a obchodní historie jsou zachovány. '
        'Odkazy na stav mohou zobrazovat jen část historie.</p>'
        f'<ul>{items}</ul><p><a href="{source}">Zdrojový kód, výsledky a inventář původního archivu</a></p>'
        '<p>ELITE V18/V56 a NEWS LONG: nové vstupy vypnuté, případné otevřené pozice dobíhají podle původních pravidel. Stav potvrzují uvedené odkazy.</p>'
        '</body></html>',
        headers={"Cache-Control": "no-store"},
    )
