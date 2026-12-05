"""G1 secondary metrics (freeze manifest v1 par. 6 + v2 Delta1/Delta3) -- NO influence on the verdict.

Implemented BEFORE the G1 freeze manifest is locked (v4 R2: secondary artefacts must live in the
locked files, otherwise they are not produced). Pure, offline, stdlib + numpy only.

Frozen definitions (v4 D4, stated before any real-data model output exists):
  * log loss: mean of -[y ln p + (1-y) ln(1-p)], p clipped to [1e-15, 1-1e-15]; candidate B3 and the
    per-fold ex-ante reference; per fold and pooled over all scored OOS days.
  * reliability: 10 equal-width bins of the candidate probability on [0, 1] (last bin closed),
    pooled; per bin n, mean p, observed frequency (None when n = 0).
  * PR-AUC: average precision (step-wise, ties = one threshold), candidate and reference, per fold
    and pooled; None when a set has no positive day.
  * alarm budget: threshold = 90th percentile (numpy ``quantile``, method "linear") of the B3
    predictions on the SAME fold's outer train rows (rows whose 336 h horizon + 14 d embargo end at or
    before test start -- the rows the final B3 was fitted on), recomputed from the hashed fit block.
    Alert day = test day with p_B3 >= threshold.
  * episodes: positive days (y = 1) and alert days are each grouped with the frozen separation rule
    (gap > 14 d => new episode). Episode recall = positive episodes containing >= 1 alert day /
    positive episodes; episode precision = alert episodes containing >= 1 positive day / alert
    episodes; 0 alert episodes => precision "UNDEFINED" (Delta3); 0 positive episodes => recall
    "UNDEFINED". Pooled = sums of the per-fold counts.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Mapping, Optional, Sequence

import numpy as np

from research.top_risk_radar_v1 import g1_b4_assembly as asm
from research.top_risk_radar_v1 import g1_models as gm

SECONDARY_VERSION = "g1-secondary-v1"
ALARM_QUANTILE = 0.9
RELIABILITY_BINS = 10
EPS = 1e-15
SEPARATION = timedelta(days=14)


def log_loss(y: Sequence[int], p: Sequence[float]) -> float:
    if not y or len(y) != len(p):
        raise ValueError("log loss needs equal non-empty sequences")
    tot = math.fsum(-(t * math.log(min(max(q, EPS), 1 - EPS)) + (1 - t) * math.log(1 - min(max(q, EPS), 1 - EPS)))
                    for t, q in zip(y, p))
    return tot / len(y)


def average_precision(y: Sequence[int], s: Sequence[float]) -> Optional[float]:
    pos = sum(y)
    if pos == 0:
        return None
    order = sorted(range(len(s)), key=lambda i: -s[i])
    ap, tp, seen, prev_recall, i = 0.0, 0, 0, 0.0, 0
    while i < len(order):
        j = i
        while j < len(order) and s[order[j]] == s[order[i]]:
            tp += y[order[j]]
            seen += 1
            j += 1
        recall = tp / pos
        ap += (recall - prev_recall) * (tp / seen)
        prev_recall = recall
        i = j
    return ap


def reliability(y: Sequence[int], p: Sequence[float], bins: int = RELIABILITY_BINS) -> list[dict]:
    out = [{"bin": b, "lo": b / bins, "hi": (b + 1) / bins, "n": 0, "_sp": 0.0, "_sy": 0} for b in range(bins)]
    for t, q in zip(y, p):
        b = min(int(q * bins), bins - 1)
        out[b]["n"] += 1
        out[b]["_sp"] += q
        out[b]["_sy"] += t
    for o in out:
        n = o["n"]
        o["mean_p"] = o.pop("_sp") / n if n else None
        o["observed"] = o.pop("_sy") / n if n else None
    return out


def group_days(days: Sequence[datetime]) -> list[list[datetime]]:
    eps: list[list[datetime]] = []
    for d in sorted(days):
        if not eps or d - eps[-1][-1] > SEPARATION:
            eps.append([d])
        else:
            eps[-1].append(d)
    return eps


def episode_counts(keys: Sequence[datetime], y: Sequence[int], alert: Sequence[bool]) -> dict:
    pos_days = {k for k, t in zip(keys, y) if t == 1}
    alert_days = {k for k, a in zip(keys, alert) if a}
    pos_eps, alert_eps = group_days(pos_days), group_days(alert_days)
    return {"positive_episodes": len(pos_eps),
            "positive_episodes_hit": sum(1 for e in pos_eps if any(d in alert_days for d in e)),
            "alert_episodes": len(alert_eps),
            "alert_episodes_true": sum(1 for e in alert_eps if any(d in pos_days for d in e)),
            "alert_days": len(alert_days)}


def _ratios(c: Mapping) -> dict:
    return {"episode_precision": (c["alert_episodes_true"] / c["alert_episodes"]) if c["alert_episodes"] else "UNDEFINED",
            "episode_recall": (c["positive_episodes_hit"] / c["positive_episodes"]) if c["positive_episodes"] else "UNDEFINED"}


def train_b3_predictions(rows: Sequence[Mapping], record: Mapping) -> list[float]:
    """B3 predictions on the fold's outer train rows, from the hashed fit block (no refit)."""
    test_start = datetime.fromisoformat(record["test_start"])
    models = asm._recompute_models(record, str(test_start.year))
    train = gm._eligible(gm._prepare(rows), test_start)
    if len(train) != record.get("n_train"):
        raise ValueError(f"train rows {len(train)} != record n_train {record.get('n_train')}")
    return [asm._recompute({"B3": models["B3"]}, r["features"])["p_b3"] for _, r in train]


def secondary_metrics(rows: Sequence[Mapping], assembly: Mapping, records: Sequence[Mapping]) -> dict:
    by_year = {datetime.fromisoformat(r["test_start"]).year: r for r in records}
    per_fold, tot = [], {"positive_episodes": 0, "positive_episodes_hit": 0, "alert_episodes": 0,
                         "alert_episodes_true": 0, "alert_days": 0}
    all_y, all_c, all_r = [], [], []
    for f in assembly["folds"]:
        rec = by_year[int(f["name"])]
        y, pc, pr = list(f["y"]), list(f["p_candidate"]), list(f["p_reference"])
        keys = [datetime.fromisoformat(k) for k in f["decision_keys_utc"]]
        train_p = train_b3_predictions(rows, rec)
        thr = float(np.quantile(np.asarray(train_p, dtype=float), ALARM_QUANTILE, method="linear"))
        counts = episode_counts(keys, y, [q >= thr for q in pc])
        for k in tot:
            tot[k] += counts[k]
        per_fold.append({"name": f["name"], "n": len(y), "reference": f["reference_name"],
                         "log_loss_candidate": log_loss(y, pc), "log_loss_reference": log_loss(y, pr),
                         "pr_auc_candidate": average_precision(y, pc), "pr_auc_reference": average_precision(y, pr),
                         "alarm_threshold_p90_train": thr, "n_train_predictions": len(train_p),
                         **counts, **_ratios(counts)})
        all_y += y
        all_c += pc
        all_r += pr
    pooled = {"n": len(all_y), "log_loss_candidate": log_loss(all_y, all_c),
              "log_loss_reference": log_loss(all_y, all_r),
              "pr_auc_candidate": average_precision(all_y, all_c),
              "pr_auc_reference": average_precision(all_y, all_r), **tot, **_ratios(tot)}
    return {"version": SECONDARY_VERSION, "affects_verdict": False, "per_fold": per_fold, "pooled": pooled,
            "reliability_candidate_pooled": reliability(all_y, all_c)}
