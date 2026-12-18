"""Hraniční pravidla pro budoucí XS kandidáty (DOT-XS-EXEC-20261218-01, #103 7844783845). PAPER, offline.

Odděluje tři časy: dostupnost vstupů (< h0), rozhodnutí (h0) a první dosažitelnou kotaci (open hodiny ≥ h).
Zamčené enginy (xs_intraday_seasonality, xs_taker_flow, …) se NEMĚNÍ; tento modul je reference pro nové protokoly.
"""
import numpy as np


def tradable_at_open(p, h):
    """(S,) bool: v okamžiku h existuje kotace (open hodiny h). Nezávisí na close hodiny h (ten je známý až v h+1)."""
    o = p.open[h]
    return np.isfinite(o) & (o > 0)


def eligible_at_decision(p, h0, candidates):
    """Rozdělí kandidáty na (způsobilé, bez kotace). Bez kotace se evidují, netiše neodstraňují."""
    ok = tradable_at_open(p, h0)
    return [s for s in candidates if ok[s]], [s for s in candidates if not ok[s]]


def resolve_exit(p, h_gap, s):
    """Výstup po výpadku: první dosažitelná kotace (open) v hodině ≥ h_gap → (h, cena); jinak None = NEVYŘEŠENO.
    Poslední známý close před výpadkem je jen staré ocenění, nikdy plnění."""
    for h in range(h_gap, p.H):
        o = p.open[h, s]
        if np.isfinite(o) and o > 0:
            return h, float(o)
    return None
