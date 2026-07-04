"""Assemblage du dossier DCE en mémoire + index spatial STRtree.

Charge tous les DXF/DWG du dossier (convert si besoin), résout les xrefs,
tessellise, construit un STRtree (shapely 2.1 : indices entiers). Fournit
requête fenêtre et hit-testing par point.
"""

from dataclasses import dataclass
from pathlib import Path

import ezdxf
from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon, box

from .convert import to_dxf
from .tessellate import tessellate_entity
from .xref import resolve_xrefs


@dataclass
class EntityRecord:
    id: str
    layer: str
    kind: str
    points: list
    bbox: tuple
    source: str


def _geom_for(points, kind):
    """Géométrie shapely pour le hit-testing (LineString ou Polygon)."""
    if len(points) < 2:
        return Point(points[0]) if points else None
    if kind in ("hatch",) and len(points) >= 3:
        try:
            return Polygon(points)
        except Exception:
            return LineString(points)
    return LineString(points)


class Workspace:
    def __init__(self, records, geoms):
        self._records = records
        self._geoms = geoms
        self._tree = STRtree(geoms) if geoms else None

    def bounds(self):
        xs0 = min(r.bbox[0] for r in self._records)
        ys0 = min(r.bbox[1] for r in self._records)
        xs1 = max(r.bbox[2] for r in self._records)
        ys1 = max(r.bbox[3] for r in self._records)
        return (xs0, ys0, xs1, ys1)

    def _as_dict(self, r):
        return {"id": r.id, "layer": r.layer, "kind": r.kind,
                "points": r.points, "source": r.source}

    def entities_in_bbox(self, bbox):
        if self._tree is None:
            return []
        idx = self._tree.query(box(*bbox))
        return [self._as_dict(self._records[int(i)]) for i in idx]

    def hit(self, x, y, tol):
        if self._tree is None:
            return None
        p = Point(x, y)
        idx = self._tree.query(p.buffer(tol))
        best, best_d = None, tol
        for i in idx:
            d = self._geoms[int(i)].distance(p)
            if d <= best_d:
                best, best_d = self._records[int(i)], d
        return self._as_dict(best) if best is not None else None

    @classmethod
    def load(cls, folder, convert_fn=None):
        folder = Path(folder)
        convert_fn = convert_fn or (lambda f, d: to_dxf(f, Path(d) / (f.stem + ".dxf")))
        sources = [f for f in folder.iterdir()
                   if f.is_file() and f.suffix.lower() in (".dxf", ".dwg")]
        records, geoms = [], []
        counter = [0]

        def add(entity, source):
            tess = tessellate_entity(entity, f"e{counter[0]}")
            if tess is None or len(tess["points"]) < 1:
                return
            xs = [p[0] for p in tess["points"]]
            ys = [p[1] for p in tess["points"]]
            bbox = (min(xs), min(ys), max(xs), max(ys))
            geom = _geom_for(tess["points"], tess["kind"])
            if geom is None:
                return
            records.append(EntityRecord(tess["id"], tess["layer"], tess["kind"],
                                        tess["points"], bbox, source))
            geoms.append(geom)
            counter[0] += 1

        for src in sources:
            dxf_path = convert_fn(src, folder) if src.suffix.lower() == ".dwg" else src
            doc = ezdxf.readfile(str(dxf_path))
            for e in doc.modelspace():
                add(e, "main")
            extra, _missing = resolve_xrefs(doc, folder, convert_fn)
            for e in extra:
                add(e, getattr(e, "source_tag", "xref"))

        if not records:
            raise ValueError("aucune entité géométrique dans le dossier")
        return cls(records, geoms)
