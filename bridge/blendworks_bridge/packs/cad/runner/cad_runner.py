import importlib.util
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from cad_guard import Guard, Refused, wrap_cad_files
from cad_memory import limit_memory
import cad_parts
from cad_exact import exact, save_solids
from cad_measured import Measured, MeasurementError


class ContractError(Exception):
    def __init__(self, message, line=None):
        super().__init__(message)
        self.line = line


def read_request(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_result(out, result):
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle)


def line_in(source, error):
    if isinstance(error, SyntaxError) and error.filename and os.path.samefile(error.filename, source):
        return error.lineno
    found = None
    for frame in traceback.extract_tb(error.__traceback__):
        if os.path.normcase(os.path.abspath(frame.filename)) == os.path.normcase(os.path.abspath(source)):
            found = frame.lineno
    return found


def failure(code, message, line=None):
    return {"ok": False, "error": {"code": code, "message": message, "line": line}}


def classified(source, error):
    line = line_in(source, error)
    if isinstance(error, Refused):
        return failure("cad_network" if error.kind == "network" else "cad_path" if error.kind == "path" else "cad_process", str(error), line)
    if isinstance(error, MemoryError):
        return failure("cad_memory", "the model ran out of its memory limit", line)
    if isinstance(error, SyntaxError):
        return failure("cad_syntax", f"{type(error).__name__}: {error.msg}", line)
    if isinstance(error, MeasurementError):
        return failure("cad_measurement", str(error), line)
    if isinstance(error, ContractError):
        return failure("cad_contract", str(error), error.line if error.line is not None else line)
    return failure("cad_exception", f"{type(error).__name__}: {error}", line)


def load_model(source, measurements):
    spec = importlib.util.spec_from_file_location("cad_model", source)
    module = importlib.util.module_from_spec(spec)
    module.measured = Measured(measurements)
    spec.loader.exec_module(module)
    return module


def build(request):
    began = time.perf_counter()
    model = load_model(request["source"], request.get("measurements", {}))
    loaded = time.perf_counter()
    parts, connections, materials, colors, finishes = cad_parts.contract(model, request, ContractError)
    shaped = time.perf_counter()
    records, arrays = cad_parts.measured(parts, materials, request)
    meshed = time.perf_counter()
    cad_parts.save_meshes(os.path.join(request["out"], "meshes.npz"), arrays)
    cad_parts.save_step(parts, request["step"])
    save_solids(parts, request["out"])
    saved = time.perf_counter()
    seconds = {"model": loaded - began, "parts": shaped - loaded, "mesh": meshed - shaped, "step": saved - meshed}
    return {"ok": True, "parts": records, "connections": connections, "colors": colors, "finishes": finishes, "assumptions": model.measured.assumed, "seconds": {key: round(value, 3) for key, value in seconds.items()}}


def main():
    request = read_request(sys.argv[1])
    memory = limit_memory(int(request["memory_bytes"]))
    os.chdir(request["workspace"])
    import cadquery
    import numpy
    guard = Guard(request["workspace"], [sys.prefix, sys.base_prefix, sys.exec_prefix, HERE, os.path.dirname(numpy.__file__), os.path.dirname(cadquery.__file__)])
    wrap_cad_files(cadquery, guard)
    guard.arm()
    try:
        result = exact(request) if request.get("mode") == "overlaps" else build(request)
    except (Exception, SystemExit) as error:
        result = classified(request.get("source", ""), error)
    result["isolation"] = {"memory": memory, "files": "audited", "network": request.get("network", "audited")}
    write_result(request["out"], result)


if __name__ == "__main__":
    main()
