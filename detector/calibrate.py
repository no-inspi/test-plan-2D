"""Conversion points PDF -> metres et classification des murs."""

MM_PER_PT = 25.4 / 72


def pt_to_m(value_pt: float, scale: int = 300) -> float:
    """Convertit une longueur en points PDF vers des metres reels."""
    return value_pt * MM_PER_PT * scale / 1000


def classify(thickness_m: float, voile_min_thickness: float = 0.13) -> str:
    """Classe un mur selon son epaisseur reelle."""
    return "voile" if thickness_m >= voile_min_thickness else "cloison"
