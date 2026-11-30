"""Ground cover contributions to the core: the cover a ground_cover call would grow, as occluders a camera predicts."""

from ...core import hooks
from .cover_occlusion import occluders

hooks.OCCLUDERS.add(10, occluders)
