import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
import venv

NUMPY = "numpy==2.3.4"
CPU_RUNTIME = "onnxruntime==1.32.0"
GPU_RUNTIME = "onnxruntime-gpu[cuda,cudnn]==1.32.0"
GPU_PLATFORMS = {("win32", "AMD64"), ("linux", "x86_64")}
MARKER = "blendworks-segment.json"
SOURCE = "https://huggingface.co/{repo}/resolve/{revision}/{path}"
CHUNK = 1 << 20
PROBE = "import onnxruntime, numpy; print(onnxruntime.__version__)"


def python_in(target):
    return os.path.join(target, "Scripts", "python.exe") if sys.platform == "win32" else os.path.join(target, "bin", "python")


def gpu_present():
    return (sys.platform, platform.machine()) in GPU_PLATFORMS and shutil.which("nvidia-smi") is not None


def packages(device):
    return [NUMPY, GPU_RUNTIME if device == "gpu" else CPU_RUNTIME]


def run(command):
    print("$ " + " ".join(command), flush=True)
    return subprocess.run(command, check=False).returncode


def digest(path):
    hashed = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            hashed.update(block)
    return hashed.hexdigest()


def verified(path, entry):
    return os.path.isfile(path) and os.path.getsize(path) == entry["bytes"] and digest(path) == entry["sha256"]


def download(url, path, entry):
    partial = path + ".part"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print(f"downloading {url} ({entry['bytes'] / 1e6:.0f} MB)", flush=True)
    with urllib.request.urlopen(url) as response, open(partial, "wb") as handle:
        shutil.copyfileobj(response, handle, CHUNK)
    if not verified(partial, entry):
        os.remove(partial)
        raise RuntimeError(f"{url} does not match its pinned sha256 {entry['sha256']}")
    os.replace(partial, path)


def fetch_models(target, models):
    recorded = {}
    for key, model in models.items():
        folder = os.path.join(target, "models", key)
        for entry in model["files"]:
            path = os.path.join(folder, *entry["path"].split("/"))
            if not verified(path, entry):
                download(SOURCE.format(repo=model["repo"], revision=model["revision"], path=entry["path"]), path, entry)
        recorded[key] = {name: model[name] for name in ("repo", "revision", "licence", "licence_url", "upstream", "files")}
    return recorded


def ready(marker, wanted, models):
    if not os.path.exists(marker):
        return False
    with open(marker, encoding="utf-8") as handle:
        found = json.load(handle)
    return found.get("packages") == wanted and found.get("models", {}).keys() == models.keys() and all(
        found["models"][key]["revision"] == model["revision"] for key, model in models.items())


def install_runtime(target, wanted):
    if not os.path.exists(python_in(target)):
        venv.EnvBuilder(with_pip=True, clear=False).create(target)
    python = python_in(target)
    status = run([python, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", *wanted])
    if status != 0:
        return status, None
    probe = subprocess.run([python, "-I", "-c", PROBE], capture_output=True, text=True, check=False)
    if probe.returncode != 0:
        sys.stderr.write(probe.stderr)
        return probe.returncode, None
    return 0, probe.stdout.strip()


def main(target, models_path, device=None):
    target = os.path.abspath(target)
    with open(models_path, encoding="utf-8") as handle:
        models = json.load(handle)
    device = device or ("gpu" if gpu_present() else "cpu")
    wanted = packages(device)
    marker = os.path.join(target, MARKER)
    if ready(marker, wanted, models):
        print(f"the segmentation environment in {target} is ready")
        return 0
    status, version = install_runtime(target, wanted)
    if status != 0:
        return status
    recorded = fetch_models(target, models)
    with open(marker, "w", encoding="utf-8") as handle:
        json.dump({"packages": wanted, "device": device, "onnxruntime": version, "models": recorded, "base": sys.executable}, handle, indent=1)
    print(f"the segmentation environment in {target} is ready: onnxruntime {version} ({device})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
