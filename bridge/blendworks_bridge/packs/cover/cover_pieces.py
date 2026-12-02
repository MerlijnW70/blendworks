import numpy

from .cover_kernels import triangle_gaps
from ..modelling.scatter_surface import DEGENERATE_AREA

FINEST_SPLIT = 12


class Pieces:
    def __init__(self, parent, corners, areas, gaps):
        self.parent = parent
        self.corners = corners
        self.areas = areas
        self.gaps = gaps
        self.seen = numpy.ones(len(parent))

    def __len__(self):
        return len(self.parent)

    def parent_weights(self, piece, inside):
        return numpy.einsum("ij,ijk->ik", inside, self.corners[piece])


def split_corners(split):
    rows = []
    step = 1.0 / split
    for i in range(split):
        for j in range(split - i):
            rows.append([(i, j), (i + 1, j), (i, j + 1)])
            if i + j + 1 < split:
                rows.append([(i + 1, j), (i + 1, j + 1), (i, j + 1)])
    grid = numpy.array(rows, dtype=float) * step
    return numpy.stack([1.0 - grid[..., 0] - grid[..., 1], grid[..., 0], grid[..., 1]], axis=-1)


def split_of(surface, gaps):
    sizes = numpy.max(numpy.linalg.norm(surface.corners - numpy.roll(surface.corners, 1, axis=1), axis=2), axis=1)
    wanted = numpy.ceil(sizes / numpy.maximum(gaps, sizes / FINEST_SPLIT + 1e-9))
    return numpy.clip(wanted, 1, FINEST_SPLIT).astype(int)


def view_pieces(surface, origins, gaps):
    usable = numpy.where(surface.areas > DEGENERATE_AREA, surface.areas, 0.0)
    splits = split_of(surface, gaps)
    parents, corners, areas, piece_gaps = [], [], [], []
    whole = splits == 1
    identity = numpy.eye(3)
    parents.append(numpy.nonzero(whole)[0])
    corners.append(numpy.broadcast_to(identity, (int(whole.sum()), 3, 3)))
    areas.append(usable[whole])
    piece_gaps.append(gaps[whole])
    for split in numpy.unique(splits[~whole]):
        chosen = numpy.nonzero(splits == split)[0]
        local = split_corners(int(split))
        parent = numpy.repeat(chosen, len(local))
        inside = numpy.tile(local, (len(chosen), 1, 1))
        world = numpy.einsum("pij,pjk->pik", inside, surface.corners[parent])
        parents.append(parent)
        corners.append(inside)
        areas.append(numpy.repeat(usable[chosen] / len(local), len(local)))
        piece_gaps.append(triangle_gaps(world, origins))
    return Pieces(numpy.concatenate(parents), numpy.concatenate(corners), numpy.concatenate(areas), numpy.concatenate(piece_gaps))


def piece_spheres(pieces, surface):
    world = numpy.einsum("pij,pjk->pik", pieces.corners, surface.corners[pieces.parent])
    centres = world.mean(axis=1)
    return centres, numpy.linalg.norm(world - centres[:, None, :], axis=2).max(axis=1)


def sphere_in_view(centres, radii, camera, scene, margin):
    matrix = numpy.array(camera.matrix_world.inverted())
    local = centres @ matrix[:3, :3].T + matrix[:3, 3]
    depth = -local[:, 2]
    frame = list(camera.data.view_frame(scene=scene))
    half = max(max(abs(corner.x) for corner in frame), max(abs(corner.y) for corner in frame)) * (1.0 + 2.0 * margin)
    if camera.data.type == "ORTHO":
        inside = (numpy.abs(local[:, 0]) <= half + radii) & (numpy.abs(local[:, 1]) <= half + radii)
        return inside & (depth > -radii)
    slope = half / -frame[0].z
    reach = radii * numpy.sqrt(1.0 + slope * slope)
    inside = (numpy.abs(local[:, 0]) - slope * depth <= reach) & (numpy.abs(local[:, 1]) - slope * depth <= reach)
    return inside & (depth > -radii)


def restrict_to_views(pieces, surface, cameras, scene, margin, slack):
    centres, radii = piece_spheres(pieces, surface)
    seen = numpy.zeros(len(pieces), dtype=bool)
    for camera in cameras:
        seen |= sphere_in_view(centres, radii + slack, camera, scene, margin)
    pieces.seen = seen.astype(float)
