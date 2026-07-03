# Détection de voiles sur plan 2D PDF — Design

**Date** : 2026-07-03
**Statut** : validé (design approuvé en conversation)

## Objectif

Détecter automatiquement les voiles (murs) sur un plan 2D PDF du BTP, en extraire
la géométrie et les dimensions réelles (mètres) pour permettre des métrés
automatiques, et afficher le résultat dans un viewer React (un trait bleu par
voile superposé au plan).

Plan de référence : `LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf` (Pantin LGS, bâtiment
B4, 8 pages/niveaux, échelle 1:300, PDF **vectoriel**).

## Constat technique (exploration préalable)

- Le PDF est entièrement vectoriel (5 000 à 157 000 tracés par page).
- Les murs sont dessinés comme des **formes remplies en gris 50 %**
  (fill ≈ (0.5, 0.5, 0.5)) : voiles de refend entre chambres, façades, cages
  d'escalier/ascenseur, parois de gaines. Vérifié visuellement en re-traçant
  uniquement ces formes sur la page R+1.
- Le mobilier, les cotations, les hachures et les aplats de zones (chambres
  jaunes, circulation bleue…) utilisent d'autres couleurs : aucun faux positif
  observé avec ce filtre.

## Approche retenue

**Extraction vectorielle** via PyMuPDF (approche A). Alternatives écartées :
vision par ordinateur sur raster (moins précis, utile plus tard pour les plans
scannés) et deep learning (surdimensionné).

## Architecture

### 1. Détecteur Python (`detector/`)

- `extract.py` — ouvre le PDF, extrait par page les tracés remplis en gris
  (tolérance autour de 0.5 sur les 3 canaux).
- `geometry.py` — pour chaque tracé : rectangle orienté minimal → axe
  principal = ligne centrale, petite dimension = épaisseur. Fusion des
  tronçons colinéaires et contigus de même épaisseur. Gestion des murs
  inclinés (extrémité Est du bâtiment en biais). Filtre des fragments
  minuscules (seuil sur longueur/aire).
- `calibrate.py` — conversion points PDF → mètres :
  `m = pt × (25.4 / 72) × échelle / 1000` (échelle par défaut 300,
  paramétrable). Vérification automatique contre une cote connue (trame de
  2,70 m entre voiles de chambres) ; avertissement si écart > 2 %.
- Classification par épaisseur réelle : `voile` si ≥ 13 cm, sinon `cloison`
  (seuil paramétrable en CLI).
- `cli.py` — `python -m detector plan.pdf -o output/` : génère `walls.json`
  et un PNG de fond par page (rendu 2× pour le viewer).

### 2. Contrat JSON (`walls.json`)

```json
{
  "source": "LGS_LA_ARC_BAT_B4_PLN_TN_260616.pdf",
  "scale": 300,
  "pages": [
    {
      "num": 3,
      "label": "R+1",
      "width_pt": 1190.5,
      "height_pt": 841.8,
      "image": "page_3.png",
      "walls": [
        {
          "id": "p3-w42",
          "class": "voile",
          "centerline": [[x1, y1], [x2, y2]],
          "thickness_m": 0.18,
          "length_m": 8.09,
          "polygon": [[x, y], ...]
        }
      ]
    }
  ]
}
```

Coordonnées en points PDF (origine en haut à gauche, comme le rendu PNG),
pour une superposition directe dans le viewer.

### 3. Viewer React (`viewer/`, Vite)

- Fond : PNG de la page ; overlay SVG aligné dessus.
- Un **trait bleu** par voile le long de sa ligne centrale ; cloisons en bleu
  clair (affichage optionnel via case à cocher).
- Sélecteur de page (8 niveaux), zoom/pan.
- Clic sur un voile → longueur et épaisseur.
- Pied de page : métré total (mètres linéaires par classe) pour la page.
- Données servies statiquement depuis `viewer/public/data/` (JSON + PNG),
  aucun backend.

### 4. Tests et validation

- Tests unitaires (pytest) : rectangle orienté, fusion de tronçons,
  conversion d'échelle, classification.
- Validation métier : les entraxes entre voiles détectés doivent recouper
  les cotes du plan (trames 2,70 m / 5,40 m, longueur totale 94,33 m).
- Contrôle visuel via le viewer.

## Hors périmètre (pour l'instant)

- Plans scannés (raster) — extension future avec OpenCV.
- Détection d'autres éléments (portes, fenêtres, poteaux).
- Upload de PDF arbitraires via backend (FastAPI envisageable ensuite).
