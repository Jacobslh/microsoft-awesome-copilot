"""Environment-discovery tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from flow_studio_mcp.errors import FlowStudioError, envelope_failure
from flow_studio_mcp.models import shape_environments_list
from flow_studio_mcp.server import get_client


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def list_live_environments() -> list[dict[str, Any]] | dict[str, Any]:
        """List all Power Platform environments visible to the signed-in user.

        Returns a direct array of environment objects with fields: id,
        displayName, sku, location, state, isDefault, isAdmin, isMember,
        createdTime. Use the `id` value as `environmentName` in other tools.
        """
        client = await get_client()
        try:
            raw = await client.list_environments()
            envs = shape_environments_list(raw)
            # Eagerly cache region routing for subsequent per-env calls.
            client.regions.populate_from_environments(raw.get("value", []))
            return envs
        except FlowStudioError as err:
            return envelope_failure(err)
