import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from blendworks_bridge.core.handler import Context
from blendworks_bridge.core.registry import COMMANDS
from blendworks_bridge.core.schema import validate
from blendworks_bridge.packs.machines.engine_build import make_engine
from blendworks_bridge.packs.machines.engine_checks import collisions, crown_heights, valve_clearance
from blendworks_bridge.packs.machines.engine_pose import pose_engine
from blendworks_bridge.packs.machines.valve_layout import valve_lift

CYCLE = [90.0 * step for step in range(8)]
OVERLAP = [360.0 + 10.0 * step for step in range(-6, 7)] + [10.0 * step for step in range(-6, 7)]


def built(bridge, **args):
    return make_engine(Context(bridge.handler, None), validate(COMMANDS["engine"].schema, dict({"materials": False}, **args)))[0]


def crank_slider(radius, rod, angle):
    return radius * math.cos(angle) + math.sqrt(rod ** 2 - radius ** 2 * math.sin(angle) ** 2)


def test_pistons_follow_the_analytic_crank_slider_in_the_clip(bridge):
    engine = built(bridge, revolutions=1, frames_per_turn=24)
    design = engine.design
    scene = bpy.context.scene
    for frame in range(0, 25, 3):
        scene.frame_set(frame)
        crank_angle = 15.0 * frame
        for cylinder in design.layout_of:
            piston = engine.parts[f"piston_{cylinder.number}"]
            axis = piston.matrix_basis.to_3x3().col[2]
            travel = piston.matrix_basis.translation.dot(axis)
            expected = crank_slider(design.crank_radius, design.rod_length, math.radians(cylinder.pin_angle - crank_angle - cylinder.bank_angle))
            assert abs(travel - expected) < 2e-6, (frame, cylinder.number, travel, expected)
            assert abs(piston.matrix_basis.translation.x - cylinder.x) < 1e-6
    for cylinder in design.layout_of:
        scene.frame_set(0)
        pose_engine(engine.movers, cylinder.fires_at)
        piston = engine.parts[f"piston_{cylinder.number}"]
        top = piston.matrix_basis.translation.dot(piston.matrix_basis.to_3x3().col[2])
        assert abs(top - design.crank_radius - design.rod_length) < 1e-6, cylinder.number


def test_cams_turn_once_per_two_crank_turns_and_lift_the_valves_by_their_profile(bridge):
    engine = built(bridge)
    design = engine.design
    for key, obj in engine.parts.items():
        if engine.roles[key] == "camshaft":
            mover = dict((id(o), m) for o, m in engine.movers)[id(obj)]
            start, half, full = mover(0.0), mover(360.0), mover(720.0)
            assert all(abs(a - b) < 1e-6 for row_a, row_b in zip(start, full) for a, b in zip(row_a, row_b)), key
            turned = start.to_3x3().inverted() @ half.to_3x3()
            assert abs(abs(turned.to_euler().x) - math.pi) < 1e-6, key
    sides = engine.sides[0]
    cylinder = design.layout_of[0]
    peak = cylinder.fires_at + sides["intake"].centre
    assert abs(valve_lift(sides["intake"], cylinder, peak, design.valve_lash) - design.intake_lift) < 1e-9
    assert valve_lift(sides["intake"], cylinder, cylinder.fires_at + 180.0, design.valve_lash) == 0.0
    assert valve_lift(sides["exhaust"], cylinder, cylinder.fires_at + 90.0, design.valve_lash) == 0.0


def test_no_part_collides_over_a_cycle_on_an_inline_four(bridge):
    engine = built(bridge)
    found = collisions(Context(bridge.handler, None), engine, CYCLE)
    assert found == [], found[:5]


def test_no_part_collides_over_a_cycle_on_a_v8(bridge):
    engine = built(bridge, layout="v", cylinders=8, displacement=5.0)
    found = collisions(Context(bridge.handler, None), engine, CYCLE[::2])
    assert found == [], found[:5]


def test_valves_clear_the_pistons_and_crowns_stay_under_the_deck(bridge):
    for args in ({}, {"layout": "v", "cylinders": 8, "displacement": 5.0}):
        engine = built(bridge, **args)
        design = engine.design
        gap = valve_clearance(Context(bridge.handler, None), engine, OVERLAP)
        assert gap > 0.0005, (args, gap)
        highest = crown_heights(engine, [5.0 * step for step in range(144)])
        assert highest <= design.deck_height - design.deck_clearance + 1e-9, (args, highest)
        assert design.dome_height < design.roof_height, args
        bridge.ok("new_scene")


run(globals())
