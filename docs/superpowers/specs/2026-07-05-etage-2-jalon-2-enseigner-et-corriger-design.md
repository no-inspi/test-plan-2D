# Étage 2 — Jalon 2 « Enseigner et corriger » : design amendé

**Date :** 2026-07-05
**Statut :** design validé (brainstorm Fable 5), prêt pour plan d'implémentation
**Parent :** `2026-07-04-etage-2-apprentissage-par-clic-design.md` (design étage 2).
Ce document précise le jalon 2 et **amende le design parent** avec les trois
enseignements du test réel LOUVRES (`OFFRE 2 - LOUVRES- MODES CONSTRUCTIFS .dwg`,
fichier propre auto-suffisant). En cas de divergence, ce document fait foi.

## Les trois enseignements LOUVRES (rappel)

1. **Explosion vs signal d'apprentissage** : le workspace du jalon 1 éclate les
   INSERT pour l'affichage ; cliquer un symbole éclaté renvoie le calque de la
   sous-géométrie (« 0 »), pas le nom du bloc — or c'est lui qu'il faut pour
   enseigner porte/fenêtre/poteau.
2. **Volume** : l'explosion fait passer 1 085 → 77 000 entités sur une zone
   dense ; payload JSON/canvas intenable sans plafond.
3. **Unités/coordonnées** : `INSUNITS=0` (échelle inconnue) et coordonnées à
   ±165 M avec outliers → calibration d'échelle nécessaire + mode « vue
   d'ensemble » pour placer les zones (canvas vide au démarrage sinon).

## Décisions prises (brainstorm 2026-07-05)

| Sujet | Décision |
|---|---|
| Identité au clic | **Sous-entités taguées parent** : explosion conservée pour l'affichage, chaque sous-entité porte `insert_ref` ; le hit-test remonte l'unité INSERT. |
| Plafond payload | **Budget par INSERT (~200 sous-entités) + plafond par zone (~20 000 primitives)**, dégradation déterministe, jamais silencieuse. |
| Calibration | **2 clics + distance connue** → `unit_scale` persisté dans `project.json` ; `INSUNITS≠0` pré-remplit. |
| Vue d'ensemble | **Clusters + cadrage robuste** : `GET /api/overview`, bounds par percentiles, clusters de bboxes étiquetés. |
| Séquençage | **Un seul plan Jalon 2** : amendements d'abord (socle), puis `teach.py` en TDD, puis serveur/UI. |

## 1. Unités cliquables — `insert_ref`

### Modèle

`_iter_drawable` (workspace) propage le contexte de l'INSERT **de premier
niveau** — celui du modelspace. C'est lui que compte `blocks.py` à l'étage 3
(`msp.query("INSERT")`), donc c'est lui l'identité qui fait foi ; les blocs
imbriqués ne créent pas d'unités propres.

- `EntityRecord` gagne :
  - `handle` : handle DXF de l'entité (ou de l'INSERT parent pour une
    sous-entité virtuelle) ;
  - `source_file` : nom du fichier d'origine (principal ou xref) ;
  - `insert_ref` : `{block, handle, layer}` pour les sous-entités issues d'une
    explosion, `None` pour les entités directes. `block` est le **nom effectif**
    (résolution des anonymes `*U###` du jalon 0), `layer` est le **calque de
    l'INSERT** (pas de la sous-géométrie).
- **Identité stable** : le couple `(source_file, handle)` identifie une unité
  entre deux sessions (les fichiers DCE ne sont jamais modifiés). Les ids
  `e{n}` actuels, dépendants de l'ordre de chargement, restent des ids
  d'affichage ; ils ne sortent jamais du couple requête/réponse courant.

### Hit-testing

`hit(x, y, tol)` remonte **l'unité** :

- record touché avec `insert_ref` → `{type: "insert", block, layer, handle,
  source_file, member_ids, bbox}` (le bloc entier) ;
- record direct → `{type: "entity", id, layer, kind, handle, source_file}`.

### Payload de zone

`GET /zones/{id}/entities` factorise les infos d'insert dans une table pour ne
pas répéter les chaînes sur des milliers de sous-entités :

```json
{
  "entities": [{"id": "e421", "layer": "0", "kind": "line",
                 "points": [...], "iref": "1A3F"}, ...],
  "inserts": {"1A3F": {"block": "PORTE_90", "layer": "menuiserie-INT",
               "source_file": "plan-r1.dwg"}},
  "truncated": false,
  "total": 12034
}
```

`blocks.py`, `walls.py` et l'étage 3 (`dwgpipe extract`) **ne changent pas** :
ils interrogent les INSERT d'origine dans le DXF.

## 2. Plafonds de volume

Échelle de dégradation déterministe, jamais silencieuse. Deux constantes
nommées, ajustables :

- `BLOCK_EXPLODE_BUDGET ≈ 200` sous-entités **par INSERT** : au-delà, le bloc
  est rendu en un seul record `kind="block_outline"` (rectangle bbox du bloc),
  toujours cliquable avec son `insert_ref`.
- `ZONE_PRIMITIVE_CAP ≈ 20 000` primitives **par réponse de zone** : si
  dépassé, dégradation des INSERT restants en contours, du plus lourd au plus
  léger, jusqu'à repasser sous le plafond ; si ça ne suffit toujours pas,
  `truncated: true` + `total`, et bandeau UI « zone trop dense, rétrécis-la ».

Un bloc dégradé reste une unité enseignable (le clic remonte son `insert_ref`) ;
seule la fidélité visuelle diminue.

## 3. Calibration d'échelle

- Mode « calibrer » dans le viewer : l'utilisateur clique 2 points dont il
  connaît la distance réelle (une cote, une porte de 0,90 m, une trame), saisit
  la valeur en mètres → `unit_scale = réel / dessin`.
- Persistance dans `project.json` (auditable, rejouable) :

```json
{
  "unit_scale": 0.001,
  "calibration": {"p1": [x1, y1], "p2": [x2, y2], "real_m": 0.90}
}
```

- `INSUNITS ≠ 0` dans le DXF principal → valeur pré-remplie (6=m → 1.0,
  4=mm → 0.001…), l'utilisateur confirme ou recalibre.
- Tant que `unit_scale` est inconnu : le métré affiche « calibration requise »
  au lieu de chiffres faux, et les règles à épaisseur (voile/cloison) sont
  refusées avec le même message. Aucun chiffre non calibré ne sort.
- Endpoint : `POST /api/calibration` `{p1, p2, real_m}` (ou `{unit_scale}`
  direct pour confirmer un pré-remplissage).

## 4. Vue d'ensemble (placement des zones)

`GET /api/overview` calcule côté serveur :

- **bounds robustes** : percentiles (~1–99) des centres de bbox des entités —
  les outliers isolés à ±165 M ne cassent plus le cadrage initial ;
- **clusters** : regroupement déterministe des bboxes par proximité,
  ≤ ~50 rectangles renvoyés avec compte d'entités et étiquette :

```json
{
  "robust_bounds": [x0, y0, x1, y1],
  "clusters": [
    {"bbox": [...], "count": 51000, "label": "A"},
    {"bbox": [...], "count": 4, "label": "C"}
  ]
}
```

Au démarrage, le canvas affiche ces rectangles étiquetés (léger : quelques
dizaines de rects) au lieu d'un canvas vide. Double-clic sur un cluster =
cadrage dessus ; ensuite tracé de zones comme au jalon 1. Répond directement au
cas SRT (géométrie éparpillée en zones de coordonnées disjointes).

## 5. `teach.py` — synthèse déterministe de règles

Le cœur du jalon, conforme au design parent (échelle de discriminants), appliqué
aux **unités** : un clic sur un symbole donne l'identité du bloc, un clic sur un
trait direct donne son calque.

### Entrées et persistance

- Références d'exemples : `{file, handle}` — stables entre sessions —
  stockées dans `.dwgpipe/examples.json`, **source de vérité des clics** :

```json
{
  "examples": [{"ref": {"file": "plan-r1.dwg", "handle": "1A3F"},
                 "class": "porte"}, ...],
  "counter_examples": [{"ref": {...}, "class": "porte"}, ...]
}
```

- Chaque synthèse écrit un ruleset horodaté dans `.dwgpipe/rulesets/` +
  `current.json`. Chaque règle apprise embarque `source: "learned"`,
  `examples`, `counter_examples`, `confidence`. **Schéma v0 : champs additifs
  seulement** — `dwgpipe extract` du jalon 0 reste le moteur de rejeu, aucune
  rupture.

### Échelle de discriminants (rappel + précisions)

Une règle candidate n'est retenue que si elle **couvre tous les exemples de la
classe et aucun contre-exemple** ; sinon descente d'échelle ; sinon
`unresolved` affiché (« clique un exemple de plus ») — jamais de devinette.

1. **`block_name`** — tous les exemples sont des unités INSERT : motifs = noms
   effectifs exacts s'il n'y a pas de préfixe commun, `préfixe*` si préfixe
   commun d'au moins 3 caractères.
2. **`layer`** — motif littéral ou préfixe commun des calques (calque de
   l'INSERT pour une unité bloc, calque de l'entité sinon).
3. **`layer + épaisseur`** — voile/cloison partageant un calque : épaisseur
   mesurée au droit de chaque exemple via l'appariement de segments de
   `walls.py` ; seuil = milieu entre les épaisseurs des deux classes, exprimé
   en **mètres** via `unit_scale` → **exige la calibration** (sinon refus
   explicite, cf. §3).
4. **Échec** → `unresolved`.

### Boucle

Chaque `POST /api/teach` (exemple ou correction) :
re-synthèse complète de toutes les classes (< 100 ms attendu) → écriture
ruleset horodaté + `current.json` → application à la zone via `blocks.py` /
`walls.py` → réponse = overlay classifié + métré live. Même entité référencée
dans deux classes → erreur explicite listant le conflit et proposant de retirer
un exemple.

## 6. API (récapitulatif)

| Endpoint | Rôle |
|---|---|
| `GET /api/project` | + `unit_scale`, `insunits` détecté |
| `GET /api/overview` | bounds robustes + clusters (§4) |
| `POST /api/calibration` | calibration 2 points ou facteur direct (§3) |
| `GET /api/zones/{id}/entities` | + table `inserts`, `truncated`, `total` (§1, §2) |
| `POST /api/hit` | remonte l'unité (INSERT ou entité) (§1) |
| `POST /api/teach` | exemple/correction → re-synthèse → overlay + métré (§5) |
| `GET /api/zones/{id}/classified` | overlay par classe + métré live de la zone |

## 7. UI — TeachApp (react-konva)

Conforme au wireframe validé du design parent, plus les amendements :

- **Palette de classes à gauche** (raccourcis 1-5) : couleur, compteur, état de
  la règle (✓ / ?), règle affichée en clair.
- **Canvas** : vue d'ensemble au démarrage (§4), pan/zoom, overlay coloré par
  classe, entités des calques appris mais non classées en **orange pointillé**.
- **Interactions** : clic gauche = assigner la classe active · clic droit =
  contre-exemple · molette = zoom · mode « nouvelle zone » · mode « calibrer »
  (§3) · double-clic cluster = cadrage.
- **Bandeaux** : xrefs manquantes (existant) · « zone trop dense » (§2) ·
  « calibration requise » (§3).
- **Pied de page** : métré live par classe + non-classés + Exporter / Rejouer.

## 8. Gestion d'erreurs

Reprise du design parent (xref introuvable, ODA absent, zone vide, conflit,
`unresolved`), plus : zone trop dense → bandeau + `truncated` (§2) ; métré ou
règle épaisseur sans calibration → refus explicite (§3).

## 9. Tests

- **`teach.py` : TDD serré** (fixtures ezdxf synthétiques) : 2 exemples même
  bloc → règle `block_name` ; exemples sur 2 calques → descente puis échec
  propre ; voile+cloison même calque → règle épaisseur (avec `unit_scale`
  fixé) ; contre-exemple invalide la règle → descente d'échelle ; conflit →
  erreur explicite ; épaisseur sans calibration → refus.
- **workspace** : `insert_ref` propagé (bloc simple, bloc imbriqué → identité
  du premier niveau), hit remonte l'unité, budget par INSERT (bloc synthétique
  de 300 sous-entités → `block_outline`), plafond de zone (dégradation ordonnée
  puis `truncated`).
- **overview** : clusters corrects sur fixture à 2 amas + 1 outlier ; bounds
  robustes ignorent l'outlier.
- **calibration** : endpoint, persistance, pré-remplissage INSUNITS.
- **server** : TestClient bout en bout sur mini-projet fixture (teach →
  ruleset → classified).
- **Validation réelle (LOUVRES)** : cliquer un symbole remonte son nom de
  bloc ; zone dense fluide (plafonds actifs) ; calibration faisable ; métré
  live cohérent. SRT complet si l'ETRANSMIT arrive.

## 10. Critères de sortie (inchangés)

1. 5 classes enseignées en < 15 clics, corrections comprises, métré live
   plausible.
2. `dwgpipe extract --ruleset .dwgpipe/rulesets/current.json` reproduit le même
   résultat **sans aucun clic** — contrat de reproductibilité du métré.

## Hors périmètre (V2+)

LLM (pré-mapping calques→classes) · signature géométrique pure · décimation
Douglas-Peucker des polylignes · LOD dynamique au zoom · XCLIP et xrefs
profondes · multi-utilisateur · export Excel/DPGF (étage 3).
