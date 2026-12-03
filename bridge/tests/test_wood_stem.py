import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy
import numpy

from harness import run
from timber_look_helpers import LUMINANCE, albedo_image


def world(name):
    obj = bpy.data.objects[name]
    return numpy.array([tuple(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def values(name, key):
    attribute = bpy.data.objects[name].data.attributes[key]
    if attribute.data_type == "FLOAT_VECTOR":
        out = numpy.empty(len(attribute.data) * 3)
        attribute.data.foreach_get("vector", out)
        return out.reshape(-1, 3)
    out = numpy.empty(len(attribute.data))
    attribute.data.foreach_get("value", out)
    return out


def plan_edges(points, bins):
    edges = numpy.linspace(points[:, 0].min(), points[:, 0].max(), bins + 1)
    left, right = [], []
    for low, high in zip(edges[:-1], edges[1:]):
        inside = points[(points[:, 0] >= low) & (points[:, 0] < high)]
        left.append(inside[:, 1].max())
        right.append(inside[:, 1].min())
    return numpy.array(left), numpy.array(right)


def test_a_long_slab_edge_wanders_swells_and_narrows_with_its_log(bridge):
    bridge.ok("new_scene")
    for seed in (2, 4):
        name = f"bench_{seed}"
        slab = bridge.ok("wood_stock", name=name, species="oak", cut="slab", start=[-0.8, seed, 0.4], end=[0.8, seed, 0.4], width=0.62, thickness=0.06,
                         log_diameter=0.56, from_pith=0.07, bark="none", seed=seed)
        assert slab["closed"], slab
        left, right = plan_edges(world(name), 32)
        width = left - right
        assert numpy.ptp(left) > 0.02 and numpy.ptp(right) > 0.02, ("both live edges wander in plan", numpy.ptp(left), numpy.ptp(right))
        assert numpy.ptp(width) > 0.025, ("the slab swells and narrows along its length", numpy.ptp(width))
        assert width.max() <= 0.56 + 1e-3, "no wider than the log's largest diameter"
        assert numpy.abs(numpy.corrcoef(left, -right)[0, 1]) < 0.98, "the two edges are not mirror images of each other"


def test_rings_and_sapwood_follow_the_log_surface_and_knots_lie_on_branches(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="board", species="cherry", cut="slab", start=[0, -0.7, 0.2], end=[0, 0.7, 0.2], width=0.6, thickness=0.05, log_diameter=0.5,
              from_pith=0.04, bark="none", seed=9)
    obj = bpy.data.objects["board"]
    frame = json.loads(obj["wood_frame"])
    live = values("board", "wood_live") > 0.5
    rings = values("board", "grain")
    reach = numpy.hypot(rings[:, 1], rings[:, 2])
    assert live.any() and not live.all(), "only the log's own surface is live"
    sizes = values("board", "wood_knot_size")
    clear = live & (numpy.linalg.norm(values("board", "wood_knot"), axis=1) > sizes * 8.0)
    assert numpy.abs(reach[clear] - frame["log"]["radius"]).max() < 0.003, "the outermost ring runs along the surface, wherever it swells or dips"
    assert (sizes > 0.0).any(), "branches run through the board as knots"
    near = numpy.linalg.norm(values("board", "wood_knot"), axis=1)[sizes > 0.0]
    assert near.min() < sizes[sizes > 0.0].max(), "some face crosses a branch"


def test_a_board_narrower_than_its_log_says_its_edges_are_sawn(bridge):
    bridge.ok("new_scene")
    narrow = bridge.ok("wood_stock", name="narrow", species="ash", cut="slab", start=[-0.5, 0, 0], end=[0.5, 0, 0], width=0.3, thickness=0.04, log_diameter=0.6,
                       from_pith=0.05, bark="none", seed=1)
    assert "warning" in narrow["live_edge"] and narrow["live_edge"]["board_width_to_reach_it"] > 0.5, narrow["live_edge"]
    wide = bridge.ok("wood_stock", name="wide", species="ash", cut="slab", start=[-0.5, 1, 0], end=[0.5, 1, 0], width=0.7, thickness=0.04, log_diameter=0.6,
                     from_pith=0.05, bark="none", seed=1)
    assert "warning" not in wide["live_edge"] and min(wide["live_edge"]["share_of_length"].values()) >= 0.9, wide["live_edge"]


def test_a_seasoned_slab_has_end_checks_that_survive_ageing_and_a_ring_has_no_ends(bridge):
    bridge.ok("new_scene")
    slab = bridge.ok("wood_stock", name="plank", species="elm", cut="slab", start=[-0.4, 0, 0.1], end=[0.4, 0, 0.1], width=0.5, thickness=0.06, log_diameter=0.45,
                     from_pith=0.05, bark="none", seed=5)
    obj = bpy.data.objects["plank"]
    assert slab["log"]["end_checks"] > 0.3 and abs(obj["wood_length"] - 0.8) < 1e-6, slab["log"]
    bridge.ok("wood_age", names=["plank"], years=1, dents=False)
    assert obj["checks"] >= slab["log"]["end_checks"], "a year of use does not close the seasoning checks"
    bridge.ok("wood_stock", name="hoop", species="ash", cut="riven", start=[-0.6, 1, 0], end=[0.6, 1, 0], width=0.012, thickness=0.012, seed=1)
    ring = [[0.15 * numpy.cos(a), 1 + 0.15 * numpy.sin(a), 0.0] for a in numpy.linspace(0.0, 2 * numpy.pi, 48, endpoint=False)]
    bridge.ok("wood_bend", name="hoop", form=ring, closed=True)
    assert bpy.data.objects["hoop"]["wood_length"] == 0.0, "a closed ring has no end for a check to start from"


def test_a_slab_without_a_log_size_is_sawn_through_and_through_with_two_wide_waney_edges(bridge):
    bridge.ok("new_scene")
    slab = bridge.ok("wood_stock", name="shelf", species="cherry", cut="slab", start=[-0.45, 0, 0.3], end=[0.45, 0, 0.3], width=0.5, thickness=0.04, bark="none", seed=6)
    edge = slab["live_edge"]
    assert edge["through_and_through"] and "warning" not in edge and min(edge["share_of_length"].values()) == 1.0, edge
    assert slab["log"]["diameter"] <= 0.5 * 1.1 and slab["log"]["from_pith"] > 0.04, slab["log"]
    points = world("shelf")
    top = points[points[:, 2] > 0.3 + 0.02 - 1e-4]
    bottom = points[points[:, 2] < 0.3 - 0.02 + 1e-4]
    wane = numpy.abs(bottom[:, 1]).max() - numpy.abs(top[:, 1]).max()
    assert wane > 0.015, ("the log's surface slopes from the narrower face to the wider one", wane)
    given = bridge.ok("wood_stock", name="sized", species="cherry", cut="slab", start=[-0.45, 1, 0.3], end=[0.45, 1, 0.3], width=0.5, thickness=0.04, log_diameter=0.7,
                      bark="none", seed=6)
    assert not given["live_edge"]["through_and_through"] and given["log"]["diameter"] == 0.7, given["log"]


def test_knocks_bruise_the_arrises_of_a_used_top_more_than_its_field(bridge):
    from blendworks_bridge.packs.products.commands.wood_assemble import mesh_edges, world_normals
    from blendworks_bridge.packs.products.wood_use import contact_doses, exposure_of, refine
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="top", species="pine", cut="flat_sawn", start=[-0.6, 0, 0.42], end=[0.6, 0, 0.42], width=0.55, thickness=0.035, seed=4)
    obj = bpy.data.objects["top"]
    refine(obj)
    points, normals = world(obj.name), world_normals(obj)
    contacts = [{"kind": "object", "point": [0.0, 0.0, 0.4375], "radius": 0.5, "per_day": 5.0}]
    _, _, knocks, _ = contact_doses(points, normals, contacts, 10.0, 0.0, None, exposure_of(points, normals, mesh_edges(obj)))
    top = points[:, 2] > 0.4375 - 1e-4
    arris = top & (numpy.abs(numpy.abs(points[:, 1]) - 0.275) < 1e-3) & (numpy.abs(points[:, 0]) < 0.3)
    field = top & (numpy.abs(points[:, 1]) < 0.1) & (numpy.abs(points[:, 0]) < 0.3)
    assert arris.any() and field.any()
    assert knocks[arris].mean() > 1.5 * knocks[field].mean(), ("knocks land on what stands proud", knocks[arris].mean(), knocks[field].mean())


def test_a_peeled_live_edge_shows_its_pale_sapwood_band(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="shelf", species="walnut", cut="slab", start=[-0.4, 0, 0.0], end=[0.4, 0, 0.0], width=0.5, thickness=0.04, bark="none", seed=2)
    bridge.ok("wood_finish", names=["shelf"], finish="oil")
    pixels, extent = 120, 0.6
    image = albedo_image("shelf", (0.0, 0.0, 0.0), extent, pixels) @ LUMINANCE
    step = extent / pixels
    edge, inward = [], []
    for column in range(int(pixels * 0.25), int(pixels * 0.75)):
        rows = numpy.nonzero(numpy.abs(image[:, column] - image[0, 0]) > 1e-4)[0]
        if not len(rows):
            continue
        for first, sign in ((rows.min(), 1), (rows.max(), -1)):
            edge.append(image[first + sign * 1, column])
            inward.append(image[first + sign * int(round(0.06 / step)), column])
    assert numpy.mean(edge) > 1.3 * numpy.mean(inward), ("the outer band under the bark is pale sapwood", numpy.mean(edge), numpy.mean(inward))


def test_a_through_tenon_shows_its_joint_line_where_it_leaves_the_top(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="board", species="ash", cut="flat_sawn", start=[-0.3, 0, 0.43], end=[0.3, 0, 0.43], width=0.4, thickness=0.05, seed=1)
    bridge.ok("wood_stock", name="post", species="ash", cut="riven", start=[-0.2, -0.1, 0], end=[-0.18, -0.09, 0.455], width=0.05, thickness=0.05, seed=3)
    bridge.ok("wood_turn", name="post", profile="cylinder", diameter=0.042)
    bridge.ok("wood_joint", kind="round", host="board", member="post", end="end", through=True, diameter=0.025)
    bridge.ok("wood_assemble", name="frame", names=["board", "post"])
    points, glue = world("board"), values("board", "glue")
    top = points[:, 2] > points[:, 2].max() - 0.001
    reach = numpy.hypot(points[:, 0] + 0.18, points[:, 1] + 0.09)
    assert (glue[top & (reach < 0.015)] > 0.5).any(), "the exit of the tenon is a seam"
    assert glue[top & (reach > 0.03)].max() < 0.05, "and nowhere else on the face"


def test_one_species_for_the_piece_leaves_the_contrasting_wedge_alone(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="bench", species="oak", cut="flat_sawn", start=[-0.3, 0, 0.4], end=[0.3, 0, 0.4], width=0.3, thickness=0.05, seed=1)
    bridge.ok("wood_stock", name="foot", species="oak", cut="riven", start=[-0.2, 0, 0], end=[-0.2, 0, 0.425], width=0.05, thickness=0.05, seed=3)
    bridge.ok("wood_turn", name="foot", profile="cylinder", diameter=0.04)
    bridge.ok("wood_joint", kind="round", host="bench", member="foot", end="end", through=True, wedge=True, wedge_species="walnut", diameter=0.024)
    bridge.ok("wood_assemble", name="piece", names=["bench", "foot", "foot_wedge"])
    bridge.ok("wood_finish", names=["piece"], finish="oil", species="cherry")
    species = {name: json.loads(bpy.data.objects[name]["wood_frame"])["species"] for name in ("bench", "foot", "foot_wedge")}
    assert species == {"bench": "cherry", "foot": "cherry", "foot_wedge": "walnut"}, species
    bridge.ok("wood_finish", names=["piece"], finish="oil", species="wedge=maple")
    assert json.loads(bpy.data.objects["foot_wedge"]["wood_frame"])["species"] == "maple"


def test_splayed_feet_are_sawn_level_with_the_floor(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="stool", species="ash", cut="flat_sawn", start=[-0.18, 0, 0.45], end=[0.18, 0, 0.45], width=0.3, thickness=0.04, seed=1)
    legs = []
    for k, (x, y) in enumerate(((-0.12, -0.08), (0.12, -0.08), (0.0, 0.1))):
        name = f"stool_leg_{k}"
        bridge.ok("wood_stock", name=name, species="ash", cut="riven", start=[x * 1.9, y * 2.1, 0.0], end=[x, y, 0.47], width=0.04, thickness=0.04, seed=k + 2)
        bridge.ok("wood_turn", name=name, profile="cylinder", diameter=0.036)
        bridge.ok("wood_joint", kind="round", host="stool", member=name, end="end", through=True, diameter=0.022)
        legs.append(name)
    before = min(world(name)[:, 2].min() for name in legs)
    assert before < -0.003, "a leg cut square to its splayed axis pokes its toe below the floor"
    built = bridge.ok("wood_assemble", name="stool_piece", names=["stool"] + legs)
    assert sorted(built["feet_levelled"]["trimmed"]) == legs and abs(built["feet_levelled"]["floor"]) < 1e-6, built["feet_levelled"]
    for name in legs:
        points = world(name)
        foot = points[points[:, 2] < 0.01]
        assert numpy.abs(foot[foot[:, 2] < 0.0005][:, 2]).max() < 0.0005 and foot[:, 2].min() > -0.0005, name
        assert (foot[:, 2] < 0.0005).sum() >= 8, "a whole flat foot face sits on the floor"
    assert built["bounds"]["min"][2] > -0.0005


def test_a_low_long_top_is_a_table_and_a_shallow_bench_is_sat_on(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="top", species="cherry", cut="flat_sawn", start=[-0.5, 0, 0.4], end=[0.5, 0, 0.4], width=0.5, thickness=0.03, seed=1)
    bridge.ok("wood_stock", name="leg", species="cherry", cut="riven", start=[-0.4, 0.15, 0.0], end=[-0.4, 0.15, 0.385], width=0.04, thickness=0.04, seed=3)
    table = bridge.ok("wood_age", names=["top", "leg"], years=10)["contacts"]
    assert {contact["kind"] for contact in table} == {"hand", "object", "floor"}, table
    hands = [contact for contact in table if contact["kind"] == "hand"]
    assert all(abs(abs(contact["point"][1]) - 0.25) < 0.01 and "facing" not in contact for contact in hands), "hands grip the long edges all round"
    xs = sorted(contact["point"][0] for contact in hands if contact["point"][1] > 0)
    assert abs(xs[0] + xs[-1]) < 1e-6, "hand places sit symmetric along the edge"
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="plank", species="elm", cut="flat_sawn", start=[-0.6, 0, 0.45], end=[0.6, 0, 0.45], width=0.34, thickness=0.04, seed=1)
    bridge.ok("wood_stock", name="foot", species="elm", cut="riven", start=[-0.5, 0.1, 0.0], end=[-0.5, 0.1, 0.43], width=0.04, thickness=0.04, seed=3)
    bench = bridge.ok("wood_age", names=["plank", "foot"], years=10)["contacts"]
    assert "body" in {contact["kind"] for contact in bench} and "object" not in {contact["kind"] for contact in bench}, bench


def test_set_down_things_scuff_a_table_top_evenly_not_in_patches(bridge):
    bridge.ok("new_scene")
    bridge.ok("wood_stock", name="top", species="maple", cut="flat_sawn", start=[-0.55, 0, 0.42], end=[0.55, 0, 0.42], width=0.6, thickness=0.03, seed=2)
    bridge.ok("wood_stock", name="leg", species="maple", cut="riven", start=[-0.45, 0.2, 0.0], end=[-0.45, 0.2, 0.405], width=0.04, thickness=0.04, seed=3)
    bridge.ok("wood_finish", names=["top", "leg"], finish="lacquer")
    bridge.ok("wood_age", names=["top", "leg"], years=30, dents=False)
    points, scuff = world("top"), values("top", "scuff")
    field = (points[:, 2] > 0.43) & (numpy.abs(points[:, 0]) < 0.35) & (numpy.abs(points[:, 1]) < 0.18)
    assert scuff[field].min() > 0.0, "the whole field takes fine scratches"
    assert numpy.ptp(scuff[field]) < 0.5 * scuff[field].max(), "evenly, not in blotches"


if __name__ == "__main__":
    run(globals())
