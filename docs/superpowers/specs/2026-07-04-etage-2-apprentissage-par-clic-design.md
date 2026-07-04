# Étage 2 — Apprentissage par clic : design

**Date :** 2026-07-04
**Statut :** design validé (brainstorm Fable 5), prêt pour plans d'implémentation
**Périmètre :** l'étage 2 complet, découpé en deux jalons (J1, J2). Chaque jalon
aura son propre plan d'implémentation.

## Contexte et justification

Le jalon 0 (mergé dans `main`, voir `docs/superpowers/verdict-jalon-0.md`) a
validé la mécanique déterministe (conversion ODA, audit, extraction ezdxf,
export viewer) et prouvé empiriquement que **l'auto-extraction ne suffit pas** :
sur le fichier réel SRT, les plans d'étage vivent dans des XREF externes, la
géométrie est éparpillée en zones de coordonnées disjointes, et les noms de
calques sont ambigus. L'étage 2 met l'humain dans la boucle : il désigne, le
système généralise.

```
DWG (dossier DCE) → [1. Conversion] → DXF → [2. CE SPEC : clic → ruleset] → [3. Extraction déterministe] → Métré
```

## Décisions de cadrage (validées)

| Sujet | Décision |
|---|---|
| Utilisateur / déploiement | **Mono-utilisateur, local** (Mac). Pas de Postgres : fichiers JSON. Multi-user = plus tard. |
| XREF | **Chargement d'un dossier DCE complet** (DWG principal + xrefs fournis ensemble). Résolution pragmatique V1. |
| Corpus de test | **Dossier SRT complet** (xrefs récupérables par l'utilisateur) + fixtures synthétiques ezdxf. |
| LLM | **Différé (V2)**. V1 : synthèse de règles 100 % déterministe à partir des clics. Le LLM (pré-mapping calques, descriptions) viendra en accélérateur. |
| Zones | **Rectangles nommés = niveaux** (« RDC », « R+1 »…), sauvegardés dans le projet ; une zone = une page de métré. |
| Architecture | **Approche C : serveur local léger** (`dwgpipe serve`), requêtes par zone, boucle interactive instantanée. |
| Front | **react-konva (canvas)** pour la vue Teach (volumes trop gros pour SVG). Le viewer PNG du jalon 0 reste pour les sorties CLI. |

## Découpage en jalons

- **Jalon 1 — Voir et zoner** : dossier DCE → serve → viewer interactif par
  zone → zones nommées sauvegardées.
  *Sortie : le plan R+1 du SRT s'affiche net et navigable ; zones persistées.*
- **Jalon 2 — Enseigner et corriger** : clic → classe → synthèse → overlay
  instantané → corrections → ruleset versionné rejouable.
  *Sortie : 5 classes enseignées en < 15 clics sur le SRT, métré live plausible,
  rejouable sans clic via la CLI.*

## Architecture

```
dossier DCE/  ──►  dwgpipe serve dossier/     (FastAPI local, uvicorn)
                     │  au démarrage : convert (ODA, avec cache) chaque DWG → DXF,
                     │  résolution xref, tessellisation paresseuse, STRtree en RAM
                     │
   navigateur ◄──────┤  GET  /project                 état (zones, classes, ruleset courant)
   (React +          │  POST /zones                   créer/nommer une zone (rectangle)
    canvas konva)    │  GET  /zones/{id}/entities     géométrie tessellisée de la zone
                     │  POST /hit                     clic (x,y,zone) → entité + attributs
                     │  POST /teach                   exemple/correction → re-synthèse
                     │  GET  /zones/{id}/classified   overlay par classe + métré live
                     │
                     └─► écrit .dwgpipe/project.json + .dwgpipe/rulesets/
```

Le serveur est **sans état persistant propre** : zones, exemples et rulesets
vivent dans des fichiers JSON — rejouables, diffables, versionnables git.

## Modèle de données

```
mon-projet-srt/
  dce/                        # fichiers source (DWG + xrefs), jamais modifiés
  .dwgpipe/
    project.json              # zones nommées + taxonomie + réglages
    rulesets/
      2026-07-04T16-30.json   # chaque synthèse = un fichier horodaté
      current.json            # copie de la version active
    cache/*.dxf               # conversions ODA (évite ~1 min/fichier par run)
```

- `project.json` : `{source_dir, zones: [{id, name, bbox}], taxonomy: ["voile",
  "cloison", "porte", "fenetre", "poteau"]}`.
- **Ruleset : même schéma que le v0 du jalon 0** (compatibilité `dwgpipe
  extract` conservée — l'étage 3 ne change pas), enrichi par règle de :
  `source: "learned"`, `examples: [entity_refs]`, `counter_examples:
  [entity_refs]`, `confidence`.

## Composants

### `xref.py` — résolution des références externes
Les INSERT-xref pointent vers des fichiers externes. V1 pragmatique :
- Chercher le fichier référencé **par nom de base dans le dossier DCE**
  (les chemins absolus Windows stockés dans le DXF sont ignorés).
- Convertir (cache), puis injecter les entités transformées (translation,
  rotation, échelle de l'INSERT) dans le workspace, taguées `xref:<nom>`.
- Xrefs imbriquées : **un niveau** en V1 ; au-delà, signalé non bloquant.
- XCLIP (découpes) : ignoré en V1, signalé.
- Xref introuvable → bandeau UI listant les fichiers manquants ; le reste
  fonctionne.

### `workspace.py` — l'assemblage en mémoire
Charge le dossier : DXF principaux + xrefs résolues → une collection d'entités
avec bbox → STRtree. Fournit : requête fenêtre (zone → entités), accès entité
par id. C'est la seule source de vérité géométrique du serveur.

### `tessellate.py` — entité → primitives JSON
`{id, layer, kind, points[]}` : LINE/LWPOLYLINE directs ; ARC/CIRCLE
échantillonnés (flèche max ≈ 2 cm) ; **HATCH → contour seulement en V1** (le
remplissage tue la perf) ; TEXT/MTEXT non tessellisés (bbox seule). Cache par
zone.

### `teach.py` — le cœur : synthèse déterministe de règles
Entrée : exemples `{entity → classe}` + contre-exemples (corrections). Par
classe, l'échelle de discriminants est essayée du plus riche au plus pauvre ;
une règle candidate n'est retenue que si elle **couvre tous les exemples et
aucun contre-exemple** :

1. **`block_name`** — si tous les exemples de la classe sont des INSERT :
   motif commun des noms effectifs (résolution `*U###` du jalon 0).
2. **`layer`** — motif littéral ou préfixe commun des calques des exemples.
3. **`layer + épaisseur`** — pour voile/cloison partageant un calque :
   l'appariement de segments du jalon 0 mesure l'épaisseur au droit de chaque
   exemple ; le seuil séparant les exemples des deux classes devient
   `params.min_thickness_m`.
4. **Échec** → classe `unresolved` : l'UI le dit franchement (« clique un
   exemple de plus ») — jamais de devinette silencieuse.

Chaque `POST /teach` re-synthétise tout (< 100 ms attendu à ces volumes),
applique le ruleset à la zone via les extracteurs du jalon 0 (`blocks.py`,
`walls.py`) et renvoie l'overlay complet. Exemples contradictoires (même entité
dans deux classes) → conflit montré, proposition de retirer un exemple.
Signature géométrique pure (arcs de portes…) : **V2**, extension documentée de
l'échelle.

### `server.py` — FastAPI, ~6 endpoints
Voir le schéma d'architecture. Uvicorn local, lancé par `dwgpipe serve
<dossier>`. Zone vide de géométrie → message explicite.

### `project.py` — persistance
Lecture/écriture `project.json` et `rulesets/` (fichier horodaté à chaque
synthèse + `current.json`). Retour arrière = repointer `current.json`.

### `viewer/src/TeachApp.jsx` — la vue Teach (react-konva)
Wireframe validé :
- **Palette de classes à gauche** (raccourcis 1-5) : couleur, compteur, état de
  la règle (✓ discriminant trouvé · ? à enseigner), règle affichée **en clair**
  (« calque DF-1-BÉTON-COUPE, épaisseur ≥ 0,13 m — 2 exemples, 1 correction »).
- **Canvas au centre** : pan/zoom, entités de la zone, overlay coloré par
  classe ; entités des calques appris mais non classées **surlignées orange
  pointillé** (invitation à cliquer, pas d'échec silencieux).
- **Interactions** : clic gauche = assigner la classe active · clic droit =
  « ce n'est pas un X » (contre-exemple) · molette = zoom · mode « nouvelle
  zone » = tracer un rectangle + nommer.
- **Pied de page** : métré live par classe pour la zone + nombre d'entités non
  classées + boutons Exporter ruleset / Rejouer.

## La boucle de correction (flow clé)

1. Sélectionner « Voile » (touche 1), cliquer un mur → synthèse → tout ce que
   la règle capte se colore instantanément.
2. Faux positif ? Clic droit → contre-exemple → re-synthèse (descente d'échelle
   si nécessaire) → overlay mis à jour.
3. Les non-classés restent visibles en orange.
4. Chaque synthèse écrit un fichier horodaté dans `rulesets/`.

## Gestion d'erreurs

- Xref introuvable → bandeau UI, non bloquant.
- ODA absent / conversion échouée → erreur claire au `serve`, fichier fautif
  nommé.
- Exemples contradictoires → conflit montré, résolution proposée.
- Zone vide → message explicite.
- Synthèse sans discriminant → `unresolved` affiché, jamais de règle devinée.

## Tests

- **`teach.py` : TDD serré** (le cœur). Fixtures ezdxf synthétiques : 2 exemples
  INSERT même bloc → règle `block_name` ; exemples sur 2 calques → échec propre ;
  voile+cloison même calque → règle épaisseur ; contre-exemple invalide la règle
  → descente d'échelle ; conflit → erreur explicite.
- `xref.py` / `workspace.py` / `tessellate.py` : TDD sur synthétiques (xref
  simulée = 2 DXF locaux).
- `server.py` : tests FastAPI TestClient sur un mini-projet fixture.
- Dossier SRT réel : intégration manuelle (comme au jalon 0).

## Critères de sortie de l'étage 2

1. `dwgpipe serve dossier-srt/` → plan R+1 net et navigable (J1).
2. 5 classes enseignées en < 15 clics corrections comprises, métré live
   plausible (J2).
3. `dwgpipe extract --ruleset .dwgpipe/rulesets/current.json` reproduit le même
   résultat **sans aucun clic** — le contrat de reproductibilité du métré.

## Hors périmètre (V2+)

LLM (pré-mapping calques→classes, description lisible générée) · signature
géométrique pure dans l'échelle · XCLIP et xrefs profondes · multi-utilisateur /
Postgres · export Excel/DPGF (étage 3) · surfaces de pièces (étage 3).
