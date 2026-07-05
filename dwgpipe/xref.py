"""Résolution des XREF : géométrie référencée dans des fichiers externes.

V1 pragmatique : pour chaque INSERT dont le bloc est un xref (flags & 4), on
cherche le fichier référencé par nom de base dans le dossier DCE, on le charge
(convert si DWG), et on injecte ses entités model space transformées par la
matrice de l'INSERT, taguées via l'attribut Python 'source_tag'. Un niveau de
profondeur. XCLIP ignoré. Fichier introuvable -> signalé, non bloquant.
"""

from pathlib import Path

import ezdxf


def _xref_blocks(doc):
    """{nom_bloc: chemin_xref} pour les blocs marqués xref."""
    out = {}
    for block in doc.blocks:
        if block.block.dxf.flags & 4:
            path = getattr(block.block.dxf, "xref_path", "") or block.name
            out[block.name] = path
    return out


def _find_file(folder, xref_path, xref_name):
    """Cherche le fichier référencé par nom de base dans le dossier."""
    stem = Path(str(xref_path)).stem or xref_name
    for f in Path(folder).iterdir():
        if f.is_file() and f.suffix.lower() in (".dxf", ".dwg") \
                and f.stem.lower() == stem.lower():
            return f
    return None


def xref_target_files(doc, folder):
    """Ensemble des fichiers du dossier référencés en xref par `doc`.

    Résout chaque bloc xref vers un fichier réel (via `_find_file`) et
    retourne les chemins trouvés. Sert à exclure ces fichiers de la liste
    des sources « principales » (sinon leur géométrie est chargée deux fois :
    une fois en direct, une fois injectée transformée par l'xref).
    """
    folder = Path(folder)
    targets = set()
    for name, path in _xref_blocks(doc).items():
        f = _find_file(folder, path, name)
        if f is not None:
            targets.add(f.resolve())
    return targets


def resolve_xrefs(doc, folder, convert_fn):
    """Retourne (entités transformées, noms d'xrefs introuvables).

    convert_fn(src_path, dest_dir) -> chemin DXF exploitable (pour les DWG).
    Les entités retournées sont des copies transformées ; chacune porte
    entity.source_tag = "xref:<stem>" où <stem> est le stem du fichier
    résolu (attribut Python, pas DXF).

    Le chargement (convert_fn + ezdxf.readfile) de chaque fichier référencé
    n'est fait qu'une fois par nom d'xref, même si le bloc est inséré
    plusieurs fois : le sous-document chargé est mis en cache et réutilisé,
    chaque INSERT appliquant ensuite sa propre transformation à une copie
    fraîche des entités.
    """
    folder = Path(folder)
    xref_map = _xref_blocks(doc)
    entities = []
    missing = []
    sub_docs = {}  # nom -> sous-document chargé, ou None si introuvable
    stems = {}  # nom d'xref -> stem du fichier résolu
    handle_counter = [0]   # identité synthétique stable (copy() perd le handle DXF)

    def _load(name):
        if name in sub_docs:
            return sub_docs[name]
        f = _find_file(folder, xref_map[name], name)
        if f is None:
            sub_docs[name] = None
            return None
        stems[name] = f.stem
        dxf_path = convert_fn(f, folder) if f.suffix.lower() == ".dwg" else f
        sub = ezdxf.readfile(str(dxf_path))
        sub_docs[name] = sub
        return sub

    for insert in doc.modelspace().query("INSERT"):
        name = insert.dxf.name
        if name not in xref_map:
            continue
        sub = _load(name)
        if sub is None:
            if name not in missing:
                missing.append(name)
            continue
        m = insert.matrix44()
        for e in sub.modelspace():
            try:
                copy = e.copy()
                copy.transform(m)
            except Exception:
                continue
            copy.source_tag = f"xref:{stems.get(name, name)}"
            copy.source_handle = f"xr{handle_counter[0]}"
            handle_counter[0] += 1
            entities.append(copy)
    return entities, missing
