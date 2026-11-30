"""Prop families: cited default sizes inside their stated ranges, seeded variants that differ and stay in range, and overrides."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from blendworks_bridge.packs.products.prop_standards import NECK_FINISHES, SOURCES, STOOL_HEIGHTS, TYPES, ranges_of
from blendworks_bridge.packs.products.prop_threads import finish_sizes
from blendworks_bridge.packs.products.prop_variants import resolve

SEEDS = range(12)
CITED = {
    ("furniture/chair", "seat_height"): (0.42, 0.48),
    ("furniture/table", "height"): (0.72, 0.76),
    ("furniture/stool", "seat_height"): (0.42, 0.48),
    ("tool/hammer", "grip_width"): (0.028, 0.038),
    ("tool/screwdriver", "handle_diameter"): (0.025, 0.04),
    ("container/bottle", "volume"): (0.33, 1.0),
    ("container/bucket", "grip_diameter"): (0.025, 0.04),
}


def test_every_default_sits_inside_its_cited_range(bridge):
    for kind, spec in TYPES.items():
        defaults = resolve(kind, None, {}, {})
        for name, param in defaults.ranges.items():
            assert param.source in SOURCES, (kind, name, param.source)
            assert param.low <= param.high, (kind, name)
            assert param.low <= defaults[name] <= param.high, (kind, name, defaults[name], param)
        for name, options in spec["styles"].items():
            assert defaults.style(name) == options[0], (kind, name)
    for (kind, name), (low, high) in CITED.items():
        value = resolve(kind, None, {}, {})[name]
        assert low <= value <= high, (kind, name, value)
    assert STOOL_HEIGHTS["bar"].low >= 0.74 and STOOL_HEIGHTS["counter"].high <= 0.66


def test_neck_finishes_follow_the_gpi_sizes(bridge):
    for name, (nominal, per_inch) in NECK_FINISHES.items():
        sizes = finish_sizes(nominal, per_inch)
        assert abs(sizes["T"] - (int(name.split("-")[0]) / 1000.0 - 0.0005)) < 1e-9, name
        assert abs(sizes["T"] - sizes["E"] - 2 * 0.00137) < 1e-9, name
        assert abs(sizes["pitch"] - 0.0254 / per_inch) < 1e-12, name
        assert sizes["H"] == (0.0106 if nominal < 0.055 else 0.0127), name


def test_seeded_variants_differ_and_stay_inside_the_ranges(bridge):
    for kind, spec in TYPES.items():
        seen = set()
        for seed in SEEDS:
            variant = resolve(kind, seed, {}, {})
            assert variant.ranges == ranges_of(kind, variant.styles), kind
            for name, param in variant.ranges.items():
                assert param.low <= variant[name] <= param.high, (kind, seed, name, variant[name], param)
            for name, options in spec["styles"].items():
                assert variant.style(name) in options, (kind, seed, name)
            seen.add((tuple(sorted(variant.styles.items(), key=str)), tuple(round(value, 6) for value in variant.dims.values())))
            again = resolve(kind, seed, {}, {})
            assert again.dims == variant.dims and again.styles == variant.styles, (kind, seed)
        assert len(seen) == len(SEEDS), (kind, len(seen))
        moving = [name for name, param in resolve(kind, 0, {}, {}).ranges.items() if param.high > param.low]
        values = {name: {round(resolve(kind, seed, {}, {})[name], 6) for seed in SEEDS} for name in moving}
        assert all(len(found) > 1 for found in values.values()), (kind, {name: len(found) for name, found in values.items()})


def test_every_dimension_and_style_can_be_overridden(bridge):
    chair = resolve("furniture/chair", 3, {"seat_height": 0.5, "back_rake": 10.0}, {"back": "spindles", "wood": "walnut"})
    assert chair["seat_height"] == 0.5 and chair["back_rake"] == 10.0
    assert chair.style("back") == "spindles" and chair.style("wood") == "walnut"
    stool = resolve("furniture/stool", None, {}, {"height_class": "bar"})
    assert STOOL_HEIGHTS["bar"].low <= stool["seat_height"] <= STOOL_HEIGHTS["bar"].high
    club = resolve("tool/hammer", None, {}, {"style": "club"})
    assert club.ranges["head_mass"].low >= 0.9 and club["head_mass"] >= 0.9


def test_impossible_overrides_are_refused(bridge):
    for kind, dimensions, styles, words in (
        ("furniture/chair", {"seat_height": 5.0}, {}, "outside the buildable range"),
        ("furniture/chair", {"wingspan": 1.0}, {}, "has no dimension wingspan"),
        ("furniture/table", {}, {"leg": "cabriole"}, "style leg of furniture/table is one of"),
        ("tool/wrench", {}, {"colour": "red"}, "has no style colour"),
    ):
        try:
            resolve(kind, 1, dimensions, styles)
        except Exception as error:
            assert words in str(error), (kind, str(error))
        else:
            raise AssertionError(f"{kind} accepted {dimensions} {styles}")


def test_the_command_builds_a_variant_and_refuses_a_wrong_style(bridge):
    result = bridge.ok("prop_family", family="tool/wrench", name="spanner", seed=4, materials=False)
    assert result["variant"]["seed"] == 4 and result["parts"][0]["name"] == "spanner_wrench"
    message = bridge.refuse("prop_family", "bad_args", family="tool/wrench", name="other", styles={"style": "socket"})
    assert "style style of tool/wrench is one of" in str(message), message
    bridge.refuse("prop_family", "bad_args", family="tool/wrench", name="third", dimensions={"seat_height": 0.45})


run(globals())
