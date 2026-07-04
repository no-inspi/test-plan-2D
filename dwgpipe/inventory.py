"""Audit d'un document DXF : layouts, calques, blocs, proxies, unites."""

from collections import Counter, defaultdict

import ezdxf.bbox

from .units import resolve_unit_scale


def _entity_bbox(entities):
    """BBox [xmin, ymin, xmax, ymax] d'une liste d'entites, ou None."""
    if not entities:
        return None
    try:
        box = ezdxf.bbox.extents(entities)
    except Exception:
        return None
    if not box.has_data:
        return None
    return [box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y]


def audit(doc):
    """Retourne un dict serialisable decrivant le fichier."""
    scale, status = resolve_unit_scale(doc)
    msp = doc.modelspace()

    # --- calques : compte des entites par type + bbox ---
    layer_types = defaultdict(Counter)
    layer_entities = defaultdict(list)
    for e in msp:
        layer_types[e.dxf.layer][e.dxftype()] += 1
        layer_entities[e.dxf.layer].append(e)

    # calques definis dans la table + calques references par des entites
    table_layers = {layer.dxf.name: layer for layer in doc.layers}
    all_layer_names = set(table_layers) | set(layer_types)

    layers = []
    for name in all_layer_names:
        layer = table_layers.get(name)
        if layer is not None:
            color = int(getattr(layer.dxf, "color", 7))
            frozen = bool(layer.is_frozen())
            off = not bool(layer.is_on())
        else:
            # calque reference par une entite mais absent de la table
            color, frozen, off = 7, False, False
        layers.append({
            "name": name,
            "color": color,
            "frozen": frozen,
            "off": off,
            "entity_counts": dict(layer_types.get(name, {})),
            "bbox": _entity_bbox(layer_entities.get(name, [])),
        })

    # --- blocs : nombre d'INSERT + anonymat + xref ---
    insert_counts = Counter()
    insert_layers = defaultdict(set)
    for e in msp.query("INSERT"):
        insert_counts[e.dxf.name] += 1
        insert_layers[e.dxf.name].add(e.dxf.layer)

    blocks = []
    for block in doc.blocks:
        name = block.name
        if name.startswith("*") and insert_counts.get(name, 0) == 0:
            continue  # bloc systeme non insere : on l'ignore
        blocks.append({
            "name": name,
            "insert_count": insert_counts.get(name, 0),
            "anonymous": name.startswith("*"),
            "is_xref": bool(block.block.dxf.flags & 4),  # bit 2 = xref
            "layers": sorted(insert_layers.get(name, [])),
        })

    # --- proxies AEC ---
    proxies = list(msp.query("ACAD_PROXY_ENTITY"))
    decomposable = 0
    for e in proxies[:20]:  # echantillon
        try:
            if any(True for _ in e.virtual_entities()):
                decomposable += 1
        except Exception:
            pass

    # --- layouts ---
    layouts = [{"name": name, "entity_count": sum(1 for _ in doc.layout(name))}
               for name in doc.layout_names()]

    return {
        "units": {
            "insunits": int(doc.header.get("$INSUNITS", 0)),
            "measurement": int(doc.header.get("$MEASUREMENT", 0)),
            "scale_to_m": scale,
            "status": status,
        },
        "acadver": doc.header.get("$ACADVER", ""),
        "layouts": layouts,
        "layers": sorted(layers, key=lambda l: l["name"]),
        "blocks": sorted(blocks, key=lambda b: -b["insert_count"]),
        "proxies": {
            "count": len(proxies),
            "sampled": min(len(proxies), 20),
            "sampled_decomposable": decomposable,
        },
    }


def to_markdown(report):
    """Rend le rapport en Markdown lisible."""
    u = report["units"]
    lines = ["# Inventaire DXF", ""]
    lines.append(f"- Unites : $INSUNITS={u['insunits']} "
                 f"-> {u['scale_to_m']} m/unite ({u['status']})")
    lines.append(f"- $MEASUREMENT={u['measurement']}  $ACADVER={report['acadver']}")
    lines.append(f"- Proxies AEC : {report['proxies']['count']} "
                 f"(dont {report['proxies']['sampled_decomposable']}/"
                 f"{report['proxies']['sampled']} decomposables)")
    lines += ["", "## Layouts", ""]
    for lo in report["layouts"]:
        lines.append(f"- {lo['name']} : {lo['entity_count']} entites")
    lines += ["", "## Calques", "", "| Calque | Entites | BBox |", "|---|---|---|"]
    for l in report["layers"]:
        counts = ", ".join(f"{k}:{v}" for k, v in l["entity_counts"].items()) or "-"
        bbox = ("[%.0f,%.0f,%.0f,%.0f]" % tuple(l["bbox"])) if l["bbox"] else "-"
        lines.append(f"| {l['name']} | {counts} | {bbox} |")
    lines += ["", "## Blocs (par nombre d'insertions)", "",
              "| Bloc | Inserts | Anonyme | Xref | Calques |", "|---|---|---|---|---|"]
    for b in report["blocks"]:
        lines.append(f"| {b['name']} | {b['insert_count']} | "
                     f"{'oui' if b['anonymous'] else 'non'} | "
                     f"{'oui' if b['is_xref'] else 'non'} | "
                     f"{', '.join(b['layers']) or '-'} |")
    return "\n".join(lines) + "\n"
