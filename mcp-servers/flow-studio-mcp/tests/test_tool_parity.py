"""Lock the tool set to exactly the 14 documented Flow Studio Live Tools.

If anyone adds, removes, or renames a tool, this test fails — preventing
silent drift from the documented contract in
`skills/flowstudio-power-automate-mcp/SKILL.md`.
"""

from __future__ import annotations

import pytest

from flow_studio_mcp.server import build_server

EXPECTED_TOOLS: set[str] = {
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


@pytest.mark.asyncio
async def test_registered_tools_match_documented_flow_studio_set() -> None:
    mcp = build_server()
    tools = await mcp.list_tools()
    registered = {t.name for t in tools}

    missing = EXPECTED_TOOLS - registered
    extra = registered - EXPECTED_TOOLS
    assert not missing, f"Missing documented tools: {sorted(missing)}"
    assert not extra, f"Unexpected extra tools (not in Flow Studio Live set): {sorted(extra)}"
    assert len(registered) == 14, f"Expected exactly 14 tools, got {len(registered)}"


@pytest.mark.asyncio
async def test_each_tool_has_a_description() -> None:
    mcp = build_server()
    tools = await mcp.list_tools()
    missing_desc = [t.name for t in tools if not (t.description and t.description.strip())]
    assert not missing_desc, f"Tools missing description (LLM-visible): {missing_desc}"


@pytest.mark.asyncio
async def test_environment_required_flags_match_bootstrap_doc() -> None:
    """MCP-BOOTSTRAP.md lists which tools do NOT require environmentName."""
    no_env_required = {"list_live_environments"}

    mcp = build_server()
    tools = await mcp.list_tools()
    for tool in tools:
        params = (tool.inputSchema or {}).get("properties", {})
        required = set((tool.inputSchema or {}).get("required", []))
        if tool.name in no_env_required:
            assert "environmentName" not in required, (
                f"{tool.name} should not require environmentName"
            )
        elif "environmentName" in params:
            assert "environmentName" in required, (
                f"{tool.name} declares environmentName but doesn't require it"
            )
