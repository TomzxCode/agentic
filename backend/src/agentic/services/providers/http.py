"""Shared HTTP helper for the HTTP API provider adapters."""

from __future__ import annotations

from typing import Any

import httpx
import structlog

log = structlog.get_logger(__name__)


def request_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    json: Any = None,
    timeout: float = 20.0,
) -> Any | None:
    """Send one JSON request and return the decoded body, or None on failure.

    A non-2xx answer, network error, or non-JSON body is logged and returned as
    None so adapters surface "could not read" rather than empty data.
    """
    try:
        response = httpx.request(method, url, headers=headers, params=params, json=json, timeout=timeout)
    except httpx.HTTPError as exc:
        log.info("provider http request failed", method=method, url=url, error=str(exc))
        return None
    if response.status_code < 200 or response.status_code >= 300:
        log.info(
            "provider http request rejected",
            method=method,
            url=url,
            status=response.status_code,
            body=response.text[:300],
        )
        return None
    if not response.content:
        return {}
    try:
        return response.json()
    except ValueError:
        log.info("provider http response was not JSON", method=method, url=url)
        return None


def request_list(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    limit: int = 100,
    page_size: int = 100,
    size_param: str = "per_page",
    timeout: float = 20.0,
) -> Any | None:
    """Read up to ``limit`` rows from a paginated list endpoint."""
    rows: list[Any] = []
    page = 1
    while len(rows) < limit:
        size = max(1, min(page_size, limit - len(rows)))
        payload = request_json(
            "GET",
            url,
            headers=headers,
            params={**(params or {}), "page": page, size_param: size},
            timeout=timeout,
        )
        if not isinstance(payload, list):
            return None
        rows.extend(payload)
        if len(payload) < size:
            break
        page += 1
    return rows[:limit]
