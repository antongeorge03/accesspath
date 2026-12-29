"""AWS Lambda handler for an API Gateway HTTP API (payload version 2.0).

    GET  /route?from=51.34,12.37&to=51.33,12.38&profile=wheelchair
    GET  /reports
    POST /reports   {"kind": "elevator_outage", "lat": 51.34, "lon": 12.37}   needs X-Report-Key
"""

import base64
import hmac
import json
import logging
import os

import psycopg

from .db import url
from .router import PROFILES
from .service import Problem, Service

log = logging.getLogger("accesspath")
_service: Service | None = None


def service() -> Service:
    """Lambda keeps this process between requests, so the graph is loaded only on a cold start."""
    global _service
    if _service is None or _service.conn.closed:
        _service = Service(psycopg.connect(url(), autocommit=True, connect_timeout=5))
    return _service


def reply(status: int, body) -> dict:
    return {"statusCode": status, "headers": {"content-type": "application/json", "access-control-allow-origin": "*"},
            "body": json.dumps(body, ensure_ascii=False)}


def _number(v, low: float, high: float, name: str) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        x = float("nan")
    if isinstance(v, bool) or not low <= x <= high:  # also false for nan
        raise Problem(400, f"{name} must be a number from {low} to {high}")
    return x


def _point(q: dict, name: str) -> tuple[float, float]:
    parts = (q.get(name) or "").split(",")
    if len(parts) != 2:
        raise Problem(400, f"'{name}' must look like 51.34,12.37")
    return _number(parts[0], -90, 90, "latitude"), _number(parts[1], -180, 180, "longitude")


def _route(q: dict) -> dict:
    profile = q.get("profile") or "wheelchair"
    if profile not in PROFILES:
        raise Problem(400, f"profile must be one of {list(PROFILES)}")
    start, goal = _point(q, "from"), _point(q, "to")
    return service().route(start, goal, profile)


def _report(event: dict) -> dict:
    want, got = os.environ.get("REPORT_KEY", ""), (event.get("headers") or {}).get("x-report-key", "")
    # Anyone who can file reports can close streets for everyone, so no key set means nobody can.
    if not want or not hmac.compare_digest(want.encode(), got.encode()):
        raise Problem(401, "a valid X-Report-Key header is required")
    raw = event.get("body") or ""
    try:
        body = json.loads(base64.b64decode(raw) if event.get("isBase64Encoded") else raw)
        kind, note = str(body["kind"]), body.get("note")
        lat, lon = body["lat"], body["lon"]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Problem(400, "send JSON with kind, lat and lon") from None
    return service().report(kind, _number(lat, -90, 90, "lat"), _number(lon, -180, 180, "lon"),
                            None if note is None else str(note))


def handler(event: dict, _context=None) -> dict:
    global _service
    match event.get("routeKey"):
        case "GET /route":
            act, ok = (lambda: _route(event.get("queryStringParameters") or {})), 200
        case "GET /reports":
            act, ok = (lambda: service().reports()), 200
        case "POST /reports":
            act, ok = (lambda: _report(event)), 201
        case _:
            return reply(404, {"error": "not found"})
    try:
        return reply(ok, act())
    except Problem as p:
        return reply(p.status, {"error": str(p)})
    except psycopg.OperationalError:
        log.exception("database unavailable")
        if _service:  # do not reuse a broken connection on the next request
            _service.conn.close()
        return reply(503, {"error": "temporarily unavailable, please try again"})
