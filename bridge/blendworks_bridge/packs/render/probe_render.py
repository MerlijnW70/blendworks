"""Small measuring renders of helper scenes on the best device the machine has, keeping their render data between frames."""

import bpy

from . import render_outputs
from ...core import device


def best_choice():
    return device.choose_device(device.requested_mode(None))


def still(scene):
    scene.render.use_persistent_data = True

    def work():
        bpy.ops.render.render(write_still=True, scene=scene.name)

    render_outputs.on_device(scene, best_choice(), None, work)


class OnBestDevice:
    def __init__(self, scene):
        self.scene = scene
        self.scope = None

    def __enter__(self):
        self.scope = device.DeviceScope(self.scene, best_choice())
        self.scope.__enter__()
        self.denoiser = render_outputs.DenoiserScope(self.scene, self.scope).__enter__()
        return self

    def __exit__(self, kind, error, trace):
        self.denoiser.__exit__(kind, error, trace)
        self.scope.__exit__(kind, error, trace)
        return False
