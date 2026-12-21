import bmesh
from mathutils import Vector

from ....core.topology import manifold_report
from ...modelling.shading import apply_shading
from ..carving_common.tidy import tidy
from .surface import Rebuild

SMOOTH_ANGLE = 35.0


def oriented(face, flat, ids):
    triangle = [flat[k] for k in ids]
    return ids if face.outward(triangle) else list(reversed(ids))


def carve_mesh(obj, bm, face, made_chips):
    before = {tuple(vert.co) for vert in bm.verts}
    rebuild = Rebuild(bm, face, made_chips)
    patch = rebuild.patch
    verts, flat, kept, chip_verts = rebuild.run()
    region_verts = {vert for polygon in rebuild.region for vert in polygon.verts}
    bmesh.ops.delete(bm, geom=rebuild.region, context="FACES_ONLY")
    surface = [polygon for polygon in face.faces if polygon.is_valid]
    for ids, owner in kept:
        polygon = bm.faces.new([verts[k] for k in oriented(face, flat, ids)])
        patch.finish(owner, polygon)
        surface.append(polygon)
    for made, ring in zip(made_chips, chip_verts):
        inner = [bm.verts.new(Vector(point)) for point in made["inner"]]
        owner = patch.nearest(made["deepest"])
        for wall in made["walls"]:
            polygon = bm.faces.new([ring[index] if kind == "rim" else inner[index] for kind, index in wall])
            patch.finish(owner, polygon, smooth=False)
        for vert in inner:
            patch.carry(vert, face.flat(vert.co), True)
    for vert in dict.fromkeys(rebuild.rim.values()):
        patch.carry(vert, face.flat(vert.co), False)
    loose_edges = [edge for vert in region_verts if vert.is_valid for edge in vert.link_edges if not edge.link_faces]
    bmesh.ops.delete(bm, geom=list(dict.fromkeys(loose_edges)), context="EDGES")
    bmesh.ops.delete(bm, geom=[vert for vert in region_verts if vert.is_valid and not vert.link_faces], context="VERTS")
    tidy(bm, before)
    if manifold_report(bm)["manifold"]:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_shading(bm, "auto", SMOOTH_ANGLE)
    for polygon in surface:
        polygon.smooth = False
    bm.normal_update()
    bm.to_mesh(obj.data)
    obj.data.update()
