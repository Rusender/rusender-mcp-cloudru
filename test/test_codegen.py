"""The generator turns upstream schemas into tools that publish the same schema and forward the same arguments."""

import subprocess
import sys
from typing import Annotated, Any, Literal

import pytest
import yaml
from fastmcp import Client, Context, FastMCP
from pydantic import Field, WithJsonSchema

from scripts.codegen import ROOT, aggregate_of, render_module, render_tool
from version import VERSION


async def build(tool: dict) -> tuple[Client, list]:
    """Executes the generated code against a fresh server with `forward` replaced by a recorder."""
    calls = []

    async def forward(ctx, tool_name, /, **arguments):  # same signature as tools.utils.forward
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


async def test_parameter_without_description_or_constraints():
    mcp, calls = await build(tool_with({"q": {"type": "string"}}))

    async with Client(mcp) as client:
        [tool] = await client.list_tools()
        await client.call_tool("public_test_do", {"q": "x"})

    assert tool.input_schema["properties"]["q"]["type"] == "string"
    assert calls == [("public_test_do", {"q": "x"})]


async def test_parameters_named_like_the_generated_code_keep_their_names():
    names = ["ctx", "tool_name", "forward", "mcp", "Field"]
    mcp, calls = await build(tool_with({name: {"type": "string", "description": name} for name in names}))
    arguments = {name: f"value of {name}" for name in names}

    async with Client(mcp) as client:
        [tool] = await client.list_tools()
        await client.call_tool("public_test_do", arguments)

    assert set(tool.input_schema["properties"]) == set(names)
    assert calls == [("public_test_do", arguments)]


def test_parameters_mapping_to_one_python_name_are_rejected():
    with pytest.raises(ValueError, match="same Python name"):
        render_tool(tool_with({"a-b": {"type": "string"}, "a_b": {"type": "string"}}), "test")


@pytest.mark.parametrize(
    ("route", "module"),
    [
        ("/api/v1/public/utils/x", "utils_api"),
        ("/api/v1/public/class", "class_api"),
        ("/api/v1/public/2fa/codes", "api_2fa"),
        ("/api/v1/public/sending-keys/:id", "sending_keys"),
    ],
)
def test_aggregate_module_name_is_valid_and_never_hand_written(route, module):
    assert aggregate_of({"name": "x", "_meta": {"routePath": route}}) == module


@pytest.mark.parametrize(
    "properties",
    [
        pytest.param({"q": {"type": "string"}}, id="plain types only"),
        pytest.param({"q": {"type": "string", "description": "Any query."}}, id="Field, 'Any' in text"),
        pytest.param({"o": {"type": "object", "properties": {}}}, id="exact schema"),
    ],
)
def test_generated_module_imports_only_what_it_uses(properties):
    module = render_module("test", [tool_with(properties)])

    lint = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--select", "F", "--stdin-filename", "tools/test.py", "-"],
        input=module,
        check=False,
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert lint.returncode == 0, lint.stdout


def test_catalog_card_has_the_project_version():
    catalog = yaml.safe_load((ROOT / "mcp-server-catalog.yaml").read_text())

    assert catalog["versions"] == [VERSION], "Version changed in pyproject.toml: run scripts/codegen.py --from-snapshot"
