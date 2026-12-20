"""ETH_FEE_RELIEF_V1. Offline PAPER replay only. No exchange client or persistence."""
from dataclasses import dataclass
from math import isfinite
from statistics import median


@dataclass(frozen=True)
class Hour:
    # UTC epoch seconds, end of hour. Fee median from blocks finalized AND
    # received by this cutoff. Close is the last observed ETHUSDT spot price.
    end: int
    fee: float
    close: float
    # First executable quote sampled 60 seconds after cutoff.
    quote_time: int
    ask: float
    bid: float


def replay(hours, stress=1):
    """One isolated USDT account. Missing/invalid data invalidate the replay."""
    if stress not in (1, 2):
        raise ValueError("invalid cost multiple")
    cash = peak = 10000.0
    units = dd = 0.0
    trades = []
    cost = stress * 0.00115  # 9.5 bp fee plus 2 bp slippage per side
    for i, h in enumerate(hours):
        if (h.end % 3600 or h.quote_time != h.end + 60 or
                (i and h.end != hours[i-1].end + 3600) or
                not all(isfinite(x) and x > 0 for x in (h.close, h.fee, h.bid, h.ask))
                or h.bid > h.ask):
            raise ValueError("invalid, missing or unordered observation")
        if units:
            if i - entry >= 24 or h.bid <= price * 0.97:
                proceeds = units * h.bid * (1 - cost)
                cash += proceeds
                trades.append((hours[entry].quote_time, h.quote_time, proceeds - stake))
                units = 0.0
        elif i >= 25:
            baseline = median(x.fee for x in hours[i-25:i-1])
            if (hours[i-1].fee >= 3 * baseline and h.fee <= 1.5 * baseline
                    and h.close <= 0.98 * hours[i-4].close):
                entry, price, stake = i, h.ask, cash * 0.10
                units = stake / (price * (1 + cost))
                cash -= stake
        equity = cash + units * h.bid * (1 - cost)
        peak = max(peak, equity)
        dd = max(dd, 1 - equity / peak)
    return dict(trades=trades, equity=equity if hours else cash,
                max_drawdown=dd, open_units=units, hours=len(hours))


def install(app):
    """Static pages only. Do not schedule jobs or poll any data sources."""
    from starlette.responses import HTMLResponse, JSONResponse

    def page(title, detail, link):
        return HTMLResponse(
            '<!doctype html><html lang="cs"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>body{{background:#0d1721;color:#dae6ef;'
            'font:18px/1.6 system-ui;max-width:42rem;margin:auto;padding:1.3rem}'
            'a{color:#7dd3fc}h1{font-size:1.55rem}</style>'
            f'<main><a href="/">← Přehled</a><h1>{title}</h1>{detail}<p>{link}</p></main></html>',
            headers={"Cache-Control": "no-store"})

    @app.get("/rsi2", include_in_schema=False)
    async def archive():
        return page("RSI(2) · Archiv", "<p>7. 11. – 16. 12. 2026 · 40 dní · PAPER</p>"
                    "<p>BTC, ETH, XRP, LTC · 40 000 USDT · 0 obchodů · 0 otevřených pozic. "
                    "Výnos 0 % · maximální propad 0 % · držení −35,59 %.</p>"
                    "<p>Stav podle snímku vlastníka. Výzkum ukončen. Ziskovost neověřena.</p>",
                    '<a href="/eth-fee-relief">Archiv ETH</a>')

    @app.get("/rsi2/status")
    async def archived_status():
        return JSONResponse({"status": "archived", "active": False, "as_of": "2026-12-16",
                             "closed_trades": 0, "equity_usdt": 40000},
                            headers={"Cache-Control": "no-store"})

    @app.get("/eth-fee-relief", include_in_schema=False)
    async def eth_archive():
        return page("ETH · Ústup síťových poplatků · Archiv",
                    "<p>Výzkum ukončen · POWER_NO-GO · Bez obchodů</p>"
                    "<p>Po poklesu ETH a odeznění špičky síťových poplatků jsme hledali "
                    "návrat ceny. Našli jsme jen 17 nezávislých signálů z požadovaných 300, "
                    "z toho 14 ze 75 potřebných v ověřovacím období.</p>"
                    "<p>Test výnosů neproběhl. Ziskovost neznáme.</p>",
                    '<a href="/paper-seasonality">Sezónnost 4 h</a> · <a href="/rsi2">Archiv RSI(2)</a>')

    @app.get("/paper-seasonality", include_in_schema=False)
    async def seasonality():
        return page("Sezónnost kryptoměn · 4 h",
                    "<p>PAPER · Sběr dat · Virtuální účet 10 000 USD</p>"
                    "<p>Sledujeme, zda se ve stejných čtyřhodinových intervalech opakují "
                    "rozdíly ve výnosech kryptoměn. V historickém testu náklady převýšily výnos.</p>"
                    "<h2>18.–19. 12. 2026</h2>"
                    "<p>12 bloků · po nákladech <strong>−0,71 %</strong> · "
                    "maximální propad 1,56 %.</p>"
                    "<p>Jde o snímek externí simulace. Dva dny nestačí k posouzení ziskovosti. "
                    "Tato stránka nespouští obchody.</p>"
                    '<p><a href="https://github.com/sedlacekpetrsp-crypto/xrp-bot-v6./blob/research/forward-xs-seasonality-20261217/research/forward/xs_seasonality_4h/STATUS.md">Průběžný report na GitHubu</a></p>',
                    '<a href="/eth-fee-relief">Archiv ETH</a> · <a href="/rsi2">Archiv RSI(2)</a>')
