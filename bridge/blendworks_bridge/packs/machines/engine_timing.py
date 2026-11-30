import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from ..modelling.chain import ChainRoute, ChainSizes, element_matrix, pin_data, plate_data, roller_data, wheel_path
from ..modelling.gears import sprocket_outline
from ..modelling.paths import point_along
from ...core.meshdata import MeshData
from .block_cavities import bank_matrix
from .front_stack import crank_teeth, pitch_radius, plane_x, sizes, chain_pitch
from .engine_head import journal_radius
from .mesh_kit import along_x, boolean, new_object, prism, revolve, shade, transformed

SEAT_SAMPLES = 6
HUB_WIDTH = 0.006
SEAT_ROOM = 1.0
BORE_FIT = 0.00005
PIN_PLAY = 0.00008
ROLLER_PLAY = 0.00006
ON_WHEEL = 0.0002
TENSIONER_RADIUS = 0.02
TENSIONER_TRAVEL = 0.12
X_AXIS = Vector((1.0, 0.0, 0.0))


def cam_centre(design, bank, side):
    u, w = side.cam_axis(design)
    point = bank_matrix(design.bank_angles()[bank]) @ Vector((0.0, u, w))
    return point.y, point.z


def pitch_line(pitch, teeth):
    return pitch * teeth / (2.0 * math.pi)


def sprocket_wheels(design, bank, sides):
    pitch = chain_pitch(design)
    teeth = crank_teeth(design)
    x = plane_x(design, bank)
    found = [{"centre": (x, 0.0, 0.0), "radius": pitch_line(pitch, teeth), "teeth": teeth}]
    for side in sides.values():
        y, z = cam_centre(design, bank, side)
        found.append({"centre": (x, y, z), "radius": pitch_line(pitch, 2 * teeth), "teeth": 2 * teeth, "side": side.name})
    return found


def tensioner_at(design, bank, sides, reach):
    found = sprocket_wheels(design, bank, sides)
    crank, cam = Vector(found[0]["centre"]), Vector(found[-1]["centre"])
    centroid = sum((Vector(wheel["centre"]) for wheel in found), Vector()) / len(found)
    middle = (crank + cam) / 2.0
    run = (cam - crank).normalized()
    away = middle - centroid
    outward = (away - run * away.dot(run)).normalized()
    radius = TENSIONER_RADIUS + sizes(design).roller / 2.0
    centre = middle + outward * (reach - radius)
    return {"centre": tuple(centre), "radius": radius, "teeth": None, "kind": "tensioner"}


def path_length(points):
    return sum((points[(k + 1) % len(points)] - points[k]).length for k in range(len(points)))


WHEELS = {}


def wheels(design, bank, sides):
    key = (id(design), bank)
    if key not in WHEELS:
        WHEELS.clear()
        WHEELS[key] = solve_wheels(design, bank, sides)
    return WHEELS[key]


def solve_wheels(design, bank, sides):
    pitch = chain_pitch(design)
    base = sprocket_wheels(design, bank, sides)
    links = 2 * math.ceil(path_length(wheel_path(base, X_AXIS)) / pitch / 2.0 + 0.5)
    low, high = 0.0, TENSIONER_TRAVEL
    for _ in range(50):
        middle = (low + high) / 2.0
        length = path_length(wheel_path(base + [tensioner_at(design, bank, sides, middle)], X_AXIS))
        low, high = (middle, high) if length < links * pitch else (low, middle)
    return base + [tensioner_at(design, bank, sides, (low + high) / 2.0)]


def sprocket_mesh(design, teeth, x, phase):
    chain = sizes(design)
    seat_pitch = 2.0 * pitch_line(chain.pitch, teeth) * math.sin(math.pi / teeth)
    outline, _ = sprocket_outline(teeth, seat_pitch, chain.roller * SEAT_ROOM, SEAT_SAMPLES)
    c, s = math.cos(phase), math.sin(phase)
    width = chain.inner_width - 0.0006
    bm = prism([(px * c - py * s, px * s + py * c) for px, py in outline], x - width / 2.0, x + width / 2.0)
    swap = Matrix(((0, 0, 1, 0), (1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
    return transformed(bm, swap)


def route(design, bank, sides):
    chain = sizes(design)
    points = wheel_path(wheels(design, bank, sides), X_AXIS)
    found = ChainRoute(points, True, chain.pitch)
    return found


def travel_sign(design, bank, sides):
    found = route(design, bank, sides)
    radius = wheels(design, bank, sides)[0]["radius"]
    bottom = Vector((plane_x(design, bank), 0.0, -radius))
    nearest = min(range(len(found.points)), key=lambda index: (found.points[index] - bottom).length)
    _, tangent, _ = point_along(found.points, True, sum((found.points[(k + 1) % len(found.points)] - found.points[k]).length for k in range(nearest)))
    return 1.0 if tangent.y > 0.0 else -1.0


def link_meshes(design, step):
    chain = sizes(design)
    meshes = []
    for inner in (True, False):
        data = MeshData()
        low = chain.inner_width / 2.0 if inner else chain.outer_face()
        plate = plate_data(step, chain, low)
        data.append(plate)
        data.append(plate.copy().transform(Matrix.Scale(-1.0, 4, Vector((0.0, 0.0, 1.0)))))
        if inner:
            roller = roller_data(ChainSizes(chain.pitch, {"inner_width": chain.inner_width - ROLLER_PLAY}))
            data.append(roller, Matrix.Translation((-step / 2.0, 0.0, 0.0)))
            data.append(roller.copy(), Matrix.Translation((step / 2.0, 0.0, 0.0)))
        else:
            pin = pin_data(ChainSizes(chain.pitch, {"pin_diameter": chain.pin - PIN_PLAY}))
            data.append(pin, Matrix.Translation((-step / 2.0, 0.0, 0.0)))
            data.append(pin.copy(), Matrix.Translation((step / 2.0, 0.0, 0.0)))
        mesh = bpy.data.meshes.new("chain_link_inner" if inner else "chain_link_outer")
        data.to_mesh(mesh)
        consistent_normals(mesh)
        meshes.append(mesh)
    return meshes


def consistent_normals(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()


def link_mover(found, index, sign, crank_radius):
    def mover(angle):
        travel = sign * math.radians(angle) * crank_radius
        a = point_along(found.points, True, found.step * index + travel)[0]
        b = point_along(found.points, True, found.step * (index + 1) + travel)[0]
        return element_matrix(a, b, X_AXIS)
    return mover


def build_chain(ctx, engine, bank, sides):
    design, root = engine.design, engine.root
    found = route(design, bank, sides)
    sign = travel_sign(design, bank, sides)
    radius = wheels(design, bank, sides)[0]["radius"]
    meshes = link_meshes(design, found.step)
    for index in range(found.links):
        mesh = meshes[index % 2]
        obj = bpy.data.objects.new(f"{engine.name}_chain_{bank + 1}_{index + 1}", mesh)
        ctx.scene.collection.objects.link(obj)
        obj.parent = root
        engine.add(f"chain_{bank + 1}_{index + 1}", obj, "chain", link_mover(found, index, sign, radius), bank)
    return found


def seat_phase(found, wheel):
    centre = Vector(wheel["centre"])
    teeth = wheel["teeth"]
    near = [pin for pin in found.pins() if abs((pin - centre).length - wheel["radius"]) < ON_WHEEL]
    angles = [math.atan2(pin.z - centre.z, pin.y - centre.y) * teeth for pin in near]
    mean = math.atan2(sum(math.sin(angle) for angle in angles), sum(math.cos(angle) for angle in angles))
    return mean / teeth


def shaft_radius(design, sides, wheel):
    if "side" in wheel:
        return journal_radius(sides[wheel["side"]]) * 0.75
    return design.main_journal / 2.0 * 0.72


def local_phase(design, bank, wheel, phase):
    if "side" not in wheel:
        return phase
    return phase + math.radians(design.bank_angles()[bank])


def build_sprockets(ctx, engine, bank, sides, found):
    design, root = engine.design, engine.root
    made = []
    for wheel in [wheel for wheel in wheels(design, bank, sides) if wheel["teeth"]]:
        x = wheel["centre"][0]
        phase = local_phase(design, bank, wheel, seat_phase(found, wheel))
        hub_radius = wheel["radius"] * 0.45
        hub = transformed(revolve([(0.0, x - HUB_WIDTH), (hub_radius, x - HUB_WIDTH), (hub_radius, x + HUB_WIDTH), (0.0, x + HUB_WIDTH)], 32), along_x())
        key = f"sprocket_{bank + 1}_{wheel.get('side', 'crank')}"
        obj = new_object(ctx, f"{engine.name}_{key}", sprocket_mesh(design, wheel["teeth"], x, phase), root)
        boolean(ctx, obj, [hub], "UNION")
        shaft = shaft_radius(design, sides, wheel) + BORE_FIT
        boolean(ctx, obj, [transformed(revolve([(0.0, x - 0.02), (shaft, x - 0.02), (shaft, x + 0.02), (0.0, x + 0.02)], 48), along_x())], "DIFFERENCE")
        shade(obj.data, 35.0)
        made.append((key, obj, wheel))
    return made


def build_tensioner(ctx, engine, bank, sides):
    wheel = wheels(engine.design, bank, sides)[-1]
    x, y, z = wheel["centre"]
    width = sizes(engine.design).inner_width - 0.0006
    rim = TENSIONER_RADIUS
    profile = [(0.0, x - width / 2.0), (rim, x - width / 2.0), (rim, x + width / 2.0), (0.0, x + width / 2.0)]
    obj = new_object(ctx, f"{engine.name}_tensioner_{bank + 1}", transformed(revolve(profile, 48), along_x()), engine.root)
    ratio = wheels(engine.design, bank, sides)[0]["radius"] / rim
    return obj, lambda angle: Matrix.Translation((0.0, y, z)) @ Matrix.Rotation(math.radians(angle) * ratio, 4, "X")
