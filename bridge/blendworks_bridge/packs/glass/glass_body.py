import math

import numpy

from .glass_canes import stretches, thread_paths, wall_normals_3d, wall_position
from .glass_casing import layer_outline
from .glass_outline import outline_normals, tagged_outline, thickness_across
from .glass_revolve import outward, revolve
from .glass_ribs import rib_displacement
from .glass_tubes import Batch, ellipsoid, tube
from .glass_wall import arrays
from .glass_wings import wing_geometry

SEGMENTS = 160


def body_geometry(piece, segments=SEGMENTS):
    points, tags = outward(*tagged_outline(piece))
    verts, faces, uvs, sources = revolve(points, segments, rib_displacement(piece, tags))
    thickness = thickness_across(points)[sources] + rib_growth(verts, points, sources)
    flipped_from = len(faces)
    for void in piece.get("voids", []):
        shell, _ = outward(void_outline(void))
        v_verts, v_faces, v_uvs, v_sources = revolve(shell, segments)
        offset = len(verts)
        verts = numpy.vstack([verts, v_verts])
        faces = faces + [tuple(index + offset for index in face) for face in v_faces]
        uvs = uvs + v_uvs
        thickness = numpy.concatenate([thickness, numpy.zeros(len(v_verts))])
    return verts, faces, uvs, thickness, flipped_from


def rib_growth(verts, points, sources):
    inward = outline_normals(points)[sources]
    moved_r = numpy.hypot(verts[:, 0], verts[:, 1]) - points[sources, 0]
    moved_z = verts[:, 2] - points[sources, 1]
    return -(moved_r * inward[:, 0] + moved_z * inward[:, 1])


def layer_geometry(piece, values, segments=SEGMENTS):
    shells = []
    for layer in piece.get("layers", []):
        points, tags = outward(*layer_outline(values, layer["band"]))
        verts, faces, _, _ = revolve(points, segments, rib_displacement(piece, tags))
        shells.append((verts, faces))
    return shells


def void_outline(void):
    r, z = numpy.asarray(void["r"]), numpy.asarray(void["z"])
    return numpy.vstack([[0.0, z[0]], numpy.stack([r, z], axis=1), [0.0, z[-1]]])


def stem_radius(piece):
    z = numpy.asarray(piece["solid"]["z"])
    r = numpy.asarray(piece["solid"]["r"])
    return lambda height: float(numpy.interp(-height, -z, r))


def with_birth(piece, item):
    birth = item.get("birth")
    return dict(item, birth=piece["births"][birth]) if isinstance(birth, int) else item


def cane_geometry(piece, values, batch):
    for layer in piece.get("canes", []):
        layer = with_birth(piece, layer)
        for path in thread_paths(values, layer):
            normal = wall_normals_3d(values, path["u"], path["theta"])
            verts, faces = tube(path["centre"], normal, path["depth_axis"], path["width_axis"])
            batch.add(verts, faces)


def seed_axes(values, u, theta):
    normal = wall_normals_3d(values, numpy.array([u]), numpy.array([theta]))[0]
    hoop = numpy.array([-math.sin(theta), math.cos(theta), 0.0])
    along = numpy.cross(hoop, normal)
    return numpy.stack([along, hoop, normal])


def seed_geometry(piece, values, batch):
    for seed in piece.get("seeds", []):
        seed = with_birth(piece, seed)
        u = numpy.array([seed["u"]])
        along, hoop, depth = (float(value[0]) for value in stretches(values, seed["birth"], u))
        turned = float(numpy.interp(seed["u"], values["u"], values["twist"]) - numpy.interp(seed["u"], seed["birth"]["u"], seed["birth"]["twist"]))
        theta = seed["theta"] + 2.0 * math.pi * turned
        centre, point = wall_position(values, u, numpy.array([theta]), numpy.array([seed["depth"]]))
        radius = seed["radius"]
        radii = [radius * along, radius * hoop, min(radius * depth, 0.45 * float(point["t"][0]))]
        verts, faces = ellipsoid(centre[0], seed_axes(values, seed["u"], theta), radii)
        batch.add(verts, faces)


def inclusion_geometry(piece, segments=SEGMENTS):
    values = arrays(piece["wall"])
    canes, seeds, wings = Batch(), Batch(), Batch()
    cane_geometry(piece, values, canes)
    seed_geometry(piece, values, seeds)
    for wing in piece.get("wings", []):
        wing_geometry(wing, stem_radius(piece), wings)
    return {"canes": canes.arrays(), "seeds": seeds.arrays(), "wings": wings.arrays(), "layers": layer_geometry(piece, values, segments)}
