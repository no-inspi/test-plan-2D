"""CLI : python -m dwgpipe {inventory|extract} <fichier> -o <sortie>"""

import argparse
import json
from pathlib import Path

import ezdxf
import uvicorn

from .blocks import extract_blocks
from .classify import classify_features
from .convert import to_dxf
from .inventory import audit, to_markdown
from .ruleset import load_ruleset
from .units import resolve_unit_scale
from .viewer_export import build_page_json, features_bbox, model_bbox, render_png
from .walls import extract_walls
from .workspace import Workspace


def _load_dxf(path, output):
    """Convertit si besoin (DWG) puis ouvre le DXF."""
    dxf_path = to_dxf(path, Path(output) / (Path(path).stem + ".dxf"))
    return ezdxf.readfile(str(dxf_path))


def _cmd_inventory(args):
    args.output.mkdir(parents=True, exist_ok=True)
    doc = _load_dxf(args.file, args.output)
    report = audit(doc)
    (args.output / "inventory.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1))
    (args.output / "inventory.md").write_text(to_markdown(report))
    print(f"-> {args.output / 'inventory.md'}")


def _cmd_extract(args):
    args.output.mkdir(parents=True, exist_ok=True)
    doc = _load_dxf(args.file, args.output)
    msp = doc.modelspace()
    ruleset = load_ruleset(args.ruleset)

    scale, status = resolve_unit_scale(doc)
    unit_scale = args.unit_scale if args.unit_scale is not None else scale
    if status == "assumed" and args.unit_scale is None:
        print("ATTENTION : unites non resolues ($INSUNITS absent). "
              "Facteur 1.0 suppose ; passez --unit-scale si les metres sont faux.")

    walls = extract_walls(msp, ruleset, unit_scale)
    markers = extract_blocks(msp, ruleset, unit_scale)

    box = features_bbox(walls, markers)
    if box is None:
        box = model_bbox(msp)
    if box is None:
        raise SystemExit("Rien a exporter (aucune feature, model space vide).")

    image = "model.png"
    if args.no_png:
        width_px, height_px = 2000, 2000
    else:
        keep_layers = ([s.strip() for s in args.layers.split(",")]
                       if args.layers else None)
        width_px, height_px = render_png(msp, box, args.output / image,
                                         layers=keep_layers)

    page = build_page_json(0, "Model space", image, width_px, height_px,
                           box, walls, markers)
    data = {"source": Path(args.file).name, "scale": round(1 / unit_scale)
            if unit_scale else 0, "pages": [page]}
    (args.output / "walls.json").write_text(
        json.dumps(data, ensure_ascii=False))

    voile_ml = sum(w["length_m"] for w in walls if w["class"] == "voile")
    cloison_ml = sum(w["length_m"] for w in walls if w["class"] == "cloison")
    counts = {}
    for m in markers:
        counts[m["class"]] = counts.get(m["class"], 0) + 1
    print(f"voiles {voile_ml:.1f} ml, cloisons {cloison_ml:.1f} ml, "
          f"blocs {counts}")
    print(f"-> {args.output / 'walls.json'}")


def _cmd_serve(args):
    from .server import create_app
    app = create_app(args.folder)
    print(f"dwgpipe serve -> http://{args.host}:{args.port}  (dossier {args.folder})")
    uvicorn.run(app, host=args.host, port=args.port)


def _cmd_replay(args):
    ws = Workspace.load(args.folder)
    ruleset = load_ruleset(args.ruleset)
    res = classify_features(ws.assembly(), ruleset, args.unit_scale or 1.0)
    m = res["metre"]
    print(f"voiles {m['voile_ml']:.1f} ml, cloisons {m['cloison_ml']:.1f} ml, "
          f"blocs {m['counts']}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="dwgpipe",
                                     description="Pipeline DWG (jalon 0)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    inv = sub.add_parser("inventory", help="audit du fichier")
    inv.add_argument("file", type=Path)
    inv.add_argument("-o", "--output", type=Path, default=Path("output"))
    inv.set_defaults(func=_cmd_inventory)

    ext = sub.add_parser("extract", help="extractions test -> viewer")
    ext.add_argument("file", type=Path)
    ext.add_argument("-o", "--output", type=Path,
                     default=Path("viewer/public/data"))
    ext.add_argument("--ruleset", type=Path, default=Path("rules.json"))
    ext.add_argument("--unit-scale", type=float, default=None,
                     help="metres par unite de dessin (force les unites)")
    ext.add_argument("--no-png", action="store_true",
                     help="ne pas rendre le PNG (tests / debug)")
    ext.add_argument("--layers", type=str, default=None,
                     help="calques a rendre dans le PNG (liste separee par des virgules ; defaut tous)")
    ext.set_defaults(func=_cmd_extract)

    srv = sub.add_parser("serve", help="serveur interactif (etage 2)")
    srv.add_argument("folder", type=Path)
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=8000)
    srv.set_defaults(func=_cmd_serve)

    rep = sub.add_parser("replay", help="rejoue un ruleset sur un dossier (parité serveur)")
    rep.add_argument("folder", type=Path)
    rep.add_argument("--ruleset", type=Path, required=True)
    rep.add_argument("--unit-scale", type=float, default=None)
    rep.set_defaults(func=_cmd_replay)

    args = parser.parse_args(argv)
    args.func(args)
