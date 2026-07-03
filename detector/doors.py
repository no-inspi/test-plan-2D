"""Detection des portes : arcs de battement dans les traces vectoriels."""

import math

import numpy as np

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
