import os
import re
import time

from ....core.errors import bad_args
from ....core.limits import PATH_LENGTH
from ....core.registry import command
from ....core.schema import REPLACES, array, number, ref, string, vector3
from ..cad_check import plausibility
from ..cad_errors import cad_error
from ..cad_look import dress
from ..cad_measurements import MEASUREMENTS, measurement_data
from ..cad_process import exact_overlaps, run_model
from ..cad_scene import build_root, cad_root, free_names, part_objects, record_connections, record_finishes, remove_build
from ..cad_vocabulary import KINDS, MATERIALS, SOFT
from ..limits_cad import (COARSEST_TOLERANCE, DEFAULT_MEMORY_MB, DEFAULT_RUN_SECONDS, DEFAULT_TOLERANCE, FINEST_TOLERANCE, LEAST_MEMORY_MB, LEAST_RUN_SECONDS,
                          MOST_MASS_KG, MOST_MEMORY_MB, MOST_PARTS, NAME_CHARACTERS, MOST_RUN_SECONDS, MOST_TRIANGLES, SOURCE_CHARACTERS)

NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]*$")
CONTRACT = (f"CadQuery source (OpenCascade solids, metres, Z up, resting on z 0) defining parts() -> {{name: Workplane or Shape}}, "
            f"materials() -> {{name: material}} for every part ({', '.join(MATERIALS)}), connections() -> [{{a, b, kind}}] ({', '.join(KINDS)}) "
            f"optionally colors() -> {{name: [r, g, b]}} (linear, paints metal and wood, dyes plastic, fabric, leather, ceramic) "
            f"and finishes() -> {{name: {{kind: organic, intent}}}} for parts built as simple envelopes and finished later (horns, claws, scrollwork); "
            f"photo measurements given in measurements are read through the global measured.")


def source_file(ctx, args, folder):
    if ("source" in args) == ("path" in args):
        raise bad_args("give either source (the code inline) or path (a .py file in the workspace)")
    if "path" in args:
        return ctx.workspace.existing(args["path"], (".py",))
    path = os.path.join(folder, "model.py")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(args["source"])
    return path


def checked_size(result, meshes):
    if len(result["parts"]) > MOST_PARTS:
        raise cad_error("cad_too_big", f"the model makes {len(result['parts'])} parts, more than {MOST_PARTS}")
    triangles = sum(len(faces) for _, faces in meshes)
    if triangles > MOST_TRIANGLES:
        raise cad_error("cad_too_big", f"the parts' meshes hold {triangles} triangles, more than {MOST_TRIANGLES}")


def part_summary(objects, records):
    return [{"name": objects[entry["name"]].name, "part": entry["name"], "material": entry["material"], "volume_cm3": round(entry["volume"] * 1e6, 2),
             "triangles": entry["triangles"]} for entry in records]


@command(
    "cad_build",
    "Make any made object or product as exact CadQuery parts: each part an object with materials and connections, a STEP file and a plausibility check.",
    {
        "name": ref(string("Root object of the build; building again under the same name replaces that build.", max_length=NAME_CHARACTERS), "object", REPLACES),
        "source": string(CONTRACT, max_length=SOURCE_CHARACTERS),
        "path": string("Instead of source: a .py file in the workspace with the same contract.", max_length=PATH_LENGTH),
        "measurements": MEASUREMENTS,
        "location": vector3("Where the model's origin goes in the scene, metres.", [0.0, 0.0, 0.0]),
        "tolerance": number("Largest distance between a part's mesh and its exact surface, metres; small parts get finer meshes.", FINEST_TOLERANCE, COARSEST_TOLERANCE, DEFAULT_TOLERANCE),
        "time_limit": number("Seconds the CAD code may run before it is stopped.", LEAST_RUN_SECONDS, MOST_RUN_SECONDS, DEFAULT_RUN_SECONDS),
        "memory_mb": number("Memory the CAD process may use, MB.", LEAST_MEMORY_MB, MOST_MEMORY_MB, DEFAULT_MEMORY_MB),
        "mass_kg": array(number("Kilograms.", 0.0, MOST_MASS_KG), "Expected total mass [low, high] in kg (a published weight); a total outside it becomes a warning.", 2, 2),
    },
    ["name"],
    slow=True,
    timeout=300,
    writes_files=True,
    destructive_when="a CAD build of this name exists (it is replaced) or cad/<name>/ holds files",
    family="shapes",
    intents=("make a product", "make an object", "build a bicycle", "make a kettle", "model a desk lamp", "make an office chair", "model a toolbox",
             "build a wheelbarrow", "make a cabinet with a drawer and a hinged door", "model a machine from parts", "CAD model with screws and hinges",
             "make a guitar", "make an ironing board", "build a birdhouse", "make a backpack", "model an appliance", "make a tool", "make furniture from steel and plywood"),
    nearest=(("wood_recipe", "for wooden furniture built joint by joint"), ("prop_family", "for a ready prop from a family"), ("sweep", "for a single bent tube or cable")),
)
def cad_build(ctx, args):
    began = time.perf_counter()
    name = args["name"]
    if not NAME.match(name):
        raise bad_args("name must start with a letter and hold only letters, digits, _ and -")
    folder = os.path.join(ctx.workspace.root, "cad", name)
    os.makedirs(folder, exist_ok=True)
    source = source_file(ctx, args, folder)
    step = os.path.join(folder, f"{name}.step")
    measurements = measurement_data(ctx.workspace, args.get("measurements"))
    result, meshes = run_model(ctx.workspace.root, source, folder, step, args, measurements)
    checked_size(result, meshes)
    existing = cad_root(name)
    if existing is not None:
        remove_build(ctx.view_layer, existing)
    free_names(name, result["parts"])
    mass_range = args.get("mass_kg")
    if mass_range is not None and mass_range[0] > mass_range[1]:
        raise bad_args("mass_kg is [low, high] with low at most high")
    report = plausibility(result["parts"], meshes, result["connections"], exact_overlaps(ctx.workspace.root, folder, args), mass_range)
    summary = {"source": ctx.workspace.relative(source), "step": ctx.workspace.relative(step), "parts": len(result["parts"]), "connections": len(result["connections"])}
    root = build_root(ctx, name, args["location"], summary)
    objects = part_objects(ctx, root, result["parts"], meshes)
    ctx.view_layer.update()
    record_connections(objects, result["connections"])
    finishes = record_finishes(objects, result.get("finishes", {}))
    look = dress(ctx, root, objects, result["parts"], result.get("colors", {}))
    soft = [objects[entry["name"]].name for entry in result["parts"] if entry["material"] in SOFT]
    reply = {"name": root.name, **summary, "check": report, "parts_made": part_summary(objects, result["parts"]), "looks": look,
             "seconds": {"cad": result["process_seconds"], "cad_steps": result["seconds"], "check": report["seconds"]["total"], "total": round(time.perf_counter() - began, 3)},
             "isolation": result["isolation"]}
    if measurements:
        reply["measurements"] = {name: {"record": entry["record"], "dimensions": entry["result"].get("dimensions")} for name, entry in measurements.items()}
        reply["next"] = "score it against the photograph with photo_fidelity and adjust the parts the difference image shows"
    if measurements or result.get("assumptions"):
        reply["assumptions"] = result.get("assumptions", [])
        outside = [entry["quantity"] for entry in reply["assumptions"] if entry.get("outside_range")]
        if outside:
            reply["assumptions_outside_range"] = {"quantities": outside, "meaning": "these assumed sizes lie outside the range the code itself states; fix the value or the range"}
    if soft:
        reply["soft_parts"] = {"names": soft, "next": "drape them with cloth_drape over the solids beneath (colliders), so soft goods are not left as boxes"}
    if finishes:
        reply["finishes"] = {"parts": finishes, "next": "the check above holds for these envelopes; finish each with organic_finish, its intent as the guide, then read the check it returns"}
    if result.get("printed"):
        reply["printed"] = result["printed"]
    return reply
