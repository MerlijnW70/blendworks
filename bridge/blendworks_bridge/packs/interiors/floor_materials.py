"""Materials of laid floors, aged: tone differing board to board, walking lines worn matte and pale, scratches and
dents, dust along the foot of the walls, and wood bleached where the sun falls through the windows."""

import math

from . import floor_features, interior_age, interior_masks, interior_materials, joinery_materials

WOODS = {
    "oak": {"light_color": [0.36, 0.22, 0.11], "dark_color": [0.16, 0.085, 0.04]},
    "walnut": {"light_color": [0.17, 0.09, 0.045], "dark_color": [0.06, 0.03, 0.015]},
    "ash": {"light_color": [0.5, 0.38, 0.24], "dark_color": [0.28, 0.19, 0.1]},
    "old_oak": {"light_color": [0.2, 0.145, 0.095], "dark_color": [0.1, 0.07, 0.046]},
    "old_pine": {"light_color": [0.34, 0.22, 0.115], "dark_color": [0.19, 0.115, 0.055]},
}
OLD_SOURCE = ("an old oak floor has darkened and greyed under oxidised oil, wax and ground-in dirt to about L* 38-45, against 60-70 for new oak; "
              "old pine and deal boards darken under oxidised linseed, shellac and wax polish and dirt to a honey brown of about L* 47-53 (Flexner, Understanding Wood Finishing, 2005); the grain's contrast drops as the light wood darkens most "
              "(estimate after Forests 14 (2023) 230 for new oak and conservators' descriptions of old floors)")
OLD_BOARDS = {"old_oak": {"width": 0.083, "length_min": 0.3, "length_max": 2.1}, "old_pine": {"width": 0.2, "length_min": 1.2, "length_max": 3.4}}
OLD_FEATURES = {"old_pine": {"knots": 1.0, "nails": 0.4}}
OLD_BOARDS_SOURCE = ("old oak floors are strip flooring of 2 1/4 to 3 1/4 in face width (57-83 mm) in random lengths from about 1 ft to 7 ft; old pine "
                     "and deal floors are boards of 6-9 in (15-23 cm) in long random lengths (NOFMA strip grades; period house practice)")
FILLED_JOINT = {"concrete": {"color": [0.075, 0.058, 0.04], "variation": 0.5, "pores": 0.2, "roughness": 0.7}}
FILLED_JOINT_SOURCE = "the joints of a used floor fill with packed dirt, fluff and old wax: a dark grey-brown, matt filling a little below the faces, not an empty black slot (estimate)"
TILE_COLORS = {"cream": [0.62, 0.58, 0.5], "terracotta": [0.45, 0.17, 0.08], "slate": [0.08, 0.085, 0.09], "white": [0.78, 0.78, 0.76]}
WALKED_TONE = 1.05
WALKED_ROUGHNESS = 0.8
WALK_WIDTH = 0.6
WALK_SPREAD = 0.5
SUN_SWEEP = (-45.0, -22.5, 0.0, 22.5, 45.0)
CORNER_REACH = 0.025
CORNER_SOURCE = "a broom or mop leaves dust only in the last centimetre or two against the skirting, where its edge cannot reach (estimate)"
PITH_DISTANCE = 0.06
PITH_SLOPE = 0.01
PITH_SOURCE = ("flat-sawn floorboards lie 6-20 cm from the pith, and taper and sweep of the stem run the pith about 1 % askew to the face, so the rings "
               "draw two to four cathedral arches along a board (Hoadley, Understanding Wood, 2000; estimate of the slope)")
RINGS_PER_METRE = 250.0
RING_WAVE = 2.5
FIBRES = 0.12
DARKER_BOARDS = 0.5
LAID_SPREAD = ((0.72, 0.7), (1.18, 1.3))
OLD_SPREAD = ((0.62, 0.62), (1.35, 1.35))
BOARD_SPREAD = {"old_oak": OLD_SPREAD, "old_pine": OLD_SPREAD}
BOARD_SPREAD_SOURCE = ("boards sorted for one new floor match within a few L*; an old floor patched and refinished over decades mixes boards across "
                       "the whole range of its species, so its tones spread wider (estimate after the L* 57-74 range of oak boards)")
BOARD_TONE_SOURCE = ("boards of one floor differ continuously in tone, oak boards from L* 57 to 74 (Forests 14 (2023) 230), so every board takes its own "
                     "share between the darker and the lighter end of the species' range; all of one board's layers share its figure")
RING_SOURCE = ("old oak and pine floorboards come from slow-grown stems with growth rings 2-6 mm wide (about 250 per metre here) that wander a ring width or so along the board; "
               "one board's figure is the same under every layer of its finish and wear (Hoadley, Understanding Wood, 2000)")
SAWN = {"pith_distance": PITH_DISTANCE, "pith_slope": PITH_SLOPE, "ring_density": RINGS_PER_METRE, "ring_distortion": RING_WAVE, "fibres": FIBRES}


def scaled(colour, factor):
    return [min(1.0, value * factor) for value in colour]


def wood(ctx, name, species, age, seed):
    colours = WOODS[species]
    material = interior_materials.preset(ctx, name, {"wood": dict(colours, roughness=0.42,
                                                                  coordinates="uv", grain="x", seed=seed, **SAWN)})
    darkest, lightest = BOARD_SPREAD.get(species, LAID_SPREAD)
    interior_masks.layer(material, {"wood": {"light_color": scaled(colours["light_color"], darkest[0]), "dark_color": scaled(colours["dark_color"], darkest[1]),
                                             "coordinates": "uv", "seed": seed, "roughness": 0.5, **SAWN}},
                         lambda graph: graph.map_range(attribute(graph, "board_tone"), DARKER_BOARDS, 0.0), kind="finish")
    interior_masks.layer(material, {"wood": {"light_color": scaled(colours["light_color"], lightest[0]), "dark_color": scaled(colours["dark_color"], lightest[1]),
                                             "coordinates": "uv", "seed": seed, "roughness": 0.36, **SAWN}},
                         lambda graph: graph.map_range(attribute(graph, "board_tone"), DARKER_BOARDS, 1.0), kind="finish")
    if species in OLD_FEATURES:
        knots(material, colours, seed)
    return material


def knot_distance(graph):
    uv = graph.node("ShaderNodeSeparateXYZ", {"Vector": graph.node("ShaderNodeTexCoord").outputs["UV"]}).outputs
    radius = graph.math("MAXIMUM", attribute(graph, floor_features.KNOT_R), 1e-6)
    du = graph.math("DIVIDE", graph.math("SUBTRACT", uv["X"], attribute(graph, floor_features.KNOT_U)), graph.math("MULTIPLY", radius, floor_features.KNOT_STRETCH))
    dv = graph.math("DIVIDE", graph.math("SUBTRACT", uv["Y"], attribute(graph, floor_features.KNOT_V)), radius)
    present = graph.math("GREATER_THAN", attribute(graph, floor_features.KNOT_R), 1e-5)
    return graph.math("SQRT", graph.math("ADD", graph.math("MULTIPLY", du, du), graph.math("MULTIPLY", dv, dv))), present


def knots(material, colours, seed):
    dark = colours["dark_color"]
    knot_wood = {"wood": {"light_color": scaled(dark, 0.75), "dark_color": scaled(dark, 0.4), "coordinates": "uv", "seed": seed, "roughness": 0.32,
                          "ring_density": RINGS_PER_METRE * 2.0, "ring_distortion": RING_WAVE}}

    def inside(graph):
        distance, present = knot_distance(graph)
        return graph.math("MULTIPLY", graph.map_range(distance, 1.05, 0.85), present)

    def rim(graph):
        distance, present = knot_distance(graph)
        return graph.math("MULTIPLY", graph.map_range(graph.math("ABSOLUTE", graph.math("SUBTRACT", distance, 1.0)), 0.15, 0.0), present)

    def halo(graph):
        distance, present = knot_distance(graph)
        return graph.math("MULTIPLY", graph.map_range(distance, 2.6, 1.0, 0.0, 0.5, "SMOOTHSTEP"), present)

    interior_masks.layer(material, {"wood": dict(colours, light_color=scaled(colours["light_color"], 0.82), coordinates="uv", seed=seed, roughness=0.4, **SAWN)},
                         halo, kind="finish")
    interior_masks.layer(material, knot_wood, inside, kind="finish")
    interior_masks.layer(material, {"paint": {"color": scaled(dark, 0.3), "finish": "satin", "substrate": "undercoat"}}, rim, 0.8, kind="finish")


def tiles(ctx, name, colour, age, seed):
    return interior_materials.preset(ctx, name, {"ceramic": {"body_color": TILE_COLORS[colour], "glaze": "satin", "wear": round(0.5 * interior_age.amount("traffic", age), 4)}})


def attribute(graph, name):
    return graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name).outputs["Fac"]


def sun_quads(window_openings, sun):
    """Floor patches the windows' openings cast along the sun, swept over the day's azimuths around the given sun."""
    if sun is None or sun[2] <= 0.05:
        return []
    elevation = math.asin(sun[2])
    azimuth = math.atan2(sun[0], sun[1])
    quads = []
    for sweep in SUN_SWEEP:
        a = azimuth + math.radians(sweep)
        d = (math.cos(elevation) * math.sin(a), math.cos(elevation) * math.cos(a), math.sin(elevation))
        for opening in window_openings:
            nx, ny = opening["inward"]
            if d[0] * nx + d[1] * ny >= 0.0:
                continue
            ux, uy = opening["direction"]
            corners = []
            for along, up in ((-0.5, 0.0), (0.5, 0.0), (0.5, 1.0), (-0.5, 1.0)):
                x = opening["centre"][0] + ux * along * opening["width"]
                y = opening["centre"][1] + uy * along * opening["width"]
                z = opening["sill"] + up * opening["height"]
                t = z / d[2]
                corners.append((x - d[0] * t, y - d[1] * t))
            area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(corners, corners[1:] + corners[:1]))
            quads.append(corners if area > 0 else corners[::-1])
    return quads


def walked_wood(species_colours, seed):
    """The same wood with its lacquer walked off: matte, its tone shifted only slightly and evenly, its grain kept."""
    return {"wood": {"light_color": scaled(species_colours["light_color"], WALKED_TONE), "dark_color": scaled(species_colours["dark_color"], WALKED_TONE),
                     "coordinates": "uv", "grain": "x", "seed": seed, "roughness": WALKED_ROUGHNESS, **SAWN}}


def walked(graph, lines, seed):
    """A coherent band along the walking lines with soft edges, its strength varying slowly along the way."""
    band = interior_masks.lines_mask(graph, lines, WALK_WIDTH, WALK_SPREAD)
    slow = graph.noise(graph.vector_math("ADD", interior_masks.position(graph), [seed * 0.37, seed * 0.71, 0.0]), 1.2, detail=1.0, roughness=0.3)
    return graph.math("MULTIPLY", band, graph.map_range(slow.outputs["Factor"], 0.3, 0.7, 0.7, 1.0))


def fine_scratches(graph, seed):
    """Hairline scratches a few centimetres long in two directions, as grit under shoes and chair legs leaves them."""
    point = graph.vector_math("ADD", interior_masks.position(graph), [seed * 1.3, seed * 0.9, 0.0])
    lines = None
    for stretch in ([4.0, 160.0, 4.0], [160.0, 4.0, 4.0]):
        noise = graph.noise(graph.vector_math("MULTIPLY", point, stretch), 1.0, detail=1.0, roughness=0.3)
        line = graph.map_range(noise.outputs["Factor"], 0.74, 0.77)
        lines = line if lines is None else graph.math("MAXIMUM", lines, line)
    return lines


def age_floor(material, species_colours, age, lines, quads, seed, edges=()):
    """Walked-off lacquer along the walking lines: a matte, slightly paler band; hairline scratches denser on the lines;
    wood bleached where the sun sweeps; dust tight in the corners."""
    traffic = interior_age.amount("traffic", age)
    matte = walked_wood(species_colours, seed)
    if lines:
        interior_masks.layer(material, matte, lambda graph: walked(graph, lines, seed + 4), min(1.0, traffic * 1.2))
    scratches = interior_age.amount("scratches", age)
    scratched = {"wood": {"light_color": scaled(species_colours["light_color"], 1.2), "dark_color": scaled(species_colours["dark_color"], 1.3),
                          "coordinates": "uv", "seed": seed + 5, "roughness": 0.8, **SAWN}}

    def scratch_mask(graph):
        density = graph.value(0.35) if not lines else graph.math("ADD", 0.35, graph.math("MULTIPLY", walked(graph, lines, seed + 4), 0.65))
        return graph.math("MULTIPLY", fine_scratches(graph, seed), density)

    interior_masks.layer(material, scratched, scratch_mask, scratches)
    if quads:
        bleached = {"wood": {"light_color": scaled([0.55, 0.42, 0.3], 1.0), "dark_color": scaled([0.4, 0.3, 0.2], 1.0),
                             "coordinates": "uv", "seed": seed + 6, "roughness": 0.55, **SAWN}}

        def sunlit(graph):
            total = None
            for quad in quads:
                mask = interior_masks.quad_mask(graph, quad, 0.25)
                total = mask if total is None else graph.math("ADD", total, mask)
            return graph.math("MULTIPLY", total, 1.0 / len(SUN_SWEEP), clamp=True)

        interior_masks.layer(material, bleached, sunlit, 0.5 * interior_age.amount("sun_fade", age))
    corner_dust(material, age, seed, edges)
    interior_masks.relief(material, 9.0, 0.06 + 0.15 * scratches)


def tile_wear(surface, joint, age, lines, seed, edges=()):
    """Tiles dull along the walking lines, and the grout darkens there and in the corners; the glaze stays clean."""
    traffic = interior_age.amount("traffic", age)
    if lines:
        interior_masks.layer(surface, {"ceramic": {"glaze": "matte", "body_color": [0.6, 0.58, 0.54]}},
                             lambda graph: graph.math("MULTIPLY", walked(graph, lines, seed + 4), 0.35), traffic)
    dirty = {"paint": {"color": [0.36, 0.33, 0.29], "finish": "matte", "substrate": "undercoat"}}

    def grout(graph):
        corners = along_walls(graph, edges)
        along = walked(graph, lines, seed + 4) if lines else graph.value(0.0)
        return graph.math("MAXIMUM", corners, graph.math("MULTIPLY", along, 0.8))

    interior_masks.layer(joint, dirty, grout, min(1.0, 0.3 + traffic))


def along_walls(graph, edges):
    if not edges:
        return graph.value(0.0)
    return interior_masks.lines_mask(graph, edges, 0.0, CORNER_REACH)


def corner_dust(material, age, seed, edges, strength=1.0):
    if not edges:
        return
    dust = interior_age.amount("dust", age)
    interior_masks.layer(material, joinery_materials.dust_film(),
                         lambda graph: interior_masks.breakup(graph, along_walls(graph, edges), 60.0, 0.5, seed + 7), strength * dust)
