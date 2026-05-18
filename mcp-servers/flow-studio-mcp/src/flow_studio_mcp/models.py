"""Response shaping: PA REST API JSON → Flow Studio documented envelope.

Each ``shape_*`` function takes a raw Power Automate REST response and emits
the exact dict shape documented in
``skills/flowstudio-power-automate-mcp/references/tool-reference.md``.

Keeping these as plain dict-transforming functions (not Pydantic models)
makes it cheap to add new fields when Microsoft extends the PA API, and the
shape lock is enforced by ``tests/test_response_shapes.py``.
"""

from __future__ import annotations

from typing import Any

# ─────────────────────────────────────────────────────────────── environments


def shape_environment(env: dict[str, Any]) -> dict[str, Any]:
    """Single environment object per docs."""
    props = env.get("properties", {})
    return {
        "id": env.get("name") or env.get("id"),
        "displayName": props.get("displayName"),
        "sku": (props.get("environmentSku") or props.get("sku")),
        "location": props.get("location"),
        "state": props.get("states", {}).get("management", {}).get("id")
        if isinstance(props.get("states"), dict)
        else props.get("state"),
        "isDefault": bool(props.get("isDefault", False)),
        "isAdmin": bool(props.get("permissions", {}).get("isAdmin", False))
        if isinstance(props.get("permissions"), dict)
        else False,
        "isMember": bool(props.get("permissions", {}).get("isMember", False))
        if isinstance(props.get("permissions"), dict)
        else True,
        "createdTime": props.get("createdTime"),
    }


def shape_environments_list(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """`list_live_environments` returns a direct array."""
    items = raw.get("value", []) if isinstance(raw, dict) else (raw or [])
    return [shape_environment(e) for e in items]


# ───────────────────────────────────────────────────────────────── connections


def shape_connection(conn: dict[str, Any]) -> dict[str, Any]:
    props = conn.get("properties", {})
    statuses = props.get("statuses", [])
    return {
        "id": conn.get("name") or conn.get("id"),
        "displayName": props.get("displayName"),
        "connectorName": _connector_name_from_api_id(props.get("apiId", "")),
        "createdBy": (props.get("createdBy") or {}).get("displayName"),
        "statuses": [{"status": s.get("status")} for s in statuses] if statuses else [],
        "createdTime": props.get("createdTime"),
    }


def shape_connections_list(raw: dict[str, Any]) -> dict[str, Any]:
    items = raw.get("value", []) if isinstance(raw, dict) else (raw or [])
    shaped = [shape_connection(c) for c in items]
    return {"connections": shaped, "totalCount": len(shaped)}


def _connector_name_from_api_id(api_id: str) -> str:
    """`/providers/Microsoft.PowerApps/apis/shared_office365` → `shared_office365`."""
    if not api_id:
        return ""
    return api_id.rsplit("/", 1)[-1]


# ─────────────────────────────────────────────────────────────────────── flows


def shape_flow_summary(flow: dict[str, Any]) -> dict[str, Any]:
    props = flow.get("properties", {})
    trigger = _first_trigger(props.get("definition", {}))
    return {
        "id": flow.get("name") or flow.get("id"),
        "displayName": props.get("displayName"),
        "state": props.get("state"),
        "triggerType": trigger.get("type") if trigger else None,
        "triggerKind": trigger.get("kind") if trigger else None,
        "createdTime": props.get("createdTime"),
        "lastModifiedTime": props.get("lastModifiedTime"),
        "owners": _owners_from_flow(props),
        "definitionAvailable": "definition" in props,
    }


def shape_flows_list(raw: dict[str, Any], mode: str = "owner") -> dict[str, Any]:
    items = raw.get("value", []) if isinstance(raw, dict) else (raw or [])
    shaped = [shape_flow_summary(f) for f in items]
    return {
        "mode": mode,
        "flows": shaped,
        "totalCount": len(shaped),
    }


def shape_flow_detail(flow: dict[str, Any]) -> dict[str, Any]:
    """`get_live_flow` returns the raw PA flow object verbatim."""
    return flow


def shape_update_flow_response(
    raw: dict[str, Any], *, created: bool, updated: list[str]
) -> dict[str, Any]:
    props = raw.get("properties", {})
    flow_id = raw.get("name") or raw.get("id") or ""
    env_id = _env_id_from_flow_id(raw)
    return {
        "created": flow_id if created else False,
        "flowKey": f"{env_id}.{flow_id}" if env_id else flow_id,
        "updated": updated,
        "displayName": props.get("displayName"),
        "state": props.get("state"),
        "definition": props.get("definition"),
    }


def _env_id_from_flow_id(flow: dict[str, Any]) -> str | None:
    # `id` typically looks like:
    # /providers/Microsoft.ProcessSimple/environments/{envId}/flows/{flowId}
    full = flow.get("id") or ""
    parts = full.split("/")
    if "environments" in parts:
        idx = parts.index("environments")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    return None


# ─────────────────────────────────────────────────────────────────────── runs


def shape_run_summary(run: dict[str, Any]) -> dict[str, Any]:
    props = run.get("properties", {})
    error = props.get("error")
    return {
        "name": run.get("name") or run.get("id"),
        "status": props.get("status"),
        "startTime": props.get("startTime"),
        "endTime": props.get("endTime"),
        "triggerName": (props.get("trigger") or {}).get("name"),
        "error": error if error else None,
    }


def shape_runs_list(raw: dict[str, Any]) -> list[dict[str, Any]]:
    items = raw.get("value", []) if isinstance(raw, dict) else (raw or [])
    return [shape_run_summary(r) for r in items]


def shape_run_actions(raw: dict[str, Any]) -> list[dict[str, Any]]:
    items = raw.get("value", []) if isinstance(raw, dict) else (raw or [])
    out: list[dict[str, Any]] = []
    for a in items:
        props = a.get("properties", {})
        out.append(
            {
                "actionName": a.get("name") or a.get("id"),
                "status": props.get("status"),
                "startTime": props.get("startTime"),
                "endTime": props.get("endTime"),
                "code": props.get("code"),
                "error": props.get("error"),
                "inputs": props.get("inputs"),
                "outputs": props.get("outputs"),
            }
        )
    return out


def shape_run_error(run_name: str, actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Build the `get_live_flow_run_error` response from a list of actions.

    `failedActions` is ordered outer-to-inner (last = root cause) by walking
    actions in start-time order and filtering to status == 'Failed'.
    """
    failed = [
        {
            "actionName": a["actionName"],
            "status": a["status"],
            "code": a.get("code"),
            "error": a.get("error"),
            "startTime": a.get("startTime"),
            "endTime": a.get("endTime"),
        }
        for a in sorted(actions, key=lambda x: x.get("startTime") or "")
        if a.get("status") == "Failed"
    ]
    all_actions = [
        {"actionName": a["actionName"], "status": a["status"]} for a in actions
    ]
    return {
        "runName": run_name,
        "failedActions": failed,
        "allActions": all_actions,
    }


# ──────────────────────────────────────────────────────────── HTTP triggers


def shape_http_schema(flow: dict[str, Any]) -> dict[str, Any]:
    """Derive `get_live_flow_http_schema` from a flow definition."""
    props = flow.get("properties", {})
    definition = props.get("definition", {})
    trigger_name, trigger = _first_named_trigger(definition)
    inputs = (trigger or {}).get("inputs", {})
    schema = inputs.get("schema") or {}
    relative = inputs.get("relativePath")
    method = inputs.get("method", "POST")
    headers = inputs.get("headers", {})

    # Locate any Response actions to extract response schemas.
    response_schemas: list[dict[str, Any]] = []
    for _, action in (definition.get("actions") or {}).items():
        if action.get("type") == "Response":
            rs = (action.get("inputs") or {}).get("schema")
            if rs:
                response_schemas.append(rs)

    return {
        "flowKey": flow.get("name") or flow.get("id"),
        "displayName": props.get("displayName"),
        "triggerName": trigger_name,
        "triggerType": (trigger or {}).get("type"),
        "triggerKind": (trigger or {}).get("kind"),
        "requestMethod": method,
        "relativePath": relative,
        "requestSchema": schema,
        "requestHeaders": headers,
        "responseSchemas": response_schemas,
        "responseSchemaCount": len(response_schemas),
    }


def shape_trigger_url(
    flow: dict[str, Any], callback: dict[str, Any]
) -> dict[str, Any]:
    props = flow.get("properties", {})
    trigger_name, trigger = _first_named_trigger(props.get("definition", {}))
    return {
        "flowKey": flow.get("name") or flow.get("id"),
        "triggerName": trigger_name,
        "triggerType": (trigger or {}).get("type"),
        "triggerKind": (trigger or {}).get("kind"),
        "triggerMethod": callback.get("method") or "POST",
        "triggerUrl": callback.get("value") or callback.get("url"),
    }


def shape_trigger_response(
    flow: dict[str, Any],
    callback: dict[str, Any],
    response_status: int,
    response_body: Any,
) -> dict[str, Any]:
    props = flow.get("properties", {})
    trigger_name, trigger = _first_named_trigger(props.get("definition", {}))
    return {
        "flowKey": flow.get("name") or flow.get("id"),
        "triggerName": trigger_name,
        "triggerUrl": callback.get("value") or callback.get("url"),
        "requiresAadAuth": _trigger_requires_aad(trigger or {}),
        "authType": _trigger_auth_type(trigger or {}),
        "responseStatus": response_status,
        "responseBody": response_body,
    }


# ──────────────────────────────────────────────────────────────────── helpers


def _first_trigger(definition: dict[str, Any]) -> dict[str, Any] | None:
    triggers = definition.get("triggers") or {}
    if not triggers:
        return None
    return next(iter(triggers.values()))


def _first_named_trigger(
    definition: dict[str, Any],
) -> tuple[str | None, dict[str, Any] | None]:
    triggers = definition.get("triggers") or {}
    if not triggers:
        return None, None
    name, trig = next(iter(triggers.items()))
    return name, trig


def _trigger_requires_aad(trigger: dict[str, Any]) -> bool:
    inputs = trigger.get("inputs", {})
    return bool(inputs.get("authentication"))


def _trigger_auth_type(trigger: dict[str, Any]) -> str | None:
    inputs = trigger.get("inputs", {})
    auth = inputs.get("authentication")
    if isinstance(auth, dict):
        return auth.get("type")
    return None


def _owners_from_flow(props: dict[str, Any]) -> str | None:
    creator = props.get("creator", {})
    if isinstance(creator, dict):
        return creator.get("objectId") or creator.get("userId")
    return None
