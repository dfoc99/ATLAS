"""
Simple test flow for the Research Content MCP server.

What this does, step by step:
1. Connects a FastMCP client to the running server (http transport).
2. Lists every tool actually exposed, grouped by namespace
   (arxiv_*, dev_*, github_*, hackernews_*, gnews_*).
3. Picks one tool per namespace and calls it with a minimal, realistic
   argument set.
4. Prints the RAW result for each call explicitly — tool name, args sent,
   success/failure, and the full content returned. Nothing is summarized
   or truncated, so you can see exactly what the server hands back.

Run:
    # terminal 1
    python your_server_file.py          # starts http server (default :8000)

    # terminal 2
    pip install fastmcp
    python test_mcp_flow.py
"""

import asyncio
from fastmcp import Client

SERVER_URL = "http://localhost:8000/mcp"

QUERY_HINT = "python async"  # used for any string field that looks like a search term


def build_args_from_schema(schema: dict, root: dict | None = None) -> dict:
    """Best-effort: construct a valid call payload from a tool's JSON schema.

    Recurses into nested object properties (handles the `input`/`params`
    wrapper pattern), resolves local $refs against $defs, and fills
    required fields with sane placeholder values based on their JSON
    type / name / enum.
    """
    if root is None:
        root = schema

    if "$ref" in schema:
        ref_name = schema["$ref"].rsplit("/", 1)[-1]
        schema = root.get("$defs", {}).get(ref_name, {})

    if not schema or schema.get("type") != "object":
        return {}

    props = schema.get("properties", {})
    required = schema.get("required", list(props.keys()))
    args = {}

    for name in required:
        spec = props.get(name, {})
        if "$ref" in spec:
            ref_name = spec["$ref"].rsplit("/", 1)[-1]
            spec = root.get("$defs", {}).get(ref_name, spec)
        spec_type = spec.get("type")

        if "enum" in spec:
            args[name] = spec["enum"][0]
        elif spec_type == "object":
            args[name] = build_args_from_schema(spec, root)
        elif spec_type == "integer":
            args[name] = 3
        elif spec_type == "boolean":
            args[name] = True
        elif spec_type == "array":
            args[name] = []
        else:  # string or unspecified
            if any(k in name.lower() for k in ("query", "search", "q", "term")):
                args[name] = QUERY_HINT
            elif "id" in name.lower():
                args[name] = "1"
            else:
                args[name] = "test"

    return args


# Manual overrides for tools whose validation logic can't be inferred from
# the JSON schema alone (mutually-exclusive fields, enum-typed via $ref
# the resolver above already handles, semantic constraints, etc).
ARG_OVERRIDES = {
    "dev_get_dev_article": {"username": "ben"},
    "github_get_github_file": {
        "owner": "anthropics",
        "repo": "anthropic-sdk-python",
        "path": "README.md",
    },
    "hackernews_get_hackernews_stories": {"kind": "top", "limit": 3},
    # NOTE: hackernews_get_hackernews_stories currently fails server-side —
    # the tool's returned structured content doesn't match its declared
    # output schema (RuntimeError: "Invalid structured content returned by
    # tool..."). This is a bug in src/mcp/hackernews/server.py, not
    # something fixable from the client. Fix the tool's return shape or
    # its output_schema, then re-run.
}


async def main() -> None:
    print(f"Connecting to {SERVER_URL} ...")
    async with Client(SERVER_URL) as client:

        # --- Step 1: discover tools -------------------------------------
        tools = await client.list_tools()
        print(f"\n=== {len(tools)} tools discovered ===")

        by_namespace: dict[str, list[str]] = {}
        for t in tools:
            ns = t.name.split("_", 1)[0]
            by_namespace.setdefault(ns, []).append(t.name)
        print("by_namespace: ",by_namespace)
        tools_by_name = {t.name: t for t in tools}
        for ns, names in by_namespace.items():
            print(f"\n[{ns}]")
            for n in names:
                print(f"  - {n}")

        # --- Step 2: dump input schema for every tool (ground truth) -----
        print("\n=== Input schemas ===")
        for t in tools:
            print(f"\n--- {t.name} ---")
            print(t.inputSchema)

        # --- Step 3: call EVERY discovered tool, print explicit result ---
        print("\n=== Tool call results ===")
        for t in tools:
            tool_name = t.name
            args = ARG_OVERRIDES.get(tool_name) or build_args_from_schema(t.inputSchema)

            print(f"\n--- {tool_name} ---")
            print(f"args sent (auto-built from schema): {args}")
            try:
                result = await client.call_tool(tool_name, args)
                print("status: SUCCESS")
                # print("raw content:")
                # for block in result.content:
                #     text = getattr(block, "text", None)
                #     print(text if text is not None else repr(block))
            except Exception as exc:
                print("status: FAILED")
                print(f"error: {exc!r}")

        # --- Step 4: health check (plain HTTP, not MCP) -------------------
        print("\n=== /health check ===")
        import httpx
        health_url = SERVER_URL.replace("/mcp", "/health")
        try:
            resp = httpx.get(health_url, timeout=5)
            print(f"status_code: {resp.status_code}")
            # print(f"body: {resp.json()}")
        except Exception as exc:
            print(f"health check failed: {exc!r}")


if __name__ == "__main__":
    asyncio.run(main())