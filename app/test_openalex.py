"""Simple smoke test for the OpenAlex MCP search tool."""

import argparse
import asyncio

from src.mcp.openalex.server import search_works


async def test_openalex(query: str) -> None:
    result = await search_works(query=query, per_page=1)

    assert "count" in result
    assert len(result["results"]) == 1

    print("Results: ",result)
    print(f"Results: {result['count']}")
    print(f"First result: {result['results'][0]['title']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", default="machine learning")
    args = parser.parse_args()
    asyncio.run(test_openalex(args.query))


if __name__ == "__main__":
    main()