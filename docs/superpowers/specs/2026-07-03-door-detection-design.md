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

## Constat technique (exploration préalable, vérifiée en code)

- Chaque porte est dessinée avec un **arc de battement** (débattement du vantail)
  approximé par une **polyligne de segments** (le PDF ne contient **aucune**
  courbe de Bézier ; tout est en segments `l`), accompagné d'une **ligne de
  vantail** (le rayon droit reliant le gond à la position ouverte).
- **Les arcs sont enfouis dans de gros chemins composés** : `get_drawings()`
  regroupe par état graphique, si bien qu'un seul « tracé » peut contenir >1000
  segments couvrant tout l'étage. Ajuster un cercle sur un tracé entier échoue.
  **Il faut d'abord découper chaque tracé en sous-chemins connexes** (segments
  bout-à-bout) puis ajuster un cercle par sous-chemin. Testé : ce découpage fait
  passer la détection de ~9 à ~36 centres de portes distincts sur R+1.
- **Styles mixtes** : les arcs de porte apparaissent tantôt en remplissage gris
  clair (0,75), tantôt en gris (0,5), tantôt en trait noir fin (0,24 pt). La
  sélection doit donc se faire **sur la géométrie, pas sur la couleur**.
- Rayon des arcs de porte : pic à **0,4–0,6 m**, étalé jusqu'à ~1,2 m.
- Bruit à filtrer : **cercles de rotation PMR** (arc quasi complet), **sanitaires**
  (cuvettes/vasques = demi-cercles remplis de rayon ~0,4 m, amplitude ~180°),
  **coins de murs arrondis** et courbes de mobilier. Discriminants :
  1. amplitude angulaire **≈ 90°** (fenêtre 60–140° ; exclut cercles PMR et
     demi-cercles sanitaires) ;
  2. **corroboration par la ligne de vantail** (un segment droit ≈ rayon partant
     du voisinage du gond) et **gond proche d'un voile/ouverture** (exclut les
     coins arrondis et arcs de mobilier isolés).

## Approche retenue

**Détection par signature d'arc** (approche A) via PyMuPDF + ajustement de
cercle. Alternatives écartées : détection de trou-dans-mur puis corroboration
(nécessite une détection d'ouvertures qu'on n'a pas), et vision sur raster
(moins précis). On emprunte à l'approche « trou-dans-mur » uniquement l'idée
d'accrocher le segment d'ouverture au voile sur lequel repose le gond.

## Architecture

### 1. Nouveau module `detector/doors.py`

- `iter_subpaths(page)` — parcourt tous les tracés de `page.get_drawings()` et
  **découpe chaque tracé en sous-chemins connexes** (suites de segments `l`
  bout-à-bout), quel que soit le style (fill ou stroke, toute couleur). Retourne
  des polylignes (séquences de points) avec, pour chacune, une référence au style
  d'origine si utile. C'est l'étape clé identifiée en vérification.
- `fit_arc(points)` — ajustement algébrique de cercle (moindres carrés) sur une
  polyligne ; retourne `(cx, cy, r, a0, a1, span)` ou `None` si le résidu radial
  relatif dépasse une tolérance (~6 %, points non circulaires). `span` =
  amplitude angulaire couverte (via le plus grand trou angulaire).
- `detect_doors(page, scale=300, ...)` — pour chaque sous-chemin :
  1. ajuster un cercle ;
  2. garder si rayon réel ∈ [0,35 ; 1,3] m **et** amplitude ∈ [60° ; 140°]
     (exclut cercles PMR quasi complets et demi-cercles sanitaires) ;
  3. **corroborer** : présence d'une **ligne de vantail** (segment droit ≈ rayon
     partant du voisinage du gond vers une extrémité de l'arc) **et** gond proche
     d'un voile (réutilise les voiles détectés) — élimine coins arrondis et arcs
     de mobilier isolés ;
  4. **dédupliquer** les arcs de même centre (une porte est parfois tracée en
     plusieurs sous-chemins superposés) en regroupant par gond proche ;
  5. calculer : `hinge` = centre ; `width_m` = rayon converti en mètres ;
     `opening` = segment gond → extrémité de l'arc côté mur (la jambe fermée,
     opposée à la pointe du vantail) ; `arc_points` = échantillon de ~12 points
     le long de l'arc pour le redessin.
- Retourne des dicts prêts pour le JSON.

Les seuils (rayon min/max, amplitude, tolérance de résidu, rayon de déduplication,
distance gond↔voile) sont des paramètres nommés, avec des valeurs par défaut
calibrées sur le plan de référence.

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
- Validation métier sur R+1 : nombre de portes dans un intervalle plausible
  (le prototype complet — sous-chemins + corroboration voile + déduplication —
  trouve ~21 gonds distincts ; le test vérifiera un ordre de grandeur, p. ex.
  ≥ 15, pas une valeur exacte) et **largeurs plausibles** (toutes ∈ [0,35 ; 1,3] m
  par construction ; majorité ∈ [0,35 ; 1,0] m). Si l'écart est important,
  imprimer les valeurs réelles et ajuster seuils/heuristique en documentant
  pourquoi (comme fait pour la trame des voiles), sans affaiblir les tests à
  l'aveugle.
- Contrôle visuel dans le viewer (arcs verts alignés sur les portes du plan).

### Attentes réalistes (limites assumées)

La détection est **best-effort**, pas exhaustive. La vérification préalable
montre que le style de tracé varie et que le bruit (coins arrondis, sanitaires,
mobilier) est présent : on vise une **majorité de portes correctement détectées**
avec **peu de faux positifs**, contrôlables à l'œil dans le viewer (case
« Portes »). L'exhaustivité stricte et le sens d'ouverture fin sont hors
périmètre.

## Hors périmètre (blocs suivants)

- Détection des fenêtres.
- Détection des poteaux (marginale sur cette structure voiles).
- Sens d'ouverture détaillé (main gauche/droite, poussé/tiré).
- Notion de pièce et rattachement porte → pièces reliées.
