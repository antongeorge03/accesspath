import pytest

A, B = "51.3400,12.3700", "51.3410,12.3700"
LIFT = {"kind": "elevator_outage", "lat": 51.3405, "lon": 12.3710}
RAMP = {"kind": "blocked_path", "lat": 51.34025, "lon": 12.3725}


def go(call, profile="wheelchair", a=A, b=B):
    return call("GET /route", **{"from": a, "to": b, "profile": profile})


def test_import_cuts_streets_at_junctions(town):
    assert town[1]["elevators"] == 1
    assert town[1]["nodes"] == 6  # 3 is only a bend in Ramp Road, not a junction
    assert town[1]["wheelchair_nodes"] == 3 and town[1]["walking_nodes"] == 4


def test_each_profile_gets_its_own_route(call):
    _, walk = go(call, "walking")
    _, wheel = go(call)
    assert [s["on"] for s in walk["steps"]] == ["steps"]
    assert [s["on"] for s in wheel["steps"]] == ["footpath"] and wheel["metres"] > walk["metres"]


def test_elevator_outage_changes_the_route_until_it_expires(call):
    from accesspath import api
    assert call("POST /reports", LIFT)[0] == 201
    status, r = go(call)
    assert status == 200 and r["active_reports"] == 1 and [s["on"] for s in r["steps"]] == ["Ramp Road"]
    assert go(call, "walking")[1]["steps"][0]["on"] == "steps"
    assert len(call("GET /reports")[1]) == 1
    api.service().conn.execute("UPDATE reports SET expires_at = now() - interval '1 second'")
    assert go(call)[1]["steps"][0]["on"] == "footpath" and call("GET /reports")[1] == []


def test_says_so_when_nothing_is_accessible(call):
    assert call("POST /reports", LIFT)[0] == call("POST /reports", RAMP)[0] == 201
    status, r = go(call)
    assert status == 404 and "no accessible route" in r["error"]


def test_route_line_is_continuous_in_both_directions(call):
    for a, b, first, last in ((A, B, 51.34, 51.341), (B, A, 51.341, 51.34)):
        line = go(call, a=a, b=b)[1]["geometry"]["coordinates"]
        assert (line[0][1], line[-1][1]) == (first, last)
        assert len(line) == 3  # the bend at the lift is not repeated


def test_starts_are_never_placed_on_an_island(call):
    status, r = go(call, a="51.34205,12.3701")  # right on Island, which leads nowhere
    assert status == 200 and r["steps"] == []  # moved to 2, the nearest place with a way out


@pytest.mark.parametrize("a", ["", "51.34", "x,y", "91,12", "nan,12", "51.34,12.37,1"])
def test_bad_points(call, a):
    assert go(call, a=a)[0] == 400


def test_far_away_point_and_unknown_profile(call):
    assert go(call, a="48.0,11.0")[0] == 422
    assert go(call, "skateboard")[0] == 400
    assert call("GET /nope")[0] == 404


def test_reports_need_the_key(call, monkeypatch):
    assert call("POST /reports", LIFT, key="wrong")[0] == 401
    monkeypatch.delenv("REPORT_KEY")
    assert call("POST /reports", LIFT, key="")[0] == 401


@pytest.mark.parametrize("body,status", [
    ("not json", 400), ("[]", 400), ({"kind": "elevator_outage"}, 400), ({**LIFT, "lat": True}, 400),
    ({**LIFT, "kind": "dragon"}, 422), ({**LIFT, "lat": 51.35}, 422)])
def test_bad_reports(call, body, status):
    assert call("POST /reports", body)[0] == status


def test_recovers_from_a_lost_database_connection(call):
    from accesspath import api
    conn = api.service().conn
    with pytest.raises(Exception, match="terminating|closed|consumed"):
        conn.execute("SELECT pg_terminate_backend(pg_backend_pid())")
    assert go(call)[0] in (200, 503)
    assert go(call)[0] == 200


def test_import_leaves_other_schemas_alone(town):
    """The postgis Docker image ships its own tiger.edges, on the search path."""
    import uuid
    from pathlib import Path

    import psycopg
    from conftest import DB

    from accesspath.importer import load
    name = f"ap_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(DB, autocommit=True) as c:
        c.execute(f"CREATE DATABASE {name}")
        c.execute(f"ALTER DATABASE {name} SET search_path = public, tiger")
    try:
        with psycopg.connect(DB.rsplit("/", 1)[0] + "/" + name) as c:
            c.execute("CREATE SCHEMA tiger; CREATE TABLE tiger.edges (keep int); INSERT INTO tiger.edges VALUES (1)")
            c.commit()
            for _ in range(2):  # a first import, then one over an older map
                load(str(Path(__file__).with_name("town.osm")), c)
            assert c.execute("SELECT keep FROM tiger.edges").fetchall() == [(1,)]
            assert c.execute("SELECT count(*) FROM public.edges").fetchone()[0] > 0
    finally:
        with psycopg.connect(DB, autocommit=True) as c:
            c.execute(f"DROP DATABASE {name} WITH (FORCE)")
