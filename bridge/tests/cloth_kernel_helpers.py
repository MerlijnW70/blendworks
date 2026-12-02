import numpy

from blendworks_bridge.packs.textiles import fabric_data
from blendworks_bridge.packs.textiles.cloth_contact import Meshes, Pedestal, Sphere
from blendworks_bridge.packs.textiles.cloth_mesh import pillow, rectangle, structural_edges
from blendworks_bridge.packs.textiles.cloth_solver import Cloth, Run, Settings

REACH = 0.1
CUSHION_STEP = 1.0 / 1500.0
CUSHION_PRESSURE = 150.0
BOX_FACES = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]


def box_part(centre, size):
    corners = numpy.array([[x, y, z] for z in (-0.5, 0.5) for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5))])
    return corners * numpy.asarray(size) + numpy.asarray(centre), BOX_FACES


def mesh_collider(pattern, parts):
    return Meshes(parts, pattern.count, REACH, [pattern.quads, structural_edges(pattern.quads)[0]])


def drape(spacing=0.04):
    pattern = rectangle(0.6, 0.5, spacing)
    points = numpy.column_stack([pattern.rest, numpy.full(pattern.count, 0.62)])
    colliders = [mesh_collider(pattern, [box_part((0.05, 0.0, 0.25), (0.3, 0.3, 0.5))]), Sphere((-0.18, 0.05, 0.52), 0.07)]
    return Cloth(pattern, fabric_data.mechanics("cotton"), points, colliders=colliders)


def cushion(spacing=0.04, seat=True):
    pattern = pillow(0.32, 0.32, spacing, 0.1)
    points = pattern.start + numpy.array([0.0, 0.0, 0.47])
    presser = Sphere((0.02, -0.01, 0.47 + 0.05 + 0.13 - 0.03), 0.13)
    ground = mesh_collider(pattern, [box_part((0.0, 0.0, 0.2), (0.6, 0.6, 0.4))]) if seat else Pedestal((0.0, 0.0, 0.4), 0.4)
    return Cloth(pattern, fabric_data.mechanics("cotton"), points, colliders=[ground, presser], closed=True)


def cushion_settings(engine, **extra):
    return Settings(engine=engine, step=CUSHION_STEP, pressure=CUSHION_PRESSURE, jitter=0.0004, **extra)


def folded(spacing=0.03):
    pattern = rectangle(0.36, 0.36, spacing)
    u, v = pattern.rest[:, 0], pattern.rest[:, 1]
    over = v > 0.0
    points = numpy.column_stack([u, numpy.where(over, -v, v), numpy.where(over, 0.55 * spacing, 0.0) + 0.42])
    return Cloth(pattern, fabric_data.mechanics("linen"), points, colliders=[Pedestal((0.0, 0.0, 0.4), 0.3)], self_radius=0.6 * spacing)


def stepped(make, settings, steps):
    run = Run(make(), settings)
    for _ in range(steps):
        run.advance()
    return run
