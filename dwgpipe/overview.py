"""Vue d'ensemble : cadrage robuste (percentiles) + clusters de géométrie.

Sert à placer les zones au démarrage malgré des coordonnées éparpillées
(zones disjointes) et des outliers isolés (coords à ±1e8). Aucun random :
grille déterministe + composantes connexes 4-voisins.
"""


def _percentile(sorted_vals, q):
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (q / 100.0) * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


def _centers(records):
    return [((r.bbox[0] + r.bbox[2]) / 2.0, (r.bbox[1] + r.bbox[3]) / 2.0)
            for r in records]


def robust_bounds(records, lo=5.0, hi=95.0):
    """(xmin,ymin,xmax,ymax) sur les percentiles des centres de bbox.

    Défauts à 5/95 (plutôt que 1/99) : avec de petits échantillons, un
    unique outlier isolé (ex. coord à ±1e8) pèse plusieurs points de
    pourcentage et une interpolation linéaire à 1/99 le laisserait
    partiellement contaminer la borne. 5/95 l'exclut proprement tant que
    les outliers restent une minorité franche des records.
    """
    centers = _centers(records)
    if not centers:
        return (0.0, 0.0, 0.0, 0.0)
    xs = sorted(c[0] for c in centers)
    ys = sorted(c[1] for c in centers)
    return (_percentile(xs, lo), _percentile(ys, lo),
            _percentile(xs, hi), _percentile(ys, hi))


def cluster_bboxes(records, grid=64, max_clusters=50):
    """Regroupe les records par proximité via une grille + composantes
    connexes. Retourne [{bbox, count, label}] trié par count décroissant,
    tronqué à max_clusters."""
    if not records:
        return []
    centers = _centers(records)
    x0 = min(c[0] for c in centers); x1 = max(c[0] for c in centers)
    y0 = min(c[1] for c in centers); y1 = max(c[1] for c in centers)
    w = (x1 - x0) or 1.0
    h = (y1 - y0) or 1.0

    def cell(c):
        cx = min(grid - 1, int((c[0] - x0) / w * grid))
        cy = min(grid - 1, int((c[1] - y0) / h * grid))
        return (cx, cy)

    # index des records par cellule
    by_cell = {}
    for rec, c in zip(records, centers):
        by_cell.setdefault(cell(c), []).append(rec)

    # composantes connexes (4-voisins) sur les cellules occupées
    occupied = set(by_cell.keys())
    seen = set()
    components = []
    for start in occupied:
        if start in seen:
            continue
        stack = [start]; comp = []
        seen.add(start)
        while stack:
            cx, cy = stack.pop()
            comp.append((cx, cy))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = (cx + dx, cy + dy)
                if nb in occupied and nb not in seen:
                    seen.add(nb); stack.append(nb)
        components.append(comp)

    clusters = []
    for comp in components:
        recs = [r for cc in comp for r in by_cell[cc]]
        bx0 = min(r.bbox[0] for r in recs); by0 = min(r.bbox[1] for r in recs)
        bx1 = max(r.bbox[2] for r in recs); by1 = max(r.bbox[3] for r in recs)
        clusters.append({"bbox": [bx0, by0, bx1, by1], "count": len(recs)})

    clusters.sort(key=lambda c: c["count"], reverse=True)
    clusters = clusters[:max_clusters]
    for i, c in enumerate(clusters):
        c["label"] = chr(ord("A") + i) if i < 26 else f"C{i}"
    return clusters
