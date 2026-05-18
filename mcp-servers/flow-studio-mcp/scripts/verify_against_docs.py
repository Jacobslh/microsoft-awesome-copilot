#!/usr/bin/env python3
"""Diff this server's tools/list output against the documented Flow Studio
Live Tool set.

Exit 0 if parity is perfect, exit 1 with a diff otherwise. Use as a CI gate.

    uv run python scripts/verify_against_docs.py
"""

from __future__ import annotations

import asyncio
import sys

DOCUMENTED_LIVE_TOOLS: set[str] = {
    "list_live_environments",
    "list_live_connections",
    "list_live_flows",
    "get_live_flow",
    "get_live_flow_http_schema",
    "get_live_flow_trigger_url",
    "trigger_live_flow",
    "update_live_flow",
    "add_live_flow_to_solution",
    "get_live_flow_runs",
    "get_live_flow_run_error",
    "get_live_flow_run_action_outputs",
    "resubmit_live_flow_run",
    "cancel_live_flow_run",
}


async def main() -> int:
    from flow_studio_mcp.server import build_server

    mcp = build_server()
    tools = await mcp.list_tools()
    registered = {t.name for t in tools}

    missing = DOCUMENTED_LIVE_TOOLS - registered
    extra = registered - DOCUMENTED_LIVE_TOOLS

    if not missing and not extra:
        print(f"✓ Tool parity OK — all {len(DOCUMENTED_LIVE_TOOLS)} documented Live Tools registered.")
        return 0

    if missing:
        print("✗ Missing tools (documented in Flow Studio, not registered here):")
        for name in sorted(missing):
            print(f"    {name}")
    if extra:
        print("✗ Extra tools (registered here, not in documented Flow Studio set):")
        for name in sorted(extra):
            print(f"    {name}")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
