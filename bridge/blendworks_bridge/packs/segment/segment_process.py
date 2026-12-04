import json
import os
import subprocess
import time

import numpy

from .limits_segment import OUTPUT_TAIL
from .segment_env import RUNNER, SETUP_COMMAND, Namespace, env_dir, installed
from .segment_errors import segment_error

CLEAN_ENV = ("SYSTEMROOT", "SystemRoot", "WINDIR", "TEMP", "TMP", "PATH", "LANG", "LC_ALL", "CUDA_VISIBLE_DEVICES")
STALE = ("result.json", "matte.npy", "prompted.npz")


def environment():
    found = installed()
    if found is None:
        raise segment_error("segment_environment", f"no segmentation runtime in {env_dir()}; run {SETUP_COMMAND} once (it installs ONNX Runtime and the pinned models into their own environment)")
    return found


def child_env(folder):
    env = {key: os.environ[key] for key in CLEAN_ENV if key in os.environ}
    env.update({"HOME": folder, "USERPROFILE": folder, "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": folder})
    return env


def tail(text):
    return text[-OUTPUT_TAIL:] if text else ""


def launched(command, folder, seconds):
    began = time.perf_counter()
    try:
        done = subprocess.run(command, cwd=folder, env=child_env(folder), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                              timeout=seconds, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    except subprocess.TimeoutExpired:
        raise segment_error("segment_timeout", f"the models ran longer than the time limit of {seconds:g} s and were stopped") from None
    return done, time.perf_counter() - began


def clear(folder):
    os.makedirs(folder, exist_ok=True)
    for stale in STALE:
        path = os.path.join(folder, stale)
        if os.path.exists(path):
            os.remove(path)


def run_models(folder, photo_bytes, hint, parts, device, seconds):
    found = environment()
    clear(folder)
    photo_path = os.path.join(folder, "photo.npy")
    numpy.save(photo_path, photo_bytes)
    request = {"photo": photo_path, "out": folder, "models": found["models_dir"], "hint": hint, "parts": parts, "device": device}
    request_path = os.path.join(folder, "request.json")
    with open(request_path, "w", encoding="utf-8") as handle:
        json.dump(request, handle)
    command = [*Namespace.prefix(), found["python"], "-I", "-B", RUNNER, request_path]
    try:
        done, elapsed = launched(command, folder, seconds)
    finally:
        os.remove(photo_path)
    result_path = os.path.join(folder, "result.json")
    if not os.path.isfile(result_path):
        raise segment_error("segment_crash", f"the segmentation process exited with code {done.returncode} and no result", got=tail((done.stdout or "") + (done.stderr or "")))
    with open(result_path, encoding="utf-8") as handle:
        result = json.load(handle)
    if not result["ok"]:
        raise segment_error(result["error"]["code"], result["error"]["message"])
    matte = numpy.load(os.path.join(folder, "matte.npy"))
    with numpy.load(os.path.join(folder, "prompted.npz")) as stored:
        prompted = stored["object"]
        part_masks = [stored[f"part{index}"] for index in range(len(parts))]
    for stale in STALE:
        os.remove(os.path.join(folder, stale))
    os.remove(request_path)
    result.update(process_seconds=round(elapsed, 3), isolation="namespace and audited" if Namespace.prefix() else "audited",
                  device_found=found.get("device"), env=found["env"])
    return result, matte, prompted, part_masks
