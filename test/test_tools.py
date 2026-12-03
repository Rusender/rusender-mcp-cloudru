"""The generated tools publish the upstream tool list unchanged."""


def normalize(schema: dict) -> dict:
    """Differences that do not change what a client may send: `$schema`, and `default: null` on optional params."""
    schema = {k: v for k, v in schema.items() if k != "$schema"}
    schema["properties"] = {
        name: {k: v for k, v in prop.items() if not (k == "default" and v is None)}
        for name, prop in (schema.get("properties") or {}).items()
    }
    return schema


async def test_same_tool_names(client, snapshot):
    published = {tool.name for tool in await client.list_tools()}
    assert published == {tool["name"] for tool in snapshot}


async def test_same_schemas_descriptions_and_annotations(client, snapshot):
    published = {tool.name: tool for tool in await client.list_tools()}
    mismatches = []
    for upstream in snapshot:
        tool = published[upstream["name"]]
        hints = {k: v for k, v in upstream["annotations"].items() if k != "title"}
        published_hints = tool.annotations.model_dump(by_alias=True, exclude_none=True, exclude={"title"})
        checks = {
            "description": (tool.description, upstream["description"]),
            "inputSchema": (normalize(tool.input_schema), normalize(upstream["inputSchema"])),
            "annotations": (published_hints, hints),
            "title": (tool.title, upstream["annotations"]["title"]),
        }
        mismatches += [f"{upstream['name']}.{what}" for what, (ours, theirs) in checks.items() if ours != theirs]
    assert mismatches == []
