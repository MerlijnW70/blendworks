from ....core.registry import command
from ...materials.limits_timber import FIGURE
from ....core.schema import names, number, string
from ...materials.timber import FINISHES, STAIN_SOURCE, STAINS
from ..wood_bark import with_bark
from ..wood_build import timber_material, wood_part
from ..wood_grain import frame_of, store_frame


@command(
    "wood_finish",
    "Finish wood parts with oil, varnish or lacquer: the species' figure under the finish's measured optics, one material per species and finish.",
    {
        "names": names("Wood parts to finish."),
        "finish": string("raw, oil (soaks in, satin, pores open), varnish (gloss film, pores filled) or lacquer (thin satin film).", list(FINISHES), "oil"),
        "figure": number("How strongly rings and rays show, 1 as measured.", 0.0, FIGURE, 1.0),
        "stain": string("Stain under the finish (walnut, mahogany, ebony); wear cuts through it to the bare wood.", list(STAINS), "none"),
    },
    ["names"],
    family="materials",
    intents=("oil the finished chair", "varnish the wooden parts", "give the wood a lacquer finish"),
    nearest=(("material_procedural", "for a wood look on a part that is not a wood part"),),
)
def wood_finish(ctx, args):
    finished = {}
    for obj in with_bark([wood_part(name) for name in args["names"]]):
        name = obj.name
        frame = frame_of(obj)
        if frame.get("textile") or frame.get("bark_of") or frame.get("hardware"):
            continue
        material = timber_material(ctx, frame["species"], args["finish"], args["figure"], args["stain"])
        frame["finish"] = args["finish"]
        store_frame(obj, frame)
        obj.data.materials.clear()
        obj.data.materials.append(material)
        finished[name] = material.name
    report = {"finish": args["finish"], "source": FINISHES[args["finish"]]["source"], "materials": finished}
    if args["stain"] != "none":
        report["stain"] = {"name": args["stain"], "source": STAIN_SOURCE}
    return report
