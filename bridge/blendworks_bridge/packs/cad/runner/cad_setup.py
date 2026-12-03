import json
import os
import subprocess
import sys
import venv

PINNED = ("cadquery==2.8.0", "cadquery-ocp==7.9.3.1.1")
MARKER = "blendworks-cad.json"
PROBE = "import cadquery, numpy, sys; print(cadquery.__version__)"


def python_in(target):
    return os.path.join(target, "Scripts", "python.exe") if sys.platform == "win32" else os.path.join(target, "bin", "python")


def run(command):
    print("$ " + " ".join(command), flush=True)
    return subprocess.run(command, check=False).returncode


def main(target):
    target = os.path.abspath(target)
    marker = os.path.join(target, MARKER)
    if os.path.exists(marker):
        with open(marker, encoding="utf-8") as handle:
            if json.load(handle).get("packages") == list(PINNED):
                print(f"the CAD environment in {target} is ready")
                return 0
    if not os.path.exists(python_in(target)):
        venv.EnvBuilder(with_pip=True, clear=False).create(target)
    python = python_in(target)
    status = run([python, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", *PINNED])
    if status != 0:
        return status
    probe = subprocess.run([python, "-I", "-c", PROBE], capture_output=True, text=True, check=False)
    if probe.returncode != 0:
        sys.stderr.write(probe.stderr)
        return probe.returncode
    with open(marker, "w", encoding="utf-8") as handle:
        json.dump({"packages": list(PINNED), "cadquery": probe.stdout.strip(), "base": sys.executable}, handle)
    print(f"the CAD environment in {target} is ready: cadquery {probe.stdout.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
