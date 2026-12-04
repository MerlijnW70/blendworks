import json
import time

from ...core.errors import bad_args
from ..cad.cad_scene import FINISH_INTENT_PROPERTY
from .organic_attributes import carry_attributes
from .organic_check import build_check
from .organic_contacts import build_root_of, contact_points, neighbours_of
from .organic_field import Finish, default_out, local_reports, op_reports
from .organic_neighbours import neighbour_totals
from .organic_mesh_io import FINISH_PROPERTY, kept_envelope, largest_shell, mesh_arrays, mesh_hash, replaced, soundness


SETTINGS = ("resolution", "max_out", "max_in", "lock_margin", "keep", "engine", "local_fields", "clearance")


def finish(ctx, obj, args):
    began = time.perf_counter()
    envelope = kept_envelope(obj)
    vertices, triangles = mesh_arrays(envelope)
    if len(triangles) == 0:
        raise bad_args(f"{obj.name} has no faces to finish")
    root = build_root_of(obj)
    before = build_check(root, {obj.name: envelope}) if root is not None else None
    locks, touched = contact_points(obj, vertices, triangles, args["lock_margin"]) if args["lock_margin"] > 0.0 else ([], [])
    work = Finish(vertices, triangles, args["operations"], {key: args[key] for key in SETTINGS if key in args})
    neighbours = neighbours_of(obj, vertices, default_out(work.envelope, args.get("max_out")) + args["clearance"])
    result = work.run(locks, neighbours)
    (kept_vertices, kept_triangles), dropped = largest_shell(result["vertices"], result["triangles"])
    if len(kept_triangles) == 0:
        raise bad_args(f"the finished form of {obj.name} is empty; the operations removed the whole part")
    mesh = replaced(ctx, obj, envelope, kept_vertices, kept_triangles, args["triangles"])
    attributes = carry_attributes(envelope, mesh)
    final_vertices, final_triangles = mesh_arrays(mesh)
    sound = soundness(final_vertices, final_triangles)
    ctx.view_layer.update()
    after = build_check(root) if root is not None else None
    grid = result["grid"]
    operations = op_reports(args["operations"], result)
    reply = {
        "name": obj.name,
        "engine": work.engine,
        "intent": obj.get(FINISH_INTENT_PROPERTY),
        "field": {"voxels": list(grid.size), "voxel_mm": round(grid.step * 1000.0, 4), "local": local_reports(result["blocks"])},
        "limits": {key: round(value * 1000.0, 3) for key, value in result["limits"].items()} | {"unit": "mm"},
        "locks": {"points": result["locks"], "touching": touched},
        "operations": operations,
        "neighbours": {**neighbour_totals(operations, result["neighbours"], result["clearance"]), "in_reach": work.reached},
        "mesh": {**sound, "marched_triangles": int(len(result["triangles"])), "dropped_shells_mm3": dropped, "hash": mesh_hash(final_vertices, final_triangles)},
        "envelope": envelope.name,
        "attributes": attributes,
        "seconds": {**work.seconds, "total": round(time.perf_counter() - began, 3)},
    }
    if before is not None:
        reply["check"] = {"envelopes": before, "finished": after}
    obj[FINISH_PROPERTY] = json.dumps({"operations": len(args["operations"]), "hash": reply["mesh"]["hash"], "envelope": envelope.name})
    return reply
