"""Resolution des unites de dessin DXF vers des metres."""

# $INSUNITS -> facteur vers metres (valeurs AutoCAD usuelles)
_INSUNITS_TO_M = {
    1: 0.0254,   # pouces
    2: 0.3048,   # pieds
    4: 0.001,    # mm
    5: 0.01,     # cm
    6: 1.0,      # m
    14: 0.1,     # dm
}


def resolve_unit_scale(doc):
    """Retourne (facteur_vers_metres, statut).

    statut == "resolved" si $INSUNITS est connu et non nul, sinon "assumed"
    (facteur 1.0 par defaut, a confirmer via --unit-scale sur la CLI).
    """
    insunits = int(doc.header.get("$INSUNITS", 0))
    if insunits in _INSUNITS_TO_M:
        return _INSUNITS_TO_M[insunits], "resolved"
    return 1.0, "assumed"


def prefill_unit_scale(doc):
    """Échelle pré-remplie depuis $INSUNITS, ou None si non déclaré (=0)."""
    scale, status = resolve_unit_scale(doc)
    return scale if status == "resolved" else None
