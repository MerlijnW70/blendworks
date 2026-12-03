import json
import os

import bpy
import numpy
from mathutils import Vector

from blendworks_bridge.packs.dataset.dataset_files import decoded, read_png

SMALL = dict(width=96, height=72, samples=4, time_limit=10.0, device="cpu")
RAY_STEP = 3
DEPTH_TOLERANCE = 1e-3
SURFACE_TOLERANCE = 0.002
BOX_SLACK = 1.5
COCO_KEYS = {"info", "images", "annotations", "categories"}
ANNOTATION_KEYS = {"id", "image_id", "category_id", "segmentation", "area", "bbox", "iscrowd"}


class Dataset:
    def __init__(self, bridge, folder):
        self.workspace = bridge.workspace
        self.root = os.path.join(bridge.workspace, folder)
        with open(os.path.join(self.root, "manifest.json"), encoding="utf-8") as handle:
            self.manifest = json.load(handle)
        self.coco = {level: self.load(f"coco_{level}.json") for level in ("objects", "parts")}

    def load(self, name):
        with open(os.path.join(self.root, name), encoding="utf-8") as handle:
            return json.load(handle)

    def path(self, relative):
        return os.path.join(self.workspace, relative)

    def masks(self, frame):
        files = frame["files"]
        return {key: read_png(self.path(files[key])).astype(numpy.int64) for key in ("instances", "classes", "parts")}

    def depth(self, frame):
        return numpy.load(self.path(frame["files"]["depth"]))

    def part(self, part_id):
        return self.manifest["parts"][part_id - 1]

    def object(self, object_id):
        return self.manifest["objects"][object_id - 1]

    def part_names(self, frame):
        return {self.part(item["id"])["name"] for item in frame["parts"]}

    def classes(self, level):
        return {item["name"] for item in self.manifest["classes"][level]}


def box_of(mask):
    rows = numpy.flatnonzero(mask.any(axis=1))
    columns = numpy.flatnonzero(mask.any(axis=0))
    return [int(columns[0]), int(rows[0]), int(columns[-1]) + 1, int(rows[-1]) + 1]


def camera_rays(frame, rows, columns):
    camera = frame["camera"]
    K = numpy.array(camera["K"])
    world_to_camera = numpy.array(camera["world_to_camera_opencv"])
    rotation = world_to_camera[:3, :3].T
    centre = -rotation @ world_to_camera[:3, 3]
    local = numpy.stack([(columns + 0.5 - K[0, 2]) / K[0, 0], (rows + 0.5 - K[1, 2]) / K[1, 1], numpy.ones(len(rows))], axis=1)
    return centre, local @ rotation.T


def check_boxes_and_rles(dataset, frame, masks):
    for level, key in (("objects", "instances"), ("parts", "parts")):
        for item in frame[level]:
            mask = masks[key] == item["id"]
            assert mask.sum() == item["pixels"] > 0, (level, item["id"])
            assert box_of(mask) == item["box"], (level, item["id"], box_of(mask), item["box"])
        ids = {item["id"] for item in frame[level]}
        assert ids == set(numpy.unique(masks[key]).tolist()) - {0}, (level, ids)
    image_id = dataset.manifest["frames"].index(frame) + 1
    for level, key in (("objects", "instances"), ("parts", "parts")):
        for annotation in [a for a in dataset.coco[level]["annotations"] if a["image_id"] == image_id]:
            mask = masks[key] == annotation["instance_id"]
            assert numpy.array_equal(decoded(annotation["segmentation"]), mask), (level, annotation["instance_id"])
            x0, y0, x1, y1 = box_of(mask)
            assert annotation["bbox"] == [x0, y0, x1 - x0, y1 - y0] and annotation["area"] == int(mask.sum())


def check_classes(dataset, masks):
    for object_id in set(numpy.unique(masks["instances"]).tolist()) - {0}:
        where = masks["instances"] == object_id
        assert set(numpy.unique(masks["classes"][where]).tolist()) == {dataset.object(object_id)["class_id"]}
    for part_id in set(numpy.unique(masks["parts"]).tolist()) - {0}:
        where = masks["parts"] == part_id
        assert set(numpy.unique(masks["instances"][where]).tolist()) == {dataset.part(part_id)["object"]}
    assert numpy.array_equal(masks["parts"] > 0, masks["instances"] > 0)


def check_projection(frame):
    camera = frame["camera"]
    K = numpy.array(camera["K"])
    world_to_camera = numpy.array(camera["world_to_camera_opencv"])
    checked = 0
    for item in frame["objects"] + frame["parts"]:
        corners = numpy.array(item["obb"]["corners"]) @ world_to_camera[:3, :3].T + world_to_camera[:3, 3]
        if (corners[:, 2] <= 0.0).any():
            continue
        u = K[0, 0] * corners[:, 0] / corners[:, 2] + K[0, 2]
        v = K[1, 1] * corners[:, 1] / corners[:, 2] + K[1, 2]
        x0, y0, x1, y1 = item["box"]
        assert u.min() - BOX_SLACK <= x0 and x1 <= u.max() + BOX_SLACK and v.min() - BOX_SLACK <= y0 and y1 <= v.max() + BOX_SLACK, (item["id"], item["box"])
        checked += 1
    return checked


def ray_hits(frame, step=RAY_STEP):
    height, width = frame["camera"]["height"], frame["camera"]["width"]
    rows, columns = numpy.meshgrid(numpy.arange(0, height, step), numpy.arange(0, width, step), indexing="ij")
    rows, columns = rows.ravel(), columns.ravel()
    centre, directions = camera_rays(frame, rows, columns)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    hits = []
    for row, column, direction in zip(rows, columns, directions):
        length = float(numpy.linalg.norm(direction))
        found, location, _normal, _index, obj, _matrix = bpy.context.scene.ray_cast(depsgraph, Vector(centre), Vector(direction / length))
        planar = float(numpy.dot(numpy.array(location) - centre, direction / length)) / length if found else numpy.inf
        hits.append((int(row), int(column), obj.original.name if found else None, planar))
    return hits


def check_against_rays(dataset, frame, masks, labelled, depth_slack=DEPTH_TOLERANCE):
    depth = dataset.depth(frame)
    agreed = 0
    for row, column, name, planar in ray_hits(frame):
        part = int(masks["parts"][row, column])
        if name is None:
            assert part == 0 and not numpy.isfinite(depth[row, column]), (row, column)
            continue
        if name not in labelled:
            assert part == 0, (row, column, name)
            continue
        assert part > 0, ("a visible labelled surface is unlabelled", row, column, name)
        assert dataset.part(part)["name"] == name, (row, column, name, dataset.part(part)["name"])
        assert abs(depth[row, column] - planar) <= depth_slack * max(1.0, planar), (row, column, depth[row, column], planar)
        agreed += 1
    return agreed


def check_frame(dataset, frame, labelled=None):
    masks = dataset.masks(frame)
    check_boxes_and_rles(dataset, frame, masks)
    check_classes(dataset, masks)
    assert frame["unlabelled"]["pixels"] == 0, frame["unlabelled"]
    assert frame["far_pixels"] == 0, (frame["stem"], frame["far_pixels"], frame["far_examples"], sorted(((item["surface_distance"] or 0.0), dataset.part(item["id"])["name"], item["pixels"]) for item in frame["parts"])[-4:])
    for item in frame["parts"]:
        if not dataset.part(item["id"])["displaced"]:
            assert item["surface_distance"] <= SURFACE_TOLERANCE, ("a labelled pixel lies off its part's surface", dataset.part(item["id"]), item["surface_distance"])
    projected = check_projection(frame)
    agreed = check_against_rays(dataset, frame, masks, labelled) if labelled is not None else None
    for item in frame["objects"] + frame["parts"]:
        assert item["visible_fraction"] is None or 0.0 <= item["visible_fraction"] <= 1.0
    return projected, agreed


def check_coco(document):
    assert COCO_KEYS <= set(document)
    image_ids = {image["id"] for image in document["images"]}
    category_ids = {category["id"] for category in document["categories"]}
    assert len(image_ids) == len(document["images"]) and all({"id", "file_name", "width", "height"} <= set(image) for image in document["images"])
    assert all({"id", "name", "supercategory"} <= set(category) for category in document["categories"])
    ids = [annotation["id"] for annotation in document["annotations"]]
    assert len(set(ids)) == len(ids)
    for annotation in document["annotations"]:
        assert ANNOTATION_KEYS <= set(annotation)
        assert annotation["image_id"] in image_ids and annotation["category_id"] in category_ids and annotation["iscrowd"] == 0
        segmentation = annotation["segmentation"]
        assert isinstance(segmentation["counts"], str) and len(segmentation["size"]) == 2
        assert all(isinstance(value, int) for value in annotation["bbox"]) and annotation["area"] > 0


def light_scene(bridge):
    bridge.ok("add_light", type="sun", name="Sun", energy=3.0, rotation=[40.0, 10.0, 30.0])
