import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from harness import run


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def blank(bridge, name, species, length, thickness, y):
    bridge.ok("wood_stock", name=name, species=species, cut="riven", start=[-length / 2, y, 0], end=[length / 2, y, 0], width=thickness, thickness=thickness, seed=3)
    bridge.ok("wood_turn", name=name, profile="cylinder", diameter=thickness * 0.9, seed=3)


def noisy_arc(radius, sweep, spacing, noise, y, seed):
    rng = random.Random(seed)
    count = int(radius * sweep / spacing)
    return [[radius * math.cos(a) + rng.uniform(-noise, noise), y, radius * math.sin(a) + rng.uniform(-noise, noise)] for a in numpy.linspace(0.0, sweep, count)]


def test_a_rod_bent_over_a_rough_form_takes_a_fair_curve_and_keeps_its_ends(bridge):
    bridge.ok("new_scene")
    form = noisy_arc(0.45, math.pi / 2.0, 0.008, 0.002, 1.0, 4)
    blank(bridge, "hoop", "oak", 0.75, 0.03, 1.0)
    bent = bridge.ok("wood_bend", name="hoop", form=form, springback=0.0)["bend"]
    assert 0.3 < bent["tightest_radius"] < 0.55, bent
    assert 0.0 < bent["fairing"] <= 0.25 * 0.027 + 1e-6, bent
    points = world("hoop")
    ends = [numpy.array(form[0]), numpy.array(form[-1])]
    assert min(numpy.linalg.norm(points - ends[0], axis=1)) < 0.02 and min(numpy.linalg.norm(points - ends[1], axis=1)) < 0.02


def test_a_short_bump_on_the_form_is_bridged_but_a_real_tight_bend_is_kept(bridge):
    bridge.ok("new_scene")
    arc = [[0.3 * math.cos(a), 2.0, 0.3 * math.sin(a)] for a in numpy.linspace(0.0, math.pi, 80)]
    bumped = [[x, y, z + 0.004 * math.exp(-((x - 0.1) / 0.012) ** 2)] for x, y, z in arc]
    blank(bridge, "bow", "ash", 1.0, 0.025, 2.0)
    bent = bridge.ok("wood_bend", name="bow", form=bumped, springback=0.0)["bend"]
    assert bent["tightest_radius"] > 0.6 * 0.3, bent
    blank(bridge, "tight", "ash", 0.2, 0.025, 3.0)
    tight = bridge.call("wood_bend", name="tight", form=[[0.015 * math.cos(a), 3.0, 0.015 * math.sin(a)] for a in numpy.linspace(0.0, math.pi, 30)])
    assert not tight["ok"] and "breaks below a radius" in tight["error"]["message"]


def test_seven_step_cane_leaves_one_opening_in_every_square(bridge):
    bridge.ok("new_scene")
    around = math.tau * 0.16
    bridge.ok("wood_stock", name="frame", species="beech", cut="riven", start=[-around / 2 - 0.03, 2, 0], end=[around / 2 + 0.03, 2, 0], width=0.033, thickness=0.029, seed=2)
    bridge.ok("wood_shave", name="frame", shape="rect", width=0.03, thickness=0.026, edge=0.006, wander=0.0)
    bridge.ok("wood_bend", name="frame", form=[[0.16 * math.cos(a), 0.16 * math.sin(a), 0.5] for a in numpy.linspace(0, math.tau, 60, endpoint=False)], closed=True, up=[0, 0, 1])
    pitch = 0.0159
    caned = bridge.ok("wood_weave", name="cane", ring="frame", material="cane", pattern="seven_step", pitch=pitch, years=0.0)
    assert caned["strand_width"] == 0.00275
    columns = pair_centres(strand_centres(world("cane_pass1"), 0), strand_centres(world("cane_pass3"), 0))
    rows = pair_centres(strand_centres(world("cane_pass2"), 1), strand_centres(world("cane_pass4"), 1))
    cells = [numpy.array([x + pitch / 2.0, y + pitch / 2.0]) for x in columns for y in rows if math.hypot(x, y) < 0.07]
    assert len(cells) > 20
    diagonals = numpy.vstack([world("cane_pass5"), world("cane_pass6")])[:, :2]
    for cell in cells:
        assert numpy.min(numpy.linalg.norm(diagonals - cell, axis=1)) > pitch * 0.2, cell
    for name, angle, spacing in (("cane_pass1", 90.0, pitch), ("cane_pass2", 0.0, pitch), ("cane_pass3", 90.0, pitch), ("cane_pass4", 0.0, pitch),
                                 ("cane_pass5", 45.0, pitch / math.sqrt(2.0)), ("cane_pass6", -45.0, pitch / math.sqrt(2.0))):
        phases = quadrant_phases(world(name), math.radians(angle), spacing)
        assert max(phase_gap(a, b, spacing) for a in phases for b in phases) < 0.0005, (name, phases)
    open_share = seen_through([f"cane_pass{k}" for k in range(1, 7)], 0.5 + 0.05, 0.05, 0.0005)
    assert 0.2 < open_share < 0.45, open_share
    material = bpy.data.objects["cane_pass1"].data.materials[0]
    assert any(node.bl_idname == "ShaderNodeAttribute" and node.attribute_name == "strand_tone" for node in material.node_tree.nodes)
    tones = numpy.array([item.value for item in bpy.data.objects["cane_pass1"].data.attributes["strand_tone"].data])
    stems = numpy.unique(numpy.round(tones[tones > -3.0], 6))
    assert len(stems) >= 10 and numpy.std(stems) > 0.4, "each strand comes from its own stem"
    shader = next(node for node in material.node_tree.nodes if node.bl_idname == "ShaderNodeBsdfPrincipled")
    assert shader.inputs["Roughness"].is_linked, "the glaze differs between strands"
    strand = world("cane_pass1")
    assert numpy.ptp(strand[numpy.linalg.norm(strand[:, :2], axis=1) < 0.03][:, 2]) < 0.006


def quadrant_phases(points, angle, spacing):
    normal = numpy.array([-math.sin(angle), math.cos(angle)])
    phases = []
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            part = points[(points[:, 0] * sx > 0.01) & (points[:, 1] * sy > 0.01) & (numpy.linalg.norm(points[:, :2], axis=1) < 0.1)]
            offsets = numpy.sort(part[:, :2] @ normal)
            groups = numpy.split(offsets, numpy.flatnonzero(numpy.diff(offsets) > 0.002) + 1)
            centres = [group.mean() for group in groups if len(group) > 20]
            turn = numpy.exp(2j * numpy.pi * numpy.array(centres) / spacing).mean()
            phases.append(float(numpy.angle(turn)) / (2.0 * numpy.pi) * spacing % spacing)
    return phases


def phase_gap(a, b, spacing):
    gap = abs(a - b) % spacing
    return min(gap, spacing - gap)


def seen_through(names, above, half, step):
    trees = []
    for name in names:
        obj = bpy.data.objects[name]
        mesh = obj.data
        trees.append(BVHTree.FromPolygons([tuple(obj.matrix_world @ v.co) for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons]))
    grid = numpy.arange(-half, half, step)
    misses = 0
    for x in grid:
        for y in grid:
            if all(tree.ray_cast(Vector((x, y, above)), Vector((0.0, 0.0, -1.0)), 0.2)[0] is None for tree in trees):
                misses += 1
    return misses / len(grid) ** 2


def strand_centres(points, axis):
    middle = points[numpy.linalg.norm(points[:, :2], axis=1) < 0.1][:, axis]
    values = numpy.sort(middle)
    groups = numpy.split(values, numpy.flatnonzero(numpy.diff(values) > 0.002) + 1)
    return [float(group.mean()) for group in groups if len(group) > 20]


def pair_centres(first, second):
    return [(a + min(second, key=lambda b: abs(b - a))) / 2.0 for a in first]


def test_a_screw_head_given_just_inside_the_first_part_is_seated_on_its_face(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="cleat", species="oak", cut="flat_sawn", start=[-0.1, 0, 0.02], end=[0.1, 0, 0.02], width=0.05, thickness=0.02, seed=1)
    bridge.ok("wood_stock", name="board", species="oak", cut="flat_sawn", start=[-0.1, 0, 0.05], end=[0.1, 0, 0.05], width=0.05, thickness=0.04, seed=2)
    bridge.ok("wood_fasten", name="screw", kind="screw", parts=["cleat", "board"], point=[0.0, 0.0, 0.014], direction=[0, 0, 1], size="#8", head="round")
    assert abs(world("screw")[:, 2].max() - 0.05) < 0.02 and world("screw")[:, 2].min() < 0.011
    refused = bridge.call("wood_fasten", name="deep", kind="screw", parts=["cleat", "board"], point=[0.05, 0.0, 0.025], direction=[0, 0, 1], size="#8", head="round")
    assert not refused["ok"]


def fibre_of(name):
    return numpy.array([tuple(item.vector) for item in bpy.data.objects[name].data.attributes["fibre"].data])


def clearance(points, name):
    obj = bpy.data.objects[name]
    tree = BVHTree.FromPolygons([tuple(obj.matrix_world @ v.co) for v in obj.data.vertices], [tuple(p.vertices) for p in obj.data.polygons])
    gap, depth = 1.0, 0.0
    for point in points:
        location, normal, _, distance = tree.find_nearest(Vector(point))
        if distance < 0.03 and inside(tree, Vector(point)):
            depth = max(depth, distance)
        else:
            gap = min(gap, distance)
    return gap, depth


def inside(tree, point):
    crossings, origin, up = 0, point.copy(), Vector((0.3, 0.2, 1.0)).normalized()
    while True:
        hit = tree.ray_cast(origin, up, 1.0)
        if hit[0] is None:
            return crossings % 2 == 1
        crossings += 1
        origin = hit[0] + up * 1e-6


def test_the_bentwood_recipe_rings_are_round_the_back_passes_outside_the_seat_and_the_seed_varies_the_parts(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_recipe", recipe="bentwood_cafe", name="b", params={"years": 0.5})
    ring = world("b_leg_ring")
    centre = ring[:, :2].mean(axis=0)
    radial = numpy.linalg.norm(ring[:, :2] - centre, axis=1)
    assert numpy.ptp(radial) < numpy.ptp(ring[:, 2]) + 0.004
    rod = numpy.ptp(ring[:, 2]) / 2.0
    skin = ring[numpy.hypot(radial - radial.mean(), ring[:, 2] - ring[:, 2].mean()) > 0.9 * rod]
    for name, side in (("b_front_0", -1.0), ("b_front_1", 1.0), ("b_back", -1.0), ("b_back", 1.0)):
        gap, depth = clearance(skin[skin[:, 0] * side > 0.0], name)
        assert gap < 0.003 and depth < 0.0015, (name, side, gap, depth)
    back = world("b_back")
    at_seat = back[numpy.abs(back[:, 2] - 0.44) < 0.01]
    assert numpy.min(numpy.linalg.norm(at_seat[:, :2], axis=1)) > 0.19 + 0.015 - 0.002
    inner = world("b_inner")
    ends = inner[inner[:, 2] < 0.46]
    assert len(ends) and numpy.min(numpy.linalg.norm(ends[:, :2], axis=1)) > 0.19 + 0.015 - 0.002, "the inner loop ends against the ring, outside the cane"
    fibres = fibre_of("b_back")
    sides, crown = fibres[(back[:, 2] > 0.5) & (back[:, 2] < 0.65)], fibres[back[:, 2] > 0.87]
    assert numpy.mean(numpy.abs(sides[:, 2])) > 0.9 and numpy.mean(numpy.abs(crown[:, 0])) > 0.9, "the grain runs along the bent rod"
    first = world("b_front_0")
    bridge.ok("new_scene")
    bridge.ok("wood_recipe", recipe="bentwood_cafe", name="b", params={"years": 0.5}, seed=3)
    second = world("b_front_0")
    assert second.shape != first.shape or numpy.max(numpy.abs(second - first)) > 0.0002


if __name__ == "__main__":
    run(globals())
