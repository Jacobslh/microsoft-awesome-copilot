"""Region cache is populated from an environments-list response and routes
per-flow URLs to the right host."""

from __future__ import annotations

import json
from pathlib import Path

from flow_studio_mcp.regions import GLOBAL_API_BASE, RegionCache


def test_region_cache_populates_from_environments_list_fixture() -> None:
    raw = json.loads(
        (Path(__file__).parent / "fixtures" / "pa_responses" / "environments_list.json").read_text()
    )
    cache = RegionCache()
    cache.populate_from_environments(raw["value"])

    # Two envs in the fixture, one Australia, one US.
    assert cache.get("Default-26e65220-5561-46ef-9783-ce5f20489241") == (
        "https://australia.api.flow.microsoft.com"
    )
    assert cache.get("12345678-1234-1234-1234-123456789012") == (
        "https://unitedstates.api.flow.microsoft.com"
    )


def test_unknown_environment_falls_back_to_global_api() -> None:
    cache = RegionCache()
    assert cache.get("unknown-env-id") == GLOBAL_API_BASE
