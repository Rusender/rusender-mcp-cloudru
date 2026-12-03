"""Forwarding of tool calls to the RuSender MCP server.

Every generated tool calls `forward()`. It is the only place that talks to the upstream server,
so tracing, metrics, auth and error mapping for all tools live here.
"""

from __future__ import annotations

import itertools
import json
import logging
import os
import time
from typing import Any

import httpx
from fastmcp import Context
from fastmcp.server.dependencies import get_http_headers
from fastmcp.tools import ToolResult
from mcp.shared.exceptions import MCPError
from mcp.types import INTERNAL_ERROR, INVALID_REQUEST, ContentBlock
from opentelemetry import trace
from pydantic import TypeAdapter

from metrics import API_CALLS, API_LATENCY

__all__ = ["ToolResult", "forward", "resolve_api_key", "upstream_url"]

DEFAULT_UPSTREAM_URL = "https://mcp.rusender.ru/mcp"
# Protocol version for calls to the RuSender server: the newest one its MCP SDK supports.
PROTOCOL_VERSION = "2025-11-25"

tracer = trace.get_tracer(__name__)
logger = logging.getLogger("rusender_mcp")
_request_ids = itertools.count(1)
_client: httpx.AsyncClient | None = None
_content_blocks = TypeAdapter(list[ContentBlock])

API_KEY_HINT = (
    "Проверьте API-ключ RuSender: он должен быть действующим и иметь доступ к этому действию. "
    "Ключ создаётся в личном кабинете RuSender."
)


def upstream_url() -> str:
    return os.getenv("RUSENDER_MCP_URL", DEFAULT_UPSTREAM_URL)


def _timeout() -> float:
    return float(os.getenv("TIMEOUT", "60"))


def _http_client() -> httpx.AsyncClient:
    # One pooled client for the process: keeps TLS connections to the upstream alive between calls.
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=_timeout())
    return _client


async def close_http_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def resolve_api_key() -> str:
    """API key of the user: the API_KEY env var first, then the Authorization header of the request.

    The env var wins because a gateway in front of the container may put its own token into Authorization.
    """
    key = os.getenv("API_KEY", "").strip()
    if key:
        return key

    header = get_http_headers(include={"authorization"}).get("authorization", "").strip()
    if header.lower().startswith("bearer "):
        header = header[7:].strip()
    if header:
        return header

    raise MCPError(INVALID_REQUEST, f"Не задан API-ключ RuSender. {API_KEY_HINT}")


async def forward(ctx: Context | None, tool_name: str, /, **arguments: Any) -> ToolResult:
    """Calls `tool_name` on the RuSender MCP server with the arguments the client actually passed.

    `ctx` and `tool_name` are positional-only, so tool parameters may use the same names.
    """
    args = {name: value for name, value in arguments.items() if value is not None}

    with tracer.start_as_current_span(tool_name) as span:
        span.set_attribute("mcp.tool", tool_name)
        span.set_attribute("mcp.arguments", ",".join(sorted(args)))
        started = time.perf_counter()
        status = "error"
        try:
            result = await _call_upstream(tool_name, args)
            status = "tool_error" if result.get("isError") else "success"
            span.set_attribute("success", status == "success")
            return _to_tool_result(result)
        finally:
            elapsed = time.perf_counter() - started
            logger.info("tool=%s status=%s duration_ms=%.0f", tool_name, status, elapsed * 1000)
            API_CALLS.labels(tool=tool_name, status=status).inc()
            API_LATENCY.labels(tool=tool_name).observe(elapsed)


async def _call_upstream(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    request_id = next(_request_ids)
    payload = {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": args},
    }
    headers = {
        "Authorization": f"Bearer {resolve_api_key()}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
    }

    try:
        response = await _http_client().post(upstream_url(), json=payload, headers=headers)
    except httpx.TimeoutException as e:
        raise MCPError(INTERNAL_ERROR, "RuSender не ответил вовремя. Повторите запрос через минуту.") from e
    except httpx.HTTPError as e:
        raise MCPError(INTERNAL_ERROR, f"Не удалось связаться с RuSender: {e}. Повторите запрос позже.") from e

    if response.status_code in (401, 403):
        raise MCPError(INVALID_REQUEST, f"RuSender отклонил API-ключ. {API_KEY_HINT}")
    if response.status_code == 429:
        raise MCPError(INTERNAL_ERROR, "Превышен лимит запросов к RuSender. Подождите минуту и повторите.")
    if response.status_code >= 400:
        raise MCPError(
            INTERNAL_ERROR,
            f"RuSender вернул ошибку {response.status_code}. Повторите запрос позже.",
        )

    message = _find_response(response, request_id)
    if "error" in message:
        error = message["error"] or {}
        raise MCPError(error.get("code", INTERNAL_ERROR), error.get("message", ""))
    return message["result"]


UNREADABLE_RESPONSE = "RuSender вернул ответ, который не удалось разобрать. Повторите запрос позже."


def _find_response(response: httpx.Response, request_id: int) -> dict[str, Any]:
    """The JSON-RPC response to our request: from a plain JSON body or from an SSE stream.

    An SSE stream may carry a priming event and notifications before the response, so the response is picked by id.
    """
    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    try:
        if content_type == "text/event-stream":
            messages = _sse_messages(response.text)
        else:
            body = response.json()
            messages = body if isinstance(body, list) else [body]
    except ValueError as e:
        raise MCPError(INTERNAL_ERROR, UNREADABLE_RESPONSE) from e

    for message in messages:
        if (
            isinstance(message, dict)
            and message.get("id") == request_id
            and (isinstance(message.get("result"), dict) or "error" in message)
        ):
            return message
    raise MCPError(INTERNAL_ERROR, UNREADABLE_RESPONSE)


def _sse_messages(text: str) -> list[Any]:
    """JSON payloads of the SSE events: `data:` lines of one event are joined, events without data are skipped."""
    messages: list[Any] = []
    data: list[str] = []
    for line in [*text.splitlines(), ""]:
        if not line:
            payload = "\n".join(data).strip()
            if payload:
                messages.append(json.loads(payload))
            data = []
        elif line.startswith("data:"):
            value = line[5:]
            data.append(value.removeprefix(" "))
    return messages


def _to_tool_result(result: dict[str, Any]) -> ToolResult:
    # A tool-level error (validation, not found, ...) stays a tool result with RuSender's structured details
    # (code, statusCode, requestId), so the model can read it and retry.
    return ToolResult(
        content=_content_blocks.validate_python(result.get("content") or []),
        structured_content=result.get("structuredContent"),
        meta=result.get("_meta"),
        is_error=bool(result.get("isError")),
    )
