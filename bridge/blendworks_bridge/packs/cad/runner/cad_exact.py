import os

import cadquery as cq

SOLIDS_FOLDER = "solids"


def solid_path(out, index):
    return os.path.join(out, SOLIDS_FOLDER, f"{index}.brep")


def save_solids(parts, out):
    os.makedirs(os.path.join(out, SOLIDS_FOLDER), exist_ok=True)
    for index, shape in enumerate(parts.values()):
        shape.exportBrep(solid_path(out, index))


def common_volumes(out, pairs):
    loaded = {}

    def solid(index):
        if index not in loaded:
            loaded[index] = cq.Shape.importBrep(solid_path(out, index))
        return loaded[index]

    return [float(solid(a).intersect(solid(b)).Volume()) for a, b in pairs]


def exact(request):
    return {"ok": True, "volumes": common_volumes(request["out"], request["pairs"])}
