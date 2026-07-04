"""Construit des documents DXF synthetiques minuscules pour les tests.

ezdxf permet de batir un doc en memoire : pas besoin du vrai fichier 12 Mo.
"""

import ezdxf


def new_doc(insunits=6):
    """Doc DXF vide. insunits=6 => metres (voir units.py)."""
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = insunits
    return doc


def add_wall_pair(msp, layer, p1, p2, thickness, *, dxfattribs=None):
    """Deux LINE paralleles distantes de `thickness`, formant un mur.

    p1->p2 est l'axe ; les deux lignes sont decalees de +/- thickness/2
    perpendiculairement.
    """
    import math

    (x1, y1), (x2, y2) = p1, p2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    nx, ny = -dy / length, dx / length  # normale unitaire
    off = thickness / 2
    attr = {"layer": layer}
    if dxfattribs:
        attr.update(dxfattribs)
    msp.add_line((x1 + nx * off, y1 + ny * off), (x2 + nx * off, y2 + ny * off), dxfattribs=attr)
    msp.add_line((x1 - nx * off, y1 - ny * off), (x2 - nx * off, y2 - ny * off), dxfattribs=attr)


def add_block_def(doc, name, *, add_geometry=True):
    """Definit un bloc simple (un carre) une seule fois."""
    if name in doc.blocks:
        return
    blk = doc.blocks.new(name=name)
    if add_geometry:
        blk.add_lwpolyline([(0, 0), (1, 0), (1, 1), (0, 1)], close=True)


def add_insert(msp, name, at, *, layer="0", rotation=0.0):
    msp.add_blockref(name, at, dxfattribs={"layer": layer, "rotation": rotation})
