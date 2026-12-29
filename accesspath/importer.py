"""Loads an OpenStreetMap file into PostGIS: python -m accesspath.importer city.osm.pbf

Streets are cut at every junction, so the graph holds only places where a choice
is possible. Curves are kept in each edge's geometry.
"""

import sys
from collections import Counter
from itertools import pairwise
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

import osmium
import psycopg

from . import access
from .db import url

HERE = Path(__file__).parent


def metres(p, q) -> float:
    (x1, y1), (x2, y2) = ((radians(x), radians(y)) for x, y in (p, q))
    return 2 * 6371008.8 * asin(sqrt(sin((y2 - y1) / 2) ** 2 + cos(y1) * cos(y2) * sin((x2 - x1) / 2) ** 2))


def read(path: str):
    ways, special = [], {}
    uses = Counter()
    for o in osmium.FileProcessor(path).with_locations():
        if o.is_node():
            if len(o.tags):
                t = dict(o.tags)
                blocked, lift = access.node_blocks_wheelchair(t), t.get("highway") == "elevator"
                if blocked or lift:
                    special[o.id] = (blocked, lift)
        elif o.is_way() and "highway" in o.tags:
            t = dict(o.tags)
            pts = [(n.ref, (n.location.lon, n.location.lat)) for n in o.nodes if n.location.valid()]
            if len(pts) > 1 and access.walkable(t):
                ways.append((t, pts))
                uses.update(ref for ref, _ in pts)
                uses.update((pts[0][0], pts[-1][0]))  # ends always count as junctions
    return ways, special, uses


def split(ways, special, uses):
    nodes, edges = {}, []
    for t, pts in ways:
        wheel, walk = access.wheel_factor(t), access.walk_factor(t)
        cut = [i for i, (ref, _) in enumerate(pts) if uses[ref] > 1 or ref in special]
        for i, j in pairwise(cut):
            part = pts[i:j + 1]
            a, b = part[0], part[-1]
            if a[0] == b[0]:
                continue  # a loop back to the same corner is never useful
            shut = any(special.get(ref, (False,))[0] for ref in (a[0], b[0]))
            nodes[a[0]], nodes[b[0]] = a[1], b[1]
            edges.append((a[0], b[0], sum(metres(p, q) for (_, p), (_, q) in pairwise(part)), t["highway"],
                          t.get("name"), t.get("surface"), None if shut else wheel, walk,
                          "SRID=4326;LINESTRING(" + ",".join(f"{x} {y}" for _, (x, y) in part) + ")"))
    return nodes, edges


def main_part(edges, column: int) -> set[int]:
    """Nodes of the largest connected piece, using only edges passable in this column."""
    near: dict[int, list[int]] = {}
    for e in edges:
        if e[column] is not None:
            near.setdefault(e[0], []).append(e[1])
            near.setdefault(e[1], []).append(e[0])
    best, seen = set(), set()
    for start in near:
        if start in seen:
            continue
        piece, todo = {start}, [start]
        while todo:
            for n in near[todo.pop()]:
                if n not in piece:
                    piece.add(n)
                    todo.append(n)
        seen |= piece
        best = max(best, piece, key=len)
    return best


def load(path: str, conn: psycopg.Connection) -> dict:
    ways, special, uses = read(path)
    nodes, edges = split(ways, special, uses)
    wheel, walk = main_part(edges, 6), main_part(edges, 7)
    with conn.transaction():  # the old map stays in use until the new one is complete
        conn.execute((HERE / "schema.sql").read_text())
        with conn.cursor().copy("COPY nodes (id, geom, elevator, wheel_ok, walk_ok) FROM STDIN") as c:
            for i, (x, y) in nodes.items():
                c.write_row((i, f"SRID=4326;POINT({x} {y})", special.get(i, (0, False))[1], i in wheel, i in walk))
        with conn.cursor().copy("COPY edges (a, b, length_m, kind, name, surface, wheel_factor, walk_factor, geom) "
                                "FROM STDIN") as c:
            for e in edges:
                c.write_row(e)
        conn.execute((HERE / "indexes.sql").read_text())
    conn.autocommit = True
    conn.execute("ANALYZE nodes")
    conn.execute("ANALYZE edges")
    return {"nodes": len(nodes), "edges": len(edges), "impassable_for_wheelchairs": sum(e[6] is None for e in edges),
            "elevators": sum(special.get(i, (0, False))[1] for i in nodes),
            "wheelchair_nodes": len(wheel), "walking_nodes": len(walk)}


if __name__ == "__main__":
    with psycopg.connect(url()) as conn:
        print(load(sys.argv[1], conn))
