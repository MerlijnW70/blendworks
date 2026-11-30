from ...core.errors import bad_args
from ...core.util import require_free_name
from .engine_age import apply_age
from .engine_assembly import build_engine
from .engine_clip import make_clip
from .engine_cutaway import cut_material, section_engine
from .engine_design import DesignError, build_design
from .engine_materials import assign_materials, unwrap
from .engine_pose import pose_engine
from .display_stand import MASS_PROPERTY, MOUNT_PROPERTY, REST_PROPERTY, mesh_volume
from .engine_block import mount_points
from .engine_materials import CAST, DENSITIES
from mathutils import Vector


def make_engine(ctx, args):
    name = args.get("name", "engine")
    require_free_name(name)
    try:
        design = build_design(args["layout"], args["cylinders"], args.get("bank_angle"), args.get("bore"), args.get("stroke"), args.get("rod_length"),
                              displacement_m3(args.get("displacement")), args.get("compression_ratio"), args.get("firing_order"), args["valves"])
    except DesignError as error:
        raise bad_args(str(error)) from error
    engine = build_engine(ctx, name, design, args["location"])
    pose_engine(engine.movers, args["crank_angle"])
    if args["materials"]:
        made = assign_materials(ctx, engine, args["wear"])
        apply_age(ctx, engine, made, args["wear"])
    if args["cutaway"]:
        section_engine(ctx, engine, cut_material(f"{name}_cut", args["cut_color"]))
    unwrap(ctx, engine)
    clip = make_clip(ctx, engine, f"{name}_run", args["revolutions"], args["frames_per_turn"], args["crank_angle"]) if args["revolutions"] else None
    engine.base[MOUNT_PROPERTY] = [list(engine.root.matrix_basis @ Vector(point[:3])) + list(point[3:]) for point in mount_points(design)]
    engine.base[MASS_PROPERTY] = engine_mass(engine)
    if "oil_pan" in engine.parts:
        engine.base[REST_PROPERTY] = engine.parts["oil_pan"].name
    return engine, {"name": name, "mass": round(engine.base[MASS_PROPERTY], 2), "design": design.report(), "parts": sorted(obj.name for obj in engine.parts.values()), "roles": roles(engine),
            "fasteners": engine.fasteners, "clip": clip}


def roles(engine):
    counts = {}
    for role in engine.roles.values():
        counts[role] = counts.get(role, 0) + 1
    return dict(sorted(counts.items()))


def displacement_m3(litres):
    return None if litres is None else litres / 1000.0




def engine_mass(engine):
    total = 0.0
    for key, obj in engine.parts.items():
        role = engine.roles[key]
        if obj.type == "MESH" and role in CAST:
            total += mesh_volume(obj) * DENSITIES[CAST[role]]
    return total
