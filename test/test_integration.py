"""Checks against the live RuSender MCP server. Skipped unless RUSENDER_API_KEY (a key with every scope) is set."""

import json
import os
from pathlib import Path

import pytest
from dotenv import find_dotenv, load_dotenv

from instructions import INSTRUCTIONS, UPSTREAM_VERSION
from scripts.codegen import fetch_upstream

load_dotenv(find_dotenv(usecwd=True))

ROOT = Path(__file__).resolve().parent.parent
API_KEY = os.getenv("RUSENDER_API_KEY", "")
REGENERATE = "The RuSender MCP server changed: run scripts/codegen.py and add a CHANGELOG entry"

pytestmark = pytest.mark.skipif(not API_KEY, reason="RUSENDER_API_KEY is not set")


@pytest.fixture
async def live():
    return await fetch_upstream(os.getenv("RUSENDER_MCP_URL", "https://mcp.rusender.ru/mcp"), API_KEY)


async def test_generated_tools_match_live_server(live):
    snapshot = json.loads((ROOT / "mcp_tools.json").read_text())

    assert sorted(live["tools"], key=lambda t: t["name"]) == snapshot, REGENERATE


async def test_instructions_and_version_match_live_server(live):
    assert live["instructions"] == INSTRUCTIONS, REGENERATE
    assert live["serverInfo"].get("version") == UPSTREAM_VERSION, REGENERATE
