import math

import numpy
from mathutils import Vector

from .block_cavities import bank_matrix
from .engine_block import deck_half_width
from .engine_head import head_top
from .engine_manifolds import port_frame
from .engine_materials import run

OIL_RUN = 0.06
OIL_FILM = [0.03, 0.022, 0.01]
OIL_ROUGHNESS = 0.12
CARBON = [0.018, 0.016, 0.014]
CARBON_ROUGHNESS = 0.85
HEAT_DECAY = 0.12
OXIDE = [0.075, 0.05, 0.045]
OXIDE_ROUGHNESS = 0.7
HEAT_ATTRIBUTE = "heat"


def lowest_edge(engine, bank, local_w, half_width):
    design = engine.design
    matrix = engine.root.matrix_world @ bank_matrix(design.bank_angles()[bank])
    return min((matrix @ Vector((0.0, side * half_width, local_w))).z for side in (-1.0, 1.0))


def seams(engine):
    design = engine.design
    head_joints = [lowest_edge(engine, bank, design.deck_height, deck_half_width(design)) for bank in range(design.banks)]
    cover_joints = [lowest_edge(engine, bank, head_top(design, sides), deck_half_width(design)) for bank, sides in engine.sides.items()]
    pan_joint = (engine.root.matrix_world @ Vector((0.0, 0.0, -design.skirt_depth))).z
    return head_joints, cover_joints, pan_joint


def oil_band(ctx, material, joint, wear, seed):
    run(ctx, "material_layer", material=material.name, mask="height", z_min=joint - OIL_RUN * (0.5 + wear), z_max=joint, z_edge=OIL_RUN * 0.3,
        breakup=0.0, seed=seed, dirt={"color": OIL_FILM, "amount": min(1.0, 0.4 + wear), "roughness": OIL_ROUGHNESS})


def heat_weights(engine, obj):
    design = engine.design
    ports = [port_frame(design, bank, sides["exhaust"], cylinder)[0] for bank, sides in engine.sides.items() for cylinder in design.bank_cylinders(bank)]
    count = len(obj.data.vertices)
    points = numpy.empty(count * 3)
    obj.data.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3)
    distances = numpy.min(numpy.stack([numpy.linalg.norm(points - numpy.array(tuple(port)), axis=1) for port in ports]), axis=0)
    return numpy.exp(-distances / HEAT_DECAY)


def mark_heat(engine):
    for key, obj in engine.parts.items():
        if engine.roles[key] != "exhaust":
            continue
        weights = heat_weights(engine, obj)
        attribute = obj.data.attributes.get(HEAT_ATTRIBUTE) or obj.data.attributes.new(HEAT_ATTRIBUTE, "FLOAT", "POINT")
        attribute.data.foreach_set("value", weights.astype(numpy.float32))


def apply_age(ctx, engine, made, wear):
    if wear <= 0.0:
        return
    head_joints, cover_joints, pan_joint = seams(engine)
    for index, joint in enumerate(head_joints + cover_joints):
        oil_band(ctx, made["cast_aluminium"], joint, wear, index + 1)
    oil_band(ctx, made["black_paint"], pan_joint, wear, 7)
    run(ctx, "material_layer", material=made["piston_aluminium"].name, mask="up_facing", strength=0.08, breakup=0.0,
        dirt={"color": CARBON, "amount": min(1.0, 0.5 + wear), "roughness": CARBON_ROUGHNESS})
    mark_heat(engine)
    run(ctx, "material_layer", material=made["cast_iron"].name, mask="attribute", attribute=HEAT_ATTRIBUTE, value_min=math.exp(-1.6), value_max=1.0,
        breakup=0.0, dirt={"color": OXIDE, "amount": 1.0, "roughness": OXIDE_ROUGHNESS})

