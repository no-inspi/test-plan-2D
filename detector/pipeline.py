"""Pipeline de detection des murs pour une page de PDF."""

import re

from .calibrate import classify, pt_to_m
from .extract import extract_gray_paths
from .geometry import merge_pieces, piece_from_points

LEVEL_RE = re.compile(r"\b(R\+\d+|R-\d+|RDC|TN)\b")


def page_label(page):
    """Niveau lu dans le cartouche (best-effort), sinon numero de page."""
    matches = LEVEL_RE.findall(page.get_text())
    # "dernier match = champ du cartouche" est une heuristique non prouvee,
    # validee uniquement sur la mise en page du cartouche de ce document.
    return matches[-1] if matches else f"Page {page.number + 1}"


def detect_page(
    page,
    scale=300,
    voile_min_thickness=0.13,
    min_length_m=0.30,
    max_thickness_m=0.60,
):
    """Detecte les murs d'une page ; retourne des dicts prets pour le JSON."""
    pieces = (piece_from_points(pts) for pts in extract_gray_paths(page))
    pieces = [p for p in pieces if p is not None]
    pieces = [
        p for p in pieces if pt_to_m(p.thickness_pt, scale) <= max_thickness_m
    ]
    merged = merge_pieces(pieces)
    # re-filtre apres fusion : un agregat de bandes qui depasserait
    # l'epaisseur max d'un mur reel est une fausse fusion, pas un mur
    merged = [
        p for p in merged if pt_to_m(p.thickness_pt, scale) <= max_thickness_m
    ]

    walls = []
    # tri decroissant => les pieces filtrees par longueur sont un suffixe => ids denses
    for index, piece in enumerate(sorted(merged, key=lambda p: -p.length_pt)):
        length_m = pt_to_m(piece.length_pt, scale)
        if length_m < min_length_m:
            continue
        thickness_m = pt_to_m(piece.thickness_pt, scale)
        walls.append(
            {
                "id": f"p{page.number}-w{index}",
                "class": classify(thickness_m, voile_min_thickness),
                "centerline": [
                    [round(x, 2), round(y, 2)] for x, y in piece.centerline
                ],
                "thickness_m": round(thickness_m, 3),
                "length_m": round(length_m, 2),
                "polygon": [[round(x, 2), round(y, 2)] for x, y in piece.polygon],
            }
        )
    return walls
