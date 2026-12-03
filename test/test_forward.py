"""Calls are forwarded to the RuSender MCP server with the user's key, and its errors come back readable."""

import httpx
import pytest
from fastmcp.exceptions import ToolError
from mcp.shared.exceptions import MCPError


async def test_forwards_only_passed_arguments(client, upstream):
    upstream.reply({"content": [{"type": "text", "text": "[]"}], "structuredContent": {"items": []}})

    result = await client.call_tool("public_lists_list", {"limit": 5, "sortDir": "asc"})

    assert upstream.last_call == {"name": "public_lists_list", "arguments": {"limit": 5, "sortDir": "asc"}}
    assert result.structured_content == {"items": []}
    assert result.content[0].text == "[]"


async def test_drops_null_arguments(client, upstream):
    await client.call_tool("public_lists_list", {"limit": None, "q": "news"})

    assert upstream.last_call["arguments"] == {"q": "news"}


async def test_validates_before_forwarding(client, upstream):
    with pytest.raises(ToolError):
        await client.call_tool("public_lists_list", {"sortDir": "sideways"})
    assert upstream.requests == []


async def test_sends_key_from_env(client, upstream):
    await client.call_tool("public_folders_list", {})

    assert upstream.requests[-1].headers["authorization"] == "Bearer test-key"


async def test_without_env_key_uses_authorization_header(upstream, monkeypatch):
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    from mcp_instance import mcp

    monkeypatch.delenv("API_KEY")
    app = mcp.http_app(stateless_http=True)
    async with app.router.lifespan_context(app):
        transport = StreamableHttpTransport(
            "http://test/mcp",
            headers={"Authorization": "Bearer header-key"},
            httpx_client_factory=lambda **kw: httpx.AsyncClient(transport=httpx.ASGITransport(app), **kw),
        )
        async with Client(transport) as c:
            await c.call_tool("public_folders_list", {})

    assert upstream.requests[-1].headers["authorization"] == "Bearer header-key"


async def test_without_any_key_explains_what_to_do(client, upstream, monkeypatch):
    monkeypatch.delenv("API_KEY")

    with pytest.raises((MCPError, ToolError), match="API-ключ"):
        await client.call_tool("public_folders_list", {})
    assert upstream.requests == []


async def test_rejected_key_explains_what_to_do(client, upstream):
    upstream.reply(status=401)

    with pytest.raises((MCPError, ToolError), match="отклонил API-ключ"):
        await client.call_tool("public_folders_list", {})


async def test_upstream_tool_error_comes_back_as_tool_error(client, upstream):
    upstream.reply({"isError": True, "content": [{"type": "text", "text": "Folder 7 not found"}]})

    with pytest.raises(ToolError, match="Folder 7 not found"):
        await client.call_tool("public_folders_delete", {"folderId": 7})


async def test_metrics_count_calls(client, upstream):
    from metrics import API_CALLS

    before = API_CALLS.labels(tool="public_folders_list", status="success")._value.get()
    await client.call_tool("public_folders_list", {})
    assert API_CALLS.labels(tool="public_folders_list", status="success")._value.get() == before + 1
