"""Scene detail that packs add for the camera of a final render, entered in a fixed order while the frame renders."""

import contextlib

from ...core.hooks import Hook

RENDER_DETAILS = Hook("render_details")


@contextlib.contextmanager
def entered(scene, view_layer, camera, active):
    with contextlib.ExitStack() as stack:
        yield [stack.enter_context(detail(scene, view_layer, camera, active)) for detail in RENDER_DETAILS.contributions()]
