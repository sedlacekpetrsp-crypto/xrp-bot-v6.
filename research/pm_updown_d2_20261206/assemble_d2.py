"""PM-UPDOWN-PAIR DODATEK 2 — sestavení vstupů okna E pro eval_d2 (čisté funkce, bez sítě a bez DB).

Pravidla: DODATEK_2_NAVRH.md §3 (populace, výluky a–c, integrita) a PIPELINE_E.md (upřesnění sepsané před zamčením).
Vstupy: fills a settlements `instant_pair` (SQL read-only, `e_inputs.sql`), metadata Gamma + obchody data-api v2 (Actions),
`e_deploys.json` (Render list_deploys/list_events, read-only).
"""
from __future__ import annotations

import math
from collections import defaultdict

E0 = 1796688000  # 2026-12-08 00:00Z
E1 = 1797292800  # 2026-12-15 00:00Z
C_GRACE = 3600  # C = fills bez settlementu do E1 + 1 h
DEPLOY_PRE = 600  # výluka (a): deploy ve [first_fill − 10 min, settlement]
RECON_TOL = 1e-4  # tolerance na nohu (zaokrouhlení na 4 d. m.)


def parse_fills(rows):
    """rows: (slug, side, ts, shares, cost) — vše jako text nebo čísla."""
    out = defaultdict(list)
    for slug, side, ts, sh, cost in rows:
        if side not in ("UP", "DOWN"):
            raise ValueError(f"neznámá strana {side!r}")
        out[slug].append((side, float(ts), float(sh), float(cost)))
    for v in out.values():
        v.sort(key=lambda x: x[1])
    return dict(out)


def parse_settlements(rows):
    """rows: (slug, ts, winner, cost, shares_up, shares_dn, fills, status). Více settlementů jednoho slugu = nesoulad."""
    out = {}
    dup = set()
    for slug, ts, winner, cost, su, sd, nf, status in rows:
        try:
            rec = {"ts": float(ts), "winner": winner, "cost": float(cost), "shares_up": float(su),
                   "shares_dn": float(sd), "fills": int(nf), "status": status}
        except ValueError:  # prázdné pole (NULL přes coalesce) ⇒ nesoulad (b), ne pád ani tiché vypuštění
            rec = {"ts": float(ts), "winner": "", "cost": float("nan"), "shares_up": float("nan"),
                   "shares_dn": float("nan"), "fills": -1, "status": "unparsable"}
        if slug in out:
            dup.add(slug)
        out[slug] = rec
    return out, dup


def reconcile(fills, st) -> str | None:
    """Vrací None při shodě, jinak důvod (výluka b)."""
    if st["status"] != "resolved" or st["winner"] not in ("UP", "DOWN") or not all(
            math.isfinite(st[k]) for k in ("cost", "shares_up", "shares_dn")):
        return "status"
    if len(fills) != st["fills"]:
        return "n_fills"
    up = sum(f[2] for f in fills if f[0] == "UP")
    dn = sum(f[2] for f in fills if f[0] == "DOWN")
    if abs(up - st["shares_up"]) > RECON_TOL or abs(dn - st["shares_dn"]) > RECON_TOL:
        return "shares"
    if abs(sum(f[3] for f in fills) - st["cost"]) > RECON_TOL * len(fills):
        return "cost"
    return None


def deploy_in(deploy_ts, a, b) -> bool:
    return any(a <= t <= b for t in deploy_ts)


def population(fills, settles, dup_settles, deploy_ts):
    """Rozdělí trhy okna E. Vrací dict seznamů slugů: eval, c, excl_pre (a), excl_deploy (a), recon_bad (b)."""
    pop = {"eval": [], "c": [], "excl_pre": [], "excl_deploy": [], "recon_bad": []}
    recon_why = {}
    for slug, st in sorted(settles.items()):
        if not (E0 <= st["ts"] < E1):
            continue
        fl = fills.get(slug, [])
        if not fl:
            pop["recon_bad"].append(slug)
            recon_why[slug] = "no_fills"
            continue
        ff = fl[0][1]
        if ff < E0:
            pop["excl_pre"].append(slug)
            continue
        if deploy_in(deploy_ts, ff - DEPLOY_PRE, st["ts"]):
            pop["excl_deploy"].append(slug)
            continue
        why = "dup_settlement" if slug in dup_settles else reconcile(fl, st)
        if why:
            pop["recon_bad"].append(slug)
            recon_why[slug] = why
            continue
        pop["eval"].append(slug)
    for slug, fl in sorted(fills.items()):
        ff = fl[0][1]
        if not (E0 <= ff < E1):
            continue
        st = settles.get(slug)
        # C = bez settlementu do E1 + 1 h (i když settlement přišel později); settlement v [E1, E1 + 1 h) = mimo okno.
        # Výluka (a) platí i pro C: deploy/restart ve [first_fill − 10 min, first_fill + 1 h] ⇒ excl_deploy (review #184 MAJOR 3).
        if st is None or st["ts"] >= E1 + C_GRACE:
            if deploy_in(deploy_ts, ff - DEPLOY_PRE, ff + C_GRACE):
                pop["excl_deploy"].append(slug)
            else:
                pop["c"].append(slug)
    return pop, recon_why


def complete_history(meta, pages_ok, natural_end, trades, first_fill_ts, pre=60):
    """Stejné pravidlo jako fetch_0b.market_complete (KROK_0B_PROTOKOL §4 + DODATEK 1)."""
    if meta is None:
        return False, "gamma"
    if not pages_ok:
        return False, "page_error"
    if any(any(t.get(f) is None for f in ("token_id", "side", "price", "size", "timestamp")) for t in trades):
        return False, "fields"
    if natural_end:
        return True, "natural_end"
    for side, tok in meta["tokens"].items():
        ts = [int(float(t["timestamp"])) for t in trades if str(t["token_id"]) == tok]
        if not ts or min(ts) > first_fill_ts - pre:
            return False, f"coverage_{side}"
    return True, "coverage"


def build_markets(ev, pop, fills, settles, fetched):
    """fetched[slug] = {"meta": dict|None, "complete": bool, "trades": [raw dict]}.

    Vrací (markets, stats_partial, excl_fetch). Trh bez tokenu/sazby nebo s neúplnou historií se nehodnotí
    (PIPELINE_E §3); jejich podíl hlídá integrita (≥ 99 % / ≥ 95 %)."""
    markets, excl = [], {}
    n_tok = n_comp = 0
    for slug in pop["eval"]:
        f = fetched.get(slug) or {}
        meta = f.get("meta")
        if meta is None:
            excl[slug] = "no_meta"
            continue
        n_tok += 1
        if not f.get("complete"):
            excl[slug] = "incomplete_trades"
            continue
        n_comp += 1
        by_tok = defaultdict(list)
        for t in f.get("trades", []):
            by_tok[str(t["token_id"])].append(ev.Trade(int(float(t["timestamp"])), str(t["side"]), float(t["price"]),
                                                    float(t["size"])))
        legs = [ev.Leg(side, ts, sh, cost, by_tok.get(meta["tokens"][side], [])) for side, ts, sh, cost in fills[slug]]
        st = settles[slug]
        markets.append(ev.Market(slug, st["ts"], st["winner"], float(meta["rate"]), legs))
    return markets, n_tok, n_comp, excl


def integrity_stats(pop, n_tok, n_comp, version_changed: bool):
    if not isinstance(version_changed, bool):
        raise ValueError("instant_pair_code_changed musí být JSON boolean")
    n_total = len(pop["eval"]) + len(pop["recon_bad"]) + len(pop["c"])
    n_ev = len(pop["eval"])
    # token/historie se měří na trzích, které prošly výlukami a–b (jen ty se stahují)
    return {"n_total": n_total, "n_recon_bad": len(pop["recon_bad"]), "n_c": len(pop["c"]),
            "n_token_found": (n_tok / n_ev * n_total) if n_ev else 0,
            "n_trades_complete": (n_comp / n_ev * n_total) if n_ev else 0,
            "version_changed": bool(version_changed),
            "n_eval_candidates": n_ev, "n_token_found_raw": n_tok, "n_trades_complete_raw": n_comp}


def c_markets(pop, fills):
    return tuple((fills[s][0][1], sum(f[3] for f in fills[s])) for s in pop["c"])
