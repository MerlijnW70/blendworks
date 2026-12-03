import bpy

from ...core.registry import COMMANDS
from ...core.schema import validate
from .cad_vocabulary import DATA

WOOD_GRAIN_NOTE = "wood parts become wood parts: their grain runs along each part's longest axis, so wood_finish and wood_age take them by name"


def run(ctx, command, **args):
    entry = COMMANDS[command]
    return entry.run(ctx, validate(entry.schema, args))


def colour_key(colour):
    return "".join(f"{round(value * 255):02x}" for value in colour)


def look_of(material, colour):
    entry = DATA["materials"][material]
    preset, params = entry.get("preset"), dict(entry.get("params", {}))
    if colour is None:
        return preset, params
    if entry.get("coloured"):
        params[entry["coloured"]] = colour
    elif entry.get("paint_substrate") or entry.get("painted"):
        preset = "paint"
        params = {"color": colour, "finish": "satin", "substrate": entry.get("paint_substrate", "undercoat"), "wear": 0.3, "dust": 0.05}
    return preset, params


def material_name(root, material, colour):
    prefix = DATA["materials"][material].get("prefix", "")
    suffix = "" if colour is None else f"_{colour_key(colour)}"
    return f"{prefix}{root}_{material}{suffix}"


def shared_material(ctx, root, material, colour, made):
    name = material_name(root, material, colour)
    if name not in made:
        preset, params = look_of(material, colour)
        run(ctx, "material_procedural", name=name, **{preset: params})
        made[name] = preset
    return bpy.data.materials[name]


def wood_groups(objects, records, colours):
    groups = {}
    for entry in records:
        wood = DATA["materials"][entry["material"]].get("wood")
        if wood is not None and colours.get(entry["name"]) is None:
            groups.setdefault((wood["species"], wood["finish"]), []).append(objects[entry["name"]].name)
    return groups


def dress(ctx, root, objects, records, colours):
    made = {}
    groups = wood_groups(objects, records, colours)
    wooden = {name for names in groups.values() for name in names}
    for entry in records:
        obj = objects[entry["name"]]
        if obj.name in wooden:
            continue
        material = entry["material"] if DATA["materials"][entry["material"]].get("wood") is None else "mdf"
        obj.data.materials.clear()
        obj.data.materials.append(shared_material(ctx, root.name, material, colours.get(entry["name"]), made))
    finished = {}
    for (species, finish), names in groups.items():
        run(ctx, "wood_finish", names=names, species=species, finish=finish)
        finished[species] = len(names)
    return {"materials": sorted(made), "wood": finished, "wood_note": WOOD_GRAIN_NOTE} if finished else {"materials": sorted(made)}
