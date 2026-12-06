"""PM-UPDOWN-PAIR DODATEK 2 — vyhodnocovač modelu proveditelnosti (proxy z veřejných obchodů).

Čisté funkce bez sítě a bez DB; vstupy připraví samostatný sběr (SQL read-only + Actions fetch).
Pravidla: DODATEK_2_NAVRH.md §2 (model), §3 (integrita), §5 (verdikt). Parametry níže jsou zmrazené konstanty.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

L_PRIMARY = 2
W = 5
L_DESCRIPTIVE = (1, 5)
DEPTH_MULT = 2.0
PRICE_EPS = 1e-9
MIN_MARKETS = 500
BOOT_REPS = 10_000
BOOT_SEED = 20261208
BOOT_ALPHA_ONE_SIDED = 0.01  # 0,05 / 5 pokusů rodiny PM-UPDOWN
H_SPLIT_TS = 1796990400  # 2026-12-11 12:00Z
MAX_RECON_BAD = 0.01
MAX_C = 0.01
MIN_TOKEN_FOUND = 0.99
MIN_TRADES_COMPLETE = 0.95


@dataclass(frozen=True)
class Trade:
    ts: int  # s
    side: str  # strana takera: BUY / SELL
    price: float
    size: float


@dataclass
class Leg:
    side: str  # UP / DOWN
    ts: float  # s (ms přesnost)
    shares: float
    cost: float  # vč. poplatku dle sazby trhu (tak účtuje produkční PAPER)
    trades: list = field(default_factory=list)  # list[Trade] tokenu této nohy


@dataclass
class Market:
    slug: str
    settle_ts: float
    winner: str  # UP / DOWN
    rate: float  # feeSchedule.rate
    legs: list  # list[Leg]


def net_price(cost_per_share: float, rate: float) -> float:
    """Kořen c = p + r·p(1−p) v [0, 1]."""
    c = cost_per_share
    if not (math.isfinite(c) and math.isfinite(rate)) or rate < 0 or c < 0:
        raise ValueError("nečíselná nebo záporná cena/sazba")
    if rate == 0:
        return c
    disc = (1 + rate) ** 2 - 4 * rate * c
    if disc < 0:
        raise ValueError("cena mimo rozsah modelu poplatku")
    p = ((1 + rate) - math.sqrt(disc)) / (2 * rate)
    if p < -1e-12 or p > 1 + 1e-12:
        raise ValueError("čistá cena mimo [0, 1]")
    return min(max(p, 0.0), 1.0)


def leg_cost(shares: float, p: float, rate: float, k: int) -> float:
    return shares * (p + k * rate * p * (1 - p))


def leg_feasible(leg: Leg, p: float, lat: int, w: int = W, need_shares: float | None = None) -> bool:
    """need_shares = kusy, které soutěží o tutéž likviditu (výchozí jen tato noha; viz overlap_shares)."""
    t0 = math.floor(leg.ts) + lat
    t1 = t0 + w
    vol = sum(tr.size for tr in leg.trades
              if tr.side == "BUY" and tr.price <= p + PRICE_EPS and t0 <= tr.ts <= t1)
    return vol >= DEPTH_MULT * (leg.shares if need_shares is None else need_shares)


def overlap_shares(legs: list, i: int, w: int = W) -> float:
    """Součet kusů fillů téže strany trhu, jejichž okna [⌊t⌋+L, ⌊t⌋+L+W] se překrývají s oknem fillu i
    (|⌊t_j⌋ − ⌊t_i⌋| ≤ W, vč. i) — soutěží o tytéž obchody (upřesnění §2.6 před zamčením, PIPELINE_E §4)."""
    li = legs[i]
    return sum(lj.shares for lj in legs
               if lj.side == li.side and abs(math.floor(lj.ts) - math.floor(li.ts)) <= w)


def market_pnl(m: Market, k: int, lat: int, w: int = W):
    """Vrací (pnl, stav) se stavem 'pair' / 'orphan' / 'missed'."""
    executed = []
    for i, leg in enumerate(m.legs):
        if leg.shares <= 0:
            raise ValueError("nekladné kusy")
        p = net_price(leg.cost / leg.shares, m.rate)
        if leg_feasible(leg, p, lat, w, overlap_shares(m.legs, i, w)):
            executed.append((leg, p))
    if not executed:
        return 0.0, "missed"
    sides = {leg.side for leg, _ in executed}
    pnl = 0.0
    for leg, p in executed:
        pnl += (leg.shares if leg.side == m.winner else 0.0) - leg_cost(leg.shares, p, m.rate, k)
    return pnl, ("pair" if sides == {"UP", "DOWN"} else "orphan")


def bootstrap_lower(pnls_by_block: dict, reps: int = BOOT_REPS, seed: int = BOOT_SEED,
                    alpha: float = BOOT_ALPHA_ONE_SIDED) -> float:
    """Jednostranná dolní mez součtu PnL; převzorkování bloků (UTC hodina) s vracením."""
    blocks = [sum(v) for _, v in sorted(pnls_by_block.items())]
    if not blocks:
        return float("nan")
    rng = random.Random(seed)
    n = len(blocks)
    sums = sorted(sum(blocks[rng.randrange(n)] for _ in range(n)) for _ in range(reps))
    idx = max(0, math.floor(alpha * reps) - 1)
    return sums[idx]


def integrity_issues(stats: dict) -> list:
    """stats: n_total, n_recon_bad, n_c, n_token_found, n_trades_complete, version_changed (bool)."""
    issues = []
    n = stats.get("n_total", 0)
    if not n:
        return ["n_total = 0"]
    if stats["n_recon_bad"] / n > MAX_RECON_BAD:
        issues.append("n_recon_bad > 1 %")
    if stats["n_c"] / n > MAX_C:
        issues.append("C > 1 %")
    if stats["n_token_found"] / n < MIN_TOKEN_FOUND:
        issues.append("token/sazba < 99 %")
    if stats["n_trades_complete"] / n < MIN_TRADES_COMPLETE:
        issues.append("historie obchodů kompletní < 95 %")
    if stats.get("version_changed"):
        issues.append("změna verze instant_pair v okně")
    return issues


def evaluate(markets: list, stats: dict, c_markets: tuple = ()) -> dict:
    """c_markets = [(ts prvního fillu, náklad)] trhů C — úplná ztráta nákladu ve všech k (DODATEK 2 §3c)."""
    c_losses = sum(c for _, c in c_markets)
    c_h1 = sum(c for ts, c in c_markets if ts < H_SPLIT_TS)
    c_h2 = c_losses - c_h1
    issues = integrity_issues(stats)
    out = {"issues": issues}
    if issues:
        out["verdict"] = "INVALID_RUN"
        return out
    res = {}
    for lat in (L_PRIMARY,) + L_DESCRIPTIVE:
        for k in (1, 2, 3):
            tot = -c_losses
            h1 = h2 = 0.0
            counts = {"pair": 0, "orphan": 0, "missed": 0}
            blocks: dict = {}
            for m in markets:
                pnl, st = market_pnl(m, k, lat)
                counts[st] += 1
                tot += pnl
                if m.settle_ts < H_SPLIT_TS:
                    h1 += pnl
                else:
                    h2 += pnl
                if st != "missed":
                    blocks.setdefault(int(m.settle_ts // 3600), []).append(pnl)
            res[(lat, k)] = {"pnl": tot, "h1": h1 - c_h1, "h2": h2 - c_h2,
                             "blocks": blocks, **counts}
    prim1, prim3 = res[(L_PRIMARY, 1)], res[(L_PRIMARY, 3)]
    n_exec = prim1["pair"] + prim1["orphan"]
    # C ztráty jako součást bloků (hodina prvního fillu), ne konstanta — review #184 MINOR 5
    blocks_c = {h: list(v) for h, v in prim1["blocks"].items()}
    for ts, c in c_markets:
        blocks_c.setdefault(int(ts // 3600), []).append(-c)
    lb = bootstrap_lower(blocks_c) if n_exec else float("nan")
    if n_exec and prim1["pnl"] <= 0:
        verdict = "NEPROŠLO"
    elif (n_exec >= MIN_MARKETS and prim1["pnl"] > 0 and prim1["h1"] > 0 and prim1["h2"] > 0
          and prim3["pnl"] > 0 and lb > 0):
        verdict = "PROŠLO (proxy)"
    else:
        verdict = "NEPRŮKAZNÉ"
    out.update({
        "verdict": verdict,
        "n_exec": n_exec,
        "boot_lower_99": lb,
        "results": {f"L{lat}_k{k}": {kk: vv for kk, vv in v.items() if kk != "blocks"}
                    for (lat, k), v in res.items()},
    })
    return out
