import re

import cadquery as cq
import numpy

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,47}$")
WELD_DIGITS = 7
FINISH_INTENT_CHARACTERS = 200


def called(model, name, kind, error, required):
    function = getattr(model, name, None)
    if function is None:
        if required:
            raise error(f"the model defines no {name}(); it must return {kind}")
        return kind()
    if not callable(function):
        raise error(f"{name} must be a function returning {kind.__name__}")
    value = function()
    if not isinstance(value, kind):
        raise error(f"{name}() returned {type(value).__name__}, not {kind.__name__}")
    return value


def solid_of(name, value, error):
    if isinstance(value, cq.Workplane):
        shapes = [item for item in value.vals() if isinstance(item, cq.Shape)]
        if not shapes:
            raise error(f"part {name} is a Workplane without a solid; end its chain with a solid (extrude, revolve, box)")
        value = shapes[0] if len(shapes) == 1 else cq.Compound.makeCompound(shapes)
    if not isinstance(value, cq.Shape):
        raise error(f"part {name} is a {type(value).__name__}, not a cadquery Workplane or Shape")
    if not value.Solids():
        raise error(f"part {name} has no solid (a face, wire or sketch is not a part); extrude or thicken it")
    return value


def checked_parts(raw, error):
    if not raw:
        raise error("parts() returned no parts")
    parts = {}
    for name, value in raw.items():
        if not isinstance(name, str) or not NAME.match(name):
            raise error(f"part name {name!r} must be 1 to 48 letters, digits, _ or -, starting with a letter or digit")
        parts[name] = solid_of(name, value, error)
    return parts


def checked_materials(raw, parts, allowed, error):
    unknown = sorted(f"{part}: {material}" for part, material in raw.items() if material not in allowed)
    if unknown:
        raise error(f"materials outside the list: {', '.join(unknown[:8])}; use one of {', '.join(allowed)}")
    strangers = sorted(set(raw) - set(parts))
    if strangers:
        raise error(f"materials() names parts that parts() does not make: {', '.join(strangers[:8])}")
    missing = sorted(set(parts) - set(raw))
    if missing:
        raise error(f"parts without a material: {', '.join(missing[:8])}; give every part one in materials()")
    return dict(raw)


def checked_connections(raw, parts, kinds, error):
    found = []
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict) or not {"a", "b", "kind"} <= set(entry):
            raise error(f"connection {index} must be a dict with a, b and kind")
        a, b, kind = entry["a"], entry["b"], entry["kind"]
        if kind not in kinds:
            raise error(f"connection {index} ({a}, {b}) has kind {kind!r}; use one of {', '.join(kinds)}")
        for name in (a, b):
            if name not in parts:
                raise error(f"connection {index} names {name!r}, which parts() does not make")
        if a == b:
            raise error(f"connection {index} joins {a} to itself")
        found.append({"a": a, "b": b, "kind": kind})
    return found


def checked_colors(raw, parts, error):
    colors = {}
    for name, value in raw.items():
        if name not in parts:
            raise error(f"colors() names {name!r}, which parts() does not make")
        if not isinstance(value, (list, tuple)) or len(value) != 3 or not all(isinstance(item, (int, float)) and 0.0 <= item <= 1.0 for item in value):
            raise error(f"colors() gives {name} {value!r}; give linear RGB as three numbers from 0 to 1")
        colors[name] = [float(item) for item in value]
    return colors


def checked_finishes(raw, parts, kinds, error):
    finishes = {}
    for name, value in raw.items():
        if name not in parts:
            raise error(f"finishes() names {name!r}, which parts() does not make")
        if not isinstance(value, dict) or value.get("kind") not in kinds:
            raise error(f"finishes() gives {name} {value!r}; give {{'kind': one of {', '.join(kinds)}, 'intent': what it becomes}}")
        intent = value.get("intent")
        if not isinstance(intent, str) or not intent.strip() or len(intent) > FINISH_INTENT_CHARACTERS:
            raise error(f"finishes() gives {name} no intent; say in 1 to {FINISH_INTENT_CHARACTERS} characters what it becomes")
        strangers = sorted(set(value) - {"kind", "intent"})
        if strangers:
            raise error(f"finishes() gives {name} unknown keys {', '.join(strangers)}; use kind and intent")
        finishes[name] = {"kind": value["kind"], "intent": intent.strip()}
    return finishes


def contract(model, request, error):
    parts = checked_parts(called(model, "parts", dict, error, True), error)
    materials = checked_materials(called(model, "materials", dict, error, True), parts, request["materials"], error)
    connections = checked_connections(called(model, "connections", list, error, False), parts, request["kinds"], error)
    colors = checked_colors(called(model, "colors", dict, error, False), parts, error)
    finishes = checked_finishes(called(model, "finishes", dict, error, False), parts, request.get("finishes", ()), error)
    return parts, connections, materials, colors, finishes


def welded(vertices, triangles):
    if len(vertices) == 0:
        return vertices, triangles
    keys = numpy.round(vertices, WELD_DIGITS)
    unique, inverse = numpy.unique(keys, axis=0, return_inverse=True)
    triangles = inverse.reshape(-1)[triangles]
    keep = (triangles[:, 0] != triangles[:, 1]) & (triangles[:, 1] != triangles[:, 2]) & (triangles[:, 0] != triangles[:, 2])
    return unique, triangles[keep]


def mesh_of(shape, linear, angular):
    points, faces = shape.tessellate(linear, angular)
    vertices = numpy.array([(point.x, point.y, point.z) for point in points], dtype=numpy.float64).reshape(-1, 3)
    triangles = numpy.array(faces, dtype=numpy.int64).reshape(-1, 3)
    vertices, triangles = welded(vertices, triangles)
    return vertices, triangles.astype(numpy.int32)


def record(name, shape, material, valid, vertices, triangles):
    box = shape.BoundingBox()
    centre = shape.Center()
    return {"name": name, "material": material, "valid": valid, "volume": float(shape.Volume()), "centre": [centre.x, centre.y, centre.z],
            "box": [box.xmin, box.ymin, box.zmin, box.xmax, box.ymax, box.zmax], "solids": len(shape.Solids()),
            "vertices": int(len(vertices)), "triangles": int(len(triangles))}


def measured(parts, materials, request):
    records, arrays = [], {}
    for index, (name, shape) in enumerate(parts.items()):
        valid = bool(shape.isValid())
        diagonal = shape.BoundingBox().DiagonalLength
        linear = min(request["linear_tolerance"], max(diagonal * request["relative_tolerance"], request["finest_tolerance"]))
        vertices, triangles = mesh_of(shape, linear, request["angular_tolerance"])
        arrays[f"v{index}"] = vertices
        arrays[f"t{index}"] = triangles
        records.append(record(name, shape, materials[name], valid, vertices, triangles))
    return records, arrays


def save_meshes(path, arrays):
    with open(path, "wb") as handle:
        numpy.savez(handle, **arrays)


def save_step(parts, path):
    assembly = cq.Assembly(name="model")
    for name, shape in parts.items():
        assembly.add(shape, name=name)
    assembly.export(path, "STEP")
