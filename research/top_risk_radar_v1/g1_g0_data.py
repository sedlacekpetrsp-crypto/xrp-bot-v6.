"""G1 bloker B4/G0: data manifest run (download QA) + calendar binding.

NO MODEL, NO LABEL-vs-PREDICTION, NO METRIC, NO TRADING. PAPER research only.

What G0 does (freeze manifest v1 par. 2, protocol ``G0_PROTOCOL_20261205.md``):
  * For XRPUSDT and BTCUSDT, every monthly Binance Vision spot 1m kline archive
    2018-05 .. 2026-10: verify the ZIP against its ``.CHECKSUM`` (SHA-256 and file
    name), parse it with the B3 loader parser (``parse_klines_1m``: duplicates,
    disorder, close_time, OHLC sanity, timestamp unit fail closed), and report per
    symbol x month: bars, first/last minute, missing minutes, zero-trade minutes,
    timestamp units (ms / us), cross-symbol minute mismatch.
  * Verdict: ``G0_PASS`` or ``INVALID_RUN`` (archive missing, checksum/name
    mismatch, structural parse defect, bar outside its month, unknown unit, XRP
    data ending before ``AS_OF``). Months with > 0.5 % missing minutes are only
    FLAGGED (the loader excludes affected rows explicitly; nothing is imputed).
  * Writes ``data_manifest.json`` (status ``LOCKED`` only on ``G0_PASS``, self
    SHA-256 over canonical JSON) and ``data_qa.md``.

Calendar binding (review 7385828953 point 4, ChatGPT 2026-12-03): the G1 decision
calendar [CALENDAR_START, CALENDAR_END] and ``AS_OF`` are frozen HERE, data
independent (manifest v1 par. 2/4: train from 2018-05, archived data through
2026-10), and copied into the manifest. ``assert_calendar_bound`` makes the B4
assembly output prove it covered exactly that calendar; caller-supplied bounds
alone are no longer sufficient. ``assert_archives_match`` makes the later G1 run
fail (INVALID_RUN) if any re-downloaded archive differs from the LOCKED manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

from research.top_risk_radar_v1.g1_b3_loader import LoaderError, parse_klines_1m_with_report

UTC = timezone.utc
MINUTE = timedelta(minutes=1)
G0_VERSION = "g1-g0-data-v1.1"  # dodatek 1: early-close accepted, inverted zero-volume dropped
SYMBOLS = ("XRPUSDT", "BTCUSDT")
FIRST_MONTH = (2018, 5)
LAST_MONTH = (2026, 10)
URL_TMPL = "https://data.binance.vision/data/spot/monthly/klines/{s}/1m/{s}-1m-{y:04d}-{m:02d}.zip"
CALENDAR_START = datetime(2018, 5, 1, 0, 5, tzinfo=UTC)
CALENDAR_END = datetime(2026, 10, 31, 0, 5, tzinfo=UTC)
AS_OF = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
MISSING_FLAG_PCT = 0.5
VERDICTS = ("G0_PASS", "INVALID_RUN")


class G0Error(ValueError):
    """Any G0 defect that makes the data run INVALID_RUN."""


# ---------------------------------------------------------------- frozen grid
def months(first=FIRST_MONTH, last=LAST_MONTH) -> list[tuple[int, int]]:
    out, (y, m) = [], first
    while (y, m) <= last:
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def archive_name(symbol: str, ym: tuple[int, int]) -> str:
    return f"{symbol}-1m-{ym[0]:04d}-{ym[1]:02d}.zip"


def archive_url(symbol: str, ym: tuple[int, int]) -> str:
    return URL_TMPL.format(s=symbol, y=ym[0], m=ym[1])


def month_bounds(ym: tuple[int, int]) -> tuple[datetime, datetime]:
    y, m = ym
    start = datetime(y, m, 1, tzinfo=UTC)
    end = datetime(y + 1, 1, 1, tzinfo=UTC) if m == 12 else datetime(y, m + 1, 1, tzinfo=UTC)
    return start, end


def calendar_days() -> int:
    return (CALENDAR_END.date() - CALENDAR_START.date()).days + 1


# ---------------------------------------------------------------- integrity
def parse_checksum(text: str, expected_name: str) -> str:
    """Binance ``.CHECKSUM``: '<64 hex>  <file name>' -> sha; name must match."""
    parts = text.strip().split()
    if len(parts) != 2 or not re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
        raise G0Error(f"{expected_name}: malformed .CHECKSUM")
    if parts[1].lstrip("*") != expected_name:
        raise G0Error(f"{expected_name}: .CHECKSUM names {parts[1]!r}")
    return parts[0].lower()


def verify_zip(zip_bytes: bytes, checksum_text: str, name: str) -> str:
    sha = hashlib.sha256(zip_bytes).hexdigest()
    if sha != parse_checksum(checksum_text, name):
        raise G0Error(f"{name}: SHA-256 differs from .CHECKSUM")
    return sha


def zip_csv_lines(zip_bytes: bytes, name: str) -> list[str]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise G0Error(f"{name}: not a ZIP") from exc
    members = zf.namelist()
    expected = name[:-4] + ".csv"
    if members != [expected]:
        raise G0Error(f"{name}: expected single member {expected!r}, got {members!r}")
    return zf.read(expected).decode("ascii").splitlines()


# ---------------------------------------------------------------- QA
def _unit(raw: str) -> str:
    n = len(raw.strip())
    return {13: "ms", 16: "us"}.get(n, "unknown")


def qa_month(symbol: str, ym: tuple[int, int], lines: Sequence[str], sha: str,
             series_first: datetime | None = None) -> tuple[dict, set[datetime]]:
    """One symbol x month. Returns (report, set of minute open times)."""
    name = archive_name(symbol, ym)
    try:
        bars, dropped = parse_klines_1m_with_report(lines, sha)
    except LoaderError as exc:
        raise G0Error(f"{name}: {exc}") from exc
    if not bars:
        raise G0Error(f"{name}: empty archive")
    units: dict[str, int] = {}
    truncated = 0
    for row in lines:
        parts = row.split(",")
        first = parts[0]
        if not first.strip() or not first.strip().isdigit():
            continue
        u = _unit(first)
        units[u] = units.get(u, 0) + 1
        nominal = int(first) + (59_999 if u == "ms" else 59_999_999)
        truncated += int(first) <= int(parts[6]) < nominal  # dodatek 1: early close at a trading halt
    if "unknown" in units:
        raise G0Error(f"{name}: unknown timestamp unit")
    start, end = month_bounds(ym)
    if bars[0].open_time < start or bars[-1].open_time >= end:
        raise G0Error(f"{name}: bar outside its month")
    # First month of a series (listing): count gaps from the first observed minute.
    span_start = max(start, series_first) if series_first is not None else start
    expected = int((end - span_start) / MINUTE)
    present = {b.open_time for b in bars}
    missing = expected - sum(1 for t in present if t >= span_start)
    pct = 100.0 * missing / expected if expected else 0.0
    rep = {
        "symbol": symbol, "month": f"{ym[0]:04d}-{ym[1]:02d}", "archive": name,
        "url": archive_url(symbol, ym), "sha256": sha, "bars": len(bars),
        "first_minute": bars[0].open_time.isoformat(), "last_minute": bars[-1].open_time.isoformat(),
        "span_start": span_start.isoformat(), "expected_minutes": expected,
        "missing_minutes": missing, "missing_pct": round(pct, 6),
        "zero_trade_minutes": sum(1 for b in bars if b.trades == 0),
        "truncated_close_bars": truncated,
        "dropped_inverted_close_zero_volume": dropped,
        "timestamp_units": dict(sorted(units.items())),
        "flagged_missing_gt_0_5pct": pct > MISSING_FLAG_PCT,
    }
    return rep, present


def cross_check(xrp: set[datetime], btc: set[datetime], ym: tuple[int, int],
                xrp_first: datetime) -> dict:
    """Minutes present in one symbol and not the other (from the XRP listing on)."""
    xs = {t for t in xrp if t >= xrp_first}
    bs = {t for t in btc if t >= xrp_first}
    return {"month": f"{ym[0]:04d}-{ym[1]:02d}", "only_xrp": len(xs - bs), "only_btc": len(bs - xs)}


# ---------------------------------------------------------------- manifest
def manifest_sha256(manifest: Mapping) -> str:
    body = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def build_manifest(reports: Sequence[Mapping], cross: Sequence[Mapping], *, verdict: str,
                   invalid_reason: str | None, run_meta: Mapping) -> dict:
    if verdict not in VERDICTS:
        raise G0Error(f"unknown verdict {verdict!r}")
    if verdict == "G0_PASS" and invalid_reason:
        raise G0Error("G0_PASS cannot carry an invalid_reason")
    m = {
        "version": G0_VERSION,
        "status": "LOCKED" if verdict == "G0_PASS" else "INVALID",
        "verdict": verdict, "invalid_reason": invalid_reason,
        "symbols": list(SYMBOLS),
        "months": [f"{y:04d}-{mo:02d}" for y, mo in months()],
        "calendar": {"calendar_start": CALENDAR_START.isoformat(), "calendar_end": CALENDAR_END.isoformat(),
                     "calendar_days": calendar_days(), "as_of": AS_OF.isoformat(),
                     "rule": "one 00:05 UTC decision key per UTC day, data independent (manifest v1 par. 2/4)"},
        "missing_flag_pct": MISSING_FLAG_PCT,
        "archives": [dict(r) for r in reports],
        "cross_symbol": [dict(c) for c in cross],
        "flagged_months": [f"{r['symbol']}:{r['month']}" for r in reports if r["flagged_missing_gt_0_5pct"]],
        "totals": {s: {"bars": sum(r["bars"] for r in reports if r["symbol"] == s),
                       "missing_minutes": sum(r["missing_minutes"] for r in reports if r["symbol"] == s),
                       "zero_trade_minutes": sum(r["zero_trade_minutes"] for r in reports if r["symbol"] == s),
                       "truncated_close_bars": sum(r["truncated_close_bars"] for r in reports if r["symbol"] == s)}
                   for s in SYMBOLS},
        "run": dict(run_meta),
        "note": "G0 data QA only: no model, no prediction, no metric, no verdict on G1.",
    }
    m["manifest_sha256"] = manifest_sha256(m)
    return m


def verify_locked_manifest(manifest: Mapping) -> tuple[datetime, datetime, datetime]:
    """Fail closed unless the manifest is an untampered LOCKED G0_PASS with the frozen calendar."""
    if manifest.get("version") != G0_VERSION:
        raise G0Error("manifest version mismatch")
    if manifest.get("status") != "LOCKED" or manifest.get("verdict") != "G0_PASS":
        raise G0Error("manifest is not LOCKED G0_PASS")
    if manifest.get("manifest_sha256") != manifest_sha256(manifest):
        raise G0Error("manifest self SHA-256 mismatch (tampered)")
    cal = manifest.get("calendar") or {}
    frozen = (CALENDAR_START.isoformat(), CALENDAR_END.isoformat(), calendar_days(), AS_OF.isoformat())
    got = (cal.get("calendar_start"), cal.get("calendar_end"), cal.get("calendar_days"), cal.get("as_of"))
    if got != frozen:
        raise G0Error(f"manifest calendar {got} != frozen {frozen}")
    names = sorted(a["archive"] for a in manifest.get("archives", []))
    expected = sorted(archive_name(s, ym) for s in SYMBOLS for ym in months())
    if names != expected:
        raise G0Error("manifest archive set differs from the frozen grid")
    return CALENDAR_START, CALENDAR_END, AS_OF


def assert_calendar_bound(assembly: Mapping, manifest: Mapping) -> None:
    """B4 assembly output must have covered exactly the LOCKED calendar (R1 bound to G0)."""
    start, end, _ = verify_locked_manifest(manifest)
    got = (assembly.get("calendar_start"), assembly.get("calendar_end"), assembly.get("calendar_days"))
    if got != (start.isoformat(), end.isoformat(), calendar_days()):
        raise G0Error(f"assembly calendar {got} not bound to LOCKED G0 calendar")


def assert_archives_match(observed: Mapping[str, str], manifest: Mapping) -> None:
    """Re-downloaded archive name -> sha256 must equal the LOCKED manifest exactly."""
    verify_locked_manifest(manifest)
    locked = {a["archive"]: a["sha256"] for a in manifest["archives"]}
    if dict(observed) != locked:
        diff = sorted(k for k in set(locked) | set(observed) if locked.get(k) != observed.get(k))
        raise G0Error(f"archive SHA-256 differs from LOCKED manifest: {diff[:5]}")


# ---------------------------------------------------------------- run
Fetch = Callable[[str], bytes]


def run_g0(fetch: Fetch, run_meta: Mapping) -> dict:
    """Whole G0 run with an injectable fetcher; never raises on data defects (returns INVALID manifest)."""
    reports: list[dict] = []
    cross: list[dict] = []
    try:
        firsts: dict[str, datetime] = {}
        for ym in months():
            minutes = {}
            for s in SYMBOLS:
                name = archive_name(s, ym)
                url = archive_url(s, ym)
                try:
                    data = fetch(url)
                    chk = fetch(url + ".CHECKSUM").decode("ascii")
                except Exception as exc:  # noqa: BLE001 - any fetch failure is INVALID_RUN
                    raise G0Error(f"{name}: download failed ({type(exc).__name__}: {exc})") from exc
                sha = verify_zip(data, chk, name)
                rep, present = qa_month(s, ym, zip_csv_lines(data, name), sha, firsts.get(s))
                firsts.setdefault(s, min(present))
                reports.append(rep)
                minutes[s] = present
            cross.append(cross_check(minutes["XRPUSDT"], minutes["BTCUSDT"], ym, firsts["XRPUSDT"]))
        last_xrp = max(datetime.fromisoformat(r["last_minute"]) for r in reports if r["symbol"] == "XRPUSDT")
        if last_xrp + MINUTE < AS_OF:
            raise G0Error(f"XRPUSDT data end {last_xrp.isoformat()} before AS_OF {AS_OF.isoformat()}")
        return build_manifest(reports, cross, verdict="G0_PASS", invalid_reason=None, run_meta=run_meta)
    except G0Error as exc:
        return build_manifest(reports, cross, verdict="INVALID_RUN", invalid_reason=str(exc), run_meta=run_meta)


def render_qa_md(m: Mapping) -> str:
    lines = [f"# G1 G0 data QA — {m['verdict']} (status {m['status']})", "",
             f"Version `{m['version']}`, manifest SHA-256 `{m['manifest_sha256']}`.",
             f"Calendar {m['calendar']['calendar_start']} .. {m['calendar']['calendar_end']} "
             f"({m['calendar']['calendar_days']} days), as_of {m['calendar']['as_of']}.", ""]
    if m["invalid_reason"]:
        lines += [f"**INVALID_RUN:** {m['invalid_reason']}", ""]
    for s, t in m["totals"].items():
        lines.append(f"- {s}: bars {t['bars']}, missing {t['missing_minutes']}, zero-trade {t['zero_trade_minutes']}, "
                     f"early-close {t['truncated_close_bars']}")
    lines += ["", f"Flagged months (> {m['missing_flag_pct']} % missing): "
              + (", ".join(m["flagged_months"]) or "none"), "",
              "| symbol | month | bars | missing | missing % | zero-trade | units | sha256 |",
              "|---|---|---:|---:|---:|---:|---|---|"]
    for r in m["archives"]:
        lines.append(f"| {r['symbol']} | {r['month']} | {r['bars']} | {r['missing_minutes']} | {r['missing_pct']} | "
                     f"{r['zero_trade_minutes']} | {r['timestamp_units']} | `{r['sha256'][:12]}…` |")
    mism = [c for c in m["cross_symbol"] if c["only_xrp"] or c["only_btc"]]
    lines += ["", "Cross-symbol minute mismatch (from XRP listing): "
              + (", ".join(f"{c['month']} xrp+{c['only_xrp']}/btc+{c['only_btc']}" for c in mism) or "none"),
              "", "No model, no prediction, no metric. PAPER research only.", ""]
    return "\n".join(lines)


def _http_fetch(url: str, attempts: int = 3) -> bytes:
    import urllib.request
    last = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "paper-g0/1.0"})
            return urllib.request.urlopen(req, timeout=120).read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(5 * (i + 1))
    raise last  # type: ignore[misc]


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--commit", default="unknown")
    a = ap.parse_args(list(argv) if argv is not None else None)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    meta = {"code_commit": a.commit, "started_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "source": "data.binance.vision spot monthly klines 1m"}
    m = run_g0(_http_fetch, meta)
    (out / "data_manifest.json").write_text(json.dumps(m, indent=1, sort_keys=True) + "\n")
    (out / "data_qa.md").write_text(render_qa_md(m))
    print("G0_VERDICT", m["verdict"], m["status"], m["manifest_sha256"], m["invalid_reason"] or "")
    return 0 if m["verdict"] == "G0_PASS" else 5


if __name__ == "__main__":
    sys.exit(main())
