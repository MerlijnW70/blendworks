"""Meadow ground layer in the materials.

The ground under a meadow: its material reads the meadow fields, so the soil and the green under and between the cover
carry the meadow's colour structure at every distance. Three scales, none repeating (gradient noise, no images):

- macro, tens to hundreds of metres: the fields themselves (moisture, soil depth, grazing, shade), and where a mesh has no
  fields a broad noise of 150 m stands in for moisture;
- meso, 1 to 10 m: the grazing mosaic, trodden patches and paths of the fields, and noise of 6 m and 2 m in the dry share;
  the dry share itself follows the main grass's dryness responses (cover_presets) and, tuft by tuft at 5 cm, scatters
  by the blades' own instance jitter (meadow_rules.INSTANCE_JITTER; gradient noise spreads about 0.1 around 0.5);
- micro, centimetres: noise of 5 cm and the material's own texture, a quarter of the result.

The colours are green grass from deep (moist) to fresh, straw where it is dry, moss in damp shade, bare and wet soil on
paths and trodden ground, and the petal colour of the flower drifts by the share of the ground their flowers cover.
Near the water, up to 0.3-0.7 m above it, the ground is sediment by its grain (sediment): mud and silt (albedo about 0.08),
sand (0.25-0.3) and gravel (about 0.2) (Oke 1987, surface albedos), half as bright and glossy (roughness 0.15) where it is
wet, at and below the water line and up the capillary fringe of 0.15 m (Lekner and Dorf 1988: a wet surface reflects about
half). Green
grass and straw are the canopy reflectance of cited green and dry leaves (leaf_optics.meadow_colour), so the ground far
away matches the blades near the camera."""
import numpy

from . import cover_presets, cover_season, meadow_rules, riparian
from .cover_water import site_drought
from .cover_far_shading import FAR_MIX, MEADOW_GRASS, MEADOW_MIX, far_base, link_lift, meadow_canopy
from ..materials import leaf_optics
from ..materials.phenology import of_scene
from ...core.errors import BAD_ARGS, BridgeError, bad_args
from ..terrain.grain_scale import SEDIMENT_CLASSES, grain_field
from .meadow_fields import FIELDS, PREFIX, PRESENCE, SEDIMENT_BAND, WATER_HEIGHT_SPAN
from ...core.nodes import Graph, find_socket

BLOOM_ATTRIBUTE = "meadow_bloom"
BLOOM_SHARE = "meadow_bloom_share"
MIX_NAME = MEADOW_MIX
GROUND_GROUP = "meadow_grass"
LUSH = tuple(leaf_optics.meadow_colour("grass"))
STRAW = tuple(leaf_optics.meadow_colour("straw"))
MOSS = (0.035, 0.07, 0.015)
SOIL = (0.09, 0.065, 0.04)
TRODDEN = (0.09, 0.09, 0.045)
FALLBACK = {"moisture": 0.4, "soil": 0.5, "disturbance": 0.0, "shade": 0.0, "grazing": 0.5, "water_height": 1.0, "water_reach": 1.0, "grain": 0.25, "current": 0.0, "stream_depth": 0.0, "offshore": 0.0, "offshore_share": 0.0}
ROUGHNESS_NAME = "meadow_ground_roughness"
MATURING = next(response for response in next(population for population in cover_presets.MEADOW_LAND if population["name"] == "short_grass")["responses"] if response["affects"] == "maturity")
LADDER_TOP = 2.0
MACRO = 150.0
MESO = (6.0, 2.0)
MICRO = 0.05
OWN_TEXTURE = 0.25
NOISE_SPREAD = 0.1
DARKER_WHEN_MOIST = 0.4
SEDIMENT = {"mud": (0.075, 0.062, 0.045), "sand": (0.3, 0.25, 0.17), "gravel": (0.2, 0.19, 0.16)}
SEDIMENT_TOP = SEDIMENT_BAND
GRAIN_BLEND = 0.03
WET_DARKENING = 0.5
CAPILLARY_FRINGE = 0.15
WET_ROUGHNESS = 0.15

def principled(material):
    tree = material.node_tree
    if tree is None:
        raise bad_args(f"{material.name} has no node tree")
    output = next((node for node in tree.nodes if node.type == "OUTPUT_MATERIAL" and node.is_active_output), None)
    if output is not None and output.inputs["Surface"].is_linked and output.inputs["Surface"].links[0].from_node.type == "BSDF_PRINCIPLED":
        return output.inputs["Surface"].links[0].from_node
    found = [node for node in tree.nodes if node.type == "BSDF_PRINCIPLED"]
    if not found:
        raise bad_args(f"{material.name} has no Principled BSDF")
    return found[0]


def field(graph, name, presence, stand_in):
    reader = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=PREFIX + name).outputs["Fac"]
    return graph.mix(presence, stand_in, reader, data_type="FLOAT")


def response(graph, value, rule):
    """A meadow dryness response (cover_presets) as a node: the same linear ramp the blades' straw share follows."""
    (start, end), (low, high) = rule["range"], rule["values"]
    return graph.map_range(value, start, end, low, high)


def smooth(graph, value, low, high):
    return graph.map_range(value, low, high, 0.0, 1.0, "SMOOTHSTEP")


def scaled(graph, colour, factor):
    return graph.mix(1.0, colour, graph.node("ShaderNodeCombineXYZ", {"X": factor, "Y": factor, "Z": factor}).outputs[0], blend="MULTIPLY")


def standing_dead():
    import bpy
    return of_scene(bpy.context.scene).grass(GROUND_GROUP)["standing_dead"]


def drought_at(values):
    import bpy
    return float(site_drought(bpy.context.scene, values, WATER_HEIGHT_SPAN))


def fallback_drought():
    return drought_at(FALLBACK)


def reference_colour(means=None):
    values = dict(FALLBACK, **(means or {}))
    if "drought" not in values:
        values["drought"] = drought_at(values)
    single = {name: numpy.array([float(value)]) for name, value in values.items()}
    dry = meadow_rules.ramp(single["drought"], cover_presets.DRY_BY_WATER)
    straw = float(cover_season.ground_straw(numpy.clip(dry, 0.0, 1.0), standing_dead())[0])
    grass = numpy.asarray(LUSH) * (1.0 - straw) + numpy.asarray(STRAW) * straw
    return grass * (1.1 - DARKER_WHEN_MOIST * values["moisture"])


def ripe_culms(graph, grazing):
    import bpy
    state = of_scene(bpy.context.scene).grass(GROUND_GROUP)
    level = graph.math("MULTIPLY", response(graph, grazing, MATURING), LADDER_TOP)
    return graph.math("MULTIPLY", level, state["seed_heads"] * state["ripe"])


def meadow_colour(graph, position, values):
    moisture, soil, disturbance, shade = (values[name] for name in ("moisture", "soil", "disturbance", "shade"))
    meso_broad = graph.noise(position, 1.0 / MESO[0], detail=2.0).outputs["Fac"]
    meso_fine = graph.noise(position, 1.0 / MESO[1], detail=2.0).outputs["Fac"]
    dry = response(graph, values["drought"], cover_presets.DRY_BY_WATER)
    dry = graph.math("MULTIPLY_ADD", graph.math("SUBTRACT", meso_broad, 0.5), 0.5, dry)
    dry = graph.math("MULTIPLY_ADD", graph.math("SUBTRACT", meso_fine, 0.5), 0.25, dry)
    tufts = graph.noise(position, 1.0 / MICRO, detail=2.0).outputs["Fac"]
    dry = graph.math("MULTIPLY_ADD", graph.math("SUBTRACT", tufts, 0.5), meadow_rules.INSTANCE_JITTER / NOISE_SPREAD, dry, clamp=True)
    dead = standing_dead()
    dry = graph.math("MINIMUM", graph.math("MULTIPLY", dry, 1.0 + dead), 1.0)
    dry = graph.math("MULTIPLY_ADD", dry, 1.0 - dead, dead)
    culms = ripe_culms(graph, values["grazing"])
    dry = graph.math("MULTIPLY_ADD", culms, graph.math("SUBTRACT", 1.0, dry), dry)
    grass = scaled(graph, graph.mix(dry, list(LUSH), list(STRAW)), graph.math("MULTIPLY_ADD", moisture, -DARKER_WHEN_MOIST, 1.1))
    grass.node.name = MEADOW_GRASS
    moss = graph.math("MULTIPLY", smooth(graph, moisture, 0.45, 0.8), smooth(graph, shade, 0.25, 0.7))
    ground = graph.mix(moss, grass, list(MOSS))
    ground = graph.mix(smooth(graph, disturbance, 0.25, 0.6), ground, list(TRODDEN))
    soil_colour = scaled(graph, list(SOIL), graph.math("MULTIPLY_ADD", moisture, -0.4, 1.0))
    ground = graph.mix(smooth(graph, disturbance, 0.7, 0.95), ground, soil_colour)
    return sediment_layer(graph, ground, values)


def sediment_layer(graph, ground, values):
    """Near the water the ground is sediment, by its grain (sediment_colours), darkened where it is wet."""
    shore = graph.math("SUBTRACT", 1.0, smooth(graph, values["water_height"], riparian.height(SEDIMENT_TOP[0]), riparian.height(SEDIMENT_TOP[1])))
    grain = values["grain"]
    colour = list(SEDIMENT["mud"])
    for name, boundary in (("sand", SEDIMENT_CLASSES["sand"][0]), ("gravel", SEDIMENT_CLASSES["gravel"][0])):
        edge = float(grain_field(boundary))
        colour = graph.mix(smooth(graph, grain, edge - GRAIN_BLEND, edge + GRAIN_BLEND), colour, list(SEDIMENT[name]))
    wet = wet_share(graph, values)
    colour = scaled(graph, colour, graph.math("MULTIPLY_ADD", wet, WET_DARKENING - 1.0, 1.0))
    return graph.mix(shore, ground, colour)


def wet_share(graph, values):
    """1 at and below the water line, 0 above the capillary fringe."""
    return graph.math("SUBTRACT", 1.0, smooth(graph, values["water_height"], riparian.height(0.0), riparian.height(CAPILLARY_FRINGE)))


def meadow_ground(material):
    """Insert the meadow ground into material's base colour; False when it is already there."""
    shader = principled(material)
    tree = material.node_tree
    if tree.nodes.get(MIX_NAME) is not None:
        return False
    graph = Graph(tree)
    socket = far_base(tree) if FAR_MIX in tree.nodes else shader.inputs["Base Color"]
    own = graph.source_of(socket)
    position = graph.node("ShaderNodeNewGeometry").outputs["Position"]
    presence = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=PRESENCE).outputs["Fac"]
    broad = graph.noise(position, 1.0 / MACRO, detail=3.0).outputs["Fac"]
    stand_ins = dict(FALLBACK, drought=fallback_drought())
    stand_ins["moisture"] = graph.math("MULTIPLY_ADD", graph.math("SUBTRACT", broad, 0.5), 0.6, FALLBACK["moisture"])
    values = {name: field(graph, name, presence, stand_ins[name]) for name in FIELDS}
    colour = meadow_colour(graph, position, values)
    bloom = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=BLOOM_ATTRIBUTE).outputs["Color"]
    share = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=BLOOM_SHARE).outputs["Fac"]
    colour = graph.mix(share, colour, bloom)
    micro = graph.noise(position, 1.0 / MICRO, detail=3.0).outputs["Fac"]
    colour = scaled(graph, colour, graph.math("MULTIPLY_ADD", micro, 0.5, 0.75))
    mix = graph.node("ShaderNodeMix", data_type="RGBA", blend_type="MIX", clamp_factor=True)
    mix.name = MIX_NAME
    find_socket(mix.inputs, "Factor_Float").default_value = OWN_TEXTURE
    graph.set(find_socket(mix.inputs, "A_Color"), colour)
    graph.set(find_socket(mix.inputs, "B_Color"), own)
    graph.links.new(find_socket(mix.outputs, "Result_Color"), socket)
    if FAR_MIX in tree.nodes:
        link_lift(tree, meadow_canopy(tree))
    gloss = shader.inputs["Roughness"]
    wet_roughness = graph.mix(wet_share(graph, values), graph.source_of(gloss), WET_ROUGHNESS, data_type="FLOAT")
    wet_roughness.node.name = ROUGHNESS_NAME
    graph.links.new(wet_roughness, gloss)
    return True


def shade_materials(objects):
    """Give every material of the objects the meadow ground; materials without a Principled BSDF are skipped."""
    changed, skipped, seen = [], [], set()
    for obj in objects:
        for slot in obj.material_slots:
            material = slot.material
            if material is None or material.name in seen:
                continue
            seen.add(material.name)
            try:
                meadow_ground(material)
            except BridgeError as error:
                if error.code != BAD_ARGS:
                    raise
                skipped.append(material.name)
                continue
            changed.append(material.name)
    return changed, skipped
