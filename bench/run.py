"""Measures AccessPath on a loaded city: DATABASE_URL=... python bench/run.py

Requests go through the Lambda handler, so the times include finding the nearest
street, reading live reports, the search and building the directions, but not the network.
"""

import json
import os
import platform
import random
import statistics as st
import time
from pathlib import Path

import psycopg

from accesspath import api
from accesspath.db import url


def ms(times: list[float]) -> dict:
    q = st.quantiles(times, n=100)
    return {"p50": round(q[49] * 1e3, 1), "p95": round(q[94] * 1e3, 1), "p99": round(q[98] * 1e3, 1)}


def timed(fn):
    t = time.perf_counter()
    r = fn()
    return r, time.perf_counter() - t


def main() -> None:
    rng, conn = random.Random(42), psycopg.connect(url(), autocommit=True)
    _, cold = timed(api.service)
    g = api.service().graph
    pts = {i: (y, x) for i, x, y in conn.execute("SELECT id, ST_X(geom), ST_Y(geom) FROM nodes WHERE wheel_ok")}
    ids = sorted(pts)
    pairs = [rng.sample(ids, 2) for _ in range(500)]

    times, longer, codes = [], [], {}
    for a, b in pairs:
        q = {name: f"{pts[i][0]},{pts[i][1]}" for name, i in (("from", a), ("to", b))}
        r, t = timed(lambda q=q: api.handler({"routeKey": "GET /route", "queryStringParameters": q}))
        times.append(t)
        codes[r["statusCode"]] = codes.get(r["statusCode"], 0) + 1

    fast, slow, seen_f, seen_s, wrong = [], [], [], [], 0
    for a, b in pairs[:200]:
        p, t1 = timed(lambda a=a, b=b: g.route(a, b))
        d, t2 = timed(lambda a=a, b=b: g.route(a, b, estimate=False))
        fast.append(t1), slow.append(t2), seen_f.append(p.explored), seen_s.append(d.explored)
        wrong += abs(p.cost - d.cost) > 1e-3

    length = dict(conn.execute("SELECT id, length_m FROM edges").fetchall())
    shut = {e for (e,) in conn.execute("SELECT id FROM edges WHERE wheel_factor IS NULL")}
    unusable = 0
    for a, b in pairs:
        walk = [e for e, _ in g.route(a, b, "walking").edges]
        wheel = [e for e, _ in g.route(a, b).edges]
        unusable += bool(shut & set(walk))
        longer.append(sum(length[e] for e in wheel) / sum(length[e] for e in walk) - 1)

    point = "ST_SetSRID(ST_MakePoint(%s, %s), 4326)"
    near = f"SELECT id FROM nodes WHERE wheel_ok ORDER BY geom <-> {point} LIMIT 1"
    snap = {}
    for name, on in (("without_index", "off"), ("with_index", "on")):
        for s in ("enable_indexscan", "enable_bitmapscan", "enable_indexonlyscan"):
            conn.execute(f"SET {s} = {on}")
        snap[name + "_ms"] = round(st.median(
            timed(lambda a=a: conn.execute(near, pts[a][::-1]).fetchone())[1] for a, _ in pairs[:60]) * 1e3, 2)

    n, e = (conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("nodes", "edges"))
    report = {
        "machine": {"cpus": os.cpu_count(), "python": platform.python_version()},
        "map": {"nodes": n, "edges": e, "edges_impassable_for_wheelchairs": len(shut)},
        "requests": {"count": len(times), "status_codes": codes, "ms": ms(times), "load_graph_ms": round(cold * 1e3)},
        "search": {"pairs": 200, "different_cost_from_dijkstra": wrong, "a_star_ms": ms(fast), "dijkstra_ms": ms(slow),
                   "a_star_nodes_explored": st.median(seen_f), "dijkstra_nodes_explored": st.median(seen_s)},
        "nearest_street_query": snap,
        "accessibility": {"pairs": len(pairs), "shortest_walking_routes_a_wheelchair_cannot_use": unusable,
                          "extra_distance_of_accessible_route_median": round(st.median(longer), 4)},
    }
    out = Path(__file__).with_name("results") / "leipzig.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
