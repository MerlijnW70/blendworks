"""Command land_cover."""
import json

import numpy

from .. import land_cover as rules
from ..cover_far import NEAR_ATTRIBUTE
from ..cover_far_colour import BLADE_ROUGHNESS
from ..cover_ground import reference_colour
from ..cover_far_shading import FAR_MIX, LAND_COVER_KNOWN, apply_far, continuing
from ...materials.phenology import of_scene
from ....core.errors import bad_args
from ....core.ground import LAND_COVER_RECORD, Site, sample
from ....core.limits import MAX_SEED
from ....core.mesh_points import vertex_points, write_point_attribute
from ....core.registry import command
from ....core.schema import EXISTS, boolean, integer, names, ref, string
from ....core.util import get_mesh_object, get_object

CODE_ATTRIBUTE = "land_cover"
COLOUR_ATTRIBUTE = "land_cover_colour"
RECORD_PROPERTY = LAND_COVER_RECORD
NEEDS = ("slope", "aspect", "wetness", "soil_depth", "water_distance", "land_cover")


def write_colour(mesh, colours):
    existing = mesh.attributes.get(COLOUR_ATTRIBUTE)
    if existing is not None:
        mesh.attributes.remove(existing)
    attribute = mesh.attributes.new(COLOUR_ATTRIBUTE, "FLOAT_COLOR", "POINT")
    rgba = numpy.column_stack([colours, numpy.ones(len(colours))]).astype(numpy.float32)
    attribute.data.foreach_set("color", rgba.ravel())


def season_dead():
    import bpy
    return rules.seasonal_dead(of_scene(bpy.context.scene))


def cover_layers(targets):
    look = {"colour": rules.class_colour("meadow", dead=season_dead()), "roughness": BLADE_ROUGHNESS, "share": 1.0, "ground": tuple(reference_colour())}
    added = []
    for obj in targets:
        for slot in obj.material_slots:
            if slot.material is None or slot.material.node_tree is None:
                continue
            for material in continuing(slot.material):
                if FAR_MIX not in material.node_tree.nodes and material.name not in added:
                    apply_far(material, look, NEAR_ATTRIBUTE)
                    added.append(material.name)
    return added


def site_for(ctx, args, targets):
    ground = [get_mesh_object(name) for name in dict.fromkeys(args.get("ground", []))] or targets
    site = Site(scene=ctx.scene, depsgraph=ctx.depsgraph(), surfaces=tuple(ground))
    site.memo["seed"] = args["seed"]
    camera = get_object(args["camera"]) if "camera" in args else ctx.scene.camera
    if camera is not None:
        site.memo["centre"] = numpy.array(camera.matrix_world.translation[:2])
    return site


@command(
    "land_cover",
    "Give ground meshes land cover from slope, aspect, wetness, soil depth and distance to water: meadow, dry or wet grass, shrub, forest, hedgerow or bare, and its far colour.",
    {
        "targets": ref(names("Ground meshes that get the land_cover and land_cover_colour point attributes."), "object", EXISTS),
        "ground": ref(names("All ground meshes the relief is measured on. Default: the targets."), "object", EXISTS),
        "camera": ref(string("Camera whose position centres the measuring rings, finest near it. Default: the active camera."), "object", EXISTS),
        "seed": integer("Seed of the field parcels whose edges carry hedgerows.", 0, MAX_SEED, 0),
        "materials": boolean("Give the targets' materials a far cover layer that shows each class's colour where no cover is drawn.", True),
    },
    ["targets"],
    slow=True,
    family="ground_cover",
    intents=("land use on a landscape: meadows, forest patches, hedgerows", "make distant land vary by land cover", "where would forest grow on this terrain"),
    nearest=(("meadow_fields", "for the meadow's own fine fields"), ("distant_forest", "grows trees where the land cover is forest, hedgerow or scattered trees")),
)
def land_cover(ctx, args):
    targets = [get_mesh_object(name) for name in dict.fromkeys(args["targets"])]
    if not all(len(obj.data.vertices) for obj in targets):
        raise bad_args("every target needs vertices")
    site = site_for(ctx, args, targets)
    camera = args.get("camera") or (ctx.scene.camera.name if ctx.scene.camera is not None else None)
    record = json.dumps({"ground": [obj.name for obj in site.surfaces], "camera": camera, "seed": args["seed"]})
    report = {"classes": list(rules.CLASSES), "targets": {}}
    for obj in targets:
        points = vertex_points(obj)
        fields = sample(points, list(NEEDS), site, {"height": points[:, 2]})
        codes = fields["land_cover"]
        write_point_attribute(obj.data, CODE_ATTRIBUTE, codes.astype(float))
        write_colour(obj.data, rules.colours(codes, season_dead()))
        write_point_attribute(obj.data, LAND_COVER_KNOWN, numpy.ones(len(codes)))
        obj.data.update()
        obj[RECORD_PROPERTY] = record
        report["targets"][obj.name] = {"shares": rules.shares(codes), "slope": [round(float(fields["slope"].min()), 2), round(float(fields["slope"].max()), 2)],
                                       "wetness": [round(float(fields["wetness"].min()), 2), round(float(fields["wetness"].max()), 2)]}
    if args["materials"]:
        report["materials"] = cover_layers(targets)
    report["thresholds"] = {key: value for key, value in rules.THRESHOLDS.items() if key != "sources"}
    return report
