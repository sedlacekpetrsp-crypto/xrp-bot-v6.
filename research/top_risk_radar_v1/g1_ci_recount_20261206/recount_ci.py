"""G1 m5: nezávislý přepočet pooled BSS a CI95 (fold-stratifikovaný párový circular block bootstrap).

Psáno jen podle textu manifestu v4 §6 (viz PROTOCOL.md), bez čtení původní implementace.
Použití: python3 -I recount_ci.py <predictions.csv> <result.json> <out_dir>
"""
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

EXPECTED_SHA = "6cc10c519cd70e4e6a6a2f9ce061dd77433fcfa059f3fd066d5d2debc23bab36"
SEED = 20261112
REPS = 2000
BLOCKS = (14, 28, 91)
TOL_POINT = 1e-9
TOL_CI = 0.010


def load(path):
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != EXPECTED_SHA:
        raise SystemExit(f"SHA mismatch {sha}")
    df = pd.read_csv(path)
    if not np.allclose(df["p_candidate"], df["p_b3"], rtol=0, atol=0):
        raise SystemExit("p_candidate != p_b3")
    for ref, g in df.groupby("reference_name"):
        col = "p_" + ref.lower()
        if not (g["p_reference"].values == g[col].values).all():
            raise SystemExit(f"p_reference != {col}")
    p = df[["p_candidate", "p_reference"]].to_numpy()
    if not np.isfinite(p).all() or (p <= 0).any() or (p >= 1).any():
        raise SystemExit("probabilities outside (0,1)")
    if not set(df["y"].unique()) <= {0, 1}:
        raise SystemExit("y not binary")
    df = df.sort_values(["fold", "decision_key_utc"]).reset_index(drop=True)
    df["bc"] = (df["p_candidate"] - df["y"]) ** 2
    df["br"] = (df["p_reference"] - df["y"]) ** 2
    return sha, df


def bss(bc_sum, br_sum):
    return 1.0 - bc_sum / br_sum


def bootstrap(folds, L, rng):
    reps = np.empty(REPS)
    for r in range(REPS):
        sc = sr = 0.0
        for bc, br in folds:
            n = len(bc)
            k = math.ceil(n / L)
            starts = rng.integers(0, n, size=k)
            idx = ((starts[:, None] + np.arange(L)[None, :]) % n).ravel()[:n]
            sc += bc[idx].sum()
            sr += br[idx].sum()
        reps[r] = bss(sc, sr)
    lo, hi = np.percentile(reps, [2.5, 97.5])
    return float(lo), float(hi)


def episodes(y_dates):
    """Seskupené pozitivní epizody: odstup > 14 d ⇒ nová epizoda."""
    ts = sorted(pd.to_datetime(y_dates, utc=True))
    n, last = 0, None
    for t in ts:
        if last is None or (t - last).days > 14:
            n += 1
        last = t
    return n


def main(pred_path, result_path, out_dir):
    sha, df = load(pred_path)
    res = json.loads(Path(result_path).read_text())["evaluation"]
    out = {"input_sha256": sha, "rows": int(len(df)), "seed": SEED, "reps": REPS}

    pooled = bss(df["bc"].sum(), df["br"].sum())
    per_fold = {}
    folds = []
    for f, g in df.groupby("fold", sort=True):
        if g["decision_key_utc"].duplicated().any():
            raise SystemExit(f"duplicate days in fold {f}")
        if len(g) < 56:
            raise SystemExit(f"fold {f} < 56 days")
        per_fold[str(f)] = {
            "n": int(len(g)),
            "bss": bss(g["bc"].sum(), g["br"].sum()),
            "episodes": episodes(g.loc[g["y"] == 1, "decision_key_utc"]),
        }
        folds.append((g["bc"].to_numpy(), g["br"].to_numpy()))
    out["pooled_bss"] = pooled
    out["per_fold"] = per_fold

    point_ok = abs(pooled - res["pooled_bss"]) <= TOL_POINT
    rep_fold = {x["name"]: x for x in res["per_fold"]}
    for f, v in per_fold.items():
        point_ok &= abs(v["bss"] - rep_fold[f]["bss"]) <= TOL_POINT and v["n"] == rep_fold[f]["n"]
    out["point_match"] = bool(point_ok)

    evaluable = {f: v for f, v in per_fold.items() if v["episodes"] >= 3}
    pos = sum(1 for v in evaluable.values() if v["bss"] > 0)
    out["evaluable_folds"] = sorted(evaluable)
    out["positive_evaluable_folds"] = pos
    out["required_positive_folds"] = math.ceil(2 * len(evaluable) / 3)

    reported = {"14": res["ci95"]["14"], "28": res["ci95"]["28"], "91": res["ci95_go_only"]["91"]}
    ci = {}
    ci_ok = True
    for L in BLOCKS:
        lo, hi = bootstrap(folds, L, np.random.default_rng(SEED))
        rlo, rhi = reported[str(L)]
        same = (lo > 0) == (rlo > 0)
        if L in (14, 28):
            same &= (hi < 0.02) == (rhi < 0.02)
        ok = abs(lo - rlo) <= TOL_CI and abs(hi - rhi) <= TOL_CI and same
        ci_ok &= ok
        ci[str(L)] = {"recount": [lo, hi], "reported": [rlo, rhi],
                      "delta": [lo - rlo, hi - rhi], "verdict_properties_same": bool(same), "match": bool(ok)}
    out["ci95"] = ci

    spread = {}
    for L in BLOCKS:
        bounds = [bootstrap(folds, L, np.random.default_rng(s)) for s in range(1, 6)]
        spread[str(L)] = {"lo_min": min(b[0] for b in bounds), "lo_max": max(b[0] for b in bounds),
                          "hi_min": min(b[1] for b in bounds), "hi_max": max(b[1] for b in bounds)}
    out["seed_spread_1_5"] = spread

    out["ci_recount"] = "MATCH" if (point_ok and ci_ok) else "DISCREPANCY"
    out["g1_verdict_independent_of_ci"] = pos < out["required_positive_folds"]
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    Path(out_dir, "recount.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:4])
