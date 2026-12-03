import bpy

from ...core.errors import bad_args
from .dataset_meta import describe, stem
from .dataset_scene import Heads
from .dataset_semantics import Semantics
from .dataset_shapes import slot_split
from .limits_dataset import MOST_INSTANCES

OBJECT_FIELDS = ("family", "species", "kind", "water_body", "room", "glass", "textile", "finish")
PART_FIELDS = ("species", "cut", "finish", "stain", "textile", "glass", "kind", "raw_role", "room")


def labels_of(blocks, materials):
    found = {}
    for block in blocks:
        if block is None:
            continue
        for field, value in describe(block, materials).items():
            found.setdefault(field, value)
    return found


def mapped(name, class_map):
    return class_map.get(name, name)


class Registry:
    def __init__(self, scene, class_map):
        self.heads = Heads(scene)
        self.class_map = class_map
        self.objects, self.object_ids = [], {}
        self.parts, self.part_ids = [], {}
        self.object_classes, self.part_classes = {}, {}
        self.semantics = Semantics()
        self.coarse_of = {}

    def class_id(self, table, name):
        if name not in table:
            table[name] = len(table) + 1
        return table[name]

    def object_id(self, carrier):
        key = carrier.object_key
        if key not in self.object_ids:
            if len(self.objects) >= MOST_INSTANCES:
                raise bad_args(f"more than {MOST_INSTANCES} labelled objects are visible; label fewer objects or render fewer frames")
            entry = self.object_entry(carrier)
            entry["id"] = len(self.objects) + 1
            entry["class_id"] = self.class_id(self.object_classes, entry["class"])
            self.objects.append(entry)
            self.object_ids[key] = entry["id"]
        return self.object_ids[key]

    def object_entry(self, carrier):
        if carrier.own:
            source, instancer = bpy.data.objects.get(carrier.name), bpy.data.objects.get(carrier.instancer)
            labels = labels_of((source, instancer), [])
            owner = self.heads.of(instancer) if instancer is not None else None
            name = labels.get("family") or stem(carrier.instancer, (owner,))
            entry = {"key": carrier.object_key, "name": carrier.instancer, "instance_of": carrier.name, "instancer": carrier.instancer}
        else:
            head = bpy.data.objects.get(carrier.head)
            labels = labels_of((head,), [])
            name = labels.get("family") or labels.get("role") or labels.get("kind") or stem(carrier.head)
            entry = {"key": carrier.object_key, "name": carrier.head}
        entry["class"] = mapped(name, self.class_map)
        head_name = carrier.instancer if carrier.own else carrier.head
        coarse = self.semantics.coarse(name, labels, head_name, bpy.data.objects.get(head_name))
        entry["coarse_class"] = mapped(coarse, self.class_map) if coarse is not None else None
        self.coarse_of.setdefault(entry["class"], entry["coarse_class"])
        entry["attributes"] = {field: labels[field] for field in OBJECT_FIELDS if field in labels}
        return entry

    def part_id(self, carrier, slot):
        key = carrier.part_key(slot)
        if key not in self.part_ids:
            if len(self.parts) >= MOST_INSTANCES:
                raise bad_args(f"more than {MOST_INSTANCES} labelled parts are visible; label fewer objects or render fewer frames")
            entry = self.part_entry(carrier, slot)
            entry["id"] = len(self.parts) + 1
            entry["object"] = self.object_id(carrier)
            entry["class_id"] = self.class_id(self.part_classes, entry["class"])
            self.parts.append(entry)
            self.part_ids[key] = entry["id"]
        return self.part_ids[key]

    def part_entry(self, carrier, slot):
        material = carrier.material(slot)
        source = bpy.data.objects.get(carrier.name)
        blocks = [source, bpy.data.materials.get(material) if material else None]
        if carrier.instancer is not None:
            blocks.append(bpy.data.objects.get(carrier.instancer))
        labels = labels_of(blocks, [material] if material else [])
        prefixes = (carrier.name, carrier.instancer, carrier.head)
        split = slot_split(slot, carrier.shape)
        if split is not None:
            role = split
        elif len(carrier.shape.slots()) > 1 and material:
            role = stem(material, prefixes)
        else:
            role = labels.get("role") or (labels.get("kind") if carrier.name == carrier.head else None) or stem(carrier.name, (carrier.head,))
        labels["raw_role"] = role
        material_role = stem(material, prefixes) if material else None
        semantic, source = self.semantics.part(role, carrier.name, carrier.head, bpy.data.objects.get(carrier.head), (material_role,))
        entry = {"key": carrier.part_key(slot), "name": carrier.name, "material": material, "displaced": material in carrier.displaced,
                 "parent_object": carrier.head if not carrier.own else carrier.instancer, "class": mapped(semantic, self.class_map), "class_source": source}
        if carrier.instancer is not None:
            entry["instancer"] = carrier.instancer
        entry["attributes"] = {field: labels[field] for field in PART_FIELDS if field in labels}
        return entry

    def part_by_id(self, part):
        return self.parts[part - 1]

    def categories(self, table, coarse=None):
        return [{"id": index, "name": name, "supercategory": (coarse or {}).get(name) or "unknown"} for name, index in sorted(table.items(), key=lambda item: item[1])]

    def hierarchy(self):
        tree = {}
        for name, coarse in sorted(self.coarse_of.items()):
            tree.setdefault(coarse or "unknown", []).append(name)
        return tree
