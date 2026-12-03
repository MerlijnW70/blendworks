import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Vector

from ...core.errors import bad_args
from ..render import camera_device
from ..render.camera_lens import Lens

CAMERA_NAME = "dataset_camera"
SENSOR_MM = 36.0
CV_FROM_BLENDER = np.diag([1.0, -1.0, -1.0])
ELEVATIONS = {"orbit": (10.0, 40.0), "hemisphere": (5.0, 85.0)}
FRAME_MARGIN = 1.08
CLIP_SHARE = 0.01
FAR_CLIP = 2000.0
FRAMING_STEPS = 40


def subject_sphere(carriers):
    corners = []
    for carrier in carriers:
        low, high = carrier.shape.bounds()
        box = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])
        corners.append(carrier.world(box))
    if not corners:
        raise bad_args("nothing to label: no visible geometry among the chosen objects")
    points = np.concatenate(corners)
    low, high = points.min(axis=0), points.max(axis=0)
    centre = 0.5 * (low + high)
    box = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])
    return centre, float(np.linalg.norm(points - centre, axis=1).max()) or 0.1, box


def intrinsics(camera_data, width, height):
    if camera_data.type != "PERSP":
        raise bad_args(f"camera {camera_data.name} is {camera_data.type.lower()}; labels need a perspective camera")
    fit = camera_data.sensor_fit
    horizontal = fit == "HORIZONTAL" or (fit == "AUTO" and width >= height)
    sensor = camera_data.sensor_width if fit in ("AUTO", "HORIZONTAL") else camera_data.sensor_height
    focal = camera_data.lens / sensor * (width if horizontal else height)
    larger = max(width, height)
    cx = width / 2.0 - camera_data.shift_x * larger
    cy = height / 2.0 + camera_data.shift_y * larger
    return np.array([[focal, 0.0, cx], [0.0, focal, cy], [0.0, 0.0, 1.0]])


def extrinsics(camera):
    matrix = np.array(camera.matrix_world.normalized(), dtype=np.float64)
    rotation = matrix[:3, :3] @ CV_FROM_BLENDER
    centre = matrix[:3, 3]
    world_to_camera = np.eye(4)
    world_to_camera[:3, :3] = rotation.T
    world_to_camera[:3, 3] = -rotation.T @ centre
    return matrix, world_to_camera


class View:
    def __init__(self, camera, width, height):
        self.camera_name = camera.name
        self.K = intrinsics(camera.data, width, height)
        self.camera_to_world, self.world_to_camera = extrinsics(camera)
        self.width, self.height = width, height
        self.lens = float(camera.data.lens)
        self.sensor = [float(camera.data.sensor_width), float(camera.data.sensor_height)]
        self.clip = [float(camera.data.clip_start), float(camera.data.clip_end)]

    @property
    def centre(self):
        return self.camera_to_world[:3, 3]

    def to_camera(self, points):
        return points @ self.world_to_camera[:3, :3].T + self.world_to_camera[:3, 3]

    def project(self, points):
        local = self.to_camera(points)
        z = local[:, 2]
        safe = np.where(np.abs(z) > 1e-12, z, 1e-12)
        pixels = np.stack([self.K[0, 0] * local[:, 0] / safe + self.K[0, 2], self.K[1, 1] * local[:, 1] / safe + self.K[1, 2]], axis=1)
        return pixels, z

    def hit_points(self, depth, rows, columns):
        x = (columns + 0.5 - self.K[0, 2]) / self.K[0, 0]
        y = (rows + 0.5 - self.K[1, 2]) / self.K[1, 1]
        local = np.stack([x, y, np.ones_like(x)], axis=1) * depth[:, None]
        rotation = self.world_to_camera[:3, :3].T
        return local @ rotation.T + self.centre

    def report(self):
        return {"camera": self.camera_name, "width": self.width, "height": self.height, "K": self.K.round(6).tolist(), "focal_mm": round(self.lens, 6),
                "sensor_mm": self.sensor, "clip": self.clip, "camera_to_world": self.camera_to_world.round(9).tolist(),
                "world_to_camera_opencv": self.world_to_camera.round(9).tolist()}


def look_matrix(eye, target):
    forward = Vector(target) - Vector(eye)
    rotation = forward.to_track_quat("-Z", "Y").to_matrix().to_4x4()
    return Matrix.Translation(Vector(eye)) @ rotation


def half_field(focal, width, height):
    narrow = min(width, height) / max(width, height)
    return math.atan(SENSOR_MM * narrow / (2.0 * focal))


def placement(rng, mode, index, count, elevation):
    azimuth = math.radians(360.0 * (index + rng.random()) / count)
    low, high = elevation
    if mode == "hemisphere":
        sine = rng.uniform(math.sin(math.radians(low)), math.sin(math.radians(high)))
        tilt = math.asin(sine)
    else:
        tilt = math.radians(rng.uniform(low, high))
    return np.array([math.cos(tilt) * math.cos(azimuth), math.cos(tilt) * math.sin(azimuth), math.sin(tilt)])


def fits(box, eye, centre, focal, width, height):
    matrix = np.array(look_matrix(eye, centre), dtype=np.float64)
    local = (box - matrix[:3, 3]) @ matrix[:3, :3]
    depth = -local[:, 2]
    if (depth <= 0.0).any():
        return False
    scale = focal / SENSOR_MM * max(width, height)
    x = scale * local[:, 0] / depth
    y = scale * local[:, 1] / depth
    return bool((np.abs(x) <= width / (2.0 * FRAME_MARGIN)).all() and (np.abs(y) <= height / (2.0 * FRAME_MARGIN)).all())


def framing_distance(box, centre, direction, focal, width, height, radius):
    near, far = 0.0, radius * FRAME_MARGIN / math.sin(half_field(focal, width, height))
    for _ in range(FRAMING_STEPS):
        middle = 0.5 * (near + far)
        if fits(box, centre + direction * middle, centre, focal, width, height):
            far = middle
        else:
            near = middle
    return far


def sampled_poses(options, sphere, frames, seed, width, height):
    centre, radius, box = sphere
    rng = random.Random(f"dataset-cameras:{seed}")
    mode = options["mode"]
    focal_low, focal_high = options.get("focal_mm", (35.0, 60.0))
    elevation = options.get("elevation", ELEVATIONS[mode])
    poses = []
    for index in range(frames):
        focal = rng.uniform(focal_low, focal_high)
        direction = placement(rng, mode, index, frames, elevation)
        fit = framing_distance(box, centre, direction, focal, width, height, radius)
        wanted = options.get("distance")
        distance = max(fit, rng.uniform(*wanted)) if wanted else fit * rng.uniform(1.0, 1.25)
        eye = centre + direction * distance
        poses.append({"focal": focal, "matrix": look_matrix(eye, centre), "distance": distance, "fit": fit})
    return poses


class DatasetCamera:
    def __init__(self, scene):
        self.scene = scene
        self.object = None
        self.previous = None

    def __enter__(self):
        if bpy.data.objects.get(CAMERA_NAME) is not None:
            raise bad_args(f"an object is already named {CAMERA_NAME}; rename it first")
        data = bpy.data.cameras.new(CAMERA_NAME)
        data.sensor_fit = "AUTO"
        data.sensor_width = SENSOR_MM
        self.object = bpy.data.objects.new(CAMERA_NAME, data)
        self.scene.collection.objects.link(self.object)
        self.previous = self.scene.camera
        return self

    def pose(self, pose, radius):
        self.object.matrix_world = pose["matrix"]
        self.object.data.lens = pose["focal"]
        self.object.data.clip_start = max(1e-4, (pose["distance"] - radius) * CLIP_SHARE)
        self.object.data.clip_end = max(pose["distance"] + 4.0 * radius, FAR_CLIP)
        return self.object

    def __exit__(self, kind, error, trace):
        self.scene.camera = self.previous
        data = self.object.data
        bpy.data.objects.remove(self.object, do_unlink=True)
        bpy.data.cameras.remove(data)
        return False


def given_cameras(scene, names):
    cameras = []
    for name in names:
        camera = scene.objects.get(name)
        if camera is None or camera.type != "CAMERA":
            raise bad_args(f"{name} is not a camera in the scene")
        intrinsics(camera.data, 2, 2)
        if Lens(camera_device.read(camera), 2, 2).terms is not None:
            raise bad_args(f"camera {name} distorts its image through a lens profile; labels need a pinhole camera, so turn its distortion off")
        cameras.append(camera)
    return cameras
