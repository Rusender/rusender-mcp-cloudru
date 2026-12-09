"""The FastMCP instance shared by server.py and the generated tools."""

from fastmcp import FastMCP

from instructions import INSTRUCTIONS
from middleware.drop_null_arguments import DropNullArguments
from version import VERSION

mcp = FastMCP(
    name="rusender",
    instructions=INSTRUCTIONS,
    version=VERSION,
    website_url="https://rusender.ru",
    middleware=[DropNullArguments()],
)
