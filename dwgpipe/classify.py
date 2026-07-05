"""Classification d'une assembly (ou d'un msp) par un ruleset.

Utilisé À LA FOIS par le serveur (overlay + métré live) et par la CLI
(rejeu). Même code, mêmes chiffres : c'est le contrat de reproductibilité du
métré. `source` doit exposer __iter__ (toutes entités) et query(dxftype).
"""

from .blocks import extract_blocks
from .walls import extract_walls


def _in_bbox(x, y, bbox):
    x0, y0, x1, y1 = bbox
    return x0 <= x <= x1 and y0 <= y <= y1


def _wall_in_bbox(w, bbox):
    return any(_in_bbox(px, py, bbox) for px, py in w["centerline"])


def classify_features(source, ruleset, unit_scale, bbox=None):
    walls = extract_walls(source, ruleset, unit_scale)
    markers = extract_blocks(source, ruleset, unit_scale)
    if bbox is not None:
        walls = [w for w in walls if _wall_in_bbox(w, bbox)]
        markers = [m for m in markers if _in_bbox(m["x"], m["y"], bbox)]
    voile_ml = round(sum(w["length_m"] for w in walls if w["class"] == "voile"), 3)
    cloison_ml = round(sum(w["length_m"] for w in walls if w["class"] == "cloison"), 3)
    counts = {}
    for m in markers:
        counts[m["class"]] = counts.get(m["class"], 0) + 1
    return {"walls": walls, "markers": markers,
            "metre": {"voile_ml": voile_ml, "cloison_ml": cloison_ml,
                      "counts": counts, "unclassified": 0}}
