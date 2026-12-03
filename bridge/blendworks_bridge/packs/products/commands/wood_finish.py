from ....core.registry import command
from ....core.schema import names, number, string
from ...materials.limits_timber import FIGURE
from ...materials.timber import STAIN_SOURCE
from ...materials.timber_finish import FINISHES, STAINS, finish_help
from ..wood_bark import bark_material, grain_axis, with_bark
from ..wood_build import timber_material, wood_parts
from ..wood_grain import frame_of, respecies, store_frame
from ..wood_roles import chosen_species, species_for, species_schema


@command(
    "wood_finish",
    "Finish wood parts with oil, wax, soap, scrub, varnish or lacquer and their optics, a stain in the wood, and a species per part role (all maple).",
    {
        "names": names("Wood parts to finish, or the root wood_assemble or wood_recipe made (all its parts)."),
        "finish": string(finish_help(), list(FINISHES), "oil"),
        "figure": number("How strongly rings and rays show, 1 as measured.", 0.0, FIGURE, 1.0),
        "stain": string("Stain in the wood under the finish (walnut, mahogany, ebony); wear shows the bare wood only where it cuts through film and stain.", list(STAINS), "none"),
        "species": species_schema(),
    },
    ["names"],
    family="materials",
    intents=("oil the finished chair", "varnish the wooden parts", "give the wood a lacquer finish", "make the whole chair in maple", "soap the oak frame",
             "scrubbed pine table top", "dark stained beech", "wax the wood"),
    nearest=(("material_procedural", "for a wood look on a part that is not a wood part"),),
)
def wood_finish(ctx, args):
    finished, scans, respeciesed = {}, {}, {}
    chosen = chosen_species(args.get("species"))
    for obj in with_bark(wood_parts(args["names"])):
        frame = frame_of(obj)
        if frame.get("textile") or frame.get("hardware"):
            continue
        owner = frame.get("bark_of") or obj.name
        wanted = species_for(owner, chosen)
        if wanted is not None and wanted != frame["species"]:
            frame = respecies(obj, frame, wanted)
            respeciesed[obj.name] = wanted
        if frame.get("bark_of"):
            obj.data.materials.clear()
            obj.data.materials.append(bark_material(frame["species"], grain_axis(frame), ctx.workspace.root))
            continue
        material, note = timber_material(ctx, frame["species"], args["finish"], args["figure"], args["stain"])
        frame["finish"] = args["finish"]
        store_frame(obj, frame)
        obj.data.materials.clear()
        obj.data.materials.append(material)
        finished[obj.name] = material.name
        scans[frame["species"]] = note
    report = {"finish": args["finish"], "source": FINISHES[args["finish"]]["source"], "materials": finished, "scans": scans}
    if respeciesed:
        report["species"] = respeciesed
    if args["stain"] != "none":
        report["stain"] = {"name": args["stain"], "source": STAIN_SOURCE}
    return report
