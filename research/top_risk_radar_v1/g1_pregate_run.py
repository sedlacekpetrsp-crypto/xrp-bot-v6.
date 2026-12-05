"""G1 power pre-gate Δ4 run over the LOCKED G0 data (protocol PREGATE_PROTOCOL_20261205.md).

LABELS + CALENDAR ONLY. No model, no prediction, no performance metric, no trading.
Features are computed inside ``build_g1_rows`` only because the
``incomplete_daily_bar`` exclusion depends on them; they are discarded and never
written. PAPER research only.

Steps (all fail closed => INVALID_RUN):
  1. ``verify_locked_manifest`` on the committed G0 manifest.
  2. Re-download all 204 archives, verify each against ``.CHECKSUM`` and the whole
     set against the LOCKED manifest (``assert_archives_match``).
  3. Parse with the B3 parser (G0 addendum 1/1b), build ``MinuteSeries``.
  4. Decision grid = one 00:05 UTC key per day over the LOCKED calendar.
  5. ``build_g1_rows`` -> labels (usable => bool(y), otherwise None).
  6. ``g1_power_pregate`` (frozen thresholds) + ``independent_recount`` from the
     written ``labels.csv`` with separate code; any mismatch => INVALID_RUN.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional, Sequence

from research.top_risk_radar_v1 import g1_g0_data as g0
from research.top_risk_radar_v1.g1_b3_loader import (LoaderError, MinuteSeries, build_g1_rows,
                                                      exclusion_summary, parse_klines_1m_with_report)
from research.top_risk_radar_v1.g1_power_pregate import (G1_EPISODE_SEPARATION, MIN_EPISODES_PER_FOLD,
                                                         MIN_EVALUABLE_FOLDS, MIN_POOLED_EPISODES,
                                                         g1_power_pregate)

UTC = timezone.utc
DAY = timedelta(days=1)
RUN_VERSION = "g1-pregate-run-v1"
TEST_YEARS = range(2022, 2027)
HORIZON = timedelta(days=14)
STATUSES = ("usable", "excluded")


class PregateRunError(ValueError):
    """Any technical defect => INVALID_RUN."""


Fetch = Callable[[str], bytes]


def decision_grid(start: datetime, end: datetime, days: int) -> list[datetime]:
    out, t = [], start
    while t <= end:
        out.append(t)
        t += DAY
    if len(out) != days:
        raise PregateRunError(f"decision grid has {len(out)} keys, LOCKED calendar_days={days}")
    return out


def labels_from_rows(rows: Sequence[Mapping], decisions: Sequence[datetime]) -> list[Optional[bool]]:
    """usable => bool(y); excluded => None. Strict: order, status and y type are checked."""
    if len(rows) != len(decisions):
        raise PregateRunError("rows/decisions length mismatch")
    out: list[Optional[bool]] = []
    for r, d in zip(rows, decisions):
        if r.get("decision_key_utc") != d.isoformat():
            raise PregateRunError(f"row key {r.get('decision_key_utc')} != grid {d.isoformat()}")
        st = r.get("status")
        if st not in STATUSES:
            raise PregateRunError(f"unknown row status {st!r}")
        if st == "usable":
            y = r.get("y")
            if type(y) is not int or y not in (0, 1):
                raise PregateRunError(f"usable row {d.isoformat()} has y={y!r}")
            out.append(bool(y))
        else:
            if not r.get("reason"):
                raise PregateRunError(f"excluded row {d.isoformat()} without reason")
            out.append(None)
    return out


def labels_csv(rows: Sequence[Mapping]) -> str:
    """Labels/exclusions only. Never features, reference prices or provenance."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["decision_key_utc", "status", "reason", "y"])
    for r in rows:
        w.writerow([r["decision_key_utc"], r["status"], r.get("reason") or "",
                    r["y"] if r["status"] == "usable" else ""])
    return buf.getvalue()


def independent_recount(csv_text: str, as_of: datetime) -> dict:
    """Separate re-derivation from labels.csv (does not import pre-gate/fold/episode code)."""
    rd = list(csv.reader(io.StringIO(csv_text)))
    if rd[0] != ["decision_key_utc", "status", "reason", "y"]:
        raise PregateRunError("labels.csv header mismatch")
    keys, labs = [], []
    for row in rd[1:]:
        k = datetime.fromisoformat(row[0])
        lab = None if row[1] != "usable" else {"1": True, "0": False}[row[3]]
        keys.append(k)
        labs.append(lab)
    h = hashlib.sha256()
    for k, lab in zip(keys, labs):
        h.update((k.isoformat() + "," + ("NA" if lab is None else ("1" if lab else "0")) + "\n").encode())

    def group(idx):
        n, last = 0, None
        for i in idx:
            if labs[i] is None or not labs[i]:
                continue
            if last is None or keys[i] - last > G1_EPISODE_SEPARATION:
                n += 1
            last = keys[i]
        return n

    per_year, pooled_idx = {}, []
    for y in TEST_YEARS:
        idx = [i for i, k in enumerate(keys) if k.year == y and k + HORIZON + timedelta(minutes=1) <= as_of]
        per_year[y] = group(idx)
        pooled_idx += idx
    pooled = group(sorted(pooled_idx))
    evaluable = sum(1 for v in per_year.values() if v >= MIN_EPISODES_PER_FOLD)
    ok = pooled >= MIN_POOLED_EPISODES and evaluable >= MIN_EVALUABLE_FOLDS
    return {"labels_sha256": h.hexdigest(), "per_year": per_year, "pooled": pooled,
            "evaluable_folds": evaluable, "verdict": "POWER_OK" if ok else "POWER_NO_GO"}


def check_recount(artefact: Mapping, recount: Mapping) -> None:
    got = {f["test_year"]: f["grouped_positive_episodes"] for f in artefact["folds"]}
    probs = []
    if got != recount["per_year"]:
        probs.append(f"per-fold {got} != {recount['per_year']}")
    if artefact["pooled_grouped_positive_episodes"] != recount["pooled"]:
        probs.append("pooled mismatch")
    if artefact["labels_sha256"] != recount["labels_sha256"]:
        probs.append("labels_sha256 mismatch")
    if artefact["verdict"] != recount["verdict"]:
        probs.append("verdict mismatch")
    if probs:
        raise PregateRunError("independent recount mismatch: " + "; ".join(probs))


def episode_lengths(decisions, labels, as_of) -> dict:
    """Descriptive L (positive days per OOS episode), pooled; labels only (manifest v2 O3)."""
    lens, last = [], None
    for d, lab in zip(decisions, labels):
        if d.year not in TEST_YEARS or d + HORIZON > as_of or not lab:
            continue
        if last is None or d - last > G1_EPISODE_SEPARATION:
            lens.append(0)
        lens[-1] += 1
        last = d
    if not lens:
        return {"n": 0}
    return {"n": len(lens), "min": min(lens), "median": statistics.median(lens), "max": max(lens),
            "mean": round(statistics.fmean(lens), 3)}


def load_series(fetch: Fetch, manifest: Mapping) -> tuple[MinuteSeries, MinuteSeries, dict]:
    observed: dict[str, str] = {}
    bars = {s: [] for s in g0.SYMBOLS}
    for ym in g0.months():
        for s in g0.SYMBOLS:
            name, url = g0.archive_name(s, ym), g0.archive_url(s, ym)
            try:
                data = fetch(url)
                chk = fetch(url + ".CHECKSUM").decode("ascii")
            except Exception as exc:  # noqa: BLE001
                raise PregateRunError(f"{name}: download failed ({type(exc).__name__}: {exc})") from exc
            try:
                sha = g0.verify_zip(data, chk, name)
                b, _ = parse_klines_1m_with_report(g0.zip_csv_lines(data, name), sha)
            except (g0.G0Error, LoaderError) as exc:
                raise PregateRunError(f"{name}: {exc}") from exc
            observed[name] = sha
            bars[s].extend(b)
    try:
        g0.assert_archives_match(observed, manifest)
    except g0.G0Error as exc:
        raise PregateRunError(str(exc)) from exc
    return MinuteSeries("XRPUSDT", bars["XRPUSDT"]), MinuteSeries("BTCUSDT", bars["BTCUSDT"]), observed


def run_pregate(fetch: Fetch, manifest: Mapping, run_meta: Mapping,
                loader: Callable = load_series) -> tuple[dict, str]:
    """-> (artefact dict, labels.csv text). Never raises on technical defects: INVALID_RUN artefact."""
    base = {"run_version": RUN_VERSION, "run": dict(run_meta), "uses_features": False, "uses_predictions": False}
    try:
        try:
            start, end, as_of = g0.verify_locked_manifest(manifest)
        except g0.G0Error as exc:
            raise PregateRunError(str(exc)) from exc
        base["g0_manifest_sha256"] = manifest["manifest_sha256"]
        decisions = decision_grid(start, end, manifest["calendar"]["calendar_days"])
        xrp, btc, _ = loader(fetch, manifest)
        try:
            rows = build_g1_rows(xrp, btc, decisions, as_of)
        except LoaderError as exc:
            raise PregateRunError(f"loader: {exc}") from exc
        labels = labels_from_rows(rows, decisions)
        text = labels_csv(rows)
        art = g1_power_pregate(decisions, labels, as_of=as_of)
        recount = independent_recount(text, as_of)
        check_recount(art, recount)
        art.update(base)
        art["calendar"] = dict(manifest["calendar"])
        art["exclusions"] = exclusion_summary(rows)
        art["oos_episode_lengths_days"] = episode_lengths(decisions, labels, as_of)
        art["independent_recount"] = {"status": "MATCH", **{k: v for k, v in recount.items() if k != "per_year"},
                                      "per_year": {str(k): v for k, v in recount["per_year"].items()}}
        art["labels_csv_sha256"] = hashlib.sha256(text.encode()).hexdigest()
        return art, text
    except Exception as exc:  # noqa: BLE001 - any technical defect is INVALID_RUN, never a verdict
        return ({**base, "version": "g1-power-pregate-v1", "verdict": "INVALID_RUN",
                 "reasons": [f"{type(exc).__name__}: {exc}"]}, "")


def render_md(a: Mapping) -> str:
    out = [f"# G1 power pre-gate Δ4 — {a['verdict']}", "",
           f"Run `{a.get('run_version')}`, code `{a.get('run', {}).get('code_commit')}`, "
           f"G0 manifest `{a.get('g0_manifest_sha256', 'n/a')}`.", ""]
    if a["verdict"] == "INVALID_RUN":
        return "\n".join(out + [f"**INVALID_RUN:** {'; '.join(a['reasons'])}", ""])
    t = a["thresholds"]
    out += [f"Pooled OOS grouped positive episodes: **{a['pooled_grouped_positive_episodes']}** "
            f"(threshold ≥ {t['min_pooled_episodes']}); evaluable folds: **{a['evaluable_folds']}** "
            f"(threshold ≥ {t['min_evaluable_folds']} folds with ≥ {t['min_episodes_per_fold']} episodes).",
            f"Reasons: {', '.join(a['reasons']) or 'none'}.", "",
            "| test year | test rows | evaluated | excluded label | unmatured | episodes | evaluable |",
            "|---|---:|---:|---:|---:|---:|---|"]
    for f in a["folds"]:
        out.append(f"| {f['test_year']} | {f['test_rows']} | {f['evaluated_rows']} | {f['excluded_label_rows']} | "
                   f"{f['unmatured_rows']} | {f['grouped_positive_episodes']} | {f['evaluable']} |")
    e = a["exclusions"]
    out += ["", f"All calendar rows {e['rows']}: usable {e['usable']}, positive days {e['positives']}, "
            f"excluded {json.dumps(e['excluded'], sort_keys=True)}.",
            f"OOS episode length L (positive days): {json.dumps(a['oos_episode_lengths_days'], sort_keys=True)}.",
            f"Independent recount: {a['independent_recount']['status']}; labels_sha256 `{a['labels_sha256']}`.", "",
            "POWER_OK is necessary, not sufficient (B4b, B6, LOCKED freeze manifest remain). "
            "No model, no prediction, no metric. PAPER research only.", ""]
    return "\n".join(out)


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--commit", default="unknown")
    a = ap.parse_args(list(argv) if argv is not None else None)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(Path(a.manifest).read_text())
    meta = {"code_commit": a.commit, "started_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "source": "data.binance.vision spot monthly klines 1m (re-download, LOCKED G0 match)"}
    art, text = run_pregate(g0._http_fetch, manifest, meta)
    art["run"]["finished_utc"] = datetime.now(UTC).isoformat(timespec="seconds")
    (out / "power_pregate.json").write_text(json.dumps(art, sort_keys=True, indent=2, ensure_ascii=False) + "\n")
    if text:
        (out / "labels.csv").write_text(text)
    (out / "pregate_qa.md").write_text(render_md(art))
    print("PREGATE_VERDICT", art["verdict"], art.get("pooled_grouped_positive_episodes", ""),
          art.get("evaluable_folds", ""), "; ".join(art.get("reasons", []))[:200])
    return {"POWER_OK": 0, "POWER_NO_GO": 0}.get(art["verdict"], 5)


if __name__ == "__main__":
    sys.exit(main())
