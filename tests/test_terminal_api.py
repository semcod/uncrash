"""Tests for REST and MCP terminal plan/restore endpoints (ticket-071)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pytest
from uncrash.api import create_fastapi_app, create_mcp_server
from uncrash.conversations import Conversation
from uncrash.store import Store


def _make_store(tmp_path: Path):
    store = Store(tmp_path / "store", "test-origin")
    config = {"origin": "test-origin", "profiles": []}
    return store, config


def _sample_plan(cwd: Path, *, last: str = "restart"):
    conv = Conversation(
        provider="codex",
        id="01a2b468-769b-7371-9278-87165da91d73",
        cwd=str(cwd),
        last_activity=1798450904.0,
        binding="inferred",
    )
    return {
        "schema": "uncrash.conversation-plan/v1",
        "basis": {"last": last, "snapshot": "snap-1", "since": "2026-12-28T09:23:00+00:00", "until": "2026-12-28T09:43:00+00:00"},
        "providers": ["agy", "claude", "cline", "codex", "opencode"],
        "conversations": [conv],
        "truncated": 0,
        "skipped_open": ["66e2f0d8-1830-49fe-82f0-6d37cde4f4b6"],
        "unrestored": [{"provider": "codex", "cwd": str(cwd), "count": 2}],
    }


def test_rest_terminal_plan_and_restore(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import uncrash.conversations as conversations

    store, config = _make_store(tmp_path)
    calls = []

    def fake_select(st, *, providers, last, snapshot, grace, include_open, limit):
        calls.append(("select", providers, last, snapshot, grace, include_open, limit))
        return _sample_plan(tmp_path, last=last)

    def fake_launch(convs, open_as="tab", *, dry_run=False):
        calls.append(("launch", len(convs), open_as, dry_run))
        return {"status": "planned" if dry_run else "launched", "dry_run": dry_run, "commands": [{"provider": c.provider, "id": c.id} for c in convs]}

    monkeypatch.setattr(conversations, "select_conversations", fake_select)
    monkeypatch.setattr(conversations, "launch", fake_launch)

    client = TestClient(create_fastapi_app(store=store, config=config))

    plan_res = client.get("/api/v1/terminal/plan?last=1h&providers=codex,agy&open_as=window&limit=10")
    assert plan_res.status_code == 200
    body = plan_res.json()
    assert body["schema"] == "uncrash.conversation-plan/v1"
    assert body["open_as"] == "window"
    assert body["launch"]["status"] == "planned"
    assert body["launch"]["dry_run"] is True
    assert len(body["conversations"]) == 1
    assert body["conversations"][0]["resume_command"] == "codex resume 01a2b468-769b-7371-9278-87165da91d73"
    assert body["unrestored"][0]["count"] == 2
    assert calls[0] == ("select", ("codex", "agy"), "1h", None, "15m", False, 10)
    assert calls[1] == ("launch", 1, "window", True)

    restore_dry = client.post("/api/v1/terminal/restore", json={"last": "restart", "dry_run": True})
    assert restore_dry.status_code == 200
    assert restore_dry.json()["launch"]["status"] == "planned"

    restore_live = client.post("/api/v1/terminal/restore", json={"last": "restart", "open_as": "tab", "dry_run": False})
    assert restore_live.status_code == 200
    assert restore_live.json()["launch"]["status"] == "launched"
    assert restore_live.json()["launch"]["dry_run"] is False
    assert calls[-1] == ("launch", 1, "tab", False)


def test_rest_terminal_validation_rejects_bad_inputs(tmp_path):
    from fastapi.testclient import TestClient

    store, config = _make_store(tmp_path)
    client = TestClient(create_fastapi_app(store=store, config=config))

    assert client.get("/api/v1/terminal/plan?open_as=invalid").status_code == 400
    assert client.get("/api/v1/terminal/plan?limit=0").status_code == 400
    assert client.get("/api/v1/terminal/plan?providers=unknown").status_code == 400
    assert client.get("/api/v1/terminal/plan?last=bogus").status_code == 400
    assert client.post("/api/v1/terminal/restore", json={"dry_run": "yes"}).status_code == 422
    assert client.post("/api/v1/terminal/restore", json={"include_open": 1}).status_code == 422


def test_mcp_terminal_plan_and_restore(tmp_path, monkeypatch):
    import uncrash.conversations as conversations

    store, config = _make_store(tmp_path)
    calls = []

    def fake_select(st, *, providers, last, snapshot, grace, include_open, limit):
        calls.append(("select", providers, last, include_open, limit))
        return _sample_plan(tmp_path, last=last)

    def fake_launch(convs, open_as="tab", *, dry_run=False):
        calls.append(("launch", open_as, dry_run))
        return {"status": "planned" if dry_run else "launched", "dry_run": dry_run, "commands": []}

    monkeypatch.setattr(conversations, "select_conversations", fake_select)
    monkeypatch.setattr(conversations, "launch", fake_launch)

    server = create_mcp_server(store=store, config=config)

    async def run():
        tools = {t.name for t in await server.list_tools()}
        assert "uncrash_terminal_plan" in tools
        assert "uncrash_terminal_restore" in tools

        plan_raw = await server.call_tool("uncrash_terminal_plan", {"providers": "codex", "last": "2h"})
        plan = json.loads(plan_raw.content[0].text)
        assert plan["schema"] == "uncrash.conversation-plan/v1"
        assert plan["launch"]["dry_run"] is True

        rest_raw = await server.call_tool("uncrash_terminal_restore", {"last": "restart", "dry_run": False})
        rest = json.loads(rest_raw.content[0].text)
        assert rest["launch"]["status"] == "launched"

    asyncio.run(run())
    assert calls[0] == ("select", ("codex",), "2h", False, 40)
    assert calls[1] == ("launch", "tab", True)
    assert calls[2] == ("select", ("all",), "restart", False, 40)
    assert calls[3] == ("launch", "tab", False)
