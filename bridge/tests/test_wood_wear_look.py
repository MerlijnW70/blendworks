import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy as np

from harness import run
from timber_look_helpers import albedo_image, cell_contrast, fake_scan, to_lab

BOARD = ((0.0, 0.0, 0.02), 0.096)
LUMINANCE = np.array([0.2126, 0.7152, 0.0722])
SMOOTH_ANGLE = 35.0
SECOND_COAT_DARKER = 0.6
FIGURE_KEPT = 0.8
ARRIS_EXPOSED = 1.5
AGED_DULLER = 0.8
AMBER_RISE = 5.0
HANDLED_DARKER = 10.0
END_STAYS_DARK = 4.5
SAT_ON_PALER = 3.0
SAT_ON_SHOWS = 4.0
REFINISHED_STILL_SHOWS = 3.0
RUBBED = (slice(25, 35), slice(54, 59))
UNTOUCHED = (slice(25, 35), slice(1, 20))


def stained_board(bridge, name, stain, coats, finish="lacquer", species="beech"):
    bridge.ok("wood_stock", name=name, species=species, cut="flat_sawn", start=[-0.15, 0.0, 0.01], end=[0.15, 0.0, 0.01], width=0.12, thickness=0.02, up=[0, 0, 1], seed=4)
    return bridge.ok("wood_finish", names=[name], finish=finish, stain=stain, stain_coats=coats)


def attribute(name, key):
    data = bpy.data.objects[name].data.attributes[key].data
    values = np.empty(len(data), dtype=np.float32)
    data.foreach_get("value", values)
    return values


def world_points(name):
    obj = bpy.data.objects[name]
    values = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", values)
    matrix = np.array(obj.matrix_world)
    return values.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def highlight(bridge, years):
    bridge.ok("new_scene")
    stained_board(bridge, "b", "none", 1.0, finish="lacquer", species="maple")
    if years:
        bridge.ok("wood_age", names=["b"], years=years, contacts=[], only_given=True, dents=False, cleaned=True)
    bridge.ok("add_light", type="area", name="lamp", location=[0.0, -0.5, 0.52], rotation=[-45.0, 0.0, 0.0], size=0.05, energy=20.0)
    bridge.ok("add_camera", name="eye", location=[0.0, 0.5, 0.52], target=[0.0, 0.0, 0.02], lens=200.0)
    bridge.ok("set_world", color=[0.0, 0.0, 0.0], strength=0.0)
    bridge.ok("render_final", path="gloss.exr", camera="eye", width=32, height=32, samples=64, denoise=False, noise_threshold=0.0, device="cpu", preview=False)
    image = bpy.data.images.load(os.path.join(bridge.workspace, "gloss.exr"), check_existing=False)
    values = np.array(image.pixels[:], dtype=float).reshape(32, 32, 4)[12:20, 12:20, :3]
    bpy.data.images.remove(image)
    return float(values.mean())


def test_a_turned_part_shades_smoothly_where_its_faces_meet_at_a_gentle_angle(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="post", species="maple", cut="riven", start=[0, 0, 0], end=[0, 0, 0.3], width=0.045, thickness=0.045, seed=2)
    bridge.ok("wood_turn", name="post", profile="baluster_post", diameter=0.04, seed=2)
    bm = bmesh.new()
    bm.from_mesh(bpy.data.objects["post"].data)
    soft = [edge for edge in bm.edges if not edge.smooth and len(edge.link_faces) == 2 and math.degrees(edge.calc_face_angle(0.0)) < SMOOTH_ANGLE]
    bm.free()
    assert not soft, f"{len(soft)} edges shade hard though their faces meet at under {SMOOTH_ANGLE} degrees"


def test_a_second_coat_of_stain_goes_darker_and_the_figure_still_shows(bridge):
    looks = {}
    for coats in (1.0, 2.0):
        bridge.ok("new_scene")
        report = stained_board(bridge, "s", "walnut", coats)
        assert report["stain"]["coats"] == coats and "coats_source" in report["stain"], report
        looks[coats] = albedo_image("s", *BOARD, pixels=64)
    bridge.ok("new_scene")
    stained_board(bridge, "s", "none", 1.0)
    bare = albedo_image("s", *BOARD, pixels=64)
    one, two = ((looks[coats] @ LUMINANCE).mean() for coats in (1.0, 2.0))
    assert two < SECOND_COAT_DARKER * one, (one, two)
    assert cell_contrast(looks[2.0], 2) > FIGURE_KEPT * cell_contrast(bare, 2), (cell_contrast(looks[2.0], 2), cell_contrast(bare, 2))


def test_a_rubbing_contact_wears_the_arris_before_the_flat_face_beside_it(bridge):
    bridge.ok("new_scene")
    stained_board(bridge, "b", "none", 1.0, finish="oil", species="oak")
    edge_point = [0.0, 0.06, 0.02]
    bridge.ok("wood_age", names=["b"], years=3.0, only_given=True, dents=False,
              contacts=[{"kind": "body", "point": edge_point, "radius": 0.05, "per_day": 1.0}])
    points = world_points("b")
    abrasion = attribute("b", "abrasion")
    distance = np.linalg.norm(points - np.asarray(edge_point), axis=1)
    band = (distance > 0.03) & (distance < 0.06)
    arris = band & (np.abs(points[:, 1] - 0.06) < 0.002) & (np.abs(points[:, 2] - 0.02) < 0.002)
    flat = band & (np.abs(points[:, 2] - 0.02) < 0.0005) & (points[:, 1] < 0.04)
    assert arris.any() and flat.any()
    scale = np.exp(-(distance / 0.05) ** 2)
    ratio = (abrasion[arris] / scale[arris]).mean() / (abrasion[flat] / scale[flat]).mean()
    assert ratio > ARRIS_EXPOSED, ratio


def test_an_aged_film_loses_its_gloss_and_aged_oil_ambers_a_light_wood(bridge):
    assert highlight(bridge, 80.0) < AGED_DULLER * highlight(bridge, 0.0)
    bridge.ok("new_scene")
    stained_board(bridge, "m", "none", 1.0, finish="oil", species="maple")
    fresh = to_lab(albedo_image("m", *BOARD, pixels=32).reshape(-1, 3).mean(axis=0))
    bridge.ok("wood_age", names=["m"], years=60.0, contacts=[], only_given=True, dents=False, cleaned=True, light={"share": 0.0})
    aged = to_lab(albedo_image("m", *BOARD, pixels=32).reshape(-1, 3).mean(axis=0))
    assert aged[2] - fresh[2] > AMBER_RISE, (fresh, aged)


def test_parts_joined_into_one_mesh_keep_each_their_own_board_and_age(bridge):
    bridge.ok("new_scene")
    for name, offset, seed in (("a", 0.0, 1), ("b", 0.2, 2)):
        bridge.ok("wood_stock", name=name, species="oak", cut="flat_sawn", start=[-0.15, offset, 0.01], end=[0.15, offset, 0.01], width=0.12, thickness=0.02, up=[0, 0, 1], seed=seed)
    bridge.ok("wood_finish", names=["a", "b"], finish="oil")
    bridge.ok("wood_age", names=["a"], years=50.0, contacts=[], only_given=True, dents=False)
    pieces = {name: float(bpy.data.objects[name]["wood_piece"]) for name in ("a", "b")}
    bridge.ok("join", names=["a", "b"])
    joined = bpy.data.objects["a"]
    points = world_points("a")
    piece = attribute("a", "wood_piece")
    age = attribute("a", "finish_age")
    first, second = points[:, 1] < 0.1, points[:, 1] > 0.1
    assert np.allclose(piece[first], pieces["a"], atol=1e-5) and np.allclose(piece[second], pieces["b"], atol=1e-5), (pieces, set(np.round(piece, 4)))
    assert age[first].min() > 0.5 and age[second].max() == 0.0, (age[first].min(), age[second].max())
    assert joined.data.attributes.get("wood_tone") is not None


def test_a_handled_spot_on_old_oiled_wood_goes_dark_with_skin_oil_and_dirt_not_pale(bridge):
    bridge.ok("new_scene")
    stained_board(bridge, "h", "none", 1.0, finish="oil", species="ash")
    bridge.ok("wood_age", names=["h"], years=60.0, only_given=True, dents=False, light={"share": 0.0},
              contacts=[{"kind": "hand", "point": [0.14, 0.0, 0.03], "radius": 0.03, "per_day": 30.0}])
    image = albedo_image("h", (0.0, 0.0, 0.02), 0.3, pixels=60)
    handled, untouched = (to_lab(image[region].reshape(-1, 3).mean(axis=0)) for region in (RUBBED, UNTOUCHED))
    assert handled[0] < untouched[0] - HANDLED_DARKER, (handled, untouched)


def tenon_end(bridge, years):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="t", species="beech", cut="riven", start=[0, 0, 0], end=[0, 0, 0.1], width=0.04, thickness=0.04, seed=3)
    bridge.ok("wood_finish", names=["t"], finish="oil")
    if years:
        bridge.ok("wood_age", names=["t"], years=years, only_given=True, dents=False, light={"share": 0.0},
                  contacts=[{"kind": "body", "point": [0.0, 0.0, 0.1], "radius": 0.03, "per_day": 8.0, "facing": [0.0, 0.0, 1.0]}])
    image = albedo_image("t", (0.0, 0.0, 0.1), 0.02, pixels=24)
    return to_lab(image[6:18, 6:18].reshape(-1, 3).mean(axis=0))


def test_a_rubbed_tenon_end_keeps_the_dark_oil_it_drank_deep_into_the_end_grain(bridge):
    fresh, rubbed = tenon_end(bridge, 0.0), tenon_end(bridge, 40.0)
    assert rubbed[0] < fresh[0] - END_STAYS_DARK, (fresh, rubbed)


def test_at_default_use_a_sat_on_oiled_seat_wears_paler_than_its_untouched_corner_and_the_corner_keeps_its_patina(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="seat", species="elm", cut="flat_sawn", start=[-0.25, 0, 0.45], end=[0.25, 0, 0.45], width=0.42, thickness=0.04, up=[0, 0, 1], seed=1)
    bridge.ok("wood_stock", name="leg", species="beech", cut="riven", start=[-0.2, 0.15, 0.0], end=[-0.2, 0.15, 0.43], width=0.04, thickness=0.04, seed=3)
    bridge.ok("wood_finish", names=["seat", "leg"], finish="oil")
    bridge.ok("wood_age", names=["seat", "leg"], years=40.0)
    image = albedo_image("seat", (0.0, 0.0, 0.47), 0.5, pixels=50)
    sat = to_lab(image[22:28, 20:30].reshape(-1, 3).mean(axis=0))
    corner = to_lab(image[7:10, 3:6].reshape(-1, 3).mean(axis=0))
    assert sat[0] - corner[0] > SAT_ON_PALER, (sat, corner)
    assert float(np.linalg.norm(sat - corner)) > SAT_ON_SHOWS, (sat, corner)


def test_a_refinish_lays_a_new_film_but_the_wear_dents_and_dirt_in_the_wood_still_show(bridge):
    bridge.ok("new_scene")
    stained_board(bridge, "r", "none", 1.0, finish="oil", species="ash")
    bridge.ok("wood_age", names=["r"], years=60.0, only_given=True, seed=2,
              contacts=[{"kind": "heel", "point": [0.14, 0.0, 0.03], "radius": 0.03, "per_day": 20.0}])
    redone = bridge.ok("wood_finish", names=["r"], finish="wax")
    assert "refinished" in redone and "wood_age" in redone["refinish_next"], redone
    image = albedo_image("r", (0.0, 0.0, 0.02), 0.3, pixels=60)
    rubbed, untouched = (to_lab(image[region].reshape(-1, 3).mean(axis=0)) for region in (RUBBED, UNTOUCHED))
    assert float(np.linalg.norm(rubbed - untouched)) > REFINISHED_STILL_SHOWS, (rubbed, untouched)


def test_a_procedural_stand_in_is_named_so_and_the_scan_replaces_it_under_a_new_name(bridge):
    bridge.ok("new_scene")
    first = stained_board(bridge, "w", "none", 1.0, finish="oil", species="walnut")
    assert first["materials"]["w"].endswith("_procedural") and first["fallback"], first
    fake_scan(bridge.workspace, "walnut_veneer_02")
    again = bridge.ok("wood_finish", names=["w"], finish="oil")
    assert not again["materials"]["w"].endswith("_procedural") and again["scans"]["walnut"] == "walnut_veneer_02", again


def test_a_recipe_takes_your_finish_before_its_years_of_use_and_says_what_it_applied(bridge):
    bridge.ok("new_scene")
    made = bridge.ok("wood_recipe", recipe="rustic_stool", name="st", finish={"finish": "wax"}, species="leg=ash")
    assert made["species_kept"] and all("leg" not in name for name in made["species_kept"]), made["species_kept"]
    assert made["finished"] and all(entry["finish"] == "wax" for entry in made["finished"]), made["finished"]
    assert made["aged"] and made["aged"][0]["years"] > 0, made["aged"]


def blank_scan(workspace, scan_id, pixels=16):
    folder = os.path.join(workspace, "library", "texture", scan_id)
    os.makedirs(folder, exist_ok=True)
    image = bpy.data.images.new(f"{scan_id}_blank", pixels, pixels)
    image.pixels.foreach_set(np.full(pixels * pixels * 4, 0.5, dtype=np.float32))
    image.filepath_raw = os.path.join(folder, f"{scan_id}_diff_1k.png")
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)
    with open(os.path.join(folder, "LICENSE.json"), "w", encoding="utf-8") as handle:
        handle.write('{"maps": {"Diffuse": "%s_diff_1k.png"}}' % scan_id)


def test_a_scan_file_that_changes_after_a_finish_is_picked_up_by_the_next_finish(bridge):
    bridge.ok("new_scene")
    blank_scan(bridge.workspace, "walnut_veneer_02")
    first = stained_board(bridge, "w", "none", 1.0, finish="oil", species="walnut")
    flat = cell_contrast(albedo_image("w", *BOARD, pixels=48), 2)
    fake_scan(bridge.workspace, "walnut_veneer_02")
    again = bridge.ok("wood_finish", names=["w"], finish="oil")
    assert again.get("rebuilt") == [again["materials"]["w"]], (first, again)
    assert cell_contrast(albedo_image("w", *BOARD, pixels=48), 2) > 2.0 * flat, flat


if __name__ == "__main__":
    run(globals())
