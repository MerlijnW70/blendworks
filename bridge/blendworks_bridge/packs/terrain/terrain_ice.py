"""Python reference of the shallow-ice kernel: ice thickness by alternating-direction implicit steps on a staggered grid, flux by the deformation law with n = 3."""

import numpy


def corner_diffusivity(bed, thickness, stiffness, spacing):
    surface = bed + thickness
    slope_x = ((surface[:-1, 1:] - surface[:-1, :-1]) + (surface[1:, 1:] - surface[1:, :-1])) / (2.0 * spacing[0])
    slope_y = ((surface[1:, :-1] - surface[:-1, :-1]) + (surface[1:, 1:] - surface[:-1, 1:])) / (2.0 * spacing[1])
    mean = 0.25 * (thickness[:-1, :-1] + thickness[:-1, 1:] + thickness[1:, :-1] + thickness[1:, 1:])
    return stiffness * mean * mean * mean * mean * mean * (slope_x * slope_x + slope_y * slope_y), slope_x, slope_y


def face_diffusivities(corners):
    padded = numpy.pad(corners, 1, mode="edge")
    east = 0.5 * (padded[:-1, 1:] + padded[1:, 1:])
    north = 0.5 * (padded[1:, :-1] + padded[1:, 1:])
    return east, north


def explicit_part(bed, source, faces, spacing, axis):
    surface = bed + source
    change = numpy.zeros_like(bed)
    step = spacing[axis] * spacing[axis]
    if axis == 1:
        forward = faces[:-1, :] * (surface[1:, :] - surface[:-1, :]) / step
        change[:-1, :] += forward
        change[1:, :] -= forward
    else:
        forward = faces[:, :-1] * (surface[:, 1:] - surface[:, :-1]) / step
        change[:, :-1] += forward
        change[:, 1:] -= forward
    return change


def solve_lines(lower, diagonal, upper, right):
    diagonal, right = diagonal.copy(), right.copy()
    n = diagonal.shape[1]
    for k in range(1, n):
        factor = lower[:, k] / diagonal[:, k - 1]
        diagonal[:, k] -= factor * upper[:, k - 1]
        right[:, k] -= factor * right[:, k - 1]
    out = numpy.zeros_like(right)
    out[:, n - 1] = right[:, n - 1] / diagonal[:, n - 1]
    for k in range(n - 2, -1, -1):
        out[:, k] = (right[:, k] - upper[:, k] * out[:, k + 1]) / diagonal[:, k]
    return out


def sweep(bed, source, outlet, faces, spacing, dt, balance, axis):
    other = 1 - axis
    known = source + dt * explicit_part(bed, source, faces[other], spacing, other) + dt * balance(bed + source)
    implicit = faces[axis]
    scale = dt / (spacing[axis] * spacing[axis])
    if axis == 1:
        bed, known, outlet, implicit = bed.T, known.T, outlet.T, implicit.T
    ahead = numpy.zeros_like(known)
    behind = numpy.zeros_like(known)
    ahead[:, :-1] = implicit[:, :-1] * scale
    behind[:, 1:] = implicit[:, :-1] * scale
    known = known + ahead * (numpy.roll(bed, -1, axis=1) - bed) - behind * (bed - numpy.roll(bed, 1, axis=1))
    lower, upper, diagonal = -behind, -ahead, 1.0 + ahead + behind
    lower, upper = numpy.where(outlet, 0.0, lower), numpy.where(outlet, 0.0, upper)
    diagonal, known = numpy.where(outlet, 1.0, diagonal), numpy.where(outlet, 0.0, known)
    solved = numpy.where(outlet, 0.0, numpy.maximum(solve_lines(lower, diagonal, upper, known), 0.0))
    return solved.T if axis == 1 else solved


def shallow_ice(bed, start, outlet, stiffness, equilibrium_line, balance_gradient, most_accumulation, years, courant, most_step, most_steps, spacing):
    if not 0.0 < courant <= 0.25:
        raise ValueError(f"the courant number must be in (0, 0.25], got {courant}")
    bed = numpy.asarray(bed, dtype=numpy.float64)
    thickness = numpy.array(start, dtype=numpy.float64)
    outlet = numpy.asarray(outlet) > 0.0
    elapsed, steps = 0.0, 0
    smallest = min(spacing)

    def balance(surface):
        return numpy.minimum(balance_gradient * (surface - equilibrium_line), most_accumulation)

    while elapsed < years and steps < most_steps:
        corners, _, _ = corner_diffusivity(bed, thickness, stiffness, spacing)
        largest = float(corners.max(initial=0.0))
        dt = min(courant * smallest * smallest / largest if largest > 0.0 else most_step, most_step, years - elapsed)
        faces = face_diffusivities(corners)
        half = sweep(bed, thickness, outlet, faces, spacing, 0.5 * dt, balance, 0)
        thickness = sweep(bed, half, outlet, faces, spacing, 0.5 * dt, balance, 1)
        elapsed += dt
        steps += 1
    corners, slope_x, slope_y = corner_diffusivity(bed, thickness, stiffness, spacing)
    qx, qy = numpy.pad(corners * slope_x, 1), numpy.pad(corners * slope_y, 1)
    weight = numpy.pad(numpy.ones_like(corners), 1)
    total_x = qx[:-1, :-1] + qx[:-1, 1:] + qx[1:, :-1] + qx[1:, 1:]
    total_y = qy[:-1, :-1] + qy[:-1, 1:] + qy[1:, :-1] + qy[1:, 1:]
    count = weight[:-1, :-1] + weight[:-1, 1:] + weight[1:, :-1] + weight[1:, 1:]
    return thickness, numpy.sqrt(total_x * total_x + total_y * total_y) / count, steps
