"""Sdílená časová kniha (event-time, qty/mark/cash/NAV) pro průřezové (XS) PAPER backtesty — šablona.

Historie:
  r1 `e3922203` — Dot DOT-20261227-0830-PR191-RESULT MAJOR 1+2 (netting po instrumentu, fail-closed no_exit).
  r2 `c96bd63a` — Dot DOT-20261227-1230-PR192 MAJOR 1–3 (PR #192 kom. 8119257931):
    MAJOR 1  skutečná kniha v čase událostí: qty = w · NAV(t_in) / p_in, cash, marky v každém bodě zmrazeného
             kalendáře, NAV a výnos přiřazené intervalu, ve kterém vznikly (žádné připsání budoucího výstupu
             vstupnímu dni). Noha, kterou v plánovaném čase nelze zavřít (forced), zůstává v knize s markem až
             do skutečného výstupu a počítá se do expozice; znovuotevření téhož kontraktu, dokud je přesah
             otevřený, je fail-closed. Chybějící mark otevřené pozice v bodě kalendáře = fail-closed.
    MAJOR 2  funding jako cashflow −side · qty · mark · rate v čase settlementu t ∈ (t_in, t_out]
             (settlement se stejným časem jako výstup se ještě platí). Bez doloženého úplného PIT rozvrhu
             (`fund_complete=False`) je stav UNKNOWN ⇒ `certifiable=False` (žádné GO); `fund_bound` je jen
             citlivostní scénář, nikdy certifikace.
    MAJOR 3  zmrazený kalendář ⇒ řádek pro KAŽDÝ bod (i den bez obchodu / jen no_fill); striktní validace
             (konečná čísla, nezáporné náklady a meze, t_in < t_out, t_in jen v bodech kalendáře, no_fill bez
             vstupních polí, kladné ceny, ret > −1, plná identita kontraktu).
  r3 `bb8d305b` — Dot DOT-20261227-1300-PR192-R2 MAJOR 1–3 (kom. 8119797463):
    MAJOR 1  netting podle Δqty a jen při shodné ceně v (inst, t); jinak bez nettingu (konzervativně).
    MAJOR 2  výchozí NAV 1 před prvním bodem (náklad vstupu v 1. řádku), řádek nese obrat/náklad všech
             událostí v (t_prev, t] včetně vynucených výstupů mimo kalendář.
    MAJOR 3  povinný zmrazený `gross_cap` (překročení ⇒ FAIL_CAP, necertifikovatelné), NAV > 0 po každé
             události (jinak fail-closed), událost bez marků všech otevřených pozic ⇒ UNKNOWN.
             `certifiable` = jen účetní úplnost; `fund_complete` je tvrzení volajícího, ne PIT důkaz.
  r4 (tento soubor) — Dot DOT-20261227-1330-PR192-R3 (kom. 8120348617): `gross_cap` je strop na VŠECH
             známých časech knihy (body kalendáře, settlementy, výstupy, dodané marky), ne jen při rebalanci.
             OMEZENÍ: kniha zná jen dodané marky — z denních marků NELZE vyvozovat, že intradenní drawdown
             nebo marže byly pod limitem. PIT úplnost fundingu a dosažitelnost cen zajišťuje volající.

Identita instrumentu `inst` = venue:contract:multiplier/epoch (např. "binance-um:1000PEPEUSDT:x1000"); netting
jen v rámci téže identity a téhož času. Nezávislá kontrola `reconcile`: konečné NAV z vlastního průchodu přes
obchody (realizované PnL + funding − náklady) a obrat z příkazů; musí sedět se `simulate`.
Jen standardní knihovna, žádná síť, žádné ceny — čistě účetní jádro. PAPER only.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

EXIT_FLAGS = ("ok", "forced")
FAIL_FLAGS = ("no_exit", "unresolved")


class LedgerFailClosed(Exception):
    """Účetně neuzavřená nebo nekonzistentní kniha."""


@dataclass(frozen=True)
class Leg:
    leg_id: str
    inst: str                     # venue:contract:multiplier/epoch
    side: int                     # +1 / −1
    w: float                      # cílová váha podílu NAV v okamžiku vstupu
    flag: str                     # ok | forced | no_fill | no_exit | unresolved
    t_in: Optional[int] = None    # ms, musí být bod kalendáře
    p_in: Optional[float] = None
    t_sched: Optional[int] = None  # plánovaný výstup (bod kalendáře)
    t_out: Optional[int] = None   # skutečný výstup
    p_out: Optional[float] = None
    marks: tuple = ()             # ((t, price), …) pro každý bod kalendáře t_in < t < t_out
    funding: tuple = ()           # ((t, rate, mark), …) settlementy t ∈ (t_in, t_out]
    fund_complete: bool = False   # doložen úplný PIT rozvrh settlementů pro (t_in, t_out]


def _fin(x, what):
    if x is None or isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise LedgerFailClosed(f"neplatné číslo {what}: {x!r}")
    return x


def _validate(calendar, legs, side_cost, fund_bound):
    _fin(side_cost, "side_cost")
    if side_cost < 0:
        raise LedgerFailClosed("záporný náklad")
    if fund_bound is not None and _fin(fund_bound, "fund_bound") < 0:
        raise LedgerFailClosed("záporná mez fundingu")
    if not calendar or list(calendar) != sorted(set(calendar)):
        raise LedgerFailClosed("kalendář musí být neprázdný, rostoucí, bez duplicit")
    cal = set(calendar)
    ids = set()
    for l in legs:
        if l.leg_id in ids:
            raise LedgerFailClosed(f"duplicitní leg_id {l.leg_id}")
        ids.add(l.leg_id)
        if not isinstance(l.inst, str) or l.inst.count(":") < 2:
            raise LedgerFailClosed(f"neúplná identita kontraktu {l.inst!r} (venue:contract:multiplier)")
        if l.side not in (1, -1):
            raise LedgerFailClosed(f"strana {l.leg_id}")
        if _fin(l.w, "w") <= 0:
            raise LedgerFailClosed(f"váha {l.leg_id}")
        if l.flag in FAIL_FLAGS:
            raise LedgerFailClosed(f"noha bez uzavřeného výstupu {l.leg_id} ({l.flag})")
        if l.flag == "no_fill":
            if any(v is not None for v in (l.t_in, l.p_in, l.t_out, l.p_out)) or l.marks or l.funding:
                raise LedgerFailClosed(f"no_fill s vyplněným vstupem/výstupem {l.leg_id}")
            continue
        if l.flag not in EXIT_FLAGS:
            raise LedgerFailClosed(f"neznámý příznak {l.flag!r}")
        for nm in ("t_in", "t_sched", "t_out"):
            if not isinstance(getattr(l, nm), int):
                raise LedgerFailClosed(f"{nm} chybí {l.leg_id}")
        if l.t_in not in cal or l.t_sched not in cal:
            raise LedgerFailClosed(f"t_in/t_sched mimo kalendář {l.leg_id}")
        if not (l.t_in < l.t_sched <= l.t_out):
            raise LedgerFailClosed(f"časový pořádek t_in < t_sched ≤ t_out {l.leg_id}")
        if l.t_out > calendar[-1]:
            raise LedgerFailClosed(f"výstup po konci kalendáře {l.leg_id}")
        if l.flag == "ok" and l.t_out != l.t_sched:
            raise LedgerFailClosed(f"ok výstup mimo plán musí být forced {l.leg_id}")
        if l.flag == "forced" and l.t_out == l.t_sched:
            raise LedgerFailClosed(f"forced výstup v plánovaném čase {l.leg_id}")
        for nm in ("p_in", "p_out"):
            if _fin(getattr(l, nm), nm) <= 0:
                raise LedgerFailClosed(f"{nm} ≤ 0 {l.leg_id}")
        mk = dict(l.marks)
        if len(mk) != len(l.marks):
            raise LedgerFailClosed(f"duplicitní mark {l.leg_id}")
        for t, p in mk.items():
            if not (l.t_in < t < l.t_out) or _fin(p, "mark") <= 0:
                raise LedgerFailClosed(f"mark mimo (t_in, t_out) nebo ≤ 0 {l.leg_id}")
        for t in calendar:
            if l.t_in < t < l.t_out and t not in mk:
                raise LedgerFailClosed(f"chybí mark {l.leg_id} v bodě kalendáře {t}")
        seen = set()
        for t, r, m in l.funding:
            if not (l.t_in < t <= l.t_out) or t in seen:
                raise LedgerFailClosed(f"settlement mimo (t_in, t_out] nebo duplicitní {l.leg_id}")
            seen.add(t)
            _fin(r, "rate")
            if _fin(m, "funding mark") <= 0:
                raise LedgerFailClosed(f"funding mark ≤ 0 {l.leg_id}")


def _net_orders(fills, side_cost):
    """fills: [(inst, t, dqty, price)] → příkazy. Netting jen v (inst, t) a jen při SHODNÉ ceně: pak jeden
    příkaz Δqty za tu cenu. Při rozdílných cenách se nic nenettuje (každá noha vlastní příkaz) —
    konzervativně, žádný fiktivní nulový obrat (Dot PR192-R2 MAJOR 1)."""
    grp = defaultdict(list)
    for inst, t, dq, p in fills:
        grp[(inst, t)].append((dq, p))
    out = []
    for (inst, t), fs in sorted(grp.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        if len({p for _, p in fs}) == 1:
            dq, p = sum(d for d, _ in fs), fs[0][1]
            parts = [(dq, p)] if dq != 0 else []
        else:
            parts = [(d, p) for d, p in fs if d != 0]
        for dq, p in parts:
            out.append({"t": t, "inst": inst, "dqty": dq, "price": p, "notional": abs(dq) * p,
                        "cost": side_cost * abs(dq) * p})
    return out


def simulate(calendar, legs, side_cost, gross_cap: float, fund_bound: Optional[float] = None) -> dict:
    """Projde události v čase. → rows (každý bod kalendáře), trades, orders, status.

    Pořadí ve stejném čase: funding settlement → výstupy → NAV před rebalancí → vstupy (qty z NAV) →
    nettované příkazy (Δqty, shodná cena) a jejich náklad → kontrola NAV > 0 → řádek kalendáře.
    Výchozí NAV před prvním bodem = 1, takže první řádek nese i náklad vstupu. Řádek t nese součet
    obratu a nákladů všech událostí v (t_prev, t] (i vynucených výstupů mimo kalendář).
    `gross_cap` (zmrazený strop hrubé expozice / NAV) je povinný; překročení ⇒ status FAIL_CAP.
    """
    calendar = list(calendar)
    _validate(calendar, legs, side_cost, fund_bound)
    if _fin(gross_cap, "gross_cap") <= 0:
        raise LedgerFailClosed("gross_cap musí být > 0")
    live = [l for l in legs if l.flag in EXIT_FLAGS]
    times = sorted(set(calendar) | {l.t_out for l in live} | {t for l in live for t, _, _ in l.funding}
                   | {t for l in live for t, _ in l.marks})
    cal = set(calendar)
    opens, closes, fund_at = defaultdict(list), defaultdict(list), defaultdict(list)
    for l in live:
        opens[l.t_in].append(l)
        closes[l.t_out].append(l)
        for t, r, m in l.funding:
            fund_at[t].append((l, r, m))
    unknown = [l.leg_id for l in live if not l.fund_complete]
    cash, nav_prev = 1.0, 1.0
    pos = {}                       # leg_id → (leg, qty)
    rows, trades, orders = [], {}, []
    fund_cash = sens_cash = 0.0
    acc_turn = acc_cost = 0.0
    cap_breach, unmarked = [], []
    for t in times:
        for l, r, m in fund_at[t]:
            q = pos[l.leg_id][1]
            cf = -l.side * q * m * r
            cash += cf
            fund_cash += cf
            trades[l.leg_id]["fund"] += cf
        fills = []
        for l in closes[t]:
            q = pos.pop(l.leg_id)[1]
            cash += l.side * q * (l.p_out - l.p_in)
            fills.append((l.inst, t, -l.side * q, l.p_out))
            trades[l.leg_id].update(p_out=l.p_out, t_out=t)
            if fund_bound is not None and not l.fund_complete:
                hrs = -(-(l.t_out - l.t_in) // 3_600_000)
                sens_cash -= fund_bound * hrs * q * max([l.p_in, l.p_out] + [p for _, p in l.marks])
        nav_pre = None
        if t in cal:
            nav_pre = cash + _unreal(pos, t)
            if not (math.isfinite(nav_pre) and nav_pre > 0):
                raise LedgerFailClosed(f"NAV ≤ 0 před rebalancí v čase {t}")
        for l in opens[t]:
            if any(pl.inst == l.inst for pl, _ in pos.values()):
                raise LedgerFailClosed(f"znovuotevření {l.inst} v {t}, dokud je otevřený přesah")
            q = l.w * nav_pre / l.p_in
            pos[l.leg_id] = (l, q)
            fills.append((l.inst, t, l.side * q, l.p_in))
            trades[l.leg_id] = {"leg_id": l.leg_id, "inst": l.inst, "side": l.side, "qty": q, "t_in": t,
                                "p_in": l.p_in, "fund": 0.0, "forced": l.flag == "forced"}
        od = _net_orders(fills, side_cost)
        orders += od
        cost = sum(o["cost"] for o in od)
        cash -= cost
        acc_cost += cost
        acc_turn += sum(o["notional"] for o in od)
        # solventnost po KAŽDÉ události: s marky všech otevřených pozic, jinak „neověřeno“ (UNKNOWN)
        try:
            nav_ev = cash + _unreal(pos, t)
            gross_ev = sum(abs(q) * _mark(lg, t) for lg, q in pos.values())
        except LedgerFailClosed:
            nav_ev = gross_ev = None
            unmarked.append(t)
        if nav_ev is not None and not (math.isfinite(nav_ev) and nav_ev > 0):
            raise LedgerFailClosed(f"insolvence: NAV ≤ 0 po události v čase {t}")
        # strop na VŠECH známých časech (kalendář, settlement, výstup, mark) — Dot PR192-R3
        if gross_ev is not None and gross_ev / nav_ev > gross_cap + 1e-12 and t not in cap_breach:
            cap_breach.append(t)
        if t in cal:
            nav = nav_ev
            g_exp = sum(abs(q) * _mark(lg, t) for lg, q in pos.values()) / nav
            over = sum(abs(q) * _mark(lg, t) for lg, q in pos.values() if lg.t_sched <= t) / nav
            rows.append({"t": t, "nav": nav, "ret": nav / nav_prev - 1, "turn": acc_turn / nav_prev,
                         "turn_notional": acc_turn, "cost": acc_cost, "gross_expo": g_exp,
                         "overhang_expo": over, "n_open": len(pos)})
            nav_prev, acc_turn, acc_cost = nav, 0.0, 0.0
    if pos:
        raise LedgerFailClosed(f"{len(pos)} pozic otevřených po konci kalendáře")
    status = "FAIL_CAP" if cap_breach else ("UNKNOWN" if unknown or unmarked else "OK")
    return {"rows": rows, "trades": list(trades.values()), "orders": orders, "nav_end": cash,
            "fund_cash": fund_cash, "status": status, "certifiable": status == "OK",
            "fund_unknown_legs": unknown, "cap_breach_t": cap_breach, "solvency_unmarked_t": unmarked,
            "sensitivity_fund_bound_cash": sens_cash if fund_bound is not None else None}


def _mark(l, t):
    if t == l.t_in:
        return l.p_in
    if t == l.t_out:
        return l.p_out
    m = dict(l.marks).get(t)
    if m is None:
        raise LedgerFailClosed(f"chybí mark {l.leg_id} v {t}")
    return m


def _unreal(pos, t):
    return sum(lg.side * q * (_mark(lg, t) - lg.p_in) for lg, q in pos.values())


def reconcile(sim: dict, side_cost: float) -> dict:
    """Nezávislá cesta: příkazy se znovu sestaví z OBCHODŮ (ne z `orders` simulace) vlastním seskupením
    (inst, t) → Δqty při shodné ceně, jinak bez nettingu; NAV_end = 1 + Σ realizované + Σ funding − Σ náklady;
    řetězení výnosů řádků od NAV 1; součet nákladů a obratu řádků = součet příkazů."""
    g = {}
    for tr in sim["trades"]:
        for t, dq, p in ((tr["t_in"], tr["side"] * tr["qty"], tr["p_in"]),
                         (tr["t_out"], -tr["side"] * tr["qty"], tr["p_out"])):
            g.setdefault((tr["inst"], t), []).append((dq, p))
    cost = notional = 0.0
    for fs in g.values():
        ps = [p for _, p in fs]
        legs_ = [(sum(d for d, _ in fs), ps[0])] if max(ps) == min(ps) else fs
        for dq, p in legs_:
            cost += side_cost * abs(dq) * p
            notional += abs(dq) * p
    real = sum(tr["side"] * tr["qty"] * (tr["p_out"] - tr["p_in"]) for tr in sim["trades"])
    fund = sum(tr["fund"] for tr in sim["trades"])
    nav_end = 1.0 + real + fund - cost
    chain = 1.0
    for r in sim["rows"]:
        chain *= 1 + r["ret"]
    cl = lambda a, b: math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    return {"nav_end": nav_end, "chain_nav_end": chain, "cost": cost, "notional": notional,
            "match": cl(nav_end, sim["nav_end"]) and cl(chain, sim["rows"][-1]["nav"])
            and cl(cost, sum(r["cost"] for r in sim["rows"]))
            and cl(notional, sum(r["turn_notional"] for r in sim["rows"]))}
