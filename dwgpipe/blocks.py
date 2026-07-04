"""Extraction / comptage des INSERT matches par le ruleset.

Un INSERT matche une regle si :
- discriminant "block_name" : le nom du bloc matche un pattern ;
- discriminant "layer"      : le calque de l'INSERT matche un pattern.

Les blocs anonymes (*U###, *D###) ne matchent jamais par nom ; on les
signale (anonymous=True) et on compte sur le discriminant calque.
"""

from .ruleset import match_pattern, rules_for

# extract_blocks ne doit jamais emettre les classes murs (voile, cloison) :
# ce sont des regles destinees a walls.py (geometrie lineaire), pas a des
# markers ponctuels.
BLOCK_CLASSES = {"porte", "fenetre", "poteau"}


def _classify(insert, ruleset):
    """Retourne la classe du premier match, ou None."""
    name = insert.dxf.name
    layer = insert.dxf.layer
    for rule in rules_for(ruleset, "block_name", class_names=BLOCK_CLASSES):
        if not name.startswith("*") and match_pattern(name, rule.patterns):
            return rule.class_name
    for rule in rules_for(ruleset, "layer", class_names=BLOCK_CLASSES):
        if match_pattern(layer, rule.patterns):
            return rule.class_name
    return None


def extract_blocks(msp, ruleset, unit_scale):
    """Liste de dicts {id,class,block_name,x,y,rotation,anonymous}.

    Coordonnees en unites de dessin (repere modele). unit_scale reserve
    pour d'eventuelles mesures ; non applique aux positions ici.
    """
    out = []
    for index, insert in enumerate(msp.query("INSERT")):
        klass = _classify(insert, ruleset)
        if klass is None:
            continue
        pt = insert.dxf.insert
        out.append({
            "id": f"m{index}",
            "class": klass,
            "block_name": insert.dxf.name,
            "x": round(float(pt.x), 4),
            "y": round(float(pt.y), 4),
            "rotation": round(float(insert.dxf.rotation), 2),
            "anonymous": insert.dxf.name.startswith("*"),
        })
    return out
