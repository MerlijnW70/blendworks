import json
import os
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "bridge"))

from blendworks_bridge.core import Handler, device

STUB_GPU = [{"backend": "OPTIX", "devices": ["Stub GPU"], "usable": True, "reason": ""}]


def call(handler, cmd, **args):
    reply = handler.handle({"id": 1, "cmd": cmd, "args": args})
    if not reply["ok"]:
        raise RuntimeError(f"{cmd} failed: {reply['error']}")
    return reply["result"]


def usable_or_stub():
    found = [probe for probe in device.probe_backends() if probe["usable"]]
    return found or STUB_GPU


def main():
    mode, marker = sys.argv[sys.argv.index("--") + 1:][:2]
    handler = Handler(tempfile.mkdtemp(prefix="blendworks-queue-probe-"), allow_python=False, desktop=False, autosave_seconds=None)
    if mode == "hold":
        call(handler, "new_scene")
        with open(marker, "w", encoding="utf-8") as handle:
            handle.write(str(os.getpid()))
        while True:
            time.sleep(0.5)
    probes = usable_or_stub()
    device.probe_backends = lambda: probes
    call(handler, "new_scene")
    call(handler, "add_primitive", type="cube")
    result = call(handler, "render_preview", resolution=64, samples=1, engine="cycles", device="auto")
    with open(marker, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"device": result["device"], "pid": os.getpid()}))


main()
