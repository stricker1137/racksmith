from itertools import product
from math import cos, sin


def corners(part):
    """Return the eight rotated corners of a manifest box in rack coordinates."""
    angles = part.rotation
    co = [cos(value) for value in angles]
    si = [sin(value) for value in angles]
    for sx, sy, sz in product((-0.5, 0.5), repeat=3):
        x, y, z = (scale * dimension for scale, dimension in zip((sx, sy, sz), part.dimensions))
        x, y = co[2] * x - si[2] * y, si[2] * x + co[2] * y
        x, z = co[1] * x + si[1] * z, -si[1] * x + co[1] * z
        y, z = co[0] * y - si[0] * z, si[0] * y + co[0] * z
        yield tuple(value + offset for value, offset in zip((x, y, z), part.position))
