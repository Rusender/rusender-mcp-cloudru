"""RuSender MCP server for the Cloud.ru AI Agents catalog.

Exposes the RuSender tools over Streamable HTTP and forwards every call to the RuSender MCP server
with the user's API key.
"""

import logging
import os

from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv())

from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

import tools  # noqa: F401  registers the tools
from mcp_instance import mcp
from tracing import init_tracing

init_tracing()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))


@mcp.custom_route("/health", methods=["GET"])
async def health(_: Request) -> Response:
    return JSONResponse({"status": "ok"})


@mcp.custom_route("/metrics", methods=["GET"])
async def metrics(_: Request) -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def main() -> None:
    print(f"RuSender MCP server: http://{HOST}:{PORT}/mcp", flush=True)
    mcp.run(transport="streamable-http", host=HOST, port=PORT, stateless_http=True)


if __name__ == "__main__":
    main()
