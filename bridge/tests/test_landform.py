import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from harness import run

import bpy
import numpy

from blendworks_bridge.packs.terrain.ground_layers import LAYER_ATTRIBUTES


def attribute(obj, name):
    values = numpy.zeros(len(obj.data.vertices), dtype=numpy.float32)
    obj.data.attributes[name].data.foreach_get("value", values)
    return values.astype(numpy.float64)


def test_an_escarpment_grows_with_its_ground_layers_adding_up_to_the_height(bridge):
    built = bridge.ok("landform", name="scarp", kind="escarpment", size=1000.0, cell=10.0, seed=2)
    assert built["side"] == 101 and built["tiles"] == ["scarp_0_0"]
    obj = bpy.data.objects["scarp_0_0"]
    points = numpy.zeros(len(obj.data.vertices) * 3, dtype=numpy.float32)
    obj.data.vertices.foreach_get("co", points)
    height = points.reshape(-1, 3)[:, 2].astype(numpy.float64)
    layers = [attribute(obj, LAYER_ATTRIBUTES[name]) for name in ("bedrock", "soil", "talus", "sediment")]
    assert numpy.allclose(sum(layers), height, atol=1e-3)
    assert attribute(obj, "talus_depth").max() > 0.5, "rockfall from the cliff bands lies below them"
    assert (attribute(obj, "soil_depth") > 0.05).any() and (attribute(obj, "soil_depth") == 0.0).any(), "soil where the slope holds it, bare rock elsewhere"
    assert obj.data.materials[0].name == "scarp_ground"


def test_a_landform_too_large_for_its_cell_is_refused(bridge):
    bridge.refuse("landform", "bad_args", name="huge", kind="escarpment", size=40000.0, cell=10.0)


def test_export_refuses_a_mesh_that_is_not_a_height_grid(bridge):
    bridge.ok("add_primitive", type="ico_sphere", name="ball")
    bridge.refuse("export_ground", "bad_args", names=["ball"], folder="out")


run(globals())
