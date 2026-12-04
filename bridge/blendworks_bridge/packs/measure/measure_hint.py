import numpy

from .measure_segment import segment

SEARCH_PIXELS = 600_000
MARGIN_SHARE = 0.04


def shrunk(photo, factor):
    rows, columns = (photo.shape[0] // factor) * factor, (photo.shape[1] // factor) * factor
    return photo[:rows, :columns].reshape(rows // factor, factor, columns // factor, factor, 3).mean(axis=(1, 3))


def crop_from_point(photo, point, method):
    height, width = photo.shape[:2]
    x, y = point
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError(f"the point {list(point)} lies outside the {width}x{height} px photograph")
    factor = max(1, int(numpy.ceil(numpy.sqrt(height * width / SEARCH_PIXELS))))
    small = shrunk(photo, factor)
    at = [x / factor, y / factor]
    mask, _ = segment(small, (0, 0, small.shape[1], small.shape[0]), method, point=at)
    rows, columns = numpy.nonzero(mask)
    if not len(rows):
        raise ValueError(f"no object was found around the point {list(point)}; give a crop box instead")
    margin = MARGIN_SHARE * max(rows.max() - rows.min(), columns.max() - columns.min()) * factor
    box = [columns.min() * factor - margin, rows.min() * factor - margin, (columns.max() + 1) * factor + margin, (rows.max() + 1) * factor + margin]
    return [max(0.0, box[0]), max(0.0, box[1]), min(float(width), box[2]), min(float(height), box[3])]
