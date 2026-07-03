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
            if item[0] == "l":
                p = (item[1].x, item[1].y)
                q = (item[2].x, item[2].y)
                if current and math.isclose(current[-1][0], p[0], abs_tol=1e-6) and \
                        math.isclose(current[-1][1], p[1], abs_tol=1e-6):
                    current.append(q)
                else:
                    if len(current) >= MIN_SUBPATH_POINTS:
                        yield current
                    current = [p, q]
            elif item[0] == "re":
                # Handle rectangle (can occur when fitz optimizes closed paths)
                if len(current) >= MIN_SUBPATH_POINTS:
                    yield current
                rect = item[1]
                # Extract corners as a subpath: bottom-left, bottom-right, top-right, top-left
                corners = [
                    (rect.x0, rect.y0),
                    (rect.x1, rect.y0),
                    (rect.x1, rect.y1),
                    (rect.x0, rect.y1),
                ]
                if len(corners) >= MIN_SUBPATH_POINTS:
                    yield corners
                current = []
            else:
                if len(current) >= MIN_SUBPATH_POINTS:
                    yield current
                current = []
        if len(current) >= MIN_SUBPATH_POINTS:
            yield current
