"""HTTP-trigger inspection & invocation tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from flow_studio_mcp.errors import FlowStudioError, envelope_failure, envelope_success
from flow_studio_mcp.models import (
    _first_named_trigger,
    shape_http_schema,
    shape_trigger_response,
    shape_trigger_url,
)
from flow_studio_mcp.server import get_client


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def get_live_flow_http_schema(
        environmentName: str, flowName: str
    ) -> dict[str, Any]:
        """Inspect the JSON request schema and response schemas of an HTTP-triggered flow.

        Returns: flowKey, displayName, triggerName, triggerType, triggerKind,
        requestMethod, relativePath, requestSchema (the JSON the trigger
        expects as POST body), requestHeaders, responseSchemas (array of
        JSON schemas defined on Response action(s)), responseSchemaCount.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            raw = await client.get_flow(environmentName, flowName)
            return envelope_success(shape_http_schema(raw))
        except FlowStudioError as err:
            return envelope_failure(err)

    @mcp.tool()
    async def get_live_flow_trigger_url(
        environmentName: str, flowName: str
    ) -> dict[str, Any]:
        """Get the current signed callback URL for an HTTP-triggered flow.

        Returns: flowKey, triggerName, triggerType, triggerKind,
        triggerMethod, triggerUrl.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            flow = await client.get_flow(environmentName, flowName)
            trigger_name, _ = _first_named_trigger(
                flow.get("properties", {}).get("definition", {})
            )
            if not trigger_name:
                raise FlowStudioError(
                    "NoTrigger", "Flow has no trigger defined."
                )
            callback = await client.list_callback_url(
                environmentName, flowName, trigger_name=trigger_name
            )
            return envelope_success(shape_trigger_url(flow, callback))
        except FlowStudioError as err:
            return envelope_failure(err)

    @mcp.tool()
    async def trigger_live_flow(
        environmentName: str,
        flowName: str,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """POST to an HTTP-triggered flow's callback URL.

        AAD-authenticated triggers are handled automatically (bearer token
        injected from the signed-in user's credential).

        ⚠️ Only works for `Request` (HTTP) triggers. Returns an error for
        Recurrence and other trigger types.

        Returns: flowKey, triggerName, triggerUrl, requiresAadAuth, authType,
        responseStatus, responseBody.
        """
        client = await get_client()
        try:
            await client.ensure_region_for(environmentName)
            flow = await client.get_flow(environmentName, flowName)
            trigger_name, trigger = _first_named_trigger(
                flow.get("properties", {}).get("definition", {})
            )
            if not trigger or trigger.get("type") != "Request":
                raise FlowStudioError(
                    "UnsupportedTriggerType",
                    "only HTTP Request triggers can be invoked via this tool",
                )
            callback = await client.list_callback_url(
                environmentName, flowName, trigger_name=trigger_name or "manual"
            )
            url = callback.get("value") or callback.get("url")
            if not url:
                raise FlowStudioError(
                    "MissingCallbackUrl",
                    "listCallbackUrl response did not include a URL.",
                )
            status, response_body = await client.post_to_callback(url, body=body or {})
            return envelope_success(
                shape_trigger_response(flow, callback, status, response_body)
            )
        except FlowStudioError as err:
            return envelope_failure(err)
