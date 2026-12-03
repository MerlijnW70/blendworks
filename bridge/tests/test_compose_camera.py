"""compose_camera: a camera stood the way a photographer would. A pond with a tall block for a grove behind it, a pond
whose shore is lined with a dense band of tall sedges, and a hill with a tree and a boulder and no water at all."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from final_helpers import EXACT
from harness import run
from meadow_helpers import grid_mesh

from blendworks_bridge.packs.sky import atmosphere_haze
from blendworks_bridge.packs.render import camera_compose, render_outputs
from blendworks_bridge.packs.render import exr_read
from blendworks_bridge.packs.cover import riparian
from blendworks_bridge.core.registry import COMMANDS

WIDTH, HEIGHT = 128, 72
COVER_NEAR_LENS = 0.2
THIRD_TOLERANCE = 0.12
STEMS_ON_SUBJECT = 0
REFLECTION_SHOWN = 0.6
SEDGE_BAND = {"name": "sedge_band", "element": "sedge", "density": 40.0, "params": {"blades": 28, "height": [1.0, 1.3], "width": 0.008},
              "responses": riparian.band(0.0, 0.8)}
SHOWCASES = ("dawn_pond.py", "river_closeup.py", "golden_hour_oak.py")
HELPERS = ("scene_kit.py",)
COMPOSED_VIEWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blendworks_bridge", "packs", "places", "land_views.py")
RENDERED = {}
STEMS = {"name": "stems", "element": "sedge", "density": 0.6, "params": {"blades": 4, "height": [3.0, 4.0], "width": 0.015, "lean": 0.0},
         "noise": {"scale": 12.0, "octaves": 2, "hurst": 0.6, "threshold": 0.5, "softness": 0.05, "seed": 9}}
POND = {"subject": ["Grove"], "ground": ["Land"], "must_see": ["water"], "sun": "backlit", "eye_height": [1.2, 1.6], "lens": [16.0, 50.0]}


def hollow(x, y):
    """A round hollow 1.8 m deep with its rim 20 m out, in gently rolling ground: shallow shores."""
    r = np.hypot(x, y)
    return -1.8 * np.clip(1.0 - (r / 20.0) ** 2, 0.0, None) + 0.3 * np.sin(x / 5.0) * np.cos(y / 7.0)


def hill(x, y):
    """A broad hill crest at the origin falling 6 m over 40 m."""
    return 6.0 * np.exp(-(x ** 2 + y ** 2) / (2.0 * 25.0 ** 2))


def far_land(bridge, height):
    """Land out to the horizon under the scene's own tile, as distant land would be, so no view ends in an empty void."""
    bridge.ok("add_primitive", type="plane", name="Far", size=30000.0, location=[0.0, 0.0, height])


def pond_scene(bridge):
    grid_mesh(bridge, "Land", 70.0, 231, hollow)
    far_land(bridge, -2.5)
    bridge.ok("liquid_body", kind="pond", name="Pond", ground=["Land"], point=[0.0, 0.0, 0.0], depth=1.3, seed=3)
    bridge.ok("meadow_fields", targets=["Land"], seed=5)
    bridge.ok("add_primitive", type="cube", name="Grove", size=1.0, location=[24.0, 0.0, 9.3])
    bridge.ok("transform", name="Grove", scale=[6.0, 14.0, 18.0])
    bridge.ok("sky", sun={"elevation": 4.0, "azimuth": 95.0})


def hill_scene(bridge):
    grid_mesh(bridge, "Hill", 120.0, 241, hill)
    far_land(bridge, -0.5)
    bridge.ok("add_primitive", type="cylinder", name="Trunk", radius=0.5, depth=6.0, location=[0.0, 0.0, 8.8])
    bridge.ok("add_primitive", type="ico_sphere", name="Crown", radius=5.0, subdivisions=2, location=[0.0, 0.0, 14.0])
    bridge.ok("add_primitive", type="ico_sphere", name="Boulder", radius=1.0, subdivisions=2, location=[20.0, -6.0, 4.9])
    bridge.ok("sky", sun={"elevation": 8.0, "azimuth": 270.0})


def compose(bridge, **args):
    return bridge.ok("compose_camera", name="Eye", **args)


def framed(subject):
    """Frame coordinates (0 to 1) of every corner of the subject's parts' bounding boxes in the camera Eye."""
    scene = bpy.context.scene
    camera = bpy.data.objects["Eye"]
    bpy.context.view_layer.update()
    corners = [obj.matrix_world @ Vector(corner) for name in subject for obj in [bpy.data.objects[name]] for corner in obj.bound_box]
    return np.array([list(world_to_camera_view(scene, camera, corner))[:2] for corner in corners])


def rendered(bridge, cover):
    """The share of the lower half of a render from Eye whose front object is the pond, and the share where something
    other than the ground, the water or the subject stands within 3 m of the lens."""
    bridge.ok("ground_cover", target="Land", camera="Eye", near=8.0, view_only=True, seed=5, **cover)
    bridge.ok("render_final", path="view.exr", **dict(EXACT, width=WIDTH, height=HEIGHT, samples=2, passes=["depth", "object_id"]))
    layers = exr_read.read_exr(os.path.join(bridge.workspace, "view.passes.exr"))
    depth = layers.channel("ViewLayer.Depth.Z")
    lower = np.zeros(depth.shape, dtype=bool)
    lower[depth.shape[0] // 2:] = True
    pond = object_mask(layers, "Pond")
    plants = ~pond & ~object_mask(layers, "Land") & ~object_mask(layers, "Grove") & ~object_mask(layers, "Far") & (depth < 1e4)
    near = plants & lower & (depth < camera_compose.FOREGROUND)
    RENDERED["layers"] = layers
    return float((pond & lower).sum() / lower.sum()), float(near.sum() / lower.sum())


def object_mask(layers, name):
    manifest = render_outputs.manifest_of(layers.metadata, "ViewLayer")
    if name not in manifest:
        return np.zeros(layers.channel("ViewLayer.CryptoObject00.r").shape, dtype=bool)
    ids = layers.channel("ViewLayer.CryptoObject00.r").view(np.uint32)
    coverage = layers.channel("ViewLayer.CryptoObject00.g")
    return (ids == np.uint32(render_outputs.hash_bits(manifest[name]))) & (coverage >= render_outputs.MIN_COVERAGE)


def test_the_showcase_scenes_compose_their_cameras(bridge):
    """The showcase examples and the composed landscapes stand every camera with compose_camera, none by hand, and their helpers place none."""
    examples = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scenes")
    for script in SHOWCASES:
        with open(os.path.join(examples, script), encoding="utf-8") as handle:
            source = handle.read()
        assert "compose_camera" in source and "add_camera" not in source, script
    for script in HELPERS:
        with open(os.path.join(examples, script), encoding="utf-8") as handle:
            assert "add_camera" not in handle.read(), script
    with open(COMPOSED_VIEWS, encoding="utf-8") as handle:
        source = handle.read()
    assert "compose_camera" in source and "add_camera" not in source


def test_the_schema_and_its_refusals(bridge):
    schema = COMMANDS["compose_camera"].schema
    assert schema["required"] == ["ground"]
    assert {"subject", "point", "must_see", "eye_height", "sun", "lens", "cover", "horizon"} <= set(schema["properties"])
    assert schema["properties"]["sun"]["enum"] == ["backlit", "side", "front", "any"]
    bridge.ok("add_primitive", type="plane", name="Flat", size=40.0)
    bridge.ok("add_primitive", type="cube", name="Block", size=2.0, location=[0.0, 0.0, 1.0])
    bridge.ok("add_light", type="point", name="Lamp")
    assert "subject" in bridge.refuse("compose_camera", "bad_args", ground=["Flat"])
    assert "not both" in bridge.refuse("compose_camera", "bad_args", ground=["Flat"], subject=["Block"], point=[0.0, 0.0, 0.0])
    assert "low to high" in bridge.refuse("compose_camera", "bad_args", ground=["Flat"], subject=["Block"], eye_height=[2.0, 1.0])
    assert "low to high" in bridge.refuse("compose_camera", "bad_args", ground=["Flat"], subject=["Block"], lens=[50.0, 24.0])
    assert "neither water" in bridge.refuse("compose_camera", "bad_args", ground=["Flat"], subject=["Block"], must_see=["dragon"])
    assert "not a mesh" in bridge.refuse("compose_camera", "bad_args", ground=["Lamp"], subject=["Block"])
    assert "preset or populations" in bridge.refuse("compose_camera", "bad_args", ground=["Flat"], subject=["Block"], cover={"target": "Flat"})
    assert "not a camera" in bridge.refuse("compose_camera", "bad_args", name="Block", ground=["Flat"], subject=["Block"])
    bridge.refuse("compose_camera", "not_found", ground=["Flat"], subject=["Missing"])
    message = bridge.refuse("compose_camera", "failed", ground=["Flat"], subject=["Block"], distance=[0.0, 0.5])
    assert "passes the checks" in message


def test_the_subject_is_framed_whole_from_eye_height(bridge):
    """Every corner of the 18 m block stands inside the frame with the stated margin, the camera stands within its eye
    height range over the ground, and the report gives a score per rule."""
    pond_scene(bridge)
    result = compose(bridge, **POND)
    corners = framed(["Grove"])
    edge = 0.5 * camera_compose.MARGIN
    assert corners.min() >= edge - 1e-3 and corners.max() <= 1.0 - edge + 1e-3, (corners.min(), corners.max())
    assert 1.2 <= result["eye_height"] <= 1.6, result
    assert set(result["scores"]) == {"thirds", "light", "mirror", "horizon", "anchor", "leading"}, result["scores"]
    assert result["checks"]["must_see"]["water"] >= camera_compose.MUST_SEE_SHARE, result["checks"]


def test_the_view_shows_the_water_over_an_open_foreground(bridge):
    pond_scene(bridge)
    compose(bridge, cover={"target": "Land", "preset": "meadow"}, **POND)
    water, near = rendered(bridge, {"preset": "meadow"})
    assert water >= camera_compose.MUST_SEE_SHARE and near <= COVER_NEAR_LENS, (water, near)


def test_a_dense_sedge_band_moves_the_stand_back(bridge):
    """A dense band of sedges over a metre tall lines the shore from the water line to 0.8 m above it, so the stands at the
    water's edge look into it: the stand chosen still shows the water and no tall cover before the lens."""
    pond_scene(bridge)
    cover = {"populations": [SEDGE_BAND]}
    compose(bridge, cover={"target": "Land", **cover}, **dict(POND, sun="side"))
    water, near = rendered(bridge, cover)
    assert water >= camera_compose.MUST_SEE_SHARE and near <= COVER_NEAR_LENS, (water, near)


def test_without_water_the_horizon_and_the_tree_are_framed(bridge):
    hill_scene(bridge)
    result = compose(bridge, subject=["Trunk", "Crown"], ground=["Hill"], must_see=["horizon"], sun="side", eye_height=[1.4, 1.7], lens=[24.0, 70.0])
    assert result["scores"]["mirror"] is None, result["scores"]
    assert result["checks"]["must_see"]["horizon"] >= camera_compose.MUST_SEE_SHARE, result["checks"]
    corners = framed(["Trunk", "Crown"])
    assert corners.min() >= 0.0 and corners.max() <= 1.0, corners


def test_the_tree_stands_on_a_third(bridge):
    """The middle of the tree's box falls on a vertical third of the frame, not in its middle."""
    hill_scene(bridge)
    compose(bridge, subject=["Trunk", "Crown"], ground=["Hill"], must_see=["horizon"], sun="side", eye_height=[1.4, 1.7], lens=[24.0, 70.0])
    corners = framed(["Trunk", "Crown"])
    middle = 0.5 * (corners[:, 0].min() + corners[:, 0].max())
    assert min(abs(middle - 1.0 / 3.0), abs(middle - 2.0 / 3.0)) <= THIRD_TOLERANCE, middle


def test_a_boulder_anchors_the_foreground(bridge):
    """With the boulder named as an anchor, its middle stands in the lower third of the frame."""
    hill_scene(bridge)
    result = compose(bridge, subject=["Trunk", "Crown"], ground=["Hill"], anchors=["Boulder"], must_see=["horizon"], eye_height=[1.4, 1.7],
                     lens=[24.0, 70.0])
    scene = bpy.context.scene
    middle = world_to_camera_view(scene, bpy.data.objects["Eye"], bpy.data.objects["Boulder"].matrix_world.translation)
    assert 0.0 < middle.x < 1.0 and 0.0 < middle.y < 1.0 / 3.0 and middle.z > 0.0, middle
    assert result["scores"]["anchor"] > 0.5, result["scores"]


def test_no_frame_sees_past_the_world(bridge):
    """Land ends 20 m east of the stone, where the sun stands; far land fills every other way. A view east would see past
    the end of the world below the horizon: every ray of the chosen frame that comes down to the far land's level nearer
    than the Earth's horizon meets something."""
    grid_mesh(bridge, "Tile", 60.0, 121, lambda x, y: 0.0 * x, offset=(-10.0, 0.0))
    bridge.ok("add_primitive", type="plane", name="Far", size=30000.0, location=[-14980.0, 0.0, -2.0])
    bridge.ok("add_primitive", type="cube", name="Stone", size=1.0, location=[0.0, 0.0, 0.5])
    bridge.ok("sky", sun={"elevation": 6.0, "azimuth": 90.0})
    compose(bridge, subject=["Stone"], ground=["Tile"], sun="backlit", eye_height=[1.4, 1.7], lens=[24.0, 50.0], distance=[4.0, 15.0])
    scene = bpy.context.scene
    camera = bpy.data.objects["Eye"]
    depsgraph = bpy.context.evaluated_depsgraph_get()
    rays = atmosphere_haze.pixel_rays(scene, camera, 32, 18).reshape(-1, 3)
    rays /= np.linalg.norm(rays, axis=1, keepdims=True)
    drop = camera.location.z + 2.0
    horizon = math.sqrt(2.0 * camera_compose.EARTH_RADIUS * drop)
    falling = [ray for ray in rays.tolist() if ray[2] < 0.0 and drop / -ray[2] * math.hypot(ray[0], ray[1]) < horizon]
    missed = [ray for ray in falling if not scene.ray_cast(depsgraph, camera.location, Vector(ray))[0]]
    assert falling and not missed, (len(falling), len(missed))


def test_the_backlit_grove_is_mirrored_in_open_water(bridge):
    """Water must show and the light comes from behind the grove: a mirror shot. Rendered with the reed belt and the
    meadow grown, most of where the grove's reflection falls in the frame shows the water itself."""
    pond_scene(bridge)
    level = max(v.co.z for v in bpy.data.objects["Pond"].data.vertices)
    result = compose(bridge, cover={"target": "Land", "preset": "meadow"}, **POND)
    assert result["weights"]["mirror"] > result["weights"]["thirds"], result["weights"]
    rendered(bridge, {"preset": "meadow"})
    scene = bpy.context.scene
    camera = bpy.data.objects["Eye"]
    grove = bpy.data.objects["Grove"]
    mirrored = [world_to_camera_view(scene, camera, Vector((c.x, c.y, 2.0 * level - c.z))) for c in (grove.matrix_world @ Vector(k) for k in grove.bound_box)]
    pond = object_mask(RENDERED["layers"], "Pond")
    rows, columns = pond.shape
    left, right = (int(max(0.0, min(m.x for m in mirrored)) * columns), int(min(1.0, max(m.x for m in mirrored)) * columns))
    top, bottom = (int((1.0 - min(1.0, max(m.y for m in mirrored))) * rows), int((1.0 - max(0.0, min(m.y for m in mirrored))) * rows))
    reflection = pond[top:bottom, left:right]
    assert reflection.size and float(reflection.mean()) >= REFLECTION_SHOWN, float(reflection.mean()) if reflection.size else None


def test_tall_stems_do_not_cross_the_tree(bridge):
    """Thin stems 3 to 4 m tall stand in patches over the hill, far enough apart to dim the view little, so only their
    count, not their shade, tells a clear sightline from one they cross. Grown, no more than STEMS_ON_SUBJECT of them
    stand between the lens and the tree inside the middle third of its columns in the frame and reach above its middle there,
    the sight line the rule keeps clear."""
    hill_scene(bridge)
    cover = {"populations": [STEMS]}
    compose(bridge, subject=["Trunk", "Crown"], ground=["Hill"], must_see=["horizon"], sun="side", eye_height=[1.4, 1.7], lens=[24.0, 70.0],
            cover={"target": "Hill", **cover})
    bridge.ok("ground_cover", target="Hill", camera="Eye", view_only=True, seed=5, **cover)
    scene = bpy.context.scene
    camera = bpy.data.objects["Eye"]
    corners = framed(["Trunk", "Crown"])
    depth = min(world_to_camera_view(scene, camera, bpy.data.objects[name].matrix_world.translation).z for name in ("Trunk", "Crown"))
    left, right = corners[:, 0].min(), corners[:, 0].max()
    left, right = left + (right - left) / 3.0, right - (right - left) / 3.0
    middle = 0.5 * (corners[:, 1].min() + corners[:, 1].max())
    crossing = 0
    for instance in bpy.context.evaluated_depsgraph_get().object_instances:
        if instance.is_instance and instance.parent is not None and instance.parent.name == "GroundCover_stems":
            root = instance.matrix_world.translation
            base = world_to_camera_view(scene, camera, root)
            top = world_to_camera_view(scene, camera, root + Vector((0.0, 0.0, STEMS["params"]["height"][0])))
            if 0.0 < base.z < depth and left <= base.x <= right and top.y >= middle:
                crossing += 1
    assert crossing <= STEMS_ON_SUBJECT, crossing


def test_a_small_object_on_a_small_floor_is_framed_on_target(bridge):
    bridge.ok("new_scene")
    bridge.ok("add_primitive", type="plane", name="Floor", size=6.0)
    bridge.ok("add_primitive", type="cube", name="Saw", size=1.0, location=[0.7, 0.4, 0.01])
    bridge.ok("transform", name="Saw", scale=[0.6, 0.15, 0.02])
    result = compose(bridge, subject=["Saw"], ground=["Floor"])
    corners = framed(["Saw"])
    middle = 0.5 * (corners.min(axis=0) + corners.max(axis=0))
    span = corners.max(axis=0) - corners.min(axis=0)
    assert abs(middle[1] - 0.5) < 0.15, (middle, result["tilt"])
    assert span[0] > 0.3 and span[0] * span[1] > 0.1, span
    assert result["shown"]["sky"] == 0.0, result["shown"]


run(globals())
