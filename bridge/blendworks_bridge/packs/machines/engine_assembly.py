from dataclasses import dataclass, field

import bpy
from mathutils import Matrix

from .block_cavities import bank_matrix, head_bolt_points
from .crank_layout import block_length, main_positions
from .engine_block import build_block, build_main_cap
from .engine_crank import build_crank
from .engine_head import build_head
from .engine_piston import build_piston, build_rings, build_rod, build_wrist_pin
from .engine_timing import build_chain, build_sprockets, build_tensioner
from .engine_covers import build_cam_cover, build_head_gasket, build_oil_pan, build_pan_gasket, build_timing_cover, crank_height, timing_outline
from .engine_drive import FLYWHEEL_BOLT_SIZE, flywheel_bolt_count, build_alternator, build_alternator_bracket, build_belt, build_flywheel, build_pulley, pulley_mover, pulleys
from .front_stack import COVER_CLEARANCE, COVER_WALL, GAP, chain_front
from .engine_bolts import all_bolts
from .fasteners import build_fasteners
from .engine_head import head_top
from .engine_covers import cover_height
from .engine_manifolds import build_coil, build_exhaust, build_intake, build_spark_plug, plug_axis
from .engine_pose import cam_mover, crank_mover, piston_mover, rod_mover, spring_mover, valve_mover
from .mesh_kit import linked_copy
from .valve_layout import bank_sides
from .valvetrain_parts import build_bucket, build_cam_cap, build_camshaft, build_retainer, build_spring, build_valve

CAM_NOSE = 0.03


@dataclass
class Engine:
    root: object
    design: object
    name: str = "engine"
    base: object = None
    parts: dict = field(default_factory=dict)
    roles: dict = field(default_factory=dict)
    movers: list = field(default_factory=list)
    sides: dict = field(default_factory=dict)
    banks: dict = field(default_factory=dict)
    timing_outline: list = field(default_factory=list)
    fasteners: dict = field(default_factory=dict)
    hosts: dict = field(default_factory=dict)

    def add(self, key, obj, role, mover=None, bank=None):
        self.parts[key] = obj
        self.roles[key] = role
        self.banks[key] = bank
        if isinstance(mover, Matrix):
            obj.matrix_basis = mover
        elif mover is not None:
            self.movers.append((obj, mover))
        return obj

    def drop(self, names):
        gone = [key for key, obj in self.parts.items() if not is_alive(obj) or obj.name in names]
        for key in gone:
            del self.parts[key]
            del self.roles[key]
            del self.banks[key]
            self.hosts.pop(key, None)
        self.movers = [(obj, mover) for obj, mover in self.movers if is_alive(obj)]


def is_alive(obj):
    try:
        return obj.name is not None
    except ReferenceError:
        return False


def copies(ctx, engine, template, key, role, placements, bank=None):
    for index, (suffix, mover) in enumerate(placements):
        obj = template if index == 0 else linked_copy(ctx, f"{engine.name}_{key}_{suffix}", template, engine.root)
        if index == 0:
            obj.name = f"{engine.name}_{key}_{suffix}"
        engine.add(f"{key}_{suffix}", obj, role, mover, bank)


def bottom_end(ctx, engine):
    name, design, root = engine.name, engine.design, engine.root
    engine.add("block", build_block(ctx, f"{name}_block", design, root), "block")
    for index, x in enumerate(main_positions(design)):
        engine.add(f"main_cap_{index + 1}", build_main_cap(ctx, f"{name}_main_cap_{index + 1}", design, x, root), "main_cap")
    engine.add("crankshaft", build_crank(ctx, f"{name}_crankshaft", design, root, (flywheel_bolt_count(design), FLYWHEEL_BOLT_SIZE)), "crankshaft", crank_mover())
    builders = {"piston": (build_piston, piston_mover), "rings": (build_rings, piston_mover), "wrist_pin": (build_wrist_pin, piston_mover),
                "rod": (build_rod, rod_mover)}
    for role, (builder, mover) in builders.items():
        template = builder(ctx, f"{name}_{role}", design, root)
        copies(ctx, engine, template, role, role, [(cylinder.number, mover(design, cylinder)) for cylinder in design.layout_of])


def valve_placements(engine, bank, side, mover):
    design = engine.design
    return [(f"{cylinder.number}_{side.name}_{index + 1}", mover(design, bank, side, cylinder, cylinder.x + offset))
            for cylinder in design.bank_cylinders(bank) for index, offset in enumerate(side.offsets_x)]


def top_end(ctx, engine, bank):
    name, design, root = engine.name, engine.design, engine.root
    sides = bank_sides(design, bank)
    engine.sides[bank] = sides
    engine.add(f"head_{bank + 1}", build_head(ctx, f"{name}_head_{bank + 1}", design, bank, sides, root), "head", bank=bank)
    length = block_length(design)
    for side in sides.values():
        parts = {"valve": (build_valve, valve_mover), "bucket": (build_bucket, valve_mover), "retainer": (build_retainer, valve_mover),
                 "spring": (build_spring, spring_mover)}
        for role, (builder, mover) in parts.items():
            template = builder(ctx, f"{name}_{role}", side, root)
            copies(ctx, engine, template, f"{role}", role, valve_placements(engine, bank, side, mover), bank)
        cam = build_camshaft(ctx, f"{name}_camshaft_{bank + 1}_{side.name}", design, bank, side, length, length[0] - CAM_NOSE, root)
        engine.add(f"camshaft_{bank + 1}_{side.name}", cam, "camshaft", cam_mover(design, bank, side), bank)
        cap = build_cam_cap(ctx, f"{name}_cam_cap", design, side, 0.0, root)
        xs = [x for x, _ in head_bolt_points(design, bank)[::2]]
        placements = [(f"{bank + 1}_{side.name}_{index + 1}", fixed(bank_matrix(design.bank_angles()[bank]) @ Matrix.Translation((x, 0.0, 0.0))))
                      for index, x in enumerate(xs)]
        copies(ctx, engine, cap, "cam_cap", "cam_cap", placements, bank)


def timing(ctx, engine, bank):
    return timing_drive(ctx, engine, bank)


def timing_drive(ctx, engine, bank):
    design = engine.design
    sides = engine.sides[bank]
    found = build_chain(ctx, engine, bank, sides)
    for key, obj, wheel in build_sprockets(ctx, engine, bank, sides, found):
        mover = crank_mover() if "side" not in wheel else cam_mover(design, bank, sides[wheel["side"]])
        engine.add(key, obj, "sprocket", mover, bank)
    tensioner, mover = build_tensioner(ctx, engine, bank, sides)
    engine.add(f"tensioner_{bank + 1}", tensioner, "sprocket", mover, bank)
    return found.points


def covers(ctx, engine, chain_paths):
    name, design, root = engine.name, engine.design, engine.root
    for bank in range(design.banks):
        sides = engine.sides[bank]
        engine.add(f"cam_cover_{bank + 1}", build_cam_cover(ctx, f"{name}_cam_cover_{bank + 1}", design, bank, sides, root), "cam_cover", bank=bank)
        engine.add(f"head_gasket_{bank + 1}", build_head_gasket(ctx, f"{name}_head_gasket_{bank + 1}", design, bank, root), "gasket_head", bank=bank)
    engine.add("timing_cover", build_timing_cover(ctx, f"{name}_timing_cover", design, chain_paths, chain_front(design) - GAP, root), "timing_cover")
    engine.timing_outline = timing_outline(chain_paths, COVER_CLEARANCE + COVER_WALL)
    engine.add("oil_pan", build_oil_pan(ctx, f"{name}_oil_pan", design, root), "oil_pan")
    engine.add("pan_gasket", build_pan_gasket(ctx, f"{name}_pan_gasket", design, root), "gasket_pan")


def accessories(ctx, engine):
    name, design, root = engine.name, engine.design, engine.root
    engine.add("flywheel", build_flywheel(ctx, f"{name}_flywheel", design, root), "flywheel", crank_mover())
    wheels = pulleys(design, engine.timing_outline)
    crank_radius = wheels[0]["radius"]
    for wheel in wheels:
        engine.add(wheel["key"], build_pulley(ctx, f"{name}_{wheel['key']}", design, wheel, root), "pulley", pulley_mover(wheel, crank_radius))
    engine.add("belt", build_belt(ctx, f"{name}_belt", wheels, root), "belt")
    engine.add("alternator", build_alternator(ctx, f"{name}_alternator", wheels[1], root), "alternator")
    engine.add("alternator_bracket", build_alternator_bracket(ctx, f"{name}_alternator_bracket", design, wheels[1], root), "bracket")


def breathing(ctx, engine):
    name, design, root = engine.name, engine.design, engine.root
    intake, _ = build_intake(ctx, f"{name}_intake_manifold", design, engine.sides, root)
    engine.add("intake_manifold", intake, "intake")
    plug = build_spark_plug(ctx, f"{name}_spark_plug", design, root)
    for bank, sides in engine.sides.items():
        engine.add(f"exhaust_manifold_{bank + 1}", build_exhaust(ctx, f"{name}_exhaust_manifold_{bank + 1}", design, bank, sides, root), "exhaust", bank=bank)
        cover_top = head_top(design, sides) + cover_height(sides)
        coil = build_coil(ctx, f"{name}_coil_{bank + 1}", design, cover_top, root)
        placements = [(cylinder.number, fixed(plug_axis(design, bank, cylinder))) for cylinder in design.bank_cylinders(bank)]
        copies(ctx, engine, plug if bank == 0 else linked_copy(ctx, f"{name}_spark_plug_b", plug, root), "spark_plug", "spark_plug", placements, bank)
        copies(ctx, engine, coil, "coil", "coil", placements, bank)


def fixed(matrix):
    return matrix


def build_engine(ctx, name, design, location):
    base = bpy.data.objects.new(name, None)
    ctx.scene.collection.objects.link(base)
    base.location = location
    frame = bpy.data.objects.new(f"{name}_crank_axis", None)
    ctx.scene.collection.objects.link(frame)
    frame.parent = base
    frame.location = (0.0, 0.0, crank_height(design))
    engine = Engine(frame, design, name, base)
    bottom_end(ctx, engine)
    paths = []
    for bank in range(design.banks):
        top_end(ctx, engine, bank)
        paths.append(timing(ctx, engine, bank))
    covers(ctx, engine, paths)
    accessories(ctx, engine)
    breathing(ctx, engine)
    engine.fasteners = build_fasteners(ctx, engine, all_bolts(design, engine.sides, engine.timing_outline, chain_front(design) - GAP))
    return engine
