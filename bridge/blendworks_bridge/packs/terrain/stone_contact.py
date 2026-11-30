"""Stones in the ground, not on it: the ground heaps a collar against a sunk stone, water scours ahead of it and leaves
sand behind, and the stone carries a stain of soil and moss where it meets the ground.

- Collar: soil creeps and splashes against a partly buried stone and fills the gap at its foot; the collar rises
  COLLAR_HEIGHT of the stone's footprint radius at its edge and fades out over COLLAR_REACH of that radius.
- In water the flow wraps a horseshoe vortex round the stone's upstream foot and scours a hollow there, and sand settles in
  the wake behind it (Melville and Coleman 2000, "Bridge scour": scour at a bluff obstacle in a sand bed reaches its width
  and more; on a natural bed of mixed grains far less): a hollow SCOUR_DEPTH of the radius deep upstream and a tail
  TAIL_HEIGHT high and TAIL_LENGTH radii long downstream.
- Stain: the stone is soil-dark (by SOIL_SHARE) up to STAIN_HEIGHT above the ground, where rain splashes soil onto it, on a
  small stone only up to STAIN_SHARE of its height, the line wandering by STAIN_SPREAD over STAIN_PATCH; and mossy above
  that up to MOSS_HEIGHT on the damp shaded foot (bryophytes on boulder bases, Weibull and Rydin 2005). Moss needs a stable
  stone: cobbles and pebbles that floods turn over stay bare (Suren 1996), so the moss fades in between MOSS_STONE heights
  of the stone (each loose part of a mesh, written as STONE_ATTRIBUTE).
The ground is the target mesh itself, deformed vertex by vertex; ground cover placed afterwards grows over the collar.
Stones are flagged FLAG so that ground cover grows right up to them, with no clearance ring, and leans against them."""
import numpy
from mathutils import Vector
from mathutils.kdtree import KDTree

from ..liquids import liquid_world
from ...core.nodes import Graph, find_socket

FLAG = "blendworks_stone"
CONTACT_ATTRIBUTE = "stone_contact"
STONE_ATTRIBUTE = "stone_height"
MOSS_STONE = (0.25, 0.5)
STAIN_NODE = "stone_contact_stain"
COLLAR_HEIGHT = 0.1
COLLAR_REACH = 1.5
SCOUR_DEPTH = 0.3
TAIL_HEIGHT = 0.12
TAIL_LENGTH = 2.0
STAIN_HEIGHT = 0.03
STAIN_SHARE = 0.12
STAIN_SPREAD = 0.5
STAIN_PATCH = 0.05
SOIL_SHARE = 0.7
MOSS_HEIGHT = 0.08
SOIL_STAIN = (0.06, 0.048, 0.033)
MOSS = (0.035, 0.07, 0.015)
MOSS_SHARE = 0.6
DOWN = Vector((0.0, 0.0, -1.0))


def smoothstep(values):
    t = numpy.clip(values, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def collar_offset(distance, radius, wet, along):
    """Height change of the ground at distance from a stone's axis (footprint radius radius): a collar on land; in water
    a scour hollow upstream (along < 0, along the flow in radii) and a sand tail downstream."""
    outside = numpy.maximum(distance - radius, 0.0) / (COLLAR_REACH * radius)
    collar = COLLAR_HEIGHT * radius * (1.0 - smoothstep(outside))
    if not wet:
        return collar
    upstream = numpy.clip(-along, 0.0, 1.0)
    scour = -SCOUR_DEPTH * radius * upstream * (1.0 - smoothstep(numpy.maximum(distance - radius, 0.0) / radius))
    behind = numpy.clip(along, 0.0, TAIL_LENGTH)
    lateral = numpy.sqrt(numpy.maximum(distance * distance - (along * radius) ** 2, 0.0))
    tail = TAIL_HEIGHT * radius * numpy.where(along > 0.0, 1.0 - behind / TAIL_LENGTH, 0.0) * (1.0 - smoothstep(lateral / radius))
    return numpy.where(along < 0.0, numpy.minimum(collar, collar + scour), collar + tail)


def deform_ground(target, centres, radii, flows, depsgraph):
    """Heap collars, scour hollows and sand tails into the target mesh round the stones. centres are the stones' contact
    points, radii their footprint radii and flows the unit flow direction there (zero on land). Returns the vertices moved."""
    mesh = target.data
    if len(target.evaluated_get(depsgraph).data.vertices) != len(mesh.vertices) or not len(centres):
        return 0
    matrix = numpy.array(target.matrix_world)
    local = numpy.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", local)
    local = local.reshape(-1, 3)
    world = local @ matrix[:3, :3].T + matrix[:3, 3]
    tree = KDTree(len(world))
    for index, point in enumerate(world.tolist()):
        tree.insert((point[0], point[1], 0.0), index)
    tree.balance()
    lift = numpy.zeros(len(world))
    reach = 1.0 + max(COLLAR_REACH, TAIL_LENGTH)
    for centre, radius, flow in zip(centres, radii, flows):
        found = tree.find_range((float(centre[0]), float(centre[1]), 0.0), float(radius * reach))
        if not found:
            continue
        indices = numpy.array([item[1] for item in found])
        offset = world[indices, :2] - numpy.asarray(centre[:2])
        distance = numpy.hypot(offset[:, 0], offset[:, 1])
        wet = bool(numpy.linalg.norm(flow) > 0.0)
        along = (offset @ numpy.asarray(flow[:2])) / max(radius, 1e-6) if wet else numpy.zeros(len(indices))
        change = collar_offset(distance, radius, wet, along)
        lift[indices] = numpy.where(numpy.abs(change) > numpy.abs(lift[indices]), change, lift[indices])
    moved = numpy.nonzero(lift != 0.0)[0]
    if not len(moved):
        return 0
    inverse = numpy.linalg.inv(matrix)
    world[:, 2] += lift
    local = world @ inverse[:3, :3].T + inverse[:3, 3]
    mesh.vertices.foreach_set("co", local.ravel())
    mesh.update()
    mesh.update_tag()
    target.update_tag(refresh={"DATA"})
    return int(len(moved))


def mark_contact(stones, ground):
    """Write each stone vertex's height above the ground below it as the point attribute stone_contact, and flag the stone."""
    for obj in stones:
        mesh = obj.data
        matrix = numpy.array(obj.matrix_world)
        local = numpy.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", local)
        world = local.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
        top = ground.high[2] + 1.0
        heights = numpy.full(len(world), 1.0)
        for index, (x, y, z) in enumerate(world.tolist()):
            hit = ground.tree.ray_cast(Vector((x, y, top)), DOWN)[0]
            if hit is not None:
                heights[index] = z - hit.z
        liquid_world.write_point_attribute(mesh, CONTACT_ATTRIBUTE, heights)
        liquid_world.write_point_attribute(mesh, STONE_ATTRIBUTE, part_heights(mesh, world))
        obj[FLAG] = True


def part_heights(mesh, world):
    """The height of the loose part (one stone of a realized set) each vertex belongs to."""
    edges = numpy.empty(len(mesh.edges) * 2, dtype=numpy.int64)
    mesh.edges.foreach_get("vertices", edges)
    parent = numpy.arange(len(world))
    for a, b in edges.reshape(-1, 2).tolist():
        while parent[a] != a:
            a = parent[a]
        while parent[b] != b:
            b = parent[b]
        parent[max(a, b)] = min(a, b)
    root = parent.copy()
    while True:
        following = root[root]
        if numpy.array_equal(following, root):
            break
        root = following
    low = numpy.full(len(world), numpy.inf)
    high = numpy.full(len(world), -numpy.inf)
    numpy.minimum.at(low, root, world[:, 2])
    numpy.maximum.at(high, root, world[:, 2])
    return (high - low)[root]


def stain_material(material):
    """Darken the stone's material with soil up to STAIN_HEIGHT above the ground and green it with moss above that up to
    MOSS_HEIGHT on stones tall enough to lie still, by the stone_contact and stone_height attributes; once per material."""
    tree = material.node_tree
    if tree is None or tree.nodes.get(STAIN_NODE) is not None:
        return False
    shader = next((node for node in tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
    if shader is None:
        return False
    graph = Graph(tree)
    socket = shader.inputs["Base Color"]
    own = graph.source_of(socket)
    contact = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=CONTACT_ATTRIBUTE).outputs["Fac"]
    height = graph.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=STONE_ATTRIBUTE).outputs["Fac"]
    patchy = graph.map_range(graph.noise(graph.node("ShaderNodeTexCoord").outputs["Object"], 1.0 / STAIN_PATCH, detail=2.0).outputs["Factor"], 0.3, 0.7, 1.0 - STAIN_SPREAD, 1.0 + STAIN_SPREAD)
    top = graph.math("MULTIPLY", graph.math("MINIMUM", graph.math("MULTIPLY", height, STAIN_SHARE), STAIN_HEIGHT), patchy)
    soil = graph.math("MULTIPLY", graph.map_range(graph.math("DIVIDE", contact, graph.math("MAXIMUM", top, 1e-4)), 1.0, 0.5), SOIL_SHARE)
    stable = graph.map_range(height, *MOSS_STONE)
    moss = graph.math("MULTIPLY", graph.math("MULTIPLY", graph.map_range(contact, MOSS_HEIGHT, STAIN_HEIGHT), MOSS_SHARE), stable)
    mossy = graph.mix(moss, own, list(MOSS))
    stained = graph.mix(soil, mossy, list(SOIL_STAIN))
    stained.node.name = STAIN_NODE
    graph.links.new(stained, socket)
    return True


def is_stone(obj):
    return bool(obj.get(FLAG, False))
