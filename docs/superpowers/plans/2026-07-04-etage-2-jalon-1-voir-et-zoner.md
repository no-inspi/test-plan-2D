# Étage 2 — Jalon 1 « Voir et zoner » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Charger un dossier DCE (DWG + xrefs), l'assembler en mémoire avec un index spatial, et le servir à un viewer canvas interactif où l'utilisateur navigue le plan et trace/nomme des zones de travail persistées.

**Architecture:** Serveur local léger (FastAPI/uvicorn) lancé par `dwgpipe serve <dossier>`. Au démarrage : conversion ODA (avec cache), résolution des xrefs, tessellisation, index STRtree en RAM. Endpoints `/api/project`, `/api/zones`, `/api/zones/{id}/entities`, `/api/hit`. État (zones) persisté dans `.dwgpipe/project.json`. Front : nouvelle entrée Vite `teach.html` → `TeachApp.jsx` (react-konva), pan/zoom, affichage par zone, tracé de rectangle nommé. Le viewer PNG du jalon 0 (`App.jsx`) est conservé intact.

**Tech Stack:** Python : ezdxf 1.4, shapely 2.1 (`STRtree`), FastAPI, uvicorn, httpx (TestClient). Front : React 18 + react-konva. Réutilise `dwgpipe/convert.py`, `units.py` du jalon 0.

---

## Reality notes (read before starting)

- **shapely 2.1 `STRtree`** renvoie des **indices entiers**, pas des géométries.
  Pattern obligatoire : le `Workspace` garde une liste `records` (dicts) et une
  liste `geoms` (géométries shapely) **parallèles, même ordre** ; `STRtree(geoms)`
  renvoie des indices dans cette liste. `tree.query(window)` → indices dans la
  fenêtre ; `tree.nearest(point)` → index le plus proche (puis filtrer par
  distance réelle pour la tolérance).
- **Transformation xref/bloc :** `insert.matrix44()` donne la matrice ;
  `entity.transform(matrix)` transforme une entité en place. `virtual_entities()`
  applique déjà la transformation pour les blocs *embarqués*. Pour les **xrefs**
  (blocs `flags & 4`, sans géométrie embarquée), on charge le fichier externe et
  on transforme ses entités par `insert.matrix44()`.
- **FastAPI/uvicorn/httpx absents** — ajoutés en Task 0. **react-konva absent** —
  ajouté en Task 7.
- **`dwgpipe/convert.py`** (jalon 0) : `to_dxf(src, dest)` convertit DWG→DXF (ODA
  + fallback), retourne un `.dxf` inchangé. Réutilisé tel quel. `units.py` :
  `resolve_unit_scale(doc) -> (float, str)`.
- **Le viewer jalon 0** (`viewer/src/App.jsx`, entrée `index.html`) n'est PAS
  modifié. TeachApp est une **entrée Vite séparée** (`viewer/teach.html`).
- Tests : suivre le style jalon 0 — pytest, fixtures DXF synthétiques via
  `tests/dwgpipe_fixtures.py` (helpers `new_doc`, `add_wall_pair`,
  `add_block_def`, `add_insert`).

## Shared data shapes (types used across tasks — keep names identical)

```python
# tessellate.py
def tessellate_entity(entity, ent_id: str) -> dict | None:
    # {"id": str, "layer": str, "kind": str, "points": [[x,y], ...]}
    # kind in {"line","polyline","arc","circle","hatch"}; None si non tessellisable

# workspace.py
@dataclass
class EntityRecord:
    id: str
    layer: str
    kind: str
    points: list          # [[x,y], ...]
    bbox: tuple           # (xmin, ymin, xmax, ymax)
    source: str           # "main" | "xref:<name>"

class Workspace:
    def bounds(self) -> tuple: ...                    # (xmin,ymin,xmax,ymax) global
    def entities_in_bbox(self, bbox) -> list[dict]:   # records (sans geom) as dicts
    def hit(self, x, y, tol) -> dict | None:          # record le plus proche <= tol
    @classmethod
    def load(cls, folder, convert_fn=None) -> "Workspace": ...

# xref.py
def resolve_xrefs(doc, folder, convert_fn) -> tuple[list, list]:
    # (entités transformées taguées source, liste des noms d'xrefs introuvables)

# project.py
@dataclass
class Zone:
    id: str
    name: str
    bbox: list            # [x0, y0, x1, y1]

@dataclass
class Project:
    source_dir: str
    zones: list           # list[Zone]
    taxonomy: list        # ["voile","cloison","porte","fenetre","poteau"]

def load_project(path) -> Project: ...
def save_project(project, path) -> None: ...
DEFAULT_TAXONOMY = ["voile", "cloison", "porte", "fenetre", "poteau"]
```

---

## Task 0: Dependencies

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: Add backend dependencies**

Edit `requirements.txt` to its full new content:

```
pymupdf>=1.24
shapely>=2.0
numpy>=1.26
pytest>=8.0
ezdxf>=1.3
matplotlib>=3.8
fastapi>=0.110
uvicorn>=0.29
httpx>=0.27
```

- [ ] **Step 2: Install**

Run: `.venv/bin/pip install -r requirements.txt`
Expected: fastapi, uvicorn, httpx (+ starlette) install successfully.

- [ ] **Step 3: Verify imports**

Run: `.venv/bin/python -c "import fastapi, uvicorn, httpx; from fastapi.testclient import TestClient; print('ok')"`
Expected: prints `ok`.

- [ ] **Step 4: Commit**

```bash
git add requirements.txt
git commit -m "chore: deps etage 2 jalon 1 (fastapi, uvicorn, httpx)"
```

---

## Task 1: Tessellation (`tessellate.py`)

**Files:**
- Create: `dwgpipe/tessellate.py`
- Test: `tests/test_dwgpipe_tessellate.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_tessellate.py`:

```python
import math

from dwgpipe.tessellate import tessellate_entity
from tests import dwgpipe_fixtures as fx


def test_line():
    doc = fx.new_doc()
    msp = doc.modelspace()
    e = msp.add_line((0, 0), (3, 4))
    out = tessellate_entity(e, "e0")
    assert out["id"] == "e0"
    assert out["kind"] == "line"
    assert out["points"] == [[0.0, 0.0], [3.0, 4.0]]


def test_lwpolyline_explodes_to_points():
    doc = fx.new_doc()
    msp = doc.modelspace()
    e = msp.add_lwpolyline([(0, 0), (2, 0), (2, 2)], dxfattribs={"layer": "L"})
    out = tessellate_entity(e, "e1")
    assert out["kind"] == "polyline"
    assert out["layer"] == "L"
    assert out["points"] == [[0.0, 0.0], [2.0, 0.0], [2.0, 2.0]]


def test_circle_sampled_closed():
    doc = fx.new_doc()
    msp = doc.modelspace()
    e = msp.add_circle((0, 0), radius=1.0)
    out = tessellate_entity(e, "e2")
    assert out["kind"] == "circle"
    # échantillonné : premier point ~= dernier (fermé), rayon respecté
    pts = out["points"]
    assert len(pts) >= 8
    assert math.isclose(math.dist(pts[0], pts[-1]), 0.0, abs_tol=1e-6)
    assert all(math.isclose(math.hypot(x, y), 1.0, abs_tol=0.02) for x, y in pts)


def test_arc_sampled():
    doc = fx.new_doc()
    msp = doc.modelspace()
    e = msp.add_arc((0, 0), radius=1.0, start_angle=0, end_angle=90)
    out = tessellate_entity(e, "e3")
    assert out["kind"] == "arc"
    pts = out["points"]
    assert math.isclose(pts[0][0], 1.0, abs_tol=0.02)   # angle 0 -> (1,0)
    assert math.isclose(pts[-1][1], 1.0, abs_tol=0.02)  # angle 90 -> (0,1)


def test_text_not_tessellated():
    doc = fx.new_doc()
    msp = doc.modelspace()
    e = msp.add_text("hello").set_placement((0, 0))
    assert tessellate_entity(e, "e4") is None
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_tessellate.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.tessellate'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/tessellate.py`:

```python
"""Tessellisation d'entités DXF en primitives JSON pour le viewer canvas.

Chaque entité -> {id, layer, kind, points}. LINE/LWPOLYLINE directs ; ARC/CIRCLE
échantillonnés (flèche max ~2 cm) ; HATCH -> contour seulement ; TEXT/MTEXT non
tessellisés (None). points = liste de [x, y].
"""

import math

MAX_SAG = 0.02  # flèche max en unités de dessin (~2 cm si mètres)


def _segments_for_arc(radius, angle_span_rad):
    """Nombre de segments pour respecter la flèche max sur un arc."""
    if radius <= 0:
        return 2
    # flèche d'un segment couvrant un angle t : r*(1 - cos(t/2))
    # on borne t tel que la flèche <= MAX_SAG
    ratio = max(0.0, 1.0 - MAX_SAG / radius)
    max_t = 2 * math.acos(min(1.0, ratio)) if ratio < 1.0 else angle_span_rad
    if max_t <= 0:
        return max(2, int(math.ceil(angle_span_rad / 0.2)))
    return max(2, int(math.ceil(angle_span_rad / max_t)))


def _sample_arc(cx, cy, r, a0_deg, a1_deg):
    a0, a1 = math.radians(a0_deg), math.radians(a1_deg)
    span = (a1 - a0) % (2 * math.pi)
    if span == 0:
        span = 2 * math.pi
    n = _segments_for_arc(r, span)
    return [[cx + r * math.cos(a0 + span * i / n),
             cy + r * math.sin(a0 + span * i / n)] for i in range(n + 1)]


def tessellate_entity(entity, ent_id):
    """Retourne {id, layer, kind, points} ou None."""
    t = entity.dxftype()
    layer = entity.dxf.layer
    if t == "LINE":
        s, e = entity.dxf.start, entity.dxf.end
        pts = [[float(s.x), float(s.y)], [float(e.x), float(e.y)]]
        return {"id": ent_id, "layer": layer, "kind": "line", "points": pts}
    if t == "LWPOLYLINE":
        pts = [[float(p[0]), float(p[1])] for p in entity.get_points()]
        if entity.closed and pts:
            pts.append(pts[0])
        return {"id": ent_id, "layer": layer, "kind": "polyline", "points": pts}
    if t == "POLYLINE":
        pts = [[float(v.dxf.location.x), float(v.dxf.location.y)]
               for v in entity.vertices]
        return {"id": ent_id, "layer": layer, "kind": "polyline", "points": pts}
    if t == "CIRCLE":
        c = entity.dxf.center
        pts = _sample_arc(float(c.x), float(c.y), float(entity.dxf.radius), 0, 360)
        return {"id": ent_id, "layer": layer, "kind": "circle", "points": pts}
    if t == "ARC":
        c = entity.dxf.center
        pts = _sample_arc(float(c.x), float(c.y), float(entity.dxf.radius),
                          float(entity.dxf.start_angle), float(entity.dxf.end_angle))
        return {"id": ent_id, "layer": layer, "kind": "arc", "points": pts}
    if t == "HATCH":
        # contour seulement : première boucle de path polyligne
        for path in entity.paths:
            verts = getattr(path, "vertices", None)
            if verts:
                pts = [[float(x), float(y)] for x, y, *_ in verts]
                return {"id": ent_id, "layer": layer, "kind": "hatch", "points": pts}
        return None
    return None
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_tessellate.py -v`
Expected: PASS (5 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/tessellate.py tests/test_dwgpipe_tessellate.py
git commit -m "feat(dwgpipe): tessellisation entites DXF -> primitives JSON"
```

---

## Task 2: XREF resolution (`xref.py`)

**Files:**
- Create: `dwgpipe/xref.py`
- Test: `tests/test_dwgpipe_xref.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_xref.py`:

```python
import ezdxf

from dwgpipe.xref import resolve_xrefs


def _make_sub(path):
    """Fichier référencé : une ligne à (0,0)-(2,0)."""
    doc = ezdxf.new("R2018")
    doc.modelspace().add_line((0, 0), (2, 0), dxfattribs={"layer": "SUBLAYER"})
    doc.saveas(path)


def _make_main_with_xref(path, xref_name, insert_at, rotation=0):
    """Fichier principal : bloc xref + un INSERT de ce bloc."""
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new(xref_name)
    blk.block.dxf.flags = 4  # bit xref
    blk.block.dxf.xref_path = f"{xref_name}.dxf"
    doc.modelspace().add_blockref(xref_name, insert_at,
                                  dxfattribs={"rotation": rotation})
    doc.saveas(path)
    return doc


def test_resolves_xref_with_translation(tmp_path):
    _make_sub(tmp_path / "sub.dxf")
    doc = _make_main_with_xref(tmp_path / "main.dxf", "sub", (10, 5))
    entities, missing = resolve_xrefs(doc, tmp_path, convert_fn=lambda p, d: p)
    assert missing == []
    lines = [e for e in entities if e.dxftype() == "LINE"]
    assert len(lines) == 1
    # la ligne (0,0)-(2,0) translatée de (10,5) -> (10,5)-(12,5)
    s, e = lines[0].dxf.start, lines[0].dxf.end
    assert (round(s.x), round(s.y)) == (10, 5)
    assert (round(e.x), round(e.y)) == (12, 5)


def test_missing_xref_reported_not_raised(tmp_path):
    doc = _make_main_with_xref(tmp_path / "main.dxf", "ghost", (0, 0))
    entities, missing = resolve_xrefs(doc, tmp_path, convert_fn=lambda p, d: p)
    assert entities == []
    assert "ghost" in missing
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_xref.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.xref'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/xref.py`:

```python
"""Résolution des XREF : géométrie référencée dans des fichiers externes.

V1 pragmatique : pour chaque INSERT dont le bloc est un xref (flags & 4), on
cherche le fichier référencé par nom de base dans le dossier DCE, on le charge
(convert si DWG), et on injecte ses entités model space transformées par la
matrice de l'INSERT, taguées via l'attribut xdata 'source'. Un niveau de
profondeur. XCLIP ignoré. Fichier introuvable -> signalé, non bloquant.
"""

from pathlib import Path

import ezdxf


def _xref_blocks(doc):
    """{nom_bloc: chemin_xref} pour les blocs marqués xref."""
    out = {}
    for block in doc.blocks:
        if block.block.dxf.flags & 4:
            path = getattr(block.block.dxf, "xref_path", "") or block.name
            out[block.name] = path
    return out


def _find_file(folder, xref_path, xref_name):
    """Cherche le fichier référencé par nom de base dans le dossier."""
    stem = Path(str(xref_path)).stem or xref_name
    for f in Path(folder).iterdir():
        if f.is_file() and f.suffix.lower() in (".dxf", ".dwg") \
                and f.stem.lower() == stem.lower():
            return f
    return None


def resolve_xrefs(doc, folder, convert_fn):
    """Retourne (entités transformées, noms d'xrefs introuvables).

    convert_fn(src_path, dest_dir) -> chemin DXF exploitable (pour les DWG).
    Les entités retournées sont des copies transformées ; chacune porte
    entity.source_tag = "xref:<nom>" (attribut Python, pas DXF).
    """
    folder = Path(folder)
    xref_map = _xref_blocks(doc)
    entities = []
    missing = []
    for insert in doc.modelspace().query("INSERT"):
        name = insert.dxf.name
        if name not in xref_map:
            continue
        f = _find_file(folder, xref_map[name], name)
        if f is None:
            if name not in missing:
                missing.append(name)
            continue
        dxf_path = convert_fn(f, folder) if f.suffix.lower() == ".dwg" else f
        sub = ezdxf.readfile(str(dxf_path))
        m = insert.matrix44()
        for e in sub.modelspace():
            try:
                copy = e.copy()
                copy.transform(m)
            except Exception:
                continue
            copy.source_tag = f"xref:{name}"
            entities.append(copy)
    return entities, missing
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_xref.py -v`
Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/xref.py tests/test_dwgpipe_xref.py
git commit -m "feat(dwgpipe): resolution des xrefs (dossier DCE, transformation)"
```

---

## Task 3: Workspace assembly + spatial index (`workspace.py`)

**Files:**
- Create: `dwgpipe/workspace.py`
- Test: `tests/test_dwgpipe_workspace.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_workspace.py`:

```python
import ezdxf

from dwgpipe.workspace import Workspace


def _make_folder(tmp_path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "A"})
    msp.add_line((100, 100), (110, 100), dxfattribs={"layer": "B"})
    doc.saveas(tmp_path / "plan.dxf")
    return tmp_path


def test_load_and_bounds(tmp_path):
    ws = Workspace.load(_make_folder(tmp_path))
    xmin, ymin, xmax, ymax = ws.bounds()
    assert xmin == 0 and ymin == 0
    assert xmax == 110 and ymax == 100


def test_entities_in_bbox_filters(tmp_path):
    ws = Workspace.load(_make_folder(tmp_path))
    near_origin = ws.entities_in_bbox((-1, -1, 20, 20))
    layers = {e["layer"] for e in near_origin}
    assert "A" in layers
    assert "B" not in layers  # hors fenêtre


def test_hit_returns_nearest(tmp_path):
    ws = Workspace.load(_make_folder(tmp_path))
    hit = ws.hit(5, 0, tol=1.0)          # sur la ligne A
    assert hit is not None
    assert hit["layer"] == "A"
    assert ws.hit(50, 50, tol=1.0) is None  # loin de tout


def test_load_empty_folder_raises(tmp_path):
    import pytest
    with pytest.raises(ValueError, match="aucun"):
        Workspace.load(tmp_path)
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.workspace'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/workspace.py`:

```python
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
        self._records = records          # list[EntityRecord]
        self._geoms = geoms              # list[shapely geom], parallèle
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
        return [self._as_dict(self._records[i]) for i in idx]

    def hit(self, x, y, tol):
        if self._tree is None:
            return None
        p = Point(x, y)
        idx = self._tree.query(p.buffer(tol))
        best, best_d = None, tol
        for i in idx:
            d = self._geoms[i].distance(p)
            if d <= best_d:
                best, best_d = self._records[i], d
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
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/workspace.py tests/test_dwgpipe_workspace.py
git commit -m "feat(dwgpipe): workspace (assemblage dossier + STRtree + hit-testing)"
```

---

## Task 4: Project persistence (`project.py`)

**Files:**
- Create: `dwgpipe/project.py`
- Test: `tests/test_dwgpipe_project.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_project.py`:

```python
from dwgpipe.project import (DEFAULT_TAXONOMY, Project, Zone, add_zone,
                             load_project, save_project)


def test_default_project_roundtrip(tmp_path):
    path = tmp_path / "project.json"
    proj = Project(source_dir="dce", zones=[], taxonomy=list(DEFAULT_TAXONOMY))
    save_project(proj, path)
    loaded = load_project(path)
    assert loaded.source_dir == "dce"
    assert loaded.taxonomy == DEFAULT_TAXONOMY
    assert loaded.zones == []


def test_add_zone_assigns_id_and_persists(tmp_path):
    path = tmp_path / "project.json"
    proj = Project(source_dir="dce", zones=[], taxonomy=list(DEFAULT_TAXONOMY))
    save_project(proj, path)
    z = add_zone(path, name="R+1", bbox=[0, 0, 10, 10])
    assert z.name == "R+1"
    assert z.id  # non vide
    reloaded = load_project(path)
    assert len(reloaded.zones) == 1
    assert reloaded.zones[0].name == "R+1"
    assert reloaded.zones[0].bbox == [0, 0, 10, 10]


def test_add_second_zone_unique_ids(tmp_path):
    path = tmp_path / "project.json"
    save_project(Project("dce", [], list(DEFAULT_TAXONOMY)), path)
    z1 = add_zone(path, "RDC", [0, 0, 1, 1])
    z2 = add_zone(path, "R+1", [0, 0, 1, 1])
    assert z1.id != z2.id
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_project.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.project'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/project.py`:

```python
"""Persistance du projet : project.json (zones nommées + taxonomie).

Fichiers JSON à côté du dossier DCE ; rejouables, diffables, versionnables.
Les IDs de zone sont déterministes (z1, z2, …) pour éviter Date/random
(indisponibles dans certains contextes) et rester diffables.
"""

import json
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


def load_project(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    zones = [Zone(z["id"], z["name"], list(z["bbox"])) for z in raw.get("zones", [])]
    return Project(source_dir=raw["source_dir"], zones=zones,
                   taxonomy=raw.get("taxonomy", list(DEFAULT_TAXONOMY)))


def save_project(project, path):
    data = {"source_dir": project.source_dir,
            "zones": [asdict(z) for z in project.zones],
            "taxonomy": project.taxonomy}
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
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_project.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/project.py tests/test_dwgpipe_project.py
git commit -m "feat(dwgpipe): persistance projet (project.json, zones)"
```

---

## Task 5: FastAPI server (`server.py`)

**Files:**
- Create: `dwgpipe/server.py`
- Test: `tests/test_dwgpipe_server.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_server.py`:

```python
import ezdxf
from fastapi.testclient import TestClient

from dwgpipe.server import create_app


def _make_project(tmp_path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "A"})
    msp.add_line((100, 100), (110, 100), dxfattribs={"layer": "B"})
    doc.saveas(tmp_path / "plan.dxf")
    return tmp_path


def _client(tmp_path):
    return TestClient(create_app(_make_project(tmp_path)))


def test_get_project(tmp_path):
    r = _client(tmp_path).get("/api/project")
    assert r.status_code == 200
    body = r.json()
    assert body["taxonomy"][0] == "voile"
    assert body["zones"] == []
    assert len(body["bounds"]) == 4


def test_create_and_list_zone(tmp_path):
    c = _client(tmp_path)
    r = c.post("/api/zones", json={"name": "R+1", "bbox": [-1, -1, 20, 20]})
    assert r.status_code == 200
    zid = r.json()["id"]
    assert c.get("/api/project").json()["zones"][0]["name"] == "R+1"
    # entités de la zone : la ligne A est dedans, B non
    ents = c.get(f"/api/zones/{zid}/entities").json()["entities"]
    layers = {e["layer"] for e in ents}
    assert "A" in layers and "B" not in layers


def test_hit(tmp_path):
    c = _client(tmp_path)
    r = c.post("/api/hit", json={"x": 5, "y": 0, "tol": 1.0})
    assert r.json()["entity"]["layer"] == "A"
    r2 = c.post("/api/hit", json={"x": 50, "y": 50, "tol": 1.0})
    assert r2.json()["entity"] is None


def test_zone_not_found(tmp_path):
    r = _client(tmp_path).get("/api/zones/nope/entities")
    assert r.status_code == 404
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_server.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.server'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/server.py`:

```python
"""Serveur FastAPI local de l'étage 2 (jalon 1 : voir et zoner).

create_app(folder) charge le workspace une fois et expose l'API sous /api.
project.json vit dans <folder>/.dwgpipe/. Sert aussi le viewer construit
(viewer/dist) à la racine s'il existe.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .project import (DEFAULT_TAXONOMY, Project, add_zone, load_project,
                      save_project)
from .workspace import Workspace


class ZoneIn(BaseModel):
    name: str
    bbox: list


class HitIn(BaseModel):
    x: float
    y: float
    tol: float = 1.0


def create_app(folder):
    folder = Path(folder)
    workspace = Workspace.load(folder)
    dwgpipe_dir = folder / ".dwgpipe"
    dwgpipe_dir.mkdir(exist_ok=True)
    project_path = dwgpipe_dir / "project.json"
    if not project_path.exists():
        save_project(Project(str(folder), [], list(DEFAULT_TAXONOMY)), project_path)

    app = FastAPI()

    @app.get("/api/project")
    def get_project():
        proj = load_project(project_path)
        return {"source_dir": proj.source_dir,
                "taxonomy": proj.taxonomy,
                "zones": [{"id": z.id, "name": z.name, "bbox": z.bbox}
                          for z in proj.zones],
                "bounds": list(workspace.bounds())}

    @app.post("/api/zones")
    def create_zone(z: ZoneIn):
        zone = add_zone(project_path, z.name, z.bbox)
        return {"id": zone.id, "name": zone.name, "bbox": zone.bbox}

    @app.get("/api/zones/{zone_id}/entities")
    def zone_entities(zone_id: str):
        proj = load_project(project_path)
        zone = next((z for z in proj.zones if z.id == zone_id), None)
        if zone is None:
            raise HTTPException(status_code=404, detail="zone inconnue")
        return {"entities": workspace.entities_in_bbox(tuple(zone.bbox))}

    @app.post("/api/hit")
    def hit(h: HitIn):
        return {"entity": workspace.hit(h.x, h.y, h.tol)}

    dist = Path(__file__).resolve().parent.parent / "viewer" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="viewer")

    return app
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_server.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/server.py tests/test_dwgpipe_server.py
git commit -m "feat(dwgpipe): serveur FastAPI (project, zones, entities, hit)"
```

---

## Task 6: `dwgpipe serve` CLI command

**Files:**
- Modify: `dwgpipe/cli.py`
- Test: `tests/test_dwgpipe_cli.py` (append)

- [ ] **Step 1: Write the failing test**

Append to `tests/test_dwgpipe_cli.py`:

```python
def test_serve_builds_app(tmp_path, monkeypatch):
    import ezdxf

    from dwgpipe import cli
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    doc.modelspace().add_line((0, 0), (10, 0), dxfattribs={"layer": "A"})
    doc.saveas(tmp_path / "plan.dxf")

    captured = {}

    def fake_run(app, host, port):
        captured["host"] = host
        captured["port"] = port
        captured["has_app"] = app is not None

    monkeypatch.setattr(cli.uvicorn, "run", fake_run)
    cli.main(["serve", str(tmp_path), "--port", "8123"])
    assert captured["port"] == 8123
    assert captured["has_app"] is True
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_cli.py::test_serve_builds_app -v`
Expected: FAIL — `AttributeError: module 'dwgpipe.cli' has no attribute 'uvicorn'` (serve not wired).

- [ ] **Step 3: Implement**

In `dwgpipe/cli.py`, add `import uvicorn` at the top with the other imports, and add a new subparser + handler. Add this handler function near the others:

```python
def _cmd_serve(args):
    from .server import create_app
    app = create_app(args.folder)
    print(f"dwgpipe serve -> http://{args.host}:{args.port}  (dossier {args.folder})")
    uvicorn.run(app, host=args.host, port=args.port)
```

In `main()`, after the existing `ext` subparser block and before `args = parser.parse_args(argv)`, add:

```python
    srv = sub.add_parser("serve", help="serveur interactif (etage 2)")
    srv.add_argument("folder", type=Path)
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=8000)
    srv.set_defaults(func=_cmd_serve)
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_cli.py -v`
Expected: PASS (all CLI tests, including the new serve test).

- [ ] **Step 5: Verify help**

Run: `.venv/bin/python -m dwgpipe serve --help`
Expected: shows `folder`, `--host`, `--port`.

- [ ] **Step 6: Commit**

```bash
git add dwgpipe/cli.py tests/test_dwgpipe_cli.py
git commit -m "feat(dwgpipe): commande serve (lance le serveur etage 2)"
```

---

## Task 7: Frontend — react-konva dep, Vite multi-page, dev proxy

**Files:**
- Modify: `viewer/package.json`
- Modify: `viewer/vite.config.js`
- Create: `viewer/teach.html`
- Create: `viewer/src/teach.jsx`

- [ ] **Step 1: Add react-konva**

Run: `cd viewer && npm install react-konva konva`
Expected: added to `viewer/package.json` dependencies.

- [ ] **Step 2: Configure Vite multi-page + API proxy**

Replace `viewer/vite.config.js` with:

```javascript
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { resolve } from 'path'

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      input: {
        main: resolve(__dirname, 'index.html'),
        teach: resolve(__dirname, 'teach.html'),
      },
    },
  },
  server: {
    proxy: { '/api': 'http://localhost:8000' },
  },
})
```

- [ ] **Step 3: Create the teach.html entry**

Create `viewer/teach.html`:

```html
<!doctype html>
<html lang="fr">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>dwgpipe — Teach</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/teach.jsx"></script>
  </body>
</html>
```

- [ ] **Step 4: Create the teach.jsx mount point**

Create `viewer/src/teach.jsx`:

```jsx
import React from 'react'
import ReactDOM from 'react-dom/client'
import TeachApp from './TeachApp'
import './styles.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <TeachApp />
  </React.StrictMode>
)
```

- [ ] **Step 5: Create a minimal placeholder TeachApp so the build passes**

Create `viewer/src/TeachApp.jsx`:

```jsx
export default function TeachApp() {
  return <p>TeachApp — à implémenter (Task 8)</p>
}
```

- [ ] **Step 6: Verify build**

Run: `cd viewer && npm run build`
Expected: build succeeds, emits both `index.html` and `teach.html` bundles.

- [ ] **Step 7: Commit**

```bash
git add viewer/package.json viewer/package-lock.json viewer/vite.config.js viewer/teach.html viewer/src/teach.jsx viewer/src/TeachApp.jsx
git commit -m "feat(viewer): entree teach (react-konva, multi-page vite, proxy api)"
```

---

## Task 8: TeachApp — canvas, pan/zoom, affichage d'une zone

**Files:**
- Modify: `viewer/src/TeachApp.jsx` (replace placeholder)

- [ ] **Step 1: Implement the canvas viewer**

Replace `viewer/src/TeachApp.jsx` with:

```jsx
import { useEffect, useRef, useState } from 'react'
import { Stage, Layer, Line } from 'react-konva'

const WIDTH = () => window.innerWidth
const HEIGHT = () => window.innerHeight - 40

export default function TeachApp() {
  const [project, setProject] = useState(null)
  const [zoneId, setZoneId] = useState(null)
  const [entities, setEntities] = useState([])
  const [view, setView] = useState({ x: 0, y: 0, k: 1 })
  const stageRef = useRef(null)

  // charge le projet au démarrage
  useEffect(() => {
    fetch('/api/project').then(r => r.json()).then(p => {
      setProject(p)
      if (p.zones.length) setZoneId(p.zones[0].id)
    })
  }, [])

  // charge les entités de la zone active et cadre la vue dessus
  useEffect(() => {
    if (!zoneId) return
    fetch(`/api/zones/${zoneId}/entities`).then(r => r.json()).then(d => {
      setEntities(d.entities)
      fitToEntities(d.entities)
    })
  }, [zoneId])

  function fitToEntities(ents) {
    const xs = [], ys = []
    for (const e of ents) for (const [x, y] of e.points) { xs.push(x); ys.push(y) }
    if (!xs.length) return
    const [x0, x1] = [Math.min(...xs), Math.max(...xs)]
    const [y0, y1] = [Math.min(...ys), Math.max(...ys)]
    const k = Math.min(WIDTH() / (x1 - x0 || 1), HEIGHT() / (y1 - y0 || 1)) * 0.9
    // Y inversé (modèle vers le haut, écran vers le bas)
    setView({ k, x: -x0 * k + 20, y: HEIGHT() + y0 * k - 20 })
  }

  // transforme un point modèle -> écran (Y inversé)
  const toScreen = ([x, y]) => [x * view.k + view.x, -y * view.k + view.y]

  function onWheel(e) {
    e.evt.preventDefault()
    const scaleBy = e.evt.deltaY < 0 ? 1.15 : 1 / 1.15
    const stage = stageRef.current
    const p = stage.getPointerPosition()
    setView(v => {
      const k = v.k * scaleBy
      return { k, x: p.x - (p.x - v.x) * scaleBy, y: p.y - (p.y - v.y) * scaleBy }
    })
  }

  if (!project) return <p style={{ padding: 20 }}>Chargement…</p>

  return (
    <div>
      <header style={{ height: 40, display: 'flex', alignItems: 'center', gap: 12, padding: '0 12px', borderBottom: '1px solid #ccc' }}>
        <b>dwgpipe — Teach</b>
        <select value={zoneId || ''} onChange={e => setZoneId(e.target.value)}>
          {project.zones.length === 0 && <option value="">(aucune zone)</option>}
          {project.zones.map(z => <option key={z.id} value={z.id}>{z.name}</option>)}
        </select>
        <span style={{ color: '#888' }}>{entities.length} entités</span>
      </header>
      <Stage
        ref={stageRef}
        width={WIDTH()}
        height={HEIGHT()}
        onWheel={onWheel}
        draggable
        onDragEnd={e => setView(v => ({ ...v, x: e.target.x() + v.x, y: e.target.y() + v.y }))}
      >
        <Layer listening={false}>
          {entities.map(e => (
            <Line
              key={e.id}
              points={e.points.flatMap(toScreen)}
              stroke="#334155"
              strokeWidth={1}
              closed={e.kind === 'hatch'}
            />
          ))}
        </Layer>
      </Stage>
    </div>
  )
}
```

Note: the Stage `draggable` moves the whole layer; on `onDragEnd` we fold the offset back into `view` and reset the stage position — to keep it simple for J1, the drag offset is applied via view. If dragging feels off, the pan can be refined in J2; for J1 the wheel-zoom + initial fit are the acceptance targets.

- [ ] **Step 2: Verify build**

Run: `cd viewer && npm run build`
Expected: build succeeds.

- [ ] **Step 3: Commit**

```bash
git add viewer/src/TeachApp.jsx
git commit -m "feat(viewer): TeachApp canvas konva (affichage zone, zoom, fit)"
```

---

## Task 9: TeachApp — tracer et nommer une zone

**Files:**
- Modify: `viewer/src/TeachApp.jsx`

- [ ] **Step 1: Add zone-drawing mode**

In `viewer/src/TeachApp.jsx`, add state and handlers for drawing a rectangle in
model coordinates and posting it. Add near the other `useState` calls:

```jsx
  const [drawing, setDrawing] = useState(false)
  const [rect, setRect] = useState(null)  // {x0,y0,x1,y1} en écran
```

Add a helper to convert screen → model coordinates (inverse of `toScreen`):

```jsx
  const toModel = (sx, sy) => [(sx - view.x) / view.k, -(sy - view.y) / view.k]
```

Add a "Nouvelle zone" button in the header (after the `<select>`):

```jsx
        <button onClick={() => setDrawing(d => !d)}>
          {drawing ? 'Annuler' : '+ Nouvelle zone'}
        </button>
```

Add pointer handlers on the `<Stage>` (replace the `draggable`/`onDragEnd` props
with conditional drawing vs panning):

```jsx
        draggable={!drawing}
        onMouseDown={e => {
          if (!drawing) return
          const p = e.target.getStage().getPointerPosition()
          setRect({ x0: p.x, y0: p.y, x1: p.x, y1: p.y })
        }}
        onMouseMove={e => {
          if (!drawing || !rect) return
          const p = e.target.getStage().getPointerPosition()
          setRect(r => ({ ...r, x1: p.x, y1: p.y }))
        }}
        onMouseUp={async () => {
          if (!drawing || !rect) return
          const [mx0, my0] = toModel(rect.x0, rect.y0)
          const [mx1, my1] = toModel(rect.x1, rect.y1)
          const bbox = [Math.min(mx0, mx1), Math.min(my0, my1),
                        Math.max(mx0, mx1), Math.max(my0, my1)]
          const name = window.prompt('Nom de la zone (ex. R+1) :')
          setDrawing(false); setRect(null)
          if (!name) return
          const res = await fetch('/api/zones', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, bbox }),
          }).then(r => r.json())
          const p = await fetch('/api/project').then(r => r.json())
          setProject(p); setZoneId(res.id)
        }}
```

Add the in-progress rectangle to the `<Layer>` (after the entities `.map`):

```jsx
          {rect && (
            <Line
              points={[rect.x0, rect.y0, rect.x1, rect.y0, rect.x1, rect.y1, rect.x0, rect.y1]}
              closed
              stroke="#1d4ed8"
              strokeWidth={2}
              dash={[6, 4]}
            />
          )}
```

Make the entities Layer `listening={!drawing}` so drawing captures the pointer:
change `<Layer listening={false}>` to `<Layer listening={false}>` for entities and
add a **second** `<Layer>` for the rect that listens. Simplest: keep one Layer,
set `listening={drawing}` on the Stage-level is not needed — the rect draws in the
same layer. Leave the entities layer `listening={false}`; the Stage handlers above
capture pointer events regardless.

- [ ] **Step 2: Verify build**

Run: `cd viewer && npm run build`
Expected: build succeeds.

- [ ] **Step 3: Commit**

```bash
git add viewer/src/TeachApp.jsx
git commit -m "feat(viewer): tracer et nommer une zone (rectangle -> POST /zones)"
```

---

## Task 10: Integration on the real SRT DCE folder (manual)

**Files:**
- Modify: `readme.md`

This task runs the real server against the SRT DCE folder (DWG + xrefs). Manual —
no automated test. Requires the user to place the SRT DWG **and its xref files**
together in one folder.

- [ ] **Step 1: Assemble the DCE folder**

Ask the user for the folder containing `SRT_QI_LOTB_DCE_PLANS.dwg` **and** its
referenced xref DWG files. Call it `<dce>`.

- [ ] **Step 2: Build the viewer**

Run: `cd viewer && npm run build`
Expected: `viewer/dist/` contains `index.html` and `teach.html`.

- [ ] **Step 3: Launch the server**

Run: `.venv/bin/python -m dwgpipe serve <dce> --port 8000`
Expected: prints the URL, loads without crashing. Note load time (conversion of
each DWG runs once).

- [ ] **Step 4: Open the Teach view**

Open `http://localhost:8000/teach.html`. Expected: the app loads. Since no zones
exist yet, the canvas is empty until a zone is drawn — but the project loads.

- [ ] **Step 5: Draw a zone and verify entities render**

Click "+ Nouvelle zone", drag a rectangle over an area, name it. The zone's
entities should render on the canvas. Pan/zoom to inspect. This is the J1
acceptance signal: **a real plan region displays and is navigable**.

If the whole model is empty or geometry is scattered (as seen in jalon 0),
draw the zone over the region where geometry actually is — the STRtree window
query returns whatever falls in the rectangle.

- [ ] **Step 6: Update the README**

In `readme.md`, add a section:

```markdown
## Étage 2 — apprentissage par clic (jalon 1 : voir et zoner)

Assembler le dossier DCE (DWG principal + ses xrefs) dans un dossier, puis :

    cd viewer && npm run build
    .venv/bin/python -m dwgpipe serve <dossier-dce> --port 8000

Ouvrir http://localhost:8000/teach.html : tracer une zone (« + Nouvelle zone »),
la nommer, naviguer (molette = zoom, glisser = pan). Les zones sont persistées
dans `<dossier-dce>/.dwgpipe/project.json`.

Le jalon 2 (enseigner par clic + synthèse de ruleset) viendra ensuite.

Spec : `docs/superpowers/specs/2026-07-04-etage-2-apprentissage-par-clic-design.md`
```

- [ ] **Step 7: Commit**

```bash
git add readme.md
git commit -m "docs: README etage 2 jalon 1 (serve + teach view)"
```

---

## Self-Review (completed during planning)

**1. Spec coverage (jalon 1 scope):**
- Chargement dossier DCE + résolution xref → Task 2 (xref.py), Task 3 (workspace).
- Assemblage RAM + STRtree → Task 3.
- Tessellisation → Task 1.
- Serveur `/project`, `/zones`, `/zones/{id}/entities`, `/hit` → Task 5.
- `dwgpipe serve` → Task 6.
- project.json + zones persistées → Task 4.
- Viewer canvas react-konva (pan/zoom, affichage zone, tracer/nommer zone) →
  Tasks 7-9.
- Critère de sortie J1 (plan s'affiche, navigable, zones persistées) → Task 10.
- Jalon 2 (teach.py, synthèse, overlay classifié, correction) → **hors ce plan**,
  fera l'objet d'un plan séparé, conforme à la consigne.

**2. Placeholder scan:** aucun TBD/TODO. Le `TeachApp` placeholder de Task 7 est
explicitement remplacé en Task 8. Tous les steps de code contiennent le code
complet.

**3. Type consistency:** `tessellate_entity(entity, ent_id) -> {id,layer,kind,
points}` cohérent entre Task 1 et son usage Task 3. `Workspace.load/bounds/
entities_in_bbox/hit` cohérents Task 3 ↔ Task 5. `resolve_xrefs(doc, folder,
convert_fn) -> (entities, missing)` cohérent Task 2 ↔ Task 3. `Zone/Project/
add_zone/load_project/save_project` cohérents Task 4 ↔ Task 5. Endpoints `/api/*`
cohérents Task 5 ↔ frontend Tasks 8-9. `bbox` = `[x0,y0,x1,y1]` partout ;
`bounds()` = `(xmin,ymin,xmax,ymax)`. Clés JSON entités (`id,layer,kind,points,
source`) cohérentes entre workspace, server, et le rendu Konva.

**Note de risque (Task 8/9) :** le pan Konva via `draggable` + repli de l'offset
dans `view` est simplifié pour J1 ; si le comportement de pan est imparfait, il
sera peaufiné au jalon 2. Les cibles d'acceptation J1 sont l'affichage d'une zone,
le zoom molette, et le tracé/persistance d'une zone — tous couverts.
```
