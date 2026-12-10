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
const els={};function el(id){return els[id]||(els[id]={id,innerHTML:'',textContent:'',style:{},children:[{appendChild(){}}],
 closest(){return card},insertAdjacentHTML(p,h){els.lhv2ArchiveNote={html:h}},scrollIntoView(){}})}
const card={style:{display:''},insertAdjacentHTML(p,h){els.lhv2ArchiveNote={html:h}}};
let calls=0;const payload=JSON.parse(process.argv[process.argv.length-1]);
global.window=globalThis;
global.document={getElementById:id=>(id==='lhv2ArchiveNote'?(els.lhv2ArchiveNote||null):el(id)),
 createElement:()=>({style:{}})};
global.fetch=async()=>{calls++;return {ok:true,json:async()=>payload}};
global.f=(x,n)=>String(x);global.historyEscape=x=>String(x);global.renderTradeHistory=()=>'';
(async()=>{%JS%
await refreshLiquidityHunterV2();await refreshLiquidityHunterV2();
console.log(JSON.stringify({display:card.style.display,note:!!els.lhv2ArchiveNote,calls,
 retired:!!globalThis.lhv2Retired}));})();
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
    r = _run_js(dict(archived=True, positions={}, trades=[], running=True))
    assert r == dict(display="none", note=True, calls=1, retired=True)  # second refresh does not poll


def test_dashboard_keeps_card_while_position_open():
    pos = {"XRPUSDT": dict(symbol="XRPUSDT", side="LONG")}
    r = _run_js(dict(archived=True, positions=pos, trades=[], running=True))
    assert r["display"] == "" and r["note"] is False and r["calls"] == 2 and r["retired"] is False


def test_dashboard_unchanged_when_not_archived():
    r = _run_js(dict(archived=False, positions={}, trades=[], running=True))
    assert r["display"] == "" and r["note"] is False and r["calls"] == 2
