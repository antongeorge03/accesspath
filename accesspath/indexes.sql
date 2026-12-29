-- Built after loading, which is much faster than updating them row by row.
CREATE INDEX nodes_wheel    ON nodes USING gist (geom) WHERE wheel_ok;
CREATE INDEX nodes_walk     ON nodes USING gist (geom) WHERE walk_ok;
CREATE INDEX nodes_elevator ON nodes USING gist (geom) WHERE elevator;
CREATE INDEX edges_geom     ON edges USING gist (geom);
CREATE INDEX reports_active ON reports (expires_at);
