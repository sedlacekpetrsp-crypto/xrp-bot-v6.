"""XRP_VOLATILITY_HARVEST_V1 — izolované jádro simulace (issue #112). Výhradně PAPER výzkum.

Žádné importy z živých botů, žádné klíče, žádné objednávky, žádná síť. Jen mechanika:
dvě sleeve 50/50 (aktivum A vs aktivum B nebo USDT hotovost), rozhodnutí z close dne d-1
(jen kompletní bary), provedení za open dne d (další pozorovatelná cena, ne stejný close),
prodej přes USDT, pak nákup; náklad na nohu = fee + adverzní skluz; zaokrouhlení množství,
minimální objem a zachování hotovosti. Výkonnostní běh se v této fázi NESPOUŠTÍ (viz PROTOCOL.md).
"""
from dataclasses import dataclass, field, asdict

FEE, SLIP = 0.00095, 0.0002
START_EQUITY = 10_000.0
RULES = ("daily", "band3", "band5", "band10", "hold")
BAND = {"band3": 0.03, "band5": 0.05, "band10": 0.10}
CASH = "USDT"


@dataclass
class State:
    qty_a: float = 0.0
    qty_b: float = 0.0          # pro CASH = USDT částka sleeve B
    cash: float = 0.0           # zbytková hotovost (zaokrouhlení / min. objem)
    started: bool = False
    last_day: str = ""          # poslední zpracovaný den (idempotence / restart)
    trades: list = field(default_factory=list)
    fees: float = 0.0
    turnover: float = 0.0

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        return cls(**{**d, "trades": [dict(t) for t in d["trades"]]})


def _floor(q, step):
    if step <= 0:
        return q
    return int(q / step + 1e-9) * step


class Portfolio:
    """Jeden virtuální účet. b_is_cash => sleeve B je USDT (bez výnosu, bez nákladů)."""

    def __init__(self, rule, b_is_cash=False, mult=1.0, step_a=0.0, step_b=0.0,
                 min_notional=5.0, equity=START_EQUITY, state=None):
        if rule not in RULES:
            raise ValueError(rule)
        self.rule, self.b_is_cash = rule, b_is_cash
        self.fee, self.slip = FEE * mult, SLIP * mult
        self.step_a, self.step_b = step_a, step_b
        self.min_notional, self.equity0 = min_notional, equity
        self.s = state or State()

    # ---- ceny
    def _k_sell(self):
        return (1 - self.slip) * (1 - self.fee)

    def _k_buy(self):
        return 1 / ((1 + self.slip) * (1 + self.fee))

    def _value(self, pa, pb):
        vb = self.s.qty_b if self.b_is_cash else self.s.qty_b * pb
        return self.s.qty_a * pa + vb + self.s.cash

    def weight_a(self, pa, pb):
        v = self._value(pa, pb)
        return self.s.qty_a * pa / v if v > 0 else 0.0

    # ---- obchodní nohy (prodej -> USDT -> nákup)
    def _sell(self, leg, value, px, day):
        step = self.step_a if leg == "A" else self.step_b
        if leg == "B" and self.b_is_cash:
            self.s.qty_b -= value
            self.s.cash += value
            return value
        held = self.s.qty_a if leg == "A" else self.s.qty_b
        q = min(_floor(value / px, step), held)
        if q <= 0 or q * px < self.min_notional:
            return 0.0
        gross = q * px
        got = gross * self._k_sell()
        if leg == "A":
            self.s.qty_a -= q
        else:
            self.s.qty_b -= q
        self.s.cash += got
        self.s.fees += gross - got
        self.s.turnover += gross
        self.s.trades.append({"day": day, "side": "SELL", "leg": leg, "qty": q, "px": px,
                              "notional": gross, "cost": gross - got})
        return got

    def _buy(self, leg, cash, px, day):
        cash = min(cash, self.s.cash)
        if leg == "B" and self.b_is_cash:
            self.s.cash -= cash
            self.s.qty_b += cash
            return
        step = self.step_a if leg == "A" else self.step_b
        unit_cost = px * (1 + self.slip) * (1 + self.fee)
        q = _floor(cash / unit_cost, step)
        if q <= 0 or q * px < self.min_notional:
            return
        spend = q * unit_cost
        self.s.cash -= spend
        if leg == "A":
            self.s.qty_a += q
        else:
            self.s.qty_b += q
        self.s.fees += spend - q * px
        self.s.turnover += q * px
        self.s.trades.append({"day": day, "side": "BUY", "leg": leg, "qty": q, "px": px,
                              "notional": q * px, "cost": spend - q * px})

    # ---- start / rozhodnutí / konec
    def start(self, day, open_a, open_b):
        """Počáteční nákup 50/50 za open — stejné náklady pro strategii i B&H."""
        if self.s.started:
            return
        self.s.cash = self.equity0
        half = self.equity0 / 2
        self._buy("A", half, open_a, day)
        self._buy("B", half, open_b, day)
        self.s.started, self.s.last_day = True, day

    def wants_rebalance(self, w_prev_close):
        if self.rule == "hold":
            return False
        if self.rule == "daily":
            return True
        return abs(w_prev_close - 0.5) > BAND[self.rule] + 1e-12   # rovnost pásma => NE

    def step(self, day, prev_close_a, prev_close_b, open_a, open_b):
        """Den d: rozhodnutí z close(d-1), provedení za open(d). Chybějící/zastaralá cena => nic (fail closed)."""
        if not self.s.started or day <= self.s.last_day:
            return False                                   # idempotence: den už zpracován
        quotes = (prev_close_a, open_a) + (() if self.b_is_cash else (prev_close_b, open_b))
        if any(q is None or not q > 0 for q in quotes):
            self.s.last_day = day
            return False
        pb_prev, pb_open = (1.0, 1.0) if self.b_is_cash else (prev_close_b, open_b)
        traded = False
        if self.wants_rebalance(self.weight_a(prev_close_a, pb_prev)):
            va = self.s.qty_a * open_a
            vb = self.s.qty_b if self.b_is_cash else self.s.qty_b * pb_open
            k = self._k_sell() * self._k_buy()
            if self.b_is_cash:
                k_ab = self._k_sell() if va > vb else self._k_buy()
                s = abs(va - vb) / (1 + k_ab)
            else:
                s = abs(va - vb) / (1 + k)                 # po nákladech přesně 50/50 (před zaokrouhlením)
            n0 = len(self.s.trades)
            if va > vb:
                got = self._sell("A", s, open_a, day)
                if got:
                    self._buy("B", got, pb_open, day)
            elif vb > va:
                got = self._sell("B", s, pb_open, day)
                if got:
                    self._buy("A", got, open_a, day)
            traded = len(self.s.trades) > n0
        self.s.last_day = day
        return traded

    def liquidation_value(self, close_a, close_b):
        """Konečné ocenění s prodejními náklady (stejné pro všechny portfolia)."""
        vb = self.s.qty_b if self.b_is_cash else self.s.qty_b * close_b * self._k_sell()
        return self.s.qty_a * close_a * self._k_sell() + vb + self.s.cash

    def mark(self, close_a, close_b):
        return self._value(close_a, 1.0 if self.b_is_cash else close_b)

    def check_invariants(self):
        assert self.s.qty_a >= -1e-12 and self.s.qty_b >= -1e-12 and self.s.cash >= -1e-9


def run_path(bars, rule, b_is_cash=False, mult=1.0, **kw):
    """bars: seznam (day, open_a, close_a, open_b, close_b) seřazený. Vrací (portfolio, křivka mark-to-market)."""
    p = Portfolio(rule, b_is_cash=b_is_cash, mult=mult, **kw)
    curve = []
    for i, (d, oa, ca, ob, cb) in enumerate(bars):
        if i == 0:
            p.start(d, oa, ob)
        else:
            _, _, pca, _, pcb = bars[i - 1]
            p.step(d, pca, pcb, oa, ob)
        p.check_invariants()
        curve.append((d, p.mark(ca, cb)))
    return p, curve
