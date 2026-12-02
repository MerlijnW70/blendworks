"""Calibration of the cover's far colour by a probe: a small plot of the same ground with the same populations at full
density, lit by the scene's sun and sky, is rendered from the elevation and heading at which the camera sees the cover
thin out, once with its elements and once bare with the far layer full on. The far colour is scaled by the ratio of the
two mean colours until they agree, so the far ground looks as bright and as green as the cover under this light, the
shading inside the cover (its self-shadow and the sky it hides) included. Nothing in the scene changes but the far
colour; the probe lives in a scene of its own and is removed after."""
import math
import os
import shutil
import tempfile

import bpy
import numpy
from mathutils import Vector

from ..render import exr_read
from .cover_contact import write_contact
from ..modelling.instance_nodes import points_object
from .cover_plan import plan_cover
from .meadow_fields import PREFIX as FIELD_PREFIX, PRESENCE as FIELD_PRESENCE
from .meadow_rules import SiteFields
from .cover_sampling import View, surface_tree
from ...core.mesh_points import write_point_attribute
from ..modelling.scatter_surface import read_surface

PLOT_WIDTH = 2.0
LEAST_PLOT_LENGTH = 6.0
PLOT_CELL = 0.125
ENTRY_MARGIN = 1.5
FRAME = 0.25
PIXELS = 48
SAMPLES = 16
ROUNDS = 4
SETTLED = 0.02
GAIN_RANGE = (0.2, 5.0)
SCALE_RANGE = (0.04, 25.0)
PROBE_BUDGET = 2_000_000
CAMERA_DISTANCE = 20.0
LUMINANCE = numpy.array([0.2126, 0.7152, 0.0722])
BOUNCES = ("max_bounces", "diffuse_bounces", "glossy_bounces", "transmission_bounces", "transparent_max_bounces")
DROPPED_MASKS = ("distance", "attribute", "height_range", "noise")


class ProbeContext:
    def __init__(self, scene):
        self.scene = scene
        self.view_layer = scene.view_layers[0]


def probe_population(population):
    kept = {key: value for key, value in population.items() if key not in DROPPED_MASKS}
    return dict(kept, liquid="ignore")


def plot_length(direction, tallest):
    """Length of the plot along the view: long enough that every ray reaching the ground in its middle came down through
    the top of the cover inside the plot, never through its cut side, which would show the cover's dark inside."""
    rise = max(float(direction[2]), 1e-3) / max(float(numpy.linalg.norm(direction[:2])), 1e-3)
    return max(LEAST_PLOT_LENGTH, 2.0 * ENTRY_MARGIN * tallest / rise)


def plot_mesh(name, direction, length):
    """A strip of ground PLOT_WIDTH wide and length long, its length along the view's heading."""
    along = numpy.linspace(-length / 2.0, length / 2.0, max(2, int(math.ceil(length / PLOT_CELL))) + 1)
    across = numpy.linspace(-PLOT_WIDTH / 2.0, PLOT_WIDTH / 2.0, max(2, int(math.ceil(PLOT_WIDTH / PLOT_CELL))) + 1)
    heading = numpy.array([direction[0], direction[1]]) / max(float(numpy.linalg.norm(direction[:2])), 1e-9)
    side = numpy.array([-heading[1], heading[0]])
    a, b = numpy.meshgrid(along, across, indexing="ij")
    flat = a.ravel()[:, None] * heading + b.ravel()[:, None] * side
    points = numpy.column_stack([flat, numpy.zeros(len(flat))])
    row = len(across)
    faces = [(i * row + j, (i + 1) * row + j, (i + 1) * row + j + 1, i * row + j + 1) for i in range(len(along) - 1) for j in range(row - 1)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points.tolist(), [], faces)
    mesh.update()
    return mesh


def tallest_element(populations, elements):
    heights = [max((obj.dimensions.z for obj in elements[population["name"]][0].all_objects), default=0.0) * population["scale_range"][1]
               for population in populations if population["name"] in elements]
    return max(heights, default=0.0)


class Probe:
    def __init__(self, target, direction, scene, tallest):
        self.scene = bpy.data.scenes.new("blendworks_far_probe")
        self.scene.world = scene.world
        for obj in scene.objects:
            if obj.type == "LIGHT" and obj.data.type == "SUN" and not obj.hide_render:
                self.scene.collection.objects.link(obj)
        self.plane = bpy.data.objects.new("blendworks_far_probe_ground", plot_mesh("blendworks_far_probe_ground", direction, plot_length(direction, tallest)))
        self.scene.collection.objects.link(self.plane)
        for material in target.data.materials:
            self.plane.data.materials.append(material)
        self.camera = self.make_camera(direction)
        self.made = []
        self.folder = tempfile.mkdtemp(prefix="blendworks-far-probe-")
        self.settings(scene)

    def make_camera(self, direction):
        data = bpy.data.cameras.new("blendworks_far_probe")
        data.type = "ORTHO"
        data.ortho_scale = FRAME
        data.clip_end = 2.0 * CAMERA_DISTANCE
        camera = bpy.data.objects.new("blendworks_far_probe_camera", data)
        self.scene.collection.objects.link(camera)
        camera.location = Vector(tuple(float(v) * CAMERA_DISTANCE for v in direction))
        camera.rotation_euler = Vector(tuple(-float(v) for v in direction)).to_track_quat("-Z", "Y").to_euler()
        self.scene.camera = camera
        return camera

    def settings(self, main):
        scene = self.scene
        for name in BOUNCES:
            setattr(scene.cycles, name, getattr(main.cycles, name))
        scene.render.engine = "CYCLES"
        scene.render.resolution_x = PIXELS
        scene.render.resolution_y = PIXELS
        scene.render.resolution_percentage = 100
        scene.render.film_transparent = False
        scene.render.image_settings.file_format = "OPEN_EXR"
        scene.render.image_settings.color_depth = "32"
        scene.cycles.device = "CPU"
        scene.cycles.samples = SAMPLES
        scene.cycles.seed = 0
        scene.cycles.use_denoising = False
        scene.cycles.use_adaptive_sampling = False

    def cover(self, populations, elements, contact_attribute, seed, fields=None, drift_masks=None):
        """The populations on the plot at full density, and the contact they leave on its ground."""
        depsgraph = self.scene.view_layers[0].depsgraph
        surface = read_surface(self.plane, depsgraph)
        chosen = [probe_population(population) for population in populations if population["liquid"] != "shore"]
        site = None if fields is None else SiteFields(fields, len(surface.areas), drift_masks)
        if fields is not None:
            self.ground_fields(fields)
        context = {"liquid": None, "depsgraph": depsgraph, "obstacles": {}, "attributes": {}, "cameras": [], "view_only": False,
                   "view_margin": 0.0, "scene": self.scene, "edges": None, "drifts": site, "fields": site}
        sets = {population["name"]: elements[population["name"]][1] for population in chosen}
        placed, _, _, _ = plan_cover(surface, surface_tree(surface), chosen, View(None, 1.0, None), PROBE_BUDGET, seed, context, sets)
        probe = ProbeContext(self.scene)
        for population, item in zip(chosen, placed):
            if len(item):
                name = f"blendworks_far_probe_{population['name']}"
                self.made.append(points_object(probe, name, item, elements[population["name"]][0], None, False, True))
        write_contact(self.plane, surface, placed, contact_attribute, len(self.plane.data.vertices))

    def ground_fields(self, means):
        count = len(self.plane.data.vertices)
        for name, value in means.items():
            write_point_attribute(self.plane.data, FIELD_PREFIX + name, numpy.full(count, value))
        write_point_attribute(self.plane.data, FIELD_PRESENCE, numpy.ones(count))

    def show_cover(self, visible):
        for obj in self.made:
            obj.hide_render = not visible

    def frame(self, name, attribute, near):
        write_point_attribute(self.plane.data, attribute, numpy.full(len(self.plane.data.vertices), near))
        self.plane.data.update()
        path = os.path.join(self.folder, name + ".exr")
        self.scene.render.filepath = path
        bpy.ops.render.render(write_still=True, scene=self.scene.name)
        pixels = exr_read.read_exr(path).stack("", "RGB")
        return numpy.asarray(pixels, dtype=numpy.float64).reshape(-1, 3).mean(axis=0)

    def remove(self):
        for obj in self.made + [self.plane, self.camera]:
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if isinstance(data, bpy.types.Mesh) and data.users == 0:
                bpy.data.meshes.remove(data)
            elif isinstance(data, bpy.types.Camera) and data.users == 0:
                bpy.data.cameras.remove(data)
        bpy.data.scenes.remove(self.scene)
        shutil.rmtree(self.folder, ignore_errors=True)


def calibrate(scene, target, direction, cover, attribute, set_scale):
    """Scale the far layer (set_scale writes the scale into it) until the bare plot renders like the covered one. cover
    is (populations, elements, contact attribute, seed, mean fields, drift masks). Returns (scale, report)."""
    probe = Probe(target, direction, scene, tallest_element(cover[0], cover[1]))
    scale = numpy.ones(3)
    try:
        probe.cover(*cover)
        covered = probe.frame("covered", attribute, 1.0)
        probe.show_cover(False)
        bare = before = probe.frame("bare", attribute, 0.0)
        for _ in range(ROUNDS):
            scale = numpy.clip(scale * numpy.clip(covered / numpy.maximum(bare, 1e-9), *GAIN_RANGE), *SCALE_RANGE)
            set_scale(scale)
            bare = probe.frame("bare", attribute, 0.0)
            if abs(float(bare @ LUMINANCE) / max(float(covered @ LUMINANCE), 1e-9) - 1.0) < SETTLED:
                break
    finally:
        probe.remove()
    light = max(float(covered @ LUMINANCE), 1e-9)
    return scale, {"direction": [round(float(v), 4) for v in direction], "scale": [round(float(v), 4) for v in scale],
                   "step_before": round(abs(float(before @ LUMINANCE) / light - 1.0), 4),
                   "step_after": round(abs(float(bare @ LUMINANCE) / light - 1.0), 4)}
