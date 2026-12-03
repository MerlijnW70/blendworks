import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy

from harness import run

from blendworks_bridge.packs.modelling.mesh_laws import mesh_laws


def rail(bridge, name, start, end):
    bridge.ok("wood_stock", name=name, species="ash", cut="riven", start=start, end=end, width=0.025, thickness=0.025, up=[0, 0, 1], seed=3)


def test_tape_gussets_on_a_seat_wider_at_the_front_fold_back_with_no_flat_faces(bridge):
    bridge.ok("new_scene")
    rail(bridge, "front", [-0.24, -0.2, 0.42], [0.24, -0.2, 0.42])
    rail(bridge, "right", [0.24, -0.2, 0.42], [0.17, 0.2, 0.42])
    rail(bridge, "back", [-0.17, 0.2, 0.42], [0.17, 0.2, 0.42])
    rail(bridge, "left", [-0.24, -0.2, 0.42], [-0.17, 0.2, 0.42])
    reply = bridge.call("wood_weave", name="tape", rails=["front", "right", "back", "left"], material="tape", gussets=True)
    assert reply["ok"], reply.get("error")
    assert reply["result"]["gussets"] >= 2, reply["result"]
    assert "laws" not in reply["receipt"], reply["receipt"]["laws"]
    report = mesh_laws(bpy.data.objects["tape_gusset"].data)
    assert report["degenerate_faces"] == 0 and report["volume"] > 0.0, report


if __name__ == "__main__":
    run(globals())
