"""Turns OpenStreetMap tags into cost per metre.

A factor of 1.0 is a smooth, flat path. Higher means the route may go that many
times further to avoid it. None means impassable. Factors are never below 1.0:
A* relies on that to stay correct (see router.py).
"""

import re

SKIP = {"motorway", "motorway_link", "trunk", "trunk_link", "construction", "proposed", "raceway", "platform",
        "razed", "abandoned", "racetrack", "bus_stop", "rest_area", "corridor", "via_ferrata"}
SURFACE = {
    **dict.fromkeys(("asphalt", "paved", "concrete", "paving_stones", "concrete:plates", "metal", "tartan"), 1.0),
    **dict.fromkeys(("compacted", "fine_gravel", "wood", "concrete:lanes"), 1.2),
    **dict.fromkeys(("sett", "bricks", "grass_paver"), 1.6),
    **dict.fromkeys(("cobblestone", "unhewn_cobblestone", "gravel", "pebblestone", "unpaved"), 2.5),
    **dict.fromkeys(("ground", "dirt", "earth", "grass", "clay"), 3.0),
    **dict.fromkeys(("sand", "mud"), None),
}
SMOOTHNESS = {"bad": 2.0, **dict.fromkeys(("very_bad", "horrible", "very_horrible", "impassable"), None)}
BARRIERS = {"cycle_barrier", "turnstile", "full-height_turnstile", "kissing_gate", "stile", "block", "jump",
            "fallen_tree"}
BUSY = {"primary", "primary_link", "secondary", "secondary_link"}


def walkable(t: dict) -> bool:
    if t.get("highway") in SKIP or "highway" not in t or t.get("area") == "yes":
        return False
    if t.get("foot") in ("no", "private", "use_sidepath"):
        return False
    return t.get("access") not in ("no", "private") or t.get("foot") in ("yes", "designated", "permissive")


def walk_factor(t: dict) -> float:
    return {"steps": 1.3}.get(t["highway"], 1.2 if t["highway"] in BUSY else 1.0)


def slope(value: str | None) -> float | None:
    """'6%' or '-6 %' -> 6.0; 'up' and other words -> None."""
    m = re.fullmatch(r"\s*[-+]?(\d+(?:\.\d+)?)\s*%\s*", value or "")
    return float(m[1]) if m else None


def wheel_factor(t: dict) -> float | None:
    if t.get("wheelchair") == "no":
        return None
    if t["highway"] == "steps":
        return 1.5 if "yes" in (t.get("ramp"), t.get("ramp:wheelchair")) else None
    if t.get("wheelchair") in ("yes", "designated"):
        return 1.0
    grade = slope(t.get("incline"))
    if grade is not None and grade > 8:  # steeper than the usual 1:12 limit for ramps
        return None
    # An unknown surface is probably fine in the street and probably not in the woods.
    surface = SURFACE.get(t.get("surface"), 2.0 if t["highway"] in ("path", "track", "bridleway") else 1.1)
    smooth = SMOOTHNESS.get(t.get("smoothness"), 1.0)
    if surface is None or smooth is None:
        return None
    return surface * smooth * (1.5 if grade and grade > 5 else 1.0) * (1.2 if t["highway"] in BUSY else 1.0)


def node_blocks_wheelchair(t: dict) -> bool:
    return t.get("wheelchair") == "no" or t.get("kerb") == "raised" or (
        t.get("barrier") in BARRIERS and t.get("wheelchair") != "yes")
