"""Flow CRUD + solution-migration tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from flow_studio_mcp.errors import FlowStudioError, envelope_failure, envelope_success
from flow_studio_mcp.models import (
    shape_flow_detail,
    shape_flows_list,
    shape_update_flow_response,
)
from flow_studio_mcp.server import get_client


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def list_live_flows(environmentName: str, top: int | None = None) -> dict[str, Any]:
        """List Power Automate flows in an environment.

        Returns wrapper object: {mode, flows: [...], totalCount, error}.
        Each flow has: id (plain UUID), displayName, state, triggerType,
        triggerKind, createdTime, lastModifiedTime, owners, definitionAvailable.
        Access via `result["flows"]`.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            raw = await client.list_flows(environmentName, top=top)
            return envelope_success(shape_flows_list(raw))
        except FlowStudioError as err:
            return envelope_failure(err, mode="owner", flows=[], totalCount=0)

    @mcp.tool()
    async def get_live_flow(environmentName: str, flowName: str) -> dict[str, Any]:
        """Fetch a complete flow definition.

        Returns the raw Power Automate flow object with `name`, `properties`,
        `properties.displayName`, `properties.state`,
        `properties.definition` (triggers, actions, parameters), and
        `properties.connectionReferences`. The `error` key is appended.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            raw = await client.get_flow(environmentName, flowName)
            return envelope_success(shape_flow_detail(raw))
        except FlowStudioError as err:
            return envelope_failure(err)

    @mcp.tool()
    async def update_live_flow(
        environmentName: str,
        definition: dict[str, Any],
        description: str,
        flowName: str | None = None,
        displayName: str | None = None,
        connectionReferences: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create or update a Power Automate flow.

        Create mode: omit `flowName` — `displayName` and `definition` required.
        Update mode: provide `flowName` — PATCHes the existing flow.

        Response includes: `created` (new flow GUID on create, `false` on
        update), `flowKey` (envId.flowId), `updated` list, `displayName`,
        `state`, `definition`. The `error` key is always present —
        check `result["error"] is None` for success.

        ⚠️ `description` is always required (both create and update).
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            if flowName:
                raw = await client.update_flow(
                    environmentName,
                    flowName,
                    definition=definition,
                    connection_references=connectionReferences,
                    description=description,
                    display_name=displayName,
                )
                shaped = shape_update_flow_response(
                    raw, created=False, updated=_compute_updated(displayName, connectionReferences)
                )
            else:
                if not displayName:
                    raise FlowStudioError(
                        "InvalidArgument",
                        "displayName is required when creating a new flow (omit flowName).",
                    )
                raw = await client.create_flow(
                    environmentName,
                    display_name=displayName,
                    definition=definition,
                    connection_references=connectionReferences,
                    description=description,
                )
                shaped = shape_update_flow_response(
                    raw, created=True, updated=["definition", "connectionReferences"]
                )
            return envelope_success(shaped)
        except FlowStudioError as err:
            return envelope_failure(err, created=False, updated=[])

    @mcp.tool()
    async def add_live_flow_to_solution(
        environmentName: str, flowName: str, solutionId: str
    ) -> dict[str, Any]:
        """Migrate a non-solution flow into a Dataverse solution.

        Returns an error if the flow is already part of a solution.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            await client.add_to_solution(environmentName, flowName, solutionId)
            return envelope_success({"added": True, "solutionId": solutionId})
        except FlowStudioError as err:
            return envelope_failure(err, added=False)


def _compute_updated(
    display_name: str | None, connection_references: dict[str, Any] | None
) -> list[str]:
    updated = ["definition", "description"]
    if connection_references is not None:
        updated.append("connectionReferences")
    if display_name is not None:
        updated.append("displayName")
    return updated
