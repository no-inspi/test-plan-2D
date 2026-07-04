# Verdict jalon 0 — SRT_QI_LOTB_DCE_PLANS.dwg

**Date :** 2026-07-04
**Fichier :** `SRT_QI_LOTB_DCE_PLANS.dwg` (12 Mo ; DXF converti ~52 Mo)
**Un seul bureau, un seul fichier** — verdict à re-valider au premier DWG externe.

## Résumé exécutif

La **mécanique du pipeline est entièrement validée** de bout en bout sur un vrai
fichier : conversion DWG→DXF (ODA), audit, extraction (comptages + linéaires),
export viewer. 76 tests verts ; 4 défauts réels attrapés par les revues et le run
réel, tous corrigés.

Le **point dur du problème est isolé noir sur blanc** : sur ce fichier réel,
**choisir le bon discriminant au nom de calque et cadrer automatiquement le rendu
ne suffisent pas**. C'est la justification empirique de l'étage 2 (apprentissage
par clic) : l'interaction humaine n'est pas optionnelle, elle est nécessaire.

## Structure du fichier (audit)

- **Unités :** `$INSUNITS=6` → mètres, **résolues automatiquement** (pas de
  `--unit-scale` nécessaire). `$MEASUREMENT=1`, `$ACADVER=AC1032` (AutoCAD 2018).
- **Proxies AEC :** **0** dans le model space. Les `ACAD_PROXY_OBJECT` présents
  sont des *objets* (pas de la géométrie), strippés par ODA à la conversion. **Le
  risque n°1 identifié au design est écarté pour ce fichier.**
- **Layouts :** ~48 feuilles papier à des échelles variées (1:50, 1:100, 1:200,
  1:1000…), nommées par niveau (`PLANS R+1`…`R+5`, `RDC`, `TOITURE`, `SS`), mais
  aussi par type de logement (`T3 ANGLE`, `T3-4 DUPLEX`…) et plusieurs séries
  redondantes (`A3_200_*`, `PL0*`, `PLA0*`, `PLBC0*`, `PLD0*`).
- **Calques :** ~1100 (dont beaucoup d'xref-imbriqués avec préfixe `|`).
- **Blocs portes/fenêtres :** largement des **blocs dynamiques anonymes**
  (`*U642`, `*U643`, `*U1669`, `*U1292`…) sur les calques menuiserie → le
  discriminant *calque* (et non le nom de bloc) est le bon levier ici, ce que la
  détection d'anonymes gère.

## Discriminants — état des lieux

| Classe   | Discriminant testé | Calque/pattern | Fiabilité | Note |
|----------|--------------------|----------------|-----------|------|
| voile    | layer | `DF-1-BÉTON-COUPE` | **incertaine** | béton coupé au plan = candidat, mais à confirmer visuellement (cf. blocage ci-dessous) |
| cloison  | layer | `DF-2-CLOISONS` | plausible | 45 LWPOLYLINE + hachures |
| porte    | layer | `DF-2-MENUISERIE-INTERIEUR` | plausible | menuiserie intérieure (confirmé par l'utilisateur) |
| fenetre  | layer | `DF-2-MENUISERIE` | plausible | menuiserie extérieure (confirmé par l'utilisateur) |
| poteau   | block_name | `*POTEAU*`, `Poteau*` | faible | peu de blocs ; poteaux béton non captés |

**Comptages première passe** (rules.json calé sur ces calques) : voiles 840,8 ml,
cloisons 32,7 ml, portes 36, fenêtres 79, poteaux 3.

## Le blocage central : géométrie éparpillée, layouts disjoints

Découverte majeure du run réel :

1. **Le model space fait 590 km × 297 km** — de la géométrie parasite / de site à
   des coordonnées géographiques (Lambert) très lointaines gonfle les extents. Le
   bâti ne représente que ~0,5 % de la largeur. Un rendu « model space entier »
   écrase le plan en quelques pixels.
2. **Correction apportée :** cadrage sur la géométrie extraite (`features_bbox`)
   au lieu du model space complet. L'overlay remplit alors le cadre.
3. **Mais la géométrie est répartie sur plusieurs zones de coordonnées
   disjointes** (près de l'origine ; ~583k/165k ; ~587k/138k ; ~521k/309k ;
   ~526k/300k). Les calques murs/menuiserie ont des entités dans *plusieurs* de
   ces zones simultanément (chacun s'étend sur ~2800 m).
4. **Les viewports des layouts ne pointent pas vers les calques de géométrie
   extraite :** la fenêtre du layout `A3_200_PLANS R+1` (centre ~583109, 165576,
   82×53 m) contient **0/154** entité `DF-1-BÉTON-COUPE`, **0/64** `DF-2-CLOISONS`,
   **0/87** `DF-2-MENUISERIE`. La géométrie extraite est ailleurs (~587402, 138354).

5. **La fenêtre `PLANS R+1` est vide de géométrie model-space directe :** aucun
   calque n'a d'entité (LINE/LWPOLYLINE/HATCH/INSERT) dans cette région. Combiné
   aux innombrables « XREF ignoré » lors de la conversion ODA, cela indique que
   **les plans d'étage réels vivent dans des XREF** (fichiers externes
   référencés), non embarqués dans le model space de ce DWG.
6. **`DF-1-BÉTON-COUPE` n'est pas les murs de plan :** ses 154 entités sont
   totalement éparpillées (4/154 seulement autour de leur médiane), typique de
   béton dessiné dans les multiples détails/coupes de la compilation, pas d'un
   plan cohérent.

**Conséquence :** ni « model space = une page » ni « une page par viewport » ne
produisent proprement des plans par niveau lisibles. L'organisation interne du
fichier (multi-bâtiments, multi-échelles, calques partagés entre zones, **plans
probablement en XREF externes**) est idiosyncratique et ne se laisse pas cadrer
par une heuristique automatique. **Pour ce fichier, il faudrait soit les XREF
résolus/liés, soit que l'utilisateur désigne la zone cible — exactement le rôle
de l'étage 2.**

## Limites connues (pour le corpus multi-bureaux et l'étage 2)

- Discriminant par nom de calque : insuffisant seul (ambiguïté COUPE/VU/CACHE du
  béton ; séparation porte/fenêtre par calque plausible mais non prouvée).
- Cadrage automatique : le model space peut contenir de la géométrie très
  lointaine et plusieurs zones de plan disjointes → pas de « une page » évidente.
- Cloisons possiblement sous-comptées (32,7 ml) : peut-être dessinées en hachures
  ou sur d'autres calques.
- Poteaux : les poteaux béton dessinés dans les calques béton ne sont pas captés
  (seuls les blocs `POTEAU`).

## Entrée pour l'étage 2 (apprentissage par clic)

Ce jalon confirme que l'étage 2 doit permettre à l'utilisateur, par clic :

1. **de définir la zone de travail** (quel bâtiment / quelle région de
   coordonnées / quel niveau) — l'auto-cadrage ne suffit pas ;
2. **de désigner le discriminant** classe par classe (clic sur un mur → « ce
   calque, cette épaisseur »), plutôt que de deviner au nom ;
3. **de corriger** et re-synthétiser la règle, la sortie étant un ruleset JSON
   versionné (`source: "learned"`).

La difficulté même de ce fichier valide l'architecture en 3 étages : le
déterministe (étages 1 et 3) tient ; c'est l'étage 2 qui absorbe la variabilité
et l'idiosyncrasie des fichiers réels.

## État du code

Branche `feat/dwg-pipeline-jalon-0`, package `dwgpipe/` : convert, units,
ruleset, inventory, blocks, walls, viewer_export, CLI (`inventory` / `extract`,
options `--ruleset`, `--unit-scale`, `--no-png`, `--layers`), viewer React étendu
(markers + toggles). 76 tests. Config ODA : `~/.config/ezdxf/ezdxf.ini`
(`unix_exec_path` → `/Applications/ODAFileConverter.app/...`).
