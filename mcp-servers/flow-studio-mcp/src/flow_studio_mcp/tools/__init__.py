"""Tool registration. Imported by `server.build_server()`."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from flow_studio_mcp.tools import connections, environments, flows, runs, triggers


def register_all(mcp: FastMCP) -> None:
    environments.register(mcp)
    connections.register(mcp)
    flows.register(mcp)
    runs.register(mcp)
    triggers.register(mcp)
