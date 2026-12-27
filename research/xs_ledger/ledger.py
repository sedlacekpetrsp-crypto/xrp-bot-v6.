"""Sdílená časová kniha pro průřezové (XS) PAPER backtesty — šablona pro další kandidáty.

Vznik: Dot DOT-20261227-0830-PR191-RESULT (PR #191 kom. 8114891605), 2 MAJOR k šabloně `bt.py`
(xs_rskew_bt, xs_coinbase_premium_bt):

MAJOR 1 — netting podle konkrétního INSTRUMENTU, ne podle báze. Přepnutí A-USDT → 1000A-USDT je
          close + open (plný obrat), nikdy „držení“. Klíčem knihy je `inst` (symbol perpu).
MAJOR 2 — časová kniha. Noha s vynuceným výstupem (forced; výstup jinde/později než plánovaný
          okamžik) se NEnettuje s cílovou váhou dalšího dne (instrument v plánovaném okamžiku nešel
          obchodovat): uzavírací náklad se účtuje v okamžiku skutečného výstupu, funding volající
          sčítá do skutečného výstupu (`t_out`) a expozice se po dobu přesahu počítá navíc.
          Noha se vstupem bez výstupu (`no_exit`) nebo s nerozhodnutým výstupem (`unresolved`)
          NESMÍ zmizet jako hotovost ⇒ `LedgerFailClosed`. Chybějící funding také fail-closed
          (fallback 0,03 % není ověřená horní mez) — výjimkou je jen výslovně předaná konzervativní
          mez `fund_bound` (počet takových nohou se vrací a brána ho musí hlásit).

Dvě nezávislé cesty výpočtu obratu (stejný výsledek je test):
  * `simulate`        — denní kniha driftovaných vah po instrumentech,
  * `recount_orders`  — rozpad na jednotlivé příkazy (inst, čas, znaménková váha), netting jen
                        příkazů se shodným (inst, čas), obrat = Σ |Σ příkazů|.

Konvence: váhy jsou podíl NAV na začátku dne vstupu (bez reinvestice mezi dny, stejně jako
dosavadní šablona), `ret` = p_out / p_in − 1 nohy, `fund` = součet sazeb fundingu nad
(t_in, t_out] (kladné = long platí). Čisté PnL ×k = gross − k·side_cost·obrat + fund_pnl.
Jen standardní knihovna. Žádná síť, žádné ceny — čistě účetní jádro.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable, Optional

OK_FLAGS = ("ok", "forced")
FAIL_FLAGS = ("no_exit", "unresolved")
SKIP_FLAGS = ("no_fill",)


class LedgerFailClosed(Exception):
    """Účetně neuzavřená noha (vstup bez výstupu, nerozhodnutý výstup, chybějící funding bez meze)."""


@dataclass(frozen=True)
class Leg:
    day: str            # formační/vstupní den (ISO), jen pro seskupení výstupu
    inst: str           # KONKRÉTNÍ instrument (symbol perpu) — klíč nettingu
    side: int           # +1 long, −1 short
    w: float            # absolutní váha při vstupu (podíl NAV), > 0
    t_in: Optional[int]   # ms vstupu (None jen u no_fill)
    t_sched: int        # ms plánovaného výstupu (= t_in dalšího dne při denním rebalanci)
    t_out: Optional[int]  # ms skutečného výstupu
    ret: Optional[float]
    fund: Optional[float]
    flag: str           # ok | forced | no_fill | no_exit | unresolved

    def nettable(self) -> bool:
        """Konec nohy smí být nettován s cílem dalšího dne jen při výstupu přesně v plánovaném čase."""
        return self.flag == "ok" and self.t_out == self.t_sched


def _check(legs: Iterable[Leg], fund_bound: Optional[float]):
    bad = [l for l in legs if l.flag in FAIL_FLAGS]
    if bad:
        raise LedgerFailClosed(f"{len(bad)} noh bez uzavřeného výstupu (např. {bad[0].inst} {bad[0].day} {bad[0].flag})")
    for l in legs:
        if l.flag not in OK_FLAGS + SKIP_FLAGS:
            raise LedgerFailClosed(f"neznámý příznak {l.flag!r}")
        if l.flag in OK_FLAGS:
            if l.t_in is None or l.t_out is None or l.ret is None:
                raise LedgerFailClosed(f"neúplná noha {l.inst} {l.day}")
            if l.t_out < l.t_sched and l.flag == "ok":
                raise LedgerFailClosed(f"ok výstup před plánem {l.inst} {l.day}")
            if l.t_out != l.t_sched and l.flag == "ok":
                raise LedgerFailClosed(f"ok výstup mimo plán musí být 'forced' ({l.inst} {l.day})")
            if l.fund is None and fund_bound is None:
                raise LedgerFailClosed(f"chybí funding bez konzervativní meze {l.inst} {l.day}")
            if not (l.w > 0) or l.side not in (1, -1):
                raise LedgerFailClosed(f"neplatná váha/strana {l.inst} {l.day}")


def _fund_pnl(l: Leg, fund_bound: Optional[float]) -> tuple[float, int]:
    if l.fund is None:
        # konzervativně: vždy proti pozici, mez úměrná skutečné délce držení (na 8h interval)
        n8 = max(1, -(-(l.t_out - l.t_in) // (8 * 3600 * 1000)))
        return -l.w * fund_bound * n8, 1
    return -l.side * l.w * l.fund, 0


def simulate(legs: list[Leg], side_cost: float, fund_bound: Optional[float] = None) -> dict:
    """Denní kniha po instrumentech. → {"days": {day: {...}}, "total_turn", "n_forced", "n_fund_bound"}."""
    _check(legs, fund_bound)
    live = [l for l in legs if l.flag in OK_FLAGS]
    by_day: dict[str, list[Leg]] = defaultdict(list)
    for l in live:
        by_day[l.day].append(l)
    # vstupní čas dne = společné t_in jeho nohou (šablona: jeden rebalanční okamžik na den)
    t_of = {}
    for d, ls in by_day.items():
        ts = {l.t_in for l in ls}
        if len(ts) != 1:
            raise LedgerFailClosed(f"den {d} má více vstupních časů {sorted(ts)}")
        t_of[d] = ts.pop()
    days = sorted(by_day, key=lambda d: t_of[d])
    out, carry, carry_t = {}, {}, None
    total_turn = n_forced = n_fb = 0
    for i, d in enumerate(days):
        ls = by_day[d]
        tgt: dict[str, float] = defaultdict(float)
        for l in ls:
            tgt[l.inst] += l.side * l.w
        old = carry if carry_t == t_of[d] else {}
        # carry, který nenavazuje (mezera), se zavírá v čase svého výstupu — účtuje ho předchozí den
        t_open = sum(abs(tgt.get(k, 0.0) - old.get(k, 0.0)) for k in set(tgt) | set(old))
        g = fp = 0.0
        t_forced = 0.0
        nxt: dict[str, float] = defaultdict(float)
        expo_extra = 0.0
        for l in ls:
            g += l.side * l.w * l.ret
            f, b = _fund_pnl(l, fund_bound)
            fp += f
            n_fb += b
            end = l.side * l.w * (1 + l.ret)
            if l.nettable():
                nxt[l.inst] += end
            else:
                t_forced += abs(end)          # zavření v okamžiku skutečného výstupu, bez nettingu
                n_forced += 1
                expo_extra += abs(end)        # přesah přes plánovaný výstup
        nxt_t = ls[0].t_sched
        nd = days[i + 1] if i + 1 < len(days) else None
        t_close_gap = sum(abs(v) for v in nxt.values()) if (nd is None or t_of[nd] != nxt_t) else 0.0
        turn = t_open + t_forced + t_close_gap
        total_turn += turn
        out[d] = {"gross": g, "fund": fp, "turn": turn, "t_open": t_open, "t_forced": t_forced,
                  "t_close_gap": t_close_gap, "gross_expo": sum(abs(v) for v in tgt.values()),
                  "overhang_expo": expo_extra,
                  **{f"net{k}": g - k * side_cost * turn + fp for k in (1, 2, 3)}}
        carry, carry_t = dict(nxt), nxt_t
    return {"days": out, "total_turn": total_turn, "n_forced": n_forced, "n_fund_bound": n_fb}


def recount_orders(legs: list[Leg], fund_bound: Optional[float] = None) -> dict:
    """Nezávislá cesta: příkazy (inst, čas) → obrat = Σ |Σ znaménkových vah|; gross/fund z noh přímo."""
    _check(legs, fund_bound)
    book: dict[tuple, float] = defaultdict(float)
    gross: dict[str, float] = defaultdict(float)
    fund: dict[str, float] = defaultdict(float)
    for l in legs:
        if l.flag not in OK_FLAGS:
            continue
        book[(l.inst, l.t_in)] += l.side * l.w                     # otevření
        # zavření ve skutečném čase; vynucený výstup se konzervativně nikdy nenettuje (vlastní klíč)
        key = (l.inst, l.t_out) if l.nettable() else (l.inst, l.t_out, "forced", l.day)
        book[key] -= l.side * l.w * (1 + l.ret)
        gross[l.day] += l.side * l.w * l.ret
        fund[l.day] += _fund_pnl(l, fund_bound)[0]
    return {"total_turn": sum(abs(v) for v in book.values()), "gross": dict(gross), "fund": dict(fund)}
