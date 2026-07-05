"""Persistance du projet : project.json (zones nommées + taxonomie).

Fichiers JSON à côté du dossier DCE ; rejouables, diffables, versionnables.
Les IDs de zone sont déterministes (z1, z2, …) pour éviter Date/random
(indisponibles dans certains contextes) et rester diffables.
"""

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_TAXONOMY = ["voile", "cloison", "porte", "fenetre", "poteau"]


@dataclass
class Zone:
    id: str
    name: str
    bbox: list


@dataclass
class Project:
    source_dir: str
    zones: list
    taxonomy: list
    unit_scale: float = None
    calibration: dict = None


def load_project(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    zones = [Zone(z["id"], z["name"], list(z["bbox"])) for z in raw.get("zones", [])]
    return Project(source_dir=raw["source_dir"], zones=zones,
                   taxonomy=raw.get("taxonomy", list(DEFAULT_TAXONOMY)),
                   unit_scale=raw.get("unit_scale"),
                   calibration=raw.get("calibration"))


def save_project(project, path):
    data = {"source_dir": project.source_dir,
            "zones": [asdict(z) for z in project.zones],
            "taxonomy": project.taxonomy,
            "unit_scale": project.unit_scale,
            "calibration": project.calibration}
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1))


def _next_zone_id(zones):
    existing = {z.id for z in zones}
    i = 1
    while f"z{i}" in existing:
        i += 1
    return f"z{i}"


def add_zone(path, name, bbox):
    """Crée une zone, la persiste, la retourne."""
    proj = load_project(path)
    zone = Zone(id=_next_zone_id(proj.zones), name=name, bbox=list(bbox))
    proj.zones.append(zone)
    save_project(proj, path)
    return zone


def set_calibration(path, p1, p2, real_m):
    """Calcule et persiste unit_scale à partir de 2 points + distance réelle."""
    dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if dist <= 0:
        raise ValueError("les deux points de calibration sont confondus")
    scale = real_m / dist
    proj = load_project(path)
    proj.unit_scale = scale
    proj.calibration = {"p1": list(p1), "p2": list(p2), "real_m": real_m}
    save_project(proj, path)
    return scale
