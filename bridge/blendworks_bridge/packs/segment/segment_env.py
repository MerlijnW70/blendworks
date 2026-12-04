import json
import os
import shutil
import subprocess
import sys

from ...core.host_queue import SLOTS_VARIABLE, machine_directory

ENV_VARIABLE = "BLENDWORKS_SEGMENT_ENV"
MARKER = "blendworks-segment.json"
HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = os.path.join(HERE, "runner", "segment_runner.py")
MODELS = os.path.join(HERE, "segment_models.json")
SETUP_COMMAND = "npm run segment:setup"
NAMESPACE = ("unshare", "--user", "--map-root-user", "--net", "--")
PROBE_SECONDS = 20


def default_env(environ=None, platform=None, home=None):
    environ = dict(os.environ if environ is None else environ)
    environ.pop(SLOTS_VARIABLE, None)
    return os.path.join(os.path.dirname(machine_directory(environ, platform, home)), "segment-env")


def env_dir(environ=None):
    environ = os.environ if environ is None else environ
    requested = environ.get(ENV_VARIABLE, "").strip()
    return os.path.abspath(requested) if requested else default_env(environ)


def python_of(target, platform=None):
    platform = sys.platform if platform is None else platform
    return os.path.join(target, "Scripts", "python.exe") if platform == "win32" else os.path.join(target, "bin", "python")


def model_files_present(target, models):
    return all(os.path.isfile(os.path.join(target, "models", key, *entry["path"].split("/"))) for key, model in models.items() for entry in model["files"])


def installed(target=None):
    target = env_dir() if target is None else target
    marker = os.path.join(target, MARKER)
    if not (os.path.isfile(marker) and os.path.isfile(python_of(target))):
        return None
    with open(marker, encoding="utf-8") as handle:
        found = json.load(handle)
    if not model_files_present(target, found.get("models", {})):
        return None
    return dict(found, python=python_of(target), env=target, models_dir=os.path.join(target, "models"))


class Namespace:
    checked = None

    @classmethod
    def prefix(cls):
        if sys.platform != "linux" or shutil.which("unshare") is None:
            return ()
        if cls.checked is None:
            try:
                probe = subprocess.run([*NAMESPACE, "true"], capture_output=True, timeout=PROBE_SECONDS, check=False)
                cls.checked = probe.returncode == 0
            except (OSError, subprocess.SubprocessError):
                cls.checked = False
        return NAMESPACE if cls.checked else ()
