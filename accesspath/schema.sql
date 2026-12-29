CREATE EXTENSION IF NOT EXISTS postgis;

-- "public." matters: the postgis Docker image has a table of its own called tiger.edges.
DROP TABLE IF EXISTS public.reports, public.edges, public.nodes;

CREATE TABLE nodes (
    id       bigint PRIMARY KEY,            -- OpenStreetMap node id
    geom     geometry(Point, 4326) NOT NULL,
    elevator boolean NOT NULL DEFAULT false,
    -- In the main connected part of the map for this kind of traveller? Routes only
    -- start and end there, so nobody is snapped onto an island they cannot leave.
    wheel_ok boolean NOT NULL DEFAULT false,
    walk_ok  boolean NOT NULL DEFAULT false
);

CREATE TABLE edges (
    id           bigserial PRIMARY KEY,
    a            bigint NOT NULL REFERENCES nodes(id),
    b            bigint NOT NULL REFERENCES nodes(id),
    length_m     real NOT NULL,
    kind         text NOT NULL,
    name         text,
    surface      text,
    wheel_factor real,                       -- cost per metre; NULL = impassable
    walk_factor  real,
    geom         geometry(LineString, 4326) NOT NULL
);

-- Live problems reported after the map was drawn.
CREATE TABLE reports (
    id         bigserial PRIMARY KEY,
    kind       text NOT NULL CHECK (kind IN ('elevator_outage', 'missing_curb_ramp', 'blocked_path')),
    node_id    bigint REFERENCES nodes(id),
    edge_id    bigint REFERENCES edges(id),
    note       text,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    CHECK (num_nonnulls(node_id, edge_id) = 1)
);
