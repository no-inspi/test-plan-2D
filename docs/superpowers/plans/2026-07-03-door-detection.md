# Détection des portes — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Détecter les portes (arc de battement) d'un plan PDF vectoriel, produire leur position + largeur de passage en mètres, et les afficher en vert dans le viewer React à côté des voiles.

**Architecture:** Un nouveau module `detector/doors.py` découpe chaque tracé PDF en **sous-chemins connexes** (les arcs sont enfouis dans de gros chemins composés), ajuste un cercle par sous-chemin, et retient ceux au profil de porte (rayon 0,35–1,3 m, amplitude 60–140°) dont le gond est proche d'un voile déjà détecté, puis déduplique. Le CLI appelle `detect_doors` en plus de `detect_page` (voiles, inchangé) et écrit une clé `doors` par page. Le viewer ajoute une case « Portes » traçant arc + ouverture en vert.

**Tech Stack:** Python 3.12+, PyMuPDF, NumPy (nouveau), Shapely, pytest — React 18 + Vite 5.

**Spec:** `docs/superpowers/specs/2026-07-03-door-detection-design.md`

**Faits calibrés en vérification (page R+1, index 3, échelle 1:300) :**
- Le PDF ne contient **aucune** courbe de Bézier : tout est en segments `l`.
- `get_drawings()` regroupe par état graphique → un tracé peut avoir >1000 segments. **Découper en sous-chemins connexes est indispensable.**
- Arcs de porte en styles mixtes (fill gris clair/gris ou trait noir) → filtrer sur la **géométrie**, pas la couleur.
- Prototype complet → ~21 gonds distincts sur R+1, gonds situés le long des couloirs (peu de faux positifs). `pt_to_m(1, 300) ≈ 0.10583`.

---

### Task 1 : Dépendance NumPy

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1 : Ajouter numpy**

Ajouter à `requirements.txt` (après `shapely>=2.0`) :
```
numpy>=1.26
```

- [ ] **Step 2 : Installer**

Run: `.venv/bin/pip install -r requirements.txt`
Attendu : numpy installé sans erreur.

- [ ] **Step 3 : Vérifier l'import**

Run: `.venv/bin/python -c "import numpy; print(numpy.__version__)"`
Attendu : une version ≥ 1.26 affichée.

- [ ] **Step 4 : Commit**

```bash
git add requirements.txt
git commit -m "chore: ajoute numpy pour l'ajustement de cercle"
```

---

### Task 2 : Extraction des sous-chemins connexes (`doors.py`)

**Files:**
- Create: `detector/doors.py`
- Test: `tests/test_doors.py`

- [ ] **Step 1 : Écrire les tests qui échouent**

`tests/test_doors.py` :
```python
import fitz

from detector.doors import iter_subpaths


def test_decoupe_deux_souschemins():
    # un tracé qui saute (deux polylignes disjointes) doit donner 2 sous-chemins
    doc = fitz.open()
    page = doc.new_page(width=200, height=200)
    shape = page.new_shape()
    shape.draw_polyline([(10, 10), (20, 10), (20, 20), (10, 20)])
    shape.draw_polyline([(50, 50), (60, 50), (60, 60), (50, 60)])
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()

    subs = list(iter_subpaths(page))
    assert len(subs) == 2
    assert all(len(s) >= 4 for s in subs)
    xs = [p[0] for p in subs[0]]
    assert min(xs) == 10 and max(xs) == 20


def test_ignore_souschemins_trop_courts():
    doc = fitz.open()
    page = doc.new_page(width=100, height=100)
    shape = page.new_shape()
    shape.draw_line((0, 0), (10, 10))  # 2 points seulement
    shape.finish(color=(0, 0, 0))
    shape.commit()
    assert list(iter_subpaths(page)) == []
```

- [ ] **Step 2 : Vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_doors.py -v`
Attendu : FAIL — `ModuleNotFoundError: No module named 'detector.doors'`.

- [ ] **Step 3 : Implémenter**

`detector/doors.py` :
```python
"""Detection des portes : arcs de battement dans les traces vectoriels."""

import math

import numpy as np

MIN_SUBPATH_POINTS = 4


def iter_subpaths(page):
    """Decoupe chaque trace du PDF en sous-chemins connexes (segments l bout-a-bout).

    Les arcs de porte sont enfouis dans de gros chemins composes ; il faut les
    isoler avant tout ajustement de cercle. Rendement : listes de points (x, y).
    """
    for drawing in page.get_drawings():
        current = []
        for item in drawing["items"]:
            if item[0] != "l":
                if len(current) >= MIN_SUBPATH_POINTS:
                    yield current
                current = []
                continue
            p = (item[1].x, item[1].y)
            q = (item[2].x, item[2].y)
            if current and math.isclose(current[-1][0], p[0], abs_tol=1e-6) and \
                    math.isclose(current[-1][1], p[1], abs_tol=1e-6):
                current.append(q)
            else:
                if len(current) >= MIN_SUBPATH_POINTS:
                    yield current
                current = [p, q]
        if len(current) >= MIN_SUBPATH_POINTS:
            yield current
```

- [ ] **Step 4 : Vérifier le pass**

Run: `.venv/bin/python -m pytest tests/test_doors.py -v`
Attendu : PASS (2 tests).

- [ ] **Step 5 : Commit**

```bash
git add detector/doors.py tests/test_doors.py
git commit -m "feat: decoupe des traces PDF en sous-chemins connexes"
```

---

### Task 3 : Ajustement de cercle (`fit_arc`)

**Files:**
- Modify: `detector/doors.py`
- Test: `tests/test_doors.py`

- [ ] **Step 1 : Écrire les tests qui échouent**

Ajouter à `tests/test_doors.py` :
```python
import math

from detector.doors import fit_arc


def _arc_points(cx, cy, r, a0, a1, n=16):
    return [
        (cx + r * math.cos(a0 + (a1 - a0) * i / (n - 1)),
         cy + r * math.sin(a0 + (a1 - a0) * i / (n - 1)))
        for i in range(n)
    ]


def test_fit_arc_quart_de_cercle():
    pts = _arc_points(100, 100, 8, 0, math.pi / 2)
    res = fit_arc(pts)
    assert res is not None
    cx, cy, r, a0, a1, span = res
    assert cx == pytest.approx(100, abs=0.1)
    assert cy == pytest.approx(100, abs=0.1)
    assert r == pytest.approx(8, abs=0.1)
    assert span == pytest.approx(90, abs=5)


def test_fit_arc_cercle_complet_grande_amplitude():
    pts = _arc_points(50, 50, 5, 0, 2 * math.pi * 0.97, n=24)
    res = fit_arc(pts)
    assert res is not None
    assert res[5] > 300  # span en degres : quasi complet


def test_fit_arc_rejette_ligne_droite():
    pts = [(0, 0), (5, 0.01), (10, 0), (15, 0.01), (20, 0)]
    assert fit_arc(pts) is None
```

(Ajouter `import pytest` en tête du fichier de test s'il n'y est pas déjà.)

- [ ] **Step 2 : Vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_doors.py -v`
Attendu : FAIL — `ImportError: cannot import name 'fit_arc'`.

- [ ] **Step 3 : Implémenter**

Ajouter à `detector/doors.py` :
```python
MAX_RADIAL_RESIDUAL = 0.06  # residu radial relatif max pour accepter un cercle


def fit_arc(points):
    """Ajuste un cercle (moindres carres algebriques) sur une polyligne.

    Retourne (cx, cy, r, a_start, a_end, span_deg) ou None si les points ne sont
    pas assez circulaires. span_deg = amplitude angulaire couverte (deduite du
    plus grand trou angulaire).
    """
    if len(points) < 5:
        return None
    pts = np.asarray(points, dtype=float)
    x, y = pts[:, 0], pts[:, 1]
    a_mat = np.column_stack([2 * x, 2 * y, np.ones(len(x))])
    b_vec = x ** 2 + y ** 2
    sol, *_ = np.linalg.lstsq(a_mat, b_vec, rcond=None)
    cx, cy = float(sol[0]), float(sol[1])
    val = sol[2] + cx ** 2 + cy ** 2
    if val <= 0:
        return None
    r = math.sqrt(val)
    radii = np.hypot(x - cx, y - cy)
    if (radii.max() - radii.min()) / r > MAX_RADIAL_RESIDUAL:
        return None
    angles = sorted(math.atan2(py - cy, px - cx) % (2 * math.pi)
                    for px, py in points)
    gaps = [angles[i + 1] - angles[i] for i in range(len(angles) - 1)]
    gaps.append(angles[0] + 2 * math.pi - angles[-1])
    biggest = max(range(len(gaps)), key=lambda i: gaps[i])
    span = 2 * math.pi - gaps[biggest]
    a_start = angles[(biggest + 1) % len(angles)]
    a_end = angles[biggest]
    return cx, cy, r, a_start, a_end, math.degrees(span)
```

- [ ] **Step 4 : Vérifier le pass**

Run: `.venv/bin/python -m pytest tests/test_doors.py -v`
Attendu : PASS (5 tests).

- [ ] **Step 5 : Commit**

```bash
git add detector/doors.py tests/test_doors.py
git commit -m "feat: ajustement de cercle sur polyligne (fit_arc)"
```

---

### Task 4 : Assemblage des portes (`detect_doors`)

Filtre profil-porte + corroboration voile + déduplication + géométrie d'ouverture. Réutilise la détection de voiles pour la proximité du gond.

**Files:**
- Modify: `detector/doors.py`
- Test: `tests/test_doors.py`

- [ ] **Step 1 : Écrire les tests qui échouent**

Ajouter à `tests/test_doors.py` :
```python
from detector.doors import detect_doors


def _draw_arc(shape, cx, cy, r, a0, a1, n=16):
    pts = _arc_points(cx, cy, r, a0, a1, n)
    shape.draw_polyline(pts)


def test_detect_doors_porte_synthetique():
    # une porte : mur horizontal (voile) + arc de rayon ~0.8 m dont le gond
    # touche le mur. 0.8 m = 7.56 pt ; gond a (100, 100) sur le mur.
    doc = fitz.open()
    page = doc.new_page(width=300, height=300)
    shape = page.new_shape()
    # voile : bande grise horizontale a y=100
    shape.draw_rect(fitz.Rect(40, 99, 200, 101))
    shape.finish(fill=(0.5, 0.5, 0.5), color=None)
    # arc de battement (quart de cercle) au gond (100, 100)
    _draw_arc(shape, 100, 100, 7.56, 0, math.pi / 2)
    shape.finish(color=(0, 0, 0), width=0.5)
    # ligne de vantail (rayon du gond vers l'extremite ouverte)
    shape.draw_line((100, 100), (107.56, 100))
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()

    doors = detect_doors(page)
    assert len(doors) == 1
    d = doors[0]
    assert d["width_m"] == pytest.approx(0.8, abs=0.1)
    assert d["hinge"] == pytest.approx([100, 100], abs=1.5)
    assert set(d) == {"id", "hinge", "width_m", "opening", "arc_points"}
    assert len(d["arc_points"]) >= 6
    assert len(d["opening"]) == 2


def test_detect_doors_rejette_cercle_complet_loin_des_murs():
    # cercle PMR complet, sans mur a proximite : pas une porte
    doc = fitz.open()
    page = doc.new_page(width=300, height=300)
    shape = page.new_shape()
    _draw_arc(shape, 150, 150, 7, 0, 2 * math.pi * 0.98, n=24)
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()
    assert detect_doors(page) == []


def test_detect_doors_rejette_arc_sans_mur():
    # arc au bon profil mais loin de tout voile (mobilier isole)
    doc = fitz.open()
    page = doc.new_page(width=300, height=300)
    shape = page.new_shape()
    _draw_arc(shape, 150, 150, 7.56, 0, math.pi / 2)
    shape.finish(color=(0, 0, 0), width=0.5)
    shape.commit()
    assert detect_doors(page) == []
```

- [ ] **Step 2 : Vérifier l'échec**

Run: `.venv/bin/python -m pytest tests/test_doors.py -v`
Attendu : FAIL — `ImportError: cannot import name 'detect_doors'`.

- [ ] **Step 3 : Implémenter**

Ajouter à `detector/doors.py` (imports en tête du fichier) :
```python
from .calibrate import pt_to_m
from .extract import extract_gray_paths
from .geometry import merge_pieces, piece_from_points
```

Puis les fonctions :
```python
DOOR_MIN_WIDTH_M = 0.35
DOOR_MAX_WIDTH_M = 1.3
DOOR_MIN_SPAN_DEG = 60
DOOR_MAX_SPAN_DEG = 140
HINGE_WALL_MAX_PT = 6.0   # distance max gond <-> axe d'un voile
DEDUP_RADIUS_PT = 5.0     # deux gonds plus proches que ca = meme porte


def _wall_segments(page):
    """Axes des voiles longs deja detectes, pour corroborer les gonds."""
    pieces = [p for p in (piece_from_points(pl) for pl in extract_gray_paths(page))
              if p is not None]
    merged = merge_pieces(pieces)
    return [w.centerline for w in merged if w.length_pt > 5]


def _dist_point_segment(px, py, seg):
    (x1, y1), (x2, y2) = seg
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _near_any_wall(cx, cy, wall_segs, maxd):
    return any(_dist_point_segment(cx, cy, s) <= maxd for s in wall_segs)


def _sample_arc(cx, cy, r, a0, a1, n=12):
    # echantillonne l'arc du plus court chemin de a0 a a1
    d = (a1 - a0) % (2 * math.pi)
    if d > math.pi:
        a0, a1 = a1, a0
        d = 2 * math.pi - d
    return [[cx + r * math.cos(a0 + d * i / (n - 1)),
             cy + r * math.sin(a0 + d * i / (n - 1))] for i in range(n)]


def detect_doors(page, scale=300):
    """Detecte les portes d'une page ; retourne des dicts prets pour le JSON."""
    wall_segs = _wall_segments(page)

    candidates = []
    for sub in iter_subpaths(page):
        fit = fit_arc(sub)
        if fit is None:
            continue
        cx, cy, r, a0, a1, span = fit
        width_m = pt_to_m(r, scale)
        if not (DOOR_MIN_WIDTH_M <= width_m <= DOOR_MAX_WIDTH_M):
            continue
        if not (DOOR_MIN_SPAN_DEG <= span <= DOOR_MAX_SPAN_DEG):
            continue
        if not _near_any_wall(cx, cy, wall_segs, HINGE_WALL_MAX_PT):
            continue
        candidates.append((cx, cy, r, a0, a1, width_m))

    # deduplication : garder le plus grand rayon par gond
    kept = []
    for cand in sorted(candidates, key=lambda c: -c[2]):
        if all(math.hypot(cand[0] - k[0], cand[1] - k[1]) > DEDUP_RADIUS_PT
               for k in kept):
            kept.append(cand)

    doors = []
    for index, (cx, cy, r, a0, a1, width_m) in enumerate(kept):
        # extremite de l'arc la plus proche d'un voile = jambe fermee (ouverture)
        e0 = (cx + r * math.cos(a0), cy + r * math.sin(a0))
        e1 = (cx + r * math.cos(a1), cy + r * math.sin(a1))
        d0 = min((_dist_point_segment(*e0, s) for s in wall_segs), default=1e9)
        d1 = min((_dist_point_segment(*e1, s) for s in wall_segs), default=1e9)
        jamb = e0 if d0 <= d1 else e1
        doors.append({
            "id": f"p{page.number}-d{index}",
            "hinge": [round(cx, 2), round(cy, 2)],
            "width_m": round(width_m, 2),
            "opening": [[round(cx, 2), round(cy, 2)],
                        [round(jamb[0], 2), round(jamb[1], 2)]],
            "arc_points": [[round(x, 2), round(y, 2)]
                           for x, y in _sample_arc(cx, cy, r, a0, a1)],
        })
    return doors
```

- [ ] **Step 4 : Vérifier le pass**

Run: `.venv/bin/python -m pytest tests/test_doors.py -v`
Attendu : PASS (8 tests).

- [ ] **Step 5 : Commit**

```bash
git add detector/doors.py tests/test_doors.py
git commit -m "feat: assemblage des portes (corroboration voile + dedup)"
```

---

### Task 5 : Validation sur le plan réel

**Files:**
- Test: `tests/test_doors.py`

- [ ] **Step 1 : Écrire le test réel**

Ajouter à `tests/test_doors.py` :
```python
from pathlib import Path

PDF = Path(__file__).resolve().parents[1] / "LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf"


@pytest.mark.skipif(not PDF.exists(), reason="plan d'exemple absent")
def test_detect_doors_plan_reel_r1():
    doc = fitz.open(PDF)
    doors = detect_doors(doc[3])  # R+1
    # Ordre de grandeur calibre en verification (~21 gonds distincts).
    # NOTE si echec : imprimer len(doors) et les largeurs, comprendre avant
    # d'ajuster (best-effort, pas exhaustif — cf. spec).
    assert len(doors) >= 15
    widths = [d["width_m"] for d in doors]
    assert all(0.35 <= w <= 1.3 for w in widths)
    plausibles = [w for w in widths if 0.35 <= w <= 1.0]
    assert len(plausibles) >= 0.6 * len(doors)
```

- [ ] **Step 2 : Lancer**

Run: `.venv/bin/python -m pytest tests/test_doors.py::test_detect_doors_plan_reel_r1 -v`
Attendu : PASS. Le test prend quelques secondes (fusion des voiles + parcours des sous-chemins). Si échec, imprimer `len(doors)` et `widths` réels avant tout ajustement de seuil, documenter comme pour la trame des voiles.

- [ ] **Step 3 : Suite complète**

Run: `.venv/bin/python -m pytest -q`
Attendu : 31 (voiles) + 9 (portes) = 40 passed.

- [ ] **Step 4 : Commit**

```bash
git add tests/test_doors.py
git commit -m "test: validation detection portes sur le plan reel R+1"
```

---

### Task 6 : Intégration CLI (clé `doors` dans le JSON)

**Files:**
- Modify: `detector/cli.py`

- [ ] **Step 1 : Modifier le CLI**

Dans `detector/cli.py`, ajouter l'import en tête :
```python
from .doors import detect_doors
```

Dans la boucle `for page in doc:`, après le calcul de `walls` (et avant la
construction du dict `pages.append(...)`), ajouter :
```python
        doors = detect_doors(page, scale=args.scale)
```

Compléter la ligne `print(...)` existante pour afficher aussi les portes. La
ligne devient :
```python
        print(
            f"page {page.number} [{label}] : "
            f"{len(voiles)} voiles ({sum(w['length_m'] for w in voiles):.1f} ml), "
            f"{len(cloisons)} cloisons "
            f"({sum(w['length_m'] for w in cloisons):.1f} ml), "
            f"{len(doors)} portes"
        )
```

Ajouter `"doors": doors,` dans le dict de page :
```python
        pages.append(
            {
                "num": page.number,
                "label": label,
                "width_pt": round(page.rect.width, 2),
                "height_pt": round(page.rect.height, 2),
                "image": image_name,
                "walls": walls,
                "doors": doors,
            }
        )
```

- [ ] **Step 2 : Lancer sur le plan réel**

Run:
```bash
.venv/bin/python -m detector LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf -o output
```
Attendu : chaque ligne page affiche aussi un nombre de portes (R+1 ≈ 21). Vérifier que `output/walls.json` contient une clé `doors` non vide sur les pages d'étage :
```bash
.venv/bin/python -c "import json; d=json.load(open('output/walls.json')); print('doors R+1:', len(d['pages'][3]['doors']), 'ex:', d['pages'][3]['doors'][0])"
```
Attendu : un nombre ≥ 15 et un dict porte avec les clés attendues.

- [ ] **Step 3 : Suite complète**

Run: `.venv/bin/python -m pytest -q`
Attendu : 40 passed.

- [ ] **Step 4 : Commit**

```bash
git add detector/cli.py
git commit -m "feat: CLI ecrit les portes dans walls.json"
```

---

### Task 7 : Viewer — affichage des portes en vert

**Files:**
- Modify: `viewer/src/App.jsx`
- Modify: `viewer/src/PlanViewer.jsx`

- [ ] **Step 1 : Régénérer les données du viewer**

Run:
```bash
.venv/bin/python -m detector LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf -o viewer/public/data
```
Attendu : `viewer/public/data/walls.json` régénéré avec la clé `doors`.

- [ ] **Step 2 : Ajouter l'état et la case « Portes » dans App.jsx**

Dans `viewer/src/App.jsx`, ajouter un état après `showCloisons` :
```jsx
  const [showDoors, setShowDoors] = useState(true)
```

Ajouter le compteur de portes près des totaux (après la boucle `totals`) :
```jsx
  const doorCount = page.doors ? page.doors.length : 0
```

Ajouter la case à cocher dans le `<header>`, après la case Cloisons :
```jsx
        <label>
          <input
            type="checkbox"
            checked={showDoors}
            onChange={e => setShowDoors(e.target.checked)}
          />
          Portes
        </label>
```

Adapter l'affichage du panneau `selected` pour gérer les deux natures (mur ou
porte). Remplacer le bloc `{selected && (...)}` existant par :
```jsx
        {selected && selected.kind === 'door' && (
          <span className="wall-info">
            porte — largeur {(selected.width_m * 100).toFixed(0)} cm
          </span>
        )}
        {selected && selected.kind !== 'door' && (
          <span className="wall-info">
            {selected.class} — L {selected.length_m.toFixed(2)} m, ép.{' '}
            {(selected.thickness_m * 100).toFixed(0)} cm
          </span>
        )}
```

Quand on décoche « Portes » avec une porte sélectionnée, désélectionner. Dans le
`onChange` de la case Portes, utiliser plutôt :
```jsx
            onChange={e => {
              setShowDoors(e.target.checked)
              if (!e.target.checked && selected?.kind === 'door') setSelected(null)
            }}
```

Passer les props au `PlanViewer` (ajouter à la liste existante) :
```jsx
        showDoors={showDoors}
```

Ajouter le total portes dans le `<footer>` (à la fin du texte existant) :
```jsx
        {' — '}Portes : {doorCount}
```

- [ ] **Step 3 : Dessiner les portes dans PlanViewer.jsx**

Dans `viewer/src/PlanViewer.jsx`, ajouter `showDoors` aux props de la fonction :
```jsx
export default function PlanViewer({ page, showVoiles, showCloisons, showDoors, selected, onSelect }) {
```

Dans le `<svg>`, après le `{walls.map(...)}` existant, ajouter le rendu des
portes (arc en polyligne + segment d'ouverture, en vert) :
```jsx
          {showDoors && page.doors && page.doors.map(d => (
            <g key={d.id}>
              <polyline
                points={d.arc_points.map(p => p.join(',')).join(' ')}
                fill="none"
                stroke={selected?.id === d.id ? '#f97316' : '#16a34a'}
                strokeWidth={2 / view.k}
                style={{ cursor: 'pointer' }}
                onClick={e => {
                  e.stopPropagation()
                  onSelect({ ...d, kind: 'door' })
                }}
              />
              <line
                x1={d.opening[0][0]}
                y1={d.opening[0][1]}
                x2={d.opening[1][0]}
                y2={d.opening[1][1]}
                stroke={selected?.id === d.id ? '#f97316' : '#16a34a'}
                strokeWidth={2 / view.k}
                strokeLinecap="butt"
                style={{ cursor: 'pointer' }}
                onClick={e => {
                  e.stopPropagation()
                  onSelect({ ...d, kind: 'door' })
                }}
              />
            </g>
          ))}
```

- [ ] **Step 4 : Build**

Run: `cd viewer && npx vite build`
Attendu : build propre, sans erreur.

- [ ] **Step 5 : Vérification visuelle (navigateur)**

Démarrer `npm run dev -- --port 5173` (background). Avec les outils Playwright
(charger via ToolSearch `select:mcp__playwright__browser_navigate,mcp__playwright__browser_take_screenshot,mcp__playwright__browser_click,mcp__playwright__browser_evaluate,mcp__playwright__browser_close`) :
1. Naviguer sur http://localhost:5173, choisir la page « R+1 ».
2. Screenshot : des arcs verts apparaissent le long des couloirs, alignés sur les portes du plan.
3. Cliquer un arc vert → le header affiche « porte — largeur … cm ».
4. Le pied de page affiche « Portes : N » (N ≈ 21).
5. Décocher « Portes » → les arcs verts disparaissent.
Tuer le serveur. Si les arcs sont mal placés ou absents, investiguer avant de committer.

- [ ] **Step 6 : Commit**

```bash
git add viewer/src/
git commit -m "feat: viewer affiche les portes en vert (case Portes)"
```

---

### Task 8 : Mise à jour du README

**Files:**
- Modify: `readme.md`

- [ ] **Step 1 : Compléter la section « Comment ça marche »**

Dans `readme.md`, après le paragraphe existant de la section « ## Comment ça
marche », ajouter :
```markdown

Les **portes** sont détectées séparément : chaque tracé PDF est découpé en
sous-chemins connexes, un cercle est ajusté sur chacun, et on retient les arcs
au profil de battement (rayon 0,35–1,3 m, amplitude ≈ 90°) dont le gond est
proche d'un voile. La détection est best-effort (contrôle visuel dans le viewer,
case « Portes »).
```

Dans la section « ## Viewer (React) », compléter la phrase de description des
cases pour mentionner les portes : ajouter « , portes en vert (case « Portes ») »
à la liste des éléments affichés.

- [ ] **Step 2 : Suite complète une dernière fois**

Run: `.venv/bin/python -m pytest -q`
Attendu : 40 passed.

- [ ] **Step 3 : Commit**

```bash
git add readme.md
git commit -m "docs: README mentionne la detection des portes"
```
