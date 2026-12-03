"""The prop_family command: a complete, correctly sized and joined object from a family, a type and a seed."""

import bpy
from mathutils import Matrix, Vector

from ....core.limits import MAX_SEED
from ..limits_props import PROP_DIMENSION
from ..prop_build import build
from ..prop_checks import inspect
from ..prop_families import PLANNERS
from ..prop_materials import assign
from ..prop_spec import asset_spec
from ..prop_standards import FORM_RECIPES, MIN_RADII, RECIPE_FAMILIES, TYPES, family_of
from ..wood_recipe import load
from .wood_recipe import replay
from ..prop_variants import resolve
from ....core.registry import command
from ....core.schema import CREATES, boolean, described, integer, number, obj, ref, string, vector3
from ....core.util import require_free_name


def dimension_fields():
    names = sorted({name for spec in TYPES.values() for name in spec["params"]} | {name for spec in TYPES.values() for ranges in spec.get("style_ranges", {}).values() for name in ranges})
    return {name: number(f"Override of {name}: metres, degrees (back_rake, splay), litres (volume) or kilograms (head_mass).", 0.0, PROP_DIMENSION) for name in names}


def style_fields():
    names = sorted({name for spec in TYPES.values() for name in spec["styles"]})
    return {name: string(f"Style choice {name}; the family's report lists the options.") for name in names}


@command(
    "prop_family",
    "Build a chair, table, stool, shelf, bottle, jar, crate, bucket, hammer, screwdriver or wrench from a seed: cited sizes, parts joined as made, UVs and worn materials.",
    {
        "family": string("Family and type.", list(TYPES)),
        "name": ref(string("Name of the root empty; parts are named <name>_<part>."), "object", CREATES),
        "seed": integer("Seed of the variant: style, proportions and part shapes inside the family's ranges. Without it the defaults are built.", 0, MAX_SEED),
        "dimensions": described(obj(dimension_fields()), "Dimensions to set instead of the drawn ones; each type takes the names its report lists under variant.ranges."),
        "styles": described(obj(style_fields()), "Styles to set instead of the drawn ones; each type takes the names its report lists under variant.styles."),
        "location": vector3("Where the base centre stands, in metres.", [0.0, 0.0, 0.0]),
        "materials": boolean("Give every part its default material with wear.", True),
    },
    ["family"],
    slow=True,
    family="shapes",
    intents=("a wooden chair, table, stool or bookcase", "a glass bottle with a screw cap or a jar with a lid", "a hammer, screwdriver or spanner",
             "a wooden crate or a galvanised bucket", "many plausible variants of an everyday object"),
    nearest=(("lathe", "to turn a single custom part"), ("extrude_outline", "for one flat plate")),
)
def prop_family(ctx, args):
    kind = args["family"]
    name = args.get("name", kind.split("/")[1])
    require_free_name(name)
    variant = resolve(kind, args.get("seed"), args.get("dimensions", {}), args.get("styles", {}))
    if variant.styles.get("form", "frame") != "frame":
        return made_by_recipe(ctx, name, kind, variant, args)
    plan = PLANNERS[kind](variant)
    built = build(ctx, name, plan, args["location"])
    styles = dict(variant.styles)
    materials = assign(ctx, name, plan, built["objects"], styles, args.get("seed") or 0, family_of(kind)) if args["materials"] else {}
    radius, source = MIN_RADII[family_of(kind)]
    checks = inspect(ctx, name, plan, built["objects"], radius)
    triangles = sum(sum(len(polygon.vertices) - 2 for polygon in obj.data.polygons) for obj in built["objects"].values())
    return {
        "name": name,
        "family": kind,
        "variant": variant.report(),
        "parts": [{"name": built["objects"][part.name].name, "role": part.role, "worn": round(built["worn"][part.name], 3)} for part in plan.parts],
        "joints": [joint.report() for joint in plan.joints],
        "triangles": triangles,
        "min_edge_radius": {"radius": radius, "source": source},
        "checks": checks,
        "materials": {key: {"preset": value["preset"], "overlay": value["overlay"]} for key, value in materials.items()},
        "uv": {"coverage": built["uv"]["coverage"], "texel_density": built["uv"]["texel_density"]},
        "spec": asset_spec(name, kind, plan, triangles, len(materials)),
        "notes": plan.notes,
        "design_to_world": design_to_world(plan, built["offset"], args["location"]),
    }


SIZE_SLACK = 0.02


def made_by_recipe(ctx, name, kind, variant, args):
    recipe_name = FORM_RECIPES[variant.styles["form"]]
    recipe = load(recipe_name)
    given = variant.dims if kind in RECIPE_FAMILIES else args.get("dimensions", {})
    params = {key: value for key, value in given.items() if key in recipe.get("params", {})}
    _, results = replay(ctx, recipe_name, name, params, args.get("seed") or 0)
    assembled = next(result for tool, result in results if tool == "wood_assemble")
    assembled = dict(assembled, triangles=sum(sum(len(polygon.vertices) - 2 for polygon in bpy.data.objects[part].data.polygons) for part in assembled["names"]))
    root = bpy.data.objects[assembled["name"]]
    root.location = Vector(args["location"])
    ctx.view_layer.update()
    return {
        "name": root.name,
        "family": kind,
        "variant": dict(variant.report(), recipe=recipe_name),
        "parts": [{"name": part_name} for part_name in assembled["names"]],
        "joints": assembled["joints"],
        "triangles": assembled["triangles"],
        "size": assembled["size"],
        "checks": {"worst_gap": assembled["worst_gap"], "worst_penetration": assembled["worst_penetration"], "on_the_floor": assembled["on_the_floor"]},
        "uv": assembled["uv"],
        "recipe_params": recipe.get("params", {}),
        "spec": recipe_spec(name, kind, assembled, len({obj.data.materials[0].name for obj in (bpy.data.objects[n] for n in assembled["names"]) if obj.data.materials})),
    }


def recipe_spec(name, kind, assembled, materials):
    return {
        "name": f"{name} ({kind})",
        "format": "glb",
        "size": {axis: [round(value * (1.0 - SIZE_SLACK), 4), round(value * (1.0 + SIZE_SLACK), 4)] for axis, value in zip("xyz", assembled["size"])},
        "origin": "bottom-centre",
        "manifold": True,
        "triangles": {"max": TYPES[kind]["triangles"]},
        "uv": {"required": True, "maxOverlap": 0.01},
        "parts": {"maxFloating": 0, "tolerance": 0.001},
        "views": ["front", "three-quarter"],
        "materials": {"min": 1, "max": max(materials, 1)},
    }


def design_to_world(plan, offset, location):
    """The matrix from the plan's design frame, in which notes such as a jaw's centre are stated, to world space."""
    matrix = Matrix.Translation(Vector(location) + offset)
    if plan.frame is not None:
        matrix = matrix @ plan.frame
    return [[round(value, 9) for value in row] for row in matrix]
