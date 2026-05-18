"""Error envelope shaping."""

from __future__ import annotations

import httpx

from flow_studio_mcp.errors import (
    FlowStudioError,
    envelope_failure,
    envelope_success,
    translate_http_error,
)


def test_success_envelope_appends_error_null() -> None:
    out = envelope_success({"a": 1, "b": "x"})
    assert out == {"a": 1, "b": "x", "error": None}


def test_success_envelope_extras_override_payload() -> None:
    out = envelope_success({"a": 1}, b=2)
    assert out["b"] == 2 and out["error"] is None


def test_failure_envelope_wraps_error_object() -> None:
    err = FlowStudioError("FlowNotFound", "no such flow")
    out = envelope_failure(err, attempted="x")
    assert out["attempted"] == "x"
    assert out["error"]["code"] == "FlowNotFound"
    assert out["error"]["message"] == "no such flow"


def test_translate_http_error_extracts_pa_error_body() -> None:
    req = httpx.Request("GET", "https://api.flow.microsoft.com/anything")
    body = b'{"error": {"code": "FlowNotFound", "message": "no such flow"}}'
    resp = httpx.Response(404, request=req, content=body)
    exc = httpx.HTTPStatusError("404", request=req, response=resp)

    fs_err = translate_http_error(exc)
    assert fs_err.code == "FlowNotFound"
    assert fs_err.message == "no such flow"
    assert fs_err.details["http_status"] == 404


def test_translate_http_error_synthesizes_when_pa_body_missing() -> None:
    req = httpx.Request("GET", "https://api.flow.microsoft.com/anything")
    resp = httpx.Response(503, request=req, content=b"upstream timeout")
    exc = httpx.HTTPStatusError("503", request=req, response=resp)

    fs_err = translate_http_error(exc)
    assert fs_err.code == "ServiceUnavailable"
    assert "HTTP 503" in fs_err.message
