import contextlib
import io
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import run

import numpy
from terrain_helpers import kernels_ready, grid_cases, raises, same_bits

from blendworks_bridge.core import kernel_loader
from blendworks_bridge.packs.terrain import terrain_kernels as kernels
from blendworks_bridge.packs.terrain.terrain_grid import TerrainGrid


@contextlib.contextmanager
def fresh_state(**environment):
    saved_state = dict(kernel_loader.STATE)
    saved_marker = dict(kernel_loader.MARKER)
    saved_environment = {key: os.environ.get(key) for key in environment}
    kernel_loader.STATE.clear()
    kernel_loader.MARKER["path"] = Path(missing_library())
    os.environ.update(environment)
    try:
        yield
    finally:
        kernel_loader.STATE.clear()
        kernel_loader.STATE.update(saved_state)
        kernel_loader.MARKER.update(saved_marker)
        for key, value in saved_environment.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def missing_library():
    return os.path.join(tempfile.mkdtemp(), "absent", kernel_loader.library_name())


def test_the_library_is_looked_up_where_npm_run_build_puts_it_or_where_either_variable_name_says(bridge):
    expected = Path(__file__).resolve().parents[2] / "kernels" / "target" / "release" / kernel_loader.library_name()
    assert kernel_loader.default_path() == expected
    assert kernel_loader.library_name("win32") == "blendworks_kernels.dll" and kernel_loader.library_name("linux") == "libblendworks_kernels.so"
    assert kernel_loader.configured_path({"BLENDWORKS_KERNELS_LIB": "/x/core.so"}) == Path("/x/core.so")
    assert kernel_loader.configured_path({"BLENDWORKS_NATIVE_LIB": "/x/old.so"}) == Path("/x/old.so")
    assert kernel_loader.configured_path({"BLENDWORKS_KERNELS_LIB": "/x/new.so", "BLENDWORKS_NATIVE_LIB": "/x/old.so"}) == Path("/x/new.so")


def test_a_missing_kernel_library_falls_back_to_the_python_reference_with_one_stated_reason(bridge):
    missing = missing_library()
    errors = io.StringIO()
    heights, spacing, edges = grid_cases()["pits"]
    with fresh_state(BLENDWORKS_KERNELS_LIB=missing, BLENDWORKS_KERNELS="off"), contextlib.redirect_stderr(errors):
        assert kernel_loader.kernels() is None and kernel_loader.kernels() is None
        receivers, _ = kernels.d8(heights, spacing, edges)
        filled, _ = kernels.priority_flood(heights, True, edges)
        status = kernel_loader.status()
    lines = [line for line in errors.getvalue().splitlines() if line.startswith("blendworks:")]
    assert len(lines) == 1, errors.getvalue()
    assert missing in lines[0] and "Python reference" in lines[0] and "npm run build" in lines[0]
    assert status["loaded"] is False and missing in status["reason"]
    same_bits(receivers, kernels.d8(heights, spacing, edges, engine="python")[0])
    same_bits(filled, kernels.priority_flood(heights, True, edges, engine="python")[0])


def test_a_file_that_is_not_a_library_is_reported_with_its_cause(bridge):
    broken = Path(tempfile.mkdtemp()) / kernel_loader.library_name()
    broken.write_bytes(b"this is not a shared library")
    found, reason = kernel_loader.load(broken)
    assert found is None and str(broken) in reason and "failed to load" in reason


def test_where_the_kernel_library_is_required_a_missing_kernel_library_is_an_error_not_a_fallback(bridge):
    heights = numpy.arange(12.0).reshape(3, 4)
    with fresh_state(BLENDWORKS_KERNELS_LIB=missing_library(), BLENDWORKS_KERNELS="require"), contextlib.redirect_stderr(io.StringIO()):
        assert kernel_loader.required()
        error = raises(kernels.d8, heights)
        assert isinstance(error, kernel_loader.KernelsMissing) and "required" in str(error)
        kernels.d8(heights, engine="python")
    with fresh_state(BLENDWORKS_KERNELS_LIB=missing_library(), BLENDWORKS_KERNELS="off"), contextlib.redirect_stderr(io.StringIO()):
        assert not kernel_loader.required()
        assert isinstance(raises(kernels.d8, heights, engine="kernels"), kernel_loader.KernelsMissing)
    assert kernel_loader.required({"BLENDWORKS_KERNELS": "require"}, Path(missing_library()))
    assert not kernel_loader.required({}, Path(missing_library()))


def test_the_image_marker_makes_the_kernel_library_mandatory_and_it_loads(bridge):
    if kernel_loader.REQUIRED_MARKER.is_file():
        assert kernel_loader.required()
        assert kernel_loader.kernels() is not None, f"the judge image requires the native kernel library: {kernel_loader.STATE.get('reason')}"
    else:
        print(f"skip: {kernel_loader.REQUIRED_MARKER} exists only in the judge image")
    assert kernels.chosen_kernels("python") is None
    assert isinstance(raises(kernels.chosen_kernels, "fast"), ValueError)


def test_the_kernel_library_reads_and_writes_the_callers_numpy_buffers_in_place(bridge):
    if not kernels_ready():
        return
    found = kernel_loader.kernels()
    heights = numpy.ascontiguousarray(grid_cases()["random"][0])
    grid = TerrainGrid.of(heights)
    receivers = numpy.full(grid.count, -7, dtype=numpy.int32)
    described = kernel_loader.describe(receivers)
    assert described.data == receivers.ctypes.data and described.len == receivers.size
    found.call("bw_d8", kernel_loader.grid_spec(grid), 2, kernel_loader.describe(heights), described, kernel_loader.I64(0))
    same_bits(receivers, kernels.d8(heights, engine="python")[0])
    strided = numpy.zeros(grid.count * 2, dtype=numpy.int32)[::2]
    error = raises(found.call, "bw_d8", kernel_loader.grid_spec(grid), 2, kernel_loader.describe(heights), kernel_loader.describe(strided), kernel_loader.I64(0))
    assert "C-contiguous" in str(error) and not strided.any()


run(globals())
