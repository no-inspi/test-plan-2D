"""Assemblage du dossier DCE en mémoire + index spatial STRtree.

Charge tous les DXF/DWG du dossier (convert si besoin), résout les xrefs,
tessellise, construit un STRtree (shapely 2.1 : indices entiers). Fournit
requête fenêtre et hit-testing par point.
"""

from dataclasses import dataclass
from pathlib import Path

import ezdxf
from ezdxf import bbox as _ezbbox
from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon, box

from . import xref as _xref
from .convert import to_dxf
from .tessellate import tessellate_entity
from .units import prefill_unit_scale
from .xref import resolve_xrefs

_MAX_EXPLODE_DEPTH = 5

BLOCK_EXPLODE_BUDGET = 200
ZONE_PRIMITIVE_CAP = 20000


def _insert_ctx(insert):
    return {"block": insert.dxf.name,
            "handle": getattr(insert, "source_handle", None) or (insert.dxf.handle or ""),
            "layer": insert.dxf.layer}


def _iter_drawable(entity, xref_names, insert_ctx=None, depth=0):
    """Rend (entité_tessellisable, insert_ctx), en explosant les blocs embarqués.

    Un INSERT dont le bloc figure dans `xref_names` est un xref : il est
    ignoré ici (résolu par resolve_xrefs avec la bonne transformation). Un
    INSERT vers un bloc embarqué est explosé via `virtual_entities()` ; les
    entités virtuelles sont réexaminées récursivement (blocs imbriqués),
    avec un garde de profondeur pour éviter toute récursion pathologique.

    `insert_ctx` = identité de l'INSERT de PREMIER niveau (None pour une
    entité directe), figée dès la première explosion et propagée telle
    quelle aux niveaux imbriqués.
    """
    if entity.dxftype() != "INSERT":
        yield entity, insert_ctx
        return
    if entity.dxf.name in xref_names:
        return  # xref : géré par resolve_xrefs
    if depth >= _MAX_EXPLODE_DEPTH:
        return
    ctx = insert_ctx or _insert_ctx(entity)  # fige le 1er niveau
    try:
        virtuals = entity.virtual_entities()
    except Exception:
        return
    while True:
        try:
            v = next(virtuals)
        except StopIteration:
            break
        except Exception:
            return  # entité proxy/cassée en cours d'explosion -> on arrête ce bloc proprement
        yield from _iter_drawable(v, xref_names, ctx, depth + 1)


def _explode_capped(insert, xref_names, cap):
    """Retourne (liste [(entité, ctx), ...], over_budget). Générateur borné :
    s'arrête après cap+1 sans matérialiser les milliers d'entités suivantes."""
    subs, over = [], False
    for item in _iter_drawable(insert, xref_names):
        subs.append(item)
        if len(subs) > cap:
            over = True
            break
    return subs, over


def _outline_points(insert):
    """Rectangle bbox de l'INSERT (sans explosion), fermé. [] si vide."""
    ext = _ezbbox.extents([insert])
    if not ext.has_data:
        return []
    (x0, y0, *_), (x1, y1, *_) = ext.extmin, ext.extmax
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]


class _Assembly:
    """Adaptateur minimal pour les extracteurs jalon 0 : __iter__ + query."""
    def __init__(self, entities):
        self._entities = entities

    def __iter__(self):
        return iter(self._entities)

    def query(self, dxftype):
        return [e for e in self._entities if e.dxftype() == dxftype]


@dataclass
class EntityRecord:
    id: str
    layer: str
    kind: str
    points: list
    bbox: tuple
    source: str
    handle: str = ""
    source_file: str = ""
    insert_ref: dict = None


def _geom_for(points, kind):
    """Géométrie shapely pour le hit-testing (LineString ou Polygon)."""
    if len(points) < 2:
        return Point(points[0]) if points else None
    if kind in ("hatch", "block_outline") and len(points) >= 3:
        try:
            return Polygon(points)
        except Exception:
            return LineString(points)
    return LineString(points)


class Workspace:
    def __init__(self, records, geoms, missing_xrefs=None, source_entities=None,
                 insunits=0, prefill_scale=None):
        self._records = records
        self._geoms = geoms
        self._tree = STRtree(geoms) if geoms else None
        self.missing_xrefs = list(missing_xrefs) if missing_xrefs else []
        self._source_entities = source_entities or []
        self.insunits = insunits or 0
        self.prefill_scale = prefill_scale

    def assembly(self):
        return _Assembly(self._source_entities)

    def bounds(self):
        xs0 = min(r.bbox[0] for r in self._records)
        ys0 = min(r.bbox[1] for r in self._records)
        xs1 = max(r.bbox[2] for r in self._records)
        ys1 = max(r.bbox[3] for r in self._records)
        return (xs0, ys0, xs1, ys1)

    def _as_dict(self, r):
        d = {"id": r.id, "layer": r.layer, "kind": r.kind,
             "points": r.points, "source": r.source}
        if r.insert_ref is not None:
            d["iref"] = r.handle
        return d

    def _records_in(self, bbox):
        if self._tree is None:
            return []
        window = box(*bbox)
        out = []
        for i in self._tree.query(window):
            j = int(i)
            g = self._geoms[j]
            if g is not None and not g.intersects(window):
                continue
            out.append(self._records[j])
        return out

    def entities_in_bbox(self, bbox):
        return [self._as_dict(r) for r in self._records_in(bbox)]

    def zone_payload(self, bbox):
        recs = self._records_in(bbox)
        total = len(recs)
        cap = ZONE_PRIMITIVE_CAP

        # regrouper les records éclatés par unité (handle, source_file)
        groups = {}          # key -> list[EntityRecord]
        singles = []         # records sans insert_ref (directs) + outlines déjà repliés
        for r in recs:
            if r.insert_ref is not None and r.kind != "block_outline":
                groups.setdefault((r.handle, r.source_file), []).append(r)
            else:
                singles.append(r)

        emitted = list(singles)
        # dégrade les groupes du plus lourd au plus léger tant qu'on dépasse
        heavy = sorted(groups.values(), key=len, reverse=True)
        light = []
        for grp in heavy:
            projected = len(emitted) + len(light) + len(grp)
            if projected > cap:
                emitted.append(self._outline_record(grp))  # 1 contour
            else:
                light.extend(grp)
        emitted.extend(light)

        truncated = False
        if len(emitted) > cap:
            emitted = emitted[:cap]
            truncated = True

        entities, inserts = [], {}
        for r in emitted:
            entities.append(self._as_dict(r))
            if r.insert_ref is not None and r.handle not in inserts:
                inserts[r.handle] = {"block": r.insert_ref["block"],
                                     "layer": r.insert_ref["layer"],
                                     "source_file": r.source_file}
        return {"entities": entities, "inserts": inserts,
                "truncated": truncated, "total": total}

    def _outline_record(self, group):
        """Contour bbox d'un groupe de records éclatés d'un même INSERT."""
        xs0 = min(r.bbox[0] for r in group); ys0 = min(r.bbox[1] for r in group)
        xs1 = max(r.bbox[2] for r in group); ys1 = max(r.bbox[3] for r in group)
        pts = [[xs0, ys0], [xs1, ys0], [xs1, ys1], [xs0, ys1], [xs0, ys0]]
        ref = group[0].insert_ref
        return EntityRecord(group[0].id, ref["layer"], "block_outline", pts,
                            (xs0, ys0, xs1, ys1), group[0].source,
                            group[0].handle, group[0].source_file, ref)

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
        if best is None:
            return None
        if best.insert_ref is not None:
            members = [r for r in self._records if r.handle == best.handle
                       and r.source_file == best.source_file
                       and r.insert_ref is not None]
            xs0 = min(r.bbox[0] for r in members)
            ys0 = min(r.bbox[1] for r in members)
            xs1 = max(r.bbox[2] for r in members)
            ys1 = max(r.bbox[3] for r in members)
            return {"type": "insert",
                    "block": best.insert_ref["block"],
                    "layer": best.insert_ref["layer"],
                    "handle": best.handle,
                    "source_file": best.source_file,
                    "member_ids": [r.id for r in members],
                    "bbox": [xs0, ys0, xs1, ys1]}
        return {"type": "entity", "id": best.id, "layer": best.layer,
                "kind": best.kind, "handle": best.handle,
                "source_file": best.source_file}

    def unit_descriptor(self, source_file, handle):
        """Retourne (is_insert, block, layer, segment|None) pour une ref, ou
        None si non résolue. segment = ((x1,y1),(x2,y2)) pour une ligne."""
        recs = [r for r in self._records
                if r.handle == handle and r.source_file == source_file]
        if not recs:
            return None
        r0 = recs[0]
        if r0.insert_ref is not None:
            return (True, r0.insert_ref["block"], r0.insert_ref["layer"], None)
        seg = None
        if r0.kind in ("line", "polyline") and len(r0.points) >= 2:
            seg = (tuple(r0.points[0]), tuple(r0.points[1]))
        return (False, None, r0.layer, seg)

    def measure_thickness(self, layer, segment, exclude_handle=None,
                          exclude_source_file=None):
        """Épaisseur (unités dessin) au droit de `segment` : cherche un
        parallèle proche sur le même calque parmi les records directs, en
        EXCLUANT le record d'origine (sinon appariement avec soi-même -> 0)."""
        from .walls import measure_pair_thickness
        candidates = []
        for r in self._records:
            if r.insert_ref is not None or r.layer != layer:
                continue
            if (exclude_handle is not None
                    and r.handle == exclude_handle
                    and r.source_file == exclude_source_file):
                continue
            if r.kind in ("line", "polyline") and len(r.points) >= 2:
                candidates.append((tuple(r.points[0]), tuple(r.points[1])))
        return measure_pair_thickness(segment, candidates)

    @classmethod
    def load(cls, folder, convert_fn=None):
        folder = Path(folder)
        convert_fn = convert_fn or (lambda f, d: to_dxf(f, Path(d) / (f.stem + ".dxf")))
        candidates = [f for f in folder.iterdir()
                      if f.is_file() and f.suffix.lower() in (".dxf", ".dwg")]
        records, geoms = [], []
        source_entities = []
        counter = [0]

        def add(entity, source, source_file, insert_ref=None):
            tess = tessellate_entity(entity, f"e{counter[0]}")
            if tess is None or len(tess["points"]) < 1:
                return
            xs = [p[0] for p in tess["points"]]
            ys = [p[1] for p in tess["points"]]
            bbox = (min(xs), min(ys), max(xs), max(ys))
            geom = _geom_for(tess["points"], tess["kind"])
            if geom is None:
                return
            handle = insert_ref["handle"] if insert_ref else (
                getattr(entity, "source_handle", None)
                or getattr(entity.dxf, "handle", "") or "")
            records.append(EntityRecord(
                tess["id"], tess["layer"], tess["kind"], tess["points"],
                bbox, source, handle, source_file, insert_ref))
            geoms.append(geom)
            counter[0] += 1

        def _doc_for(src):
            path = convert_fn(src, folder) if src.suffix.lower() == ".dwg" else src
            return ezdxf.readfile(str(path))

        # 1re passe : recenser les fichiers cibles d'xref (référencés par un
        # autre fichier du dossier). Ils seront injectés transformés, pas
        # chargés en direct -> on les exclut des sources principales.
        docs = {src: _doc_for(src) for src in candidates}
        targets = set()
        for doc in docs.values():
            targets |= _xref.xref_target_files(doc, folder)

        mains = [src for src in candidates if src.resolve() not in targets]

        ref_doc = docs[mains[0]] if mains else (next(iter(docs.values())) if docs else None)
        insunits = int(ref_doc.header.get("$INSUNITS", 0)) if ref_doc else 0
        prefill = prefill_unit_scale(ref_doc) if ref_doc else None

        def ingest(top, source, source_file, xref_names):
            t = top.dxftype()
            is_expandable_insert = (t == "INSERT" and top.dxf.name not in xref_names)
            if not (t == "INSERT" and top.dxf.name in xref_names):
                source_entities.append(top)
            if is_expandable_insert:
                subs, over = _explode_capped(top, xref_names, BLOCK_EXPLODE_BUDGET)
                if over:
                    ctx = _insert_ctx(top)
                    pts = _outline_points(top)
                    if not pts:
                        return
                    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                    records.append(EntityRecord(
                        f"e{counter[0]}", ctx["layer"], "block_outline", pts,
                        (min(xs), min(ys), max(xs), max(ys)), source,
                        ctx["handle"], source_file, ctx))
                    geoms.append(_geom_for(pts, "block_outline"))
                    counter[0] += 1
                    return
                for drawable, ctx in subs:
                    add(drawable, source, source_file, ctx)
                return
            for drawable, ctx in _iter_drawable(top, xref_names):
                add(drawable, source, source_file, ctx)

        missing_xrefs = []
        for src in mains:
            doc = docs[src]
            xref_names = set(_xref._xref_blocks(doc).keys())
            for e in doc.modelspace():
                ingest(e, "main", src.stem, xref_names)
            extra, missing = resolve_xrefs(doc, folder, convert_fn)
            for name in missing:
                if name not in missing_xrefs:
                    missing_xrefs.append(name)
            for e in extra:
                tag = getattr(e, "source_tag", "xref")
                origin_stem = tag.split(":", 1)[1] if ":" in tag else "xref"
                ingest(e, "xref", origin_stem, set())

        if not records:
            raise ValueError("aucune entité géométrique dans le dossier")
        return cls(records, geoms, missing_xrefs=missing_xrefs,
                   source_entities=source_entities,
                   insunits=insunits, prefill_scale=prefill)
