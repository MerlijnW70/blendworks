"""The landscape's ground: a full-detail tile of the shared noise inside a ring of coarser tiles, raised by the shared hills."""

import bpy
import numpy

from . import place_rules
from ...core.limits import MAX_SEED

CENTRE_TILE = 4
LAND = "land"
GROUND_MATERIAL = "ground"


class Site:
    def __init__(self, calls, plan):
        self.call = calls
        self.plan = plan
        self.place = plan["place"]
        self.rule = place_rules.LANDSCAPE_RULES[self.place]
        self.quality = place_rules.QUALITY_RULES[plan["quality"]]
        self.extent = float(plan["extent"])
        self.tiles = []
        self.water = None
        self.river = None
        self.stones = []
        self.shots = []
        self.cover_populations = []
        self.report = {}

    def seed(self, stage):
        return place_rules.stage_seed(self.plan["seed"], stage, MAX_SEED)

    def has(self, stage, element=None, command=None):
        return [item for item in self.plan["elements"] if item["stage"] == stage and (element is None or item["element"] == element)
                and (command is None or item["command"] == command)]

    def resolution(self):
        steps = self.rule["resolution"]
        if self.plan["quality"] in steps:
            return steps[self.plan["quality"]]
        return (steps["test"] + steps["final"]) // 2 | 1


def tile(site, name, index, resolution, skirt, form="none"):
    size = site.extent
    shift = (CENTRE_TILE + 0.5) * size
    extra = {"skirt": True, "skirt_depth": skirt} if skirt else {}
    site.call("heightfield", name=name, size=[size, size], tile=list(index), resolution=resolution, seed=site.seed("land"), form=form,
              **site.rule["relief"], **extra)
    site.call("transform", name=name, location=[index[0] * size - shift, index[1] * size - shift, 0.0])
    site.call("noise_displace", name=name, direction="z", **site.rule["hills"])
    site.call("assign_material", name=name, material=GROUND_MATERIAL)
    site.tiles.append(name)


def build(site):
    site.call.working_on("ground")
    site.call("material_procedural", name=GROUND_MATERIAL, **site.rule["ground"])
    tile(site, LAND, (CENTRE_TILE, CENTRE_TILE), site.resolution(), None, form="worn")
    ring = site.rule["ring"]
    for i in range(CENTRE_TILE - ring, CENTRE_TILE + ring + 1):
        for j in range(CENTRE_TILE - ring, CENTRE_TILE + ring + 1):
            if (i, j) != (CENTRE_TILE, CENTRE_TILE):
                tile(site, f"ground_{int(site.extent)}_{i}_{j}", (i, j), site.rule["ring_resolution"], site.rule["skirt"])


def points(name=LAND):
    obj = bpy.data.objects[name]
    return numpy.array([list(obj.matrix_world @ vertex.co) for vertex in obj.data.vertices])


def ground_at(heights, x, y):
    return float(heights[numpy.argmin(numpy.hypot(heights[:, 0] - x, heights[:, 1] - y)), 2])


def object_points(names, stride=25):
    found = []
    for name in names:
        obj = bpy.data.objects[name]
        local = numpy.zeros(len(obj.data.vertices) * 3)
        obj.data.vertices.foreach_get("co", local)
        matrix = numpy.array(obj.matrix_world)
        found.append(local.reshape(-1, 3)[::stride] @ matrix[:3, :3].T + matrix[:3, 3])
    return numpy.concatenate(found)


def scene_tiles(site):
    made = set(site.tiles)
    return [obj.name for obj in bpy.data.objects if obj.name in made]
