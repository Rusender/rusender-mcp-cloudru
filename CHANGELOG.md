# Changelog

## Unreleased

- Tool errors from RuSender keep their structured details (code, statusCode, requestId).
- Responses from RuSender are matched by request id; SSE streams with priming events, notifications or
  multi-line data are read correctly; an unreadable response gives a clear error instead of a raw exception.
- Code generation handles parameters without a description, parameters named like the generated code
  (`ctx`, `tool_name`, ...), and aggregate names that are not valid modules or clash with `tools/utils.py`.
- The daily upstream check also compares the server instructions and version.

## 1.0.0

- RuSender MCP server for the Cloud.ru AI Agents catalog: every tool of the RuSender MCP server, forwarded with the user's API key.
