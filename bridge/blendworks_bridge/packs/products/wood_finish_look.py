import json

import bpy

from ..materials.timber_scans import scan_entry, scan_for
from .prop_build import run
from .wood_build import SCAN_NOTE

PARAMS_PROPERTY = "timber_params"
FIGURE_AS_MEASURED = 1.0
RADIAL_NOTE = "off"
RADIAL_CUTS = ("quarter_sawn", "rift_sawn", "riven")
RADIAL_SOURCE = ("the species scans are crown-cut veneers, a tangential face with cathedral and flame figure; a quarter-sawn, rift-sawn or riven face runs "
                 "along the rays and shows straight stripes, pores and ray fleck instead: it takes the species' straight-grained radial scan when there is one, "
                 "else the measured ring and ray field")


FIGURES = {"flat_sawn": "tangential face: cathedral and flame figure", "slab": "tangential face: cathedral and flame figure",
           "quarter_sawn": "radial face: straight stripes, pores and ray fleck", "rift_sawn": "radial face: straight stripes, pores and ray fleck",
           "riven": "radial face split along the rays: straight stripes, pores and ray fleck", "round": "round section: rings around the pith"}


def part_look(species_name, cut, note, radial):
    entry = scan_entry(species_name, scan_choice(radial, species_name))
    if entry is not None and note == entry["id"]:
        look = {"made_from": "scan", "scan": note, "scan_shows": entry.get("face", f"the {species_name} figure")}
    else:
        look = {"made_from": "procedural ring and ray field" if note == RADIAL_NOTE else "procedural figure", "note": note}
    return {"species": species_name, "cut": cut, "figure": FIGURES.get(cut, "cut unknown: the species' default figure"), "look": look}


def material_name(species_name, finish, figure, stain, radial=False):
    name = f"timber_{species_name}_{finish}" + ("" if stain == "none" else f"_{stain}") + ("_radial" if radial else "")
    return name if abs(figure - FIGURE_AS_MEASURED) < 1e-6 else f"{name}_figure{figure:.2f}"


def scan_choice(radial, species_name):
    if not radial:
        return "auto"
    return "radial" if scan_entry(species_name, "radial") is not None else "none"


def scan_state(ctx, species_name, radial=False):
    root = getattr(getattr(ctx, "workspace", None), "root", None)
    return scan_for(root, species_name, scan_choice(radial, species_name))[1]


def finished_material(ctx, species_name, finish, figure, stain, cut=None):
    radial = cut in RADIAL_CUTS and scan_entry(species_name) is not None
    name = material_name(species_name, finish, figure, stain, radial)
    wanted = {"species": species_name, "finish": finish, "figure": round(figure, 4), "stain": stain, "scan": scan_state(ctx, species_name, radial)}
    material = bpy.data.materials.get(name)
    rebuilt = material is None or material.get(PARAMS_PROPERTY) != json.dumps(wanted, sort_keys=True) or material.get(SCAN_NOTE) != wanted["scan"]
    if rebuilt:
        result = run(ctx, "material_procedural", name=name, timber={"species": species_name, "finish": finish, "figure": figure, "stain": stain, "scan": scan_choice(radial, species_name)})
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
