"""Still water keeps its open water: an emergent belt of a cited width along the margin, patchy stands within it, open
water beyond, and the succession setting from a narrow fringe to an overgrown fill."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run

from blendworks_bridge.packs.vegetation import cover_presets, riparian

POND_RADIUS = 20.0
WIDE_RADIUS = 30.0
SMALL_RADIUS = 5.0
POND_DEPTH = 0.7
OPEN_SHARE = 0.6
GAP_SHARE = (0.25, 0.75)
CELL = 0.5
REED_REACH = 0.35
CITED_BELT = (2.0, 20.0)


def pond(bridge, radius=POND_RADIUS):
    """A bowl holding a still pond of this radius, 0.7 m deep: shallow enough for reeds all over."""
    count = 201
    xs = np.linspace(-radius - 10.0, radius + 10.0, count)
    grid_x, grid_y = np.meshgrid(xs, xs)
    z = POND_DEPTH * ((grid_x ** 2 + grid_y ** 2) / radius ** 2 - 1.0)
    vertices = np.column_stack([grid_x.ravel(), grid_y.ravel(), z.ravel()]).tolist()
    faces = [[row * count + column, row * count + column + 1, (row + 1) * count + column + 1, (row + 1) * count + column]
             for row in range(count - 1) for column in range(count - 1)]
    bridge.ok("mesh_from_data", name="Bowl", vertices=vertices, faces=faces)
    bridge.ok("liquid_body", kind="lake", name="Pond", ground=["Bowl"], point=[0.0, 0.0, 0.0], level=0.0, seed=1)
    bridge.ok("add_camera", name="Cam", location=[0.0, -radius - 8.0, 6.0], target=[0.0, 0.0, 0.0])


def reeds(bridge, succession=None):
    population = [dict(item) for item in cover_presets.MEADOW if item["name"] == "reeds"]
    extra = {} if succession is None else {"succession": succession}
    bridge.ok("ground_cover", target="Bowl", point=[0.0, 0.0, 0.0], near=100.0, seed=3, populations=population, **extra)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    found = [list(instance.matrix_world.translation) for instance in depsgraph.object_instances
             if instance.is_instance and instance.parent is not None and instance.parent.name.startswith("GroundCover_reeds")]
    return np.array(found).reshape(-1, 3)


def water_cells(radius=POND_RADIUS):
    """Centres of CELL cells over the pond, with their distance out from the water line."""
    xs = np.arange(-radius + CELL / 2.0, radius, CELL)
    grid_x, grid_y = np.meshgrid(xs, xs)
    out = np.hypot(grid_x, grid_y)
    inside = out < radius - CELL
    return np.column_stack([grid_x[inside], grid_y[inside]]), radius - out[inside]


def occupied(cells, points):
    if not len(points):
        return np.zeros(len(cells), dtype=bool)
    from mathutils.kdtree import KDTree

    tree = KDTree(len(points))
    for index, point in enumerate(points.tolist()):
        tree.insert((point[0], point[1], 0.0), index)
    tree.balance()
    return np.array([tree.find((float(x), float(y), 0.0))[2] < REED_REACH for x, y in cells.tolist()])


def test_a_pond_keeps_its_open_water_at_the_default_succession(bridge):
    pond(bridge)
    points = reeds(bridge)
    cells, offshore = water_cells()
    taken = occupied(cells, points)
    assert taken.any()
    assert 1.0 - taken.mean() > OPEN_SHARE, 1.0 - taken.mean()
    width = riparian.belt_width(riparian.DEFAULT_SUCCESSION)
    assert not taken[offshore > width + riparian.BELT_EDGE + 1.0].any()


def test_a_small_pond_keeps_open_water_in_its_middle(bridge):
    """A pond 10 m across has no room for a 6 m belt: the belt stops part of the way to its middle."""
    pond(bridge, SMALL_RADIUS)
    points = reeds(bridge)
    cells, offshore = water_cells(SMALL_RADIUS)
    taken = occupied(cells, points)
    middle = offshore > SMALL_RADIUS * (riparian.belt_reach(riparian.DEFAULT_SUCCESSION) + riparian.REACH_EDGE) + REED_REACH
    assert middle.any() and not taken[middle].any(), int(taken[middle].sum())
    assert 1.0 - taken.mean() > OPEN_SHARE, 1.0 - taken.mean()


def test_the_belt_width_lies_in_the_cited_range(bridge):
    low, high = CITED_BELT
    width = riparian.belt_width(riparian.DEFAULT_SUCCESSION)
    assert low <= width <= high, width
    pond(bridge, WIDE_RADIUS)
    points = reeds(bridge)
    out = WIDE_RADIUS - np.hypot(points[:, 0], points[:, 1])
    reach = float(np.percentile(out[out > 0.0], 98))
    assert low <= reach <= high + riparian.BELT_EDGE, reach


def test_overgrown_water_fills_the_shallows(bridge):
    pond(bridge, WIDE_RADIUS)
    points = reeds(bridge, succession=1.0)
    cells, offshore = water_cells(WIDE_RADIUS)
    taken = occupied(cells, points)
    middle = offshore > 22.0
    assert taken[middle].mean() > 0.3, taken[middle].mean()


def test_the_belt_is_patchy(bridge):
    pond(bridge)
    points = reeds(bridge)
    cells, offshore = water_cells()
    taken = occupied(cells, points)
    belt = (offshore > 0.5) & (offshore < riparian.belt_width(riparian.DEFAULT_SUCCESSION))
    gaps = 1.0 - taken[belt].mean()
    assert GAP_SHARE[0] <= gaps <= GAP_SHARE[1], gaps


run(globals())
