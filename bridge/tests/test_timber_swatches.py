import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run
import json

import bpy
import numpy as np

from timber_look_helpers import albedo_image, to_lab
from blendworks_bridge.packs.materials.timber_scans import scan_entry

BOARD = ((0.0, 0.0, 0.02), 0.096)
SPECIES = ("oak", "ash", "beech", "maple", "elm")
CHAIR = ("ash", "beech", "maple", "elm")
OIL_DARKENS = (7.0, 13.0)
FILM_YELLOWS = (3.0, 12.0)
FILM_DARKENS_AT_MOST = 8.0
KEPT_APART = 0.7
SCAN_MATCHES = 3.0
SCANNED = ("maple", "oak", "walnut")
ROOM_BLEACHES_AT_MOST = 1.5
WINDOW_BLEACHES = 2.0
DARK = ("oak", "elm")


def measured_scan(workspace, species, pixels=128):
    entry = scan_entry(species)
    folder = os.path.join(workspace, "library", "texture", entry["id"])
    os.makedirs(folder, exist_ok=True)
    stripes = 0.5 * (1.0 + entry["contrast"] * np.sign(np.sin(np.arange(pixels) / pixels * 2.0 * np.pi * 16.0)))
    grid = np.tile(stripes[None, :], (pixels, 1))
    image = bpy.data.images.new(f"{entry['id']}_diff", pixels, pixels)
    image.pixels.foreach_set(np.dstack([grid, grid, grid, np.ones_like(grid)]).astype(np.float32).ravel())
    image.filepath_raw = os.path.join(folder, f"{entry['id']}_diff_1k.png")
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)
    with open(os.path.join(folder, "LICENSE.json"), "w", encoding="utf-8") as handle:
        json.dump({"maps": {"Diffuse": f"{entry['id']}_diff_1k.png"}}, handle)


def swatch(bridge, species, finish, years, light=None):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="s", species=species, cut="flat_sawn", start=[-0.15, 0, 0.01], end=[0.15, 0, 0.01], width=0.12, thickness=0.02, up=[0, 0, 1], seed=2)
    bridge.ok("wood_finish", names=["s"], finish=finish)
    if years:
        bridge.ok("wood_age", names=["s"], years=years, contacts=[], only_given=True, dents=False, cleaned=True, light={"share": 0.0} if light is None else light)
    return to_lab(albedo_image("s", *BOARD, pixels=32).reshape(-1, 3).mean(axis=0))


def test_oil_darkens_each_wood_by_the_cited_ten_lightness_ages_like_a_linseed_film_and_keeps_the_woods_apart(bridge):
    aged, bare = {}, {}
    for species in SPECIES:
        raw, fresh, old = swatch(bridge, species, "raw", 0.0), swatch(bridge, species, "oil", 0.0), swatch(bridge, species, "oil", 90.0)
        assert OIL_DARKENS[0] < raw[0] - fresh[0] < OIL_DARKENS[1], (species, raw, fresh)
        assert old[2] - fresh[2] < FILM_YELLOWS[1], (species, fresh, old)
        assert old[2] - fresh[2] > FILM_YELLOWS[0] or species in DARK, (species, fresh, old)
        assert fresh[0] - old[0] < FILM_DARKENS_AT_MOST, (species, fresh, old)
        aged[species], bare[species] = old, raw
    for first in CHAIR:
        for second in CHAIR:
            if first < second:
                apart = sum((a - b) ** 2 for a, b in zip(aged[first], aged[second])) ** 0.5
                before = sum((a - b) ** 2 for a, b in zip(bare[first], bare[second])) ** 0.5
                assert apart > KEPT_APART * before, (first, second, apart, before)


def test_oiled_walnut_keeps_its_brown_in_room_light_and_bleaches_only_beside_a_window(bridge):
    dark = swatch(bridge, "walnut", "oil", 15.0)
    room = swatch(bridge, "walnut", "oil", 15.0, {"direction": [0.0, 0.0, 1.0]})
    window = swatch(bridge, "walnut", "oil", 15.0, {"direction": [0.0, 0.0, 1.0], "share": 0.6})
    assert room[0] - dark[0] < ROOM_BLEACHES_AT_MOST, (dark, room)
    assert window[0] - room[0] > WINDOW_BLEACHES, (room, window)


def test_a_scan_of_its_measured_contrast_adds_only_fine_structure_so_a_species_looks_the_same_scanned_or_procedural_under_oil(bridge):
    for species in SCANNED:
        procedural = {finish: swatch(bridge, species, finish, 0.0) for finish in ("raw", "oil")}
        measured_scan(bridge.workspace, species)
        scanned = {finish: swatch(bridge, species, finish, 0.0) for finish in ("raw", "oil")}
        for finish in ("raw", "oil"):
            gap = sum((a - b) ** 2 for a, b in zip(procedural[finish], scanned[finish])) ** 0.5
            assert gap < SCAN_MATCHES, (species, finish, procedural[finish], scanned[finish])
        assert OIL_DARKENS[0] < scanned["raw"][0] - scanned["oil"][0] < OIL_DARKENS[1], (species, scanned)


if __name__ == "__main__":
    run(globals())
