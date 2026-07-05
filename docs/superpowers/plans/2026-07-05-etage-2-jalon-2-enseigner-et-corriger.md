# Étage 2 — Jalon 2 « Enseigner et corriger » Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ajouter la boucle d'apprentissage par clic au serveur du jalon 1 : cliquer une entité remonte l'identité de son bloc, une synthèse déterministe généralise en règles versionnées, l'overlay classifié et le métré live s'affichent, et le ruleset rejoue à l'identique via la CLI — le tout en tenant les trois enseignements LOUVRES (identité au clic malgré l'explosion, plafonds de payload, calibration d'échelle + vue d'ensemble).

**Architecture :** On étend le socle jalon 1 (`workspace.py`, `server.py`, `TeachApp.jsx`) sans casser l'étage 3. Le `Workspace` porte désormais, pour chaque primitive éclatée, l'identité de l'INSERT de premier niveau (`insert_ref`) ; il expose en parallèle une « assembly » d'entités **non éclatées** (docs principaux + xrefs résolues) sur laquelle tournent les extracteurs jalon 0 (`blocks.py`, `walls.py`) via un module de classification partagé `classify.py` — garant de la parité serveur/CLI. La synthèse de règles (`teach.py`) est une fonction pure testée en TDD serré. Calibration et vue d'ensemble sont deux modules purs (`overview.py`, helpers d'unités) branchés sur de nouveaux endpoints.

**Tech Stack :** Python — ezdxf 1.4.4 (`ezdxf.bbox.extents`), shapely 2.1 (`STRtree`, indices entiers), FastAPI + uvicorn, httpx (TestClient), `datetime` (horodatage rulesets). Front — React 18 + react-konva 18.2.16 (déjà installés). Réutilise `convert.py`, `units.py`, `ruleset.py`, `blocks.py`, `walls.py`, `project.py` du socle existant.

---

## Reality notes (read before starting)

- **Lancer les tests :** `.venv/bin/python -m pytest <chemin> -v` (le venv du repo contient ezdxf, shapely, fastapi, httpx). Ne pas utiliser `python3` système (deps absentes).
- **Handles DXF (vérifié runtime) :** après `ezdxf.readfile`, un INSERT du modelspace a un `.dxf.handle` stable (ex. `'34'`). Les entités rendues par `virtual_entities()` ont `handle = None`. **Donc l'identité d'une sous-primitive éclatée = le handle de l'INSERT de premier niveau**, jamais son propre handle. `entity.copy()` (xrefs) **perd** le handle → pour les entités d'xref, `handle` est best-effort (`""`) ; ce n'est pas grave, les murs d'xref s'enseignent par **calque**, pas par handle.
- **Layer de l'INSERT :** `insert.dxf.layer` (souvent `"0"`) est le calque de l'unité ; les sous-primitives portent leur propre calque (`"BLK"`, `"0"`…). Le jalon 2 doit exposer les deux : `layer` d'affichage (sous-primitive) **et** `insert_ref.layer` (unité).
- **bbox sans explosion (vérifié) :** `from ezdxf import bbox; ext = bbox.extents([insert])` → `ext.has_data`, `ext.extmin`, `ext.extmax` (tuples 3D). Sert à dessiner le contour d'un bloc sur-budget sans l'éclater.
- **Comptage sur-budget sans matérialiser 77 000 entités :** `_iter_drawable` est un **générateur** ; on itère avec early-exit à `cap+1` (cf. Task 5). Ne jamais faire `list(virtual_entities())` sur un bloc potentiellement énorme sans borne.
- **shapely 2.1 `STRtree` :** renvoie des **indices entiers** dans la liste `geoms` parallèle à `records`. Pattern déjà en place dans `workspace.py` — le conserver.
- **Extracteurs jalon 0 — signatures figées (ne pas changer) :** `extract_blocks(msp, ruleset, unit_scale)` itère `msp.query("INSERT")` ; `extract_walls(msp, ruleset, unit_scale)` itère `for e in msp` et `iter_segments(msp, layers)`. Ils n'ont besoin que de `__iter__` et `query(dxftype)` → un **adaptateur** léger suffit (Task 2), pas un vrai `Doc` ezdxf.
- **Ruleset schéma inchangé (v0) :** `VALID_DISCRIMINANTS = {"block_name", "layer"}`. Les règles apprises réutilisent ces deux discriminants ; l'épaisseur voile/cloison est un **`params.min_thickness_m`** sur une règle `layer` (c'est déjà ce que lit `walls.py`). **Aucun nouveau discriminant.** `Rule(class_name, discriminant, patterns, params, source)` gagne juste `source="learned"` + on stocke `examples`/`counter_examples`/`confidence` dans `params`... → **non** : voir Shared shapes, on met la provenance dans le fichier ruleset au niveau règle mais on ne l'injecte pas dans le dataclass `Rule` (l'étage 3 l'ignore). On sérialise des clés additives que `load_ruleset` ignore déjà (il ne lit que class/discriminant/patterns/params/source).
- **Fixtures :** réutiliser `tests/dwgpipe_fixtures.py` (`new_doc`, `add_wall_pair`, `add_block_def`, `add_insert`) et les helpers `_make_sub` / `_make_main_with_xref` de `tests/test_dwgpipe_xref.py`.
- **Front sans runner JS :** comme au jalon 1, les tâches front se valident par `cd viewer && npm run build` (compile sans erreur) + une vérification manuelle décrite. Pas de tests unitaires JS.
- **Le viewer PNG jalon 0 (`viewer/src/App.jsx`, `index.html`) n'est PAS touché.** Tout se passe dans `TeachApp.jsx` (entrée `teach.html`).
- **Commits fréquents**, un par tâche, message `feat:`/`test:` en français court.

## Shared data shapes (types utilisés entre tâches — noms identiques partout)

```python
# workspace.py — EntityRecord enrichi
@dataclass
class EntityRecord:
    id: str            # "e{n}", id d'affichage (ordre de chargement), non stable inter-session
    layer: str         # calque de la primitive affichée (sous-géométrie pour un éclaté)
    kind: str          # "line"|"polyline"|"arc"|"circle"|"hatch"|"block_outline"
    points: list       # [[x,y], ...]
    bbox: tuple        # (xmin,ymin,xmax,ymax)
    source: str        # "main" | "xref"
    handle: str        # handle de l'UNITÉ (INSERT parent pour un éclaté ; propre handle sinon ; "" si inconnu)
    source_file: str   # stem du fichier d'origine ("plan-r1", ...)
    insert_ref: dict | None   # {"block","handle","layer"} pour un éclaté/outline ; None pour une entité directe

# workspace.py — hit() renvoie une UNITÉ
# entité directe : {"type":"entity","id","layer","kind","handle","source_file"}
# unité INSERT   : {"type":"insert","block","layer","handle","source_file","member_ids":[...],"bbox":[...]}

# workspace.py — zone_payload(bbox) -> dict
# {"entities":[{"id","layer","kind","points","iref"?}],   # iref = handle d'INSERT si éclaté/outline
#  "inserts":{handle:{"block","layer","source_file"}},
#  "truncated":bool, "total":int}

# overview.py
def robust_bounds(records, lo=1.0, hi=99.0) -> tuple   # (xmin,ymin,xmax,ymax) sur percentiles des centres
def cluster_bboxes(records, grid=64, max_clusters=50) -> list[dict]  # [{"bbox","count","label"}]

# teach.py — cœur pur
@dataclass
class Example:
    ref: dict                 # {"file":str,"handle":str}
    class_name: str
    is_insert: bool
    block: str | None         # nom de bloc effectif si insert (None sinon)
    layer: str                # insert_ref.layer si insert, sinon calque de l'entité
    thickness_m: float | None # épaisseur mesurée (classes murs) ; None si non mesurée

@dataclass
class Synthesis:
    rules: list               # list[dwgpipe.ruleset.Rule], source="learned"
    unresolved: list          # [class_name, ...] sans discriminant
    conflicts: list           # [{"ref":{...},"classes":[...]}]

def synthesize(examples, counter_examples, taxonomy) -> Synthesis

# walls.py — mesure pure
def measure_pair_thickness(segment, candidates, angle_tol=2.0) -> float | None  # unités de dessin

# classify.py — parité serveur/CLI
def classify_features(source, ruleset, unit_scale, bbox=None) -> dict
# source = objet avec __iter__ + query(dxftype)  (Workspace.assembly() ou un msp ezdxf)
# retour : {"walls":[...], "markers":[...], "metre":{"voile_ml","cloison_ml","counts":{...},"unclassified":int}}

# project.py — Project enrichi
@dataclass
class Project:
    source_dir: str
    zones: list
    taxonomy: list
    unit_scale: float | None = None     # mètres par unité de dessin ; None = à calibrer
    calibration: dict | None = None     # {"p1":[x,y],"p2":[x,y],"real_m":float}
```

## Constantes nommées (déclarer en tête de `workspace.py`)

```python
BLOCK_EXPLODE_BUDGET = 200     # sous-primitives max par INSERT avant repli en contour
ZONE_PRIMITIVE_CAP = 20000     # primitives max par réponse de zone
```

---

## Task 1 : `insert_ref` — propagation de l'identité de l'INSERT de premier niveau

**Files:**
- Modify: `dwgpipe/workspace.py` (EntityRecord, `_iter_drawable`, `Workspace.load`, `_as_dict`)
- Test: `tests/test_dwgpipe_workspace_insertref.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_workspace_insertref.py
import ezdxf
from dwgpipe.workspace import Workspace


def _make_block_plan(path):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("PORTE_90")
    blk.add_line((0, 0), (2, 0), dxfattribs={"layer": "BLK"})
    blk.add_line((2, 0), (2, 1), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("PORTE_90", (5, 5), dxfattribs={"layer": "menuiserie-INT"})
    msp.add_line((0, 0), (9, 0), dxfattribs={"layer": "MUR"})  # entité directe
    doc.saveas(path)


def test_exploded_subentities_carry_insert_ref(tmp_path):
    _make_block_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    recs = ws._records
    block_recs = [r for r in recs if r.insert_ref is not None]
    assert len(block_recs) == 2  # les 2 lignes du bloc
    for r in block_recs:
        assert r.insert_ref["block"] == "PORTE_90"
        assert r.insert_ref["layer"] == "menuiserie-INT"  # calque de l'INSERT
        assert r.insert_ref["handle"]  # non vide
        assert r.handle == r.insert_ref["handle"]  # handle de l'unité = INSERT parent
        assert r.source_file == "plan"


def test_direct_entities_have_no_insert_ref(tmp_path):
    _make_block_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    direct = [r for r in ws._records if r.insert_ref is None]
    assert len(direct) == 1
    assert direct[0].layer == "MUR"
    assert direct[0].insert_ref is None
    assert direct[0].handle  # propre handle non vide
    assert direct[0].source_file == "plan"
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_insertref.py -v`
Expected: FAIL (`EntityRecord` sans `handle`/`source_file`/`insert_ref`, ou TypeError).

- [ ] **Step 3 : Implémenter**

Dans `dwgpipe/workspace.py` :

Ajouter les constantes en tête (après les imports) :
```python
BLOCK_EXPLODE_BUDGET = 200
ZONE_PRIMITIVE_CAP = 20000
```

Enrichir le dataclass :
```python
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
```

Remplacer `_iter_drawable` pour propager le contexte du premier INSERT :
```python
def _insert_ctx(insert):
    return {"block": insert.dxf.name,
            "handle": insert.dxf.handle or "",
            "layer": insert.dxf.layer}


def _iter_drawable(entity, xref_names, insert_ctx=None, depth=0):
    """Rend (entité_tessellisable, insert_ctx). insert_ctx = identité de
    l'INSERT de PREMIER niveau (None pour une entité directe)."""
    if entity.dxftype() != "INSERT":
        yield entity, insert_ctx
        return
    if entity.dxf.name in xref_names:
        return  # xref : géré par resolve_xrefs
    if depth >= _MAX_EXPLODE_DEPTH:
        return
    ctx = insert_ctx or _insert_ctx(entity)  # fige le 1er niveau
    try:
        virtuals = list(entity.virtual_entities())
    except Exception:
        return
    for v in virtuals:
        yield from _iter_drawable(v, xref_names, ctx, depth + 1)
```

Dans `Workspace.load`, remplacer `add` et la boucle d'ingestion. Nouvelle `add` :
```python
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
                getattr(entity.dxf, "handle", "") or "")
            records.append(EntityRecord(
                tess["id"], tess["layer"], tess["kind"], tess["points"],
                bbox, source, handle, source_file, insert_ref))
            geoms.append(geom)
            counter[0] += 1
```

Remplacer la boucle d'ingestion des entités principales par un helper `ingest` (défini juste avant la boucle `for src in mains`) :
```python
        def ingest(top, source, source_file, xref_names):
            drawn = _iter_drawable(top, xref_names)
            for drawable, ctx in drawn:
                add(drawable, source, source_file, ctx)
```
et l'appeler :
```python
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
                xname = tag.split(":", 1)[1] if ":" in tag else "xref"
                ingest(e, "xref", xname, set())
```
(les entités d'xref résolues repassent par `_iter_drawable` avec `xref_names=set()` → leurs INSERT embarqués s'éclatent aussi et portent leur `insert_ref`.)

Mettre à jour `_as_dict` pour exposer `iref` :
```python
    def _as_dict(self, r):
        d = {"id": r.id, "layer": r.layer, "kind": r.kind,
             "points": r.points, "source": r.source}
        if r.insert_ref is not None:
            d["iref"] = r.handle
        return d
```

- [ ] **Step 4 : Lancer, vérifier le succès + non-régression**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_insertref.py tests/test_dwgpipe_workspace.py -v`
Expected: PASS (nouveaux + anciens tests workspace).

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/workspace.py tests/test_dwgpipe_workspace_insertref.py
git commit -m "feat(workspace): insert_ref porte l'identité du bloc de premier niveau"
```

---

## Task 2 : Assembly d'entités non éclatées (pour les extracteurs)

**Files:**
- Modify: `dwgpipe/workspace.py` (capturer les entités source, ajouter `assembly()`)
- Test: `tests/test_dwgpipe_workspace_assembly.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_workspace_assembly.py
import ezdxf
from dwgpipe.workspace import Workspace


def _make_plan(path):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("P1")
    blk.add_line((0, 0), (1, 0), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("P1", (5, 5), dxfattribs={"layer": "PORTES"})
    msp.add_line((0, 0), (9, 0), dxfattribs={"layer": "MUR"})
    doc.saveas(path)


def test_assembly_preserves_inserts_and_lines(tmp_path):
    _make_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    asm = ws.assembly()
    inserts = list(asm.query("INSERT"))
    assert len(inserts) == 1
    assert inserts[0].dxf.name == "P1"
    lines = [e for e in asm if e.dxftype() == "LINE"]
    assert len(lines) == 1  # la ligne directe (le bloc N'EST PAS éclaté ici)
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_assembly.py -v`
Expected: FAIL (`Workspace` sans `assembly`).

- [ ] **Step 3 : Implémenter**

Dans `workspace.py`, ajouter un adaptateur et capturer les entités source dans `load` :

```python
class _Assembly:
    """Adaptateur minimal pour les extracteurs jalon 0 : __iter__ + query."""
    def __init__(self, entities):
        self._entities = entities

    def __iter__(self):
        return iter(self._entities)

    def query(self, dxftype):
        return [e for e in self._entities if e.dxftype() == dxftype]
```

`Workspace.__init__` prend et stocke les entités source :
```python
    def __init__(self, records, geoms, missing_xrefs=None, source_entities=None):
        self._records = records
        self._geoms = geoms
        self._tree = STRtree(geoms) if geoms else None
        self.missing_xrefs = list(missing_xrefs) if missing_xrefs else []
        self._source_entities = source_entities or []

    def assembly(self):
        return _Assembly(self._source_entities)
```

Dans `load`, accumuler les entités source **non éclatées** (INSERT de premier niveau + lignes directes + entités d'xref résolues, hors blocs xref) :
```python
        source_entities = []
```
Dans `ingest`, avant d'éclater, capturer le top-level pertinent :
```python
        def ingest(top, source, source_file, xref_names):
            t = top.dxftype()
            if not (t == "INSERT" and top.dxf.name in xref_names):
                source_entities.append(top)  # extractible tel quel
            for drawable, ctx in _iter_drawable(top, xref_names):
                add(drawable, source, source_file, ctx)
```
Et passer à la construction :
```python
        return cls(records, geoms, missing_xrefs=missing_xrefs,
                   source_entities=source_entities)
```

- [ ] **Step 4 : Lancer, vérifier**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_assembly.py tests/test_dwgpipe_workspace.py tests/test_dwgpipe_workspace_insertref.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/workspace.py tests/test_dwgpipe_workspace_assembly.py
git commit -m "feat(workspace): expose une assembly non éclatée pour les extracteurs"
```

---

## Task 3 : `hit()` remonte l'unité (INSERT ou entité)

**Files:**
- Modify: `dwgpipe/workspace.py` (`hit`)
- Test: `tests/test_dwgpipe_workspace_hit_unit.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_workspace_hit_unit.py
import ezdxf
from dwgpipe.workspace import Workspace


def _make_plan(path):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("PORTE_90")
    blk.add_line((0, 0), (2, 0), dxfattribs={"layer": "BLK"})
    blk.add_line((2, 0), (2, 1), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("PORTE_90", (5, 5), dxfattribs={"layer": "menuiserie-INT"})
    msp.add_line((0, 0), (9, 0), dxfattribs={"layer": "MUR"})
    doc.saveas(path)


def test_hit_on_block_returns_insert_unit(tmp_path):
    _make_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    hit = ws.hit(5, 5, tol=0.3)  # sur une ligne du bloc
    assert hit["type"] == "insert"
    assert hit["block"] == "PORTE_90"
    assert hit["layer"] == "menuiserie-INT"
    assert hit["handle"]
    assert len(hit["member_ids"]) == 2  # les 2 lignes du bloc
    assert len(hit["bbox"]) == 4


def test_hit_on_direct_line_returns_entity(tmp_path):
    _make_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    hit = ws.hit(4.5, 0, tol=0.3)  # sur la ligne MUR directe
    assert hit["type"] == "entity"
    assert hit["layer"] == "MUR"
    assert hit["handle"]
    assert "source_file" in hit


def test_hit_miss_returns_none(tmp_path):
    _make_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    assert ws.hit(500, 500, tol=0.3) is None
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_hit_unit.py -v`
Expected: FAIL (`hit` renvoie l'ancien dict plat).

- [ ] **Step 3 : Implémenter**

Remplacer `Workspace.hit` :
```python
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
```

- [ ] **Step 4 : Lancer, vérifier + non-régression serveur**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_hit_unit.py -v`
Expected: PASS.
Note : `tests/test_dwgpipe_server.py::test_hit` lit `r.json()["entity"]["layer"]` — toujours valide (le dict `entity` a `layer`). Il sera adapté en Task 9.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/workspace.py tests/test_dwgpipe_workspace_hit_unit.py
git commit -m "feat(workspace): hit remonte l'unité INSERT (bloc, calque, membres)"
```

---

## Task 4 : `zone_payload` — table `inserts` factorisée

**Files:**
- Modify: `dwgpipe/workspace.py` (ajouter `zone_payload`)
- Test: `tests/test_dwgpipe_workspace_payload.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_workspace_payload.py
import ezdxf
from dwgpipe.workspace import Workspace


def _make_plan(path):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("P1")
    blk.add_line((0, 0), (1, 0), dxfattribs={"layer": "BLK"})
    blk.add_line((1, 0), (1, 1), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("P1", (2, 2), dxfattribs={"layer": "PORTES"})
    msp.add_line((0, 0), (9, 0), dxfattribs={"layer": "MUR"})
    doc.saveas(path)


def test_zone_payload_factors_inserts(tmp_path):
    _make_plan(tmp_path / "plan.dxf")
    ws = Workspace.load(tmp_path)
    pl = ws.zone_payload((-1, -1, 10, 10))
    assert pl["truncated"] is False
    assert pl["total"] == len(pl["entities"])
    with_iref = [e for e in pl["entities"] if "iref" in e]
    assert len(with_iref) == 2
    handle = with_iref[0]["iref"]
    assert handle in pl["inserts"]
    assert pl["inserts"][handle]["block"] == "P1"
    assert pl["inserts"][handle]["layer"] == "PORTES"
    assert pl["inserts"][handle]["source_file"] == "plan"
    direct = [e for e in pl["entities"] if "iref" not in e]
    assert any(e["layer"] == "MUR" for e in direct)
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_payload.py -v`
Expected: FAIL (`zone_payload` inexistant).

- [ ] **Step 3 : Implémenter**

Ajouter à `Workspace` :
```python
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

    def zone_payload(self, bbox):
        recs = self._records_in(bbox)
        entities, inserts = [], {}
        for r in recs:
            entities.append(self._as_dict(r))
            if r.insert_ref is not None and r.handle not in inserts:
                inserts[r.handle] = {"block": r.insert_ref["block"],
                                     "layer": r.insert_ref["layer"],
                                     "source_file": r.source_file}
        return {"entities": entities, "inserts": inserts,
                "truncated": False, "total": len(entities)}
```
(La troncature réelle arrive en Task 6 ; ici `truncated` reste `False`.)

Refactor `entities_in_bbox` pour réutiliser `_records_in` (comportement identique) :
```python
    def entities_in_bbox(self, bbox):
        return [self._as_dict(r) for r in self._records_in(bbox)]
```

- [ ] **Step 4 : Lancer, vérifier + non-régression**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_payload.py tests/test_dwgpipe_workspace.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/workspace.py tests/test_dwgpipe_workspace_payload.py
git commit -m "feat(workspace): zone_payload avec table inserts factorisée"
```

---

## Task 5 : Plafond par INSERT → contour `block_outline`

**Files:**
- Modify: `dwgpipe/workspace.py` (`ingest` : early-exit + repli contour)
- Test: `tests/test_dwgpipe_workspace_budget.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_workspace_budget.py
import ezdxf
from dwgpipe.workspace import Workspace, BLOCK_EXPLODE_BUDGET


def _make_heavy_block(path, n):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("HEAVY")
    for i in range(n):
        blk.add_line((i, 0), (i, 1), dxfattribs={"layer": "BLK"})
    doc.modelspace().add_blockref("HEAVY", (0, 0), dxfattribs={"layer": "DETAIL"})
    doc.saveas(path)


def test_over_budget_block_becomes_clickable_outline(tmp_path):
    _make_heavy_block(tmp_path / "plan.dxf", BLOCK_EXPLODE_BUDGET + 100)
    ws = Workspace.load(tmp_path)
    outlines = [r for r in ws._records if r.kind == "block_outline"]
    assert len(outlines) == 1
    o = outlines[0]
    assert o.insert_ref["block"] == "HEAVY"
    assert o.insert_ref["layer"] == "DETAIL"
    assert o.handle == o.insert_ref["handle"]
    # aucun éclaté fidèle émis pour ce bloc
    assert not any(r.kind == "line" and r.insert_ref
                   and r.insert_ref["block"] == "HEAVY" for r in ws._records)
    # cliquable : le hit remonte l'unité INSERT
    hit = ws.hit(o.points[0][0], o.points[0][1], tol=0.5)
    assert hit["type"] == "insert" and hit["block"] == "HEAVY"


def test_under_budget_block_stays_exploded(tmp_path):
    _make_heavy_block(tmp_path / "plan.dxf", BLOCK_EXPLODE_BUDGET - 50)
    ws = Workspace.load(tmp_path)
    assert not any(r.kind == "block_outline" for r in ws._records)
    exploded = [r for r in ws._records if r.insert_ref
                and r.insert_ref["block"] == "HEAVY"]
    assert len(exploded) == BLOCK_EXPLODE_BUDGET - 50
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_budget.py -v`
Expected: FAIL (pas de repli, tous les traits éclatés).

- [ ] **Step 3 : Implémenter**

En tête de `workspace.py`, importer le module bbox :
```python
from ezdxf import bbox as _ezbbox
```

Ajouter un helper d'explosion bornée et un helper de contour :
```python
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
```

Réécrire `ingest` pour appliquer le budget aux INSERT de premier niveau :
```python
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
```

Étendre `_geom_for` pour traiter `block_outline` comme un polygone (hit fiable) :
```python
def _geom_for(points, kind):
    if len(points) < 2:
        return Point(points[0]) if points else None
    if kind in ("hatch", "block_outline") and len(points) >= 3:
        try:
            return Polygon(points)
        except Exception:
            return LineString(points)
    return LineString(points)
```

- [ ] **Step 4 : Lancer, vérifier + non-régression**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_budget.py tests/test_dwgpipe_workspace_insertref.py tests/test_dwgpipe_workspace.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/workspace.py tests/test_dwgpipe_workspace_budget.py
git commit -m "feat(workspace): plafond par INSERT, repli en contour cliquable"
```

---

## Task 6 : Plafond par zone → dégradation ordonnée puis troncature

**Files:**
- Modify: `dwgpipe/workspace.py` (`zone_payload` applique `ZONE_PRIMITIVE_CAP`)
- Test: `tests/test_dwgpipe_workspace_zonecap.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_workspace_zonecap.py
import ezdxf
from dwgpipe.workspace import Workspace
import dwgpipe.workspace as wsmod


def _make_many_blocks(path, n_blocks, lines_per_block):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("SYM")
    for i in range(lines_per_block):
        blk.add_line((i * 0.01, 0), (i * 0.01, 0.5), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    for k in range(n_blocks):
        msp.add_blockref("SYM", (k, 0), dxfattribs={"layer": "SYMBOLES"})
    doc.saveas(path)


def test_zone_degrades_then_truncates(tmp_path, monkeypatch):
    # cap bas pour forcer la dégradation avec une petite fixture
    monkeypatch.setattr(wsmod, "ZONE_PRIMITIVE_CAP", 20)
    _make_many_blocks(tmp_path / "plan.dxf", n_blocks=30, lines_per_block=10)
    ws = Workspace.load(tmp_path)
    pl = ws.zone_payload((-1, -1, 100, 100))
    # sous le plafond après dégradation en contours
    assert len(pl["entities"]) <= 20
    # des blocs ont été repliés en contours (un point-set par bloc)
    assert any(e["kind"] == "block_outline" for e in pl["entities"])
    # les inserts restent référencés (cliquables)
    assert pl["inserts"]
    # si tout ne rentre pas même en contours -> truncated
    assert pl["truncated"] in (True, False)
    assert pl["total"] >= len(pl["entities"])
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_zonecap.py -v`
Expected: FAIL (`zone_payload` n'applique pas de plafond).

- [ ] **Step 3 : Implémenter**

Remplacer `zone_payload` par une version qui plafonne. On compte une **primitive par entité émise** ; on dégrade d'abord les INSERT éclatés (les plus « lourds » en nombre de sous-primitives) en un seul contour, du plus lourd au plus léger, puis on tronque si nécessaire.

```python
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
            projected = len(emitted) + sum(len(g) for g in light) + len(grp)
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
```

- [ ] **Step 4 : Lancer, vérifier + non-régression**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_workspace_zonecap.py tests/test_dwgpipe_workspace_payload.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/workspace.py tests/test_dwgpipe_workspace_zonecap.py
git commit -m "feat(workspace): plafond de zone (dégradation contours + troncature signalée)"
```

---

## Task 7 : `project.py` — champs `unit_scale` et `calibration`

**Files:**
- Modify: `dwgpipe/project.py` (`Project`, `load_project`, `save_project`, helper set)
- Test: `tests/test_dwgpipe_project_calib.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_project_calib.py
from dwgpipe.project import Project, save_project, load_project, set_calibration


def test_roundtrip_unit_scale_and_calibration(tmp_path):
    p = tmp_path / "project.json"
    save_project(Project("dce", [], ["voile"], unit_scale=0.001,
                         calibration={"p1": [0, 0], "p2": [900, 0], "real_m": 0.9}),
                 p)
    proj = load_project(p)
    assert proj.unit_scale == 0.001
    assert proj.calibration["real_m"] == 0.9


def test_defaults_none(tmp_path):
    p = tmp_path / "project.json"
    save_project(Project("dce", [], ["voile"]), p)
    proj = load_project(p)
    assert proj.unit_scale is None
    assert proj.calibration is None


def test_set_calibration_computes_scale(tmp_path):
    p = tmp_path / "project.json"
    save_project(Project("dce", [], ["voile"]), p)
    scale = set_calibration(p, p1=[0, 0], p2=[900, 0], real_m=0.9)
    assert abs(scale - 0.001) < 1e-9
    assert abs(load_project(p).unit_scale - 0.001) < 1e-9
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_project_calib.py -v`
Expected: FAIL.

- [ ] **Step 3 : Implémenter**

Dans `project.py` :
```python
import math

@dataclass
class Project:
    source_dir: str
    zones: list
    taxonomy: list
    unit_scale: float = None
    calibration: dict = None
```

`load_project` — lire les nouveaux champs :
```python
def load_project(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    zones = [Zone(z["id"], z["name"], list(z["bbox"])) for z in raw.get("zones", [])]
    return Project(source_dir=raw["source_dir"], zones=zones,
                   taxonomy=raw.get("taxonomy", list(DEFAULT_TAXONOMY)),
                   unit_scale=raw.get("unit_scale"),
                   calibration=raw.get("calibration"))
```

`save_project` — écrire les nouveaux champs :
```python
def save_project(project, path):
    data = {"source_dir": project.source_dir,
            "zones": [asdict(z) for z in project.zones],
            "taxonomy": project.taxonomy,
            "unit_scale": project.unit_scale,
            "calibration": project.calibration}
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1))
```

Ajouter `set_calibration` :
```python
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
```

- [ ] **Step 4 : Lancer, vérifier + non-régression**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_project_calib.py tests/test_dwgpipe_project.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/project.py tests/test_dwgpipe_project_calib.py
git commit -m "feat(project): unit_scale + calibration persistés, set_calibration"
```

---

## Task 8 : Pré-remplissage d'échelle depuis `$INSUNITS`

**Files:**
- Modify: `dwgpipe/units.py` (ajouter `prefill_unit_scale`)
- Test: `tests/test_dwgpipe_units_prefill.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_units_prefill.py
import ezdxf
from dwgpipe.units import prefill_unit_scale


def _doc(insunits):
    d = ezdxf.new("R2018")
    d.header["$INSUNITS"] = insunits
    return d


def test_prefill_meters():
    assert prefill_unit_scale(_doc(6)) == 1.0


def test_prefill_mm():
    assert prefill_unit_scale(_doc(4)) == 0.001


def test_prefill_unknown_returns_none():
    assert prefill_unit_scale(_doc(0)) is None
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_units_prefill.py -v`
Expected: FAIL.

- [ ] **Step 3 : Implémenter**

Dans `units.py`, ajouter :
```python
def prefill_unit_scale(doc):
    """Échelle pré-remplie depuis $INSUNITS, ou None si non déclaré (=0)."""
    scale, status = resolve_unit_scale(doc)
    return scale if status == "resolved" else None
```

- [ ] **Step 4 : Lancer, vérifier**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_units_prefill.py tests/test_dwgpipe_units.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/units.py tests/test_dwgpipe_units_prefill.py
git commit -m "feat(units): prefill_unit_scale (None si INSUNITS absent)"
```

---

## Task 9 : Serveur — `/api/project` enrichi, `/api/calibration`, `/api/hit` unité

**Files:**
- Modify: `dwgpipe/server.py`, `dwgpipe/workspace.py` (exposer `insunits` détecté), `tests/test_dwgpipe_server.py` (adapter `test_hit`)
- Test: `tests/test_dwgpipe_server_calib.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_server_calib.py
import ezdxf
from fastapi.testclient import TestClient
from dwgpipe.server import create_app


def _make_project(tmp_path, insunits=0):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = insunits
    msp = doc.modelspace()
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "A"})
    doc.saveas(tmp_path / "plan.dxf")
    return tmp_path


def test_project_exposes_unit_scale_and_insunits(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path, insunits=0)))
    body = c.get("/api/project").json()
    assert body["unit_scale"] is None       # INSUNITS=0 -> à calibrer
    assert body["insunits"] == 0


def test_project_prefills_from_insunits(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path, insunits=4)))
    body = c.get("/api/project").json()
    assert abs(body["unit_scale"] - 0.001) < 1e-9


def test_post_calibration_persists_scale(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path, insunits=0)))
    r = c.post("/api/calibration", json={"p1": [0, 0], "p2": [900, 0], "real_m": 0.9})
    assert r.status_code == 200
    assert abs(r.json()["unit_scale"] - 0.001) < 1e-9
    assert abs(c.get("/api/project").json()["unit_scale"] - 0.001) < 1e-9


def test_hit_returns_unit(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path, insunits=6)))
    r = c.post("/api/hit", json={"x": 5, "y": 0, "tol": 1.0})
    ent = r.json()["entity"]
    assert ent["type"] == "entity" and ent["layer"] == "A"
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_server_calib.py -v`
Expected: FAIL.

- [ ] **Step 3 : Implémenter**

Dans `workspace.py`, capturer `$INSUNITS` du premier doc principal et le pré-remplissage. Ajouter au `Workspace` un attribut `insunits` et `prefill_scale` :
- Dans `load`, après avoir choisi `mains`, récupérer le doc principal de référence :
```python
        from .units import prefill_unit_scale
        ref_doc = docs[mains[0]] if mains else (next(iter(docs.values())) if docs else None)
        insunits = int(ref_doc.header.get("$INSUNITS", 0)) if ref_doc else 0
        prefill = prefill_unit_scale(ref_doc) if ref_doc else None
```
- Passer à `cls(...)` et stocker :
```python
        return cls(records, geoms, missing_xrefs=missing_xrefs,
                   source_entities=source_entities,
                   insunits=insunits, prefill_scale=prefill)
```
- `__init__` accepte et stocke `self.insunits = insunits or 0` et `self.prefill_scale = prefill_scale`.

Dans `server.py` :
- Import : `from .project import (..., set_calibration)`.
- À la création, si `project.json` est neuf, initialiser `unit_scale` avec le pré-remplissage :
```python
    if not project_path.exists():
        save_project(Project(str(folder), [], list(DEFAULT_TAXONOMY),
                             unit_scale=workspace.prefill_scale), project_path)
```
- `get_project` renvoie `unit_scale` + `insunits` :
```python
        return {"source_dir": proj.source_dir,
                "taxonomy": proj.taxonomy,
                "zones": [{"id": z.id, "name": z.name, "bbox": z.bbox}
                          for z in proj.zones],
                "bounds": list(workspace.bounds()),
                "missing_xrefs": workspace.missing_xrefs,
                "unit_scale": proj.unit_scale,
                "insunits": workspace.insunits}
```
- Nouveau modèle + endpoint :
```python
class CalibrationIn(BaseModel):
    p1: list = None
    p2: list = None
    real_m: float = None
    unit_scale: float = None

    ...

    @app.post("/api/calibration")
    def calibration(c: CalibrationIn):
        if c.unit_scale is not None:
            proj = load_project(project_path)
            proj.unit_scale = c.unit_scale
            save_project(proj, project_path)
            return {"unit_scale": c.unit_scale}
        scale = set_calibration(project_path, c.p1, c.p2, c.real_m)
        return {"unit_scale": scale}
```
- `/api/zones/{id}/entities` → utiliser `zone_payload` :
```python
    @app.get("/api/zones/{zone_id}/entities")
    def zone_entities(zone_id: str):
        proj = load_project(project_path)
        zone = next((z for z in proj.zones if z.id == zone_id), None)
        if zone is None:
            raise HTTPException(status_code=404, detail="zone inconnue")
        return workspace.zone_payload(tuple(zone.bbox))
```

Adapter le test existant `tests/test_dwgpipe_server.py::test_hit` (le dict `entity` a maintenant `type`) :
```python
def test_hit(tmp_path):
    c = _client(tmp_path)
    r = c.post("/api/hit", json={"x": 5, "y": 0, "tol": 1.0})
    assert r.json()["entity"]["layer"] == "A"
    r2 = c.post("/api/hit", json={"x": 50, "y": 50, "tol": 1.0})
    assert r2.json()["entity"] is None
```
(inchangé : `layer` toujours présent ; garder tel quel — il passe déjà.)

- [ ] **Step 4 : Lancer, vérifier + non-régression**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_server_calib.py tests/test_dwgpipe_server.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/server.py dwgpipe/workspace.py tests/test_dwgpipe_server_calib.py
git commit -m "feat(server): unit_scale+insunits dans /project, endpoint /calibration, zone_payload"
```

---

## Task 10 : `overview.py` — bounds robustes + clusters (pur)

**Files:**
- Create: `dwgpipe/overview.py`
- Test: `tests/test_dwgpipe_overview.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_overview.py
from dwgpipe.overview import robust_bounds, cluster_bboxes


class _Rec:
    def __init__(self, bbox):
        self.bbox = bbox


def _amas(cx, cy, n, spread=1.0):
    # n petits records autour de (cx,cy)
    out = []
    for i in range(n):
        x = cx + (i % 5) * spread
        y = cy + (i // 5) * spread
        out.append(_Rec((x, y, x + 0.2, y + 0.2)))
    return out


def test_robust_bounds_ignore_outlier():
    recs = _amas(0, 0, 40) + [_Rec((1e8, 1e8, 1e8 + 1, 1e8 + 1))]
    x0, y0, x1, y1 = robust_bounds(recs)
    assert x1 < 1000  # l'outlier à 1e8 est écarté par les percentiles


def test_cluster_two_amas_plus_outlier():
    recs = _amas(0, 0, 40) + _amas(500, 500, 40) + [_Rec((5000, 5000, 5001, 5001))]
    clusters = cluster_bboxes(recs)
    # au moins deux gros amas séparés
    big = [c for c in clusters if c["count"] >= 20]
    assert len(big) >= 2
    # chaque cluster porte bbox/count/label
    for c in clusters:
        assert len(c["bbox"]) == 4 and c["count"] >= 1 and c["label"]
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_overview.py -v`
Expected: FAIL (module absent).

- [ ] **Step 3 : Implémenter**

```python
# dwgpipe/overview.py
"""Vue d'ensemble : cadrage robuste (percentiles) + clusters de géométrie.

Sert à placer les zones au démarrage malgré des coordonnées éparpillées
(zones disjointes) et des outliers isolés (coords à ±1e8). Aucun random :
grille déterministe + composantes connexes 4-voisins.
"""


def _percentile(sorted_vals, q):
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (q / 100.0) * (len(sorted_vals) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


def _centers(records):
    return [((r.bbox[0] + r.bbox[2]) / 2.0, (r.bbox[1] + r.bbox[3]) / 2.0)
            for r in records]


def robust_bounds(records, lo=1.0, hi=99.0):
    """(xmin,ymin,xmax,ymax) sur les percentiles des centres de bbox."""
    centers = _centers(records)
    if not centers:
        return (0.0, 0.0, 0.0, 0.0)
    xs = sorted(c[0] for c in centers)
    ys = sorted(c[1] for c in centers)
    return (_percentile(xs, lo), _percentile(ys, lo),
            _percentile(xs, hi), _percentile(ys, hi))


def cluster_bboxes(records, grid=64, max_clusters=50):
    """Regroupe les records par proximité via une grille + composantes
    connexes. Retourne [{bbox, count, label}] trié par count décroissant,
    tronqué à max_clusters."""
    if not records:
        return []
    centers = _centers(records)
    x0 = min(c[0] for c in centers); x1 = max(c[0] for c in centers)
    y0 = min(c[1] for c in centers); y1 = max(c[1] for c in centers)
    w = (x1 - x0) or 1.0
    h = (y1 - y0) or 1.0

    def cell(c):
        cx = min(grid - 1, int((c[0] - x0) / w * grid))
        cy = min(grid - 1, int((c[1] - y0) / h * grid))
        return (cx, cy)

    # index des records par cellule
    by_cell = {}
    for rec, c in zip(records, centers):
        by_cell.setdefault(cell(c), []).append(rec)

    # composantes connexes (4-voisins) sur les cellules occupées
    occupied = set(by_cell.keys())
    seen = set()
    components = []
    for start in occupied:
        if start in seen:
            continue
        stack = [start]; comp = []
        seen.add(start)
        while stack:
            cx, cy = stack.pop()
            comp.append((cx, cy))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = (cx + dx, cy + dy)
                if nb in occupied and nb not in seen:
                    seen.add(nb); stack.append(nb)
        components.append(comp)

    clusters = []
    for comp in components:
        recs = [r for cc in comp for r in by_cell[cc]]
        bx0 = min(r.bbox[0] for r in recs); by0 = min(r.bbox[1] for r in recs)
        bx1 = max(r.bbox[2] for r in recs); by1 = max(r.bbox[3] for r in recs)
        clusters.append({"bbox": [bx0, by0, bx1, by1], "count": len(recs)})

    clusters.sort(key=lambda c: c["count"], reverse=True)
    clusters = clusters[:max_clusters]
    for i, c in enumerate(clusters):
        c["label"] = chr(ord("A") + i) if i < 26 else f"C{i}"
    return clusters
```

- [ ] **Step 4 : Lancer, vérifier**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_overview.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/overview.py tests/test_dwgpipe_overview.py
git commit -m "feat(overview): bounds robustes + clusters déterministes"
```

---

## Task 11 : Serveur — `GET /api/overview`

**Files:**
- Modify: `dwgpipe/server.py`
- Test: ajouter à `tests/test_dwgpipe_server_calib.py`

- [ ] **Step 1 : Écrire le test qui échoue**

Ajouter dans `tests/test_dwgpipe_server_calib.py` :
```python
def test_overview_returns_bounds_and_clusters(tmp_path):
    import ezdxf
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    msp = doc.modelspace()
    for i in range(30):
        msp.add_line((i, 0), (i, 1), dxfattribs={"layer": "A"})
    for i in range(30):
        msp.add_line((1000 + i, 0), (1000 + i, 1), dxfattribs={"layer": "B"})
    doc.saveas(tmp_path / "plan.dxf")
    from dwgpipe.server import create_app
    from fastapi.testclient import TestClient
    c = TestClient(create_app(tmp_path))
    body = c.get("/api/overview").json()
    assert len(body["robust_bounds"]) == 4
    assert len(body["clusters"]) >= 2
    assert body["clusters"][0]["label"]
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_server_calib.py::test_overview_returns_bounds_and_clusters -v`
Expected: FAIL (404).

- [ ] **Step 3 : Implémenter**

Dans `server.py`, importer et exposer :
```python
from .overview import robust_bounds, cluster_bboxes
```
```python
    @app.get("/api/overview")
    def overview():
        return {"robust_bounds": list(robust_bounds(workspace._records)),
                "clusters": cluster_bboxes(workspace._records)}
```

- [ ] **Step 4 : Lancer, vérifier**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_server_calib.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/server.py tests/test_dwgpipe_server_calib.py
git commit -m "feat(server): GET /api/overview (clusters + cadrage robuste)"
```

---

## Task 12 : `teach.py` — `synthesize`, rung `block_name`

**Files:**
- Create: `dwgpipe/teach.py`
- Test: `tests/test_dwgpipe_teach_blockname.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_teach_blockname.py
from dwgpipe.teach import Example, synthesize

TAXO = ["voile", "cloison", "porte", "fenetre", "poteau"]


def _ex(handle, cls, block, layer="menuiserie"):
    return Example(ref={"file": "f", "handle": handle}, class_name=cls,
                   is_insert=True, block=block, layer=layer, thickness_m=None)


def test_two_inserts_same_block_yields_literal_block_rule():
    exs = [_ex("1", "porte", "PORTE_90"), _ex("2", "porte", "PORTE_90")]
    syn = synthesize(exs, [], TAXO)
    rule = [r for r in syn.rules if r.class_name == "porte"][0]
    assert rule.discriminant == "block_name"
    assert rule.patterns == ["PORTE_90"]
    assert rule.source == "learned"
    assert syn.unresolved == []


def test_common_prefix_yields_glob():
    exs = [_ex("1", "porte", "PORTE_90"), _ex("2", "porte", "PORTE_120")]
    syn = synthesize(exs, [], TAXO)
    rule = [r for r in syn.rules if r.class_name == "porte"][0]
    assert rule.patterns == ["PORTE_*"]


def test_no_common_prefix_yields_exact_list():
    exs = [_ex("1", "porte", "AAA"), _ex("2", "porte", "BBB")]
    syn = synthesize(exs, [], TAXO)
    rule = [r for r in syn.rules if r.class_name == "porte"][0]
    assert sorted(rule.patterns) == ["AAA", "BBB"]


def test_counter_example_forces_exact_list_over_glob():
    exs = [_ex("1", "porte", "PORTE_90"), _ex("2", "porte", "PORTE_120")]
    counters = [_ex("9", "porte", "PORTE_TECH")]  # ne doit pas matcher
    syn = synthesize(exs, counters, TAXO)
    rule = [r for r in syn.rules if r.class_name == "porte"][0]
    # PORTE_* matcherait PORTE_TECH -> repli sur liste exacte
    assert sorted(rule.patterns) == ["PORTE_120", "PORTE_90"]
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_teach_blockname.py -v`
Expected: FAIL (module absent).

- [ ] **Step 3 : Implémenter**

```python
# dwgpipe/teach.py
"""Synthèse déterministe de règles à partir d'exemples cliqués.

Échelle de discriminants du plus riche au plus pauvre (block_name -> layer ->
layer+épaisseur). Une règle candidate n'est retenue que si elle couvre tous
les exemples de sa classe et n'attrape aucun contre-exemple. Sinon descente ;
sinon la classe est déclarée `unresolved` (jamais de devinette silencieuse).
"""

import fnmatch
from dataclasses import dataclass

from .ruleset import Rule

_MIN_PREFIX = 3


@dataclass
class Example:
    ref: dict
    class_name: str
    is_insert: bool
    block: str = None
    layer: str = ""
    thickness_m: float = None


@dataclass
class Synthesis:
    rules: list
    unresolved: list
    conflicts: list


def _common_prefix(values):
    if not values:
        return ""
    s1, s2 = min(values), max(values)
    i = 0
    while i < len(s1) and i < len(s2) and s1[i] == s2[i]:
        i += 1
    return s1[:i]


def _matches_any(value, patterns):
    v = value.lower()
    return any(fnmatch.fnmatch(v, p.lower()) for p in patterns)


def _candidate_patterns(values):
    """Du plus général au plus spécifique : littéral commun, glob de préfixe,
    liste exacte."""
    uniq = sorted(set(values))
    out = []
    if len(uniq) == 1:
        out.append([uniq[0]])
    prefix = _common_prefix(uniq)
    if len(prefix) >= _MIN_PREFIX and len(uniq) > 1:
        out.append([prefix + "*"])
    out.append(uniq)  # liste exacte : dernier recours (n'attrape rien d'autre)
    return out


def _pick(values, counter_values):
    """Premier jeu de patterns couvrant `values` sans attraper un contre-ex."""
    for pats in _candidate_patterns(values):
        if all(_matches_any(v, pats) for v in values) and \
                not any(_matches_any(cv, pats) for cv in counter_values):
            return pats
    return None


def _block_name_rule(cls, exs, counters):
    if not all(e.is_insert and e.block and not e.block.startswith("*") for e in exs):
        return None
    values = [e.block for e in exs]
    cvals = [c.block for c in counters if c.is_insert and c.block]
    pats = _pick(values, cvals)
    if pats is None:
        return None
    return Rule(class_name=cls, discriminant="block_name", patterns=pats,
                params={}, source="learned")


def synthesize(examples, counter_examples, taxonomy):
    # conflits : même ref dans deux classes
    by_ref = {}
    for e in examples:
        key = (e.ref["file"], e.ref["handle"])
        by_ref.setdefault(key, set()).add(e.class_name)
    conflicts = [{"ref": {"file": f, "handle": h}, "classes": sorted(cs)}
                 for (f, h), cs in by_ref.items() if len(cs) > 1]

    rules, unresolved = [], []
    for cls in taxonomy:
        exs = [e for e in examples if e.class_name == cls]
        if not exs:
            continue
        counters = [c for c in counter_examples if c.class_name == cls]
        rule = _block_name_rule(cls, exs, counters)
        if rule is None:
            unresolved.append(cls)
            continue
        rules.append(rule)
    return Synthesis(rules=rules, unresolved=unresolved, conflicts=conflicts)
```

- [ ] **Step 4 : Lancer, vérifier**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_teach_blockname.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/teach.py tests/test_dwgpipe_teach_blockname.py
git commit -m "feat(teach): synthèse rung block_name (littéral/glob/liste exacte)"
```

---

## Task 13 : `teach.py` — rung `layer` (descente)

**Files:**
- Modify: `dwgpipe/teach.py` (ajouter `_layer_rule` + descente)
- Test: `tests/test_dwgpipe_teach_layer.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_teach_layer.py
from dwgpipe.teach import Example, synthesize

TAXO = ["voile", "cloison", "porte", "fenetre", "poteau"]


def _line(handle, cls, layer):
    return Example(ref={"file": "f", "handle": handle}, class_name=cls,
                   is_insert=False, block=None, layer=layer, thickness_m=None)


def _ins(handle, cls, block, layer):
    return Example(ref={"file": "f", "handle": handle}, class_name=cls,
                   is_insert=True, block=block, layer=layer, thickness_m=None)


def test_direct_entities_yield_layer_rule():
    exs = [_line("1", "poteau", "POTEAUX"), _line("2", "poteau", "POTEAUX")]
    syn = synthesize(exs, [], TAXO)
    rule = [r for r in syn.rules if r.class_name == "poteau"][0]
    assert rule.discriminant == "layer"
    assert rule.patterns == ["POTEAUX"]


def test_block_name_fails_descends_to_layer():
    # exemples INSERT de blocs différents SANS préfixe commun mais même calque:
    # block_name donnerait la liste exacte, or on veut généraliser -> descente
    # se produit quand block_name ne couvre pas (blocs anonymes).
    exs = [_ins("1", "porte", "*U12", "PORTES"), _ins("2", "porte", "*U34", "PORTES")]
    syn = synthesize(exs, [], TAXO)
    rule = [r for r in syn.rules if r.class_name == "porte"][0]
    assert rule.discriminant == "layer"   # anonymes -> pas de block_name
    assert rule.patterns == ["PORTES"]


def test_layer_counter_example_forces_descent_to_unresolved():
    # un seul calque, mais un contre-exemple sur ce même calque -> layer échoue
    exs = [_line("1", "cloison", "MUR")]
    counters = [_line("9", "cloison", "MUR")]
    syn = synthesize(exs, counters, TAXO)
    assert "cloison" in syn.unresolved
    assert not any(r.class_name == "cloison" for r in syn.rules)
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_teach_layer.py -v`
Expected: FAIL.

- [ ] **Step 3 : Implémenter**

Ajouter à `teach.py` :
```python
def _layer_rule(cls, exs, counters):
    values = [e.layer for e in exs if e.layer]
    if len(values) != len(exs):
        return None
    cvals = [c.layer for c in counters if c.layer]
    pats = _pick(values, cvals)
    if pats is None:
        return None
    return Rule(class_name=cls, discriminant="layer", patterns=pats,
                params={}, source="learned")
```

Dans `synthesize`, remplacer le corps de la boucle par une descente d'échelle :
```python
        rule = (_block_name_rule(cls, exs, counters)
                or _layer_rule(cls, exs, counters))
        if rule is None:
            unresolved.append(cls)
            continue
        rules.append(rule)
```

- [ ] **Step 4 : Lancer, vérifier + non-régression**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_teach_layer.py tests/test_dwgpipe_teach_blockname.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/teach.py tests/test_dwgpipe_teach_layer.py
git commit -m "feat(teach): rung layer + descente d'échelle"
```

---

## Task 14 : `walls.py` — `measure_pair_thickness` (pur)

**Files:**
- Modify: `dwgpipe/walls.py` (ajouter `measure_pair_thickness`)
- Test: `tests/test_dwgpipe_walls_measure.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_walls_measure.py
from dwgpipe.walls import measure_pair_thickness


def test_measures_perpendicular_gap():
    seg = ((0, 0), (10, 0))
    candidates = [((0, 0.2), (10, 0.2)), ((0, 5), (10, 5))]
    t = measure_pair_thickness(seg, candidates)
    assert abs(t - 0.2) < 1e-6  # le plus proche parallèle


def test_no_parallel_returns_none():
    seg = ((0, 0), (10, 0))
    candidates = [((0, 0), (0, 10))]  # perpendiculaire
    assert measure_pair_thickness(seg, candidates) is None
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_walls_measure.py -v`
Expected: FAIL.

- [ ] **Step 3 : Implémenter**

Ajouter à `walls.py` (réutilise `_angle`, `_angle_diff`, `_pair_geometry` existants) :
```python
def measure_pair_thickness(segment, candidates, angle_tol=2.0):
    """Épaisseur (unités de dessin) entre `segment` et son parallèle le plus
    proche parmi `candidates` qui se recouvre longitudinalement. None sinon."""
    best = None
    for c in candidates:
        if _length(c) <= 0:
            continue
        if _angle_diff(_angle(segment), _angle(c)) > angle_tol:
            continue
        geom = _pair_geometry(segment, c)
        if geom is None:
            continue
        _, thickness, _, _ = geom
        if best is None or thickness < best:
            best = thickness
    return best
```

- [ ] **Step 4 : Lancer, vérifier + non-régression**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_walls_measure.py tests/test_dwgpipe_walls.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/walls.py tests/test_dwgpipe_walls_measure.py
git commit -m "feat(walls): measure_pair_thickness (mesure au droit d'un exemple)"
```

---

## Task 15 : `teach.py` — rung épaisseur voile/cloison + refus sans calibration

**Files:**
- Modify: `dwgpipe/teach.py` (résolution jointe voile/cloison par épaisseur)
- Test: `tests/test_dwgpipe_teach_thickness.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_teach_thickness.py
from dwgpipe.teach import Example, synthesize

TAXO = ["voile", "cloison", "porte", "fenetre", "poteau"]


def _wall(handle, cls, layer, thickness_m):
    return Example(ref={"file": "f", "handle": handle}, class_name=cls,
                   is_insert=False, block=None, layer=layer,
                   thickness_m=thickness_m)


def test_voile_cloison_same_layer_split_by_thickness():
    exs = [_wall("1", "voile", "MUR", 0.20), _wall("2", "voile", "MUR", 0.18),
           _wall("3", "cloison", "MUR", 0.07), _wall("4", "cloison", "MUR", 0.05)]
    syn = synthesize(exs, [], TAXO)
    voile = [r for r in syn.rules if r.class_name == "voile"][0]
    cloison = [r for r in syn.rules if r.class_name == "cloison"][0]
    assert voile.discriminant == "layer" and voile.patterns == ["MUR"]
    assert cloison.discriminant == "layer" and cloison.patterns == ["MUR"]
    # seuil = milieu entre max cloison (0.07) et min voile (0.18) = 0.125
    assert abs(voile.params["min_thickness_m"] - 0.125) < 1e-6
    assert "voile" not in syn.unresolved and "cloison" not in syn.unresolved


def test_thickness_needed_but_missing_is_unresolved():
    # voile et cloison sur le même calque mais épaisseurs non mesurées (pas de
    # calibration) -> layer seul ne sépare pas -> unresolved explicite
    exs = [_wall("1", "voile", "MUR", None), _wall("2", "cloison", "MUR", None)]
    syn = synthesize(exs, [], TAXO)
    assert "voile" in syn.unresolved and "cloison" in syn.unresolved


def test_distinct_layers_do_not_trigger_thickness():
    exs = [_wall("1", "voile", "BETON", 0.20), _wall("2", "cloison", "PLACO", 0.05)]
    syn = synthesize(exs, [], TAXO)
    voile = [r for r in syn.rules if r.class_name == "voile"][0]
    assert voile.patterns == ["BETON"]
    assert "min_thickness_m" not in voile.params
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_teach_thickness.py -v`
Expected: FAIL.

- [ ] **Step 3 : Implémenter**

Le rung épaisseur est **joint** entre voile et cloison (ils partagent un calque). Il faut donc, avant la boucle par classe, détecter le cas et produire deux règles `layer` avec `min_thickness_m` sur le voile. Modifier `synthesize` :

```python
def _shared_layer(voile_exs, cloison_exs):
    vl = {e.layer for e in voile_exs}
    cl = {e.layer for e in cloison_exs}
    common = vl & cl
    if len(vl) == 1 and len(cl) == 1 and common:
        return next(iter(common))
    return None


def _thickness_split(layer, voile_exs, cloison_exs):
    """Deux règles layer (voile+cloison) avec seuil min_thickness_m, ou None
    si les épaisseurs manquent (calibration requise)."""
    vt = [e.thickness_m for e in voile_exs if e.thickness_m is not None]
    ct = [e.thickness_m for e in cloison_exs if e.thickness_m is not None]
    if len(vt) != len(voile_exs) or len(ct) != len(cloison_exs) or not vt or not ct:
        return None
    threshold = (min(vt) + max(ct)) / 2.0
    voile = Rule("voile", "layer", [layer],
                 {"min_thickness_m": round(threshold, 4)}, "learned")
    cloison = Rule("cloison", "layer", [layer], {}, "learned")
    return [voile, cloison]
```

Dans `synthesize`, après le calcul des conflits et avant la boucle par classe :
```python
    handled = set()
    rules, unresolved = [], []

    voile_exs = [e for e in examples if e.class_name == "voile"]
    cloison_exs = [e for e in examples if e.class_name == "cloison"]
    shared = _shared_layer(voile_exs, cloison_exs)
    if shared is not None:
        # layer seul ne sépare pas voile de cloison -> tenter l'épaisseur
        split = _thickness_split(shared, voile_exs, cloison_exs)
        handled.update({"voile", "cloison"})
        if split is not None:
            rules.extend(split)
        else:
            unresolved.extend(["voile", "cloison"])  # calibration requise
```
Puis, dans la boucle par classe, sauter les classes déjà traitées :
```python
    for cls in taxonomy:
        if cls in handled:
            continue
        exs = [e for e in examples if e.class_name == cls]
        if not exs:
            continue
        counters = [c for c in counter_examples if c.class_name == cls]
        rule = (_block_name_rule(cls, exs, counters)
                or _layer_rule(cls, exs, counters))
        if rule is None:
            unresolved.append(cls)
            continue
        rules.append(rule)
    return Synthesis(rules=rules, unresolved=unresolved, conflicts=conflicts)
```

(Remplacer l'ancienne initialisation `rules, unresolved = [], []` par la version ci-dessus pour ne pas la dupliquer.)

- [ ] **Step 4 : Lancer, vérifier + non-régression**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_teach_thickness.py tests/test_dwgpipe_teach_layer.py tests/test_dwgpipe_teach_blockname.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/teach.py tests/test_dwgpipe_teach_thickness.py
git commit -m "feat(teach): rung épaisseur voile/cloison, refus explicite sans calibration"
```

---

## Task 16 : `teach.py` — conflits (même ref, deux classes)

**Files:**
- Test: `tests/test_dwgpipe_teach_conflict.py` (créer) — le comportement est déjà implémenté (Task 12) ; on le verrouille.

- [ ] **Step 1 : Écrire le test qui échoue (ou confirme)**

```python
# tests/test_dwgpipe_teach_conflict.py
from dwgpipe.teach import Example, synthesize

TAXO = ["voile", "cloison", "porte", "fenetre", "poteau"]


def test_same_ref_two_classes_is_conflict():
    exs = [
        Example(ref={"file": "f", "handle": "7"}, class_name="porte",
                is_insert=True, block="P", layer="L"),
        Example(ref={"file": "f", "handle": "7"}, class_name="fenetre",
                is_insert=True, block="P", layer="L"),
    ]
    syn = synthesize(exs, [], TAXO)
    assert len(syn.conflicts) == 1
    c = syn.conflicts[0]
    assert c["ref"] == {"file": "f", "handle": "7"}
    assert sorted(c["classes"]) == ["fenetre", "porte"]
```

- [ ] **Step 2 : Lancer**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_teach_conflict.py -v`
Expected: PASS (déjà géré). Si FAIL, corriger le calcul `conflicts` dans `synthesize`.

- [ ] **Step 3 : (si nécessaire) implémenter** — sinon aucun changement.

- [ ] **Step 4 : Re-lancer toute la suite teach**

Run: `.venv/bin/python -m pytest tests/ -k teach -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add tests/test_dwgpipe_teach_conflict.py
git commit -m "test(teach): verrouille la détection de conflit (ref en 2 classes)"
```

---

## Task 17 : `classify.py` — classification partagée serveur/CLI

**Files:**
- Create: `dwgpipe/classify.py`
- Test: `tests/test_dwgpipe_classify.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_classify.py
import ezdxf
from dwgpipe.classify import classify_features
from dwgpipe.ruleset import Ruleset, Rule


def _msp_with_door_and_wall():
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    blk = doc.blocks.new("PORTE")
    blk.add_line((0, 0), (1, 0), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("PORTE", (5, 5), dxfattribs={"layer": "PORTES"})
    # un voile : deux lignes parallèles écartées de 0.2 sur calque MUR
    msp.add_line((0, 0), (10, 0), dxfattribs={"layer": "MUR"})
    msp.add_line((0, 0.2), (10, 0.2), dxfattribs={"layer": "MUR"})
    return msp


def test_classify_counts_blocks_and_walls():
    msp = _msp_with_door_and_wall()
    ruleset = Ruleset(0, "p", [
        Rule("porte", "layer", ["PORTES"], {}, "learned"),
        Rule("voile", "layer", ["MUR"], {"min_thickness_m": 0.1}, "learned"),
    ])
    res = classify_features(msp, ruleset, unit_scale=1.0)
    assert res["metre"]["counts"].get("porte") == 1
    assert res["metre"]["voile_ml"] > 0
    assert isinstance(res["walls"], list) and isinstance(res["markers"], list)


def test_classify_filters_to_bbox():
    msp = _msp_with_door_and_wall()
    ruleset = Ruleset(0, "p", [Rule("porte", "layer", ["PORTES"], {}, "learned")])
    # bbox loin de la porte (5,5)
    res = classify_features(msp, ruleset, unit_scale=1.0, bbox=(100, 100, 200, 200))
    assert res["metre"]["counts"].get("porte", 0) == 0
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_classify.py -v`
Expected: FAIL (module absent).

- [ ] **Step 3 : Implémenter**

```python
# dwgpipe/classify.py
"""Classification d'une assembly (ou d'un msp) par un ruleset.

Utilisé À LA FOIS par le serveur (overlay + métré live) et par la CLI
(rejeu). Même code, mêmes chiffres : c'est le contrat de reproductibilité du
métré. `source` doit exposer __iter__ (toutes entités) et query(dxftype).
"""

from .blocks import extract_blocks
from .walls import extract_walls


def _in_bbox(x, y, bbox):
    x0, y0, x1, y1 = bbox
    return x0 <= x <= x1 and y0 <= y <= y1


def _wall_in_bbox(w, bbox):
    return any(_in_bbox(px, py, bbox) for px, py in w["centerline"])


def classify_features(source, ruleset, unit_scale, bbox=None):
    walls = extract_walls(source, ruleset, unit_scale)
    markers = extract_blocks(source, ruleset, unit_scale)
    if bbox is not None:
        walls = [w for w in walls if _wall_in_bbox(w, bbox)]
        markers = [m for m in markers if _in_bbox(m["x"], m["y"], bbox)]
    voile_ml = round(sum(w["length_m"] for w in walls if w["class"] == "voile"), 3)
    cloison_ml = round(sum(w["length_m"] for w in walls if w["class"] == "cloison"), 3)
    counts = {}
    for m in markers:
        counts[m["class"]] = counts.get(m["class"], 0) + 1
    return {"walls": walls, "markers": markers,
            "metre": {"voile_ml": voile_ml, "cloison_ml": cloison_ml,
                      "counts": counts, "unclassified": 0}}
```

- [ ] **Step 4 : Lancer, vérifier**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_classify.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/classify.py tests/test_dwgpipe_classify.py
git commit -m "feat(classify): classification partagée serveur/CLI (overlay + métré)"
```

---

## Task 18 : `teach_store.py` — examples.json + rulesets horodatés

**Files:**
- Create: `dwgpipe/teach_store.py`
- Test: `tests/test_dwgpipe_teach_store.py` (créer)

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_teach_store.py
from dwgpipe.teach_store import (load_examples, add_example, add_counter_example,
                                 write_ruleset)
from dwgpipe.ruleset import Ruleset, Rule


def test_add_and_load_examples(tmp_path):
    d = tmp_path / ".dwgpipe"
    add_example(d, {"file": "f", "handle": "1"}, "porte")
    add_example(d, {"file": "f", "handle": "2"}, "porte")
    add_counter_example(d, {"file": "f", "handle": "3"}, "porte")
    ex, counters = load_examples(d)
    assert len(ex) == 2 and len(counters) == 1
    assert ex[0]["class"] == "porte"


def test_write_ruleset_creates_timestamped_and_current(tmp_path):
    d = tmp_path / ".dwgpipe"
    rs = Ruleset(0, "p", [Rule("porte", "layer", ["PORTES"], {}, "learned")])
    path = write_ruleset(d, rs, stamp="2026-07-05T10-00-00")
    assert path.exists()
    assert path.name == "2026-07-05T10-00-00.json"
    current = d / "rulesets" / "current.json"
    assert current.exists()
    import json
    assert json.loads(current.read_text())["rules"][0]["class"] == "porte"


def test_duplicate_example_not_added_twice(tmp_path):
    d = tmp_path / ".dwgpipe"
    add_example(d, {"file": "f", "handle": "1"}, "porte")
    add_example(d, {"file": "f", "handle": "1"}, "porte")
    ex, _ = load_examples(d)
    assert len(ex) == 1
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_teach_store.py -v`
Expected: FAIL.

- [ ] **Step 3 : Implémenter**

```python
# dwgpipe/teach_store.py
"""Persistance des exemples cliqués et des rulesets versionnés.

.dwgpipe/examples.json   -> source de vérité des clics (exemples + contre-ex)
.dwgpipe/rulesets/<stamp>.json + current.json -> chaque synthèse horodatée.
"""

import json
from dataclasses import asdict
from pathlib import Path


def _examples_path(dwgpipe_dir):
    return Path(dwgpipe_dir) / "examples.json"


def load_examples(dwgpipe_dir):
    p = _examples_path(dwgpipe_dir)
    if not p.exists():
        return [], []
    raw = json.loads(p.read_text(encoding="utf-8"))
    return raw.get("examples", []), raw.get("counter_examples", [])


def _save_examples(dwgpipe_dir, examples, counters):
    Path(dwgpipe_dir).mkdir(parents=True, exist_ok=True)
    _examples_path(dwgpipe_dir).write_text(
        json.dumps({"examples": examples, "counter_examples": counters},
                   ensure_ascii=False, indent=1))


def _key(ref, cls):
    return (ref["file"], ref["handle"], cls)


def _add(dwgpipe_dir, ref, cls, bucket):
    examples, counters = load_examples(dwgpipe_dir)
    target = examples if bucket == "examples" else counters
    keys = {_key(e["ref"], e["class"]) for e in target}
    if _key(ref, cls) not in keys:
        target.append({"ref": ref, "class": cls})
    _save_examples(dwgpipe_dir, examples, counters)
    return examples, counters


def add_example(dwgpipe_dir, ref, cls):
    return _add(dwgpipe_dir, ref, cls, "examples")


def add_counter_example(dwgpipe_dir, ref, cls):
    return _add(dwgpipe_dir, ref, cls, "counter_examples")


def _ruleset_to_dict(ruleset):
    return {"version": ruleset.version, "project": ruleset.project,
            "rules": [{"class": r.class_name, "discriminant": r.discriminant,
                       "patterns": r.patterns, "params": r.params,
                       "source": r.source} for r in ruleset.rules]}


def write_ruleset(dwgpipe_dir, ruleset, stamp):
    rules_dir = Path(dwgpipe_dir) / "rulesets"
    rules_dir.mkdir(parents=True, exist_ok=True)
    data = json.dumps(_ruleset_to_dict(ruleset), ensure_ascii=False, indent=1)
    stamped = rules_dir / f"{stamp}.json"
    stamped.write_text(data)
    (rules_dir / "current.json").write_text(data)
    return stamped
```

- [ ] **Step 4 : Lancer, vérifier**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_teach_store.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/teach_store.py tests/test_dwgpipe_teach_store.py
git commit -m "feat(teach_store): examples.json + rulesets horodatés (current.json)"
```

---

## Task 19 : Serveur — `POST /api/teach` et `GET /api/zones/{id}/classified`

**Files:**
- Modify: `dwgpipe/server.py`, `dwgpipe/workspace.py` (helper `unit_for` + `examples_to_descriptors`)
- Test: `tests/test_dwgpipe_server_teach.py` (créer)

Ce endpoint noue tout : il enregistre l'exemple, résout les refs stockées en descripteurs `Example` (via le workspace, en mesurant l'épaisseur pour les murs), synthétise, écrit le ruleset, applique via `classify_features` sur l'assembly restreinte à la zone, et renvoie overlay + métré.

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_server_teach.py
import ezdxf
from fastapi.testclient import TestClient
from dwgpipe.server import create_app


def _make_project(tmp_path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    blk = doc.blocks.new("PORTE_90")
    blk.add_line((0, 0), (1, 0), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("PORTE_90", (5, 5), dxfattribs={"layer": "PORTES"})
    msp.add_blockref("PORTE_90", (7, 5), dxfattribs={"layer": "PORTES"})
    doc.saveas(tmp_path / "plan.dxf")
    return tmp_path


def _client_with_zone(tmp_path):
    c = TestClient(create_app(_make_project(tmp_path)))
    zid = c.post("/api/zones", json={"name": "RDC", "bbox": [-1, -1, 20, 20]}).json()["id"]
    return c, zid


def test_teach_block_class_classifies_zone(tmp_path):
    c, zid = _client_with_zone(tmp_path)
    # on clique une porte -> /hit pour récupérer son handle
    hit = c.post("/api/hit", json={"x": 5, "y": 5, "tol": 0.5}).json()["entity"]
    assert hit["type"] == "insert"
    r = c.post("/api/teach", json={"zone_id": zid, "class": "porte",
                                   "ref": {"file": hit["source_file"],
                                           "handle": hit["handle"]},
                                   "kind": "example"})
    body = r.json()
    assert body["metre"]["counts"]["porte"] == 2   # la règle capte les 2 portes
    assert "porte" not in body["unresolved"]
    # rejeu : le classified de la zone reproduit le même métré
    cl = c.get(f"/api/zones/{zid}/classified").json()
    assert cl["metre"]["counts"]["porte"] == 2


def test_classified_before_teach_is_empty(tmp_path):
    c, zid = _client_with_zone(tmp_path)
    cl = c.get(f"/api/zones/{zid}/classified").json()
    assert cl["metre"]["counts"] == {}
```

- [ ] **Step 2 : Lancer, vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_server_teach.py -v`
Expected: FAIL.

- [ ] **Step 3 : Implémenter**

**(a)** Dans `workspace.py`, ajouter la résolution ref → descripteur `Example`, avec mesure d'épaisseur pour les entités linéaires :
```python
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

    def measure_thickness(self, layer, segment):
        """Épaisseur (unités dessin) au droit de `segment` : cherche un
        parallèle proche sur le même calque parmi les records directs."""
        from .walls import measure_pair_thickness
        candidates = []
        for r in self._records:
            if r.insert_ref is not None or r.layer != layer:
                continue
            if r.kind in ("line", "polyline") and len(r.points) >= 2:
                candidates.append((tuple(r.points[0]), tuple(r.points[1])))
        return measure_pair_thickness(segment, candidates)
```

**(b)** Dans `server.py`, construire les descripteurs et brancher les endpoints. Imports :
```python
from datetime import datetime, timezone
from .teach import Example, synthesize
from .teach_store import (load_examples, add_example, add_counter_example,
                          write_ruleset)
from .classify import classify_features
from .ruleset import Ruleset, load_ruleset
```

Helper de construction des `Example` (dans `create_app`, après `workspace`) :
```python
    def _descriptors(stored, unit_scale):
        out = []
        for item in stored:
            ref = item["ref"]
            d = workspace.unit_descriptor(ref["file"], ref["handle"])
            if d is None:
                continue  # ref non résolue (session différente) -> ignorée
            is_insert, block, layer, seg = d
            thickness_m = None
            if not is_insert and seg is not None and unit_scale:
                t = workspace.measure_thickness(layer, seg)
                thickness_m = t * unit_scale if t is not None else None
            out.append(Example(ref=ref, class_name=item["class"],
                               is_insert=is_insert, block=block, layer=layer,
                               thickness_m=thickness_m))
        return out

    def _current_ruleset():
        cur = dwgpipe_dir / "rulesets" / "current.json"
        if cur.exists():
            return load_ruleset(cur)
        return Ruleset(0, str(folder), [])
```

Modèle + endpoint `/api/teach`. `class` étant un mot-clé Python, on le mappe via un alias (pydantic v2.13 installé) ; `populate_by_name=True` permet aussi le nom interne :
```python
from pydantic import BaseModel, Field, ConfigDict

class TeachIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    zone_id: str
    class_name: str = Field(alias="class")
    ref: dict
    kind: str = "example"   # "example" | "counter"
```
(Le front et les tests envoient la clé JSON `"class"` ; le code lit `t.class_name`.)

```python
    @app.post("/api/teach")
    def teach(t: TeachIn):
        proj = load_project(project_path)
        zone = next((z for z in proj.zones if z.id == t.zone_id), None)
        if zone is None:
            raise HTTPException(status_code=404, detail="zone inconnue")
        if t.kind == "counter":
            add_counter_example(dwgpipe_dir, t.ref, t.class_name)
        else:
            add_example(dwgpipe_dir, t.ref, t.class_name)
        examples_raw, counters_raw = load_examples(dwgpipe_dir)
        exs = _descriptors(examples_raw, proj.unit_scale)
        counters = _descriptors(counters_raw, proj.unit_scale)
        syn = synthesize(exs, counters, proj.taxonomy)
        ruleset = Ruleset(0, str(folder), syn.rules)
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
        write_ruleset(dwgpipe_dir, ruleset, stamp)
        result = classify_features(workspace.assembly(), ruleset,
                                   proj.unit_scale or 1.0, tuple(zone.bbox))
        return {"walls": result["walls"], "markers": result["markers"],
                "metre": result["metre"], "unresolved": syn.unresolved,
                "conflicts": syn.conflicts,
                "calibration_required": proj.unit_scale is None}
```

Endpoint `/api/zones/{id}/classified` (rejeu du ruleset courant) :
```python
    @app.get("/api/zones/{zone_id}/classified")
    def classified(zone_id: str):
        proj = load_project(project_path)
        zone = next((z for z in proj.zones if z.id == zone_id), None)
        if zone is None:
            raise HTTPException(status_code=404, detail="zone inconnue")
        ruleset = _current_ruleset()
        result = classify_features(workspace.assembly(), ruleset,
                                   proj.unit_scale or 1.0, tuple(zone.bbox))
        return {"walls": result["walls"], "markers": result["markers"],
                "metre": result["metre"],
                "calibration_required": proj.unit_scale is None}
```

- [ ] **Step 4 : Lancer, vérifier + suite complète**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_server_teach.py tests/test_dwgpipe_server.py tests/test_dwgpipe_server_calib.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/server.py dwgpipe/workspace.py tests/test_dwgpipe_server_teach.py
git commit -m "feat(server): POST /api/teach + GET /classified (synthèse -> overlay + métré)"
```

---

## Task 20 : CLI — rejeu d'un dossier via l'assembly (parité serveur)

**Files:**
- Modify: `dwgpipe/cli.py` (accepter un dossier + `--ruleset current.json` → même `classify_features`)
- Test: `tests/test_dwgpipe_cli_replay.py` (créer)

Le contrat de sortie : `dwgpipe extract` reproduit le métré du serveur **sans clic**. On réutilise `classify_features` sur la même assembly `Workspace`.

- [ ] **Step 1 : Écrire le test qui échoue**

```python
# tests/test_dwgpipe_cli_replay.py
import ezdxf
from dwgpipe.workspace import Workspace
from dwgpipe.classify import classify_features
from dwgpipe.ruleset import Ruleset, Rule


def _make_folder(tmp_path):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    blk = doc.blocks.new("PORTE_90")
    blk.add_line((0, 0), (1, 0), dxfattribs={"layer": "BLK"})
    msp = doc.modelspace()
    msp.add_blockref("PORTE_90", (5, 5), dxfattribs={"layer": "PORTES"})
    msp.add_blockref("PORTE_90", (7, 5), dxfattribs={"layer": "PORTES"})
    doc.saveas(tmp_path / "plan.dxf")
    return tmp_path


def test_replay_matches_expected_counts(tmp_path):
    folder = _make_folder(tmp_path)
    ws = Workspace.load(folder)
    ruleset = Ruleset(0, "p", [Rule("porte", "layer", ["PORTES"], {}, "learned")])
    res = classify_features(ws.assembly(), ruleset, unit_scale=1.0)
    assert res["metre"]["counts"]["porte"] == 2
```

- [ ] **Step 2 : Lancer, vérifier**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_cli_replay.py -v`
Expected: PASS (la parité est structurelle : même `classify_features`, même assembly). Ce test verrouille le contrat.

- [ ] **Step 3 : Implémenter — commande CLI `replay`**

Ajouter à `cli.py` une sous-commande qui rejoue un ruleset sur un dossier (assembly) et imprime le métré, réutilisant `classify_features` :
```python
from .workspace import Workspace
from .classify import classify_features
from .ruleset import load_ruleset as _load_rs


def _cmd_replay(args):
    ws = Workspace.load(args.folder)
    ruleset = _load_rs(args.ruleset)
    res = classify_features(ws.assembly(), ruleset, args.unit_scale or 1.0)
    m = res["metre"]
    print(f"voiles {m['voile_ml']:.1f} ml, cloisons {m['cloison_ml']:.1f} ml, "
          f"blocs {m['counts']}")
```
Enregistrer la sous-commande dans `main` :
```python
    rep = sub.add_parser("replay", help="rejoue un ruleset sur un dossier (parité serveur)")
    rep.add_argument("folder", type=Path)
    rep.add_argument("--ruleset", type=Path, required=True)
    rep.add_argument("--unit-scale", type=float, default=None)
    rep.set_defaults(func=_cmd_replay)
```

- [ ] **Step 4 : Lancer la suite CLI**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_cli_replay.py tests/test_dwgpipe_cli.py -v`
Expected: PASS.

- [ ] **Step 5 : Commit**

```bash
git add dwgpipe/cli.py tests/test_dwgpipe_cli_replay.py
git commit -m "feat(cli): dwgpipe replay <dossier> --ruleset (parité serveur via assembly)"
```

---

## Task 21 : TeachApp — vue d'ensemble au démarrage (clusters)

**Files:**
- Modify: `viewer/src/TeachApp.jsx`
- Verify: build + manuel

- [ ] **Step 1 : Implémenter la vue d'ensemble**

Ajouter un état `overview` et un rendu des rectangles de clusters lorsqu'aucune zone n'est active. Insérer après les `useState` existants :
```jsx
  const [overview, setOverview] = useState(null)
```
Charger l'overview au démarrage (dans le `useEffect` de `/api/project`, après `setProject`) :
```jsx
    fetch('/api/overview').then(r => r.json()).then(setOverview)
```
Cadrer sur les bounds robustes quand il n'y a pas de zone. Ajouter une fonction `fitToBounds` :
```jsx
  function fitToBounds([x0, y0, x1, y1]) {
    const k = Math.min(WIDTH() / (x1 - x0 || 1), HEIGHT() / (y1 - y0 || 1)) * 0.9
    setView({ k, x: -x0 * k + 20, y: HEIGHT() + y0 * k - 20 })
  }
```
Quand `overview` arrive et qu'aucune zone n'est active, cadrer :
```jsx
  useEffect(() => {
    if (overview && !zoneId) fitToBounds(overview.robust_bounds)
  }, [overview, zoneId])
```
Dans le `<Layer>`, afficher les clusters (rectangles + label) si pas de zone active. Ajouter avant le rendu des `entities` :
```jsx
          {!zoneId && overview && overview.clusters.map((c, i) => {
            const [x0, y0, x1, y1] = c.bbox
            const corners = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
            return (
              <Line key={`cl${i}`} points={corners.flatMap(toScreen)} closed
                    stroke="#0891b2" strokeWidth={2} dash={[8, 4]}
                    onDblClick={() => fitToBounds(c.bbox)} listening />
            )
          })}
```
(Note : le `<Layer listening={false}>` existant doit passer à `listening` pour capter le double-clic des clusters ; garder les `Line` d'entités en `listening={false}` individuellement.)

- [ ] **Step 2 : Build**

Run: `cd viewer && npm run build`
Expected: build OK, pas d'erreur de compilation.

- [ ] **Step 3 : Vérification manuelle**

Lancer `.venv/bin/python -m dwgpipe serve <dossier-test>` puis ouvrir `http://127.0.0.1:8000/teach.html`. Attendu : au démarrage (aucune zone), des rectangles pointillés cyan étiquetés A/B/… apparaissent ; double-cliquer un rectangle recadre dessus.

- [ ] **Step 4 : Commit**

```bash
git add viewer/src/TeachApp.jsx
git commit -m "feat(teach-ui): vue d'ensemble clusters + cadrage robuste au démarrage"
```

---

## Task 22 : TeachApp — palette de classes + boucle d'enseignement

**Files:**
- Modify: `viewer/src/TeachApp.jsx`
- Verify: build + manuel

- [ ] **Step 1 : Implémenter palette + clic enseignant + overlay**

Ajouter les états :
```jsx
  const [activeClass, setActiveClass] = useState(null)
  const [classified, setClassified] = useState(null)  // {walls, markers, metre, unresolved}
```
Couleurs par classe :
```jsx
  const CLASS_COLORS = { voile: '#dc2626', cloison: '#f59e0b', porte: '#2563eb',
                         fenetre: '#0891b2', poteau: '#7c3aed' }
```
Palette à gauche (raccourcis 1-5) — insérer dans le `<header>` ou un aside. Minimal, dans le header après le `<select>` :
```jsx
        {project.taxonomy.map((cls, i) => (
          <button key={cls} onClick={() => setActiveClass(cls)}
                  style={{ fontWeight: activeClass === cls ? 'bold' : 'normal',
                           borderLeft: `6px solid ${CLASS_COLORS[cls] || '#888'}` }}>
            {i + 1}. {cls}
            {classified && classified.metre.counts[cls] != null
              ? ` (${classified.metre.counts[cls]})` : ''}
          </button>
        ))}
```
Raccourcis clavier :
```jsx
  useEffect(() => {
    const onKey = e => {
      const idx = parseInt(e.key, 10) - 1
      if (project && idx >= 0 && idx < project.taxonomy.length)
        setActiveClass(project.taxonomy[idx])
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [project])
```
Clic enseignant : quand une classe est active et qu'on n'est pas en mode « nouvelle zone », un clic gauche fait `/api/hit` puis `/api/teach`. Ajouter un handler sur le Stage `onClick` (react-konva) :
```jsx
  async function onCanvasClick(e) {
    if (drawing || !activeClass || !zoneId) return
    const p = stageRef.current.getPointerPosition()
    const [mx, my] = toModel(p.x, p.y)
    const evt = e.evt
    const kind = evt.button === 2 ? 'counter' : 'example'
    const hit = await fetch('/api/hit', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ x: mx, y: my, tol: 20 / view.k }),
    }).then(r => r.json())
    if (!hit.entity) return
    const res = await fetch('/api/teach', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ zone_id: zoneId, class: activeClass, kind,
                             ref: { file: hit.entity.source_file,
                                    handle: hit.entity.handle } }),
    }).then(r => r.json())
    setClassified(res)
  }
```
Brancher sur le Stage : ajouter `onClick={onCanvasClick}` et `onContextMenu={e => { e.evt.preventDefault(); onCanvasClick(e) }}`.
Charger le classified au changement de zone (à la suite du fetch entities) :
```jsx
      fetch(`/api/zones/${zoneId}/classified`).then(r => r.json()).then(setClassified)
```
Overlay coloré : après le rendu des `entities`, dessiner murs et markers classifiés :
```jsx
          {classified && classified.walls.map((w, i) => (
            <Line key={`w${i}`} points={w.polygon.flatMap(toScreen)} closed
                  fill={CLASS_COLORS[w.class] + '55'} stroke={CLASS_COLORS[w.class]}
                  strokeWidth={1} listening={false} />
          ))}
          {classified && classified.markers.map((m, i) => {
            const [sx, sy] = toScreen([m.x, m.y])
            return <Line key={`m${i}`} points={[sx - 4, sy, sx + 4, sy, sx, sy - 4, sx, sy + 4]}
                         stroke={CLASS_COLORS[m.class]} strokeWidth={2} listening={false} />
          })}
```

- [ ] **Step 2 : Build**

Run: `cd viewer && npm run build`
Expected: build OK.

- [ ] **Step 3 : Vérification manuelle**

Sur un dossier test avec des blocs : sélectionner une classe (touche 1-5), cliquer un symbole → il se colore ainsi que tous ceux que la règle capte ; le compteur de la classe se met à jour. Clic droit sur un faux positif → il disparaît de l'overlay (contre-exemple).

- [ ] **Step 4 : Commit**

```bash
git add viewer/src/TeachApp.jsx
git commit -m "feat(teach-ui): palette de classes, clic enseignant, overlay classifié"
```

---

## Task 23 : TeachApp — calibration, bandeaux, métré live

**Files:**
- Modify: `viewer/src/TeachApp.jsx`
- Verify: build + manuel

- [ ] **Step 1 : Implémenter mode calibrer + bandeaux + pied de page**

Ajouter les états :
```jsx
  const [calibrating, setCalibrating] = useState(false)
  const [calibP1, setCalibP1] = useState(null)
```
Bouton dans le header :
```jsx
        <button onClick={() => { setCalibrating(c => !c); setCalibP1(null) }}>
          {calibrating ? 'Annuler calibrage' : 'Calibrer'}
        </button>
```
Dans `onCanvasClick`, intercepter le mode calibrage AVANT la logique d'enseignement :
```jsx
    if (calibrating) {
      const [mx, my] = toModel(stageRef.current.getPointerPosition().x,
                               stageRef.current.getPointerPosition().y)
      if (!calibP1) { setCalibP1([mx, my]); return }
      const real = parseFloat(window.prompt('Distance réelle entre les 2 points (m) :'))
      if (real > 0) {
        const res = await fetch('/api/calibration', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ p1: calibP1, p2: [mx, my], real_m: real }),
        }).then(r => r.json())
        const proj = await fetch('/api/project').then(r => r.json())
        setProject(proj)
        if (zoneId) fetch(`/api/zones/${zoneId}/classified`).then(r => r.json()).then(setClassified)
      }
      setCalibrating(false); setCalibP1(null)
      return
    }
```
Bandeaux (au-dessus du Stage) : xrefs manquantes, calibration requise, zone dense. Ajouter juste après `<header>` :
```jsx
      {project.missing_xrefs && project.missing_xrefs.length > 0 && (
        <div style={{ background: '#fef3c7', padding: '4px 12px' }}>
          Xrefs manquantes : {project.missing_xrefs.join(', ')}
        </div>
      )}
      {project.unit_scale == null && (
        <div style={{ background: '#fee2e2', padding: '4px 12px' }}>
          Échelle non calibrée — le métré est indisponible. Clique « Calibrer ».
        </div>
      )}
      {payloadTruncated && (
        <div style={{ background: '#fee2e2', padding: '4px 12px' }}>
          Zone trop dense (affichage tronqué) — rétrécis-la.
        </div>
      )}
```
Ajouter l'état `payloadTruncated` et le renseigner au chargement des entités :
```jsx
  const [payloadTruncated, setPayloadTruncated] = useState(false)
```
Dans le `useEffect` du fetch entities :
```jsx
    fetch(`/api/zones/${zoneId}/entities`).then(r => r.json()).then(d => {
      setEntities(d.entities)
      setPayloadTruncated(!!d.truncated)
      fitToEntities(d.entities)
    })
```
Pied de page (métré live) — ajouter après le `</Stage>` :
```jsx
      {classified && (
        <footer style={{ position: 'fixed', bottom: 0, left: 0, right: 0,
                         background: '#f8fafc', borderTop: '1px solid #ccc',
                         padding: '4px 12px', display: 'flex', gap: 16 }}>
          <span>voiles {classified.metre.voile_ml} ml</span>
          <span>cloisons {classified.metre.cloison_ml} ml</span>
          {Object.entries(classified.metre.counts).map(([k, v]) =>
            <span key={k}>{k} {v}</span>)}
          {classified.calibration_required &&
            <span style={{ color: '#dc2626' }}>calibration requise</span>}
          {classified.unresolved && classified.unresolved.length > 0 &&
            <span style={{ color: '#f59e0b' }}>
              à enseigner : {classified.unresolved.join(', ')}
            </span>}
        </footer>
      )}
```
Repère de calibration (le 1er point posé) dans le `<Layer>` :
```jsx
          {calibP1 && (() => { const [sx, sy] = toScreen(calibP1)
            return <Line points={[sx - 6, sy, sx + 6, sy, sx, sy - 6, sx, sy + 6]}
                         stroke="#16a34a" strokeWidth={2} listening={false} /> })()}
```

- [ ] **Step 2 : Build**

Run: `cd viewer && npm run build`
Expected: build OK.

- [ ] **Step 3 : Vérification manuelle**

Sur un dossier `INSUNITS=0` : le bandeau rouge « échelle non calibrée » s'affiche, le pied de page indique « calibration requise ». Cliquer « Calibrer », poser 2 points sur une cote connue, saisir la distance → le bandeau disparaît, le métré affiche des mètres. Sur une zone très dense, le bandeau « zone trop dense » apparaît.

- [ ] **Step 4 : Commit**

```bash
git add viewer/src/TeachApp.jsx
git commit -m "feat(teach-ui): calibration 2 clics, bandeaux, pied de page métré live"
```

---

## Vérification finale (après la dernière tâche)

- [ ] **Suite complète Python**

Run: `.venv/bin/python -m pytest tests/ -v`
Expected: tous verts (≈ 100 tests jalon 1 + les nouveaux).

- [ ] **Build front**

Run: `cd viewer && npm run build`
Expected: OK.

- [ ] **Validation réelle LOUVRES (manuelle, hors CI)**

`.venv/bin/python -m dwgpipe serve <dossier avec OFFRE 2 - LOUVRES>` :
1. Vue d'ensemble : clusters affichés, pas de canvas vide.
2. Cliquer un symbole → `/api/hit` remonte `type:insert` + `block` (pas le calque « 0 »).
3. Zone dense : fluide, bandeau « zone trop dense » si dépassement, blocs en contours cliquables.
4. Calibrer sur une cote → métré en mètres.
5. Enseigner 5 classes en < 15 clics → overlay + métré plausibles.
6. `dwgpipe replay <dossier> --ruleset .dwgpipe/rulesets/current.json` reproduit le même métré **sans clic**.

---

## Résumé des fichiers touchés

| Fichier | Nature | Tâches |
|---|---|---|
| `dwgpipe/workspace.py` | modifié (insert_ref, assembly, hit unité, payload, plafonds, descripteurs) | 1-6, 9, 19 |
| `dwgpipe/project.py` | modifié (unit_scale, calibration, set_calibration) | 7 |
| `dwgpipe/units.py` | modifié (prefill_unit_scale) | 8 |
| `dwgpipe/overview.py` | créé (bounds robustes, clusters) | 10 |
| `dwgpipe/teach.py` | créé (Example, synthesize, échelle de discriminants) | 12-16 |
| `dwgpipe/walls.py` | modifié (measure_pair_thickness) | 14 |
| `dwgpipe/classify.py` | créé (classify_features partagé) | 17 |
| `dwgpipe/teach_store.py` | créé (examples.json, rulesets horodatés) | 18 |
| `dwgpipe/server.py` | modifié (calibration, overview, teach, classified) | 9, 11, 19 |
| `dwgpipe/cli.py` | modifié (commande replay) | 20 |
| `viewer/src/TeachApp.jsx` | modifié (overview, palette, calibration, bandeaux, métré) | 21-23 |
