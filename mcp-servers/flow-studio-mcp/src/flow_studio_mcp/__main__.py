"""Entry point: `python -m flow_studio_mcp` starts the stdio MCP server."""

from __future__ import annotations

from flow_studio_mcp.server import build_server


def main() -> None:
    mcp = build_server()
    mcp.run()


if __name__ == "__main__":
    main()
