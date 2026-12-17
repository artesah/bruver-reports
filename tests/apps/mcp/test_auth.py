from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from daily_reports.apps.mcp.auth import DbTokenVerifier
from daily_reports.apps.mcp.server import app
from daily_reports.domain.models import McpToken
from daily_reports.domain.services import tokens


async def issue(session, expires_in=timedelta(days=1)):
    row, plaintext = await tokens.issue(session, "claude", datetime.now(UTC) + expires_in)
    await session.commit()
    return row, plaintext


async def test_valid_token(session):
    row, plaintext = await issue(session)
    result = await DbTokenVerifier().verify_token(plaintext)
    assert result.client_id == "claude"
    assert result.expires_at == int(row.expires_at.timestamp())
    await session.refresh(row)
    assert row.last_used_at is not None


async def test_invalid_tokens(session):
    _, expired = await issue(session, timedelta(seconds=-1))
    row, revoked = await issue(session)
    await tokens.revoke(session, row.id, datetime.now(UTC))
    await session.commit()
    verifier = DbTokenVerifier()
    assert await verifier.verify_token(expired) is None
    assert await verifier.verify_token(revoked) is None
    assert await verifier.verify_token("unknown") is None
    assert await session.scalar(select(McpToken.last_used_at).limit(1)) is None


def rpc(method, id=1):
    return {"jsonrpc": "2.0", "id": id, "method": method, "params": {}}


HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


async def test_http_requires_token(session):
    _, plaintext = await issue(session)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as http:
            denied = await http.post("/mcp", json=rpc("tools/list"), headers=HEADERS)
            assert denied.status_code == 401

            init = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "t", "version": "1"},
                },
            }
            headers = {**HEADERS, "Authorization": f"Bearer {plaintext}"}
            ok = await http.post("/mcp", json=init, headers=headers)
            assert ok.status_code == 200
            listed = await http.post("/mcp", json=rpc("tools/list", 2), headers=headers)
            assert listed.status_code == 200
            assert listed.text.count('"name":"get_') == 4
