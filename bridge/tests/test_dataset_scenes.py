import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from dataset_helpers import SMALL, Dataset, check_coco, check_frame, light_scene

ROOM = [[0.0, 0.0], [6.0, 0.0], [6.0, 5.0], [0.0, 5.0]]


def mesh_names():
    return {obj.name for obj in bpy.data.objects if obj.type == "MESH"}


def test_a_glass_goblet_is_labelled_where_its_glass_shows_from_every_side(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_recipe", recipe="winged_goblet", name="g")
    bridge.ok("add_primitive", type="plane", name="Table", size=3.0)
    light_scene(bridge)
    bridge.ok("dataset_render", path="glass", objects=["g"], frames=4, seed=2, cameras={"mode": "hemisphere"}, **SMALL)
    dataset = Dataset(bridge, "glass")
    labelled = {name for name in mesh_names() if name == "g" or name.startswith("g_")}
    for frame in dataset.manifest["frames"]:
        _, agreed = check_frame(dataset, frame, labelled)
        assert agreed > 20
        assert "g" in dataset.part_names(frame)
    assert {"vessel", "decoration"} <= dataset.classes("parts")
    assert dataset.manifest["objects"][0]["coarse_class"] == "glassware"
    goblet = next(part for part in dataset.manifest["parts"] if part["name"] == "g")
    assert goblet["attributes"]["kind"] == "glass" and goblet["attributes"]["glass"]
    assert dataset.manifest["objects"][0]["class"] == "glass"
    check_coco(dataset.coco["parts"])


def furnished_room(bridge):
    bridge.ok("new_scene")
    bridge.ok("room", rooms=[{"name": "Den", "plan": ROOM}], openings=[])
    bridge.ok("wood_recipe", recipe="bentwood_cafe", name="front", params={"years": 0.5})
    bridge.ok("wood_recipe", recipe="ladder_back", name="rear", params={"years": 0.5})
    bpy.data.objects["front"].location = (3.0, 2.2, 0.0)
    bpy.data.objects["rear"].location = (3.15, 3.0, 0.0)
    bridge.ok("add_primitive", type="cube", name="Stand", size=0.5, location=[2.2, 2.6, 0.25])
    bridge.ok("glass_recipe", recipe="winged_goblet", name="cup")
    bpy.data.objects["cup"].location = (2.2, 2.6, 0.5)
    bridge.ok("add_light", type="point", name="Lamp", energy=400.0, location=[3.0, 2.5, 2.3])
    bridge.ok("add_camera", name="Door", location=[3.0, 0.4, 1.1])
    bridge.ok("look_at", name="Door", point=[3.0, 2.8, 0.45])
    bridge.ok("add_camera", name="Corner", location=[0.5, 0.5, 1.6])
    bridge.ok("look_at", name="Corner", point=[2.9, 2.7, 0.4])
    bpy.context.view_layer.update()


def test_a_furnished_room_labels_walls_furniture_and_glass_and_measures_what_hides_behind_what(bridge):
    furnished_room(bridge)
    bridge.ok("dataset_render", path="room", frames=2, cameras={"mode": "given", "names": ["Door", "Corner"]}, **dict(SMALL, width=128, height=96))
    dataset = Dataset(bridge, "room")
    for frame in dataset.manifest["frames"]:
        _, agreed = check_frame(dataset, frame, mesh_names())
        assert agreed > 300
        masks = dataset.masks(frame)
        assert not ((masks["parts"] == 0) & numpy.isfinite(dataset.depth(frame))).any(), "every surface the camera sees is labelled"
    names = {item["name"]: item for item in dataset.manifest["objects"]}
    assert {"front", "rear", "cup", "Stand"} <= names.keys()
    assert names["front"]["class"] == "bentwood_cafe" and names["rear"]["class"] == "ladder_back" and names["cup"]["class"] == "glass"
    assert "floor" in dataset.classes("objects")
    coarse = {item["name"]: item["coarse_class"] for item in dataset.manifest["objects"]}
    assert coarse["front"] == coarse["rear"] == "chair" and coarse["cup"] == "glassware"
    assert coarse["Stand"] is None and "stand" in dataset.manifest["classes"]["without_semantic_class"]["objects"], "a gap is listed, not guessed"
    door = dataset.manifest["frames"][0]
    rear = next(item for item in door["objects"] if dataset.object(item["id"])["name"] == "rear")
    front = next(item for item in door["objects"] if dataset.object(item["id"])["name"] == "front")
    assert rear["visible_fraction"] < front["visible_fraction"], "the chair behind is partly hidden by the one in front"
    assert 0.0 < rear["visible_fraction"] < 0.9
    check_coco(dataset.coco["objects"])


if __name__ == "__main__":
    run(globals())
