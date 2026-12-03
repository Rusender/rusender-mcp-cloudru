"""The generator turns upstream schemas into tools that publish the same schema and forward the same arguments."""

from typing import Annotated, Any, Literal

from fastmcp import Client, Context, FastMCP
from pydantic import Field, WithJsonSchema

from scripts.codegen import aggregate_of, render_tool


async def build(tool: dict) -> tuple[Client, list]:
    """Executes the generated code against a fresh server with `forward` replaced by a recorder."""
    calls = []

    async def forward(ctx, tool_name, **arguments):
        calls.append((tool_name, {k: v for k, v in arguments.items() if v is not None}))
        return {}

    mcp = FastMCP("test")
    namespace = {
        "mcp": mcp,
        "forward": forward,
        "ToolResult": dict,
        "Context": Context,
        "Annotated": Annotated,
        "Any": Any,
        "Literal": Literal,
        "Field": Field,
        "WithJsonSchema": WithJsonSchema,
    }
    exec(render_tool(tool, "test"), namespace)  # noqa: S102  the generated code is what is under test
    return mcp, calls


def tool_with(properties: dict, required: list | None = None) -> dict:
    schema = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        schema["required"] = required
    return {"name": "public_test_do", "description": "d", "inputSchema": schema, "annotations": {"title": "Do"}}


async def test_keyword_named_parameter_keeps_its_name():
    mcp, calls = await build(tool_with({"from": {"type": "string", "description": "Sender."}}))

    async with Client(mcp) as client:
        [tool] = await client.list_tools()
        await client.call_tool("public_test_do", {"from": "a@b.c"})

    assert tool.input_schema["properties"]["from"]["description"] == "Sender."
    assert calls == [("public_test_do", {"from": "a@b.c"})]


async def test_one_value_enum_stays_enum():
    prop = {"type": "string", "enum": ["emailProvider"], "description": "Field."}
    mcp, _ = await build(tool_with({"field": prop}, ["field"]))

    async with Client(mcp) as client:
        [tool] = await client.list_tools()

    assert tool.input_schema["properties"]["field"] == prop


def test_aggregate_skips_route_prefix_and_parameters():
    assert aggregate_of({"name": "x", "_meta": {"routePath": "/api/v1/public/campaign-topics/:topicId"}}) == (
        "campaign_topics"
    )
    assert aggregate_of({"name": "x", "_meta": {"routePath": "/api/v2/public/templates"}}) == "templates"
    assert aggregate_of({"name": "public_lists_list"}) == "lists"
