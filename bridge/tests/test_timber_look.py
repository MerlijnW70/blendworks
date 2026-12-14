import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy as np

from harness import run
from timber_look_helpers import (CHECKER_SRGB, albedo_image, board, cell_contrast, chart, decode, delta_e2000, display_to_lab, fake_scan, png_pixels,
                                 projected, to_lab)

from blendworks_bridge.packs.materials.timber_scans import SCAN_CONTRAST
from blendworks_bridge.packs.materials.timber_species import SPECIES

CELL_PIXELS = 2
BOARD = ((0.0, 0.0, 0.02), 0.096)
SPREAD = (6.0, 3.0, 4.0)
GRAIN_RATIO = 1.5
OIL_DARKER = 0.85
LACQUER_GLOSSIER = 1.3
WORN_THROUGH = 0.04
UNWORN = 0.01
WEAR_SHOWS = 8.0
WEAR_HIDDEN = 1.5
STAIN_KEEPS_FIGURE = 0.8
CHART_MEAN = 7.0
CHART_WORST = 14.0
NEUTRAL_WORST = 3.5
MID_NEUTRALS = slice(19, 23)
LUMINANCE = np.array([0.2126, 0.7152, 0.0722])
RUBBED = (slice(25, 35), slice(54, 59))
UNTOUCHED = (slice(25, 35), slice(1, 20))


def mean_lab(image):
    return to_lab(image.reshape(-1, 3).mean(axis=0))


def test_procedural_figure_contrast_falls_in_the_range_the_scans_measure(bridge):
    found = {}
    for index, name in enumerate(SPECIES):
        bridge.ok("new_scene")
        board(bridge, "b", name, seed=index + 1)
        found[name] = round(cell_contrast(albedo_image("b", *BOARD), CELL_PIXELS), 4)
    low, high = SCAN_CONTRAST
    assert all(low <= value <= high for value in found.values()), (found, SCAN_CONTRAST)


def test_stain_keeps_the_figure_of_hardwoods(bridge):
    kept = {}
    for name in ("beech", "maple", "oak"):
        contrast = []
        for stain in ("none", "walnut"):
            bridge.ok("new_scene")
            board(bridge, "b", name, finish="oil", stain=stain, seed=2)
            contrast.append(cell_contrast(albedo_image("b", *BOARD), CELL_PIXELS))
        kept[name] = round(contrast[1] / contrast[0], 3)
    assert all(value >= STAIN_KEEPS_FIGURE for value in kept.values()), kept


def test_rendered_species_colour_stays_within_the_cited_spread(bridge):
    misses = {}
    for name, entry in SPECIES.items():
        bridge.ok("new_scene")
        board(bridge, "b", name, seed=3)
        lab = mean_lab(albedo_image("b", *BOARD, pixels=48))
        if np.any(np.abs(lab - np.array(entry.heart_lab)) > np.array(SPREAD)):
            misses[name] = (np.round(lab, 1).tolist(), entry.heart_lab)
    assert not misses, misses


def test_species_per_role_turns_a_chair_to_one_species_and_boards_of_one_species_match(bridge):
    bridge.ok("new_scene")
    made = bridge.ok("wood_recipe", recipe="ladder_back", name="c", species="maple")
    assert set(made["species"]) == {"maple"}, made["species"]
    oiled = bridge.ok("wood_finish", names=["c"], finish="wax")
    assert len(oiled["materials"]) == len(made["parts"]) and bridge.ok("wood_age", names=["c"], years=5)["parts"]
    bridge.ok("new_scene")
    made = bridge.ok("wood_recipe", recipe="windsor_sack_back", name="w", species="leg=ash,stretcher=ash")
    assert "w_leg_0" in made["species"]["ash"] and "w_seat" in made["species"]["elm"], made["species"]
    bridge.ok("new_scene")
    board(bridge, "a", "elm", seed=1)
    first = mean_lab(albedo_image("a", *BOARD, pixels=48))
    bridge.ok("new_scene")
    board(bridge, "a", "elm", seed=2)
    second = mean_lab(albedo_image("a", *BOARD, pixels=48))
    assert abs(first[0] - second[0]) < 2.0 * SPREAD[0], (first, second)
    from blendworks_bridge.packs.products.wood_roles import role_of
    assert role_of("t_leg_fr_wedge") == "wedge" and role_of("c_rung_front_0") == "rung" and role_of("w_seat") == "seat"
    bridge.refuse("wood_finish", "bad_args", names=["a"], species="teak")
    bridge.refuse("wood_finish", "bad_args", names=["a"], species="handle=oak")
    finished = bridge.ok("wood_finish", names=["a"], species="walnut")
    assert finished["species"] == {"a": "walnut"} and finished["materials"]["a"].startswith("timber_walnut")


def test_a_scan_maps_along_the_grain_so_turning_a_part_turns_its_figure(bridge):
    bridge.ok("new_scene")
    missing = board(bridge, "w", "walnut", seed=4)["scans"]["walnut"]
    assert missing.startswith("walnut scan") and "procedural fallback" in missing, missing
    fake_scan(bridge.workspace, "oak_veneer_01")
    ratios = {}
    for along in ("x", "y"):
        bridge.ok("new_scene")
        finished = board(bridge, "b", "oak", cut="flat_sawn", along=along, seed=4)
        assert finished["scans"]["oak"] == "oak_veneer_01", finished["scans"]
        luminance = albedo_image("b", *BOARD, pixels=96) @ LUMINANCE
        ratios[along] = np.abs(np.diff(luminance, axis=0)).mean() / np.abs(np.diff(luminance, axis=1)).mean()
        lab = mean_lab(albedo_image("b", *BOARD, pixels=48))
        assert np.all(np.abs(lab - np.array(SPECIES["oak"].heart_lab)) <= np.array(SPREAD)), lab
    assert ratios["x"] > GRAIN_RATIO and ratios["y"] < 1.0 / GRAIN_RATIO, ratios


def highlight(bridge, finish):
    bridge.ok("new_scene")
    board(bridge, "b", "maple", finish=finish, seed=5)
    bridge.ok("add_light", type="area", name="lamp", location=[0.0, -0.5, 0.52], rotation=[-45.0, 0.0, 0.0], size=0.05, energy=20.0)
    bridge.ok("add_camera", name="eye", location=[0.0, 0.5, 0.52], target=[0.0, 0.0, 0.02], lens=200.0)
    bridge.ok("set_world", color=[0.0, 0.0, 0.0], strength=0.0)
    bridge.ok("render_final", path="gloss.exr", camera="eye", width=32, height=32, samples=64, denoise=False, noise_threshold=0.0, device="cpu", preview=False)
    image = bpy.data.images.load(os.path.join(bridge.workspace, "gloss.exr"), check_existing=False)
    values = np.array(image.pixels[:], dtype=float).reshape(32, 32, 4)[12:20, 12:20, :3]
    bpy.data.images.remove(image)
    return float(values.mean())


def test_oil_darkens_the_wood_and_lacquer_shines_more_than_oil(bridge):
    means = {}
    for finish in ("raw", "oil", "soap", "scrubbed"):
        bridge.ok("new_scene")
        board(bridge, "b", "maple", finish=finish, seed=5)
        means[finish] = float(albedo_image("b", *BOARD, pixels=32).mean())
    assert means["oil"] < OIL_DARKER * means["raw"], means
    assert means["soap"] > means["oil"] and means["scrubbed"] > means["raw"], means
    assert highlight(bridge, "lacquer") > LACQUER_GLOSSIER * highlight(bridge, "oil")


def worn_board(bridge, name, finish, stain, years, contacts):
    bridge.ok("new_scene")
    board(bridge, name, "beech", finish=finish, stain=stain, seed=6)
    if years:
        bridge.ok("wood_age", names=[name], years=years, contacts=contacts, dents=False, only_given=True)
    return albedo_image(name, (0.0, 0.0, 0.02), 0.3, pixels=60)


def test_stain_comes_off_only_where_wear_cuts_through_film_and_stain(bridge):
    rub = [{"kind": "body", "point": [0.14, 0.0, 0.03], "radius": 0.03, "per_day": 20.0, "facing": [0.0, 0.0, 1.0]}]
    stained = worn_board(bridge, "s", "lacquer", "walnut", 60.0, [])
    bare = worn_board(bridge, "b", "lacquer", "none", 60.0, [])
    worn = worn_board(bridge, "w", "lacquer", "walnut", 60.0, rub)
    gap = (bare[RUBBED] @ LUMINANCE).mean() - (stained[RUBBED] @ LUMINANCE).mean()
    lift = (worn[RUBBED] @ LUMINANCE).mean() - (stained[RUBBED] @ LUMINANCE).mean()
    assert lift > WORN_THROUGH + 0.3 * gap, (lift, gap)
    assert abs((worn[UNTOUCHED] @ LUMINANCE).mean() - (stained[UNTOUCHED] @ LUMINANCE).mean()) < UNWORN


def test_omitted_contacts_follow_the_form_a_table_top_takes_hands_a_seat_takes_the_body(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="top", species="pine", cut="flat_sawn", start=[-0.8, 0, 0.75], end=[0.8, 0, 0.75], width=0.7, thickness=0.03, seed=1)
    bridge.ok("wood_stock", name="rail", species="pine", cut="flat_sawn", start=[-0.7, 0.3, 0.5], end=[0.7, 0.3, 0.5], width=0.05, thickness=0.02, seed=2)
    bridge.ok("wood_stock", name="leg", species="pine", cut="riven", start=[-0.7, 0.3, 0.0], end=[-0.7, 0.3, 0.73], width=0.06, thickness=0.06, seed=3)
    kinds = {contact["kind"] for contact in bridge.ok("wood_age", names=["top", "rail", "leg"], years=20)["contacts"]}
    assert "hand" in kinds and "body" not in kinds, kinds
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="seat", species="oak", cut="flat_sawn", start=[-0.2, 0, 0.45], end=[0.2, 0, 0.45], width=0.4, thickness=0.03, seed=1)
    bridge.ok("wood_stock", name="leg", species="oak", cut="riven", start=[-0.15, 0.15, 0.0], end=[-0.15, 0.15, 0.435], width=0.04, thickness=0.04, seed=3)
    kinds = {contact["kind"] for contact in bridge.ok("wood_age", names=["seat", "leg"], years=20)["contacts"]}
    assert "body" in kinds and "floor" in kinds, kinds
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="top", species="walnut", cut="flat_sawn", start=[-0.6, 0, 0.43], end=[0.6, 0, 0.43], width=0.62, thickness=0.04, seed=1)
    bridge.ok("wood_stock", name="leg", species="walnut", cut="riven", start=[-0.5, 0.2, 0.0], end=[-0.5, 0.2, 0.41], width=0.04, thickness=0.04, seed=3)
    low = bridge.ok("wood_age", names=["top", "leg"], years=20)["contacts"]
    assert {contact["kind"] for contact in low} == {"hand", "floor"}, low
    assert all(abs(contact["point"][2] - 0.45) < 0.01 for contact in low if contact["kind"] == "hand"), low
    given = bridge.ok("wood_age", names=["top", "leg"], years=20, contacts=[{"kind": "heel", "point": [0.0, 0.0, 0.45], "radius": 0.05}])["contacts"]
    assert len(given) == len(low) + 1
    alone = bridge.ok("wood_age", names=["top", "leg"], years=20, only_given=True, contacts=[{"kind": "heel", "point": [0.0, 0.0, 0.45], "radius": 0.05}])["contacts"]
    assert len(alone) == 1


def test_wear_shows_where_the_dose_is_high_and_not_where_it_is_zero(bridge):
    rub = [{"kind": "hand", "point": [0.14, 0.0, 0.03], "radius": 0.03, "per_day": 30.0},
           {"kind": "heel", "point": [0.14, 0.0, 0.03], "radius": 0.03, "per_day": 10.0}]
    still = worn_board(bridge, "s", "oil", "none", 50.0, [])
    used = worn_board(bridge, "u", "oil", "none", 50.0, rub)
    shows = delta_e2000(mean_lab(still[RUBBED]), mean_lab(used[RUBBED]))
    hidden = delta_e2000(mean_lab(still[UNTOUCHED]), mean_lab(used[UNTOUCHED]))
    assert shows > WEAR_SHOWS and hidden < WEAR_HIDDEN, (shows, hidden)


def test_a_colour_chart_in_the_studio_reads_back_its_published_colours(bridge):
    bridge.ok("new_scene")
    patches = chart(bridge)
    first = bridge.ok("photo_studio", names=patches, view="front", elevation=0.0, fill=0.7, backdrop="grey")
    again = bridge.ok("photo_studio", names=patches, view="front", elevation=0.0, fill=0.7, backdrop="grey")
    assert first["grey_card"] == again["grey_card"] and again["replaced"]
    bridge.ok("render_final", path="chart.png", camera="studio_camera", width=160, height=160, samples=64, denoise=True, device="cpu", preview=False)
    pixels = png_pixels(os.path.join(bridge.workspace, "chart.png"))
    camera = bpy.data.objects["studio_camera"]
    errors = []
    for name, colour in zip(patches, CHECKER_SRGB):
        u, v = projected(camera, tuple(bpy.data.objects[name].location))
        row, column = int(v * pixels.shape[0]), int(u * pixels.shape[1])
        read = pixels[row - 2:row + 3, column - 2:column + 3].reshape(-1, 3).mean(axis=0)
        errors.append(delta_e2000(to_lab(np.array([decode(channel) for channel in colour])), display_to_lab(read)))
    assert np.mean(errors) < CHART_MEAN and max(errors) < CHART_WORST and max(errors[MID_NEUTRALS]) < NEUTRAL_WORST, np.round(errors, 1).tolist()


def test_the_studio_refuses_missing_objects_and_an_empty_scene(bridge):
    bridge.ok("new_scene")
    bridge.refuse("photo_studio", "bad_args")
    bridge.ok("add_primitive", type="cube", name="box", size=0.3, location=[0.0, 0.0, 0.15])
    bridge.refuse("photo_studio", "bad_args", names=["ghost"])
    bridge.ok("photo_studio", names=["box"])
    bridge.ok("checkpoint", name="lit")
    bridge.ok("photo_studio", names=["box"], view="front")
    bridge.ok("restore_checkpoint", name="lit")
    shot = bridge.ok("photo_studio", names=["box"])
    camera = bpy.data.objects[shot["camera"]]
    corners = [projected(camera, (x, y, z)) for x in (-0.15, 0.15) for y in (-0.15, 0.15) for z in (0.0, 0.3)]
    assert all(0.0 < u < 1.0 and 0.0 < v < 1.0 for u, v in corners), corners
    assert shot["lights"]["studio_key"] > shot["lights"]["studio_fill"] and bpy.context.scene.view_settings.view_transform == "AgX"


def scene_hash():
    digest = hashlib.sha256()
    for obj in sorted(bpy.context.scene.objects, key=lambda item: item.name):
        digest.update(obj.name.encode() + str([round(value, 6) for value in obj.matrix_world.translation]).encode())
        if obj.type != "MESH":
            continue
        for attribute in sorted(obj.data.attributes, key=lambda item: item.name):
            if attribute.domain == "POINT" and attribute.data_type == "FLOAT":
                values = np.empty(len(attribute.data), dtype=np.float32)
                attribute.data.foreach_get("value", values)
                digest.update(values.tobytes())
        for slot in obj.material_slots:
            nodes = sorted((node.bl_idname, json.dumps([list(socket.default_value) if hasattr(socket.default_value, "__len__") else socket.default_value
                                                         for socket in node.inputs if hasattr(socket, "default_value")], default=str))
                           for node in slot.material.node_tree.nodes)
            digest.update(json.dumps(nodes).encode())
    return digest.hexdigest()


def test_the_same_calls_give_the_same_hash(bridge):
    hashes = []
    for _ in range(2):
        bridge.ok("new_scene")
        bridge.ok("wood_recipe", recipe="rustic_stool", name="st", seed=4)
        bridge.ok("photo_studio")
        hashes.append(scene_hash())
    assert hashes[0] == hashes[1]


if __name__ == "__main__":
    run(globals())
