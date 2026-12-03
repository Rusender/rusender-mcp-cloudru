"""The FastMCP instance shared by server.py and the generated tools."""

from fastmcp import FastMCP

from instructions import INSTRUCTIONS, SERVER_VERSION
from middleware.drop_null_arguments import DropNullArguments

mcp = FastMCP(
    name="rusender",
    instructions=INSTRUCTIONS,
    version=SERVER_VERSION,
    website_url="https://rusender.ru",
    middleware=[DropNullArguments()],
)
