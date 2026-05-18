"""FastMCP server factory.

The client is created lazily on the first tool call so module-import side
effects (token cache loading, network) don't run at server-spawn time —
that matters for tests and for the MCPB installer that just imports the
package to discover tools.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from flow_studio_mcp.client import PowerAutomateClient

_CLIENT: PowerAutomateClient | None = None


def set_client(client: PowerAutomateClient | None) -> None:
    """Test hook — inject a pre-built client (e.g. with a mocked transport)."""
    global _CLIENT
    _CLIENT = client


async def get_client() -> PowerAutomateClient:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = PowerAutomateClient()
    return _CLIENT


def build_server() -> FastMCP:
    """Construct the FastMCP server with all 14 tools registered."""
    mcp = FastMCP(
        name="flow-studio-mcp",
        instructions=(
            "In-house Microsoft Power Automate MCP. Drop-in replacement for the "
            "Flow Studio hosted MCP. 14 Live Tools wrap the Power Automate REST API; "
            "all tool names and response shapes match those documented in "
            "`flowstudio-power-automate-mcp/references/tool-reference.md`."
        ),
    )
    # Late import to avoid circular import on tool modules importing get_client.
    from flow_studio_mcp.tools import register_all

    register_all(mcp)
    return mcp


__all__: list[str] = ["Any", "FastMCP", "build_server", "get_client", "set_client"]
