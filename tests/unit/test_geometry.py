from itertools import combinations
from math import cos, sin

import pytest

from racksmith.geometry import PRESETS, DesignError, build_manifest, measure_fit
from racksmith.schema import Config, Tote, mm
from racksmith.transforms import corners


SCENARIOS = [
    {},
    {"storage": "mixed", "quantity": 6},
    {"storage": "shelves", "shelves": {"bays": 2, "width": 34, "depth": 28, "levels": 4}},
    {"storage": "shelves", "width": 140, "depth": 62, "shelves": {"bays": 3, "width": 34, "levels": 2},
     "bench": {"enabled": True, "height": 36, "depth": 55, "overhang": 0.75}},
    {"preset": "57", "quantity": 6, "depth": 51},
    {"preset": "57", "quantity": 6, "orientation": "long", "width": 102},
    {"storage": "mixed", "quantity": 2, "depth": 42, "shelves": {"side": "left", "depth": 39, "levels": 2}},
    {"preset": "custom", "quantity": 4, "tote": {"height": 2, "lid_height": 1.25}},
]


def overlaps(a, b):
    # All manifest members currently rotate only about Y-up's perpendicular depth axis.
    def interval(points, axis):
        projected = [sum(p * q for p, q in zip(point, axis)) for point in points]
        return min(projected), max(projected)
    left, right = list(corners(a)), list(corners(b))
    axes = [(0, 0, 1)]
    for part in (a, b):
        angle = part.rotation[2]
        axes.extend(((cos(angle), sin(angle), 0), (-sin(angle), cos(angle), 0)))
    return all(min(hi_a, hi_b) - max(lo_a, lo_b) > 0.0001
               for (lo_a, hi_a), (lo_b, hi_b) in ((interval(left, axis), interval(right, axis)) for axis in axes))


@pytest.mark.parametrize("preset", PRESETS)
def test_tote_presets_and_runner_math(preset):
    config = Config(preset=preset)
    for orientation in ("short", "long"):
        fit = measure_fit(config.model_copy(update={"orientation": orientation}))
        assert fit.gap == pytest.approx(fit.body_across + mm(fit.tote.clearance))
        assert fit.bearing == pytest.approx((fit.lip_across - fit.gap) / 2)
        assert fit.across == mm(PRESETS[preset]["width" if orientation == "short" else "depth"])


def test_runner_override_and_bearing_warning():
    manifest = build_manifest(Config(gap_override=18.75))
    assert manifest.bearing == pytest.approx(mm(0.3))
    assert any("below ⅜ in" in warning for warning in manifest.warnings)
    with pytest.raises(DesignError, match="narrower"):
        build_manifest(Config(gap_override=16))
    with pytest.raises(DesignError, match="cannot span"):
        build_manifest(Config(gap_override=20))


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_manifest_is_stable_within_bounds_and_collision_free(scenario):
    config = Config.model_validate(scenario)
    manifest = build_manifest(config)
    assert manifest == build_manifest(Config.model_validate_json(config.model_dump_json()))
    assert len({part.id for part in manifest.parts}) == len(manifest.parts)
    extent = list(zip(*(point for part in manifest.parts for point in corners(part))))
    for i, limit in enumerate((config.width, config.height, config.depth)):
        assert min(extent[i]) == pytest.approx(0, abs=0.0001)
        assert max(extent[i]) == pytest.approx(manifest.dimensions[i], abs=0.0001)
        assert manifest.dimensions[i] <= mm(limit) + 0.0001
    assert not [(a.id, b.id) for a, b in combinations(manifest.parts, 2) if overlaps(a, b)]
    assert sum(part.material == "lid" for part in manifest.parts) == manifest.tote_count
    for part in manifest.parts:
        if part.material == "lumber":
            assert part.cut_size[1:] == pytest.approx((mm(3.5), mm(1.5)))


def test_layout_modes_and_impossible_space():
    normal = build_manifest(Config())
    assert (normal.rows, normal.columns, normal.tote_count) == (4, 3, 12)
    for mode in ("auto", "compact", "low", "manual", "capacity"):
        plan = build_manifest(Config(layout=mode, width=120))
        assert plan.capacity >= 12
        assert plan.tote_count == (plan.capacity if mode == "capacity" else 12)
    with pytest.raises(DesignError, match="No layout"):
        build_manifest(Config(width=20, height=20))
    with pytest.raises(DesignError, match="depth"):
        build_manifest(Config(preset="57"))
    with pytest.raises(DesignError, match="fewer slots"):
        build_manifest(Config(layout="manual", rows=1, columns=1))


def test_round_trip_custom_measurements():
    config = Config(preset="custom", tote=Tote(), orientation="long", quantity=2, depth=45)
    assert Config.model_validate_json(config.model_dump_json()) == config


def test_every_worktop_seam_lands_on_support():
    config = Config.model_validate(SCENARIOS[3])
    manifest = build_manifest(config)
    tops = [part for part in manifest.parts if part.description == "Workbench panel"]
    supports = [
        part for part in manifest.parts
        if part.material == "lumber" and abs(part.position[1] + part.dimensions[1] / 2 - (manifest.dimensions[1] - mm(0.75))) < 0.01
    ]
    assert len(tops) == 6
    for a, b in combinations(tops, 2):
        for axis in (0, 2):
            other = 2 - axis
            left = a.position[axis] + a.dimensions[axis] / 2
            right = b.position[axis] - b.dimensions[axis] / 2
            if axis == 0 and abs(left - right) < 0.001 and a.position[other] == b.position[other]:
                assert any(abs(p.position[axis] - left) < 0.001 for p in supports)
            if axis == 2 and abs(left - right) < 0.001 and a.position[other] == b.position[other]:
                assert any(p.description == "Workbench seam blocking" and abs(p.position[axis] - left) < 0.001 for p in supports)
