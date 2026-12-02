import json
import os
import sys

import bpy
import numpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import look_metrics

SHEET_HEIGHT = 300
GAP = 6
CAMERAS = ("eye", "knee", "close")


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


def sparse(histogram):
    flat = histogram.ravel()
    found = numpy.nonzero(flat > 0.0)[0]
    return [[int(index), round(float(flat[index]), 6)] for index in found]


def dense(entries):
    flat = numpy.zeros((len(look_metrics.L_BINS) - 1) * (len(look_metrics.AB_BINS) - 1) ** 2)
    for index, value in entries:
        flat[index] = value
    return flat


def derive(sources_path, out_path):
    folder = os.path.dirname(os.path.abspath(sources_path))
    with open(sources_path, encoding="utf-8") as handle:
        sources = json.load(handle)
    references = []
    for source in sources:
        values, histogram = analysed(os.path.join(folder, source["file"]))
        references.append({"camera": source["camera"], "measures": values, "histogram": histogram})
    bounds = look_metrics.derived_bounds(references)
    bounds["references"] = [{"file": source["file"], "camera": source["camera"], "page_url": source["page_url"], "author": source["author"],
                             "licence": source["licence"], "measures": reference["measures"], "histogram": sparse(reference["histogram"])}
                            for source, reference in zip(sources, references)]
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(bounds, handle, indent=1)
        handle.write("\n")
    return bounds


def judge(bounds, renders):
    references = [dict(reference, histogram=dense(reference["histogram"])) for reference in bounds["references"]]
    report = {}
    for camera, path in renders.items():
        values, histogram = analysed(path)
        report[camera] = look_metrics.judged(values, histogram, bounds, references)
    return report


def row_of(paths):
    tiles = [loaded(path, height=SHEET_HEIGHT) for path in paths]
    parts = []
    for tile in tiles:
        parts.extend([tile, numpy.ones((SHEET_HEIGHT, GAP, 3))])
    return numpy.concatenate(parts[:-1], axis=1)


def sheet(rows, out_path):
    width = max(row.shape[1] for row in rows)
    padded = []
    for row in rows:
        padded.append(numpy.concatenate([row, numpy.ones((SHEET_HEIGHT, width - row.shape[1], 3))], axis=1))
        padded.append(numpy.ones((GAP, width, 3)))
    canvas = numpy.concatenate(padded[:-1], axis=0)
    height = canvas.shape[0]
    image = bpy.data.images.new("look_sheet", width, height, alpha=False)
    rgba = numpy.concatenate([canvas[::-1], numpy.ones((height, width, 1))], axis=2).astype(numpy.float32)
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = os.path.abspath(out_path)
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)


def compare(bounds_path, out_dir, renders, references_dir):
    with open(bounds_path, encoding="utf-8") as handle:
        bounds = json.load(handle)
    os.makedirs(out_dir, exist_ok=True)
    report = judge(bounds, renders)
    with open(os.path.join(out_dir, "metrics.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=1)
    if references_dir:
        rows = []
        for camera in [camera for camera in CAMERAS if camera in renders]:
            chosen = [os.path.join(references_dir, reference["file"]) for reference in bounds["references"] if reference["camera"] == camera]
            rows.append(row_of([renders[camera]] + [path for path in chosen if os.path.exists(path)]))
        sheet(rows, os.path.join(out_dir, "sheet.png"))
    for camera, checks in report.items():
        failed = [name for name, check in checks.items() if not check["ok"]]
        print(f"look {camera}: " + ", ".join(f"{name} {check['value']} {'ok' if check['ok'] else 'out of ' + str(check['bound'])}" for name, check in checks.items()))
        print(f"look {camera}: {'within bounds' if not failed else 'outside bounds: ' + ', '.join(failed)}")
    return report


def main(argv):
    if argv and argv[0] == "derive":
        derive(argv[1], argv[2])
        return
    if argv and argv[0] == "compare":
        bounds_path, out_dir = argv[1], argv[2]
        references_dir = None
        renders = {}
        for item in argv[3:]:
            key, value = item.split("=", 1)
            if key == "refs":
                references_dir = value
            else:
                renders[key] = value
        compare(bounds_path, out_dir, renders, references_dir)
        return
    raise SystemExit("usage: look.py -- derive <sources.json> <bounds.json> | compare <bounds.json> <out dir> <camera>=<render.png>... [refs=<folder>]")


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
