"""Geometrie des murs : rectangle oriente minimal, ligne centrale, fusion."""

import math
import warnings
from dataclasses import dataclass

from shapely.geometry import LineString, MultiPoint, Polygon


@dataclass
class WallPiece:
    centerline: tuple      # ((x1, y1), (x2, y2)) en points PDF
    thickness_pt: float
    length_pt: float
    polygon: list          # contour [(x, y), ...] en points PDF
    from_strips: bool = False  # issu d'une fusion laterale de bandes fines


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


def _angle_deg(centerline):
    (x1, y1), (x2, y2) = centerline
    return math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0


def _angle_diff(a, b):
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def _axis(piece):
    """Origine + vecteur unitaire de l'axe de la piece."""
    (x1, y1), (x2, y2) = piece.centerline
    length = math.dist((x1, y1), (x2, y2))
    return (x1, y1), ((x2 - x1) / length, (y2 - y1) / length)


def _project(pt, origin, u):
    return (pt[0] - origin[0]) * u[0] + (pt[1] - origin[1]) * u[1]


def _perp_dist(pt, origin, u):
    return abs(-(pt[0] - origin[0]) * u[1] + (pt[1] - origin[1]) * u[0])


def _can_merge(a, b, angle_tol=2.0, gap_tol=2.0, thickness_ratio_tol=0.25):
    if _angle_diff(_angle_deg(a.centerline), _angle_deg(b.centerline)) > angle_tol:
        return False
    t_max = max(a.thickness_pt, b.thickness_pt)
    if abs(a.thickness_pt - b.thickness_pt) / t_max > thickness_ratio_tol:
        return False
    origin, u = _axis(a)
    if any(_perp_dist(pt, origin, u) > 0.75 * t_max for pt in b.centerline):
        return False
    b_proj = sorted(_project(pt, origin, u) for pt in b.centerline)
    gap = max(b_proj[0] - a.length_pt, -b_proj[1])
    return gap <= gap_tol


def _can_merge_lateral(
    a,
    b,
    angle_tol=2.0,
    lateral_gap_tol=0.3,
    min_overlap_ratio=0.75,
    strip_max_thickness=1.0,
):
    """Deux bandes paralleles cote a cote (mur dessine en hachures) ?

    A la difference de `_can_merge` (bout a bout, meme axe), ce test
    detecte des troncons paralleles decales lateralement mais qui se
    recouvrent longitudinalement et se touchent (ou presque) par leurs
    faces : c'est le cas des murs remplis par plusieurs bandes de hachures
    fines plutot qu'un seul rectangle plein.

    Garde-fous :
    - chaque cote doit etre "bande" : soit assez fin (<= strip_max_thickness,
      1 pt ~ 0.105 m a 1:300 ; les hachures observees font <= 0.76 pt, les
      voiles pleins >= 1.23 pt), soit lui-meme un agregat de bandes
      (from_strips). Une piece epaisse dessinee d'un bloc ne participe
      JAMAIS a une fusion laterale : une cloison fine accolee a un voile
      plein reste un mur distinct.
    - min_overlap_ratio=0.75 : les bandes de hachures d'un meme mur sont
      quasi co-etendues ; des pieces decalees (ex. 50 % de recouvrement)
      sont des murs differents, et l'enveloppe convexe de leur union
      surestimerait longueur et epaisseur.
    """
    if not (a.thickness_pt <= strip_max_thickness or a.from_strips):
        return False
    if not (b.thickness_pt <= strip_max_thickness or b.from_strips):
        return False
    if _angle_diff(_angle_deg(a.centerline), _angle_deg(b.centerline)) > angle_tol:
        return False
    origin, u = _axis(a)
    b_proj = sorted(_project(pt, origin, u) for pt in b.centerline)
    b_min, b_max = b_proj[0], b_proj[1]
    overlap = min(a.length_pt, b_max) - max(0.0, b_min)
    if overlap < min_overlap_ratio * min(a.length_pt, b.length_pt):
        return False
    d = sum(_perp_dist(pt, origin, u) for pt in b.centerline) / len(b.centerline)
    face_gap = d - (a.thickness_pt + b.thickness_pt) / 2
    return face_gap <= lateral_gap_tol


def _merge_two_lateral(a, b):
    """Fusionne deux bandes paralleles : rectangle min-aire de l'union.

    On passe par l'enveloppe convexe des deux contours (comme _merge_two)
    plutot que par une simple concatenation des points : Polygon(a.polygon
    + b.polygon) construit un anneau dont l'ordre des points peut se
    croiser (bowtie) des qu'une des deux pieces vient elle-meme d'une
    fusion (contour avec des points colineaires supplementaires) ; buffer(0)
    "repare" alors silencieusement vers une forme plus petite qui ignore
    une partie de l'union, au lieu de lever une erreur.

    L'enveloppe convexe surestime l'emprise pour des pieces non
    co-etendues, d'ou l'exigence de recouvrement a 0.75 dans
    _can_merge_lateral.
    """
    hull = MultiPoint(a.polygon + b.polygon).convex_hull
    if hull.geom_type != "Polygon":
        return None
    piece = piece_from_points(list(hull.exterior.coords))
    if piece is not None:
        piece.from_strips = True
    return piece


def _merge_two(a, b):
    base = a if a.length_pt >= b.length_pt else b
    origin, u = _axis(base)
    ts = [_project(pt, origin, u) for pt in (*a.centerline, *b.centerline)]
    t_min, t_max = min(ts), max(ts)
    p1 = (origin[0] + u[0] * t_min, origin[1] + u[1] * t_min)
    p2 = (origin[0] + u[0] * t_max, origin[1] + u[1] * t_max)
    total = a.length_pt + b.length_pt
    thickness = (a.thickness_pt * a.length_pt + b.thickness_pt * b.length_pt) / total
    hull = MultiPoint(a.polygon + b.polygon).convex_hull
    if hull.geom_type != "Polygon":
        # hull degenere (pieces filiformes) : on reconstruit le contour
        # depuis la ligne centrale fusionnee pour couvrir les deux troncons
        hull = LineString([p1, p2]).buffer(
            max(thickness / 2, 1e-6), cap_style="flat"
        )
    outline = [(round(x, 2), round(y, 2)) for x, y in hull.exterior.coords]
    return WallPiece(
        centerline=(p1, p2),
        thickness_pt=thickness,
        length_pt=math.dist(p1, p2),
        polygon=outline,
        from_strips=a.from_strips or b.from_strips,
    )


def merge_pieces(pieces, **kwargs):
    """Fusionne iterativement les troncons colineaires contigus."""
    pieces = list(pieces)
    changed = True
    while changed:
        changed = False
        result = []
        while pieces:
            current = pieces.pop()
            i = 0
            while i < len(pieces):
                other = pieces[i]
                # _can_merge est asymetrique (tolerances ancrees sur la piece
                # de reference) : le OR permet a un long mur d'absorber de
                # petits fragments quel que soit le sens du test
                if _can_merge(current, other, **kwargs) or _can_merge(
                    other, current, **kwargs
                ):
                    current = _merge_two(current, other)
                    pieces.pop(i)
                    changed = True
                elif _can_merge_lateral(current, other) or _can_merge_lateral(
                    other, current
                ):
                    # bandes paralleles cote a cote (mur hachure) : le
                    # rectangle min-aire de l'union donne directement la
                    # bonne epaisseur/longueur/ligne centrale combinees
                    merged = _merge_two_lateral(current, other)
                    if merged is None:
                        i += 1
                    else:
                        current = merged
                        pieces.pop(i)
                        changed = True
                else:
                    i += 1
            result.append(current)
        pieces = result
    return pieces
