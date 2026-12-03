import bpy

from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import names, number, string, vector3
from ...materials.limits_timber import FIGURE, LEAST_STAIN_COATS, STAIN_COATS
from ...materials.timber import STAIN_SOURCE
from ...materials.timber_finish import COATS_SOURCE, FINISHES, STAINS, finish_help
from ..wood_bark import bark_material, grain_axis, made_bark, with_bark
from ..wood_bark_shader import BARK_SHADER_SOURCE
from ..wood_build import wood_parts
from ..wood_finish_adopt import ADOPT_CUTS, ADOPTED_SECTION, GRAIN_SOURCE, adopt, is_wood
from ..wood_finish_history import REFINISH_SOURCE, STAIN_KEY, aged, refinish
from ..wood_finish_look import RADIAL_NOTE, RADIAL_SOURCE, fallback_of, finished_material
from ..wood_grain import frame_of, respecies, store_frame
from ..wood_roles import chosen_species, species_for, species_schema

DEFAULT_CUT = "flat_sawn"


@command(
    "wood_finish",
    "Finish wood with oil, wax, soap, scrub, varnish or lacquer, a stain and a species per part role; any mesh part (lofted, bent, imported) can be made wood too.",
    {
        "names": names("Wood parts to finish, the root wood_assemble or wood_recipe made (all its parts), or any mesh part to make wood (give species)."),
        "finish": string(finish_help(), list(FINISHES), "oil"),
        "figure": number("How strongly rings and rays show, 1 as measured.", 0.0, FIGURE, 1.0),
        "stain": string("Stain in the wood under the finish (walnut, mahogany, ebony); wear shows the bare wood only where it cuts through film and stain.", list(STAINS), "none"),
        "stain_coats": number("Coats of stain: 1 is the maker's colour card, 2 a deeper shade (dark brown from walnut), 0.5 thinned.", LEAST_STAIN_COATS, STAIN_COATS, 1.0),
        "species": species_schema(),
        "cut": string("For a mesh part not made by wood_stock: how its board was cut from the log, which lays out the rings and rays (default flat_sawn).", list(ADOPT_CUTS)),
        "grain": vector3("For a mesh part not made by wood_stock: the grain direction in world space. Default: the part's longest axis."),
    },
    ["names"],
    family="materials",
    intents=("oil the finished chair", "varnish the wooden parts", "give the wood a lacquer finish", "make the whole chair in maple", "soap the oak frame",
             "scrubbed pine table top", "dark stained beech", "wax the wood", "birch veneer on a lofted plywood seat", "make an imported part look like oak"),
    nearest=(("material_procedural", "for a wood look without species or cut"),),
)
def wood_finish(ctx, args):
    chosen = chosen_species(args.get("species"))
    report = {"finish": args["finish"], "source": FINISHES[args["finish"]]["source"], "materials": {}, "scans": {}}
    for obj in with_bark(parts_of(args, chosen, report)):
        frame = frame_of(obj)
        if frame.get("textile") or frame.get("hardware"):
            continue
        frame = with_species(obj, frame, chosen, report)
        if frame.get("bark_of"):
            dress_bark(ctx, obj, frame, report)
            continue
        finish_part(ctx, obj, frame, args, report)
    if args["stain"] != "none":
        report["stain"] = {"name": args["stain"], "coats": args["stain_coats"], "source": STAIN_SOURCE, "coats_source": COATS_SOURCE}
    return {key: value for key, value in report.items() if value != {}}


def parts_of(args, chosen, report):
    found = []
    for name in args["names"]:
        obj = bpy.data.objects.get(name)
        if obj is None:
            raise bad_args(f"no object {name}")
        if obj.type == "MESH" and (not is_wood(obj) or adopted(obj) and ("grain" in args or "cut" in args)):
            cut = args.get("cut", DEFAULT_CUT)
            adopt(obj, species_for(obj.name, chosen), cut, args.get("grain"))
            report.setdefault("made_wood", {})[obj.name] = {"cut": cut, "grain": "given" if "grain" in args else "main axis", "source": GRAIN_SOURCE}
        found.extend(part for part in wood_parts([name]) if part not in found)
    return found


def adopted(obj):
    return frame_of(obj).get("section", {}).get("kind") == ADOPTED_SECTION


def with_species(obj, frame, chosen, report):
    wanted = species_for(frame.get("bark_of") or obj.name, chosen)
    if wanted is None or wanted == frame["species"]:
        return frame
    report.setdefault("species", {})[obj.name] = wanted
    return respecies(obj, frame, wanted)


def dress_bark(ctx, obj, frame, report):
    current = obj.data.materials[0] if len(obj.data.materials) else None
    if current is not None and not made_bark(current):
        report.setdefault("bark", {})[obj.name] = f"kept {current.name}: a material you assigned stays"
        return
    obj.data.materials.clear()
    obj.data.materials.append(bark_material(frame["species"], grain_axis(frame), ctx.workspace.root))
    report.setdefault("bark", {})[obj.name] = obj.data.materials[0].name
    report["bark_source"] = BARK_SHADER_SOURCE


def finish_part(ctx, obj, frame, args, report):
    history = refinish(obj, frame, args["finish"], args["stain"])
    if history is None and aged(obj):
        report.setdefault("ageing_kept", []).append(obj.name)
    if history is not None:
        report.setdefault("refinished", {})[obj.name] = history
        report["refinish_source"] = REFINISH_SOURCE
        report["refinish_next"] = "the new finish is unworn; run wood_age with the years since the refinish to wear it where the old wear still shows in the wood"
    material, note, rebuilt, radial = finished_material(ctx, frame["species"], args["finish"], args["figure"], args["stain"], frame.get("cut"), args["stain_coats"])
    frame["finish"] = args["finish"]
    frame[STAIN_KEY] = args["stain"]
    frame["stain_coats"] = args["stain_coats"]
    store_frame(obj, frame)
    obj.data.materials.clear()
    obj.data.materials.append(material)
    report["materials"][obj.name] = material.name
    if radial:
        report.setdefault("radial", {})[obj.name] = "procedural ring and ray field" if note == RADIAL_NOTE else note
        report["radial_source"] = RADIAL_SOURCE
    else:
        report["scans"][frame["species"]] = note
    if rebuilt:
        report.setdefault("rebuilt", [])
        if material.name not in report["rebuilt"]:
            report["rebuilt"].append(material.name)
    fallback = fallback_of(frame["species"], note, radial)
    if fallback is not None:
        report.setdefault("fallback", [])
        if fallback not in report["fallback"]:
            report["fallback"].append(fallback)
