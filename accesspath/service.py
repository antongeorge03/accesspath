"""Everything between the HTTP layer and the search: snapping, reports, directions."""

import psycopg
from psycopg.rows import dict_row

from .router import Graph

MAX_SNAP_M = 300
SPEED = {"wheelchair": 1.0, "walking": 1.35}  # metres per second
REPORT_HOURS = {"elevator_outage": 24, "missing_curb_ramp": 24 * 30, "blocked_path": 24}
_OK = {"wheelchair": "wheel_ok", "walking": "walk_ok"}
_POINT = "ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)"


class Problem(Exception):
    """Something the caller can fix; shown to them as is."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class Service:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn
        self.graph = Graph.from_db(conn)

    def _nearest(self, table: str, where: str, lat: float, lon: float) -> dict | None:
        # <-> walks the spatial index outwards from the point. It compares in degrees, which
        # distort east-west, so take the few closest and pick by true distance in metres.
        return self.conn.cursor(row_factory=dict_row).execute(
            f"""SELECT id, ST_Distance(geom::geography, {_POINT}::geography) AS metres FROM (
                    SELECT id, geom FROM {table} WHERE {where} ORDER BY geom <-> {_POINT} LIMIT 8) near
                ORDER BY metres LIMIT 1""", {"lat": lat, "lon": lon}).fetchone()

    def snap(self, lat: float, lon: float, profile: str, what: str) -> int:
        n = self._nearest("nodes", _OK[profile], lat, lon)
        if n is None or n["metres"] > MAX_SNAP_M:
            raise Problem(422, f"the {what} point is not near any mapped street")
        return n["id"]

    def route(self, start: tuple[float, float], goal: tuple[float, float], profile: str = "wheelchair") -> dict:
        a, b = self.snap(*start, profile, "start"), self.snap(*goal, profile, "end")
        shut_nodes, shut_edges = set(), set()
        if profile == "wheelchair":
            for n, e in self.conn.execute("SELECT node_id, edge_id FROM reports WHERE expires_at > now()"):
                if n is not None:
                    shut_nodes.add(n)
                else:
                    shut_edges.add(e)
        # Someone already standing at a reported spot can still leave it.
        path = self.graph.route(a, b, profile, shut_nodes - {a, b}, shut_edges)
        if path is None:
            raise Problem(404, "no accessible route between these points right now")
        reports = len(shut_nodes) + len(shut_edges)
        return {"profile": profile, "active_reports": reports, **self._describe(path, profile)}

    def _describe(self, path, profile: str) -> dict:
        rows = self.conn.cursor(row_factory=dict_row).execute(
            """SELECT e.length_m, e.kind, e.name, e.surface,
                      ST_AsText(CASE WHEN w.forward THEN e.geom ELSE ST_Reverse(e.geom) END, 6) AS line
               FROM unnest(%s::bigint[], %s::bool[]) WITH ORDINALITY AS w(id, forward, n)
               JOIN edges e USING (id) ORDER BY w.n""",
            ([e for e, _ in path.edges], [f for _, f in path.edges])).fetchall()
        line, steps = [], []
        for r in rows:
            pts = [[float(v) for v in p.split()] for p in r["line"][len("LINESTRING("):-1].split(",")]
            line += pts[1:] if line else pts
            label = r["name"] or {"steps": "steps", "footway": "footpath"}.get(r["kind"], r["kind"].replace("_", " "))
            if steps and steps[-1]["on"] == label and steps[-1]["surface"] == r["surface"]:
                steps[-1]["metres"] += r["length_m"]
            else:
                steps.append({"on": label, "surface": r["surface"], "metres": r["length_m"]})
        total = sum(r["length_m"] for r in rows)
        for s in steps:
            s["metres"] = round(s["metres"])
        return {"metres": round(total), "minutes": round(total / SPEED[profile] / 60, 1), "steps": steps,
                "geometry": {"type": "LineString", "coordinates": line}}

    def report(self, kind: str, lat: float, lon: float, note: str | None = None) -> dict:
        if kind not in REPORT_HOURS:
            raise Problem(422, f"kind must be one of {sorted(REPORT_HOURS)}")
        if kind == "blocked_path":
            hit, column = self._nearest("edges", "wheel_factor IS NOT NULL", lat, lon), "edge_id"
        else:
            where = "elevator" if kind == "elevator_outage" else "wheel_ok"
            hit, column = self._nearest("nodes", where, lat, lon), "node_id"
        if hit is None or hit["metres"] > 50:
            raise Problem(422, "nothing on the map within 50 m of that point matches this report")
        row = self.conn.cursor(row_factory=dict_row).execute(
            f"INSERT INTO reports (kind, {column}, note, expires_at) "
            "VALUES (%s, %s, %s, now() + make_interval(hours => %s)) RETURNING id, kind, expires_at",
            (kind, hit["id"], (note or "")[:500] or None, REPORT_HOURS[kind])).fetchone()
        return {**row, "expires_at": row["expires_at"].isoformat(), "matched_metres_away": round(hit["metres"])}

    def reports(self) -> list[dict]:
        return self.conn.cursor(row_factory=dict_row).execute(
            """SELECT r.id, r.kind, r.note, r.expires_at::text, ST_Y(p) AS lat, ST_X(p) AS lon
               FROM reports r LEFT JOIN nodes n ON n.id = r.node_id LEFT JOIN edges e ON e.id = r.edge_id,
                    LATERAL (SELECT coalesce(n.geom, ST_LineInterpolatePoint(e.geom, 0.5)) AS p) x
               WHERE r.expires_at > now() ORDER BY r.id DESC LIMIT 200""").fetchall()
