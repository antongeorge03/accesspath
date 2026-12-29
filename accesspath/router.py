"""The street graph in memory, and A* over it.

The search is A* with three changes for accessibility:
1. Cost is metres x a difficulty factor, not just metres.
2. Edges that are impassable for this traveller do not exist for the search.
3. Live reports close nodes or edges per request, without touching the graph.

The estimate of the remaining cost is the straight-line distance. Every factor is
at least 1.0, so the estimate is never too high, which is exactly the condition
A* needs to return the best route and not merely a good one.
"""

from dataclasses import dataclass
from heapq import heappop, heappush
from math import cos, hypot, radians

import psycopg

SAFETY = 0.998  # flattening the globe is off by a little; stay below the true distance
PROFILES = ("wheelchair", "walking")


@dataclass(frozen=True)
class Path:
    edges: list[tuple[int, bool]]  # edge id, and whether it is followed from a to b
    cost: float
    explored: int


class Graph:
    def __init__(self, nodes, edges):
        """nodes: (id, lon, lat). edges: (id, a, b, length, wheel_factor, walk_factor)."""
        nodes = list(nodes)
        mid = sum(n[2] for n in nodes) / max(1, len(nodes))
        kx, ky = 111_195.08 * cos(radians(mid)), 111_195.08
        self.index = {n[0]: i for i, n in enumerate(nodes)}
        self.xy = [(n[1] * kx, n[2] * ky) for n in nodes]
        self.near = {p: [[] for _ in nodes] for p in PROFILES}
        for eid, a, b, length, wheel, walk in edges:
            i, j = self.index[a], self.index[b]
            # A curve is never shorter than the straight line, but rounding could say so.
            length = max(length, self._line(i, j))
            for profile, factor in (("wheelchair", wheel), ("walking", walk)):
                if factor is not None:
                    self.near[profile][i].append((j, length * factor, eid, True))
                    self.near[profile][j].append((i, length * factor, eid, False))

    @classmethod
    def from_db(cls, conn: psycopg.Connection) -> "Graph":
        return cls(conn.execute("SELECT id, ST_X(geom), ST_Y(geom) FROM nodes").fetchall(),
                   conn.execute("SELECT id, a, b, length_m, wheel_factor, walk_factor FROM edges").fetchall())

    def _line(self, i: int, j: int) -> float:
        (x1, y1), (x2, y2) = self.xy[i], self.xy[j]
        return hypot(x1 - x2, y1 - y2) * SAFETY

    def route(self, start: int, goal: int, profile: str = "wheelchair", shut_nodes=frozenset(),
              shut_edges=frozenset(), estimate: bool = True) -> Path | None:
        """Best path between two node ids, or None. estimate=False gives plain Dijkstra."""
        near, xy = self.near[profile], self.xy
        s, g = self.index[start], self.index[goal]
        shut = {self.index[n] for n in shut_nodes if n in self.index}
        if s in shut or g in shut:
            return None
        gx, gy = xy[g]
        k = SAFETY if estimate else 0.0
        cost, came, done = {s: 0.0}, {}, set()
        heap = [(0.0, s)]
        while heap:
            _, i = heappop(heap)
            if i == g:
                edges, n = [], g
                while n != s:
                    n, eid, forward = came[n]
                    edges.append((eid, forward))
                return Path(edges[::-1], cost[g], len(done))
            if i in done:
                continue
            done.add(i)
            base = cost[i]
            for j, step, eid, forward in near[i]:
                c = base + step
                if j in done or j in shut or eid in shut_edges or c >= cost.get(j, 1e18):
                    continue
                cost[j] = c
                came[j] = (i, eid, forward)
                x, y = xy[j]
                heappush(heap, (c + hypot(x - gx, y - gy) * k, j))
        return None
