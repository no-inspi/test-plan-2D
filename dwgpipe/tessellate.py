"""Tessellisation d'entités DXF en primitives JSON pour le viewer canvas.

Chaque entité -> {id, layer, kind, points}. LINE/LWPOLYLINE directs ; ARC/CIRCLE
échantillonnés (flèche max ~2 cm) ; HATCH -> contour seulement ; TEXT/MTEXT non
tessellisés (None). points = liste de [x, y].
"""

import math

MAX_SAG = 0.02  # flèche max en unités de dessin (~2 cm si mètres)


def _segments_for_arc(radius, angle_span_rad):
    """Nombre de segments pour respecter la flèche max sur un arc."""
    if radius <= 0:
        return 2
    ratio = max(0.0, 1.0 - MAX_SAG / radius)
    max_t = 2 * math.acos(min(1.0, ratio)) if ratio < 1.0 else angle_span_rad
    if max_t <= 0:
        return max(2, int(math.ceil(angle_span_rad / 0.2)))
    return max(2, int(math.ceil(angle_span_rad / max_t)))


def _sample_arc(cx, cy, r, a0_deg, a1_deg):
    a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
    span = (a1 - a0) % (2 * math.pi)
    if span == 0:
        span = 2 * math.pi
    n = _segments_for_arc(r, span)
    return [[cx + r * math.cos(a0 + span * i / n),
             cy + r * math.sin(a0 + span * i / n)] for i in range(n + 1)]


def tessellate_entity(entity, ent_id):
    """Retourne {id, layer, kind, points} ou None."""
    t = entity.dxftype()
    layer = entity.dxf.layer
    if t == "LINE":
        s, e = entity.dxf.start, entity.dxf.end
        pts = [[float(s.x), float(s.y)], [float(e.x), float(e.y)]]
        return {"id": ent_id, "layer": layer, "kind": "line", "points": pts}
    if t == "LWPOLYLINE":
        pts = [[float(p[0]), float(p[1])] for p in entity.get_points()]
        if entity.closed and pts:
            pts.append(pts[0])
        return {"id": ent_id, "layer": layer, "kind": "polyline", "points": pts}
    if t == "POLYLINE":
        pts = [[float(v.dxf.location.x), float(v.dxf.location.y)]
               for v in entity.vertices]
        return {"id": ent_id, "layer": layer, "kind": "polyline", "points": pts}
    if t == "CIRCLE":
        c = entity.dxf.center
        pts = _sample_arc(float(c.x), float(c.y), float(entity.dxf.radius), 0, 360)
        return {"id": ent_id, "layer": layer, "kind": "circle", "points": pts}
    if t == "ARC":
        c = entity.dxf.center
        pts = _sample_arc(float(c.x), float(c.y), float(entity.dxf.radius),
                          float(entity.dxf.start_angle), float(entity.dxf.end_angle))
        return {"id": ent_id, "layer": layer, "kind": "arc", "points": pts}
    if t == "HATCH":
        for path in entity.paths:
            verts = getattr(path, "vertices", None)
            if verts:
                pts = [[float(x), float(y)] for x, y, *_ in verts]
                return {"id": ent_id, "layer": layer, "kind": "hatch", "points": pts}
        return None
    return None
