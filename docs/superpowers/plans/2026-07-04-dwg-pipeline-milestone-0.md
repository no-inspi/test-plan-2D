# DWG Pipeline — Milestone 0 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a deterministic CLI (`dwgpipe`) that converts `SRT_QI_LOTB_DCE_PLANS.dwg` to DXF, audits it, extracts block counts (portes/fenêtres/poteaux) and raw wall segments (voiles/cloisons) guided by a JSON ruleset, and exports PNG + JSON so the result is visually checkable in the existing viewer.

**Architecture:** New Python package `dwgpipe/` beside the untouched `detector/` (the PDF POC, kept as reference). Pure, testable core modules (units, ruleset, blocks, walls) with I/O modules (convert, inventory, viewer_export) around them. No LLM, no server. Geometry is kept in DXF **model-space drawing units**; measurements (m) come from a resolved unit scale; the viewer overlay uses **PNG-pixel** coordinates via one explicit affine transform.

**Tech Stack:** Python 3, `ezdxf` (DXF read + `odafc` converter add-on + `drawing` render add-on), `matplotlib` (render backend), `shapely`/`numpy` (already present), `pytest`. Frontend: existing plain React + SVG viewer (Vite).

---

## Reality notes (read before starting)

- **Viewer stack:** [viewer/src/PlanViewer.jsx](../../../viewer/src/PlanViewer.jsx) is **plain React + inline SVG** over an `<img>`, not react-konva. We extend that SVG. The SVG `viewBox` is `0 0 width_pt height_pt` and the `<img>` is `width_pt × height_pt`, so **overlay coordinates are PNG pixels**.
- **Existing JSON schema** ([viewer/public/data/walls.json](../../../viewer/public/data/walls.json)):
  `{ source, scale, pages: [ { num, label, width_pt, height_pt, image, walls: [...], doors: [...] } ] }`.
  A wall is `{ id, class, centerline: [[x,y],[x,y]], thickness_m, length_m, polygon }`.
- **This milestone replaces the dataset** the viewer loads (same file path `viewer/public/data/walls.json`). We keep the wall shape, drop the PDF-specific `doors` arcs, and add a uniform `markers[]` array for INSERT-based counts (portes/fenêtres/poteaux drawn as colored dots). The viewer is extended to render `markers` and keeps a backward-compatible guard for `doors`.
- **Scope guard — single page:** the DWG level structure (separate layouts vs zones in model space) is unknown until the audit runs. Milestone 0 renders **model space as one page**. Multi-level splitting is an explicit follow-up, informed by `inventory.md`. The viewer's level `<select>` will simply show one entry.
- `detector/` is **not modified**. Do not import from it (geometry is re-implemented standalone in `dwgpipe/walls.py` — the POC helpers operate on PDF filled paths, a different input).

## Shared data shapes (types used across tasks — keep names identical)

```python
# units.py
def resolve_unit_scale(doc) -> tuple[float, str]:
    """Return (drawing_units_to_metres, status) where status in {"resolved","assumed"}."""

# ruleset.py
@dataclass
class Rule:
    class_name: str          # "porte" | "fenetre" | "poteau" | "voile" | "cloison"
    discriminant: str        # "block_name" | "layer"
    patterns: list[str]      # glob-like, e.g. ["P_*", "A-MUR-*"]
    params: dict             # e.g. {"min_thickness_m": 0.13}
    source: str              # "manual" | "learned"

@dataclass
class Ruleset:
    version: int
    project: str
    rules: list[Rule]

def load_ruleset(path) -> Ruleset: ...
def match_pattern(name: str, patterns: list[str]) -> bool: ...
def rules_for(ruleset, discriminant, class_names=None) -> list[Rule]: ...

# blocks.py — coords in model-space drawing units
def extract_blocks(msp, ruleset, unit_scale) -> list[dict]:
    # each: {"id","class","block_name","x","y","rotation","anonymous"}

# walls.py — centerline in model-space drawing units; measurements in metres
def extract_walls(msp, ruleset, unit_scale) -> list[dict]:
    # each: {"id","class","centerline":[[x,y],[x,y]],"thickness_m","length_m","polygon"}

# viewer_export.py
@dataclass
class ModelBox:
    xmin: float; ymin: float; xmax: float; ymax: float
def model_to_pixel(box: ModelBox, width_px: int, height_px: int):
    # returns fn (x,y)->(px,py) with Y flipped (image origin top-left)
```

---

## Task 0: Scaffold package, dependencies, and test fixtures

**Files:**
- Create: `dwgpipe/__init__.py`
- Create: `dwgpipe/__main__.py`
- Modify: `requirements.txt`
- Create: `tests/dwgpipe_fixtures.py`
- Test: `tests/test_dwgpipe_scaffold.py`

- [ ] **Step 1: Add dependencies**

Edit `requirements.txt` to append two lines (keep existing lines):

```
pymupdf>=1.24
shapely>=2.0
numpy>=1.26
pytest>=8.0
ezdxf>=1.3
matplotlib>=3.8
```

- [ ] **Step 2: Install**

Run: `.venv/bin/pip install -r requirements.txt`
Expected: `ezdxf` and `matplotlib` install successfully.

- [ ] **Step 3: Create the package entrypoints**

Create `dwgpipe/__init__.py`:

```python
"""Pipeline DWG (jalon 0) : conversion, audit, extractions test, export viewer."""
```

Create `dwgpipe/__main__.py`:

```python
from .cli import main

if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Create the synthetic-DXF fixture helper**

Create `tests/dwgpipe_fixtures.py`:

```python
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
```

- [ ] **Step 5: Write the scaffold test**

Create `tests/test_dwgpipe_scaffold.py`:

```python
import ezdxf

from tests.dwgpixture_check import ok  # noqa  (placeholder removed in step 6)
```

Actually create it with this content:

```python
from tests import dwgpipe_fixtures as fx


def test_fixture_builds_wall_pair():
    doc = fx.new_doc()
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR", (0, 0), (5, 0), thickness=0.2)
    lines = [e for e in msp if e.dxftype() == "LINE"]
    assert len(lines) == 2


def test_fixture_builds_insert():
    doc = fx.new_doc()
    fx.add_block_def(doc, "P_SIMPLE")
    msp = doc.modelspace()
    fx.add_insert(msp, "P_SIMPLE", (1, 2))
    inserts = [e for e in msp if e.dxftype() == "INSERT"]
    assert len(inserts) == 1
    assert inserts[0].dxf.name == "P_SIMPLE"
```

Delete the bad first version — the file must contain only the two tests above.

- [ ] **Step 6: Run the scaffold test**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_scaffold.py -v`
Expected: PASS (2 tests).

- [ ] **Step 7: Commit**

```bash
git add requirements.txt dwgpipe/__init__.py dwgpipe/__main__.py tests/dwgpipe_fixtures.py tests/test_dwgpipe_scaffold.py
git commit -m "chore: scaffold dwgpipe package + DXF test fixtures"
```

---

## Task 1: Unit resolution (`units.py`)

**Files:**
- Create: `dwgpipe/units.py`
- Test: `tests/test_dwgpipe_units.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_units.py`:

```python
from dwgpipe.units import resolve_unit_scale
from tests import dwgpipe_fixtures as fx


def test_metres():
    doc = fx.new_doc(insunits=6)
    scale, status = resolve_unit_scale(doc)
    assert scale == 1.0
    assert status == "resolved"


def test_millimetres():
    doc = fx.new_doc(insunits=4)
    scale, status = resolve_unit_scale(doc)
    assert scale == 0.001
    assert status == "resolved"


def test_unitless_is_assumed():
    doc = fx.new_doc(insunits=0)
    scale, status = resolve_unit_scale(doc)
    assert status == "assumed"
    assert scale == 1.0  # defaut, a confirmer via --unit-scale
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_units.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.units'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/units.py`:

```python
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
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_units.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/units.py tests/test_dwgpipe_units.py
git commit -m "feat(dwgpipe): resolution des unites DXF vers metres"
```

---

## Task 2: Ruleset loading and matching (`ruleset.py`)

**Files:**
- Create: `dwgpipe/ruleset.py`
- Create: `rules.json` (project ruleset v0, at repo root)
- Test: `tests/test_dwgpipe_ruleset.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_ruleset.py`:

```python
import json

import pytest

from dwgpipe.ruleset import load_ruleset, match_pattern, rules_for


def test_match_pattern_glob():
    assert match_pattern("P_ENTREE", ["P_*"])
    assert match_pattern("A-MUR-EXT", ["A-MUR-*"])
    assert not match_pattern("FENETRE_1", ["P_*"])


def test_match_pattern_is_case_insensitive():
    assert match_pattern("p_entree", ["P_*"])


def test_load_and_filter(tmp_path):
    data = {
        "version": 0,
        "project": "T",
        "rules": [
            {"class": "porte", "discriminant": "block_name", "patterns": ["P_*"], "source": "manual"},
            {"class": "voile", "discriminant": "layer", "patterns": ["A-MUR-*"],
             "params": {"min_thickness_m": 0.13}, "source": "manual"},
        ],
    }
    path = tmp_path / "r.json"
    path.write_text(json.dumps(data))
    rs = load_ruleset(path)
    assert rs.version == 0
    assert len(rs.rules) == 2
    block_rules = rules_for(rs, "block_name")
    assert len(block_rules) == 1
    assert block_rules[0].class_name == "porte"
    voile = rules_for(rs, "layer", class_names=["voile"])[0]
    assert voile.params["min_thickness_m"] == 0.13


def test_load_rejects_unknown_discriminant(tmp_path):
    data = {"version": 0, "project": "T",
            "rules": [{"class": "x", "discriminant": "color", "patterns": ["1"], "source": "manual"}]}
    path = tmp_path / "r.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="discriminant"):
        load_ruleset(path)
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_ruleset.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.ruleset'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/ruleset.py`:

```python
"""Ruleset JSON v0 : mapping classe -> discriminant. Fondation de l'etage 2."""

import fnmatch
import json
from dataclasses import dataclass, field
from pathlib import Path

VALID_DISCRIMINANTS = {"block_name", "layer"}


@dataclass
class Rule:
    class_name: str
    discriminant: str
    patterns: list
    params: dict = field(default_factory=dict)
    source: str = "manual"


@dataclass
class Ruleset:
    version: int
    project: str
    rules: list


def match_pattern(name, patterns):
    """Vrai si `name` matche un des `patterns` (glob, insensible a la casse)."""
    name = name.lower()
    return any(fnmatch.fnmatch(name, p.lower()) for p in patterns)


def rules_for(ruleset, discriminant, class_names=None):
    """Regles filtrees par discriminant (et optionnellement par classe)."""
    out = [r for r in ruleset.rules if r.discriminant == discriminant]
    if class_names is not None:
        out = [r for r in out if r.class_name in class_names]
    return out


def load_ruleset(path):
    """Charge et valide un ruleset JSON."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    rules = []
    for r in raw.get("rules", []):
        disc = r["discriminant"]
        if disc not in VALID_DISCRIMINANTS:
            raise ValueError(
                f"discriminant inconnu '{disc}' "
                f"(attendus : {sorted(VALID_DISCRIMINANTS)})"
            )
        rules.append(
            Rule(
                class_name=r["class"],
                discriminant=disc,
                patterns=list(r["patterns"]),
                params=r.get("params", {}),
                source=r.get("source", "manual"),
            )
        )
    return Ruleset(version=int(raw.get("version", 0)),
                   project=raw.get("project", ""), rules=rules)
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_ruleset.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Create the project ruleset v0**

Create `rules.json` at repo root (patterns are **placeholders** to be corrected after the audit — Task 10):

```json
{
  "version": 0,
  "project": "SRT_QI_LOTB",
  "rules": [
    {"class": "porte",   "discriminant": "block_name", "patterns": ["*PORTE*", "P_*"], "source": "manual"},
    {"class": "fenetre", "discriminant": "block_name", "patterns": ["*FENETRE*", "*FEN*"], "source": "manual"},
    {"class": "poteau",  "discriminant": "block_name", "patterns": ["*POTEAU*", "*POT*"], "source": "manual"},
    {"class": "voile",   "discriminant": "layer", "patterns": ["*MUR*", "*VOILE*"],
     "params": {"min_thickness_m": 0.13, "max_thickness_m": 0.60}, "source": "manual"},
    {"class": "cloison", "discriminant": "layer", "patterns": ["*CLOISON*", "*MUR*"],
     "params": {"min_thickness_m": 0.05}, "source": "manual"}
  ]
}
```

- [ ] **Step 6: Commit**

```bash
git add dwgpipe/ruleset.py tests/test_dwgpipe_ruleset.py rules.json
git commit -m "feat(dwgpipe): ruleset JSON v0 (chargement, validation, matching glob)"
```

---

## Task 3: DWG→DXF conversion (`convert.py`)

**Files:**
- Create: `dwgpipe/convert.py`
- Test: `tests/test_dwgpipe_convert.py`

Note: the real ODA binary is not available in CI, so the test mocks the converter. The real path is exercised manually in Task 10.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_convert.py`:

```python
from pathlib import Path

import pytest

from dwgpipe import convert


def test_returns_existing_dxf_untouched(tmp_path):
    dxf = tmp_path / "already.dxf"
    dxf.write_text("dummy")
    out = convert.to_dxf(dxf, tmp_path / "out.dxf")
    assert Path(out) == dxf  # un DXF en entree est retourne tel quel


def test_missing_input_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        convert.to_dxf(tmp_path / "nope.dwg", tmp_path / "out.dxf")


def test_uses_odafc_for_dwg(tmp_path, monkeypatch):
    dwg = tmp_path / "plan.dwg"
    dwg.write_bytes(b"\x00")  # contenu factice
    out = tmp_path / "plan.dxf"

    calls = {}

    def fake_convert(src, dest, *, version="ACAD2018", audit=True):
        calls["src"] = str(src)
        calls["dest"] = str(dest)
        Path(dest).write_text("converted")

    monkeypatch.setattr(convert, "_odafc_convert", fake_convert)
    result = convert.to_dxf(dwg, out)
    assert Path(result) == out
    assert out.read_text() == "converted"
    assert calls["src"] == str(dwg)
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_convert.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.convert'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/convert.py`:

```python
"""Conversion DWG -> DXF. ODA File Converter via ezdxf.addons.odafc.

ODA est un binaire externe (installation manuelle, voir README). En son
absence on tente LibreDWG (dwg2dxf). Un fichier .dxf en entree est retourne
tel quel (deja converti).
"""

import shutil
import subprocess
from pathlib import Path


class ConversionError(RuntimeError):
    pass


def _odafc_convert(src, dest, *, version="ACAD2018", audit=True):
    """Convertit via ezdxf.addons.odafc. Ecrit un DXF ASCII a `dest`."""
    from ezdxf.addons import odafc

    doc = odafc.readfile(str(src))
    doc.saveas(str(dest))


def _libredwg_convert(src, dest):
    exe = shutil.which("dwg2dxf")
    if not exe:
        return False
    result = subprocess.run(
        [exe, "-o", str(dest), str(src)],
        capture_output=True, text=True,
    )
    return result.returncode == 0 and Path(dest).is_file()


def to_dxf(src, dest):
    """Retourne le chemin du DXF exploitable pour `src`.

    - src .dxf  -> retourne src tel quel.
    - src .dwg  -> ODA d'abord, LibreDWG en secours ; leve ConversionError
      si les deux echouent (avec un message d'installation clair).
    """
    src = Path(src)
    dest = Path(dest)
    if not src.is_file():
        raise FileNotFoundError(f"fichier introuvable : {src}")
    if src.suffix.lower() == ".dxf":
        return src

    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        _odafc_convert(src, dest)
        if dest.is_file():
            return dest
    except Exception as exc:  # ODA absent ou en echec
        oda_error = exc
    else:
        oda_error = None

    if _libredwg_convert(src, dest):
        return dest

    raise ConversionError(
        "Conversion DWG->DXF impossible. Installez ODA File Converter "
        "(https://www.opendesign.com/guestfiles/oda_file_converter) ou "
        "LibreDWG (brew install libredwg). "
        f"Erreur ODA : {oda_error}"
    )
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_convert.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/convert.py tests/test_dwgpipe_convert.py
git commit -m "feat(dwgpipe): conversion DWG->DXF (ODA + secours LibreDWG)"
```

---

## Task 4: DXF inventory audit (`inventory.py`)

**Files:**
- Create: `dwgpipe/inventory.py`
- Test: `tests/test_dwgpipe_inventory.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_inventory.py`:

```python
from dwgpipe.inventory import audit, to_markdown
from tests import dwgpipe_fixtures as fx


def _sample_doc():
    doc = fx.new_doc(insunits=6)
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR-EXT", (0, 0), (5, 0), thickness=0.2)
    fx.add_block_def(doc, "P_ENTREE")
    fx.add_insert(msp, "P_ENTREE", (1, 1), layer="A-PORTE")
    fx.add_insert(msp, "P_ENTREE", (2, 1), layer="A-PORTE")
    return doc


def test_audit_reports_units():
    report = audit(_sample_doc())
    assert report["units"]["insunits"] == 6
    assert report["units"]["status"] == "resolved"


def test_audit_counts_layers_and_types():
    report = audit(_sample_doc())
    layers = {l["name"]: l for l in report["layers"]}
    assert layers["A-MUR-EXT"]["entity_counts"]["LINE"] == 2
    assert layers["A-PORTE"]["entity_counts"]["INSERT"] == 2


def test_audit_counts_blocks():
    report = audit(_sample_doc())
    blocks = {b["name"]: b for b in report["blocks"]}
    assert blocks["P_ENTREE"]["insert_count"] == 2
    assert blocks["P_ENTREE"]["anonymous"] is False


def test_markdown_mentions_sections():
    md = to_markdown(audit(_sample_doc()))
    assert "# Inventaire DXF" in md
    assert "A-MUR-EXT" in md
    assert "P_ENTREE" in md
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_inventory.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.inventory'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/inventory.py`:

```python
"""Audit d'un document DXF : layouts, calques, blocs, proxies, unites."""

from collections import Counter, defaultdict

from .units import resolve_unit_scale


def _entity_bbox(entities):
    xs, ys = [], []
    for e in entities:
        try:
            box = e.bbox() if hasattr(e, "bbox") else None
        except Exception:
            box = None
        if box is not None and box.has_data:
            xs += [box.extmin.x, box.extmax.x]
            ys += [box.extmin.y, box.extmax.y]
    if not xs:
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


def audit(doc):
    """Retourne un dict serialisable decrivant le fichier."""
    scale, status = resolve_unit_scale(doc)
    msp = doc.modelspace()

    # --- calques : compte des entites par type + bbox ---
    layer_types = defaultdict(Counter)
    layer_entities = defaultdict(list)
    for e in msp:
        layer_types[e.dxf.layer][e.dxftype()] += 1
        layer_entities[e.dxf.layer].append(e)

    layers = []
    for layer in doc.layers:
        name = layer.dxf.name
        layers.append({
            "name": name,
            "color": int(getattr(layer.dxf, "color", 7)),
            "frozen": bool(layer.is_frozen()),
            "off": not bool(layer.is_on()),
            "entity_counts": dict(layer_types.get(name, {})),
            "bbox": _entity_bbox(layer_entities.get(name, [])),
        })

    # --- blocs : nombre d'INSERT + anonymat + xref ---
    insert_counts = Counter()
    insert_layers = defaultdict(set)
    for e in msp.query("INSERT"):
        insert_counts[e.dxf.name] += 1
        insert_layers[e.dxf.name].add(e.dxf.layer)

    blocks = []
    for block in doc.blocks:
        name = block.name
        if name.startswith("*") and insert_counts.get(name, 0) == 0:
            continue  # bloc systeme non insere : on l'ignore
        blocks.append({
            "name": name,
            "insert_count": insert_counts.get(name, 0),
            "anonymous": name.startswith("*"),
            "is_xref": bool(block.block.dxf.flags & 4),  # bit 2 = xref
            "layers": sorted(insert_layers.get(name, [])),
        })

    # --- proxies AEC ---
    proxies = list(msp.query("ACAD_PROXY_ENTITY"))
    decomposable = 0
    for e in proxies[:20]:  # echantillon
        try:
            if any(True for _ in e.virtual_entities()):
                decomposable += 1
        except Exception:
            pass

    # --- layouts ---
    layouts = [{"name": name, "entity_count": sum(1 for _ in doc.layout(name))}
               for name in doc.layout_names()]

    return {
        "units": {
            "insunits": int(doc.header.get("$INSUNITS", 0)),
            "measurement": int(doc.header.get("$MEASUREMENT", 0)),
            "scale_to_m": scale,
            "status": status,
        },
        "acadver": doc.header.get("$ACADVER", ""),
        "layouts": layouts,
        "layers": sorted(layers, key=lambda l: l["name"]),
        "blocks": sorted(blocks, key=lambda b: -b["insert_count"]),
        "proxies": {"count": len(proxies), "sampled_decomposable": decomposable},
    }


def to_markdown(report):
    """Rend le rapport en Markdown lisible."""
    u = report["units"]
    lines = ["# Inventaire DXF", ""]
    lines.append(f"- Unites : $INSUNITS={u['insunits']} "
                 f"-> {u['scale_to_m']} m/unite ({u['status']})")
    lines.append(f"- $MEASUREMENT={u['measurement']}  $ACADVER={report['acadver']}")
    lines.append(f"- Proxies AEC : {report['proxies']['count']} "
                 f"(dont {report['proxies']['sampled_decomposable']}/20 decomposables)")
    lines += ["", "## Layouts", ""]
    for lo in report["layouts"]:
        lines.append(f"- {lo['name']} : {lo['entity_count']} entites")
    lines += ["", "## Calques", "", "| Calque | Entites | BBox |", "|---|---|---|"]
    for l in report["layers"]:
        counts = ", ".join(f"{k}:{v}" for k, v in l["entity_counts"].items()) or "-"
        bbox = ("[%.0f,%.0f,%.0f,%.0f]" % tuple(l["bbox"])) if l["bbox"] else "-"
        lines.append(f"| {l['name']} | {counts} | {bbox} |")
    lines += ["", "## Blocs (par nombre d'insertions)", "",
              "| Bloc | Inserts | Anonyme | Xref | Calques |", "|---|---|---|---|---|"]
    for b in report["blocks"]:
        lines.append(f"| {b['name']} | {b['insert_count']} | "
                     f"{'oui' if b['anonymous'] else 'non'} | "
                     f"{'oui' if b['is_xref'] else 'non'} | "
                     f"{', '.join(b['layers']) or '-'} |")
    return "\n".join(lines) + "\n"
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_inventory.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/inventory.py tests/test_dwgpipe_inventory.py
git commit -m "feat(dwgpipe): audit DXF (calques, blocs, proxies, unites, layouts)"
```

---

## Task 5: Block extraction / counts (`blocks.py`)

**Files:**
- Create: `dwgpipe/blocks.py`
- Test: `tests/test_dwgpipe_blocks.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_blocks.py`:

```python
from dwgpipe.blocks import extract_blocks
from dwgpipe.ruleset import Rule, Ruleset
from tests import dwgpipe_fixtures as fx


def _ruleset():
    return Ruleset(version=0, project="T", rules=[
        Rule("porte", "block_name", ["P_*"], source="manual"),
        Rule("poteau", "layer", ["A-POTEAU*"], source="manual"),
    ])


def test_matches_block_name():
    doc = fx.new_doc()
    fx.add_block_def(doc, "P_ENTREE")
    msp = doc.modelspace()
    fx.add_insert(msp, "P_ENTREE", (3, 4), rotation=90)
    out = extract_blocks(msp, _ruleset(), unit_scale=1.0)
    portes = [b for b in out if b["class"] == "porte"]
    assert len(portes) == 1
    assert portes[0]["x"] == 3 and portes[0]["y"] == 4
    assert portes[0]["rotation"] == 90


def test_matches_by_layer():
    doc = fx.new_doc()
    fx.add_block_def(doc, "GENERIC")
    msp = doc.modelspace()
    fx.add_insert(msp, "GENERIC", (0, 0), layer="A-POTEAU-BA")
    out = extract_blocks(msp, _ruleset(), unit_scale=1.0)
    assert [b["class"] for b in out] == ["poteau"]


def test_unmatched_insert_ignored():
    doc = fx.new_doc()
    fx.add_block_def(doc, "TABLE")
    msp = doc.modelspace()
    fx.add_insert(msp, "TABLE", (0, 0), layer="MOBILIER")
    assert extract_blocks(msp, _ruleset(), unit_scale=1.0) == []


def test_anonymous_flagged():
    doc = fx.new_doc()
    fx.add_block_def(doc, "*U5")
    msp = doc.modelspace()
    fx.add_insert(msp, "*U5", (0, 0), layer="A-POTEAU")
    out = extract_blocks(msp, _ruleset(), unit_scale=1.0)
    assert out[0]["anonymous"] is True
    assert out[0]["class"] == "poteau"  # matche via le calque
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_blocks.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.blocks'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/blocks.py`:

```python
"""Extraction / comptage des INSERT matches par le ruleset.

Un INSERT matche une regle si :
- discriminant "block_name" : le nom du bloc matche un pattern ;
- discriminant "layer"      : le calque de l'INSERT matche un pattern.

Les blocs anonymes (*U###, *D###) ne matchent jamais par nom ; on les
signale (anonymous=True) et on compte sur le discriminant calque.
"""

from .ruleset import match_pattern, rules_for


def _classify(insert, ruleset):
    """Retourne la classe du premier match, ou None."""
    name = insert.dxf.name
    layer = insert.dxf.layer
    for rule in rules_for(ruleset, "block_name"):
        if not name.startswith("*") and match_pattern(name, rule.patterns):
            return rule.class_name
    for rule in rules_for(ruleset, "layer"):
        if match_pattern(layer, rule.patterns):
            return rule.class_name
    return None


def extract_blocks(msp, ruleset, unit_scale):
    """Liste de dicts {id,class,block_name,x,y,rotation,anonymous}.

    Coordonnees en unites de dessin (repere modele). unit_scale reserve
    pour d'eventuelles mesures ; non applique aux positions ici.
    """
    out = []
    for index, insert in enumerate(msp.query("INSERT")):
        klass = _classify(insert, ruleset)
        if klass is None:
            continue
        pt = insert.dxf.insert
        out.append({
            "id": f"m{index}",
            "class": klass,
            "block_name": insert.dxf.name,
            "x": round(float(pt.x), 4),
            "y": round(float(pt.y), 4),
            "rotation": round(float(insert.dxf.rotation), 2),
            "anonymous": insert.dxf.name.startswith("*"),
        })
    return out
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_blocks.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/blocks.py tests/test_dwgpipe_blocks.py
git commit -m "feat(dwgpipe): extraction/comptage des blocs (portes/fenetres/poteaux)"
```

---

## Task 6: Wall extraction from parallel segments (`walls.py`)

**Files:**
- Create: `dwgpipe/walls.py`
- Test: `tests/test_dwgpipe_walls.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dwgpipe_walls.py`:

```python
import math

from dwgpipe.ruleset import Rule, Ruleset
from dwgpipe.walls import extract_walls, iter_segments
from tests import dwgpipe_fixtures as fx


def _ruleset(min_thick=0.13, max_thick=0.60):
    return Ruleset(version=0, project="T", rules=[
        Rule("voile", "layer", ["A-MUR*"],
             {"min_thickness_m": min_thick, "max_thickness_m": max_thick}, "manual"),
    ])


def test_iter_segments_explodes_lwpolyline():
    doc = fx.new_doc()
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (2, 0), (2, 2)], dxfattribs={"layer": "A-MUR"})
    segs = list(iter_segments(msp, ["A-MUR"]))
    assert len(segs) == 2  # deux segments


def test_extracts_wall_from_parallel_pair():
    doc = fx.new_doc(insunits=6)  # metres
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR-EXT", (0, 0), (5, 0), thickness=0.2)
    walls = extract_walls(msp, _ruleset(), unit_scale=1.0)
    assert len(walls) == 1
    w = walls[0]
    assert w["class"] == "voile"
    assert math.isclose(w["length_m"], 5.0, abs_tol=0.05)
    assert math.isclose(w["thickness_m"], 0.2, abs_tol=0.02)


def test_thin_pair_is_cloison(monkeypatch):
    doc = fx.new_doc(insunits=6)
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR-INT", (0, 0), (3, 0), thickness=0.07)
    rs = Ruleset(version=0, project="T", rules=[
        Rule("voile", "layer", ["A-MUR*"],
             {"min_thickness_m": 0.13, "max_thickness_m": 0.60}, "manual"),
        Rule("cloison", "layer", ["A-MUR*"], {"min_thickness_m": 0.05}, "manual"),
    ])
    walls = extract_walls(msp, rs, unit_scale=1.0)
    assert len(walls) == 1
    assert walls[0]["class"] == "cloison"


def test_far_apart_lines_not_paired():
    doc = fx.new_doc(insunits=6)
    msp = doc.modelspace()
    # 1 m d'ecart : au-dela de max_thickness => pas un mur
    fx.add_wall_pair(msp, "A-MUR-EXT", (0, 0), (5, 0), thickness=1.0)
    assert extract_walls(msp, _ruleset(), unit_scale=1.0) == []
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_walls.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.walls'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/walls.py`:

```python
"""Voiles/cloisons : appariement de segments paralleles (jalon 0, brut).

Pas de squelette ni d'union globale : on apparie chaque segment a son
voisin parallele le plus proche dont l'ecart perpendiculaire tombe dans la
plage d'epaisseur d'un mur. Suffisant pour juger visuellement le calque.
"""

import math

from .ruleset import match_pattern, rules_for


def iter_segments(msp, layers):
    """Rend des segments ((x1,y1),(x2,y2)) des LINE/LWPOLYLINE/POLYLINE
    dont le calque matche `layers` (liste de patterns glob)."""
    for e in msp:
        if not match_pattern(e.dxf.layer, layers):
            continue
        t = e.dxftype()
        if t == "LINE":
            yield ((e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y))
        elif t == "LWPOLYLINE":
            pts = [(p[0], p[1]) for p in e.get_points()]
            if e.closed:
                pts.append(pts[0])
            for a, b in zip(pts, pts[1:]):
                yield (a, b)
        elif t == "POLYLINE":
            pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
            for a, b in zip(pts, pts[1:]):
                yield (a, b)


def _angle(seg):
    (x1, y1), (x2, y2) = seg
    return math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0


def _angle_diff(a, b):
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def _length(seg):
    (x1, y1), (x2, y2) = seg
    return math.hypot(x2 - x1, y2 - y1)


def _axis(seg):
    (x1, y1), (x2, y2) = seg
    n = _length(seg)
    return (x1, y1), ((x2 - x1) / n, (y2 - y1) / n)


def _project(pt, origin, u):
    return (pt[0] - origin[0]) * u[0] + (pt[1] - origin[1]) * u[1]


def _perp(pt, origin, u):
    return -(pt[0] - origin[0]) * u[1] + (pt[1] - origin[1]) * u[0]


def _pair_geometry(a, b):
    """Axe median, epaisseur (ecart perp moyen), longueur (recouvrement).

    Retourne (centerline, thickness, length, overlap_ratio) ou None si les
    segments ne se recouvrent pas longitudinalement.
    """
    origin, u = _axis(a)
    la = _length(a)
    pb = sorted(_project(p, origin, u) for p in b)
    lo, hi = max(0.0, pb[0]), min(la, pb[1])
    overlap = hi - lo
    if overlap <= 0:
        return None
    thickness = sum(abs(_perp(p, origin, u)) for p in b) / 2.0
    # axe median = axe de `a` decale de la moitie de l'ecart signe
    signed = sum(_perp(p, origin, u) for p in b) / 2.0
    nx, ny = -u[1], u[0]
    off = signed / 2.0
    c1 = (origin[0] + u[0] * lo + nx * off, origin[1] + u[1] * lo + ny * off)
    c2 = (origin[0] + u[0] * hi + nx * off, origin[1] + u[1] * hi + ny * off)
    overlap_ratio = overlap / min(la, _length(b))
    return (c1, c2), thickness, overlap, overlap_ratio


def _classify(thickness_m, ruleset):
    """voile si epais, cloison sinon, selon les seuils du ruleset."""
    voiles = rules_for(ruleset, "layer", class_names=["voile"])
    cloisons = rules_for(ruleset, "layer", class_names=["cloison"])
    voile_min = voiles[0].params.get("min_thickness_m", 0.13) if voiles else 0.13
    if thickness_m >= voile_min:
        return "voile"
    return "cloison" if cloisons else "voile"


def _thickness_bounds(ruleset):
    for r in rules_for(ruleset, "layer", class_names=["voile"]):
        return (r.params.get("min_thickness_m", 0.05) * 0.4,  # tolerance basse
                r.params.get("max_thickness_m", 0.60))
    return (0.02, 0.60)


def _wall_layers(ruleset):
    pats = []
    for r in rules_for(ruleset, "layer", class_names=["voile", "cloison"]):
        pats += r.patterns
    return pats


def extract_walls(msp, ruleset, unit_scale, angle_tol=2.0, min_overlap_ratio=0.5):
    """Liste {id,class,centerline,thickness_m,length_m,polygon} (coords modele)."""
    layers = _wall_layers(ruleset)
    if not layers:
        return []
    segs = [s for s in iter_segments(msp, layers) if _length(s) > 0]
    min_t_m, max_t_m = _thickness_bounds(ruleset)
    min_t, max_t = min_t_m / unit_scale, max_t_m / unit_scale

    used = [False] * len(segs)
    walls = []
    for i in range(len(segs)):
        if used[i]:
            continue
        a = segs[i]
        best = None
        for j in range(i + 1, len(segs)):
            if used[j]:
                continue
            b = segs[j]
            if _angle_diff(_angle(a), _angle(b)) > angle_tol:
                continue
            geom = _pair_geometry(a, b)
            if geom is None:
                continue
            _, thickness, _, ratio = geom
            if not (min_t <= thickness <= max_t):
                continue
            if ratio < min_overlap_ratio:
                continue
            if best is None or thickness < best[1]:
                best = (j, thickness, geom)
        if best is None:
            continue
        j, _, geom = best
        used[i] = used[j] = True
        (c1, c2), thickness, length, _ = geom
        thickness_m = thickness * unit_scale
        length_m = length * unit_scale
        walls.append({
            "id": f"w{len(walls)}",
            "class": _classify(thickness_m, ruleset),
            "centerline": [[round(c1[0], 4), round(c1[1], 4)],
                           [round(c2[0], 4), round(c2[1], 4)]],
            "thickness_m": round(thickness_m, 3),
            "length_m": round(length_m, 3),
            "polygon": _rect_polygon(c1, c2, thickness),
        })
    return walls


def _rect_polygon(c1, c2, thickness):
    origin, u = _axis((c1, c2))
    nx, ny = -u[1], u[0]
    h = thickness / 2.0
    corners = [
        (c1[0] + nx * h, c1[1] + ny * h),
        (c2[0] + nx * h, c2[1] + ny * h),
        (c2[0] - nx * h, c2[1] - ny * h),
        (c1[0] - nx * h, c1[1] - ny * h),
    ]
    return [[round(x, 4), round(y, 4)] for x, y in corners]
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_walls.py -v`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/walls.py tests/test_dwgpipe_walls.py
git commit -m "feat(dwgpipe): extraction voiles/cloisons par appariement de segments"
```

---

## Task 7: Viewer export — coordinate transform + PNG + JSON (`viewer_export.py`)

**Files:**
- Create: `dwgpipe/viewer_export.py`
- Test: `tests/test_dwgpipe_export.py`

- [ ] **Step 1: Write the failing tests (transform + JSON only — PNG tested manually in Task 10)**

Create `tests/test_dwgpipe_export.py`:

```python
from dwgpipe.viewer_export import ModelBox, build_page_json, model_to_pixel


def test_model_to_pixel_corners():
    box = ModelBox(0, 0, 10, 5)
    to_px = model_to_pixel(box, width_px=200, height_px=100)
    assert to_px(0, 0) == (0.0, 100.0)      # bas-gauche modele -> bas-gauche image (Y flip)
    assert to_px(10, 5) == (200.0, 0.0)     # haut-droite modele -> haut image
    assert to_px(5, 2.5) == (100.0, 50.0)   # centre


def test_build_page_json_maps_coords():
    box = ModelBox(0, 0, 10, 10)
    walls = [{"id": "w0", "class": "voile",
              "centerline": [[0, 0], [10, 0]], "thickness_m": 0.2,
              "length_m": 10.0, "polygon": [[0, 0], [10, 0], [10, 1], [0, 1]]}]
    markers = [{"id": "m0", "class": "porte", "block_name": "P", "x": 5, "y": 5,
                "rotation": 0, "anonymous": False}]
    page = build_page_json(
        num=0, label="Model", image="model.png",
        width_px=100, height_px=100, box=box, walls=walls, markers=markers,
    )
    assert page["width_pt"] == 100 and page["height_pt"] == 100
    # centerline mappee en pixels (Y flip)
    assert page["walls"][0]["centerline"][0] == [0.0, 100.0]
    assert page["markers"][0]["x"] == 50.0 and page["markers"][0]["y"] == 50.0
    assert page["markers"][0]["class"] == "porte"
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_export.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.viewer_export'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/viewer_export.py`:

```python
"""Export vers le viewer : transforme modele->pixels, rend le PNG, batit le JSON.

Le viewer superpose une <svg viewBox="0 0 W H"> sur une <img W x H>, donc les
coordonnees de l'overlay sont en PIXELS de l'image. On rend le PNG avec des
limites d'axes = bbox du modele, puis on mappe chaque coordonnee modele en
pixels via la meme transformation affine (avec inversion de Y).
"""

from dataclasses import dataclass


@dataclass
class ModelBox:
    xmin: float
    ymin: float
    xmax: float
    ymax: float


def model_to_pixel(box, width_px, height_px):
    """Retourne une fonction (x,y)->(px,py). Y inverse (origine image en haut)."""
    span_x = (box.xmax - box.xmin) or 1.0
    span_y = (box.ymax - box.ymin) or 1.0

    def to_px(x, y):
        px = (x - box.xmin) / span_x * width_px
        py = (box.ymax - y) / span_y * height_px
        return (round(px, 2), round(py, 2))

    return to_px


def build_page_json(num, label, image, width_px, height_px, box, walls, markers):
    """Construit une entree `pages[]` avec coords en pixels."""
    to_px = model_to_pixel(box, width_px, height_px)

    def line_px(pts):
        return [list(to_px(x, y)) for x, y in pts]

    walls_px = []
    for w in walls:
        walls_px.append({
            "id": w["id"],
            "class": w["class"],
            "centerline": line_px(w["centerline"]),
            "thickness_m": w["thickness_m"],
            "length_m": w["length_m"],
            "polygon": line_px(w["polygon"]),
        })

    markers_px = []
    for m in markers:
        px, py = to_px(m["x"], m["y"])
        markers_px.append({
            "id": m["id"],
            "class": m["class"],
            "block_name": m["block_name"],
            "x": px,
            "y": py,
            "anonymous": m["anonymous"],
        })

    return {
        "num": num,
        "label": label,
        "width_pt": width_px,
        "height_pt": height_px,
        "image": image,
        "walls": walls_px,
        "markers": markers_px,
    }


def model_bbox(msp):
    """BBox des entites du modele -> ModelBox. None si vide."""
    from ezdxf.bbox import extents

    box = extents(msp, fast=True)
    if not box.has_data:
        return None
    return ModelBox(box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y)


def render_png(msp, box, out_path, width_px=2000, layers=None):
    """Rend le modele en PNG cadre sur `box`. Retourne (width_px, height_px).

    layers : liste de noms de calques a garder (None = tous). Filtrage via un
    config_override du frontend matplotlib d'ezdxf.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

    span_x = (box.xmax - box.xmin) or 1.0
    span_y = (box.ymax - box.ymin) or 1.0
    height_px = max(1, round(width_px * span_y / span_x))

    fig = plt.figure(dpi=100)
    fig.set_size_inches(width_px / 100, height_px / 100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    ax.set_xlim(box.xmin, box.xmax)
    ax.set_ylim(box.ymin, box.ymax)

    ctx = RenderContext(msp.doc)
    if layers is not None:
        keep = set(layers)
        for name in list(ctx.layers.keys()):
            if name not in keep:
                ctx.layers[name].is_visible = False

    backend = MatplotlibBackend(ax)
    Frontend(ctx, backend).draw_entities(msp)
    fig.savefig(out_path, dpi=100)
    plt.close(fig)
    return width_px, height_px
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_export.py -v`
Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add dwgpipe/viewer_export.py tests/test_dwgpipe_export.py
git commit -m "feat(dwgpipe): export viewer (transform modele->pixels, PNG, JSON)"
```

---

## Task 8: CLI wiring (`cli.py`)

**Files:**
- Create: `dwgpipe/cli.py`
- Test: `tests/test_dwgpipe_cli.py`

The CLI has two subcommands: `inventory` (audit only) and `extract` (full pipeline → viewer data).

- [ ] **Step 1: Write the failing test**

Create `tests/test_dwgpipe_cli.py`:

```python
import json

from dwgpipe.cli import main
from tests import dwgpipe_fixtures as fx


def _write_dxf(path):
    doc = fx.new_doc(insunits=6)
    msp = doc.modelspace()
    fx.add_wall_pair(msp, "A-MUR-EXT", (0, 0), (5, 0), thickness=0.2)
    fx.add_block_def(doc, "P_ENTREE")
    fx.add_insert(msp, "P_ENTREE", (1, 1), layer="A-PORTE")
    doc.saveas(path)


def test_inventory_writes_reports(tmp_path):
    dxf = tmp_path / "plan.dxf"
    _write_dxf(dxf)
    out = tmp_path / "out"
    main(["inventory", str(dxf), "-o", str(out)])
    assert (out / "inventory.json").is_file()
    assert (out / "inventory.md").is_file()
    report = json.loads((out / "inventory.json").read_text())
    assert report["units"]["status"] == "resolved"


def test_extract_writes_viewer_json(tmp_path):
    dxf = tmp_path / "plan.dxf"
    _write_dxf(dxf)
    out = tmp_path / "data"
    main(["extract", str(dxf), "-o", str(out),
          "--ruleset", "rules.json", "--no-png"])
    data = json.loads((out / "walls.json").read_text())
    assert data["pages"][0]["walls"]  # au moins un voile
    classes = {m["class"] for m in data["pages"][0]["markers"]}
    assert "porte" in classes
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_cli.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'dwgpipe.cli'`.

- [ ] **Step 3: Implement**

Create `dwgpipe/cli.py`:

```python
"""CLI : python -m dwgpipe {inventory|extract} <fichier> -o <sortie>"""

import argparse
import json
from pathlib import Path

import ezdxf

from .blocks import extract_blocks
from .convert import to_dxf
from .inventory import audit, to_markdown
from .ruleset import load_ruleset
from .units import resolve_unit_scale
from .viewer_export import build_page_json, model_bbox, render_png
from .walls import extract_walls


def _load_dxf(path, output):
    """Convertit si besoin (DWG) puis ouvre le DXF."""
    dxf_path = to_dxf(path, Path(output) / (Path(path).stem + ".dxf"))
    return ezdxf.readfile(str(dxf_path))


def _cmd_inventory(args):
    args.output.mkdir(parents=True, exist_ok=True)
    doc = _load_dxf(args.file, args.output)
    report = audit(doc)
    (args.output / "inventory.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1))
    (args.output / "inventory.md").write_text(to_markdown(report))
    print(f"-> {args.output / 'inventory.md'}")


def _cmd_extract(args):
    args.output.mkdir(parents=True, exist_ok=True)
    doc = _load_dxf(args.file, args.output)
    msp = doc.modelspace()
    ruleset = load_ruleset(args.ruleset)

    scale, status = resolve_unit_scale(doc)
    unit_scale = args.unit_scale if args.unit_scale is not None else scale
    if status == "assumed" and args.unit_scale is None:
        print("ATTENTION : unites non resolues ($INSUNITS absent). "
              "Facteur 1.0 suppose ; passez --unit-scale si les metres sont faux.")

    box = model_bbox(msp)
    if box is None:
        raise SystemExit("Model space vide : rien a exporter.")

    walls = extract_walls(msp, ruleset, unit_scale)
    markers = extract_blocks(msp, ruleset, unit_scale)

    image = "model.png"
    if args.no_png:
        width_px, height_px = 2000, 2000
    else:
        width_px, height_px = render_png(msp, box, args.output / image)

    page = build_page_json(0, "Model space", image, width_px, height_px,
                           box, walls, markers)
    data = {"source": Path(args.file).name, "scale": round(1 / unit_scale)
            if unit_scale else 0, "pages": [page]}
    (args.output / "walls.json").write_text(
        json.dumps(data, ensure_ascii=False))

    voile_ml = sum(w["length_m"] for w in walls if w["class"] == "voile")
    cloison_ml = sum(w["length_m"] for w in walls if w["class"] == "cloison")
    counts = {}
    for m in markers:
        counts[m["class"]] = counts.get(m["class"], 0) + 1
    print(f"voiles {voile_ml:.1f} ml, cloisons {cloison_ml:.1f} ml, "
          f"blocs {counts}")
    print(f"-> {args.output / 'walls.json'}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="dwgpipe",
                                     description="Pipeline DWG (jalon 0)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    inv = sub.add_parser("inventory", help="audit du fichier")
    inv.add_argument("file", type=Path)
    inv.add_argument("-o", "--output", type=Path, default=Path("output"))
    inv.set_defaults(func=_cmd_inventory)

    ext = sub.add_parser("extract", help="extractions test -> viewer")
    ext.add_argument("file", type=Path)
    ext.add_argument("-o", "--output", type=Path,
                     default=Path("viewer/public/data"))
    ext.add_argument("--ruleset", type=Path, default=Path("rules.json"))
    ext.add_argument("--unit-scale", type=float, default=None,
                     help="metres par unite de dessin (force les unites)")
    ext.add_argument("--no-png", action="store_true",
                     help="ne pas rendre le PNG (tests / debug)")
    ext.set_defaults(func=_cmd_extract)

    args = parser.parse_args(argv)
    args.func(args)
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv/bin/python -m pytest tests/test_dwgpipe_cli.py -v`
Expected: PASS (2 tests).

- [ ] **Step 5: Run the whole dwgpipe suite**

Run: `.venv/bin/python -m pytest tests/ -k dwgpipe -v`
Expected: PASS (all dwgpipe tests green).

- [ ] **Step 6: Commit**

```bash
git add dwgpipe/cli.py tests/test_dwgpipe_cli.py
git commit -m "feat(dwgpipe): CLI inventory + extract vers le viewer"
```

---

## Task 9: Extend the viewer to render markers + per-class toggles

**Files:**
- Modify: `viewer/src/App.jsx`
- Modify: `viewer/src/PlanViewer.jsx`

The DWG dataset emits `page.markers[]` ({id, class, x, y}) instead of `page.doors[]`. Add rendering (colored dots) + toggles for Portes / Fenêtres / Poteaux. Keep the existing `doors` guard so the old PDF dataset still renders if loaded.

- [ ] **Step 1: Add marker rendering to PlanViewer**

In [viewer/src/PlanViewer.jsx](../../../viewer/src/PlanViewer.jsx), change the component signature (line 3) to accept marker props:

```jsx
export default function PlanViewer({ page, showVoiles, showCloisons, showDoors, markerClasses, selected, onSelect }) {
```

Then, immediately **after** the `doors` rendering block (after line 129, before the closing `</svg>` on line 130), insert:

```jsx
          {page.markers && page.markers.filter(m => markerClasses[m.class]).map(m => (
            <circle
              key={m.id}
              cx={m.x}
              cy={m.y}
              r={5 / view.k}
              fill={
                selected?.id === m.id
                  ? '#f97316'
                  : m.class === 'porte'
                    ? '#16a34a'
                    : m.class === 'fenetre'
                      ? '#0891b2'
                      : '#9333ea'
              }
              style={{ cursor: 'pointer' }}
              onClick={e => {
                e.stopPropagation()
                onSelect({ ...m, kind: 'marker' })
              }}
            />
          ))}
```

- [ ] **Step 2: Add marker state, toggles, counts, and info panel to App**

In [viewer/src/App.jsx](../../../viewer/src/App.jsx):

After line 9 (`const [showDoors, ...]`), add marker-class visibility state:

```jsx
  const [markerClasses, setMarkerClasses] = useState({
    porte: true,
    fenetre: true,
    poteau: true,
  })
```

Replace the totals/doorCount block (lines 33-35) with:

```jsx
  const page = data.pages[pageIdx]
  const totals = { voile: 0, cloison: 0 }
  for (const w of page.walls) totals[w.class] += w.length_m
  const markerCounts = { porte: 0, fenetre: 0, poteau: 0 }
  for (const m of page.markers || []) {
    if (m.class in markerCounts) markerCounts[m.class] += 1
  }
  const toggleMarker = cls =>
    setMarkerClasses(mc => ({ ...mc, [cls]: !mc[cls] }))
```

Replace the "Portes" checkbox block (lines 74-84) with three marker toggles:

```jsx
        {['porte', 'fenetre', 'poteau'].map(cls => (
          <label key={cls}>
            <input
              type="checkbox"
              checked={markerClasses[cls]}
              onChange={() => {
                toggleMarker(cls)
                if (markerClasses[cls] && selected?.class === cls && selected?.kind === 'marker') {
                  setSelected(null)
                }
              }}
            />
            {cls === 'porte' ? 'Portes' : cls === 'fenetre' ? 'Fenêtres' : 'Poteaux'}
          </label>
        ))}
```

Replace the two `selected` info spans (lines 85-95) with:

```jsx
        {selected && selected.kind === 'marker' && (
          <span className="wall-info">
            {selected.class} — bloc {selected.block_name}
            {selected.anonymous ? ' (anonyme)' : ''}
          </span>
        )}
        {selected && selected.kind !== 'marker' && selected.kind !== 'door' && (
          <span className="wall-info">
            {selected.class} — L {selected.length_m.toFixed(2)} m, ép.{' '}
            {(selected.thickness_m * 100).toFixed(0)} cm
          </span>
        )}
```

Update the `<PlanViewer>` props (around line 97-104) to pass `markerClasses` and drop the now-unused `showDoors` reference by keeping it for backward-compat:

```jsx
      <PlanViewer
        page={page}
        showVoiles={showVoiles}
        showCloisons={showCloisons}
        showDoors={showDoors}
        markerClasses={markerClasses}
        selected={selected}
        onSelect={setSelected}
      />
```

Replace the footer (lines 105-109) with:

```jsx
      <footer>
        Voiles : {totals.voile.toFixed(1)} ml — Cloisons :{' '}
        {totals.cloison.toFixed(1)} ml — Portes : {markerCounts.porte} —
        Fenêtres : {markerCounts.fenetre} — Poteaux : {markerCounts.poteau}
      </footer>
```

Update the error message (lines 24-29) to reference the new command:

```jsx
      <p className="loading">
        Données introuvables. Générez-les avec : .venv/bin/python -m dwgpipe
        extract SRT_QI_LOTB_DCE_PLANS.dwg -o viewer/public/data
      </p>
```

- [ ] **Step 3: Verify the viewer builds**

Run: `cd viewer && npm run build`
Expected: build succeeds with no errors (Vite reports built assets).

- [ ] **Step 4: Commit**

```bash
git add viewer/src/App.jsx viewer/src/PlanViewer.jsx
git commit -m "feat(viewer): rendu des markers DWG (portes/fenetres/poteaux) + toggles"
```

---

## Task 10: Integration run on the real DWG + README + verdict template

**Files:**
- Modify: `readme.md`
- Create: `docs/superpowers/verdict-jalon-0.md`
- Possibly modify: `rules.json` (correct patterns from the audit)

This task runs the real pipeline. It is manual/exploratory — no automated test, but concrete steps and expected artifacts.

- [ ] **Step 1: Ensure ODA File Converter is installed**

Verify: `ls /Applications | grep -i "ODAFileConverter"` or the ezdxf odafc discovery.
If absent: download from https://www.opendesign.com/guestfiles/oda_file_converter (free, account required), install, and confirm `python -c "from ezdxf.addons import odafc; print(odafc.is_installed())"` prints `True`.
If it can't be installed: `brew install libredwg` as fallback.

- [ ] **Step 2: Run the inventory on the real file**

Run: `.venv/bin/python -m dwgpipe inventory SRT_QI_LOTB_DCE_PLANS.dwg -o output`
Expected: `output/inventory.md` and `output/inventory.json` created, no crash.
Read `output/inventory.md`: note the real **layer names** (walls), **block names** (portes/fenêtres/poteaux), `$INSUNITS` status, proxy count, and whether levels are separate layouts.

- [ ] **Step 3: Correct `rules.json` from the audit**

Edit `rules.json`: replace the placeholder patterns with the **actual** layer/block name patterns observed in `inventory.md`. Keep the structure identical.

- [ ] **Step 4: Run the extraction**

Run: `.venv/bin/python -m dwgpipe extract SRT_QI_LOTB_DCE_PLANS.dwg -o viewer/public/data --ruleset rules.json`
Expected: printed counts (voiles ml, cloisons ml, block counts) + `viewer/public/data/walls.json` + `model.png`.
If `$INSUNITS` was "assumed", verify the metré magnitude is sane; if not, re-run with `--unit-scale` (e.g. `0.001` if the model is in mm).
If the PNG render is illegible or very slow: re-run passing a reduced layer set via the `layers` argument (add a `--layers` CLI option if needed, mirroring `render_png`'s `layers` param).

- [ ] **Step 5: Visual check in the viewer**

Run: `cd viewer && npm run dev`, open http://localhost:5173.
Toggle Voiles / Cloisons / Portes / Fenêtres / Poteaux. Confirm visually that detected elements land on real walls/doors/etc. This is the milestone's acceptance signal (no numeric comparison to the PDF POC).

- [ ] **Step 6: Write the verdict table**

Create `docs/superpowers/verdict-jalon-0.md`:

```markdown
# Verdict jalon 0 — SRT_QI_LOTB_DCE_PLANS.dwg

Date : 2026-07-04
Fichier : SRT_QI_LOTB_DCE_PLANS.dwg (un seul bureau — verdict a re-valider au 1er DWG externe)

## Structure du fichier
- Unites : $INSUNITS=<...> (<resolved|assumed>), facteur <...> m/unite
- Niveaux : <layouts separes | zones dans le model space | inconnu>
- Proxies AEC : <n> (<decomposables ?>)

## Discriminant retenu par classe V1

| Classe   | Discriminant | Pattern retenu | Fiabilite | Notes |
|----------|--------------|----------------|-----------|-------|
| voile    | layer        | <...>          | <haute/moyenne/faible> | <...> |
| cloison  | layer        | <...>          | <...>     | <...> |
| porte    | block_name   | <...>          | <...>     | <...> |
| fenetre  | block_name   | <...>          | <...>     | <...> |
| poteau   | block_name/layer | <...>      | <...>     | <...> |

## Limites connues (pour le corpus multi-bureaux)
- <proxies non decomposables ? xrefs ? blocs anonymes ? zones ambigues ?>

## Entree pour les etages 2-3
- <ce qui devra etre appris/synthetise par l'etage 2>
- <ce qui reste fragile pour l'etage 3 (linéaires, surfaces)>
```

Fill every `<...>` from the real run.

- [ ] **Step 7: Update the README**

In `readme.md`, add a new section documenting the DWG pipeline (keep the existing PDF section as "POC historique"):

```markdown
## Pipeline DWG (jalon 0)

Prérequis : ODA File Converter installé (conversion DWG→DXF).
Vérifier : `python -c "from ezdxf.addons import odafc; print(odafc.is_installed())"`.

Audit d'un fichier :

    .venv/bin/python -m dwgpipe inventory SRT_QI_LOTB_DCE_PLANS.dwg -o output

Extraction test → viewer :

    .venv/bin/python -m dwgpipe extract SRT_QI_LOTB_DCE_PLANS.dwg \
        -o viewer/public/data --ruleset rules.json

Puis `cd viewer && npm run dev` : toggles Voiles / Cloisons / Portes /
Fenêtres / Poteaux. Le résultat est jugé **visuellement** (pas de comparaison
chiffrée avec le POC PDF).

Le ruleset (`rules.json`) mappe classe → discriminant (calque ou nom de bloc) ;
au jalon 0 il est écrit à la main (`source: "manual"`), embryon du ruleset
appris à l'étage 2. Verdict des discriminants : `docs/superpowers/verdict-jalon-0.md`.

Spec : `docs/superpowers/specs/2026-07-04-dwg-pipeline-milestone-0-design.md`
```

- [ ] **Step 8: Commit**

```bash
git add readme.md docs/superpowers/verdict-jalon-0.md rules.json
git commit -m "docs: run reel jalon 0 — verdict discriminants + README pipeline DWG"
```

---

## Self-Review (completed during planning)

**1. Spec coverage:**
- Conversion ODA + fallback LibreDWG + DXF pivot on disk → Task 3, Task 10 step 1.
- Units ($INSUNITS/$MEASUREMENT, --unit-scale) → Task 1, Task 8 (`--unit-scale`), Task 10 step 4.
- Inventory (layouts, calques, blocs, *U### anonymous, xrefs, proxies decomposability, headers) → Task 4.
- Ruleset v0 JSON (block_name/layer only, source:manual) → Task 2.
- blocks extractor (counts, position/rotation, anonymous fallback to layer) → Task 5.
- walls extractor (parallel pairing, voile/cloison threshold, raw — no skeleton) → Task 6.
- viewer export (PNG via drawing add-on, JSON schema, PNG-pixel transform) → Task 7.
- Viewer toggles (Fenêtres, Poteaux + Portes) → Task 9.
- Error handling (ODA absent, conversion fail, units assumed, PNG fallback) → Tasks 3, 8, 10.
- Exit criteria (inventory.md, visual plausibility, verdict table, known limits) → Task 10.

**2. Placeholder scan:** The `<...>` in Task 10's verdict template and `rules.json` patterns are **intentional runtime outputs** filled from the real audit — not plan placeholders. All code steps contain complete implementations.

**3. Type consistency:** `resolve_unit_scale`→(float,str); `Rule`/`Ruleset`/`rules_for`/`match_pattern`/`load_ruleset` used identically in Tasks 2, 5, 6; `extract_blocks`/`extract_walls` signatures `(msp, ruleset, unit_scale)` consistent; `ModelBox`/`model_to_pixel`/`build_page_json` consistent between Task 7 impl and Task 8 CLI; JSON keys (`walls`, `markers`, `centerline`, `class`, `block_name`, `x`, `y`) consistent between Task 7, Task 8, and viewer Task 9.

**Fixed inline:** Task 0 step 5 had a stray bad first import — the step explicitly instructs to replace it with the two-test version.
