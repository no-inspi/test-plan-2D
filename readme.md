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
bleu clair optionnelles), portes en vert (case « Portes »), clic sur un voile ou
une porte pour ses dimensions, métré total en pied de page. Zoom à la molette,
déplacement à la souris.

## Comment ça marche

Le PDF étant vectoriel, les murs y sont des formes remplies en gris 50 %.
On les extrait avec PyMuPDF, chaque forme devient un rectangle orienté minimal
(axe long = ligne centrale, petit côté = épaisseur), les tronçons colinéaires
sont fusionnés — y compris les murs dessinés en bandes hachurées côte à côte
(fusion latérale) — puis tout est converti en mètres via l'échelle du cartouche.

Les **portes** sont détectées séparément : chaque tracé PDF est découpé en
sous-chemins connexes, un cercle est ajusté sur chacun, et on retient les arcs
au profil de battement (rayon 0,35–1,3 m, amplitude ≈ 90°) dont le gond est
proche d'un voile. La détection est best-effort (contrôle visuel dans le viewer,
case « Portes ») : la majorité des portes est captée avec peu de faux positifs,
sans viser l'exhaustivité.

Tests : `.venv/bin/python -m pytest`

Spec : `docs/superpowers/specs/2026-07-03-wall-detection-design.md`
