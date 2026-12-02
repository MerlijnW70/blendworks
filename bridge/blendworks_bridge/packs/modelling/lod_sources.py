"""Preparations that packs add around the meshes a level-of-detail build reads, entered in a fixed order."""

import contextlib

from ...core.hooks import Hook

LOD_PREPARATIONS = Hook("lod_preparations")


@contextlib.contextmanager
def prepared(objects):
    with contextlib.ExitStack() as stack:
        yield [stack.enter_context(preparation(objects)) for preparation in LOD_PREPARATIONS.contributions()]
