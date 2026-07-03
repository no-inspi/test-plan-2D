# Détection de voiles PDF + viewer React — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Détecter les voiles (murs) d'un plan PDF vectoriel BTP, produire un JSON avec géométrie + dimensions en mètres, et les afficher en bleu dans un viewer React statique.

**Architecture:** Un package Python `detector/` (PyMuPDF + Shapely) extrait les formes remplies en gris 50 % (signature des murs dans ce plan), reconstruit ligne centrale/épaisseur via rectangle orienté minimal, fusionne les tronçons colinéaires, convertit en mètres (échelle 1:300) et écrit `walls.json` + un PNG par page. Un viewer React (Vite) superpose un SVG (traits bleus) sur le PNG, sans backend.

**Tech Stack:** Python 3.12+, PyMuPDF (fitz), Shapely, pytest — React 18, Vite 5.

**Spec:** `docs/superpowers/specs/2026-07-03-wall-detection-design.md`

**Plan de référence dans le repo :** `LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf` (8 pages, échelle 1:300, coordonnées PyMuPDF = origine en haut à gauche, y vers le bas — identique au rendu PNG, donc superposition directe).

**Rappels d'unités :** 1 pt PDF = 25,4/72 mm papier ; à l'échelle 1:300 → 1 pt ≈ 0,10583 m réel. La trame entre chambres est de 2,70 m ≈ 25,51 pt.

---

### Task 1 : Scaffolding Python

**Files:**
- Create: `requirements.txt`
- Create: `.gitignore`
- Create: `detector/__init__.py`
- Create: `tests/test_sanity.py`

- [ ] **Step 1 : Créer les fichiers de base**

`requirements.txt` :
```
pymupdf>=1.24
shapely>=2.0
pytest>=8.0
```

`.gitignore` :
```
.venv/
__pycache__/
*.pyc
output/
node_modules/
viewer/public/data/
viewer/dist/
```

`detector/__init__.py` : fichier vide.

`tests/test_sanity.py` :
```python
def test_imports():
    import fitz
    import shapely
    import detector  # noqa: F401
```

- [ ] **Step 2 : Créer le venv et installer**

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```
Attendu : installation sans erreur.

- [ ] **Step 3 : Lancer le test de sanité**

Run: `.venv/bin/python -m pytest tests/test_sanity.py -v`
Attendu : PASS (1 test).

- [ ] **Step 4 : Commit**

```bash
git add requirements.txt .gitignore detector/ tests/
git commit -m "chore: scaffolding python (pymupdf, shapely, pytest)"
```

---

### Task 2 : Calibration et classification (`calibrate.py`)

**Files:**
- Create: `detector/calibrate.py`
- Test: `tests/test_calibrate.py`

- [ ] **Step 1 : Écrire les tests qui échouent**

`tests/test_calibrate.py` :
```python
import pytest

from detector.calibrate import classify, pt_to_m


def test_pt_to_m_scale_300():
    # 1 pt = 25.4/72 mm papier ; x300 => 0.10583 m
    assert pt_to_m(1.0, scale=300) == pytest.approx(0.10583, abs=1e-4)


def test_pt_to_m_trame_270():
    # la trame de 2.70 m du plan fait 25.51 pt
    assert pt_to_m(25.51, scale=300) == pytest.approx(2.70, abs=0.01)


def test_pt_to_m_default_scale_is_300():
    assert pt_to_m(1.0) == pytest.approx(pt_to_m(1.0, scale=300))


def test_classify_voile_et_cloison():
    assert classify(0.18) == "voile"
    assert classify(0.07) == "cloison"
    assert classify(0.13) == "voile"  # seuil inclus
    assert classify(0.20, voile_min_thickness=0.25) == "cloison"
```

- [ ] **Step 2 : Vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_calibrate.py -v`
Attendu : FAIL — `ModuleNotFoundError: No module named 'detector.calibrate'`.

- [ ] **Step 3 : Implémenter**

`detector/calibrate.py` :
```python
"""Conversion points PDF -> metres et classification des murs."""

MM_PER_PT = 25.4 / 72


def pt_to_m(value_pt: float, scale: int = 300) -> float:
    """Convertit une longueur en points PDF vers des metres reels."""
    return value_pt * MM_PER_PT * scale / 1000


def classify(thickness_m: float, voile_min_thickness: float = 0.13) -> str:
    """Classe un mur selon son epaisseur reelle."""
    return "voile" if thickness_m >= voile_min_thickness else "cloison"
```

- [ ] **Step 4 : Vérifier le pass**

Run: `.venv/bin/python -m pytest tests/test_calibrate.py -v`
Attendu : PASS (4 tests).

- [ ] **Step 5 : Commit**

```bash
git add detector/calibrate.py tests/test_calibrate.py
git commit -m "feat: conversion pt->m et classification voile/cloison"
```

---

### Task 3 : Géométrie — pièce de mur depuis un nuage de points (`geometry.py`)

Chaque tracé PDF rempli devient une `WallPiece` : rectangle orienté minimal → l'axe long est la ligne centrale, la petite dimension l'épaisseur. Gère les murs inclinés.

**Files:**
- Create: `detector/geometry.py`
- Test: `tests/test_geometry.py`

- [ ] **Step 1 : Écrire les tests qui échouent**

`tests/test_geometry.py` :
```python
import math

import pytest

from detector.geometry import WallPiece, piece_from_points


def test_rect_axe_x():
    piece = piece_from_points([(0, 0), (10, 0), (10, 1), (0, 1)])
    assert isinstance(piece, WallPiece)
    assert piece.length_pt == pytest.approx(10.0)
    assert piece.thickness_pt == pytest.approx(1.0)
    ends = sorted(piece.centerline)
    assert ends[0] == pytest.approx((0, 0.5))
    assert ends[1] == pytest.approx((10, 0.5))


def test_rect_incline_30_degres():
    # rectangle 10 x 1 tourne de 30 degres autour de l'origine
    a = math.radians(30)
    base = [(0, 0), (10, 0), (10, 1), (0, 1)]
    pts = [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))
           for x, y in base]
    piece = piece_from_points(pts)
    assert piece.length_pt == pytest.approx(10.0, abs=1e-6)
    assert piece.thickness_pt == pytest.approx(1.0, abs=1e-6)


def test_degenere_retourne_none():
    assert piece_from_points([(0, 0), (10, 0)]) is None          # 2 points
    assert piece_from_points([(0, 0), (5, 0), (10, 0)]) is None  # colineaires
```

- [ ] **Step 2 : Vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_geometry.py -v`
Attendu : FAIL — module inexistant.

- [ ] **Step 3 : Implémenter**

`detector/geometry.py` :
```python
"""Geometrie des murs : rectangle oriente minimal, ligne centrale, fusion."""

import math
from dataclasses import dataclass

from shapely.geometry import MultiPoint, Polygon


@dataclass
class WallPiece:
    centerline: tuple      # ((x1, y1), (x2, y2)) en points PDF
    thickness_pt: float
    length_pt: float
    polygon: list          # contour [(x, y), ...] en points PDF


def _midpoint(p, q):
    return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)


def piece_from_points(points):
    """Construit une WallPiece depuis les points d'un trace rempli.

    Retourne None pour les formes degenerees (aire quasi nulle).
    """
    if len(points) < 3:
        return None
    poly = Polygon(points)
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.is_empty:
        poly = MultiPoint(points).convex_hull
    if poly.geom_type == "MultiPolygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    if poly.geom_type != "Polygon" or poly.area < 1e-9:
        return None
    rect = poly.minimum_rotated_rectangle
    if rect.geom_type != "Polygon":
        return None
    c = list(rect.exterior.coords)[:4]
    d01 = math.dist(c[0], c[1])
    d12 = math.dist(c[1], c[2])
    if d01 >= d12:
        p1, p2 = _midpoint(c[3], c[0]), _midpoint(c[1], c[2])
        length, thickness = d01, d12
    else:
        p1, p2 = _midpoint(c[0], c[1]), _midpoint(c[2], c[3])
        length, thickness = d12, d01
    if thickness <= 0:
        return None
    return WallPiece(
        centerline=(p1, p2),
        thickness_pt=thickness,
        length_pt=length,
        polygon=[(round(x, 2), round(y, 2)) for x, y in poly.exterior.coords],
    )
```

- [ ] **Step 4 : Vérifier le pass**

Run: `.venv/bin/python -m pytest tests/test_geometry.py -v`
Attendu : PASS (3 tests).

- [ ] **Step 5 : Commit**

```bash
git add detector/geometry.py tests/test_geometry.py
git commit -m "feat: WallPiece depuis rectangle oriente minimal"
```

---

### Task 4 : Géométrie — fusion des tronçons colinéaires

Dans le PDF un même mur est souvent découpé en plusieurs tronçons. On fusionne deux pièces si : même direction (±2°), épaisseurs proches (±25 %), alignées latéralement (écart < 0,75 × épaisseur max) et contiguës le long de l'axe (trou ≤ 2 pt ≈ 21 cm).

**Files:**
- Modify: `detector/geometry.py` (ajout en fin de fichier)
- Test: `tests/test_geometry.py` (ajout)

- [ ] **Step 1 : Écrire les tests qui échouent**

Ajouter à `tests/test_geometry.py` :
```python
from detector.geometry import merge_pieces


def _seg(x1, x2, y=0.0, t=1.0):
    """Petit mur horizontal de x1 a x2, epaisseur t, centre en y."""
    return piece_from_points(
        [(x1, y - t / 2), (x2, y - t / 2), (x2, y + t / 2), (x1, y + t / 2)]
    )


def test_fusion_colineaires_avec_petit_trou():
    merged = merge_pieces([_seg(0, 5), _seg(5.5, 10)])
    assert len(merged) == 1
    assert merged[0].length_pt == pytest.approx(10.0, abs=0.1)
    assert merged[0].thickness_pt == pytest.approx(1.0, abs=0.05)


def test_pas_de_fusion_grand_trou():
    merged = merge_pieces([_seg(0, 5), _seg(10, 15)])  # trou de 5 pt > 2 pt
    assert len(merged) == 2


def test_pas_de_fusion_perpendiculaires():
    horizontal = _seg(0, 5)
    vertical = piece_from_points([(2, 0), (3, 0), (3, 5), (2, 5)])
    assert len(merge_pieces([horizontal, vertical])) == 2


def test_pas_de_fusion_paralleles_decales():
    # deux murs paralleles distants de 5 pt : ce sont deux murs distincts
    assert len(merge_pieces([_seg(0, 5, y=0), _seg(0, 5, y=5)])) == 2


def test_fusion_en_chaine():
    merged = merge_pieces([_seg(0, 3), _seg(3.2, 6), _seg(6.2, 9)])
    assert len(merged) == 1
    assert merged[0].length_pt == pytest.approx(9.0, abs=0.1)
```

- [ ] **Step 2 : Vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_geometry.py -v`
Attendu : FAIL — `ImportError: cannot import name 'merge_pieces'`.

- [ ] **Step 3 : Implémenter**

Ajouter à la fin de `detector/geometry.py` :
```python
def _angle_deg(centerline):
    (x1, y1), (x2, y2) = centerline
    return math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0


def _angle_diff(a, b):
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def _axis(piece):
    """Origine + vecteur unitaire de l'axe de la piece."""
    (x1, y1), (x2, y2) = piece.centerline
    length = math.dist((x1, y1), (x2, y2))
    return (x1, y1), ((x2 - x1) / length, (y2 - y1) / length)


def _project(pt, origin, u):
    return (pt[0] - origin[0]) * u[0] + (pt[1] - origin[1]) * u[1]


def _perp_dist(pt, origin, u):
    return abs(-(pt[0] - origin[0]) * u[1] + (pt[1] - origin[1]) * u[0])


def _can_merge(a, b, angle_tol=2.0, gap_tol=2.0, thickness_ratio_tol=0.25):
    if _angle_diff(_angle_deg(a.centerline), _angle_deg(b.centerline)) > angle_tol:
        return False
    t_max = max(a.thickness_pt, b.thickness_pt)
    if abs(a.thickness_pt - b.thickness_pt) / t_max > thickness_ratio_tol:
        return False
    origin, u = _axis(a)
    if any(_perp_dist(pt, origin, u) > 0.75 * t_max for pt in b.centerline):
        return False
    b_proj = sorted(_project(pt, origin, u) for pt in b.centerline)
    gap = max(b_proj[0] - a.length_pt, -b_proj[1])
    return gap <= gap_tol


def _merge_two(a, b):
    base = a if a.length_pt >= b.length_pt else b
    origin, u = _axis(base)
    ts = [_project(pt, origin, u) for pt in (*a.centerline, *b.centerline)]
    t_min, t_max = min(ts), max(ts)
    p1 = (origin[0] + u[0] * t_min, origin[1] + u[1] * t_min)
    p2 = (origin[0] + u[0] * t_max, origin[1] + u[1] * t_max)
    total = a.length_pt + b.length_pt
    thickness = (a.thickness_pt * a.length_pt + b.thickness_pt * b.length_pt) / total
    hull = MultiPoint(a.polygon + b.polygon).convex_hull
    outline = (
        [(round(x, 2), round(y, 2)) for x, y in hull.exterior.coords]
        if hull.geom_type == "Polygon"
        else list(a.polygon)
    )
    return WallPiece(
        centerline=(p1, p2),
        thickness_pt=thickness,
        length_pt=math.dist(p1, p2),
        polygon=outline,
    )


def merge_pieces(pieces, **kwargs):
    """Fusionne iterativement les troncons colineaires contigus."""
    pieces = list(pieces)
    changed = True
    while changed:
        changed = False
        result = []
        while pieces:
            current = pieces.pop()
            i = 0
            while i < len(pieces):
                other = pieces[i]
                if _can_merge(current, other, **kwargs) or _can_merge(
                    other, current, **kwargs
                ):
                    current = _merge_two(current, other)
                    pieces.pop(i)
                    changed = True
                else:
                    i += 1
            result.append(current)
        pieces = result
    return pieces
```

- [ ] **Step 4 : Vérifier le pass**

Run: `.venv/bin/python -m pytest tests/test_geometry.py -v`
Attendu : PASS (8 tests).

- [ ] **Step 5 : Commit**

```bash
git add detector/geometry.py tests/test_geometry.py
git commit -m "feat: fusion des troncons de murs colineaires"
```

---

### Task 5 : Extraction des tracés gris du PDF (`extract.py`)

**Files:**
- Create: `detector/extract.py`
- Test: `tests/test_extract.py`

- [ ] **Step 1 : Écrire les tests qui échouent**

`tests/test_extract.py` :
```python
import fitz
import pytest

from detector.extract import extract_gray_paths, is_wall_fill


def test_is_wall_fill():
    assert is_wall_fill((0.5, 0.5, 0.5))
    assert is_wall_fill((0.55, 0.55, 0.55))   # tolerance
    assert not is_wall_fill((0.75, 0.75, 0.75))  # gris clair = autre chose
    assert not is_wall_fill((1.0, 0.0, 0.0))
    assert not is_wall_fill(None)


def test_extrait_seulement_les_remplissages_gris():
    doc = fitz.open()
    page = doc.new_page(width=200, height=200)
    shape = page.new_shape()
    shape.draw_rect(fitz.Rect(10, 10, 60, 14))   # mur gris
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    shape.draw_rect(fitz.Rect(10, 50, 60, 54))   # aplat rouge (zone)
    shape.finish(fill=(1, 0, 0), color=None)
    shape.draw_line(fitz.Point(0, 0), fitz.Point(100, 100))  # trait sans fill
    shape.finish(color=(0, 0, 0))
    shape.commit()

    paths = extract_gray_paths(page)
    assert len(paths) == 1
    xs = [p[0] for p in paths[0]]
    ys = [p[1] for p in paths[0]]
    assert min(xs) == pytest.approx(10) and max(xs) == pytest.approx(60)
    assert min(ys) == pytest.approx(10) and max(ys) == pytest.approx(14)
```

- [ ] **Step 2 : Vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_extract.py -v`
Attendu : FAIL — module inexistant.

- [ ] **Step 3 : Implémenter**

`detector/extract.py` :
```python
"""Extraction des traces vectoriels de murs (remplissage gris 50 %)."""

WALL_GRAY = 0.5


def is_wall_fill(fill, tol=0.06):
    """Vrai si la couleur de remplissage est le gris 50 % des murs."""
    if fill is None:
        return False
    return all(abs(channel - WALL_GRAY) <= tol for channel in fill)


def _path_points(drawing):
    """Aplatit les items d'un trace PyMuPDF en une liste de points (x, y)."""
    points = []
    for item in drawing["items"]:
        kind = item[0]
        if kind == "re":  # rectangle
            r = item[1]
            points += [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
        elif kind == "l":  # ligne
            points += [tuple(item[1]), tuple(item[2])]
        elif kind == "c":  # bezier : les 4 points de controle suffisent ici
            points += [tuple(item[i]) for i in (1, 2, 3, 4)]
        elif kind == "qu":  # quadrilatere
            q = item[1]
            points += [tuple(q.ul), tuple(q.ur), tuple(q.lr), tuple(q.ll)]
    return points


def extract_gray_paths(page, tol=0.06):
    """Liste de nuages de points, un par trace rempli en gris mur."""
    return [
        _path_points(d)
        for d in page.get_drawings()
        if is_wall_fill(d.get("fill"), tol)
    ]
```

- [ ] **Step 4 : Vérifier le pass**

Run: `.venv/bin/python -m pytest tests/test_extract.py -v`
Attendu : PASS (2 tests).

- [ ] **Step 5 : Commit**

```bash
git add detector/extract.py tests/test_extract.py
git commit -m "feat: extraction des traces gris (murs) du PDF"
```

---

### Task 6 : Pipeline de détection par page (`pipeline.py`)

Enchaîne extraction → pièces → filtre épaisseur → fusion → filtre longueur → dicts JSON. Ajoute le label de niveau (best-effort depuis le cartouche).

**Files:**
- Create: `detector/pipeline.py`
- Test: `tests/test_pipeline.py`

- [ ] **Step 1 : Écrire les tests qui échouent**

`tests/test_pipeline.py` :
```python
from pathlib import Path

import fitz
import pytest

from detector.calibrate import pt_to_m
from detector.pipeline import detect_page, page_label

PDF = Path(__file__).resolve().parents[1] / "LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf"


def _page_avec_murs():
    doc = fitz.open()
    page = doc.new_page(width=400, height=300)
    shape = page.new_shape()
    # voile de 8 m (75.6 pt) x 20 cm (1.89 pt), coupe en deux troncons
    shape.draw_rect(fitz.Rect(50, 100, 88, 101.89))
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    shape.draw_rect(fitz.Rect(88.5, 100, 125.6, 101.89))
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    # cloison de 2 m (18.9 pt) x 7 cm (0.66 pt)
    shape.draw_rect(fitz.Rect(50, 150, 68.9, 150.66))
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    # fragment minuscule (10 cm de long) : doit etre filtre
    shape.draw_rect(fitz.Rect(200, 200, 200.95, 200.5))
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    shape.commit()
    return page


def test_detect_page_synthetique():
    walls = detect_page(_page_avec_murs())
    assert len(walls) == 2  # les 2 troncons fusionnes + la cloison ; fragment filtre

    voiles = [w for w in walls if w["class"] == "voile"]
    cloisons = [w for w in walls if w["class"] == "cloison"]
    assert len(voiles) == 1 and len(cloisons) == 1

    voile = voiles[0]
    assert voile["length_m"] == pytest.approx(8.0, abs=0.1)
    assert voile["thickness_m"] == pytest.approx(0.20, abs=0.02)
    assert set(voile) == {
        "id", "class", "centerline", "thickness_m", "length_m", "polygon",
    }
    assert len(voile["centerline"]) == 2 and len(voile["centerline"][0]) == 2


@pytest.mark.skipif(not PDF.exists(), reason="plan d'exemple absent")
def test_plan_reel_page_r1():
    doc = fitz.open(PDF)
    walls = detect_page(doc[3])  # page R+1
    voiles = [w for w in walls if w["class"] == "voile"]
    assert len(voiles) > 30

    # Les refends verticaux longs doivent suivre la trame de 2.70 m.
    verticaux = [
        w for w in voiles
        if abs(w["centerline"][0][0] - w["centerline"][1][0]) < 1.0
        and w["length_m"] > 5
    ]
    xs = sorted(
        (w["centerline"][0][0] + w["centerline"][1][0]) / 2 for w in verticaux
    )
    entraxes = [pt_to_m(b - a) for a, b in zip(xs, xs[1:]) if b - a > 5]
    dans_la_trame = [e for e in entraxes if abs(e - 2.70) < 0.10]
    # NOTE si cette assertion echoue : imprimer `entraxes` et ajuster le seuil,
    # l'objectif est de verifier la calibration (valeurs proches de 2.70).
    assert len(dans_la_trame) >= 10


@pytest.mark.skipif(not PDF.exists(), reason="plan d'exemple absent")
def test_page_label_reel():
    doc = fitz.open(PDF)
    assert page_label(doc[3]) == "R+1"
```

- [ ] **Step 2 : Vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_pipeline.py -v`
Attendu : FAIL — module inexistant.

- [ ] **Step 3 : Implémenter**

`detector/pipeline.py` :
```python
"""Pipeline de detection des murs pour une page de PDF."""

import re

from .calibrate import classify, pt_to_m
from .extract import extract_gray_paths
from .geometry import merge_pieces, piece_from_points

LEVEL_RE = re.compile(r"\b(R\+\d+|R-\d+|RDC|TN)\b")


def page_label(page):
    """Niveau lu dans le cartouche (best-effort), sinon numero de page."""
    matches = LEVEL_RE.findall(page.get_text())
    return matches[-1] if matches else f"Page {page.number + 1}"


def detect_page(
    page,
    scale=300,
    voile_min_thickness=0.13,
    min_length_m=0.30,
    max_thickness_m=0.60,
):
    """Detecte les murs d'une page ; retourne des dicts prets pour le JSON."""
    pieces = (piece_from_points(pts) for pts in extract_gray_paths(page))
    pieces = [p for p in pieces if p is not None]
    pieces = [
        p for p in pieces if pt_to_m(p.thickness_pt, scale) <= max_thickness_m
    ]
    merged = merge_pieces(pieces)

    walls = []
    for index, piece in enumerate(sorted(merged, key=lambda p: -p.length_pt)):
        length_m = pt_to_m(piece.length_pt, scale)
        if length_m < min_length_m:
            continue
        thickness_m = pt_to_m(piece.thickness_pt, scale)
        walls.append(
            {
                "id": f"p{page.number}-w{index}",
                "class": classify(thickness_m, voile_min_thickness),
                "centerline": [
                    [round(x, 2), round(y, 2)] for x, y in piece.centerline
                ],
                "thickness_m": round(thickness_m, 3),
                "length_m": round(length_m, 2),
                "polygon": [[round(x, 2), round(y, 2)] for x, y in piece.polygon],
            }
        )
    return walls
```

- [ ] **Step 4 : Vérifier le pass**

Run: `.venv/bin/python -m pytest tests/test_pipeline.py -v`
Attendu : PASS (3 tests + skip éventuel si PDF absent). Le test réel prend quelques secondes (fusion O(n²) sur ~900 pièces).

Si `test_plan_reel_page_r1` échoue : imprimer `entraxes` et `len(voiles)` réels, vérifier visuellement avec le viewer (Task 9) avant d'ajuster les tolérances — ne pas affaiblir le test aveuglément.

- [ ] **Step 5 : Commit**

```bash
git add detector/pipeline.py tests/test_pipeline.py
git commit -m "feat: pipeline de detection par page + label de niveau"
```

---

### Task 7 : CLI (`cli.py`, `__main__.py`)

**Files:**
- Create: `detector/cli.py`
- Create: `detector/__main__.py`

- [ ] **Step 1 : Implémenter le CLI**

`detector/cli.py` :
```python
"""CLI : python -m detector plan.pdf -o output/"""

import argparse
import json
from pathlib import Path

import fitz

from .pipeline import detect_page, page_label


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="detector",
        description="Detection de voiles sur un plan PDF vectoriel",
    )
    parser.add_argument("pdf", type=Path, help="chemin du plan PDF")
    parser.add_argument("-o", "--output", type=Path, default=Path("output"))
    parser.add_argument("--scale", type=int, default=300,
                        help="echelle du plan (300 pour 1:300)")
    parser.add_argument("--voile-min", type=float, default=0.13,
                        help="epaisseur mini d'un voile en m")
    parser.add_argument("--zoom", type=float, default=2.0,
                        help="resolution des PNG de fond")
    args = parser.parse_args(argv)

    args.output.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(args.pdf)
    pages = []
    for page in doc:
        image_name = f"page_{page.number}.png"
        pixmap = page.get_pixmap(matrix=fitz.Matrix(args.zoom, args.zoom))
        pixmap.save(args.output / image_name)

        walls = detect_page(
            page, scale=args.scale, voile_min_thickness=args.voile_min
        )
        voiles = [w for w in walls if w["class"] == "voile"]
        cloisons = [w for w in walls if w["class"] == "cloison"]
        label = page_label(page)
        print(
            f"page {page.number} [{label}] : "
            f"{len(voiles)} voiles ({sum(w['length_m'] for w in voiles):.1f} ml), "
            f"{len(cloisons)} cloisons "
            f"({sum(w['length_m'] for w in cloisons):.1f} ml)"
        )
        pages.append(
            {
                "num": page.number,
                "label": label,
                "width_pt": round(page.rect.width, 2),
                "height_pt": round(page.rect.height, 2),
                "image": image_name,
                "walls": walls,
            }
        )

    data = {"source": args.pdf.name, "scale": args.scale, "pages": pages}
    out_file = args.output / "walls.json"
    out_file.write_text(json.dumps(data, ensure_ascii=False))
    print(f"-> {out_file}")
```

`detector/__main__.py` :
```python
from .cli import main

main()
```

- [ ] **Step 2 : Lancer sur le plan réel**

Run:
```bash
.venv/bin/python -m detector LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf -o output
```
Attendu : une ligne par page (8 pages) avec des comptes plausibles (dizaines de voiles par page d'étage), `output/walls.json` et `output/page_*.png` créés. Noter les totaux ml affichés.

- [ ] **Step 3 : Vérifier que toute la suite passe encore**

Run: `.venv/bin/python -m pytest -v`
Attendu : PASS partout.

- [ ] **Step 4 : Commit**

```bash
git add detector/cli.py detector/__main__.py
git commit -m "feat: CLI detector (walls.json + PNG par page)"
```

---

### Task 8 : Scaffolding du viewer React (Vite)

Fichiers créés à la main (pas de `npm create vite`, interactif).

**Files:**
- Create: `viewer/package.json`
- Create: `viewer/vite.config.js`
- Create: `viewer/index.html`
- Create: `viewer/src/main.jsx`
- Create: `viewer/src/App.jsx` (placeholder minimal)
- Create: `viewer/src/styles.css` (vide pour l'instant)

- [ ] **Step 1 : Créer les fichiers**

`viewer/package.json` :
```json
{
  "name": "plan-viewer",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "^4.3.4",
    "vite": "^5.4.11"
  }
}
```

`viewer/vite.config.js` :
```js
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({ plugins: [react()] })
```

`viewer/index.html` :
```html
<!doctype html>
<html lang="fr">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Viewer plan — voiles</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.jsx"></script>
  </body>
</html>
```

`viewer/src/main.jsx` :
```jsx
import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './styles.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
)
```

`viewer/src/App.jsx` (placeholder, remplacé en Task 9) :
```jsx
export default function App() {
  return <p>Viewer en construction</p>
}
```

`viewer/src/styles.css` : fichier vide.

- [ ] **Step 2 : Installer et vérifier que le dev server démarre**

```bash
cd viewer && npm install
npm run dev -- --port 5173 &
sleep 3 && curl -s http://localhost:5173 | grep -q root && echo OK
kill %1
```
Attendu : `OK`.

- [ ] **Step 3 : Commit**

```bash
git add viewer/
git commit -m "chore: scaffolding viewer React (Vite)"
```

---

### Task 9 : Viewer — affichage du plan et des voiles

**Files:**
- Modify: `viewer/src/App.jsx` (remplacement complet)
- Create: `viewer/src/PlanViewer.jsx`
- Modify: `viewer/src/styles.css` (remplacement complet)

- [ ] **Step 1 : Générer les données pour le viewer**

```bash
.venv/bin/python -m detector LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf -o viewer/public/data
```
Attendu : `viewer/public/data/walls.json` + 8 PNG. (Dossier gitignoré : données régénérables.)

- [ ] **Step 2 : Écrire App.jsx**

`viewer/src/App.jsx` :
```jsx
import { useEffect, useState } from 'react'
import PlanViewer from './PlanViewer'

export default function App() {
  const [data, setData] = useState(null)
  const [pageIdx, setPageIdx] = useState(0)
  const [showVoiles, setShowVoiles] = useState(true)
  const [showCloisons, setShowCloisons] = useState(false)
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    fetch('/data/walls.json')
      .then(r => r.json())
      .then(setData)
  }, [])

  if (!data) return <p className="loading">Chargement…</p>

  const page = data.pages[pageIdx]
  const totals = { voile: 0, cloison: 0 }
  for (const w of page.walls) totals[w.class] += w.length_m

  return (
    <div className="app">
      <header>
        <h1>{data.source}</h1>
        <select
          value={pageIdx}
          onChange={e => {
            setPageIdx(Number(e.target.value))
            setSelected(null)
          }}
        >
          {data.pages.map((p, i) => (
            <option key={p.num} value={i}>{p.label}</option>
          ))}
        </select>
        <label>
          <input
            type="checkbox"
            checked={showVoiles}
            onChange={e => setShowVoiles(e.target.checked)}
          />
          Voiles
        </label>
        <label>
          <input
            type="checkbox"
            checked={showCloisons}
            onChange={e => setShowCloisons(e.target.checked)}
          />
          Cloisons
        </label>
        {selected && (
          <span className="wall-info">
            {selected.class} — L {selected.length_m.toFixed(2)} m, ép.{' '}
            {(selected.thickness_m * 100).toFixed(0)} cm
          </span>
        )}
      </header>
      <PlanViewer
        page={page}
        showVoiles={showVoiles}
        showCloisons={showCloisons}
        selected={selected}
        onSelect={setSelected}
      />
      <footer>
        Voiles : {totals.voile.toFixed(1)} ml — Cloisons :{' '}
        {totals.cloison.toFixed(1)} ml (échelle 1:{data.scale})
      </footer>
    </div>
  )
}
```

- [ ] **Step 3 : Écrire PlanViewer.jsx (zoom molette + pan à la souris)**

`viewer/src/PlanViewer.jsx` :
```jsx
import { useEffect, useRef, useState } from 'react'

export default function PlanViewer({ page, showVoiles, showCloisons, selected, onSelect }) {
  const containerRef = useRef(null)
  const drag = useRef(null)
  const [view, setView] = useState({ x: 0, y: 0, k: 1 })

  useEffect(() => {
    setView({ x: 0, y: 0, k: 1 })
  }, [page.num])

  // wheel non-passif pour pouvoir preventDefault (zoom sans scroller la page)
  useEffect(() => {
    const el = containerRef.current
    const onWheel = e => {
      e.preventDefault()
      const rect = el.getBoundingClientRect()
      const mx = e.clientX - rect.left
      const my = e.clientY - rect.top
      setView(v => {
        const k = Math.min(20, Math.max(0.4, v.k * (e.deltaY < 0 ? 1.2 : 1 / 1.2)))
        const f = k / v.k
        return { k, x: mx - (mx - v.x) * f, y: my - (my - v.y) * f }
      })
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  const walls = page.walls.filter(
    w =>
      (w.class === 'voile' && showVoiles) ||
      (w.class === 'cloison' && showCloisons)
  )

  return (
    <div
      ref={containerRef}
      className="viewer"
      onPointerDown={e => {
        drag.current = { x: e.clientX, y: e.clientY }
        e.currentTarget.setPointerCapture(e.pointerId)
      }}
      onPointerMove={e => {
        if (!drag.current) return
        const dx = e.clientX - drag.current.x
        const dy = e.clientY - drag.current.y
        drag.current = { x: e.clientX, y: e.clientY }
        setView(v => ({ ...v, x: v.x + dx, y: v.y + dy }))
      }}
      onPointerUp={() => {
        drag.current = null
      }}
    >
      <div
        className="canvas"
        style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.k})` }}
      >
        <img
          src={`/data/${page.image}`}
          width={page.width_pt}
          height={page.height_pt}
          draggable={false}
          alt={`Plan ${page.label}`}
        />
        <svg
          viewBox={`0 0 ${page.width_pt} ${page.height_pt}`}
          width={page.width_pt}
          height={page.height_pt}
        >
          {walls.map(w => (
            <line
              key={w.id}
              x1={w.centerline[0][0]}
              y1={w.centerline[0][1]}
              x2={w.centerline[1][0]}
              y2={w.centerline[1][1]}
              stroke={
                selected?.id === w.id
                  ? '#f97316'
                  : w.class === 'voile'
                    ? '#1d4ed8'
                    : '#7dd3fc'
              }
              strokeWidth={(w.class === 'voile' ? 3 : 2) / view.k}
              strokeLinecap="butt"
              style={{ cursor: 'pointer' }}
              onClick={e => {
                e.stopPropagation()
                onSelect(w)
              }}
            />
          ))}
        </svg>
      </div>
    </div>
  )
}
```

- [ ] **Step 4 : Écrire styles.css**

`viewer/src/styles.css` :
```css
* { margin: 0; box-sizing: border-box; }
body { font-family: system-ui, sans-serif; font-size: 14px; }

.app { display: flex; flex-direction: column; height: 100vh; }

header, footer {
  display: flex;
  gap: 16px;
  align-items: center;
  padding: 8px 12px;
  background: #f1f5f9;
  flex-wrap: wrap;
}
header h1 { font-size: 14px; margin-right: auto; font-weight: 600; }
label { display: flex; align-items: center; gap: 4px; cursor: pointer; }

.viewer {
  flex: 1;
  overflow: hidden;
  position: relative;
  background: #e2e8f0;
  touch-action: none;
  cursor: grab;
}
.viewer:active { cursor: grabbing; }

.canvas { position: absolute; transform-origin: 0 0; }
.canvas img { display: block; user-select: none; background: white; }
.canvas svg { position: absolute; inset: 0; }

footer { font-weight: 600; }
.wall-info { color: #1d4ed8; font-weight: 600; }
.loading { padding: 24px; }
```

- [ ] **Step 5 : Vérification visuelle**

```bash
cd viewer && npm run dev -- --port 5173
```
Ouvrir http://localhost:5173 (via navigateur ou outil de screenshot) et vérifier :
1. Le plan s'affiche, les traits bleus se superposent **exactement** aux murs gris du plan (zoomer pour contrôler l'alignement).
2. Le sélecteur de page change de niveau.
3. La case « Cloisons » ajoute les traits bleu clair.
4. Un clic sur un trait affiche longueur/épaisseur dans le header.
5. Le footer affiche les métrés totaux.

Si les traits sont décalés, vérifier que l'origine des coordonnées est bien en haut à gauche (elles le sont avec `page.get_drawings()` de PyMuPDF — ne pas inverser Y).

- [ ] **Step 6 : Commit**

```bash
git add viewer/src/
git commit -m "feat: viewer React - plan + voiles en bleu, metres, zoom/pan"
```

---

### Task 10 : README et finalisation

**Files:**
- Modify: `readme.md` (remplacement complet — le fichier est vide)

- [ ] **Step 1 : Écrire le README**

`readme.md` :
```markdown
# Détection de voiles sur plan 2D (BTP)

Détecte les voiles (murs) d'un plan PDF **vectoriel** et les affiche dans un
viewer React avec métrés en mètres réels.

## Détection (Python)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m detector LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf -o viewer/public/data
```

Options : `--scale 300` (échelle du plan), `--voile-min 0.13` (épaisseur mini
d'un voile en m, en dessous = cloison), `--zoom 2` (résolution des PNG).

Sortie : `walls.json` (géométrie + longueurs/épaisseurs en m) et un PNG par page.

## Viewer (React)

```bash
cd viewer
npm install
npm run dev
```

Puis http://localhost:5173 — sélecteur de niveau, voiles en bleu (cloisons en
bleu clair optionnelles), clic sur un voile pour ses dimensions, métré total en
pied de page. Zoom à la molette, déplacement à la souris.

## Comment ça marche

Le PDF étant vectoriel, les murs y sont des formes remplies en gris 50 %.
On les extrait avec PyMuPDF, chaque forme devient un rectangle orienté minimal
(axe long = ligne centrale, petit côté = épaisseur), les tronçons colinéaires
sont fusionnés, puis tout est converti en mètres via l'échelle du cartouche.

Tests : `.venv/bin/python -m pytest`

Spec : `docs/superpowers/specs/2026-07-03-wall-detection-design.md`
```

- [ ] **Step 2 : Suite de tests complète une dernière fois**

Run: `.venv/bin/python -m pytest -v`
Attendu : tout PASS.

- [ ] **Step 3 : Commit**

```bash
git add readme.md
git commit -m "docs: README (usage detection + viewer)"
```
