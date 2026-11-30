import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

from blendworks_bridge.packs.machines.cam_profile import make_lobe
from blendworks_bridge.packs.machines.engine_design import DesignError, build_design
from blendworks_bridge.packs.machines.engine_sources import RULES, SOURCES
from blendworks_bridge.packs.machines.front_stack import chain_pitch, crank_teeth
from blendworks_bridge.packs.machines.valve_layout import bank_sides

FOUR = dict(layout="inline", cylinders=4, displacement=0.0016)
EIGHT = dict(layout="v", cylinders=8, displacement=0.005)


def close(actual, expected, tolerance=1e-9):
    assert abs(actual - expected) <= tolerance, (actual, expected)


def test_every_rule_is_cited_and_its_default_sits_in_its_range(bridge):
    for name, rule in RULES.items():
        assert rule.source in SOURCES, name
        assert rule.low <= rule.value <= rule.high, name
    for args in (FOUR, EIGHT):
        design = build_design(**args)
        for name, used in design.rules.items():
            low, high = used["range"]
            assert low <= used["value"] <= high, name


def test_a_four_and_a_v8_follow_the_same_dimension_rules(bridge):
    for args, litres in ((FOUR, 1.6), (EIGHT, 5.0)):
        design = build_design(**args)
        close(design.displacement * 1000.0, litres, 1e-9)
        close(design.bore / design.stroke, RULES["bore_stroke_ratio"].value)
        close(design.rod_length / design.crank_radius, RULES["rod_crank_ratio"].value)
        close(design.deck_height, design.crank_radius + design.rod_length + design.compression_height + design.deck_clearance)
        close(design.compression_height, RULES["compression_height_ratio"].value * design.bore)
        close(design.main_journal, RULES["main_journal_ratio"].value * design.bore)
        close(design.intake_valve, RULES["intake_valve_ratio_4"].value * design.bore)
        close(design.exhaust_valve, RULES["exhaust_valve_ratio_4"].value * design.bore)
        close(design.intake_lift, RULES["lift_ratio"].value * design.intake_valve)
        assert design.bore_spacing >= RULES["bore_spacing_ratio"].value * design.bore - 1e-12
        assert design.web >= RULES["web_ratio"].value * design.bore - 0.0002 - 1e-12
        close(design.main_width + 2.0 * design.web + design.banks * design.pin_width + 0.0004, design.bore_spacing, 1e-12)
        swept = math.pi / 4.0 * design.bore ** 2 * design.stroke
        close(design.clearance_volume, swept / (design.compression_ratio - 1.0))


def test_the_chamber_and_crown_give_the_compression_ratio(bridge):
    for args in (FOUR, EIGHT, dict(FOUR, compression_ratio=9.0)):
        design = build_design(**args)
        radius = design.bore / 2.0
        gap = math.pi * radius ** 2 * (design.deck_clearance + design.gasket)
        crown = math.pi * design.dome_radius ** 2 * design.dome_height
        clearance = design.roof_volume + gap - crown
        swept = math.pi / 4.0 * design.bore ** 2 * design.stroke
        close((swept + clearance) / clearance, design.compression_ratio, 1e-9)


def test_the_firing_order_sets_the_crank_throws(bridge):
    four = build_design(**FOUR)
    assert {c.number: c.pin_angle for c in four.layout_of} == {1: 0.0, 2: 180.0, 3: 180.0, 4: 0.0}
    eight = build_design(**EIGHT)
    throws = {}
    for cylinder in eight.layout_of:
        throws.setdefault(cylinder.throw, set()).add(round(cylinder.pin_angle, 6))
    assert all(len(pins) == 1 for pins in throws.values()), throws
    angles = sorted(pins.pop() for pins in throws.values())
    assert [round(b - a, 6) for a, b in zip(angles, angles[1:])] == [90.0, 90.0, 90.0]
    six = build_design(layout="v", cylinders=6, bank_angle=60.0, displacement=0.0036)
    split = {cylinder.throw: [] for cylinder in six.layout_of}
    for cylinder in six.layout_of:
        split[cylinder.throw].append(cylinder.pin_angle)
    assert all(a != b for a, b in split.values()), split
    for cylinder in eight.layout_of + six.layout_of:
        close((cylinder.pin_angle - cylinder.fires_at - cylinder.bank_angle) % 360.0, 0.0, 1e-9)


def test_impossible_designs_are_refused_with_the_reason(bridge):
    for args, words in ((dict(layout="v", cylinders=5), "cylinders"), (dict(FOUR, firing_order=(1, 2, 2, 4)), "every cylinder"),
                        (dict(FOUR, firing_order=(2, 1, 3, 4)), "starts with cylinder 1"), (dict(FOUR, valves=3), "2 or 4"),
                        (dict(FOUR, bore=0.05, stroke=0.12, rod_length=0.1), "twice the crank radius")):
        try:
            build_design(**args)
        except DesignError as error:
            assert words in str(error), (args, error)
        else:
            raise AssertionError(f"{args} was accepted")
    assert "cylinders" in bridge.refuse("engine", "bad_args", layout="v", cylinders=4)
    assert "every cylinder" in bridge.refuse("engine", "bad_args", firing_order=[1, 3, 3, 2])


def test_cam_lobes_are_convex_with_the_cited_nose_and_buckets_cover_the_contact(bridge):
    for args in (FOUR, EIGHT, dict(FOUR, valves=2)):
        design = build_design(**args)
        for side in bank_sides(design, 0).values():
            assert side.lobe.curvature_radius() >= RULES["nose_radius"].value - 1e-6, side.name
            assert side.bucket / 2.0 > side.lobe.contact_offset(), side.name
            close(side.lobe.cam_lift(0.0), side.lift + design.valve_lash, 1e-12)
            assert side.lobe.cam_lift(side.lobe.half_duration + 1.0) == 0.0
    lobe = make_lobe(0.008, 240.0, 0.003)
    assert lobe.cam_lift(lobe.half_duration * 0.5) < 0.008


def test_the_timing_drive_turns_the_cams_at_half_crank_speed(bridge):
    for args in (FOUR, EIGHT):
        design = build_design(**args)
        teeth = crank_teeth(design)
        assert chain_pitch(design) in (0.006, 0.008, 0.009525)
        assert teeth >= 18
        sides = bank_sides(design, 0)
        for side in sides.values():
            close(side.lobe.cam_lift(720.0 / 2.0), side.lobe.cam_lift(0.0), 1e-12)


run(globals())
