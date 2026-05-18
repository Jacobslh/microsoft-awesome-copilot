"""Connection-discovery tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from flow_studio_mcp.errors import FlowStudioError, envelope_failure, envelope_success
from flow_studio_mcp.models import shape_connections_list
from flow_studio_mcp.server import get_client


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def list_live_connections(environmentName: str) -> dict[str, Any]:
        """List all connections in a Power Platform environment.

        Returns a wrapper object: {connections: [...], totalCount, error}.
        Each connection has: id, displayName, connectorName, createdBy,
        statuses, createdTime. The `id` value is used as `connectionName` in
        flow `connectionReferences`. The `connectorName` maps to apiId as
        `/providers/Microsoft.PowerApps/apis/{connectorName}`.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            raw = await client.list_connections(environmentName)
            return envelope_success(shape_connections_list(raw))
        except FlowStudioError as err:
            return envelope_failure(err, connections=[], totalCount=0)
