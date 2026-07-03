"""Detection des portes : arcs de battement dans les traces vectoriels."""

import math

import numpy as np

from .calibrate import pt_to_m
from .extract import extract_gray_paths
from .geometry import merge_pieces, piece_from_points

MIN_SUBPATH_POINTS = 4


def iter_subpaths(page):
    """Decoupe chaque trace du PDF en sous-chemins connexes (segments l bout-a-bout).

    Les arcs de porte sont enfouis dans de gros chemins composes ; il faut les
    isoler avant tout ajustement de cercle. Rendement : listes de points (x, y).
    """
    for drawing in page.get_drawings():
        current = []
        for item in drawing["items"]:
            if item[0] != "l":
                if len(current) >= MIN_SUBPATH_POINTS:
                    yield current
                current = []
                continue
            p = (item[1].x, item[1].y)
            q = (item[2].x, item[2].y)
            if current and math.isclose(current[-1][0], p[0], abs_tol=1e-6) and \
                    math.isclose(current[-1][1], p[1], abs_tol=1e-6):
                current.append(q)
            else:
                if len(current) >= MIN_SUBPATH_POINTS:
                    yield current
                current = [p, q]
        if len(current) >= MIN_SUBPATH_POINTS:
            yield current


MAX_RADIAL_RESIDUAL = 0.06  # residu radial relatif max pour accepter un cercle


def fit_arc(points):
    """Ajuste un cercle (moindres carres algebriques) sur une polyligne.

    Retourne (cx, cy, r, a_start, a_end, span_deg) ou None si les points ne sont
    pas assez circulaires. span_deg = amplitude angulaire couverte (deduite du
    plus grand trou angulaire).
    """
    if len(points) < 5:
        return None
    pts = np.asarray(points, dtype=float)
    x, y = pts[:, 0], pts[:, 1]
    a_mat = np.column_stack([2 * x, 2 * y, np.ones(len(x))])
    b_vec = x ** 2 + y ** 2
    sol, *_ = np.linalg.lstsq(a_mat, b_vec, rcond=None)
    cx, cy = float(sol[0]), float(sol[1])
    val = sol[2] + cx ** 2 + cy ** 2
    if val <= 0:
        return None
    r = math.sqrt(val)
    # les points quasi alignes produisent un ajustement algebrique degenere :
    # un cercle de rayon enorme dont le residu radial relatif reste minuscule.
    # On borne r par l'etendue reelle du nuage de points pour l'ecarter.
    diag = math.hypot(x.max() - x.min(), y.max() - y.min())
    if diag == 0 or r > 5 * diag:
        return None
    radii = np.hypot(x - cx, y - cy)
    if (radii.max() - radii.min()) / r > MAX_RADIAL_RESIDUAL:
        return None
    angles = sorted(math.atan2(py - cy, px - cx) % (2 * math.pi)
                    for px, py in points)
    gaps = [angles[i + 1] - angles[i] for i in range(len(angles) - 1)]
    gaps.append(angles[0] + 2 * math.pi - angles[-1])
    biggest = max(range(len(gaps)), key=lambda i: gaps[i])
    span = 2 * math.pi - gaps[biggest]
    a_start = angles[(biggest + 1) % len(angles)]
    a_end = angles[biggest]
    return cx, cy, r, a_start, a_end, math.degrees(span)


DOOR_MIN_WIDTH_M = 0.35
DOOR_MAX_WIDTH_M = 1.3
DOOR_MIN_SPAN_DEG = 60
DOOR_MAX_SPAN_DEG = 140
HINGE_WALL_MAX_PT = 6.0   # distance max gond <-> axe d'un voile
DEDUP_RADIUS_PT = 5.0     # deux gonds plus proches que ca = meme porte


def _wall_segments(page):
    """Axes des voiles longs deja detectes, pour corroborer les gonds."""
    pieces = [p for p in (piece_from_points(pl) for pl in extract_gray_paths(page))
              if p is not None]
    merged = merge_pieces(pieces)
    return [w.centerline for w in merged if w.length_pt > 5]


def _dist_point_segment(px, py, seg):
    (x1, y1), (x2, y2) = seg
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _near_any_wall(cx, cy, wall_segs, maxd):
    return any(_dist_point_segment(cx, cy, s) <= maxd for s in wall_segs)


def _sample_arc(cx, cy, r, a0, a1, n=12):
    # echantillonne l'arc du plus court chemin de a0 a a1
    d = (a1 - a0) % (2 * math.pi)
    if d > math.pi:
        a0, a1 = a1, a0
        d = 2 * math.pi - d
    return [[cx + r * math.cos(a0 + d * i / (n - 1)),
             cy + r * math.sin(a0 + d * i / (n - 1))] for i in range(n)]


def detect_doors(page, scale=300, wall_segments=None):
    """Detecte les portes d'une page ; retourne des dicts prets pour le JSON.

    wall_segments : liste de centerlines de voiles [[x1,y1],[x2,y2]] deja
    calculees (ex. par le CLI a partir de detect_page) pour corroborer les
    gonds. Si None, les voiles sont recalcules en interne (usage autonome/tests).
    """
    if wall_segments is None:
        wall_segments = _wall_segments(page)
    wall_segs = wall_segments

    candidates = []
    for sub in iter_subpaths(page):
        fit = fit_arc(sub)
        if fit is None:
            continue
        cx, cy, r, a0, a1, span = fit
        width_m = pt_to_m(r, scale)
        if not (DOOR_MIN_WIDTH_M <= width_m <= DOOR_MAX_WIDTH_M):
            continue
        if not (DOOR_MIN_SPAN_DEG <= span <= DOOR_MAX_SPAN_DEG):
            continue
        if not _near_any_wall(cx, cy, wall_segs, HINGE_WALL_MAX_PT):
            continue
        candidates.append((cx, cy, r, a0, a1, width_m))

    # deduplication : garder le plus grand rayon par gond
    kept = []
    for cand in sorted(candidates, key=lambda c: -c[2]):
        if all(math.hypot(cand[0] - k[0], cand[1] - k[1]) > DEDUP_RADIUS_PT
               for k in kept):
            kept.append(cand)

    doors = []
    for index, (cx, cy, r, a0, a1, width_m) in enumerate(kept):
        # extremite de l'arc la plus proche d'un voile = jambe fermee (ouverture)
        e0 = (cx + r * math.cos(a0), cy + r * math.sin(a0))
        e1 = (cx + r * math.cos(a1), cy + r * math.sin(a1))
        d0 = min((_dist_point_segment(*e0, s) for s in wall_segs), default=1e9)
        d1 = min((_dist_point_segment(*e1, s) for s in wall_segs), default=1e9)
        jamb = e0 if d0 <= d1 else e1
        doors.append({
            "id": f"p{page.number}-d{index}",
            "hinge": [round(cx, 2), round(cy, 2)],
            "width_m": round(width_m, 2),
            "opening": [[round(cx, 2), round(cy, 2)],
                        [round(jamb[0], 2), round(jamb[1], 2)]],
            "arc_points": [[round(x, 2), round(y, 2)]
                           for x, y in _sample_arc(cx, cy, r, a0, a1)],
        })
    return doors
