from ....core.errors import bad_args
from ....core.limits import LEAST_PATH_POINTS, MAX_LENGTH, TURN
from ....core.registry import command
from ....core.schema import array, boolean, integer, length, number, obj, point3, points3, ref, string, vector3
from ....core.util import get_mesh_object
from ..organic_finish_run import finish
from ..organic_ops import NEEDS
from ..organic_side import SIDES
from ..limits_organic import (DEFAULT_CLEARANCE, DEFAULT_LOCK_MARGIN, DEFAULT_RESOLUTION, DEFAULT_TRIANGLES, LEAST_RESOLUTION, LEAST_TRIANGLES, MOST_CURVE_POINTS, MOST_KEEPS,
                              MOST_OPERATIONS, MOST_PROFILE_POINTS, MOST_PROFILE_SCALE, MOST_RESOLUTION, MOST_SMOOTH_ROUNDS, MOST_TRIANGLES)


def size(description):
    return length(description)


def multipliers(description):
    return array(number("Multiplier.", 0.0, MOST_PROFILE_SCALE), description, 1, MOST_PROFILE_POINTS)


OPERATION = obj({
    "kind": string("spike: horn, tooth, talon or spine; ridge: crest or fin along points; relief: raised bead or scroll along points; groove: cut along points; "
                   "socket: smooth hollow (eye, nostril); bulge or pinch: push out or in around a point; smooth: smooths around a point.", list(NEEDS)),
    "at": point3("spike, socket, bulge, pinch, smooth: point in the object's local frame, moved onto the envelope's surface unless on_surface is false."),
    "points": points3("ridge, relief, groove: points of the curve in the local frame; the curve runs smoothly through them and lies on the surface.", LEAST_PATH_POINTS, MOST_CURVE_POINTS),
    "on_surface": boolean("Move at and points onto the envelope's surface first.", True),
    "side": string("Face that at and points go to: outer, the visible outside of a thin shell (its convex face); inner, the face toward the shell's hollow; nearest, the closest face. "
                   "On solid parts all three give the closest face.", list(SIDES), "outer"),
    "along": vector3("Move at and points along this direction onto the chosen side's face instead of to the closest point: outer takes the face looking against it, inner the face looking along it."),
    "direction": vector3("spike: direction it grows in; default: the surface normal at its base."),
    "length": size("spike: from the surface to its tip, metres."),
    "base_radius": size("spike: radius at its base, metres."),
    "tip_radius": size("spike: radius of its rounded tip, metres; default 0.15 of the base radius."),
    "bend": number("spike: degrees its centre line turns from base to tip (a curved horn or claw).", -TURN, TURN),
    "bend_toward": vector3("spike: direction the tip bends toward; default: up, or +X for an upright spike."),
    "height": size("ridge, relief: height above the surface, metres."),
    "width": size("ridge, relief, groove: width at the surface, metres."),
    "depth": size("groove, socket: depth below the surface, metres."),
    "height_profile": multipliers("ridge, relief: height multipliers spread evenly along the curve, such as [0.2, 1, 0.2]."),
    "width_profile": multipliers("ridge, relief, groove: width multipliers spread evenly along the curve."),
    "depth_profile": multipliers("groove: depth multipliers spread evenly along the curve."),
    "radius": size("socket: radius of its opening; bulge, pinch, smooth: radius of the region, metres."),
    "radii": array(size("Radius."), "socket: two radii across the opening instead of radius, for an elliptical hollow (the first along orient).", 2, 2),
    "orient": vector3("socket: direction of the first radius across the opening."),
    "amount": size("bulge, pinch: how far the surface moves at the centre, metres."),
    "strength": integer("smooth: smoothing rounds.", 1, MOST_SMOOTH_ROUNDS, 10),
    "voxel": size("ridge, relief, groove, socket, bulge, pinch: voxel size of the local field this operation is computed in when it is finer than the part's field, metres; "
                  "default: a third of the operation's smallest size (width, depth, height, radius or amount)."),
    "blend": number("Radius over which the change blends into the surface, metres; default: from the operation's size.", 0.0, MAX_LENGTH),
}, ["kind"])

KEEP = obj({"at": point3("Centre of a region to keep exactly, local frame."), "radius": size("Radius of the region, metres.")}, ["at", "radius"])


def checked(args):
    for index, op in enumerate(args["operations"]):
        if op["kind"] == "socket" and "radius" not in op and "radii" in op:
            op["radius"] = max(op["radii"])
        missing = [name for name in NEEDS[op["kind"]] if name not in op]
        if missing:
            raise bad_args(f"operations[{index}] ({op['kind']}) needs {', '.join(missing)}")


@command(
    "organic_finish",
    "Finish a mesh part, such as a CAD envelope, into organic form: horns, teeth, crests, scrollwork, grooves, sockets, bulges, keeping its connections.",
    {
        "name": ref(string("Mesh object to finish; its mesh is replaced, its name, materials and parent stay. Finishing it again starts from its first envelope."), "object"),
        "operations": array(OPERATION, "Operations in order, each blending smoothly into the form before it.", 1, MOST_OPERATIONS),
        "resolution": integer("Voxels of the distance field along its longest side; details smaller than one voxel vanish.", LEAST_RESOLUTION, MOST_RESOLUTION, DEFAULT_RESOLUTION),
        "triangles": integer("Triangle budget of the finished mesh.", LEAST_TRIANGLES, MOST_TRIANGLES, DEFAULT_TRIANGLES),
        "max_out": size("How far the finished surface may grow out of the envelope, metres; default 0.35 of the envelope's longest side."),
        "max_in": size("How deep the finished surface may cut into the envelope, metres; default half the envelope's thickest point."),
        "lock_margin": number("Distance around each contact with another part (recorded connections and touching parts) that stays exactly as the envelope, metres.", 0.0, MAX_LENGTH, DEFAULT_LOCK_MARGIN),
        "clearance": number("Least gap the finished part keeps to neighbouring parts (recorded connections and parts within reach of its growth); growth closer than this is cut back, metres.",
                            0.0, MAX_LENGTH, DEFAULT_CLEARANCE),
        "keep": array(KEEP, "More regions that stay exactly as the envelope.", 0, MOST_KEEPS, []),
        "local_fields": boolean("Compute small operations in local fields at their own finer voxel size, merged into the part's field, so fine detail on a large part stays.", True),
        "engine": string("kernels: the native kernels; python: the reference path; auto: kernels when built.", ["auto", "kernels", "python"], "auto"),
    },
    ["name", "operations"],
    slow=True,
    timeout=300,
    family="shapes",
    intents=("sculpt organic detail on a CAD part", "make a dragon head with horns and teeth", "add horns", "add claws and talons to feet", "raised filigree scrollwork on a band",
             "lion's paw foot on a furniture leg", "gnarled branch handle", "gargoyle face on a block", "eye sockets and nostrils", "carve a mouth line",
             "add a crest or spines along a back", "organic finish of an envelope"),
    nearest=(("cad_build", "for the construction itself; build the envelope there first"), ("wood_carve", "for carving wooden parts with a tool"),
             ("noise_displace", "for random surface noise")),
)
def organic_finish(ctx, args):
    checked(args)
    return finish(ctx, get_mesh_object(args["name"]), args)
