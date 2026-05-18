"""Test fixtures.

We stub out the auth layer so `PowerAutomateClient` can be constructed in
tests without contacting Microsoft AAD. Real HTTP is mocked separately with
`respx` in individual test modules.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import pytest
from azure.core.credentials import AccessToken


class _FakeCredential:
    """Returns a static fake token so client construction works in tests."""

    def get_token(self, *_: str, **__: object) -> AccessToken:
        expires = int(time.time() + 3600)
        return AccessToken("fake-test-token", expires)

    def close(self) -> None:
        pass


@pytest.fixture
def fake_credential() -> _FakeCredential:
    return _FakeCredential()


@pytest.fixture
def utcnow_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def yesterday_iso() -> str:
    return (datetime.now(UTC) - timedelta(days=1)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
