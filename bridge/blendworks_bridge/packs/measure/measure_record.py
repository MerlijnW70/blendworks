import json
import os

import numpy

from ...core.errors import bad_args
from .measure_photo import read_photo, save_overlay

FORMAT = "blendworks-measure-1"
RECORD_EXTENSIONS = (".json",)
ROLES = ("front", "side")


def record_stem(image, kind):
    return f"measure/{os.path.splitext(os.path.basename(image))[0]}_{kind}"


def saved_view(workspace, stem, role, view, facing):
    straight, frame = view["straight"], view["frame"]
    mask = numpy.repeat(straight["mask"][:, :, None].astype(float), 3, axis=2)
    grey = numpy.repeat(straight["grey"][:, :, None], 3, axis=2)
    entry = {"role": role, "mask": save_overlay(workspace, f"{stem}_{role}_mask.png", mask), "photo": save_overlay(workspace, f"{stem}_{role}_photo.png", grey),
             "scale_m_per_px": view["scale"], "origin_px": [frame["centre"], frame["bottom"]], "height_m": view["height_m"]}
    if role == "side":
        entry["facing"] = facing
    return entry


def write_record(workspace, image, kind, result, measured, facing, path=None):
    if path is not None and not path.lower().endswith(".json"):
        raise bad_args(f"record must be a .json path, got {path}")
    stem = path[:-5] if path else record_stem(image, kind)
    views = []
    if kind == "outline":
        views = [saved_view(workspace, stem, role, view, facing) for role, view in zip(ROLES, measured)]
    path = workspace.output(f"{stem}.json", RECORD_EXTENSIONS)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"format": FORMAT, "kind": kind, "result": result, "views": views}, handle)
    return workspace.relative(path)


def read_record(workspace, path):
    resolved = workspace.existing(path, RECORD_EXTENSIONS)
    try:
        with open(resolved, encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError) as error:
        raise bad_args(f"{path} is not a readable measurement record: {error}") from error
    if not isinstance(record, dict) or record.get("format") != FORMAT:
        raise bad_args(f"{path} is not a measurement record; give the record path that measure_part returned")
    return record


def record_view(workspace, record, role, path):
    for view in record["views"]:
        if view["role"] == role:
            mask = read_photo(workspace, view["mask"])[:, :, 0] > 0.5
            grey = read_photo(workspace, view["photo"])[:, :, 0]
            return view, mask, grey
    kinds = "an outline measured with a side photograph" if role == "side" else "an outline"
    raise bad_args(f"{path} holds no {role} view; measure the object as {kinds} (kind outline)")


DIMENSIONS_OF = {"turned": ("length", "diameter"), "bent": ("length", "section"), "sawn": ("length", "width", "height"), "outline": ("height", "width", "depth")}
GIVEN_AS = {"outline": {"length": "height", "diameter": "width"}, "bent": {"diameter": "section", "width": "length", "height": "length"}}


def dimension_sources(kind, known, image, side):
    given = GIVEN_AS.get(kind, {}).get(known["dimension"], known["dimension"])
    out = {}
    for dimension in DIMENSIONS_OF[kind]:
        if dimension == given:
            out[dimension] = {"from": "given", "metres": known["metres"], "source": known["source"]}
        elif dimension == "depth" and side is None:
            out[dimension] = {"from": "assumed", "value": "equal to the width at each height (round sections)", "range_m": None,
                              "reason": "no side photograph; measure with side to read the depth, or assume it with a range in the CAD code"}
        elif dimension == "depth":
            scaled = "its own known size" if side.get("known") else "the front view's height"
            out[dimension] = {"from": "measured", "view": "side", "image": side["image"], "scaled_by": scaled}
        else:
            out[dimension] = {"from": "measured", "view": "front", "image": image}
    return out
