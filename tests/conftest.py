"""Tests use a real PostGIS database; see README for how to start one."""

import os
import uuid
from pathlib import Path

import psycopg
import pytest

from accesspath import api
from accesspath.importer import load

DB = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/postgres")


@pytest.fixture(scope="session")
def town():
    """A throwaway database holding the small map in town.osm."""
    name = f"ap_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(DB, autocommit=True) as c:
        c.execute(f"CREATE DATABASE {name}")
    url = DB.rsplit("/", 1)[0] + "/" + name
    with psycopg.connect(url) as c:
        stats = load(str(Path(__file__).with_name("town.osm")), c)
    yield url, stats
    if api._service:
        api._service.conn.close()
    with psycopg.connect(DB, autocommit=True) as c:
        c.execute(f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture
def call(town, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", town[0])
    monkeypatch.setenv("REPORT_KEY", "sesame")
    api.service().conn.execute("DELETE FROM reports")

    def send(route, body=None, key="sesame", **query):
        import json
        r = api.handler({"routeKey": route, "queryStringParameters": query or None, "headers": {"x-report-key": key},
                         "body": body if isinstance(body, str) else json.dumps(body)})
        return r["statusCode"], json.loads(r["body"])

    return send
