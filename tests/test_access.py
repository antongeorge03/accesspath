import pytest

from accesspath.access import SMOOTHNESS, SURFACE, slope, walkable, wheel_factor


@pytest.mark.parametrize("tags,expected", [
    ({"highway": "footway", "surface": "asphalt"}, 1.0),
    ({"highway": "steps"}, None),
    ({"highway": "steps", "ramp:wheelchair": "yes"}, 1.5),
    ({"highway": "footway", "wheelchair": "no"}, None),
    ({"highway": "footway", "surface": "asphalt", "incline": "10%"}, None),
    ({"highway": "footway", "surface": "asphalt", "incline": "-6 %"}, 1.5),
    ({"highway": "footway", "surface": "asphalt", "incline": "up"}, 1.0),
    ({"highway": "footway", "surface": "sand"}, None),
    ({"highway": "footway", "surface": "cobblestone", "wheelchair": "yes"}, 1.0),
])
def test_wheel_factor(tags, expected):
    assert wheel_factor(tags) == expected


def test_no_factor_is_below_one():
    """A* is only guaranteed to find the best route while this holds."""
    kinds = ("footway", "steps", "path", "primary", "service")
    for h in kinds:
        for s in (None, *SURFACE):
            for m in (None, *SMOOTHNESS):
                f = wheel_factor({"highway": h, "surface": s, "smoothness": m})
                assert f is None or f >= 1


def test_walkable():
    assert walkable({"highway": "footway"})
    assert not walkable({"highway": "motorway"}) and not walkable({"building": "yes"})
    assert not walkable({"highway": "service", "access": "private"})
    assert walkable({"highway": "service", "access": "private", "foot": "yes"})
    assert slope("7.5%") == 7.5 and slope("steep") is None and slope(None) is None
