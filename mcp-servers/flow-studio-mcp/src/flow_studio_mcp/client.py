"""Async wrapper around the Microsoft Power Automate REST API.

This is the only module that touches HTTP. Tools call the client; the client
returns parsed JSON. Error translation lives in ``errors.py``.

Endpoint reference: Power Automate REST is documented at
https://learn.microsoft.com/connectors/flow/ and follows the
``Microsoft.ProcessSimple`` resource provider conventions.

The API version string ``2016-11-01`` is the long-stable Power Automate API
version; if Microsoft ships a newer one, override via ``FLOW_API_VERSION``.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any

import httpx
from azure.core.credentials import TokenCredential

from flow_studio_mcp.auth import POWER_AUTOMATE_SCOPE, build_credential
from flow_studio_mcp.errors import FlowStudioError, translate_http_error
from flow_studio_mcp.regions import GLOBAL_API_BASE, RegionCache

API_VERSION = os.environ.get("FLOW_API_VERSION", "2016-11-01")
DEFAULT_TIMEOUT = float(os.environ.get("FLOW_HTTP_TIMEOUT", "120"))
MAX_RETRIES = 3


class PowerAutomateClient:
    """Thin async client for the Power Automate REST API.

    Methods return parsed JSON dictionaries verbatim. Shaping into Flow
    Studio's documented response envelopes happens in the tool modules.
    """

    def __init__(
        self,
        credential: TokenCredential | None = None,
        http_client: httpx.AsyncClient | None = None,
        region_cache: RegionCache | None = None,
    ):
        self._credential = credential or build_credential()
        self._http = http_client or httpx.AsyncClient(timeout=DEFAULT_TIMEOUT)
        self._owns_http = http_client is None
        self.regions = region_cache or RegionCache()

    async def close(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    async def __aenter__(self) -> PowerAutomateClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    # ------------------------------------------------------------------ auth

    def _token(self) -> str:
        # azure-identity get_token is synchronous; safe to call here.
        return self._credential.get_token(POWER_AUTOMATE_SCOPE).token

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        h = {
            "Authorization": f"Bearer {self._token()}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "flow-studio-mcp/0.1.0",
        }
        if extra:
            h.update(extra)
        return h

    # ----------------------------------------------------------------- core

    async def _request(
        self,
        method: str,
        url: str,
        *,
        json_body: Any = None,
        params: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        """Issue an HTTP request with retry on 429/5xx and error translation."""
        params = {"api-version": API_VERSION, **(params or {})}
        last_exc: httpx.HTTPStatusError | None = None
        for attempt in range(MAX_RETRIES):
            resp = await self._http.request(
                method, url, json=json_body, params=params, headers=self._headers(extra_headers)
            )
            if resp.status_code < 400:
                if resp.status_code == 204 or not resp.content:
                    return {}
                try:
                    return resp.json()
                except ValueError:
                    return {"raw": resp.text}

            if resp.status_code in (429, 500, 502, 503, 504) and attempt + 1 < MAX_RETRIES:
                retry_after = float(resp.headers.get("Retry-After", str(2**attempt)))
                await asyncio.sleep(min(retry_after, 30))
                last_exc = httpx.HTTPStatusError("retry", request=resp.request, response=resp)
                continue

            try:
                resp.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise translate_http_error(exc) from exc

        # All retries exhausted
        assert last_exc is not None
        raise translate_http_error(last_exc)

    # --------------------------------------------------------- environments

    async def list_environments(self) -> dict[str, Any]:
        """GET /providers/Microsoft.ProcessSimple/environments"""
        return await self._request(
            "GET", f"{GLOBAL_API_BASE}/providers/Microsoft.ProcessSimple/environments"
        )

    def _flow_base(self, environment_id: str) -> str:
        return (
            f"{self.regions.get(environment_id)}"
            f"/providers/Microsoft.ProcessSimple/environments/{environment_id}"
        )

    # ----------------------------------------------------------- connections

    async def list_connections(self, environment_id: str) -> dict[str, Any]:
        """List connections in an environment.

        Connections are served by the Power Apps API, scoped by environment.
        """
        url = (
            "https://api.powerapps.com"
            "/providers/Microsoft.PowerApps/connections"
        )
        return await self._request(
            "GET",
            url,
            params={
                "api-version": "2020-06-01",
                "$filter": f"environment eq '{environment_id}'",
            },
        )

    # ---------------------------------------------------------------- flows

    async def list_flows(
        self, environment_id: str, top: int | None = None, skip_token: str | None = None
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if top is not None:
            params["$top"] = top
        if skip_token:
            params["$skiptoken"] = skip_token
        return await self._request("GET", f"{self._flow_base(environment_id)}/flows", params=params)

    async def get_flow(self, environment_id: str, flow_id: str) -> dict[str, Any]:
        return await self._request(
            "GET", f"{self._flow_base(environment_id)}/flows/{flow_id}"
        )

    async def create_flow(
        self,
        environment_id: str,
        display_name: str,
        definition: dict[str, Any],
        connection_references: dict[str, Any] | None,
        description: str,
    ) -> dict[str, Any]:
        body = {
            "properties": {
                "displayName": display_name,
                "definition": definition,
                "connectionReferences": connection_references or {},
                "description": description,
            }
        }
        return await self._request(
            "POST", f"{self._flow_base(environment_id)}/flows", json_body=body
        )

    async def update_flow(
        self,
        environment_id: str,
        flow_id: str,
        definition: dict[str, Any],
        connection_references: dict[str, Any] | None,
        description: str,
        display_name: str | None = None,
    ) -> dict[str, Any]:
        props: dict[str, Any] = {
            "definition": definition,
            "connectionReferences": connection_references or {},
            "description": description,
        }
        if display_name is not None:
            props["displayName"] = display_name
        return await self._request(
            "PATCH",
            f"{self._flow_base(environment_id)}/flows/{flow_id}",
            json_body={"properties": props},
        )

    async def add_to_solution(
        self, environment_id: str, flow_id: str, solution_id: str
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"{self._flow_base(environment_id)}/flows/{flow_id}/addToSolution",
            json_body={"solutionId": solution_id},
        )

    # ------------------------------------------------------------------ runs

    async def list_flow_runs(
        self, environment_id: str, flow_id: str, top: int = 30
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"{self._flow_base(environment_id)}/flows/{flow_id}/runs",
            params={"$top": top},
        )

    async def get_flow_run_actions(
        self, environment_id: str, flow_id: str, run_name: str
    ) -> dict[str, Any]:
        return await self._request(
            "GET",
            f"{self._flow_base(environment_id)}/flows/{flow_id}/runs/{run_name}/actions",
        )

    async def resubmit_flow_run(
        self,
        environment_id: str,
        flow_id: str,
        run_name: str,
        trigger_name: str = "manual",
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"{self._flow_base(environment_id)}/flows/{flow_id}"
            f"/triggers/{trigger_name}/histories/{run_name}/resubmit",
        )

    async def cancel_flow_run(
        self, environment_id: str, flow_id: str, run_name: str
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"{self._flow_base(environment_id)}/flows/{flow_id}/runs/{run_name}/cancel",
        )

    # -------------------------------------------------------- HTTP triggers

    async def list_callback_url(
        self, environment_id: str, flow_id: str, trigger_name: str = "manual"
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"{self._flow_base(environment_id)}/flows/{flow_id}"
            f"/triggers/{trigger_name}/listCallbackUrl",
        )

    async def post_to_callback(
        self, callback_url: str, body: Any = None
    ) -> tuple[int, Any]:
        """POST to a flow's HTTP trigger callback URL.

        Returns (status_code, parsed_body). For AAD-protected triggers we
        send a Bearer token so the flow's identity check succeeds.
        """
        # Callback URL is signed (sv/sig query params) but AAD-protected
        # triggers additionally require a bearer token.
        resp = await self._http.post(
            callback_url, json=body, headers=self._headers()
        )
        try:
            parsed = resp.json() if resp.content else None
        except ValueError:
            parsed = resp.text
        if resp.status_code >= 400:
            try:
                resp.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise translate_http_error(exc) from exc
        return resp.status_code, parsed

    # ---------------------------- helper used by tools that need env routing

    async def ensure_region_for(self, environment_id: str) -> None:
        """Populate the region cache for ``environment_id`` if not yet known."""
        if environment_id in self.regions._cache:
            return
        envs = await self.list_environments()
        self.regions.populate_from_environments(envs.get("value", []))
        if environment_id not in self.regions._cache:
            # Fall back to global host — many tenants don't need region routing.
            self.regions.set(environment_id, GLOBAL_API_BASE)


__all__ = ["FlowStudioError", "PowerAutomateClient"]
