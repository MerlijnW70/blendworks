import json

import bpy

from ..materials.timber_scans import scan_entry, scan_for, scan_stamp
from .prop_build import run
from .wood_build import SCAN_NOTE

PARAMS_PROPERTY = "timber_params"
FIGURE_AS_MEASURED = 1.0
RADIAL_NOTE = "off"
FALLBACK_SUFFIX = "_procedural"
RADIAL_CUTS = ("quarter_sawn", "rift_sawn", "riven")
RADIAL_SOURCE = ("the species scans are crown-cut veneers, a tangential face with cathedral and flame figure; a quarter-sawn, rift-sawn or riven face runs "
                 "along the rays and shows straight stripes, pores and ray fleck instead: it takes the species' straight-grained radial scan when there is one, "
                 "else the measured ring and ray field")


def material_name(species_name, finish, figure, stain, radial=False, coats=1.0):
    name = f"timber_{species_name}_{finish}" + ("" if stain == "none" else f"_{stain}") + ("_radial" if radial else "")
    if stain != "none" and abs(coats - 1.0) > 1e-6:
        name = f"{name}_coats{coats:.2f}"
    return name if abs(figure - FIGURE_AS_MEASURED) < 1e-6 else f"{name}_figure{figure:.2f}"


def scan_choice(radial, species_name):
    if not radial:
        return "auto"
    return "radial" if scan_entry(species_name, "radial") is not None else "none"


def scan_state(ctx, species_name, radial=False):
    root = getattr(getattr(ctx, "workspace", None), "root", None)
    return scan_for(root, species_name, scan_choice(radial, species_name))[1]


def finished_material(ctx, species_name, finish, figure, stain, cut=None, coats=1.0):
    radial = cut in RADIAL_CUTS and scan_entry(species_name) is not None
    coats = coats if stain != "none" else 1.0
    state = scan_state(ctx, species_name, radial)
    entry = scan_entry(species_name, scan_choice(radial, species_name))
    name = material_name(species_name, finish, figure, stain, radial, coats) + ("" if entry is None or state == entry["id"] else FALLBACK_SUFFIX)
    root = getattr(getattr(ctx, "workspace", None), "root", None)
    wanted = {"species": species_name, "finish": finish, "figure": round(figure, 4), "stain": stain, "stain_coats": round(coats, 4), "scan": state,
              "scan_file": scan_stamp(root, species_name, scan_choice(radial, species_name))}
    material = bpy.data.materials.get(name)
    rebuilt = material is None or material.get(PARAMS_PROPERTY) != json.dumps(wanted, sort_keys=True) or material.get(SCAN_NOTE) != wanted["scan"]
    if rebuilt:
        result = run(ctx, "material_procedural", name=name, timber={"species": species_name, "finish": finish, "figure": figure, "stain": stain, "stain_coats": coats,
                                                                     "scan": scan_choice(radial, species_name)})
        material = bpy.data.materials[name]
        material[SCAN_NOTE] = result.get("scan", "procedural")
        material[PARAMS_PROPERTY] = json.dumps(dict(wanted, scan=material[SCAN_NOTE]), sort_keys=True)
    return material, material[SCAN_NOTE], rebuilt, radial


def fallback_of(species_name, note, radial=False):
    entry = scan_entry(species_name, scan_choice(radial, species_name))
    if entry is None or note in (entry["id"], RADIAL_NOTE):
        return None
    return (f"{species_name}: procedural figure, not the measured scan {entry['id']} ({note}). Download it with library_download id {entry['id']} "
            f"and run wood_finish again; the material is rebuilt with the scan as soon as it is there.")
