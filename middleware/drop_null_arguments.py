"""Drops null arguments before validation.

Some LLM clients send `null` for an optional parameter instead of omitting it. The RuSender API treats both
the same way, so the proxy does too, instead of failing on a non-nullable parameter type.
"""

from fastmcp.server.middleware import Middleware, MiddlewareContext


class DropNullArguments(Middleware):
    async def on_call_tool(self, context: MiddlewareContext, call_next):
        arguments = context.message.arguments
        if arguments:
            context.message.arguments = {name: value for name, value in arguments.items() if value is not None}
        return await call_next(context)
