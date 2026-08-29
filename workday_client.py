"""Capability-aware Workday REST OAuth and optional WWS/SOAP client.

Workday tenants do not expose a universal API catalog. This client intentionally
accepts only a configured HTTPS tenant base URL and caller-supplied paths that
handlers validate as relative resource paths. It never follows arbitrary URLs.
"""
from __future__ import annotations

from urllib.parse import urlparse

WORKDAY_CONNECTION_MISSING = "WORKDAY_CONNECTION_MISSING"
WORKDAY_INVALID_URL = "WORKDAY_INVALID_URL"
WORKDAY_CREDENTIALS_REJECTED = "WORKDAY_CREDENTIALS_REJECTED"
WORKDAY_PERMISSION_DENIED = "WORKDAY_PERMISSION_DENIED"
WORKDAY_RESOURCE_UNAVAILABLE = "WORKDAY_RESOURCE_UNAVAILABLE"
WORKDAY_NOT_FOUND = "WORKDAY_NOT_FOUND"
WORKDAY_VALIDATION_FAILED = "WORKDAY_VALIDATION_FAILED"
WORKDAY_RATE_LIMITED = "WORKDAY_RATE_LIMITED"
WORKDAY_BACKEND_ERROR = "WORKDAY_BACKEND_ERROR"
WORKDAY_UNREACHABLE = "WORKDAY_UNREACHABLE"
WORKDAY_RESPONSE_UNEXPECTED = "WORKDAY_RESPONSE_UNEXPECTED"

_MESSAGES = {
    WORKDAY_CONNECTION_MISSING: "No Workday tenant is connected yet. Use connect_workday first.",
    WORKDAY_INVALID_URL: "The Workday URL must be an HTTPS tenant URL without a query, fragment, username, or password.",
    WORKDAY_CREDENTIALS_REJECTED: "Workday rejected these credentials. Check the OAuth client configuration or WWS integration credentials.",
    WORKDAY_PERMISSION_DENIED: "The Workday connection is valid but does not have permission for this resource or action.",
    WORKDAY_RESOURCE_UNAVAILABLE: "This Workday tenant does not expose this resource or product domain through the connected API.",
    WORKDAY_NOT_FOUND: "Workday could not find that record or resource.",
    WORKDAY_VALIDATION_FAILED: "Workday rejected the supplied data or action.",
    WORKDAY_RATE_LIMITED: "Workday temporarily rate-limited this request. Try again shortly.",
    WORKDAY_BACKEND_ERROR: "Workday could not complete the request. Try again shortly.",
    WORKDAY_UNREACHABLE: "Could not reach the configured Workday tenant.",
    WORKDAY_RESPONSE_UNEXPECTED: "Workday returned a response the connector could not safely interpret.",
}


def fail(code: str, detail: str = "", *, retryable: bool = False) -> dict:
    message = _MESSAGES.get(code, code)
    if detail:
        message = f"{message} ({detail})"
    return {"ok": False, "error_code": code, "error": message, "retryable": retryable}


class ClientFail(Exception):
    def __init__(self, payload: dict):
        super().__init__(payload.get("error", "Workday request failed"))
        self.payload = payload


def validate_base_url(value: str) -> str:
    """Accept one HTTPS tenant/API root and normalize a trailing slash."""
    raw = (value or "").strip().rstrip("/")
    parsed = urlparse(raw)
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ClientFail(fail(WORKDAY_INVALID_URL))
    return raw


def validate_relative_path(value: str) -> str:
    """Paths are intentionally relative: no scheme, host, query or traversal."""
    raw = (value or "").strip()
    parsed = urlparse(raw)
    if not raw or parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or ".." in raw.split("/"):
        raise ClientFail(fail(WORKDAY_VALIDATION_FAILED, "resource path must be a safe relative path"))
    return "/" + raw.lstrip("/")


def _error_from_response(resp, action: str) -> ClientFail:
    status = resp.status_code
    detail = ""
    if isinstance(resp.body, dict):
        detail = str(resp.body.get("message") or resp.body.get("error_description") or resp.body.get("error") or "")
    if status == 400:
        return ClientFail(fail(WORKDAY_VALIDATION_FAILED, detail or action))
    if status == 401:
        return ClientFail(fail(WORKDAY_CREDENTIALS_REJECTED, detail or action))
    if status == 403:
        return ClientFail(fail(WORKDAY_PERMISSION_DENIED, detail or action))
    if status == 404:
        return ClientFail(fail(WORKDAY_NOT_FOUND, detail or action))
    if status in (405, 501):
        return ClientFail(fail(WORKDAY_RESOURCE_UNAVAILABLE, detail or action))
    if status == 429:
        return ClientFail(fail(WORKDAY_RATE_LIMITED, action, retryable=True))
    if status >= 500:
        return ClientFail(fail(WORKDAY_BACKEND_ERROR, action, retryable=True))
    return ClientFail(fail(WORKDAY_RESPONSE_UNEXPECTED, f"{action}: HTTP {status}"))


def _body_or_empty(resp):
    if resp.status_code == 204:
        return {}
    return resp.body if isinstance(resp.body, (dict, list, str)) else {}


_TOKEN_CACHE = "workday_token_cache"
_TOKEN_CACHE_TTL_SECONDS = 1500  # 25 min: Workday's client-credentials token response does not
# return expires_in, so there is no provider-stated TTL to trust. This conservative fixed window
# avoids re-requesting a token on every single tool call (AUTH_AND_CREDENTIALS_STANDARD.md Part
# B3 -- repeated client-credentials token requests risk hitting the token endpoint's own rate
# limit during bulk operations) while staying safely under typical session lifetimes.


async def _cached_token(ctx, conn_id: str) -> str:
    import time as _time
    if not conn_id:
        return ""
    page = await ctx.store.query(_TOKEN_CACHE, where={"connection_id": conn_id}, limit=1)
    if not page.data:
        return ""
    doc = page.data[0].data
    if int(doc.get("expires_at", 0)) <= int(_time.time()):
        return ""
    return doc.get("access_token", "")


async def _store_token(ctx, conn_id: str, access_token: str) -> None:
    import time as _time
    if not conn_id:
        return
    page = await ctx.store.query(_TOKEN_CACHE, where={"connection_id": conn_id}, limit=1)
    doc = {
        "connection_id": conn_id,
        "access_token": access_token,
        "expires_at": int(_time.time()) + _TOKEN_CACHE_TTL_SECONDS,
    }
    if page.data:
        await ctx.store.update(_TOKEN_CACHE, page.data[0].id, doc)
    else:
        await ctx.store.create(_TOKEN_CACHE, doc)


async def get_oauth_token(ctx, token_url: str, client_id: str, client_secret: str, scope: str = "") -> str:
    url = validate_base_url(token_url)
    form = {"grant_type": "client_credentials"}
    if scope:
        form["scope"] = scope
    try:
        resp = await ctx.http.post(url, data=form, auth=(client_id, client_secret), headers={"Accept": "application/json"})
    except Exception as exc:
        raise ClientFail(fail(WORKDAY_UNREACHABLE, str(exc)[:160], retryable=True)) from exc
    if resp.status_code not in (200, 201):
        raise _error_from_response(resp, "request OAuth access token")
    body = _body_or_empty(resp)
    token = body.get("access_token", "") if isinstance(body, dict) else ""
    if not token:
        raise ClientFail(fail(WORKDAY_RESPONSE_UNEXPECTED, "OAuth response did not include access_token"))
    return token


async def rest_request(ctx, connection: dict, method: str, path: str, *, params: dict | None = None, json: dict | None = None, action: str = ""):
    base_url = validate_base_url(connection.get("api_base_url", ""))
    relative_path = validate_relative_path(path)
    conn_id = connection.get("id", "")
    token = await _cached_token(ctx, conn_id)
    if not token:
        token = await get_oauth_token(
            ctx,
            connection.get("token_url", ""),
            connection.get("client_id", ""),
            connection.get("client_secret", ""),
            connection.get("scope", ""),
        )
        await _store_token(ctx, conn_id, token)
    kwargs: dict = {"headers": {"Authorization": f"Bearer {token}", "Accept": "application/json"}}
    if params:
        kwargs["params"] = {k: v for k, v in params.items() if v is not None and v != ""}
    if json is not None:
        kwargs["json"] = json
        kwargs["headers"]["Content-Type"] = "application/json"
    try:
        resp = await getattr(ctx.http, method.lower())(f"{base_url}{relative_path}", **kwargs)
    except Exception as exc:
        raise ClientFail(fail(WORKDAY_UNREACHABLE, str(exc)[:160], retryable=True)) from exc
    if resp.status_code not in (200, 201, 202, 204):
        raise _error_from_response(resp, action or f"{method} {relative_path}")
    return _body_or_empty(resp)


async def wws_request(ctx, connection: dict, service_path: str, xml_body: str, soap_action: str = ""):
    """Invoke an explicitly configured WWS endpoint without interpreting XML."""
    base_url = validate_base_url(connection.get("wws_base_url", ""))
    relative_path = validate_relative_path(service_path)
    username = connection.get("wws_username", "")
    password = connection.get("wws_password", "")
    if not username or not password:
        raise ClientFail(fail(WORKDAY_CREDENTIALS_REJECTED, "WWS username and password are required"))
    headers = {"Content-Type": "text/xml; charset=utf-8", "Accept": "text/xml"}
    if soap_action:
        headers["SOAPAction"] = soap_action
    try:
        resp = await ctx.http.post(f"{base_url}{relative_path}", data=xml_body, auth=(username, password), headers=headers)
    except Exception as exc:
        raise ClientFail(fail(WORKDAY_UNREACHABLE, str(exc)[:160], retryable=True)) from exc
    if resp.status_code not in (200, 201, 202):
        raise _error_from_response(resp, "invoke Workday Web Services operation")
    body = _body_or_empty(resp)
    return body if isinstance(body, str) else str(body)
