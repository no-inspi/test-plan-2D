# Détection des portes sur plan 2D PDF — Design

**Date** : 2026-07-03
**Statut** : validé (design approuvé en conversation)

## Objectif

Étendre le détecteur existant (voiles) pour reconnaître les **portes** sur un
plan PDF vectoriel du BTP, en extraire la position et la largeur de passage
(métrés de menuiseries), et les afficher dans le viewer React (arc de battement
+ segment d'ouverture en vert).

Premier bloc d'une série « portes → fenêtres → poteaux ». Les fenêtres et les
poteaux sont **hors périmètre** de cette spec et feront l'objet de blocs séparés.

Plan de référence : `LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf`, page R+1 (index 3),
échelle 1:300.

## Constat technique (exploration préalable)

- Chaque porte est dessinée avec un **arc de battement** (débattement du vantail)
  au trait fin noir (stroke ≈ (0,0,0), largeur ≈ 0,24 pt), accompagné d'une
  **ligne de vantail** (le rayon droit reliant le gond à la position ouverte).
- Sur la page R+1, un ajustement de cercle sur les polylignes fines trouve ~210
  arcs, dont un pic net de rayon à **0,50 m** (et 0,30–0,60 m), cohérent avec des
  largeurs de porte.
- Bruit à filtrer : les **cercles de rotation PMR** (~0,75 m de rayon, arc quasi
  complet ~360°) et les courbes de mobilier (petits rayons < 0,3 m ou grands
  rayons > 1,1 m). Le discriminant principal est l'**amplitude angulaire** : une
  porte est un arc **ouvert d'environ 90°**, pas un cercle fermé.
- Les portes sont au trait (stroke), distinctes des voiles qui sont des formes
  remplies en gris 50 % — deux voies d'extraction indépendantes.

## Approche retenue

**Détection par signature d'arc** (approche A) via PyMuPDF + ajustement de
cercle. Alternatives écartées : détection de trou-dans-mur puis corroboration
(nécessite une détection d'ouvertures qu'on n'a pas), et vision sur raster
(moins précis). On emprunte à l'approche « trou-dans-mur » uniquement l'idée
d'accrocher le segment d'ouverture au voile sur lequel repose le gond.

## Architecture

### 1. Nouveau module `detector/doors.py`

- `extract_thin_strokes(page)` — récupère les polylignes au trait fin noir
  (items `l` des tracés dont le stroke est noir et le fill absent), sous forme
  de séquences de points. Voie d'extraction distincte de `extract.py` (qui ne
  gère que les fills gris des voiles).
- `fit_arc(points)` — ajustement algébrique de cercle (moindres carrés) sur une
  polyligne ; retourne `(cx, cy, r, a0, a1, span)` ou `None` si le résidu radial
  dépasse une tolérance (points non circulaires). `span` = amplitude angulaire
  couverte par l'arc.
- `detect_doors(page, scale=300, ...)` — pour chaque polyligne :
  1. ajuster un cercle ;
  2. garder si rayon réel ∈ [0,4 ; 1,1] m **et** amplitude ∈ [60° ; 120°]
     (exclut les cercles PMR quasi complets) ;
  3. corroborer par la présence d'une **ligne de vantail** : une polyligne
     droite courte partant du voisinage du centre vers le voisinage d'une
     extrémité de l'arc (rayon) ;
  4. calculer : `hinge` = centre ; `width_m` = rayon converti en mètres ;
     `opening` = segment gond → extrémité de l'arc côté mur (la jambe fermée,
     opposée à la pointe du vantail) ; `arc_points` = échantillon de ~12 points
     le long de l'arc pour le redessin.
- Retourne des dicts prêts pour le JSON.

Les seuils (rayon min/max, amplitude, tolérances) sont des paramètres nommés,
avec des valeurs par défaut calibrées sur le plan de référence.

### 2. Contrat JSON étendu

Chaque objet page de `walls.json` gagne une clé `doors` à côté de `walls` :

```json
{
  "num": 3,
  "label": "R+1",
  "walls": [ ... ],
  "doors": [
    {
      "id": "p3-d5",
      "hinge": [x, y],
      "width_m": 0.83,
      "opening": [[x, y], [x, y]],
      "arc_points": [[x, y], ...]
    }
  ]
}
```

Coordonnées en points PDF (origine haut-gauche, comme les voiles), pour
superposition directe dans le viewer.

### 3. Pipeline & CLI

- `detector/doors.py` expose `detect_doors(page, scale=300, ...)` renvoyant la
  liste des portes. `detect_page` (voiles) **reste inchangé** dans sa signature
  et son retour (liste de murs) pour ne rien casser ; c'est le CLI qui appelle
  les deux détections et les assemble dans le JSON. Cela garde les deux
  responsabilités isolées et évite de modifier les tests existants des voiles.
- `detector/cli.py` : la ligne console par page affiche aussi le nombre de
  portes (ex. `page 3 [R+1] : 129 voiles (668 ml), 519 cloisons (678 ml),
  78 portes`), et `doors` est écrit dans chaque page du JSON.

### 4. Viewer React (`viewer/`)

- Nouvelle case à cocher **« Portes »** (activée par défaut).
- Chaque porte : l'**arc de battement** (`arc_points` en polyligne) et le
  **segment d'ouverture** tracés en **vert** (`#16a34a`) ; porte sélectionnée
  en orange comme les murs.
- Clic sur une porte → largeur de passage affichée dans le header
  (ex. « porte — largeur 83 cm »).
- Pied de page : **nombre total de portes** de la page, à côté des métrés de
  murs.
- Réutilise la logique existante de sélection, zoom molette et pan (capture
  différée) sans la modifier.

### 5. Tests et validation

- Unitaires (`tests/test_doors.py`) : `fit_arc` sur un arc synthétique (centre,
  rayon, amplitude corrects) ; `detect_doors` sur une page synthétique avec une
  porte (arc + vantail) détectée ; un **cercle complet** (rotation PMR) rejeté ;
  une petite courbe de mobilier rejetée ; un arc sans vantail rejeté.
- Validation métier sur R+1 : nombre de portes plausible (~1 porte d'entrée +
  1 de salle de bain par chambre) et **largeurs regroupées sur des valeurs
  standard** (~0,73 / 0,83 / 0,93 m). Si l'écart est important, imprimer les
  valeurs réelles et ajuster seuils/heuristique en documentant pourquoi (comme
  fait pour la trame des voiles), sans affaiblir les tests à l'aveugle.
- Contrôle visuel dans le viewer (arcs verts alignés sur les portes du plan).

## Hors périmètre (blocs suivants)

- Détection des fenêtres.
- Détection des poteaux (marginale sur cette structure voiles).
- Sens d'ouverture détaillé (main gauche/droite, poussé/tiré).
- Notion de pièce et rattachement porte → pièces reliées.
