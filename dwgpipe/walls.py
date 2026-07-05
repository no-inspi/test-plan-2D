"""Voiles/cloisons : appariement de segments paralleles (jalon 0, brut).

Pas de squelette ni d'union globale : on apparie chaque segment a son
voisin parallele le plus proche dont l'ecart perpendiculaire tombe dans la
plage d'epaisseur d'un mur. Suffisant pour juger visuellement le calque.
"""

import math

from .ruleset import match_pattern, rules_for


def iter_segments(msp, layers):
    """Rend des segments ((x1,y1),(x2,y2)) des LINE/LWPOLYLINE/POLYLINE
    dont le calque matche `layers` (liste de patterns glob)."""
    for e in msp:
        if not match_pattern(e.dxf.layer, layers):
            continue
        t = e.dxftype()
        if t == "LINE":
            yield ((e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y))
        elif t == "LWPOLYLINE":
            pts = [(p[0], p[1]) for p in e.get_points()]
            if e.closed:
                pts.append(pts[0])
            for a, b in zip(pts, pts[1:]):
                yield (a, b)
        elif t == "POLYLINE":
            pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
            for a, b in zip(pts, pts[1:]):
                yield (a, b)


def _angle(seg):
    (x1, y1), (x2, y2) = seg
    return math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0


def _angle_diff(a, b):
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def _length(seg):
    (x1, y1), (x2, y2) = seg
    return math.hypot(x2 - x1, y2 - y1)


def _axis(seg):
    (x1, y1), (x2, y2) = seg
    n = _length(seg)
    return (x1, y1), ((x2 - x1) / n, (y2 - y1) / n)


def _project(pt, origin, u):
    return (pt[0] - origin[0]) * u[0] + (pt[1] - origin[1]) * u[1]


def _perp(pt, origin, u):
    return -(pt[0] - origin[0]) * u[1] + (pt[1] - origin[1]) * u[0]


def _pair_geometry(a, b):
    """Axe median, epaisseur (ecart perp moyen), longueur (recouvrement).

    Retourne (centerline, thickness, length, overlap_ratio) ou None si les
    segments ne se recouvrent pas longitudinalement.
    """
    origin, u = _axis(a)
    la = _length(a)
    pb = sorted(_project(p, origin, u) for p in b)
    lo, hi = max(0.0, pb[0]), min(la, pb[1])
    overlap = hi - lo
    if overlap <= 0:
        return None
    thickness = sum(abs(_perp(p, origin, u)) for p in b) / 2.0
    # axe median = axe de `a` decale de la moitie de l'ecart signe
    signed = sum(_perp(p, origin, u) for p in b) / 2.0
    nx, ny = -u[1], u[0]
    off = signed / 2.0
    c1 = (origin[0] + u[0] * lo + nx * off, origin[1] + u[1] * lo + ny * off)
    c2 = (origin[0] + u[0] * hi + nx * off, origin[1] + u[1] * hi + ny * off)
    overlap_ratio = overlap / min(la, _length(b))
    return (c1, c2), thickness, overlap, overlap_ratio


def measure_pair_thickness(segment, candidates, angle_tol=2.0):
    """Épaisseur (unités de dessin) entre `segment` et son parallèle le plus
    proche parmi `candidates` qui se recouvre longitudinalement. None sinon."""
    best = None
    for c in candidates:
        if _length(c) <= 0:
            continue
        if _angle_diff(_angle(segment), _angle(c)) > angle_tol:
            continue
        geom = _pair_geometry(segment, c)
        if geom is None:
            continue
        _, thickness, _, _ = geom
        if best is None or thickness < best:
            best = thickness
    return best


def _classify(thickness_m, ruleset):
    """voile si epais, cloison sinon, selon les seuils du ruleset."""
    voiles = rules_for(ruleset, "layer", class_names=["voile"])
    cloisons = rules_for(ruleset, "layer", class_names=["cloison"])
    voile_min = voiles[0].params.get("min_thickness_m", 0.13) if voiles else 0.13
    if thickness_m >= voile_min:
        return "voile"
    return "cloison" if cloisons else "voile"


def _thickness_bounds(ruleset):
    """Plage d'ecart perp admissible : borne basse = min des planchers
    declares (voile*0.4 et/ou min cloison), borne haute = max voile."""
    voiles = rules_for(ruleset, "layer", class_names=["voile"])
    cloisons = rules_for(ruleset, "layer", class_names=["cloison"])
    floors = []
    upper = 0.60
    if voiles:
        v = voiles[0]
        floors.append(v.params.get("min_thickness_m", 0.05) * 0.4)  # tolerance basse
        upper = v.params.get("max_thickness_m", 0.60)
    if cloisons:
        floors.append(cloisons[0].params.get("min_thickness_m", 0.05))
    lower = min(floors) if floors else 0.02
    return (lower, upper)


def _wall_layers(ruleset):
    pats = []
    for r in rules_for(ruleset, "layer", class_names=["voile", "cloison"]):
        pats += r.patterns
    return pats


def extract_walls(msp, ruleset, unit_scale, angle_tol=2.0, min_overlap_ratio=0.5):
    """Liste {id,class,centerline,thickness_m,length_m,polygon} (coords modele)."""
    layers = _wall_layers(ruleset)
    if not layers:
        return []
    segs = [s for s in iter_segments(msp, layers) if _length(s) > 0]
    min_t_m, max_t_m = _thickness_bounds(ruleset)
    min_t, max_t = min_t_m / unit_scale, max_t_m / unit_scale

    used = [False] * len(segs)
    walls = []
    for i in range(len(segs)):
        if used[i]:
            continue
        a = segs[i]
        best = None
        for j in range(i + 1, len(segs)):
            if used[j]:
                continue
            b = segs[j]
            if _angle_diff(_angle(a), _angle(b)) > angle_tol:
                continue
            geom = _pair_geometry(a, b)
            if geom is None:
                continue
            _, thickness, _, ratio = geom
            if not (min_t <= thickness <= max_t):
                continue
            if ratio < min_overlap_ratio:
                continue
            if best is None or thickness < best[1]:
                best = (j, thickness, geom)
        if best is None:
            continue
        j, _, geom = best
        used[i] = used[j] = True
        (c1, c2), thickness, length, _ = geom
        thickness_m = thickness * unit_scale
        length_m = length * unit_scale
        walls.append({
            "id": f"w{len(walls)}",
            "class": _classify(thickness_m, ruleset),
            "centerline": [[round(c1[0], 4), round(c1[1], 4)],
                           [round(c2[0], 4), round(c2[1], 4)]],
            "thickness_m": round(thickness_m, 3),
            "length_m": round(length_m, 3),
            "polygon": _rect_polygon(c1, c2, thickness),
        })
    return walls


def _rect_polygon(c1, c2, thickness):
    if _length((c1, c2)) == 0:
        return []
    origin, u = _axis((c1, c2))
    nx, ny = -u[1], u[0]
    h = thickness / 2.0
    corners = [
        (c1[0] + nx * h, c1[1] + ny * h),
        (c2[0] + nx * h, c2[1] + ny * h),
        (c2[0] - nx * h, c2[1] - ny * h),
        (c1[0] - nx * h, c1[1] - ny * h),
    ]
    return [[round(x, 4), round(y, 4)] for x, y in corners]
