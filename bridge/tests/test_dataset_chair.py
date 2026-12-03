import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from dataset_helpers import SMALL, Dataset, check_coco, check_frame, light_scene

CHAIR_PARTS = {"b_back", "b_inner", "b_seat_ring", "b_leg_ring", "b_front_0", "b_front_1"}


def chair_scene(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_recipe", recipe="bentwood_cafe", name="b", params={"years": 0.5})
    bridge.ok("add_primitive", type="plane", name="Floor", size=6.0)
    light_scene(bridge)


def labelled_names():
    return {obj.name for obj in bpy.data.objects if obj.name == "b" or obj.name.startswith("b_")}


def test_twenty_frames_of_a_recipe_chair_label_every_part_with_its_wood_and_pass_every_check(bridge):
    chair_scene(bridge)
    result = bridge.ok("dataset_render", path="chair", objects=["b"], frames=20, seed=3, **SMALL)
    assert result["frames"] == 20 and result["unlabelled_pixels"] == 0
    dataset = Dataset(bridge, "chair")
    names = labelled_names()
    agreed = 0
    for frame in dataset.manifest["frames"]:
        projected, rays = check_frame(dataset, frame, names)
        assert projected > 0
        agreed += rays
    assert agreed > 300, agreed
    seen = set().union(*(dataset.part_names(frame) for frame in dataset.manifest["frames"]))
    assert CHAIR_PARTS <= seen
    assert any(name.startswith("b_screw") for name in seen), "screws are labelled where they show"
    assert any(name.startswith("b_cane") for name in seen), "the cane weave is labelled"
    parts = {part["name"]: part for part in dataset.manifest["parts"]}
    back = parts["b_back"]
    assert back["class"] == "back_loop" and back["class_source"] == "recipe" and back["attributes"]["raw_role"] == "back" and back["parent_object"] == "b"
    assert {"front_leg", "inner_loop", "seat_ring", "leg_ring", "cane_seat", "screw"} <= dataset.classes("parts")
    assert dataset.manifest["classes"]["without_semantic_class"].get("parts", []) == []
    assert back["attributes"]["species"] == "beech" and back["attributes"]["finish"] == "lacquer" and back["attributes"]["kind"] == "wood" and "cut" in back["attributes"]
    screw = next(part for name, part in parts.items() if name.startswith("b_screw"))
    assert screw["attributes"]["kind"] == "fastener" and "species" not in screw["attributes"]
    cane = next(part for name, part in parts.items() if name.startswith("b_cane"))
    assert cane["attributes"]["kind"] == "weave"
    assert dataset.manifest["objects"][0]["class"] == "bentwood_cafe" and dataset.manifest["objects"][0]["coarse_class"] == "chair"
    assert dataset.manifest["classes"]["hierarchy"] == {"chair": ["bentwood_cafe"]}
    assert dataset.coco["objects"]["categories"][0]["supercategory"] == "chair"
    check_coco(dataset.coco["objects"])
    check_coco(dataset.coco["parts"])
    assert len(dataset.coco["parts"]["images"]) == 20


def test_the_same_inputs_and_seed_give_the_same_labels_and_cameras_and_another_seed_moves_the_cameras(bridge):
    chair_scene(bridge)
    energy = bpy.data.objects["Sun"].data.energy
    options = dict(objects=["b"], frames=2, seed=5, lighting={"energy": [0.5, 2.0], "turn_degrees": 60.0, "world_strength": [0.5, 1.5]}, **SMALL)
    bridge.ok("dataset_render", path="first", **options)
    bridge.ok("dataset_render", path="second", **options)
    bridge.ok("dataset_render", path="third", **dict(options, seed=6))
    first, second, third = (Dataset(bridge, name) for name in ("first", "second", "third"))
    for one, two in zip(first.manifest["frames"], second.manifest["frames"]):
        assert one["camera"] == two["camera"] and one["objects"] == two["objects"] and one["parts"] == two["parts"]
        for key in ("instances", "classes", "parts"):
            assert numpy.array_equal(first.masks(one)[key], second.masks(two)[key])
        assert numpy.array_equal(first.depth(one), second.depth(two))
        assert one["lighting"] == two["lighting"] and 0.5 <= one["lighting"]["energy_factor"] <= 2.0 and abs(one["lighting"]["turn_degrees"]) <= 60.0
        with open(first.path(one["files"]["image"]), "rb") as left, open(second.path(two["files"]["image"]), "rb") as right:
            assert left.read() == right.read(), "the same seed renders the same image on the same machine"
    assert first.manifest["parts"] == second.manifest["parts"] and first.coco["parts"]["annotations"] == second.coco["parts"]["annotations"]
    assert first.manifest["frames"][0]["camera"]["camera_to_world"] != third.manifest["frames"][0]["camera"]["camera_to_world"]
    assert first.manifest["frames"][0]["lighting"] != first.manifest["frames"][1]["lighting"]
    assert bpy.data.objects["Sun"].data.energy == energy, "the scene's lights are restored after the dataset"


def test_a_class_map_renames_classes_and_an_occupied_folder_is_refused(bridge):
    chair_scene(bridge)
    pairs = [{"from": "bentwood_cafe", "to": "chair"}, {"from": "back_loop", "to": "backrest"}]
    bridge.ok("dataset_render", path="mapped", objects=["b"], frames=1, class_map=pairs, **SMALL)
    dataset = Dataset(bridge, "mapped")
    assert "chair" in dataset.classes("objects") and "backrest" in dataset.classes("parts") and "back_loop" not in dataset.classes("parts")
    assert "already holds a dataset" in bridge.refuse("dataset_render", "bad_args", path="mapped", objects=["b"], frames=1, **SMALL)
    assert "b_back" in bpy.data.objects and "dataset_camera" not in bpy.data.objects


def test_variations_rebuild_the_recipe_with_other_seeds_and_label_every_variant(bridge):
    chair_scene(bridge)
    before = {obj.name: tuple(obj.matrix_world.translation) for obj in bpy.data.objects if obj.name.startswith("b")}
    result = bridge.ok("dataset_render", path="varied", objects=["b"], frames=1, variations=2, seed=1, **SMALL)
    assert result["frames"] == 3 and result["variants"] == 3
    dataset = Dataset(bridge, "varied")
    rebuilt = [entry["rebuilt"][0]["args"] for entry in dataset.manifest["variants"][1:]]
    assert len({args["seed"] for args in rebuilt}) == 2
    assert all(0.0 <= args["params"]["years"] <= 150.0 for args in rebuilt)
    for frame in dataset.manifest["frames"]:
        check_frame(dataset, frame)
        assert {"b_back", "b_seat_ring"} & dataset.part_names(frame)
    after = {obj.name: tuple(obj.matrix_world.translation) for obj in bpy.data.objects if obj.name.startswith("b")}
    assert after.keys() == before.keys()


if __name__ == "__main__":
    run(globals())
