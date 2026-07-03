"""Extraction des traces vectoriels de murs (remplissage gris 50 %)."""

WALL_GRAY = 0.5


def is_wall_fill(fill, tol=0.06):
    """Vrai si la couleur de remplissage est le gris 50 % des murs."""
    if fill is None:
        return False
    return all(abs(channel - WALL_GRAY) <= tol for channel in fill)


def _path_points(drawing):
    """Aplatit les items d'un trace PyMuPDF en une liste de points (x, y)."""
    points = []
    for item in drawing["items"]:
        kind = item[0]
        if kind == "re":  # rectangle
            r = item[1]
            points += [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
        elif kind == "l":  # ligne
            points += [tuple(item[1]), tuple(item[2])]
        elif kind == "c":  # bezier : les 4 points de controle suffisent ici
            points += [tuple(item[i]) for i in (1, 2, 3, 4)]
        elif kind == "qu":  # quadrilatere
            q = item[1]
            points += [tuple(q.ul), tuple(q.ur), tuple(q.lr), tuple(q.ll)]
    return points


def extract_gray_paths(page, tol=0.06):
    """Liste de nuages de points, un par trace rempli en gris mur."""
    return [
        _path_points(d)
        for d in page.get_drawings()
        if is_wall_fill(d.get("fill"), tol)
    ]
