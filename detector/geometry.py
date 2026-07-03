"""Geometrie des murs : rectangle oriente minimal, ligne centrale, fusion."""

import math
import warnings
from dataclasses import dataclass

from shapely.geometry import MultiPoint, Polygon


@dataclass
class WallPiece:
    centerline: tuple      # ((x1, y1), (x2, y2)) en points PDF
    thickness_pt: float
    length_pt: float
    polygon: list          # contour [(x, y), ...] en points PDF


def _midpoint(p, q):
    return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)


def piece_from_points(points):
    """Construit une WallPiece depuis les points d'un trace rempli.

    Retourne None pour les formes degenerees (aire quasi nulle).
    """
    if len(points) < 3:
        return None
    poly = Polygon(points)
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.is_empty:
        poly = MultiPoint(points).convex_hull
    if poly.geom_type == "MultiPolygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    if poly.geom_type != "Polygon" or poly.area < 1e-9:
        return None
    with warnings.catch_warnings():
        # shapely emet un RuntimeWarning inoffensif pour les rectangles
        # alignes sur les axes (division par zero dans oriented_envelope)
        warnings.simplefilter("ignore", RuntimeWarning)
        rect = poly.minimum_rotated_rectangle
    if rect.geom_type != "Polygon":
        return None
    c = list(rect.exterior.coords)[:4]
    d01 = math.dist(c[0], c[1])
    d12 = math.dist(c[1], c[2])
    if d01 >= d12:
        p1, p2 = _midpoint(c[3], c[0]), _midpoint(c[1], c[2])
        length, thickness = d01, d12
    else:
        p1, p2 = _midpoint(c[0], c[1]), _midpoint(c[2], c[3])
        length, thickness = d12, d01
    if thickness <= 0:
        return None
    return WallPiece(
        centerline=(p1, p2),
        thickness_pt=thickness,
        length_pt=length,
        polygon=[(round(x, 2), round(y, 2)) for x, y in poly.exterior.coords],
    )
