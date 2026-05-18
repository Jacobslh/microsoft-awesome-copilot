"""Environment → region endpoint cache.

The Power Automate REST API is region-sharded. The global API
(``api.flow.microsoft.com``) accepts environment-list and high-level
calls, but per-flow endpoints often live on a region host
(e.g. ``unitedstates.api.flow.microsoft.com`` or
``australia.api.flow.microsoft.com``).

The environment-list response includes each environment's region. We cache
the mapping in-process so each call uses the right host.
"""

from __future__ import annotations

GLOBAL_API_BASE = "https://api.flow.microsoft.com"


class RegionCache:
    """environment_id → flow_api_base URL."""

    def __init__(self) -> None:
        self._cache: dict[str, str] = {}

    def get(self, environment_id: str) -> str:
        return self._cache.get(environment_id, GLOBAL_API_BASE)

    def set(self, environment_id: str, base_url: str) -> None:
        self._cache[environment_id] = base_url.rstrip("/")

    def populate_from_environments(self, environments: list[dict]) -> None:
        """Populate from a `list_live_environments` response payload.

        Keyed by the short environment identifier (PA's ``name`` field, e.g.
        ``Default-<tenant-guid>``) — matches what callers pass as
        ``environmentName``.
        """
        for env in environments:
            env_id = env.get("name") or env.get("id")
            if not env_id:
                continue
            base = self._extract_base_url(env)
            if base:
                self.set(env_id, base)

    @staticmethod
    def _extract_base_url(env: dict) -> str | None:
        """Pull a region-scoped flow API base from an environment object.

        Newer PA responses include ``properties.linkedEnvironmentMetadata.
        instanceApiUrl`` (Dataverse host) and
        ``properties.runtimeEndpoints.microsoft.Flow`` (PA flow host). The
        latter is what we want for per-flow calls.
        """
        props = env.get("properties", {}) if isinstance(env, dict) else {}
        runtime = props.get("runtimeEndpoints", {})
        flow_endpoint = runtime.get("microsoft.Flow") if isinstance(runtime, dict) else None
        if isinstance(flow_endpoint, str) and flow_endpoint.startswith("http"):
            return flow_endpoint.rstrip("/")
        return None
