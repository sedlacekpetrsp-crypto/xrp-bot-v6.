"""Hunter V2 retire (#100/#108, owner 2026-12-10): archive page, read-only history, dashboard removal
after the account is flat, explicit ARCHIVED in monitoring, isolation of other workers, rollback. PAPER only.
"""
import ast
import copy
import json
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

try:
    import httpx  # noqa: F401
    import liquidity_local as ll
except ModuleNotFoundError:  # offline env: stub httpx only for this import, never leak it
    sys.modules["httpx"] = types.ModuleType("httpx")
    try:
        import liquidity_local as ll
    finally:
        del sys.modules["httpx"]

ROOT = Path(__file__).parent
NOW = 1_765_400_000_000
LONG = dict(candle=NOW - 1000, signal="LONG", stop=1.98, reason="test", data_status="available")
TRADES = [dict(id="a", side="LONG", entry_price=2.0, exit_price=2.1, pnl=10.0, fees=1.0, reason="TAKE PROFIT",
               closed_at="2026-12-01T00:00:00+00:00"),
          dict(id="b", side="SHORT", entry_price=2.0, exit_price=2.05, pnl=-6.0, fees=1.0,
               reason="<script>alert(1)</script>", closed_at="2026-12-02T00:00:00+00:00")]


def test_archive_payload_totals(monkeypatch):
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", True)
    st = dict(balance=9603.09, count=54, wins=14, position=None, previous_epoch=dict(count=22))
    a = ll.archive_payload(TRADES, st)
    assert a["status"] == "archived" and a["trades_total"] == 2 and a["wins_total"] == 1
    assert a["net_pnl_total"] == pytest.approx(4.0) and a["fees_total"] == pytest.approx(2.0)
    assert a["current_epoch"]["count"] == 54 and a["previous_epoch"] == dict(count=22)
    json.dumps(a)  # serialisable for the JSON route


def test_archive_html_escapes_and_lists_all(monkeypatch):
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", True)
    page = ll.archive_html(ll.archive_payload(TRADES, dict(position=None)))
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;" in page
    assert page.count("<tr><td>") == 2 and "žádná otevřená pozice" in page


class _Conn:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.log.append(sql)
        rows = [(t,) for t in TRADES] if "liquidity_v2_trades" in sql else [(dict(count=54, position=None),)]
        return types.SimpleNamespace(fetchall=lambda: rows, fetchone=lambda: rows[0])


def test_read_archive_is_read_only(monkeypatch):
    log = []
    monkeypatch.setattr(ll, "connect", lambda url: _Conn(log))
    a = ll.read_archive("postgres://x")
    assert a["trades_total"] == 2
    assert log[0] == "SET TRANSACTION READ ONLY"
    for sql in log[1:]:
        assert sql.lstrip().upper().startswith("SELECT"), sql
        assert not any(w in sql.upper() for w in ("INSERT", "UPDATE", "DELETE", "TRUNCATE", "DROP", "FOR UPDATE"))


def test_rollback_flag_false_resumes_entries_without_reset(monkeypatch):
    s = ll.initial(); s["activated_at"] = NOW - 600000
    s.update(balance=9603.09, count=54, wins=14, trades=[dict(id="old", pnl=-1.0)])
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", True)
    s = ll.advance(s, dict(price=2.0, time=NOW), LONG, NOW)
    assert s["position"] is None
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", False)  # rollback
    later = NOW + 60000
    s2 = ll.advance(copy.deepcopy(s), dict(price=2.0, time=later), dict(LONG, candle=later - 1000), later)
    assert s2["position"] is not None
    assert (s2["balance"], s2["count"], s2["wins"], s2["trades"]) == (9603.09, 54, 14, [dict(id="old", pnl=-1.0)])
    monkeypatch.setattr(ll, "runtime", dict(state=s2, quote=dict(price=2.0, time=later)))
    assert ll.snapshot()["status"] == "active"


def test_other_workers_still_open_entries(monkeypatch):
    pytest.importorskip("httpx")
    import lh_whale as lh
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", True)
    s = lh.initial(); s["activated_at"] = 1
    out = lh.advance(s, dict(price=100, time=300010), dict(candle=300000, signal="LONG", stop=98), 300010)
    assert out["position"], "LH-WHALE must be unaffected by the Hunter V2 archive flag"


def test_combined_health_reports_archived():
    src = (ROOT / "app_v8_fly.py").read_text(encoding="utf-8")
    assert '"archived_bots": ["LIQUIDITY_V2"] if liquidity_status.get("archived") else []' in src


def _hunter_js():
    tree = ast.parse((ROOT / "app_v8_fly.py").read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "liquidity_hunter_js":
            return n.value.value
    raise AssertionError("liquidity_hunter_js not found")


HARNESS = r"""
const els={};function el(id){return els[id]||(els[id]={id,innerHTML:'',textContent:'',style:{},children:[{appendChild(){}},{appendChild(){}}],
 closest(){return card},insertAdjacentHTML(p,h){els.lhv2ArchiveNote={html:h}},scrollIntoView(){}})}
const card={style:{display:''},insertAdjacentHTML(p,h){els.lhv2ArchiveNote={html:h}}};
let calls=0;const arg=JSON.parse(process.argv[process.argv.length-1]);const seq=Array.isArray(arg)?arg:[arg,arg];const states=[];
global.window=globalThis;
global.document={getElementById:id=>(id==='lhv2ArchiveNote'?(els.lhv2ArchiveNote||null):el(id)),
 createElement:()=>({style:{}})};
global.fetch=async()=>{const p=seq[Math.min(calls,seq.length-1)];calls++;return {ok:true,json:async()=>p}};
global.f=(x,n)=>String(x);global.historyEscape=x=>String(x);global.renderTradeHistory=()=>'';
(async()=>{%JS%
for(let i=0;i<seq.length;i++){await refreshLiquidityHunterV2();
 states.push({display:card.style.display,retired:!!globalThis.lhv2Retired,pos:(els.lhv2Position||{}).innerHTML||'',health:(els.lhv2Health||{}).innerHTML||''});}
console.log(JSON.stringify({display:card.style.display,note:!!els.lhv2ArchiveNote,calls,
 retired:!!globalThis.lhv2Retired,states}));})();
"""


def _run_js(payload):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not available")
    code = HARNESS.replace("%JS%", _hunter_js())
    out = subprocess.run([node, "-e", code, json.dumps(payload)], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_dashboard_removes_card_when_archived_and_flat():
    r = _run_js(dict(archived=True, flat_confirmed=True, positions={}, trades=[], running=True))
    assert (r["display"], r["note"], r["calls"], r["retired"]) == ("none", True, 1, True)  # 2nd refresh no poll


def test_dashboard_keeps_card_while_position_open():
    pos = {"XRPUSDT": dict(symbol="XRPUSDT", side="LONG")}
    r = _run_js(dict(archived=True, positions=pos, trades=[], running=True))
    assert r["display"] == "" and r["note"] is False and r["calls"] == 2 and r["retired"] is False


def test_dashboard_unchanged_when_not_archived():
    r = _run_js(dict(archived=False, positions={}, trades=[], running=True))
    assert r["display"] == "" and r["note"] is False and r["calls"] == 2


def test_dashboard_sequence_unknown_open_then_confirmed_flat():
    """Dot #108: archive + unknown/empty state keeps the card and polling; open position visible;
    only a confirmed fresh flat hides the card."""
    unknown = dict(archived=True, flat_confirmed=False, status_available=False, positions={}, trades=[], running=True)
    legacy = dict(archived=True, positions={}, trades=[], running=True)  # field missing => not flat
    opened = dict(archived=True, flat_confirmed=False, positions={"XRPUSDT": dict(symbol="XRPUSDT", side="LONG")},
                  trades=[], running=True)
    flat = dict(archived=True, flat_confirmed=True, positions={}, trades=[], running=True)
    r = _run_js([unknown, legacy, opened, flat, flat])
    st = r["states"]
    assert [x["display"] for x in st[:3]] == ["", "", ""] and not any(x["retired"] for x in st[:3])
    assert "OBCHOD OTEVŘEN" in st[2]["pos"]
    assert st[3]["display"] == "none" and st[3]["retired"] is True
    assert r["calls"] == 4  # after the confirmed flat, polling stops


def _snap(monkeypatch, state, age_ms):
    monkeypatch.setattr(ll, "ENTRIES_ARCHIVED", True)
    import datetime as dt
    if state is not None:
        ts = dt.datetime.now(dt.timezone.utc) - dt.timedelta(milliseconds=age_ms)
        state = dict(state, last_cycle_at=ts.isoformat())
    monkeypatch.setattr(ll, "runtime", dict(state=state, quote=None))
    return ll.snapshot()


BASE = dict(balance=9603.09, count=54, wins=14, trades=[])


def test_flat_confirmed_requires_loaded_fresh_explicit_flat(monkeypatch):
    assert _snap(monkeypatch, None, 0)["flat_confirmed"] is False                      # not loaded yet
    assert _snap(monkeypatch, dict(BASE, position=None), 120000)["flat_confirmed"] is False  # stale
    assert _snap(monkeypatch, dict(BASE, position=dict(symbol="XRPUSDT", side="LONG", qty=1,
                 entry_price=2.0, stop=1.9, target=2.2)), 1000)["flat_confirmed"] is False  # open
    assert _snap(monkeypatch, dict(BASE, position=None), 1000)["flat_confirmed"] is True     # fresh flat
