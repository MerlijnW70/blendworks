import bpy
import numpy

from ....core.errors import bad_args
from ....core.limits import FRACTION, MAX_LENGTH, MAX_SEED
from ....core.registry import command
from ....core.schema import EXISTS, CREATES, boolean, color, integer, names, number, ref, string
from ...materials.timber_species import SPECIES
from ..limits_wood import LEAST_CANE_PITCH, MOST_CANE_PITCH, MOST_STRANDS, SEAT_RAILS, YEARS
from ..prop_build import run
from ..wood_build import new_part, wood_part
from ..wood_caning import cane_seat, rush_seat
from ..wood_rush_shader import rush_shader
from ..wood_cane_shader import cane_shader
from ..wood_tape import TAPE_SOURCE, loop_tube, tape_seat
from ....core.meshdata import MeshData
from ..wood_grain import frame_of, new_frame
from ..wood_joinery import world_axis
from ..wood_weave import PATTERNS, STRANDS, sag_depth, seat_frame

LOOKS = {
    "tape": {"fabric": {"fabric": "cotton", "weave": "plain", "color": [0.62, 0.56, 0.44]}},
    "cord": {"paper": {"color": [0.47, 0.39, 0.27], "roughness": 0.8}},
    "cane": {"paper": {"color": [0.62, 0.44, 0.2], "roughness": 0.35}},
    "rush": {"paper": {"color": [0.36, 0.33, 0.16], "roughness": 0.85}},
}
STRAND_SHADERS = {"rush": rush_shader, "cane": cane_shader}
YEARS_AT_FULL_AGE = 25.0
NATURAL_FIBRE_DARKENING = 0.3
STRAND_COLOUR_SOURCE = "unbleached cotton tape is cream, about L 80, b 15; natural kraft paper cord a light tan, about L 70, a 3, b 20 (makers' samples; estimates)"
FIBRE_SOURCE = "cane, rush and paper cord yellow and darken towards honey brown in light and with handling over decades (estimate from old seats in the reference photos)"


def rail_of(name, inset):
    obj = wood_part(name)
    frame = frame_of(obj)
    path = world_axis(obj)
    a, b = numpy.asarray(path[0], dtype=float), numpy.asarray(path[-1], dtype=float)
    along = (b - a) / numpy.linalg.norm(b - a)
    section = frame["section"]
    radius = section.get("diameter", min(section["width"], section["thickness"])) / 2.0
    return {"ends": (a + along * inset, b - along * inset), "radius": radius, "top": float(max(a[2], b[2])) + radius}


def strand_look(ctx, material, tint, years):
    name = f"weave_{material}_{int(years)}" + ("" if tint is None else "_" + "_".join(f"{value:.3f}" for value in tint))
    if material in LOOKS and name not in bpy.data.materials:
        preset = dict(LOOKS[material])
        key = next(iter(preset))
        params = dict(preset[key])
        if tint is not None:
            params["color"] = tint
        elif key == "paper":
            darken = 1.0 - NATURAL_FIBRE_DARKENING * min(years / YEARS_AT_FULL_AGE, 1.0)
            params["color"] = [params["color"][0] * darken, params["color"][1] * darken ** 1.15, params["color"][2] * darken ** 1.4]
        if key == "fabric":
            params["age"] = min(years / YEARS_AT_FULL_AGE, 1.0)
        if material in STRAND_SHADERS:
            STRAND_SHADERS[material](bpy.data.materials.new(name), params["color"])
        else:
            run(ctx, "material_procedural", name=name, **{key: params})
    return bpy.data.materials.get(name)


def strand_part(ctx, name, data, path, spec, species_name, material, seed):
    frame = new_frame([path[0], path[len(path) // 2]], numpy.array([0.0, 0.0, 1.0]), species_name, "riven", spec["width"], spec["thickness"], seed)
    frame["section"] = {"kind": "shaved", "shape": spec["shape"], "width": spec["width"], "thickness": spec["thickness"], "facets": 12, "wander": 0.0,
                        "edge": min(spec["thickness"] * 0.3, 0.0005), "seed": seed}
    if material != "splint":
        frame["textile"] = material
    return new_part(ctx, name, data, frame)


@command(
    "wood_weave",
    "Weave a seat on four rails or cane a ring: splint, tape, cord, cane or rush; plain, twill, herringbone, four-corner rush or seven-step cane; sags and ages.",
    {
        "name": ref(string("Prefix of the strands' names."), "object", CREATES),
        "rails": names("The four seat rails in order front, right, back, left (wood parts).", SEAT_RAILS, SEAT_RAILS),
        "ring": ref(string("Or one closed seat ring (wood_bend closed) to cane through drilled holes."), "object", EXISTS),
        "pitch": number("seven_step: distance between the drilled cane holes, metres.", LEAST_CANE_PITCH, MOST_CANE_PITCH, 0.0127),
        "material": string("What is woven.", list(STRANDS), "splint"),
        "pattern": string("Over-under pattern.", list(PATTERNS), "plain"),
        "species": string("Species of a splint seat.", list(SPECIES), "ash"),
        "color": color("Colour of tape, cord, cane or rush, linear RGB (default: the material's).", None, False),
        "weft_color": color("Colour of the side-to-side strands when it differs, for a two-colour checker of tape (default: color).", None, False),
        "inset": number("How far from the rail ends the weave starts, in metres (clear of the posts).", 0.0, MAX_LENGTH, 0.02),
        "gussets": boolean("Fill the front corners of a seat wider at the front than at the back first, as on Shaker chairs.", True),
        "years": number("Years of use: the weave sags and its material ages.", 0.0, YEARS, 0.0),
        "density": number("Share of the rail length the strands cover; 1 packs them edge to edge.", None, FRACTION, 0.92, 0.0),
        "seed": integer("Seed of the strands' wood.", 0, MAX_SEED, 0),
    },
    ["name"],
    slow=True,
    family="shapes",
    intents=("weave a tape seat on a Shaker chair", "cane a chair seat", "a woven paper cord seat", "splint seat on a ladder-back"),
    nearest=(("cloth_item", "for loose cloth on furniture"),),
)
def wood_weave(ctx, args):
    spec = STRANDS[args["material"]]
    if args["pattern"] == "seven_step":
        return cane_seat(ctx, args, strand_look(ctx, args["material"], args.get("color"), args["years"]))
    if not args.get("rails"):
        raise bad_args("weave across four rails; only seven-step caning takes a ring")
    if args["pattern"] == "four_corner":
        rails = [rail_of(name, args["inset"]) for name in args["rails"]]
        return rush_seat(ctx, args, spec, rails, strand_look(ctx, args["material"], args.get("color"), args["years"]))
    try:
        rails = [rail_of(name, args["inset"]) for name in args["rails"]]
    except (ValueError, ZeroDivisionError) as error:
        raise bad_args(str(error)) from error
    frame = seat_frame(rails)
    sag = sag_depth(args["material"], args["years"])
    warps, wefts, extra = tape_seat(frame, spec, args["pattern"], sag, args["gussets"], args["density"])
    if len(warps) + len(wefts) > MOST_STRANDS:
        raise bad_args(f"{len(warps) + len(wefts)} strands are too many; weave a wider material or lower the density")
    look = strand_look(ctx, args["material"], args.get("color"), args["years"])
    looks = {"warp": look, "gusset": look, "weft": strand_look(ctx, args["material"], args["weft_color"], args["years"]) if args.get("weft_color") else look}
    made = []
    for kind, paths in (("warp", warps), ("weft", wefts), ("gusset", extra)):
        if not paths:
            continue
        data = MeshData()
        for path in paths:
            data.append(loop_tube(path, spec["width"], spec["thickness"], (0.0, 0.0, 1.0)))
        obj = strand_part(ctx, f"{args['name']}_{kind}", data, paths[0], spec, args["species"], args["material"], args["seed"] * 1000 + len(made))
        if looks[kind] is not None:
            obj.data.materials.clear()
            obj.data.materials.append(looks[kind])
        made.append(obj.name)
    warps_count, wefts_count = len(warps), len(wefts)
    return {"strands": made, "warps": warps_count, "wefts": wefts_count, "gussets": len(extra), "sag": round(sag, 4), "material": args["material"],
            "source": [spec["source"], TAPE_SOURCE]}
