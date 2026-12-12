"""PAPER běh: čte veřejná data Polymarketu a simuluje strategie.

Spuštění:  python -m polymarket_paper.collector
Proměnné:  PM_ASSETS=btc,eth,sol,xrp  PM_TFS=5m,15m  PM_POLL_SEC=3
           PM_DATA_DIR=data/polymarket_paper

Neodesílá žádné objednávky, nepotřebuje klíče ani peněženku.
Výstup: JSONL soubory (fills, settlements, snapshots) v PM_DATA_DIR.
"""
from __future__ import annotations

import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path

from .core import (DOWN, UP, InstantPair, InstantPairConfirmed, LegIn,
                   LegInV2, Position, parse_asks, parse_bids)

STRATEGIES = {"instant_pair": InstantPair, "instant_pair_confirmed": InstantPairConfirmed,
              "leg_in": LegIn, "leg_in_v2": LegInV2}
# leg_in (v1) vypnuta 28. 11. 2026: −9 094 USDC, nespárované nohy téměř vždy prohrály.
DEFAULT_STRATEGIES = "instant_pair,instant_pair_confirmed"  # leg_in_v2 vypnuta 30. 11. (dialog 0475)

GAMMA = "https://gamma-api.polymarket.com/events?slug={slug}"
BOOK = "https://clob.polymarket.com/book?token_id={tid}"
TF_SEC = {"5m": 300, "15m": 900}
DEFAULT_RATE = 0.07  # záložní (nejvyšší krypto) sazba, když trh feeSchedule nemá


RETRY_DELAYS = (0.5, 1.5)  # krátké přechodné výpadky (reset spojení, 5xx, 429)


def _is_transient(e: BaseException) -> bool:
    if isinstance(e, urllib.error.HTTPError):
        return e.code == 429 or e.code >= 500
    return isinstance(e, (urllib.error.URLError, ConnectionError, socket.timeout,
                          TimeoutError, http.client.RemoteDisconnected,
                          http.client.IncompleteRead))


def http_json(url: str, timeout: float = 10.0, delays=RETRY_DELAYS, sleep=time.sleep):
    """GET JSON; přechodné síťové chyby zkusí znovu (max. 2×), jiné hned vyhodí."""
    req = urllib.request.Request(url, headers={"User-Agent": "paper-research/1.0"})
    for attempt in range(len(delays) + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as e:
            if attempt >= len(delays) or not _is_transient(e):
                raise
            sleep(delays[attempt])


def window_slug(asset: str, tf: str, now: float) -> tuple[str, int]:
    start = int(now) // TF_SEC[tf] * TF_SEC[tf]
    return f"{asset}-updown-{tf}-{start}", start


def market_from_event(ev: dict) -> dict | None:
    if not ev or not ev.get("markets"):
        return None
    m = ev["markets"][0]
    outcomes = json.loads(m["outcomes"])
    tokens = json.loads(m["clobTokenIds"])
    idx = {o.lower(): i for i, o in enumerate(outcomes)}
    if "up" not in idx or "down" not in idx:
        return None
    fee = m.get("feeSchedule") or {}
    rate = float(fee.get("rate", DEFAULT_RATE)) if m.get("feesEnabled", True) else 0.0
    return {
        "slug": m.get("slug") or ev.get("slug"),
        "tokens": [tokens[idx["up"]], tokens[idx["down"]]],
        "rate": rate,
        "closed": bool(m.get("closed")),
        "prices": [float(x) for x in json.loads(m.get("outcomePrices") or "[0,0]")],
        "up_idx": idx["up"],
    }


def winner_from_market(m: dict) -> int | None:
    """Vítěz po vyhodnocení: cena 1 u Up => UP, jinak DOWN."""
    if not m or not m["closed"]:
        return None
    p_up = m["prices"][m["up_idx"]]
    p_dn = m["prices"][1 - m["up_idx"]]
    if p_up >= 0.99:
        return UP
    if p_dn >= 0.99:
        return DOWN
    return None


class Runner:
    def __init__(self, data_dir: Path | None, fetch=http_json, sink=None):
        self.fetch = fetch
        self.dir = data_dir
        self.sink = sink  # volitelně sink(kind, row), např. Postgres
        self.snap_stats = {"n": 0, "below_1": 0, "below_098": 0, "min_sum": None}
        if self.dir:
            self.dir.mkdir(parents=True, exist_ok=True)
        names = os.getenv("PM_STRATEGIES", DEFAULT_STRATEGIES).split(",")
        self.strategies = [STRATEGIES[n.strip()]() for n in names if n.strip() in STRATEGIES]
        self.markets: dict[str, dict] = {}   # slug -> market info
        self.ends: dict[str, int] = {}       # slug -> unix konec okna
        self.pos: dict[tuple[str, str], Position] = {}
        self.pending: set[str] = set()       # skončené trhy čekající na výsledek

    def log(self, name: str, row: dict) -> None:
        row["ts"] = round(time.time(), 3)
        if self.sink and name != "snapshots":
            try:
                self.sink(name, row)
            except Exception as e:  # výpadek DB nesmí zastavit simulaci
                print("PM PAPER sink error", repr(e)[:200], flush=True)
        if self.dir:
            with open(self.dir / f"{name}.jsonl", "a") as f:
                f.write(json.dumps(row) + "\n")

    def load_market(self, slug: str) -> dict | None:
        evs = self.fetch(GAMMA.format(slug=slug))
        return market_from_event(evs[0] if evs else None)

    def step(self, assets, tfs, now: float | None = None) -> None:
        now = now or time.time()
        for asset in assets:
            for tf in tfs:
                slug, start = window_slug(asset, tf, now)
                try:
                    if slug not in self.markets:
                        m = self.load_market(slug)
                        if not m:
                            continue
                        self.markets[slug] = m
                        self.ends[slug] = start + TF_SEC[tf]
                    self.trade(slug, self.ends[slug] - now)
                except Exception as e:  # jeden trh nesmí zastavit ostatní
                    self.log("errors", {"slug": slug, "error": repr(e)[:300]})
        self.settle(now)

    def trade(self, slug: str, secs_left: float) -> None:
        m = self.markets[slug]
        if secs_left <= 2:
            return
        book_up = self.fetch(BOOK.format(tid=m["tokens"][UP]))
        book_dn = self.fetch(BOOK.format(tid=m["tokens"][DOWN]))
        asks_up, asks_dn = parse_asks(book_up), parse_asks(book_dn)
        if not asks_up or not asks_dn:
            return
        total = asks_up[0][0] + asks_dn[0][0]
        st = self.snap_stats
        st["n"] += 1
        st["below_1"] += total < 1.0
        st["below_098"] += total < 0.98
        st["min_sum"] = total if st["min_sum"] is None else min(st["min_sum"], total)
        self.log("snapshots", {"slug": slug, "secs_left": round(secs_left, 1),
                               "ask_up": asks_up[0][0], "ask_dn": asks_dn[0][0],
                               "sum": round(asks_up[0][0] + asks_dn[0][0], 4)})
        for s in self.strategies:
            pos = self.pos.setdefault((s.name, slug), Position())
            kw = {}
            if isinstance(s, (LegIn, LegInV2)):
                kw["secs_left"] = secs_left
            if isinstance(s, LegInV2):
                kw["bids_up"], kw["bids_dn"] = parse_bids(book_up), parse_bids(book_dn)
            for side, shares, cost in s.on_book(pos, asks_up, asks_dn, m["rate"], **kw):
                pos.add(side, shares, cost)
                self.log("fills", {"strategy": s.name, "slug": slug,
                                   "side": "UP" if side == UP else "DOWN",
                                   "shares": shares, "cost": round(cost, 4),
                                   "secs_left": round(secs_left, 1)})
        self.pending.add(slug)

    def settle(self, now: float) -> None:
        for slug in list(self.pending):
            if now < self.ends[slug] + 30:   # dát trhu čas na vyhodnocení
                continue
            try:
                m = self.load_market(slug)
            except Exception as e:  # výpadek sítě: zkusit v dalším kroku, ostatní trhy vyhodnotit
                self.log("errors", {"slug": slug, "where": "settle", "error": repr(e)[:300]})
                continue
            w = winner_from_market(m)
            if w is None:
                if now > self.ends[slug] + 3600:   # po hodině vzdát, zalogovat
                    self.log("settlements", {"slug": slug, "status": "unresolved"})
                    self.pending.discard(slug)
                continue
            for s in self.strategies:
                pos = self.pos.pop((s.name, slug), None)
                if pos and pos.fills:
                    self.log("settlements", {
                        "strategy": s.name, "slug": slug, "status": "resolved",
                        "winner": "UP" if w == UP else "DOWN",
                        "shares_up": pos.shares[UP], "shares_dn": pos.shares[DOWN],
                        "matched": pos.matched, "cost": round(pos.gross_cost, 4),
                        "realized": round(pos.realized, 4),
                        "pnl": round(pos.settle(w), 4), "fills": pos.fills})
            self.pending.discard(slug)
            self.markets.pop(slug, None)


def main() -> None:
    assets = os.getenv("PM_ASSETS", "btc,eth,sol,xrp").split(",")
    tfs = os.getenv("PM_TFS", "5m,15m").split(",")
    poll = float(os.getenv("PM_POLL_SEC", "3"))
    r = Runner(Path(os.getenv("PM_DATA_DIR", "data/polymarket_paper")))
    print(f"PAPER Polymarket: {assets} {tfs} každé {poll}s -> {r.dir}", flush=True)
    while True:
        t0 = time.time()
        try:
            r.step(assets, tfs)
        except Exception as e:  # síť / API výpadek nesmí shodit běh
            r.log("errors", {"error": repr(e)[:300]})
        time.sleep(max(0.0, poll - (time.time() - t0)))


if __name__ == "__main__":
    main()
