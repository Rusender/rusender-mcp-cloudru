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


async def test_upstream_tool_error_keeps_its_details(client, upstream):
    details = {"ok": False, "statusCode": 404, "code": "FOLDER_NOT_FOUND", "requestId": "r-1"}
    upstream.reply(
        {"isError": True, "content": [{"type": "text", "text": "Folder 7 not found"}], "structuredContent": details}
    )

    result = await client.call_tool("public_folders_delete", {"folderId": 7}, raise_on_error=False)

    assert result.is_error
    assert result.content[0].text == "Folder 7 not found"
    assert result.structured_content == details


SSE = "text/event-stream"
RESULT = '{"jsonrpc":"2.0","id":{id},"result":{"content":[{"type":"text","text":"ok"}]}}'


@pytest.mark.parametrize(
    ("body", "content_type"),
    [
        pytest.param(f"data: {RESULT}\n\n", SSE, id="single event"),
        pytest.param(f"id: 0\ndata:\n\ndata: {RESULT}\n\n", SSE, id="priming event"),
        pytest.param(
            f'data: {{"jsonrpc":"2.0","method":"notifications/message","params":{{}}}}\n\ndata: {RESULT}\n\n',
            SSE,
            id="notification first",
        ),
        pytest.param(
            'data: {"jsonrpc":"2.0","id":{id},\ndata: "result":{"content":[{"type":"text","text":"ok"}]}}\n\n',
            SSE,
            id="multi-line data",
        ),
        pytest.param(f"data: {RESULT}\n\n", "Text/Event-Stream; charset=utf-8", id="content type case"),
        pytest.param(RESULT, "application/json", id="plain json"),
    ],
)
async def test_reads_the_response_to_our_request(client, upstream, body, content_type):
    upstream.reply_raw(body, content_type)

    result = await client.call_tool("public_folders_list", {})

    assert result.content[0].text == "ok"


@pytest.mark.parametrize(
    ("body", "content_type"),
    [
        pytest.param("<html>checking your browser</html>", "text/html", id="html page"),
        pytest.param('data: {"jsonrpc":"2.0","method":"notifications/message","params":{}}\n\n', SSE, id="no response"),
        pytest.param('{"jsonrpc":"2.0","id":999999,"result":{"content":[]}}', "application/json", id="other id"),
    ],
)
async def test_unreadable_response_is_explained(client, upstream, body, content_type):
    upstream.reply_raw(body, content_type)

    with pytest.raises((MCPError, ToolError), match="не удалось разобрать"):
        await client.call_tool("public_folders_list", {})


async def test_metrics_count_calls(client, upstream):
    from metrics import API_CALLS

    before = API_CALLS.labels(tool="public_folders_list", status="success")._value.get()
    await client.call_tool("public_folders_list", {})
    assert API_CALLS.labels(tool="public_folders_list", status="success")._value.get() == before + 1
