"""Run-history, error-breakdown, and run-control tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from flow_studio_mcp.errors import FlowStudioError, envelope_failure, envelope_success
from flow_studio_mcp.models import shape_run_actions, shape_run_error, shape_runs_list
from flow_studio_mcp.server import get_client


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def get_live_flow_runs(
        environmentName: str, flowName: str, top: int = 30
    ) -> list[dict[str, Any]] | dict[str, Any]:
        """List recent run history for a flow (newest first).

        Returns a direct array. Each run has: name (use as `runName` in other
        tools), status (Succeeded|Failed|Running|Cancelled), startTime,
        endTime, triggerName, error.

        `top` defaults to 30 and auto-paginates. Use top=300 for 24-hour
        coverage on flows running every 5 minutes.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            raw = await client.list_flow_runs(environmentName, flowName, top=top)
            return shape_runs_list(raw)
        except FlowStudioError as err:
            return envelope_failure(err)

    @mcp.tool()
    async def get_live_flow_run_error(
        environmentName: str, flowName: str, runName: str
    ) -> dict[str, Any]:
        """Get a structured per-action failure breakdown for a failed run.

        Returns: {runName, failedActions, allActions, error}.
        `failedActions` is ordered outer-to-inner — the LAST entry is the
        root cause. Use `failedActions[-1]["actionName"]` as the starting
        point for diagnosis.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            raw = await client.get_flow_run_actions(environmentName, flowName, runName)
            actions = shape_run_actions(raw)
            return envelope_success(shape_run_error(runName, actions))
        except FlowStudioError as err:
            return envelope_failure(err, runName=runName, failedActions=[], allActions=[])

    @mcp.tool()
    async def get_live_flow_run_action_outputs(
        environmentName: str,
        flowName: str,
        runName: str,
        actionName: str | None = None,
    ) -> list[dict[str, Any]] | dict[str, Any]:
        """Inspect inputs/outputs of an action in a run.

        Returns an array of action detail objects. Each has: actionName,
        status, startTime, endTime, error, inputs, outputs.

        `actionName` is OPTIONAL: omit to return ALL actions in the run;
        provide it to return a single-element array for that action only.

        ⚠️ Outputs can be 50MB+ for bulk-data actions — the underlying client
        uses a 120s timeout.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            raw = await client.get_flow_run_actions(environmentName, flowName, runName)
            actions = shape_run_actions(raw)
            if actionName:
                actions = [a for a in actions if a.get("actionName") == actionName]
            return actions
        except FlowStudioError as err:
            return envelope_failure(err)

    @mcp.tool()
    async def resubmit_live_flow_run(
        environmentName: str,
        flowName: str,
        runName: str,
        triggerName: str = "manual",
    ) -> dict[str, Any]:
        """Re-run a failed or cancelled run using its original trigger payload."""
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            raw = await client.resubmit_flow_run(
                environmentName, flowName, runName, trigger_name=triggerName
            )
            return envelope_success(
                {
                    "flowKey": flowName,
                    "resubmitted": True,
                    "runName": raw.get("name") or raw.get("runName") or runName,
                    "triggerName": triggerName,
                }
            )
        except FlowStudioError as err:
            return envelope_failure(err, resubmitted=False, runName=runName)

    @mcp.tool()
    async def cancel_live_flow_run(
        environmentName: str, flowName: str, runName: str
    ) -> dict[str, Any]:
        """Cancel a currently running flow execution.

        ⚠️ Do NOT cancel a run showing `Running` because it is waiting for an
        adaptive card response. That status is normal — the flow is paused
        waiting for a human to respond in Teams.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            await client.cancel_flow_run(environmentName, flowName, runName)
            return envelope_success({"cancelled": True, "runName": runName})
        except FlowStudioError as err:
            return envelope_failure(err, cancelled=False, runName=runName)
