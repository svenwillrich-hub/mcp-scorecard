import argparse
import asyncio
import os
import sys

from mcp import Client, StdioServerParameters

from .report import as_json, as_markdown, as_text
from .rules import check, score

FORMATS = {"text": as_text, "markdown": as_markdown, "json": as_json}


async def fetch(target) -> tuple[str, list[dict]]:
    """Name and tool definitions of a server. Only lists tools, never calls one."""
    async with Client(target, read_timeout_seconds=60) as client:
        tools, cursor = [], None
        while True:
            page = await client.list_tools(cursor=cursor)
            tools += [t.model_dump(mode="json", by_alias=True, exclude_none=True)
                      for t in page.tools]
            cursor = page.next_cursor
            if not cursor:
                break
        return client.server_info.name or "server", tools


def main() -> None:
    p = argparse.ArgumentParser(
        description="Check an MCP server. Example: mcp-scorecard python my_server.py",
        epilog="Options go before the command. A URL is checked over HTTP.")
    p.add_argument("--format", choices=FORMATS, default="text")
    p.add_argument("--min-score", type=int, default=0, help="exit with 1 below this score")
    p.add_argument("command", nargs=argparse.REMAINDER)
    a = p.parse_args()
    if not a.command:
        p.error("name the command that starts the server, or a URL")

    first, *rest = a.command
    target = first if first.startswith(("http://", "https://")) else \
        StdioServerParameters(command=first, args=rest, env=dict(os.environ))
    name, tools = asyncio.run(fetch(target))
    findings = check(tools)
    points = score(tools, findings)
    print(FORMATS[a.format](name, tools, findings, points))
    sys.exit(points < a.min_score)


if __name__ == "__main__":
    main()
