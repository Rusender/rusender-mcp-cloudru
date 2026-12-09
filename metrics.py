"""Prometheus metrics of the server, exposed on /metrics."""

from prometheus_client import Counter, Histogram

API_CALLS = Counter(
    "rusender_mcp_tool_calls_total",
    "Tool calls forwarded to RuSender, by result.",
    ["tool", "status"],
)

API_LATENCY = Histogram(
    "rusender_mcp_tool_call_seconds",
    "Duration of tool calls forwarded to RuSender.",
    ["tool"],
)
