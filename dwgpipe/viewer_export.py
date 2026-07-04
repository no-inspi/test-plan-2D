"""Export vers le viewer : transforme modele->pixels, rend le PNG, batit le JSON.

Le viewer superpose une <svg viewBox="0 0 W H"> sur une <img W x H>, donc les
coordonnees de l'overlay sont en PIXELS de l'image. On rend le PNG avec des
limites d'axes = bbox du modele, puis on mappe chaque coordonnee modele en
pixels via la meme transformation affine (avec inversion de Y).
"""

from dataclasses import dataclass


@dataclass
class ModelBox:
    xmin: float
    ymin: float
    xmax: float
    ymax: float


def model_to_pixel(box, width_px, height_px):
    """Retourne une fonction (x,y)->(px,py). Y inverse (origine image en haut)."""
    span_x = (box.xmax - box.xmin) or 1.0
    span_y = (box.ymax - box.ymin) or 1.0

    def to_px(x, y):
        px = (x - box.xmin) / span_x * width_px
        py = (box.ymax - y) / span_y * height_px
        return (round(px, 2), round(py, 2))

    return to_px


def build_page_json(num, label, image, width_px, height_px, box, walls, markers):
    """Construit une entree `pages[]` avec coords en pixels."""
    to_px = model_to_pixel(box, width_px, height_px)

    def line_px(pts):
        return [list(to_px(x, y)) for x, y in pts]

    walls_px = []
    for w in walls:
        walls_px.append({
            "id": w["id"],
            "class": w["class"],
            "centerline": line_px(w["centerline"]),
            "thickness_m": w["thickness_m"],
            "length_m": w["length_m"],
            "polygon": line_px(w["polygon"]),
        })

    markers_px = []
    for m in markers:
        px, py = to_px(m["x"], m["y"])
        markers_px.append({
            "id": m["id"],
            "class": m["class"],
            "block_name": m["block_name"],
            "x": px,
            "y": py,
            "anonymous": m["anonymous"],
        })

    return {
        "num": num,
        "label": label,
        "width_pt": width_px,
        "height_pt": height_px,
        "image": image,
        "walls": walls_px,
        "markers": markers_px,
    }


def features_bbox(walls, markers, margin_ratio=0.02):
    """ModelBox englobant les centerlines des murs + positions des markers
    (coords en unites modele), avec une marge relative. None si vide.

    Sert a cadrer le rendu/overlay sur le bati extrait plutot que sur le
    model space complet (qui peut contenir de la geometrie tres lointaine)."""
    xs, ys = [], []
    for w in walls:
        for x, y in w["centerline"]:
            xs.append(x)
            ys.append(y)
    for m in markers:
        xs.append(m["x"])
        ys.append(m["y"])
    if not xs:
        return None
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    mx = (xmax - xmin) * margin_ratio
    my = (ymax - ymin) * margin_ratio
    return ModelBox(xmin - mx, ymin - my, xmax + mx, ymax + my)


def model_bbox(msp):
    """BBox des entites du modele -> ModelBox. None si vide."""
    from ezdxf.bbox import extents

    box = extents(msp, fast=True)
    if not box.has_data:
        return None
    return ModelBox(box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y)


def render_png(msp, box, out_path, width_px=2000, layers=None):
    """Rend le modele en PNG cadre sur `box`. Retourne (width_px, height_px).

    layers : liste de noms de calques a garder (None = tous). Filtrage via un
    config_override du frontend matplotlib d'ezdxf.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

    span_x = (box.xmax - box.xmin) or 1.0
    span_y = (box.ymax - box.ymin) or 1.0
    height_px = max(1, round(width_px * span_y / span_x))

    fig = plt.figure(dpi=100)
    fig.set_size_inches(width_px / 100, height_px / 100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    ax.set_xlim(box.xmin, box.xmax)
    ax.set_ylim(box.ymin, box.ymax)

    ctx = RenderContext(msp.doc)
    if layers is not None:
        keep = set(layers)
        for name in list(ctx.layers.keys()):
            if name not in keep:
                ctx.layers[name].is_visible = False

    backend = MatplotlibBackend(ax)
    Frontend(ctx, backend).draw_entities(msp)
    fig.savefig(out_path, dpi=100)
    plt.close(fig)
    return width_px, height_px
