"""Quality profiles of the showcase scenes: `smoke` is small and fast, `final` is the full image.

BLENDWORKS_PROFILE sets the default profile (the plan recorder runs scripts without arguments). A script run as `blender -b --factory-startup --python <script> -- <out dir> [--profile smoke|final]` asks `load` for its
profile; the BLENDWORKS_SHOT_* and BLENDWORKS_DEVICE variables still override single values. The smoke profile also
lowers the tree detail through the variables the woodland reads when it is imported, so `load` runs before that import."""

import os
import sys

PROFILES = {
    "smoke": {"width": 320, "height": 180, "samples": 16, "seconds": 600.0, "device": "cpu", "cover": 0.05, "render": {"exr": True}, "quality": "test"},
    "final": {"width": 1600, "height": 900, "samples": 256, "seconds": 600.0, "device": "auto", "cover": 1.0, "render": {}, "quality": "final"},
}
CONVERGED = {"smoke": {"samples": 128, "noise_threshold": 0.0}, "final": {}}
TREES = {"smoke": {"BLENDWORKS_TREE_DETAIL": "0.25", "BLENDWORKS_TREE_VARIANTS": "1", "BLENDWORKS_TREE_PARALLEL": "0",
                   "BLENDWORKS_HORIZON_TREES": "0.1", "BLENDWORKS_HORIZON_FRAMES": "4", "BLENDWORKS_HORIZON_DETAIL": "64"}, "final": {}}


class Profile:
    def __init__(self, name, out, converged=False):
        self.name = name
        self.out = out
        values = dict(PROFILES[name], render=dict(PROFILES[name]["render"]))
        if converged:
            values.update({key: value for key, value in CONVERGED[name].items() if key in values})
            values["render"].update({key: value for key, value in CONVERGED[name].items() if key not in values})
        self.width = int(os.environ.get("BLENDWORKS_SHOT_WIDTH", values["width"]))
        self.height = int(os.environ.get("BLENDWORKS_SHOT_HEIGHT", values["height"]))
        self.samples = int(os.environ.get("BLENDWORKS_SHOT_SAMPLES", values["samples"]))
        self.seconds = float(os.environ.get("BLENDWORKS_SHOT_SECONDS", values["seconds"]))
        self.device = os.environ.get("BLENDWORKS_DEVICE", values["device"])
        self.cover = values["cover"]
        self.render = dict(values["render"])
        self.quality = values["quality"]

    def choose(self, smoke, final):
        return smoke if self.name == "smoke" else final

    def budget(self, full):
        return max(1000, int(full * self.cover))

    def shot(self, path, camera, **extra):
        return dict(path=path, camera=camera, width=self.width, height=self.height, samples=self.samples, time_limit=self.seconds,
                    device=self.device, preview=False, **self.render, **extra)


def load(folder, argv=None, converged=False):
    argv = list(sys.argv) if argv is None else list(argv)
    rest = argv[argv.index("--") + 1:] if "--" in argv else []
    name = os.environ.get("BLENDWORKS_PROFILE", "final")
    if "--profile" in rest:
        at = rest.index("--profile")
        name = rest[at + 1]
        del rest[at:at + 2]
    if name not in PROFILES:
        raise SystemExit(f"unknown profile {name}; use one of {', '.join(PROFILES)}")
    for key, value in TREES[name].items():
        os.environ.setdefault(key, value)
    out = os.path.abspath(rest[0] if rest else os.path.join(os.getcwd(), folder))
    return Profile(name, out, converged)
