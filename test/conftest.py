import json
from pathlib import Path

import httpx
import pytest
from fastmcp import Client

import server  # noqa: F401  registers the tools and routes
from mcp_instance import mcp
from tools import utils

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def snapshot() -> list[dict]:
    return json.loads((ROOT / "mcp_tools.json").read_text())


@pytest.fixture
async def client():
    async with Client(mcp) as c:
        yield c


class FakeUpstream:
    """Stands in for mcp.rusender.ru: records requests and answers each one with the prepared response."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.reply()

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self._respond(json.loads(request.content)["id"])

    @property
    def last_call(self) -> dict:
        return json.loads(self.requests[-1].content)["params"]

    def reply(self, result: dict | None = None, *, status: int = 200, error: dict | None = None):
        """A JSON-RPC response to the request, with its id."""

        def respond(request_id: int) -> httpx.Response:
            body = {"jsonrpc": "2.0", "id": request_id}
            body.update({"error": error} if error else {"result": result or {"content": []}})
            return httpx.Response(status, json=body)

        self._respond = respond

    def reply_raw(self, body: str, content_type: str, status: int = 200):
        """A raw body; `{id}` in it is replaced with the request id."""
        self._respond = lambda request_id: httpx.Response(
            status, text=body.replace("{id}", str(request_id)), headers={"content-type": content_type}
        )


@pytest.fixture
def upstream(monkeypatch) -> FakeUpstream:
    fake = FakeUpstream()
    monkeypatch.setattr(utils, "_client", httpx.AsyncClient(transport=httpx.MockTransport(fake.handler)))
    monkeypatch.setenv("API_KEY", "test-key")
    return fake
