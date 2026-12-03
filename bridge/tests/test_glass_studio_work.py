import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy

from harness import run

from blendworks_bridge.packs.glass.glass_piece import load
from blendworks_bridge.packs.glass.glass_shader import GROUND, POLISHED
from blendworks_bridge.packs.render.spectral import summed


def closed(name):
    bm = bmesh.new()
    try:
        bm.from_mesh(bpy.data.objects[name].data)
        return all(edge.is_manifold for edge in bm.edges) and len(bm.edges) > 0
    finally:
        bm.free()


def crystal_blank(bridge, name):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name=name, glass="lead_crystal", mass=600, temperature=950, marver_seconds=4)
    bridge.ok("glass_blow", name=name, pressure=3000, diameter=0.09, seconds=30, reheat_seconds=15)
    bridge.ok("glass_open", name=name, crack_off=0.85, rim_diameter=0.1, start=0.6)
    bridge.ok("glass_anneal", name=name, temperature=480, hours=4)


def roughness(material):
    node = next(node for node in material.node_tree.nodes if node.bl_idname == "ShaderNodeBsdfGlass")
    return node.inputs["Roughness"].default_value


def cut_faces(name):
    obj = bpy.data.objects[name]
    slot = len(obj.data.materials) - 1
    return obj, [polygon for polygon in obj.data.polygons if polygon.material_index == slot]


def test_flats_are_planar_and_polished(bridge):
    crystal_blank(bridge, "flats")
    bridge.ok("glass_cut", name="flats", pattern="flats", count=8, depth=0.001, width=0.012, wheel_radius=0.4, polish="wheel", **{"from": 0.3, "to": 0.7})
    obj, faces = cut_faces("flats")
    assert closed("flats") and len(faces) > 8
    assert abs(roughness(obj.data.materials[-1]) - POLISHED) < 1e-6
    for k in range(8):
        angle = 2.0 * math.pi * k / 8
        facing = numpy.array([math.cos(angle), math.sin(angle), 0.0])
        flat = [face for face in faces if numpy.dot(numpy.array(face.normal), facing) > 0.999999]
        assert flat, k
        offsets = [float(numpy.dot(numpy.array(face.center), facing)) for face in flat]
        assert max(offsets) - min(offsets) < 1e-5, (k, max(offsets) - min(offsets))


def test_unpolished_cuts_stay_ground(bridge):
    crystal_blank(bridge, "ground")
    bridge.ok("glass_cut", name="ground", pattern="flutes", count=6, depth=0.001, polish="none", **{"from": 0.2, "to": 0.6})
    obj, faces = cut_faces("ground")
    assert faces and abs(roughness(obj.data.materials[-1]) - GROUND) < 1e-6


def test_a_cut_deeper_than_the_wall_is_refused(bridge):
    crystal_blank(bridge, "deep")
    message = bridge.refuse("glass_cut", "bad_args", name="deep", pattern="flutes", count=6, depth=0.02, **{"from": 0.2, "to": 0.6})
    assert "too deep" in message


def test_an_unannealed_piece_is_refused_at_the_wheel_and_a_slumping_soak_too(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name="raw", glass="lead_crystal", mass=600, temperature=950, marver_seconds=4)
    bridge.ok("glass_blow", name="raw", pressure=3000, diameter=0.09, seconds=30, reheat_seconds=15)
    bridge.ok("glass_open", name="raw", crack_off=0.85, rim_diameter=0.1, start=0.6)
    assert "not annealed" in bridge.refuse("glass_cut", "bad_args", name="raw", pattern="flutes", count=6, depth=0.001)
    assert "slumps" in bridge.refuse("glass_anneal", "bad_args", name="raw", temperature=600, hours=1)


def test_age_wears_the_foot_ring_dusts_the_top_and_weathers_a_film(bridge):
    crystal_blank(bridge, "aged")
    used = bridge.ok("glass_age", name="aged", years=20, setting="table")
    assert used["surface"]["rough_faces"] > 0
    shown = bridge.ok("glass_age", name="aged", years=1, setting="display")
    assert shown["surface"]["dusty_faces"] > 0 and shown["surface"]["rough_faces"] == 0
    mesh = bpy.data.objects["aged"].data
    dust = numpy.zeros(len(mesh.polygons))
    mesh.attributes["glass_dust"].data.foreach_get("value", dust)
    normals = numpy.zeros(len(mesh.polygons) * 3)
    mesh.polygons.foreach_get("normal", normals)
    up = normals.reshape(-1, 3)[:, 2]
    assert dust[up < 0.0].max() == 0.0 and dust[up > 0.9].min() > 0.4
    buried = bridge.ok("glass_age", name="aged", years=1500, setting="burial")
    assert 100.0 < buried["age"]["weathered_layer_nm"] < 1000.0


def test_casing_keeps_its_share_of_the_wall_and_every_layer_is_closed(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name="cased", glass="cristallo", mass=40, temperature=900, marver_seconds=2)
    bridge.ok("glass_case", name="cased", side="inner", mass=40, opacifier="phosphate", volume_share=0.04)
    bridge.ok("glass_case", name="cased", side="outer", mass=20, oxide="cobalt", share=1.0)
    before = [list(layer["band"]) for layer in load(bpy.data.objects["cased"])["layers"]]
    bridge.ok("glass_blow", name="cased", pressure=3000, diameter=0.07, seconds=20, reheat_seconds=10)
    after = [list(layer["band"]) for layer in load(bpy.data.objects["cased"])["layers"]]
    assert before == after
    assert after[0][0] == -1.0 and after[1][1] == 1.0 and after[0][1] < after[1][0]
    for name in ("cased", "cased_layer0", "cased_layer1"):
        assert closed(name), name


def test_optic_ribs_ripple_the_outer_surface_with_the_mould_count(bridge):
    bridge.ok("new_scene")
    bridge.ok("glass_gather", name="optic", glass="cristallo", mass=60, temperature=880, marver_seconds=2)
    bridge.ok("glass_shape", name="optic", tool="optic", ribs=10, depth=0.004)
    bridge.ok("glass_blow", name="optic", pressure=3000, diameter=0.06, seconds=20, reheat_seconds=10)
    co = numpy.array([vertex.co[:] for vertex in bpy.data.objects["optic"].data.vertices])
    middle = (co[:, 2].min() + co[:, 2].max()) / 2.0
    ring = co[numpy.abs(co[:, 2] - middle) < 0.002]
    radius = numpy.hypot(ring[:, 0], ring[:, 1])
    outer = ring[radius > numpy.percentile(radius, 60)]
    angles = numpy.arctan2(outer[:, 1], outer[:, 0])
    reach = numpy.hypot(outer[:, 0], outer[:, 1])
    spectrum = numpy.abs(numpy.array([numpy.sum((reach - reach.mean()) * numpy.exp(-1j * k * angles)) for k in range(1, 16)]))
    assert int(numpy.argmax(spectrum)) + 1 == 10, spectrum.round(6)


def test_spectral_bands_sum_by_their_colour_weights(bridge):
    import OpenImageIO as oiio
    folder = tempfile.mkdtemp()
    paths = []
    for index, value in enumerate((0.2, 0.6)):
        spec = oiio.ImageSpec(4, 2, 4, "float")
        spec.channelnames = ("ViewLayer.Combined.R", "ViewLayer.Combined.G", "ViewLayer.Combined.B", "ViewLayer.Combined.A")
        path = os.path.join(folder, f"band_{index}.exr")
        out = oiio.ImageOutput.create(path)
        out.open(path, spec)
        out.write_image(numpy.full((2, 4, 4), value, dtype=numpy.float32))
        out.close()
        paths.append(path)
    target = summed(paths, [[1.0, 0.0, 0.5], [0.0, 1.0, 0.5]], os.path.join(folder, "sum.exr"))
    image = oiio.ImageInput.open(target)
    pixels = image.read_image(0, 0, 0, 4, "float")
    image.close()
    assert numpy.allclose(pixels[0, 0, :3], [0.2, 0.6, 0.4], atol=1e-6)


run(globals())
