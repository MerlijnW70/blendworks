"""Cloth solver: small-step XPBD stretch and shear, explicit quadratic bending, pressure, pins, contact and settling."""

import math
import time

import numpy

from . import cloth_native
from .cloth_bending import Bending, scatter
from .cloth_constraints import Distances
from .cloth_self import SelfContact
from .cloth_mesh import lumped_masses, relaxation_field, triangles
from ...core.errors import bad_args, failed

GRAVITY = numpy.array([0.0, 0.0, -9.81])
STEP = 1.0 / 400.0
PASSES = 6
SOLVER_ITERATIONS = 40
SOLVER_TOLERANCE = 1e-3
TRIAL_STEPS = 12
PRESSURE_RAMP = 0.4
RELAX_PASSES = 40
HEM_LAYERS = 3.0
SELF_GAP = 3.0
CONTACT_GAP = 0.0005


class Settings:
    def __init__(self, seed=0, seconds=6.0, settle_speed=0.002, hold=0.3, damping=3.0, time_limit=120.0, jitter=0.0005,
                 friction=None, pressure=0.0, step=STEP, passes=PASSES, engine="auto"):
        self.seed = seed
        self.seconds = seconds
        self.settle_speed = settle_speed
        self.hold = hold
        self.damping = damping
        self.time_limit = time_limit
        self.jitter = jitter
        self.friction = friction
        self.pressure = pressure
        self.step = step
        self.passes = passes
        self.engine = engine


class Cloth:
    """A pattern with its fabric mechanics placed in the world: points (N, 3) are the start positions, pins maps vertex
    indices to fixed world positions, and colliders resolve contact (cloth_contact)."""

    def __init__(self, pattern, mechanics, points, pins=None, colliders=(), curved=None, closed=False, relaxation=0.0, seed=0, self_radius=0.0):
        self.pattern = pattern
        self.mechanics = mechanics
        self.points = numpy.array(points, dtype=numpy.float64)
        self.pins = pins or {}
        self.colliders = list(colliders)
        self.closed = closed
        self.triangles = triangles(pattern.quads)
        hinges = numpy.concatenate([pattern.groups.get("boundary", numpy.zeros(0, dtype=numpy.int64)),
                                    pattern.groups.get("seam", numpy.zeros(0, dtype=numpy.int64))])
        self.bending = Bending(self.triangles, pattern.rest, mechanics["bending_warp"], mechanics["bending_weft"], hinges, curved)
        self.distances = Distances(pattern, mechanics["tension"], mechanics["shear"])
        if relaxation > 0.0:
            middles = 0.5 * (pattern.rest[self.distances.edges[:, 0]] + pattern.rest[self.distances.edges[:, 1]])
            self.distances.length *= 1.0 + relaxation * relaxation_field(middles, seed)
        self.masses = lumped_masses(pattern, mechanics["density"])
        hem = pattern.groups.get("hem", numpy.zeros(0, dtype=numpy.int64))
        if mechanics.get("weighted_hem", False):
            self.masses[hem] *= HEM_LAYERS
        self.offset = 0.5 * mechanics["thickness"] * max(1.0, mechanics.get("hem_layers", HEM_LAYERS)) + CONTACT_GAP
        self.self_contact = SelfContact(pattern.rest, self_radius, SELF_GAP * self_radius) if self_radius > 0.0 else None


def volume(points, tris):
    a, b, c = (points[tris[:, k]] for k in range(3))
    return float((a * numpy.cross(b, c)).sum() / 6.0)


def pressure_forces(points, tris, pressure):
    """Gas pressure on a closed cover: each triangle pushes its three corners outward by p * area * normal / 3."""
    a, b, c = (points[tris[:, k]] for k in range(3))
    area_normals = 0.5 * numpy.cross(b - a, c - a)
    share = numpy.repeat(area_normals * (pressure / 3.0), 3, axis=0)
    return scatter(tris[:, [0, 1, 2]].ravel(), share, len(points))


def implicit_velocity(bending, masses, free, velocity, rhs, step, damping):
    """Solve (M (1 + h c) + h^2 K) v = rhs for the free vertices by preconditioned conjugate gradients, from the last
    velocity: backward Euler on the linear bending force, so stiff fabrics take the same step as limp ones."""
    lumped = masses * (1.0 + step * damping)
    mask = free[:, None].astype(numpy.float64)

    def apply(values):
        return (lumped[:, None] * values + step * step * bending.stiffness(values)) * mask

    inverse = mask / (lumped + step * step * bending.diagonal())[:, None]
    solution = velocity * mask
    residual = rhs * mask - apply(solution)
    goal = SOLVER_TOLERANCE ** 2 * max(float((rhs * rhs * mask).sum()), 1e-30)
    preconditioned = residual * inverse
    direction = preconditioned.copy()
    product = float((residual * preconditioned).sum())
    for _ in range(SOLVER_ITERATIONS):
        if float((residual * residual).sum()) <= goal:
            break
        applied = apply(direction)
        alpha = product / max(float((direction * applied).sum()), 1e-300)
        solution += alpha * direction
        residual -= alpha * applied
        preconditioned = residual * inverse
        following = float((residual * preconditioned).sum())
        direction = preconditioned + (following / max(product, 1e-300)) * direction
        product = following
    return solution


class Run:
    def __init__(self, cloth, settings):
        self.cloth = cloth
        self.settings = settings
        count = len(cloth.points)
        self.inverse_mass = 1.0 / cloth.masses
        pinned = numpy.asarray(sorted(cloth.pins), dtype=numpy.int64)
        self.pinned = pinned
        self.inverse_mass[pinned] = 0.0
        self.pin_positions = numpy.array([cloth.pins[index] for index in pinned.tolist()]).reshape(-1, 3)
        rng = numpy.random.default_rng(settings.seed)
        self.points = cloth.points + rng.normal(0.0, settings.jitter, (count, 3))
        self.points[pinned] = self.pin_positions
        for _ in range(RELAX_PASSES):
            cloth.distances.project(self.points, self.inverse_mass, settings.step)
        self.velocity = numpy.zeros((count, 3))
        self.step = settings.step
        self.free = self.inverse_mass > 0.0
        self.friction = cloth.mechanics["friction"] if settings.friction is None else settings.friction
        self.total_mass = float(cloth.masses[self.inverse_mass > 0.0].sum()) or 1.0
        self.energies = []
        self.calm = 0.0
        self.time = 0.0
        self.steps = 0
        self.native = cloth_native.stepper(self, settings.engine)
        self.engine = "python" if self.native is None else "native"

    def pressure(self):
        return self.settings.pressure * min(1.0, self.time / PRESSURE_RAMP) if self.settings.pressure > 0.0 else 0.0

    def advance(self):
        kinetic = self.reference_step() if self.native is None else self.native.advance(self, self.pressure())
        self.time += self.step
        self.steps += 1
        self.energies.append(kinetic)
        return kinetic

    def reference_step(self):
        cloth, dt = self.cloth, self.step
        forces = cloth.bending.forces(self.points) + cloth.masses[:, None] * GRAVITY
        if self.settings.pressure > 0.0:
            forces += pressure_forces(self.points, cloth.triangles, self.pressure())
        rhs = cloth.masses[:, None] * self.velocity + dt * forces
        self.velocity = implicit_velocity(cloth.bending, cloth.masses, self.free, self.velocity, rhs, dt, self.settings.damping)
        previous = self.points.copy()
        self.points += dt * self.velocity
        self.points[self.pinned] = self.pin_positions
        if cloth.self_contact is not None:
            cloth.self_contact.resolve(self.points, self.inverse_mass)
        for _ in range(self.settings.passes):
            cloth.distances.project(self.points, self.inverse_mass, dt)
            for collider in cloth.colliders:
                collider.resolve(self.points, previous, cloth.offset, 0.0)
        for collider in cloth.colliders:
            collider.resolve(self.points, previous, cloth.offset, self.friction)
        self.points[self.pinned] = self.pin_positions
        self.velocity = (self.points - previous) / dt
        return 0.5 * float((cloth.masses * (self.velocity * self.velocity).sum(axis=1))[self.inverse_mass > 0.0].sum())

    def threshold(self):
        """Kinetic energy at which the cloth counts as at rest: every free kilogram moving at settle_speed."""
        return 0.5 * self.total_mass * self.settings.settle_speed ** 2


def simulate(cloth, settings, phases=()):
    """Run until the kinetic energy stays below the threshold for settings.hold seconds after it last rose above it.
    phases are (start time, callback(run)) pairs, such as lifting a presser off a cushion. Refuses a run whose
    measured pace cannot reach settings.seconds of cloth time within settings.time_limit, and fails one that does not
    settle within settings.seconds."""
    run = Run(cloth, settings)
    planned = int(math.ceil(settings.seconds / run.step))
    pending = sorted(phases, key=lambda phase: phase[0])
    started = time.perf_counter()
    run.advance()
    first = time.perf_counter()
    for _ in range(min(TRIAL_STEPS, planned) - 1):
        run.advance()
    pace = (time.perf_counter() - first) / max(run.steps - 1, 1)
    estimate = (first - started) + pace * (planned - 1)
    if estimate > settings.time_limit:
        raise bad_args(f"settling {len(cloth.points)} cloth vertices for {settings.seconds:g} s of cloth time takes {planned} steps "
                       f"of {run.step * 1000:.2f} ms, about {estimate:.0f} s here, over the time_limit of {settings.time_limit:g} s; "
                       "raise time_limit, use a coarser spacing or a shorter settle time")
    threshold = run.threshold()
    calm_since = None
    while run.time < settings.seconds:
        while pending and run.time >= pending[0][0]:
            pending.pop(0)[1](run)
            calm_since = None
        kinetic = run.advance()
        if kinetic > threshold or pending:
            calm_since = None
        elif calm_since is None:
            calm_since = run.time
        elif run.time - calm_since >= settings.hold:
            run.calm = run.time - calm_since
            break
        if time.perf_counter() - started > settings.time_limit:
            raise failed(f"the cloth did not settle within the time_limit of {settings.time_limit:g} s ({run.time:.2f} s of cloth time)")
    else:
        speed = numpy.linalg.norm(run.velocity, axis=1)
        fastest = int(speed.argmax())
        where = ", ".join(f"{value:.3f}" for value in run.points[fastest])
        raise failed(f"the cloth did not settle within {settings.seconds:g} s of cloth time: its kinetic energy is "
                     f"{run.energies[-1]:.3g} J, over the threshold of {threshold:.3g} J; the fastest vertex moves "
                     f"{speed[fastest]:.3f} m/s at ({where}); allow more seconds, or check that it is not caught between colliders")
    run.wall = time.perf_counter() - started
    return run
