import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from dataset_helpers import SMALL, Dataset, check_coco, check_frame, light_scene

HOLLOW_CENTRE = (5.0, 5.0)
HOLLOW_RADIUS = 3.0
HOLLOW_DEPTH = 0.9
COVER_KINDS = {"short_grass", "tall_grass", "thatch", "red_clover", "yarrow", "ribwort_plantain", "reeds", "sedges", "edge_sedges", "wet_grasses", "meadowsweet",
               "drift_reed", "moss", "pebbles", "daisies", "buttercups", "knapweed", "short_grass_heads", "tall_grass_heads", "drift_leaves", "molehills", "gravel"}


def hollowed(mesh):
    for vertex in mesh.vertices:
        reach = ((vertex.co.x - HOLLOW_CENTRE[0]) ** 2 + (vertex.co.y - HOLLOW_CENTRE[1]) ** 2) / HOLLOW_RADIUS ** 2
        if reach < 1.0:
            vertex.co.z -= HOLLOW_DEPTH * (1.0 - reach) ** 2
    mesh.update()


def outdoor_scene(bridge):
    bridge.ok("new_scene")
    bridge.ok("heightfield", name="land", size=[16.0, 16.0], resolution=64, height=1.2, scale=10.0, octaves=3, seed=11)
    hollowed(bpy.data.objects["land"].data)
    bridge.ok("liquid_body", kind="pond", name="Pond", ground=["land"], point=[HOLLOW_CENTRE[0], HOLLOW_CENTRE[1], 0.0], depth=0.5, seed=3)
    bridge.ok("grow_tree", name="oak", preset="oak", seed=3, points=300, height=4.0, limit=0, location=[10.0, 9.0, 0.0])
    bridge.ok("tree_mesh", name="oak")
    bridge.ok("tree_leaves", name="oak", seed=3, detail="low")
    bridge.ok("ground_cover", target="land", preset="meadow", density_scale=0.05, seed=2, budget=20_000)
    bridge.ok("material_procedural", name="Soil", soil={})
    bridge.ok("assign_material", name="land", material="Soil")
    light_scene(bridge)
    bridge.ok("add_camera", name="Close", location=[8.5, 4.0, 0.9])
    bridge.ok("look_at", name="Close", point=[10.0, 7.0, 0.2])


def check_everything_seen_is_labelled(dataset, frame):
    masks = dataset.masks(frame)
    assert not ((masks["parts"] == 0) & numpy.isfinite(dataset.depth(frame))).any(), "every surface the camera sees is labelled"


def test_an_outdoor_scene_labels_terrain_water_tree_parts_and_every_instanced_plant_on_its_own(bridge):
    outdoor_scene(bridge)
    instanced_before = len(bpy.data.objects)
    bridge.ok("dataset_render", path="outdoor", frames=3, seed=4, cameras={"mode": "orbit", "elevation": [15.0, 30.0]}, **dict(SMALL, width=160, height=120))
    bridge.ok("dataset_render", path="close", frames=1, cameras={"mode": "given", "names": ["Close"]}, **dict(SMALL, width=160, height=120))
    assert len(bpy.data.objects) == instanced_before, "the instances are labelled without realizing them"
    wide, close = Dataset(bridge, "outdoor"), Dataset(bridge, "close")
    for dataset in (wide, close):
        for frame in dataset.manifest["frames"]:
            check_frame(dataset, frame)
            check_everything_seen_is_labelled(dataset, frame)
        check_coco(dataset.coco["objects"])
        check_coco(dataset.coco["parts"])
    classes = wide.classes("objects")
    assert {"terrain", "tree"} <= classes and any(item["attributes"].get("water_body") == "pond" for item in wide.manifest["objects"])
    assert {"trunk", "branch", "leaf", "ground", "water_surface"} <= wide.classes("parts")
    assert {"tree", "terrain", "water", "plant"} <= set(wide.manifest["classes"]["hierarchy"])
    assert "short_spindle" not in wide.classes("parts") and {"grass", "flower", "sedge"} & close.classes("parts") and all(item["coarse_class"] for item in close.manifest["objects"])
    assert close.manifest["classes"]["without_semantic_class"].get("parts", []) == []
    cover = [item for item in close.manifest["objects"] if item["class"] in COVER_KINDS]
    assert len(cover) > 50 and all("instance_of" in item for item in cover)
    seen_cover = [item for item in close.manifest["frames"][0]["objects"] if close.object(item["id"])["class"] in COVER_KINDS]
    assert len(seen_cover) > 50, "each plant of the cover is its own instance in the mask"
    tree = next(item for item in wide.manifest["objects"] if item["class"] == "tree")
    assert tree["attributes"]["species"] == "oak"


if __name__ == "__main__":
    run(globals())
