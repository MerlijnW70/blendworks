import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np
from mathutils import Matrix

from harness import run
from timber_look_helpers import albedo_image, board, delta_e2000, fake_scan, to_lab

LUMINANCE = np.array([0.2126, 0.7152, 0.0722])
STRAW = {"L": (72.0, 84.0), "b": (18.0, 25.0)}
ONE_WOOD = 12.0
RUSH_COLOUR = (0.1, 0.2, 0.03)
RUSH_MEAN = 0.2
RUSH_VARIATION = 0.08


def attribute(name, key):
    data = bpy.data.objects[name].data.attributes[key].data
    values = np.empty(len(data), dtype=np.float32)
    data.foreach_get("value", values)
    return values


def points(name):
    obj = bpy.data.objects[name]
    values = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", values)
    return values.reshape(-1, 3)


def image_nodes(material_name):
    return [node for node in bpy.data.materials[material_name].node_tree.nodes if node.type == "TEX_IMAGE"]


def test_the_scan_is_used_as_soon_as_it_arrives_and_a_fallback_is_always_stated(bridge):
    bridge.ok("new_scene")
    first = board(bridge, "w", "white_oak", seed=2, finish="oil")
    assert any("white_oak_veneer" in line and "library_download" in line for line in first["fallback"]), first
    again = bridge.ok("wood_finish", names=["w"], finish="oil")
    assert again["fallback"] == first["fallback"], "a fallback is stated on every call, not only the first"
    fake_scan(bridge.workspace, "white_oak_veneer")
    arrived = bridge.ok("wood_finish", names=["w"], finish="oil")
    assert "fallback" not in arrived and arrived["scans"]["white_oak"] == "white_oak_veneer", arrived
    assert arrived["rebuilt"] == [arrived["materials"]["w"]] and image_nodes(arrived["materials"]["w"]), arrived
    bolder = bridge.ok("wood_finish", names=["w"], finish="oil", figure=1.6)
    assert bolder["materials"]["w"] != arrived["materials"]["w"] and bolder["rebuilt"], bolder
    assert "rebuilt" not in bridge.ok("wood_finish", names=["w"], finish="oil", figure=1.6)


def test_a_quarter_sawn_part_takes_the_straight_grained_scan_not_the_crown_cut_one(bridge):
    bridge.ok("new_scene")
    fake_scan(bridge.workspace, "oak_veneer_01")
    flat = board(bridge, "flat", "oak", cut="flat_sawn", seed=2, finish="oil")
    quarter = board(bridge, "quarter", "oak", cut="quarter_sawn", seed=3, finish="oil")
    assert image_nodes(flat["materials"]["flat"]) and flat["scans"]["oak"] == "oak_veneer_01", flat
    assert not image_nodes(quarter["materials"]["quarter"]) and "radial_source" in quarter, quarter
    assert any("library_download id plywood" in line for line in quarter["fallback"]), quarter
    fake_scan(bridge.workspace, "plywood")
    quarter = bridge.ok("wood_finish", names=["quarter"], finish="oil")
    assert quarter["parts"]["quarter"]["cut"] == "quarter_sawn" and quarter["parts"]["quarter"]["species"] == "oak" and "fallback" not in quarter, quarter
    assert quarter["parts"]["quarter"]["figure"].startswith("radial face") and quarter["parts"]["quarter"]["look"]["scan"] == "plywood", quarter
    assert "plywood" not in json.dumps({key: value for key, value in quarter["parts"]["quarter"].items() if key != "look"}), quarter
    flat_again = bridge.ok("wood_finish", names=["flat"], finish="oil")
    assert flat_again["parts"]["flat"]["cut"] == "flat_sawn" and flat_again["parts"]["flat"]["figure"].startswith("tangential face"), flat_again
    assert [node.image.name for node in image_nodes(quarter["materials"]["quarter"])] != [node.image.name for node in image_nodes(flat["materials"]["flat"])]
    birch = board(bridge, "birch", "birch", cut="flat_sawn", seed=4, finish="lacquer")
    assert any("white_maple_veneer" in line for line in birch["fallback"]), "birch takes the maple scan as its measured stand-in"


def test_refinishing_says_what_it_strips_and_keeps_dents_and_worn_through_spots(bridge):
    bridge.ok("new_scene")
    board(bridge, "r", "beech", seed=3, finish="varnish")
    rub = [{"kind": "heel", "point": [0.1, 0.0, 0.02], "radius": 0.04, "per_day": 40.0}]
    aged = bridge.ok("wood_age", names=["r"], years=50, only_given=True, contacts=rub, seed=2)
    assert aged["parts"]["r"]["dents"] > 0
    dented = points("r")
    patina = attribute("r", "patina")
    same = bridge.ok("wood_finish", names=["r"], finish="varnish")
    assert "refinished" not in same and attribute("r", "abrasion").max() > 0.0, "the same finish again keeps the whole history"
    changed = bridge.ok("wood_finish", names=["r"], finish="oil")
    history = changed["refinished"]["r"]
    assert history["from"]["finish"] == "varnish" and "dents" in history["kept"] and "dust" in history["removed"], history
    assert "refinish_source" in changed
    assert np.allclose(points("r"), dented), "dents stay in the wood"
    assert attribute("r", "abrasion").max() == 0.0 and bpy.data.objects["r"]["finish_age"] == 0.0
    kept = attribute("r", "patina")
    distance = np.linalg.norm(points("r") - np.array([0.1, 0.0, 0.02]), axis=1)
    rubbed, untouched = distance < 0.03, distance > 0.15
    shares = (kept[untouched].mean() / patina[untouched].mean(), kept[rubbed].mean() / patina[rubbed].mean())
    assert shares[0] > 0.9 and shares[1] < 0.5, ("light patina stays, worn-through spots stay fresh", shares)


def cabinet(bridge, width, depth, height):
    t = 0.02
    xi = width / 2 - t / 2
    bridge.ok("wood_stock", name="end_a", species="cherry", cut="flat_sawn", start=[-xi, 0, 0], end=[-xi, 0, height], width=depth, thickness=t, up=[1, 0, 0], seed=1)
    bridge.ok("wood_stock", name="end_b", species="cherry", cut="flat_sawn", start=[xi, 0, 0], end=[xi, 0, height], width=depth, thickness=t, up=[1, 0, 0], seed=2)
    bridge.ok("wood_stock", name="lid", species="cherry", cut="flat_sawn", start=[-width / 2, 0, height + t / 2], end=[width / 2, 0, height + t / 2], width=depth, thickness=t, up=[0, 0, 1], seed=3)
    shelves = []
    for k, z in enumerate((0.12, 0.55, 0.95)):
        shelves.append(f"board_{k}")
        bridge.ok("wood_stock", name=shelves[-1], species="cherry", cut="flat_sawn", start=[-xi + t / 2, -0.004, z], end=[xi - t / 2, -0.004, z], width=depth - 0.01, thickness=t, up=[0, 0, 1], seed=4 + k)
    bridge.ok("wood_stock", name="panel", species="cherry", cut="quarter_sawn", start=[0, depth / 2 - 0.004, 0.1], end=[0, depth / 2 - 0.004, height], width=width - 2 * t, thickness=0.006, up=[0, 1, 0], seed=9)
    bridge.ok("wood_stock", name="kick", species="cherry", cut="flat_sawn", start=[-xi + t / 2, -depth / 2 + 0.015, 0.05], end=[xi - t / 2, -depth / 2 + 0.015, 0.05], width=0.1, thickness=t, up=[0, 1, 0], seed=10)
    return ["end_a", "end_b", "lid", "panel", "kick"] + shelves


def test_a_case_is_used_by_function_shelf_fronts_and_plinth_not_its_back_floor_or_top_ends(bridge):
    bridge.ok("new_scene")
    parts = cabinet(bridge, 0.7, 0.36, 1.25)
    result = bridge.ok("wood_age", names=parts, years=60, seed=1)
    contacts = result["contacts"]
    kinds = {contact["kind"] for contact in contacts}
    assert kinds == {"hand", "heel"}, contacts
    hands = [contact for contact in contacts if contact["kind"] == "hand"]
    assert all(contact["point"][1] < -0.15 and contact["facing"][1] < 0.0 for contact in hands), "hands reach in over the front edges"
    assert {round(contact["point"][2], 1) for contact in hands} >= {0.6, 1.0, 1.3}, hands
    heels = [contact for contact in contacts if contact["kind"] == "heel"]
    assert all(contact["point"][2] < 0.1 and contact["facing"][1] < -0.9 for contact in heels), heels
    assert result["parts"]["panel"]["dents"] == 0 and result["parts"]["panel"]["wear"]["max"] < 0.05, result["parts"]["panel"]
    assert result["parts"]["kick"]["dents"] > 0 or result["parts"]["kick"]["wear"]["max"] > 0.1, result["parts"]["kick"]
    lid = points("lid")
    back_half = lid[:, 1] > 0.05
    assert attribute("lid", "grime")[back_half].max() < 0.1, "a case is not carried by its top ends"


def test_recipe_bark_uses_the_bark_preset_and_a_bark_material_you_give_stays(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_recipe", recipe="rustic_stool", name="st", seed=1, params={"years": 5})
    bark = next(obj for obj in bpy.data.objects if obj.name.endswith("_bark"))
    material = bark.data.materials[0]
    assert "wood_bark_look" in material, material.name
    shader = next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    assert shader.inputs["Roughness"].is_linked and not shader.inputs["Coat Weight"].default_value
    bridge.ok("add_material", name="my_bark", base_color=[0.2, 0.18, 0.15], roughness=1.0)
    bridge.ok("assign_material", name=bark.name, material="my_bark")
    finished = bridge.ok("wood_finish", names=["st"], finish="oil")
    assert bark.data.materials[0].name == "my_bark", "wood_finish keeps a bark material the user assigned"
    assert "my_bark" in finished["bark"][bark.name], finished


def test_any_mesh_part_takes_a_species_cut_and_finish_along_its_main_or_given_axis(bridge):
    bridge.ok("new_scene")
    bridge.ok("add_primitive", type="cube", name="panel", size=1.0)
    bridge.ok("transform", name="panel", scale=[0.12, 0.5, 0.012])
    bridge.ok("apply_transform", name="panel")
    refused = bridge.call("wood_finish", names=["panel"], finish="lacquer")
    assert not refused["ok"] and "species" in refused["error"]["message"]
    made = bridge.ok("wood_finish", names=["panel"], finish="lacquer", species="birch")
    assert made["made_wood"]["panel"]["grain"] == "main axis" and made["materials"]["panel"].startswith("timber_birch_lacquer")
    along = attribute_vector("panel", "grain")[:, 0]
    assert abs(np.corrcoef(along, points("panel")[:, 1])[0, 1]) > 0.99, "the grain runs along the longest axis"
    bridge.ok("wood_finish", names=["panel"], finish="lacquer", species="birch", grain=[1, 0, 0], cut="quarter_sawn")
    along = attribute_vector("panel", "grain")[:, 0]
    assert abs(np.corrcoef(along, points("panel")[:, 0])[0, 1]) > 0.99, "a given grain direction wins"
    image = albedo_image("panel", (0.0, 0.0, 0.006), 0.1, pixels=32)
    assert delta_e2000(to_lab(image.reshape(-1, 3).mean(axis=0)), to_lab(albedo_of_board(bridge))) < 12.0


def attribute_vector(name, key):
    data = bpy.data.objects[name].data.attributes[key].data
    values = np.empty(len(data) * 3, dtype=np.float32)
    data.foreach_get("vector", values)
    return values.reshape(-1, 3)


def albedo_of_board(bridge):
    board(bridge, "reference", "birch", seed=5, finish="lacquer")
    bpy.data.objects["reference"].location = (2.0, 0.0, 0.0)
    return albedo_image("reference", (2.0, 0.0, 0.02), 0.1, pixels=32).reshape(-1, 3).mean(axis=0)


def rush_stool(bridge, colour):
    posts = {"fl": (-0.2, -0.2), "fr": (0.2, -0.2), "br": (0.2, 0.2), "bl": (-0.2, 0.2)}
    for key, (x, y) in posts.items():
        bridge.ok("wood_stock", name=f"post_{key}", species="ash", cut="riven", start=[x, y, 0], end=[x, y, 0.45], width=0.04, thickness=0.04)
    rails = {"front": ("fl", "fr", 0.4), "right": ("fr", "br", 0.38), "back": ("br", "bl", 0.4), "left": ("bl", "fl", 0.38)}
    for name, (a, b, z) in rails.items():
        bridge.ok("wood_stock", name=f"rail_{name}", species="ash", cut="riven", start=[*posts[a], z], end=[*posts[b], z], width=0.024, thickness=0.024)
    return bridge.ok("wood_weave", name="rush", rails=[f"rail_{n}" for n in ("front", "right", "back", "left")], material="rush", pattern="four_corner", color=list(colour))


def test_rush_takes_its_colour_with_strand_to_strand_variation(bridge):
    bridge.ok("new_scene")
    woven = rush_stool(bridge, RUSH_COLOUR)
    frame = bpy.data.objects[woven["strands"][0]]["wood_frame"]
    assert '"textile": "rush"' in frame and '"shape": "round"' in frame, frame
    image = albedo_image(woven["strands"][0], (-0.1, -0.1, 0.42), 0.1, pixels=64).reshape(-1, 3)
    assert np.all(np.abs(image.mean(axis=0) - RUSH_COLOUR) <= np.array(RUSH_COLOUR) * RUSH_MEAN + 0.005), image.mean(axis=0)
    tones = attribute(woven["strands"][0], "strand_tone")
    assert tones.std() > 0.3, "strands and leaves differ"
    luminance = image @ LUMINANCE
    assert luminance.std() / luminance.mean() > RUSH_VARIATION


def table(bridge):
    for k, y in enumerate((-0.2, 0.0, 0.2)):
        bridge.ok("wood_stock", name=f"plank_{k}", species="pine", cut="flat_sawn", start=[-0.7, y, 0.74], end=[0.7, y, 0.74], width=0.198, thickness=0.032, up=[0, 0, 1], seed=1 + k)
    legs = []
    for k, (x, y) in enumerate(((-0.6, -0.22), (0.6, -0.22), (0.6, 0.22), (-0.6, 0.22))):
        legs.append(f"post_{k}")
        bridge.ok("wood_stock", name=legs[-1], species="pine", cut="rift_sawn", start=[x, y, 0], end=[x, y, 0.724], width=0.07, thickness=0.07, up=[1, 0, 0], seed=10 + k)
    bridge.ok("wood_finish", names=[f"plank_{k}" for k in range(3)], finish="scrubbed")
    bridge.ok("wood_finish", names=legs, finish="wax")
    scrubbing = [{"kind": "hand", "point": [x, y, 0.756], "radius": 0.2, "per_day": 12.0, "facing": [0, 0, 1]} for x in (-0.45, 0.0, 0.45) for y in (-0.2, 0.2)]
    scrubbing.append({"kind": "body", "point": [0.3, 0.0, 0.756], "radius": 0.08, "per_day": 60.0, "facing": [0, 0, 1]})
    bridge.ok("wood_age", names=[f"plank_{k}" for k in range(3)] + legs, years=70, contacts=scrubbing, seed=1)
    return legs


def test_a_scrubbed_pine_top_is_pale_straw_and_reads_as_one_wood_with_its_aged_base(bridge):
    bridge.ok("new_scene")
    board(bridge, "fresh", "pine", seed=7, finish="scrubbed")
    fresh = to_lab(albedo_image("fresh", (0.0, 0.0, 0.02), 0.1, pixels=24).reshape(-1, 3).mean(axis=0))
    assert STRAW["L"][0] <= fresh[0] <= STRAW["L"][1] and STRAW["b"][0] <= fresh[2] <= STRAW["b"][1], ("freshly scrubbed pine is pale straw", fresh)
    bridge.ok("new_scene")
    legs = table(bridge)
    top = to_lab(albedo_image("plank_1", (0.0, 0.0, 0.756), 0.18, pixels=32).reshape(-1, 3).mean(axis=0))
    worn = to_lab(albedo_image("plank_1", (0.3, 0.0, 0.756), 0.04, pixels=16).reshape(-1, 3).mean(axis=0))
    for lab in (top, worn):
        assert STRAW["L"][0] <= lab[0] <= STRAW["L"][1] and STRAW["b"][0] <= lab[2] <= STRAW["b"][1], ("pale straw, not white", top, worn)
    leg = bpy.data.objects[legs[0]]
    leg.matrix_world = Matrix.Rotation(np.pi / 2.0, 4, "Y") @ leg.matrix_world
    side = albedo_image(legs[0], (0.4, -0.22, 0.6 + 0.036), 0.05, pixels=24)
    base = to_lab(side.reshape(-1, 3).mean(axis=0))
    assert base[0] < top[0] and delta_e2000(top, base) < ONE_WOOD, (top, base)




if __name__ == "__main__":
    run(globals())
