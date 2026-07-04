# Pipeline DWG — Jalon 0 : audit + extractions test + visualisation

**Date :** 2026-07-04
**Statut :** design validé, prêt pour plan d'implémentation
**Périmètre :** jalon 0 + fondations. Les étages 2 (apprentissage par clic) et 3
(moteur d'extraction complet) seront spécifiés ensuite, informés par le verdict
produit ici.

## Contexte

Le POC actuel (`detector/`) analyse des PDF vectoriels. On abandonne le PDF au
profit du **DWG exclusivement**. L'architecture cible comporte trois étages :

```
DWG → [1. Conversion] → DXF → [2. Apprentissage par clic] → Ruleset JSON
                                        ↓
                        [3. Moteur d'extraction déterministe] → Métré
```

Le LLM n'intervient qu'à l'étage 2, une fois par projet. Les étages 1 et 3 sont
100 % déterministes (zéro token en production).

**Ce document ne couvre que le jalon 0** : prouver de bout en bout, sur un vrai
DWG, qu'on sait convertir, auditer, extraire les discriminants et visualiser le
résultat. C'est le préalable qui rend crédible le design des étages 2 et 3.

### Ce qu'on a en main

- Un seul DWG : `SRT_QI_LOTB_DCE_PLANS.dwg` (12 Mo), à la racine du repo.
- Le POC PDF (`detector/`), qui reste **intact comme référence**.
- Un viewer React/Konva fonctionnel (`viewer/`) : sélecteur de niveau, calques
  toggle-ables (voiles, cloisons, portes), clic pour dimensions, métré en pied
  de page. Schéma de données : `walls.json` = `{source, scale, pages[]}`, chaque
  page = `{num, label, width_pt, height_pt, image, walls[]}`.

### Décision de périmètre

- **Pas de comparaison chiffrée avec le POC PDF.** L'extraction PDF était loin
  d'être parfaite ; la comparer donnerait un faux signal. Le critère de
  validation est **le contrôle visuel dans le viewer**.
- Classes couvertes en V1 : **voiles + cloisons** (linéaires), **portes +
  fenêtres** (comptages), **poteaux** (comptages). Les surfaces de pièces sont
  hors V1.

## Objectifs et non-objectifs

### Objectifs du jalon 0

1. Convertir `SRT_QI_LOTB_DCE_PLANS.dwg` en DXF exploitable, unités résolues.
2. Produire un audit complet du DXF (layouts, calques, blocs, proxies, unités).
3. Extraire de façon simple les discriminants candidats : comptages de blocs
   (portes/fenêtres/poteaux) et voiles bruts par calque.
4. Visualiser le résultat dans le viewer existant (PNG + JSON), pour jugement
   visuel de plausibilité.
5. Rédiger un **tableau de verdict** : par classe V1, le discriminant retenu sur
   ce fichier et sa fiabilité. C'est l'entrée du design des étages 2-3.

### Non-objectifs (explicitement hors jalon 0)

- Aucun appel LLM (c'est l'étage 2).
- Pas de squelette Voronoï, pas d'union globale des murs, pas d'axe médian
  propre (étage 3). Segments bruts suffisants pour juger le discriminant.
- Pas de surfaces de pièces.
- Pas de dockerisation ODA (décision d'archi notée pour la prod, plus tard).
- Pas de référence d'échelle par 2 clics (étage 2).
- Pas de synthèse automatique de règles : le ruleset du jalon 0 est écrit à la
  main (`source: "manual"`).

## Architecture

### Vue d'ensemble

```
SRT_QI_LOTB_DCE_PLANS.dwg
   → [convert]   DXF 2018 ASCII (ODA via ezdxf.addons.odafc)  → output/srt.dxf
   → [inventory] audit → inventory.json + inventory.md
   → [extract]   blocks (comptages) + walls (voiles bruts)    → guidé par ruleset
   → [export]    PNG par niveau + JSON schéma viewer           → viewer/public/data
```

CLI Python pure, dans l'esprit de `detector/`. Zéro serveur, zéro LLM.

### Structure du code

Nouveau package `dwgpipe/` à côté de `detector/` (inchangé) :

```
dwgpipe/
  __main__.py        # python -m dwgpipe <cmd>
  cli.py             # parsing des sous-commandes et options
  convert.py         # DWG→DXF via odafc, fallback LibreDWG dwg2dxf
  units.py           # $INSUNITS / $MEASUREMENT → facteur mètres
  inventory.py       # audit du DXF → inventory.json + inventory.md
  ruleset.py         # lecture/validation du ruleset JSON v0
  blocks.py          # comptages INSERT, résolution *U###, blocs imbriqués/xrefs
  walls.py           # appariement de segments parallèles → polygone/axe/épaisseur
  viewer_export.py   # rendu PNG (add-on drawing) + JSON schéma viewer
tests/
  test_dwgpipe_units.py
  test_dwgpipe_ruleset.py
  test_dwgpipe_blocks.py
  test_dwgpipe_walls.py
```

Dépendances ajoutées à `requirements.txt` : `ezdxf`, `matplotlib` (backend de
rendu de l'add-on `drawing` d'ezdxf). `shapely` et `numpy` sont déjà présents.

### Chaque unité, son rôle

- **convert** : entrée un chemin DWG, sortie un chemin DXF sur disque. Ne
  connaît rien de la sémantique métier. Testable via mock du binaire.
- **units** : entrée un document ezdxf, sortie un facteur numérique vers mètres +
  un statut (résolu / à confirmer). Pure, testable sur DXF synthétiques.
- **inventory** : entrée un document ezdxf, sortie deux artefacts (JSON + MD).
  Lecture seule, ne modifie rien.
- **ruleset** : entrée un chemin JSON, sortie un objet validé. Isole le format
  du reste du code — c'est la fondation de l'étage 2.
- **blocks / walls** : entrée (document, ruleset), sortie des listes d'éléments
  géométriques normalisés. Ne savent rien du viewer.
- **viewer_export** : entrée (document + éléments extraits), sortie PNG + JSON.
  Seule unité qui connaît le schéma du viewer.

## Étage 1 — Conversion DWG → DXF

- **ODA File Converter** (macOS, installation manuelle, gratuit avec compte ODA),
  piloté par `ezdxf.addons.odafc.readfile()` qui gère le fichier temporaire.
- Sortie pivot conservée sur disque : **DXF 2018 ASCII** (`output/srt.dxf`),
  pour inspection manuelle en debug.
- **Fallback** : `dwg2dxf` (LibreDWG via Homebrew) si ODA échoue sur ce fichier.
- Installation ODA documentée dans le README (lien + emplacement attendu).

### Unités

- Lecture de `$INSUNITS` et `$MEASUREMENT` dans les en-têtes.
- Table de conversion vers mètres (mm, cm, m, pouces, pieds…).
- Si absent ou incohérent : warning dans le rapport + exigence d'un
  `--unit-scale` explicite passé à la CLI.

## Étage inventory — l'audit

`python -m dwgpipe inventory output/srt.dxf` → `inventory.json` (brut) +
`inventory.md` (lisible). Contenu :

- **Layouts** : model space + chaque paper space (nom, nb d'entités, viewports).
  Le fichier est `*_PLANS.dwg` : il faut déterminer si les niveaux sont des
  layouts séparés ou des zones côte à côte dans le model space. Le rapport donne
  la **bounding box des entités par calque** pour aider à trancher.
- **Calques** : nom, couleur, nombre d'entités par type (`LINE`, `LWPOLYLINE`,
  `INSERT`, `HATCH`, `ACAD_PROXY_ENTITY`…), état gelé/éteint.
- **Blocs** : nom, nombre d'INSERT, calques d'insertion, détection des blocs
  dynamiques anonymes (`*U###` → nom effectif via le block record), blocs
  imbriqués (profondeur), xrefs référencées.
- **Proxies AEC** : comptage des `ACAD_PROXY_ENTITY` + test de décomposabilité
  via `virtual_entities()` sur un échantillon. C'est le risque principal
  identifié sur ce fichier.
- **En-têtes** : `$INSUNITS`, `$MEASUREMENT`, `$ACADVER`, extents.

Ce rapport alimente le tableau de verdict final.

## Étage extract — extractions test

Deux extracteurs volontairement simples. But : valider les discriminants, pas
l'exhaustivité.

### blocks (portes, fenêtres, poteaux)

- Comptage des INSERT dont le nom de bloc **ou** le calque matche des patterns
  du ruleset.
- Pour chaque insert : position, rotation, échelle (pour l'affichage).
- Résolution des noms effectifs pour les blocs dynamiques `*U###`.
- Gestion des blocs imbriqués et xrefs (au moins signalés, comptés si simples).

### walls (voiles, cloisons)

- Sur les calques candidats (choisis à la main d'après l'inventaire),
  appariement de segments parallèles → polygone de mur + axe + épaisseur.
- Classe `voile` vs `cloison` par seuil d'épaisseur, réutilisant la convention
  `--voile-min` du POC (`min_thickness_m`).
- **Pas de squelette ni d'union globale.** Segments bruts : suffisant pour juger
  visuellement si le calque est le bon discriminant.

## Fondation — ruleset v0

Le mapping classe → discriminant est matérialisé dès maintenant en fichier JSON
versionné, embryon du ruleset de l'étage 2 :

```json
{
  "version": 0,
  "project": "SRT_QI_LOTB",
  "rules": [
    {"class": "porte", "discriminant": "block_name", "patterns": ["P_*"],
     "source": "manual"},
    {"class": "voile", "discriminant": "layer", "patterns": ["A-MUR-*"],
     "params": {"min_thickness_m": 0.13}, "source": "manual"}
  ]
}
```

- `source: "manual"` au jalon 0 ; `"learned"` quand l'étage 2 le synthétisera.
- La CLI lit `--ruleset rules.json` au lieu d'options en vrac.
- L'échelle de discriminants complète (type AEC → nom de bloc → calque →
  épaisseur+hachure → géométrie pure) est documentée comme **cible**, mais seuls
  `block_name` et `layer` sont implémentés au jalon 0. Le reste attend le verdict
  de l'audit (YAGNI).

## Étage export — visualisation dans le viewer

`viewer_export.py` émet dans `viewer/public/data/` :

- **Un PNG par niveau** via l'add-on `drawing` d'ezdxf (backend matplotlib).
  Premier test à faire sur le fichier 12 Mo : si le rendu est illisible ou
  > 1 min, dégrader (calques filtrés, ou seul le cadre de fond).
- **Un JSON au schéma actuel**, étendu :
  - `pages[]` → une entrée par niveau (`label` = nom du layout ou de la zone).
  - `walls[]` : inchangé (voiles/cloisons).
  - `openings[]` : portes (déjà supporté par le viewer) + fenêtres (ajoutées).
  - `columns[]` : poteaux.
  - Coordonnées converties dans le repère image du PNG, comme aujourd'hui.
- **Côté viewer React** : ajout de deux toggles (Fenêtres, Poteaux) avec leurs
  couleurs. Modification minime.

## Gestion d'erreurs

- ODA absent → message clair avec lien d'installation, pas de stacktrace.
- Conversion échouée → tenter LibreDWG, sinon rapport d'échec explicite.
- `$INSUNITS` absent/farfelu → warning dans le rapport + exigence de
  `--unit-scale`.
- Proxies non décomposables → comptés et signalés dans l'inventaire, jamais
  bloquants.
- Rendu PNG qui explose (mémoire/temps) → timeout + fallback rendu par calques
  filtrés.

## Tests

- pytest, TDD sur la logique pure : parsing des patterns du ruleset, résolution
  `*U###`, appariement de segments parallèles, conversion d'unités.
- Fixtures = **DXF synthétiques minuscules construits par ezdxf** dans les tests.
- Le fichier SRT réel (12 Mo) sert de test d'intégration manuel, non commité en
  CI.

## Critère de sortie du jalon 0

1. `inventory.md` généré sur le fichier SRT, sans crash, unités résolues.
2. Comptages portes/fenêtres/poteaux + voiles bruts affichés dans le viewer,
   jugés **plausibles visuellement** par l'utilisateur.
3. **Tableau de verdict rédigé** : par classe V1, le discriminant retenu sur ce
   fichier et sa fiabilité estimée. Entrée du design des étages 2-3.
4. Limites connues notées (proxies, xrefs, zones ambiguës) pour le futur corpus
   multi-bureaux.

## Risques identifiés

- **Proxies AEC** : si la géométrie clé est enfermée dans des proxies non
  décomposables, les discriminants géométriques deviennent inaccessibles. Testé
  dès l'inventaire.
- **Structure des niveaux** : layouts vs zones dans le model space — inconnu tant
  que l'audit n'a pas tourné ; conditionne le découpage `pages[]`.
- **Rendu PNG d'un fichier 12 Mo** : coût/performance à valider tôt.
- **Un seul fichier** : les discriminants validés ici ne valent que pour ce
  bureau. Le verdict doit rester révisable au premier DWG d'un autre bureau.

## Après le jalon 0

Le tableau de verdict alimente le design de l'étage 2 (apprentissage par clic,
synthèse de ruleset, un appel LLM) puis de l'étage 3 (moteur d'extraction
complet : union + squelette pour les linéaires, polygonize pour les surfaces).
Chaque étage aura son propre cycle spec → plan → implémentation.
