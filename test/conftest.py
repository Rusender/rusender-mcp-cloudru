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
    """Stands in for mcp.rusender.ru: records requests and answers with a prepared response."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.response = httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": {"content": []}})

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.response

    @property
    def last_call(self) -> dict:
        return json.loads(self.requests[-1].content)["params"]

    def reply(self, result: dict | None = None, *, status: int = 200, error: dict | None = None):
        body = {"jsonrpc": "2.0", "id": 1}
        body.update({"error": error} if error else {"result": result or {"content": []}})
        self.response = httpx.Response(status, json=body)


@pytest.fixture
def upstream(monkeypatch) -> FakeUpstream:
    fake = FakeUpstream()
    monkeypatch.setattr(utils, "_client", httpx.AsyncClient(transport=httpx.MockTransport(fake.handler)))
    monkeypatch.setenv("API_KEY", "test-key")
    return fake
