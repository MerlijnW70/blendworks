import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import bpy
import numpy
from mathutils import Vector

from blendworks_bridge.packs.terrain.limits_land import BORDER_TOLERANCE, SLOPE_TOLERANCE
from land_helpers import REGION, heights, region, surface, vertices
from seam_helpers import frame, seam_bands, seam_verdict

FAST = {"detail": 24, "behind": 1.0}
HALF = REGION / 2.0
EYES = ([0.0, -HALF - 60.0, 25.0], [HALF + 40.0, 30.0, 12.0], [-HALF + 20.0, HALF - 20.0, 40.0])
RAYS_PER_EYE = 1500
CRACK = 0.3
RIDGE_PERCENTILE = 99.9


def tiles(bridge):
    """Two heightfield tiles of one field side by side, as the examples build their land."""
    for index, name in enumerate(("west", "east")):
        bridge.ok("heightfield", name=name, size=[HALF, REGION], tile=[index, 0], resolution=61, height=14.0, seed=3, scale=120.0, octaves=4, hurst=0.7)
        bridge.ok("transform", name=name, location=[-HALF + index * HALF, -HALF, 0.0])
    return ["west", "east"]


def border_slopes(region_tree, land_tree, step):
    """Height step at the east border, and the change of the outward slope across it over step metres each side, at
    the land's border vertices there."""
    points = vertices("DistantLand")
    along = points[(numpy.abs(points[:, 0] - HALF) < 1e-3) & (numpy.abs(points[:, 1]) < HALF - step), 1]

    def at(x, tree):
        return heights(tree, numpy.column_stack([numpy.full_like(along, x), along]))

    edge_in, edge_out = at(HALF - 1e-3, region_tree), at(HALF + 1e-3, land_tree)
    inner, outer = at(HALF - step, region_tree), at(HALF + step, land_tree)
    return numpy.abs(edge_out - edge_in), numpy.abs((outer - edge_out) / step - (edge_in - inner) / step)


def test_height_and_slope_carry_on_across_the_join(bridge):
    region(bridge)
    result = bridge.ok("distant_land", terrain=["land"], detail=96, behind=1.0)
    correction = result["correction"]
    assert correction["slope_jump_max"] <= SLOPE_TOLERANCE, correction
    assert correction["fine_reach"] > 0.0 and correction["broad_reach"] >= correction["fine_reach"]
    region_tree, _, _ = surface("land")
    land_tree, _, _ = surface("DistantLand")
    step, jump = border_slopes(region_tree, land_tree, correction["slope_step"])
    assert numpy.isnan(step).sum() == 0 and numpy.isnan(jump).sum() == 0
    assert step.max() <= BORDER_TOLERANCE, step.max()
    assert numpy.percentile(jump, 95) <= SLOPE_TOLERANCE, numpy.percentile(jump, 95)


def passes(origin, target, objects):
    """Whether a ray from origin towards target misses every ground object."""
    direction = (Vector(target) - Vector(origin)).normalized()
    for obj in objects:
        inverse = obj.matrix_world.inverted()
        hit, _, _, _ = obj.ray_cast(inverse @ Vector(origin), (inverse.to_3x3() @ direction).normalized())
        if hit:
            return False
    return True


def crack_rays(objects):
    """Rays from sample eyes aimed 2 cm under points on the region's border, where only a gap lets them through;
    returns how many pass."""
    rng = numpy.random.default_rng(7)
    trees = [surface(name)[0] for name in objects[:-1]]
    passed = 0
    for eye in EYES:
        side = rng.integers(0, 4, RAYS_PER_EYE)
        along = rng.uniform(-HALF + 1.0, HALF - 1.0, RAYS_PER_EYE)
        sign = numpy.where(side % 2 == 0, 1.0, -1.0)[:, None]
        edge = sign * (HALF - 1e-4)
        xy = numpy.where((side < 2)[:, None], numpy.hstack([edge, along[:, None]]), numpy.hstack([along[:, None], edge]))
        z = numpy.nanmax([heights(tree, xy) for tree in trees], axis=0) - 0.02
        ground = [bpy.data.objects[name] for name in objects]
        passed += sum(passes(eye, point, ground) for point in numpy.column_stack([xy, z]).tolist())
    return passed


def bumps(name):
    """Per vertex, its height above or below the mean of its edge neighbours: how far it stands out of the surface."""
    mesh = bpy.data.objects[name].data
    z = vertices(name)[:, 2]
    edges = numpy.empty(len(mesh.edges) * 2, dtype=numpy.int64)
    mesh.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    total, count = numpy.zeros(len(z)), numpy.zeros(len(z))
    for pair in (edges, edges[:, ::-1]):
        numpy.add.at(total, pair[:, 0], z[pair[:, 1]])
        numpy.add.at(count, pair[:, 0], 1.0)
    return numpy.abs(z - total / numpy.maximum(count, 1.0))


def test_the_region_s_cell_to_cell_slopes_do_not_grow_into_ridges_out_on_the_land(bridge):
    bridge.ok("heightfield", name="land", size=[REGION, REGION], resolution=101, height=12.0, seed=5, scale=180.0, octaves=7, hurst=0.95)
    bridge.ok("transform", name="land", location=[-HALF, -HALF, 0.0])
    result = bridge.ok("distant_land", terrain=["land"], detail=96, behind=1.0)
    reach = result["correction"]
    points = vertices("DistantLand")
    distance = numpy.hypot(numpy.maximum(numpy.abs(points[:, 0]) - HALF, 0.0), numpy.maximum(numpy.abs(points[:, 1]) - HALF, 0.0))
    height = bumps("DistantLand")
    band = (distance > 8.0 * reach["slope_step"]) & (distance < reach["slope_reach"])
    beyond = (distance > reach["slope_reach"] + reach["fine_reach"]) & (distance < 3.0 * (reach["slope_reach"] + reach["fine_reach"]))
    assert band.sum() > 100 and beyond.sum() > 100, (band.sum(), beyond.sum(), reach)
    near, far = numpy.percentile(height[band], RIDGE_PERCENTILE), numpy.percentile(height[beyond], RIDGE_PERCENTILE)
    assert near <= far, (near, far)


def test_no_crack_shows_between_the_tiles_and_the_land(bridge):
    terrain = tiles(bridge)
    bridge.ok("distant_land", terrain=terrain, **FAST)
    objects = terrain + ["DistantLand"]
    assert crack_rays(objects) == 0
    bpy.data.objects["DistantLand"].location.x += CRACK
    bpy.context.view_layer.update()
    assert crack_rays(objects) > 0


def test_the_join_shades_and_shadows_as_one_ground(bridge):
    region(bridge)
    bridge.ok("material_procedural", name="ground", grass_ground={"density": 0.75, "dryness": 0.2})
    bridge.ok("assign_material", name="land", material="ground")
    bridge.ok("distant_land", terrain=["land"], **FAST)
    land = bpy.data.objects["DistantLand"]
    for flag in ("visible_camera", "visible_diffuse", "visible_glossy", "visible_shadow"):
        assert getattr(land, flag), flag
    assert not land.is_shadow_catcher and not land.is_holdout
    region_tree, _, _ = surface("land")
    land_tree, _, _ = surface("DistantLand")

    def ground(y):
        tree = region_tree if y < HALF else land_tree
        return float(heights(tree, numpy.array([[0.0, y]]))[0])

    eye = [0.0, HALF - 45.0, ground(HALF - 45.0) + 3.0]
    bridge.ok("add_camera", name="Eye", location=eye, target=[0.0, HALF + 60.0, ground(HALF + 60.0)], lens=60.0)
    bridge.ok("add_light", type="sun", name="Sun", rotation=[60.0, 0.0, 150.0], energy=4.0)
    bridge.ok("set_world", color=[0.35, 0.45, 0.6], strength=1.0)
    for shading in ("clay", "shaded"):
        across, same = seam_verdict(seam_bands(frame(bridge, f"join_{shading}.exr", shading, samples=32), join=HALF, ground=ground))
        assert across[0] <= same[0] and across[1] <= same[1], (shading, across, same)


if __name__ == "__main__":
    run(globals())
