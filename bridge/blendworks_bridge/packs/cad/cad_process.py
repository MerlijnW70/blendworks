import json
import os
import subprocess
import time

import numpy

from .cad_env import RUNNER, SETUP_COMMAND, Namespace, env_dir, installed
from .cad_errors import cad_error
from .cad_vocabulary import FINISHES, KINDS, MATERIALS
from .limits_cad import ANGULAR_TOLERANCE, FINEST_TOLERANCE, OUTPUT_TAIL, RELATIVE_TOLERANCE

CLEAN_ENV = ("SYSTEMROOT", "SystemRoot", "WINDIR", "TEMP", "TMP", "PATH", "LANG", "LC_ALL")


def child_env(workspace):
    env = {key: os.environ[key] for key in CLEAN_ENV if key in os.environ}
    env.update({"HOME": workspace, "USERPROFILE": workspace, "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": workspace,
                "OMP_NUM_THREADS": "1", "MPLBACKEND": "Agg"})
    return env


def request_of(workspace, source, out, step, args, measurements):
    return {"source": source, "workspace": workspace, "out": out, "step": step, "memory_bytes": int(args["memory_mb"]) * 1024 * 1024,
            "linear_tolerance": args["tolerance"], "relative_tolerance": RELATIVE_TOLERANCE, "finest_tolerance": FINEST_TOLERANCE,
            "angular_tolerance": ANGULAR_TOLERANCE, "materials": list(MATERIALS), "kinds": list(KINDS), "finishes": list(FINISHES),
            "network": "namespace and audited" if Namespace.prefix() else "audited",
            "measurements": {name: {"kind": entry["kind"], "result": entry["result"]} for name, entry in measurements.items()}}


def environment():
    found = installed()
    if found is None:
        raise cad_error("cad_environment", f"no CAD environment in {env_dir()}; run {SETUP_COMMAND} once (it installs CadQuery into its own environment)")
    return found


def tail(text):
    return text[-OUTPUT_TAIL:] if text else ""


def launched(command, workspace, seconds):
    began = time.perf_counter()
    try:
        done = subprocess.run(command, cwd=workspace, env=child_env(workspace), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                              timeout=seconds, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    except subprocess.TimeoutExpired as expired:
        output = expired.stdout.decode(errors="replace") if isinstance(expired.stdout, bytes) else expired.stdout or ""
        raise cad_error("cad_timeout", f"the model ran longer than its time limit of {seconds:g} s and was stopped", got=tail(output) or None) from None
    return done, time.perf_counter() - began


def launched_runner(workspace, out, request, seconds):
    found = environment()
    os.makedirs(out, exist_ok=True)
    result_path = os.path.join(out, "result.json")
    if os.path.exists(result_path):
        os.remove(result_path)
    request_path = os.path.join(out, "request.json")
    with open(request_path, "w", encoding="utf-8") as handle:
        json.dump(request, handle)
    command = [*Namespace.prefix(), found["python"], "-I", "-B", RUNNER, request_path]
    done, elapsed = launched(command, workspace, seconds)
    if not os.path.isfile(result_path):
        output = tail((done.stdout or "") + (done.stderr or ""))
        if "MemoryError" in output or "bad_alloc" in output:
            raise cad_error("cad_memory", "the model ran out of its memory limit", got=output)
        raise cad_error("cad_crash", f"the CAD process exited with code {done.returncode} and no result", got=output)
    with open(result_path, encoding="utf-8") as handle:
        result = json.load(handle)
    result["printed"] = tail(done.stdout)
    result["process_seconds"] = round(elapsed, 3)
    if not result["ok"]:
        error = result["error"]
        raise cad_error(error["code"], error["message"], error.get("line"))
    return result


def run_model(workspace, source, out, step, args, measurements=None):
    if os.path.exists(os.path.join(out, "meshes.npz")):
        os.remove(os.path.join(out, "meshes.npz"))
    result = launched_runner(workspace, out, request_of(workspace, source, out, step, args, measurements or {}), float(args["time_limit"]))
    with numpy.load(os.path.join(out, "meshes.npz")) as stored:
        meshes = [(stored[f"v{index}"], stored[f"t{index}"]) for index in range(len(result["parts"]))]
    return result, meshes


def exact_overlaps(workspace, out, args):
    def volumes(pairs):
        request = {"mode": "overlaps", "workspace": workspace, "out": out, "pairs": [[int(a), int(b)] for a, b in pairs],
                   "memory_bytes": int(args["memory_mb"]) * 1024 * 1024, "network": "namespace and audited" if Namespace.prefix() else "audited"}
        return launched_runner(workspace, out, request, float(args["time_limit"]))["volumes"]
    return volumes
