import json
import os
import sys

import bpy
import numpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import look_metrics

SHEET_HEIGHT = 360
GAP = 8


def loaded(path, width=None, height=None):
    image = bpy.data.images.load(os.path.abspath(path), check_existing=False)
    try:
        source_width, source_height = image.size
        if width is None:
            width = int(round(source_width * height / source_height))
        if height is None:
            height = int(round(source_height * width / source_width))
        image.scale(width, height)
        pixels = numpy.empty(width * height * 4, dtype=numpy.float32)
        image.pixels.foreach_get(pixels)
    finally:
        bpy.data.images.remove(image)
    return pixels.reshape(height, width, 4)[::-1, :, :3].astype(float)


def analysed(path):
    return look_metrics.measures(loaded(path, width=look_metrics.ANALYSIS_WIDTH))


def shot_report(render, references):
    measured = [dict(zip(("measures", "histogram"), analysed(path))) for path in references]
    bounds = look_metrics.derived_bounds(measured)
    values, histogram = analysed(render)
    return {"render": os.path.basename(render), "references": [os.path.basename(path) for path in references], "checks": look_metrics.judged(values, histogram, bounds, measured)}


def row(paths):
    parts = []
    for path in paths:
        parts.extend([loaded(path, height=SHEET_HEIGHT), numpy.ones((SHEET_HEIGHT, GAP, 3))])
    return numpy.concatenate(parts[:-1], axis=1)


def save_sheet(rows, out_path):
    width = max(item.shape[1] for item in rows)
    padded = []
    for item in rows:
        padded.append(numpy.concatenate([item, numpy.ones((SHEET_HEIGHT, width - item.shape[1], 3))], axis=1))
        padded.append(numpy.ones((GAP, width, 3)))
    canvas = numpy.concatenate(padded[:-1], axis=0)
    height = canvas.shape[0]
    image = bpy.data.images.new("chair_sheet", width, height, alpha=False)
    image.pixels.foreach_set(numpy.concatenate([canvas[::-1], numpy.ones((height, width, 1))], axis=2).astype(numpy.float32).ravel())
    image.filepath_raw = os.path.abspath(out_path)
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)


def main(argv):
    plan_path, out_dir = argv
    with open(plan_path, encoding="utf-8") as handle:
        plan = json.load(handle)
    folder = os.path.dirname(os.path.abspath(plan_path))
    os.makedirs(out_dir, exist_ok=True)
    report, rows = {}, []
    for shot in plan["shots"]:
        references = [os.path.join(folder, name) for name in shot["references"]]
        report[shot["name"]] = shot_report(shot["render"], references)
        rows.append(row([shot["render"], *references]))
    save_sheet(rows, os.path.join(out_dir, "sheet.png"))
    with open(os.path.join(out_dir, "metrics.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=1)
    return report


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])
