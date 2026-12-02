"""Settling a cloth in the scene and turning it into a mesh object: colliders, the run, the finished mesh and its report."""

import math

import numpy
from mathutils import Euler

from . import fabric_data
from .cloth_contact import Meshes
from .cloth_parts import world_parts
from .cloth_finish import HEM_LAYERS, build_mesh, is_closed
from .cloth_mesh import structural_edges
from .cloth_solver import Cloth, Settings, simulate
from ...core.util import get_object

HISTORY = 24
REACH = 0.1
RELAXATION = 0.004
AGED_RELAXATION = 0.012
SELF_RADIUS = 0.6
POLISH_ROUNDS = 24
POLISH_SETTLED = 1e-4
FINAL_LIFT_PASSES = 32


def placement(location, rotation):
    turn = Euler([math.radians(value) for value in rotation], "XYZ").to_matrix()
    return numpy.array(turn), numpy.asarray(location, dtype=numpy.float64)


def placed(points, location, rotation):
    turn, origin = placement(location, rotation)
    return points @ turn.T + origin


def collider_objects(names):
    """The meshes of the named objects: a mesh itself, or every mesh under an empty, as a prop's parts are."""
    found = []
    for name in names:
        item = get_object(name)
        for part in [item, *item.children_recursive]:
            if part.type == "MESH" and part not in found:
                found.append(part)
    return found


def settle(ctx, pattern, mechanics, points, args, pins=None, extra=(), curved=None, closed=False, pressure=0.0, phases=(), step=None, self_contact=False):
    """Settle the cloth over the named colliders and any extra analytic ones; returns the run and the cloth."""
    import bpy
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objects = collider_objects(args.get("colliders", []))
    meshes = Meshes(world_parts(objects, depsgraph), pattern.count, REACH, [pattern.quads, structural_edges(pattern.quads)[0]])
    cloth = Cloth(pattern, mechanics, points, pins=pins, colliders=[meshes, *extra], curved=curved, closed=closed,
                  relaxation=RELAXATION + AGED_RELAXATION * args.get("age", 0.0), seed=args.get("seed", 0),
                  self_radius=SELF_RADIUS * args.get("spacing", 0.02) if self_contact else 0.0)
    settings = Settings(seed=args.get("seed", 0), seconds=args.get("seconds", 6.0), time_limit=args.get("time_limit", 120.0),
                        jitter=0.01 * args.get("spacing", 0.02), pressure=pressure)
    if step is not None:
        settings.step = step
    run = simulate(cloth, settings, phases)
    cloth.spacing = args.get("spacing", 0.02)
    polish(run, cloth, meshes)
    return run, cloth, meshes


def polish(run, cloth, meshes):
    """Keep collider edges and corners out of the settled cloth with the cloth still holding together: rounds of
    pushing faces off the colliders' edges, corners and face middles, each followed by the stretch constraints and the
    vertex contacts, so a pushed face takes its neighbours along instead of standing up as a spike; then a last
    lift, push and lift without constraints clears what the constraints pulled back in."""
    for _ in range(POLISH_ROUNDS):
        before = run.points.copy()
        run.points = meshes.lift(run.points, cloth.offset, passes=1)
        run.points = meshes.press_out(run.points, cloth.pattern.quads, cloth.offset, cloth.spacing, passes=1)
        for _ in range(run.settings.passes):
            cloth.distances.project(run.points, run.inverse_mass, run.step)
            meshes.resolve(run.points, run.points, cloth.offset, 0.0)
        run.points[run.pinned] = run.pin_positions
        if numpy.abs(run.points - before).max() < POLISH_SETTLED:
            break
    run.points = meshes.lift(run.points, cloth.offset, passes=FINAL_LIFT_PASSES)
    run.points = meshes.press_out(run.points, cloth.pattern.quads, cloth.offset, cloth.spacing)
    run.points = meshes.lift(run.points, cloth.offset, passes=FINAL_LIFT_PASSES)


def make_object(ctx, name, run, cloth, material=None):
    import bpy
    from ...core.util import link_object
    mesh, centre, _ = build_mesh(name, run.points, cloth.pattern, cloth.mechanics["thickness"], cloth.closed, getattr(cloth, "cord", 0.0),
                                 cloth.mechanics.get("hem_layers", HEM_LAYERS))
    obj = link_object(ctx, name, mesh)
    obj.location = centre.tolist()
    ctx.view_layer.update()
    if material is not None:
        obj.data.materials.append(bpy.data.materials[material])
    return obj


def collider_gap(meshes, obj, cloth):
    """The smallest gap between the colliders' vertices and edges and the finished cloth shell, if any comes within the
    contact offset; negative when one pokes into the cloth."""
    if meshes.tree is None:
        return None
    local = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", local)
    points = local.reshape(-1, 3) + numpy.array(obj.location)
    polygons = [list(polygon.vertices) for polygon in obj.data.polygons]
    gap = meshes.collider_gap(points, polygons, cloth.offset, cloth.spacing)
    return None if gap is None else round(gap, 5)


def history(energies):
    if not energies:
        return []
    picks = numpy.linspace(0, len(energies) - 1, min(HISTORY, len(energies))).astype(int)
    return [float(f"{energies[index]:.4g}") for index in picks]


def report(obj, run, cloth, meshes, fabric):
    clearance = meshes.clearance(numpy.concatenate([run.points, run.points[cloth.pattern.quads].mean(axis=1)])) if meshes.tree is not None else numpy.full(1, numpy.inf)
    return {
        "name": obj.name,
        "fabric": fabric,
        "vertices": len(obj.data.vertices),
        "faces": len(obj.data.polygons),
        "closed": is_closed(obj.data),
        "settled": True,
        "cloth_seconds": round(run.time, 3),
        "steps": run.steps,
        "engine": run.engine,
        "step_ms": round(run.step * 1000.0, 3),
        "wall_seconds": round(run.wall, 2),
        "energy": float(f"{run.energies[-1]:.4g}"),
        "energy_threshold": float(f"{run.threshold():.4g}"),
        "energy_history": history(run.energies),
        "calm_seconds": round(run.calm, 3),
        "max_strain": round(cloth.distances.strain(run.points), 4),
        "min_clearance": round(float(clearance.min()), 5) if numpy.isfinite(clearance.min()) else None,
        "contact_offset": round(cloth.offset, 5),
        "collider_gap": collider_gap(meshes, obj, cloth),
        "bending_length_mm": round(fabric_data.bending_length(fabric) * 1000.0, 1) if fabric in fabric_data.FABRICS else None,
    }
