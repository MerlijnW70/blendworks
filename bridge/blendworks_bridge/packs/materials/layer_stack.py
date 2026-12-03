import hashlib
import json

import bpy

from ...core.errors import bad_args

LAYERS_KEY = "blendworks_layers"
BASE_KEY = "blendworks_unlayered"
PRINT_KEY = "blendworks_layered_print"
BASE_SUFFIX = " unlayered"
KEPT_OUT = ("material", "drop", "replace", "timeout_seconds")


def fingerprint(material):
    tree = material.node_tree
    nodes = sorted(f"{node.name}:{node.bl_idname}" for node in tree.nodes)
    links = sorted(f"{link.from_node.name}.{link.from_socket.identifier}>{link.to_node.name}.{link.to_socket.identifier}" for link in tree.links)
    return hashlib.blake2b(json.dumps([nodes, links]).encode(), digest_size=12).hexdigest()


def layers_of(material):
    saved = material.get(LAYERS_KEY)
    return json.loads(saved) if saved else []


def summary(material):
    return [{"layer": index + 1, "preset": entry["preset"], "mask": entry["args"].get("mask"), "amount": entry["args"].get("amount")}
            for index, entry in enumerate(layers_of(material))]


def recorded_args(args):
    return {key: value for key, value in args.items() if key not in KEPT_OUT}


def keep_base(material):
    if material.get(BASE_KEY) and bpy.data.materials.get(material[BASE_KEY]) is not None:
        return
    base = material.copy()
    base.name = f"{material.name}{BASE_SUFFIX}"
    base.use_fake_user = True
    for key in (LAYERS_KEY, BASE_KEY, PRINT_KEY):
        if key in base:
            del base[key]
    material[BASE_KEY] = base.name


def record(material, args, preset):
    stack = layers_of(material) + [{"preset": preset, "args": recorded_args(args)}]
    material[LAYERS_KEY] = json.dumps(stack)
    material[PRINT_KEY] = fingerprint(material)


def editable_stack(material, index, action):
    stack = layers_of(material)
    if not stack:
        raise bad_args(f"{material.name} has no layers made by material_layer to {action}")
    if not 1 <= index <= len(stack):
        raise bad_args(f"{action} {index} is not a layer of {material.name}; it has layers 1 to {len(stack)}")
    if material.get(PRINT_KEY) != fingerprint(material):
        raise bad_args(f"{material.name} was changed by another tool after its last layer, so its layers can no longer be taken apart; "
                       f"make the material again and layer it anew")
    base = bpy.data.materials.get(material.get(BASE_KEY, ""))
    if base is None:
        raise bad_args(f"the unlayered copy of {material.name} is gone, so its layers can no longer be taken apart")
    return stack, base


def restacked(material, base, stack, apply_layer):
    name = material.name
    fresh = base.copy()
    fresh.use_fake_user = material.use_fake_user
    material.user_remap(fresh)
    bpy.data.materials.remove(material)
    fresh.name = name
    fresh[BASE_KEY] = base.name
    for args in stack:
        record(fresh, args, apply_layer(fresh, args).name)
    return fresh
