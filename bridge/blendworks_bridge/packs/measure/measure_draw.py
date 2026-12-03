import numpy

FRAME = 30
RED = (1.0, 0.1, 0.1)
MAGENTA = (1.0, 0.0, 1.0)
GREEN = (0.1, 1.0, 0.2)
CYAN = (0.0, 1.0, 1.0)
ORANGE = (1.0, 0.55, 0.0)
BLUE = (0.2, 0.4, 1.0)
TINT = (1.0, 0.8, 0.0)


class Canvas:
    def __init__(self, photo, crop):
        height, width = photo.shape[:2]
        self.x0, self.y0 = max(0, crop[0] - FRAME), max(0, crop[1] - FRAME)
        self.x1, self.y1 = min(width, crop[2] + FRAME), min(height, crop[3] + FRAME)
        self.pixels = photo[self.y0:self.y1, self.x0:self.x1].copy()

    def tint(self, mask, colour=TINT, amount=0.25):
        region = mask[self.y0:self.y1, self.x0:self.x1]
        self.pixels[region] = self.pixels[region] * (1.0 - amount) + numpy.asarray(colour) * amount

    def stamp(self, points, colour, radius):
        points = numpy.asarray(points, dtype=float).reshape(-1, 2) - [self.x0, self.y0]
        span = int(numpy.ceil(radius))
        offsets = [(dx, dy) for dy in range(-span, span + 1) for dx in range(-span, span + 1) if dx * dx + dy * dy <= radius * radius + 0.25]
        height, width = self.pixels.shape[:2]
        for dx, dy in offsets:
            x = numpy.rint(points[:, 0] + dx).astype(int)
            y = numpy.rint(points[:, 1] + dy).astype(int)
            inside = (x >= 0) & (x < width) & (y >= 0) & (y < height)
            self.pixels[y[inside], x[inside]] = colour

    def dot(self, point, colour, radius=1.0):
        self.stamp([point], colour, radius)

    def line(self, points, colour, radius=1.0, closed=False):
        points = numpy.asarray(points, dtype=float)
        if closed:
            points = numpy.vstack([points, points[:1]])
        samples = [a + (b - a) * t for a, b in zip(points, points[1:]) for t in numpy.linspace(0.0, 1.0, max(2, int(numpy.hypot(*(b - a)) * 2.0)))]
        if samples:
            self.stamp(samples, colour, radius)

    def box(self, crop, colour=CYAN):
        x0, y0, x1, y1 = crop
        self.line([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], colour, 0.5, closed=True)
