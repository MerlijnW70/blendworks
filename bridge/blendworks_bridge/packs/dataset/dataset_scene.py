import numpy as np

from ...core.errors import bad_args
from .dataset_shapes import GEOMETRY, material_names, shape_of, slot_material


class Carrier:
    def __init__(self, name, instancer, persistent, matrix, shape, materials, head, labelled, displaced=frozenset()):
        self.displaced = displaced
        self.name = name
        self.instancer = instancer
        self.persistent = persistent
        self.matrix = matrix
        self.inverse = np.linalg.inv(matrix) if abs(np.linalg.det(matrix[:3, :3])) > 1e-18 else None
        self.shape = shape
        self.materials = materials
        self.head = head
        self.labelled = labelled

    @property
    def own(self):
        return self.instancer is not None and self.instancer != self.name

    @property
    def object_key(self):
        if self.own:
            return f"{self.instancer}/{self.name}/" + ".".join(str(number) for number in self.persistent)
        return self.head

    def part_key(self, slot):
        return f"{self.name}/{self.instancer or ''}/" + ".".join(str(number) for number in self.persistent) + f"/{slot}"

    def material(self, slot):
        index = slot_material(slot, self.shape)
        return self.materials[index] if 0 <= index < len(self.materials) else None

    def world(self, points):
        return points @ self.matrix[:3, :3].T + self.matrix[:3, 3]

    def scale(self):
        return float(np.cbrt(abs(np.linalg.det(self.matrix[:3, :3])))) or 1.0


def top(obj):
    while obj.parent is not None:
        obj = obj.parent
    return obj


class Heads:
    def __init__(self, scene):
        self.roots = sorted({obj.name for obj in scene.objects if obj.parent is None})

    def of(self, obj):
        root = top(obj).name
        owners = [name for name in self.roots if root.startswith(name + "_")]
        return max(owners, key=len) if owners else root


def chosen_heads(scene, heads, names):
    if not names:
        return None
    missing = [name for name in names if scene.objects.get(name) is None]
    if missing:
        raise bad_args(f"no object {', '.join(missing)} in the scene")
    return {heads.of(scene.objects[name]) for name in names}


def renders(obj):
    return not obj.hide_render and obj.visible_get()


class Catalog:
    def __init__(self, carriers):
        self.carriers = carriers
        self.by_name = {}
        for index, carrier in enumerate(carriers):
            self.by_name.setdefault(carrier.name, []).append(index)

    def mark_displaced(self, names):
        for carrier in self.carriers:
            carrier.displaced = frozenset(name for name in carrier.materials if name in names)

    def labelled(self):
        return [carrier for carrier in self.carriers if carrier.labelled]


def gather(scene, depsgraph, names=None):
    heads = Heads(scene)
    selected = chosen_heads(scene, heads, names)
    shapes = {}
    carriers = []
    for instance in depsgraph.object_instances:
        evaluated = instance.object
        if evaluated.type not in GEOMETRY:
            continue
        original = evaluated.original
        if instance.is_instance:
            instancer = instance.parent.original
            if instancer.hide_render:
                continue
            head = heads.of(instancer)
            key = ("data", evaluated.data.as_pointer()) if evaluated.type == "MESH" and evaluated.data is not None else ("object", original.name)
            persistent = tuple(int(number) for number in instance.persistent_id if number != 2147483647)
            instancer_name = instancer.name
        else:
            if not renders(original):
                continue
            head = heads.of(original)
            key = ("object", original.name)
            persistent = ()
            instancer_name = None
        if key not in shapes:
            shapes[key] = (shape_of(evaluated, None if instance.is_instance else original), material_names(evaluated), frozenset())
        shape, materials, displaced = shapes[key]
        if shape.empty:
            continue
        labelled = selected is None or head in selected
        carriers.append(Carrier(evaluated.name, instancer_name, persistent, np.array(instance.matrix_world, dtype=np.float64), shape, materials, head, labelled, displaced))
    order = sorted(range(len(carriers)), key=lambda index: (carriers[index].name, carriers[index].instancer or "", carriers[index].persistent))
    return Catalog([carriers[index] for index in order])
