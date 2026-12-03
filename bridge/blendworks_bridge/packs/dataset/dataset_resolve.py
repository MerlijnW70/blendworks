import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

BACKGROUND = -1
SURE_SHARE = 1e-5
LOOSE_SHARE = 0.02
LOOSE_FLOOR = 0.002
STRICT_SHARE = 1e-4
STRICT_FLOOR = 1e-4
DISPLACED_SHARE = 0.05


class Resolved:
    def __init__(self, shape):
        self.part = np.full(shape, BACKGROUND, dtype=np.int64)
        self.distance = np.full(shape, np.inf)
        self.keys = []
        self.index = {}
        self.unknown = {}
        self.loose = 0
        self.worst = 0.0
        self.worst_at = None

    def local(self, carrier, slot):
        key = (carrier, slot)
        if key not in self.index:
            self.index[key] = len(self.keys)
            self.keys.append(key)
        return self.index[key]

    def finish(self, depth, catalog):
        hit = self.part != BACKGROUND
        allowed = np.maximum(LOOSE_SHARE * depth, LOOSE_FLOOR)
        finite = hit & np.isfinite(self.distance)
        firm = finite & firm_parts(self, catalog)[np.where(hit, self.part, -1)]
        far = firm & (self.distance > allowed)
        self.loose = int(far.sum())
        self.far_examples = [[int(row), int(column), round(float(depth[row, column]), 4), round(float(self.distance[row, column]), 4)] for row, column in zip(*np.nonzero(far))][:5]
        self.worst = float(self.distance[finite].max()) if finite.any() else 0.0
        self.worst_at = tuple(int(value) for value in np.unravel_index(np.argmax(np.where(finite, self.distance, -1.0)), self.distance.shape)) if finite.any() else None
        used = sorted(set(int(value) for value in np.unique(self.part[hit])))
        renumber = {old: new for new, old in enumerate(used)}
        self.keys = [self.keys[old] for old in used]
        self.index = {key: new for new, key in enumerate(self.keys)}
        lookup = np.full(max(used, default=0) + 1, BACKGROUND, dtype=np.int64)
        for old, new in renumber.items():
            lookup[old] = new
        self.part[hit] = lookup[self.part[hit]]


class Candidates:
    def __init__(self, catalog, indices):
        self.indices = indices
        centres, radii = [], []
        for index in indices:
            carrier = catalog.carriers[index]
            low, high = carrier.shape.bounds()
            centres.append(carrier.world(0.5 * (low + high)[None, :])[0])
            radii.append(0.5 * float(np.linalg.norm(high - low)) * carrier.scale())
        self.radii = np.array(radii)
        self.reach = float(self.radii.max()) if len(radii) else 0.0
        self.tree = KDTree(len(indices))
        for position, centre in enumerate(centres):
            self.tree.insert(Vector(centre), position)
        self.tree.balance()

    def near(self, point, tolerance):
        found = self.tree.find_range(Vector(point), self.reach + tolerance)
        return [self.indices[position] for _, position, distance in found if distance - self.radii[position] <= tolerance]


def measured(carrier, point):
    if carrier.inverse is None:
        return None, None
    local = carrier.inverse[:3, :3] @ point + carrier.inverse[:3, 3]
    distance, slot = carrier.shape.nearest(Vector(local))
    if distance is None:
        return None, None
    return distance * carrier.scale(), slot


def best_part(catalog, candidates, point, previous, sure):
    if previous is not None:
        distance, slot = measured(catalog.carriers[previous], point)
        if distance is not None and distance <= sure:
            return previous, slot, distance
    best = (None, None, np.inf)
    for index in candidates:
        distance, slot = measured(catalog.carriers[index], point)
        if distance is not None and distance < best[2]:
            best = (index, slot, distance)
    return best


def single_part(catalog, indices):
    if len(indices) != 1:
        return None
    slots = catalog.carriers[indices[0]].shape.slots()
    return (indices[0], slots[0]) if len(slots) == 1 else None


def labelled_indices(catalog, name):
    indices = catalog.by_name.get(name, [])
    return indices, any(catalog.carriers[index].labelled for index in indices)


def resolve(labels, catalog, view):
    resolved = Resolved(labels.shape)
    for name_index, name in enumerate(labels.object_names):
        if name is None:
            continue
        mask = labels.objects == name_index
        if not mask.any():
            continue
        indices, labelled = labelled_indices(catalog, name)
        if not indices:
            resolved.unknown[name] = int(mask.sum())
            continue
        if labelled:
            assign_pixels(resolved, catalog, indices, labels, mask, view)
    retry_second(resolved, labels, catalog, view)
    retry_displaced(resolved, labels, catalog, view)
    retry_anywhere(resolved, labels, catalog, view)
    resolved.finish(labels.depth, catalog)
    return resolved


def retry_second(resolved, labels, catalog, view):
    allowed = STRICT_SHARE * labels.depth + STRICT_FLOOR
    loose = (resolved.distance > allowed) & (labels.second > 0)
    for name_index in sorted(set(int(value) for value in np.unique(labels.second[loose]))):
        indices, labelled = labelled_indices(catalog, labels.object_names[name_index])
        if indices and labelled:
            assign_pixels(resolved, catalog, indices, labels, loose & (labels.second == name_index), view)


def firm_parts(resolved, catalog):
    firm = [catalog.carriers[index].material(slot) not in catalog.carriers[index].displaced for index, slot in resolved.keys]
    return np.array(firm + [False], dtype=bool)


def retry_displaced(resolved, labels, catalog, view):
    indices = [index for index, carrier in enumerate(catalog.carriers) if carrier.labelled and carrier.displaced]
    if not indices:
        return
    strict = STRICT_SHARE * labels.depth + STRICT_FLOOR
    hit = resolved.part != BACKGROUND
    firm = firm_parts(resolved, catalog)[np.where(hit, resolved.part, -1)]
    doubtful = hit & firm & (resolved.distance > strict)
    if not doubtful.any():
        return
    candidates = Candidates(catalog, indices)
    rows, columns = np.nonzero(doubtful)
    points = view.hit_points(labels.depth[rows, columns], rows, columns)
    for row, column, point in zip(rows, columns, points):
        reach = DISPLACED_SHARE * labels.depth[row, column]
        index, slot, distance = best_part(catalog, candidates.near(point, reach), point, None, 0.0)
        if index is not None and distance <= reach and catalog.carriers[index].material(slot) in catalog.carriers[index].displaced:
            resolved.part[row, column] = resolved.local(index, slot)
            resolved.distance[row, column] = distance


def retry_anywhere(resolved, labels, catalog, view):
    allowed = np.maximum(LOOSE_SHARE * labels.depth, LOOSE_FLOOR)
    hit = resolved.part != BACKGROUND
    firm = firm_parts(resolved, catalog)[np.where(hit, resolved.part, -1)]
    loose = (resolved.distance > allowed) & np.isfinite(labels.depth) & hit & firm
    if not loose.any():
        return
    indices = [index for index, carrier in enumerate(catalog.carriers) if carrier.labelled]
    candidates = Candidates(catalog, indices)
    rows, columns = np.nonzero(loose)
    points = view.hit_points(labels.depth[rows, columns], rows, columns)
    for row, column, point in zip(rows, columns, points):
        index, slot, distance = best_part(catalog, candidates.near(point, allowed[row, column]), point, None, 0.0)
        if index is not None and distance < resolved.distance[row, column]:
            resolved.part[row, column] = resolved.local(index, slot)
            resolved.distance[row, column] = distance


def assign_pixels(resolved, catalog, indices, labels, mask, view):
    only = single_part(catalog, indices)
    rows, columns = np.nonzero(mask)
    depth = labels.depth[rows, columns]
    points = view.hit_points(depth, rows, columns)
    if only is not None and catalog.carriers[only[0]].shape.split is None and len(catalog.carriers[only[0]].shape.vertices) > 0:
        local = resolved.local(*only)
        for row, column, point in zip(rows, columns, points):
            distance, _slot = measured(catalog.carriers[only[0]], point)
            distance = np.inf if distance is None else distance
            if distance < resolved.distance[row, column]:
                resolved.part[row, column] = local
                resolved.distance[row, column] = distance
        return
    candidates = Candidates(catalog, indices)
    previous = None
    for row, column, point, z in zip(rows, columns, points, depth):
        loose = max(LOOSE_SHARE * z, LOOSE_FLOOR)
        index, slot, distance = best_part(catalog, candidates.near(point, loose), point, previous, SURE_SHARE * z)
        if index is None:
            index, slot, distance = best_part(catalog, indices, point, None, 0.0)
        if index is None or distance >= resolved.distance[row, column]:
            continue
        previous = index
        resolved.part[row, column] = resolved.local(index, slot)
        resolved.distance[row, column] = distance
