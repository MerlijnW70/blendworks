import math

import numpy

from .glass_aftercare import FROST, dust_cover, outer_lamella_nm, wear_roughness, weathered_film_nm
from .glass_shader import GROUND, POLISHED

ROUGHNESS = "glass_roughness"
DUST = "glass_dust"
FILM = "glass_film"
FOOT_RING = 0.0005


def face_arrays(mesh):
    count = len(mesh.polygons)
    centres = numpy.zeros(count * 3)
    normals = numpy.zeros(count * 3)
    slots = numpy.zeros(count, dtype=numpy.int32)
    mesh.polygons.foreach_get("center", centres)
    mesh.polygons.foreach_get("normal", normals)
    mesh.polygons.foreach_get("material_index", slots)
    return centres.reshape(-1, 3), normals.reshape(-1, 3), slots


def written(mesh, name, values):
    attribute = mesh.attributes.get(name) or mesh.attributes.new(name, "FLOAT", "FACE")
    attribute.data.foreach_set("value", numpy.asarray(values, dtype=numpy.float32))


def outward_faces(centres, normals):
    radial = centres[:, :2] / numpy.maximum(numpy.linalg.norm(centres[:, :2], axis=1, keepdims=True), 1e-9)
    return numpy.einsum("ij,ij->i", radial, normals[:, :2]) > 0.0


def height_band(centres, low, high):
    bottom, top = centres[:, 2].min(), centres[:, 2].max()
    share = (centres[:, 2] - bottom) / max(top - bottom, 1e-9)
    return (share >= low) & (share <= high)


def buried_exposure(normals, seed, coverage):
    angle = 2.0 * math.pi * ((seed * 0.6180339887) % 1.0)
    up = numpy.array([math.cos(angle), math.sin(angle), 0.0])
    wetness = 0.5 * (1.0 + normals @ up)
    threshold = numpy.quantile(wetness, 1.0 - coverage) if coverage < 1.0 else -1.0
    return numpy.where(wetness > threshold, numpy.sqrt(numpy.clip((wetness - threshold) / max(1.0 - threshold, 1e-9), 0.0, 1.0)), 0.0)


def surface_state(mesh, piece):
    centres, normals, slots = face_arrays(mesh)
    cut_slot = len(mesh.materials) - 1 if piece.get("cuts") else -1
    cut_polished = all(cut.get("polish", "none") in ("wheel", "acid") for cut in piece.get("cuts", []))
    roughness = numpy.where(slots == cut_slot, POLISHED if cut_polished else GROUND, POLISHED)
    outside = outward_faces(centres, normals)
    for finish in piece.get("finishes", []):
        if finish["process"] in FROST:
            region = outside & height_band(centres, finish["from"], finish["to"])
            roughness = numpy.where(region, numpy.maximum(roughness, FROST[finish["process"]]), roughness)
    age = piece.get("age")
    dust = numpy.zeros(len(slots))
    film = numpy.zeros(len(slots))
    if age:
        bottom = centres[:, 2].min()
        if age["setting"] == "table":
            ring = (centres[:, 2] < bottom + FOOT_RING) & (normals[:, 2] < -0.9)
            roughness = numpy.where(ring, numpy.maximum(roughness, wear_roughness(age["years"])), roughness)
        if age["setting"] == "display":
            dust = dust_cover(age["years"]) * numpy.maximum(normals[:, 2], 0.0)
        if age["setting"] == "burial":
            depth = weathered_film_nm(age) * buried_exposure(normals, piece.get("seed", 0), age.get("coverage", 0.7))
            film = numpy.where(depth > 0.0, outer_lamella_nm(depth) + 1.0, 0.0)
    return roughness, dust, film


def applied_surfaces(obj, piece):
    roughness, dust, film = surface_state(obj.data, piece)
    written(obj.data, ROUGHNESS, roughness)
    written(obj.data, DUST, dust)
    written(obj.data, FILM, film)
    weathered = film[film > 0.0]
    return {"rough_faces": int((roughness > POLISHED).sum()), "dusty_faces": int((dust > 0.0).sum()), "film_nm": round(float(film.max()), 1),
            "film_nm_range": [round(float(weathered.min()), 1), round(float(weathered.max()), 1)] if len(weathered) else None,
            "weathered_share": round(len(weathered) / max(len(film), 1), 3)}
