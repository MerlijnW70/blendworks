"""Dispatch of the terrain kernels to the native kernel library or the Python references."""

import ctypes
import os

import numpy

from ...core import kernel_loader
from . import terrain_diffusion, terrain_flood, terrain_flow, terrain_incision, terrain_lakes, terrain_order, terrain_thermal, terrain_threshold, terrain_dinf, terrain_avalanche, terrain_ice, terrain_runout, terrain_dunes
from .terrain_grid import EDGE_ALL, TerrainGrid
from .terrain_lakes import Lakes
from .terrain_order import Ordering

ENGINES = ("auto", "kernels", "python")
WIDTH_MFD = 8
DEFAULT_MAX_RATIO = 0.99
DEFAULT_PICARD = 3
PACK_SIGNATURES = {
    "bw_avalanche": [kernel_loader.GRID, kernel_loader.I64, kernel_loader.BUFFER, kernel_loader.BUFFER, kernel_loader.BUFFER, kernel_loader.F64, kernel_loader.F64,
                     kernel_loader.F64, kernel_loader.I64, kernel_loader.BUFFER, kernel_loader.OUT],
    "bw_run_blocks": [kernel_loader.GRID] + [kernel_loader.BUFFER] * 5 + [kernel_loader.F64, kernel_loader.F64, kernel_loader.I64, kernel_loader.BUFFER, kernel_loader.BUFFER],
    "bw_dunes": [kernel_loader.GRID] + [kernel_loader.BUFFER] * 5 + [kernel_loader.F64] * 6 + [kernel_loader.I64] * 4 + [kernel_loader.OUT],
    "bw_shallow_ice": [kernel_loader.GRID, kernel_loader.BUFFER, kernel_loader.BUFFER, kernel_loader.BUFFER] + [kernel_loader.F64] * 7
                      + [kernel_loader.I64, kernel_loader.BUFFER, kernel_loader.BUFFER, kernel_loader.OUT],
}


def default_threads():
    return max(1, min(4, os.cpu_count() or 1))


def chosen_kernels(engine):
    if engine not in ENGINES:
        raise ValueError(f"engine must be one of {', '.join(ENGINES)}, got {engine!r}")
    if engine == "python":
        return None
    found = kernel_loader.kernels()
    if found is None and (engine == "kernels" or kernel_loader.required()):
        return kernel_loader.require()
    return found


def threads_of(threads):
    return default_threads() if threads is None else int(threads)


def field(value, grid):
    value = numpy.asarray(value, dtype=numpy.float64)
    if value.ndim == 1 and value.size == grid.count:
        value = value.reshape(grid.shape)
    return numpy.ascontiguousarray(numpy.broadcast_to(value, grid.shape)).ravel()


def heights_of(heights):
    return numpy.ascontiguousarray(heights, dtype=numpy.float64)


def index_buffer(values, size):
    found = numpy.ascontiguousarray(values, dtype=numpy.int32).ravel()
    if found.size != size:
        raise ValueError(f"expected {size} values, got {found.size}")
    return found


def d8(heights, spacing=(1.0, 1.0), edges=EDGE_ALL, threads=None, engine="auto"):
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, spacing, edges)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_flow.d8(grid, heights)
    receivers = numpy.empty(grid.count, dtype=numpy.int32)
    resolved = kernel_loader.I64(0)
    found.call("bw_d8", kernel_loader.grid_spec(grid), threads_of(threads), kernel_loader.describe(heights), kernel_loader.describe(receivers), resolved)
    return receivers, resolved.value


def mfd(heights, exponent, spacing=(1.0, 1.0), edges=EDGE_ALL, threads=None, engine="auto"):
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, spacing, edges)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_flow.mfd(grid, heights, exponent)
    receivers = numpy.empty(grid.count * WIDTH_MFD, dtype=numpy.int32)
    shares = numpy.empty(grid.count * WIDTH_MFD)
    resolved = kernel_loader.I64(0)
    found.call("bw_mfd", kernel_loader.grid_spec(grid), threads_of(threads), kernel_loader.describe(heights), float(exponent), kernel_loader.describe(receivers), kernel_loader.describe(shares), resolved)
    return receivers, shares, resolved.value


def order(receivers, shape, width=1, threads=None, engine="auto"):
    grid = TerrainGrid(shape[0], shape[1])
    found = chosen_kernels(engine)
    if found is None:
        return terrain_order.order(grid, receivers, width)
    table = index_buffer(receivers, grid.count * int(width))
    placed = numpy.empty(grid.count, dtype=numpy.int32)
    level_start = numpy.empty(grid.count + 1, dtype=numpy.int32)
    donor_start = numpy.empty(grid.count + 1, dtype=numpy.int32)
    donors = numpy.empty(grid.count * int(width), dtype=numpy.int32)
    levels = kernel_loader.I64(0)
    found.call("bw_order", kernel_loader.grid_spec(grid), threads_of(threads), kernel_loader.describe(table), int(width), kernel_loader.describe(placed), kernel_loader.describe(level_start), kernel_loader.describe(donor_start), kernel_loader.describe(donors), levels)
    return Ordering(placed, level_start[: levels.value + 1], donor_start, donors[: donor_start[-1]], width)


def accumulate(ordering, weights, shares=None, threads=None, engine="auto"):
    count = len(ordering.order)
    weights = numpy.ascontiguousarray(weights, dtype=numpy.float64).ravel()
    found = chosen_kernels(engine)
    if found is None:
        return terrain_order.accumulate(ordering, weights, shares)
    shares = numpy.zeros(0) if shares is None else numpy.ascontiguousarray(shares, dtype=numpy.float64).ravel()
    total = numpy.empty(count)
    grid = TerrainGrid(1, count)
    found.call("bw_accumulate", kernel_loader.grid_spec(grid), threads_of(threads), ordering.width, kernel_loader.describe(shares), kernel_loader.describe(ordering.order), kernel_loader.describe(ordering.padded_level_start()), kernel_loader.describe(ordering.donor_start), kernel_loader.describe(ordering.donors), kernel_loader.describe(weights), kernel_loader.describe(total))
    return total


def incise(heights, receivers, ordering, area, erodibility, area_exponent, slope_exponent, dt, spacing=(1.0, 1.0), threads=None, engine="auto"):
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, spacing)
    area = field(area, grid)
    erodibility = field(erodibility, grid)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_incision.incise(grid, heights, receivers, ordering, area, erodibility, area_exponent, slope_exponent, dt).reshape(grid.shape)
    receivers = index_buffer(receivers, grid.count)
    solved = numpy.empty(grid.shape)
    found.call("bw_incise", kernel_loader.grid_spec(grid), threads_of(threads), kernel_loader.describe(heights), kernel_loader.describe(receivers), kernel_loader.describe(ordering.order), kernel_loader.describe(ordering.padded_level_start()), kernel_loader.describe(area), kernel_loader.describe(erodibility), float(area_exponent), float(slope_exponent), float(dt), kernel_loader.describe(solved))
    return solved


def route_lakes(heights, receivers, ordering, carve=True, spacing=(1.0, 1.0), edges=EDGE_ALL, threads=None, engine="auto"):
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, spacing, edges)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_lakes.route(grid, heights, receivers, ordering, carve)
    receivers = index_buffer(receivers, grid.count)
    routed, basin, lake = (numpy.empty(grid.count, dtype=numpy.int32) for _ in range(3))
    water = numpy.empty(grid.shape)
    spill, spill_to = (numpy.empty(grid.count + 1, dtype=numpy.int32) for _ in range(2))
    basins, lakes = kernel_loader.I64(0), kernel_loader.I64(0)
    describe = kernel_loader.describe
    found.call("bw_route_lakes", kernel_loader.grid_spec(grid), threads_of(threads), describe(heights), describe(receivers), describe(ordering.order), describe(ordering.padded_level_start()), int(bool(carve)), describe(routed), describe(basin), describe(lake), describe(water), describe(spill), describe(spill_to), basins, lakes)
    return Lakes(routed, basin, lake, water, spill, spill_to, basins.value, lakes.value)


def priority_flood(heights, epsilon=True, edges=EDGE_ALL, engine="auto"):
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, (1.0, 1.0), edges)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_flood.priority_flood(grid, heights, epsilon)
    filled = numpy.empty(grid.shape)
    raised = kernel_loader.I64(0)
    found.call("bw_priority_flood", kernel_loader.grid_spec(grid), kernel_loader.describe(heights), int(bool(epsilon)), kernel_loader.describe(filled), raised)
    return filled, raised.value


def dinf(heights, spacing=(1.0, 1.0), edges=EDGE_ALL, threads=None, engine="auto"):
    """D-infinity receivers (Tarboton 1997): a table of eight slots per cell with at most two receivers, and shares."""
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, spacing, edges)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_dinf.dinf(grid, heights)
    receivers = numpy.empty(grid.count * WIDTH_MFD, dtype=numpy.int32)
    shares = numpy.empty(grid.count * WIDTH_MFD)
    found.call("bw_dinf", kernel_loader.grid_spec(grid), threads_of(threads), kernel_loader.describe(heights), kernel_loader.describe(receivers), kernel_loader.describe(shares))
    return receivers, shares


def incise_many(heights, table, shares, ordering, area, erodibility, area_exponent, dt, spacing=(1.0, 1.0), threads=None, engine="auto"):
    """Implicit incision for n = 1 over several receivers per cell (the table's width comes from the ordering)."""
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, spacing)
    area = field(area, grid)
    erodibility = field(erodibility, grid)
    width = ordering.width
    found = chosen_kernels(engine)
    if found is None:
        return terrain_dinf.incise_many(grid, heights, table, shares, width, ordering, area, erodibility, area_exponent, dt)
    table = numpy.ascontiguousarray(table, dtype=numpy.int32).ravel()
    shares = numpy.ascontiguousarray(shares, dtype=numpy.float64).ravel()
    solved = numpy.empty(grid.shape)
    found.call("bw_incise_many", kernel_loader.grid_spec(grid), threads_of(threads), kernel_loader.describe(heights), kernel_loader.describe(table), kernel_loader.describe(shares), int(width), kernel_loader.describe(ordering.order), kernel_loader.describe(ordering.padded_level_start()), kernel_loader.describe(area), kernel_loader.describe(erodibility), float(area_exponent), float(dt), kernel_loader.describe(solved))
    return solved


def threshold(heights, tangent, spacing=(1.0, 1.0), edges=EDGE_ALL, engine="auto"):
    """Threshold hillslopes: the surface lowered until no cell stands above a neighbour by more than its critical
    tangent times their distance. Returns the surface and the number of cells lowered."""
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, spacing, edges)
    tangent = field(tangent, grid)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_threshold.threshold(grid, heights, tangent)
    out = numpy.empty(grid.shape)
    lowered = kernel_loader.I64(0)
    found.call("bw_threshold", kernel_loader.grid_spec(grid), kernel_loader.describe(heights), kernel_loader.describe(tangent), kernel_loader.describe(out), lowered)
    return out, lowered.value


def diffuse(heights, diffusivity, dt, spacing=(1.0, 1.0), edges=EDGE_ALL, critical_slope=None, max_ratio=DEFAULT_MAX_RATIO, iterations=DEFAULT_PICARD, threads=None, engine="auto"):
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, spacing, edges)
    diffusivity = field(diffusivity, grid)
    critical = None if critical_slope is None else (float(critical_slope), float(max_ratio), int(iterations))
    if critical is not None and not (numpy.isfinite(critical[0]) and critical[0] > 0.0):
        raise ValueError(f"the critical slope must be finite and above 0, got {critical_slope}")
    found = chosen_kernels(engine)
    if found is None:
        return terrain_diffusion.diffuse(grid, heights, diffusivity, float(dt), critical)
    out = numpy.empty(grid.shape)
    slope, ratio, picard = critical if critical is not None else (0.0, 0.0, 0)
    found.call("bw_diffuse", kernel_loader.grid_spec(grid), threads_of(threads), kernel_loader.describe(heights), kernel_loader.describe(diffusivity), float(dt), slope, ratio, picard, kernel_loader.describe(out))
    return out


def slide(heights, tangent, rate=0.5, iterations=1, spacing=(1.0, 1.0), edges=EDGE_ALL, threads=None, engine="auto"):
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, spacing, edges)
    tangent = field(tangent, grid)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_thermal.slide(grid, heights, tangent, float(rate), int(iterations))
    out = numpy.empty(grid.shape)
    found.call("bw_slide", kernel_loader.grid_spec(grid), threads_of(threads), kernel_loader.describe(heights), kernel_loader.describe(tangent), float(rate), int(iterations), kernel_loader.describe(out))
    return out


def settle(heights, tangent, weight, margin, rate=0.5, iterations=1, spacing=(1.0, 1.0), edges=EDGE_ALL, sweep=None, threads=None, engine="auto"):
    """Thermal slides with a weight per cell and a stop once the largest excess is at most margin, in the sweep order with
    that diagonal step when sweep is given: (heights, iterations run, stopped by the margin)."""
    heights = heights_of(heights)
    grid = TerrainGrid.of(heights, spacing, edges)
    tangent = field(tangent, grid)
    weight = field(weight, grid)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_thermal.settle(grid, heights, tangent, float(rate), int(iterations), weight, float(margin), None if sweep is None else float(sweep))
    out = numpy.empty(grid.shape)
    done = kernel_loader.I64(0)
    settled = kernel_loader.I64(0)
    found.call("bw_settle", kernel_loader.grid_spec(grid), threads_of(threads), kernel_loader.describe(heights), kernel_loader.describe(tangent), kernel_loader.describe(weight), float(rate), int(iterations), float(margin), 0.0 if sweep is None else float(sweep), kernel_loader.describe(out), done, settled)
    return out, done.value, bool(settled.value)


def bound(core):
    for name, argtypes in PACK_SIGNATURES.items():
        if name not in core.functions:
            function = getattr(core.handle, name)
            function.argtypes = argtypes
            function.restype = ctypes.c_int32
            core.functions[name] = function
    return core


def avalanche(bedrock, debris, kept, tangent, share, tolerance, iterations, spacing=(1.0, 1.0), edges=0, threads=None, engine="auto"):
    bedrock = heights_of(bedrock)
    grid = TerrainGrid.of(bedrock, spacing, edges)
    debris = field(debris, grid)
    kept = field(kept, grid)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_avalanche.avalanche(grid, bedrock, debris, kept, float(tangent), float(share), float(tolerance), int(iterations))
    out = numpy.empty(grid.shape)
    done = kernel_loader.I64(0)
    bound(found).call("bw_avalanche", kernel_loader.grid_spec(grid), threads_of(threads), kernel_loader.describe(bedrock), kernel_loader.describe(debris), kernel_loader.describe(kept),
                      float(tangent), float(share), float(tolerance), int(iterations), kernel_loader.describe(out), done)
    return out, done.value


def shallow_ice(bed, start, outlet, stiffness, equilibrium_line, balance_gradient, most_accumulation, years, courant, most_step, most_steps, spacing=(1.0, 1.0), engine="auto"):
    bed = heights_of(bed)
    grid = TerrainGrid.of(bed, spacing, 0)
    start, outlet = field(start, grid), field(outlet, grid)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_ice.shallow_ice(bed, start.reshape(grid.shape), outlet.reshape(grid.shape), stiffness, equilibrium_line, balance_gradient,
                                       most_accumulation, years, courant, most_step, most_steps, spacing)
    thickness, flux = numpy.empty(grid.shape), numpy.empty(grid.shape)
    steps = kernel_loader.I64(0)
    bound(found).call("bw_shallow_ice", kernel_loader.grid_spec(grid), kernel_loader.describe(bed), kernel_loader.describe(start), kernel_loader.describe(outlet),
                      float(stiffness), float(equilibrium_line), float(balance_gradient), float(most_accumulation), float(years), float(courant), float(most_step),
                      int(most_steps), kernel_loader.describe(thickness), kernel_loader.describe(flux), steps)
    return thickness, flux, steps.value


def run_blocks(surface, target, steep, starts, friction, gravity, impact_kept, most_steps, spacing=(1.0, 1.0), engine="auto"):
    surface = heights_of(surface)
    grid = TerrainGrid.of(surface, spacing, 0)
    target = index_buffer(target, grid.count)
    starts = numpy.ascontiguousarray(starts, dtype=numpy.int32)
    friction = numpy.ascontiguousarray(friction, dtype=numpy.float64)
    steep = field(numpy.asarray(steep, dtype=numpy.float64), grid)
    found = chosen_kernels(engine)
    if found is None:
        return terrain_runout.run_blocks(surface, target, steep, starts, friction, gravity, impact_kept, most_steps, spacing)
    stops = numpy.empty(starts.size, dtype=numpy.int32)
    travelled = numpy.empty(starts.size)
    bound(found).call("bw_run_blocks", kernel_loader.grid_spec(grid), kernel_loader.describe(surface), kernel_loader.describe(target), kernel_loader.describe(steep),
                      kernel_loader.describe(starts), kernel_loader.describe(friction), float(gravity), float(impact_kept), int(most_steps),
                      kernel_loader.describe(stops), kernel_loader.describe(travelled))
    return stops, travelled


def dune_field(ground, sand, plants, law, spacing, engine="auto"):
    ground = heights_of(ground)
    grid = TerrainGrid.of(ground, spacing, 0)
    found = chosen_kernels(engine)
    plants = field(plants, grid)
    if found is None:
        out, moved = terrain_dunes.dune_field(grid.rows, grid.columns, spacing[0], ground.ravel().tolist(), field(sand, grid).tolist(), plants.tolist(), law)
        return numpy.array(out).reshape(grid.shape), moved
    out = numpy.array(field(sand, grid))
    hops = numpy.ascontiguousarray(law["hops"], dtype=numpy.int32)
    shares = numpy.ascontiguousarray(law["shares"], dtype=numpy.float64)
    moved = kernel_loader.I64(0)
    bound(found).call("bw_dunes", kernel_loader.grid_spec(grid), kernel_loader.describe(ground), kernel_loader.describe(out), kernel_loader.describe(plants),
                      kernel_loader.describe(hops), kernel_loader.describe(shares), float(law["slab"]), float(law["shadow_tangent"]), float(law["repose_tangent"]),
                      float(law["settle_sand"]), float(law["settle_bare"]), float(law["held_cover"]), int(law["picks"]), int(law["seed"]), int(law["reach"]),
                      int(law["most_hops"]), moved)
    return out.reshape(grid.shape), moved.value
