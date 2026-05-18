"""Lock each tool's output shape to the documented Flow Studio contract.

Every shape function in `models.py` is exercised against a realistic Power
Automate REST response (a fixture under `fixtures/pa_responses/`) and the
output is asserted to contain every field documented in
`skills/flowstudio-power-automate-mcp/references/tool-reference.md`.

If Microsoft adds a field to a PA response, the test still passes (we don't
enforce a closed set). But if our shaper accidentally drops or renames a
documented field, the test fails — preventing the team's existing helpers
from breaking.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from flow_studio_mcp.models import (
    shape_connections_list,
    shape_environments_list,
    shape_flows_list,
    shape_http_schema,
    shape_run_actions,
    shape_run_error,
    shape_runs_list,
    shape_trigger_response,
    shape_trigger_url,
    shape_update_flow_response,
)

FIXTURES = Path(__file__).parent / "fixtures" / "pa_responses"


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text())


# ─────────────────────────────────────────────────────────────── environments


def test_list_live_environments_returns_documented_shape() -> None:
    raw = load("environments_list.json")
    shaped = shape_environments_list(raw)

    assert isinstance(shaped, list), "list_live_environments must return a direct array"
    assert len(shaped) >= 1
    env = shaped[0]
    for key in (
        "id",
        "displayName",
        "sku",
        "location",
        "state",
        "isDefault",
        "isAdmin",
        "isMember",
        "createdTime",
    ):
        assert key in env, f"environment shape missing documented key: {key}"


# ───────────────────────────────────────────────────────────────── connections


def test_list_live_connections_returns_wrapper_with_connections_array() -> None:
    raw = load("connections_list.json")
    shaped = shape_connections_list(raw)

    assert "connections" in shaped and isinstance(shaped["connections"], list)
    assert "totalCount" in shaped
    conn = shaped["connections"][0]
    for key in ("id", "displayName", "connectorName", "createdBy", "statuses", "createdTime"):
        assert key in conn, f"connection shape missing documented key: {key}"
    assert conn["connectorName"] and not conn["connectorName"].startswith("/"), (
        "connectorName should be the bare connector name, not the full apiId path"
    )


# ─────────────────────────────────────────────────────────────────── flows


def test_list_live_flows_returns_wrapper_with_flows_array() -> None:
    raw = load("flows_list.json")
    shaped = shape_flows_list(raw)

    assert set(shaped.keys()) >= {"mode", "flows", "totalCount"}, (
        "list_live_flows must return mode/flows/totalCount wrapper"
    )
    assert isinstance(shaped["flows"], list) and shaped["flows"], "needs at least one flow"
    flow = shaped["flows"][0]
    for key in (
        "id",
        "displayName",
        "state",
        "triggerType",
        "triggerKind",
        "createdTime",
        "lastModifiedTime",
        "owners",
        "definitionAvailable",
    ):
        assert key in flow, f"flow summary shape missing documented key: {key}"


def test_update_live_flow_create_response_has_created_guid() -> None:
    raw = load("flow_create_response.json")
    shaped = shape_update_flow_response(raw, created=True, updated=["definition", "connectionReferences"])
    assert shaped["created"] and isinstance(shaped["created"], str), (
        "On create, `created` must be the new flow GUID (string), not False"
    )
    assert "flowKey" in shaped
    assert shaped["updated"] == ["definition", "connectionReferences"]


def test_update_live_flow_update_response_has_created_false() -> None:
    raw = load("flow_update_response.json")
    shaped = shape_update_flow_response(raw, created=False, updated=["definition"])
    assert shaped["created"] is False, "On update, `created` must be the boolean False"


# ─────────────────────────────────────────────────────────────────── runs


def test_get_live_flow_runs_returns_direct_array_with_documented_fields() -> None:
    raw = load("runs_list.json")
    shaped = shape_runs_list(raw)

    assert isinstance(shaped, list)
    run = shaped[0]
    for key in ("name", "status", "startTime", "endTime", "triggerName", "error"):
        assert key in run, f"run summary shape missing documented key: {key}"
    assert "runName" not in run, (
        "The documented field name is `name`, not `runName` — historical Flow Studio convention"
    )


def test_get_live_flow_run_error_has_failed_actions_outer_to_inner() -> None:
    actions = shape_run_actions(load("run_actions.json"))
    err = shape_run_error("test-run-id", actions)

    assert err["runName"] == "test-run-id"
    assert isinstance(err["failedActions"], list)
    assert isinstance(err["allActions"], list)
    # All failedActions must have status == Failed
    assert all(a["status"] == "Failed" for a in err["failedActions"])
    # Documented invariant: last entry is the deepest / root cause
    if len(err["failedActions"]) >= 2:
        assert err["failedActions"][0]["startTime"] <= err["failedActions"][-1]["startTime"]


def test_get_live_flow_run_action_outputs_returns_array_of_action_details() -> None:
    actions = shape_run_actions(load("run_actions.json"))
    assert isinstance(actions, list) and actions
    action = actions[0]
    for key in ("actionName", "status", "startTime", "endTime", "inputs", "outputs"):
        assert key in action, f"action detail shape missing documented key: {key}"


# ────────────────────────────────────────────────────────────── HTTP triggers


def test_get_live_flow_http_schema_extracts_request_and_response_schemas() -> None:
    raw = load("flow_with_http_trigger.json")
    shaped = shape_http_schema(raw)

    for key in (
        "flowKey",
        "displayName",
        "triggerName",
        "triggerType",
        "triggerKind",
        "requestMethod",
        "relativePath",
        "requestSchema",
        "requestHeaders",
        "responseSchemas",
        "responseSchemaCount",
    ):
        assert key in shaped, f"http schema shape missing documented key: {key}"
    assert shaped["requestSchema"] and "properties" in shaped["requestSchema"]
    assert shaped["responseSchemaCount"] == len(shaped["responseSchemas"])


def test_get_live_flow_trigger_url_response_shape() -> None:
    flow = load("flow_with_http_trigger.json")
    callback = {"value": "https://prod-00.region.logic.azure.com:443/workflows/abc/triggers/manual/paths/invoke?sv=1.0&sig=xyz"}
    shaped = shape_trigger_url(flow, callback)
    for key in ("flowKey", "triggerName", "triggerType", "triggerKind", "triggerMethod", "triggerUrl"):
        assert key in shaped, f"trigger url shape missing documented key: {key}"
    assert shaped["triggerUrl"].startswith("https://")


def test_trigger_live_flow_response_includes_response_status_and_body() -> None:
    flow = load("flow_with_http_trigger.json")
    callback = {"value": "https://prod-00.region.logic.azure.com:443/workflows/abc/triggers/manual/paths/invoke?sv=1.0&sig=xyz"}
    shaped = shape_trigger_response(flow, callback, 200, {"echoed": True})
    for key in (
        "flowKey",
        "triggerName",
        "triggerUrl",
        "requiresAadAuth",
        "authType",
        "responseStatus",
        "responseBody",
    ):
        assert key in shaped, f"trigger response shape missing documented key: {key}"
    assert shaped["responseStatus"] == 200
    assert shaped["responseBody"] == {"echoed": True}
