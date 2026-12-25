"""Read-only archive navigation; this test never contacts a service or DB."""
import ast
import asyncio
from pathlib import Path


SOURCE = Path(__file__).with_name("app_v8_fly.py")


def test_archive_page_lists_only_retired_strategies():
    module = ast.parse(SOURCE.read_text(encoding="utf-8"))
    route = next(n for n in module.body if isinstance(n, ast.AsyncFunctionDef)
                 and n.name == "paper_strategy_archive")
    route.decorator_list = []
    ns = {"HTMLResponse": lambda content, headers: (content, headers)}
    exec(compile(ast.Module(body=[route], type_ignores=[]), str(SOURCE), "exec"), ns)
    html, headers = asyncio.run(ns["paper_strategy_archive"]())
    assert html.count("<li>") == 10
    for url in ("/fly/status", "/fast/status", "/leadlag/status", "/tv/status",
                "/whale/status", "/bestof/status", "/liquidity-v2/archive",
                "/elite-paper/status", "/news-paper/status"):
        assert f'href="{url}"' in html
    assert all(f"<strong>{name}</strong>" in html for name in ("ELITE V18", "ELITE V56", "NEWS LONG"))
    assert 'href="/"' in html
    assert "archive/paper-portfolio-20261225" in html
    assert headers["Cache-Control"] == "no-store"


def test_dashboard_archive_link_and_hunter_flat_guard():
    source = SOURCE.read_text(encoding="utf-8")
    assert 'Archiv vyřazených strategií</a>' in source
    assert 'lhv2ArchiveNote" hidden' in source
    assert "d.archived&&d.flat_confirmed===true&&!open0" in source
    assert "window.lhv2Retired=true; return;" in source
