"""Error envelope translation.

Flow Studio convention: every tool response includes an `error` key. `null` on
success; an object `{"code": "...", "message": "..."}` on failure.

When the Power Automate REST API returns a structured error, we translate it
into this envelope verbatim — the PA error code becomes the envelope's `code`,
the message becomes the envelope's `message`. This keeps the wire format
stable across PA API versions and matches what the existing
`flowstudio-power-automate-debug` skill expects.
"""

from __future__ import annotations

from typing import Any

import httpx


class FlowStudioError(Exception):
    """Raised internally; converted to the response envelope at tool boundary."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.details = details or {}

    def to_envelope(self) -> dict[str, Any]:
        env: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details:
            env["details"] = self.details
        return env


def translate_http_error(exc: httpx.HTTPStatusError) -> FlowStudioError:
    """Map a Power Automate REST API HTTP error into a FlowStudioError.

    PA error bodies usually look like:
        {"error": {"code": "FlowNotFound", "message": "..."}}
    """
    try:
        body = exc.response.json()
    except (ValueError, httpx.DecodingError):
        body = {}

    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict) and "code" in err:
        return FlowStudioError(
            code=str(err.get("code", "UnknownError")),
            message=str(err.get("message", "Unknown error from Power Automate API")),
            details={"http_status": exc.response.status_code},
        )

    # Fallback: synthesize from HTTP status
    status = exc.response.status_code
    code_by_status = {
        400: "BadRequest",
        401: "Unauthorized",
        403: "Forbidden",
        404: "NotFound",
        429: "RateLimited",
        500: "InternalServerError",
        502: "BadGateway",
        503: "ServiceUnavailable",
        504: "GatewayTimeout",
    }
    return FlowStudioError(
        code=code_by_status.get(status, f"HttpError{status}"),
        message=f"HTTP {status} from Power Automate API: {exc.response.text[:200]}",
        details={"http_status": status},
    )


def envelope_success(payload: dict[str, Any] | None = None, **extras: Any) -> dict[str, Any]:
    """Wrap a successful payload with the trailing `error: null` key."""
    result: dict[str, Any] = dict(payload or {})
    result.update(extras)
    result["error"] = None
    return result


def envelope_failure(err: FlowStudioError, **extras: Any) -> dict[str, Any]:
    """Wrap an error into the documented envelope."""
    result: dict[str, Any] = dict(extras)
    result["error"] = err.to_envelope()
    return result
