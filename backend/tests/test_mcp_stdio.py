from typing import Any

import pytest
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, auth, mcp_server, tokens
from folianto.config import Settings, get_settings


async def test_stdio_needs_a_token() -> None:
    with pytest.raises(SystemExit, match="FOLIANTO_MCP_TOKEN"):
        await mcp_server.run_stdio(Settings())


async def test_stdio_checks_the_token_on_every_call(
    db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    new = await tokens.create_token(db, user, "cli", ["documents:read"], None)
    await db.commit()
    seen: dict[str, Any] = {}

    async def fake_run(self: MCPServer) -> None:
        source = mcp_server.principal_source.get()
        seen["user"] = (await source(db)).user.username
        await tokens.revoke_token(db, user, new.token.id)
        with pytest.raises(ToolError, match="rejected"):
            await source(db)

    monkeypatch.setattr(MCPServer, "run_stdio_async", fake_run)
    settings = Settings(database_url=get_settings().database_url, mcp_token=new.secret)
    await mcp_server.run_stdio(settings)
    assert seen == {"user": "anna"}


async def test_stdio_refuses_a_bad_token(db: AsyncSession) -> None:
    settings = Settings(database_url=get_settings().database_url, mcp_token="fol_wrong")
    with pytest.raises(ToolError, match="rejected"):
        await mcp_server.run_stdio(settings)


async def test_stdio_needs_read_scope(db: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    user = await accounts.create_user(db, "anna", "password1")
    new = await tokens.create_token(db, user, "cli", ["documents:read"], None)
    await db.commit()
    monkeypatch.setattr(auth.Principal, "allows", lambda self, scope: False)
    settings = Settings(database_url=get_settings().database_url, mcp_token=new.secret)
    with pytest.raises(ToolError, match="lacks"):
        await mcp_server.run_stdio(settings)
