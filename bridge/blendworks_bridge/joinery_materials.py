"""Materials of windows and doors, aged: chipped paint and dust by age, finger marks around handles, dirt in the
corners of the panes, dust on sills and weathering on the outer sill."""

from . import interior_age, interior_masks, interior_materials

PAINT = [0.8, 0.79, 0.76]
FINGER_RADIUS = 0.16
DUST = [0.44, 0.41, 0.36]


def dust_film():
    """Settled dust as a flat, matte, light grey-brown film (albedo about 0.4), never a dark stain."""
    return {"paint": {"color": DUST, "finish": "matte", "substrate": "undercoat"}}
PANE_DIRT_REACH = 0.05


def paint(ctx, name, age, color=PAINT):
    material = interior_materials.preset(ctx, name, {"paint": {"color": color, "finish": "satin", "substrate": "undercoat", "dust_color": DUST,
                                                              "wear": round(0.5 * interior_age.amount("paint_wear", age), 4),
                                                              "dust": round(0.2 * interior_age.amount("dust", age), 4)}})
    return material


def finger_marks(material, touches, age, color=PAINT):
    """Greasy, slightly darker paint where hands push and pull, densest at the handle."""
    grime = interior_age.amount("grime", age)
    if not touches or grime <= 0.0:
        return
    overlay = {"paint": {"color": [value * 0.9 for value in color], "finish": "gloss", "substrate": "undercoat"}}
    interior_masks.layer(material, overlay, lambda graph: interior_masks.breakup(
        graph, interior_masks.points_mask(graph, touches, FINGER_RADIUS), 30.0, 0.8, 3), 0.85 * min(1.0, 0.3 + grime), kind="contact")


def glass(ctx, name, age):
    material = interior_materials.preset(ctx, name, interior_materials.DEFAULTS["glass"])
    dirt = interior_age.amount("glazing_dirt", age)
    overlay = dust_film()
    interior_masks.layer(material, overlay, lambda graph: interior_masks.breakup(
        graph, interior_masks.uv_edge_mask(graph, PANE_DIRT_REACH), 40.0, 0.8, 5), 0.4 * dirt)
    return material


def up_facing_dust(material, age, strength=0.7):
    dust = interior_age.amount("dust", age)

    def mask(graph):
        normal = graph.node("ShaderNodeSeparateXYZ", {"Vector": graph.node("ShaderNodeNewGeometry").outputs["Normal"]})
        up = graph.map_range(normal.outputs["Z"], 0.75, 0.95)
        return interior_masks.breakup(graph, up, 25.0, dust, 7)

    interior_masks.layer(material, dust_film(), mask, min(1.0, 1.4 * strength * dust))


def window_set(ctx, name, age, touches):
    paint_material = paint(ctx, f"{name}_paint", age)
    finger_marks(paint_material, touches, age)
    board = paint(ctx, f"{name}_board", age)
    up_facing_dust(board, age)
    outer = interior_materials.preset(ctx, f"{name}_outer_sill", {"stone": {"color": [0.42, 0.41, 0.39], "secondary_color": [0.3, 0.3, 0.29],
                                                                            "roughness": 0.75, "cracks": False}})
    up_facing_dust(outer, age, 0.9)
    return {
        "paint": paint_material,
        "glass": glass(ctx, f"{name}_glass", age),
        "spacer": interior_materials.preset(ctx, f"{name}_spacer", {"plastic": {"color": [0.03, 0.03, 0.03], "finish": "matte"}}),
        "inner_sill": board,
        "outer_sill": outer,
        "caulk": interior_materials.preset(ctx, f"{name}_caulk", {"plastic": {"color": [0.82, 0.82, 0.8], "finish": "matte"}}),
        "metal": interior_materials.preset(ctx, f"{name}_metal", {"metal": {"metal": "aluminium", "finish": "satin",
                                                                            "wear": round(interior_age.amount("grime", age), 4)}}),
    }


def door_set(ctx, name, age, touches):
    paint_material = paint(ctx, f"{name}_paint", age)
    finger_marks(paint_material, touches, age)
    return {
        "paint": paint_material,
        "metal": interior_materials.preset(ctx, f"{name}_metal", {"metal": {"metal": "stainless", "finish": "brushed",
                                                                            "wear": round(interior_age.amount("grime", age), 4)}}),
    }
