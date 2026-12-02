"""Limits of the landform tool."""

from ...core.limit_base import MEMORY, PHYSICAL, TIME, limit

LEAST_LANDFORM_CELL = limit("least_landform_cell", 1.0, "m", PHYSICAL,
                            "Below a metre a cell is smaller than a dune slab or a talus block; finer detail belongs to the rocks and cover.")
MAX_LANDFORM_CELL = limit("landform_cell", 200.0, "m", PHYSICAL,
                          "Past 200 m a cell is wider than a glacial trough's floor or a beach, so the landform cannot show.")
LEAST_LANDFORM_SIDE = limit("least_landform_side", 65, "cells", PHYSICAL,
                            "Below 65 cells a side no drainage network, dune train or coastline has room to form.")
MAX_LANDFORM_SIDE = limit("landform_side", 1_025, "cells", TIME,
                          "The processes step every cell many times: rockfall avalanching and ice flow over a million cells pass the "
                          "judge's time per case.",
                          "a larger cell for a larger area")
MAX_LANDFORM_SIZE = limit("landform_size", 200_000.0, "m", PHYSICAL,
                          "A landform is grown whole at 1 025 cells a side of at most 200 m: 200 km holds a mountain massif with its valleys.")
MAX_EXPORT_TILES = limit("export_tiles", 256, "tiles", MEMORY,
                         "Every tile's grids are held at once to share one height range; 256 tiles of a million cells is about 8 GB.",
                         "several exports of fewer tiles")
