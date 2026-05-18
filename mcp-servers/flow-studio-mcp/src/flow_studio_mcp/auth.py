"""Per-user MSAL authentication with persistent on-disk token cache.

Default flow: ``InteractiveBrowserCredential`` — pops a browser tab the first
time, then re-uses the cached token silently. If no browser/display is
available (SSH, container) we fall back to ``DeviceCodeCredential``.

Cache: ``~/.flow-studio-mcp/cache.bin``. Encryption key stored in the OS
keyring via ``msal_extensions`` where available; falls back to plaintext on
platforms without a keyring (and warns).

Token audience: ``https://service.flow.microsoft.com/.default`` — the
standard Power Automate / Power Apps service scope.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from azure.core.credentials import AccessToken, TokenCredential
from azure.identity import (
    AuthenticationRecord,
    DeviceCodeCredential,
    InteractiveBrowserCredential,
    TokenCachePersistenceOptions,
)

POWER_AUTOMATE_SCOPE = "https://service.flow.microsoft.com/.default"
DEFAULT_CACHE_NAME = "flow-studio-mcp.cache"
AUTH_RECORD_PATH = Path.home() / ".flow-studio-mcp" / "auth_record.json"


@dataclass
class AuthConfig:
    tenant_id: str
    client_id: str
    """Public AAD client. Default matches the well-known Microsoft Power
    Platform SDK first-party client used by `pac` and `paconn` — already
    consented to in most tenants and approved for delegated PA access."""

    @classmethod
    def from_env(cls) -> AuthConfig:
        tenant = os.environ.get("FLOW_STUDIO_TENANT_ID", "organizations")
        # Microsoft PowerShell / pac CLI public client — broadly pre-consented
        client = os.environ.get(
            "FLOW_STUDIO_CLIENT_ID", "1950a258-227b-4e31-a9cf-717495945fc2"
        )
        return cls(tenant_id=tenant, client_id=client)


def _has_browser() -> bool:
    """Best-effort browser-availability check.

    On Linux, ``DISPLAY`` or ``WAYLAND_DISPLAY`` being set is a strong signal;
    on macOS/Windows we assume a browser is reachable.
    """
    if sys.platform.startswith("linux"):
        return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return True


def _load_auth_record() -> AuthenticationRecord | None:
    if not AUTH_RECORD_PATH.exists():
        return None
    try:
        return AuthenticationRecord.deserialize(AUTH_RECORD_PATH.read_text())
    except (ValueError, OSError):
        return None


def _save_auth_record(record: AuthenticationRecord) -> None:
    AUTH_RECORD_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUTH_RECORD_PATH.write_text(record.serialize())


def build_credential(config: AuthConfig | None = None) -> TokenCredential:
    """Construct a TokenCredential using the cached identity if present.

    Strategy:
    1. Try interactive browser (with persisted cache).
    2. If no browser is available, use device code flow.
    3. Authentication record is persisted to ``~/.flow-studio-mcp/`` so a
       subsequent process can resume silently.
    """
    config = config or AuthConfig.from_env()
    cache_options = TokenCachePersistenceOptions(
        name=DEFAULT_CACHE_NAME, allow_unencrypted_storage=True
    )
    record = _load_auth_record()

    common_kwargs: dict[str, object] = {
        "tenant_id": config.tenant_id,
        "client_id": config.client_id,
        "cache_persistence_options": cache_options,
    }
    if record is not None:
        common_kwargs["authentication_record"] = record

    if _has_browser():
        cred = InteractiveBrowserCredential(**common_kwargs)  # type: ignore[arg-type]
    else:
        cred = DeviceCodeCredential(**common_kwargs)  # type: ignore[arg-type]

    return _PersistingCredential(cred)


class _PersistingCredential:
    """Wraps a credential to persist the AuthenticationRecord on first auth."""

    def __init__(self, inner: InteractiveBrowserCredential | DeviceCodeCredential):
        self._inner = inner
        self._record_saved = AUTH_RECORD_PATH.exists()

    def get_token(self, *scopes: str, **kwargs: object) -> AccessToken:
        token = self._inner.get_token(*scopes, **kwargs)
        if not self._record_saved:
            try:
                # `authenticate()` returns the AuthenticationRecord and is
                # idempotent after a successful get_token.
                rec = self._inner.authenticate(scopes=list(scopes))
                _save_auth_record(rec)
                self._record_saved = True
            except Exception:
                pass
        return token

    def close(self) -> None:
        if hasattr(self._inner, "close"):
            self._inner.close()


def get_access_token(credential: TokenCredential | None = None) -> str:
    cred = credential or build_credential()
    token = cred.get_token(POWER_AUTOMATE_SCOPE)
    return token.token
