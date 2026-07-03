"""CLI : python -m detector plan.pdf -o output/"""

import argparse
import json
from pathlib import Path

import fitz

from .doors import detect_doors
from .pipeline import detect_page, page_label


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="detector",
        description="Detection de voiles sur un plan PDF vectoriel",
    )
    parser.add_argument("pdf", type=Path, help="chemin du plan PDF")
    parser.add_argument("-o", "--output", type=Path, default=Path("output"))
    parser.add_argument("--scale", type=int, default=300,
                        help="echelle du plan (300 pour 1:300)")
    parser.add_argument("--voile-min", type=float, default=0.13,
                        help="epaisseur mini d'un voile en m")
    parser.add_argument("--zoom", type=float, default=2.0,
                        help="resolution des PNG de fond")
    args = parser.parse_args(argv)

    if not args.pdf.is_file():
        parser.error(f"fichier introuvable : {args.pdf}")

    args.output.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(args.pdf)
    pages = []
    label_usage = {}  # Track label usage to deduplicate
    for page in doc:
        image_name = f"page_{page.number}.png"
        pixmap = page.get_pixmap(matrix=fitz.Matrix(args.zoom, args.zoom))
        pixmap.save(args.output / image_name)

        walls = detect_page(
            page, scale=args.scale, voile_min_thickness=args.voile_min
        )
        voiles = [w for w in walls if w["class"] == "voile"]
        cloisons = [w for w in walls if w["class"] == "cloison"]
        label = page_label(page)

        wall_segments = [w["centerline"] for w in walls]
        doors = detect_doors(page, scale=args.scale, wall_segments=wall_segments)

        # Deduplicate labels: if label already used, append page number
        if label in label_usage:
            deduplicated_label = f"{label} (p.{page.number + 1})"
        else:
            deduplicated_label = label
            label_usage[label] = page.number

        print(
            f"page {page.number} [{deduplicated_label}] : "
            f"{len(voiles)} voiles ({sum(w['length_m'] for w in voiles):.1f} ml), "
            f"{len(cloisons)} cloisons "
            f"({sum(w['length_m'] for w in cloisons):.1f} ml), "
            f"{len(doors)} portes"
        )
        pages.append(
            {
                "num": page.number,
                "label": deduplicated_label,
                "width_pt": round(page.rect.width, 2),
                "height_pt": round(page.rect.height, 2),
                "image": image_name,
                "walls": walls,
                "doors": doors,
            }
        )

    data = {"source": args.pdf.name, "scale": args.scale, "pages": pages}
    out_file = args.output / "walls.json"
    out_file.write_text(json.dumps(data, ensure_ascii=False))
    print(f"-> {out_file}")
