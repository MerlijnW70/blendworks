from collections import Counter

import bpy
import bmesh
import numpy
from mathutils import Vector

from ..limits_wood import LEAST_PART_SIZE, MOST_CONTACTS, TOUCHES, YEARS
from ....core.limits import MAX_LENGTH, FRACTION, MAX_SEED
from ....core.errors import bad_args
from ....core.registry import command
from ....core.schema import CREATES, array, boolean, described, integer, names, number, obj, ref, string, vector3
from ....core.util import link_object, require_free_name
from ...materials.timber import ABRASION_ATTRIBUTE, DUST_ATTRIBUTE, CHECKS_ATTRIBUTE, FINISH_AGE_ATTRIBUTE, GLUE_ATTRIBUTE, GRIME_ATTRIBUTE, PATINA_ATTRIBUTE, SCUFF_ATTRIBUTE, WEAR_ATTRIBUTE
from ..prop_build import run
from ..prop_checks import Solid, pair_fit
from ..wood_bark import with_bark
from ..wood_build import centre_origin, wood_part, wood_parts
from ..wood_grain import carry_piece, frame_of, write_grain
from ..wood_joinery import ring_distance
from ..wood_joinery_records import joints_of
from ..wood_contacts import USE_SOURCE, inferred_contacts
from ..wood_level import levelled_feet
from ..wood_use import ROOM_LIGHT_SHARE, refine, CONTACTS, aged, board_shrink, checks_of, dent_sites, dented, dose_sources, exposure_of, finish_age, obstacles, seasoned, summary, unit_rows

GLUE_REACH = 0.004
SEAM_REACH = 0.0012
SEAM_SOURCE = "wherever two parts meet, the joint line holds squeezed-out glue and the finish pools in the hairline gap, so every seam, the exit of a through tenon too, shows as a fine dark line (Flexner 2005; estimate of the width)"
SLIVER_AREA = 1e-12
ROUND_MOUTHS = ("tapered", "round")
WELDS = (2e-6, 6e-6, 2e-5)
BOARDS = ("board", "sawn", "carved")
UV_ANGLE = 60.0
CONTACT = obj({
    "kind": string("What touches: hand, body (clothing), heel (shoes), object (things set down and slid on a top) or floor (the feet on the floor).", list(CONTACTS)),
    "point": vector3("Where, in metres (not for floor)."),
    "radius": number("How far the touch spreads, in metres.", LEAST_PART_SIZE, MAX_LENGTH, 0.05),
    "per_day": number("Touches per day.", 0.0, TOUCHES, 2.0),
    "facing": vector3("Direction the touch comes from; only surfaces facing it are touched. Omit for a grip that goes all round."),
}, ["kind"])


def point_attribute(obj, name, values):
    mesh = obj.data
    attribute = mesh.attributes.get(name) or mesh.attributes.new(name, "FLOAT", "POINT")
    attribute.data.foreach_set("value", numpy.asarray(values, dtype=numpy.float32))


def world_points(obj):
    coordinates = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", coordinates)
    matrix = numpy.array(obj.matrix_world)
    return coordinates.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def world_normals(obj):
    normals = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("normal", normals)
    return unit_rows(normals.reshape(-1, 3) @ numpy.array(obj.matrix_world.to_3x3()).T)


def mesh_edges(obj):
    edges = numpy.empty(len(obj.data.edges) * 2, dtype=numpy.int64)
    obj.data.edges.foreach_get("vertices", edges)
    return edges.reshape(-1, 2)


def straight_corner(face):
    for loop in face.loops:
        here = loop.vert.co
        if (loop.link_loop_next.vert.co - here).cross(loop.link_loop_prev.vert.co - here).length <= 2.0 * SLIVER_AREA:
            return True
    return False


def restore(bm, triangles, corners, material, smooth):
    chords = list(dict.fromkeys(edge for triangle in triangles for edge in triangle.edges))
    bmesh.ops.delete(bm, geom=triangles, context="FACES_ONLY")
    bmesh.ops.delete(bm, geom=[edge for edge in chords if edge.is_valid and not edge.link_faces], context="EDGES")
    restored = bm.faces.new(corners)
    restored.material_index, restored.smooth = material, smooth


def split_faces(bm, faces):
    kept = {face: (list(face.verts), face.material_index, face.smooth) for face in faces}
    made = bmesh.ops.triangulate(bm, faces=faces, quad_method="BEAUTY", ngon_method="BEAUTY")
    groups = {}
    for triangle, source in made["face_map"].items():
        groups.setdefault(source, []).append(triangle)
    for source in faces:
        triangles = groups.get(source, [])
        if any(len(edge.link_faces) > 2 for triangle in triangles for edge in triangle.edges):
            restore(bm, triangles, *kept[source])


def split_ngons(obj):
    for distance in WELDS:
        if welded(obj, distance):
            break
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        split_faces(bm, [face for face in bm.faces if len(face.verts) > 4 and not straight_corner(face)])
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()


def folded(bm):
    uses = Counter()
    bm.verts.index_update()
    for triangle in bm.calc_loop_triangles():
        corners = [loop.vert.index for loop in triangle]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            uses[(min(a, b), max(a, b))] += 1
    return any(count > 2 for count in uses.values())


def welded(obj, distance):
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=distance)
        bmesh.ops.dissolve_degenerate(bm, dist=distance, edges=bm.edges[:])
        if any(len(edge.link_faces) != 2 for edge in bm.edges) or any(not vert.is_manifold for vert in bm.verts) or folded(bm):
            return False
        bm.to_mesh(obj.data)
        return True
    finally:
        bm.free()


def set_world_points(obj, points):
    inverse = numpy.array(obj.matrix_world.inverted())
    obj.data.vertices.foreach_set("co", (points @ inverse[:3, :3].T + inverse[:3, 3]).ravel())
    obj.data.update()


def joint_fits(parts, joints):
    solids = {part.name: Solid(part) for part in parts}
    fits = []
    for joint in joints:
        gap, deepest = pair_fit(solids[joint["host"]], solids[joint["member"]])
        fits.append({"kind": joint["kind"], "host": joint["host"], "member": joint["member"], "gap": None if gap is None else round(gap, 6),
                     "penetration": round(deepest, 6)})
    return fits


def glue_lines(parts, joints):
    mouths = [joint["mouth"] for joint in joints]
    radii = [joint["radius"] for joint in joints]
    placed = [(part, world_points(part)) for part in parts]
    boxes = [(points.min(axis=0) - SEAM_REACH, points.max(axis=0) + SEAM_REACH) if len(points) else None for _, points in placed]
    trees = {}
    for index, (part, points) in enumerate(placed):
        nearest = ring_distance(points, mouths, radii)
        glue = numpy.maximum(numpy.clip(1.0 - nearest / GLUE_REACH, 0.0, 1.0), seam_share(points, index, placed, boxes, trees))
        point_attribute(part, GLUE_ATTRIBUTE, glue)


def seam_share(points, index, placed, boxes, trees):
    gaps = numpy.full(len(points), SEAM_REACH)
    for other, (part, _) in enumerate(placed):
        if other == index or boxes[other] is None or not len(points):
            continue
        low, high = boxes[other]
        inside = numpy.nonzero(numpy.all((points >= low) & (points <= high), axis=1))[0]
        if not len(inside):
            continue
        if other not in trees:
            trees[other] = obstacles([part])
        tree = trees[other]
        for vertex in inside:
            found = tree.find_nearest(Vector(points[vertex]), SEAM_REACH)[3]
            if found is not None and found < gaps[vertex]:
                gaps[vertex] = found
    return numpy.clip(1.0 - gaps / SEAM_REACH, 0.0, 1.0)


@command(
    "wood_assemble",
    "Glue wood parts together under one root: glue at every joint mouth, every joint's fit checked, one UV atlas; reports size, feet and triangles.",
    {
        "name": ref(string("Name of the new root empty."), "object", CREATES),
        "names": names("Wood parts to assemble."),
        "glue": boolean("Glue the joints: a thin line of glue at each joint mouth.", True),
        "uv": boolean("Unwrap every part and pack one shared atlas at one texel density.", True),
    },
    ["name", "names"],
    family="shapes",
    intents=("glue up the chair", "assemble the wooden parts and check the joints", "check that every joint is tight"),
    nearest=(("join", "to merge meshes into one"),),
)
def wood_assemble(ctx, args):
    existing = bpy.data.objects.get(args["name"])
    if existing is not None and any(child.get("wood_frame") for child in existing.children_recursive):
        raise bad_args(f"{args['name']} is already the root of assembled wood parts (wood_recipe assembles its piece); finish or age it by that name, or assemble under another name")
    require_free_name(args["name"])
    parts = with_bark([wood_part(name) for name in args["names"]])
    feet = levelled_feet(ctx, parts)
    root = link_object(ctx, args["name"], None)
    for part in parts:
        centre_origin(part)
        split_ngons(part)
    everything = numpy.concatenate([world_points(part) for part in parts])
    low, high = everything.min(axis=0), everything.max(axis=0)
    root.location = ((low[0] + high[0]) / 2.0, (low[1] + high[1]) / 2.0, low[2])
    ctx.view_layer.update()
    for part in parts:
        matrix = part.matrix_world.copy()
        part.parent = root
        part.matrix_world = matrix
    joints = [joint for joint in joints_of(parts) if joint["host"] in args["names"] and joint["member"] in args["names"]]
    fits = joint_fits(parts, joints)
    if args["glue"]:
        glue_lines(parts, joints)
    uv = None
    if args["uv"]:
        for part in parts:
            run(ctx, "uv_smart_project", name=part.name, angle_limit=UV_ANGLE, island_margin=0.002)
        uv = run(ctx, "uv_pack", names=[part.name for part in parts], shared=True, uniform_density=True, margin=0.004, rotate=False)
    points = numpy.concatenate([world_points(part) for part in parts])
    low, high = points.min(axis=0), points.max(axis=0)
    return {
        "name": root.name,
        "parts": len(parts),
        "names": [part.name for part in parts],
        "size": [round(float(value), 4) for value in high - low],
        "bounds": {"min": [round(float(v), 4) for v in low], "max": [round(float(v), 4) for v in high]},
        "on_the_floor": [part.name for part in parts if world_points(part)[:, 2].min() < low[2] + 0.001],
        "feet_levelled": feet,
        "joints": fits,
        "worst_gap": max((fit["gap"] or 0.0 for fit in fits), default=0.0),
        "worst_penetration": max((fit["penetration"] for fit in fits), default=0.0),
        "triangles": sum(sum(len(polygon.vertices) - 2 for polygon in part.data.polygons) for part in parts),
        "uv": None if uv is None else {"coverage": uv.get("coverage"), "texel_density": uv.get("texel_density")},
    }


@command(
    "wood_age",
    "Age wood parts by use and light: finish worn through where bodies, hands and shoes touch, grime in handled spots and joint crevices, patina, dents.",
    {
        "names": names("Wood parts to age, or the root wood_assemble or wood_recipe made (their finish decides how fast they wear)."),
        "years": number("Years of use.", 0.0, YEARS, 30.0),
        "contacts": array(CONTACT, "Where use touches the piece and how often. They add to the ones inferred from the piece's form (seat, table top, a back's top rail, low rails, the feet) unless only_given.", 0, MOST_CONTACTS),
        "light": described(obj({"direction": vector3("Direction towards the main light.", [0.4, -0.6, 0.7]),
                                "share": number("Share of the day in strong window light, 0 to 1: about 0.05 standing in a room, 0.2-0.3 beside a window, 1 always in it.", 0.0, FRACTION, ROOM_LIGHT_SHARE)}), "The light the piece stands in: patina follows it."),
        "dents": boolean("Press small dents where knocks fall.", True),
        "cleaned": boolean("The piece had its grime layer cleaned off (a conservator's surface clean): only wear, light patina, the aged finish and dirt soaked into worn spots stay.", False),
        "only_given": boolean("Use only the contacts given; by default they add to the ones inferred from the piece's form.", False),
        "seed": integer("Seed of the dents.", 0, MAX_SEED, 0),
    },
    ["names"],
    family="materials",
    intents=("age the chair by thirty years of use", "wear the finish where hands and feet touch", "make the furniture look used"),
    nearest=(("material_layer", "for a masked wear layer on any material"),),
)
def wood_age(ctx, args):
    parts = with_bark(wood_parts(args["names"]))
    for part in parts:
        if not (frame_of(part).get("textile") or frame_of(part).get("hardware")):
            refine(part)
    floor_z = min(float(world_points(part)[:, 2].min()) for part in parts)
    joints = joints_of(parts)
    round_mouths = [joint for joint in joints if joint["kind"] in ROUND_MOUTHS]
    rings = ([joint["mouth"] for joint in round_mouths], [joint["radius"] for joint in round_mouths])
    tree = obstacles(parts)
    solid = [part for part in parts if not (frame_of(part).get("textile") or frame_of(part).get("hardware") or frame_of(part).get("bark_of"))]
    contacts = list(args.get("contacts", [])) + ([] if args["only_given"] else inferred_contacts(solid, floor_z))
    report = {}
    for index, part in enumerate(parts):
        frame = frame_of(part)
        if frame.get("textile") or frame.get("bark_of") or frame.get("hardware"):
            continue
        points, normals = world_points(part), world_normals(part)
        exposure = exposure_of(points, normals, mesh_edges(part))
        use = aged(points, normals, contacts, args.get("light", {}), args["years"], floor_z, frame["species"], frame.get("finish", "oil"), rings, tree, exposure=exposure, cleaned=args["cleaned"])
        part[CHECKS_ATTRIBUTE] = max(float(part.get(CHECKS_ATTRIBUTE, 0.0)), checks_of(args["years"]))
        shrink = board_shrink(frame["species"], args["years"]) if frame["section"]["kind"] in BOARDS else 0.0
        if shrink > 0.0:
            up = numpy.array(part.matrix_world.to_3x3()) @ numpy.asarray(frame["up"], dtype=float)
            points = seasoned(points, up, shrink)
            set_world_points(part, points)
        dents = dent_sites(points, use.knocks, args["years"], args["seed"] * 1000 + index) if args["dents"] else []
        if dents:
            set_world_points(part, dented(points, normals, dents))
        write_grain(part)
        part[FINISH_AGE_ATTRIBUTE] = finish_age(args["years"])
        carry_piece(part)
        for attribute in (WEAR_ATTRIBUTE, GRIME_ATTRIBUTE, PATINA_ATTRIBUTE, ABRASION_ATTRIBUTE, SCUFF_ATTRIBUTE, DUST_ATTRIBUTE):
            point_attribute(part, attribute, getattr(use, attribute))
        report[part.name] = {"wear": summary(use.wear), "grime": summary(use.grime), "patina": summary(use.patina), "dust": summary(use.dust),
                             "abrasion_um": summary(use.abrasion), "dents": len(dents)}
    return {"years": args["years"], "contacts": contacts, "parts": report, "sources": dict(dose_sources(), use=USE_SOURCE)}
