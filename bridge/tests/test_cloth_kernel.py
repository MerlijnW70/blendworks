import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import numpy

from harness import run
from cloth_kernel_helpers import cushion, cushion_settings, drape, folded, stepped
from terrain_helpers import kernels_ready

from blendworks_bridge.packs.textiles.cloth_solver import Settings, simulate

STEP_TOLERANCE = 1e-10
SETTLE_TOLERANCE = 1e-9
COMPARED_STEPS = 150
SETTLED_CUSHION = "740b34349c358dd7c57eff96b175357d8eed84167b71fcbf9f2d3be7b2bdafed"


def compare(make, settings, steps=COMPARED_STEPS):
    reference = stepped(make, settings("python"), steps)
    native = stepped(make, settings("kernels"), steps)
    assert (reference.engine, native.engine) == ("python", "native")
    gap = numpy.abs(reference.points - native.points).max()
    speed_gap = numpy.abs(reference.velocity - native.velocity).max()
    energy_gap = numpy.abs(numpy.array(reference.energies) - numpy.array(native.energies)).max()
    assert gap <= STEP_TOLERANCE and speed_gap <= STEP_TOLERANCE / native.step, (gap, speed_gap)
    assert energy_gap <= 1e-9 * max(reference.energies), energy_gap
    return reference, native


def test_the_native_step_matches_the_reference_on_a_drape_over_a_mesh_and_a_sphere(bridge):
    if not kernels_ready():
        return
    reference, native = compare(drape, lambda engine: Settings(engine=engine))
    assert reference.cloth.colliders[0].queries == native.cloth.colliders[0].queries > 0


def test_the_native_step_matches_the_reference_on_a_pressed_cushion(bridge):
    if not kernels_ready():
        return
    compare(cushion, lambda engine: cushion_settings(engine))


def test_the_native_step_matches_the_reference_where_the_cloth_meets_itself(bridge):
    if not kernels_ready():
        return
    reference, native = compare(folded, lambda engine: Settings(engine=engine))
    assert reference.cloth.self_contact.pairs == native.cloth.self_contact.pairs > 0


def test_a_full_settle_matches_the_reference(bridge):
    if not kernels_ready():
        return
    reference = simulate(drape(), Settings(engine="python"))
    native = simulate(drape(), Settings(engine="kernels"))
    assert native.engine == "native" and reference.steps == native.steps, (reference.steps, native.steps)
    assert numpy.abs(reference.points - native.points).max() <= SETTLE_TOLERANCE


def test_a_settled_cushion_has_the_same_bytes_on_every_host(bridge):
    if not kernels_ready():
        return
    settled = simulate(cushion(seat=False), cushion_settings("kernels"))
    digest = hashlib.sha256(numpy.ascontiguousarray(settled.points).tobytes()).hexdigest()
    assert digest == SETTLED_CUSHION, (digest, settled.steps)


run(globals())
